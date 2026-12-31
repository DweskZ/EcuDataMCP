"""Fast checks on the static site build (run from web/: ``uv run pytest``)."""

from __future__ import annotations

import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

import pytest

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB))

import build

PAGES_BASE = "/EcuDataMCP/"


@pytest.fixture(scope="module")
def site(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("site")
    original = build.SITE
    build.SITE = out
    try:
        env = build.build_env()
        build.render_lang(env, "es")
        build.render_lang(env, "en")
        build.write_404(env)
        build.copy_assets()
        build.copy_datos()
    finally:
        build.SITE = original
    return out


def test_extract_main_text_skips_chrome_scripts_and_unescapes():
    html = (
        "<head><script>localStorage.x</script></head><nav>NAVTEXT</nav>"
        '<main id="main"><style>.a{}</style><p>Tom &amp; Jerry</p>'
        '<script>{"role": "user"}</script></main><footer>FOOT</footer>'
    )
    text = " ".join(build.extract_main_text(html).split())
    assert text == "Tom & Jerry"


def test_search_index_contains_only_main_text(site):
    for rel in ("search.json", "en/search.json"):
        raw = (site / rel).read_text(encoding="utf-8")
        assert "localStorage" not in raw
        assert '\\"role\\"' not in raw


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("href", "src") and value:
                self.urls.append(value)


def test_internal_links_resolve(site):
    missing = []
    for page in site.rglob("*.html"):
        parser = _Links()
        parser.feed(page.read_text(encoding="utf-8"))
        for url in parser.urls:
            parts = urlparse(url)
            if parts.scheme or parts.netloc or not parts.path:
                continue  # external, mailto:, or fragment-only
            path = unquote(parts.path)
            if path.startswith(PAGES_BASE):
                target = site / path[len(PAGES_BASE) :]
            elif path.startswith("/"):
                target = site / path.lstrip("/")
            else:
                target = page.parent / path
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                missing.append(f"{page.relative_to(site)} -> {url}")
    assert not missing, missing


def test_404_and_og_locale(site):
    page = (site / "404.html").read_text(encoding="utf-8")
    assert f'href="{PAGES_BASE}index.html"' in page
    assert f'href="{PAGES_BASE}en/index.html"' in page
    assert 'og:locale" content="es_EC"' in (site / "index.html").read_text(encoding="utf-8")
    en = (site / "en" / "index.html").read_text(encoding="utf-8")
    assert 'og:locale" content="en_US"' in en
    assert 'og:locale:alternate" content="es_EC"' in en


@pytest.mark.parametrize("lang", ["es", "en"])
def test_home_counts_match_data(site, lang):
    tools = build.complete_tool_catalog(
        build.load_json(lang, "tools.json"),
        build.load_json("es", "tool_signatures.json"),
        lang,
    )
    tool_count = sum(len(cat["tools"]) for cat in tools)
    source_count = len(build.flatten_sources(build.load_json(lang, "sources.json")))
    home = site / ("index.html" if lang == "es" else "en/index.html")
    nums = re.findall(r'<span class="num">(\d+)</span>', home.read_text(encoding="utf-8"))
    assert str(tool_count) in nums
    assert str(source_count) in nums


@pytest.mark.parametrize("lang", ["es", "en"])
def test_home_atlas_is_data_driven(site, lang):
    home = (site / ("index.html" if lang == "es" else "en/index.html")).read_text(encoding="utf-8")
    source_count = len(build.flatten_sources(build.load_json(lang, "sources.json")))
    answers = build.load_json(lang, "stored_answers.json")
    assert home.count('class="dot"') == source_count
    assert home.count('class="qa-card"') == len(answers["answers"])
    assert f"v{answers['server_version']}" in home
    assert 'id="home-data"' in home


@pytest.mark.parametrize("lang", ["es", "en"])
def test_home_stored_answers_are_always_visible_cards(site, lang):
    home = (site / ("index.html" if lang == "es" else "en/index.html")).read_text(encoding="utf-8")
    assert len(re.findall(r'<article class="qa-card"', home)) == 8
    assert '<details class="qa"' not in home


@pytest.mark.parametrize("lang", ["es", "en"])
def test_assets_are_cache_busted(site, lang):
    home = (site / ("index.html" if lang == "es" else "en/index.html")).read_text(encoding="utf-8")
    assert re.search(r'site\.css\?v=[0-9a-f]{10}"', home)
    assert re.search(r'home\.css\?v=[0-9a-f]{10}"', home)
    assert re.search(r'home\.js\?v=[0-9a-f]{10}"', home)


@pytest.mark.parametrize("lang", ["es", "en"])
def test_home_has_no_hero_search(site, lang):
    home = (site / ("index.html" if lang == "es" else "en/index.html")).read_text(encoding="utf-8")
    assert 'id="sform"' not in home
    assert 'id="results"' not in home
    assert "lexicon" not in home
    assert 'class="chip"' in home


def test_stored_answers_keep_the_same_ids_in_both_languages():
    es = build.load_json("es", "stored_answers.json")
    en = build.load_json("en", "stored_answers.json")
    assert [a["id"] for a in es["answers"]] == [a["id"] for a in en["answers"]]
    assert [a["url"] for a in es["answers"]] == [a["url"] for a in en["answers"]]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_datos_page_shows_the_snapshot(site, lang):
    snapshot = json.loads((build.DATA / "datos.json").read_text(encoding="utf-8"))
    page = (site / ("datos.html" if lang == "es" else "en/datos.html")).read_text(encoding="utf-8")

    # The latest country-risk value, in the page language's number format.
    riesgo = snapshot["cards"]["economia"]["riesgo_pais"]["puntos"][-1][1]
    assert build.format_number(riesgo, 0, lang) in page
    # Every card names the tool call behind it. The economy monitor has its own page.
    cards = {name: items for name, items in snapshot["cards"].items() if name != "monitor"}
    for items in cards.values():
        for item in items.values():
            assert item["llamada"]["tool"] in page
    # One map dot per earthquake inside the mainland map.
    quakes = build.build_quakes(
        snapshot["cards"]["sismos"]["ultimos_30_dias"], lang, build.load_provinces()
    )
    dots = re.search(r'<g class="quakes">(.*?)</g>', page, re.DOTALL).group(1)
    assert dots.count("<circle") == sum(1 for e in quakes["events"] if e["on_map"])


def test_number_format_and_unshout():
    assert build.format_number(10565.874, 0, "es") == "10.566"
    assert build.format_number(3.06, 2, "es") == "3,06"
    assert build.format_number(10565.874, 1, "en") == "10,565.9"
    assert (
        build.unshout("PARROQUIA IZAMBA DEL CANTÓN AMBATO") == "Parroquia Izamba del Cantón Ambato"
    )


@pytest.mark.parametrize("lang", ["es", "en"])
def test_quake_text_gives_the_total_not_the_events_shown(lang, tmp_path, monkeypatch):
    data = tmp_path / "data"
    shutil.copytree(build.DATA, data)
    snapshot = json.loads((data / "datos.json").read_text(encoding="utf-8"))
    item = snapshot["cards"]["sismos"]["ultimos_30_dias"]
    item["total"] = 250
    (data / "datos.json").write_text(json.dumps(snapshot), encoding="utf-8")
    monkeypatch.setattr(build, "DATA", data)
    monkeypatch.setattr(build, "SITE", tmp_path / "site")
    build.render_lang(build.build_env(), lang)

    folder = tmp_path / "site" / ("" if lang == "es" else "en")
    page = (folder / "datos.html").read_text(encoding="utf-8")
    shown = len(item["eventos"])
    assert ("250 sismos" if lang == "es" else "250 earthquakes") in page
    assert (f"los {shown} más recientes" if lang == "es" else f"the latest {shown}") in page


def test_search_panel_never_writes_index_text_as_html():
    assert "innerHTML" not in (build.ASSETS / "site.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("lang", ["es", "en"])
def test_cloud_clients_are_not_given_a_localhost_url(lang):
    clients = {c["id"]: c for c in build.load_json(lang, "clients.json")}
    for name in ("chatgpt", "le-chat", "huggingchat"):
        assert "http://localhost" not in json.dumps(clients[name])


def test_an_empty_notice_list_says_there_are_none():
    t = {"sin_avisos": "NONE-ACTIVE", "sin_dato": "NOT-FETCHED", "fuente": "F", "consultado": "C"}
    card = build.build_env().get_template("datos_macros.html").module.notice_list
    empty = {
        "avisos": [],
        "url": "https://example.org",
        "fetched": "hoy",
        "call": {"tool": "get_cortes_horarios", "args": {}},
    }

    html = card("EEASA", "Ambato", empty, t)
    assert "NONE-ACTIVE" in html and "NOT-FETCHED" not in html and "get_cortes_horarios" in html
    assert "NOT-FETCHED" in card("EEASA", "Ambato", None, t)


def test_every_source_status_has_a_label_in_both_languages():
    for lang, folder in (("es", WEB / "data"), ("en", WEB / "en" / "data")):
        raw = (folder / "sources.json").read_text(encoding="utf-8")
        statuses = set(re.findall(r'"status": "([^"]+)"', raw))
        assert statuses <= set(build.STATUS_LABELS[lang])
