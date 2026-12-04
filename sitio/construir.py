"""Arma el sitio público de Inteligencia MX a partir de datos_abiertos/.

Uso:
    python sitio/construir.py            # escribe _site/index.html
    python sitio/construir.py --out DIR  # en otra carpeta

No toca la base: lee datos_abiertos/*.csv y catalogo.json (que el CI ya comprueba
que estén al día con base/) y, para el texto de los artículos, fuentes/leyes/. Cada
ley sale en _site/leyes/<CLAVE>.json y la página la carga solo cuando se abre.
El workflow pages.yml lo corre en cada push a main y publica el resultado en GitHub Pages.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos_abiertos"
PLANTILLA = Path(__file__).resolve().parent / "plantilla.html"
LEYES = RAIZ / "fuentes" / "leyes"


def articulos(clave: str) -> list[dict]:
    """Texto de cada artículo sin la cabecera (ley, ubicación, fuente, cotejo): [{a: id, u: ubicación, x: texto, d: derogado}]."""
    idx = json.loads((LEYES / clave / "indice.json").read_text(encoding="utf-8"))
    salida = []
    for aid, v in idx.items():
        md = (LEYES / clave / v["archivo"]).read_text(encoding="utf-8")
        cuerpo = md.split("\nCotejado con el DOF:", 1)[-1].split("\n", 1)[-1].strip()
        salida.append({"a": aid, "u": v.get("ubicacion", ""), "x": cuerpo, "d": 1 if v.get("derogado") else 0})
    return salida


def leer(nombre: str) -> list[dict[str, str]]:
    with open(DATOS / nombre, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def armar() -> tuple[dict, str]:
    leyes = [
        {
            "c": r["clave"], "n": r["nombre"], "a": r["ambito"], "e": r["entidad"],
            "m": r["materia"], "u": r["url"], "r": r["ultima_reforma"],
            "t": r["articulos"], "h": r["cotejo_humano"], "g": r["derogados"],
        }
        for r in leer("leyes.csv")
    ]
    par = [
        {
            "i": r["id"], "n": r["nombre"],
            "v": r["valor_ultimo"] or r["formula"],
            "u": "%" if r["tipo"] == "porcentaje" and r["valor_ultimo"] else "",
            "s": r["estado_ultimo"], "d": r["desde_ultimo"], "f": r["fuente_ultimo"],
        }
        for r in leer("parametros.csv")
    ]
    reglas_csv = leer("reglas.csv")
    reg = [
        {"i": r["id"], "n": r["nombre"], "s": r["estado"], "c": r["calculadora"], "k": r["casos"] or "0"}
        for r in reglas_csv
    ]
    casos = sum(int(r["casos"] or 0) for r in reglas_csv)
    version = json.loads((DATOS / "catalogo.json").read_text(encoding="utf-8"))["version_base"]
    return {"leyes": leyes, "par": par, "reg": reg, "casos": casos}, version


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(RAIZ / "_site"))
    args = ap.parse_args()

    datos, version = armar()
    # </ dentro de un <script> cerraría la etiqueta: se escapa
    js = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (
        PLANTILLA.read_text(encoding="utf-8")
        .replace("__DATOS__", js)
        .replace("__VERSION__", version)
        .replace("__FECHA__", dt.date.today().isoformat())
        .replace("__NLEYES__", str(len(datos["leyes"])))
        .replace("__NART__", f'{sum(int(l["t"]) for l in datos["leyes"]):,}')
        .replace("__NPAR__", str(len(datos["par"])))
        .replace("__NREG__", str(len(datos["reg"])))
    )
    salida = Path(args.out)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "index.html").write_text(html, encoding="utf-8")
    (salida / ".nojekyll").write_text("", encoding="utf-8")
    (salida / "leyes").mkdir(exist_ok=True)
    n_art = 0
    for ley in datos["leyes"]:
        arts = articulos(ley["c"])
        n_art += len(arts)
        (salida / "leyes" / f"{ley['c']}.json").write_text(
            json.dumps(arts, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    cname = Path(__file__).resolve().parent / "CNAME"
    if cname.exists():
        (salida / "CNAME").write_text(cname.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Sitio armado en {salida}: {len(datos['leyes'])} leyes ({n_art} artículos), {len(datos['par'])} cifras, "
          f"{len(datos['reg'])} reglas, {datos['casos']} casos, base v{version}")


if __name__ == "__main__":
    main()
