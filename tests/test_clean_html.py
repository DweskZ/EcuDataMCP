from helpers.sources.gobec_client import _clean_html


def test_clean_html_unescapes_double_encoded_quotes():
    raw = "&amp;quot;0080 Reglamento&amp;quot;"
    assert _clean_html(raw) == '"0080 Reglamento"'


def test_clean_html_lists():
    raw = "<p>Intro</p><ul><li>Uno</li><li>Dos</li></ul>"
    text = _clean_html(raw)
    assert "Intro" in text
    assert "- Uno" in text
    assert "- Dos" in text


def test_clean_html_keeps_less_than_signs():
    # A cost table with "< 10 ha" lost everything up to the next ">".
    raw = "<p>Predios &lt; 10 ha: USD 50; predios &gt; 10 ha: USD 90</p>"
    assert _clean_html(raw) == "Predios < 10 ha: USD 50; predios > 10 ha: USD 90"
