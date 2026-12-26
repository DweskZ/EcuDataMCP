import os
import sqlite3
import subprocess
import sys
import time

import pytest

from helpers.sources import supercias_financials


def _build_db(path) -> None:
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE ranking (anio INTEGER, expediente INTEGER, "
        "posicion_general INTEGER, id_estado_financiero INTEGER, ciiu_n1 TEXT, "
        "ciiu_n6 TEXT, ingresos_ventas REAL, activos REAL, roe REAL)"
    )
    conn.executemany(
        "INSERT INTO ranking VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (2025, 1, 10, 101, "C", "C1010.01", 1000.0, 5000.0, 0.1),
            (2024, 1, 15, 102, "C", "C1010.01", 900.0, 4800.0, 0.09),
            (2025, 2, 3, 103, "G", "G4510.01", 3000.0, 9000.0, 0.2),
            # expediente 3 has financials but no matching companias row --
            # tests the LEFT JOIN / "predates directory coverage" case.
            (2025, 3, 20, 104, "C", "C1010.01", 500.0, 2000.0, 0.05),
            # Older years, shaped like the real export: no ratios before
            # 2018, no CIIU in 2008, and unranked rows (no statement) with a
            # NULL position and zeros.
            (2010, 5, 2, 105, "C", "C1010.01", 700.0, 3000.0, None),
            (2010, 6, None, None, "G", "G4510.01", 0.0, 0.0, None),
            (2010, 7, 1, 106, "G", "G4510.01", 800.0, 3500.0, None),
            (2008, 5, 1, 107, None, None, 600.0, 2500.0, None),
        ],
    )
    # Equity of 1,000 and the profit that gives the ratio above.
    for column in ("ingresos_totales", "utilidad_an_imp", "utilidad_ejercicio", "utilidad_neta"):
        conn.execute(f"ALTER TABLE ranking ADD COLUMN {column} REAL")
        source = "ingresos_ventas" if column == "ingresos_totales" else "roe * 1000"
        conn.execute(f"UPDATE ranking SET {column} = {source}")
    conn.execute("ALTER TABLE ranking ADD COLUMN impuesto_renta REAL")
    conn.execute("ALTER TABLE ranking ADD COLUMN patrimonio REAL")
    conn.execute("UPDATE ranking SET patrimonio = 1000")
    conn.execute("CREATE TABLE companias (expediente INTEGER, ruc TEXT, nombre TEXT)")
    conn.executemany(
        "INSERT INTO companias VALUES (?, ?, ?)",
        [
            (1, "1790013731001", "ACME"),
            (2, "1790004724001", "OTRA S.A."),
        ],
    )
    conn.execute("CREATE TABLE segmentos (id_segmento INTEGER, segmento TEXT)")
    conn.execute("CREATE TABLE ciiu (ciiu TEXT, descripcion TEXT)")
    conn.execute("INSERT INTO ciiu VALUES ('C', 'Manufactura')")
    conn.execute(
        "CREATE TABLE cuartiles_sector (anio INTEGER, ciiu_n1 TEXT, "
        "indicador TEXT, n INTEGER, p25 REAL, mediana REAL, p75 REAL)"
    )
    conn.executemany(
        "INSERT INTO cuartiles_sector VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            # Absolute values, as databases built before the signed ratios have.
            (2025, "C", "roe", 40, 0.5, 0.6, 0.7),
            (2025, "C", "roe_con_signo", 40, 0.02, 0.07, 0.15),
            (2025, "C", "margen_operacional", 12, -20.0, 2.0, 70.0),
            (2024, "C", "roe_con_signo", 38, 0.01, 0.06, 0.14),
        ],
    )
    conn.execute(f"PRAGMA user_version = {supercias_financials.SCHEMA_VERSION}")
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    # The lock and state files live next to DB_PATH; keep every test away
    # from the real data/ directory (a real failed build there would put
    # these tests in backoff).
    monkeypatch.setattr(supercias_financials, "DB_PATH", tmp_path / "data" / "financials.sqlite3")
    monkeypatch.setattr(supercias_financials, "_build_started_at", None)
    # On Windows the launcher asks WMI first, and a real WMI launch here would
    # start a real build (a 356 MB download) outside pytest's control. The
    # launch path has its own tests in test_supercias_wmi_launch.py.
    monkeypatch.setattr(supercias_financials, "_spawn_via_wmi", lambda log_path: None)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "financials.sqlite3"
    _build_db(path)
    monkeypatch.setattr(supercias_financials, "DB_PATH", path)
    return path


def test_resolve_expediente_distinguishes_ruc_from_expediente():
    assert supercias_financials._resolve_expediente("123") == 123
    assert supercias_financials._resolve_expediente("1790013731001") is None
    assert supercias_financials._resolve_expediente("990004196001") is None
    assert supercias_financials._resolve_expediente("") is None
    assert supercias_financials._resolve_expediente("abc") is None


@pytest.fixture
def no_real_build(monkeypatch):
    """Stub the background build launcher so these tests never spawn the
    real script (network download) just for hitting a missing/stale DB."""
    calls: list[None] = []
    monkeypatch.setattr(
        supercias_financials, "_trigger_background_build", lambda: calls.append(None)
    )
    return calls


def test_check_db_fresh_missing_file(tmp_path, no_real_build):
    missing = tmp_path / "does_not_exist.sqlite3"
    with pytest.raises(supercias_financials.FinancialsDbUnavailable, match="no existe"):
        supercias_financials._check_db_fresh(missing)
    assert no_real_build == [None]


def test_check_db_fresh_serves_stale_file_and_refreshes(tmp_path, no_real_build):
    # A stale DB is still the latest valid build: serve it (flagged) while a
    # refresh runs, instead of turning a Supercías outage into a tool outage.
    path = tmp_path / "old.sqlite3"
    _build_db(path)
    old_time = time.time() - 8 * 24 * 3600
    os.utime(path, (old_time, old_time))

    assert supercias_financials._check_db_fresh(path) is True
    assert no_real_build == [None]
    status = supercias_financials.financials_status(path)
    assert status["disponible"] is True
    assert status["desactualizada"] is True
    assert status["anios"] == [2008, 2025]
    assert status["anios_disponibles"] == [2008, 2010, 2024, 2025]


class _RunningProcess:
    pid = 4242

    def poll(self):
        return None


def test_trigger_background_build_backs_off_after_failure(monkeypatch):
    popen_calls: list[list[str]] = []
    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(
        supercias_financials.subprocess,
        "Popen",
        lambda args, **kw: popen_calls.append(args) or _RunningProcess(),
    )
    supercias_financials.write_build_state(
        {
            "fallos_consecutivos": 1,
            "ultimo_intento_ts": time.time() - 60,
            "ultimo_error": "ConnectError: boom",
        }
    )

    supercias_financials._trigger_background_build()
    assert popen_calls == []

    # Once the 1-hour backoff for a single failure has elapsed, retry.
    supercias_financials.write_build_state(
        {"fallos_consecutivos": 1, "ultimo_intento_ts": time.time() - 3700}
    )
    supercias_financials._trigger_background_build()
    assert len(popen_calls) == 1


def test_trigger_background_build_skips_while_lock_held(monkeypatch):
    popen_calls: list[list[str]] = []
    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(
        supercias_financials.subprocess,
        "Popen",
        lambda args, **kw: popen_calls.append(args) or _RunningProcess(),
    )
    lock = supercias_financials.lock_path()
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(str(os.getpid()))  # a live build

    supercias_financials._trigger_background_build()
    assert popen_calls == []

    # An abandoned lock (older than the build timeout) no longer blocks, once
    # the wait after the failure it stands for has passed too.
    old = time.time() - supercias_financials._RETRY_BACKOFF_SECONDS[0] - 60
    os.utime(lock, (old, old))
    supercias_financials._trigger_background_build()
    assert len(popen_calls) == 1


def test_build_in_progress_kills_hung_build(monkeypatch):
    killed: list[bool] = []
    waited: list[float | None] = []

    class _HungProcess:
        pid = 4242

        def poll(self):
            return None

        def kill(self):
            killed.append(True)

        def wait(self, timeout=None):
            # kill() alone leaves a zombie on POSIX; the child must be reaped.
            waited.append(timeout)

    # On Windows the kill runs `taskkill /PID <pid>`; the fake PID 4242 could be
    # a real process on the machine running the tests, so never let it run.
    monkeypatch.setattr(supercias_financials.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(supercias_financials, "_build_process", _HungProcess())
    monkeypatch.setattr(
        supercias_financials,
        "_build_started_at",
        time.time() - supercias_financials.BUILD_TIMEOUT_SECONDS - 1,
    )

    assert supercias_financials._build_in_progress() is False
    assert killed == [True]
    assert waited == [5]
    assert supercias_financials._build_process is None
    assert "tiempo máximo" in supercias_financials.read_build_state()["ultimo_error"]
    assert supercias_financials._in_backoff(supercias_financials.read_build_state())


class _FakeBuild:
    """Stands in for a build Popen; the PID is never signalled for real."""

    pid = 4242

    def __init__(self) -> None:
        self.killed = False

    def kill(self) -> None:
        self.killed = True


def test_kill_build_takes_the_whole_tree_on_windows(monkeypatch):
    calls: list[tuple[list[str], dict]] = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(supercias_financials.sys, "platform", "win32")
    monkeypatch.setattr(supercias_financials.subprocess, "run", fake_run)
    build = _FakeBuild()

    supercias_financials._kill_build(build)

    # /T: the venv launcher's child (the real build) dies with it; /F: no prompt.
    assert [args for args, _ in calls] == [["taskkill", "/PID", "4242", "/T", "/F"]]
    assert calls[0][1]["check"] is False
    assert build.killed


def test_kill_build_still_kills_when_taskkill_fails(monkeypatch, caplog):
    def broken_run(args, **kwargs):
        raise OSError("taskkill not found")

    monkeypatch.setattr(supercias_financials.sys, "platform", "win32")
    monkeypatch.setattr(supercias_financials.subprocess, "run", broken_run)
    build = _FakeBuild()

    with caplog.at_level("WARNING", logger=supercias_financials.logger.name):
        supercias_financials._kill_build(build)

    assert build.killed
    assert "taskkill" in caplog.text


def test_kill_build_does_not_use_taskkill_off_windows(monkeypatch):
    def forbidden_run(args, **kwargs):
        raise AssertionError("taskkill is Windows-only")

    monkeypatch.setattr(supercias_financials.sys, "platform", "linux")
    monkeypatch.setattr(supercias_financials.subprocess, "run", forbidden_run)
    build = _FakeBuild()

    supercias_financials._kill_build(build)

    assert build.killed


@pytest.mark.skipif(sys.platform != "win32", reason="the launcher-plus-child tree is Windows-only")
def test_kill_build_ends_a_real_process_tree_on_windows():
    parent_code = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
        "print(child.pid, flush=True)\n"
        "time.sleep(120)\n"
    )
    parent = subprocess.Popen(
        [sys.executable, "-c", parent_code], stdout=subprocess.PIPE, text=True
    )
    child_pid = int(parent.stdout.readline())
    try:
        assert supercias_financials._pid_alive(child_pid)

        supercias_financials._kill_build(parent)
        parent.wait(timeout=10)

        deadline = time.time() + 10
        while supercias_financials._pid_alive(child_pid) and time.time() < deadline:
            time.sleep(0.1)
        assert not supercias_financials._pid_alive(child_pid)
    finally:
        parent.stdout.close()
        if supercias_financials._pid_alive(child_pid):
            subprocess.run(
                ["taskkill", "/PID", str(child_pid), "/F"],
                capture_output=True,
                check=False,
            )


def test_missing_db_message_reports_last_failure(tmp_path, no_real_build):
    supercias_financials.write_build_state(
        {
            "fallos_consecutivos": 2,
            "ultimo_intento_ts": time.time(),
            "ultimo_intento": "2026-09-25T00:00:00+00:00",
            "ultimo_error": "ConnectError: Supercías caído",
        }
    )
    with pytest.raises(supercias_financials.FinancialsDbUnavailable, match="Supercías caído"):
        supercias_financials._check_db_fresh(tmp_path / "missing.sqlite3")


def test_financials_status_missing_db(tmp_path):
    status = supercias_financials.financials_status(tmp_path / "missing.sqlite3")
    assert status["disponible"] is False
    assert status["anios"] is None


def test_trigger_background_build_spawns_once_while_running(monkeypatch):
    popen_calls: list[list[str]] = []

    class _FakeProcess:
        def __init__(self):
            self.pid = 4242

        def poll(self):
            return None  # still running

    def fake_popen(args, **kwargs):
        popen_calls.append(args)
        return _FakeProcess()

    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(supercias_financials.subprocess, "Popen", fake_popen)

    supercias_financials._trigger_background_build()
    supercias_financials._trigger_background_build()

    assert len(popen_calls) == 1
    assert popen_calls[0][0] == sys.executable
    assert popen_calls[0][1:] == ["-m", "helpers.sources.supercias_financials_build"]


def test_trigger_background_build_spawns_again_once_previous_finished(monkeypatch):
    popen_calls: list[list[str]] = []

    class _FakeProcess:
        def __init__(self, exit_code):
            self.pid = 4242
            self._exit_code = exit_code

        def poll(self):
            return self._exit_code

    processes = [_FakeProcess(None), _FakeProcess(0)]

    def fake_popen(args, **kwargs):
        popen_calls.append(args)
        return processes[len(popen_calls) - 1]

    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(supercias_financials.subprocess, "Popen", fake_popen)

    supercias_financials._trigger_background_build()
    processes[0]._exit_code = 0  # first build finished
    supercias_financials._trigger_background_build()

    assert len(popen_calls) == 2


def test_ensure_financials_db_fresh_swallows_missing_db(tmp_path, monkeypatch):
    monkeypatch.setattr(supercias_financials, "DB_PATH", tmp_path / "missing.sqlite3")
    triggered: list[None] = []
    monkeypatch.setattr(
        supercias_financials, "_trigger_background_build", lambda: triggered.append(None)
    )

    supercias_financials.ensure_financials_db_fresh()  # must not raise

    assert triggered == [None]


async def test_get_financials_by_expediente(db_path):
    result = await supercias_financials.get_financials("1")

    assert result["expediente"] == 1
    assert result["nombre"] == "ACME"
    assert result["ruc"] == "1790013731001"
    assert [y["anio"] for y in result["years"]] == [2025, 2024]


async def test_get_financials_by_expediente_not_in_companias(db_path):
    # Financial data must still come back even if the company is missing
    # from the companias table (bi_ranking.csv and bi_compania.csv aren't
    # guaranteed to be in perfect lockstep) -- only nombre/ruc is best-effort.
    result = await supercias_financials.get_financials("3")

    assert result["expediente"] == 3
    assert result["nombre"] is None
    assert result["ruc"] is None
    assert [y["anio"] for y in result["years"]] == [2025]


async def test_get_financials_by_ruc(db_path):
    result = await supercias_financials.get_financials("1790004724001")

    assert result["expediente"] == 2
    assert result["nombre"] == "OTRA S.A."
    assert len(result["years"]) == 1


async def test_get_financials_ambiguous_ruc_returns_candidates(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO companias VALUES (4, '1790004724001', 'OTRA DUP')")
    conn.commit()
    conn.close()

    result = await supercias_financials.get_financials("1790004724001")

    assert result["error"] == "ambiguous"
    assert [c["expediente"] for c in result["candidatos"]] == [2, 4]


async def test_search_ranking_defaults_to_latest_year(db_path):
    result = await supercias_financials.search_ranking()
    assert result["anio"] == 2025
    assert {c["anio"] for c in result["companias"]} == {2025}


async def test_get_financials_ruc_not_found(db_path):
    result = await supercias_financials.get_financials("0000000000000")

    assert result["error"] == "not_found"
    assert result["years"] == []


async def test_search_ranking_filters_and_sorts(db_path):
    result = await supercias_financials.search_ranking(anio=2025)
    assert result["total"] == 3
    # Sorted ascending by posicion_general by default.
    assert [c["expediente"] for c in result["companias"]] == [2, 1, 3]


async def test_search_ranking_includes_company_name_and_ruc(db_path):
    result = await supercias_financials.search_ranking(anio=2025, ciiu_n1="c")
    by_expediente = {c["expediente"]: c for c in result["companias"]}

    assert by_expediente[1]["nombre"] == "ACME"
    assert by_expediente[1]["ruc"] == "1790013731001"
    # expediente 3 has no companias row -- LEFT JOIN must still return the
    # ranking row, with nombre/ruc as None, not drop it.
    assert by_expediente[3]["nombre"] is None
    assert by_expediente[3]["ruc"] is None


async def test_search_ranking_filters_by_ciiu(db_path):
    result = await supercias_financials.search_ranking(anio=2025, ciiu_n1="g")
    assert result["total"] == 1
    assert result["companias"][0]["expediente"] == 2


async def test_search_ranking_rejects_unknown_order_by(db_path):
    with pytest.raises(ValueError, match="order_by inválido"):
        await supercias_financials.search_ranking(anio=2025, order_by="DROP TABLE ranking;--")


async def test_search_ranking_descending_sorts_highest_first(db_path):
    result = await supercias_financials.search_ranking(
        anio=2025, order_by="posicion_general", descending=True
    )
    positions = [c["posicion_general"] for c in result["companias"]]
    assert positions == sorted(positions, reverse=True)


async def test_get_sector_benchmark(db_path):
    benchmark = await supercias_financials.get_sector_benchmark(2025, "c")
    assert benchmark is not None
    assert benchmark["descripcion"] == "Manufactura"
    assert "roe" not in benchmark["indicadores"]
    assert benchmark["indicadores"]["roe_con_signo"] == {
        "n": 40,
        "p25": 0.02,
        "mediana": 0.07,
        "p75": 0.15,
    }
    assert "margen_operacional" in benchmark["nota"]

    missing = await supercias_financials.get_sector_benchmark(2025, "z")
    assert missing is None


def test_check_db_fresh_rebuilds_outdated_schema_version(tmp_path, no_real_build):
    path = tmp_path / "old_schema.sqlite3"
    _build_db(path)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()
    with pytest.raises(supercias_financials.FinancialsDbUnavailable, match="esquema"):
        supercias_financials._check_db_fresh(path)
    assert no_real_build == [None]


def test_trigger_background_build_never_inherits_stdio(monkeypatch, tmp_path):
    # Under the stdio transport, stdout is the JSON-RPC stream: the build's
    # print() output must not reach it or the client drops the connection.
    popen_kwargs: list[dict] = []

    class _FakeProcess:
        pid = 4242

        def poll(self):
            return None

    def fake_popen(args, **kwargs):
        popen_kwargs.append(kwargs)
        return _FakeProcess()

    monkeypatch.setattr(supercias_financials, "DB_PATH", tmp_path / "db.sqlite3")
    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(supercias_financials.subprocess, "Popen", fake_popen)

    supercias_financials._trigger_background_build()

    kwargs = popen_kwargs[0]
    assert kwargs["stdin"] is supercias_financials.subprocess.DEVNULL
    assert kwargs["stdout"] not in (None, sys.stdout)
    assert kwargs["stderr"] is supercias_financials.subprocess.STDOUT
    assert (tmp_path / "supercias_build.log").exists()


def test_data_dir_env_override(monkeypatch, tmp_path):
    from helpers.paths import data_dir

    monkeypatch.setenv("ECUADOR_MCP_DATA_DIR", str(tmp_path))
    assert data_dir() == tmp_path


def test_data_dir_outside_checkout_is_per_user(monkeypatch, tmp_path):
    from helpers import paths

    monkeypatch.delenv("ECUADOR_MCP_DATA_DIR", raising=False)
    monkeypatch.setattr(paths, "_ROOT", tmp_path / "site-packages")
    assert paths.data_dir().name == "ecuador-mcp"
    assert "site-packages" not in paths.data_dir().parts


def test_stdio_startup_leaves_the_financials_build_to_the_first_query(monkeypatch):
    import main

    calls = []
    monkeypatch.setattr(main, "ensure_financials_db_fresh", lambda: calls.append("ensure"))
    monkeypatch.setattr(main.mcp, "run", lambda transport: calls.append(transport))
    main.main(["--transport", "stdio"])
    assert calls == ["stdio"]


def test_http_startup_still_starts_the_financials_build(monkeypatch):
    import uvicorn

    import main

    calls = []
    monkeypatch.setattr(main, "ensure_financials_db_fresh", lambda: calls.append("ensure"))
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append("uvicorn"))
    main.main(["--transport", "http", "--host", "127.0.0.1"])
    assert calls == ["ensure", "uvicorn"]


def test_trigger_background_build_truncates_previous_log(monkeypatch, tmp_path):
    # The log used to be opened in append mode and never rotated; each build
    # now starts it fresh so it only holds the run worth diagnosing.
    log_path = tmp_path / "supercias_build.log"
    log_path.write_bytes(b"salida de un build anterior\n")

    class _FakeProcess:
        pid = 4242

        def poll(self):
            return None

    monkeypatch.setattr(supercias_financials, "DB_PATH", tmp_path / "db.sqlite3")
    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(
        supercias_financials.subprocess, "Popen", lambda args, **kwargs: _FakeProcess()
    )

    supercias_financials._trigger_background_build()

    assert log_path.read_bytes() == b""


def test_financials_status_reports_running_build_under_lock(monkeypatch, tmp_path):
    class _Running:
        pid = 4242

        def poll(self):
            return None

    monkeypatch.setattr(supercias_financials, "_build_process", _Running())
    monkeypatch.setattr(supercias_financials, "_build_started_at", time.time())

    status = supercias_financials.financials_status(tmp_path / "missing.sqlite3")

    assert status["construccion_en_curso"] is True
    assert not supercias_financials._build_lock.locked()


def test_data_dir_relative_override_is_resolved_against_cwd(monkeypatch, tmp_path):
    # The build subprocess runs with cwd=_PACKAGE_ROOT; a relative override
    # left unresolved would point the server and the build at two folders.
    from helpers.paths import data_dir

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECUADOR_MCP_DATA_DIR", "datos_rel")

    assert data_dir().is_absolute()
    assert data_dir() == (tmp_path / "datos_rel").resolve()


def test_format_years_collapses_runs():
    assert supercias_financials.format_years([2008, 2009, 2010, 2012, 2013]) == (
        "2008-2010, 2012-2013"
    )
    assert supercias_financials.format_years([2025]) == "2025"
    assert supercias_financials.format_years([]) == "ninguno"


def test_check_db_fresh_serves_previous_schema_while_rebuilding(tmp_path, no_real_build):
    # A version-2 DB (last five years only) has the same tables: keep serving
    # it, flagged, while the full-history rebuild runs.
    path = tmp_path / "v2.sqlite3"
    _build_db(path)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    assert supercias_financials._check_db_fresh(path) is True
    assert no_real_build == [None]
    status = supercias_financials.financials_status(path)
    assert status["disponible"] is True
    assert status["actualizacion_pendiente"] is True
    warning = supercias_financials.stale_warning_lines({"metadatos": {"base_local": status}})
    assert "histórico completo" in warning[0]


async def test_search_ranking_older_year(db_path):
    result = await supercias_financials.search_ranking(anio=2010)

    assert result["anio"] == 2010
    assert result["total"] == 3
    # The unranked company (NULL position) comes last, not first.
    assert [c["expediente"] for c in result["companias"]] == [7, 5, 6]
    assert "ratios" in result["notas"][0]


async def test_search_ranking_recent_year_has_no_coverage_note(db_path):
    result = await supercias_financials.search_ranking(anio=2025)
    assert result["notas"] == [supercias_financials.calidad.UNSIGNED_RATIOS_NOTE]


async def test_search_ranking_unloaded_year_lists_available_years(db_path, no_real_build):
    with pytest.raises(supercias_financials.YearNotLoaded) as exc:
        await supercias_financials.search_ranking(anio=2005)

    message = str(exc.value)
    assert "2005" in message
    assert "2008, 2010, 2024-2025" in message
    assert "reconstruyendo" not in message


async def test_unloaded_year_on_previous_schema_says_rebuild_is_coming(db_path, no_real_build):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    with pytest.raises(supercias_financials.YearNotLoaded, match="vuelve a intentar"):
        await supercias_financials.search_ranking(anio=2005)


async def test_search_ranking_rejects_ratio_order_before_2018(db_path):
    with pytest.raises(ValueError, match="desde 2018"):
        await supercias_financials.search_ranking(anio=2010, order_by="roe")


async def test_search_ranking_rejects_ciiu_filter_without_ciiu(db_path):
    with pytest.raises(ValueError, match="desde 2009"):
        await supercias_financials.search_ranking(anio=2008, ciiu_n1="C")


async def test_get_financials_returns_full_history(db_path):
    result = await supercias_financials.get_financials("5")
    assert [y["anio"] for y in result["years"]] == [2010, 2008]


async def test_get_financials_year_range(db_path):
    result = await supercias_financials.get_financials("1", desde=2025)
    assert [y["anio"] for y in result["years"]] == [2025]

    result = await supercias_financials.get_financials("5", desde=2009, hasta=2024)
    assert [y["anio"] for y in result["years"]] == [2010]


async def test_get_financials_unloaded_year_lists_available_years(db_path):
    with pytest.raises(supercias_financials.YearNotLoaded, match="2008, 2010, 2024-2025"):
        await supercias_financials.get_financials("1", anio=2015)
    with pytest.raises(supercias_financials.YearNotLoaded, match="Ningún año"):
        await supercias_financials.get_financials("1", desde=2000, hasta=2005)


async def test_get_financials_rejects_conflicting_year_filters(db_path):
    with pytest.raises(ValueError, match="no ambos"):
        await supercias_financials.get_financials("1", anio=2025, desde=2024)
    with pytest.raises(ValueError, match="posterior"):
        await supercias_financials.get_financials("1", desde=2025, hasta=2024)


def _tool(name):
    from mcp.server.mcpserver import MCPServer

    from tools.get_financials import register_get_financials_tool
    from tools.search_ranking import register_search_ranking_tool

    mcp = MCPServer("test")
    register_get_financials_tool(mcp)
    register_search_ranking_tool(mcp)
    return mcp._tool_manager.get_tool(name).fn


async def test_search_ranking_tool_text_marks_unranked_rows_and_notes(db_path):
    result = await _tool("search_ranking")(anio=2010)
    text = result.content[0].text

    assert "Nota: Para 2010 Supercías no publica ratios" in text
    assert "sin posición" in text


async def test_get_financials_tool_flags_year_without_statement(db_path):
    result = await _tool("get_financials")(expediente_or_ruc="6")
    text = result.content[0].text
    assert "Sin estado financiero presentado ese año." in text
    # The source fills those rows with 0; they are not figures.
    assert "Ingresos por ventas" not in text
    assert result.structured_content["years"][0]["activos"] is None


async def test_ranking_keeps_rows_without_statement_last_and_null(db_path):
    result = await supercias_financials.search_ranking(anio=2010, order_by="ingresos_ventas")

    assert [(c["expediente"], c["ingresos_ventas"]) for c in result["companias"]] == [
        (5, 700.0),
        (7, 800.0),
        (6, None),
    ]


@pytest.mark.parametrize("value", ["99999", "990004196001", "1790013731", "9" * 30])
async def test_unknown_id_is_not_found_instead_of_a_company_without_data(db_path, value):
    from mcp.server.mcpserver.exceptions import ToolError

    with pytest.raises(ToolError, match=f"no se encontró ninguna compañía con '{value}'"):
        await _tool("get_financials")(expediente_or_ruc=value)


async def test_ruc_without_its_leading_zero_is_resolved(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO companias VALUES (3, '0990004196001', 'FAVORITA')")
    conn.commit()
    conn.close()

    result = await supercias_financials.get_financials("990004196001")

    assert (result["expediente"], result["ruc"]) == (3, "0990004196001")


async def test_ranking_text_numbers_from_offset_and_shows_the_sorted_column(db_path):
    result = await _tool("search_ranking")(
        anio=2025, order_by="id_estado_financiero", descending=True, offset=1, limit=1
    )
    text = result.content[0].text

    assert "Orden: id_estado_financiero (mayor a menor)" in text
    assert "\n2. OTRA S.A." in text
    assert "   id_estado_financiero: 103" in text


@pytest.mark.parametrize("ciiu", ["C10", "W", "Manufactura"])
async def test_ranking_rejects_a_ciiu_that_is_not_a_section_letter(db_path, ciiu):
    with pytest.raises(ValueError, match="Disponibles: C, G"):
        await supercias_financials.search_ranking(anio=2025, ciiu_n1=ciiu)


def test_metadata_does_not_present_the_build_time_as_publication_date(db_path):
    metadatos = supercias_financials.with_financials_metadata({})["metadatos"]

    assert metadatos["fecha_publicacion"] is None
    assert metadatos["base_local"]["construida_en"]


async def test_year_errors_become_tool_errors(db_path):
    from mcp.server.mcpserver.exceptions import ToolError

    with pytest.raises(ToolError, match="Años disponibles: 2008, 2010, 2024-2025"):
        await _tool("get_financials")(expediente_or_ruc="1", anio=2015)
    with pytest.raises(ToolError, match="Años disponibles"):
        await _tool("search_ranking")(anio=1999)


def test_lock_with_dead_pid_is_not_held(monkeypatch):
    # A killed build leaves its lock behind; once its PID is gone the lock
    # no longer counts as a running build, but as a failed one: retrying at
    # once would loop forever where the build runs out of memory.
    popen_calls: list[list[str]] = []
    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(
        supercias_financials.subprocess,
        "Popen",
        lambda args, **kw: popen_calls.append(args) or _RunningProcess(),
    )
    lock = supercias_financials.lock_path()
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("999999")
    started = time.time() - 300
    os.utime(lock, (started, started))
    monkeypatch.setattr(supercias_financials, "_pid_alive", lambda pid: pid != 999999)

    assert supercias_financials.lock_is_stale() is True
    assert supercias_financials.financials_status()["construccion_en_curso"] is False
    supercias_financials._trigger_background_build()
    supercias_financials._trigger_background_build()
    assert popen_calls == []
    state = supercias_financials.read_build_state()
    assert state["fallos_consecutivos"] == 1  # counted once
    assert "se detuvo sin terminar" in state["ultimo_error"]

    old = time.time() - 3700
    os.utime(lock, (old, old))
    supercias_financials.write_build_state({**state, "ultimo_intento_ts": old})
    supercias_financials._trigger_background_build()
    assert len(popen_calls) == 1


def test_lock_of_another_host_is_held_until_it_expires(monkeypatch):
    # Containers sharing the volume can't see each other's processes.
    monkeypatch.setattr(supercias_financials, "_pid_alive", lambda pid: False)
    lock = supercias_financials.lock_path()
    lock.parent.mkdir(parents=True, exist_ok=True)

    lock.write_text("31 otro-contenedor")
    assert supercias_financials._lock_is_held() is True
    old = time.time() - supercias_financials.BUILD_TIMEOUT_SECONDS - 60
    os.utime(lock, (old, old))
    assert supercias_financials._lock_is_held() is False

    lock.write_text(supercias_financials.lock_owner_id())
    assert supercias_financials._lock_is_held() is False  # same host, dead PID


def test_killed_build_is_recorded_and_backs_off(monkeypatch):
    launches: list[subprocess.Popen] = []

    def spawn(log_file):
        launches.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]))
        return launches[-1]

    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(supercias_financials, "_spawn_build", spawn)

    supercias_financials._trigger_background_build()
    launches[0].kill()  # as the kernel does when memory runs out
    launches[0].wait()
    for _ in range(3):
        supercias_financials._trigger_background_build()

    assert len(launches) == 1
    state = supercias_financials.read_build_state()
    assert state["fallos_consecutivos"] == 1
    assert "falta de memoria" in state["ultimo_error"]


def test_failure_the_build_recorded_itself_is_not_counted_twice(monkeypatch):
    class _Failed(_RunningProcess):
        def poll(self):
            return 1

    monkeypatch.setattr(supercias_financials, "_build_process", _Failed())
    monkeypatch.setattr(supercias_financials, "_build_started_at", time.time() - 100)
    supercias_financials.write_build_state(
        {
            "fallos_consecutivos": 1,
            "ultimo_intento_ts": time.time() - 99,
            "ultimo_error": "ConnectError: boom",
        }
    )

    assert supercias_financials._build_in_progress() is False
    state = supercias_financials.read_build_state()
    assert (state["fallos_consecutivos"], state["ultimo_error"]) == (1, "ConnectError: boom")


def test_maintenance_profile_does_not_build(tmp_path, monkeypatch, no_real_build):
    monkeypatch.setenv("MCP_PROFILE", "maintenance")
    supercias_financials.ensure_financials_db_fresh()
    assert no_real_build == []

    monkeypatch.setenv("MCP_PROFILE", "public")
    supercias_financials.ensure_financials_db_fresh()
    assert no_real_build == [None]


def test_lock_without_pid_yet_is_held():
    # The lock file is created first and its PID written right after.
    lock = supercias_financials.lock_path()
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("")
    assert supercias_financials._lock_is_held() is True


def test_pid_alive_detects_finished_process():
    import subprocess

    finished = subprocess.Popen([sys.executable, "-c", "pass"])
    finished.wait()
    assert supercias_financials._pid_alive(os.getpid()) is True
    assert supercias_financials._pid_alive(finished.pid) is False


def _capture_popen(monkeypatch, refuse_breakaway=False):
    calls: list[dict] = []

    def fake_popen(args, **kwargs):
        calls.append(kwargs)
        flags = kwargs.get("creationflags", 0)
        if refuse_breakaway and flags & supercias_financials._WINDOWS_BREAKAWAY_FLAG:
            raise PermissionError(13, "Access is denied")
        return _RunningProcess()

    monkeypatch.setattr(supercias_financials, "_build_process", None)
    monkeypatch.setattr(supercias_financials.subprocess, "Popen", fake_popen)
    return calls


def test_build_launch_is_detached_on_windows(monkeypatch):
    calls = _capture_popen(monkeypatch)
    monkeypatch.setattr(supercias_financials.sys, "platform", "win32")

    supercias_financials._trigger_background_build()

    flags = calls[0]["creationflags"]
    assert flags & 0x00000008  # DETACHED_PROCESS
    assert flags & 0x00000200  # CREATE_NEW_PROCESS_GROUP
    assert flags & 0x01000000  # CREATE_BREAKAWAY_FROM_JOB
    assert calls[0]["stdin"] is supercias_financials.subprocess.DEVNULL


def test_build_launch_falls_back_when_job_forbids_breakaway(monkeypatch):
    calls = _capture_popen(monkeypatch, refuse_breakaway=True)
    monkeypatch.setattr(supercias_financials.sys, "platform", "win32")

    supercias_financials._trigger_background_build()

    assert len(calls) == 2
    assert not calls[1]["creationflags"] & 0x01000000
    assert calls[1]["creationflags"] & 0x00000008
    assert supercias_financials._build_process is not None


def test_build_launch_starts_own_session_on_posix(monkeypatch):
    calls = _capture_popen(monkeypatch)
    monkeypatch.setattr(supercias_financials.sys, "platform", "linux")

    supercias_financials._trigger_background_build()

    assert calls[0]["start_new_session"] is True
    assert "creationflags" not in calls[0]


async def test_get_financials_includes_sector_quartiles(db_path):
    result = await supercias_financials.get_financials("1")

    by_year = {y["anio"]: y for y in result["years"]}
    assert by_year[2025]["cuartiles_sector"] == {
        "roe_con_signo": {"n": 40, "p25": 0.02, "mediana": 0.07, "p75": 0.15}
    }
    assert by_year[2024]["cuartiles_sector"]["roe_con_signo"]["mediana"] == 0.06


async def test_get_financials_tool_text_shows_sector_quartiles(db_path):
    result = await _tool("get_financials")(expediente_or_ruc="1", anio=2025)
    assert "ROE con signo: 0.1 (sector C: p25 0.02 · mediana 0.07 · p75 0.15, n=40)" in (
        result.content[0].text
    )


async def test_search_ranking_with_sector_returns_quartiles(db_path):
    result = await supercias_financials.search_ranking(anio=2025, ciiu_n1="C")
    assert result["cuartiles_sector"]["roe_con_signo"]["mediana"] == 0.07
    assert "roe" not in result["cuartiles_sector"]

    text = (await _tool("search_ranking")(anio=2025, ciiu_n1="C")).content[0].text
    assert "Sector — ROE con signo: p25 0.02 · mediana 0.07 · p75 0.15 (n=40)" in text


async def test_search_ranking_flags_unreliable_ratio(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("ALTER TABLE ranking ADD COLUMN margen_operacional REAL")
    conn.execute("UPDATE ranking SET margen_operacional = 2.5 WHERE anio = 2025")
    conn.commit()
    conn.close()

    result = await supercias_financials.search_ranking(anio=2025, order_by="roe")
    assert supercias_financials.UNRELIABLE_RATIOS_NOTE not in result["notas"]
    result = await supercias_financials.search_ranking(anio=2025, order_by="margen_operacional")
    assert supercias_financials.UNRELIABLE_RATIOS_NOTE in result["notas"]


async def test_previous_schema_without_quartiles_still_serves(tmp_path, monkeypatch, no_real_build):
    # A version-3 DB (zeros, no cuartiles_sector) keeps answering while the
    # version-4 rebuild runs; only the sector comparison is missing.
    path = tmp_path / "v3.sqlite3"
    _build_db(path)
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE cuartiles_sector")
    conn.execute("PRAGMA user_version = 3")
    conn.commit()
    conn.close()
    monkeypatch.setattr(supercias_financials, "DB_PATH", path)

    result = await supercias_financials.get_financials("1")
    assert result["years"]
    assert all("cuartiles_sector" not in y for y in result["years"])
    assert await supercias_financials.get_sector_benchmark(2025, "C") is None
    assert no_real_build
    status = supercias_financials.financials_status(path)
    assert status["actualizacion_pendiente"] is True
