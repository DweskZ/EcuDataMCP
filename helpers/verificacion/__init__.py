"""Checks the figures of a draft answer against the source (tool check_answer).

A figure is cited with the tool call that gave it. The call runs again and:

- ``observaciones`` turns whatever the tool returned (a series, a table, the
  text of a PDF) into numbers with their period, labels and unit;
- ``periodos`` and ``cifras`` read the periods and numbers people write
  ("2026-I", "noviembre 2026", "1.234,5", "37.152 millones");
- ``comparar`` says whether the cited figure is the published one.

A figure that cannot be tied to one published number is reported as not
checked, never as confirmed.
"""
