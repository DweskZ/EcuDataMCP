"""Says whether a cited figure is the one the source publishes."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Any

from helpers.verificacion.cifras import (
    Numero,
    es_nivel,
    es_porcentaje,
    escala,
    escribir,
    igual,
    leer_cita,
)
from helpers.verificacion.observaciones import Mencion, Observacion, Resultado, normalizar
from helpers.verificacion.periodos import Periodo, anio_completo, leer

_FACTORES = (1e3, 1e6, 1e9, 1e-3, 1e-6, 1e-9, 100.0, 0.01)
# Two readings of one figure differ at most this much; 2 % and an index of 102 do not.
_MISMO_TAMANO = 3
_MAX_EJEMPLOS = 6
_COINCIDENCIAS = ("igual", "fraccion", "sin_escala")


@dataclass
class Veredicto:
    """One of `coincide_con`, `problemas` or `motivo` (not checked) is set."""

    coincide_con: str = ""
    problemas: list[dict[str, str]] = field(default_factory=list)
    motivo: str = ""
    avisos: list[str] = field(default_factory=list)

    def problema(self, tipo: str, problema: str, correccion: str) -> Veredicto:
        self.problemas.append({"tipo": tipo, "problema": problema, "correccion": correccion})
        return self

    def no_verificada(self, motivo: str) -> Veredicto:
        self.motivo = motivo
        return self


@dataclass
class Cita:
    """The part of a cited figure that is compared, already read."""

    escrito: str
    numeros: list[Numero]  # empty when the answer says the figure is not published
    unidad: str
    periodo: Periodo | None
    serie: str
    base: Periodo | None  # the figure is the change since this period

    @classmethod
    def de(
        cls, valor: Any, unidad: str = "", periodo: str = "", serie: str = "", base: str = ""
    ) -> Cita:
        """Raises ValueError, in words for the agent, when a part cannot be read."""
        numeros: list[Numero] = []
        if valor is not None:
            numeros, unidad = leer_cita(valor, unidad)
            if not numeros:
                raise ValueError(f"No se lee un número en valor={valor!r}. Pásalo como '41,3'.")
        leidos = []
        for nombre, texto in (("periodo", periodo), ("comparado_con", base)):
            leido = leer(texto, compacto=True) if texto.strip() else None
            if texto.strip() and leido is None:
                raise ValueError(
                    f"No se entiende {nombre}={texto!r}. Usa 2025, 2026-11, 2026-T3 o 2026-11-30."
                )
            leidos.append(leido)
        if leidos[1] and not leidos[0]:
            raise ValueError("comparado_con necesita también `periodo`.")
        return cls(str(valor), numeros, unidad, leidos[0], serie.strip(), leidos[1])

    def con(self, numero: Numero) -> Cita:
        return replace(self, numeros=[numero])


def comparar(cita: Cita, resultado: Resultado) -> Veredicto:
    if resultado.menciones:
        return _en_texto(cita, resultado)
    if not resultado.observaciones:
        return Veredicto().no_verificada(
            "La herramienta no devolvió cifras (¿lista enlaces o archivos?). Cita la llamada que "
            "leyó el número: read_pdf, read_zip_member, aggregate_csv o la de la serie."
        )
    return _en_series(cita, resultado)


# -- Series and tables ---------------------------------------------------------


def _filtrar(observaciones: list[Observacion], serie: str, comunes: set[str]) -> list[Observacion]:
    """The observations `serie` names; its parts are separated by "|".

    A label that is the text itself wins over one that only contains its words:
    "Empleo" is not "Empleo adecuado" when the table has both. Words found only in
    `comunes`, the labels every figure shares, do not tell one from another, so the
    figures with most of the words in labels of their own win.
    """
    for parte in serie.split("|"):
        buscado = normalizar(parte)
        if not buscado:
            continue
        exactas, palabras = [], set(buscado.split())
        con_palabras: dict[int, list[Observacion]] = {}
        for o in observaciones:
            partes = [normalizar(p) for e in o.etiquetas for p in (e, *e.split(" | "))]
            if buscado in partes:
                exactas.append(o)
            elif palabras <= set(" ".join(partes).split()):
                propias = normalizar(" ".join(e for e in o.etiquetas if e not in comunes))
                con_palabras.setdefault(len(palabras & set(propias.split())), []).append(o)
        observaciones = exactas or (con_palabras[max(con_palabras)] if con_palabras else [])
    return observaciones


def _por_serie(observaciones: Iterable[Observacion]) -> dict[tuple[str, ...], list[Observacion]]:
    grupos: dict[tuple[str, ...], list[Observacion]] = {}
    for o in observaciones:
        grupos.setdefault(o.etiquetas, []).append(o)
    if len(grupos) > 1:
        # "valor" next to "bajo" and "alto": the plain one is the figure.
        principal = min(grupos, key=len)
        if all(set(principal) < set(g) for g in grupos if g != principal):
            return {principal: grupos[principal]}
    return grupos


def _nombre(etiquetas: tuple[str, ...], comunes: set[str]) -> str:
    propias = [e for e in etiquetas if e not in comunes] or list(etiquetas[:4])
    return " | ".join(propias) or "la serie"


def _publicado(o: Observacion) -> str:
    return " ".join(x for x in (escribir(o.valor), o.unidad and f"({o.unidad})") if x)


def _lista(textos: Iterable[str]) -> str:
    unicos = list(dict.fromkeys(textos))
    mas = f" y {len(unicos) - _MAX_EJEMPLOS} más" if len(unicos) > _MAX_EJEMPLOS else ""
    return "; ".join(unicos[:_MAX_EJEMPLOS]) + mas


def _rango(periodos: Iterable[Periodo]) -> str:
    orden = sorted(set(periodos))
    return str(orden[0]) if len(orden) == 1 else f"{orden[0]} a {orden[-1]}"


def _en_series(cita: Cita, resultado: Resultado) -> Veredicto:
    v = Veredicto()
    todas = resultado.observaciones
    comunes = set.intersection(*(set(o.etiquetas) for o in todas))
    elegidas = _filtrar(todas, cita.serie, comunes)
    if not elegidas and resultado.recortado:
        return v.no_verificada(
            f"El resultado vino recortado y la parte leída no trae «{cita.serie}». Acota la "
            "llamada y repite."
        )
    if not elegidas:
        nombres = _lista(_nombre(o.etiquetas, comunes) for o in todas)
        return v.problema(
            "serie",
            f"El resultado no tiene la serie «{cita.serie}».",
            f"Usa una de las que trae: {nombres}.",
        )
    con_periodo = [o for o in elegidas if o.periodo is not None]
    if con_periodo:
        periodos = {o.periodo for o in con_periodo if o.periodo}
        if cita.periodo is None and len(periodos) > 1:
            return v.no_verificada(
                f"El resultado tiene varios períodos ({_rango(periodos)}): pasa `periodo`."
            )
        periodo = cita.periodo or next(iter(periodos))
        del_periodo = [o for o in con_periodo if o.periodo == periodo]
        if not cita.base and not _iguales(cita, del_periodo):
            sin_fecha = _iguales(cita, [o for o in elegidas if o.periodo is None])
            if sin_fecha:
                return v.no_verificada(
                    "El valor coincide con una cifra que el resultado da sin período: "
                    f"{_lista(_con_nombre(o, comunes) for o in sin_fecha)}. Si es la que cita la "
                    "respuesta, repite la verificación con `serie` igual a ese nombre."
                )
        if not del_periodo:
            return _sin_periodo(cita, periodo, con_periodo, resultado, comunes, v)
    else:
        del_periodo = elegidas
        if cita.periodo:
            v.avisos.append(
                f"La fuente no dice a qué período corresponde el dato: comprueba que sea "
                f"{cita.periodo}."
            )
    if not cita.numeros:
        return v.problema(
            "si_publicada",
            f"La respuesta dice que no está publicada, pero la fuente la tiene: "
            f"{_lista(_con_nombre(o, comunes) for o in del_periodo)}.",
            "Da la cifra publicada.",
        )
    if cita.base:
        return _cambio(cita, con_periodo, del_periodo, comunes, v)
    return _nivel(cita, del_periodo, elegidas, resultado, comunes, v)


def _con_nombre(o: Observacion, comunes: set[str]) -> str:
    return f"{_nombre(o.etiquetas, comunes)} = {_publicado(o)}"


def _coincide(cita: Cita, valor: float, unidad: str) -> str:
    """How the citation agrees with a published value, "" when it does not.

    "igual"; "sin_escala", the source's number without its "miles de"; "fraccion",
    3,42 % for 0,0342; or "escala", the same digits a thousand times off.
    """
    citada, fuente = escala(cita.unidad), escala(unidad)
    if any(igual(n, valor * fuente, citada) for n in cita.numeros):
        return "igual"
    # The scale is in the source's unit and the answer does not repeat it.
    if citada == 1.0 != fuente and any(igual(n, valor) for n in cita.numeros):
        return "sin_escala"
    en_fraccion = es_porcentaje(cita.unidad) and not es_porcentaje(unidad) and abs(valor) <= 1
    if en_fraccion and any(igual(n, valor * 100) for n in cita.numeros):
        return "fraccion"
    for numero in cita.numeros:
        if numero.valor and any(igual(numero, valor * f) for f in _FACTORES):
            return "escala"
    return ""


def _es_tasa(o: Observacion) -> bool:
    return es_porcentaje(o.unidad) or any(map(es_porcentaje, o.etiquetas))


def _otra_clase(cita: Cita, o: Observacion, declara: bool) -> bool:
    """Whether the answer cites a rate and the source gives an amount, or the reverse.

    The published figure is then another figure, not the right value of the one cited.
    ``declara``: the result names some of its figures as percentages, so the ones it
    does not name are something else. Where it names none, only a number of the same
    size can be the same figure misread: 2 % is not an index of 102.
    """
    if _es_tasa(o):
        return es_nivel(cita.unidad)
    if not es_porcentaje(cita.unidad):
        return False
    if o.unidad or declara:
        return True
    valor = abs(o.valor)
    return not any(
        max(abs(n.valor), v) <= _MISMO_TAMANO * min(abs(n.valor), v) + 1
        for n in cita.numeros
        for v in ((valor, valor * 100) if valor <= 1 else (valor,))
    )


def _iguales(cita: Cita, observaciones: list[Observacion]) -> list[Observacion]:
    return [o for o in observaciones if _coincide(cita, o.valor, o.unidad) in _COINCIDENCIAS]


def _nivel(
    cita: Cita,
    del_periodo: list[Observacion],
    elegidas: list[Observacion],
    resultado: Resultado,
    comunes: set[str],
    v: Veredicto,
) -> Veredicto:
    series = _por_serie(del_periodo)
    formas = {}
    for etiquetas, grupo in series.items():
        vistas = [_coincide(cita, o.valor, o.unidad) for o in grupo]
        # A row that agrees wins over one that is a thousand times off.
        formas[etiquetas] = next(
            (f for f in vistas if f in _COINCIDENCIAS), next((f for f in vistas if f), "")
        )
    buenas = [e for e, f in formas.items() if f in _COINCIDENCIAS]
    if buenas and len(buenas) < len(series):
        nombres = _lista(_nombre(e, comunes) for e in buenas)
        donde = f"«{cita.serie}» nombra" if cita.serie else "Ese período tiene"
        return v.no_verificada(
            f"{donde} {len(series)} cifras y el valor coincide con: {nombres}. "
            "Repite la verificación con `serie` igual a la que cita la respuesta."
        )
    if buenas and len({o.valor for o in series[buenas[0]]}) > 1:
        return v.no_verificada(
            "El valor coincide, pero el resultado trae varias cifras con el mismo nombre y período: "
            f"{_lista(_publicado(o) for o in series[buenas[0]])}. Filtra la llamada."
        )
    if buenas:
        o = series[buenas[0]][0]
        v.coincide_con = _con_nombre(o, comunes) + (f", {o.periodo}" if o.periodo else "")
        _revisar_unidad(cita, o, formas[buenas[0]], v)
        if not v.problemas:
            usual = _coincide(cita.con(cita.numeros[0]), o.valor, o.unidad)
            if len(cita.numeros) > 1 and usual not in _COINCIDENCIAS:
                leido = escribir(cita.numeros[1].valor)
                v.avisos.append(f"Se leyó {cita.escrito} como {leido}: escríbelo sin ambigüedad.")
            if formas[buenas[0]] == "igual" and _porcentaje_sin_declarar(cita, o):
                v.avisos.append("La fuente no declara la unidad: comprueba que sea un porcentaje.")
            _avisar(o, elegidas, v)
        return v
    if resultado.recortado and len(series) > 1:
        return v.no_verificada(
            "El valor no está en la parte leída, pero el resultado vino recortado. Acota la "
            "llamada (periodos, filtros o filas) y repite."
        )
    declara = any(map(_es_tasa, resultado.observaciones))
    comparables = {e: g for e, g in series.items() if not _otra_clase(cita, g[0], declara)}
    if not comparables:
        que = "un porcentaje" if es_porcentaje(cita.unidad) else f"«{cita.unidad}»"
        return v.no_verificada(
            f"La respuesta cita {que} y lo encontrado es otra clase de cifra: "
            f"{_lista(_con_nombre(g[0], comunes) for g in series.values())}. Cita en `serie` el "
            "nombre exacto de la cifra o, si es un cambio, usa `comparado_con`."
        )
    if len(series) == 1 and len({o.valor for o in next(iter(series.values()))}) > 1:
        return v.no_verificada(
            f"{cita.escrito} no es ninguna de las cifras que el resultado trae con el mismo nombre "
            f"y período: {_lista(_publicado(o) for o in next(iter(series.values())))}. Filtra la "
            "llamada."
        )
    if len(series) == 1:
        (etiquetas, grupo) = next(iter(series.items()))
        publicado = _con_nombre(grupo[0], comunes)
        if formas[etiquetas] == "escala":
            return v.problema(
                "escala",
                f"{cita.escrito} {cita.unidad}".strip()
                + f" difiere en un factor de escala de lo publicado: {publicado}.",
                "Corrige la unidad (miles, millones, fracción o porcentaje).",
            )
        return v.problema(
            "valor",
            f"La respuesta dice {cita.escrito}; la fuente publica {publicado}"
            + (f" en {grupo[0].periodo}." if grupo[0].periodo else "."),
            _de_donde(cita, resultado.observaciones, series, comunes)
            or f"Usa {_como_citar(cita, grupo[0])}.",
        )
    return v.problema(
        "valor",
        f"{cita.escrito} no es ninguna de las {len(series)} cifras "
        + (f"de «{cita.serie}» " if cita.serie else "")
        + (f"en {del_periodo[0].periodo}." if del_periodo[0].periodo else "del resultado."),
        _de_donde(cita, resultado.observaciones, series, comunes)
        or f"La fuente trae: {_lista(_con_nombre(g[0], comunes) for g in comparables.values())}.",
    )


def _como_citar(cita: Cita, o: Observacion) -> str:
    if _porcentaje_sin_declarar(cita, o):
        # The source gives no unit, so the answer's "%" is the only word on it.
        if abs(o.valor) <= 1:
            return f"{escribir(o.valor)}, es decir, {escribir(o.valor * 100)} % si es una fracción"
        return f"{escribir(o.valor)}, si es un porcentaje: la fuente no declara la unidad"
    return _publicado(o)


def _de_donde(
    cita: Cita,
    observaciones: list[Observacion],
    series: Iterable[tuple[str, ...]],
    comunes: set[str],
) -> str:
    """Where the cited number does appear: another period or another series."""
    declara = any(map(_es_tasa, observaciones))
    iguales = [
        o
        for o in observaciones
        if _coincide(cita, o.valor, o.unidad) in ("igual", "fraccion")
        and not _otra_clase(cita, o, declara)
    ]
    propias = set(series)
    misma = [o for o in iguales if o.periodo and o.etiquetas in propias]
    if misma and (cita.serie or len(propias) == 1):
        return f"Ese valor es el de {_lista(str(o.periodo) for o in misma)}: corrige uno u otro."
    otra = [o for o in iguales if o.periodo == cita.periodo and o.periodo]
    if cita.serie and otra:
        return f"Ese valor es el de otra serie: {_lista(_con_nombre(o, comunes) for o in otra)}."
    return ""


def _revisar_unidad(cita: Cita, o: Observacion, forma: str, v: Veredicto) -> None:
    if forma == "fraccion":
        v.avisos.append(f"La fuente lo da como fracción ({escribir(o.valor)}).")
        return
    if forma == "sin_escala":
        if cita.unidad and o.unidad_propia:
            v.coincide_con = ""
            v.problema(
                "escala",
                f"La fuente lo publica en «{o.unidad}» y la respuesta dice «{cita.unidad}».",
                f"Escribe la unidad completa: {_publicado(o)}.",
            )
            return
        v.avisos.append(f"Di la unidad: la fuente lo publica en «{o.unidad}».")
        return
    distintas = (es_porcentaje(cita.unidad) and es_nivel(o.unidad)) or (
        es_nivel(cita.unidad) and es_porcentaje(o.unidad)
    )
    if distintas and o.unidad_propia:
        v.coincide_con = ""
        v.problema(
            "unidad",
            f"La fuente lo publica en «{o.unidad}» y la respuesta dice «{cita.unidad}».",
            f"Corrige la unidad: {_publicado(o)}.",
        )


def _porcentaje_sin_declarar(cita: Cita, o: Observacion) -> bool:
    return es_porcentaje(cita.unidad) and not o.unidad and not any(map(es_porcentaje, o.etiquetas))


def _avisar(o: Observacion, observaciones: list[Observacion], v: Veredicto) -> None:
    if o.proyeccion:
        v.avisos.append("La fuente lo marca como proyección, no como dato observado.")
    if o.periodo is None:
        return
    posteriores = [
        otra
        for otra in observaciones
        if otra.etiquetas == o.etiquetas
        and not otra.proyeccion
        and otra.periodo
        and otra.periodo.tipo == o.periodo.tipo
        and otra.periodo > o.periodo
    ]
    if posteriores:
        ultima = max(posteriores, key=lambda x: x.periodo or Periodo(0))
        v.avisos.append(
            f"Hay un dato más reciente: {_publicado(ultima)} en {ultima.periodo}. Úsalo si la "
            "pregunta pide el último."
        )


def _sin_periodo(
    cita: Cita,
    periodo: Periodo,
    con_periodo: list[Observacion],
    resultado: Resultado,
    comunes: set[str],
    v: Veredicto,
) -> Veredicto:
    partes = [o for o in con_periodo if o.periodo and o.periodo.anio == periodo.anio]
    series = _por_serie(partes)
    if cita.numeros and not cita.base and periodo.tipo == "A" and len(series) == 1:
        grupo = next(iter(series.values()))
        if forma := _del_anio(cita, grupo):
            v.coincide_con = f"{_nombre(grupo[0].etiquetas, comunes)}, {periodo}: {forma}"
            v.avisos.append(
                f"La fuente no publica el año {periodo} en esta serie; la cifra es {forma}. Dilo."
            )
            return v
    if resultado.recortado:
        return v.no_verificada(
            f"El resultado vino recortado y no incluye {periodo}. Acota la llamada a ese período."
        )
    rango = _rango(o.periodo for o in con_periodo if o.periodo)
    if not cita.numeros:
        v.coincide_con = f"El resultado no tiene {periodo}; tiene {rango}"
        return v
    return v.problema(
        "periodo",
        f"El resultado no tiene {periodo}; tiene {rango}.",
        _de_donde(cita, con_periodo, _por_serie(con_periodo), comunes)
        or "Corrige el período, o cita la llamada que sí lo trae.",
    )


def _del_anio(cita: Cita, grupo: list[Observacion]) -> str:
    """How a yearly figure comes from the months or quarters, if it does."""
    valores = {o.periodo: o.valor for o in grupo if o.periodo}
    if len(valores) != len(grupo) or not anio_completo(set(valores)):
        return ""
    unidad, ultimo = grupo[0].unidad, max(valores)
    formas = {
        f"la suma de los {len(valores)} períodos del año": sum(valores.values()),
        f"el promedio de los {len(valores)} períodos del año": sum(valores.values()) / len(valores),
        f"el valor de {ultimo}": valores[ultimo],
    }
    if _es_tasa(grupo[0]):
        del formas[next(iter(formas))]
    return next((f for f, valor in formas.items() if _coincide(cita, valor, unidad) == "igual"), "")


def _cambio(
    cita: Cita,
    con_periodo: list[Observacion],
    del_periodo: list[Observacion],
    comunes: set[str],
    v: Veredicto,
) -> Veredicto:
    """The figure is a change: runs the subtraction or the percent change again."""
    series = _por_serie(del_periodo)
    if len(series) != 1:
        return v.no_verificada(
            f"Hay {len(series)} series en {cita.periodo}: pasa `serie` para calcular el cambio. "
            f"Trae: {_lista(_nombre(e, comunes) for e in series)}."
        )
    etiquetas, grupo = next(iter(series.items()))
    actual = grupo[0]
    antes = [o for o in con_periodo if o.periodo == cita.base and o.etiquetas == etiquetas]
    if not antes:
        return v.no_verificada(
            f"El resultado no trae {cita.base} para la misma serie: amplía la llamada."
        )
    if len({o.valor for o in grupo}) > 1 or len({o.valor for o in antes}) > 1:
        return v.no_verificada(
            "El resultado trae varias cifras con el mismo nombre y período: filtra la llamada."
        )
    base = antes[0]
    en_puntos = _es_tasa(actual)
    palabras = normalizar(cita.unidad).split()
    pide_puntos = "pp" in palabras or (
        "punto" in normalizar(cita.unidad) and es_porcentaje(cita.unidad)
    )
    diferencia = actual.valor - base.valor
    if en_puntos and "basicos" in palabras:
        cambio, unidad = 100 * diferencia, "puntos básicos"
    elif es_porcentaje(cita.unidad) and not en_puntos and not pide_puntos:
        if base.valor == 0:
            return v.no_verificada(f"El valor de {cita.base} es 0: no hay variación porcentual.")
        cambio, unidad = 100 * diferencia / abs(base.valor), "%"
        # Without a unit the series may be a rate, and the citation its difference.
        if (
            not actual.unidad
            and not any(_coincide(cita, c, unidad) == "igual" for c in (cambio, -cambio))
            and any(_coincide(cita, c, "") == "igual" for c in (diferencia, -diferencia))
        ):
            return v.no_verificada(
                "La fuente no declara la unidad y el valor es la diferencia, no la variación "
                "porcentual. Si la serie es una tasa, di «puntos porcentuales»."
            )
    else:
        cambio, unidad = diferencia, actual.unidad
    # "Cayó 1,2 %" cites the size of a fall; the words around it carry the sign.
    # A minus sign on a rise is an error.
    sin_signo = cambio < 0 and _coincide(cita, -cambio, unidad) in ("igual", "sin_escala")
    if _coincide(cita, cambio, unidad) in ("igual", "sin_escala") or sin_signo:
        v.coincide_con = (
            f"{_nombre(etiquetas, comunes)}: de {_publicado(base)} en {base.periodo} a "
            f"{_publicado(actual)} en {actual.periodo}"
        )
        if sin_signo:
            v.avisos.append("El cambio es una caída: comprueba que la respuesta lo diga.")
        if en_puntos and "punto" not in normalizar(cita.unidad):
            v.avisos.append("Es una diferencia entre porcentajes: di «puntos porcentuales».")
        return v
    if (en_puntos or pide_puntos) and unidad != "puntos básicos":
        unidad = "puntos porcentuales"
    calculado = f"{escribir(cambio)} {unidad}".strip()
    return v.problema(
        "valor",
        f"La respuesta dice {cita.escrito}; el cambio de {cita.base} a {cita.periodo} es "
        f"{calculado} (de {_publicado(base)} a {_publicado(actual)}).",
        f"Usa {calculado}.",
    )


# -- Text of a PDF ---------------------------------------------------------------


def _cita_textual(m: Mencion) -> str:
    return f"«{m.frase}»" + (f" (p. {m.pagina})" if m.pagina else "")


def _choca(cita: Cita, m: Mencion) -> bool:
    """Whether the text states a unit the citation contradicts."""
    if not m.unidad or not cita.unidad:
        return False
    if es_porcentaje(m.unidad):
        return es_nivel(cita.unidad) or escala(cita.unidad) != 1.0
    # "41,3 millones" in the text is neither 41,3 % nor 41,3 USD.
    return es_porcentaje(cita.unidad) or escala(cita.unidad) != escala(m.unidad)


def _en_texto(cita: Cita, resultado: Resultado) -> Veredicto:
    v = Veredicto()
    if cita.base:
        return v.no_verificada("Un cambio no se puede recalcular desde el texto de un PDF.")
    palabras = set(normalizar(cita.serie).split())
    if not palabras:
        return v.no_verificada(
            "En un PDF hace falta `serie`: las palabras que acompañan a la cifra en el texto."
        )
    de_la_serie = sorted(
        (m for m in resultado.menciones if palabras <= set(normalizar(m.clausula).split())),
        key=lambda m: len(m.clausula),
    )
    if not cita.numeros:
        return v.no_verificada("Un texto no permite confirmar que una cifra no esté publicada.")
    mismas = [
        m
        for m in resultado.menciones
        if any(
            _coincide(cita, n.valor, m.unidad or cita.unidad) in ("igual", "sin_escala")
            for n in m.numeros
        )
    ]
    iguales = [m for m in mismas if not _choca(cita, m)]
    if mismas and not iguales:
        return v.no_verificada(
            f"{cita.escrito} aparece en el texto con otra unidad: "
            f"{_lista(_cita_textual(m) for m in mismas[:3])}. Revisa la unidad."
        )
    # "Cayó 1,2 %" writes a fall without its sign.
    if not iguales and any(
        n.valor < 0 and any(igual(n, -x.valor) for m in de_la_serie for x in m.numeros)
        for n in cita.numeros
    ):
        return v.no_verificada(
            f"El texto trae {cita.escrito} sin el signo: "
            f"{_lista(_cita_textual(m) for m in de_la_serie[:3])}. Comprueba si es una caída."
        )
    atadas = [m for m in iguales if m in de_la_serie]
    if atadas:
        v.coincide_con = _cita_textual(atadas[0])
        periodo = f" y que sea de {cita.periodo}" if cita.periodo else ""
        v.avisos.append(f"Es texto de un PDF: comprueba que la frase hable de lo mismo{periodo}.")
        return v
    if iguales:
        return v.no_verificada(
            f"{cita.escrito} aparece en el texto, pero no junto a «{cita.serie}»: "
            f"{_lista(_cita_textual(m) for m in iguales[:3])}. Lee el pasaje antes de citarlo."
        )
    if de_la_serie and not resultado.recortado:
        return v.problema(
            "valor",
            f"{cita.escrito} no aparece en las páginas leídas.",
            f"Sobre «{cita.serie}» dicen: {_lista(_cita_textual(m) for m in de_la_serie[:3])}.",
        )
    return v.no_verificada(
        f"Ni {cita.escrito} ni «{cita.serie}» aparecen en las páginas leídas; puede estar en otra "
        "página o en un gráfico, que no se lee."
    )
