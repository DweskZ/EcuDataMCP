"""Back up and restore the server's data directory (ECUADOR_MCP_DATA_DIR).

`backup` writes one ecuador-mcp-data-<UTC time>.tar.gz and deletes the oldest
ones beyond --keep. It can run while the server does: SQLite files are copied
with SQLite's own backup API, which gives a consistent copy of a database in
use, and checked before they are archived. `restore` checks every file of the
archive before it replaces anything, then swaps them in one by one; stop the
server first. Files the archive does not hold are left alone.

Only the standard library is used, so it runs with the server's own venv.

Usage:
    python scripts/backup_data.py backup --dest ~/backups/ecuador-mcp --keep 7
    python scripts/backup_data.py restore <archive.tar.gz> [--overwrite]
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers.paths import data_dir

_NAME_RE = re.compile(r"ecuador-mcp-data-\d{8}T\d{12}Z\.tar\.gz")
_SQLITE_MAGIC = b"SQLite format 3\x00"
_SQLITE_SIDECARS = ("-journal", "-wal", "-shm")
# Half-written files and the build lock: they mean nothing to another process.
_TRANSIENT = (".building", ".tmp", ".lock", *(".building" + s for s in _SQLITE_SIDECARS))
_STAGING_PREFIX = ".restore-"


class BackupError(Exception):
    """A backup or restore that did not happen; the message is for the operator."""


def _is_sqlite(path: Path) -> bool:
    with path.open("rb") as f:
        return f.read(len(_SQLITE_MAGIC)) == _SQLITE_MAGIC


def _check_sqlite(path: Path) -> None:
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as conn:
        result = conn.execute("PRAGMA quick_check(1)").fetchone()[0]
    if result != "ok":
        raise BackupError(f"{path.name}: SQLite informa daños ({result})")


def _copy_sqlite(source: Path, target: Path) -> None:
    with (
        closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(target)) as dst,
    ):
        src.backup(dst)
        # The copy of a WAL database is marked WAL too, and could not be opened
        # read-only without its sidecars.
        dst.execute("PRAGMA journal_mode = DELETE")
    _check_sqlite(target)


def _copy_lines(source: Path, target: Path) -> None:
    """Copy a .jsonl that may be growing, without a half-written last line."""
    shutil.copyfile(source, target)
    with target.open("rb+") as f:
        end = f.seek(0, os.SEEK_END)
        while end > 0:
            start = max(0, end - 65536)
            f.seek(start)
            newline = f.read(end - start).rfind(b"\n")
            if newline >= 0:
                f.truncate(start + newline + 1)
                return
            end = start
        f.truncate(0)


def _files(root: Path) -> list[Path]:
    """Relative paths of the regular files worth keeping. Links are not followed."""
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(_STAGING_PREFIX)]
        for name in names:
            path = Path(folder, name)
            if path.is_symlink() or not path.is_file():
                print(f"Se omite {path.relative_to(root)}: no es un archivo regular")
                continue
            if name.endswith(_TRANSIENT):
                continue
            base = next((name.removesuffix(s) for s in _SQLITE_SIDECARS if name.endswith(s)), "")
            if base and Path(folder, base).is_file():
                continue  # its content comes in through the backup API
            found.append(path.relative_to(root))
    return sorted(found)


def backup(source: Path, dest: Path, keep: int) -> Path:
    if keep < 1:
        raise BackupError("--keep debe ser 1 o más")
    source, dest = source.resolve(), dest.expanduser().resolve()
    if not source.is_dir():
        raise BackupError(f"No existe el directorio de datos {source}")
    if dest.is_relative_to(source):
        raise BackupError("--dest no puede estar dentro del directorio de datos")
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)

    final = dest / f"ecuador-mcp-data-{datetime.now(UTC):%Y%m%dT%H%M%S%f}Z.tar.gz"
    # Next to the archive, not in /tmp: the databases can be larger than a tmpfs.
    with tempfile.TemporaryDirectory(prefix=".backup-", dir=dest) as tmp:
        partial = Path(tmp, "archive")
        saved = 0
        with tarfile.open(partial, "w:gz", compresslevel=6) as tar:
            for relative in _files(source):
                original, copy = source / relative, Path(tmp, "file")
                copy.unlink(missing_ok=True)
                try:
                    if _is_sqlite(original):
                        _copy_sqlite(original, copy)
                    elif original.suffix == ".jsonl":
                        _copy_lines(original, copy)
                    else:
                        shutil.copyfile(original, copy)
                except FileNotFoundError:
                    print(f"Se omite {relative}: desapareció durante el respaldo")
                    continue
                except sqlite3.Error as exc:
                    raise BackupError(f"No se pudo copiar {relative}: {exc}") from exc
                shutil.copystat(original, copy)
                tar.add(copy, arcname=relative.as_posix())
                saved += 1
        if not saved:
            raise BackupError(f"No hay nada que respaldar en {source}")
        partial.chmod(0o600)
        os.replace(partial, final)

    # Only after a good backup, and only files this script named.
    archives = sorted(p for p in dest.iterdir() if _NAME_RE.fullmatch(p.name))
    for old in archives[:-keep]:
        old.unlink()
        print(f"Borrado por rotación: {old.name}")
    print(f"Respaldo listo: {final} ({saved} archivos, {final.stat().st_size / 1e6:.1f} MB)")
    return final


def restore(archive: Path, target: Path, overwrite: bool) -> list[Path]:
    archive, target = archive.expanduser().resolve(), target.resolve()
    if not archive.is_file():
        raise BackupError(f"No existe {archive}")
    target.mkdir(parents=True, exist_ok=True)
    # Inside the target, so each swap is a rename on one filesystem even when
    # the target is a mounted volume.
    with tempfile.TemporaryDirectory(prefix=_STAGING_PREFIX, dir=target) as tmp:
        staging = Path(tmp)
        try:
            with tarfile.open(archive, "r:gz") as tar:
                tar.extractall(staging, filter="data")
        except (tarfile.TarError, EOFError, OSError) as exc:
            raise BackupError(f"{archive.name} no se pudo leer entero: {exc}") from exc
        files = _files(staging)
        if not files:
            raise BackupError(f"{archive.name} no contiene archivos")
        for relative in files:
            if _is_sqlite(staging / relative):
                try:
                    _check_sqlite(staging / relative)
                except sqlite3.Error as exc:
                    raise BackupError(f"{relative}: no es una base SQLite válida: {exc}") from exc
        existing = [f for f in files if (target / f).exists()]
        if existing and not overwrite:
            raise BackupError(
                f"{len(existing)} archivos ya existen en {target} (p. ej. {existing[0]}); "
                "no se cambió nada. Con --overwrite se reemplazan"
            )
        for relative in files:
            final = target / relative
            final.parent.mkdir(parents=True, exist_ok=True)
            # A journal left by the old database would be applied to the new one.
            for suffix in _SQLITE_SIDECARS:
                final.with_name(final.name + suffix).unlink(missing_ok=True)
            os.replace(staging / relative, final)
    print(f"Restaurados {len(files)} archivos en {target}")
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--data-dir", type=Path, default=data_dir(), help="default: the server's data directory"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("backup", help="write a new archive and rotate old ones")
    make.add_argument("--dest", type=Path, required=True, help="folder for the archives")
    make.add_argument("--keep", type=int, default=7, help="archives to keep (default 7)")
    load = commands.add_parser("restore", help="put an archive back; stop the server first")
    load.add_argument("archive", type=Path)
    load.add_argument("--overwrite", action="store_true", help="replace files that exist")
    args = parser.parse_args()
    try:
        if args.command == "backup":
            backup(args.data_dir.expanduser(), args.dest, args.keep)
        else:
            restore(args.archive, args.data_dir.expanduser(), args.overwrite)
    except (BackupError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
