"""Build the optional per-year SERCOP database get_resumen_compras can use.

Downloads one 57-141 MB file per year from the Open Contracting data registry.
Run it again to refresh a year; the server never runs it by itself.

Usage:
    uv run python scripts/build_sercop_db.py 2024 2025
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers.sources.sercop_bulk_build import main

if __name__ == "__main__":
    main()
