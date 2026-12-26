import re

# Common Ecuadorian survey/institution acronyms users type, spelled out the
# way CKAN's own metadata titles/descriptions actually spell them (verified
# against INEC/institution naming, not guessed). CKAN's search underperforms
# on a bare acronym because the catalog text rarely contains the acronym
# itself, only the full name. SNIESE is the exception: its full name appears
# nowhere in the catalog, so it expands to the words of the dataset it feeds
# (SENESCYT's "Base de datos de oferta académica de las IES").
_ACRONYM_EXPANSIONS: dict[str, str] = {
    "enemdu": "encuesta nacional de empleo desempleo y subempleo",
    "ensanut": "encuesta nacional de salud y nutricion",
    "enighur": "encuesta nacional de ingresos y gastos de los hogares urbanos y rurales",
    "ecv": "encuesta de condiciones de vida",
    "ruc": "registro unico de contribuyentes",
    "iess": "instituto ecuatoriano de seguridad social",
    "sri": "servicio de rentas internas",
    "inec": "instituto nacional de estadistica y censos",
    "bce": "banco central del ecuador",
    "sercop": "servicio nacional de contratacion publica",
    "senescyt": "secretaria de educacion superior ciencia tecnologia e innovacion",
    "sniese": "oferta academica carreras programas educacion superior",
    "supercias": "superintendencia de companias valores y seguros",
    "sgr": "servicio nacional de gestion de riesgos y emergencias",
}

# How SERCOP's buyer field spells institutions people name by their acronym. The
# source compares accents, so only the unaccented part of the name is used. On
# 2026-12-26 "IESS" found 455 processes of 2025, mostly clinics, and the full
# name 1,798; "EPMAPS" found 8 of 2026, of another company, and this one 287.
_BUYER_NAMES: dict[str, str] = {
    "iess": "instituto ecuatoriano de seguridad social",
    "epmaps": "metropolitana de agua potable",
    "epmmop": "metropolitana de movilidad",
    "celec": "corporacion electrica del ecuador",
}

_WORD_RE = re.compile(r"\w+", re.UNICODE)


def expand_acronyms(query: str) -> str:
    """Append full-term expansions for known Ecuadorian acronyms in `query`.

    This can also narrow a search: CKAN's default `mm` ("2<-1 5<80%") asks a
    document to hold most of the words, so one with only the acronym may drop
    out (data.iadb.org, 2026-12-24: "sri" 15 results, expanded 0).
    ckan_client.search_datasets compares both and keeps the larger result.
    """
    query_lower = query.lower()
    words = _WORD_RE.findall(query_lower)
    expansions = [
        _ACRONYM_EXPANSIONS[w]
        for w in dict.fromkeys(words)  # dedupe, preserve order
        if w in _ACRONYM_EXPANSIONS and _ACRONYM_EXPANSIONS[w] not in query_lower
    ]
    if not expansions:
        return query
    return f"{query} {' '.join(expansions)}"


def buyer_name(buyer: str) -> str:
    """The registered name to search for when the buyer is given as an acronym."""
    return _BUYER_NAMES.get(buyer.strip().lower(), buyer.strip())
