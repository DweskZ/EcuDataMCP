"""Compatibility facade over the modules csv_reader.py was split into.

The code lives in:

- helpers/download.py: HTTP downloads (download_bytes, post_json_bytes,
  sniff_content_type), the TLS client factories and the size caps.
- helpers/tabular.py: CSV/JSON/XLS/XLSX/XLSB/ODS parsing and the .zip/.tar.gz
  previews.
- helpers/remote_zip.py: remote .zip archives read over HTTP Range
  (list_zip_contents, read_zip_member, locate_zip_member, iter_zip_member).
- helpers/table_format.py: report-table tidying and format_table.

Every name those modules define or import is re-exported here, so
`from helpers.csv_reader import X` and `csv_reader.X` keep working. Setting
an attribute on this module (what tests do with monkeypatch.setattr) also
sets it on each part module that holds that name, so a patched cap or
function reaches the code that reads it, as it did when this was one file.
"""

import sys
import types
from typing import TYPE_CHECKING, Any

from helpers import download, remote_zip, table_format, tabular

if TYPE_CHECKING:
    # The loop below is invisible to a type checker; without this every use of
    # the facade is an error or an untyped value.
    from helpers.download import *
    from helpers.remote_zip import *
    from helpers.remote_zip import _fetch_range  # noqa: F401
    from helpers.table_format import *
    from helpers.tabular import *
    from helpers.tabular import _EU_DECIMAL_RE, _convert_eu_decimal, _decode_text  # noqa: F401

_PARTS: tuple[types.ModuleType, ...] = (download, tabular, remote_zip, table_format)

for _part in _PARTS:
    for _name, _value in vars(_part).items():
        if not (_name.startswith("__") and _name.endswith("__")):
            globals()[_name] = _value


class _FacadeModule(types.ModuleType):
    def __setattr__(self, name: str, value: Any) -> None:
        super().__setattr__(name, value)
        for part in _PARTS:
            if name in vars(part):
                setattr(part, name, value)


sys.modules[__name__].__class__ = _FacadeModule
