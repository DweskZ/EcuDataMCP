import re

from mcp.server.mcpserver import MCPServer

from helpers.geo_proxy import hidden_tools


def _aviso_ocultas(text: str) -> str:
    """`text` plus a note on the tools it names that this server hides."""
    ocultas = sorted(t for t in hidden_tools() if re.search(rf"\b{re.escape(t)}\b", text))
    if not ocultas:
        return text
    return f"{text}\nEste servidor no ofrece {', '.join(ocultas)}: omite esos pasos y dilo."


def register_workflow_prompts(mcp: MCPServer) -> None:
    @mcp.prompt(
        name="explorar_datos",
        title="Explorar datos abiertos",
        description="Guía para encontrar y previsualizar datasets del portal CKAN de Ecuador.",
    )
    def explorar_datos(tema: str = "salud") -> str:
        """Prompt para explorar datasets abiertos por tema."""
        return _aviso_ocultas(
            f"Quiero explorar datos abiertos de Ecuador sobre '{tema}'.\n"
            "1) Usa search_ecuador o search_datasets con ese tema.\n"
            "2) Elige el dataset más relevante y llama get_dataset_info.\n"
            "3) Lista recursos con list_dataset_resources.\n"
            "4) Si hay CSV/JSON/XLSX, usa query_resource_data (DataStore) "
            "o preview_resource_data y resume hallazgos clave con cifras.\n"
            "Responde en español, cita IDs y URLs útiles."
        )

    @mcp.prompt(
        name="consultar_tramite",
        title="Consultar un trámite",
        description="Guía para requisitos, costo y pasos de un trámite en gob.ec.",
    )
    def consultar_tramite(tramite: str = "RUC") -> str:
        """Prompt para consultar trámites gubernamentales."""
        return _aviso_ocultas(
            f"Necesito los requisitos para el trámite '{tramite}' en Ecuador.\n"
            "1) Usa search_tramites (con institution_id si lo conoces: "
            "SRI=8, Registro Civil=23, ANT=48, Cancillería=6, IESS=163).\n"
            "2) Toma el tramite_id más relevante y llama get_tramite_info.\n"
            "3) Resume requisitos, costo, tiempo, canales y regulaciones vinculadas.\n"
            "Responde en español, claro y accionable para un ciudadano."
        )

    @mcp.prompt(
        name="investigar_contrato",
        title="Investigar contrato público",
        description="Guía para buscar contrataciones SERCOP/OCDS por palabra clave.",
    )
    def investigar_contrato(tema: str = "medicinas", anio: str = "0") -> str:
        """Prompt para investigación de compras públicas."""
        if "search_contratos" in hidden_tools():
            return _aviso_ocultas(
                f"Investiga contrataciones públicas de Ecuador sobre '{tema}'.\n"
                "Este servidor no tiene acceso a la API de SERCOP, así que no puede buscar "
                "contratos por tema. Dilo así, sin concluir que no existen, y remite a "
                "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/.\n"
                "Como apoyo, get_banderas_rojas trae puntajes de riesgo por procedimiento "
                "sobre datos de SERCOP, solo hasta marzo de 2024."
            )
        year_hint = (
            f"Usa year={anio}."
            if anio and anio != "0"
            else "Si no hay resultados este año, deja year=0 para probar años previos."
        )
        return _aviso_ocultas(
            f"Investiga contrataciones públicas de Ecuador sobre '{tema}'.\n"
            f"1) Usa search_contratos(query='{tema}'). {year_hint}\n"
            "2) Elige 1–3 OCIDs relevantes y llama get_contrato_info.\n"
            "3) Resume comprador, proveedor, montos, tipo de procedimiento y estado.\n"
            "Responde en español; si la API rate-limita (429), indícalo y reintenta."
        )

    @mcp.prompt(
        name="buscar_regulacion",
        title="Buscar regulación",
        description="Guía para encontrar normas y referencias de Registro Oficial.",
    )
    def buscar_regulacion(tema: str = "datos personales") -> str:
        """Prompt para buscar regulaciones en gob.ec."""
        return _aviso_ocultas(
            f"Busca regulaciones ecuatorianas relacionadas con '{tema}'.\n"
            "1) Usa search_regulaciones con ese tema.\n"
            "2) Detalla 1–3 con get_regulacion_info (tipo, R.O., PDF).\n"
            "3) Si aplica a un trámite concreto, sugiere search_tramites / get_tramite_info.\n"
            "Responde en español con referencias claras al Registro Oficial."
        )

    @mcp.prompt(
        name="explorar_tema",
        title="Explorar un tema a través de todas las fuentes",
        description="Guía para recorrer datasets, trámites, regulaciones, contratos y riesgos de un tema en una sola pasada.",
    )
    def explorar_tema(tema: str = "empleo") -> str:
        """Prompt para exploración temática transversal a todas las fuentes del MCP."""
        contratos = "get_contrato_info" not in hidden_tools()
        return _aviso_ocultas(
            f"Quiero un panorama completo sobre '{tema}' en Ecuador, cruzando "
            "todas las fuentes disponibles en este MCP.\n"
            f"1) Empieza con search_ecuador('{tema}') para ver qué hay en cada fuente "
            f"(datasets, trámites, regulaciones, {'contratos, ' if contratos else ''}riesgos) "
            "de un vistazo.\n"
            "2) Si hay datasets relevantes, profundiza con get_dataset_info y "
            "list_dataset_resources; usa query_resource_data o preview_resource_data "
            "para traer cifras concretas.\n"
            "3) Si hay trámites relacionados, usa get_tramite_info para requisitos y costos.\n"
            + (
                "4) Si hay regulaciones o contratos públicos relevantes, detállalos con "
                "get_regulacion_info / get_contrato_info.\n"
                if contratos
                else "4) Si hay regulaciones relevantes, detállalas con get_regulacion_info. Este "
                "servidor no tiene acceso a los contratos de SERCOP: dilo en la respuesta.\n"
            )
            + "5) Si el tema toca riesgos o emergencias, revisa search_eventos_riesgo "
            "o search_sismos según aplique.\n"
            "Organiza la respuesta en español por fuente (Datos Abiertos, Trámites, "
            f"Regulaciones, {'Contratos, ' if contratos else ''}Riesgos), citando IDs y URLs, y omite las "
            "secciones sin resultados relevantes."
        )

    @mcp.prompt(
        name="buscar_inec",
        title="Buscar datos del INEC en sus tres fuentes",
        description="Guía para buscar una operación estadística del INEC probando ANDA, Ecuador en Cifras y, como último recurso, el Banco de Datos Abiertos (BIINEC).",
    )
    def buscar_inec(tema: str = "empleo") -> str:
        """Prompt para recorrer las fuentes del INEC en el orden correcto."""
        return _aviso_ocultas(
            f"Busca información del INEC sobre '{tema}'. El INEC publica sus datos "
            "en tres sitios distintos que no son intercambiables — sigue este orden, "
            "no pares en el primer resultado sin revisar si responde la pregunta:\n\n"
            + (
                "1) **ANDA** — este servidor no lo ofrece (anda.inec.gob.ec rechaza "
                "conexiones desde fuera de la región): salta el paso 1, empieza en el 2 y remite a "
                "https://anda.inec.gob.ec/anda5/ para microdatos.\n"
                if "search_anda" in hidden_tools()
                else f"1) **ANDA (search_anda('{tema}'))** — el catálogo más amplio (437+ "
                "encuestas/censos/registros). Empieza aquí siempre: te dice si la "
                "operación existe y si tiene microdatos descargables "
                "(`microdatos_disponibles`). Si el resultado dice 'no (solo agregados)' "
                "(típico de índices como IPC), la operación existe pero el archivo real "
                "no está aquí — sigue al paso 2, no lo reportes como 'sin datos'. Si sí "
                "tiene microdatos, usa get_anda_survey_info y download_anda_microdata.\n"
            )
            + f"2) **Ecuador en Cifras (search_inec_estadisticas('{tema}'))** — ~75 "
            "temas con boletines, metodología y series históricas agregadas "
            "(Excel/CSV/PDF). Es la fuente correcta para el caso 'solo agregados' del "
            "paso 1, y también para cifras publicadas recientes (inflación, pobreza, "
            "empleo). Sigue con get_inec_estadistica_files sobre el tema que "
            "coincida.\n"
            f"3) **BIINEC (search_biinec_extras('{tema}'))** — solo si los pasos 1 y "
            "2 no encontraron nada. Este tool NO busca en vivo dentro de BIINEC (su "
            "flujo requiere sesión JSF, no vale la pena automatizarlo) — es una lista "
            "pequeña, armada a mano, de registros publicados en BIINEC (módulos "
            "ambientales/administrativos), con su equivalente en Ecuador en Cifras cuando existe. Si tampoco "
            "hay resultado ahí, el tool mismo indica cómo buscar directamente en "
            "aplicaciones3.ecuadorencifras.gob.ec/BIINEC-war/ — pásale esa instrucción "
            "al usuario en vez de asumir que el dato no existe.\n\n"
            "Responde en español, indicando de cuál de las tres fuentes viene cada "
            "dato."
        )

    @mcp.prompt(
        name="monitorear_riesgos",
        title="Monitorear riesgos / emergencias",
        description="Guía para consultar eventos SGR COE y estaciones SAT tsunami.",
    )
    def monitorear_riesgos(lugar: str = "Pichincha", evento: str = "") -> str:
        """Prompt para riesgos y emergencias."""
        evento_line = (
            f"Filtra evento='{evento}'."
            if evento
            else "Si aplica, filtra por evento (Deslizamiento, Inundación, Aluvión, etc.)."
        )
        return _aviso_ocultas(
            f"Revisa eventos de riesgo en Ecuador para '{lugar}'.\n"
            "1) Usa lookup_ubicacion para confirmar provincia/cantón/parroquia.\n"
            f"2) Llama search_eventos_riesgo(provincia o canton='{lugar}', "
            f"estado='Seguimiento'). {evento_line}\n"
            "3) Resume eventos activos, impactos y descripción.\n"
            "4) Si el usuario pregunta por tsunami/SAT, usa list_sat_tsunami.\n"
            "5) Si pregunta por sismos/temblores recientes, usa search_sismos "
            f"(IG-EPN), p. ej. search_sismos(query='{lugar}', dias=7). "
            "Para años anteriores o el mayor de un año, usa fuente='usgs' con desde, hasta "
            "y orden='magnitud'.\n"
            "Aclara que es información pública de apoyo, no un canal oficial de alerta."
        )
