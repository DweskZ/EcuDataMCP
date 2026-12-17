# /// script
# requires-python = ">=3.10"
# dependencies = ["anthropic"]
# ///
"""Corre las preguntas del benchmark contra la API de Claude en tres condiciones.

  A  modelo sin herramientas
  B  modelo con búsqueda web (herramienta de servidor web_search)
  C  modelo con un servidor EcuDataMCP remoto (conector MCP de la API)

Uso:
  ant auth login            # o exporta ANTHROPIC_API_KEY
  export ECUDATAMCP_URL=https://<tu-servidor>/mcp   # solo para la condición C
  uv run benchmarks/run_benchmark.py --condiciones A B C [--ids Q01 Q05]

Escribe benchmarks/results/api_<condición>.json con el mismo formato que los
resultados de la corrida de referencia, listos para calificar en grades.json.
El geobloqueo depende de dónde corre el servidor EcuDataMCP: un servidor fuera de
Ecuador falla en las fuentes geobloqueadas aunque el modelo sea el mismo.
"""

import argparse
import json
import os
import time
from pathlib import Path

import anthropic

HERE = Path(__file__).parent
MODEL = "claude-opus-5-5"
SYSTEM = (
    "Responde en español, en máximo 150 palabras, la pregunta sobre datos públicos de Ecuador. "
    "Da cifras, fechas y la fuente oficial que citas. Si no puedes obtener el dato, dilo; "
    "no inventes. Si das un dato de memoria o estimado, dilo. Hoy es {hoy}."
)


def request_args(condicion: str) -> dict:
    args = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    if condicion == "B":
        args["tools"] = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 8}]
    elif condicion == "C":
        url = os.environ["ECUDATAMCP_URL"]
        args["betas"].append("mcp-client-2025-11-20")
        args["mcp_servers"] = [{"type": "url", "url": url, "name": "ecudatamcp"}]
        args["tools"] = [{"type": "mcp_toolset", "mcp_server_name": "ecudatamcp"}]
    return args


def ask(client: anthropic.Anthropic, condicion: str, pregunta: str, hoy: str) -> dict:
    messages = [{"role": "user", "content": pregunta}]
    herramientas, errores = [], []
    inicio = time.monotonic()
    while True:
        with client.beta.messages.stream(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM.format(hoy=hoy),
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            messages=messages,
            **request_args(condicion),
        ) as stream:
            response = stream.get_final_message()
        for block in response.content:
            if block.type in ("server_tool_use", "mcp_tool_use"):
                herramientas.append(getattr(block, "name", block.type))
            if block.type in ("web_search_tool_result", "mcp_tool_result"):
                contenido = getattr(block, "content", None)
                if (
                    getattr(block, "is_error", False)
                    or isinstance(contenido, dict)
                    or hasattr(contenido, "error_code")
                ):
                    errores.append(str(contenido)[:300])
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})
    texto = "".join(b.text for b in response.content if b.type == "text").strip()
    fuentes = sorted(
        {
            c.url
            for b in response.content
            if b.type == "text"
            for c in (b.citations or [])
            if getattr(c, "url", None)
        }
    )
    if response.stop_reason == "refusal":
        texto = texto or "(rechazado por el modelo)"
    geobloqueo = any(
        s in e.lower() for e in errores for s in ("403", "latinoam", "timeout", "connect")
    )
    return {
        "respuesta": texto,
        "fuentes": fuentes,
        "herramientas": herramientas,
        "n_llamadas": len(herramientas),
        "errores": errores,
        "geobloqueo": geobloqueo,
        "segundos": round(time.monotonic() - inicio, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--condiciones", nargs="+", default=["A", "B", "C"], choices=["A", "B", "C"]
    )
    parser.add_argument("--ids", nargs="*", help="Solo estas preguntas (por defecto, todas)")
    parser.add_argument(
        "--hoy", default=time.strftime("%Y-%m-%d"), help="Fecha que se le da al modelo"
    )
    args = parser.parse_args()

    preguntas = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    if args.ids:
        preguntas = [q for q in preguntas if q["id"] in args.ids]
    client = anthropic.Anthropic()

    for condicion in args.condiciones:
        filas = []
        for q in preguntas:
            print(f"[{condicion}] {q['id']}", flush=True)
            filas.append({"id": q["id"], **ask(client, condicion, q["pregunta"], args.hoy)})
        salida = HERE / "results" / f"api_{condicion}.json"
        salida.write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Escrito {salida}")


if __name__ == "__main__":
    main()
