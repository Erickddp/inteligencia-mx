#!/usr/bin/env python3
"""LIGIE: la Ley de los Impuestos Generales de Importación y de Exportación es casi toda TARIFA, no artículos.

  python scripts/extraer_ligie.py                  # baja de diputados.gob.mx
  python scripts/extraer_ligie.py --pdf ruta.pdf   # usa un PDF ya bajado

`extraer_ley.py` no sirve: la ley tiene 2 artículos y 890 páginas de tarifa. Este script la guarda así, en fuentes/leyes/LIGIE/:

  articulos/art-0001.md      el art. 1 sin la tarifa (la tarifa va aparte)
  articulos/art-0002.md      las Reglas Generales y Complementarias
  tarifa/capitulo-NN.md      la tarifa de cada capítulo, con el MISMO acomodo de columnas del PDF (bloque de texto)
  tarifa.csv                 fracción, unidad, impuesto de importación y de exportación de cada fila que se leyó SIN duda
  tarifa_revisar.csv         las filas cuya lectura automática es dudosa (notas de decretos encima de la fila,
                             celdas vacías): se consultan en tarifa/capitulo-NN.md, nunca se adivinan
  indice.json, manifiesto.json, transitorios.md   como las demás leyes

La lectura de la tarifa es AUTOMÁTICA y sin cotejar con el DOF: orientación para clasificar, no para pagar.
Los aranceles de la LIGIE los modifican decretos frecuentes (el PDF lo dice en su encabezado); el manifiesto guarda
esa línea en `tarifa_modificada_por`.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import extraer_ley as el  # noqa: E402

URL = "https://www.diputados.gob.mx/LeyesBiblio/pdf/LIGIE_2022.pdf"
NOMBRE = "Ley de los Impuestos Generales de Importación y de Exportación"
UNIDADES = {"Kg", "Pza", "M²", "M2", "L", "M³", "Cbza", "Par", "G", "CARAT", "Mll", "M", "Barr", "KWH", "Jgo"}
TASA = re.compile(r"^(Ex\.|Prohibida|\d+(?:\.\d+)?)$")
FILA = re.compile(r"^(\d{4}\.\d{2}\.\d{2})\s+(.*?)\s{2,}(\S+)\s+(\S+)\s+(\S+)\s*$")
CAPITULO = re.compile(r"^\s+Cap[íi]tulo (\d{2})\s*$")
ART2 = re.compile(r"^\s*Art[íi]culo 2o\.-")


def limpia(lineas: list[str]) -> list[str]:
    """Quita encabezados y pies de página sin tocar el acomodo de columnas."""
    return [l.rstrip() for l in el.limpia_pagina(lineas)]


def tarifa_filas(lineas: list[str]) -> tuple[list[list[str]], list[list[str]]]:
    buenas, dudosas = [], []
    for i, l in enumerate(lineas):
        if not re.match(r"^\d{4}\.\d{2}\.\d{2}\b", l):
            continue
        fr = l[:10]
        m = FILA.match(l)
        # una nota de decreto pegada arriba o abajo («Arancel modificado…», «(antes Imp. 15)») vuelve dudosa la fila
        vecinas = " ".join(lineas[max(0, i - 3):i + 3])
        nota = bool(re.search(r"Arancel|\(antes|\(se mantiene|acotaci", vecinas))
        if m and m.group(3) in UNIDADES and TASA.match(m.group(4)) and TASA.match(m.group(5)):
            fila = [fr, m.group(2).strip(), m.group(3), m.group(4), m.group(5)]
            (dudosas if nota else buenas).append(fila + (["nota de decreto junto a la fila"] if nota else []))
        else:
            dudosas.append([fr, l[10:].strip()[:120], "", "", "", "lectura automática no segura"])
    return buenas, dudosas


def csv_txt(cab: list[str], filas: list[list[str]]) -> str:
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(cab)
    w.writerows(filas)
    return b.getvalue()


def procesa(pdf: Path, out: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        txt = Path(td) / "ligie.txt"
        subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(pdf), str(txt)], check=True)
        texto = txt.read_text(encoding="utf-8", errors="replace")
    crudas = texto.splitlines()
    lineas = limpia(crudas)
    i1 = next(i for i, l in enumerate(lineas) if re.match(r"^\s*Art[íi]culo 1o\.-", l))
    i2 = next(i for i, l in enumerate(lineas) if ART2.match(l))
    itr = next((i for i, l in enumerate(lineas) if i > i2 and el.TRANSITORIOS.match(l)), len(lineas))
    i_tarifa = next(i for i in range(i1, i2) if lineas[i].strip() == "TARIFA")
    dest = out / "LIGIE"
    for sub in ("articulos", "tarifa"):
        (dest / sub).mkdir(parents=True, exist_ok=True)
        for viejo in (dest / sub).glob("*.md"):
            viejo.unlink()
    reforma, origen = el.ultima_reforma(texto)
    modif = next((l.strip() for l in crudas[:40] if "modificadas por Decreto" in l), None)
    prev = json.loads((dest / "manifiesto.json").read_text(encoding="utf-8")) if (dest / "manifiesto.json").exists() else {}
    fuente = f"Texto según: Cámara de Diputados, última reforma DOF {reforma or 'sin dato'} · {URL}"
    aviso = "Cotejado con el DOF: NO (lectura automática; no se firma ningún parámetro que cite este artículo)"

    art1 = el.reflow(lineas[i1:i_tarifa + 1]).rstrip()
    art1 += ("\n\nLa tarifa (Secciones I a XXII, Capítulos 01 a 98) está en `fuentes/leyes/LIGIE/tarifa/` con el acomodo del PDF, "
             "y sus fracciones en `tarifa.csv`.")
    art2 = el.reflow(lineas[i2:itr]).rstrip()
    indice = {}
    for aid, cuerpo, ubic in (("1", art1, "Tarifa"), ("2", art2, "Reglas Generales y Complementarias")):
        md = f"# LIGIE · Artículo {aid}\n\nLey: {NOMBRE} (LIGIE)\nUbicación: {ubic}\n{fuente}\n{aviso}\n\n{cuerpo}\n"
        f = dest / "articulos" / el.nombre_archivo(aid)
        f.write_text(md, encoding="utf-8", newline="\n")
        indice[aid] = {"archivo": f"articulos/{f.name}", "sha256": el.sha(cuerpo.encode()), "ubicacion": ubic, "derogado": False}

    # tarifa por capítulo, con el acomodo del PDF
    tarifa = lineas[i_tarifa + 1:i2]
    cortes = [(i, CAPITULO.match(l).group(1)) for i, l in enumerate(tarifa) if CAPITULO.match(l)]
    capitulos = {}
    for n, (ini, cap) in enumerate(cortes):
        fin = cortes[n + 1][0] if n + 1 < len(cortes) else len(tarifa)
        bloque = "\n".join(tarifa[ini:fin]).strip("\n")
        bloque = re.sub(r"\n{3,}", "\n\n", bloque)
        (dest / "tarifa" / f"capitulo-{cap}.md").write_text(
            f"# LIGIE · Tarifa · Capítulo {cap}\n\n{fuente}\n{aviso}\n"
            f"Columnas: fracción · descripción · unidad · impuesto de importación · impuesto de exportación\n\n```text\n{bloque}\n```\n",
            encoding="utf-8", newline="\n")
        capitulos[cap] = el.sha(bloque.encode())
    buenas, dudosas = tarifa_filas(tarifa)
    (dest / "tarifa.csv").write_text(csv_txt(["fraccion", "descripcion_en_la_fila", "unidad", "importacion", "exportacion"], buenas),
                                     encoding="utf-8", newline="\n")
    (dest / "tarifa_revisar.csv").write_text(csv_txt(["fraccion", "texto_en_la_fila", "unidad", "importacion", "exportacion", "motivo"], dudosas),
                                             encoding="utf-8", newline="\n")
    (dest / "transitorios.md").write_text("# LIGIE · Transitorios\n\n" + el.reflow(lineas[itr:]).rstrip() + "\n", encoding="utf-8", newline="\n")
    (dest / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    man = {"clave": "LIGIE", "nombre": NOMBRE, "url": URL, "fuente": "Cámara de Diputados (texto vigente); cotejar contra el DOF",
           "ultima_reforma_segun_pdf": reforma, "ultima_reforma_origen": origen, "tarifa_modificada_por": modif,
           "descargado": dt.date.today().isoformat(), "sha256_pdf": el.sha(pdf.read_bytes()),
           "sha256_texto": el.sha((indice["1"]["sha256"] + indice["2"]["sha256"] + "".join(capitulos.values())).encode()),
           "cotejado_dof": prev.get("cotejado_dof", {"ley_completa": None, "articulos": {}}),
           "advertencias": prev.get("advertencias", []), "articulos": len(indice), "derogados": 0,
           "materia": "comercio_exterior",
           "tarifa": {"capitulos": len(capitulos), "fracciones_leidas": len(buenas), "fracciones_a_revisar": len(dudosas),
                      "sha256_capitulos": capitulos}}
    (dest / "manifiesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return man


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--out", type=Path, default=RAIZ / "fuentes" / "leyes")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as td:
        pdf = a.pdf or Path(td) / "LIGIE.pdf"
        if not a.pdf:
            el.baja(URL, pdf)
        m = procesa(pdf, a.out)
    t = m["tarifa"]
    print(f"LIGIE: {t['capitulos']} capítulos, {t['fracciones_leidas']} fracciones leídas, {t['fracciones_a_revisar']} a revisar; "
          f"última reforma según el PDF: {m['ultima_reforma_segun_pdf']}")


if __name__ == "__main__":
    main()
