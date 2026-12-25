"""scripts/backup_data.py: archives of a data directory in use, and restoring them."""

import sqlite3
import tarfile
from contextlib import closing

import pytest

from scripts import backup_data
from scripts.backup_data import BackupError, backup, restore


def _make_db(path, rows, wal=False):
    conn = sqlite3.connect(path)
    if wal:
        conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE t (n INTEGER)")
    conn.executemany("INSERT INTO t VALUES (?)", [(n,) for n in range(rows)])
    conn.commit()
    return conn


def _count(path):
    with closing(sqlite3.connect(path)) as conn:
        return conn.execute("SELECT count(*) FROM t").fetchone()[0]


@pytest.fixture
def data(tmp_path):
    root = tmp_path / "data"
    (root / "cache").mkdir(parents=True)
    _make_db(root / "db.sqlite3", 5).close()
    (root / "usage.jsonl").write_text('{"tool": "a"}\n{"tool": "b"}\n')
    (root / "cache" / "x.json").write_text("[1]")
    return root


def _names(archive):
    with tarfile.open(archive) as tar:
        return sorted(tar.getnames())


def test_round_trip(data, tmp_path):
    archive = backup(data, tmp_path / "out", keep=3)
    assert _names(archive) == ["cache/x.json", "db.sqlite3", "usage.jsonl"]
    assert archive.stat().st_mode & 0o777 == 0o600
    target = tmp_path / "new"
    restore(archive, target, overwrite=False)
    assert _count(target / "db.sqlite3") == 5
    assert (target / "usage.jsonl").read_text() == (data / "usage.jsonl").read_text()
    assert sorted(p.name for p in target.iterdir()) == ["cache", "db.sqlite3", "usage.jsonl"]


@pytest.mark.parametrize("wal", [False, True])
def test_database_in_use_is_copied_as_last_committed(data, tmp_path, wal):
    """The writer stays open, with an uncommitted insert, during the backup."""
    with closing(_make_db(data / "live.sqlite3", 10, wal=wal)) as writer:
        writer.execute("INSERT INTO t VALUES (99)")
        archive = backup(data, tmp_path / "out", keep=3)
    assert not [n for n in _names(archive) if n.endswith(("-wal", "-shm", "-journal"))]
    restore(archive, tmp_path / "new", overwrite=False)
    assert _count(tmp_path / "new" / "live.sqlite3") == 10


def test_transient_files_and_half_lines_stay_out(data, tmp_path):
    for name in ("db.sqlite3.building", "db.sqlite3.12.building", "a.tmp", "supercias_build.lock"):
        (data / name).write_text("x")
    (data / "link").symlink_to(tmp_path / "secret")
    with (data / "usage.jsonl").open("a") as f:
        f.write('{"tool": "c')
    archive = backup(data, tmp_path / "out", keep=3)
    assert _names(archive) == ["cache/x.json", "db.sqlite3", "usage.jsonl"]
    restore(archive, tmp_path / "new", overwrite=False)
    assert (tmp_path / "new" / "usage.jsonl").read_text() == '{"tool": "a"}\n{"tool": "b"}\n'


def test_rotation_keeps_the_newest_and_foreign_files(data, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "notas.tar.gz").write_text("mine")
    made = [backup(data, out, keep=2) for _ in range(4)]
    assert sorted(p.name for p in out.iterdir()) == sorted(
        [made[2].name, made[3].name, "notas.tar.gz"]
    )


def test_failed_backup_rotates_nothing(data, tmp_path):
    out = tmp_path / "out"
    good = backup(data, out, keep=1)
    (data / "bad.sqlite3").write_bytes(b"SQLite format 3\x00" + b"\xff" * 5000)
    with pytest.raises(BackupError, match="bad.sqlite3"):
        backup(data, out, keep=1)
    assert list(out.iterdir()) == [good]


def test_dest_inside_data_is_refused(data):
    with pytest.raises(BackupError, match="dentro"):
        backup(data, data / "backups", keep=1)


def test_restore_needs_overwrite_and_drops_the_old_journal(data, tmp_path):
    archive = backup(data, tmp_path / "out", keep=1)
    (data / "usage.jsonl").write_text("newer\n")
    (data / "db.sqlite3-journal").write_text("stale")
    (data / "extra.json").write_text("{}")
    with pytest.raises(BackupError, match="no se cambió nada"):
        restore(archive, data, overwrite=False)
    assert (data / "usage.jsonl").read_text() == "newer\n"
    restore(archive, data, overwrite=True)
    assert (data / "usage.jsonl").read_text().startswith('{"tool": "a"}')
    assert not (data / "db.sqlite3-journal").exists()
    assert (data / "extra.json").exists()


def test_truncated_archive_changes_nothing(data, tmp_path):
    archive = backup(data, tmp_path / "out", keep=1)
    archive.write_bytes(archive.read_bytes()[:-60])
    before = {p: p.read_bytes() for p in data.rglob("*") if p.is_file()}
    with pytest.raises(BackupError):
        restore(archive, data, overwrite=True)
    assert {p: p.read_bytes() for p in data.rglob("*") if p.is_file()} == before


def test_archive_cannot_write_outside_the_target(tmp_path):
    archive = tmp_path / "evil.tar.gz"
    (tmp_path / "payload").write_text("x")
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(tmp_path / "payload", arcname="../escaped")
    with pytest.raises(BackupError):
        restore(archive, tmp_path / "target", overwrite=True)
    assert not (tmp_path / "escaped").exists()


def test_cli_reports_errors_without_a_traceback(monkeypatch, tmp_path, capsys):
    argv = ["x", "--data-dir", str(tmp_path / "no"), "backup", "--dest", str(tmp_path / "out")]
    monkeypatch.setattr("sys.argv", argv)
    assert backup_data.main() == 1
    assert "No existe el directorio de datos" in capsys.readouterr().err
