"""Fase 7 del plan de 8 fases: el sitio trae el texto de cada artículo, cargado bajo demanda."""
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "sitio"))
import construir  # noqa: E402


def test_cada_ley_del_sitio_sale_con_sus_articulos(tmp_path):
    subprocess.run([sys.executable, str(RAIZ / "sitio" / "construir.py"), "--out", str(tmp_path)], check=True, capture_output=True)
    datos, _ = construir.armar()
    for ley in datos["leyes"]:
        arts = json.loads((tmp_path / "leyes" / f"{ley['c']}.json").read_text(encoding="utf-8"))
        assert len(arts) == int(ley["t"]), ley["c"]
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "__" not in html.split("<script>")[0], "quedó un marcador sin reemplazar"


def test_el_texto_del_articulo_va_sin_la_cabecera():
    arts = {a["a"]: a for a in construir.articulos("LGSM")}
    assert arts["20"]["x"].startswith("Artículo 20.-") and "cinco por ciento" in arts["20"]["x"]
    assert "Cotejado con el DOF" not in arts["20"]["x"]
