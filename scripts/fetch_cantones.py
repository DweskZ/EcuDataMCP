"""Download the ArcGIS cantones layer to compare it with helpers/data/cantones.json.

The bundled file has corrections the layer lacks (La Concordia in Santo Domingo
de los Tsáchilas, Sevilla Don Bosco, Juval), so this never overwrites it: the
layer goes to data/cantones_arcgis.json and the differences are printed.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "helpers" / "data" / "cantones.json"
OUT = ROOT / "data" / "cantones_arcgis.json"
BASE = (
    "https://services7.arcgis.com/iFGeGXTAJXnjq0YN/arcgis/rest/services/"
    "Cantones_del_Ecuador/FeatureServer/0/query"
)
FIELDS = "DPA_CANTON,DPA_DESCAN,DPA_PROVIN,DPA_DESPRO,REN_REGION,AREA_KM2,TOTPOP"


def _title(value: str | None) -> str:
    # The layer spells Ñ as Ð in some names ("RUMIÐAHUI", "LOGROÐO").
    return (value or "").replace("Ð", "Ñ").strip().title()


def main() -> None:
    cantones: list[dict] = []
    offset = 0
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        while True:
            resp = client.get(
                BASE,
                params={
                    "where": "1=1",
                    "outFields": FIELDS,
                    "returnGeometry": "false",
                    "f": "json",
                    "resultOffset": offset,
                    "resultRecordCount": 200,
                    "orderByFields": "DPA_CANTON ASC",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            feats = data.get("features") or []
            if not feats:
                break
            for feat in feats:
                attrs = feat.get("attributes") or {}
                cantones.append(
                    {
                        "codigo": (attrs.get("DPA_CANTON") or "").strip(),
                        "nombre": _title(attrs.get("DPA_DESCAN")),
                        "provincia_codigo": (attrs.get("DPA_PROVIN") or "").strip(),
                        "provincia": _title(attrs.get("DPA_DESPRO")),
                        "region": (attrs.get("REN_REGION") or "").strip().title(),
                        "area_km2": attrs.get("AREA_KM2"),
                        "poblacion": attrs.get("TOTPOP"),
                    }
                )
            print(f"batch={len(feats)} total={len(cantones)}")
            if not data.get("exceededTransferLimit"):
                break
            offset += len(feats)

    uniq = {c["codigo"]: c for c in cantones if c["codigo"]}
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
