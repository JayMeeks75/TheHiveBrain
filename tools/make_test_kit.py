"""Generate a disposable HIVE acceptance kit in a new directory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import stat
import subprocess
from zipfile import ZipFile, ZipInfo

from classification import TAXONOMY


def make_kit(root):
    root.mkdir(parents=True)
    categories = root / "categories"
    categories.mkdir()
    for number, (category, keys) in enumerate(TAXONOMY.items(), 1):
        (categories / f"{number:02}.md").write_text(
            f"# {category}\n\nFixture covering {', '.join(keys)}.\n", encoding="utf-8"
        )
    bulk = root / "bulk"
    bulk.mkdir()
    for number in range(500):
        (bulk / f"document-{number:03}.md").write_text(
            f"# Bulk sample {number:03}\n\nUnique knowledge fixture sentinelbulk{number:03}.\n",
            encoding="utf-8",
        )
    nested = root / "nested" / "child" / "grandchild"
    nested.mkdir(parents=True)
    (nested / "source.txt").write_bytes(b"Immutable nested fixture HIVE.")
    shutil.copyfile(nested / "source.txt", root / "nested" / "duplicate.md")
    watch = root / "watch"
    watch.mkdir()
    (watch / "initial.txt").write_bytes(b"Watch fixture initial version.")
    (root / "watch-next.txt").write_bytes(b"Watch fixture second version.")
    invalid = root / "invalid"
    invalid.mkdir()
    (invalid / "fake.pdf").write_bytes(b"No PDF signature")
    (invalid / "binary.txt").write_bytes(b"\x81\xff")
    (invalid / "unsupported.bin").write_bytes(b"Binary fixture")
    (invalid / "empty.txt").touch()
    archives = root / "archives"
    archives.mkdir()
    with ZipFile(archives / "valid.zip", "w") as archive:
        archive.writestr("nested/one.md", "# ZIP test")
        archive.writestr("copy.txt", "# ZIP test")
    for label, item in (("traversal", "../outside.txt"), ("drive", "C:/outside.txt"),
                        ("device", "CON.txt")):
        with ZipFile(archives / f"unsafe-{label}.zip", "w") as archive:
            archive.writestr(item, "Harmless archive rejection fixture")
    with ZipFile(archives / "unsafe-link.zip", "w") as archive:
        entry = ZipInfo("link.txt")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(entry, "target.txt")
    repo = root / "git-fixture"
    repo.mkdir()
    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    (repo / "README.md").write_text("# Committed Git fixture\n", encoding="utf-8")
    subprocess.run([*git, "add", "README.md"], check=True)
    subprocess.run([*git, "-c", "user.name=HIVE Fixture", "-c", "user.email=fixture@example.invalid",
                    "commit", "-qm", "Create isolated acceptance fixture"], check=True)
    website = root / "website"
    website.mkdir()
    (website / "robots.txt").write_text("User-agent: *\nDisallow: /private\n", encoding="utf-8")
    (website / "index.html").write_text(
        '<h1>Documentation fixture</h1><a href="/child.html">Child</a><a href="/private">Denied</a>',
        encoding="utf-8",
    )
    (website / "child.html").write_text("<p>Persisted content for website acceptance.</p>", encoding="utf-8")
    expected = {"category_files": 24, "bulk_files": 500, "nested_unique": 1,
                "nested_duplicates": 1, "valid_zip_unique": 1, "unsafe_zips_rejected": 4}
    (root / "EXPECTED.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
    manifest = {path.relative_to(root).as_posix(): sha256(path.read_bytes()).hexdigest()
                for path in sorted(root.rglob("*")) if path.is_file()
                and ".git" not in path.relative_to(root).parts}
    (root / "SHA256.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    project = Path(__file__).resolve().parents[1]
    shutil.copyfile(project / "tests" / "test_acceptance_kit.py", root / "test_acceptance_kit.py")
    (root / "README.md").write_text(
        """# HIVE disposable test kit

Open a PowerShell in the HIVE project. Run the automated kit against an
isolated database using `$env:HIVE_TEST_KIT=(Resolve-Path ..\\HIVE-TEST-KIT).Path`
followed by `.\\.venv\\Scripts\\python.exe -m pytest tests/test_acceptance_kit.py`.

For interactive checks, set HIVE_DATA_DIR to a **new** directory before
running START-HIVE.cmd. Use the Feed HIVE view for ZIPs and drag-and-drop.
Use Collection Center for the nested, bulk and Git fixtures. The first
nested scan should accept one file and record one duplicate. For watching,
configure a 60-second schedule and copy watch-next.txt into a disposable
copy of the watch directory. Keep the original fixtures intact.
EXPECTED.json lists expected fixture counts. SHA256.json fingerprints payload
fixtures and expected counts. The website fixtures are exercised through a
controlled test transport because production collection blocks loopback.
""", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    make_kit(parser.parse_args().destination)
