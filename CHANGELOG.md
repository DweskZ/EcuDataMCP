# Changelog

## Unreleased

- `get_estadistica_electrica`: ARCONEL 2012, 2015, 2016 and 2017 besides 2024, and 1999-2009
  billing as `facturacion_historica` (2016). Damaged or mislabelled files carry an
  `ADVERTENCIA` note and values are not altered; 2013 and 2014 are refused as copies of
  2012. `Total` rows are no longer returned as data (#192).
- `search_archivos(fuente="snai")` also lists the PND and ODS 16.3.2 indicator files; dead
  `.rar` links are replaced by the SNAI's own ZIP copies.
- `query_sut_indicador`, `get_sut_indicador_schema`, `list_catalogo`: new `fuente="pnd"`, the
  SNI viewer of the National Development Plan 2024-2025.
- `get_ficha_canton`: night lights with every column, and monthly figures 2012-2025 with
  `anio_mensual`.
- `get_cepalstat_indicador`: `desde`/`hasta`, with full history in comparisons.
- `aggregate_csv` reads plain files up to 40 MB (was 30).
- `tools/list` is about 3,000 characters smaller: shorter wording of the `format` parameter.
- `get_ficha_canton`: annual night lights by canton, 2012-2024 (World Bank Space2Stats, NASA
  Black Marble, CC BY 4.0), with and without gas flaring. Without `canton` it ranks the
  cantons of one year (#250).
- `search_archivos(fuente="snai")`: SNAI prison population workbooks, monthly for the current
  year and yearly from 2017 (#249).
- `get_serie_internacional(fuente="wdi")` and `get_cepalstat_indicador` compare Ecuador with
  Latin America in one call (`pais="LATAM"` or a list), with the source's own regional
  averages and each figure's year. `query="principales"` lists the main indicators (#262).

## 0.17.2 — 2026-12-31

- **Canton profile** (2026-12-31)
  - New tool `get_ficha_canton`: population (2022 census), formal jobs (IESS), tax
    collection (SRI), homicides by year (INEC) and climate (NASA POWER) of one canton in a
    single call. Each section gives its period and source, or says why it has no figure.
  - Formal jobs are the affiliates in an employment relationship. The IESS total also counts
    unpaid home work and voluntary affiliates: 4,600 of the 9,111 in Pedernales.
  - Homicides come from the INEC's monthly table by canton since 2014, which answers from
    outside Ecuador. The Ministry of the Interior's files on CKAN do not.
- **`check_answer` checks the figures of a draft answer** (2026-12-31)
  - New tool, after the ones in MapleStats and UnitedStats. Each figure names the tool call
    that gave it; the call runs again and the figure is confirmed, corrected (value, period,
    series, scale or unit) or reported as not checked. `comparado_con` recomputes a change.
  - It reads any tool's result (series, tables, PDF text), so it has no list of sources. In a
    PDF it only matches a figure with the words next to it.
- **Personal inflation from the INEC CPI** (2026-12-31)
  - New tool `ipc_ponderaciones`: official weight, latest index and 12-month change of the 13
    divisions or 43 groups, national, for two regions or for nine cities.
  - New tool `ipc_indice_personal`: inflation of a person's own spending beside the official
    rate, with what each category adds. It is an estimate, not an official statistic.
  - With INEC's own weights the method gives back the published index exactly from July 2026.
    A comparison that starts earlier uses INEC's spliced series and is off by up to 0.10
    points nationally and 0.18 in the cities checked; every answer states its own gap.
    Method: `docs/IPC_PERSONAL.md`.
- **"Ecuador en datos" becomes an economy monitor too** (2026-12-31): `datos.html` adds GDP,
  monthly activity, prices, adequate jobs, trade, remittances, credit and public finances to
  what it had, each with its period, chart and source. It refreshes with the site's daily run.
  A visitor can also pick a province and see its output, population, jobs, poverty, IESS members
  and taxes beside the country's.
- **The daily smoke run tells a slow source from a broken one** (2026-12-31): INAMHI's
  GeoServer and EP Petroecuador not answering in time count as degraded, as other known
  outages do. A check whose tool lists unread pages (`paginas_fallidas`) is tried again at
  the end of the run, and the log names those pages. INAMHI's weather check passes when the
  stations near Quito are listed without a current reading.

- **Amounts in constant dollars** (2026-12-31)
  - New tool `ipc_valores_reales`: dollar amounts of several years, quarters or months at the
    prices of one of them, with INEC's CPI, and the change before and after inflation.
  - The national index starts in January 2000, and regions and cities in 2005 (Santo Domingo in
    2015). It gives back INEC's published rates, also across the change of base of July 2026.
    Amounts in sucres are refused. Method: `docs/VALORES_REALES.md`.

## 0.17.1 — 2026-12-29

- **Seven reported tool problems** (2026-12-29)
  - A private CKAN dataset is reported as not public, not as a country block (#246).
  - `search_ecuador` suggests the SUT contracts and the notarial sales by canton (#247).
  - `query_sut_indicador` takes `periodo="mes"` or `"anio"` for `contratos`, and dates come
    as `AAAA-MM-DD` in JSON too (#248). **Code that read epoch milliseconds must change.**
  - `read_zip_member` reads a .zip inside a .zip up to 200 MB, such as REEM's
    establishments (#252).
  - A .ods that expands past 200 MB gives its first rows, and a DataStore error 500 says
    what to use instead (#253).
  - The Directorio de Empresas says its 2009-2012 establishments are in ANDA (#255).
  - `download_anda_microdata` returns a script that accepts ANDA's terms and downloads in
    the same session: the bare links answer HTTP 500 (#256).

## 0.17.0 — 2026-12-29

- **`read_zip_member` explains Deflate64** (#244, jay23606): the error for compression
  method 9 names it and suggests extracting the file with 7-Zip.
- **Deposits and credit by canton** (#245, jay23606): `search_ecuador` points to the
  Superbancos and SEPS sections that hold them.

- **RUC profile, earthquakes since 1900 and seven reported problems** (2026-12-28)
  - New tool `get_ficha_ruc`: the SRI record, Supercías registry and latest balance sheets
    of one RUC in a single call. Each source reports its own status, so one being down does
    not hide the others. Contracts are not joined: SERCOP searches by name, not by RUC.
  - `search_sismos` takes `desde`, `hasta` and `orden="magnitud"`, and `fuente="usgs"` reads
    the USGS catalog since 1900. The IG-EPN feed only holds about a month.
  - `search_ecuador` points to the SERCOP report with the national procurement total and to
    the article of the law with the ínfima cuantía limit (USD 10,000 since October 2025), to
    Petroecuador's reports (#235) and to the affiliates by canton since 2018 (#238).
  - `read_pdf`: `layout=true` keeps each value under its column in tables with blank cells
    (#234), and `member` reads a PDF inside a ZIP (#240).
  - `search_anda` returns the studies that match some of the words, with a warning, when none
    matches them all. It returned nothing (#237).
  - `query_sut_indicador`: rows are keyed by the `campos` asked for, and sums and measures are
    always numbers (#239). **Code that read the old Power BI names must use the new ones.**
  - `get_archivo_seccion` marks Petroecuador's intranet links with `accesible: false` (#236).
  - `get_indicador_bce` quotes each valid unit in its error: some contain commas, and the
    list could not be told apart.

- **Questions the benchmark showed we missed** (2026-12-26)
  - `search_ecuador` starts with `herramientas_sugeridas`: the tools that hold the figure
    asked for, with the call to make (`helpers/guia.py`).
  - A misspelled parameter is now an error that lists the valid ones. It used to be
    dropped: `search_sismos(min_magnitud=5)` returned every earthquake.
  - `get_resumen_compras` and `search_contratos` search IESS, EPMAPS, EPMMOP and CELEC by
    their registered name: 1,798 processes for the IESS in 2025 instead of 58.
    `get_resumen_compras` also takes `desde`/`hasta` and lists the five largest processes,
    and hosted copies offer it once a yearly file is installed.
  - `lookup_ubicacion` gives each canton's population and dwellings from the 2022 census
    instead of an Esri estimate (Cuenca: 596,101, not 653,894).

- **Bills, budget proforma, fuel prices, basic wage and larger PDFs** (2026-12-26)
  - New tools: `search_proyectos_ley` and `get_proyecto_ley_documentos` (3,639 bills of the
    Asamblea Nacional since 2009, #225), `get_proforma_pge` (state budget proposals
    2012-2027, #226), `get_precios_combustibles` (Petroecuador terminal prices since 2018)
    and `get_salario_basico` (SBU by year since 2005).
  - `read_pdf` reads PDFs up to 50 MB (was 5 MB), and `query` returns the pages where a
    text appears (#227).
  - The INEC publication tools list REESS months whose files are on INEC's server before
    their post exists, and yearly index pages now return the files of the posts they link
    (#224).
  - `search_archivos`: `eeq` (Empresa Eléctrica Quito, #192) and `msp_datos` (Ministry of
    Health counts 2020-2024; answers only from Ecuador).
  - `search_bce_paginas`: `series` catalog with 11 pages of long series, and 8 more pages
    in `indices`, seven of which were dropped without a warning.
  - `get_capa_geo_datos` returns shapes as GeoJSON with `geometria` (ArcGIS sources).

- **Fixes from a third review of the whole code** (2026-12-25)
  - Security: `/mcp%0A` reached the tools without `MCP_AUTH_TOKEN`. Any path that is not
    exactly `/mcp` or `/mcp/` now answers 404. RUCs, cédulas and searched names no longer
    reach the server log.
  - Supercías: ROE, ROA and margins come from the published amounts with their sign (the
    source drops it), the 2018 filler ratios are no longer shown, and a net profit the
    source has wrong (thousands of companies in 2017 and 2019 to 2021) does not enter the
    ratios or the order.
  - A source that is down, blocked or changed its page is now an error or a warning, not
    "sin resultados": BCE, IESS, INEC, SRI, SERCOP, SEPS, Superbancos, CNE, SENESCYT, the
    Assembly, IGM, MAG, SIPA, the aeronautical charts and others.
  - Superbancos changed its file browser and most of its sections came out empty or
    short with no warning (`boletines_financieros` 13 files instead of 228). Its folders
    are read again.
  - `aggregate_csv` refuses a column name that fits several columns (it could add
    `VENTAS %` instead of `VENTAS`). ODS cells give the stored number. Previews name the
    sheet, member and columns they leave out.
  - IEM tables: a year or month with a footnote mark is read, and a row whose period cannot
    be read is left out and counted, never dated by the row above.
  - Searches match words in any order in the map layers, vehicle sales, exports, gob.ec
    institutions and the epidemiological series; "TIC" and three-letter country codes no
    longer match inside other words.
  - Download scripts keep leading zeros, accents in files over 10,000 lines (R) and ZIP
    members with accents.
  - Site: `down` and `bundled` are new source statuses.
- **EPMMOP from the hosted Bogotá copy** (2026-12-25): it cannot open that site, so it now
  forwards `search_archivos(fuente="epmmop")` to Render, which can. Other sources still run
  where they are called. `/health` lists these in `forwarded_values`.
- **Company totals** (2026-12-25): `search_ranking(agrupar=...)` gives the sum, median and
  company counts of a metric by year, CIIU, province or size. Supercías' file has 0 in 90-99%
  of the 2010 and 2011 amounts and of the 2014 profits and total income: `search_ranking` and
  `get_financials` now return those as unknown (null), and flag impossible values.
- **Procurement without the 300-process cap** (2026-12-25): `scripts/build_sercop_db.py`
  builds a yearly file from the Open Contracting registry and `get_resumen_compras` uses it
  when present. The registry lacks whole months (June 2021, February to April 2019); the
  tool names them and marks the year `parcial`.
- **Quito, Ambato and Riobamba maps** (2026-12-25): 35 municipal layers in
  `search_capas_geo`. `get_capa_geo_datos` takes `zona` (a box, or a point and radius on
  ArcGIS), and `agrupar` alone counts features per group.
- **Power cuts of 2024** (2026-12-25): 21 EEASA PDFs, 12 more from EEQ and 18 more from
  Centrosur, plus EEASA's yearly statistics 2008-2024 in `get_archivo_seccion`. Centrosur's
  tables are now read by their cell borders: in the two worst files about 1 row in 5 had a
  wrong canton or zone with no warning. Files that cannot be read well carry an `aviso`, and
  two of October 2023 return only the link. `canton_inferido` is gone.
- **Self-update and backups for a systemd server** (2026-12-25): `deploy/` has an opt-in
  updater that fast-forwards to `origin/main` and rolls back when the new commit does not
  start, and a daily backup of the data directory. CI builds the image on amd64 and arm64.
- **Fixes from a second review** (2026-12-25)
  - IEM tables: a unit line right under a data row, a blank row inside a block and a first
    month without data no longer give a wrong unit or year. A unit the sheet does not
    settle starts with "Sin confirmar:".
  - `aggregate_csv`: one invalid byte no longer turns every "CAÑAR" of a UTF-8 file into
    "CAÃ‘AR". Files served with a charset as `Content-Encoding` are read again, and INEC
    projections to 2050 keep their years.
  - Damaged files and portals that answer without JSON give a readable error; a JSON null
    is an empty cell, not "None".
  - `search_tramites` sends "pasaporte" to Registro Civil and understands full questions;
    `get_tiempo_inamhi` finds Guayaquil's stations; `list_catalogo(fuente="bce_diarios")`
    names the files that failed.
  - mypy runs in CI.
- **`search_ecuador` and `search_regulaciones`** (2026-12-25) match at the start of a word
  ("RUC" no longer returns "construcción" or "ESTRUCTURA"). `search_ecuador` adds
  `cobertura` when pages are left unread, marks a source it does not query as `omitido`,
  and fails when every source fails.
- **The Supercías directory uses a third of the memory** (2026-12-25): it is read from a
  SQLite file, with a peak of 204 MB on refresh instead of 624. A financials build that is
  killed or times out now waits before the next try, and two containers sharing the volume
  no longer build at once.
- **The daily smoke run fails on empty results** (2026-12-25), not only on errors; before,
  a search with no rows passed. `search_eventos_riesgo` shows dates instead of
  milliseconds, and an error of the medicine price or ARCOTEL page is no longer an empty list.
- **Setup guides and site** (2026-12-25): ChatGPT, Le Chat and HuggingChat need a public
  HTTPS address, the Docker example shows the token it creates, and Compose passes the
  documented variables. `pyjwt` is at 2.15.1.
- **`search_bce_iem` no longer writes files or hashes the archive** (2026-12-25).
  `guardar_catalogo`, `hash_archivos` and `max_hash_archivos` are gone from the public
  tool; `scripts/audit_bce_iem.py` keeps them for the operator. A range of years reads at
  most its 120 newest bulletins and `boletines_omitidos` says how many were left out.
- **A source that is down answers from the saved copy for a minute** (2026-12-25)
  instead of making every caller wait for it, and a catalog built from an old copy is no
  longer stored as new. `--host` now also reaches the Host header check.
- **Wrong figures corrected across sources** (2026-12-25). Compare anything already
  published from these tools with the official source.
  - BCE: monthly IEM tables whose years sit in merged cells over the months returned
    January labelled as the whole year; they now return `YYYY-MM` periods, the unit
    line of the sheet, and the right block for each row. The daily inflation series
    works again.
  - `query_sut_indicador`: the measures checked as adding up or mixing periods or
    breakdowns (IESS `TOTAL_AFILIADOS`, CFN statements, ratios and investments, Plan
    Nacional) are rejected until the query names them. A total repeated on every row
    carries an `aviso`.
  - International series: UNICEF and other SDMX sources return their unit, multiplier
    and status; UNHCR honours a lone `desde`; CEPALSTAT notes and projections are shown;
    observations are sorted by period.
  - Files: `aggregate_csv` settles "950.000" with the rest of its column or reports both
    totals; `.xls`/`.xlsb` errors and dates and `.ods` merged cells are read correctly.
  - `get_download_script`: the R and Python scripts read "12,5" as 12.5, not 125.
  - Companies: a RUC shared by several companies returns an error listing them; the
    `ACTIVA` filter no longer matches `INACTIVA`.
  - Energy: CENACE values carry their unit; repeated ARCONEL headers no longer lose a
    column; unpublished XM days are null, not 0; Centrosur rows that were dropped are
    back, and a canton that cannot be read for certain is null with a `nota`.
  - Radiografía Política: conflicting tax values are returned together and marked, not
    reduced to one.
  - INEC: the newest releases come first and year filters cover ranges such as 2014-2025.
  - SITREP: 57 dossiers instead of 22, with their real status. Rumiñahui and Logroño are
    spelled correctly. Canton population is labelled as Esri data up to 2021.
- **A broken source is no longer reported as "no results"** (2026-12-25) for quakes,
  SIGMET, outages, Superbancos, CNE, Contraloría and others. Row cuts and answers served
  from an old copy are now stated in the text output too.
- **Changed JSON fields** (2026-12-25). `impuesto_renta` and `impuesto_salida_divisas`
  can be an object with `conflicto` and `valores`; health bulletins replace `mes` with
  `anio_subida`/`mes_subida`; INEC files that span years have `year` null plus
  `anio_inicio`/`anio_fin`; `get_tramite_info` replaces `tiempo_estimado`,
  `canales_atencion` and `requisitos_opcionales` with the fields gob.ec publishes.
- **Reliability** (2026-12-25). Downloads have a total time limit; a routed tool whose
  source cannot be reached from one copy tries the other; refreshing a full cache no
  longer drops the fallback copies; the MCPB bundle includes `helpers/data/`.

- **Hardening for hosted copies** (2026-12-25). Downloads connect only to the public
  address they checked, compressed bodies are unpacked in bounded pieces,
  `aggregate_csv` limits line and group-key size, `GET /mcp` answers 405 instead of
  holding a request slot, request URLs are logged only with `LOG_LEVEL=DEBUG`, and
  `opentelemetry-api` is at least 1.45.2. Hosted copies should update.

- **`query_sut_indicador(fuente="iess")` rejects a count without its month**
  (2026-12-24). Without `CALENDARIO.Fecha` (or the year and month in the cantonal
  dashboard) the source adds up every month and repeats the total on each row: 81
  million affiliates instead of 3.6. The error names the missing field.
- **Two Quito sources in `search_archivos`: `quito_como_vamos` and `epmmop`**
  (2026-12-23, #192). `quito_como_vamos` lists the respondent-level databases of the
  civil-society perception survey (2020-2024, one ZIP per year), its reports, the
  quality-of-life reports since 2020 and the topic fact sheets. `epmmop` lists the
  monthly transparency files of Quito's mobility and public-works company since 2011:
  budget execution, procurement, targets, plans, agreements, audits and credit, as CSV
  since September 2023. Files about staff and citizens' requests are left out. The
  EPMMOP site does not answer some networks outside Ecuador, so its host joins the
  geo-proxy defaults.

- **IESS active affiliates by month in `query_sut_indicador(fuente="iess")`**
  (2026-12-23, #214). The IESS's two public Power BI dashboards are now queryable:
  `afiliados_activos` (type of work relation, employer type, sex, age, province and
  canton, since January 2025) and `afiliados_activos_cantonal` (regime, sex, age and
  canton, since January 2018), both up to the previous month. October and November
  2026 match the dashboard (3,618,373 and 3,617,751). The measures add up every month
  when the query names none, so the schema and each result carry a `nota` saying which
  date field to include. `list_catalogo(fuente="iess")` lists them under `visores`, and
  `get_iess_archivos` points to them, since its bulletins and actuarial studies stop at
  2024.

- **`get_clima_nasa_power`: provisional rain days are marked and summed apart**
  (2026-12-22). In a daily series, the days NASA still serves from GEOS-IT carry
  `provisional: true` and go to `resumen.lluvia_provisional`; `resumen.lluvia` now
  covers only the final (MERRA-2) days, and is absent when every day is
  provisional. The API names its products per request, not per day, so a range that
  mixes both costs extra one-day requests (two when the change falls on the 1st of
  a month). If they fail, the series is returned as before and `nota` says it could
  not be split. The warning no longer says the series jumps without more rain
  having fallen: INAMHI's stations confirm the wet months. They also show the
  provisional days running 1.2 to 4 times too high in December 2026 and the final
  ones running low in heavy rain (54th RESEARCH pass). Monthly answers, MERRA-2-only
  ranges and queries without rain are unchanged.

- **"Ecuador en datos" page on the site** (2026-12-19). `datos.html` / `en/datos.html`
  show country risk, reserves, unemployment, oil production and WTI, yesterday's and
  the year's power mix, scheduled power cuts (EEASA, Emelnorte, ElecGalápagos), a map
  of the last 30 days of earthquakes and INAMHI's forecast, with no AI in between.
  `web/scripts/snapshot_datos.py` calls the tools in-process and writes
  `web/data/datos.json`; the Pages workflow runs it every day at 06:00 Ecuador time
  and publishes the raw file as `datos.json`. A call that fails keeps the item's
  previously published version, with its own date. Every card links its source and
  shows the tool call that produced it.

- **Benchmark in `benchmarks/`** (2026-12-15). 25 questions about Ecuadorian public
  data, answered by the same model with no tools, with web search, with the hosted
  EcuDataMCP (Bogotá) and with a local EcuDataMCP, graded for accuracy, official
  source and concrete data (10%, 58%, 62% and 72%). Includes the raw answers, the
  grades with reference answers, `score.py` and `run_benchmark.py` to rerun it
  against the Claude API, and a table of what failed from Bogotá.

Hosted copies only (this fork; not part of the upstream release):

- **Sources that no hosted origin reaches are rejected up front** (2026-12-19). On a
  copy that hides geoblocked tools (`ECUADOR_MCP_HIDE_GEOBLOCKED`, or routing
  between hosted origins) and has no geo proxy, `source="nacional"` in the CKAN
  tools and `fuente="minedec"` or `"minedec_bases"` in `search_archivos` fail
  immediately with a message naming the sources that do work, instead of waiting
  for datosabiertos.gob.ec (403 from Render and the Bogotá VM) or educacion.gob.ec
  (no connection) to refuse. Tool schemas and defaults are unchanged; a local
  server or one with `ECUADOR_MCP_GEO_PROXY` set behaves as before.

- **Multi-origin routing** (2026-12-14). With `ECUADOR_MCP_ORIGIN` and
  `ECUADOR_MCP_PEERS` set, each hosted copy lists every tool and forwards a call
  to the copy that reaches its source (the SRI, SERCOP and CENACE on Render;
  Supercías and ANDA on the Bogotá VM), so a client connected to either gets the
  union. A peer that does not answer is skipped for 30 seconds and the next one
  is tried; a forwarded call is never forwarded again. `/health` reports
  `origin`, `peers` and `forwarded_tools`. Nothing changes when the variables
  are unset. See `docs/MULTI_ORIGIN.md`.

- **Routing reads the peers' source states** (2026-12-14). Instead of a fixed
  table, each routed call picks its origin from what every copy measured for the
  tool's source: origins where it is blocked, unreachable, down or fails TLS are
  dropped, `ok` beats `slow`, and a tie goes to the copy that received the call.
  `ROUTES` now only says which origins may serve a tool. CENACE can run on the
  Bogotá VM too (0.2 s there; it was Render-only because that column of the
  survey was never measured), and a forwarded call runs where it lands. `/health`
  reports `route_orders`. See `docs/MULTI_ORIGIN.md`.

## 0.16.0 — 2026-12-14

92 tools in the default profile (four new: `get_tiempo_inamhi`, `get_download_script`,
`get_observatorio_habitat` and `get_estadistica_electrica`). `search_capas_geo` and
`get_capa_geo_datos` no longer accept `fuente="maate"`, because MAATE's GeoServer
answered on no network tried, and gain `fuente="guayaquil"`. `get_serie_internacional`
reads UNESCO's UIS, UNICEF, other World Bank databases and the Poverty and Inequality
Platform; `search_archivos` gains `iic_quito` and `mef_deuda`; SERCOP's search waits
up to 60 s for a slow portal and its tools are hidden with
`ECUADOR_MCP_HIDE_GEOBLOCKED`; `/health` reports the state of each source; and fixes
from a review of 0.15.3.

- **`/health` reports the state of each source** (2026-12-14). A new
  `helpers/source_health.py` probes 27 hosts in the background, at most every 10
  minutes and through the same TLS ladder the tools use, and `/health` returns
  the last result as `sources` (empty until the first round ends): `ok`,
  `slow` (answers, but after 10 s or a read timeout), `blocked` (401, 403, 451),
  `tls`, `unreachable` (no connection) or `down` (404, 5xx), each with the time
  it took. The same host can read `ok` from one network and `unreachable` from
  another, so this says what the copy that answers sees. `/health` never waits
  for a portal. `ECUADOR_MCP_SOURCE_PROBES=0` turns it off.
- **SERCOP's tools are hidden with `ECUADOR_MCP_HIDE_GEOBLOCKED`** (2026-12-14).
  The OCDS API's host opened no connection from Render or from a cloud VM in
  Bogotá on 2026-12-14 (Quito reaches it, slowly), so `search_contratos`,
  `get_contrato_info` and `get_resumen_compras` join the tools that switch hides.
  They are registered and then removed, so `ECUADOR_MCP_HIDE_TOOLS` no longer
  reports a geoblocked name it cannot find as unknown.
- **SERCOP's search waits for a slow portal** (2026-12-14). The OCDS API took
  24-45 s from Quito, past the 30 s read budget, so every attempt timed out and
  `search_contratos`, `get_contrato_info` and `get_resumen_compras` failed after
  about two minutes of retries. The client now uses the slow-host timeout (60 s
  to read, as the SRI pages do). A search for "ambulancia" returned data in 45 s.

- **Census links on the bare `censoecuador.gob.ec` go to `https://www`**
  (2026-12-14). The bare host serves www's certificate (hostname mismatch)
  and answers 403 to plain HTTP even from Quito; `www.censoecuador.gob.ec`
  answers 200 from Quito and from the Bogotá VM. The earlier "403 from a
  Canadian home IP" that put the census site on the geo-proxy list may have
  come from the bare host, so the entry in `helpers/geo_proxy.py` stays until
  `www` is rechecked from Render and a GitHub runner.

- **MAATE's GeoServer is deprecated** (2026-12-14). `ide.ambiente.gob.ec:8080`
  did not complete the TCP handshake from any origin tried on 2026-12-14
  (a Quito connection, the Bogotá VM, Render, Azure Chile Central and Google
  Santiago), so `search_capas_geo` and `get_capa_geo_datos` no longer accept
  `fuente="maate"`. The client, its tests and the smoke-test outage marker
  are gone; ROADMAP.md lists it under Descartado.

- **Smoke test: SGR's ArcGIS outage is `degraded`, not a failure** (2026-12-12).
  Every path under `sgrportal.gestionderiesgos.gob.ec/server/rest/services`
  answers an IIS 404 and the host root is the default IIS page, from a
  runner, a home connection and the Bogotá VM, so `search_eventos_riesgo`
  and `list_sat_tsunami` have no source until the SGR publishes a new URL.
  INAMHI's GeoServer (`geoservicios.inamhi.gob.ec`) refuses connections on
  443 and was already classified as degraded.

- **`get_observatorio_habitat` and `get_estadistica_electrica`: Quito's
  housing observatory and ARCONEL's 2024 electricity statistics** (issue
  192, first two sources). The Observatorio del Hábitat de Quito
  (`geoquito.quito.gob.ec/observatorio_habitat`) publishes one 12 KB zip of
  15 CSVs: housing deficit, overcrowding, tenure, basic services, sewerage,
  garbage collection, households, population, income, new-housing starts,
  urban footprint and green cover in parks, for the DMQ (cantón 1701) and
  Ecuador, 2019-2025. Most come from the INEC's ENEMDU and carry the
  standard error and coefficient of variation; urban and rural are the
  survey's areas, not parishes. `get_observatorio_habitat` lists the
  indicators or returns one by year and category; empty cells are `null`,
  not 0. `get_estadistica_electrica` reads the 14 monthly files of ARCONEL's
  "Estadística del Sector Eléctrico Ecuatoriano 2024" in INEC's ANDA
  (catalog 1269) with filters on distributor, province, canton, parish and
  month. Checked live on 2026-12-10 from the Bogotá VM: `cobertura` has
  16,836 rows (customers by parish, month and area; 21 distributors, E.E.
  Quito with 108 parishes, 66 DMQ rows for January) and `perdidas` carries
  `(MWh)` in its headers. E.E. Quito's concession area is wider than the
  DMQ (Mejía, Cayambe, Rumiñahui and others), so the DMQ needs `canton`.
  `luminarias` has 65,535 data rows, the `.xls` limit, and is flagged as
  probably cut off. Listing the files goes through ANDA's one-click
  research-use terms, as `download_anda_microdata` does, so the tool is
  hidden with the other ANDA tools on a geo-blocked host. Not covered from
  issue 192: Quito Cómo Vamos (only PDFs), EPMAPS (no files found),
  EPMMOP (unreachable from Canada and Bogotá), the 2012-2017 ARCONEL
  catalogs.

- **Live-source resilience (2026-12-12).** IG-EPN's report search and
  PDF download now retry a certificate-verification failure using the
  existing verified intermediate bundle, starting a fresh JSF session
  rather than replaying an old ViewState. A live GitHub Actions probe
  on 2026-12-12 confirmed the missing Sectigo DV R36 intermediate and
  retrieved an actual 137,629-byte report PDF with verification enabled.
  A failed verified retry is still a smoke failure.
  Both Superbancos archive sections timed out from GitHub runners
  on 2026-12-10..12 but returned catalogs from the Bogotá deployment
  on 2026-12-12, so the archive host uses the opt-in regional proxy.
  Smoke reports that particular connect timeout and the INAMHI
  GeoServer's connection failure (also reproduced from Bogotá) as
  degraded, not skipped. Parsing failures and other unexpected
  errors still fail the smoke run.

- **`get_download_script`: a ready R or Python script for a file too big for
  the MCP.** A Supercías `balances_*` ZIP holds a CSV of 30 to 80 MB, and
  none of the existing tools could hand it over: `download_resource` stops
  at 5 MB, `read_zip_member` shows only a CSV's first 5 MB, and
  `aggregate_csv` returns totals, not rows. The new tool reads only
  metadata (the size from the response headers and, for a .zip, the member
  list via HTTP Range) and returns a script the person runs on their own
  machine: it downloads the file to `data/raw/`, extracts the data member,
  deletes the .zip and reads it, in R with readr (separator and encoding
  guessed) or readxl, or in Python with polars (UTF-8 or Windows-1252, the
  separator sniffed). It takes a `url` or a CKAN `resource_id`, and picks
  the member as `preview_resource_data` does unless `member` names one.
  `download_resource`'s size error now points to it. Checked live on
  2026-12-02 against `SRI_Vehiculos_Nuevos_2024.csv` (72.1 MB): the size
  is read with `Accept-Encoding: identity`, since `descargas.sri.gob.ec`
  gzips the response otherwise and drops `Content-Length`.
  Both generated scripts were run on that file and read 460,550 rows and 21
  columns with the accents intact. The R script takes the separator from the
  header line it reads in the guessed encoding, because `read_delim()`'s own
  separator guess fails on a Latin-1 file before the encoding is applied.

- **`get_download_script`: fixes from a review.** The file name taken from
  the URL is now cut to letters, digits, `.`, `-` and `_`. Before, an
  encoded newline (`%0A`) in a portal URL ended the script's header comment
  and turned the rest of the name into code, and an encoded slash (`%2F`)
  could write outside `data/raw/`. A .zip member with `..` or an absolute
  path is skipped when picking the data file and refused when passed as
  `member`, and `member` on a file that is not a .zip is an error instead
  of being ignored. A resource whose URL has no extension but whose CKAN
  format is CSV or XLSX now gets that extension, so the script reads it
  instead of only downloading it. In the scripts, R falls back to UTF-8
  when `guess_encoding()` returns nothing, Python takes the separator from
  the header line as R does (`csv.Sniffer` failed on one-column files) and
  decodes Windows-1252 with `errors="replace"`, and a file named after a
  reserved word (`class.csv`, `if.csv`) gets a `datos_` prefix.

- **`get_iess_archivos(coleccion="estudios_actuariales")` now returns the IVM
  valuation for 2022 and 2024.** The year-page parser only accepted relative
  links (`/documents/...`), and IESS links those two studies with an absolute
  `https://www.iess.gob.ec/...` URL, so the main pension-fund valuation was
  silently missing while its approval report was listed. Both kinds of link
  are now read. The collection has 6 years (2010, 2013, 2018, 2020, 2022,
  2024) and 71 documents, checked live on 2026-12-01; 2022 and 2024 were
  already picked up from the index without a code change, only the notes
  still said 4 years. The two IVM PDFs are 12 MB and 21 MB, above
  `read_pdf`'s 5 MB cap.

- **`search_capas_geo` / `get_capa_geo_datos`: the Municipality of Guayaquil's
  ArcGIS Online layers (`fuente="guayaquil"`).** 15 curated layers of the 331
  public services in the municipal organisation (`services7.arcgis.com`, org
  `NWWHhu45fOJtCgG3`): urban parish boundaries, urban, rural and parish-seat land use, urban land classification, landslide susceptibility, flood events, points prone to flooding from piled-up garbage, wildfire hazard, peak ground acceleration (PGA), health and education facilities, fire stations, municipal markets and the urban road network. They use the same ArcGIS
  query path as `arconel`, `celec` and `msp` (SQL `filtro`, `offset`,
  server-side `sumar`/`agrupar`, geometry dropped). Each layer's fields were
  read before listing it. A layer is reachable only by its key in the curated
  list, so the services with personal or sensitive data are not, by key, by
  service name or by URL: owners of urban plots (`PROPIETARIOS_PREDIOS_URBANOS`),
  plot debts (`Deudas_Predios_gdb`), the camera layers, the Survey123 forms and
  `PUNTOS_WIFI` (its `LOGIN` field looks like an editor's user name); a test
  checks that these names are refused without any request. Checked live on
  2026-11-29 (counts in the layer titles; the road network was last edited in
  2018). No new tool.

- **New tool `get_tiempo_inamhi`: weather now from INAMHI's own API.** For a
  canton (its centroid, from the same table as `get_clima_nasa_power`) or a
  latitude/longitude it returns the INAMHI automatic stations within 15 km with
  a reading from the last ~20 minutes (rain in the last 15 minutes, rate in
  mm/h, an accumulated rain whose period the API does not document, time of the
  reading), the near stations without a current reading listed apart, INAMHI's
  official daily forecast for the nearest of its 30 localities (with the
  distance to it) and the active warnings. It reads three GET routes of
  `servicios.inamhi.gob.ec/wp-json/inamhi/v1` (`tiempo-real`, `pronostico`,
  `advertencias`); the API is undocumented, so every field is read defensively,
  and a route that fails is reported while the others are still returned. When
  no station is near, the API borrows a temperature from a farther one and the
  output says so (Taisha: 86 km). The server reads the warnings from a PDF and
  on 2026-11-29 could not parse either one, so an empty list is flagged as not
  proof of no warning. Not used: `tiempo-real-horario` (every station
  `sin_series`, an upstream 403, in Quito and Guayaquil) and `proyeccion` (a
  model projection marked as not the official forecast); the maintenance routes
  `registro`, `redes/actualizar` and `inconsistencias` are never called.
  Checked live on 2026-11-29 for Quito (17-19 stations), Guayaquil (5), Loja (14)
  and Taisha (none). Now only; for past rain, `get_clima_nasa_power`.

- **`get_serie_internacional`: UNESCO Institute for Statistics (`fuente="uis"`).**
  Reads `api.uis.unesco.org/api/public`, no key. Without `indicador` it
  searches the 5,302-indicator catalog by code, name or theme (education,
  science and technology, culture, demography; each entry with the years it
  covers); with a code such as `CR.1` (primary completion rate) it returns the
  yearly series for the country, filtered by `desde`/`hasta`, with the
  source's qualifier when present. The API stores single-precision floats, so
  values are trimmed to six significant digits (98.2, not 98.19999694824219).
  An unknown code is reported with the API's own hint. Checked live on
  2026-11-29 (Ecuador's primary completion rate, 98.8% in 2023). The terms of
  use were not read, and the series were not compared with the education
  indicators in WDI and CEPALSTAT. No new tool: still 88.

- **`get_serie_internacional`: UNICEF's data warehouse (`fuente="unicef"`).**
  Reads `sdmx.data.unicef.org` over SDMX, no key, with the same pattern as
  `imf` and `ilo`: without `indicador` it lists the 46 dataflows (child
  mortality `CME`, `NUTRITION`, `IMMUNISATION`, `WASH_HOUSEHOLDS`,
  `EDUCATION`, child protection `PT`, `CHLD_PVTY`, `GLOBAL_DATAFLOW`...);
  with a flow id and no `clave` it returns every indicator of the flow for the
  country, and `clave` narrows it (`ECU.CME_MRY0T4`, under-five mortality).
  The service sends SDMX-JSON 1.0 inside a `data` object, which
  `helpers/sdmx_json.py` now reads. A key with no data is reported as such.
  Checked live on 2026-11-29 (Ecuador's under-five mortality, 12.9 per 1,000
  in 2024). Not compared with the WHO and WDI series that cover some of the
  same indicators. No new tool: still 88.

- **`get_serie_internacional`: other World Bank databases (`base`) and the
  Poverty and Inequality Platform (`fuente="pip"`).** The World Bank client
  hardcoded database 2 (WDI). `base` now takes a database id or code
  (`3` or `WGI`) and reads it through the same v2 route, and `base="lista"` lists
  the 71 databases (filter with `query`). Worldwide Governance Indicators
  answered for Ecuador (`GOV_WGI_CC.EST`, 2020-2024); International Debt
  Statistics (6) lists its catalog but answers "indicator not found" to a series
  on this route, so external debt stays in WDI. The other databases are listed
  but were not tried. A catalog longer than one page is read to the end, and
  each database keeps its own cache. `fuente="pip"` reads
  `api.worldbank.org/pip/v1/pip`: 29 survey years for Ecuador (1987-2025) with
  the poverty rate at the API's international poverty line, poverty gap and
  severity, Gini, mean and median, plus coverage (urban or national), survey and
  comparable spell; the 1987, 1995 and 1998 rows are urban only. `desde` and
  `hasta` filter years; `pais="all"` is refused. A smoke check was added for each.
  Checked live on 2026-11-29. No new tool: still 88.

- **`search_archivos`: new source `fuente="iic_quito"`, the Quito
  municipality's Instituto de Investigaciones de la Ciudad.** About 70 studies
  and bulletins on the Distrito Metropolitano de Quito from 2023 on (`tipo`
  boletin, estudio or anexo; `fecha` is the upload date): labour market
  ("Tendencias del Mercado Laboral", "Mercado Laboral Anual"), NBI poverty,
  housing, ENIGHUR results for the DMQ, census comparisons, urban expansion and
  "Quiteñas en cifras". They are listed from the site's WordPress media API (145
  PDFs, of which the accountability paperwork is left out by name), and a file
  uploaded twice is listed once. They are the institute's analysis: the March
  2025 labour bulletin was read and every figure in it cites INEC's ENEMDU
  (annual, 2018-2024). The server sends files at 10-23 KB/s and ignores Range, so
  `read_pdf` can take minutes or time out on a PDF over 1 MB; the listing answers
  in about 10 s. Cached for six hours and served stale if the site goes down.
  Checked live on 2026-11-30. No new tool: still 89.

- **`search_archivos`: new source `fuente="mef_deuda"`, the Finance Ministry's
  monthly public-debt bulletin.** The bulletin is still published on the
  ministry's own site; what stopped in August 2021 is the copy in CKAN. Each
  month has an XLSX workbook (`tipo` base_datos: balances, disbursements,
  amortizations, interest and arrears of external and internal debt, in
  thousands of USD) and a PPTX deck (`tipo` presentacion); files carry
  `periodo` (YYYY-MM) and the upload `fecha`, and a revised month has two files
  of the same type. They are listed from the WordPress media API of
  economicoproductivo.gob.ec: `search=deuda` alone misses the January, February
  and April 2026 workbooks (named `BOLETIN-<MES>-2026`, no mention of debt), so
  a second search on "boletin" is merged in. Only XLSX and PPTX are listed. The
  April 2026 workbook was opened (21 sheets, balances at 30-04-2026) and
  `read_zip_member(url, member='', sheet=...)` reads its sheets. Cached for six
  hours and served stale if the site goes down. Checked live on 2026-11-29. No
  new tool: still 88.

- **Documentation: four notes corrected after a review of candidate sources.**
  INAMHI does have a REST API with station data, the Finance Ministry still
  publishes the public debt bulletin on its own site (only the CKAN copy
  stopped in 2021), Guayaquil has 330 public ArcGIS Online services, and the
  yearly SERCOP OCDS dump exists on the Open Contracting registry. The
  candidates are listed in ROADMAP (Pendiente) and RESEARCH (Quincuagésima
  primera pasada); none is built yet.

- **`aggregate_csv` no longer misreads a Windows-1252 file whose first accented
  character comes after the first 64 KB.** The encoding was decided on the head
  of the file and the rest was decoded as UTF-8 with invalid bytes replaced, so
  a file with 72 KB of ASCII rows and then `CAÑAR` returned the group
  `CA\ufffdAR`, and a filter on `CAÑAR` matched none of its rows, without a
  warning. UTF-8 is now read strictly and the first byte that is not UTF-8
  starts the read over as Windows-1252, inside the same time limit; a zip
  member is decompressed again from its temporary file.
- **Temporary files for big .zips have a ceiling.** On a host that honors Range,
  two simultaneous calls for the same member downloaded it twice, and eight
  concurrent requests could each hold a 300 or 400 MB file. Calls for the same
  member now share one download, at most two members are summed at a time and
  at most two whole-zip downloads run at a time; the rest wait their turn.
- **Temporary-file reads and writes no longer run on the event loop.** A whole
  download is handed to its file about 1 MB at a time in a worker thread, and
  slices of a .zip that is on disk are read in one, so a 400 MB download does
  not hold up other requests.
- **`/health` reports the commit.** Two servers on the same version can run
  different commits (the hosted instances follow a branch and one is updated by
  hand). `commit` comes from `ECUADOR_MCP_COMMIT`, Render's `RENDER_GIT_COMMIT`
  or `git rev-parse HEAD`, and is `null` on an install without a checkout.
- **Range reads use the legacy-cipher TLS client on the hosts that need it**, as
  whole downloads already did, so a .zip on such a host is not refused at the
  handshake.
- **`get_clima_nasa_power`: the GEOS-IT warning no longer quotes dated figures.**
  NASA revises those days when MERRA-2 arrives, so the note now says what is
  provisional and why the series jumps; the measurements are in RESEARCH (50th
  pass). Checked 2026-11-28: November is still GEOS-IT only.
- **Smoke test: the Ministry of Environment's GeoServer outage is degraded, not
  a failure.** Port 8080 of `ide.ambiente.gob.ec` stopped accepting connections
  on 2026-11-27 and 11-28, from the runners and from a home connection in
  Ecuador, while port 80 answered. Other `maate` errors and the IGM stay
  failures.
- **Shared code for sources that are read the same way (no behaviour change for
  callers).** `helpers/wfs_common.py` holds the GeoServer reading that the
  MAATE, IGM, INAMHI and MAG geoportal clients each carried, and
  `helpers/download_monitor.py` the WordPress "Download Monitor" library parser
  that SGR, ARCSA, Educación Superior and CENACE each carried. Two functions
  nothing called were removed (`ckan_client.recent_datasets`,
  `msp_gacetas_client.list_series`). Net 334 lines fewer. A GeoServer error that
  is not an XML exception report is now cut to 300 characters for INAMHI and the
  MAG geoportal too.
- **CI checks formatting.** The repository is formatted with `ruff format` at
  line length 100 in one mechanical commit, listed in `.git-blame-ignore-revs`,
  and CI now runs `ruff format --check .` next to `ruff check .`.
- **Docs.** `list_zip_contents` and `read_zip_member` no longer say the server
  must honor Range (since 0.15.2 a .zip from such a host is downloaded whole),
  in the tools and on the site in both languages; `aggregate_csv` says how a
  numeric filter compares codes with leading zeros; tool counts corrected to 88
  in AGENTS.md and DEPLOYMENT.md; `ECUADOR_MCP_COMMIT` and
  `ECUADOR_MCP_SUPERCIAS_YEARS` added to the environment table; ROADMAP's
  pending list brought up to date.

## 0.15.3 — 2026-11-27

88 tools in the default profile (none new). `aggregate_csv` takes a new `member`
parameter and reads a CSV inside a .zip however large (the SRI's RUC file for
Pichincha is 156 MB zipped and 741 MiB of text); the SRI's download host is read
by Range after all; a .zip from a host that ignores Range can now be bigger than
memory; `get_clima_nasa_power` warns that the latest days of a daily rain series
are provisional; and the smoke test gives a check that timed out a second try.

- **`get_clima_nasa_power`: the latest days of a daily rain series now carry a
  warning that they are provisional.** NASA POWER serves MERRA-2 up to its
  latest complete month and the near-real-time GEOS-IT run for the days after
  it (`fuentes_datos` lists both), and GEOS-IT gives far more rain in Ecuador.
  At the Quito point the daily rain went from 4.9 mm on 2026-10-31 to 40.6 mm on
  2026-11-01, and the November average was 23 mm/day against 9.5 in Open-Meteo,
  which shows no step; October's Guayaquil average read 21 mm/day on
  2026-11-24 and 8 mm/day on 11-27, once MERRA-2 covered it. This was the
  "unresolved oddity" in the 47th RESEARCH pass. The wet September and October
  at Guayaquil are real: the COE reported 170 mm and 57 flooded zones on
  2026-10-19, and Open-Meteo agrees. A daily query with rain whose sources
  include GEOSIT adds that to `nota`; monthly answers, MERRA-2-only ranges and
  queries without rain are unchanged.
- **`aggregate_csv` reads a CSV inside a .zip, however large (new `member`
  parameter).** The SRI's RUC file for Pichincha is 156 MB zipped and 740 MB of
  text, so `read_zip_member` could only show its first 5 MB and `aggregate_csv`
  refused any .zip. With `url` set to the .zip and `member` to the file's name
  (`list_zip_contents` lists them), the member is decompressed in 4 MB pieces
  and only the group totals are kept: a synthetic 734 MB, 4.6 million row file
  grouped in 23.5 s with the process memory staying near 48 MB, and on Render the
  real Pichincha file (156 MB zipped, 741 MiB of text, 2,164,275 rows) grouped in
  338 s, download included, at about 0.46 MB/s of zip. The stream
  checks the declared size and the CRC32 at the end, so a damaged .zip fails
  instead of giving a total over wrong rows; a member over 300 MB zipped, 2 GB
  unzipped or 3 minutes of reading is refused rather than summed in part. A host
  that honors Range sends only that member's bytes, to a temporary file.
- **A .zip from a host without Range can now be bigger than memory.** The
  whole-download fallback of 0.15.2 kept the file in memory up to 20 MB and
  refused anything larger unless `ECUADOR_MCP_NO_RANGE_ZIP_MB` was raised, which
  left the Guayas (148 MB) and Pichincha (156 MB) RUC zips out. The download now
  stays in memory up to 20 MB and goes to an unnamed temporary file beyond that
  (the operating system removes it when it is closed, even after a crash); the
  default cap is 400 MB (the variable now goes up to 1024), the download has a
  10-minute deadline (a stalled read still fails after 30 s), two calls for the
  same .zip share one download, and the file is released when its 5-minute cache
  entry expires.
- **The SRI's download host honors Range after all.** `descargas.sri.gob.ec`
  (the RUC zips) answers 200 with the whole file whenever the request offers
  `Accept-Encoding: gzip, deflate`, which httpx sends by default, and 206 once
  it says `identity`; that is why the zips looked range-less. Range requests now
  send `Accept-Encoding: identity`. On the Azuay RUC zip (29 MB)
  `list_zip_contents` went from 51 s, by downloading it whole, to 3 s. The whole-
  download fallback stays for hosts that really ignore Range.

- **Smoke test: a check that only timed out gets a second try after the other
  checks, and is degraded if it then answers.** The in-call retries (5 s and
  15 s) only span 20 s, so a host that was unreachable for a minute still failed
  the run. On 2026-11-25 `get_cortes_horarios` for EEASA hit a `ConnectTimeout`
  three times from the runner and ended the scheduled run red, while the same
  call answered from Render, the Oracle VM and a home connection that day, and
  had passed in every other run since 2026-11-09. Twelve of the last twenty
  scheduled runs failed, each on a different host's timeout. A check whose final
  answer is still a timeout, a dropped connection or a 502/503/504 is now held
  back (`DEFER`), re-run once after 60 s and after the last check (`== second
  pass ==`), and reported as `RECOVERED` and counted as degraded
  (`timeout:<tool>` in the Actions summary) if it answers. Timing out again, or
  any other failure, still fails the run, and a source already named in
  `smoke_status` keeps its own handling. Flat checks and chains share the same
  path through `run_check` and `run_chain`.

## 0.15.2 — 2026-11-25

88 tools in the default profile (`aggregate_csv` is new). `aggregate_csv` groups
and totals a whole CSV at a URL, built for the SRI's yearly sales files, which
`read_zip_member` could only read to 5 MB; `list_zip_contents` and
`read_zip_member` now read a zip from a host without HTTP Range; `get_sri_ruc_info`
keeps the registry record when the SRI's establishments page fails; and the IESS
certificate waits 75 s instead of 30.

- **New tool `aggregate_csv`: totals and groups over a whole CSV.** The yearly
  SRI sales files (`search_archivos(fuente="sri_datasets", query="ventas")`,
  2017 to 2026) weigh 5.2 to 5.7 MB each, not the 12 to 24 MB the SRI's catalog
  shows, so `read_zip_member` read the first 5 MB and left out about a tenth of
  the rows, and the host does not honour HTTP Range, so nothing could page
  through the rest. `aggregate_csv` downloads a CSV/TSV/TXT at a URL whole (up to
  30 MB; a bigger file is refused rather than summed in part) and returns one row
  per group with the row count and the total of each `sum_columns` column, plus
  the totals over every row that passes `filters_json`. It reads what the files
  actually are: `|`, comma, `;` or tab delimiters, a BOM, UTF-8 or Windows 1252
  (the 2018 file), decimal commas (`194488,1500`, `"36631,46"`), and column names
  that differ by year, matched without case or accents. Sums are exact
  (`Decimal`), and blank or non-numeric cells are counted, not turned into zeros.
  Checked live against 2018 (50,334 rows, total sales 188,851,629,437.72,
  identical to a separate sum) and 2025. A `.zip` or a spreadsheet still goes
  through `read_zip_member`. `search_archivos(fuente="sri_datasets")` now says so
  when it lists CSV files, and `read_zip_member`'s description points to it.

- **`list_zip_contents` / `read_zip_member`: a host without HTTP Range no longer
  fails.** A server that answers 200 to a range request (the SRI's does) made both
  tools stop with "no soporta HTTP Range". Now a .zip of up to 20 MB is downloaded
  whole once (kept 5 minutes, so reading a member after listing the archive does
  not download it twice) and the ranges are served from memory through the same
  checks as before (CRC, sizes, encryption, ZIP64). A bigger .zip on such a host
  fails with a message that says so; `ECUADOR_MCP_NO_RANGE_ZIP_MB` raises the 20 MB
  cap (the SRI's province RUC files run from 2 to 156 MB). The previews that told the user to use
  `download_resource`, itself capped at 5 MB, now point to `list_zip_contents` and
  `read_zip_member`, or to the direct link.

- **`get_sri_ruc_info`: a failing establishments page no longer discards the
  RUC record.** On 2026-11-25 the SRI's `ruc-establec.jspa` answered HTTP 500
  for two RUCs from two different hosts while the registry page
  (`ruc-datos2.jspa`) answered normally, and the tool failed whole because
  `include_establecimientos` is on by default. It now returns the record
  without `establecimientos` and adds `establecimientos_no_disponibles` saying
  the establishments page did not respond (a 5xx or a network error; a 4xx
  still fails). No new tool.

- **`get_certificado_cumplimiento_patronal`: waits 75 s for the certificate
  instead of 30 s.** The IESS form loads in about 1 s but generating the PDF
  took 12 to 30 s or more when timed on 2026-11-25 (26, 12.6, 13.2 and 30.2 s
  from one machine, one call past 30 s), so the flat 30 s limit cut off about
  half the calls from the GitHub runners and both hosted servers. The earlier
  explanation, the IESS throttling datacenter IPs, did not hold: the same
  slowness shows from a home connection. No new tool.

## 0.15.1 — 2026-11-24

87 tools in the default profile (`get_anda_materiales` and `get_clima_nasa_power`
are new). `get_clima_nasa_power` gives daily and monthly rainfall, temperature,
humidity, wind and solar radiation for any canton or coordinate since 1981;
`search_capas_geo` gains the Ministry of Environment's layers
(`fuente="maate"`: land cover, deforestation, protected areas) and
`search_archivos` the SNI's bank of public-policy evaluations
(`fuente="sni_evaluaciones"`). `read_zip_member` now reads any sheet, a zip
inside a zip, a spreadsheet at a plain URL and members past 5 MB; the 2022
Census tabulados are searchable by table title, level and column; Supercías
ratios it could not calculate are empty instead of a false 0, compared against
sector quartiles; `search_sismos` times were five hours off; and the HTTP
server, the smoke test and the Supercías rebuild are sturdier.

- **`search_capas_geo` / `get_capa_geo_datos`: new source `fuente="maate"`, the
  Ministry of Environment's open GeoServer.** The server had no environmental
  data. `ide.ambiente.gob.ec:8080/geoserver` (found through the `config.js` of
  the ministry's interactive map; no login) serves 93 WFS layers in its
  `mae_ide` workspace: land cover for nine years between 1990 and 2024 (up to
  290,004 polygons), deforestation by period from 1990-2000 to 2022-2024
  (47,895 polygons in the last), the protected-area system SNAP (81 areas),
  protective forests, carbon by forest stratum, ecosystems and mining
  contamination 2009-2023. As with IGM, a sample returns attributes only
  (geometry would be megabytes), the catalog is cached on disk and served
  stale if the host goes down, and GeoServer's `tiger` demo workspace is left
  out. The service answers over plain HTTP on port 8080 only; the HTTPS host
  does not answer. Checked live on 2026-11-24 against the SNAP and 2022-2024
  deforestation layers. No new tool.

- **`search_archivos`: new source `fuente="sni_evaluaciones"`, the SNI's bank
  of public-policy evaluations.** The Sistema Nacional de Información
  (sni.gob.ec, Secretaría Nacional de Planificación) publishes 108 evaluation
  reports of public programs and projects, 2011 to 2026, in one table on its
  "Banco de evaluaciones" page. Each row names the sector, the entity that ran
  the intervention, the entity that evaluated it, the evaluation type, the year
  and the objective, and links the report (104 PDF, three .rar, one .zip);
  `read_pdf` opens the PDFs (checked on a 97-page 2026 report). The catalog is
  cached on disk for six hours and served stale if the site goes down. A query
  needs every word to appear in one of those fields, ignoring accents, and
  `formato` filters as for the other sources. The rest of the SNI site is not
  cataloged: its lists of population projections, statistical inventories and
  technical norms load through an AJAX filter with a per-page nonce, so the HTML
  holds only their first three or four items. Checked live on 2026-11-24. No new
  tool.

- **New tool `get_clima_nasa_power`: daily and monthly rainfall, temperature,
  humidity, wind and solar radiation for any canton or coordinate, from NASA
  POWER.** The server had no climate series for a place and a date range:
  INAMHI's layers are maps, not series. NASA POWER (`power.larc.nasa.gov`, no
  key) serves satellite- and model-derived meteorology on a global grid, daily
  from 1981 to a few days before today (the last day was 2026-11-20 on
  2026-11-24). A canton is queried at its polygon centroid, from a new table
  `helpers/data/cantones_centroides.json` (224 of the 226 cantons in
  `cantones.json`; Sevilla Don Bosco and Juval have none, so those take
  coordinates); `latitud`/`longitud` query any point. Daily answers
  hold at most 366 days, monthly ones run back to 1981, and days NASA has not
  published yet (it answers them with -999) are dropped from the end instead of
  being shown as numbers. A value describes a grid cell of tens of kilometres,
  not a weather station, and the answer says so. 87 tools.


- **`read_zip_member` reads any sheet, a zip inside a zip, and a spreadsheet
  at a plain URL.** Three cases it could not handle on 2026-11-23, while
  pulling rice prices for El Quantificador: SIPA's `precios-agroindustria.xlsx`
  is published directly, not inside a .zip, and its data is on the seventh
  sheet ("Histórico Piladoras 12-25"), while the tool always opened the first
  ("ÍNDICE"); INEC's tabulados in CSV come as a .zip of .zip files, which the
  tool refused as an unreadable format. New parameters: `sheet` (a name,
  matched case-insensitively, or a 1-based number; a name wins over a number,
  so workbooks whose sheets are called "2023", "2024" work; the result lists
  every sheet in `sheets`, and a wrong name fails with that list) and
  `inner_member` (the file to read inside a .zip member, which must fit in
  20 MB compressed and 20 MB expanded; left empty, the error lists the inner
  files; the result's `member_name` and sizes describe the inner file and
  `outer_member` names the zip it came from). With `member=''`, the URL itself
  is read as a spreadsheet (up to 20 MB) or text file (up to 5 MB), through the
  same SSRF-guarded download as `preview_resource_data`; `inner_member` there
  is an error, not silently ignored. No new tool, so the tool count is
  unchanged.
- **Smoke test: a call that fails on a network blip is retried before it
  fails the run.** The scheduled run ended red on five of its six runs between
  2026-11-16 and 11-23, each time on a different source and a single call: a
  `ReadTimeout` from the World Bank and from CEPALSTAT, a `ConnectTimeout` from
  BVG and from CentroSur, a 503 from ARCONEL, a `ConnectError` from
  `sri_datasets`, SGR's "site not initialized". Every one answered on the next
  run, and adding a `_DEGRADED_SOURCES` entry for each host that times out on a
  given day would never end. `call_tool` now retries a response that failed with
  a timeout, a dropped connection or a 502/503/504 after 5 s and again after
  15 s, and prints a `RETRY` line each time; a source that is really down still
  fails the run, about 20 s later. A known source in `smoke_status` keeps its
  own single retry in `check_tool`, a plain 500 or a missing page is not
  retried, and a successful answer that merely mentions a timeout is not
  retried either.
- **`read_zip_member`: members past 5 MB, and the `.xls`/`.xlsb`/nested-zip
  paths checked on real data.** A scan of the 507 zips on INEC's site found
  what the 5 MB per-member cap was blocking: 11 zips whose CSV microdata members
  are 12-38 MB compressed (ENEMDU, ENDI, ENSANUT, hospital discharges, the
  400 MB monthly REESS files), 7 spreadsheets of 6-12 MB (REESS, INPP, ESI,
  ESTRA tabulados), and 7 nested zips of 5-12 MB (births, ESPAC, ENCV-LGBTI+).
  A CSV/TSV/TXT member of any size is now read from its head: at most 5 MB of
  it is downloaded, the output stops at 5 MB and the result is marked
  `truncated` (the CRC32 can only be checked on a member read in full, as
  before). Spreadsheets and nested zips are opened whole and may now be up to
  20 MB compressed, the same bound they already had expanded and the one a
  spreadsheet at a plain URL has. Checked against the live files: the 11.5 MB
  REESS workbook (70 sheets), the 11 MB `ENV_2017.zip` inside its archive, a
  7.5 MB `.xlsx` inside a nested zip, and the first rows of a 396 MB CSV (4.7 s)
  and a 136 MB one (7.6 s). Two fixes found on the way. Member names written
  without the UTF-8 flag were decoded as cp437, but Spanish-language Windows
  archivers write cp850: capitals with an accent came out as box-drawing
  characters (`R╓OS` for `RÍOS`, `VEH╓CULOS`) in 56 of the 507 INEC zips,
  in `list_zip_contents` and `read_zip_member` alike. And `.xls`/`.xlsb`
  stored every number as a double, so a year printed as `2024.0` and a count
  as `1074074.0` where the same sheet as `.xlsx` gives `2024`; whole numbers
  now lose the `.0` in every tool that reads those formats
  (`preview_resource_data` included). New tests build `.xlsb` (a small BIFF12
  writer in `tests/xlsb_fixture.py`) and `.xls` fixtures, since `.xlsb` sheet
  selection had no test that opened a workbook. No new tool: 86 tools.
- **New tool `get_anda_materiales`: the files in an ANDA study's "related
  materials".** Aggregate-only studies such as the IPC report no microdata but
  carry downloadable historical workbooks (the national CPI from 1969, the basic
  family basket from 1982, methodologies, forms), and no existing ANDA tool
  exposed them. Given a numeric catalog id from `search_anda`, it lists each
  file with its own name, format and size, and returns links only: it does not
  download or parse the spreadsheets. Names come from each link's
  `data-filename` / `title`, because the visible button text is always just
  "Descargar [ZIP, 8.01 MB]"; checked live against catalogs 809 and 1256 (33 and
  44 files). An id ANDA does not have (it answers 500, not 404) gets a clear
  message. The tool is hidden with the other geoblocked ANDA tools. 86 tools.
  `docs/ANDA_PRECIOS_HISTORICOS.md` says which historical series exist and which
  claim could not be checked (the FES PDF link now redirects to an error page).
- **Smoke test: `www.sri.gob.ec/datasets` network errors count as degraded, not
  failed.** The source fails intermittently from the cloud: a `ConnectError` on
  the runner on 2026-11-18 and a `ReadError` from the Oracle VM on 2026-11-20
  and 11-21, while the same call loaded all 130 files from the VM and from a
  Colombian VPN exit on 2026-11-23/24. It is not an outage and not a block;
  curl cannot probe it because the page needs the repo's legacy-cipher TLS
  client, which is also why a plain `curl` made it look down. Only the two
  observed shapes of the `sri_datasets` error are classified, so a page that
  loads but parses wrong, or another source's `ConnectError`, still fails.
- **`/health` lists the hidden tools; the smoke test skips them.** Run against
  the Oracle VM (which hides the tools its network cannot reach), `smoke_e2e.py`
  reported `Unknown tool: search_contratos` and the two infoMIES tools as hard
  failures, plus the SERCOP chain, 4 of the 5 failures in a clean run. `/health`
  now carries `hidden_tools` (from `ECUADOR_MCP_HIDE_TOOLS` and
  `ECUADOR_MCP_HIDE_GEOBLOCKED`), and the script skips the checks and chains
  that need one, naming them in its summary. A tool missing from a host that
  hides nothing is still a failure, so the scheduled run keeps catching a tool
  that disappears by mistake.
- **HTTP server: shutdown no longer waits indefinitely for open connections.**
  Restarting the Oracle VM's service on 2026-11-20 sat in uvicorn's "Waiting for
  connections to close" for the whole 90 s systemd allows, then got SIGKILL;
  new connections were refused for that time. uvicorn now cuts connections
  still open after 10 s (`timeout_graceful_shutdown`), so a restart takes
  about that long at most.
- **Supercías rebuild: a cut download waits for the server instead of failing
  the build.** After the server closed a connection mid-file, a refused
  reconnect (`ConnectError`) was reported as "host unreachable" and ended the
  whole build, which then restarted from zero (and, after repeated failures,
  waited 1, 6 and 24 hours before the next automatic try). Seen twice in a row
  on 2026-11-19, with the host reachable seconds earlier (a cut at 332 MB, then
  a refused resume; a cut 7 MB into `bi_compania.csv`, then the same). A
  connect failure after a download has already started now waits 5, 15 and 30
  seconds and retries the resume, and only then fails with a message that says
  the download was cut and where, without the "outside Ecuador" geo hint. A
  host that cannot be reached on the first connection fails at once, as before.
- **Windows: the Supercías rebuild no longer dies with the session that started
  it.** A build the server launched (or one launched from a tool shell) kept
  vanishing mid-run with no traceback, leaving only a stale lock. The build was
  detached with `DETACHED_PROCESS | CREATE_BREAKAWAY_FROM_JOB`, which Windows
  accepts when the *immediate* job (the venv launcher's) allows breakaway, while
  the child still lands in an outer job that does not. Nothing fails, so the
  `PermissionError` fallback never runs, and the build is killed when that job
  is torn down. Reproduced in a job of our own: a plain detached child dies
  with the job, a child created through WMI survives. On Windows the build is
  now started through `Win32_Process.Create` (parent: `WmiPrvSE.exe`), with the
  old detached Popen as the fallback when PowerShell or WMI is unavailable. A
  WMI process does not inherit our environment, so
  `helpers/supercias_detached_launch.py` restores `ECUADOR_MCP_*`, the proxy
  and CA variables from a file it deletes as soon as it reads it, and writes
  the log. Liveness is tracked by PID plus creation time, so a reused PID is
  never polled as the build or killed. Also: the build asks Windows not to
  sleep from idleness while it runs (the one sampled build froze for 17
  minutes in Modern Standby and was gone on wake; a closed lid still
  suspends), and a build that reclaims the lock of one that disappeared says
  so in its log.
- **`search_sismos`: the feed's times are UTC, not Ecuador local time.** The
  client read `events.csv`'s unlabeled `time` column as UTC-05:00, so every
  `tiempo_utc` was five hours late and every `tiempo_local` equal to the UTC
  clock time. Checked against USGS on 2026-11-19: four events appear in both
  catalogs with origin times within 9 seconds of the raw feed value (the
  Guayaquil event listed at `05:49:27` is USGS's `05:49:26 UTC`; local time
  was 00:49). `tiempo_utc` is now the feed value and `tiempo_local` the same
  instant at UTC-05:00; the `dias` window follows. The Examples page had
  carried the wrong hour ("15 de noviembre a las 05:53" was 00:53).
  Separately, IG-EPN publishes an automatic solution first and revises it
  (a 3.55 became 3.20 after confirmation; the 5.47 above is 4.8 at USGS), so
  the Examples refresh now words an event with no review status as "valor
  automático del IG-EPN, aún sin revisar" instead of stating it as settled.
- **`search_sismos`: no more per-event links that 404.** Each event carried a
  `url` built as `.../portal/eventos/www/events/<id>/overview.html`. IG-EPN's
  static export of those pages has not been updated since 2026-06-13 (the
  index lists events only up to `igepn2026lmib`), while `events.csv` keeps
  updating, so every event after that date answered 404 (checked 2026-11-18
  on `igepn2026wjlq`, `igepn2026wgpo` and `igepn2026wbtt`; the `/events/<id>/`,
  `/index.html` and `/overview` variants 404 too). Events no longer have a
  `url`; the text output prints the event id instead of a "Detalle" link, and
  both outputs point at the live feed (`url_fuente`). The data itself was
  never affected.
- **`get_contrato_info`: processes SERCOP answers as a release package.** For
  some ocids (seen with `CDC-...`) SERCOP's `record` endpoint returns a release
  package (top-level `releases`) instead of a record package (`records`).
  `get_contrato_info` already read that shape, but `get_contract_record`
  rejected it first with "estructura inesperada", so the tool failed for
  processes `search_contratos` had just returned. The client now accepts both.
  No test covered the two together (the tool's test mocked the client, and the
  client's only rejection test used plain garbage); one does now. Found by
  running the smoke test from a Colombian VPN exit, since SERCOP is unreachable
  from the GitHub runners and from the Oracle VM.
- **`ECUADOR_MCP_HIDE_TOOLS`: hide only the tools that cannot work on a host.**
  `ECUADOR_MCP_HIDE_GEOBLOCKED` hides a fixed set for a host that reaches none
  of the region's sources, which does not fit one that reaches some (the Oracle
  Bogotá instance reaches ANDA and Supercías but not SERCOP or infoMIES, and
  would have lost the tools that work). Set `ECUADOR_MCP_HIDE_TOOLS` to a list
  of tool names to remove them from `tools/list`; names that match no tool are
  logged, and the startup financials download is skipped if `get_financials`
  is hidden.
- **National CKAN 403 now says what still works.** The portal sits behind a
  CDN that answers 403 to every request from outside Ecuador (checked
  2026-11-17 from Render, Oracle Bogotá, GitHub runners and Azure, whatever the
  host name, user agent or HTTP version), while `source='iadb'`,
  `'latacunga'` and (from some networks) `'cuenca'` still answer there. The
  error now names those sources, and a 403 from another portal names that
  portal, not `datosabiertos.gob.ec`.
- **`get_anda_survey_info` and `download_anda_microdata`: surveys whose idno
  has spaces.** ANDA's idno route answers `IDNO-NOT-FOUND` for some idnos with
  spaces in every encoding (`ECU-INEC-DIES-ENEMDU JUNIO 2011 RONDA XXXII -
  2012 - v1.0`, `ECU-INEC-DIES-ENTRADAS Y SALIDAS INTERNACIONALES-2012-v1.9`),
  although `search_anda` returns them and the same studies answer by numeric
  id. After that answer the lookup now retries by catalog id, found by
  searching the catalog for the exact idno (and scanning the catalog if the
  search misses); idnos that worked before take the same single request. Found
  by running the smoke test from the Oracle Bogotá VM: ANDA is geo-blocked on
  the GitHub runners, so CI never exercised this chain.
- **A hung Supercías build is now killed on Windows too.** The server ends a
  build it launched once it passes the 45-minute timeout, but on Windows a
  venv's `python.exe` is a launcher that runs the real interpreter as its
  child, so `Popen.kill()` ended only the launcher and the build kept running.
  It now runs `taskkill /T /F` on the whole tree (other platforms are
  unchanged). Reproduced with a real parent and child process: after a plain
  `kill()` the child was still alive; after the fix both are gone. The build's
  lock then holds a dead PID, which the next build reclaims at once.
- **Smoke run failures of 2026-11-15 and 2026-11-16.** Two live sources are
  down, not this repo. SGR's ArcGIS site answers every query with
  `9017$SITE_NOT_INITIALIZED` (HTTP 200 with an `error` body), so
  `search_eventos_riesgo` and `list_sat_tsunami` fail until SGR restarts it.
  The World Bank API answers its metadata endpoints in ~0.2 s but never returns
  the `/country/{iso}/indicator/{id}` data endpoint (30-60 s with no bytes, for
  ECU and COL and several indicators), so `get_serie_internacional(fuente='wdi')`
  times out on the 35 s per-attempt bound. The smoke classifier now reports both
  as known upstream degradation instead of a failed run; a bare SGR
  `ConnectError`, as seen on 2026-11-15, still fails.
- **Smoke run failures of 2026-11-09 and 2026-11-10.**
  `query_sut_indicador` let a Power BI `ReadTimeout` escape, so clients saw
  only "Error executing tool query_sut_indicador"; it and
  `get_sut_indicador_schema` now name the exception. The Supercías financials
  build resumes a dropped download with a `Range` request (up to 3 times,
  restarting from zero if the server ignores `Range`) instead of failing the
  whole build; the runner had lost `bi_ranking.csv` at 274 of 374 MB.
  `search_cortes` reports a non-JSON answer (Emelnorte's HTTP 202 with an empty
  body on the runner) as a clear error. The smoke classifier treats that
  Emelnorte block, an ElecGalápagos 503 and an IESS certificate
  `ConnectTimeout` as known upstream degradation.
- **`search_inec_publicaciones`: word-boundary matching and ranking.**
  WordPress's `search` is a substring match, so `TIC` returned 1,458 posts
  (matching "estadísticas", "práctica", "tránsito"). Queries are now tokenized
  (accent- and case-insensitive, stopwords dropped), each token is fetched and
  re-checked against title and excerpt on word boundaries (prefix for tokens of
  4+ characters, whole word for 3 or fewer), and results rank by tokens matched
  (all first), then token rarity, title hits and recency. Empty query is
  unchanged. Live: `TIC` 1,458 -> 22, led by the "Tecnologías de la Información
  y Comunicación-TIC" posts. Body text beyond the excerpt is not searched.
- **`get_cepalstat_indicador`: country resolution and series-break flag.**
  `pais="Bolivia"` failed as ambiguous because CEPALSTAT also lists MERCOSUR
  groupings whose names contain "Bolivia" (no alias table was involved). An
  exact name, the name before a parenthetical, or an ISO3 code (`BOL`, `PER`)
  now wins; aggregates (regional groupings, "A, B y C" lists) are chosen only
  when named or when nothing else matches; real ambiguity still errors and
  lists only real candidates. Percentage series with a year-over-year jump above
  25 pp now carry `posible_quiebre_serie` (e.g. indicator 4891, Peru 2022 to
  2023: Total 55.2 to 89.6).
- **`get_resumen_compras`: totals no longer change between identical runs.**
  `search_ocds` has no stable ordering: the same `page` returns a different
  sample of rows on every call (`sort`/`order`/`limit` are ignored), so one pass
  over pages 1..N repeated some processes and missed others while
  `procesos_leidos` still equalled `total_en_fuente` and `parcial` stayed
  `false` (Manta 2025 gave USD 32.4-42.5 M across runs; a pass held ~210
  distinct processes out of 253). The summary now sweeps the pages repeatedly
  without the page cache, de-duplicates by OCID, sums in OCID order and reports
  `parcial=true` unless as many distinct processes as `total_en_fuente` were
  collected. Concurrency drops to 2, a rate-limited host stops the sweep (the
  429 `Retry-After` is still honoured by the shared retry), requests are capped
  (6 passes, 150 s), `paginas_fallidas` / `solicitudes` are returned, and the
  distinct rows already collected are kept 15 min in memory so a repeat call
  resumes from them and converges on the full set.
  `monto_total` sums the OCDS `amount` (awarded value when the process has one,
  else the estimated value); `presupuesto_total` sums `budget` separately.
- **Census 2022: search inside the tabulados.** `search_archivos(fuente="censo")`
  matched only file names plus one hand-written ICT description. A committed
  index (`helpers/data/censo_tabulados_index.json`, 19 workbooks, 282 tables)
  now records, per sheet, the table title, geographic levels (provincia,
  cantón, parroquia) and column headers, with each file's URL, SHA-256, size
  and extraction date. Queries such as `computadora`, `discapacidad`, `agua
  potable`, `tablet` or `parroquia` match on those and the results carry
  `tablas_coincidentes` (sheet, title, levels, columns) and `tablas_total`;
  files whose label matches rank first. If censoecuador.gob.ec is unreachable
  (network error or HTTP 5xx) the tabulado list comes from the index with an
  `aviso`; 403/404 still raise. No workbook is downloaded at query time.
  Refresh with `uv run python scripts/build_censo_index.py` (also
  `python -m helpers.censo_index_build`; workbooks above `--max-mb`, default
  25, are skipped and listed under `omitidos`).
- **`search_anda`: faster access checks, new default `verificar_acceso="auto"`.**
  The check of each result's real download page (up to 2 requests each) made a
  50-result search ~70 requests. Now: catalog pages are fetched concurrently,
  probes run 8 at a time, answers are cached per study on disk for 7 days
  (keyed by id + the catalog's `changed` date; the 6 h memory cache stays), and
  `form_model=public` (ANDA's login wall) is classified from the catalog
  without a probe. `"auto"` (default) verifies only the first 10 results and
  marks the rest `tipo_acceso: "desconocido"` with `nota_acceso` and a top-level
  `aviso_verificacion`; `true` verifies all of them, `false` trusts the catalog
  flag (both unchanged). Live, `search_anda("encuesta", limit=50)`: 5.1-5.4 s and
  71 requests before; auto 3.4 s / 23 requests cold and 2.8 s / 3 warm; `true`
  4.0 s / 69 cold.

- **`get_bce_iem_table`: multi-row headers and month rows in "tabla_larga".**
  `iem-451-e` (consumer confidence, bulletin 2095) returned headers such as
  `["Período (5)(6)\\Variable","","TOTAL NACIONAL","","","URBANO",...]` and only
  the January rows. The parser took the first header row as the whole header
  and read the year column as the period, but the source puts the year only on
  each January row (months below, in an unnamed column) and spreads group names
  over merged cells. Fixed for the ~40 IEM tables that share this shape
  (loans/rates, foreign trade, oil, prices, employment, public finance,
  construction, confidence):
  - Merged header rows are flattened (`"TOTAL NACIONAL — Confianza del
    Consumidor"`, footnote markers like `(3)` dropped, extra key
    `niveles_encabezado`).
  - Year and month columns merge into one `Período` (`2024-01`; `2024` for
    annual rows; `2022 Enero - Marzo` for quarter ranges); `Febrero`-only rows
    after `2026 Enero` inherit the year. `desde`/`hasta` and `rows` now apply
    to those periods.
  - Footnote rows are excluded and one-cell banners (`Porcentaje del PIB`,
    `A diciembre`) become a `Bloque` column when a table has several blocks.
  - Unchanged: `formato`, `filas`, `filas_totales`, `truncada`, and cell
    values. Only the header names and the leading period cell(s) changed.

- **ANDA: availability and download now agree.** `search_anda` said the 2022
  Census (catalog 1085, `ECU-INEC-CTIMA-CPV-2022-V1.6`) had microdata and
  `download_anda_microdata` returned `total_archivos: 0`. The catalog marks
  it `direct`, but its "Obtener microdatos" page lists a single resource that
  is an *External link* to `censoecuador.gob.ec/data-censo-ecuador/`; the old
  parser only looked for ANDA-hosted `/download/` links and read that as
  "nothing attached" (a few defunciones generales and hospital-beds studies
  do the same). The three ANDA tools now classify the study from its real
  download page:
  - `tipo_acceso`: `directo` (files in ANDA), `enlace_externo` (ANDA only
    links out), `registro` (ANDA login), `solicitud` (request to INEC),
    `ninguno` (explicit "Data Access Not Available" or no resources), and
    `desconocido` when the check fails and the catalog flag is all there is.
  - `download_anda_microdata` returns `enlaces_externos` next to `archivos`,
    a `motivo`, and a `siguiente_paso` pointing at `search_archivos(fuente=
    "censo")` or `get_inec_estadistica_files`.
  - `search_anda` verifies each result (2 requests per study with microdata,
    6 h cache, 6 in parallel; `verificar_acceso=false` skips it) so
    `microdatos_disponibles` means "there is a way to get it" and agrees with
    the download tool. `get_anda_survey_info` reports the same fields.
- **Census 2022 results tabulados via `search_archivos(fuente="censo")`.**
  The source read `censoecuador.gob.ec/data-y-resultados/`, which is now a
  real 404 page with only the site's navigation, so it listed ~36 unrelated
  links and no tabulado. It now reads `/resultados-censo/` and
  `/data-censo-ecuador/` (~100 files): the thematic tabulados in XLSX and
  CSV-in-ZIP (población, vivienda, hogar, including *Uso de las Tecnologías de
  la Información y Comunicación*: mobile phone, internet, computer/laptop and
  tablet by province and cantón), microdata by cantón/sector/manzana (CSV,
  SPSS, REDATAM) with the 2010 and 2001 censuses recoded to 2022 geography,
  and the dictionaries. Each file carries `tipo`, `anio` and, for tabulados,
  `tema`; every query word must match (so `internet` or `tabulado hogar`
  work), and http links are normalised to https.
- **Supercías financials build survives the client closing the session**: on
  Windows, closing a stdio client killed the 15-20 minute rebuild, and the
  lock it left blocked every retry for 45 minutes. The server now launches the
  build detached (its own session on POSIX; outside the client's job object
  on Windows when the job allows it, otherwise detached only, with a
  warning). The lock already held the build's PID; it is now read, and a lock
  whose PID is no longer running is reclaimed at once, by the server's status
  check and by the next build.
- **Sector quartiles replace Supercías' sector means**: `indicadores_sector.csv`
  holds plain means that a few extreme filings dominate (manufacturing 2023:
  current ratio 23.7 against a median of 1.48, gross margin -1,245 against
  0.41) and only covers 2018-2023, so it is no longer downloaded. The build
  computes p25/median/p75 of every ratio per CIIU level-1 sector and year from
  the ranking itself (table `cuartiles_sector`, sectors with at least 5
  filings). `get_financials` adds `cuartiles_sector` to each year for the main
  ratios (shown next to each ratio in the text view), and `search_ranking`
  with `ciiu_n1` returns them for every ratio; `get_sector_benchmark` (not
  used by any tool before) returns them too.
- **Ratios Supercías could not calculate are NULL, not 0**: 85% of trade
  companies "had" a 0 operating margin in 2023. A 0 becomes NULL when the row
  has no ratios at all, when the ratio's denominator (sales, assets or
  equity) is 0, or for ratios with no real zero for an operating company
  (current ratio, acid test, turnovers, coverage, leverage, gross and
  operating margin, collection and payment days). Ratios that can really be 0
  (long-term debt, financial-cost burden, a profit rounding to 0.00) keep it.
  `margen_operacional`, `per_med_cobranza` and `per_med_pago` also have no
  consistent scale, even at the sector median, and no conversion recovers
  them; they are kept as published and flagged in the tool descriptions,
  `get_sector_benchmark` and `search_ranking` notes. Schema version 4: a
  version-2 or 3 DB keeps being served, flagged, while the new build runs.
- `helpers/tls.py`: the "valid through 2026-11-05" note is datosabiertos.gob.ec's
  certificate (still correct); the comment now says so and adds
  mercadodevalores' separate `*.supercias.gob.ec` certificate (valid to
  2027-03-05), both checked live.

## 0.15.0 — 2026-11-07

85 tools in the default profile (`get_resumen_compras` is new) and eleven
new sources behind existing selectors; every structured response now has a
size ceiling, a common pagination block and file links, and cached catalogs
answer with their last good copy when the source is down.

- **Ministry sources, no new tools.**
  - `search_capas_geo` / `get_capa_geo_datos` gain `fuente="msp"`: nine
    curated layers of the Ministry of Public Health's ArcGIS Online org
    (6,411 public-network facilities, 18 sexual and reproductive health
    indicators by canton 2018-2026, visits and discharges by facility,
    fertility, COVID vaccination by canton...), with filters and grouped sums.
  - `search_archivos` gains `msp_precios` (every medicine ceiling-price
    revision since 2016), `arcotel_series` (the newest XLSX of each of 25
    ARCOTEL statistical series, each with full history), `mit_vias` (MIT's
    daily state-road status report) and `minedec_bases` (AMIE registers by
    school year 2009-2025 in XLSX and CSV, plus thematic files).
  - RESEARCH and ROADMAP record what stays out: MSP's Nextcloud shares and
    LOTAIP's national portal (unreachable from outside Ecuador), MSP's
    Power BI reports (unlicensed), Interior's statistics site (Incapsula),
    and housing (moved into MIT, API behind a login, CKAN frozen in 2021).

- **CFN, FEDEXPOR and AEADE as sources, no new tools.**
  - `list_catalogo` / `get_sut_indicador_schema` / `query_sut_indicador`
    gain `fuente="cfn"`: the Corporación Financiera Nacional's public Power
    BI report (credit lines, disbursements and operations by province,
    monthly financial statements, investments, Fondo Nacional de Garantías
    guarantees), 167 fields, on its own cluster. A query whose rows come
    back without a column descriptor now raises a clear error instead of a
    `KeyError`.
  - `search_archivos` gains `fuente="fedexpor"` (the monthly Expordata
    foreign-trade report, Google Drive links with a direct-download form)
    and `fuente="aeade"` (73 monthly vehicle-sales bulletins and the sector
    yearbooks).

- **Three new sources, no new tools.**
  - `search_capas_geo` / `get_capa_geo_datos` gain `fuente="igm"`: the
    Instituto Geográfico Militar's GeoServer, 737 open WFS layers of official
    cartography (68 national 1:1M from 2024, 505 at 1:50,000, 164 at
    1:25,000; the reserved workspace is left out). `categoria` picks the
    scale; samples carry attributes only, since one province is ~1.5 MB.
  - `search_archivos` gains `fuente="turismo"`: the monthly tourism figures
    bulletins (12 PDFs, November 2025 to October 2026), listed from
    produccion.gob.ec's WordPress media API since the Ministerio de Turismo
    domains no longer resolve.
  - `get_serie_internacional` gains `fuente="ember"`: Ember's electricity
    data through Our World in Data's electricity-mix explorer (no key; CC BY
    4.0), 56 metric/source views, yearly or monthly from 2019. The monthly
    by-source view is empty upstream, so it is assembled from the
    single-source series.
  - The Registro Oficial stays out of scope; the ROADMAP says so.

- **New tool `get_resumen_compras`** (85 tools in the default profile): one
  buyer's SERCOP procurement in a year, summarized. It pages through the
  OCDS search filtered by buyer (up to 300 processes, marked `parcial` past
  that) and totals processes, amount and budget per institution, by
  procedure type, by month and by supplier. Per-buyer summaries were the
  main procurement gap against other Ecuadorian MCP servers. The smoke run
  summarizes the buyer of the contract it already checks.
- **Uniform response contract (MCP_ARCHITECTURE Fase 6).** Every tool's
  structured response now has a byte ceiling (`ECUADOR_MCP_MAX_RESPONSE_BYTES`,
  200 KB by default): past it the main list is trimmed and the cut is
  declared in `metadatos.truncado`. `metadatos.paginacion` states the next
  page in one shape (`estilo` offset or page, `actual`, `total`, `hay_mas`,
  `siguiente`) whenever a tool's payload says how it pages. File lists
  (`archivos`, `files`, `resources`) also come back as MCP `resource_link`
  blocks after the text block; the JSON is unchanged.
- **Last good copy when a source is down.** Cache entries now outlive their
  TTL by up to 7 days; `get` still ignores them, but when a refresh fails
  the persisted catalogs (BCE indices, IEM and BCEData tree, CEPALSTAT tree,
  INEC topics and categories, SGR SITREP index and library, Superbancos
  sections) answer from that copy and say so: `metadatos.frescura` becomes
  `"obsoleta"` and `metadatos.respuesta_obsoleta` gives the copy's date, the
  catalog and the failure.

## 0.14.0 — 2026-11-07

84 tools in the default profile: `read_zip_member` and `get_cenace_boletin`
are new, `get_energia_ecuador_snapshot` is removed.

- **New tool `read_zip_member`** (84 tools in the default profile). It reads
  one CSV/TSV/TXT or XLSX/XLS/XLSB/ODS file inside a remote .zip as a table,
  fetching only that member's bytes through HTTP Range requests, so an agent
  can open, say, one of the 90 CSV tables in INEC's ENDI R3 tabulados ZIP
  without the server downloading the archive. Caps: 5 MB compressed per
  member, 5 MB decompressed for text (marked truncated), 20 MB for
  spreadsheets; stored and deflate only, no encryption. Every
  Range answer must be a 206 starting at the requested offset, and the
  CRC32 is checked when the member is read in full. `list_zip_contents` and
  `read_zip_member` share the central-directory fetch; the listing's output
  is unchanged. The smoke run chains the two on the first member.
- **`read_zip_member` reads report tables as tables.** INEC's tabulados open
  with a title block and carry hundreds of empty columns; ENDI R3's T1_i1
  has its header on row 8 and 663 empty columns. The header is now the
  first row at least half as full as the fullest of the first 30 (the
  title rows come back as `preamble`), lines the source quoted whole are
  split back into fields, and empty columns are dropped. `skip_rows=0`
  keeps row 1 as the header; a plain CSV comes back unchanged.
- **ZIP64 in `list_zip_contents` and `read_zip_member`.** Archives past 4 GB
  or 65535 entries used to be refused; both tools now read the ZIP64 end
  record (fetching it separately when it falls outside the tail) and the
  ZIP64 extra field of each member.
- `get_inec_estadistica_files` and `get_inec_publicacion_archivos` point to
  `list_zip_contents` → `read_zip_member` when a result has ZIP links, and
  the Examples page gains the ENDI case.
- **Smoke run back to green.** The IESS certificate timing out on GitHub
  runners is classed as degraded (`iess_certificado_timeout`); the CKAN chain
  accepts the documented "sin DataStore" answer; the Superbancos check no
  longer pins a year; the SERCOP chain picks a search hit with a title.
  `get_contrato_info` reads release packages too and, when the record API
  returns neither, names the keys it did return. `.mcpbignore` drops
  `.mypy_cache/`.

- **Every tool now publishes an `outputSchema` and returns a `metadatos`
  block.** Each tool's return is typed with one of six result families
  (`helpers/result_types.py`: búsqueda, listado, archivos, serie, tabla,
  ficha), so the SDK publishes the schema and validates `structuredContent`
  against it. Tools that did not build `metadatos` themselves get it from
  what the response already says (`source`, `url_fuente`), with the tool
  name as `esquema.nombre`; unknown dates stay `null`. The published schema
  is compact so `tools/list` stays inside its budget (97k of 110k
  characters).
- **Shared HTTP layer and a disk cache.** `helpers/http_client.py` gives
  one client factory (timeout by profile, User-Agent, geo proxy) and one
  retry policy (429/5xx with capped `Retry-After`, per-host cooldown).
  SERCOP is the first client on it. `TtlCache(persist=...)` keeps expensive
  catalogs in `data/cache/` across restarts: BCE index pages, the BCEData
  tree, the IEM catalog, the SGR library and SITREP index, the Superbancos
  sections, INEC topics and the CEPALSTAT tree. `ECUADOR_MCP_DISK_CACHE=0`
  turns it off.
- **The daily smoke run calls all 83 public tools** (59 before). Tools that
  need an id are reached through list → get chains with ids found live; a
  fixed public RUC covers the SRI, IESS and Supercías lookups. ARCONEL's
  report site answering 500 is now classed as a known upstream outage.

- **Removed `get_energia_ecuador_snapshot`** (83 tools in the default
  profile). It read the 2024 rationing schedules of energia-ecuador.com from
  one Wayback Machine capture, and the Wayback Machine stopped returning that
  snapshot. The EEQ and Centrosur archives in `search_cortes` cover the same
  2024 crisis from the utilities' own files.
- **ARCONEL's own ArcGIS server** in `search_capas_geo`/`get_capa_geo_datos`
  (`fuente="arconel"`, 12 layers now): it answers again, so the catalog adds
  monthly gross/net production and fuel use by plant (220,121 rows each,
  January 1999 to August 2026; May-December 2024 is missing at the source),
  public-lighting luminaires by distributor, province and lamp type
  (1999-2026), the 730-plant SISDAT register, distribution substations and
  subtransmission lines. `get_capa_geo_datos` gains `sumar` and `agrupar`
  for server-side sums by group (ArcGIS `outStatistics`), so yearly
  national production is one call instead of hundreds of 500-row pages.
  The server's own billing and loss layers answer every query with 400, so
  the Esri-cloud copies stay.
- **Every MSP epidemiological gazette series** in
  `search_archivos(fuente="msp")`: 18 series and about 3,500 PDFs from 2013
  on (inmunoprevenibles, vectoriales, piel/reemergentes, indicadores,
  general, ETAS, IRAG, brotes, efectos tóxicos, respiratorias, zoonóticas,
  muerte materna and neonatal, tuberculosis, desnutrición, VIH, fiebre
  amarilla, SIVE-Alerta), instead of inmunoprevenibles only. One paged
  WordPress search finds the ~110 archive pages and each is classified by
  slug; files carry `serie`, and `semana` now reads every naming convention
  MSP has used, reporting the last week of cumulative files with
  `semana_desde`. A series named in `query` limits which pages are fetched,
  and a page that fails is reported in `paginas_con_error` instead of
  failing the call. `helpers/msp_gacetas_inmunoprevenibles_client.py` is
  replaced by `helpers/msp_gacetas_client.py`.
- **Superbancos: eight more sections** in `list_archivo_secciones`/
  `get_archivo_seccion` (`fuente="superbancos"`, 12 now):
  `indicadores_solidez` (CAMEL, morosidad, liquidez, solvencia and IMF FSI
  tables, monthly since 2003), `volumen_credito`, `boletines_series`,
  `boletines_otras_entidades`, `cartera_depositos` (CAPCOL),
  `finanzas_verdes`, `seguridad_social` (IESS, ISSFA, ISSPOL, SCPN, closed
  pension funds, BIESS) and `estudios` (~580 PDFs). The OneDrive crawl now
  follows lazily revealed subfolders to any depth and retries a folder
  once on a 502 or timeout.
- **Fix: Superbancos OneDrive folders were empty.** The site's plugin began
  answering 200 with an empty body unless the request carries the site's
  `Origin` or the page as `Referer`, which had silently cut
  `boletines_financieros` and `servicios_financieros` back to their static
  tables (`servicios_financieros`: 39 files instead of 663). Both headers
  are sent now.
- **Smithery dropped**: `scripts/publish_smithery.py` is gone and the docs no
  longer list Smithery as a channel. It stopped accepting updates on
  2026-10-17, so releases go to PyPI, the MCP Registry, the `.mcpb` asset,
  LobeHub and Glama only.
- **ARCONEL and CELEC ArcGIS layers** in `search_capas_geo`/`get_capa_geo_datos`
  (`fuente="arconel"`, `fuente="celec"`): the distributor energy balance and
  losses by month (January 1999 to April 2024), billing, collection,
  subsidies and customers by distributor and consumption group (1999-2025),
  355 plants, transmission lines, substations and service areas; CELEC's 40
  plants and its March 2025 transmission network. Survey123 layers on CELEC's
  portal are excluded on purpose. For these sources `get_capa_geo_datos`
  gains `filtro` (an ArcGIS SQL where clause) and `offset`, returns up to 500
  rows with `total_features_en_capa`, `hay_mas` and `campos`, converts dates
  and repairs double-encoded text ("CNEL-BolÃ­var"). ARCONEL's own ArcGIS
  server, which holds the per-plant monthly production, did not answer in
  October 2026, so only its Esri-cloud copies are listed. New client
  `helpers/arcgis_client.py`.
- **Maintenance outage notices** in `search_cortes`/`get_cortes_horarios`
  (`distribuidora="emelnorte"`, `"elecgalapagos"`, `"eeasa"`): each notice is
  one `archivo` and its rows add `motivo`. Emelnorte and ElecGalápagos read the
  100 latest WordPress posts (ElecGalápagos rows carry the island in `zona`
  and handle the three layouts its notices have used, overnight jobs
  included); Emelnorte notices published only as images return the image
  links in `imagenes`. EEASA reads its `/trabajos-programados/` page (the old
  `/suspensiones-programadas/` now returns "Page not found"), current notices
  only. New client `helpers/cortes_programados_client.py`.
- **ARCONEL's published files** in `list_archivo_secciones`/`get_archivo_seccion`
  (`fuente="arconel"`): `estadistica` (yearbooks 1990-2025 and the Atlas),
  `mapas`, `balances` (the current Balance Nacional de Energía Eléctrica,
  July 2026 at the time, plus the multi-year balance, coverage and per-capita
  consumption), `tarifas` (2023-2026 tariff schedules, cost and subsidy
  reports) and `regulaciones` (the 51 regulations and resolutions in force,
  by topic). New client `helpers/arconel_publicaciones_client.py`.
- **New tool `get_cenace_boletin`** (84 in the default profile): CENACE's
  "Boletín y Estadística Mensual de Transacciones Comerciales", January 2019
  onward. With no `mes` it lists the issues (optionally one `anio`); with
  `mes=YYYY-MM` or `"ultimo"` it returns the issue's text page by page:
  production by resource, commercial demand by distributor, average prices
  and the transactions with Colombia and Peru, none of which is in CKAN.
  CENACE publishes the issues only as FlipHTML5 flipbooks; the tool reads the
  index `boletines.xlsx` and each book's search index
  (`files/search/search_config.js`), so tables come back as text rows. New
  client `helpers/cenace_boletin_client.py`; added to the smoke run.
- **CENACE Biblioteca** in `list_archivo_secciones`/`get_archivo_seccion`
  (`fuente="cenace"`): about 2,480 PDFs in 11 categories, among them the
  monthly executive reports (2016 onward), annual and operating reports, CO₂
  emission factors and the transmission-unavailability reports. New client
  `helpers/cenace_biblioteca_client.py`, which reuses the download-monitor
  category scan from the Educación Superior library.
- **infoMIES on OpenSSL 3.5**: `search_infomies_bases_mensuales` and
  `search_infomies_boletines_zonales` failed on the Render image
  (`python:3.14-slim`) with `DH_KEY_TOO_SMALL`, because
  `info.desarrollohumano.gob.ec` offers a 1024-bit DH key. The host joins the
  `SECLEVEL=1` list in `helpers/tls.py` (certificate still verified), and
  `download_bytes` now applies that list to the client it creates.
- **infoMIES is geoblocked from datacenters**: from Render and the GitHub
  runners the same host never completes the TCP handshake (30 s timeout), so
  it joins the geo-proxied hosts and both infoMIES tools join
  `GEOBLOCKED_TOOLS` (hidden with `ECUADOR_MCP_HIDE_GEOBLOCKED=1` and no
  proxy). A failed connection now names the host and failure kind instead of
  an empty error, and the smoke run reports it as `infomies_geoblock`
  (skipped without a tunnel) rather than a failure.
- **Supercías ranking covers every published year (2008-2025)**:
  `search_ranking` and `get_financials` used to see only the last five fiscal
  years because the build deleted the rest of `bi_ranking.csv`. The build now
  keeps all of it (388.5 MB DB instead of ~220 MB; `ECUADOR_MCP_SUPERCIAS_YEARS=N`
  keeps only the last N years) and rejects a build with a year missing in the
  middle. Both tools check the requested `anio` and answer with the available
  years when it isn't loaded; `get_financials` gains `desde`/`hasta`. Older years
  carry fewer columns (ratios from 2018, CIIU from 2009): sorting by a ratio or
  filtering by CIIU in a year without them returns an error that says so, and
  `search_ranking` adds a `notas` line. Companies without a financial statement
  that year (NULL `posicion_general`, mostly 2008-2018) now sort last instead of
  first and are flagged in `get_financials`. `metadatos.base_local` gains
  `anios_disponibles` and `actualizacion_pendiente`. Schema version 3: a
  version-2 DB keeps being served, flagged, while the full-history build runs.

## 0.13.0 — 2026-10-17

No new tools (83 in the default profile): new data behind existing selectors
(five international sources, the Consejo de la Judicatura dashboards) and a
hardening pass from a full code review and the live smoke run.

- **`get_serie_internacional` gains five `fuente` values**: `comtrade` (UN
  Comtrade public preview: bilateral trade in USD for one period per call,
  capped at 500 rows, 429 retried automatically), `imf` (IMF SDMX: CPI,
  exchange rates, balance of payments, fiscal and monetary flows; a short key
  such as `ECU` is a country prefix), `who` (WHO Global Health Observatory
  indicators by sex), `ilo` (ILOSTAT labour statistics; short keys are padded
  with wildcards) and `unhcr` (refugees and asylum seekers hosted in Ecuador,
  by year and origin). All keyless and Ecuador by default; `wdi`, `irena` and
  `xm` are unchanged. `imf`/`ilo`/`who` list their flows or indicators when
  `indicador` is empty. New clients `helpers/{comtrade,imf,who,ilo,unhcr}_client.py`
  plus `helpers/intl_http.py` (429/5xx retry) and `helpers/sdmx_json.py`.
  Hardening after the first cut: `intl_http` retries connect/DNS/read errors
  (not only timeouts), names the source in the final error, honours a
  `Retry-After` hint (seconds or HTTP-date) only on a 429; the IMF client maps
  an unknown flow (404) and a rejected key (400) to clear errors; `sdmx_json`
  raises on an inconsistent series key or an observation outside the period
  list; WDI pages through multi-page answers; UNHCR results carry `truncado`
  when the 10-page cap cuts the data.

- **Consejo de la Judicatura — Estadística Judicial** (`fuente="judicatura"` in
  `list_catalogo`, `get_sut_indicador_schema` and `query_sut_indicador`): ten
  live Power BI dashboards of the Portal de Estadística Judicial (audiencias,
  boletas, capacitaciones, destituciones, escritos, mediación, notarial,
  productividad de jueces, remates judiciales, SUPA) through the SUT Power BI
  client. Each indicator can carry its own Power BI cluster (`base`), schema
  discovery reads `Aggregation` fields (`[suma]`/`[promedio]`) and falls back
  to scanning the report layout for newer report formats, and one-column
  results decode correctly. `medidasdeproteccion` (key does not resolve) and
  `causas` (empty page) are not included. `fuente` defaults to `sut`, so
  existing calls are unchanged. `query_sut_indicador` also escapes `'` as `''`
  in the Power BI literal, clamps `limite` to 20000, reports `limite`/`truncado`,
  and raises on a Power BI error body instead of returning zero rows.

- **Previews and downloads** (`csv_reader` and the tools on top of it):
  - European decimals: a column of `1,234`-style cells is no longer read as
    European notation (that is a US thousands group, and the conversion shrank
    values 1000x). A column needs one unambiguous cell such as `7.760,2` or
    `168,15`; once it qualifies, only cells matching the pattern are converted,
    `1.000`-style whole numbers included.
  - Spreadsheet and PDF parsers (openpyxl, xlrd, pyxlsb, odfpy, pypdf, and the
    Centrosur/EEQ outage PDFs) run in a worker thread under a 60 s bound
    (`csv_reader.run_parser_off_loop`), and the SSRF guard's DNS resolution is
    off the event loop too, so a huge or malformed file no longer stalls every
    other request. The outage-PDF parsers cap at 200 pages and turn pypdf
    errors into a clear message; Centrosur extracts each page once and an
    unlabelled page inherits the nearest preceding schedule.
  - `.xlsx`, `.ods` and `.xlsb` files that would expand past 200 MB are
    rejected; `read_pdf` page ranges are clamped to the document; CSV/JSON
    previews no longer turn into mojibake when the 5 MB cap cuts a multibyte
    character (cp1252 is tried before latin-1); `__MACOSX` resource forks are
    skipped when picking an archive member.
  - `download_bytes` treats `Content-Length` as advisory (an overstated or
    malformed header no longer makes `download_resource` refuse a fully
    received file); a truncated `.xls`, a corrupt `.tar.gz` and an unsafe URL
    give the same actionable error as the other formats; `list_zip_contents`
    ends cleanly on a short central directory and its ranged requests honour
    `ECUADOR_MCP_GEO_PROXY`.
  - `preview_resource_data` classifies on the URL path (a `?token=` query no
    longer hides the extension); `download_resource` with `format="text"` no
    longer attaches the base64 file to the structured payload.
  - `investigate_dataset` picks the first resource whose format or extension
    is previewable without any network call and sniffs Content-Type only for
    the unlabelled ones, at most 25 and five at a time (150 mislabelled files
    used to mean 150 serial HEAD requests). It and `detect_series_pattern` let
    `download_bytes` own the download session, so the project User-Agent and
    the geo proxy apply to the file host.

- **Security and privacy**:
  - `log_tool` logs only parameter names at INFO (values moved to DEBUG), so
    RUCs, cédulas and free-text queries stay out of hosted logs; `LOG_LEVEL`
    governs Uvicorn's loggers too.
  - The per-client rate limit drops idle client keys; behind a reverse proxy,
    set `FORWARDED_ALLOW_IPS` (Uvicorn's own variable) so clients get separate
    quotas (see docs/DEPLOYMENT.md).
  - SSRF guard: CGNAT (`100.64.0.0/10`) and NAT64 targets are refused, and a
    rejection answers with a generic message instead of the resolved private
    IP. An empty `CKAN_INSECURE_TLS` no longer disables TLS verification; the
    unreachable `verify=False` fallbacks in the SRI and IESS certificate
    clients are removed; CKAN `groups`/`organization` filters are quoted.
  - `get_aviso_aeronautico`/`get_aip_aerodromo` refuse an ICAO designator
    that is not exactly four letters or digits before building any URL;
    `list_sat_tsunami` caps its `limit`; `ECUADOR_MCP_DATA_DIR` is resolved to
    an absolute path; an empty `*_API_URL` override falls back to the default.

- **BCE**:
  - `get_bce_iem_table`: a data row such as `Banano | 1500 | 2300` can no
    longer be mistaken for the period header (years are bounded to 1900..next
    year and only text, date or integer cells count); a sheet without a real
    period header falls back to the layout preview.
  - When the "Últimas publicaciones" page or the historical archive cannot be
    read, `get_bce_iem_table`/`search_bce_iem` serve the bulletin list without
    caching it for 24 h and report `fuentes_fallidas`; `search_indicadores_bce`
    (índices), cuentas nacionales and precios/comercio exterior likewise report
    `paginas_fallidas`, and the catalog snapshot is never cached after a failed
    bundle.
  - `get_bce_indicador_diario` flags `truncado`/`observaciones_en_rango` when a
    date window is cut to 366 rows and rejects dates that are not `YYYY-MM-DD`.

- **Honest results instead of empty successes**: scrapes that find no
  sentinel structure (Contraloría, ARCSA, INEVAL, EEQ, SRI, CENACE) raise or
  skip caching; ANDA raises when the CSRF token is missing instead of
  reporting "no microdata"; ArcGIS error bodies raise instead of caching an
  empty list and `list_risk_events` returns the newest events first;
  `list_instituciones`/`search_regulaciones` report `hay_mas` when the page
  cap was reached; `get_cepalstat_indicador` raises on an ambiguous partial
  country name; `search_ecuador` gives each source a 20 s deadline; ten tools
  that caught only `ValueError` now wrap transport errors in the same Spanish
  `ToolError` as the rest. Also: HTML entities are unescaped in Centrosur,
  CENACE and Energía Ecuador titles; SERCOP and IG-EPN default the year in
  Ecuador time; INEC sessions send the project User-Agent and category
  pagination tolerates a page past the end; `find_cantones`/`find_parroquias`
  match an all-digit filter against the zero-padded code (so `"1"` is Azuay,
  not every province containing a 1) and two blank rows left
  `parroquias_urbanas.json`; `ecuador://fuentes` lists only the tools
  registered in the running profile.

- **Smoke-run follow-ups**: `get_regulacion_info`/`get_institucion_info`
  accept gob.ec's one-element list answer for a single id again (the stricter
  lookup had turned regulation 5051 into "not found"); `list_catalogo` for
  `bce_diarios` no longer crashes on an indicator row without a date; the
  smoke classifier treats a 5xx as "known degradation" only for the listed
  hosts and a Supercías connect timeout (both hosts drop datacenter
  connections) as a known geo-block instead of a failure.

- **Supercías financials build**: retries the final `os.replace` for up to
  ten seconds when a Windows reader holds the database open instead of
  discarding the build; caps each export file at 1 GB, checks for 2 GB of free
  space first and removes partial CSVs on failure. `sgr` event locks and
  `bce_client` revision observations are bounded.

- **Server and packaging**: every tool is annotated `-> CallToolResult`, so
  tools/list no longer advertises an empty `{"type": "object"}` output schema
  (structured content unchanged); the compose healthcheck follows
  `MCP_SSL_CERTFILE`; the Docker image pins `uv`; the standalone scripts import
  `helpers` from any working directory; Python 3.14 added to the classifiers;
  `.mcpbignore` drops `web/`, `glama.json`, `server.json`, `.env.example` and
  `quality_reports/` from the MCPB bundle; tests refresh module-level asyncio
  locks per test.

- **CI**: every workflow declares `permissions: contents: read` at the top
  (publishing jobs keep their own `id-token`/`contents: write`); third-party
  actions are pinned to commit SHAs (Dependabot keeps them current); the
  `pypi` and `mcp-registry` jobs run only on a published release, so
  `workflow_dispatch` builds and tests without publishing; `mcp-publisher` and
  `@anthropic-ai/mcpb` are pinned and the `mcp-publisher` tarball is checked
  against its release SHA-256; the smoke test's geo tunnel fails with a clear
  message unless `GEO_SSH_KNOWN_HOSTS` is set and always uses
  `StrictHostKeyChecking=yes`.

- **Docs**: README's compose instructions set `MCP_AUTH_TOKEN` (or copy
  `.env.example`) first, since `docker-compose.yml` defaults to
  `MCP_REQUIRE_AUTH=1` and an empty token crash-looped the container;
  docs/DEPLOYMENT.md gains the canonical environment-variable table covering
  everything the code reads, README links to it and `.env.example` lists the
  same variables; CONTRIBUTING.md carries the project scope, layout, commands,
  conventions and release steps (docs/ROADMAP.md and docs/RESEARCH.md cite it
  instead of the gitignored AGENTS.md); `docs/TOOLS.md` states the real count
  (83 public tools plus 2 maintenance tools) and lists
  `get_certificado_cumplimiento_patronal`; the server instructions mention the
  `explorar_tema` prompt; the SRI RUC tool argument docs are in English.

- **Site**: the Atlas renders with Jinja2 autoescape on; Spanish copy uses the
  masculine "tool" and Spanish number formatting, English copy American
  spelling and translated institution names; Google Fonts load through
  `<link>`; canonical, hreflang and `og:url` tags; skip link, labelled search
  input and visible search focus ring; smooth scrolling respects
  `prefers-reduced-motion`; the sitemap no longer carries a build-time
  `<lastmod>`; `web/README.md` describes the real Pages setup (`gh-pages`
  branch) and CSS sources.

## 0.12.0 — 2026-10-10

- **Internal robustness** (no behaviour change for callers): BVG, BVQ and CNE use
  one lock per section/process instead of a global one, and a CNE sub-category
  that fails is skipped with a warning and not cached; the Energy Ministry and
  ANT clients run their requests concurrently under a bound of 4 (Energy now also
  checks `source_url` hosts); `ckan_client.search_datasets_by_filter` replaces
  the private CKAN calls in `ant_client`. More tests for `bolsas_common` and the
  new `fuente` values.

- **EP Petroecuador** (`fuente="petroecuador"` in `list_archivo_secciones` /
  `get_archivo_seccion`): the 8 sections of "Cifras Institucionales"
  (financial statements, monthly and annual statistical reports 2006 onward,
  field production, prices, dispatches, refining, WTI, risk reports) with
  their PDF links. New `helpers/petroecuador_client.py`.
- **Ministerio de Ambiente y Energía** (`list_archivo_secciones` /
  `get_archivo_seccion`, `fuente="energia"`): four sections read from the
  ministry's WordPress media library (`ambienteyenergia.gob.ec`): hydrocarbon
  statistics (crudo/derivados yearbooks 2002-2024 with gaps, plus the 2024
  field production matrix), mining exports and tax revenue, 2020-21 weekly
  mining reports, and the Balance Energético Nacional 2018-2025. Links only.
  The ARCERNNR host (`arcernnr.gob.ec`) and `recursosyenergia.gob.ec` do not
  resolve and `controlrecursosyenergia.gob.ec` serves no content, so the
  ministry's current site is the only source.
- **New tool `search_siniestros_ant`**: road-crash (siniestros de tránsito)
  data from ANT records. `ant.gob.ec` and `ecu911.gob.ec` drop the TLS
  handshake for every client, so the tool combines INEC's quarterly/annual
  "Siniestros de Tránsito" releases (tabulados XLSX, open-data ZIP,
  dictionary, technical note; file links for the newest ones) with CKAN
  datasets (INEC ANET 2019, SPPAT road deaths 2016-2021, the ANT
  organisation's licence and speed datasets). Each source fails
  independently. Helper: `helpers/ant_client.py`.
- **CNE (electoral data)**: `list_archivo_secciones` / `get_archivo_seccion`
  take `fuente="cne"`. One section per election process, 2002-2025 (19), each
  listing dictionaries, political organizations, candidates, the electoral
  roll by parish and the results by parish from
  cne.gob.ec/estadisticas/bases-de-datos/ (SPSS `.sav`, up to 77 MB; the
  Incapsula block seen on 2026-09-06 is gone, checked 2026-10-10). Returns
  links with `grupo`, `descargas` and `tamano`; the files are not parsed.
- **Bolsas de valores** (`list_archivo_secciones`, `get_archivo_seccion`):
  two new `fuente` values. `bvg` is the Bolsa de Valores de Guayaquil (4
  sections: trade-by-trade history since 2019 for acciones, obligaciones,
  papel comercial, titularizaciones, bonos del Estado, notas de crédito and
  cetes; dividendos since 2002; valores permitidos; ofertas públicas). `bvq`
  is the Bolsa de Valores de Quito's public statistics (10 sections, ~45
  XLS/XLSX/PDF files: cotizaciones históricas, emisiones, renta variable,
  sector público, boletines, vectores de precios, emisores). Both lists carry
  `modificado` (HTTP Last-Modified) and `tamano_bytes` per file, because the
  exchanges overwrite the same URL (checked 2026-10-10: trading files rebuilt
  on 2026-10-08; BVG dividends 2026-08-05; BVQ facturas comerciales
  emisiones 2024-09-10). Links only; BVG's workbooks fail in
  `preview_resource_data` (stylesheet openpyxl rejects), so download them. BVQ's
  Infolab bulletins are behind a login and are not listed.

Fixes from a field report (paper-apagones, 2026-10-06/07).

- **ANDA**: `get_anda_survey_info` and `download_anda_microdata` accept the
  numeric catalog id as well as the idno, and URL-encode idnos with spaces.
  `search_anda` now pages the whole catalog (it was capped at 50 candidates)
  and takes `page`; `download_anda_microdata` explains when a study has no
  files attached and points to the INEC site.
- **INEC historical microdata**: `search_inec_estadisticas` lists the death
  registry pages (1990-2015 bases de datos, 2017, 2018, 2019);
  `get_inec_estadistica_files` tags each file with its `year` and takes a
  `year` filter.
- **INEC hub topics** (issue #55, e.g. ENDI): when a topic page lists no files
  itself, `get_inec_estadistica_files` follows up to 3 related landing pages
  (same non-generic slug words, menu links skipped) and merges their files;
  the pages used come back as `paginas_relacionadas`.
- **`lookup_ubicacion`** returns urban parishes (`parroquias_urbanas`, with
  `codigo_parroquia_urbana`, head-parish `codigo` and `clasificador_anio`)
  from INEC's CODIFICACIÓN_2026.
- **`search_datasets`** takes `compact` and `fields` to shrink the JSON.
- **`preview_resource_data`**: xlsx/ods larger than the cap now say so instead
  of "File is not a zip file".
- **Reporting**: issue template `tool-problem.yml`; the server instructions
  tell assistants to offer to report odd tool behaviour to the maintainers.
- **Supercías directory** (`search_companias`, `get_compania_info`): the
  ~37 MB export took ~90 s, past the MCP client's timeout, so it now downloads
  in the background and is saved to the data directory (refreshed every
  12 h, stale copy served meanwhile). A cold call returns a "retry in 1-2
  min" error after 30 s instead of timing out.
- **Supercías from Render**: both Supercías hosts drop connections from
  Render's network (`[Errno 110]`, 2026-10-07). They are now on the geo-proxy
  list and route through `ECUADOR_MCP_GEO_PROXY`; connects give up after
  15 s instead of 90-300 s, and the error names the host and the geo-proxy
  setting instead of an empty message.
- **`ECUADOR_MCP_HIDE_GEOBLOCKED=1`**: for hosts outside the region with no
  geo proxy. Leaves out the 9 tools whose only source refuses them (ANDA:
  403; Supercías directory, auditors, ranking and financials: dropped
  connections, checked from Render 2026-10-07), removes them from
  `ecuador://fuentes`, tells `buscar_inec` to skip ANDA and skips the
  startup financials build. 82 → 73 tools; ignored when
  `ECUADOR_MCP_GEO_PROXY` is set. CKAN (only `source="nacional"` fails),
  gob.ec, SERCOP and ARCONEL answered from Render and stay.
- **`search_tramites`** with a query failed on Render with an empty error:
  gob.ec dropped the connection partway through the ~1.8 MB SRI page
  (`httpx.ReadError`, which stringifies to ""). gob.ec GETs are now retried
  up to 3 times on transport errors, and the final error names the failure.
- **`search_tramites`** keyword routing (no `institution_id`) matched inside
  other words ("instrucciones" went to the SRI, "importante" to the ANT,
  "revisar" to Cancillería). Keywords now match as word prefixes, the short
  ones (`ruc`, `sri`, `ant`, `visa`, `iess`) as whole words, accent-insensitive
  ("vehículos", "afiliación", "cesantía" now route). Query words also match
  from the start of a word, so "RUC" no longer hits "construcción".
- **gob.ec reads** are also capped at 60 s per attempt, so a trickling body
  can't hold a call for minutes. Keyword routing picks the keyword that
  appears first in the query ("pasaporte con cédula" → Cancillería), and
  unscoped `search_tramites` queries say they only cover the first 1,250
  trámites.
- **`get_tramite_info`** and **`get_tramite_estadisticas`** reject a
  non-numeric `tramite_id` with a clear message instead of gob.ec's raw 500.
- **gob.ec institution IDs**: the shortcuts in `search_tramites`,
  `get_institucion_info`, `consultar_tramite` and
  `ecuador://instituciones-clave` were wrong for three of five. IESS is
  163 (5 is the agriculture ministry), ANT 48 (not 62) and Cancillería 6
  (not 16); SRI 8 and Registro Civil 23 were right. Also fixed in the
  `list_instituciones` docs and the site's Atlas.

## 0.11.0 — 2026-10-02

Breaking: tool names changed. 90 → 82 tools in the default profile;
World Bank, IRENA and XM Colombia series added.

- **International series**: `get_serie_internacional(fuente)` covers World Bank
  WDI (1,400+ yearly indicators), IRENA electricity capacity/generation by
  technology, and XM Colombia hourly Colombia-Ecuador flows since 2003. One
  tool with a `fuente` selector.
- **Breaking: tools merged behind a selector** (90 → 82 tools in the default
  profile together with the item above; same results, new call shape):
  - `search_archivos` also takes `fuente="bce_remesas"`,
    `"bce_precios_comex"` and `"bce_publicaciones"`, replacing
    `search_bce_remesas`, `search_bce_precios_comex` and
    `search_bce_publicaciones`. Its new `formato` filter (PDF, XLSX...)
    restores the one `search_bce_publicaciones` had and works for every
    source except `sri_datasets`, `sri_recaudacion` and `censo`.
  - `list_catalogo(fuente)` replaces `list_arconel_reportes`,
    `list_bce_indicadores_diarios`, `list_contraloria_informes`,
    `list_iess_colecciones` and `list_sut_indicadores`.
  - `get_aviso_aeronautico(tipo, designador)` replaces `get_metar`,
    `get_notam` and `get_sigmet`.
- **Fixed (review of the above)**:
  - XM now reports every day or month in the range, with 0 GWh when
    nothing flowed, so the Oct-2024 suspension shows as zeros instead of
    missing periods; a `null` hourly value no longer fails the whole range.
  - IRENA and XM POST responses are capped at 5 MB like every other
    download (`csv_reader.post_json_bytes`); IRENA matches dimension names
    case-insensitively and names the missing one if a new edition renames it.
  - WDI accepts a single `desde` or `hasta` (open ends become 1960 / the
    current year), tolerates `null` catalog text and non-yearly periods.
  - Error messages of `get_bce_indicador_diario` and `get_arconel_reporte`
    point to `list_catalogo` instead of the removed tools.
- **Geo proxy** (`ECUADOR_MCP_GEO_PROXY`): `www.gob.ec` and
  `censoecuador.gob.ec` join the default proxied hosts, and the gob.ec client
  and every `download_bytes` download (census, CKAN files...) now honor it.

## 0.10.0 — 2026-09-28

Breaking: tool names changed. 109 → 90 tools in the default profile, every
parameter documented, `tools/list` ~80k characters (~20k tokens).

### Changed

- **Every tool parameter has a description in its schema**, taken from the
  first sentence of its docstring `Args` entry (shared wording for `format`
  and the CKAN `source`). Shortening descriptions in 0.9.0 had left the
  schema with no parameter documentation, and Glama's tool-definition score
  fell from 4.5 to 3.5 on it. A test fails if a parameter goes undocumented.
- **Breaking: tools merged behind a selector** (same call, same result
  shape, clients unchanged):
  - `search_archivos(fuente, query, limit, offset)` replaces
    `search_sri_datasets`, `search_sri_estadisticas_recaudacion`,
    `search_mef_fiscal`, `search_censo_recursos`, `search_minedec_matricula`,
    `search_senescyt_estadisticas`, `search_gacetas_inmunoprevenibles`,
    `search_cnig_femicidios`, `search_trabajo_boletin_anual`,
    `search_salarios_sectoriales` and `search_arcotel`; files are
    normalized to `titulo`/`url`/`formato`.
  - `search_cortes(distribuidora)` / `get_cortes_horarios(distribuidora,
    archivo)` replace the EEQ and Centrosur search/parse pairs.
  - `search_capas_geo(fuente)` / `get_capa_geo_datos(fuente, capa)` replace
    the INAMHI and MAG geoportal pairs.
  - `search_bce_paginas(catalogo)` / `get_bce_pagina_archivos(catalogo,
    pagina_id)` replace `search_bce_indices`, `get_bce_indice_archivo`,
    `search_bce_cuentas_nacionales` and `get_bce_cuentas_nacionales_archivo`.
- **Breaking: the default `MCP_PROFILE` is `public`**, leaving the two
  operator tools (`audit_bce_catalog`, `compare_bce_sources`) out of every
  client's tool list; `MCP_PROFILE=all` restores them and
  `docker-compose.yml` sets it.

### Removed

- **`list_capabilities`**, deprecated since 0.8.9; the server instructions
  and `ecuador://fuentes` cover it.

## Older releases

Releases before 0.10.0 (0.3.0 to 0.9.1) are in
[docs/CHANGELOG-archive.md](docs/CHANGELOG-archive.md).
