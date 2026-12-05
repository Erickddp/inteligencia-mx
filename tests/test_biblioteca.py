"""La biblioteca de leyes es parte de la base: cada ley con manifiesto, índice y un archivo por artículo."""
import hashlib
import importlib.util
import json

import pytest

from conftest import RAIZ

LEYES = RAIZ / "fuentes" / "leyes"
CLAVES = ["LISR", "LIVA", "LFPIORPI", "LSS", "LINFONAVIT", "LFT", "CFF", "RLISR", "RLIVA",
          "LIEPS", "RLIEPS", "RCFF", "RLFPIORPI", "LIF2026", "LA", "LFD", "LISH", "LFISAN", "LCF", "LMV"]
CLAVE = {"LISR": ["96", "106", "151", "152"], "LIVA": ["1", "1-a", "5", "32"], "LFPIORPI": ["17"], "LSS": ["27", "28"], "LINFONAVIT": ["29"],
         "LFT": ["76", "80", "87", "117", "162", "353-ñ"], "CFF": ["17-a", "20", "21", "29", "29-a", "80"], "RLISR": ["1", "174"], "RLIVA": ["1"],
         "LIEPS": ["2", "8"], "RLIEPS": ["1"], "RCFF": ["1", "39"], "RLFPIORPI": ["1"], "LIF2026": ["1", "25"], "LA": ["1", "56", "64"],
         "LFD": ["1"], "LISH": ["1"], "LFISAN": ["1"], "LCF": ["1", "2"], "LMV": ["1"]}


def carga(c):
    d = LEYES / c
    return json.loads((d / "manifiesto.json").read_text(encoding="utf-8")), json.loads((d / "indice.json").read_text(encoding="utf-8")), d


@pytest.mark.parametrize("c", CLAVES)
def test_ley_completa(c):
    man, idx, d = carga(c)
    assert man["clave"] == c and man["url"].startswith("https://www.diputados.gob.mx/")
    assert len(man["sha256_pdf"]) == 64 and ("ultima_reforma_segun_pdf" in man)
    assert man["articulos"] == len(idx) >= 14
    assert (d / "transitorios.md").is_file()
    # sin huecos en la numeración base
    nums = sorted({int(k.split("-")[0]) for k in idx})
    assert nums == list(range(1, nums[-1] + 1))


@pytest.mark.parametrize("c", CLAVES)
def test_indice_coincide_con_los_archivos(c):
    man, idx, d = carga(c)
    archivos = sorted(p.name for p in (d / "articulos").glob("art-*.md"))
    assert archivos == sorted(v["archivo"].split("/")[-1] for v in idx.values())
    junto = ""
    for aid, v in idx.items():
        texto = (d / v["archivo"]).read_text(encoding="utf-8")
        assert texto.startswith(f"# {c} · Artículo")
        cuerpo = texto.split("\n\n", 2)[-1]
        assert "Cámara de Diputados" not in cuerpo[:50]
        junto += v["sha256"]
    assert hashlib.sha256(junto.encode()).hexdigest() == man["sha256_texto"]


@pytest.mark.parametrize("c", CLAVES)
def test_articulos_clave_existen_y_no_estan_vacios(c):
    _, idx, d = carga(c)
    for a in CLAVE[c]:
        assert a in idx, f"{c} art. {a}"
        assert len((d / idx[a]["archivo"]).read_text(encoding="utf-8")) > 300


def test_sin_basura_de_encabezado_de_pagina():
    for c in CLAVES:
        _, idx, d = carga(c)
        for v in idx.values():
            t = (d / v["archivo"]).read_text(encoding="utf-8")
            assert "Secretaría de Servicios Parlamentarios" not in t
            assert "CÁMARA DE DIPUTADOS DEL H. CONGRESO" not in t


def test_citas_de_la_base_a_leyes_incluidas_resuelven():
    spec = importlib.util.spec_from_file_location("citas", RAIZ / "scripts" / "citas_fuentes.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    import sys
    sys.argv = ["citas_fuentes.py", "--estricto"]
    m.main()  # lanza SystemExit(1) si una cita de una ley incluida no existe


def test_evidencia_conserva_sus_huellas():
    """La evidencia (datos crudos de Banxico) se guarda byte por byte: si Git le cambia los saltos de línea, la huella no cuadra."""
    carpetas = [d for d in (LEYES.parent / "evidencia").iterdir() if (d / "SHA256SUMS").exists()]
    assert len(carpetas) >= 2
    for d in carpetas:
        for linea in (d / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            h, nombre = linea.split(None, 1)
            assert hashlib.sha256((d / nombre.strip().lstrip("*")).read_bytes()).hexdigest() == h, f"{d.name}/{nombre}"


def test_la_ley_aduanera_ya_trae_la_reforma_del_23_oct_2026():
    """El DOF reformó la Ley Aduanera el 23-oct-2026; el texto se regeneró el 4-dic-2026 y la advertencia pasó a resueltas."""
    man = json.loads((LEYES / "LA" / "manifiesto.json").read_text(encoding="utf-8"))
    assert man["ultima_reforma_segun_pdf"] >= "2026-10-23"
    assert not any("5802077" in a["fuente"] for a in man["advertencias"])
    assert any("5802077" in a["fuente"] for a in man["advertencias_resueltas"])


def test_cada_ley_federal_del_catalogo_trae_su_materia():
    """Fase 1 del plan de 8 fases: sin materia el sitio no puede agrupar por área (fiscal, aduanera, civil, contable)."""
    import sys
    sys.path.insert(0, str(LEYES.parent.parent / "scripts"))
    import extraer_ley
    import validar_aportacion as va
    for clave, (_, _, materia) in extraer_ley.LEYES.items():
        assert materia in va.MATERIAS, clave
        man = json.loads((LEYES / clave / "manifiesto.json").read_text(encoding="utf-8"))
        assert man.get("materia") == materia, clave


def test_la_tarifa_de_la_ligie_se_lee_y_lo_dudoso_queda_aparte():
    import csv
    man = json.loads((LEYES / "LIGIE" / "manifiesto.json").read_text(encoding="utf-8"))
    t = man["tarifa"]
    assert t["capitulos"] >= 90 and t["fracciones_leidas"] > 5000
    filas = list(csv.DictReader(open(LEYES / "LIGIE" / "tarifa.csv", encoding="utf-8")))
    assert len(filas) == t["fracciones_leidas"]
    assert all(len(f["fraccion"]) == 10 for f in filas)
    assert {f["fraccion"]: f["importacion"] for f in filas}["0101.29.99"] == "20"


def test_las_nif_apuntan_a_articulos_que_existen():
    """`obliga` en fuentes/nif/indice.yaml liga la NIF con el artículo que obliga a presentarla: el artículo debe estar en la biblioteca."""
    import yaml
    nif = yaml.safe_load((LEYES.parent / "nif" / "indice.yaml").read_text(encoding="utf-8"))["nif"]
    con = [n for n in nif if n.get("obliga")]
    assert len(con) >= 5
    for n in con:
        for c in n["obliga"]:
            idx = json.loads((LEYES / c["ley"] / "indice.json").read_text(encoding="utf-8"))
            assert c["articulo"] in idx, (n["id"], c)


ESTATALES_SCJN = {"MEX-CF": ["56", "57"], "MEX-CC": ["1.5-bis", "4.189", "7.364", "7.551"], "MEX-CPC": ["5.3-bis"], "MEX-CPA": ["1"],
                  "MEX-LI": ["1"], "MEX-LIM": ["1"], "QUE-LH": ["70", "72"], "QUE-CF": ["1"], "QUE-LHM": ["1"], "QUE-CC": ["724", "2009"],
                  "QUE-CPC": ["1"], "QUE-LPA": ["1"], "QUE-LI": ["1"], "CMX-CF": ["158", "449-1", "449-34"], "CMX-LI": ["1"],
                  "CMX-LPA": ["14-bis"], "CMX-LJA": ["1"]}


@pytest.mark.parametrize("c", sorted(ESTATALES_SCJN))
def test_leyes_estatales_del_buscador_de_la_scjn(c):
    """Edomex, Querétaro y CDMX: texto del buscador de legislación de la SCJN, con su entidad, su ficha y sus artículos clave."""
    man, idx, d = carga(c)
    assert man["url"].startswith("https://legislacion.scjn.gob.mx/Buscador/Paginas/wfOrdenamientoDetalle.aspx?q=")
    assert man["ambito"] == "estatal" and man["entidad"] == c.split("-")[0] and man["materia"]
    assert man["articulos"] == len(idx)
    for a in ESTATALES_SCJN[c]:
        assert a in idx, f"{c} art. {a}"
        texto = (d / idx[a]["archivo"]).read_text(encoding="utf-8")
        assert texto.startswith(f"# {c} · Artículo") and len(texto) > 300
        assert not __import__("re").search(r"\d{2}/\d{2}/\d{4} \d{1,2}:\d{2} [ap]\. m\.", texto), "pie de página de la SCJN"


def test_extractor_formas_de_la_scjn_y_de_los_codigos_estatales():
    import sys
    sys.path.insert(0, str(LEYES.parent.parent / "scripts"))
    import extraer_ley as el
    assert el.encabezado("Artículo 1.5 Bis.- La nulidad") == "1.5-bis"           # Edomex: libro.artículo
    assert el.encabezado("Artículo 4. 189.- (DEROGADO") == "4.189"               # espacio después del punto
    assert el.encabezado("Artículo. 724. Los bienes") == "724"                    # errata «Artículo.»
    assert el.encabezado("Artículo 69 S Ter.- Este") == "69-s-ter"
    assert el.encabezado("Artículo 2. Para efectos") == "2"                       # el punto final no es libro.artículo
    assert el.encabezado("Artículo 16 Constitucional") is None                    # cita
    assert el.encabezado("Artículo 7.1144 Ter;") is None                         # cita en una lista
    assert el.sin_puntuacion("Artículo 2009 Cuando el adquirente", "2008") == "2009"
    assert el.sin_puntuacion("Artículo 2015 Cuando el adquirente", "2008") is None   # no sigue en número: es texto
    assert el.nombre_archivo("7.1144-ter") == "art-0007.1144-ter.md"
    previo = ["Artículo 1.- Texto.", "", "(REFORMADO, G.G. 31 DE", "DICIEMBRE DE 2001)", ""]
    assert el.nota_previa(previo) == ["(REFORMADO, G.G. 31 DE", "DICIEMBRE DE 2001)", ""] and previo == ["Artículo 1.- Texto.", ""]
    assert el.reflow(["(REFORMADO, G.G. 31 DE", "DICIEMBRE DE 2001)", "Artículo 2.- Los actos"]) == \
        "_(REFORMADO, G.G. 31 DE DICIEMBRE DE 2001)_\n\nArtículo 2.- Los actos"


def test_tmec_tratado_completo_y_listas_mexico_estados_unidos():
    """T-MEC: 34 capítulos sin huecos de numeración, anexos (con las listas de reservas de México y EE. UU.) y el Anexo 2-B leído."""
    import csv
    man, idx, d = carga("TMEC")
    assert man["url"].startswith("https://www.gob.mx/") and man["tipo"] == "tratado" and man["materia"] == "comercio_exterior"
    assert len(man["capitulos"]) == 34 and man["articulos"] == len(idx) >= 550
    for cap in range(1, 35):
        ns = sorted(int(k.split(".")[1]) for k in idx if int(k.split(".")[0]) == cap)
        assert ns == list(range(1, ns[-1] + 1)), f"capítulo {cap}"
    for a, t in {"4.5": "Valor de Contenido Regional", "4.12": "De Minimis", "5.8": "Requisitos para Conservar Registros",
                 "7.8": "Envíos de Entrega Rápida", "34.7": "Revisión y Extensión del Plazo"}.items():
        assert idx[a]["titulo"].startswith(t[:15]), a
    texto = (d / idx["7.8"]["archivo"]).read_text(encoding="utf-8")
    assert "$117 dólares" in texto and "$800 dólares" in texto
    for x in ("4-B", "2-B", "2-C", "31-A", "I-mexico", "I-estados-unidos", "II-mexico", "II-estados-unidos"):
        assert (d / man["anexos"][x]["archivo"]).is_file(), x
    assert "Apéndice" in (d / man["anexos"]["4-B"]["archivo"]).read_text(encoding="utf-8")  # reglas automotrices
    assert "Lighthizer" in (d / "acuerdos_paralelos.md").read_text(encoding="utf-8")
    mx = list(csv.DictReader(open(d / "listas" / "mexico.csv", encoding="utf-8")))
    us = list(csv.DictReader(open(d / "listas" / "estados_unidos.csv", encoding="utf-8")))
    assert len(mx) > 12000 and len(us) > 11000
    assert {f["categoria_estados_unidos"] for f in mx} == {"0"} and {f["categoria_mexico"] for f in us} == {"0"}
    assert {f["fraccion_tigie_2018"]: f["categoria_canada"] for f in mx}["0105.94.01"] == "*"


def test_extractor_del_tratado():
    import sys
    sys.path.insert(0, str(LEYES.parent.parent / "scripts"))
    import extraer_tratado as et
    for l, esperado in [("                         Artículo 4.5: Valor de Contenido Regional", ("4", "5")),
                        ("                           Artículo19.12: Ubicación de las Instalaciones Informáticas", ("19", "12")),
                        ("                           Artículo. 20.81: Procedimientos y Recursos", ("20", "81")),
                        ("                         Artículo 1.4 Personas que Ejercen Facultades Gubernamentales", ("1", "4"))]:
        m = et.ARTICULO.match(l)
        assert m and (m.group(1) or m.group(4), m.group(2) or m.group(5)) == esperado, l
    assert et.ARTICULO.match("           información que se requiera conforme al Artículo 1.4(a) del") is None
    assert et.texto(["1.      Cada Parte", "dispondrá que", "", "(a) uno;", "(b) dos."]) == "1. Cada Parte dispondrá que\n\n(a) uno;\n\n(b) dos."
