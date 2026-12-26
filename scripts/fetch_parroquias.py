"""Download the ArcGIS parroquias layer to compare it with helpers/data/parroquias.json.

The bundled file has corrections the layer lacks (La Concordia in Santo Domingo
de los Tsáchilas, Sevilla Don Bosco, Juval), so this never overwrites it: the
layer goes to data/parroquias_arcgis.json and the differences are printed.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "helpers" / "data" / "parroquias.json"
OUT = ROOT / "data" / "parroquias_arcgis.json"
BASE = (
    "https://services7.arcgis.com/iFGeGXTAJXnjq0YN/ArcGIS/rest/services/"
    "Parroquias_del_Ecuador/FeatureServer/0/query"
)
FIELDS = "DPA_PARROQ,DPA_DESPAR,DPA_CANTON,DPA_DESCAN,DPA_PROVIN,DPA_DESPRO"


def _title(value: str | None) -> str:
    # The layer spells Ñ as Ð in some names ("RUMIÐAHUI", "LOGROÐO").
    return (value or "").replace("Ð", "Ñ").strip().title()


def main() -> None:
    rows: list[dict] = []
    offset = 0
    with httpx.Client(timeout=90.0, follow_redirects=True) as client:
        while True:
            resp = client.get(
                BASE,
                params={
                    "where": "1=1",
                    "outFields": FIELDS,
                    "returnGeometry": "false",
                    "f": "json",
                    "resultOffset": offset,
                    "resultRecordCount": 1000,
                    "orderByFields": "DPA_PARROQ ASC",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            feats = data.get("features") or []
            if not feats:
                break
            for feat in feats:
                a = feat.get("attributes") or {}
                rows.append(
                    {
                        "codigo": (a.get("DPA_PARROQ") or "").strip(),
                        "nombre": _title(a.get("DPA_DESPAR")),
                        "canton_codigo": (a.get("DPA_CANTON") or "").strip(),
                        "canton": _title(a.get("DPA_DESCAN")),
                        "provincia_codigo": (a.get("DPA_PROVIN") or "").strip(),
                        "provincia": _title(a.get("DPA_DESPRO")),
                    }
                )
            print(f"batch={len(feats)} total={len(rows)}")
            if not data.get("exceededTransferLimit"):
                break
            offset += len(feats)

    uniq = {r["codigo"]: r for r in rows if r["codigo"]}
    ordered = sorted(uniq.values(), key=lambda x: x["codigo"])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {OUT} count={len(ordered)}")

    bundled = {row["codigo"]: row for row in json.loads(BUNDLED.read_text(encoding="utf-8"))}
    print("only in the bundled file:", sorted(set(bundled) - set(uniq)))
    print("only in ArcGIS:", sorted(set(uniq) - set(bundled)))
    print("different:", sorted(c for c in uniq if c in bundled and uniq[c] != bundled[c]))


if __name__ == "__main__":
    main()
