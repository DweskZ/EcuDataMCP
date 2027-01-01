from helpers.sources import arca_client


def test_parse_boletines_keeps_only_the_bulletins():
    url = "https://www.regulacionagua.gob.ec/wp-content/uploads/2026/06/Boletin-Estadistico-APS_2024_fnl.pdf"
    page = f'<a href="{url}">x</a><iframe src="{url}"></iframe><a href="/Directorio.pdf">y</a>'

    assert arca_client.parse_boletines(page) == [
        {"titulo": "Boletin Estadistico APS 2024 fnl", "url": url, "formato": "PDF"}
    ]
