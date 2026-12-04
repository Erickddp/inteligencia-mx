#!/usr/bin/env python3
"""T-MEC: el Tratado entre México, Estados Unidos y Canadá, UN ARTÍCULO POR ARCHIVO, con sus anexos aparte.

  python scripts/extraer_tratado.py                      # baja los dos tomos de gob.mx (Secretaría de Economía)
  python scripts/extraer_tratado.py --pdf tomo1.pdf --pdf tomo2.pdf

Fuente: la publicación consolidada del texto íntegro del T-MEC en español (Secretaría de Economía, 2021: Tomo I, capítulos
1 a 13; Tomo II, capítulos 14 a 34 y acuerdos paralelos), que ya trae el Protocolo modificatorio de 2019. El texto
vinculante para México es el publicado en el DOF (Decreto promulgatorio, DOF 29-jun-2020): cotejar contra él.

Un tratado no es una ley: sus artículos se numeran capítulo.artículo («Artículo 4.5: Valor de Contenido Regional») y
sus anexos («Anexo 4-B: Reglas de Origen Específicas por Producto») pesan tanto como los artículos. Sale en fuentes/leyes/TMEC/:

  articulos/art-0004.0005.md   un artículo (id «4.5»), con su capítulo en `Ubicación`
  anexos/anexo-4-b.md          un anexo completo, con el acomodo del PDF cuando trae tablas
  listas/mexico.csv            Anexo 2-B, Lista de México: fracción (TIGIE de sept-2018), descripción y categoría para EE. UU. y Canadá
  listas/estados_unidos.csv    Anexo 2-B, Lista de EE. UU.: HTSUS (8 dígitos, jul-2017), descripción y categoría para Canadá y México
  acuerdos_paralelos.md        las cartas paralelas entre México y Estados Unidos (y con Canadá) del final del Tomo II
  indice.json, manifiesto.json (con `anexos` y `capitulos`)

`extraer_ley.py` no sirve: no hay «Artículo N.-» sino «Artículo N.M: Título», el encabezado de cada página repite el
capítulo y los anexos interrumpen la secuencia de artículos.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import extraer_ley as el  # noqa: E402

URLS = ["https://www.gob.mx/cms/uploads/attachment/file/708697/T.MEC_TOMO_I_CAP_TULO_1_AL_13.pdf",
        "https://www.gob.mx/cms/uploads/attachment/file/708696/T.MEC_TOMO_II_CAP_TULO_14_AL_34_y_Acuerdos_Paralelos.pdf"]
FICHA = "https://www.gob.mx/t-mec/acciones-y-programas/textos-finales-del-tratado-entre-mexico-estados-unidos-y-canada-t-mec-202730"
NOMBRE = "Tratado entre los Estados Unidos Mexicanos, los Estados Unidos de América y Canadá (T-MEC)"

PIE = re.compile(r"^\s*(\d{4} TOMO I+ INT[^\n]*\.pdf\s+\d+|TRATADO COMPLETO\.indd\s+\d+)\s+\d{1,2}/\d{1,2}/\d{2}\s+\d{1,2}:\d{2}\s+[AP]M\s*$")
NUM_PAGINA = re.compile(r"^\s*\d{1,4}\s*$")
CAPITULO = re.compile(r"^\s*CAP[ÍI]TULO\s+(\d{1,2})\s*$")
# encabezado centrado (sangría grande); el texto trae erratas: «Artículo19.12:», «Artículo. 20.81:», «Artículo 1.4 Personas…» sin «:»
ARTICULO = re.compile(r"^(?:\s{8,}Art[íi]culo\.?\s*(\d{1,2})\.(\d{1,2})\s*:\s*(.*?)"
                      r"|\s{18,}Art[íi]culo\.?\s*(\d{1,2})\.(\d{1,2})\s+([A-ZÁÉÍÓÚ][a-záéíóúñ][^()]*?))\s*$")
ANEXO = re.compile(r"^\s{4,}ANEXO\s+(\d{1,2}-[A-Z](?:\.\d+)?)\s*:?\s*(.*?)\s*$")
INDICE = re.compile(r"\.{6,}|…{3,}")  # renglón del índice: «Artículo 4.5: … ....... 205»


def paginas(pdf: Path) -> list[list[str]]:
    with tempfile.TemporaryDirectory() as td:
        txt = Path(td) / "t.txt"
        subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(pdf), str(txt)], check=True)
        return [p.splitlines() for p in txt.read_text(encoding="utf-8", errors="replace").split("\f")]


def limpia(pagina: list[str], titulos: dict) -> list[str]:
    """Quita pie de imprenta, número de página y el encabezado corrido («CAPÍTULO 4» + título) de una página.
    El título del capítulo se guarda en `titulos` (sirve para la ubicación de cada artículo)."""
    lineas = [l for l in pagina if not PIE.match(l)]
    while lineas and not lineas[-1].strip():
        lineas.pop()
    if lineas and NUM_PAGINA.match(lineas[-1]):
        lineas.pop()
    k = 0
    while k < len(lineas) and not lineas[k].strip():
        k += 1
    if k < len(lineas) and NUM_PAGINA.match(lineas[k]):  # número de página arriba
        k += 1
        while k < len(lineas) and not lineas[k].strip():
            k += 1
    if k < len(lineas) and lineas[k].strip().startswith("TRATADO ENTRE LOS ESTADOS UNIDOS MEXICANOS"):  # encabezado de página par
        j = k + 1
        while j < len(lineas) and lineas[j].strip() and lineas[j].strip().upper() == lineas[j].strip() and j - k < 4:
            j += 1
        return lineas[:k] + lineas[j:]
    if k < len(lineas) and (m := CAPITULO.match(lineas[k])):
        j, t = k + 1, []
        while j < len(lineas) and lineas[j].strip() and lineas[j].strip().upper() == lineas[j].strip() and len(t) < 3:
            t.append(" ".join(lineas[j].split()))
            j += 1
        if t:
            titulos.setdefault(int(m.group(1)), " ".join(t))
            return lineas[:k] + lineas[j:]
    return lineas


RESERVA_ANEXO = re.compile(r"^\s*ANEXO\s+(I|II|III|IV)\s*(?:-\s*(.+?))?\s*$")
RESERVA_LISTA = re.compile(r"^\s*(?:LISTA DE\s+(?:LOS\s+)?(MÉXICO|CANADÁ|ESTADOS UNIDOS)|(NOTA EXPLICATIVA))\s*$")
PAIS = {"MÉXICO": "mexico", "CANADÁ": "canada", "ESTADOS UNIDOS": "estados-unidos", "LOS ESTADOS UNIDOS": "estados-unidos",
        "NOTA EXPLICATIVA": "nota-explicativa", "ACTIVIDADES DISCONFORMES": None}
NOMBRE_PAIS = {"mexico": "México", "canada": "Canadá", "estados-unidos": "Estados Unidos", "nota-explicativa": "Nota explicativa"}
TITULO_RESERVA = {"I": "Medidas disconformes existentes (inversión y servicios)", "II": "Medidas disconformes futuras (inversión y servicios)",
                  "III": "Medidas disconformes en servicios financieros", "IV": "Actividades disconformes de empresas propiedad del Estado"}
INICIO_PARALELOS = re.compile(r"^\s*ACUERDO DE COOPERACI[ÓO]N AMBIENTAL\s*$")


def extrae(pdfs: list[Path]):
    titulos: dict[int, str] = {}
    lineas: list[str] = []
    for pdf in pdfs:
        for p in paginas(pdf):
            lineas += limpia(p, titulos) + [""]
    arts, orden, anexos, orden_anx = {}, [], {}, []
    paralelos: list[str] = []
    actual = None  # ("art", id) o ("anx", id)
    fase = "antes"  # antes -> tratado -> reservas (Anexos I a IV por país) -> paralelos
    ultimo_n: dict[int, int] = {}
    romano = None

    def siguiente(i):
        j = i + 1
        while j < len(lineas) and not lineas[j].strip():
            j += 1
        return lineas[j] if j < len(lineas) else ""

    def titulo_mayusculas(i):
        partes, j = [], i + 1
        while j < len(lineas) and len(partes) < 4:
            t = " ".join(lineas[j].split())
            if not t:
                if partes:
                    break
            elif t.upper() == t and re.search(r"[A-ZÁÉÍÓÚÑ]{3}", t):
                partes.append(t)
            else:
                break
            j += 1
        return " ".join(partes)

    def anexo(xid, titulo, l):
        nonlocal actual
        if xid not in anexos:
            anexos[xid] = {"titulo": titulo, "lineas": []}
            orden_anx.append(xid)
        if l is not None:
            anexos[xid]["lineas"].append(l)
        actual = ("anx", xid)

    for i, l in enumerate(lineas):
        if INDICE.search(l):
            continue
        if fase == "reservas" and INICIO_PARALELOS.match(l):
            fase = "paralelos"
        if fase == "paralelos":
            paralelos.append(l)
            continue
        m = ARTICULO.match(l)
        if m and fase != "reservas":
            cap, n = int(m.group(1) or m.group(4)), int(m.group(2) or m.group(5))
            titulo = re.sub(r"(?<=[a-záéíóúñ)])\d{1,3}$", "", m.group(3) or m.group(6) or "")  # llamada de nota al pie pegada
            aid = f"{cap}.{n}"
            if aid == "1.1":
                fase = "tratado"
            ultimo = int(orden[-1].split(".")[0]) if orden else 1
            # la secuencia manda: un «Artículo 7.12 …» citado al inicio de renglón en otro capítulo no es encabezado
            if fase == "tratado" and aid not in arts and cap in (ultimo, ultimo + 1) and n > ultimo_n.get(cap, 0):
                arts[aid] = {"titulo": titulo, "lineas": [l], "capitulo": cap}
                ultimo_n[cap] = n
                orden.append(aid)
                actual = ("art", aid)
                continue
        if fase == "antes":
            continue
        # Anexos I a IV: listas de reservas de cada país, después del capítulo 34
        m = RESERVA_ANEXO.match(l)
        if m and orden and orden[-1].startswith("34."):
            if fase != "reservas":
                actual = None
            fase, romano = "reservas", m.group(1)
            sufijo = PAIS.get(" ".join((m.group(2) or "").split()))
            if sufijo:  # encabezado corrido «ANEXO I - MÉXICO»: la lista de ese país
                anexo(f"{romano}-{sufijo}", f"{TITULO_RESERVA[romano]}: {NOMBRE_PAIS[sufijo]}", None)
            continue
        if fase == "reservas":
            m = RESERVA_LISTA.match(l)
            if m:
                sufijo = PAIS[m.group(1) or m.group(2)]
                anexo(f"{romano}-{sufijo}", f"{TITULO_RESERVA[romano]}: {NOMBRE_PAIS[sufijo]}", None)
                continue
            if actual and actual[0] == "anx":
                anexos[actual[1]]["lineas"].append(l)
            continue
        m = ANEXO.match(l)
        if m and m.group(1) not in anexos:
            titulo = m.group(2) or titulo_mayusculas(i)  # «ANEXO 4-A» y el título EN MAYÚSCULAS en los renglones siguientes
            anexo(m.group(1), titulo.rstrip(":").strip(), l)
            continue
        if actual and actual[0] == "art":
            arts[actual[1]]["lineas"].append(l)
        elif actual:
            anexos[actual[1]]["lineas"].append(l)
    return arts, orden, anexos, orden_anx, paralelos, titulos


def texto(lineas: list[str]) -> str:
    """Reacomoda párrafos. En el tratado un párrafo termina en renglón en blanco (el margen cambia entre páginas pares e
    impares, así que la sangría no sirve); un inciso «(a)», «(i)» o «2.» al inicio de renglón también abre párrafo."""
    out, actual = [], ""
    for l in lineas:
        t = " ".join(l.split())
        if not t:
            if actual:
                out.append(actual)
            actual = ""
            continue
        if actual and re.match(r"^(\([a-z]{1,4}\)|\(\d{1,2}\)|\d{1,2}\.)\s", t):
            out.append(actual)
            actual = t
        elif actual:
            actual = (actual[:-1] + t) if actual.endswith("-") and t[:1].islower() else f"{actual} {t}"
        else:
            actual = t
    if actual:
        out.append(actual)
    return "\n\n".join(out)


def tabla_o_texto(lineas: list[str]) -> str:
    """Un anexo con columnas (listas, reglas por fracción) se deja con el acomodo del PDF; uno de prosa se reacomoda."""
    columnas = sum(1 for l in lineas if re.search(r"\S\s{6,}\S", l.strip()))
    if columnas > 0.25 * max(1, sum(1 for l in lineas if l.strip())):
        bloque = re.sub(r"\n{3,}", "\n\n", "\n".join(l.rstrip() for l in lineas).strip("\n"))
        return f"```text\n{bloque}\n```"
    return texto(lineas).rstrip()


def procesa(pdfs: list[Path], out: Path, urls: list[str]) -> dict:
    arts, orden, anexos, orden_anx, paralelos, titulos = extrae(pdfs)
    titulos.setdefault(8, "RECONOCIMIENTO DE LA PROPIEDAD DIRECTA, INALIENABLE E IMPRESCRIPTIBLE DEL ESTADO MEXICANO SOBRE HIDROCARBUROS")
    titulos.setdefault(15, "COMERCIO TRANSFRONTERIZO DE SERVICIOS")
    if len(orden) < 300:
        sys.exit(f"T-MEC: solo encontré {len(orden)} artículos; el formato del PDF cambió, revisa el extractor")
    dest = out / "TMEC"
    for sub in ("articulos", "anexos"):
        (dest / sub).mkdir(parents=True, exist_ok=True)
        for viejo in (dest / sub).glob("*.md"):
            viejo.unlink()
    prev = json.loads((dest / "manifiesto.json").read_text(encoding="utf-8")) if (dest / "manifiesto.json").exists() else {}
    cotejo = prev.get("cotejado_dof", {"ley_completa": None, "articulos": {}})
    fuente = f"Texto según: Secretaría de Economía, publicación consolidada del T-MEC (2021) · {FICHA}"
    indice = {}
    for aid in orden:
        a = arts[aid]
        cap = a["capitulo"]
        ubic = f"Capítulo {cap}" + (f" · {titulos[cap].capitalize()}" if cap in titulos else "")
        cuerpo = texto(a["lineas"]).rstrip()
        c = cotejo["articulos"].get(aid) or cotejo["ley_completa"]
        md = (f"# TMEC · Artículo {aid}: {a['titulo']}\n\nTratado: {NOMBRE} (TMEC)\nUbicación: {ubic}\n{fuente}\n"
              f"Cotejado con el DOF: " + (f"sí, {c['fecha']} ({c['decreto']})" if c else "NO (no se firma ningún parámetro que cite este artículo)")
              + f"\n\n{cuerpo}\n")
        f = dest / "articulos" / el.nombre_archivo(aid)
        f.write_text(md, encoding="utf-8", newline="\n")
        indice[aid] = {"archivo": f"articulos/{f.name}", "sha256": el.sha(cuerpo.encode()), "ubicacion": ubic, "titulo": a["titulo"],
                       "derogado": False}
    man_anexos = {}
    for xid in orden_anx:
        x = anexos[xid]
        cuerpo = tabla_o_texto(x["lineas"])
        cap = int(xid.split("-")[0]) if xid[0].isdigit() else None
        f = dest / "anexos" / f"anexo-{xid.lower().replace('.', '-')}.md"
        donde = (f"Capítulo: {cap}" + (f" · {titulos[cap].capitalize()}" if cap in titulos else "")) if cap else \
            "Ubicación: Anexos de medidas disconformes (lista de cada país, después del Capítulo 34)"
        f.write_text(f"# TMEC · Anexo {xid}: {x['titulo']}\n\nTratado: {NOMBRE} (TMEC)\n{donde}"
                     + f"\n{fuente}\nCotejado con el DOF: NO\n\n{cuerpo}\n",
                     encoding="utf-8", newline="\n")
        man_anexos[xid] = {"archivo": f"anexos/{f.name}", "titulo": x["titulo"], "sha256": el.sha(cuerpo.encode())}
    texto_par = texto(paralelos).rstrip()
    (dest / "acuerdos_paralelos.md").write_text(f"# TMEC · Acuerdos paralelos\n\n{fuente}\nCotejado con el DOF: NO\n\n{texto_par}\n",
                                                encoding="utf-8", newline="\n")
    (dest / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    man = {"clave": "TMEC", "nombre": NOMBRE, "url": FICHA, "urls_pdf": urls,
           "fuente": "Secretaría de Economía, publicación consolidada del texto íntegro (incluye el Protocolo modificatorio); cotejar contra el DOF",
           "tipo": "tratado", "partes": ["MEX", "USA", "CAN"], "en_vigor": "2020-07-01",
           "publicacion_dof": "Decreto promulgatorio del Protocolo y del T-MEC, DOF 29-jun-2020",
           "revision_conjunta": "Art. 34.7: revisión conjunta al sexto aniversario (1-jul-2026); el tratado termina 16 años después de su entrada en vigor salvo que cada Parte confirme su continuación",
           "ultima_reforma_segun_pdf": None, "ultima_reforma_origen": "publicación consolidada de 2021 (texto con el Protocolo modificatorio de 10-dic-2019)",
           "descargado": dt.date.today().isoformat(),
           "sha256_pdf": el.sha(b"".join(p.read_bytes() for p in pdfs)), "sha256_texto": el.sha("".join(indice[a]["sha256"] for a in orden).encode()),
           "cotejado_dof": cotejo, "advertencias": prev.get("advertencias", []), "articulos": len(orden), "derogados": 0,
           "materia": "comercio_exterior",
           "capitulos": {str(k): titulos[k].capitalize() for k in sorted(titulos)},
           "anexos": man_anexos}
    (dest / "manifiesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return man


LISTAS = {  # Anexo 2-B: listas arancelarias (documentos aparte, con las notas generales dentro del Anexo 2-B del tomo I)
    "mexico": ("https://www.gob.mx/cms/uploads/attachment/file/466784/MXTariffSchedule.pdf",
               re.compile(r"^(\d{4}\.\d{2}\.\d{2})\s+(.*?)\s{2,}(\S+)\s+(\S+)\s*$"),
               ["fraccion_tigie_2018", "descripcion", "categoria_estados_unidos", "categoria_canada"]),
    "estados_unidos": ("https://www.gob.mx/cms/uploads/attachment/file/466786/USTariffSchedule.pdf",
                       re.compile(r"^(\d{8})\s+(.*?)\s{2,}(\S+)\s+(\S+)\s*$"),
                       ["htsus_2017", "descripcion", "categoria_canada", "categoria_mexico"]),
}
CATEGORIA = re.compile(r"^(0|\*|B\d+|C\d*|D|TRQ[- ]?\S*)$")


def lee_lista(pdf: Path, patron: re.Pattern) -> tuple[list[list[str]], list[str]]:
    """Cada renglón con fracción y dos categorías se lee; la descripción que sigue en renglones de abajo se une. Lo que no se
    lee con seguridad (columnas pegadas por el PDF) se devuelve aparte: nunca se adivina una categoría."""
    filas, dudosas = [], []
    for pag in paginas(pdf):
        for l in pag:
            if re.match(r"^\d{4}\.?\d{2}\.?\d{2}\b", l):
                m = patron.match(l)
                if m and CATEGORIA.match(m.group(3)) and CATEGORIA.match(m.group(4)):
                    filas.append([m.group(1), m.group(2).strip(), m.group(3), m.group(4)])
                else:
                    dudosas.append(l.split()[0])
                    filas.append(None)
            elif filas and filas[-1] is not None and l.strip() and re.match(r"^\s{8,}\S", l) and not re.search(r"\s{3,}\S+\s+\S+\s*$", l):
                filas[-1][1] += " " + " ".join(l.split())  # la descripción sigue abajo
    return [f for f in filas if f is not None], dudosas


def listas(dest: Path, pdfs: dict[str, Path]) -> dict:
    import csv
    (dest / "listas").mkdir(parents=True, exist_ok=True)
    resumen = {}
    for pais, (url, patron, cab) in LISTAS.items():
        filas, dudosas = lee_lista(pdfs[pais], patron)
        with open(dest / "listas" / f"{pais}.csv", "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(cab)
            w.writerows(filas)
        cuenta = {}
        for f in filas:
            for c, v in zip(cab[2:], f[2:]):
                cuenta.setdefault(c, {}).setdefault(v, 0)
                cuenta[c][v] += 1
        resumen[pais] = {"url": url, "archivo": f"listas/{pais}.csv", "sha256_pdf": el.sha(pdfs[pais].read_bytes()),
                         "fracciones": len(filas), "no_leidas": dudosas, "categorias": cuenta}
    return resumen


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", type=Path, action="append", help="los dos tomos, en orden")
    ap.add_argument("--lista", type=Path, action="append", help="listas arancelarias ya bajadas (MXTariffSchedule.pdf, USTariffSchedule.pdf)")
    ap.add_argument("--out", type=Path, default=RAIZ / "fuentes" / "leyes")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as td:
        pdfs = a.pdf
        if not pdfs:
            pdfs = []
            for i, u in enumerate(URLS):
                p = Path(td) / f"tomo{i + 1}.pdf"
                el.baja(u, p)
                pdfs.append(p)
        m = procesa(pdfs, a.out, URLS)
        lpdfs = {}
        for pais, (url, _p, _c) in LISTAS.items():
            dada = next((x for x in (a.lista or []) if pais in x.name.lower() or (pais == "mexico" and x.name.startswith("MX"))
                         or (pais == "estados_unidos" and x.name.startswith("US"))), None)
            if dada is None:
                dada = Path(td) / f"{pais}.pdf"
                el.baja(url, dada)
            lpdfs[pais] = dada
        m["listas_arancelarias"] = listas(a.out / "TMEC", lpdfs)
        (a.out / "TMEC" / "manifiesto.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"TMEC: {m['articulos']} artículos en {len(m['capitulos'])} capítulos, {len(m['anexos'])} anexos; listas: "
          + ", ".join(f"{k} {v['fracciones']} fracciones ({len(v['no_leidas'])} sin leer)" for k, v in m["listas_arancelarias"].items()))


if __name__ == "__main__":
    main()
