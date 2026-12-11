"""Chunked retrieval with digest- and dimension-specific embeddings."""
from array import array
import json
import math
import os
import re
import threading
import time
from urllib.request import Request, urlopen

MODEL_LOCK = threading.Lock()


SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY, resource_id INTEGER NOT NULL REFERENCES resources(id),
    start INTEGER NOT NULL, stop INTEGER NOT NULL, body TEXT NOT NULL,
    UNIQUE(resource_id,start)
);
CREATE TABLE IF NOT EXISTS embeddings (
    model TEXT NOT NULL, digest TEXT NOT NULL, dimensions INTEGER NOT NULL,
    chunk_id INTEGER NOT NULL REFERENCES chunks(id), vector BLOB NOT NULL,
    PRIMARY KEY(model,digest,dimensions,chunk_id)
);
CREATE TABLE IF NOT EXISTS embedding_jobs (
    model TEXT NOT NULL, digest TEXT NOT NULL, chunk_id INTEGER NOT NULL REFERENCES chunks(id),
    status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
    retry_at REAL NOT NULL DEFAULT 0, error TEXT, PRIMARY KEY(model,digest,chunk_id)
);
CREATE INDEX IF NOT EXISTS embedding_queue ON embedding_jobs(model,digest,status,retry_at,chunk_id);
"""


def chunks_for(db, resource, body):
    for start in range(0, len(body), 1400):
        end = min(start + 1600, len(body))
        db.execute("INSERT OR IGNORE INTO chunks(resource_id,start,stop,body) VALUES(?,?,?,?)",
                   (resource, start, end, body[start:end]))
        if end == len(body):
            break


def initialize(db):
    db.executescript(SCHEMA)


def index_legacy(db):
    rows = db.execute("""
        SELECT id,body FROM resources WHERE status='ready' AND length(body)>0
        AND NOT EXISTS(SELECT 1 FROM chunks WHERE resource_id=resources.id) LIMIT 50
    """).fetchall()
    for row in rows:
        chunks_for(db, row["id"], row["body"])
    return bool(rows)


def api(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = Request("http://127.0.0.1:11434/api/" + path, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=45 if path == "embed" else 3) as response:
        return json.loads(response.read(4_000_001))


def model_version():
    model = os.getenv("HIVE_EMBED_MODEL", "embeddinggemma")
    chosen = model if ":" in model else model + ":latest"
    for entry in api("tags")["models"]:
        if entry["name"] == chosen:
            return chosen, entry["digest"]
    raise OSError(f"Embedding model unavailable: {chosen}")


def normalized(values):
    result = array("f", values)
    if not 0 < len(result) <= 4096:
        raise ValueError("Unsupported embedding dimension")
    magnitude = math.sqrt(math.fsum(value * value for value in result))
    if not math.isfinite(magnitude) or magnitude == 0:
        raise ValueError("Invalid embedding values")
    return array("f", (value / magnitude for value in result))


def vectors(model, digest, texts):
    if not MODEL_LOCK.acquire(timeout=2):
        raise OSError("Ollama is busy with another HIVE request")
    try:
        response = api("embed", {"model": model, "input": texts, "truncate": False, "keep_alive": "60s"})
        if model_version() != (model, digest):
            raise OSError("Embedding model changed while generating vectors")
    finally:
        MODEL_LOCK.release()
    output = [normalized(vector) for vector in response["embeddings"]]
    if len(output) != len(texts) or len({len(vector) for vector in output}) != 1:
        raise ValueError("Ollama returned inconsistent embeddings")
    return output


class Retrieval:
    def __init__(self, library):
        self.library = library
        self.next_check = 0.0
        self.identity = None

    def embed_one(self):
        if time.monotonic() >= self.next_check:
            try:
                self.identity = model_version()
            except (OSError, ValueError, KeyError):
                self.identity = None
            self.next_check = time.monotonic() + 15
        with self.library.connect() as db:
            if index_legacy(db):
                return True
            if self.identity is None:
                return False
            model, digest = self.identity
            db.execute("""
                INSERT OR IGNORE INTO embedding_jobs(model,digest,chunk_id)
                SELECT ?,?,id FROM chunks WHERE NOT EXISTS(
                    SELECT 1 FROM embedding_jobs WHERE model=? AND digest=? AND chunk_id=chunks.id
                ) LIMIT 100
            """, (model, digest, model, digest))
            rows = db.execute("""
                SELECT chunks.id,chunks.body,embedding_jobs.attempts FROM embedding_jobs
                JOIN chunks ON chunks.id=chunk_id WHERE model=? AND digest=? AND status='queued'
                AND retry_at<=? ORDER BY chunk_id LIMIT 4
            """, (model, digest, time.time())).fetchall()
        if not rows:
            return False
        try:
            embeddings = vectors(model, digest, [row["body"] for row in rows])
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            with self.library.connect() as db:
                for row in rows:
                    attempts = row["attempts"] + 1
                    db.execute("""
                        UPDATE embedding_jobs SET attempts=?,retry_at=?,error=?,status=?
                        WHERE model=? AND digest=? AND chunk_id=?
                    """, (attempts, time.time() + 5 * 2 ** attempts, str(exc)[:300],
                          "failed" if attempts >= 3 else "queued", model, digest, row["id"]))
            return True
        with self.library.connect() as db:
            for row, vector in zip(rows, embeddings, strict=True):
                db.execute("INSERT OR REPLACE INTO embeddings VALUES(?,?,?,?,?)",
                           (model, digest, len(vector), row["id"], vector.tobytes()))
                db.execute("UPDATE embedding_jobs SET status='ready',error=NULL WHERE model=? AND digest=? AND chunk_id=?",
                           (model, digest, row["id"]))
        return True

    def search(self, query, mode, limit, related=None):
        terms = re.findall(r"\w+", query[:1500])[:20]
        keyword = []
        semantic = []
        model_info = None
        error = None
        if mode in {"keyword", "hybrid"} and terms:
            with self.library.connect() as db:
                keyword = db.execute("""
                    SELECT rowid,snippet(search,1,'','',' … ',35) AS excerpt
                    FROM search WHERE search MATCH ? AND (? IS NULL OR rowid<>?)
                    ORDER BY bm25(search) LIMIT ?
                """, (" OR ".join(f'"{term}"*' for term in terms), related, related, limit * 3)).fetchall()
        if mode in {"semantic", "hybrid"}:
            try:
                model, digest = model_version()
                vector = vectors(model, digest, [query[:1500]])[0]
                model_info = {"name": model, "digest": digest, "dimensions": len(vector)}
                best = {}
                with self.library.connect() as db:
                    rows = db.execute("""
                        SELECT resource_id,start,stop,substr(body,1,650) AS excerpt,vector FROM embeddings
                        JOIN chunks ON chunks.id=chunk_id
                        WHERE model=? AND digest=? AND dimensions=? AND (? IS NULL OR resource_id<>?)
                    """, (model, digest, len(vector), related, related))
                    for row in rows:
                        match = array("f")
                        match.frombytes(row["vector"])
                        score = sum(left * right for left, right in zip(vector, match, strict=True))
                        if row["resource_id"] not in best or score > best[row["resource_id"]][0]:
                            best[row["resource_id"]] = (score, row)
                semantic = sorted(best.values(), key=lambda item: -item[0])[:limit * 3]
            except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
                error = str(exc)
        results = {}
        for rank, row in enumerate(keyword, 1):
            results[row["rowid"]] = {"score": 1 / (60 + rank), "excerpt": row["excerpt"]}
        for rank, (cosine, row) in enumerate(semantic, 1):
            match = results.setdefault(row["resource_id"], {"score": 0})
            match.update(excerpt=row["excerpt"], start=row["start"], stop=row["stop"], similarity=cosine)
            match["score"] += 1 / (60 + rank)
        hits = []
        with self.library.connect() as db:
            for resource, hit in sorted(results.items(), key=lambda item: -item[1]["score"])[:limit]:
                row = db.execute("SELECT id AS resource_id,name,category,digest FROM resources WHERE id=?", (resource,)).fetchone()
                citations = [dict(item) for item in db.execute(
                    "SELECT source,path FROM provenance WHERE resource_id=? ORDER BY discovered LIMIT 20", (resource,)
                )]
                hits.append({**dict(row), **hit, "citations": citations})
        return {"hits": hits, "model": model_info, "semantic_error": error}
