"""Shared pieces of the Fundación Ciudadanía y Desarrollo (FCD) observatories.

observatoriolegislativo.ec and ojoalconcejo.org are WordPress sites built by
the same developer: each has public "Descargar CSV" buttons that call
`wp-admin/admin-ajax.php?action=<name>` and get a CSV generated on the server.
Both robots.txt allow admin-ajax.php (checked 2026-12-15).

Those CSVs are malformed in the same way: every cell is UTF-16LE without a
BOM, but the commas, quotes and line breaks between cells are single bytes, so
the file decodes as neither UTF-16 nor UTF-8. Every character checked on
2026-12-15 (405 votes, 151 legislators, 383 municipal projects) was in
Latin-1, so each cell is Latin-1 with a NUL after every character: dropping
the NULs recovers the text.
"""

from __future__ import annotations

import csv
import io


def decode_csv(content: bytes, columna: str = "") -> list[dict[str, str]]:
    """Rows of an FCD export as dicts, cells stripped.

    A file without NUL bytes (if FCD fixes the export) is read as UTF-8. With
    `columna`, content whose header lacks that column (a maintenance page
    answered with 200) raises; a header without rows, or no content at all, is
    an empty export.
    """
    if b"\x00" in content:
        text = content.decode("latin-1").replace("\x00", "")
    else:
        text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if columna and text.strip() and columna not in [c.strip() for c in reader.fieldnames or []]:
        raise ValueError(
            "El sitio de FCD no respondió el CSV esperado (¿mantenimiento o cambio de formato?)."
        )
    return [
        {(k or "").strip(): (v or "").strip() for k, v in row.items() if k is not None}
        for row in reader
    ]
