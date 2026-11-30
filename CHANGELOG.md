# Changelog

## Unreleased

89 tools in the default profile (one new, `get_tiempo_inamhi`). Fixes from a
review of 0.15.3.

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

## 0.9.1 — 2026-09-27

### Fixed

- **Superbancos returned only its static tables.** The OneDrive widget's
  nonce is hex, but the parser accepted digits only, so the widget looked
  absent whenever the nonce contained a letter: `boletines_financieros`
  came back with 13 files instead of 225, and `servicios_financieros`
  lost its three widget trees (now 271 files). A widget that is present
  but can't be parsed is now logged instead of silently shrinking the
  result.

## 0.9.0 — 2026-09-27

### Added

- **Per-tool usage counters.** Every tool call records its name, outcome
  and duration (never its arguments). The HTTP server exposes them at
  `/usage` (calls, errors, p50/p95 latency since start);
  `ECUADOR_MCP_USAGE_LOG=1` also appends each call to `usage.jsonl` in the
  data directory, which survives restarts and stdio sessions, and
  `scripts/usage_report.py` summarizes it, including registered tools that
  were never called.

### Changed

- **`tools/list` is a third of its former size** (199k → 66k characters,
  ~50k → ~16.5k tokens per conversation). Each tool now advertises a short
  description; the full docstring is served on demand by the new
  `ecuador://herramientas/{nombre}` resource, and conventions shared by
  most tools (`source`, `format`, link-only results) moved to the server
  instructions. Auto-generated schema `title`s are no longer sent. A test
  caps `tools/list` at 80k characters.
- **Over stdio, the Supercías financials build waits for the first
  financials query** instead of starting a ~356 MB download on every
  launch. Each stdio session (a client, `uvx`, `docker run -i`, directory
  checks) is a fresh process, so most paid for a download they never used.
  The HTTP server still starts it at boot.
- **Breaking: 14 institutional-archive tools merged into 2.**
  `list_archivo_secciones(fuente)` and `get_archivo_seccion(fuente, seccion)`
  replace the list/get pairs for ARCSA, Superbancos, SEPS, INEVAL, the SGR
  and Educación Superior libraries, and SIPA (`list_arcsa_categorias`,
  `get_arcsa_categoria_archivos`, `list_superbancos_secciones`,
  `get_superbancos_seccion_archivos`, `list_seps_secciones`,
  `get_seps_seccion_archivos`, `list_ineval_familias`,
  `get_ineval_familia_archivos`, `list_sgr_biblioteca_categorias`,
  `get_sgr_biblioteca_categoria_archivos`,
  `list_senescyt_biblioteca_categorias`,
  `get_senescyt_biblioteca_categoria_archivos`, `list_sipa_modulos`,
  `get_sipa_modulo_archivos`). They were the same two-step flow with the
  same file-listing shape; the responses are normalized to `id`/`nombre`
  per section and a common file list. 121 → 109 tools.

### Fixed

- **INEVAL downloads failed certificate verification.**
  evaluaciones.evaluacion.gob.ec doesn't send its Sectigo intermediate;
  it now uses the bundled intermediate like Superbancos and CENACE.

- **The MCP `initialize` response had no title or description**, so
  directory tools that inspect the server (LobeHub's `lhm plugin init`)
  couldn't describe it. The server now reports `title` and `description`.

## 0.8.13 — 2026-09-27

### Added

- **`scripts/publish_smithery.py`** — republishes a GitHub release's MCPB
  bundle to Smithery. Smithery rejects the release bundle as-is (it doesn't
  know the `uv` server type and requires tool schemas that MCPB manifests
  forbid), so the script rewrites the manifest with the tool list read from
  the released code and publishes it. `--dry-run` builds without publishing.

### Changed

- **The Docker image starts over stdio by default** (`docker run -i --rm`),
  as MCP clients and Glama's checks expect; `docker-compose.yml` sets
  `MCP_TRANSPORT=http` for the hosted deployment. CI now builds the image
  and checks that it answers `tools/list` over stdio, and tests on Python
  3.14 (what the image ships).

### Fixed

- **`search_ranking`/`get_financials` never worked outside a source
  checkout.** The background build ran `scripts/build_supercias_financials_db.py`,
  which the PyPI wheel and MCPB bundles don't include, and the DB path
  pointed into `site-packages`. The build now lives in
  `helpers/supercias_financials_build.py` (run with `python -m`), and
  runtime data goes to a per-user directory when installed from PyPI
  (`ECUADOR_MCP_DATA_DIR` overrides). The BCE snapshot and review stores
  use the same directory.
- **README install instructions** still described the PyPI package as
  unpublished; Claude Desktop now points at `uvx ecuador-mcp` first.

## 0.8.12 — 2026-09-27

### Added

- **MCPB bundle** (`manifest.json`, `.mcpbignore`) for installing the server
  as a local stdio extension, e.g. from Smithery or Claude Desktop. It uses
  the MCPB `uv` runtime, so dependencies come from `pyproject.toml` rather
  than being vendored. The publish workflow builds it and attaches it to
  each GitHub release.
- **`glama.json`** listing the maintainers, so the Glama directory entry can
  be claimed.

### Fixed

- **`serverInfo.version` was empty** in the MCP `initialize` response; the
  server now reports its real version and repository URL.

## 0.8.11 — 2026-09-27

### Added

- **`get_centrosur_cortes_horarios`** — parses a Centrosur schedule PDF
  into rows of time block × province × canton × zone × sectors: the Oct
  2023 tables (including landscape pages stored rotated) and the Apr 2024
  multi-section schedule. The Sep 2024 file is a scan with no text layer
  and is reported as such; one file in Centrosur's library is an EEQ
  schedule and is parsed with the EEQ parser. Cantons read from merged
  table cells are flagged `canton_inferido`.
- **`get_eeq_cortes_horarios`** — parses an EEQ schedule PDF into rows of
  date × time blocks × substation × sectors, filterable by neighbourhood.
  The PDFs are slides, so rows are rebuilt from text positions; handles
  both the 2023 layout (time column) and the 2024 one (time in the page
  header). All 26 archived PDFs parse to 2,150 rows with none left
  without a substation or time block.
- **`list_arconel_reportes` / `get_arconel_reporte`** — ARCONEL's public
  statistics report builder (`reportes.arconel.gob.ec`): 28 report types
  (energy balance per distributor, bought/sold/produced energy, losses,
  billing, infrastructure, service-quality indicators, per-parish data),
  1998-present. Drives the ASP.NET/SSRS ReportViewer postback flow and
  follows its pagination until the page count stops being an estimate,
  capped by `max_paginas` (the result says whether it is `completo`).
  Needs a browser-style User-Agent (the project's own one gets a bare 500)
  and a bundled GoGetSSL intermediate (full TLS verification kept).
- **`search_eeq_cortes`** — Empresa Eléctrica Quito's scheduled power-cut
  PDFs from the 2023 and 2024 blackout crises (26 files). Mid-October to
  December 2024 is enumerated live from EEQ's own site search (the
  "Horarios" web-content articles carry each PDF's slug); earlier files
  are a fixed seed list recovered via search-engine indexing, since
  Liferay's APIs are closed to guests. `eeq.com.ec` joins the hosts that
  get the bundled Sectigo intermediate (full verification kept).
- **PyPI packaging** — `ecuador-mcp` console entry point, project URLs,
  classifiers and keywords; `uvx ecuador-mcp --transport stdio` works from
  a built wheel.
- **`server.json`** for the official MCP registry
  (`io.github.dweskz/ecudatamcp`), plus the `mcp-name` marker in the README.
- **`SECURITY.md`** — private vulnerability reporting policy.
- **Supercías financials status** — `get_financials`/`search_ranking` now
  carry `metadatos` (`daily_bulk`) with a `base_local` block (build date,
  year range, staleness, build in progress, last error); `/health` reports
  the same under `supercias_financials`.

### Changed

- **Stale Supercías DB is served, not refused.** Past 7 days the existing
  build keeps answering (flagged) while a refresh runs; previously a
  Supercías outage made both tools fail until a rebuild succeeded.
- **`search_ranking` defaults to the latest fiscal year** instead of
  interleaving one ranking per year.
- **`get_financials` with a RUC shared by several companies** (~156 RUCs in
  the source) now lists the candidate expedientes instead of silently
  picking one.
- **Publishing:** releases now go to PyPI (trusted publishing) and the
  official MCP Registry from `.github/workflows/publish.yml`. The registry
  name is now `io.github.DweskZ/ecudatamcp`, because GitHub OIDC grants the
  owner's exact casing and the registry compares namespaces case-sensitively.

### Fixed

- **Repeated 356 MB downloads while Supercías is down** — failed builds are
  recorded in `data/supercias_build.state.json` and retried after 1h/6h/24h.
- **Concurrent builds** — a cross-process lock file stops a second server,
  the maintenance container or a manual run from building at the same time
  (seen in a real interleaved build log); hung builds are killed after 45 min
  and the download has an overall deadline.
- **Silent data loss in builds** — malformed CSV rows are counted and the
  build fails above 0.1%; a build with 20%+ fewer ranking rows than the live
  DB is rejected.
- **`ecuador://fuentes` and `list_capabilities` were missing about 50
  tools** each, including every power-cut tool, ARCONEL, aviation, IESS,
  SEPS, CEPALSTAT, INAMHI and the SGR archives. Both now list every
  registered tool, and a test fails if a new tool is left out of either.

## 0.8.10 — 2026-09-24

### Added

- **`search_centrosur_cortes`** — archive of Centrosur's (Azuay/Cañar/
  Morona Santiago) scheduled power-cut PDFs, 2023-present, including the
  2024 estiaje blackout crisis. Enumerated via WordPress's public Media
  Library REST API (`wp-json/wp/v2/media?search=...`), no login.
- **`get_energia_ecuador_snapshot`** — recovers, via the Wayback Machine,
  the Ministry of Energy's now-dead national blackout-schedule aggregator
  (`energia-ecuador.com`, 2024 crisis). Only one of its nine distributor
  pages (Empresa Eléctrica Quito) survived Wayback's crawl before the site
  went behind a Cloudflare block, so this ships as a frozen 2024-04-24
  snapshot rather than a live series.
- **`get_certificado_cumplimiento_patronal`** — checks whether an employer
  (RUC) or individual (cédula) is current on IESS Seguro Social
  contributions, via IESS's public "Certificado de Cumplimiento de
  Obligaciones Patronales" (no login; a stateful JSF form-postback, same
  shape as `reportes.arconel.gob.ec`'s ASP.NET ReportViewer). This is a
  mora/no-mora compliance check, not an employee headcount — the IESS
  does not publish per-employer affiliate counts publicly anywhere found.

### Fixed

- **The outgoing `User-Agent` reported version 0.5.0 to every official
  source** while the project shipped 0.8.9. `helpers/user_agent.py` now
  derives it from `helpers/version.py` (the single source of truth), which
  is the same drift its docstring already warned about for `main.py`'s
  `VERSION` and `list_capabilities`.
- **`search_sri_ruc`/`get_sri_ruc_info`'s razón-social search crashed
  with `json.JSONDecodeError: Expecting value: line 1 column 1` on any
  query with zero matches** (e.g. searching for a company name typed
  without an apostrophe it actually has, like "ACQUADOR" for the real
  "ACQUAD'OR C.A."). Confirmed live: the SRI's
  `numerosRucPorRazonSocialToken` endpoint returns `204 No Content` with
  an empty body, not `[]`, when nothing matches — `helpers/sri_ruc_client.py`
  now treats an empty response body as an empty result instead of calling
  `.json()` on it.

- **The IESS certificate tool could report an employer that owes
  contributions as compliant.** An unparseable certificate now reports
  the status as "NO DETERMINADO" instead of "NO registra obligaciones en
  mora"; status matching tolerates the PDF's line breaks and accepts
  "SÍ"; form fields, action and ViewState are read from the certificate
  form itself rather than hardcoded; unexpected non-PDF replies raise
  instead of being reported as "not found"; a certificate for a
  different RUC is rejected; PDF parsing runs off the event loop.
- **`search_sri_ruc` crashed with `TypeError` when the SRI's count
  endpoint returned an empty body.** Empty replies now map to 0 for the
  count and `[]` for result lists.
- **Supercías `n_empleados` fix hardened.** An `inf` cell no longer
  aborts the whole build and fractional values are no longer silently
  truncated; the build fails if `n_empleados` comes out entirely null;
  the DB is stamped with a schema version so databases built before the
  fix are rebuilt on first use instead of serving null employee counts
  for up to 7 days.
- **stdio clients (Claude Desktop) randomly disconnected.** The
  background Supercías DB build inherited the server's stdout, which
  under the stdio transport is the JSON-RPC stream, so its progress
  output corrupted the protocol. It now logs to
  `data/supercias_build.log`. Startup is also faster (~4.7 s → ~2.9 s):
  `openpyxl` and `uvicorn` are imported only when needed, which keeps
  cold launches under client initialize timeouts.
- Dependency bumps: pypdf 6.18.1, uvicorn 0.53.0, ruff 0.16.7.

### Changed

- **Measured the surface that phases 0-3 produced and planned the next
  phases in `docs/MCP_ARCHITECTURE.md`.** `tools/list` costs 188.352
  characters (≈47k tokens) per conversation; `outputSchema` is generic in
  113/113 tools because the return annotation is `dict[str, Any]`; the
  `metadatos` contract covers 4/113; the daily smoke calls 43/113 tools.
  Phases 4-8 cover the context budget, real `outputSchema`, response
  size/pagination, a shared HTTP layer with a persistent cache, and
  per-tool usage telemetry. `docs/ROADMAP.md`'s quality rows now match
  what shipped in 0.8.9 instead of still listing it as not started.

Tool count: 116.

## 0.8.9 — 2026-09-14

### Changed

- **MCP architecture cleanup, all 4 phases of `docs/MCP_ARCHITECTURE.md`.**
  - Removed the 2 confirmed duplicate tools (`list_recent_datasets` folded
    into `search_datasets(sort="recent")`; `list_capabilities` kept only as
    a deprecated compatibility alias) and merged the ARCOTEL pair into
    `search_arcotel(tipo=...)` — 115 → 113 tools.
  - Added an `MCP_PROFILE` env var (`public`/`maintenance`/`all`, default
    `all`) so `audit_bce_catalog`/`compare_bce_sources` (the 2 tools that
    write local snapshot/report artifacts) can be split onto a separate
    operator-only instance without touching the 111 read-only tools —
    opt-in via `docker-compose.yml`'s `mcp-maintenance` service.
  - Every tool now declares a Spanish `title` and MCP `annotations`
    (read-only vs. writes-artifacts), and every genuinely closed-set
    string parameter (`source`, `format`, and 13 others) is a typed
    `Literal[...]` instead of a bare `str`. Regression test:
    `tests/test_tool_metadata.py`.
  - Every tool now returns native `structuredContent` alongside its
    existing text (`format="text"`/`"json"` unchanged) via
    `helpers/format_out.py::render_structured`. Genuine failures (API
    errors, invalid input, size limits) now surface as MCP `isError: true`
    (`mcp.server.mcpserver.exceptions.ToolError`) instead of a
    fake-success string; legitimate empty results ("no se encontraron...")
    stay normal successful responses. See `docs/RESPONSE_CONTRACT.md`.

### Fixed

- **`search_ranking`/`get_financials` no longer require an operator to run
  `scripts/build_supercias_financials_db.py` by hand before first use.**
  `helpers/supercias_financials.py` now launches that script as a
  background subprocess (deduplicated so a missing/stale DB never queues
  more than one build) the moment it notices the local SQLite DB is
  missing or older than 7 days — both at server startup
  (`ensure_financials_db_fresh()` in `main.py`) and from any tool call that
  hits the same condition. Calls made while the build is in flight still
  return an error telling the caller to retry in a few minutes, but no
  manual step is needed for the DB to build/refresh itself.

## 0.8.8 — 2026-09-10

### Fixed

- **`search_bce_iem(hash_archivos=true)` / `scripts/audit_bce_iem.py --hash-xlsx`
  no longer re-downloads the same legacy ZIP dozens of times per bulletin.**
  Every member of a 2006-2016 bulletin's bulk ZIP shares that ZIP's URL;
  `hash_catalog_tables` hashed per table entry instead of per unique URL, so
  one bulletin's ~60-90 members triggered ~60-90 redundant downloads of the
  identical file. Now deduplicates by URL first — `max_hash_archivos` bounds
  actual downloads, not table-entry count.

### Added

- **MSP Gacetas de Inmunoprevenibles** (`search_gacetas_inmunoprevenibles`) —
  weekly vaccine-preventable-disease epidemiological bulletins (Semana
  Epidemiológica), 2019-present, 362 PDFs across 9 archive pages whose
  filename convention changed 5 times over the archive's history. Page
  discovery goes through MSP's WordPress REST API rather than a hardcoded
  year list, so future years surface automatically.
- **`get_organization_info` gained a `query` parameter** and no longer
  truncates `format=json` to 25 datasets — needed to make large CKAN
  organizations with no dedicated tool (SRI genérico 127 packages, MEF
  genérico 97, IEPS 106, COSEDE 88, IPAIP 70) actually browsable instead of
  requiring an exact slug guess and hitting a silent truncation.
- **CEPALSTAT** (`search_cepalstat_indicadores`, `get_cepalstat_indicador`) —
  CEPAL/ECLAC's regional statistics API, 2,059 indicators across
  Demográficos y sociales, Económicos, Ambientales, and Temas
  transversales (ODS). Not Ecuador-only — a regional/global catalog —
  but every data pull defaults to filtering to Ecuador, dropping the
  payload from ~2.5 MB (every country) to ~85 KB. Raw dimension ids are
  decoded into readable labels using the indicator's own dimension
  catalog.
- **IADB Latin Macro Watch + World Bank/IADB DPI** (`source="iadb"` on
  every existing generic CKAN tool) — `data.iadb.org`, a standard CKAN
  portal: 665 CSV resources (unemployment, CPI, FX, fiscal balance, 26
  countries since 1990) plus a ~180-country political-institutions
  dataset (1975-2023). Also not Ecuador-only. Along the way, found and
  fixed a real compatibility gap: this portal returns package-level
  title/notes/description as a multilingual dict instead of a plain
  string, which every existing tool's text rendering expected — now
  normalized (prefers Spanish) transparently for every CKAN source.
- **Three CKAN sources documented as already reachable, zero new code**:
  Homicidios Intencionales (Ministerio del Interior, 4 XLSX files),
  Autoridad Portuaria de Puerto Bolívar (246 packages — the highest
  package count of any organization on the national portal), and
  Cancillería (13 packages: apostillas, visas, movilidad humana).
- **SENESCYT SIAU — Estadísticas de Educación Superior, CTI**
  (`search_senescyt_estadisticas`) — 12 reports (fichas metodológicas,
  indicator reports 2021/2022/2024, national competitiveness index,
  CTI/ancestral-knowledge indicator inventory, labor-demand
  characterization, COVID-19 impact study) from a WPBakery accordion
  mixing WordPress Download Manager gateway links and direct/Nextcloud
  share links.
- **Biblioteca de Educación Superior** (`list_senescyt_biblioteca_categorias`,
  `get_senescyt_biblioteca_categoria_archivos`) — the larger sibling
  archive (`educacion.gob.ec/edusuperior/biblioteca/`): 1,259 documents
  across 17 top-level categories (PAC por año, Normativa, LOES, SNNA,
  Acuerdos, Indicadores ACTI, exámenes especiales), same download-monitor
  pattern as SGR/ARCSA, nesting up to 3 levels deep.
- **BCE Cuentas Nacionales** (`search_bce_cuentas_nacionales`,
  `get_bce_cuentas_nacionales_archivo`) — the national-accounts publication
  packages this project previously only touched indirectly via BCEData/IEM
  aggregates: annual and quarterly national accounts, regional/provincial
  accounts, the historical PIB retropolation back to 1965, Tabla de Oferta
  y Utilización (TOU), Cuadro Económico Integrado (CEI), Matriz de Empleo e
  Ingresos (MEI), input-output and social-accounting matrices, the
  bioeconomy thematic satellite account, fixed-base (2007=100) series, and
  IMAEC monthly results — 18 pages, 244 files verified live. Each page
  renders its own bespoke widget markup with no shared CSS convention, so
  discovery is a hardcoded page list (same pattern as
  `helpers/bce_precios_comex_client.py`) with a generic
  extension-and-path-based file-link parser rather than one shared widget
  parser. See RESEARCH.md for the investigation. Tool count rises from 106
  to 108.
- **`search_bce_indices` — 4 more publication pages** (Mercado Interbancario,
  Entorno Macroeconómico, Cifras Económicas del Ecuador, Información
  Histórica de Tasas Máximas y Referenciales), found via a full sitewide
  sweep for the índice widget's own CSS class instead of trusting the
  `-indice(s)` slug pattern. Two sibling pages found in the same sweep
  (`reporte-monetario-semanal`, `iem-publicaciones`) were confirmed
  duplicates of already-covered content and excluded. Catalog: 30 → 34
  pages.
- **BCE publication calendar** (`search_bce_calendario`) — BCE's own
  forward-looking release schedule for the full calendar year (523
  entries, 162 of them genuinely future-dated as of this pass), sourced
  from a plain CSV behind the "Calendario Estadístico" page's iframe
  widget. Filters by query, category, periodicity, date range, and
  `solo_proximas` (upcoming only). Deliberately drops the responsible
  staff member's name/email from the source file — direct personal
  identifiers with no bearing on "when does X get published". Tool count
  rises from 108 to 109.

### Removed (scoped out)

- **BCEData ↔ IEM — reviewing the remaining ~75 candidate equivalences.**
  Only 2 of 77 label-similarity candidates from `compare_bce_sources` were
  ever confirmed as real equivalences with live data; 3 of the first 5
  reviewed turned out to be false positives, so the remaining review would
  need value/methodology comparison per candidate with no shortcut and no
  guarantee most resolve to anything. Daniel decided against continuing
  the manual review — the candidate queue stays exposed as-is via
  `compare_bce_sources`.
- **IEM — mass-hashing the full 367-bulletin historical archive.** The
  underlying capability is fixed and ready (see the ZIP-dedup fix above),
  but a full run means several thousand downloads and hours of sustained
  load against BCE's server for a manifest nothing in the project
  currently depends on. Daniel decided not to run it.
- **BCEData — revision-change detection.** The endpoint exposes no
  version/ETag marker; the only alternative (content-diff) is already
  covered on-demand by `audit_bce_catalog`. Daniel decided against
  building anything further on top of it.

### Clarified (no new tools)

- **Mercado laboral (BCE)** — already fully reachable via the generic
  `search_indicadores_bce`/`get_indicador_bce` tools (id_grupo 64/65/68/102,
  "4.2 Precios, Salarios y Mercado Laboral"), including quarterly
  national/urban/rural/city-level employment, underemployment, and wage
  series back to 2020. ROADMAP.md's earlier "sin página índice encontrada"
  note was about BCE's `.bce-gi` índice-archive system specifically, not
  about BCEData coverage — no gap, no new code needed.
- **Pobreza y desigualdad** — confirmed BCE publishes nothing on this
  (0 results from `search_indicadores_bce`); it is INEC's domain and is
  already reachable via `search_inec_publicaciones` ("Pobreza y
  desigualdad" landing page plus annual "Pobreza por Ingresos" bulletins
  back to 2019) — the static `search_inec_estadisticas` topic page for
  "Pobreza" is stale (0 files), same known staleness pattern already
  documented for other INEC topic pages.

## 0.8.7 — 2026-09-07

### Removed

- **SRI Saiku tools** (`list_sri_saiku_cubes`, `describe_sri_saiku_cube`,
  `query_sri_saiku_aggregate`) — `srienlinea.sri.gob.ec` confirmed
  unreachable in live verification from three independent environments
  (deployed MCP server, local `curl`, real browser navigation): the TLS
  connection closes abruptly every time, not the deployed-server-only
  connectivity gap previously suspected. Tool count drops from 105 to 102.

### Added

- **AIP Ecuador (`list_aip_aerodromos`, `get_aip_aerodromo`)** — DGAC's
  public eAIP (`ais.aviacioncivil.gob.ec/ifis3`), the same domain already
  serving METAR/NOTAM/SIGMET. Returns the full AD 2.x data sheet per
  Ecuadorian aerodrome/helipad (~22 covered): ARP coordinates, elevation,
  magnetic variation, operating hours, operator contacts, and the rest of
  the numbered ICAO Annex 15 subsections. No login, no JS, no WAF —
  server-rendered HTML from a MediaWiki-style exporter. GEN/ENR sections
  and the AMDT/SUP/AIC tabs are out of scope for now (see ROADMAP.md). Tool
  count rises from 104 to 106.
- **ARCSA Base de Registros Emitidos** (`list_arcsa_categorias`,
  `get_arcsa_categoria_archivos`) — the live sanitary registry
  (`controlsanitario.gob.ec/base-de-datos/`) by category: alimentos,
  medicamentos, cosméticos, dispositivos médicos, plaguicidas, and more,
  27 categories / 77 files. The roadmap previously marked this domain
  "caído (reset TLS)" — turned out to be a bare `curl`/`httpx` request
  with no identifying User-Agent getting blocked, not an actual outage;
  it responds normally to this project's own `USER_AGENT` header. Reuses
  `helpers/sgr_publicaciones_client.py`'s Biblioteca parsing logic
  verbatim (confirmed byte-for-byte the same WordPress download-monitor
  markup), just retargeted at a new domain. Tool count rises from 102 to
  104.
- **INEC topic coverage: Laboratorio de Dinámica Laboral y Empresarial
  (LDLE)** — added to `helpers/inec_client.py`'s `_EXTRA_TOPICS`, so
  `search_inec_estadisticas`/`get_inec_estadistica_files` now surface it.
  The page (INEC+IESS joint labor/business statistics hub) wasn't linked
  from either menu seed page and so was invisible to the topic crawl, even
  though the existing parser already reads its file list correctly once
  given the URL directly.
- **`.xlsb` (Excel Binary Workbook) support** — `preview_xlsb()` in
  `helpers/csv_reader.py`, wired into `preview_resource_data`,
  `investigate_dataset`, and `detect_series_pattern`. Closes the gap
  Registro Civil's "Defunciones Generales" dataset (9.3 MB) needed —
  confirmed live end-to-end, real headers/rows now returned.
- **Raised the download cap to 20 MB for `.xlsx`/`.xlsb`/`.ods`** (via a
  new `max_bytes` parameter on `download_bytes()`, default unchanged at
  5 MB for everything else). These three are ZIP containers whose central
  directory lives at the end of the file, so a truncated download fails
  outright instead of degrading gracefully the way a truncated CSV does —
  there's no safety benefit to stopping at 5 MB, only a guaranteed
  failure. 20 MB matches the decompression cap this project already used
  elsewhere, not a new number.

### Fixed

- **Smoke workflow failing daily on a known upstream 403** — the four
  dynamic `list -> get` chains in `scripts/smoke_e2e.py` each hand-rolled
  their own `Traceback`/`Error:` check instead of going through
  `helpers/smoke_status.assess_response`, so the recurring
  `datosabiertos.gob.ec` 403 hard-failed the run even though the flat
  checks classify the identical response as degraded. Adding
  `chain_ckan_preview` is what turned CKAN-403 days from green into red:
  the 2026-09-03 and 2026-09-04 runs saw the same 403 and passed at
  `failed=0/44; degraded=1`, while 09-05 and 09-06 failed at 45 checks.
  Chains now share the classifier via a new `chain_step()` helper and
  report `DegradedChain` separately from a real failure, so a genuine
  CKAN change still fails the workflow.

### Changed

- **`mcp` 1.29.0 → 2.1.1** — v2 removed `mcp.server.fastmcp` outright
  (`FastMCP` renamed to `MCPServer`, now imported from
  `mcp.server.mcpserver`). Every `register_*_tool`/`register_*` function
  signature across `tools/`, `prompts/`, and `resources/` updates its type
  hint accordingly; `main.py` moves `stateless_http` off the `MCPServer`
  constructor onto `streamable_http_app(stateless_http=True)`, where v2
  now expects transport-specific parameters. No tool-visible behavior
  changes: `@mcp.tool()`/`@mcp.prompt()` decorators and plain `str`
  tool-return handling are unchanged between v1 and v2, and every tool
  here already catches its own exceptions before returning, so v2's
  stricter handling of an *unhandled* exception escaping a tool handler
  doesn't apply. Verified live: stdio startup, `/health`, and an
  `initialize` + `tools/list` round trip over `/mcp` all succeed
  end-to-end under the new stateless HTTP setup.

## 0.8.6 — 2026-09-04

### Added

- **`list_iess_colecciones` / `get_iess_archivos`** — IESS's (Instituto
  Ecuatoriano de Seguridad Social) three Liferay document archives:
  Boletines Estadísticos (26 annual bulletins, 1978-2024), Estudios
  Actuariales (47 documents across the 4 years currently published: 2010,
  2013, 2018, 2020), and Informes de Auditoría (325 documents across 20
  year-folders, 2007-2026). Every real download link is resolved from a
  document's own Liferay detail page rather than trusting the listing
  page's URL — several real links (mostly in Informes de Auditoría, some
  in Estudios Actuariales) carry no `.pdf` extension at all, so format is
  read from the detail page's own "Descargar" icon instead of the URL.
- **`source="latacunga"`** on the generic CKAN tools — a third CKAN
  instance, "Data Mashca" (`datosabiertos.latacunga.gob.ec`), alongside
  the existing national portal and Cuenca en Datos. 15 datasets (predial
  cadastre, pet adoption/sterilization, active ordinances, waste
  collection routes, heritage sites).
- **`search_sipa_geoportal_capas` / `get_sipa_geoportal_capa_datos`** —
  Ministry of Agriculture's geoportal (`geoportal.agricultura.gob.ec`),
  277 WMS layers across 24 per-workspace GeoServer endpoints (discovered
  via the official map viewer's own config, not `/geoserver/*`), 257 with
  real WFS attribute data. The rural land cadastre (`sigtierras/
  catastro_rural`) has WFS explicitly disabled server-side.
- **`search_salarios_sectoriales`** — sectoral minimum wage tables
  (2020-2025), found via the ministry's document library page rather than
  the unpredictable direct-PDF URLs a prior pass had ruled out.
- **`search_trabajo_boletin_anual`** — Ministerio del Trabajo's annual
  labor-market report. Only 3 editions (2020-2022) are recoverable; the
  index page violates HTTP/1.1 (duplicated Transfer-Encoding headers), so
  this is a small hand-verified set, not a live scraper.
- **`search_infomies_bases_mensuales` / `search_infomies_boletines_zonales`**
  — infoMIES's (`info.desarrollohumano.gob.ec`) monthly databases (richer
  than this project's existing quarterly CKAN coverage for the same
  programs) and a newly-discovered, still-updated consolidated annual
  report series, plus the discontinued per-zone bulletins.
- **`get_sipa_resumen_indicadores`** — SIPA's "Resumen de Indicadores"
  monthly PDF listing (2018-2026), the one real item on a page whose other
  six named entries turned out to be either Tableau Server dashboards or
  fliphtml5.com flipbooks with no direct file.
- **`list_ineval_familias` / `get_ineval_familia_archivos`** — INEVAL's
  national exam-evaluation archive (`evaluaciones.evaluacion.gob.ec/BI/`):
  9 families (Ser Bachiller, Ser Estudiante ×4, Ser Maestro ×2, Ser
  Profesional, Llece/ERCE-SERCE-TERCE), 557 confirmed download links, no
  login. The site's own top nav links to a decoy informational page for at
  least one family (`historico-ser-bachiller`) — the real data page lives
  at a different, otherwise-undiscoverable slug.
- **`search_arcotel_reportes_mensuales` / `search_arcotel_boletines`** —
  ARCOTEL's institutional-site PDF series (outside its frozen-since-2021
  CKAN org): monthly telecom statistics (2017-2026) and annual/topical
  bulletins (2015-2024).
- **`search_mef_fiscal`** — MEF/MDEP's SPNF fiscal-operations workbook
  archive (GFSM methodology, 76 files, 2025-2026 publications) plus SENAE's
  stale-but-real customs-collection breakdown by levy type (2012-2021).
- **`search_minedec_matricula`** — MINEDEC's historical basic-education
  (K-12) enrollment registry, 2009-present, distinct from this project's
  existing SENESCYT/higher-education CKAN coverage.
- **`search_sgr_sitreps` / `get_sgr_sitrep_archivos` /
  `list_sgr_biblioteca_categorias` / `get_sgr_biblioteca_categoria_archivos`**
  — SGR's document archive (`gestionderiesgos.gob.ec`), distinct from the
  existing live ArcGIS snapshot: 54 historical adverse-event dossiers
  (2016-2026) with their SITREP PDFs, plus a 19-category, ~1660-document
  library (some links 404 — surfaced as a candidate catalog, not a
  guarantee).
- **`get_metar` / `get_notam` / `get_sigmet`** — Ecuador's civil aviation AIS
  (DGAC's IFIS, `ais.aviacioncivil.gob.ec`): aerodrome weather reports,
  notices to airmen, and significant-weather advisories. Confirmed publicly
  queryable with no login (only flight plans require auth); METAR/NOTAM/
  SIGMET are genuinely high-frequency, so caches are short (5-10 min).
- **`search_inamhi_capas` / `get_inamhi_capa_datos`** — INAMHI's geoportal
  (`geoservicios.inamhi.gob.ec`), a GeoServer WMS/WFS instance: 222 spatial
  layers cataloged (precipitation climate normals, rainfall anomalies, WRF
  weather-model grids, watershed/administrative boundaries), 199 with real
  queryable attribute data via WFS. No raw per-station observation layer
  exists there — everything is polygon-aggregated.
- **`list_seps_secciones` / `get_seps_seccion_archivos`** — SEPS's
  statistics subdomain (`estadisticas.seps.gob.ec`), unaffected by the main
  site's bot-blocking. 26 sections across SFPS/EPS statistics, including
  the risk-rating agency bulletins (`sfps_reportes_calificacion_de_riesgos`).
- **`search_cnig_femicidios`** — CNIG's (Consejo Nacional para la Igualdad
  de Género) "Violencia" page, including the femicide/intentional-
  homicide-of-women matrix plus 19 related gender-violence tables. The root
  domain silently drops requests without an identifying User-Agent (same
  pattern already seen on `seps.gob.ec`), which briefly looked like an
  outage before the project's own UA resolved it.
- **`search_bce_precios_comex`** — BCE's disaggregated foreign-trade
  price-index pages (import prices by economic-use category, export prices
  by individual product) — genuinely distinct from BCEData's aggregate
  IPX/IPM/ITI series (`id_grupo=134`), which turned out to duplicate one of
  the three candidate pages exactly.
- **`get_tramite_estadisticas`** — monthly atenciones/quejas transparency
  series for one trámite (`gob.ec/api/v1/tramites-transparencia/{id}`),
  since mid-2021. No bulk endpoint; fetches one trámite's series at a time.
- **`search_bce_publicaciones`** — BCE's "Últimas Publicaciones" feed
  (bulletins/reports with date, title, direct URL, format); complements
  BCEData/IEM rather than duplicating them, since most listed publications
  have no equivalent numeric series in either. Only the ~30-most-recent
  rolling window the page itself exposes — no pagination on the source.
- **`search_bce_indices` / `get_bce_indice_archivo`** — BCE's site-wide
  "índice" archive pages (~35 series: sector bulletins, trade/confidence
  indices, FX buy/sell, balance of payments, weekly monetary bulletin,
  etc.), each with a full year-by-year or week-by-week file archive (some
  back to 2004). Resolves most of the "sector packages" and "EMOE/coyuntura"
  roadmap items via one generic parser instead of five one-off clients.

### Fixed

- **TLS fallback for `cenace.gob.ec`/`censoecuador.gob.ec`/`superbancos.gob.ec`**
  — these hosts never send their intermediate CA certificate in the TLS
  handshake. The previous fallback (retry against the OS trust store)
  worked on a developer machine but failed the same way on a clean GitHub
  Actions Linux runner, breaking the daily smoke test (`get_cenace_tablero`).
  Fixed by bundling the two missing Sectigo intermediates directly
  (`helpers/certs/sectigo_public_server_auth_intermediates.pem`) and
  building the retry context from certifi's roots plus that bundle instead
  — deterministic across platforms.
- **IEM legacy ZIP era** — some pre-2016 bulletin ZIP members keep a legacy
  `.xls` filename while actually containing a modern XLSX payload, which made
  `xlrd` fail outright; `get_bce_iem_table` now sniffs the bytes instead of
  trusting the extension.

## 0.8.5 — 2026-08-31

### Added

- **BCEData revision observability** — catalog audits now report whether the
  API exposes an explicit revision marker (`revision`, `version`, `updated`,
  `modified`, `ETag`, or `Last-Modified`) and compare it when available;
  current live responses expose no such marker, so content comparison remains
  the available fallback.
- **Broader IEM reading and archive checks** — matrix-shaped tables and
  quarterly periods are normalized, and the audit script can opt in to bounded
  full-XLSX SHA-256 hashing without changing the default download behavior.
- **BCEData/IEM comparison** — `compare_bce_sources` produces cautious label-
  based candidate matches and source-only entries, clearly separating
  discovery from methodological equivalence.
- **Remote deployment safeguards** — per-client/IP rate limits, required
  Bearer authentication, direct Uvicorn TLS configuration, and deployment
  guidance are now available through environment variables and
  `docs/DEPLOYMENT.md`.

- **BCEData value audit and IEM period normalization** — `audit_bce_catalog`
  can optionally probe one current `/grid` period for every advertised
  frequency/unit pair and persist that bounded report separately. IEM table
  readers now filter annual, numeric month/year, and Spanish month labels,
  including tables without an explicit unit block.
- **BCEData audit snapshots** — `audit_bce_catalog` can now persist every
  audit attempt, preserve the last complete catalog when a request fails, and
  compare groups, metadata, and series changes with the previous valid
  snapshot. `scripts/audit_bce_catalog.py` provides the same flow for a
  scheduler or operator.
- **More complete IEM discovery** — bulletin discovery reconciles the long
  historical index with the latest-publications page, reports detected archive
  gaps, catalogs complete PDF/ZIP downloads, and returns an SHA-256 hash when
  an individual XLSX table is read.
- **SRI Saiku read-only tools** — discover public cubes, inspect cube metadata,
  and run bounded one-dimension/one-measure aggregates without arbitrary MDX,
  drill-through, exports, or writes. Live SRI connectivity remains an
  environment-dependent verification step.

- **`investigate_dataset`** — one-shot research shortcut chaining
  `search_datasets` → `list_dataset_resources` → `preview_resource_data`
  into a single call: search a query, take the top-ranked dataset, and
  preview the first resource in a format this server can actually parse
  (skipping `.rar`/unrecognized ones instead of blindly previewing
  whatever is listed first). Flags when the dataset looks like it
  publishes a periodic series (reusing `list_dataset_resources`'s
  `detect_periodic_series`) and points at `detect_series_pattern` instead
  of re-implementing that heuristic.
- **Smoke test coverage widened from 13 to ~39 of 68 tools**
  (`scripts/smoke_e2e.py`), plus 3 new end-to-end chains (list → get) for
  the trickiest integrations — SUT Power BI, Superbancos OneDrive, and
  IG-EPN informes — that discover a real live ID first instead of
  hardcoding one that could go stale. Fixed a real pre-existing bug found
  in the process: any non-ASCII character (routine in this project's
  output — accents, →, ⚠) in a failure message crashed the whole script
  on Windows (`cp1252` console encoding), silently hiding every check
  after the one that happened to fail first.
- **`.github/workflows/smoke.yml`** — runs the smoke test daily against a
  freshly started server (separate from `ci.yml`, which only runs mocked
  unit tests on every push). A failure here means a live government site
  changed/broke, not that a code change is bad; GitHub emails the repo's
  watchers by default on a failed scheduled run, so no extra alerting
  setup was needed.

- **`search_informes_igepn`/`get_informe_igepn`** — the IG-EPN PDF report
  archive (`https://www.igepn.edu.ec/servicios/busqueda-informes`, backed
  by a separate JSF/PrimeFaces app at `informes.igepn.edu.ec`), distinct
  from `search_sismos` (raw earthquake catalog feed): daily/weekly/special
  seismic bulletins, volcanic "IG Al Instante" alerts, annual/field
  reports. Unlike every other integration in this project, IG-EPN has no
  stable per-document URL — each report only downloads via a session-bound
  PrimeFaces AJAX flow (GET for a `javax.faces.ViewState` token tied to the
  session cookie, an AJAX POST of the "Buscar" button that re-renders the
  result list with a fresh ViewState, then a plain POST of that row's own
  "Descargar Informe" submit button reusing the same session). Confirmed
  live end-to-end, including a real PDF download and text extraction.
  `helpers/pdf_reader.py` gained `extract_text_from_bytes()`, splitting the
  page-extraction logic out of `read_pdf()` so `get_informe_igepn` reuses
  it instead of duplicating pypdf handling for a byte stream that (unlike
  every other PDF this project reads) never had a URL to begin with.
  Two of the site's own filters ("Tipo de informe", "Volcán") were
  confirmed live to not narrow results server-side even replaying a real
  browser's exact AJAX payload byte-for-byte — only "Tipo"
  (Sísmico/Volcánico) and "Año" do. `search_informes_igepn` only sends
  those two and does the rest of the filtering client-side against the
  newest page of results (same recency-biased, non-exhaustive approach
  `search_sismos` already uses), and documents the limitation in its own
  response rather than silently under-filtering.

- **`list_bce_indicadores_diarios`/`get_bce_indicador_diario`** —
  BCE's family of daily/monthly "indicador" widgets living outside both
  BCEData and IEM (`helpers/bce_indicadores_diarios_client.py`). Built to
  cover Riesgo País (EMBI) specifically — BCEData only had it as a
  monthly end-of-period aggregate, for something BCE republishes daily.
  9 plain JSON files behind Highcharts widgets on `contenido.bce.fin.ec`,
  no auth: 29 series total, several genuinely daily back decades (Riesgo
  País since 2004, Precio del Oro since 1999, Petróleo WTI, Dow Jones,
  SOFR/LIBOR, Ecuador sovereign bonds 2030/2034/2035/2039/2040,
  Producción Petrolera Nacional since 2018), plus monthly/annual series
  (sistemas de pago interbancarios, inflación, desempleo, PIB) that
  likely duplicate BCEData but come from one clean file. The catalog is
  discovered live from each file's own rows rather than hardcoded — a
  "código" only means one thing within its own file, confirmed by two
  sovereign-bond series (2034, 2039) turning up that weren't in the
  original investigation. `get_indicador_diario` never returns a full
  series (Riesgo País alone is 7,369+ rows) — only a bounded window
  (most recent N or an explicit date range, capped at 366) plus the
  series' true full range as metadata. One file (`datos_ipc.json`,
  Inflación) doesn't have a "Valor" field at all -- three parallel series
  ("Mensual"/"Anual"/"Acumulada" instead, confirmed against the
  indicator's own widget, which charts all three) -- caught before this
  shipped by re-inspecting every file's actual fields rather than
  trusting the 8-file pattern to hold universally; a naive `row["Valor"]`
  would have silently returned `None` for every inflation observation.
  `get_indicador_diario` now returns `{"fecha", "valor"}` for the common
  single-value case and `{"fecha", "valores": {...}}` when a file has no
  single value field.
- **`list_sut_indicadores`/`get_sut_indicador_schema`/`query_sut_indicador`** —
  Ministerio del Trabajo/SUT's public Power BI "Indicadores" dashboards
  (`helpers/sut_powerbi_client.py`). These are live semantic models, not
  static files: `public/reports/{resource_key}/modelsAndExploration`
  (public, no session — the resource_key comes straight from the
  dashboard's own embed URL) returns each report's full field catalog by
  reading every visual's own query definition, and
  `public/reports/querydata` runs an arbitrary query against the model —
  any combination of fields, not just what one chart already shows. Proved
  this by pulling a genuine monthly contracts-by-industry panel back to
  2015 (`contratos` dashboard) that has no equivalent anywhere in CKAN
  (whose one resource for this topic is a single current-snapshot count,
  no time dimension). The response format (Power BI's "DSR" delta
  encoding — a repeat/null bitmask per row referencing a per-column value
  dictionary) was reverse-engineered and validated against a number read
  directly off the live dashboard (enero 2015 = 92,306) before being
  trusted. Same mechanism generalizes to all 8 known dashboards without
  per-dashboard code — 6 of 8 exposed a full field catalog automatically;
  the last 2 (`denuncias_publico`, `encuentra_empleo`) use an older report
  layout with no visual config exposed via `modelsAndExploration` at all,
  so their fields were recovered by driving each dashboard in a browser
  and capturing the queries it actually sent, then merged in as a small
  manual override (`_MANUAL_CAMPOS`). That pass also surfaced a field kind
  not seen elsewhere in SUT: a plain column aggregated with `SUM()` at
  query time (`encuentra_empleo`'s "Número de Personas") rather than a
  pre-built DAX measure, now supported as `kind="aggregated_sum"`. All 8
  dashboards are fully covered.
- **`list_superbancos_secciones`/`get_superbancos_seccion_archivos`** —
  Superintendencia de Bancos' statistics portal (`helpers/superbancos_client.py`),
  which has no CKAN organization. Four sections: Boletines Financieros
  Mensuales, Servicios Financieros (tarjetas/oficinas/cajeros/corresponsales),
  Información Histórica (comportamiento financiero anual banca pública/CFN/
  BanEcuador/Banco de Desarrollo + Reporte de Estabilidad Financiera), and
  Calendario Estadístico — 148 archivos found live across the four. A generic
  TablePress-table parser handles two header styles (`<thead><th colspan>`
  and a plain `<td colspan>` row with no `<thead>` at all) and separates a
  row's "Año NNNN" label from its linked months when the table splits them
  into different cells. Every parsed link is checked against the
  `superbancos.gob.ec` domain before being surfaced — caught and dropped a
  real mistyped link on the live Servicios Financieros page
  (`httpas://w-group.tech/...` instead of the real host). Added
  `superbancos.gob.ec` to `helpers/tls.py`'s OS-trust-store host list (same
  missing-intermediate-CA failure mode already handled for
  `censoecuador.gob.ec` — full verification, just a different CA bundle).
  **`boletines_financieros`'s OneDrive widget reverse-engineered.** Each
  section page also embeds a client-side "WP Cloud Plugin — Share-one-Drive"
  widget that lazy-loads recent years from a OneDrive folder. Its AJAX
  protocol was captured live (POST `wp-admin/admin-ajax.php`,
  `action=shareonedrive-get-filelist`, with `listtoken`/`account_id`/
  `drive_id`/`_ajax_nonce` all present in the page's own static HTML — no
  session or cookies needed) and its download URLs turned out to be a
  stable same-site proxy, not short-lived Graph tokens as first assumed.
  `boletines_financieros` now returns 224 archivos, 1997-2026, merging the
  static "OTROS AÑOS" table with every OneDrive year folder found live.
  `servicios_financieros`'s three OneDrive widgets (distinct token each)
  are now wired up too: a generalized crawler (`_wpcp_crawl_tree`) walks a
  tree of arbitrary depth instead of assuming boletines' flat "Año NNNN"
  folders — the root call returns the whole tree with parent pointers in
  one response, confirmed live, so no extra round trip is needed to learn
  the structure, only to list each folder's files (~40 requests total,
  run concurrently). One widget turned out to be the "Estadísticas
  Generales" consolidation (9 categories organized by year); another is
  "Resoluciones de Servicios Financieros, Tarjetas y Canales", closing a
  long-standing roadmap item ("Resoluciones y Circulares, AJAX-blocked").
  Along the way, a regex anchored to one file-preview-link class variant
  was silently dropping ~35% of real entries (most of this section's
  files are XLSX, previewable, and use a different class than the ZIPs
  boletines is mostly made of) — caught by the warning-to-result ratio
  looking wrong, not by an exception. Fixed by targeting a different,
  type-invariant anchor (the dedicated download button) instead of
  chasing every preview-class variant. `servicios_financieros` now
  returns 312 archivos, up from ~68 static-only.
- **`list_zip_contents`** — lists a .zip archive's members (name, size,
  compression) from a direct URL via HTTP Range requests, without
  downloading the archive. Reads only the End Of Central Directory record
  and the central directory itself (`helpers/csv_reader.list_zip_contents`,
  `_fetch_range`), both tiny relative to the archive regardless of its
  total size — works for INEC/censo-style multi-hundred-MB ZIPs that
  MAX_DOWNLOAD_BYTES would otherwise truncate outright. Requires the host to
  honor Range requests (HTTP 206); fails with an explicit message otherwise.
  Does not support ZIP64. Reuses `download_bytes`'s TLS-retry ladder
  (OS-trust-store, then insecure) since this hits the same portal hosts.
  Listing names this way is cheap; previewing a member's *rows* still needs
  a full download (`preview_zip`) — noted explicitly in both docstrings so
  it isn't mistaken for a general large-file preview solution.
- **Contraloría — "Plan Anual de Control"** added to the existing
  `list_contraloria_informes`/`get_contraloria_informe` tools
  (`helpers/contraloria_client.py`), reusing the same
  `WFDescarga.aspx?id={id}&tipo={tipo}&op=d` pattern already implemented
  for "Datos Abiertos" (`tipo=pesdoc`) with a second seed page
  (`Portal/Sistema/PlanAnualControl`, `tipo=doc`). Unlike the quarterly CSV
  exports, these are one PDF per year (the approved annual control plan) —
  `get_contraloria_informe` now detects the non-CSV `tipo` and returns
  metadata plus a `read_pdf` pointer instead of attempting `preview_csv`.
- **`search_sri_estadisticas_recaudacion`** — SRI's "Estadísticas de
  Recaudación" page (`helpers/sri_client.py`), a real gap beyond the
  existing `/datasets` scraper: monthly XLSX reports pre-aggregated by
  impuesto/provincia/cantón and by actividad económica (a different
  aggregation level than `/datasets`' raw yearly exports, not a duplicate),
  plus a historical-indicators ZIP, an annual PDF boletín técnico, and
  infografías. The page's links live in a Liferay "Biblioteca Alfresco"
  document library with generic anchor text ("Ver estadísticas de
  recaudación"), so labels are derived from the URL's filename instead —
  which already carries the real report name and month/year.
- **`search_bce_remesas`** — BCE's dedicated Remesas de Trabajadores
  (worker remittances) page (`helpers/bce_remesas_client.py`), separate
  from BCEData/IEM: the aggregate flow series, the full historical series,
  a methodology user note, and — since a July 2025 change to microdata-based
  collection — monthly aggregate and entity-level databases (BDD). The tool
  docstring flags explicitly that "histórica" (pre-change) and "BDD"
  (post-change) files are methodologically distinct series, per the page's
  own comparability note, rather than one continuous one.
- **`get_cenace_tablero`** — CENACE's live grid-operations snapshot
  (`helpers/cenace_client.py`), Ecuador's national electricity operator:
  generation mix and demand, no CKAN organization equivalent exists.
  Confirmed live in-browser (network tab empty across all 5 tab switches)
  that the whole page is server-rendered in one load with no AJAX behind
  it — 5 fixed tableros (produccion_tiempo_real, demanda_tiempo_real,
  operativa_diaria, acumulada_mensual, acumulada_anual), each an as-of-now
  snapshot (this instant/yesterday/month-to-date/year-to-date) with no
  date picker and no historical series behind any of them. Parses the 6
  headline resumen numbers per tablero plus, for demanda_tiempo_real, a
  19-distributor MW breakdown read from the SVG map's `<title>` tags
  (simpler than decoding the equivalent Plotly bar chart's base64-packed
  float64 array). Per-plant/fuel-type detail and the 24h generation curve
  are deliberately not scraped — both live only inside `Plotly.newPlot`
  blobs wrapped in a large shared theme template, and the resumen numbers
  already cover the dashboard's real value. `www.cenace.gob.ec` needed the
  same OS-trust-store TLS fallback as `censoecuador.gob.ec`/
  `superbancos.gob.ec` (missing intermediate CA in certifi, not a broken
  cert). Short (180s) cache TTL since the tiempo-real tablero changes
  continuously.

- **`get_sri_ruc_info`/`search_sri_ruc`** — SRI's public Registro Único de
  Contribuyentes lookup (`helpers/sri_ruc_client.py`). `get_sri_ruc_info`
  covers the exact-RUC case (registry record + registered establishments,
  scraped from the legacy `/facturacion-internet/consultas/publico/`
  pages — no auth, no CAPTCHA). `search_sri_ruc` adds the "I know the
  company name, not its RUC" case, using a separate and more modern
  unauthenticated JSON REST API
  (`sri-catastro-sujeto-servicio-internet/rest/ConsolidadoContribuyente`)
  found by driving srienlinea.sri.gob.ec's current Angular RUC app in a
  browser and watching its network calls — the *legacy* name-search form
  (`ruc_consulta.jsp`) is CAPTCHA-gated (a visualcaptcha widget) and was
  deliberately left alone; the modern flow has no CAPTCHA at all,
  confirmed with a bare `curl`. Three chained calls
  (`cantidadObtenidaPorRazonSocial` → `numerosRucPorRazonSocialToken` →
  `obtenerPorNumerosRuc`, the last batching a whole page of RUCs into one
  request) also return richer fields than the HTML scrape — régimen,
  representantes legales, agente de retención, contribuyente
  especial/fantasma/con transacciones inexistentes. The SRI caps matches
  at 100 server-side (confirmed live with both "BANCO" and "SA"); a
  `total_reportado` of 100 is flagged as "at least 100, not necessarily
  exactly 100" rather than presented as an exact count. Both tools state
  explicitly that this is a registry lookup, not a way to retrieve an
  individual's tax returns, sales, withholdings, or payments.

### Changed

- Project positioning now consistently describes EcuDataMCP as open
  public-data infrastructure for Ecuador, and the README keeps the detailed
  tool reference in `docs/TOOLS.md`.

### Fixed

- **Locked CI installation** — synchronized the editable package version in
  `uv.lock` with the release version so `uv sync --locked` can install the
  project in GitHub Actions.

## 0.8.3 — 2026-08-30

### Added

- **`search_censo_recursos`** — INEC's dedicated Census 2022 microsite
  (censoecuador.gob.ec): full microdata at sector/cantón/city-block level
  in CSV/SPSS/REDATAM, plus the 2010 and 2001 censuses recoded onto 2022
  geography. Metadata and direct URLs only, same pattern as SIPA/Supercías
  financials — these are multi-hundred-MB archives. Needed two new,
  reusable host-quirk fixes rather than anything ad hoc in the client:
  `helpers/tls.py` gained a third TLS-retry tier
  (`should_retry_with_os_trust`/`os_trust_context`) for hosts whose cert
  chain verifies against the OS trust store but not httpx's bundled
  certifi CAs — unlike the existing insecure-retry fallback, this keeps
  full certificate verification on; and `download_bytes` gained an opt-in
  `raise_for_status=False` for a confirmed WordPress/Elementor bug where
  one page serves real content under an HTTP 404.
- The Geografia Estadistica geoportal (INEC's official yearly DPA
  classifier, 2001-2026) is now discoverable via the existing
  `search_inec_estadisticas`/`get_inec_estadistica_files` — no new client
  needed, just added to a small curated list of pages unreachable from
  either seed page's menu. Fixed a real regex bug in the process:
  `_FILE_LINK_RE` required a single slash after `.ec`, missing every real
  link on the site that has a doubled slash (`.ec//documentos/...`) —
  went from 19 to 115 files found on that one page alone, and the fix
  applies to every topic page, not just this one.
- **`search_inec_publicaciones`/`get_inec_publicacion_archivos`** —
  INEC/Ecuador en Cifras' publications, discovered via the site's public
  WordPress REST API (`/wp-json/wp/v2/posts`) instead of HTML scraping.
  Started from a report that ANDA lacked ENEMDU 2025; traced through ANDA,
  CKAN, and INEC's own "Empleo" topic page all capping around 2021-2023,
  then found the real cause: `search_inec_estadisticas`'s topic list is
  scraped from one seed page's nav menu, and the site's menu isn't the same
  on every page — `enemdu-anual/`/`enemdu-trimestral/` (which had the full
  2025 annual dataset the whole time) live in a submenu that page never
  exposes. The REST API sidesteps the whole problem: 1,707 posts, real
  full-text search (confirmed matching body content, not just titles),
  honest pagination via `X-WP-Total`, newest post within days of being
  checked. `/institucional/noticias/` and `/institucional/boletines/`
  turned out to be category-filtered views of this same collection, not a
  separate source — no HTML scraper needed for discovery at all. Verified
  end-to-end through the actual registered MCP tool, not just the client
  layer: `get_inec_publicacion_archivos` on the ENEMDU anual page returns
  the real 2025 dataset (11 files: BDD SPSS/CSV, boletín técnico,
  tabulados). See RESEARCH.md § Novena pasada.
- `search_inec_estadisticas`'s topic-page discovery now merges two seed
  pages instead of one, and also picks up dropdown submenu items (a
  different HTML shape than the top-level mega-menu links it already
  parsed) — topic count went from 74 to 89, including the ENEMDU pages
  above. Reduces the single-seed-page gap; doesn't eliminate it, which is
  why the REST API layer above exists as the authoritative fallback.

### Fixed

- **`helpers/data/{cantones,parroquias}.json` had real drift against INEC's
  official Clasificador Geográfico Estadístico**, found while integrating
  it above. La Concordia was coded as cantón `0808` of Esmeraldas; the
  official 2026 classifier has it as `2302` of Santo Domingo de los
  Tsáchilas (an already-resolved provincial reassignment our data hadn't
  picked up). Cantón `1413` Sevilla Don Bosco (Morona Santiago) was
  missing entirely — created 2024-11-05, Ecuador's newest cantón; it
  previously existed in our data only as a parroquia of Morona, which the
  official classifier no longer lists. Both corrected, including the
  affected parroquia records. `lookup_ubicacion` now returns the current,
  correct province/cantón assignments for both.
- **Follow-up on the "zona en disputa" cantones** flagged above but left
  unresolved: added cantón `9006` Juval (Cañar-Chimborazo, a genuinely
  active disputed zone with its own official code since a 2017 decree).
  After individually researching each mismatch, deliberately did *not*
  touch the other three: the official classifier's `9009` "Morona" row
  looks like a data-entry error in INEC's own spreadsheet (labeled
  province "MORONA SANTIAGO" despite its 90 code, no parroquias under it,
  and "Morona" already exists as a real, separate cantón); Las Golondrinas
  was resolved to Cantón Cotacachi/Imbabura by a 2026 popular vote, but
  INEC's own classifier hasn't assigned it a parroquia code yet, so there
  was nothing correct to substitute; Manga del Cura and El Piedrero remain
  genuinely disputed/unresolved as of 2024 sources -- their absence from
  the classifier reflects never having gotten a formal cantón code, not a
  resolved dispute. A newer "official" source doesn't always mean an
  existing data point is wrong.
- **`get_organization`/`get_organization_info` silently truncated large
  organizations' dataset lists.** `organization_show?include_datasets=true`
  caps its own `packages` field at the portal's per-page default —
  confirmed live returning only 10 of 94 real datasets for
  `instituto-nacional-de-estadisticas-y-censos`, with the tool printing a
  self-contradictory "Total de datasets: 94" next to "Datasets publicados
  (10)". Now fetches the true package list via
  `package_search?fq=organization:{id}` instead; verified live returning
  94/94. Found during the ENEMDU investigation above.

## 0.8.2 — 2026-08-29

### Added

- **SIPA (Sistema de Información Pública Agropecuaria) integration** —
  `list_sipa_modulos`/`get_sipa_modulo_archivos` (`helpers/sipa_client.py`).
  Ministry of Agriculture, Livestock and Fisheries statistics portal,
  distinct from MPCEIP: 30 real Excel files across four modules (económico,
  productivo, social, censos y registros administrativos) — prices, trade,
  credit, production, and census series back to the early 2000s. Replaces
  the old cacao/MPCEIP-only coverage `detect_series_pattern` relied on.
  Tools return metadata + direct URL only, never the file bytes (some
  exceed 41 MB, well over the 5 MB download/preview cap).
- **Contraloría General del Estado integration** —
  `list_contraloria_informes`/`get_contraloria_informe`
  (`helpers/contraloria_client.py`). Quarterly CSV exports of audit reports
  approved for any public institution in the country, scraped live from
  `contraloria.gob.ec/Portal/24287` (id/tipo pairs aren't hardcoded — a new
  quarter is published roughly every 3 months). Reuses
  `helpers/csv_reader.preview_csv` for the actual download+parse.
- **BCE IEM (Información Estadística Mensual) integration** —
  `search_bce_iem`/`get_bce_iem_table` (`helpers/bce_iem_client.py`). Indexes
  the BCE's monthly bulletin live: current-bulletin table search, plus
  `historico=true`/`desde_anio`/`hasta_anio` to merge table versions across
  bulletins. `get_bce_iem_table` returns structured, date-filterable series
  for the common wide (periods-across-columns) and long (one-row-per-period)
  table layouts, falling back to a layout-preserving raw preview otherwise
  rather than guessing columns.
- **`audit_bce_catalog`** (`helpers/bce_client.py`, `tools/audit_bce_catalog.py`)
  — reports live coverage of the BCEData catalog: tree nodes, leaf groups,
  per-group bundle fetch success/failure, series discovered per section.
  Verified live: 78/78 leaf groups fetch successfully today (2,360 series
  across the 4 BCEData sections) — see the caveat in ROADMAP.md that this
  covers BCEData's own catalog, not the Central Bank's full publication set
  (IEM alone is documented as richer than all of BCEData combined).

### Fixed

- **CSV delimiter sniffing picked the wrong delimiter on comma-heavy prose
  fields.** `helpers/csv_reader.py`'s `_parse_csv_bytes` guessed the
  delimiter by counting raw character occurrences across a 2000-char
  sample — found for real against Contraloría's audit-report CSVs, whose
  free-text `Diligencia` column (Spanish prose full of commas) made `,`
  narrowly outnumber the file's actual `;` delimiter in a 5-row sample (30
  vs 29), splitting every row into one unparsed field instead of 9 real
  columns. Replaced with `csv.Sniffer` (weighs consistency across rows,
  not raw counts), falling back to counting within just the header line
  when Sniffer can't decide. Affects `preview_csv`/`preview_resource_data`
  generally, not just Contraloría.
- **26 correctness bugs from an adversarial review of the BCE IEM/audit
  work above and a full-repo pass**, including: a global lock that
  serialized "concurrent" IEM bulletin downloads; an unbounded
  `historico=true` fetch with no year range; audit-only metadata leaking
  into `search_indicadores` results; a wide-format table raising instead
  of falling back on a date-range miss; a unit-header misclassification
  when a series has no data in the requested range; case-sensitive
  `frecuencia`/`unidad` matching; a case-sensitive Bearer-auth scheme
  check; unescaped CSV headers interpolated into `CREATE TABLE` DDL in the
  Supercías financials build script; the 20MB gzip-decompression cap only
  being checked between chunks instead of within one `zlib` call;
  `search_ranking` having no descending-sort option; short (<2 char)
  queries silently bypassing filtering in `search_anda`/`search_tramites`;
  unclamped `page_size`/`limit` in `search_datasets`/`search_anda`; and
  several smaller issues (see git log for the full list). Full test suite
  (276 tests) and lint pass.
- **`bce_iem_client` tests rewritten to mock via `pytest-httpx`** instead of
  monkeypatching `download_bytes` directly, matching every other client's
  test convention.

## 0.8.1 — 2026-08-29

### Security

- **`inec_client.py` now goes through the shared SSRF guard.** Its two page
  fetches used a raw `httpx.AsyncClient().get()` with `follow_redirects=True`
  and no per-hop validation — harmless for the hardcoded seed-page constant,
  but `get_topic_files(topic_url)` takes a URL that ultimately traces back to
  the calling model (via `search_topics`'s scraped results), which is exactly
  the class of input `helpers/safe_download.py`'s `assert_public_url`/
  `safe_stream` guard exists for (blocks non-http(s) schemes, private/
  loopback/link-local IPs, and unvalidated redirect hops). Switched both
  fetches to `helpers.csv_reader.download_bytes`, which already wraps that
  guard (and the shared TLS-fallback retry) — removed ~15 lines of duplicate
  TLS-retry logic in the process. Verified live: real INEC pages still
  fetch correctly, and a crafted `169.254.169.254`/`localhost` URL is now
  rejected before any request leaves the process.

### Changed

- **Consolidated 13 copy-pasted accent-stripping functions into
  `helpers/text_utils.strip_accents`.** Every one of `bce_client`,
  `biinec_extras`, `geo_data`, `gobec_client` (a nested local def inside
  `find_regulaciones`), `igepn_client`, `inec_client`, `sgr_client`,
  `sri_client`, `supercias_client`, `search_anda`, `search_ecuador`,
  `search_tramites`, and `detect_series_pattern` had their own inline
  NFKD-normalize implementation — three subtly different variants (some
  lowercase, some not; `search_tramites`'s lacked the `text or ""` guard the
  others have, so it would crash on `None`). One shared function now, with a
  `lower` kwarg for the two behaviors; existing call sites unchanged via
  `from helpers.text_utils import strip_accents as _strip_accents` (or
  `functools.partial(strip_accents, lower=False)` where case was preserved).
- **Non-root Docker user.** The image ran as root with no `USER` directive;
  added a dedicated `appuser` and switched to it after `uv sync`. Caught a
  real regression while doing this: `docker-compose.yml` mounts a named
  volume at `/app/data` (used by `scripts/build_supercias_financials_db.py`
  via `docker compose exec`), which doesn't exist in the image at build
  time — a fresh named volume takes its initial ownership from whatever's
  already at that path in the image, so without `mkdir -p /app/data &&
  chown` *before* dropping to `appuser`, that volume would come up
  root-owned and the build script would fail to write to it as a non-root
  user on first run.
- **Dependabot enabled** (`.github/dependabot.yml`): weekly PRs for `uv`
  (pyproject.toml/uv.lock), GitHub Actions, and the Dockerfile's base image.
  Previously a `pypdf`/`httpx`/`uvicorn`/`mcp` CVE had no automated path to
  surface — CI runs tests on push but nothing flagged an outdated or
  vulnerable pin.

## 0.8.0 — 2026-08-29

### Added
- **Nuevo tool `search_biinec_extras`** (`helpers/biinec_extras.py` +
  `helpers/data/biinec_extras.json`): la versión "targeted" de BIINEC que sí
  se justificaba construir. En vez de automatizar el flujo JSF completo
  (5 postbacks con ViewState por archivo, sin URLs estáticas — ver análisis
  de costo/beneficio abajo), es una lista pequeña y verificada a mano de los
  3 registros confirmados como exclusivos de BIINEC (módulo de desechos
  peligrosos en establecimientos de salud, módulos ambientales de
  ENEMDU/ECV). Si la búsqueda no encuentra nada en esa lista, el tool lo dice
  explícitamente y no lo confunde con "BIINEC no tiene el dato" — instruye
  buscar directamente en el sitio. Mismo patrón que `lookup_ubicacion` /
  `helpers/geo_data.py` (referencia offline, sin llamada HTTP). `buscar_inec`
  actualizado para llamar a este tool en su paso 3 en vez de solo mencionar
  BIINEC en prosa.
- **Nuevo prompt `buscar_inec`** (`prompts/workflows.py`): guía al agente para
  recorrer las tres fuentes del INEC en el orden correcto — ANDA primero (el
  catálogo más amplio, y te dice si una operación es "solo agregados"),
  Ecuador en Cifras segundo (donde vive el archivo real para ese caso), y
  BIINEC solo como mención manual de último recurso (sin tool propio, cubre
  un puñado de registros ambientales exclusivos). `search_anda` ahora
  también referencia `search_inec_estadisticas` directamente en su docstring
  para el caso "solo agregados", sin depender de que se invoque el prompt.
- **Nueva fuente: Ecuador en Cifras / INEC** (`helpers/inec_client.py` +
  `search_inec_estadisticas` / `get_inec_estadistica_files`). Cubre las ~75
  páginas de tema de `ecuadorencifras.gob.ec` (IPC, ENEMDU, ENSANUT,
  pobreza, comercio exterior, censos...): boletín técnico, metodología y
  series históricas completas en PDF/XLSX/CSV/ZIP, todo con links planos
  sin JS. Complementa (no duplica) a `search_anda`: ANDA cataloga estas
  mismas operaciones con metadata pero sin microdatos para el tipo
  índice/agregado (el IPC, por ejemplo, aparece en ANDA como "solo
  agregados" sin nada descargable) — este es el tool que sí tiene el
  contenido real para ese caso. El listado de temas se obtiene del menú de
  navegación embebido en cualquier página de tema (`mega-menu-link`); el
  dominio raíz (`/`) y `/estadisticas/` no sirven como fuente — el primero
  es un shell de redirección cacheado desde 2021, el segundo una vista
  Liferay vieja no relacionada. **Verificado en vivo:** búsqueda por
  "precios" y descarga de la página del IPC, con boletín técnico de julio
  2026 y tabulados históricos en CSV/Excel reales. Ver RESEARCH.md §
  Ecuador en Cifras. BIINEC (`aplicaciones3.../BIINEC-war`), la otra app
  del INEC investigada en paralelo, se descartó como fuente separada por
  solaparse con ANDA en microdatos y requerir sesión JSF más cara de
  scrapear.
- **Nuevo tool `read_pdf(url, pages)`**: extrae texto de un PDF en una URL
  directa, vía `pypdf` (pura Python). `pages` acepta un rango 1-indexado
  ("3", "1-5", "1,4,9"); vacío significa todo el documento, tope de 20
  páginas por llamada en ambos casos (llamar de nuevo con otro rango para el
  resto). Sin OCR: un PDF escaneado sin capa de texto vuelve vacío, con un
  mensaje explícito en vez de fallar en silencio. Maneja PDFs corruptos,
  protegidos con contraseña vacía (los descifra igual que la mayoría de
  visores) y con contraseña real (error explícito, no se puede leer sin
  ella). Descubre/desbloquea PDFs ya alcanzables desde otros tools —
  `get_regulacion_info` siempre linkeó al PDF del Registro Oficial sin que
  nada pudiera leerlo. **Verificado en vivo contra dos fuentes reales:**
  un reglamento de `get_regulacion_info` (77 páginas, Registro Oficial) y
  un boletín estadístico del IESS (142 páginas, `iess.gob.ec/es/estadisticas`
  — antes marcado como "sin confirmar" en el roadmap porque los links a
  PDF no aparecían en el HTML plano; resultaron estar detrás de una vista
  Liferay `document_library_display`, el PDF real vive en
  `iess.gob.ec/documents/...`). Ambos con texto genuinamente extraíble y
  bien por encima del tope de 20 páginas, confirmando que el parámetro
  `pages` es necesario, no especulativo. **Corregido 2026-08-28,**
  investigando más PDFs reales de IESS: un PDF real de 14.6 MB (estudio
  actuarial 2020, ver ROADMAP) expuso que una descarga truncada al tope de
  5 MB daba un mensaje engañoso ("está corrupto") en vez de explicar que
  se cortó a la mitad — un PDF, como un `.zip`, tiene su tabla de
  referencias al final del archivo, así que no hay lectura parcial
  posible. `read_pdf` ahora detecta la descarga truncada antes de
  intentar parsear y da un mensaje accionable, mismo patrón ya usado para
  `.zip`/`.tar.gz` truncados.
- **Soporte `.ods` (OpenDocument Spreadsheet)** en `preview_resource_data`:
  nueva `helpers/csv_reader.preview_ods` (vía `odfpy`, pura Python, sin
  dependencia externa), mismo patrón que `preview_xls`/`preview_xlsx`.
  Descarta el padding de columnas/filas vacías repetidas que ODS usa para
  rellenar la grilla fija de la hoja (`numbercolumnsrepeated`/
  `numberrowsrepeated`, a veces con conteos de 1000+), en vez de mostrarlas
  como columnas vacías o filas de datos en blanco. Verificado en vivo contra
  un recurso real de Cuenca en Datos
  (`gadcuenca_actas_pm_2026julio.ods`, actas del Concejo Cantonal): headers y
  filas correctos, incluyendo tildes (confirmado a nivel de code point — lo
  que se ve como `�` en la consola de Windows es el mismo falso positivo ya
  documentado para `.xls`, no un bug de decodificación real). Cierra el gap
  que dejó pendiente la integración de Cuenca en Datos.
- **Integración de Cuenca en Datos** (`cuencaendatos.cuenca.gob.ec`), el
  portal municipal CKAN de Cuenca (92 datasets, verificado en vivo).
  Mismo shape de API que el portal nacional, así que en vez de un cliente y
  tools nuevos y paralelos, los ~10 tools CKAN genéricos (`search_datasets`,
  `list_recent_datasets`, `get_dataset_info`, `list_dataset_resources`,
  `get_resource_info`, `preview_resource_data`, `download_resource`,
  `query_resource_data`, `search_organizations`, `get_organization_info`,
  `list_categories`, `get_category_info`, `detect_series_pattern`) ganaron
  un parámetro `source="nacional"|"cuenca"`. `helpers/ckan_client.py`
  resuelve la URL base según `source` (`_ckan_url`/`site_url` nuevos), con
  caché de categorías separada por fuente para no mezclar ambos portales.
  Nuevas variables de entorno opcionales `CUENCA_API_URL`/`CUENCA_SITE_URL`.
  Verificado en vivo end-to-end (search, categorías, organizaciones,
  metadata de dataset/recurso, y preview de un CSV real). Varios recursos
  de Cuenca son `.ods` — ver soporte `.ods` más abajo.
- **Nuevo tool `detect_series_pattern`**: dado un dataset con un grupo de
  recursos de nombre periódico (el mismo que ya detecta
  `list_dataset_resources` como `possible_periodic_series`), descarga los
  dos recursos más recientes, ubica una columna de fecha/período por nombre
  de encabezado, y clasifica el par como `acumulado` (el archivo nuevo
  incluye los períodos del viejo), `incremental` (períodos disjuntos, hay
  que combinar todos los archivos) o `indeterminado` (sin columna de
  período reconocible o solapamiento ambiguo) según cuánto se solapan sus
  valores de período. `tools/list_dataset_resources._detect_periodic_series`
  se volvió pública (`detect_periodic_series`) para poder reutilizarse
  desde este tool.

### Fixed
- **Dos bugs reales encontrados verificando `detect_series_pattern` contra
  `base-de-datos-seguro-desempleo` (IESS) en el portal real**, no solo con
  datos sintéticos:
  1. Varios CSV de IESS traen 1-3 filas de título/banner antes del
     encabezado real (`preview_csv` siempre asume que la fila 0 es el
     encabezado), así que la columna de período quedaba invisible. Nueva
     función `_locate_header_row` escanea las primeras filas después del
     encabezado declarado buscando una que luzca a encabezado real
     (2+ celdas no vacías) y contenga una palabra clave de período.
  2. Recursos con nombre casi idéntico (`Pagos Desempleo Marzo/Abril/Mayo/
     Junio 2026`) cambian de formato interno entre meses sin aviso —
     mismo problema de fondo que motivó este pendiente, pero peor de lo
     documentado: no solo hay ambigüedad acumulado-vs-incremental, el
     *esquema de columnas en sí* cambia. Comparar períodos entre dos
     archivos con esquemas distintos daba 0% de solapamiento, que la
     heurística original reportaba como `incremental` con confianza — una
     conclusión calculada correctamente pero engañosa. Nueva función
     `_schema_mismatch` compara los encabezados de ambos archivos antes de
     confiar en el solapamiento de períodos; con menos de 50% de columnas
     en común, la clasificación se fuerza a `indeterminado`
     (`esquema_distinto_entre_archivos`) en vez de adivinar.
- **`detect_periodic_series` no agrupaba resúmenes que difieren en el
  nombre de mes en español** (`..._2023_AGOSTO.csv` vs
  `..._2023_SEPTIEMBRE.csv`) — encontrado verificando `detect_series_pattern`
  contra MPCEIP cacao, mismo tipo de bug que motivó este pendiente pero en
  el auto-detect del par a comparar, no en la clasificación en sí. Los
  nombres de mes ahora se normalizan al mismo placeholder que los dígitos
  antes de agrupar por plantilla (con lookaround sobre letras, no `\b`, ya
  que `_` cuenta como carácter de palabra y estos nombres suelen venir
  separados por guion bajo).
- **`_pick_pair` elegía "el más reciente" por `last_modified` de CKAN,
  que resultó no ser confiable** — mismo dataset MPCEIP: el recurso de
  enero 2023 tenía `last_modified` posterior al de septiembre 2023
  (probable corrección/re-subida), así que el auto-pick invertía el orden
  cronológico real por 8 meses. Nueva función pública `period_sort_key`
  (`list_dataset_resources.py`) extrae año/mes del propio nombre del
  recurso y ordena por eso primero, usando el timestamp de CKAN solo como
  desempate.

### Confirmed
- **`detect_series_pattern` verificado de punta a punta, sin argumentos
  adicionales, contra los dos datasets reales que motivaron este
  pendiente:**
  - **MPCEIP cacao** (dataset `96f97d5c-394f-4be6-8046-3266d0cd5711`):
    auto-detectó el par AGOSTO→SEPTIEMBRE 2023 y clasificó correctamente
    `acumulado` (34/34 períodos = 100%), coincidiendo con la cifra de
    verificación e2e ya documentada más abajo. (Nota de corrección: se
    afirmó por error durante esta verificación que `search_datasets` no
    encontraba este dataset — era un bug en el script de diagnóstico
    usado, no un problema real; `search_datasets(query="cacao"/"MPCEIP")`
    sí lo encuentra. Ver ROADMAP.md, sección "Calidad de búsqueda".)
  - **IESS desempleo** (`base-de-datos-seguro-desempleo`): auto-detectó el
    par Junio→Julio 2026 y clasificó correctamente `acumulado` (13/13
    períodos = 100%).
  Primera confirmación de que la clasificación en sí acierta contra el
  portal real —y ahora también el auto-detect del par, sin pasar
  `resource_id_new`/`resource_id_old` a mano— no solo que el tool se
  abstiene con seguridad en datos ambiguos.

## 0.7.0 — 2026-08-26

Soporte de preview para tres formatos que antes solo se podían descargar
crudos (Excel legacy `.xls`, `.tar.gz` y `.zip` que envuelven un
CSV/TSV/TXT), expansión de siglas y sniffing de Content-Type en la
búsqueda/previsualización, y varios fixes de confiabilidad encontrados
verificando contra el portal real. Confirmación de renovación del
certificado TLS del portal.

### Added
- **Soporte `.xls` legacy en `preview_resource_data`**: previsualiza el
  archivo como tabla vía `xlrd` (pura Python, sin binario externo) en vez de
  solo señalar `xls_no_soportado` y apuntar a `download_resource`. Nueva
  función `helpers/csv_reader.preview_xls`, misma forma que `preview_xlsx`.
- **Previsualización de `.tar.gz` en `preview_resource_data`**: descomprime
  el archivo (`tarfile` + `zlib`, stdlib, sin dependencia nueva) y muestra el
  CSV/TSV/TXT interno como tabla. Si el archivo contiene varios miembros,
  prioriza `.csv` > `.tsv` > `.txt` en vez de tomar el primero del archivo
  (evita que un `readme.txt` empaquetado gane sobre el dato real — bug real
  encontrado escribiendo el test de esta función). La descompresión tiene un
  tope de 20 MB para acotar el impacto de un archivo diseñado para expandirse
  desproporcionadamente al descomprimirlo. Nueva función
  `helpers/csv_reader.preview_targz`.
- **Soporte `.zip` en `preview_resource_data`**: descomprime el archivo
  (`zipfile`, stdlib, sin dependencia nueva) y muestra el CSV/TSV/TXT interno
  como tabla, con la misma prioridad `.csv` > `.tsv` > `.txt` que `.tar.gz`
  al elegir el miembro. A diferencia de `.tar.gz`, el directorio central de
  un `.zip` no requiere descomprimir nada para listar los miembros, así que
  basta con acotar la lectura del miembro elegido (sin el paso de
  descompresión con tope que sí hace falta para `.tar.gz`). Lógica de
  selección de miembro extraída a `helpers/csv_reader._pick_member`,
  compartida entre `preview_targz` y el nuevo `preview_zip`.
- **Expansión de siglas/acrónimos en `search_datasets`**: `helpers/acronyms.expand_acronyms`
  agrega el nombre completo de ~13 siglas comunes (ENEMDU, ENSANUT, ENIGHUR,
  ECV, RUC, IESS, SRI, INEC, BCE, SERCOP, SENESCYT, SUPERCIAS, SGR) a la
  consulta antes de mandarla a CKAN. El operador default de Solr en CKAN es
  OR entre términos, así que esto amplía el recall sin restringir el match
  original.
- **Sniffing de Content-Type para recursos sin extensión**: cuando ni la
  extensión de la URL ni el `format` declarado por CKAN son reconocibles,
  `preview_resource_data` hace un sniff best-effort del header HTTP
  `Content-Type` (`helpers/csv_reader.sniff_content_type`, solo lee headers,
  no descarga el body) antes de rendirse. Marca `sniffed_content_type: true`
  en la respuesta cuando esto se activó.

### Fixed
- Refactor interno: la lógica de parseo de CSV se extrajo a
  `helpers/csv_reader._parse_csv_bytes`, compartida entre `preview_csv` y
  `preview_targz`, sin cambios de comportamiento en `preview_csv`.
- `preview_targz` no marcaba `truncated=True` cuando el CSV/TSV/TXT interno
  superaba los 5 MB por sí solo (solo consideraba la descarga y la
  descompresión externas) — el contenido se cortaba igual, pero el preview
  no avisaba. Corregido leyendo un byte de más para detectar el corte, igual
  que ya hacía la descarga original.
- `tools/download_resource.py`: el docstring seguía listando `.tar.gz` y
  `.xls` legacy como formatos que hay que descargar crudos, desactualizado
  desde que `preview_resource_data` empezó a previsualizarlos.
- **`helpers/ckan_client._fetch_json` no nombraba el host en fallas de
  conexión.** Un `httpx.ConnectTimeout`/`ConnectError` real se puede
  stringificar como `""` o `"timed out"` sin mencionar qué host falló.
  Ahora `HTTPStatusError` (ya trae URL+status) y `RequestError` (timeouts,
  conexión rechazada) se distinguen; el segundo caso levanta un
  `RuntimeError` explícito con el host y el tipo de fallo.
- **Tres bugs reales encontrados verificando `.xls`/`.zip` contra el portal
  en vivo** (no solo con archivos sintéticos):
  1. Un `.zip`/`.tar.gz` real más grande que el límite de 5 MB de descarga
     se corta antes de llegar al directorio central (que vive al final del
     archivo en `.zip`), así que `zipfile`/`tarfile` fallan por completo, no
     de forma parcial. Antes esto daba el genérico "está corrupto o
     incompleto"; ahora se detecta la truncación *antes* de intentar
     parsear y se da un mensaje específico apuntando a `download_resource`.
  2. Un `.zip` real sin ningún archivo tabular (paquete GIS raster:
     `.lyr`/`.tif`/`.tif.aux.xml`) hacía que la selección de miembro cayera
     al primer archivo del `.zip` y lo forzara al parser de CSV, crasheando
     con un `csv.Error` sin capturar. `_pick_member` ya no cae a "el primero
     que sea": devuelve `None` cuando ningún miembro parece tabular, y
     ambos previews (`.tar.gz`/`.zip`) dan un mensaje claro listando los
     archivos reales encontrados.
  3. `_parse_csv_bytes` no capturaba `csv.Error` en absoluto (repro real: un
     `\r` suelto sin comillas dentro de un campo) — ahora se traduce a un
     `ValueError` accionable.

### Confirmed
- **Certificado TLS de `www.datosabiertos.gob.ec` renovado** (Let's Encrypt,
  válido 2026-08-07 a 2026-11-05) — verificado contra el portal real.
  `CKAN_INSECURE_TLS` ya estaba en su default seguro (`0`) desde antes; no
  se requirió ningún cambio de código.

## 0.6.0 — 2026-08-18

Integración con el Banco Central del Ecuador (BCEData) y datasets del SRI,
más integración completa de la Superintendencia de Compañías (Supercías):
directorio, ranking financiero, y registro de auditores externos. Prompt
`explorar_tema`, tool `download_resource`, y verificación e2e de cifras de
referencia del roadmap. Endurecimiento de seguridad e infraestructura
(guardia SSRF, uv.lock, Dockerfile, CI).

### Added
- Integración con el Banco Central del Ecuador vía BCEData
  (`contenido.bce.fin.ec/wp-json/bcedata/v1/`): API REST pública y sin
  autenticación, no documentada oficialmente pero descubierta inspeccionando
  el tráfico de red de la app JS del propio BCE (`contenido.bce.fin.ec/bcedata/`)
  y verificada con `curl` plano. Nuevos tools `search_indicadores_bce` (busca
  en el catálogo de ~78 grupos de indicadores: monetario/financiero, finanzas
  públicas, sector externo, sector real) y `get_indicador_bce` (serie de
  tiempo de un grupo, con frecuencia/unidad/rango configurables y defaults
  tomados de la metadata propia del grupo).
- `helpers/bce_client.py`: cachea el árbol completo del catálogo en memoria
  (~98 nodos, TTL 24h — es efectivamente estático) y cada bundle de metadata
  por grupo consultado; la serie de tiempo en sí no se cachea, se pide fresca
  cada vez.
- `search_indicadores_bce` también busca en los nombres de las series
  individuales dentro de cada grupo, no solo en el título del grupo —
  verificado que "desempleo" no aparece en ningún título de grupo (vive
  como serie dentro de "Indicadores del mercado laboral..."), así que una
  búsqueda por título solo se lo hubiera perdido. Arma un índice
  consultando el bundle de los ~78 grupos concurrentemente (primer uso
  tras expirar el caché de 24h tarda ~10-15s), deduplicando series con
  nombre idéntico repetido entre desagregaciones (ej. "DESEMPLEO" aparece
  igual en nacional/urbano/rural).
- Integración con el SRI: tool `search_sri_datasets` sobre `helpers/sri_client.py`,
  que indexa los ~130 archivos (catastro RUC por provincia, recaudación,
  ventas/compras, vehículos, CEL, diccionarios de variables) que el SRI
  publica en su propia página (`sri.gob.ec/datasets`), fuera del portal
  CKAN, por lo que `search_datasets` no los encuentra. Esa página es un
  CMS Liferay sin API — cada archivo vive en un `<p>` con una etiqueta
  corta junto al link de descarga; **ojo:** el agrupamiento por sección que
  ofrece el HTML no es confiable (al menos una sección está mal titulada:
  "Prueba" contiene en realidad los archivos reales de Recaudación), así
  que el parser indexa cada archivo por su propia etiqueta/URL en vez de
  confiar en el título de la sección que lo contiene. Caché de 6h.
- Fuente `sri` en `ecuador://fuentes`
- **Directorio de compañías** (`search_companias`/`get_compania_info`):
  el directorio nacional de compañías (226k+, actualizado a diario) —
  situación legal, representante legal, capital suscrito, CIIU, dirección.
  `helpers/supercias_client.py` parsea el export Excel del portal con
  `ElementTree.iterparse` (el `<dimension>` del archivo viene mal
  declarado y rompe el modo `read_only` de openpyxl), cacheado en memoria
  6h (parseo CPU-bound corre en `asyncio.to_thread` para no bloquear el
  event loop con clientes HTTP concurrentes).
- **Ranking financiero** (`search_ranking`/`get_financials`): segundo
  dataset de Supercías (`bi_ranking.csv`, ~356 MB / ~9M filas) — ingresos,
  activos, patrimonio y ~38 ratios financieros por compañía y año fiscal,
  derivados de balances reales. `helpers/supercias_financials.py` consulta
  un SQLite local construido de antemano por
  `scripts/build_supercias_financials_db.py` (recortado a los últimos 5
  años fiscales, autoajustable), con su propia tabla `companias`
  (expediente, ruc, nombre) cargada desde `bi_compania.csv` — resuelve
  nombre/RUC sin depender del directorio, que se cachea y refresca por
  separado. El build es atómico: construye en `<db>.building`, verifica
  integridad y columnas requeridas, y recién entonces reemplaza la base
  que ya funciona — un build fallido nunca la deja sin datos.
  `helpers/tls.py` gana `legacy_cipher_context()` para el handshake TLS de
  `appscvsmovil.supercias.gob.ec` (host distinto del directorio, exige un
  mínimo de cifrado que OpenSSL 3 rechaza por defecto — mecanismo separado
  del fallback de certificados vencidos).
- **Registro de auditores externos** (`search_auditores`/`get_auditor_info`):
  tercer dataset de Supercías, el registro de firmas/personas autorizadas
  para actuar como auditores externos (1,447 filas, ~190 KB, mismo host y
  patrón de refresco diario que el directorio). `_parse_xlsx` generalizado
  para aceptar `header_markers` configurables, ya que este export usa
  `IDENTIFICACION` como columna de identificación en vez de `RUC`.
- Prompt MCP `explorar_tema`: exploración temática transversal (datasets,
  trámites, regulaciones, contratos y riesgos) en una sola guía, en vez de
  requerir un prompt por fuente
- Tool `download_resource(resource_id, format="json")`: baja el archivo
  crudo de un recurso en base64 (máx. 5 MB, mismo límite que
  `preview_resource_data`) para formatos que no se pueden previsualizar
  como tabla — pensado sobre todo para `.rar`, `.tar.gz` y `.xls` legacy,
  pero sirve para cualquier resource_id. `format="text"` (el default) solo
  confirma la descarga; hace falta `format="json"` para recibir
  `content_base64`
- `preview_resource_data` señala `.rar`, `.tar.gz` y `.xls` explícitamente
  (`rar_no_soportado`, `tar_gz_no_soportado`, `xls_no_soportado`, antes
  algunos de estos caían en el genérico "formato no soportado" o incluso
  se intentaban parsear como CSV — ver fix debajo), y esos mensajes apuntan
  a `download_resource`
- `helpers/safe_download.py`: guardia SSRF centralizada (`assert_public_url`,
  `safe_stream`) para descargas cuya URL viene de metadata externa no
  confiable — hoy `preview_resource_data` y `download_resource` (URLs de
  recursos CKAN, definidas por quien publica el dataset, no por este código).
  Valida la URL inicial y cada hop de redirección contra IPs
  privadas/loopback/link-local/multicast/reservadas/no especificadas antes
  de conectar; tope de 5 redirecciones. No cubre DNS rebinding (documentado
  explícitamente en el docstring del módulo).
- `helpers/csv_reader.py`: `download_bytes()` ahora usa `safe_stream()` en
  vez de `httpx` con `follow_redirects=True`.

### Changed
- `uv.lock` ahora se commitea (`.gitignore` tenía `*.lock` sin excepción);
  CI usa `uv sync --locked` y corre en Python 3.11/3.12/3.13 (antes solo
  3.12, pese a que `pyproject.toml` declara `>=3.11` y el Dockerfile usa
  3.13).
- Dockerfile: copiaba `pyproject.toml` e instalaba antes de copiar el código
  fuente — `pip install .` corría sin los paquetes (`helpers/`, `tools/`,
  etc.) ni el `README.md` que el propio `pyproject.toml` declara, y solo
  "funcionaba" porque el `COPY . .` posterior ponía los archivos crudos en
  el path de Python. Ahora usa `uv sync --locked --no-dev` con el código
  copiado antes.
- Nuevo `.dockerignore` (`.git/`, `.env`, caches, `tests/` no entraban al
  build context antes).

### Fixed
- `preview_resource_data` evaluaba el `format` declarado por CKAN *antes*
  que la extensión de la URL del recurso. Un recurso declarado `CSV` en
  CKAN pero servido como `.tar.gz` o `.xlsx` (ambos casos reales,
  encontrados en SRI y MPCEIP durante la verificación e2e) terminaba
  enviado al parser de CSV en vez de a un mensaje de error o al parser
  correcto. Ahora una extensión de URL reconocible tiene prioridad sobre
  un `format` declarado inconsistente
- Límite de descarga de 5 MB inconsistente: el chequeo de `Content-Length`
  usaba `>` pero el acumulador de bytes en streaming usaba `>=`, así que un
  archivo de exactamente 5 MB podía marcarse como truncado pese a que la
  documentación dice "máx. 5 MB". Ambos chequeos ahora usan `>`

## 0.5.1 — 2026-08-13

### Added
- `created` y `last_modified` por recurso en `list_dataset_resources`, para
  poder identificar el archivo más reciente de un dataset con archivos
  periódicos sin tener que llamar a `get_resource_info` por cada uno
- `get_dataset_info` ahora incluye `source_url` (el campo "Fuente" del
  dataset: link a donde la entidad publicadora mantiene el dato original,
  fuera del portal) y `extras` (metadatos personalizados que la entidad haya
  agregado más allá del esquema estándar)
- `preview_resource_data` (CSV) ahora descarta columnas de geometría/WKT
  (`geom`, `wkt`, polígonos detectados por contenido) para no inundar el
  preview con coordenadas, y convierte columnas en formato decimal europeo
  (`7.760,2` → `7760.2`) a notación estándar. El mismo descarte de columnas
  de geometría aplica también al preview de JSON plano (arrays de objetos)
- `list_dataset_resources` ahora avisa cuando 3+ recursos de un dataset
  parecen ser una serie periódica (nombres casi idénticos, solo cambian
  números/fechas), para que quien consulte revise si cada archivo nuevo
  reemplaza a los anteriores o los complementa antes de sumar valores

### Changed
- `CKAN_INSECURE_TLS` ahora es `0` (desactivado) por defecto — el
  certificado de `www.datosabiertos.gob.ec` que expiró el 2026-07-28 fue
  renovado el 2026-08-07 (válido hasta 2026-11-05). Seguía activado por
  defecto desde que se agregó el fallback; poner `CKAN_INSECURE_TLS=1` solo
  si el certificado del portal vuelve a fallar

## 0.5.0 — 2026-08-10

### Added
- Integración Instituto Geofísico EPN (IG-EPN): tool `search_sismos` sobre el
  catálogo sísmico público (`portal/eventos/www/events.csv`) con filtros por
  texto, magnitud mínima y días, hora local (UTC-5) + UTC, y enlace al detalle
  de cada evento
- `helpers/igepn_client.py` con caché TTL (~2 min) y parseo tolerante del CSV
  (cabecera opcional, comas sin comillas en `place`)
- Fuente `igepn` en `ecuador://fuentes`; paso de sismos en el prompt
  `monitorear_riesgos`

## 0.4.4 — 2026-08-04

### Added
- `format=json` en tools restantes: `get_resource_info`, `get_organization_info`, `search_organizations`, `list_categories`, `get_category_info`, `list_instituciones`, `get_institucion_info`, `get_contrato_info`

## 0.4.3 — 2026-08-04

### Added
- DPA parroquias offline (~1040) + `lookup_ubicacion` con `nivel=parroquia`
- Resource MCP `ecuador://parroquias`
- Script `scripts/fetch_parroquias.py` (fuente ArcGIS Parroquias_del_Ecuador)
- `format=json` en `get_dataset_info`, `list_dataset_resources`, `preview_resource_data`, `query_resource_data`

## 0.4.2 — 2026-08-04

### Added / Improved
- SERCOP: cooldown + negative cache + `SercopRateLimitError` con mensaje claro
- Caché SERCOP ampliada a 30 min; respeta `Retry-After` cuando existe
- `format=json` en `search_tramites`, `search_regulaciones`, `get_tramite_info`, `get_regulacion_info`

## 0.4.1 — 2026-08-04

### Added
- `list_recent_datasets` (CKAN ordenado por `metadata_modified`)
- Smoke e2e `scripts/smoke_e2e.py`
- Más keywords auto-mapeadas en `search_tramites`
- `format=json` en `search_datasets`

## 0.4.0 — 2026-08-04

### Added
- DPA cantones offline (224) + `lookup_ubicacion` con `nivel=provincia|canton|auto`
- Resource MCP `ecuador://cantones`
- Integración SGR: `search_eventos_riesgo` (COE2) y `list_sat_tsunami`
- Prompt MCP `monitorear_riesgos`
- Parámetro `format=text|json` en tools clave (`list_capabilities`, `lookup_ubicacion`, `search_contratos`, eventos/SAT)
- Caché TTL (10 min) para búsquedas SERCOP

### Changed
- `search_contratos` corrige fallback de años cuando `year=0`
- README y capabilities actualizados (23 tools)

## 0.3.2 — 2026-08-04

- `list_capabilities`, `lookup_ubicacion` (provincias), resources `ecuador://*`

## 0.3.1 — 2026-08-04

- Prompts MCP, vínculo trámite→regulaciones, fallback de años SERCOP

## 0.3.0 — 2026-08-04

- Búsqueda unificada, DataStore, preview JSON/XLSX, regulaciones gob.ec, contratos SERCOP, CI/tests
