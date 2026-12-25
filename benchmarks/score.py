"""Resume el benchmark: lee questions.json, los resultados y grades.json y escribe summary.json y summary.md.

Uso:
  python benchmarks/score.py                    # corrida publicada (results/A_*.json, B_*.json...)
  python benchmarks/score.py --prefijo api_     # results/api_A.json..., de run_benchmark.py
  python benchmarks/score.py --resultados DIR --calificaciones DIR/grades.json --salida DIR

Las calificaciones tienen que ser las de esa misma corrida: este script no compara
respuestas, solo suma. Una corrida que no es la publicada escribe <prefijo>summary.*
o va a --salida, para no pisar el resumen publicado.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
CONDICIONES = {
    "A": "Modelo sin herramientas",
    "B": "Agente con búsqueda web",
    "C": "Agente con EcuDataMCP alojado (Bogotá)",
    "D": "Agente con EcuDataMCP local",
}
PUNTOS = {"correcta": 2, "parcial": 1, "sin_dato": 0, "incorrecta": 0}


def leer(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cargar_resultados(carpeta, prefijo):
    """{(condición, pregunta): fila} de los <prefijo><condición>[_...].json de una carpeta."""
    results = {}
    for path in sorted(carpeta.glob(f"{prefijo}[ABCD]*.json")):
        cond, _, _ = path.stem.removeprefix(prefijo).partition("_")
        if cond not in CONDICIONES:
            continue
        for row in leer(path):
            results[(cond, row["id"])] = row
    return results


def resumen(cond, ids, grades, results):
    filas = [grades[q]["calificacion"][cond] for q in ids]
    n = len(filas)
    cuenta = {k: sum(f["exactitud"] == k for f in filas) for k in PUNTOS}
    llamadas = [results[(cond, q)]["n_llamadas"] for q in ids]
    return {
        "preguntas": n,
        **cuenta,
        "puntaje_pct": round(100 * sum(PUNTOS[f["exactitud"]] for f in filas) / (2 * n), 1),
        "fuente_oficial": sum(f["fuente_oficial"] for f in filas),
        "datos_concretos": sum(f["datos_concretos"] for f in filas),
        "geobloqueo_reportado": sum(results[(cond, q)]["geobloqueo"] for q in ids),
        "llamadas_promedio": round(sum(llamadas) / n, 1),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--resultados", type=Path, default=HERE / "results")
    parser.add_argument("--prefijo", default="", help='"api_" para run_benchmark.py')
    parser.add_argument("--calificaciones", type=Path, default=HERE / "grades.json")
    parser.add_argument("--salida", type=Path, default=HERE, help="Carpeta de summary.*")
    args = parser.parse_args(argv)

    questions = {q["id"]: q for q in leer(HERE / "questions.json")}
    grades = {g["id"]: g for g in leer(args.calificaciones)}
    results = cargar_resultados(args.resultados, args.prefijo)
    condiciones = {c: n for c, n in CONDICIONES.items() if any(k[0] == c for k in results)}
    if not condiciones:
        sys.exit(f"No hay resultados {args.prefijo}[ABCD]*.json en {args.resultados}")

    todas = sorted(questions)
    for c in condiciones:
        faltan = [q for q in todas if (c, q) not in results]
        if faltan:
            sys.exit(f"A la condición {c} le faltan resultados: {', '.join(faltan)}")
    otra_carpeta = args.resultados.resolve() != (HERE / "results").resolve()
    if otra_carpeta and not args.prefijo and args.salida.resolve() == HERE.resolve():
        sys.exit("Con --resultados indica también --salida, para no pisar el resumen publicado.")
    verificadas = [q for q in todas if grades[q]["referencia_verificada"]]
    categorias = sorted({q["categoria"] for q in questions.values()})

    summary = {
        "todas": {c: resumen(c, todas, grades, results) for c in condiciones},
        "con_referencia_verificada": {
            c: resumen(c, verificadas, grades, results) for c in condiciones
        },
        "por_categoria": {
            cat: {
                c: resumen(
                    c, [q for q in todas if questions[q]["categoria"] == cat], grades, results
                )
                for c in condiciones
            }
            for cat in categorias
        },
    }
    (args.salida / f"{args.prefijo}summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    lineas = ["# Resumen del benchmark", ""]
    for titulo, clave in [
        (f"Las {len(todas)} preguntas", "todas"),
        (
            f"Las {len(verificadas)} preguntas con referencia verificada",
            "con_referencia_verificada",
        ),
    ]:
        lineas += [
            f"## {titulo}",
            "",
            "| Condición | Correctas | Parciales | Sin dato | Incorrectas | Puntaje | Cita fuente oficial | Datos concretos | Llamadas promedio |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for c, nombre in condiciones.items():
            s = summary[clave][c]
            lineas.append(
                f"| {c}. {nombre} | {s['correcta']} | {s['parcial']} | {s['sin_dato']} | {s['incorrecta']} | {s['puntaje_pct']}% | {s['fuente_oficial']}/{s['preguntas']} | {s['datos_concretos']}/{s['preguntas']} | {s['llamadas_promedio']} |"
            )
        lineas.append("")
    lineas += [
        "## Puntaje por categoría",
        "",
        "| Categoría | " + " | ".join(condiciones) + " |",
        "|---|" + "---|" * len(condiciones),
    ]
    for cat in categorias:
        fila = summary["por_categoria"][cat]
        n = next(iter(fila.values()))["preguntas"]
        lineas.append(
            f"| {cat} ({n}) | "
            + " | ".join(f"{fila[c]['puntaje_pct']}%" for c in condiciones)
            + " |"
        )
    lineas += [
        "",
        "Puntaje: correcta = 2, parcial = 1, sin dato o incorrecta = 0, sobre el máximo posible.",
        "",
    ]
    (args.salida / f"{args.prefijo}summary.md").write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas))


if __name__ == "__main__":
    main()
