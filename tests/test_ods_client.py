from helpers.sources import ods_client


def test_parse_archivos_resolves_relative_links_and_reads_the_year():
    page = (
        '<a href="/wp-content/uploads/2024/08/Informe-Avance-ODS-2022.pdf">Descargar</a>'
        '<a href="/wp-content/uploads/2024/08/Informe-Avance-ODS-2022.pdf">Descargar</a>'
        '<a href="/wp-content/uploads/2026/11/anexoPND25-29-1.xlsx"></a>'
    )

    assert ods_client.parse_archivos(page, "informe_avance", "pdf") == [
        {
            "titulo": "Informe Avance ODS 2022",
            "url": "https://www.odsecuador.ec/wp-content/uploads/2024/08/Informe-Avance-ODS-2022.pdf",
            "formato": "PDF",
            "tipo": "informe_avance",
            "anio": 2022,
        }
    ]
    [anexo] = ods_client.parse_archivos(page, "alineacion_pnd", "xlsx")
    assert anexo["titulo"] == "anexoPND25 29 1"
    assert "anio" not in anexo
