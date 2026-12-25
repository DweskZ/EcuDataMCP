"""Build one year's SERCOP purchases database from the OCDS bulk file.

Source: Open Contracting data registry, publication 110, `{year}.jsonl.gz`
(57 to 141 MB, 2015 onwards, collected monthly from SERCOP, CC BY 3.0 EC).
One line is one contracting process, already merged into a compiled release,
so there is one row per OCID and no earlier versions to discard.

Run by hand only (scripts/build_sercop_db.py); the server never starts it.
The file is read line by line and written to a temporary database that
replaces the live one at the end, so a failed build leaves the old one intact.

What is summed is `awards[].value`. `contracts[].value` is not usable: the
2026 file adds up to USD 115,786 M in contracts against 5,024 M in awards,
from entries such as a USD 15,000 award contracted for 180,000,000. Nor is
the tender's estimate added when there is no award: the source publishes no
cancelled or void status, so it may be a purchase that never happened.
"""

from __future__ import annotations

import gzip
import json
import re
import sqlite3
import sys
import tempfile
import time
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx

from helpers.ecuador_time import ECUADOR_TZ, today_ecuador
from helpers.sources.sercop_bulk import PUBLICATION_URL, SCHEMA_VERSION, db_path
from helpers.user_agent import USER_AGENT

FIRST_YEAR = 2015
_MAX_FILE_BYTES = 500 * 1024 * 1024
# The longest line seen is 4.8 MB; this bounds memory if a file is broken.
_MAX_LINE_BYTES = 64 * 1024 * 1024
_DOWNLOAD_DEADLINE_SECONDS = 30 * 60
# "EC-RUC-1760004650001-7": institutions append unit codes, sometimes with no
# separator ("EC-RUC-17600046500017-176266"). The RUC is the first 13 digits.
_RUC_RE = re.compile(r"EC-RUC-(\d{10}001)")

_SCHEMA = """
CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE nombres (ruc TEXT NOT NULL, nombre TEXT NOT NULL, procesos INTEGER NOT NULL);
CREATE TABLE proveedores (id INTEGER PRIMARY KEY, nombre TEXT NOT NULL);
CREATE TABLE procesos (
    id INTEGER PRIMARY KEY, ocid TEXT NOT NULL UNIQUE, ruc TEXT NOT NULL,
    fecha TEXT NOT NULL, tipo TEXT NOT NULL, catalogo INTEGER NOT NULL,
    presupuesto REAL, monto REAL
);
CREATE TABLE adjudicaciones (proceso INTEGER NOT NULL, proveedor INTEGER, monto REAL);
"""
_INDEXES = """
CREATE INDEX idx_procesos_ruc ON procesos (ruc);
CREATE INDEX idx_adjudicaciones_proceso ON adjudicaciones (proceso);
"""


def _usd(value: Any) -> float | None:
    """Amount of an OCDS Value in USD; None for no amount or another currency."""
    if not isinstance(value, dict) or value.get("currency") != "USD":
        return None
    amount = value.get("amount")
    return float(amount) if isinstance(amount, int | float) else None


def _party_key(party_id: str) -> str:
    match = _RUC_RE.match(party_id)
    return match.group(1) if match else party_id


def _procedure_type(tender: dict[str, Any]) -> str:
    # Catalogue orders name their framework agreement after the type; without
    # this cut each agreement would be a type of its own.
    details = str(tender.get("procurementMethodDetails") or "").strip()
    return details.split(" en el convenio ")[0] or "(sin tipo publicado)"


def load(conn: sqlite3.Connection, source: Path, year: int) -> int:
    """Load a `.jsonl.gz` into an empty database; return the process count."""
    conn.executescript(_SCHEMA)
    names: Counter[tuple[str, str]] = Counter()
    suppliers: dict[str, int] = {}
    count = 0
    last_date = ""
    with gzip.open(source, "rb") as lines:
        while line := lines.readline(_MAX_LINE_BYTES):
            release = json.loads(line)
            ocid = release["ocid"]
            date = release["date"][:10]
            if date[:4] != str(year):
                raise ValueError(f"{ocid} es de {date[:4]}, no de {year}")
            buyer = release["buyer"]
            ruc = _party_key(buyer["id"])
            names[ruc, " ".join(buyer["name"].split())] += 1
            tender = release.get("tender") or {}
            budget = ((release.get("planning") or {}).get("budget") or {}).get("amount")

            count += 1
            amounts = []
            # Keyed by id so a repeated award counts once; one process can
            # hold several real awards, one per lot or item.
            for award in {a["id"]: a for a in release.get("awards") or []}.values():
                amount = _usd(award.get("value"))
                if amount is not None:
                    amounts.append(amount)
                # An award to several suppliers has one value and no split, so
                # they are kept together as one entry instead of repeating it.
                parties = award.get("suppliers") or []
                key = " + ".join(sorted(_party_key(p["id"]) for p in parties))
                if key and key not in suppliers:
                    suppliers[key] = len(suppliers) + 1
                    label = " + ".join(" ".join(p["name"].split()) for p in parties)
                    # Names only: a person's RUC contains their cédula.
                    conn.execute("INSERT INTO proveedores VALUES (?, ?)", (suppliers[key], label))
                conn.execute(
                    "INSERT INTO adjudicaciones VALUES (?, ?, ?)",
                    (count, suppliers.get(key), amount),
                )
            conn.execute(
                "INSERT INTO procesos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    count,
                    ocid,
                    ruc,
                    date,
                    _procedure_type(tender),
                    int("-CE-" in ocid[:16]),
                    _usd(budget),
                    sum(amounts) if amounts else None,
                ),
            )
            last_date = max(last_date, date)
    if not count:
        raise ValueError("El archivo no trae procesos")
    conn.executemany(
        "INSERT INTO nombres VALUES (?, ?, ?)", ((r, n, c) for (r, n), c in names.items())
    )
    conn.executescript(_INDEXES)
    conn.execute("INSERT INTO meta VALUES ('ultimo_proceso', ?)", (last_date,))
    return count


def build_from_file(source: Path, year: int, updated: str) -> int:
    """Build the year's database from a downloaded file and swap it in.

    ``updated`` is the date (YYYY-MM-DD) the registry last wrote the file.
    """
    target = db_path(year)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix="sercop_build_") as tmp:
        new = Path(tmp) / target.name
        with closing(sqlite3.connect(new)) as conn:
            count = load(conn, source, year)
            conn.executemany(
                "INSERT INTO meta VALUES (?, ?)",
                [
                    ("version", SCHEMA_VERSION),
                    ("year", str(year)),
                    ("archivo_actualizado", updated),
                    ("construido", datetime.now(UTC).isoformat(timespec="seconds")),
                ],
            )
            conn.commit()
        new.replace(target)
    return count


def download(year: int, dest: Path) -> str:
    """Download one year's file; return the date the registry last wrote it."""
    deadline = time.monotonic() + _DOWNLOAD_DEADLINE_SECONDS
    size = 0
    with (
        httpx.Client(
            headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=60.0
        ) as client,
        client.stream(
            "GET", f"{PUBLICATION_URL}/download", params={"name": f"{year}.jsonl.gz"}
        ) as resp,
        dest.open("wb") as out,
    ):
        resp.raise_for_status()
        # The file is itself gzip: iter_raw keeps it as published.
        for chunk in resp.iter_raw(1024 * 1024):
            size += len(chunk)
            if size > _MAX_FILE_BYTES:
                raise RuntimeError("La descarga superó 500 MB; no parece el archivo anual")
            if time.monotonic() > deadline:
                raise TimeoutError("La descarga excedió el plazo de 30 minutos")
            out.write(chunk)
        # Without its date the summary could not state a cut-off.
        modified = parsedate_to_datetime(resp.headers["last-modified"])
    return modified.astimezone(ECUADOR_TZ).date().isoformat()


def main() -> None:
    current = today_ecuador().year
    try:
        years = [int(a) for a in sys.argv[1:]]
    except ValueError:
        years = []
    if not years or not all(FIRST_YEAR <= y <= current for y in years):
        sys.exit(f"Uso: build_sercop_db.py AÑO [AÑO ...] (de {FIRST_YEAR} a {current})")
    for year in years:
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="sercop_ocds_") as tmp:
            source = Path(tmp) / f"{year}.jsonl.gz"
            print(f"{year}: descargando...", flush=True)
            updated = download(year, source)
            count = build_from_file(source, year, updated)
        path = db_path(year)
        print(
            f"{year}: {count:,} procesos, archivo del {updated}, "
            f"{path.stat().st_size / 1e6:.0f} MB en {path} "
            f"({time.monotonic() - started:.0f} s)",
            flush=True,
        )


if __name__ == "__main__":
    main()
