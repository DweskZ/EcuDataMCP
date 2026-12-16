"""Resume el benchmark: lee questions.json, results/*.json y grades.json y escribe summary.json y summary.md.

Uso: python benchmarks/score.py
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
CONDICIONES = {
    "A": "Modelo sin herramientas",
    "B": "Agente con búsqueda web",
    "C": "Agente con EcuDataMCP alojado (Bogotá)",
    "D": "Agente con EcuDataMCP local",
}
PUNTOS = {"correcta": 2, "parcial": 1, "sin_dato": 0, "incorrecta": 0}

questions = {q["id"]: q for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8"))}
grades = {g["id"]: g for g in json.loads((HERE / "grades.json").read_text(encoding="utf-8"))}

results = {}
for path in sorted((HERE / "results").glob("[ABCD]_*.json")):
    cond = path.name.split("_")[0]
    for row in json.loads(path.read_text(encoding="utf-8")):
        results[(cond, row["id"])] = row


def resumen(cond, ids):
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


todas = sorted(questions)
verificadas = [q for q in todas if grades[q]["referencia_verificada"]]
categorias = sorted({q["categoria"] for q in questions.values()})

summary = {
    "todas": {c: resumen(c, todas) for c in CONDICIONES},
    "con_referencia_verificada": {c: resumen(c, verificadas) for c in CONDICIONES},
    "por_categoria": {
        cat: {
            c: resumen(c, [q for q in todas if questions[q]["categoria"] == cat])
            for c in CONDICIONES
        }
        for cat in categorias
    },
}
(HERE / "summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
)

lineas = ["# Resumen del benchmark", ""]
for titulo, clave in [
    ("Las 25 preguntas", "todas"),
    (f"Las {len(verificadas)} preguntas con referencia verificada", "con_referencia_verificada"),
]:
    lineas += [
        f"## {titulo}",
        "",
        "| Condición | Correctas | Parciales | Sin dato | Incorrectas | Puntaje | Cita fuente oficial | Datos concretos | Llamadas promedio |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for c, nombre in CONDICIONES.items():
        s = summary[clave][c]
        lineas.append(
            f"| {c}. {nombre} | {s['correcta']} | {s['parcial']} | {s['sin_dato']} | {s['incorrecta']} | {s['puntaje_pct']}% | {s['fuente_oficial']}/{s['preguntas']} | {s['datos_concretos']}/{s['preguntas']} | {s['llamadas_promedio']} |"
        )
    lineas.append("")
lineas += [
    "## Puntaje por categoría",
    "",
    "| Categoría | " + " | ".join(CONDICIONES) + " |",
    "|---|" + "---|" * len(CONDICIONES),
]
for cat in categorias:
    fila = summary["por_categoria"][cat]
    n = fila["A"]["preguntas"]
    lineas.append(
        f"| {cat} ({n}) | " + " | ".join(f"{fila[c]['puntaje_pct']}%" for c in CONDICIONES) + " |"
    )
lineas += [
    "",
    "Puntaje: correcta = 2, parcial = 1, sin dato o incorrecta = 0, sobre el máximo posible.",
    "",
]
(HERE / "summary.md").write_text("\n".join(lineas), encoding="utf-8")
print("\n".join(lineas))
