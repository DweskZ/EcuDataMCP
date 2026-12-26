"""Put the 2022 census population and dwellings of each canton in helpers/data/cantones.json.

Reads sheet 1.1 of two INEC workbooks (VIII Censo de Población y VII de
Vivienda): the canton rows are the ones labelled "Total <cantón>". The census
has 221 cantons; the three undelimited zones, Juval and Sevilla Don Bosco
(created later, counted inside Morona) have no row and are left without a figure.

Usage:
    uv run python scripts/fetch_censo_cantones.py
"""

import io
import json
import re
import sys
from pathlib import Path

import httpx
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from helpers.text_utils import strip_accents

BASE = "https://www.censoecuador.gob.ec/wp-content/uploads"
SOURCES = {
    "poblacion": f"{BASE}/2024/04/01_2022_CPV_Estructura_poblacional.xlsx",
    "viviendas": f"{BASE}/2023/12/05_2022_CPV_Condiciones_generales_vivienda.xlsx",
}
CANTONES = ROOT / "helpers" / "data" / "cantones.json"
# Census name -> name in the INEC classifier this project uses.
RENAMED = {
    "alfredobaquerizomorenojujan": "alfredobaquerizomoreno",
    "elempalme": "empalme",
    "coronelmarcelinomariduena": "crnelmarcelinomariduena",
    "generalantonioelizalde": "gnralantonioelizalde",
    "distritometropolitanodequito": "quito",
    "franciscodeorellana": "orellana",
}


def key(name: str) -> str:
    return re.sub(r"[^a-z]", "", strip_accents(name))


def canton_totals(url: str) -> dict[tuple[str, str], int]:
    book = httpx.get(url, timeout=120, follow_redirects=True).raise_for_status().content
    sheet = openpyxl.load_workbook(io.BytesIO(book), read_only=True, data_only=True)["1.1"]
    totals: dict[tuple[str, str], int] = {}
    national = 0
    for row in sheet.iter_rows(min_row=11, values_only=True):
        province, canton, area, value = row[1:5]
        if area == "Nacional":
            national = value
        elif str(area).startswith("Total ") and not str(canton).startswith("Total "):
            name = key(canton)
            totals[key(province), RENAMED.get(name, name)] = value
    if sum(totals.values()) != national:
        raise SystemExit(f"{url}: los cantones no suman el total nacional")
    return totals


def main() -> None:
    cantones = json.loads(CANTONES.read_text(encoding="utf-8"))
    for field, url in SOURCES.items():
        totals = canton_totals(url)
        for canton in cantones:
            canton[field] = totals.pop((key(canton["provincia"]), key(canton["nombre"])), None)
        if totals:
            raise SystemExit(f"Cantones del censo sin pareja: {sorted(totals)}")
    CANTONES.write_text(
        json.dumps(cantones, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
