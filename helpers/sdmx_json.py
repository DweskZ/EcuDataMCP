"""Flatten an SDMX-JSON data message (IMF SDMX 2.1 JSON v1, UNICEF's v1
inside a `data` object, and the ILO's sdmx-json 2.0) into one list of series.

Both formats key each series by dimension-value positions ("0:3:1") and each
observation by a time-value position, so the structure block is needed to
turn them back into codes, names and period labels. The structure of the
response lists only the values that actually appear in it, which makes the
dimension order of a dataflow readable straight from a data call.

Unit, multiplier, status and footnote travel as attributes. They are returned
next to the values as the source labels them (`multiplicador` {exponente,
nombre}); the values are never rescaled here.
"""

from __future__ import annotations

import re
from typing import Any


def _number(raw: Any) -> float | int | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return int(value) if value.is_integer() and abs(value) < 1e15 else value


# SCALE (IMF) is left out on purpose: it says "Millions" or "Thousands" on
# values that already are whole units (Ecuador's labour force arrives as
# 8692683 with SCALE "Thousands"), so reporting it would invite a wrong x1000.
_UNIT_IDS = ("UNIT_MEASURE",)
_MULTIPLIER_IDS = ("UNIT_MULTIPLIER", "UNIT_MULT")
_STATUS_IDS = ("OBS_STATUS", "STATUS")
_NOTE_IDS = ("OBS_FOOTNOTE",)


def _attributes(definitions: list[dict[str, Any]], raw: list[Any]) -> dict[str, dict[str, Any]]:
    """{attribute id: its value} from positions into each attribute's values."""
    out: dict[str, dict[str, Any]] = {}
    for definition, position in zip(definitions, raw, strict=False):
        if position is None:
            continue
        if isinstance(position, int):
            values = definition.get("values") or []
            if position < len(values):
                out[definition["id"]] = values[position]
        else:  # SDMX-JSON 2.0 may carry the literal value instead of a position
            out[definition["id"]] = {"id": str(position), "name": str(position)}
    return out


def _pick(attributes: dict[str, dict[str, Any]], ids: tuple[str, ...]) -> dict[str, Any] | None:
    return next((attributes[i] for i in ids if i in attributes), None)


def _label(value: dict[str, Any] | None) -> str | None:
    return (value.get("name") or value.get("id")) if value else None


def _multiplier(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    exponent = _number(value.get("id"))
    return {"exponente": exponent, "nombre": _label(value)}


def _group_attributes(
    dataset: dict[str, Any], definitions: list[dict[str, Any]], positions: list[int]
) -> dict[str, dict[str, Any]]:
    """SDMX-JSON 2.0 attributes shared by several series, keyed like a series
    but with the dimensions they do not depend on left empty ("0::1:")."""
    out: dict[str, dict[str, Any]] = {}
    for key, raw in (dataset.get("dimensionGroupAttributes") or {}).items():
        wanted = key.split(":")
        if all(
            w == "" or (i < len(positions) and w == str(positions[i])) for i, w in enumerate(wanted)
        ):
            out.update(_attributes(definitions, raw))
    return out


def _period_key(observation: dict[str, Any]) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", str(observation["periodo"]))]


def parse(payload: dict[str, Any], max_series: int = 100) -> dict[str, Any]:
    """Return {titulo, dimensiones, total_series, series_truncadas, series}
    from an SDMX-JSON message."""
    if "structure" in payload:  # IMF (SDMX-JSON 1.0)
        structure = payload["structure"]
        dataset = (payload.get("dataSets") or [{}])[0]
        title = structure.get("name")
    elif "structure" in (payload.get("data") or {}):  # UNICEF: 1.0 inside a `data` wrapper
        structure = payload["data"]["structure"]
        dataset = (payload["data"].get("dataSets") or [{}])[0]
        title = structure.get("name")
    else:  # ILO (SDMX-JSON 2.0)
        data = payload.get("data") or {}
        structure = (data.get("structures") or [{}])[0]
        dataset = (data.get("dataSets") or [{}])[0]
        title = None
    dims = structure.get("dimensions", {})
    series_dims = sorted(dims.get("series", []), key=lambda d: d.get("keyPosition", 0))
    obs_dims = dims.get("observation") or [{"values": []}]
    periods = [v.get("id") or v.get("name") for v in obs_dims[0].get("values", [])]

    attrs = structure.get("attributes") or {}
    dataset_attrs = _attributes(
        attrs.get("dataSet") or attrs.get("dataset") or [], dataset.get("attributes") or []
    )

    series = []
    for key, body in (dataset.get("series") or {}).items():
        positions = [int(i) for i in key.split(":")]
        coded = []
        for dim, pos in zip(series_dims, positions, strict=False):
            if pos >= len(dim["values"]):
                raise ValueError(
                    f"Respuesta SDMX inconsistente: la serie {key!r} apunta a un valor "
                    f"inexistente de la dimensión {dim['id']}."
                )
            value = dim["values"][pos]
            coded.append((dim["id"], value.get("id"), value.get("name") or value.get("id")))
        series_attrs = {
            **dataset_attrs,
            **_group_attributes(dataset, attrs.get("dimensionGroup") or [], positions),
            **_attributes(attrs.get("series") or [], body.get("attributes") or []),
        }
        observations = []
        units: list[tuple[str | None, dict[str, Any] | None]] = []
        for i, obs in sorted(body.get("observations", {}).items(), key=lambda kv: int(kv[0])):
            if not obs:
                continue
            # Same contract as the series-dimension check above: an index
            # the structure block doesn't list is a broken message, not a
            # row to drop quietly.
            if int(i) >= len(periods):
                raise ValueError(
                    f"Respuesta SDMX inconsistente: la serie {key!r} apunta a un "
                    f"período inexistente (posición {i} de {len(periods)})."
                )
            obs_attrs = _attributes(attrs.get("observation") or [], obs[1:])
            row = {"periodo": periods[int(i)], "valor": _number(obs[0])}
            # Low reliability, predicted, "2030 target"...: only when the source says so.
            for name, ids in (("estado", _STATUS_IDS), ("nota", _NOTE_IDS)):
                label = _label(_pick(obs_attrs, ids))
                if label:
                    row[name] = label
            merged = {**series_attrs, **obs_attrs}
            units.append(
                (_label(_pick(merged, _UNIT_IDS)), _multiplier(_pick(merged, _MULTIPLIER_IDS)))
            )
            observations.append(row)
        if units and all(u == units[0] for u in units):
            unit, multiplier = units[0]
        elif units:  # the unit changes inside the series: say it on each value
            unit, multiplier = "varía por observación", None
            for row, (row_unit, row_multiplier) in zip(observations, units, strict=True):
                row["unidad"], row["multiplicador"] = row_unit, row_multiplier
        else:
            unit = _label(_pick(series_attrs, _UNIT_IDS))
            multiplier = _multiplier(_pick(series_attrs, _MULTIPLIER_IDS))
        # The period list follows first appearance, not the calendar, so a
        # series can end in its oldest year unless it is sorted.
        observations.sort(key=_period_key)
        series.append(
            {
                "clave": ".".join(str(code) for _, code, _ in coded),
                "dimensiones": {
                    dim_id: {"codigo": code, "nombre": name} for dim_id, code, name in coded
                },
                "unidad": unit,
                "multiplicador": multiplier,
                "observaciones": observations,
            }
        )
    return {
        "titulo": title,
        "dimensiones": [
            {
                "posicion": i + 1,
                "id": d["id"],
                "nombre": d.get("name"),
                "valores_en_respuesta": len(d["values"]),
            }
            for i, d in enumerate(series_dims)
        ],
        "total_series": len(series),
        "series_truncadas": len(series) > max_series,
        "series": series[:max_series],
    }
