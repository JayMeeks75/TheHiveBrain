"""HTTP routes for the Knowledge Intelligence subsystem."""
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field


class SettingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    mode: Literal["manual", "automatic"] | None = None
    max_concurrent_jobs: int | None = None
    daily_job_budget: int | None = None
    daily_byte_budget: int | None = None
    per_job_max_items: int | None = None
    per_job_max_bytes: int | None = None
    storage_limit_bytes: int | None = None
    min_free_disk_bytes: int | None = None
    window_start_hour: int | None = None
    window_end_hour: int | None = None
    analysis_interval_seconds: int | None = None
    retry_cooldown_hours: int | None = None
    rejection_suppress_days: int | None = None
    source_failure_threshold: int | None = None
    auto_approve_max_depth: int | None = None


class ControlInput(BaseModel):
    reason: str = Field(default="", max_length=500)


class ResearchInput(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    url: str | None = Field(default=None, max_length=2000)
    notes: str = Field(default="", max_length=2000)
    depth: int = Field(default=0, ge=0, le=2)


def router(knowledge):
    api = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

    @api.get("/overview")
    def overview():
        return knowledge.overview()

    @api.get("/coverage")
    def coverage():
        return knowledge.coverage()

    @api.get("/gaps")
    def gaps():
        return knowledge.gaps()

    @api.post("/analyze")
    def analyze():
        return knowledge.analyze("manual")

    @api.get("/jobs")
    def jobs(scope: Literal["all", "queue", "active"] = "all"):
        return knowledge.jobs(scope)

    @api.post("/jobs/approve-top")
    def approve_top(count: int = Query(default=10, ge=1, le=100)):
        return knowledge.approve_top(count)

    @api.post("/jobs/{job_id}/{action}")
    def job_action(job_id: int, action: Literal["approve", "reject", "cancel", "pause", "resume", "retry"]):
        return knowledge.job_action(job_id, action)

    @api.get("/review")
    def review_queue():
        return knowledge.review_queue()

    @api.post("/review/{outbox_id}/{action}")
    def review(outbox_id: int, action: Literal["approve", "reject"]):
        return knowledge.review(outbox_id, action)

    @api.get("/sources")
    def sources():
        return knowledge.source_registry()

    @api.get("/freshness")
    def freshness():
        return knowledge.freshness()

    @api.get("/versions")
    def versions(document: str | None = None, url: str | None = None):
        return knowledge.versions(document, url)

    @api.get("/versions/{version_id}/original")
    def original(version_id: int):
        name, payload, digest = knowledge.original(version_id)
        safe = "".join(character if character.isalnum() or character in "._-" else "_" for character in name)[:200]
        # Served as an opaque download: never rendered or sniffed by the browser.
        return Response(payload, media_type="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="{safe or "original"}"',
            "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox", "X-HIVE-SHA256": digest})

    @api.get("/quality")
    def quality():
        return knowledge.quality()

    @api.get("/growth")
    def growth():
        return knowledge.growth()

    @api.get("/settings")
    def get_settings():
        return knowledge.settings()

    @api.put("/settings")
    def put_settings(changes: SettingsInput):
        return knowledge.update_settings(changes.model_dump(exclude_none=True))

    @api.post("/control/{action}")
    def control(action: Literal["pause", "resume", "emergency-stop", "clear-stop"], body: ControlInput | None = None):
        return knowledge.control(action, body.reason if body else "")

    @api.get("/readiness")
    def readiness():
        return knowledge.readiness()

    @api.post("/readiness/run")
    def run_readiness():
        return knowledge.run_readiness()

    @api.get("/requests")
    def requests():
        return knowledge.requests()

    @api.post("/requests", status_code=201)
    def create_request(item: ResearchInput):
        return knowledge.request(item.topic, item.url or None, item.notes, item.depth)

    return api
