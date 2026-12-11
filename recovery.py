"""Offline, reversible HIVE data-directory swaps."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import stat
from uuid import uuid4

from storage import Library


PROJECT = Path(__file__).resolve().parent


def checked_path(path):
    path = path.absolute()
    for entry in (path, *path.parents):
        if entry.exists() or entry.is_symlink():
            info = entry.lstat()
            if entry.is_symlink() or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError(f"Reparse points are unsupported: {entry}")
    return path.resolve()


def close_log(library):
    for handler in library.log.handlers[:]:
        handler.close()
        library.log.removeHandler(handler)


def swap(data, recovery, restore=None):
    data, recovery = checked_path(data), checked_path(recovery)
    if data == PROJECT or data in PROJECT.parents or data.is_relative_to(recovery) or recovery.is_relative_to(data):
        raise ValueError("Choose separate HIVE data and recovery directories")
    current = Library(data)
    if not data.is_dir() or not current.db.is_file():
        raise ValueError(f"No HIVE database at {data}")
    recovery.mkdir(parents=True, exist_ok=True)
    previous = recovery / f"data-{uuid4().hex}"
    # A distinct lock beside the directory survives the rename on Windows.
    with maintenance_lock(data):
        if not current.healthy(current.db, full=True):
            raise ValueError("Active database failed integrity verification")
        if restore:
            restore = checked_path(restore)
            snapshot = Library(restore)
            if restore.parent != recovery or not snapshot.healthy(snapshot.db, full=True):
                raise ValueError("Choose a verified archive directly under the recovery directory")
        data.rename(previous)
        try:
            if restore:
                restore.rename(data)
            else:
                fresh = Library(data)
                try:
                    fresh.initialize()
                    if not fresh.healthy(fresh.db, full=True):
                        raise RuntimeError("Fresh database failed verification")
                    with fresh.connect() as db:
                        if db.execute("SELECT count(*) FROM resources").fetchone()[0]:
                            raise RuntimeError("Fresh database contains resources")
                finally:
                    close_log(fresh)
        except Exception:
            if data.exists():
                data.rename(data.with_name(f"{data.name}-failed-{uuid4().hex}"))
            previous.rename(data)
            raise
    return previous


@contextmanager
def maintenance_lock(data):
    lock_path = data.with_name(f".{data.name}.hive.lock")
    with lock_path.open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(os.getenv("HIVE_DATA_DIR", PROJECT / "data")))
    parser.add_argument("--recovery", type=Path, default=Path(os.getenv("HIVE_RESET_DIR", PROJECT.parent / "HIVE-RECOVERY")))
    parser.add_argument("--restore", type=Path)
    parser.add_argument("--confirm", action="store_true", help="Skip the interactive confirmation")
    args = parser.parse_args()
    if not args.confirm and input(f"Stop HIVE. Type RESET HIVE to change {args.data}: ") != "RESET HIVE":
        return
    print(f"Previous data archived at {swap(args.data, args.recovery, args.restore)}")


if __name__ == "__main__":
    main()
