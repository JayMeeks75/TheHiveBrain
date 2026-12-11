from pathlib import Path

import pytest

from recovery import close_log, maintenance_lock, swap
from storage import Library


def test_reset_and_restore(tmp_path):
    data = tmp_path / "data"
    recovery = tmp_path / "recovery"
    source = tmp_path / "original.txt"
    source.write_bytes(b"source document")
    library = Library(data)
    library.initialize()
    library.submit(source.name, source.read_bytes())
    close_log(library)

    with maintenance_lock(data), pytest.raises(OSError):
        swap(data, recovery)
    archive = swap(data, recovery)
    with library.connect() as db:
        assert db.execute("SELECT count(*) FROM resources").fetchone()[0] == 0
    empty_archive = swap(data, recovery, archive)
    with library.connect() as db:
        assert db.execute("SELECT payload FROM resources").fetchone()[0] == b"source document"
    assert Library(empty_archive).healthy(Library(empty_archive).db)
    assert source.read_bytes() == b"source document"
