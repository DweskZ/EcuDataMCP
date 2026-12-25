"""benchmarks/score.py: which run it scores and where it writes the summary."""

import json

import pytest

from benchmarks import score

QUESTIONS = [q["id"] for q in score.leer(score.HERE / "questions.json")]


def _run(folder, name: str, calls: int, ids=QUESTIONS) -> None:
    rows = [{"id": q, "n_llamadas": calls, "geobloqueo": False} for q in ids]
    (folder / name).write_text(json.dumps(rows), encoding="utf-8")


def test_the_published_summary_is_reproduced(tmp_path):
    score.main(["--salida", str(tmp_path)])

    assert score.leer(tmp_path / "summary.json") == score.leer(score.HERE / "summary.json")


def test_a_prefix_scores_the_api_run_and_not_the_published_one(tmp_path):
    _run(tmp_path, "A_publicada.json", 1)
    _run(tmp_path, "api_A.json", 7)
    _run(tmp_path, "api_C.json", 9)

    score.main(["--resultados", str(tmp_path), "--prefijo", "api_", "--salida", str(tmp_path)])

    todas = score.leer(tmp_path / "api_summary.json")["todas"]
    assert {c: s["llamadas_promedio"] for c, s in todas.items()} == {"A": 7.0, "C": 9.0}
    assert "| C. " in (tmp_path / "api_summary.md").read_text(encoding="utf-8")


def test_a_partial_run_is_refused(tmp_path):
    _run(tmp_path, "A.json", 1, ids=QUESTIONS[:3])

    with pytest.raises(SystemExit, match="faltan resultados"):
        score.main(["--resultados", str(tmp_path), "--salida", str(tmp_path)])


def test_another_folder_never_overwrites_the_published_summary(tmp_path):
    _run(tmp_path, "A.json", 1)

    with pytest.raises(SystemExit, match="--salida"):
        score.main(["--resultados", str(tmp_path)])
