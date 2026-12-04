#!/usr/bin/env python3
"""Biblioteca de leyes: baja el PDF oficial de una ley, extrae el texto y lo guarda UN ARTÍCULO POR ARCHIVO.

  python scripts/extraer_ley.py LISR                     # baja de diputados.gob.mx
  python scripts/extraer_ley.py LISR --pdf ruta.pdf      # usa un PDF ya bajado
  python scripts/extraer_ley.py --todas                  # las leyes del catálogo

Una ley FUERA del catálogo federal (estatal o municipal) se registra con su clave <ENTIDAD>-<SIGLAS>, su URL oficial y sus datos:

  python scripts/extraer_ley.py QUE-XXXX --url https://sitio.oficial.gob.mx/ley.pdf --nombre "Nombre oficial de la ley" \
      --ambito estatal --entidad QUE --materia fiscal --emisor "Congreso del Estado" --diario "Periódico Oficial"

Si el sitio del congreso no está al alcance, el texto vigente de las leyes estatales también está en el buscador de legislación
de la SCJN (legislacion.scjn.gob.mx), que lo entrega en Word: se baja y se da con --pdf ley.docx (se convierte con LibreOffice);
la URL que se registra es la ficha del ordenamiento en ese buscador (wfOrdenamientoDetalle.aspx?q=…).

La URL debe ser de un dominio oficial (fuentes/dominios_oficiales.yaml) y la entidad una clave de fuentes/entidades.yaml.
Estándar completo: docs/ESTANDAR_APORTACION.md.

Sale en fuentes/leyes/<CLAVE>/:
  manifiesto.json    url, última reforma (la que dice el PDF), fecha de descarga, SHA256 del PDF y del texto, `advertencias` y `cotejado_dof`
                     (quién cotejó contra el DOF y cuándo; lo llena una persona y regenerar no lo borra)
  indice.json        artículo -> SHA256 de su texto y ubicación (título, capítulo, sección)
  articulos/art-0106.md, art-0004-a.md, ...
  transitorios.md    el transitorio de la ley y los de los decretos de reforma

El PDF NO se guarda en el repo (solo su huella y su URL). Un artículo por archivo hace que un cambio de ley se vea
en git como el artículo que cambió, y permite que una regla cite «LISR art. 106 fr. II» y se pueda abrir.
Requiere pdftotext (poppler-utils). El texto es el de la Cámara de Diputados: orientación hasta cotejarlo con el DOF.
"""
import argparse, datetime as dt, hashlib, json, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar_aportacion as va  # noqa: E402  (dominios oficiales y entidades)
BASE_URL = "https://www.diputados.gob.mx/LeyesBiblio/{ruta}"
# clave del repo -> (archivo en diputados, nombre oficial, materia)
LEYES = {
    "LISR": ("pdf/LISR.pdf", "Ley del Impuesto sobre la Renta", "fiscal"),
    "LIVA": ("pdf/LIVA.pdf", "Ley del Impuesto al Valor Agregado", "fiscal"),
    "LFPIORPI": ("pdf/LFPIORPI.pdf", "Ley Federal para la Prevención e Identificación de Operaciones con Recursos de Procedencia Ilícita", "administrativo"),
    "LSS": ("pdf/LSS.pdf", "Ley del Seguro Social", "seguridad_social"),
    "LINFONAVIT": ("pdf/LIFNVT.pdf", "Ley del Instituto del Fondo Nacional de la Vivienda para los Trabajadores", "seguridad_social"),
    "LFT": ("pdf/LFT.pdf", "Ley Federal del Trabajo", "laboral"),
    "CFF": ("pdf/CFF.pdf", "Código Fiscal de la Federación", "fiscal"),
    "RLISR": ("regley/Reg_LISR_060516.pdf", "Reglamento de la Ley del Impuesto sobre la Renta", "fiscal"),
    "RLIVA": ("regley/Reg_LIVA_250914.pdf", "Reglamento de la Ley del Impuesto al Valor Agregado", "fiscal"),
    "LIEPS": ("pdf/LIEPS.pdf", "Ley del Impuesto Especial sobre Producción y Servicios", "fiscal"),
    "RLIEPS": ("regley/Reg_LIEPS.pdf", "Reglamento de la Ley del Impuesto Especial sobre Producción y Servicios", "fiscal"),
    "RCFF": ("regley/Reg_CFF.pdf", "Reglamento del Código Fiscal de la Federación", "fiscal"),
    "RLFPIORPI": ("regley/Reg_LFPIORPI.pdf", "Reglamento de la Ley Federal para la Prevención e Identificación de Operaciones con Recursos de Procedencia Ilícita", "administrativo"),
    "LIF2026": ("pdf/LIF_2026.pdf", "Ley de Ingresos de la Federación para el Ejercicio Fiscal de 2026", "fiscal"),
    "LA": ("pdf/LAdua.pdf", "Ley Aduanera", "comercio_exterior"),
    "LFD": ("pdf/LFD.pdf", "Ley Federal de Derechos", "fiscal"),
    "LISH": ("pdf/LIH.pdf", "Ley de Ingresos sobre Hidrocarburos", "fiscal"),
    "LFISAN": ("pdf/LFISAN.pdf", "Ley Federal del Impuesto sobre Automóviles Nuevos", "fiscal"),
    "LCF": ("pdf/LCF.pdf", "Ley de Coordinación Fiscal", "fiscal"),
    "LMV": ("pdf/LMV.pdf", "Ley del Mercado de Valores", "mercantil"),
    # fase 2 del plan de 8 fases: fiscal
    "LIF2027": ("pdf/LIF_2027.pdf", "Ley de Ingresos de la Federación para el Ejercicio Fiscal de 2027", "fiscal"),
    "LFDC": ("pdf/LFDC.pdf", "Ley Federal de los Derechos del Contribuyente", "fiscal"),
    "LFPCA": ("pdf/LFPCA.pdf", "Ley Federal de Procedimiento Contencioso Administrativo", "fiscal"),
    "LSAT": ("pdf/93_041218.pdf", "Ley del Servicio de Administración Tributaria", "fiscal"),
    "RLSS-ACERF": ("regley/Reg_LSS_MACERF.pdf", "Reglamento de la Ley del Seguro Social en materia de Afiliación, Clasificación de Empresas, Recaudación y Fiscalización", "seguridad_social"),
    # fase 3: comercio exterior y aduanas
    "RLA": ("regley/Reg_LAdua.pdf", "Reglamento de la Ley Aduanera", "comercio_exterior"),
    "LCE": ("pdf/LCE.pdf", "Ley de Comercio Exterior", "comercio_exterior"),
    "RLCE": ("regley/Reg_LCE.pdf", "Reglamento de la Ley de Comercio Exterior", "comercio_exterior"),
    "LIGIE": ("pdf/LIGIE_2022.pdf", "Ley de los Impuestos Generales de Importación y de Exportación", "comercio_exterior"),
    # fase 4: civil
    "CCF": ("pdf/CCF.pdf", "Código Civil Federal", "civil"),
    "CNPCF": ("pdf/CNPCF.pdf", "Código Nacional de Procedimientos Civiles y Familiares", "civil"),
    "CFPC": ("pdf/CFPC.pdf", "Código Federal de Procedimientos Civiles", "civil"),
    "LFPC": ("pdf/LFPC.pdf", "Ley Federal de Protección al Consumidor", "civil"),
    # fase 5: contabilidad, sociedades y estados financieros
    "CCOM": ("pdf/CCom.pdf", "Código de Comercio", "mercantil"),
    "LGSM": ("pdf/LGSM.pdf", "Ley General de Sociedades Mercantiles", "mercantil"),
    "LGTOC": ("pdf/LGTOC.pdf", "Ley General de Títulos y Operaciones de Crédito", "mercantil"),
    "LGCG": ("pdf/LGCG.pdf", "Ley General de Contabilidad Gubernamental", "contable"),
    # segundo bloque (después del plan de 8 fases): constitucional, defensa, penal, administrativo, financiero
    "CPEUM": ("pdf/CPEUM.pdf", "Constitución Política de los Estados Unidos Mexicanos", "otra"),
    "LAMP": ("pdf/LAmp.pdf", "Ley de Amparo, Reglamentaria de los artículos 103 y 107 de la Constitución Política de los Estados Unidos Mexicanos", "administrativo"),
    "LFPA": ("pdf/LFPA.pdf", "Ley Federal de Procedimiento Administrativo", "administrativo"),
    "LOTFJA": ("pdf/LOTFJA.pdf", "Ley Orgánica del Tribunal Federal de Justicia Administrativa", "administrativo"),
    "CPF": ("pdf/CPF.pdf", "Código Penal Federal", "penal"),
    "CNPP": ("pdf/CNPP.pdf", "Código Nacional de Procedimientos Penales", "penal"),
    "LCM": ("pdf/LCM.pdf", "Ley de Concursos Mercantiles", "mercantil"),
    "LGSC": ("pdf/LGSC.pdf", "Ley General de Sociedades Cooperativas", "mercantil"),
    "LIC": ("pdf/LIC.pdf", "Ley de Instituciones de Crédito", "mercantil"),
    "LPDUSF": ("pdf/LPDUSF.pdf", "Ley de Protección y Defensa al Usuario de Servicios Financieros", "mercantil"),
    "LFEA": ("pdf/LFEA.pdf", "Ley de Firma Electrónica Avanzada", "administrativo"),
    "LFPDPPP": ("pdf/LFPDPPP.pdf", "Ley Federal de Protección de Datos Personales en Posesión de los Particulares", "administrativo"),
    "LSAR": ("pdf/LSAR.pdf", "Ley de los Sistemas de Ahorro para el Retiro", "seguridad_social"),
    "LISSSTE": ("pdf/LISSSTE.pdf", "Ley del Instituto de Seguridad y Servicios Sociales de los Trabajadores del Estado", "seguridad_social"),
    "LFTSE": ("pdf/LFTSE.pdf", "Ley Federal de los Trabajadores al Servicio del Estado, Reglamentaria del Apartado B del Artículo 123 Constitucional", "laboral"),
    "LFPRH": ("pdf/LFPRH.pdf", "Ley Federal de Presupuesto y Responsabilidad Hacendaria", "fiscal"),
}

SUFIJO = (r"(?:Bis|Ter|Qu[áa]ter|Quinquies|Sexies|Septies|Octies|Nonies|Decies|Quintus|Sextus|S[ée]ptimus|Octavus|Nonus|D[ée]cimus"
          r"|Undecies|Duodecies|Terdecies|Quaterdecies|Cuarter|Cuater"
          r"|Quitus|Quintos|Quinqui[ée]s)")  # Quitus, Quintos y Quinquiés son erratas del texto oficial de los Códigos Civiles de la CDMX (art. 135 y 469) y del Edomex (7.1144): el id sigue al texto
INICIO = re.compile(r"^ {0,6}(?:Art[íi]culo|ART[ÍI]CULO)\.?\s+(?=\d)")  # «Artículo. 724.» (CC Querétaro): errata del texto  # la Ley Aduanera lo escribe en mayúsculas
SUF_RE = [re.compile(r"\s*\(SIC\)\s*-?\s*([A-ZÑ])\b(?=\s*[.\-:])"),                       # «2448 (SIC) E.-»
          re.compile(r"\s*\.?\s*-([A-ZÑ])\b(?!\s+[a-záéíóú])"),                                  # -A
          re.compile(rf"\s*\.?\s*-?\s*({SUFIJO})\b", re.I),                        # Bis, -Quáter, BIS
          re.compile(rf"\s+([A-ZÑ])\b(?=\s*(?:[.\-:]|\(|$)|\s+{SUFIJO}\b)"),                       # «5 A.», «69 C Bis.-» (LFPA), «69 S Ter.-» (Edomex)
          re.compile(r"\s+([a-zñ])(?=\s*\.-|\s+bis\b)"),                                     # «228 a.-», «228 a bis.-» (LGTOC)
          re.compile(r"\s+(\d{1,2})\b(?=\s*(?:[.\-:]|\(|$))"),                                # «18 Bis 1.»
          re.compile(r"-(\d{1,2})(?=\.(?:\s*-|\s))")]                                     # «58-2.-», «58-1. El…» (LFPCA, vía sumaria)


NO_ENCABEZADO = re.compile(r"^\s*ART[ÍI]CULOS?\s+\d+\S*?(?:\s+DE\s+LAS?\s+DISPOSICIONES\s+TRANSITORIAS|,\s+SE\s+RECOMIENDA\s+CONSULTAR)"
                           r"|^\s*Art[íi]culo\s+\d+,\s+[a-záéíóúñ]"                         # «Artículo 94, cualquier parte…» (LCE): cita partida
                           r"|^\s*ART[ÍI]CULOS?\s+\d+\.?\s+al\s+\d+"                         # «ARTÍCULO 2921 Al 2936 Derogado» (Chihuahua): rango derogado
                           r"|^\s*Art[íi]culo\s+\d+[A-Za-z0-9 ]{0,12}\s+de\s+(?:la\s+presente|esta)\s+Ley\b"
                           r"|^\s*Art[íi]culo\s+\d+\s+Constitucional\s*$"
                           r"|^\s*Art[íi]culo\s+[\d.]+(?:\s+[A-Za-záéíóú]+)?\s*;", re.I)  # «Artículo 7.1144 Ter;» (CC Edomex): cita en una lista  # «Artículo 16 Constitucional» (LPA CDMX): cita  # «Artículo 43 Bis 1 de la presente Ley.» (LGSC): cita


def encabezado(linea: str) -> str | None:
    """Devuelve el id normalizado si la línea es el encabezado de un artículo («Artículo 1o.-A.- ...», «82-Quáter. ...»)."""
    if NO_ENCABEZADO.match(linea) or not INICIO.match(linea):
        return None
    s = linea[INICIO.match(linea).end():]
    m = re.match(r"(\d+(?:\. ?\d+(?=\s*(?:[.\-:]|\s+[A-Za-z]|\s*$)))?)(?:[º°]|o(?=[.\-\s]))?", s)  # «1.5 Bis.-» (códigos del Edomex: libro.artículo)
    if not m:
        return None
    partes, resto = [m.group(1).replace(" ", "")], s[m.end():]  # «4. 189» -> 4.189
    while True:
        m2 = next((m for r in SUF_RE if (m := r.match(resto))), None)
        if not m2:
            break
        partes.append(m2.group(1))
        resto = resto[m2.end():]
    if not re.match(r"\s*[.\-:]", resto) and not re.fullmatch(r"\s*(\(.*)?", resto):
        return None
    return "-".join(p.lower().replace("á", "a") for p in partes)


ENCABEZADO = re.compile(r"^\s{30,}(LEY|C[ÓO]DIGO|REGLAMENTO) [A-ZÁÉÍÓÚÑ0-9 ,]+\s*$"
                        r"|^\s*C[ÁA]MARA DE DIPUTADOS DEL H\. CONGRESO DE LA UNI[ÓO]N\b.*$"   # a veces trae «Nuevo Reglamento DOF …» en la misma línea
                        r"|^\s*(Secretar[íi]a General|Secretar[íi]a de Servicios Parlamentarios|\d+ de \d+)\s*$|[ÚU]ltima [Rr]eforma"
                        r"|^\d{2}/\d{2}/\d{4} \d{1,2}:\d{2} [ap]\. m\.\s+\d+\s*$",)  # pie de página del texto bajado del buscador de la SCJN
ESTRUCTURA = re.compile(r"^\s*(LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N)\s+([IVXLCDM]+|PRIMERO|SEGUNDO|TERCERO|CUARTO|QUINTO|SEXTO|S[ÉE]PTIMO|OCTAVO|NOVENO|D[ÉE]CIMO|[ÚU]NICO|\d+)(\s+(?:Bis|BIS|[A-Z]))?\s*$", re.I)
TRANSITORIOS = re.compile(r"^\s*(ART[ÍI]CULOS\s+)?TRANSITORIOS\s*$")
NIVEL = {"LIBRO": 0, "TITULO": 1, "TÍTULO": 1, "CAPITULO": 2, "CAPÍTULO": 2, "SECCION": 3, "SECCIÓN": 3}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def nombre_archivo(aid: str) -> str:
    n, *resto = aid.split("-")
    n = ".".join(x.zfill(4) for x in n.split("."))  # «1.5» (libro.artículo) -> 0001.0005
    return "art-" + "-".join([n] + resto) + ".md"


def limpia_pagina(lineas: list[str]) -> list[str]:
    return [l for l in lineas if not ENCABEZADO.search(l)]


def reflow(lineas: list[str]) -> str:
    """Une líneas cortadas por el PDF. Párrafo nuevo = línea con sangría; nota de reforma = sangría enorme."""
    out, actual = [], ""
    lineas, nota = list(lineas), None
    for k, l in enumerate(lineas):  # nota de reforma de la SCJN partida en dos líneas: «(REFORMADO, G.G. 31 DE» + «DICIEMBRE DE 2001)»
        if nota is not None and l.strip():
            lineas[nota] += " " + l.strip(); lineas[k] = ""
            nota = None if l.rstrip().endswith(")") else nota
        elif NOTA_REFORMA.match(l) and not l.rstrip().endswith(")") and len(l) < 120:
            nota = k
    for l in lineas:
        if NOTA_REFORMA.match(l) and l.rstrip().endswith(")"):  # la nota va sola y el párrafo que sigue empieza aparte
            if actual:
                out.append(actual); actual = ""
            out.append(f"_{' '.join(l.split())}_")
            continue
        if not l.strip():
            if actual:
                out.append(actual); actual = ""
            continue
        sangria = len(l) - len(l.lstrip())
        t = re.sub(r"\s+", " ", l.strip())
        if sangria > 40:  # «Artículo reformado DOF ...», alineado a la derecha
            if actual:
                out.append(actual); actual = ""
            out.append(f"_{t}_")
        elif sangria >= 2 or not actual:
            if actual:
                out.append(actual)
            actual = t
        else:
            actual = (actual[:-1] + t) if actual.endswith("-") and t[:1].islower() else f"{actual} {t}"
    if actual:
        out.append(actual)
    # las notas en cursiva que quedaron partidas en varias líneas se juntan
    texto = "\n\n".join(out)
    return re.sub(r"_\n\n_", " ", texto)


def sin_puntuacion(linea: str, anterior: str | None) -> str | None:
    """«Artículo 2009 Cuando el adquirente…» (Código Civil de Querétaro): el texto oficial olvidó el «.-». Se acepta como
    encabezado SOLO si sigue en número al artículo anterior (2008 -> 2009); cualquier otra cita queda como texto."""
    m = INICIO.match(linea)
    if not m or NO_ENCABEZADO.match(linea) or not anterior or not anterior.split("-")[0].replace(".", "").isdigit():
        return None
    m2 = re.match(r"(\d+(?:\.\d+)?)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]", linea[m.end():])
    if not m2:
        return None
    *libro, n = m2.group(1).split(".")
    *libro_ant, n_ant = anterior.split("-")[0].split(".")
    return m2.group(1) if libro == libro_ant and int(n) == int(n_ant) + 1 else None


NOTA_REFORMA = re.compile(r"^\s*\((?:REFORMAD|ADICIONAD|DEROGAD|F\. DE E\.|FE DE ERRATAS)", re.I)


def nota_previa(lineas: list[str]) -> list[str]:
    """En el texto de la SCJN la nota «(REFORMADO, G.G. 31 DE DICIEMBRE DE 2001)» va ARRIBA del artículo que reforma:
    se quita del final del artículo anterior y se devuelve para ponerla al inicio del siguiente."""
    fin = len(lineas)
    while fin and not lineas[fin - 1].strip():
        fin -= 1
    ini = fin
    while ini and lineas[ini - 1].strip():
        ini -= 1
    bloque = " ".join(x.strip() for x in lineas[ini:fin])
    if ini == fin or ini == 0 or not NOTA_REFORMA.match(bloque):
        return []
    if not bloque.endswith(")"):  # nota y debajo el epígrafe del artículo siguiente (corto y sin punto final)
        cierre = bloque.find(")")
        epigrafe = bloque[cierre + 1:].strip()
        if cierre < 0 or not epigrafe or len(epigrafe) > 120 or epigrafe.endswith((".", ":", ";", ",")):
            return []
    nota = lineas[ini:fin]
    del lineas[ini:]
    return nota + [""]


def extrae(texto: str):
    lineas = limpia_pagina(texto.splitlines())
    fin = next((i for i, l in enumerate(lineas) if TRANSITORIOS.match(l)), len(lineas))
    cuerpo, trans = lineas[:fin], lineas[fin:]
    arts, orden = {}, []
    ubic = {}
    actual = None
    i = 0
    while i < len(cuerpo):
        l = cuerpo[i]
        m = ESTRUCTURA.match(l)
        if m and not encabezado(l):
            tipo = m.group(1).upper().replace("Í", "I").replace("Ó", "O")
            nivel = {"LIBRO": 0, "TITULO": 1, "CAPITULO": 2, "SECCION": 3}[tipo]
            titulo = ""
            j = i + 1
            while j < len(cuerpo) and not cuerpo[j].strip():
                j += 1
            partes_t = []
            while j < len(cuerpo) and cuerpo[j].strip() and not encabezado(cuerpo[j]) and len(partes_t) < 4 and not ESTRUCTURA.match(cuerpo[j]):
                partes_t.append(" ".join(cuerpo[j].split()))
                j += 1
            titulo = " ".join(partes_t) if sum(len(x) for x in partes_t) < 260 else ""
            for k in [k for k in ubic if k >= nivel]:
                del ubic[k]
            ubic[nivel] = " ".join(f"{m.group(1).capitalize()} {m.group(2)}{m.group(3) or ''}".split()) + (f" · {titulo}" if titulo else "")
            i += 1
            continue
        aid = encabezado(l) or sin_puntuacion(l, actual)
        if aid:
            if aid not in arts:  # si ya existe, es una cita al inicio de línea dentro de otro artículo: no es encabezado

                previas = nota_previa(arts[actual]["lineas"]) if actual else []
                actual = aid
                orden.append(aid)
                arts[aid] = {"lineas": previas + [l], "cabecera": l, "ubicacion": " / ".join(ubic[k] for k in sorted(ubic))}
                i += 1
                continue
        if actual:
            arts[actual]["lineas"].append(l)
        i += 1
    return arts, orden, trans


MESES = {m: f"{i:02d}" for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}


def ultima_reforma(texto: str):
    """(fecha, origen). Primero la línea «Última reforma DOF» del encabezado; si no hay, la fecha más reciente de una reforma, adición o
    derogación citada en el texto (no cuenta una fecha de acuerdo o de cuotas)."""
    m = re.search(r"[ÚU]ltima [Rr]eforma(?: publicada)?\s+DOF\s+(\d{2})-(\d{2})-(\d{4})", texto)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}", "encabezado del PDF"
    m = re.search(r"[ÚU]ltima reforma publicada en la\s+G\.?\s*O\.?\s*(?:C\.?\s*D\.?\s*M\.?\s*X\.?)?\s+el\s+(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})", texto[:3000], re.I)
    if m and m.group(2).lower() in MESES:
        return f"{m.group(3)}-{MESES[m.group(2).lower()]}-{int(m.group(1)):02d}", "encabezado del PDF (Gaceta Oficial)"
    m = re.search(r"[ÚU]LTIMA REFORMA PUBLICADA EN (?:LA|EL)\s+[^:]{3,80}:\s+(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚ]+)\s+DE\s+(\d{4})", texto[:3000])
    if m and m.group(2).lower() in MESES:  # texto del buscador de la SCJN: «ÚLTIMA REFORMA PUBLICADA EN LA GACETA DEL GOBIERNO: 1 DE OCTUBRE DE 2026.»
        return f"{m.group(3)}-{MESES[m.group(2).lower()]}-{int(m.group(1)):02d}", "encabezado del texto (buscador de legislación de la SCJN)"
    m = re.search(r"[ÚU]ltima [Rr]eforma\s+(?:P\.?\s*O\.?\s*E\.?\s+)?(?:No\.\s*)?(\d{4})\.(\d{2})\.(\d{2})", texto[:3000])
    if m:  # Chihuahua: «Última Reforma POE 2025.12.24/No. 103»
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}", "encabezado del PDF (Periódico Oficial del Estado)"
    fechas = []
    for linea in texto.splitlines():
        if re.search(r"reformad|adicionad|derogad|Reforma DOF|Fe de erratas", linea, re.I) and not re.search(r"Acuerdo", linea):
            fechas += [f"{y}-{mo}-{d}" for d, mo, y in re.findall(r"DOF\s+(\d{2})-(\d{2})-(\d{4})", linea)]
    return (max(fechas), "fecha más reciente citada en el texto (el PDF no trae encabezado de última reforma)") if fechas else (None, "sin dato")


def procesa(clave: str, pdf: Path, url: str, out_raiz: Path, nombre: str | None = None, datos: dict | None = None) -> dict:
    # `datos` (ámbito, entidad, materia, emisor, diario) no se llama meta: dentro del ciclo de artículos `meta` es el encabezado de cada uno
    datos = datos or {}
    nombre = nombre or LEYES[clave][1]
    emisor, diario = datos.get("emisor", "Cámara de Diputados"), datos.get("diario", "DOF")
    art = "el " if diario == "DOF" else ""
    with tempfile.TemporaryDirectory() as td:
        txt = Path(td) / "ley.txt"
        fuente_pdf = pdf
        if pdf.suffix.lower() == ".docx":  # el buscador de la SCJN entrega Word: se pasa a PDF y se lee igual que los demás
            subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", td, str(pdf)], check=True, capture_output=True)
            fuente_pdf = Path(td) / (pdf.stem + ".pdf")
        subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(fuente_pdf), str(txt)], check=True)
        texto = txt.read_text(encoding="utf-8", errors="replace")
    arts, orden, trans = extrae(texto)
    if len(orden) < 10:
        sys.exit(f"{clave}: solo encontré {len(orden)} artículos; el formato del PDF cambió, revisa el extractor")
    # auditoría integrada: cada línea que parece encabezado («Artículo N…») debe haberse leído como artículo
    lineas = limpia_pagina(texto.splitlines())
    fin = next((i for i, l in enumerate(lineas) if TRANSITORIOS.match(l)), len(lineas))
    leidos = {arts[a]["cabecera"] for a in orden}
    sin_leer = [l.strip()[:60] for l in lineas[:fin] if INICIO.match(l) and not encabezado(l) and not NO_ENCABEZADO.match(l) and l not in leidos]
    if sin_leer:
        sys.exit(f"{clave}: {len(sin_leer)} encabezados no se leyeron como artículo (ej.: {sin_leer[:3]}); revisa el extractor")
    dest = out_raiz / clave
    (dest / "articulos").mkdir(parents=True, exist_ok=True)
    for viejo in (dest / "articulos").glob("art-*.md"):
        viejo.unlink()
    reforma, origen_reforma = ultima_reforma(texto)
    if not reforma and datos.get("ultima_reforma"):  # p. ej. una ley de ingresos sin reformas: la fecha de la ficha de la SCJN
        reforma, origen_reforma = datos["ultima_reforma"], "ficha del ordenamiento («Última actualización» del buscador de legislación de la SCJN)"
    previo = {}
    if (dest / "manifiesto.json").exists():  # el cotejo con el DOF lo hace una persona: regenerar no lo borra
        previo = json.loads((dest / "manifiesto.json").read_text(encoding="utf-8")).get("cotejado_dof", {})
    cotejo = {"ley_completa": previo.get("ley_completa"), "articulos": previo.get("articulos", {})}
    advertencias = []
    if (dest / "manifiesto.json").exists():  # advertencias puestas por una persona (p. ej. «el DOF publicó una reforma que este texto no trae»)
        advertencias = json.loads((dest / "manifiesto.json").read_text(encoding="utf-8")).get("advertencias", [])
    indice = {}
    for aid in orden:
        a = arts[aid]
        cuerpo = reflow(a["lineas"])
        cab = f"# {clave} · Artículo {aid.upper() if '-' in aid else aid}\n\n"
        c = cotejo["articulos"].get(aid) or cotejo["ley_completa"]
        meta = [f"Ley: {nombre} ({clave})",
                f"Texto según: {emisor}, última reforma {diario} {reforma or 'sin dato'} · {url}",
                f"Cotejado con {art}{diario}: " + (f"sí, {c['fecha']} ({c['decreto']})" if c else "NO (no se firma ningún parámetro que cite este artículo)")]
        if a["ubicacion"]:
            meta.insert(1, f"Ubicación: {a['ubicacion']}")
        cab += "\n".join(meta) + "\n\n"
        md = cab + cuerpo.rstrip() + "\n"
        f = dest / "articulos" / nombre_archivo(aid)
        f.write_text(md, encoding="utf-8", newline="\n")
        indice[aid] = {"archivo": f"articulos/{f.name}", "sha256": sha(cuerpo.encode()), "ubicacion": a["ubicacion"],
                       "derogado": bool(re.search(r"\bSe deroga\b", cuerpo[:400])) or bool(re.search(r"^\s*ART[ÍI]CULO\s[^\n(]{0,30}\(\s*DEROGAD", cuerpo[:120], re.I))}
    (dest / "transitorios.md").write_text(f"# {clave} · Transitorios\n\n" + reflow(trans).rstrip() + "\n", encoding="utf-8", newline="\n")
    (dest / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    man = {"clave": clave, "nombre": nombre, "url": url, "fuente": f"{emisor} (texto vigente); cotejar contra {art}{diario}",
           "ultima_reforma_segun_pdf": reforma, "ultima_reforma_origen": origen_reforma, "descargado": dt.date.today().isoformat(),
           "sha256_pdf": sha(pdf.read_bytes()), "sha256_texto": sha("".join(indice[a]["sha256"] for a in orden).encode()),
           "cotejado_dof": cotejo, "advertencias": advertencias, "articulos": len(orden), "derogados": sum(1 for a in indice.values() if a["derogado"])}
    man.update({k: datos[k] for k in ("ambito", "entidad", "materia", "emisor", "diario") if k in datos})
    if pdf.suffix.lower() == ".docx":
        man["formato_original"] = "docx"
        man["nota_huella"] = ("El buscador de la SCJN genera el Word en cada descarga: sha256_pdf (huella del Word) cambia aunque el texto "
                              "no cambie. La huella que cuenta para saber si la ley cambió es sha256_texto.")
    (dest / "manifiesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return man


def baja(url: str, destino: Path):
    req = urllib.request.Request(url, headers={"User-Agent": "timbra-reglas/0.1 (biblioteca de leyes)"})
    with urllib.request.urlopen(req, timeout=180) as r:
        destino.write_bytes(r.read())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clave", nargs="?")
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--todas", action="store_true")
    ap.add_argument("--out", type=Path, default=RAIZ / "fuentes" / "leyes")
    ap.add_argument("--url", help="URL oficial de la ley (obligatoria si no está en el catálogo federal)")
    ap.add_argument("--nombre", help="nombre oficial de la ley (ley fuera del catálogo federal)")
    ap.add_argument("--ambito", choices=sorted(va.AMBITOS))
    ap.add_argument("--entidad", help="clave ISO de la entidad (fuentes/entidades.yaml), por ejemplo QUE")
    ap.add_argument("--materia", choices=sorted(va.MATERIAS))
    ap.add_argument("--emisor", help="quién publica el texto (congreso o periódico oficial del estado)")
    ap.add_argument("--ultima-reforma", help="AAAA-MM-DD; solo se usa si el texto no trae su última reforma (p. ej. la «Última actualización» de la ficha de la SCJN)")
    ap.add_argument("--diario", default="Periódico Oficial", help="diario donde se publican sus reformas (defecto en leyes fuera del catálogo)")
    a = ap.parse_args()
    if a.todas:
        claves = sorted(LEYES)
    elif a.clave:
        claves = [a.clave]
    else:
        ap.error("indica una clave o --todas")
    for c in claves:
        if c in LEYES:
            url, nombre, meta = BASE_URL.format(ruta=LEYES[c][0]), None, {"materia": LEYES[c][2]}
        else:  # ley estatal o municipal: se registra con su URL oficial y sus datos
            if not (a.url and a.nombre and a.ambito in ("estatal", "municipal") and a.entidad and a.materia and a.emisor):
                ap.error(f"{c} no está en el catálogo federal: da --url, --nombre, --ambito (estatal o municipal), --entidad, --materia y --emisor")
            entidades = va.carga_entidades()
            if a.entidad not in entidades:
                ap.error(f"entidad {a.entidad!r} no válida; usa una clave de fuentes/entidades.yaml")
            if not re.fullmatch(rf"{a.entidad}-[A-Z0-9]+(-[A-Z0-9]+)*", c):
                ap.error(f"la clave de una ley de {a.entidad} debe ser {a.entidad}-<SIGLAS> (por ejemplo {a.entidad}-XXXX)")
            if not va.dominio_oficial(a.url):
                ap.error(f"{a.url} no es de un dominio oficial (fuentes/dominios_oficiales.yaml): solo fuente primaria")
            url, nombre = a.url, a.nombre
            meta = {"ambito": a.ambito, "entidad": a.entidad, "materia": a.materia, "emisor": a.emisor, "diario": a.diario}
            if a.ultima_reforma:
                meta["ultima_reforma"] = a.ultima_reforma
        with tempfile.TemporaryDirectory() as td:
            pdf = a.pdf if (a.pdf and not a.todas) else Path(td) / f"{c}.pdf"
            if not (a.pdf and not a.todas):
                baja(url, pdf)
            m = procesa(c, pdf, url, a.out, nombre, meta)
        print(f"{c}: {m['articulos']} artículos ({m['derogados']} derogados), última reforma según el PDF: {m['ultima_reforma_segun_pdf']}")


if __name__ == "__main__":
    main()
