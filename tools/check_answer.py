import asyncio
import logging
from collections.abc import Awaitable, Callable
from difflib import get_close_matches
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from pydantic import BaseModel, ConfigDict, Field

from helpers.format_out import render_structured
from helpers.logging import MAIN_LOGGER_NAME, log_tool
from helpers.result_types import ResultadoFicha
from helpers.tool_meta import READ_ONLY
from helpers.verificacion.comparar import Cita, Veredicto, comparar
from helpers.verificacion.observaciones import Resultado, leer_resultado

logger = logging.getLogger(MAIN_LOGGER_NAME)

_NOMBRE = "check_answer"
MAX_CIFRAS = 20
MAX_LLAMADAS = 10
_SIMULTANEAS = 3
_SEGUNDOS_POR_LLAMADA = 60.0
# Series tools whose `hasta` can be dropped, to see whether there is newer data.
_CON_HASTA = frozenset(
    {
        "get_indicador_bce",
        "get_bce_indicador_diario",
        "get_bce_iem_table",
        "get_serie_internacional",
    }
)
_HASTA_OBLIGATORIO = frozenset({"xm", "comtrade"})
# Without `desde` these answer only the latest observations, which can leave out the
# cited period.
_VENTANA_SIN_DESDE = frozenset({"get_bce_indicador_diario", "get_serie_internacional"})


class CifraCitada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valor: str | float | None = Field(
        description="As the answer writes it, as text: '41,3', '37.152'. Null if it says the "
        "figure is not published."
    )
    herramienta: str = Field(description="Tool that gave the figure.")
    argumentos: dict[str, Any] = Field(
        default_factory=dict, description="The arguments of that call."
    )
    periodo: str = Field(default="", description="2025, 2026-11, 2026-T3 or 2026-11-30.")
    serie: str = Field(
        default="",
        description="Row, column or series, as the result names it; join parts with '|'. In a PDF, "
        "the words next to the figure.",
    )
    unidad: str = Field(default="", description="As written: '%', 'millones de USD'.")
    comparado_con: str = Field(
        default="", description="If the figure is a change: the period it is measured from."
    )


class _Lectura:
    """What a call returned when it ran again, or why it did not."""

    def __init__(self, datos: dict[str, Any] | None = None, error: str = "") -> None:
        self.error = error
        self.resultado: Resultado | None = leer_resultado(datos) if datos is not None else None
        metadatos = (datos or {}).get("metadatos") or {}
        self.fuente = {
            k: metadatos[k] for k in ("fuente", "url_fuente", "consultado_en") if metadatos.get(k)
        }
        obsoleta = metadatos.get("respuesta_obsoleta")
        self.copia = str(obsoleta.get("datos_de"))[:10] if isinstance(obsoleta, dict) else ""


def _sin_hasta(herramienta: str, argumentos: dict[str, Any]) -> dict[str, Any] | None:
    if herramienta not in _CON_HASTA or not argumentos.get("hasta"):
        return None
    if herramienta in _VENTANA_SIN_DESDE and not argumentos.get("desde"):
        return None
    if argumentos.get("fuente") in _HASTA_OBLIGATORIO:
        return None
    return {k: v for k, v in argumentos.items() if k != "hasta"}


Llamar = Callable[[str, dict[str, Any]], Awaitable[Any]]


async def _datos(llamar: Llamar, herramienta: str, argumentos: dict[str, Any]) -> dict[str, Any]:
    async with asyncio.timeout(_SEGUNDOS_POR_LLAMADA):
        respuesta = await llamar(herramienta, argumentos)
    datos = getattr(respuesta, "structured_content", None)
    if getattr(respuesta, "is_error", False) or not isinstance(datos, dict):
        # A forwarded call reports its error in the result instead of raising it.
        texto = next((c.text for c in respuesta.content if hasattr(c, "text")), "sin resultado")
        raise ToolError(texto)
    return datos


async def _releer(llamar: Llamar, herramienta: str, argumentos: dict[str, Any]) -> _Lectura:
    amplios = _sin_hasta(herramienta, argumentos)
    if amplios is not None:
        try:
            lectura = _Lectura(await _datos(llamar, herramienta, amplios))
        except (ToolError, TimeoutError):
            lectura = None
        if lectura and lectura.resultado and not lectura.resultado.recortado:
            return lectura
    try:
        return _Lectura(await _datos(llamar, herramienta, argumentos))
    except TimeoutError:
        return _Lectura(error=f"{herramienta} no respondió en {_SEGUNDOS_POR_LLAMADA:.0f} s.")
    except ToolError as e:
        return _Lectura(error=str(e))


def _rechazo(mcp: MCPServer, herramienta: str) -> str:
    """Why this tool is not run, or "" when it is."""
    # The SDK has no public accessor for a registered Tool (see helpers/routing.py).
    registradas = mcp._tool_manager.list_tools()
    tool = next((t for t in registradas if t.name == herramienta), None)
    if tool is None:
        parecidas = get_close_matches(herramienta, [t.name for t in registradas], n=1)
        return f"No existe la herramienta {herramienta!r}." + (
            f" ¿Quisiste decir {parecidas[0]}?" if parecidas else ""
        )
    if herramienta == _NOMBRE or not (tool.annotations and tool.annotations.read_only_hint):
        return f"{herramienta} no da cifras que se puedan releer."
    return ""


def _clave(cifra: CifraCitada) -> str:
    argumentos = {k: v for k, v in cifra.argumentos.items() if k != "format"}
    return repr((cifra.herramienta, sorted(argumentos.items(), key=lambda par: par[0])))


async def _releer_todas(mcp: MCPServer, cifras: list[CifraCitada]) -> dict[str, _Lectura]:
    pendientes: dict[str, tuple[str, dict[str, Any]]] = {}
    lecturas: dict[str, _Lectura] = {}
    for cifra in cifras:
        clave = _clave(cifra)
        if clave in pendientes or clave in lecturas:
            continue
        if motivo := _rechazo(mcp, cifra.herramienta):
            lecturas[clave] = _Lectura(error=motivo)
        elif len(pendientes) >= MAX_LLAMADAS:
            lecturas[clave] = _Lectura(
                error=f"Se releen {MAX_LLAMADAS} consultas por vez: verifica esta en otra llamada."
            )
        else:
            argumentos = {k: v for k, v in cifra.argumentos.items() if k != "format"}
            pendientes[clave] = (cifra.herramienta, argumentos)
    turno = asyncio.Semaphore(_SIMULTANEAS)

    async def una(herramienta: str, argumentos: dict[str, Any]) -> _Lectura:
        async with turno:
            return await _releer(mcp.call_tool, herramienta, argumentos)

    leidas = await asyncio.gather(*(una(*llamada) for llamada in pendientes.values()))
    return {**lecturas, **dict(zip(pendientes, leidas, strict=True))}


def _verificar(cifra: CifraCitada, lectura: _Lectura) -> Veredicto:
    if lectura.resultado is None:
        return Veredicto().no_verificada(lectura.error)
    try:
        cita = Cita.de(cifra.valor, cifra.unidad, cifra.periodo, cifra.serie, cifra.comparado_con)
    except ValueError as e:
        return Veredicto().no_verificada(str(e))
    veredicto = comparar(cita, lectura.resultado)
    if lectura.copia:
        veredicto.avisos.append(
            f"La fuente no respondió: se comparó con la copia guardada del {lectura.copia}."
        )
    return veredicto


def _a_texto(d: dict[str, Any]) -> str:
    con_problemas = len({p["cifra"] for p in d["problemas"]})
    resumen = f"{d['cifras']} cifra(s): {len(d['confirmadas'])} confirmada(s), "
    partes = [f"{resumen}{con_problemas} con problemas, {len(d['no_verificadas'])} sin verificar."]
    for titulo, clave in (
        ("Corregir", "problemas"),
        ("Sin verificar (no las des por confirmadas)", "no_verificadas"),
        ("Avisos", "avisos"),
        ("Confirmadas", "confirmadas"),
    ):
        if not d[clave]:
            continue
        partes += ["", f"{titulo}:"]
        for x in d[clave]:
            if clave == "problemas":
                texto = f"{x['problema']} {x['correccion']}"
            elif clave == "confirmadas":
                texto = x["coincide_con"]
            else:
                texto = x.get("motivo") or x.get("aviso")
            partes.append(f"- [{x['cifra']}] {x['valor']}: {texto}")
    return "\n".join(partes)


def register_check_answer_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Verificar las cifras de una respuesta",
        description=(
            "Check a draft answer's figures against the source before replying: call it once with "
            "every figure and the tool call that gave it. It runs those calls again and reports "
            "wrong values, periods, series, scales and units, each with a fix, and what it could "
            "not check."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def check_answer(
        cifras: list[CifraCitada],
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Check the figures of a draft answer against the source before replying.

        Each figure names the call that gave it (`herramienta` and `argumentos`).
        The call runs again and the figure is looked up by `periodo` and `serie`:

        - problemas: the published value differs, belongs to another period or
          series, misses a scale (miles, millones) or has the wrong unit. Correct
          the answer with `correccion`.
        - no_verificadas: the figure could not be tied to one published number.
          They are not confirmed; most only need a more precise `serie`.
        - avisos: newer data, projections, a yearly figure computed from months.
        - confirmadas: `coincide_con` is the published figure. Check that it is
          the one the question asks about.

        The number is compared at the precision written: 41,3 means 41,25 to
        41,35. `comparado_con` recomputes a change: valor "7,9", unidad "%",
        periodo 2025 and comparado_con 2024 is the growth between those years.

        Limits. It compares with what the source publishes now, through the same
        cache as the other tools. It does not judge whether the series is the
        right one for the question, causes, or text without figures. In a PDF it
        only matches the figure with the words next to it, and does not read
        charts or scans. At most 20 figures and 10 different calls each time.

        Args:
            cifras: Every figure the answer reports, up to 20.
            format: text | json
        """
        if not 1 <= len(cifras) <= MAX_CIFRAS:
            raise ToolError(f"Pasa de 1 a {MAX_CIFRAS} cifras por llamada.")
        lecturas = await _releer_todas(mcp, cifras)
        salida: dict[str, Any] = {
            "cifras": len(cifras),
            "problemas": [],
            "no_verificadas": [],
            "avisos": [],
            "confirmadas": [],
        }
        for i, cifra in enumerate(cifras):
            lectura = lecturas[_clave(cifra)]
            veredicto = _verificar(cifra, lectura)
            quien = {"cifra": i, "valor": cifra.valor}
            salida["problemas"] += [{**quien, **p} for p in veredicto.problemas]
            salida["avisos"] += [{**quien, "aviso": a} for a in veredicto.avisos]
            if veredicto.motivo:
                salida["no_verificadas"].append({**quien, "motivo": veredicto.motivo})
            elif not veredicto.problemas:
                salida["confirmadas"].append(
                    {**quien, "coincide_con": veredicto.coincide_con, **lectura.fuente}
                )
        return render_structured(salida, format, text_builder=_a_texto)
