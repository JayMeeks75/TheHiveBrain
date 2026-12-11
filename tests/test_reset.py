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
def test_reset_isolates_independent_backup_generations(tmp_path):
    data = tmp_path / "data"
    recovery = tmp_path / "reset-archives"
    snapshots = tmp_path / "independent-snapshots"
    library = Library(data, backup_root=snapshots)
    library.initialize()
    library.submit("old.txt", b"Old generation")
    library.backup()
    previous_path = library.backup_root
    close_log(library)
    archive = swap(data, recovery)
    fresh = Library(data, backup_root=snapshots)
    fresh.initialize()
    assert fresh.backup_root != previous_path
    assert previous_path.is_dir()
    close_log(fresh)
    swap(data, recovery, archive)
    restored = Library(data, backup_root=snapshots)
    restored.initialize()
    assert restored.backup_root == previous_path
    with restored.connect() as db:
        assert db.execute("SELECT payload FROM resources").fetchone()[0] == b"Old generation"
    close_log(restored)
