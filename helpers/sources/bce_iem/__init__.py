"""Pieces of the BCE IEM client (see helpers/sources/bce_iem_client.py).

- pages: bulletin index and bulletin page parsing (URLs, links, tables).
- legacy: pre-Oct-2016 ZIP member ids and pre-Aug-2006 frameset tables.
- series: period parsing and the wide/long/matrix series extractors.
- workbook: XLSX/XLS/frameset readers and layout-preserving previews.
- audit: SHA-256 hashing of catalog files for archive audits.

helpers/sources/bce_iem_client.py keeps the caches, locks and fetch orchestration
and re-exports every name here, so callers and tests keep using it.
"""
