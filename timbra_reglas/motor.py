#!/usr/bin/env python3
"""Motor de la base de reglas fiscales de Timbra (v0.4.1).

Uso (también: timbra-reglas <comando> o python -m timbra_reglas <comando>):
  python motor.py probar                                  corre los casos de reglas.yaml
  python motor.py valor UMA_MENSUAL 2026-03-15            valor + estado (vigente / arrastrado / por_confirmar / sin firma)
  python motor.py impacto IVA_TASA_GENERAL                qué parámetros y reglas dependen de él
  python motor.py vigencias 2027-01-01                    qué vence, qué se arrastra y qué revisar
  python motor.py simular IVA_TASA_GENERAL=10 2027-01-01  "¿y si el IVA baja a 10%?"
  python motor.py exportar 2026-01 2026-12                JSON mes por mes con valor, fuente, firma y estado

Requisito: PyYAML. Todo importe y tasa es Decimal; nunca float.
"""
import ast
import calendar
import json
import os
import sys
import datetime as dt
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

import yaml

AQUI = Path(__file__).parent


def dir_base() -> Path:
    """Carpeta con parametros.yaml y reglas.yaml: TIMBRA_REGLAS_BASE, junto al motor (paquete plano de un
    release), ./base (instalado con pip) o ../base (repo clonado)."""
    env = os.environ.get("TIMBRA_REGLAS_BASE")
    candidatas = ([Path(env)] if env else []) + [AQUI, AQUI / "base", AQUI.parent / "base"]
    for c in candidatas:
        if (c / "parametros.yaml").is_file() and (c / "reglas.yaml").is_file():
            return c
    raise FileNotFoundError("No encontré parametros.yaml y reglas.yaml: " + ", ".join(str(c) for c in candidatas))
VERSION_MOTOR = "0.10.0"

# Estados de un tramo. Los NO_APLICABLES nunca se usan salvo en simulación.
ESTADOS_APLICABLES = {"vigente", "por_confirmar"}
ESTADOS_NO_APLICABLES = {"propuesta", "aprobado_congreso_pendiente_dof"}
ESTADOS_VALIDOS = ESTADOS_APLICABLES | ESTADOS_NO_APLICABLES


class SinValor(Exception):
    """No hay valor vigente (o solo hay propuesta) para esa fecha: la app debe AVISAR, no inventar."""


def red(x, n=2):
    return x.quantize(D(1).scaleb(-n), rounding=ROUND_HALF_UP)


class Base:
    def __init__(self, propuestas=False, simular=None, base_dir=None):
        base = Path(base_dir) if base_dir else dir_base()
        self.p = yaml.safe_load((base / "parametros.yaml").read_text(encoding="utf-8"))["parametros"]
        self.r = yaml.safe_load((base / "reglas.yaml").read_text(encoding="utf-8"))["reglas"]
        self.propuestas = propuestas
        self.simular = {k: D(v) for k, v in (simular or {}).items()}
        self.validar()

    # ---------- integridad (esto debe correr en CI antes de desplegar) ----------
    def validar(self):
        e = []
        for pid, p in self.p.items():
            if "formula" in p:
                e += [f"{pid}: la fórmula usa {d}, que no existe" for d in self.dependencias(pid) if d not in self.p]
                continue
            vals = p.get("valores", [])
            e += [f"{pid} {v.get('desde')}: valor sin fuente" for v in vals if not v.get("fuente")]
            e += [f"{pid} {v.get('desde')}: estado desconocido '{v.get('estado')}'" for v in vals
                  if v.get("estado", "vigente") not in ESTADOS_VALIDOS]
            reales = sorted([v for v in vals if v.get("estado", "vigente") in ESTADOS_APLICABLES], key=lambda v: v["desde"])
            for a, b in zip(reales, reales[1:]):
                if a.get("hasta") is None or a["hasta"] >= b["desde"]:
                    e.append(f"{pid}: vigencias encimadas {a['desde']} / {b['desde']}")
                elif (dt.date.fromisoformat(b["desde"]) - dt.date.fromisoformat(a["hasta"])).days != 1:
                    e.append(f"{pid}: hueco entre {a['hasta']} y {b['desde']}")
            if p.get("tipo") in ("tabla", "tabla_por_mes") and p.get("columnas", [None, None])[:2] == ["limite_inferior", "limite_superior"]:
                for v in vals:
                    grupos = v["valor"].items() if p["tipo"] == "tabla_por_mes" else [("", v["valor"])]
                    for g, filas in grupos:
                        for f1, f2 in zip(filas, filas[1:]):
                            if D(f1[1]) + D("0.01") != D(f2[0]):
                                e.append(f"{pid} {v['desde']} {g}: renglones no contiguos {f1[1]} → {f2[0]}")
        ids = [r["id"] for r in self.r]
        e += [f"regla {i} repetida" for i in sorted({i for i in ids if ids.count(i) > 1})]
        for r in self.r:
            e += [f"{r['id']}: usa {pid}, que no existe" for pid in r.get("parametros", []) if pid not in self.p]
            if r.get("casos") and r.get("calculadora") not in CALC:
                e.append(f"{r['id']}: calculadora '{r.get('calculadora')}' no existe")
        if e:
            raise ValueError("Base inconsistente:\n  " + "\n  ".join(e))

    # ---------- resolución por fecha ----------
    def tramo(self, pid, fecha):
        ok = [v for v in self.p[pid].get("valores", [])
              if v["desde"] <= fecha and (v.get("hasta") is None or fecha <= v["hasta"])
              and (v.get("estado", "vigente") in ESTADOS_APLICABLES or self.propuestas)]
        if not ok:
            pend = [v for v in self.p[pid].get("valores", []) if v.get("estado") in ESTADOS_NO_APLICABLES
                    and v["desde"] <= fecha and (v.get("hasta") is None or fecha <= v["hasta"])]
            extra = f" (hay {pend[-1]['estado']}: {pend[-1]['valor']}; no se aplica sin DOF)" if pend else ""
            raise SinValor(f"{pid}: no hay valor vigente al {fecha}{extra}")
        return max(ok, key=lambda v: v["desde"])

    def detalle(self, pid, fecha):
        """Valor + todo lo que la pantalla necesita para decir si es firme o estimación."""
        p = self.p[pid]
        if pid in self.simular:
            return {"valor": self.simular[pid], "estado": "simulado", "fuente": "simulación", "validado": False}
        if "formula" in p:
            deps = {d: self.detalle(d, fecha) for d in self.dependencias(pid)}
            valor = red(self._eval(ast.parse(p["formula"], mode="eval").body, fecha), p.get("decimales", 2))
            estados = {x["estado"] for x in deps.values()}
            estado = next((s for s in ("simulado", "propuesta", "arrastrado", "por_confirmar") if s in estados), "vigente")
            return {"valor": valor, "estado": estado, "fuente": p.get("fuente"),
                    "validado": all(x["validado"] for x in deps.values()), "formula": p["formula"]}
        t = self.tramo(pid, fecha)
        v = t["valor"]
        conv = lambda fila: [None if c is None else (D(str(c)) if str(c).replace(".", "").isdigit() else c) for c in fila]
        if p["tipo"] == "tabla":
            v = [conv(fila) for fila in v]
        elif p["tipo"] == "tabla_por_mes":
            v = {str(k): [conv(fila) for fila in filas] for k, filas in v.items()}
        elif p["tipo"] not in ("texto", "lista", "tabla_por_mes"):
            v = D(str(v))
        estado = t.get("estado", "vigente")
        if estado in ESTADOS_APLICABLES and t.get("confirmado_hasta") and fecha > t["confirmado_hasta"]:
            estado = "arrastrado"
        firma = p.get("firma") or {}
        pend = [x for x in p.get("valores", []) if x.get("estado") in ESTADOS_NO_APLICABLES
                and x["desde"] <= fecha and (x.get("hasta") is None or fecha <= x["hasta"])]
        out = {"valor": v, "estado": estado, "fuente": t["fuente"], "validado": bool(firma.get("validado")),
               "desde": t["desde"], "hasta": t.get("hasta"), "confirmado_hasta": t.get("confirmado_hasta")}
        if pend and not self.propuestas:
            out["reforma_pendiente"] = {"valor": str(pend[-1]["valor"]), "estado": pend[-1]["estado"], "fuente": pend[-1]["fuente"]}
        return out

    def valor(self, pid, fecha):
        return self.detalle(pid, fecha)["valor"]

    def _eval(self, n, fecha):
        if isinstance(n, ast.BinOp):
            a, b = self._eval(n.left, fecha), self._eval(n.right, fecha)
            ops = {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b, ast.Div: lambda: a / b}
            if type(n.op) in ops:
                return ops[type(n.op)]()
        if isinstance(n, ast.Constant):
            return D(str(n.value))
        if isinstance(n, ast.Name):
            return self.valor(n.id, fecha)
        raise ValueError(f"Fórmula no permitida: {ast.dump(n)}")

    # ---------- conexiones ----------
    def dependencias(self, pid):
        f = self.p[pid].get("formula")
        return {n.id for n in ast.walk(ast.parse(f, mode="eval")) if isinstance(n, ast.Name)} if f else set()

    def impacto(self, pid):
        afectados, cola = set(), [pid]
        while cola:
            x = cola.pop()
            for otro in self.p:
                if x in self.dependencias(otro) and otro not in afectados:
                    afectados.add(otro)
                    cola.append(otro)
        todos = afectados | {pid}
        reglas = [f"{r['id']} {r['nombre']}" for r in self.r if todos & set(r.get("parametros", []))]
        return sorted(afectados), reglas


# ---------- calculadoras (una por regla con número) ----------
def isr_tarifa(base, tabla):
    for li, _ls, cuota, pct in reversed(tabla):
        if base >= li:
            return red(cuota + (base - li) * pct / 100)
    return D("0.00")


def calc_isr_art96_mensual(b, f, base):
    return isr_tarifa(D(base), b.valor("ISR_TARIFA_MENSUAL", f))


def tabla_106(b, f, meses):
    """Art. 106 con las tablas OFICIALES del Anexo 8: enero = mensual, feb-nov = acumulada, diciembre = anual."""
    m = int(meses)
    if m == 1:
        return b.valor("ISR_TARIFA_MENSUAL", f)
    if m == 12:
        return b.valor("ISR_TARIFA_ANUAL", f)
    return b.valor("ISR_TARIFA_ACUMULADA_106", f)[f"{m:02d}"]


def calc_isr_art96_acumulada(b, f, base, meses):
    return isr_tarifa(D(base), tabla_106(b, f, meses))


def calc_tarifa_periodica_es_diaria_por_dias(b, f, tabla, dias):
    """Así arma el SAT las tarifas de 7, 10 y 15 días: límites y cuotas = tarifa diaria × días.
    Por eso sus cuotas NO encadenan al centavo; la prueba correcta es esta, no el encadenamiento."""
    diaria, otra = b.valor("ISR_TARIFA_DIARIA", f), b.valor(tabla, f)
    n = D(dias)
    for (li, ls, c, p), (li2, ls2, c2, p2) in zip(diaria, otra):
        if (ls is None) != (ls2 is None) or (ls is not None and red(ls * n) != ls2) or red(c * n) != c2 or p != p2:
            return f"difiere en el renglón que inicia en {li2}"
    return "ok"


def calc_resico_pf_mensual(b, f, ingreso):
    ingreso = D(ingreso)
    for hasta, tasa in b.valor("RESICO_PF_TABLA", f):
        if ingreso <= hasta:
            return red(ingreso * tasa / 100)
    raise SinValor("Ingreso del mes rebasa la tabla de RESICO PF")


def calc_parametro(b, f, id):
    return b.valor(id, f)


def calc_tipo_cambio_dof_anterior(b, f, fix):
    """CFF 20: el tipo de cambio publicado en el DOF el día anterior a la operación. El DOF publica el FIX determinado el día hábil
    bancario previo, así que es el SEGUNDO FIX determinado antes de la fecha (entre `fix`: fecha_de_determinación -> valor).
    Sin dos FIX previos no hay valor: avisa, no inventa. Equivale a la serie Banxico SF60653 (evidencia: fuentes/evidencia/tc_cff20)."""
    previos = sorted(str(d) for d in fix if str(d) < f)
    if len(previos) < 2:
        raise SinValor(f"hacen falta dos FIX determinados antes de {f}")
    return D(str(fix[previos[-2]]))


def calc_estado_parametro(b, f, id):
    return b.detalle(id, f)["estado"]


def calc_retencion_iva(b, f, subtotal, parametro):
    return red(D(subtotal) * b.valor(parametro, f) / 100)


def calc_tope_deducciones_personales(b, f, ingreso_total):
    por_uma = red(b.valor("DED_PERS_VECES_UMA_ANUAL", f) * b.valor("UMA_ANUAL", f))
    por_pct = red(D(ingreso_total) * b.valor("DED_PERS_PCT_INGRESO", f) / 100)
    return min(por_uma, por_pct)


def calc_exento_veces_uma(b, f, parametro):
    return red(b.valor(parametro, f) * b.valor("UMA_DIARIA", f))


def calc_iva_mes(b, f, trasladado, retenido_a_mi, acreditable, saldo_favor_anterior, saldo_en_devolucion="0.00"):
    """LIVA arts. 5-D y 6: el saldo a favor se aplica en meses siguientes hasta agotarlo (no muere en diciembre).
    Lo que se pidió en devolución ya no se acredita: se resta del saldo disponible."""
    neto = D(trasladado) - D(retenido_a_mi) - D(acreditable)
    saldo = D(saldo_favor_anterior) - D(saldo_en_devolucion)
    if saldo < 0:
        raise ValueError("Se pidió en devolución más de lo que había a favor")
    if neto <= 0:
        return {"a_pagar": "0.00", "saldo_favor_remanente": str(red(saldo)), "saldo_favor_del_mes": str(red(-neto))}
    aplicado = min(neto, saldo)
    return {"a_pagar": str(red(neto - aplicado)), "saldo_favor_remanente": str(red(saldo - aplicado)),
            "saldo_favor_del_mes": "0.00"}


def calc_dias_extra_sexto_digito(b, f, rfc):
    """Decreto DOF 26-dic-2013 art. 5.1: se cuentan solo los dígitos del RFC; el sexto es el último de la fecha."""
    digitos = [c for c in rfc[:10] if c.isdigit()]
    if len(digitos) < 6:
        raise ValueError("RFC sin seis dígitos de fecha")
    tabla = {str(d): n for d, n in b.valor("DIAS_EXTRA_SEXTO_DIGITO", f)}
    return D(tabla[digitos[5]])


def calc_proporcion_iva(b, f, gravadas_16, gravadas_0, exentas, no_objeto, iva_indistinto):
    """LIVA art. 5 fr. V incisos c) y d): (16% + 0%) / (16% + 0% + exentas + no objeto computables), sin lo del art. 5-C."""
    num = D(gravadas_16) + D(gravadas_0)
    den = num + D(exentas) + D(no_objeto)
    if den == 0:
        raise ValueError("Sin actividades en el periodo")
    return red(D(iva_indistinto) * num / den)


def calc_iva_acreditable_destino(b, f, iva_gravadas="0", iva_exentas="0", iva_indistinto="0", iva_inversion_indistinta="0",
                                gravadas_16="0", gravadas_0="0", exentas="0", no_objeto="0"):
    """LIVA 5 fr. V: por destino del gasto. a) sólo gravadas (16 % o 0 %): 100 %; b) sólo exentas o no objeto (4-A): 0 %;
    c) indistinto: proporción del mes (gravadas 16 % + 0 %) / (todas, con las del 4-A); d-3) inversiones indistintas: misma
    proporción del mes (el ajuste del art. 5-A va aparte). Lo del art. 5-C no entra en los valores."""
    num = D(gravadas_16) + D(gravadas_0)
    den = num + D(exentas) + D(no_objeto)
    mixto = D(iva_indistinto) + D(iva_inversion_indistinta)
    if den == 0 and mixto != 0:
        raise SinValor("Hay IVA de uso indistinto pero no hay actos en el mes para calcular la proporción (LIVA 5 fr. V c)")
    prop = num / den if den else D(0)
    acred_mixto = red(mixto * prop)
    total = red(D(iva_gravadas)) + acred_mixto
    no_acred = red(D(iva_exentas)) + (red(mixto) - acred_mixto)
    return {"proporcion": str(red(prop, 4)), "acreditable_gravadas": str(red(D(iva_gravadas))),
            "acreditable_indistinto": str(acred_mixto), "acreditable": str(total), "no_acreditable": str(no_acred)}


def calc_actualizacion(b, f, monto, inpc_reciente, inpc_antiguo):
    """CFF 17-A: factor = INPC del mes anterior al más reciente / INPC del mes anterior al más antiguo; si < 1, es 1."""
    dec = int(b.valor("ACTUALIZACION_FACTOR_DECIMALES", f))
    factor = red(max(D(inpc_reciente) / D(inpc_antiguo), D(1)), dec)
    return {"factor": str(factor), "actualizacion": str(red(D(monto) * factor - D(monto)))}


def _mas_meses(fecha, n):
    y, m = fecha.year + (fecha.month - 1 + n) // 12, (fecha.month - 1 + n) % 12 + 1
    ultimo = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(y, m, min(fecha.day, ultimo))


def calc_recargos(b, f, monto_actualizado, vencimiento, pago):
    """CFF 21: por cada mes o fracción desde el vencimiento, con la tasa de mora vigente en cada mes."""
    v, p = dt.date.fromisoformat(vencimiento), dt.date.fromisoformat(pago)
    if p <= v:
        return {"meses": "0", "tasa_total": "0.00", "recargos": "0.00"}
    meses = (p.year - v.year) * 12 + p.month - v.month + (1 if p.day > v.day else 0)
    tasa = sum(b.valor("RECARGOS_MORA_MENSUAL", (_mas_meses(v, i) + dt.timedelta(days=1)).isoformat()) for i in range(meses))
    return {"meses": str(meses), "tasa_total": str(tasa), "recargos": str(red(D(monto_actualizado) * tasa / 100))}


def calc_ajuste_pesos(b, f, monto):
    """CFF 20: en el pago, de 1 a 50 centavos baja al peso; de 51 a 99 sube."""
    m = D(monto)
    entero, cent = divmod(m, 1)
    return str(entero + (1 if cent > D("0.50") else 0))


def calc_diot_renglon(b, f, **campos):
    """Arma un renglón de la DIOT con el orden oficial; regresa cuántos campos tiene (deben ser 54)."""
    layout = b.valor("DIOT_LAYOUT_2025", f)
    extra = set(campos) - set(layout)
    if extra:
        raise ValueError(f"Campos que no existen en el layout: {extra}")
    renglon = "|".join(str(campos.get(c, "")) for c in layout)
    return str(len(renglon.split("|")))


def tarifa_raw(base, tabla):
    for li, _ls, cuota, pct in reversed(tabla):
        if base >= li:
            return cuota + (base - li) * pct / 100
    return D(0)


def calc_isr_tarifa(b, f, tabla, base):
    """Cualquier tarifa del art. 96/152 por ID: ISR_TARIFA_MENSUAL, _QUINCENAL, _SEMANAL, _DECENAL, _DIARIA, _ANUAL."""
    return red(tarifa_raw(D(base), b.valor(tabla, f)))


def calc_isr_periodo_con_subsidio(b, f, tabla, base, dias):
    """Retención del periodo menos subsidio prorrateado (mensual / 30.4 × días) si el ingreso mensualizado no pasa el límite."""
    isr = red(tarifa_raw(D(base), b.valor(tabla, f)))
    mensualizado = D(base) / D(dias) * D("30.4")
    sub = D("0.00")
    if mensualizado <= b.valor("SUBSIDIO_EMPLEO_LIMITE_INGRESO", f):
        sub = red(b.valor("SUBSIDIO_EMPLEO_MENSUAL", f) / D("30.4") * D(dias))
    return {"isr": str(isr), "subsidio": str(sub), "retencion": str(max(isr - sub, D("0.00")))}


def calc_aguinaldo_monto(b, f, sd, ingreso, fin, dias_aguinaldo=None):
    """LFT 87: proporcional por días naturales desde max(ingreso, 1-ene), contando el día de ingreso."""
    fin_d = dt.date.fromisoformat(fin)
    ini = max(dt.date.fromisoformat(ingreso), dt.date(fin_d.year, 1, 1))
    dias_anio = 366 if (fin_d.year % 4 == 0 and (fin_d.year % 100 != 0 or fin_d.year % 400 == 0)) else 365
    dias_lab = (fin_d - ini).days + 1
    dag = D(dias_aguinaldo) if dias_aguinaldo is not None else b.valor("LFT_AGUINALDO_DIAS", f)
    return red(D(sd) * dag * D(dias_lab) / D(dias_anio)) if dias_lab < dias_anio else red(D(sd) * dag)


def calc_isr_aguinaldo(b, f, sd, aguinaldo):
    """LISR 93-XIV y 96; RLISR 174 (optativo). Sin redondeo intermedio; round2 al final."""
    ag = D(aguinaldo)
    exento = min(ag, b.valor("EXENTO_AGUINALDO_IMPORTE", f))
    grav = ag - exento
    tabla = b.valor("ISR_TARIFA_MENSUAL", f)
    sm = D(sd) * D("30.4")
    if grav == 0:
        return {"exento": str(red(exento)), "gravado": "0.00", "isr_174": "0.00", "isr_ordinario": "0.00"}
    ordinario = red(tarifa_raw(sm + grav, tabla) - tarifa_raw(sm, tabla))
    prop = grav / D(365) * D("30.4")
    tasa = (tarifa_raw(sm + prop, tabla) - tarifa_raw(sm, tabla)) / prop
    return {"exento": str(red(exento)), "gravado": str(red(grav)), "isr_174": str(red(grav * tasa)),
            "isr_ordinario": str(ordinario)}


def calc_isr_606(b, f, ingresos, predial="0.00", ciega=True, retencion_pm="0.00", trimestral=False):
    ing = D(ingresos)
    ded = red(ing * b.valor("ARREND_DEDUCCION_CIEGA_PCT", f) / 100) + D(predial) if ciega else D(predial)
    tabla = b.valor("ISR_TARIFA_TRIMESTRAL_ARRENDAMIENTO" if trimestral else "ISR_TARIFA_MENSUAL", f)
    isr = red(tarifa_raw(max(D(0), ing - ded), tabla))
    return str(max(D("0.00"), isr - D(retencion_pm)))


def calc_resico_pm_provisional(b, f, cobrado, pagado, ptu="0", perdidas="0", pagos_previos="0", retenciones="0"):
    base = max(D(0), D(cobrado) - D(pagado) - D(ptu) - D(perdidas))
    return str(max(D("0.00"), red(base * b.valor("ISR_PM_TASA", f) / 100) - D(pagos_previos) - D(retenciones)))


def calc_pm_coeficiente_provisional(b, f, cu, ingresos, mes, ptu="0", perdidas="0", pagos_previos="0", retenciones="0"):
    """LISR 14: UF = CU × ingresos − PTU/8 × (mes − 4) desde mayo − pérdidas."""
    m = int(mes)
    ptu_mes = red(D(ptu) / 8 * (m - 4)) if m >= 5 else D(0)
    uf = red(D(cu) * D(ingresos)) - ptu_mes - D(perdidas)
    isr = red(max(D(0), uf) * b.valor("ISR_PM_TASA", f) / 100)
    return str(max(D("0.00"), isr - D(pagos_previos) - D(retenciones)))


# Regímenes a los que el estímulo de ISR de frontera NO aplica: RESICO PF (LISR 113-I tercer párrafo; RMF 11.9.23).
FRONTERA_ISR_EXCLUIDOS = {"626_pf": "RESICO de personas físicas: LISR 113-I, tercer párrafo, y RMF 2026 regla 11.9.23"}


def calc_estimulo_frontera_isr(b, f, isr, proporcion_region, regimen=None):
    if regimen in FRONTERA_ISR_EXCLUIDOS:
        return "0.00"
    prop = D(proporcion_region)
    if prop * 100 < b.valor("FRONTERA_ISR_PROPORCION_MIN", f):
        return "0.00"
    return str(red(D(isr) * prop / b.valor("FRONTERA_ISR_DIVISOR", f)))


def calc_iva_frontera(b, f, base, region="norte"):
    """IVA de una operación en la región fronteriza: 8 % mientras el decreto esté vigente (al 31-dic-2026);
    sin decreto vigente, la tasa general con aviso. El régimen no cambia la tasa (RESICO PF sí puede aplicar el de IVA)."""
    pid = {"norte": "IVA_TASA_FRONTERA_NORTE", "sur": "IVA_TASA_FRONTERA_SUR"}[region]
    try:
        tasa, aviso = b.valor(pid, f), ""
    except SinValor:
        tasa = b.valor("IVA_TASA_GENERAL", f)
        aviso = f"Sin decreto de frontera {region} vigente a {f}: se cobra la tasa general. Revisar prórroga en el DOF."
    return {"tasa": str(tasa), "iva": str(red(D(base) * tasa / 100)), "aviso": aviso}


def calc_tope_donativos(b, f, base_anio_anterior):
    return str(red(D(base_anio_anterior) * b.valor("DONATIVOS_DEDUCIBLE_PCT", f) / 100))


def calc_retencion_plataforma(b, f, actividad, base, iva):
    tasas = {a: t for a, t in b.valor("PLATAFORMAS_ISR_TABLA", f)}
    pct_iva = D(100) if actividad == "sin_rfc" else b.valor("PLATAFORMAS_IVA_RET_PCT", f)
    return {"isr": str(red(D(base) * tasas[actividad] / 100)), "iva": str(red(D(iva) * pct_iva / 100))}


def _tasa_titulo_ii(b, f, tipo_bien):
    """Porciento máximo del título II: art. 34 (por bien), 35 (maquinaria por actividad) o 33 (diferidos)."""
    for pid in ("DEPRECIACION_TASAS_ART34", "DEPRECIACION_TASAS_ART35", "DEPRECIACION_TASAS_ART33"):
        tasas = {t: x for t, x in b.valor(pid, f)}
        if tipo_bien in tasas:
            return D(tasas[tipo_bien]), "LISR " + pid[-2:]
    raise SinValor(f"No hay porciento máximo para «{tipo_bien}» en los arts. 33, 34 ni 35")


def _tope_moi(b, f, tipo_bien, moi, avion_sin_concesion=False):
    """LISR 36: autos 175,000; eléctricos o híbridos eléctricos 250,000; aviones sin concesión 8,600,000."""
    if tipo_bien == "automoviles":
        return min(moi, b.valor("AUTO_TOPE_DEDUCCION", f))
    if tipo_bien == "automoviles_electricos_hibridos":
        return min(moi, b.valor("AUTO_TOPE_DEDUCCION_ELECTRICO", f))
    if tipo_bien == "aviones" and str(avion_sin_concesion).lower() in ("true", "si", "sí", "1"):
        return min(moi, b.valor("AVION_TOPE_DEDUCCION", f))
    return moi


def calc_depreciacion(b, f, moi, tipo_bien, meses, factor="1", avion_sin_concesion=False):
    tasa, _art = _tasa_titulo_ii(b, f, tipo_bien)
    moi = _tope_moi(b, f, tipo_bien, D(moi), avion_sin_concesion)
    return str(red(moi * tasa / 100 * D(meses) / 12 * max(D(factor), D(1))))


def calc_tasa_depreciacion(b, f, tipo_bien):
    """Porciento máximo y artículo del título II para una clave de bien, actividad o concepto."""
    tasa, art = _tasa_titulo_ii(b, f, tipo_bien)
    return {"tasa": str(tasa), "articulo": art}


# Claves del art. 209 que en el título II se llaman distinto. Las demás se llaman igual.
_RESICO_PM_A_TITULO_II = {"dados_troqueles_moldes_herramienta": "moldes_troqueles"}


def calc_inversion_resico_pm(b, f, monto, tipo_bien, inicio_uso, terreno="0", inversiones_ejercicio=None, mes=12):
    """LISR 209 (porcientos), 31 (meses completos de uso), 32 (el terreno no se demerita), 36 (tope de autos).
    Deducción acumulada del ejercicio de `f` hasta el mes `mes` (12 = anual; 1..11 = pago provisional, art. 211)."""
    moi = D(monto) - D(terreno)
    if moi <= 0:
        raise SinValor("Sin monto deducible: el terreno no se deduce como inversión (LISR 32), sólo la construcción")
    if D(inversiones_ejercicio if inversiones_ejercicio is not None else monto) > b.valor("RESICO_PM_INVERSIONES_TOPE", f):
        tasa, art = _tasa_titulo_ii(b, f, _RESICO_PM_A_TITULO_II.get(tipo_bien, tipo_bien))
        articulo = f"{art} (inversiones del ejercicio arriba del tope del art. 209)"
    else:
        # el art. 209 B-VI no separa autos eléctricos: van al 25 % de automóviles, con su tope del art. 36
        clave = "automoviles" if tipo_bien == "automoviles_electricos_hibridos" else tipo_bien
        tasas = {t: x for t, x in b.valor("RESICO_PM_INVERSIONES", f)}
        if clave not in tasas:
            raise SinValor(f"El art. 209 no trae porciento para «{tipo_bien}»")
        tasa, articulo = D(tasas[clave]), "LISR 209"
    moi = _tope_moi(b, f, tipo_bien, moi)
    anio, m, d = (int(x) for x in str(inicio_uso).split("-"))
    corte = f if isinstance(f, dt.date) else dt.date.fromisoformat(str(f))
    if anio > corte.year:
        raise SinValor("El bien empieza a usarse después del ejercicio: todavía no se deduce")
    primer_mes = 1 if anio < corte.year else (m if d == 1 else m + 1)  # mes completo de uso (art. 31)
    meses = max(0, int(mes) - primer_mes + 1)
    return {"articulo": articulo, "tasa": str(tasa), "monto_original": str(red(moi)), "meses": str(meses),
            "deduccion": str(red(moi * tasa / 100 * meses / 12))}


DI_EXCLUIDOS = {"mobiliario_equipo_oficina": "mobiliario y equipo de oficina", "automoviles": "automóviles de combustión interna",
               "aviones": "aviones que no son de aerofumigación"}


def calc_deduccion_inmediata(b, f, monto, tipo_bien, adquisicion, regimen="titulo_ii", constancia="si", nuevo="si"):
    """Plan México 2027-2030 (Decreto DOF 13-nov-2026, art. Segundo fr. I): deducción inmediata en el ejercicio de la inversión,
    sólo bienes nuevos, con constancia, de título II, RESICO PM o PF sección I. El excedente se deduce después (inciso d)."""
    d = _fecha(adquisicion)
    if not (dt.date(2027, 1, 1) <= d <= dt.date(2030, 9, 30)):
        raise SinValor("La deducción inmediata del Plan México sólo es para bienes adquiridos del 1-ene-2027 al 30-sep-2030")
    if regimen not in ("titulo_ii", "resico_pm", "pf_actividad_empresarial"):
        raise SinValor("La deducción inmediata del Plan México es sólo para personas morales del título II, RESICO PM y personas físicas de la sección I")
    if str(constancia).lower() not in ("si", "sí", "true", "1") or str(nuevo).lower() not in ("si", "sí", "true", "1"):
        raise SinValor("Requiere bien nuevo (primer uso en México) y constancia de cumplimiento del Comité de Evaluación")
    if tipo_bien in DI_EXCLUIDOS:
        raise SinValor(f"La deducción inmediata no aplica a {DI_EXCLUIDOS[tipo_bien]}")
    tasas = {t: x for t, x in b.valor("DEDUCCION_INMEDIATA_PLAN_MEXICO", d.isoformat())}
    if tipo_bien not in tasas:
        raise SinValor(f"«{tipo_bien}» no tiene porciento de deducción inmediata")
    moi = D(monto)
    ded = red(moi * D(tasas[tipo_bien]) / 100)
    return {"tasa": str(tasas[tipo_bien]), "deduccion_inmediata": str(ded), "excedente": str(red(moi) - ded)}


def _vacaciones(b, f, anio):
    """LFT 76: la tabla llega hasta su último renglón; después la ley sigue sumando 2 días por cada cinco años de servicio, sin tope."""
    tabla = b.valor("LFT_VACACIONES_TABLA", f)
    for hasta, dias in tabla:
        if D(anio) <= hasta:
            return dias
    ultimo_anio, ultimo_dias = tabla[-1]
    exceso = int(D(anio)) - int(ultimo_anio)
    quinquenios = -(-exceso // 5)  # techo de exceso / 5, con enteros
    return ultimo_dias + 2 * quinquenios


def calc_vacaciones_dias(b, f, anio_servicio):
    return str(_vacaciones(b, f, anio_servicio))


def calc_sbc(b, f, sd, anio_servicio, variables_diarias="0"):
    """LSS 27: SD × factor (4 decimales) + variables; tope 25 UMA."""
    vac = _vacaciones(b, f, anio_servicio)
    factor = red(1 + (b.valor("LFT_AGUINALDO_DIAS", f) + vac * b.valor("LFT_PRIMA_VACACIONAL_PCT", f) / 100) / 365, 4)
    return str(min(red(D(sd) * factor) + D(variables_diarias), b.valor("SBC_TOPE_IMPORTE", f)))


def _ceav_tasa(b, f, sbc):
    uma, sm = b.valor("UMA_DIARIA", f), b.valor("SM_GENERAL_DIARIO", f)
    veces = red(sbc / uma, 2)
    for hasta, tasa in b.valor("IMSS_CEAV_PATRON_TABLA", f):
        if hasta == "SM":
            if sbc <= sm:
                return tasa
            continue
        if hasta is None or veces <= hasta:
            return tasa


def calc_imss_cuotas(b, f, sbc, dias, prima_rt):
    """Cuotas del periodo; cada ramo se redondea por separado. Retiro, CEAV e Infonavit son bimestrales: aquí por días."""
    v = lambda k: b.valor(k, f)
    s = min(D(sbc), v("SBC_TOPE_IMPORTE"))
    d = D(dias)
    uma = v("UMA_DIARIA")
    exc = max(D(0), s - v("IMSS_EYM_EXCEDENTE_UMA") * uma) * d
    base = s * d
    pat = {
        "cuota_fija": red(uma * d * v("IMSS_EYM_CUOTA_FIJA_PATRON") / 100),
        "excedente": red(exc * v("IMSS_EYM_EXCEDENTE_PATRON") / 100),
        "prest_dinero": red(base * v("IMSS_PD_PATRON") / 100),
        "gmp": red(base * v("IMSS_GMP_PATRON") / 100),
        "invalidez_vida": red(base * v("IMSS_IV_PATRON") / 100),
        "guarderias": red(base * v("IMSS_GUARDERIAS_PATRON") / 100),
        "riesgo_trabajo": red(base * D(prima_rt) / 100),
        "retiro": red(base * v("IMSS_RETIRO_PATRON") / 100),
        "ceav": red(base * _ceav_tasa(b, f, s) / 100),
    }
    obr = {
        "excedente": red(exc * v("IMSS_EYM_EXCEDENTE_OBRERO") / 100),
        "prest_dinero": red(base * v("IMSS_PD_OBRERO") / 100),
        "gmp": red(base * v("IMSS_GMP_OBRERO") / 100),
        "invalidez_vida": red(base * v("IMSS_IV_OBRERO") / 100),
        "ceav": red(base * v("IMSS_CEAV_OBRERO") / 100),
    }
    return {"patron": str(sum(pat.values())), "obrero": str(sum(obr.values())),
            "infonavit": str(red(base * v("INFONAVIT_APORTACION_PATRON") / 100)), "ceav_patron": str(pat["ceav"])}


def calc_ptu_tope(b, f, salario_mensual, promedio_3_anios):
    return str(max(red(D(salario_mensual) * b.valor("PTU_TOPE_MESES_SALARIO", f)), red(D(promedio_3_anios))))


def calc_separacion_isr(b, f, sd, total, anios, meses_fraccion=0):
    """LISR 93-XIII y 96 último párrafo: gravado × (ISR del último sueldo mensual / ese sueldo)."""
    anios_ex = int(anios) + (1 if int(meses_fraccion) > 6 else 0)
    exento = min(D(total), b.valor("EXENTO_SEPARACION_IMPORTE_ANUAL", f) * anios_ex)
    grav = D(total) - exento
    sm = D(sd) * D("30.4")
    tasa = tarifa_raw(sm, b.valor("ISR_TARIFA_MENSUAL", f)) / sm
    return {"exento": str(red(exento)), "gravado": str(red(grav)), "isr": str(red(grav * tasa))}


def calc_isn(b, f, entidad, remuneraciones):
    tabla = {e: t for e, t, _c in b.valor("ISN_TASA_TABLA", f)}
    if entidad not in tabla:
        raise SinValor(f"ISN: entidad {entidad} sin tasa cargada")
    return str(red(isn_base(b, f, entidad, remuneraciones) * D(tabla[entidad]) / 100))


def isn_base(b, f, entidad, remuneraciones):
    """Base del ISN: las remuneraciones del mes menos la deducción a la base que dé la ley de la entidad
    (Querétaro: 8 veces la UMA mensual, Ley de Hacienda art. 72). Sin deducción cargada, la base son las remuneraciones."""
    try:
        deduc = {e: D(v) for e, v, _f in b.valor("ISN_DEDUCCION_BASE_TABLA", f)}
    except SinValor:
        deduc = {}
    if entidad not in deduc:
        return D(remuneraciones)
    return max(D(0), D(remuneraciones) - red(deduc[entidad] * b.valor("UMA_MENSUAL", f)))


def calc_isn_desglose(b, f, entidad, remuneraciones):
    """ISN con su base a la vista: remuneraciones, deducción a la base, base gravable e impuesto."""
    base = isn_base(b, f, entidad, remuneraciones)
    return {"deduccion": str(red(D(remuneraciones) - base)), "base": str(red(base)), "isn": calc_isn(b, f, entidad, remuneraciones)}


def calc_isn_con_adicional(b, f, entidad, remuneraciones):
    """ISN de la entidad más los impuestos adicionales estatales que se calculan sobre él (p. ej. Chihuahua: 6 % universitario)."""
    isn = D(calc_isn(b, f, entidad, remuneraciones))
    adic = {e: D(p) for e, p, _c in b.valor("ISN_ADICIONAL_TABLA", f)}
    extra = red(isn * adic.get(entidad, D(0)) / 100)
    return {"isn": str(isn), "adicional": str(extra), "total": str(isn + extra)}


def calc_rep_fecha_limite(b, f, fecha_pago):
    p = dt.date.fromisoformat(fecha_pago)
    y, m = (p.year + 1, 1) if p.month == 12 else (p.year, p.month + 1)
    return dt.date(y, m, int(b.valor("REP_DIA_LIMITE", f))).isoformat()


def calc_reforma_pendiente(b, f, id):
    return b.detalle(id, f).get("reforma_pendiente", {}).get("valor", "ninguna")


def calc_isr_plataformas(b, f, contribuyente, actividad, ingresos, iva_trasladado="0", con_rfc="si",
                         opta_definitivo="no", ingresos_ejercicio_anterior="0"):
    """Retención de la plataforma digital (régimen 625). Personas físicas: LISR 113-A (tasa por actividad), 113-C fr. IV
    (20 % sin RFC) y LIVA 18-J fr. II a) (50 % del IVA; 100 % sin RFC). Personas morales: LIF 2026 art. 25 fr. VI (2.5 %,
    20 % sin RFC), sin retención de IVA. Es pago definitivo solo si la persona física optó (LISR 113-B) y sus ingresos del
    ejercicio anterior no pasaron del tope."""
    base, iva = D(ingresos), D(iva_trasladado)
    if contribuyente == "pf":
        tasas = {a: t for a, t in b.valor("PLATAFORMAS_ISR_PF_TABLA", f)}
        tasa = tasas["sin_rfc"] if con_rfc == "no" else tasas[actividad]
        pct_iva = D(100) if con_rfc == "no" else b.valor("PLATAFORMAS_IVA_RET_PCT", f)
        definitivo = opta_definitivo == "si" and D(ingresos_ejercicio_anterior) <= b.valor("PLATAFORMAS_PD_TOPE_ANUAL", f)
    elif contribuyente == "pm":
        if actividad != "enajenacion_servicios":
            raise ValueError("Para personas morales solo está cargada la enajenación de bienes y servicios (LIF 2026 art. 25 fr. VI)")
        tasas = {a: t for a, t in b.valor("PLATAFORMAS_ISR_PM_TABLA", f)}
        tasa = tasas["sin_rfc"] if con_rfc == "no" else tasas["enajenacion_servicios"]
        pct_iva, definitivo = D(0), False
    else:
        raise ValueError("contribuyente debe ser pf o pm")
    return {"tasa": str(tasa), "isr_retenido": str(red(base * tasa / 100)), "iva_retenido": str(red(iva * pct_iva / 100)),
            "pago_definitivo": "si" if definitivo else "no"}


# ---------- series de datos (INPC, tipo de cambio): se leen por fecha, igual que los parámetros ----------
def dir_series() -> Path:
    """Carpeta con las series (inpc.yaml...): TIMBRA_REGLAS_SERIES, junto al motor (paquete plano), ./series (instalado
    con pip) o ../series (repo clonado)."""
    env = os.environ.get("TIMBRA_REGLAS_SERIES")
    candidatas = ([Path(env)] if env else []) + [AQUI / "series", AQUI.parent / "series", AQUI]
    for c in candidatas:
        if (c / "inpc.yaml").is_file():
            return c
    raise SinValor("No encontré la carpeta de series (inpc.yaml): " + ", ".join(str(c) for c in candidatas))


def _carga_serie(sid, carpeta=None):
    p = Path(carpeta or dir_series()) / f"{sid.lower()}.yaml"
    if not p.is_file():
        raise SinValor(f"{sid}: no hay archivo de serie ({p.name})")
    return yaml.safe_load(p.read_text(encoding="utf-8"))["valores"]


def serie(sid, fecha, carpeta=None):
    """Valor de una serie en una fecha. La llave es el día (AAAA-MM-DD) o, si la serie es mensual, el mes (AAAA-MM).
    Si no hay dato, SinValor: la app avisa y no inventa."""
    v = _carga_serie(sid, carpeta)
    for llave in (fecha, fecha[:7]):
        if llave in v:
            return D(str(v[llave]["valor"]))
    raise SinValor(f"{sid}: no hay valor para {fecha}")


def _festivos_cff(b, f, anio):
    """Fechas del CFF art. 12, primer párrafo, para un año (sin sábados ni domingos, que se revisan aparte)."""
    out = {}
    for conmemora, regla, mes, n in b.valor("CFF_DIAS_INHABILES", f):
        mes, n = int(mes), int(n)
        if regla == "fija":
            d = dt.date(anio, mes, n)
        else:  # n-ésimo lunes del mes
            primero = dt.date(anio, mes, 1)
            d = primero + dt.timedelta(days=(0 - primero.weekday()) % 7 + 7 * (n - 1))
        out[d] = f"CFF 12: {conmemora}"
    return out


def _sat_inhabiles(carpeta=None):
    p = Path(carpeta or dir_series()) / "dias_inhabiles.yaml"
    if not p.is_file():
        raise SinValor("DIAS_INHABILES: no hay archivo de serie (dias_inhabiles.yaml)")
    s = yaml.safe_load(p.read_text(encoding="utf-8"))
    return s["valores"], dt.date.fromisoformat(s["corte"])


def _fecha(x):
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x))


def _es_habil(b, f, d, uso):
    """(hábil, motivo). uso 'tramite': no corren ni vacaciones ni inhábiles del SAT. uso 'pago' (declaraciones y pago):
    las vacaciones generales SÍ son hábiles (CFF 12, 2o párrafo); los inhábiles del SAT no."""
    if d.weekday() >= 5:
        return False, "sábado o domingo (CFF 12)"
    fest = _festivos_cff(b, f, d.year)
    if d in fest:
        return False, fest[d]
    sat, _corte = _sat_inhabiles()
    e = sat.get(d.isoformat())
    if e and not (uso == "pago" and e["tipo"] == "vacaciones"):
        return False, f"{'vacaciones generales' if e['tipo'] == 'vacaciones' else 'inhábil para el SAT'} (RMF {e['regla']})"
    return True, ""


def _aviso_corte(d):
    _sat, corte = _sat_inhabiles()
    return f"Después del {corte.isoformat()} el SAT puede declarar días inhábiles que la base aún no tiene." if d > corte else ""


def calc_dia_habil(b, f, fecha, uso="tramite"):
    d = _fecha(fecha)
    habil, motivo = _es_habil(b, f, d, uso)
    return {"habil": "si" if habil else "no", "motivo": motivo, "aviso": _aviso_corte(d)}


def calc_vencimiento_recorrido(b, f, fecha, uso="pago", medio="portal"):
    """CFF 12, quinto párrafo: si el último día es inhábil se recorre al siguiente hábil; si se paga en banco y el último
    día es viernes, también se recorre al siguiente hábil."""
    d = _fecha(fecha)
    motivos = []
    while True:
        habil, motivo = _es_habil(b, f, d, uso)
        viernes_banco = habil and medio == "banco" and uso == "pago" and d.weekday() == 4
        if habil and not viernes_banco:
            break
        motivos.append(f"{d.isoformat()}: {motivo or 'viernes, pago en banco (CFF 12, quinto párrafo)'}")
        d += dt.timedelta(days=1)
    return {"vence": d.isoformat(), "recorrido_por": "; ".join(motivos), "aviso": _aviso_corte(d)}


def calc_plazo_dias_habiles(b, f, desde, dias, uso="tramite"):
    """Plazo en días hábiles (CFF 12): se cuentan a partir del día siguiente a `desde` (el día en que surte efectos la notificación)."""
    d, n = _fecha(desde), int(dias)
    while n:
        d += dt.timedelta(days=1)
        if _es_habil(b, f, d, uso)[0]:
            n -= 1
    return {"vence": d.isoformat(), "aviso": _aviso_corte(d)}


def _mes_anterior(fecha):
    y, m = int(fecha[:4]), int(fecha[5:7])
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def calc_actualizacion_inpc(b, f, monto, desde, hasta):
    """CFF 17-A con el INPC real de la serie: factor = INPC del mes anterior al más reciente del periodo (el del pago) entre
    el INPC del mes anterior al más antiguo (el del vencimiento); si es menor que 1, es 1. Si el índice del mes anterior al
    más reciente aún no se publica, se usa el último publicado."""
    v = _carga_serie("INPC")
    mes_antiguo, mes_reciente = _mes_anterior(desde), _mes_anterior(hasta)
    if mes_antiguo not in v:
        raise SinValor(f"INPC: no hay índice para {mes_antiguo}")
    if mes_reciente not in v:
        ultimo = max(v)
        if mes_reciente < ultimo:
            raise SinValor(f"INPC: no hay índice para {mes_reciente}")
        mes_reciente = ultimo
    antiguo, reciente = D(str(v[mes_antiguo]["valor"])), D(str(v[mes_reciente]["valor"]))
    dec = int(b.valor("ACTUALIZACION_FACTOR_DECIMALES", f))
    factor = red(max(reciente / antiguo, D(1)), dec)
    actualizado = red(D(monto) * factor)
    return {"inpc_antiguo": f"{mes_antiguo} {antiguo}", "inpc_reciente": f"{mes_reciente} {reciente}", "factor": str(factor),
            "actualizacion": str(red(actualizado - D(monto))), "monto_actualizado": str(actualizado)}


def calc_actualizacion_y_recargos(b, f, monto, vencimiento, pago):
    """Pago tardío: actualización con INPC real (CFF 17-A) y recargos sobre el monto actualizado (CFF 21)."""
    act = calc_actualizacion_inpc(b, f, monto, vencimiento, pago)
    rec = calc_recargos(b, f, act["monto_actualizado"], vencimiento, pago)
    return {"factor": act["factor"], "monto_actualizado": act["monto_actualizado"], "meses": rec["meses"],
            "tasa_total": rec["tasa_total"], "recargos": rec["recargos"],
            "total": str(D(act["monto_actualizado"]) + D(rec["recargos"]))}


# ---------- anual de personas morales ----------
def calc_isr_anual_pm(b, f, ingresos_acumulables, deducciones_autorizadas, ptu_pagada="0", perdidas_anteriores="0",
                      pagos_provisionales="0", retenciones="0"):
    """LISR 9: utilidad fiscal = ingresos acumulables menos deducciones y PTU pagada; resultado fiscal = utilidad menos pérdidas
    de ejercicios anteriores (LISR 57); ISR = tasa de personas morales × resultado fiscal; se acreditan los pagos
    provisionales y las retenciones del ejercicio (LISR 14). `perdidas_anteriores` entra ya actualizada y vigente (10 ejercicios)."""
    utilidad = D(ingresos_acumulables) - D(deducciones_autorizadas) - D(ptu_pagada)
    perdidas = D(perdidas_anteriores)
    resultado = max(utilidad - perdidas, D(0))
    isr = red(resultado * b.valor("ISR_PM_TASA", f) / 100)
    acreditable = D(pagos_provisionales) + D(retenciones)
    por_amortizar = max(perdidas - max(utilidad, D(0)), D(0)) + max(-utilidad, D(0))
    return {"utilidad_fiscal": str(red(utilidad)), "resultado_fiscal": str(red(resultado)), "isr": str(isr),
            "a_cargo": str(red(max(isr - acreditable, D(0)))), "saldo_a_favor": str(red(max(acreditable - isr, D(0)))),
            "perdidas_por_amortizar": str(red(por_amortizar))}


def calc_codigo_agrupador(b, f, codigo):
    """Busca un código en el catálogo del código agrupador del SAT (Anexo 24). Si no existe, avisa."""
    cat = {c: (n, nv) for c, n, nv in b.valor("CONTA_CODIGO_AGRUPADOR", f)}
    if codigo not in cat:
        raise SinValor(f"CONTA_CODIGO_AGRUPADOR: el código {codigo} no está en el catálogo")
    return {"codigo": codigo, "nombre": cat[codigo][0], "nivel": cat[codigo][1]}


def calc_agrupador_de_concepto(b, f, concepto, contexto=""):
    """A qué código agrupador del SAT se apunta un concepto de las pólizas tipo (R-150 a R-157)."""
    filas = {(c, ctx): cod for c, ctx, cod, _ in b.valor("CONTA_CONCEPTO_AGRUPADOR", f)}
    cod = filas.get((concepto, contexto)) or filas.get((concepto, ""))
    if not cod:
        raise SinValor(f"CONTA_CONCEPTO_AGRUPADOR: no hay código agrupador para el concepto {concepto}")
    return {"concepto": concepto, **calc_codigo_agrupador(b, f, cod)}


# ---------- pólizas tipo: «evento → cargos y abonos por concepto» (criterio contable, no cifras de ley) ----------
# Los conceptos son nombres estables (clientes, iva_trasladado_no_cobrado...), no números de cuenta: cada app
# los apunta a su propio catálogo, idealmente al código agrupador del SAT. Toda póliza debe cuadrar.
def _poliza(lineas):
    lineas = [(t, c, D(m)) for t, c, m in lineas if D(m) != 0]
    debe = sum(m for t, _, m in lineas if t == "D")
    haber = sum(m for t, _, m in lineas if t == "H")
    if debe != haber:
        raise ValueError(f"La póliza no cuadra: debe {debe} y haber {haber}")
    orden = sorted(lineas, key=lambda x: (x[0] != "D", x[1]))
    return "; ".join(f"{t} {c} {red(m)}" for t, c, m in orden)


def _medio(medio):
    return {"banco": "bancos", "caja": "caja"}[medio]


def calc_poliza_emitido(b, f, gravado="0", tasa0="0", exento="0", iva="0", isr_retenido="0", iva_retenido="0"):
    """CFDI emitido vigente: cargo a clientes por lo que me van a pagar (total menos lo que me retienen), el IVA queda
    como trasladado no cobrado hasta el cobro (LIVA 1-B)."""
    total = D(gravado) + D(tasa0) + D(exento) + D(iva) - D(isr_retenido) - D(iva_retenido)
    return _poliza([("D", "clientes", total), ("D", "isr_retenido_por_clientes", isr_retenido),
                    ("D", "iva_retenido_por_clientes", iva_retenido), ("H", "ingreso_gravado", gravado),
                    ("H", "ingreso_tasa0", tasa0), ("H", "ingreso_exento", exento), ("H", "iva_trasladado_no_cobrado", iva)])


def calc_poliza_nota_credito_emitida(b, f, gravado="0", tasa0="0", exento="0", iva="0", isr_retenido="0", iva_retenido="0"):
    """Nota de crédito emitida: lo inverso del CFDI, con devoluciones y descuentos en lugar de ingreso."""
    total = D(gravado) + D(tasa0) + D(exento) + D(iva) - D(isr_retenido) - D(iva_retenido)
    return _poliza([("D", "devoluciones_y_descuentos", D(gravado) + D(tasa0) + D(exento)), ("D", "iva_trasladado_no_cobrado", iva),
                    ("H", "clientes", total), ("H", "isr_retenido_por_clientes", isr_retenido),
                    ("H", "iva_retenido_por_clientes", iva_retenido)])


def calc_poliza_cobro(b, f, cobrado, iva_trasladado="0", total_cfdi="0", cobrado_cfdi=None, medio="banco"):
    """Cobro: salda al cliente y el IVA pasa de no cobrado a cobrado en la proporción cobrada (LIVA 1-B).
    En divisa, `cobrado` son los pesos del banco y `cobrado_cfdi` los pesos al tipo de cambio del CFDI: la diferencia
    es utilidad o pérdida cambiaria."""
    al_cfdi = D(cobrado if cobrado_cfdi is None else cobrado_cfdi)
    dif = D(cobrado) - al_cfdi
    iva = red(D(iva_trasladado) * al_cfdi / D(total_cfdi)) if D(total_cfdi) else D(0)
    return _poliza([("D", _medio(medio), cobrado), ("D", "perdida_cambiaria", -dif if dif < 0 else 0),
                    ("D", "iva_trasladado_no_cobrado", iva), ("H", "clientes", al_cfdi),
                    ("H", "utilidad_cambiaria", dif if dif > 0 else 0), ("H", "iva_trasladado_cobrado", iva)])


def calc_poliza_recibido(b, f, base, iva="0", isr_retenido="0", iva_retenido="0", destino="gasto", deducible="si"):
    """CFDI recibido: gasto (o inventario), IVA acreditable pendiente de pago y proveedor por lo que realmente debo
    (total menos lo que yo retengo). Un gasto no deducible va completo, con su IVA (LIVA 5)."""
    total = D(base) + D(iva) - D(isr_retenido) - D(iva_retenido)
    if deducible == "no":
        cargos = [("D", "gasto_no_deducible", D(base) + D(iva))]
    else:
        cargos = [("D", {"gasto": "gasto", "inventario": "inventario"}[destino], base), ("D", "iva_acreditable_pendiente", iva)]
    return _poliza(cargos + [("H", "proveedores", total), ("H", "isr_retenido_por_pagar", isr_retenido),
                             ("H", "iva_retenido_por_pagar", iva_retenido)])


def calc_poliza_pago(b, f, pagado, iva="0", total_cfdi="0", medio="banco", iva_retenido="0"):
    """Pago a proveedor: salda la cuenta y el IVA pasa de pendiente a pagado en la proporción pagada (LIVA 5 fr. III)."""
    # el IVA que yo retuve no se acredita con el pago: se acredita en la declaración siguiente al entero (LIVA 5 fr. IV)
    iva_p = red((D(iva) - D(iva_retenido)) * D(pagado) / D(total_cfdi)) if D(total_cfdi) else D(0)
    return _poliza([("D", "proveedores", pagado), ("D", "iva_acreditable_pagado", iva_p), ("H", _medio(medio), pagado),
                    ("H", "iva_acreditable_pendiente", iva_p)])


def calc_poliza_entero_retenciones(b, f, isr_retenido="0", iva_retenido="0", medio="banco"):
    """Entero al SAT de lo que retuve (ISR e IVA): el pasivo se salda contra banco o caja."""
    return _poliza([("D", "isr_retenido_por_pagar", isr_retenido), ("D", "iva_retenido_por_pagar", iva_retenido),
                    ("H", _medio(medio), D(isr_retenido) + D(iva_retenido))])


def calc_poliza_acreditamiento_iva_retenido(b, f, iva_retenido, mes_entero, mes_acreditamiento):
    """LIVA 5 fr. IV: el IVA retenido y enterado se acredita en la declaración mensual SIGUIENTE a la del entero; antes
    de ese mes no se acredita y la calculadora avisa en lugar de calcular."""
    if mes_acreditamiento <= mes_entero:
        raise SinValor(f"El IVA retenido enterado en {mes_entero} se acredita en la declaración siguiente (LIVA 5 fr. IV), no en {mes_acreditamiento}")
    return _poliza([("D", "iva_acreditable_pagado", iva_retenido), ("H", "iva_acreditable_pendiente", iva_retenido)])


def calc_poliza_nomina(b, f, percepciones, isr_retenido="0", imss_obrero="0", imss_patron="0", infonavit_patron="0"):
    """Nómina pagada con provisión: sueldos y cuotas patronales al gasto; ISR retenido, IMSS e Infonavit quedan por pagar.
    `isr_retenido` es el ISR a retener ya neto del subsidio para el empleo."""
    neto = D(percepciones) - D(isr_retenido) - D(imss_obrero)
    return _poliza([("D", "sueldos_y_salarios", percepciones), ("D", "cuotas_patronales", imss_patron),
                    ("D", "aportaciones_infonavit", infonavit_patron), ("H", "bancos", neto),
                    ("H", "isr_retenido_por_pagar", isr_retenido), ("H", "imss_por_pagar", D(imss_obrero) + D(imss_patron)),
                    ("H", "infonavit_por_pagar", infonavit_patron)])


def calc_factura_global(b, f, regimen, periodicidad):
    """RMF 2.7.1.21: periodicidades de la factura global por régimen y cómo se detalla. El plazo de emisión es CFDI_GLOBAL_HORAS_MAX."""
    filas = b.valor("GLOBAL_PERIODICIDAD_POR_REGIMEN", f)
    propias = [x for x in filas if x[0] == regimen]
    validas = propias if any(x[3] == "si" for x in propias) else propias + [x for x in filas if x[0] == "*"]
    fila = next((x for x in validas if x[1] == periodicidad), None)
    return {"permitida": "si" if fila else "no", "detalle": fila[2] if fila else "", "plazo_horas": str(b.valor("CFDI_GLOBAL_HORAS_MAX", f))}


def calc_comprobante_publico_general(b, f, importe, solicita="no"):
    """RMF 2.7.1.21: sin obligación de expedir comprobante por operaciones con el público en general de importe inferior al mínimo, si no lo piden."""
    return "si" if solicita == "si" or D(importe) >= b.valor("GLOBAL_COMPROBANTE_MINIMO", f) else "no"


def calc_monto_en_global(b, f, acumulacion, total_operacion, recibido):
    """RMF 2.7.1.21, pagos parciales o diferidos: devengado = monto total en la global; flujo de efectivo = solo lo efectivamente recibido."""
    return str(red(D(total_operacion) if acumulacion == "devengado" else D(recibido)))


def calc_cancelacion_global_resico(b, f, emision, cancelacion):
    """RMF 3.13.29: RESICO PF puede cancelar su global a más tardar el último día del mes límite del ejercicio siguiente."""
    mes = int(b.valor("RESICO_GLOBAL_CANCELACION_MES", f))
    limite = dt.date(int(emision[:4]) + 1, mes + 1, 1) - dt.timedelta(days=1)
    return {"limite": limite.isoformat(), "resultado": "permitida" if dt.date.fromisoformat(cancelacion) <= limite else "fuera_de_plazo"}


def calc_iva_servicio_medico(b, f, profesion, prestador):
    """LIVA 15 fr. XIV y RLIVA 41: exento solo si es servicio profesional de medicina de un médico, médico veterinario o cirujano dentista
    prestado por persona física, sociedad civil o institución de asistencia privada. Todo lo demás causa IVA salvo otra exención."""
    exento = profesion in b.valor("IVA_EXENTO_PROFESIONES_MEDICAS", f) and prestador in b.valor("IVA_EXENTO_PRESTADORES_MEDICOS", f)
    return {"tratamiento": "exento" if exento else "gravado",
            "fundamento": "LIVA 15 fr. XIV; RLIVA 41" if exento else "fuera de LIVA 15 fr. XIV: causa IVA salvo que otra fracción lo exente"}


def calc_retencion_resico_pf(b, f, monto, receptor):
    """LISR 113-J: la persona moral que paga a un RESICO PF retiene el 1.25 % del pago sin IVA; a una persona física o al público en general no."""
    return str(red(D(monto) * b.valor("RESICO_PF_RETENCION_PM", f) / 100)) if receptor == "persona_moral" else "0.00"


def calc_poliza_cobro_terminal(b, f, bruto, comision, iva_comision="0", con_cfdi_banco="si", iva_trasladado="0", total_cfdi="0"):
    """Cobro con tarjeta: la terminal deposita neto. El ingreso va por el bruto; la comisión es gasto y su IVA es acreditable solo si el banco
    emite CFDI (LIVA 5 fr. II); sin CFDI el IVA de la comisión se queda en el gasto."""
    neto = D(bruto) - D(comision) - D(iva_comision)
    acred = D(iva_comision) if con_cfdi_banco == "si" else D(0)
    gasto = D(comision) + (D(iva_comision) if con_cfdi_banco != "si" else D(0))
    iva_cob = red(D(iva_trasladado) * D(bruto) / D(total_cfdi)) if D(total_cfdi) else D(0)
    return _poliza([("D", "bancos", neto), ("D", "comisiones_bancarias", gasto), ("D", "iva_acreditable_pagado", acred),
                    ("D", "iva_trasladado_no_cobrado", iva_cob), ("H", "clientes", bruto), ("H", "iva_trasladado_cobrado", iva_cob)])


# ---------- RESICO persona física: anual y salida del régimen (pedido 06, bloque 1) ----------
def calc_resico_pf_anual(b, f, ingresos_del_anio, pagos_mensuales="0", retenciones="0"):
    """LISR 113-F: tasa de la TABLA ANUAL (no la mensual × 12) sobre el total del ingreso del año cobrado sin IVA y sin deducciones.
    Contra el resultado se restan los pagos mensuales (113-E) y las retenciones de las personas morales (113-J).
    Si el ingreso rebasa el último renglón, el contribuyente ya no estaba en el régimen: SinValor, no se inventa una tasa."""
    ingreso = D(ingresos_del_anio)
    for hasta, tasa in b.valor("RESICO_PF_TABLA_ANUAL", f):
        if ingreso <= hasta:
            isr = red(ingreso * tasa / 100)
            acreditable = D(pagos_mensuales) + D(retenciones)
            return {"isr_anual": str(isr), "a_cargo": str(red(max(isr - acreditable, D(0)))),
                    "a_favor": str(red(max(acreditable - isr, D(0))))}
    raise SinValor("El ingreso anual rebasa la tabla de RESICO PF: ya no corresponde el régimen (113-E)")


def _primer_dia_mes_siguiente(f):
    d = dt.date.fromisoformat(f)
    return (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1).isoformat()


def calc_resico_pf_salida(b, f, motivo, ingresos_acumulados="0", pagos_omitidos="0", anual_presentada="si"):
    """LISR 113-E (tercer y séptimo párrafos), 113-I y RMF 2026 regla 3.13.5: el régimen deja de aplicar a partir del mes siguiente a aquel en
    que se actualiza el supuesto (`f` es la fecha del supuesto). motivo: tope (ingresos del año acumulados rebasan el tope de la fecha),
    incumplimiento_obligaciones (113-G) u omision_pagos (113-I: tres o más pagos mensuales omitidos en el año o sin declaración anual).
    Volver: tras rebasar el tope sí, si el ejercicio anterior no pasó del tope y está al corriente; tras incumplir, nunca."""
    if motivo == "tope":
        sale = D(ingresos_acumulados) > b.valor("RESICO_PF_TOPE_ANUAL", f)
        volver = "si_condicionado"
    elif motivo == "incumplimiento_obligaciones":
        sale, volver = True, "no"
    elif motivo == "omision_pagos":
        sale, volver = int(pagos_omitidos) >= 3 or anual_presentada == "no", "no"
    else:
        raise ValueError("motivo debe ser tope, incumplimiento_obligaciones u omision_pagos")
    return {"sale": "si" if sale else "no", "deja_de_aplicar_desde": _primer_dia_mes_siguiente(f) if sale else "",
            "puede_volver": volver if sale else ""}


# ---------- personas morales: coeficiente, pérdidas y anual del RESICO PM (pedido 06, bloque 2) ----------
def calc_coeficiente_utilidad(b, f, utilidad_fiscal, ingresos_nominales, ptu_pagada="0", perdidas_aplicadas="0"):
    """LISR 14 fr. I y RLISR 10: coeficiente = utilidad fiscal del ejercicio ÷ ingresos nominales, hasta el diezmilésimo.
    `utilidad_fiscal` entra ANTES de la PTU pagada y de las pérdidas de ejercicios anteriores: la utilidad fiscal del art. 9 fr. I ya
    resta la PTU pagada; las pérdidas de ejercicios anteriores se restan hasta la fr. II (resultado fiscal) y NO entran al coeficiente.
    Pérdida fiscal del ejercicio (utilidad ≤ 0) o sin ingresos: no resulta coeficiente (0.0000) y se usa el último con coeficiente.
    El redondeo es el de siempre (mitad hacia arriba); «hasta el diezmilésimo» no dice si trunca (POR CONFIRMAR)."""
    utilidad, ingresos = D(utilidad_fiscal) - D(ptu_pagada), D(ingresos_nominales)
    cu = red(utilidad / ingresos, 4) if utilidad > 0 and ingresos > 0 else D("0.0000")
    return {"coeficiente": str(cu), "utilidad_fiscal": str(red(utilidad)),
            "resultado_fiscal": str(red(max(utilidad - D(perdidas_aplicadas), D(0))))}


def calc_coeficiente_aplicable(b, f, ejercicio_pagos, coeficientes):
    """LISR 14 fr. I, último párrafo: el coeficiente es el del último ejercicio de doce meses (ejercicio_pagos − 1); si ese no resulta,
    el del último ejercicio con coeficiente, sin que sea anterior en más de cinco años al ejercicio de los pagos.
    `coeficientes` es una lista de [ejercicio, coeficiente]; un coeficiente 0 es «no resultó»."""
    y = int(ejercicio_pagos)
    for ej, cu in sorted(((int(e), D(str(c))) for e, c in coeficientes), reverse=True):
        if ej < y and cu > 0:
            if ej < y - 5:
                break
            return {"coeficiente": str(red(cu, 4)), "ejercicio": str(ej)}
    raise SinValor("Ningún ejercicio con coeficiente dentro de los cinco años anteriores: la app debe avisar, no inventar")


def calc_perdida_fiscal_actualizada(b, f, perdida, ejercicio_perdida, ejercicio_aplicacion):
    """LISR 57 (ejercicios de enero a diciembre): la pérdida se actualiza de julio a diciembre de su ejercicio y lo pendiente, del
    mes de la última actualización (diciembre) al último mes de la primera mitad del ejercicio en que se aplica (junio). Cada factor
    es el de CFF 17-A con el INPC real de la serie. Sólo se aplica contra las utilidades de los diez ejercicios siguientes."""
    o, a = int(ejercicio_perdida), int(ejercicio_aplicacion)
    if not o < a <= o + 10:
        raise SinValor("La pérdida fiscal sólo se aplica en los diez ejercicios siguientes al que ocurrió (LISR 57)")
    p1 = calc_actualizacion_inpc(b, f, perdida, f"{o}-07-01", f"{o}-12-01")
    p2 = calc_actualizacion_inpc(b, f, p1["monto_actualizado"], f"{o}-12-01", f"{a}-06-01")
    return {"factor_primer_periodo": p1["factor"], "factor_segundo_periodo": p2["factor"], "perdida_actualizada": p2["monto_actualizado"]}


def calc_resico_pm_anual(b, f, ingresos_percibidos, deducciones_erogadas, ptu_pagada="0", perdidas_anteriores="0",
                         pagos_provisionales="0", retenciones="0", impuesto_acreditable_5_10="0"):
    """LISR 212 (con 207, 208, 210 y 211): el impuesto del ejercicio se calcula con el art. 9 sobre ingresos efectivamente percibidos menos
    deducciones efectivamente erogadas (inversiones con los porcientos del 209) y PTU pagada, menos pérdidas de ejercicios anteriores
    (ya actualizadas). Es el mismo acumulado de diciembre del pago provisional (211); lo propio de la anual es acreditar, además de los
    pagos provisionales, el impuesto acreditable de los arts. 5 y 10. No hay coeficiente de utilidad ni ajuste anual por inflación."""
    return calc_isr_anual_pm(b, f, ingresos_percibidos, deducciones_erogadas, ptu_pagada, perdidas_anteriores, pagos_provisionales,
                             str(D(retenciones) + D(impuesto_acreditable_5_10)))


# ---------- plataformas (625) en la anual de persona física (pedido 06, bloque 3) ----------
def _pago_definitivo_plataformas(b, f, opta_definitivo, ingresos_plataformas_ejercicio_anterior):
    """LISR 113-B fr. I: la retención es pago definitivo si la persona física optó (aviso) y sus ingresos del ejercicio inmediato anterior
    no pasaron del tope. Con el tope vencido la opción cesa; la RMF 2026 regla 12.3.9 la deja de aplicar desde el ejercicio siguiente
    al que dejó de reunir los requisitos (aquí: el ejercicio cuyo año anterior ya rebasó el tope; POR CONFIRMAR)."""
    return opta_definitivo == "si" and D(ingresos_plataformas_ejercicio_anterior) <= b.valor("PLATAFORMAS_PD_TOPE_ANUAL", f)


def calc_plataformas_en_anual(b, f, opta_definitivo, ingresos_plataformas_ejercicio_anterior, ingresos_plataformas_ejercicio,
                              isr_retenido="0"):
    """Los ingresos por plataformas con retención, ¿se acumulan en la anual de la persona física? LISR 113-A tercer párrafo (la retención es
    pago PROVISIONAL), 113-B (si optó y cumple, es pago DEFINITIVO) y 150 primer párrafo (la anual excluye los ingresos por los que se pagó
    impuesto definitivo). Definitivo: no se acumulan y la retención no se acredita. Provisional (no optó, o el año anterior rebasó el tope):
    se acumulan y la retención se acredita contra el ISR anual. `ingresos_plataformas_ejercicio` va sin IVA."""
    definitivo = _pago_definitivo_plataformas(b, f, opta_definitivo, ingresos_plataformas_ejercicio_anterior)
    pasa_tope = D(ingresos_plataformas_ejercicio) > b.valor("PLATAFORMAS_PD_TOPE_ANUAL", f)
    return {"pago_definitivo": "si" if definitivo else "no", "acumula_en_anual": "no" if definitivo else "si",
            "ingreso_acumulable": str(red(D(0) if definitivo else D(ingresos_plataformas_ejercicio))),
            "isr_retenido_acreditable": str(red(D(0) if definitivo else D(isr_retenido))),
            "siguiente_ejercicio_definitivo": "si" if (definitivo and not pasa_tope) else "no"}


def calc_obligaciones_625_pf(b, f, opta_definitivo, ingresos_plataformas_ejercicio_anterior, ingresos_totales_ejercicio_anterior,
                             otros_ingresos="no", cobros_directos="no", frontera="no", otra_actividad_gravada="no"):
    """Obligaciones de la persona física en plataformas (625): pago provisional mensual (RMF 12.3.13, día 17), declaración anual (LISR 150:
    abril; no la presenta por los ingresos definitivos, pero sí si tiene otros ingresos), DIOT/contabilidad electrónica (relevadas con
    ingresos del ejercicio anterior hasta el tope de RMF 2.8.1.17; si no, LIVA 32 fr. VIII, mensual) y la declaración mensual de IVA que le
    toca (LIVA 18-L y 18-M; RMF 12.3.8 y 12.3.14; ver calc_iva_plataformas_pf_mensual). `otros_ingresos` (si/no) es para la anual;
    `otra_actividad_gravada` (si/no) dice si además tiene actividades gravadas con IVA fuera de la plataforma."""
    definitivo = _pago_definitivo_plataformas(b, f, opta_definitivo, ingresos_plataformas_ejercicio_anterior)
    relevada = D(ingresos_totales_ejercicio_anterior) <= b.valor("CONTA_ELEC_RELEVO_PF_INGRESOS", f)
    iva_def = (opta_definitivo == "si" and otra_actividad_gravada != "si"
               and D(ingresos_plataformas_ejercicio_anterior) <= b.valor("PLATAFORMAS_IVA_PD_TOPE_ANUAL", f))
    return {"pago_provisional": "no" if definitivo else "mensual_dia_17",
            "declaracion_anual": "abril" if (not definitivo or otros_ingresos == "si") else "no",
            "diot": "no" if relevada else "mensual_dia_17",
            "declaracion_iva": _declaracion_iva_plataformas(iva_def, cobros_directos == "si", frontera, otra_actividad_gravada == "si")}


# ---------- IVA definitivo de la persona física en plataformas (LIVA 18-L y 18-M) ----------
def _declaracion_iva_plataformas(definitivo, hay_cobros_directos, frontera, otra_actividad_gravada):
    """Qué declaración mensual de IVA presenta. Definitivo: sólo si cobró directo, la «de pago del IVA personas físicas plataformas
    tecnológicas, pago definitivo» (RMF 12.3.8); si todo lo cobró la plataforma, la retención es el pago y no hay declaración (18-M primer
    párrafo). No definitivo: la «de pago del IVA personas físicas plataformas tecnológicas» (RMF 12.3.14 primer párrafo), salvo estímulo de
    región fronteriza («IVA RF») u otra actividad gravada, aun a tasa 0 («Declaración IVA») (12.3.14 segundo párrafo)."""
    if definitivo:
        return "plataformas_pago_definitivo" if hay_cobros_directos else "ninguna"
    if frontera == "si":
        return "iva_rf"
    return "iva" if otra_actividad_gravada else "plataformas"


def calc_iva_plataformas_pf_mensual(b, f, opta_definitivo, ingresos_plataformas_ejercicio_anterior, contraprestacion_plataforma,
                                    iva_trasladado_plataforma, iva_retenido_plataforma, otros_ingresos="ninguno", cobros_directos="0",
                                    iva_acreditable="0", frontera="no", primer_ejercicio_ingresos="", primer_ejercicio_dias="",
                                    dejo_supuesto_en="", otra_actividad_gravada=""):
    """IVA del mes de la persona física que vende, presta servicios u otorga el uso o goce por plataformas (régimen 625).
    Elegible para el IVA definitivo (LIVA 18-L): ingresos por plataformas del ejercicio inmediato anterior hasta el tope y sin otros
    ingresos salvo salarios o intereses (LISR Título IV, Capítulos I y VI). Si el ejercicio anterior fue el inicial (menos de 12 meses),
    se anualiza: ingresos / días × 365 (18-L segundo párrafo). Si deja de estar en el supuesto, el IVA deja de ser definitivo desde el
    ejercicio siguiente (RMF 12.3.10) y ya no puede volver a optar (18-M último párrafo).
    Definitivo (optó y es elegible): la retención de la plataforma es el pago; por los cobros directos paga la tasa de 18-M (8 %) sobre la
    contraprestación sin IVA, sin acreditar nada (18-M fr. II); la retención no se acredita.
    No definitivo (LIVA 18-K, 1o.-A y 5o.-D): IVA trasladado (plataforma + cobros directos a la tasa general o de frontera) − retenido −
    acreditable; si sale negativo es saldo a favor. `contraprestacion_plataforma` va sin IVA y sólo se usa para revisar la retención."""
    anio = int(f[:4])
    tope = b.valor("PLATAFORMAS_IVA_PD_TOPE_ANUAL", f)
    tasa_directos_def = b.valor("PLATAFORMAS_IVA_COBRO_DIRECTO_TASA", f)
    pct_ret = b.valor("PLATAFORMAS_IVA_RET_PCT", f)
    if otros_ingresos not in ("ninguno", "salarios_intereses", "otros"):
        raise ValueError("otros_ingresos debe ser ninguno, salarios_intereses u otros")
    if otra_actividad_gravada == "si" and otros_ingresos != "otros":
        raise ValueError("otra_actividad_gravada: si exige otros_ingresos: otros (esa actividad también es un ingreso)")
    if primer_ejercicio_ingresos != "":
        dias = int(primer_ejercicio_dias or 0)
        if not 0 < dias <= 366:
            raise ValueError("primer_ejercicio_dias debe ir de 1 a 366")
        referencia = D(primer_ejercicio_ingresos) / dias * 365 if dias < 365 else D(primer_ejercicio_ingresos)
    else:
        referencia = D(ingresos_plataformas_ejercicio_anterior)
    if dejo_supuesto_en != "" and anio > int(dejo_supuesto_en):
        elegible, motivo = False, f"dejó el supuesto en {dejo_supuesto_en}: desde {int(dejo_supuesto_en) + 1} ya no es definitivo y no puede volver a optar (LIVA 18-M último párrafo; RMF 12.3.10)"
    elif dejo_supuesto_en != "" and anio == int(dejo_supuesto_en) and referencia <= tope:
        elegible, motivo = True, f"dejó el supuesto en {anio}: este ejercicio sigue siendo definitivo y desde {anio + 1} ya no (RMF 12.3.10)"
    elif otros_ingresos == "otros":
        elegible, motivo = False, "tiene ingresos distintos de plataformas, salarios o intereses (LIVA 18-L primer párrafo)"
    elif referencia > tope:
        elegible = False
        motivo = (f"primer ejercicio anualizado {red(referencia)} pasa del tope {tope}: el ejercicio siguiente no puede optar (LIVA 18-L segundo párrafo)"
                  if primer_ejercicio_ingresos != "" else f"ingresos del ejercicio anterior {red(referencia)} pasan del tope {tope} (LIVA 18-L primer párrafo)")
    else:
        elegible, motivo = True, f"ingresos de referencia {red(referencia)} hasta el tope {tope} (LIVA 18-L)"
    definitivo = elegible and opta_definitivo == "si"
    trasladado, retenido, acreditable, directos = D(iva_trasladado_plataforma), D(iva_retenido_plataforma), D(iva_acreditable), D(cobros_directos)
    gravada = (otros_ingresos == "otros") if otra_actividad_gravada == "" else otra_actividad_gravada == "si"
    if definitivo:
        iva_directos = red(directos * tasa_directos_def / 100)
        a_cargo, a_favor, aplicado = iva_directos, D("0.00"), D("0.00")
    else:
        tasa = b.valor("IVA_TASA_FRONTERA_NORTE", f) if frontera == "si" else b.valor("IVA_TASA_GENERAL", f)
        iva_directos = red(directos * tasa / 100)
        neto = trasladado + iva_directos - retenido - acreditable
        a_cargo, a_favor, aplicado = red(max(neto, D(0))), red(max(-neto, D(0))), red(acreditable)
    out = {"elegible": "si" if elegible else "no", "motivo": motivo, "ingresos_referencia": str(red(referencia)),
           "iva_definitivo": "si" if definitivo else "no", "iva_cobros_directos": str(iva_directos), "iva_a_cargo": str(a_cargo),
           "iva_a_favor": str(a_favor), "acreditable_aplicado": str(aplicado),
           "declaracion": _declaracion_iva_plataformas(definitivo, directos > 0, frontera, gravada),
           "fundamento": ("LIVA 18-L y 18-M (retención definitiva; cobros directos a la tasa de 18-M sin acreditamiento, fr. II); RMF 12.3.8"
                          if definitivo else "LIVA 18-K, 1o.-A y 5o.-D (trasladado − retenido − acreditable); RMF 12.3.14")}
    if definitivo and red(retenido) < red(trasladado * pct_ret / 100):
        out["aviso"] = "la plataforma retuvo menos del porcentaje de ley: 18-M pide retención por la totalidad de las actividades; POR CONFIRMAR si sigue siendo definitivo"
    return out


# ---------- dividendos y donatarias (pedido 06, bloque 4) ----------
def calc_dividendos_pf(b, f, dividendo, isr_corporativo_pagado="", acredita="si", utilidad_generada_desde_2014="si"):
    """LISR 140 (y 10): la persona física acumula el dividendo; si quiere acreditar el ISR de la sociedad, acumula además ese impuesto, que la ley
    determina como tasa del art. 9 × (dividendo × factor 1.4286), no con lo que diga la constancia. Además, retención definitiva de 10 % sobre
    el dividendo. `isr_corporativo_pagado` (la constancia, art. 76 fr. XI) sólo se compara. Utilidades generadas antes de 2014: la base no
    trae su régimen transitorio y avisa."""
    if utilidad_generada_desde_2014 != "si":
        raise SinValor("Dividendos de utilidades generadas antes de 2014: la base no trae su régimen transitorio (no se calcula la retención de 10 %)")
    div = D(dividendo)
    isr_corp = div * b.valor("DIVIDENDOS_FACTOR_PIRAMIDACION", f) * b.valor("ISR_PM_TASA", f) / 100
    acreditable = red(isr_corp) if acredita == "si" else D("0.00")
    out = {"ingreso_acumulable": str(red(div + acreditable)), "isr_corporativo_acreditable": str(acreditable),
           "retencion_adicional": str(red(div * b.valor("DIVIDENDOS_RETENCION_ADICIONAL_PCT", f) / 100))}
    out["constancia_coincide"] = "no_informada" if isr_corporativo_pagado == "" else ("si" if red(D(isr_corporativo_pagado)) == red(isr_corp) else "no")
    return out


def calc_donataria_remanente(b, f, ingresos_obtenidos, ingresos_excluidos="0", deducciones_autorizadas="0", omisiones_ingresos="0",
                             compras_no_realizadas="0", erogaciones_no_deducibles="0", prestamos_a_integrantes="0", remanente_entregado="0"):
    """LISR 79 (penúltimo y último párrafos) y 80. Remanente distribuible = ingresos (sin los del art. 93 ni los de impuesto definitivo) menos
    deducciones autorizadas del Título IV; los integrantes sólo lo acumulan si lo reciben en efectivo o bienes, y quien lo recibe lo
    declara en su propio régimen (la donataria no paga ISR por él). Remanente distribuible FICTO, aunque no se entregue: omisiones de
    ingresos, compras no realizadas, erogaciones no deducibles y préstamos a integrantes o sus familiares; la persona moral paga sobre
    él la tasa máxima de la tarifa del art. 152 (impuesto definitivo) a más tardar en febrero del año siguiente."""
    distribuible = max(D(ingresos_obtenidos) - D(ingresos_excluidos) - D(deducciones_autorizadas), D(0))
    ficto = D(omisiones_ingresos) + D(compras_no_realizadas) + D(erogaciones_no_deducibles) + D(prestamos_a_integrantes)
    tasa = D(str(b.valor("ISR_TARIFA_ANUAL", f)[-1][3]))
    descuento = min(D(prestamos_a_integrantes), D(remanente_entregado))
    anio = int(f[:4]) + 1
    entero = f"{anio}-02-{calendar.monthrange(anio, 2)[1]:02d}"
    return {"remanente_distribuible": str(red(distribuible)), "remanente_ficto": str(red(ficto)), "tasa_remanente_ficto": str(tasa),
            "isr_remanente_ficto": str(red(ficto * tasa / 100)), "entero_a_mas_tardar": entero,
            "prestamos_que_se_restan_del_remanente_entregado": str(red(descuento))}


def calc_donataria_actividades_distintas(b, f, ingresos_totales, ingresos_distintos, utilidad_del_excedente="0"):
    """LISR 80 (séptimo y octavo párrafos): los ingresos por actividades distintas al objeto no pueden pasar de 10 % de los ingresos totales
    del ejercicio (no cuentan los donativos, apoyos públicos, venta de activo fijo, cuotas, intereses, etc.: se excluyen antes). Sobre el
    excedente se paga ISR (art. 9) por la utilidad que corresponda a ese excedente, que se pasa como `utilidad_del_excedente`. Si pasan de
    50 %, pierde la autorización para recibir donativos."""
    tot, dist = D(ingresos_totales), D(ingresos_distintos)
    if tot <= 0:
        raise ValueError("ingresos_totales debe ser mayor que cero")
    limite = tot * b.valor("DONATARIA_INGRESOS_NO_RELACIONADOS_PCT", f) / 100
    excedente = max(dist - limite, D(0))
    pierde = dist * 100 > tot * b.valor("DONATARIA_PERDIDA_AUTORIZACION_PCT", f)
    return {"limite": str(red(limite)), "porcentaje": str(red(dist * 100 / tot)), "excedente": str(red(excedente)),
            "isr_del_excedente": str(red(max(D(utilidad_del_excedente), D(0)) * b.valor("ISR_PM_TASA", f) / 100)) if excedente > 0 else "0.00",
            "pierde_autorizacion": "si" if pierde else "no"}


# ---------- chicos (pedido 06, bloque 5) ----------
def calc_isr_tasa_marginal(b, f, base, meses="1"):
    """El % del renglón de la tarifa que le toca a una base: art. 96 (mensual, meses=1), 106 (acumulada, 2 a 11) o 152 (anual, 12).
    Es la tasa de la última unidad de la base; ahorrar una deducción grande puede cruzar renglones (ver isr_ahorro_deduccion)."""
    tabla, base = tabla_106(b, f, meses), D(base)
    for li, ls, cuota, pct in reversed(tabla):
        if base >= li:
            return {"tasa_marginal": str(pct), "limite_inferior": str(li), "limite_superior": "" if ls is None else str(ls),
                    "cuota_fija": str(cuota)}
    return {"tasa_marginal": "0.00", "limite_inferior": "", "limite_superior": "", "cuota_fija": "0.00"}


def calc_isr_ahorro_deduccion(b, f, base, deduccion, meses="1"):
    """Ahorro exacto de una deducción en persona física: ISR de la base menos ISR de la base ya sin la deducción, con la misma tarifa
    (96, 106 o 152). Es lo que se ahorra de verdad aunque la deducción cruce renglones; la tasa marginal sólo es una aproximación."""
    tabla = tabla_106(b, f, meses)
    sin, con = isr_tarifa(D(base), tabla), isr_tarifa(max(D(base) - D(deduccion), D(0)), tabla)
    return {"isr_sin_deduccion": str(sin), "isr_con_deduccion": str(con), "ahorro": str(red(sin - con)),
            "tasa_marginal": calc_isr_tasa_marginal(b, f, base, meses)["tasa_marginal"]}


def calc_cfdi_plazo_cancelacion(b, f, tipo, ejercicio_emision):
    """CFF 29-A, cuarto párrafo (reforma DOF 07-nov-2025, en vigor el 1-ene-2026): un CFDI se cancela a más tardar en el mes de la declaración
    anual del ejercicio en que se expidió (persona moral, marzo; persona física, abril, del año siguiente) y si el receptor acepta.
    `f` es la fecha en que se cancela. El decreto no trae régimen transitorio: se aplica por la fecha de la cancelación a CFDI de
    cualquier ejercicio emisor (POR CONFIRMAR). Antes de 2026 la base no trae la regla y avisa."""
    mes = int(b.valor("CFDI_CANCELACION_MES_LIMITE_PM" if tipo == "pm" else "CFDI_CANCELACION_MES_LIMITE_PF", f))
    anio = int(ejercicio_emision) + 1
    ultimo = f"{anio}-{mes:02d}-{calendar.monthrange(anio, mes)[1]:02d}"
    return {"ultimo_dia": ultimo, "dentro_de_plazo": "si" if f <= ultimo else "no", "requiere_aceptacion_receptor": "si"}


def calc_poliza_nomina_desglosada(b, f, percepciones, isr_retenido="0", imss_obrero="0", imss_patron="0", sar_patron="0",
                                  infonavit_patron="0", tipo="sueldos"):
    """Nómina con cada pasivo en su cuenta (R-155 las mezclaba): ISR retenido (sueldos o asimilados), IMSS retenido al trabajador, y la
    provisión patronal de IMSS, SAR e Infonavit. Los conceptos se apuntan al código agrupador con CONTA_CONCEPTO_AGRUPADOR."""
    isr_concepto = {"sueldos": "isr_retenido_por_pagar", "asimilados": "isr_retenido_asimilados_por_pagar"}[tipo]
    neto = D(percepciones) - D(isr_retenido) - D(imss_obrero)
    return _poliza([("D", "sueldos_y_salarios", percepciones), ("D", "cuotas_patronales", imss_patron),
                    ("D", "aportaciones_sar", sar_patron), ("D", "aportaciones_infonavit", infonavit_patron),
                    ("H", "bancos", neto), ("H", isr_concepto, isr_retenido), ("H", "imss_retenido_trabajadores", imss_obrero),
                    ("H", "imss_patronal_por_pagar", imss_patron), ("H", "sar_por_pagar", sar_patron),
                    ("H", "infonavit_por_pagar", infonavit_patron)])


# ---------- nota de crédito emitida de una persona física RESICO (pedido de Timbra, NC) ----------
def calc_nc_resico_pf(b, f, nc_base, nc_iva, metodo, total_base_original, cobrado_original, cobrado_mes, cliente="otro",
                      ingresos_acumulados="0"):
    """CRITERIO (la ley no regula la nota de crédito del RESICO PF; ver R-195). Base de caja: la ISR del 113-E y el IVA del 1-B se causan al
    COBRAR, así que una nota de crédito sólo resta lo que ya se había cobrado. Se aplica primero al saldo por cobrar de la factura original
    (no cambia lo cobrado; el cobro futuro será menor) y sólo el excedente se resta de lo cobrado, en el mes de la nota. PUE = ya cobrada.
    Todos los importes van sin IVA salvo `nc_iva`. `f` es la fecha de emisión de la nota."""
    nc, total = D(nc_base), D(total_base_original)
    cobrado = total if metodo == "pue" else D(cobrado_original)
    if metodo not in ("pue", "ppd") or nc <= 0 or nc > total or not D(0) <= cobrado <= total:
        raise ValueError("Revisa metodo (pue o ppd), que la nota no pase de la factura y que lo cobrado esté entre 0 y el total")
    reduccion = max(D(0), nc - (total - cobrado))
    neto = D(cobrado_mes) - reduccion
    isr = calc_resico_pf_mensual(b, f, max(neto, D(0))) if neto > 0 else "0.00"
    tope = b.valor("RESICO_PF_TOPE_ANUAL", f)
    iva_restado = red(D(nc_iva) * reduccion / nc)
    return {"reduccion_del_cobrado": str(red(reduccion)), "cobrado_neto_del_mes": str(red(max(neto, D(0)))),
            "isr_del_mes": str(isr), "excedente_sin_aplicar": str(red(max(-neto, D(0)))),
            "iva_que_se_resta": str(iva_restado), "iva_que_baja_el_cobro_futuro": str(red(D(nc_iva) - iva_restado)),
            "retencion_que_se_revierte": str(red(reduccion * b.valor("RESICO_PF_RETENCION_PM", f) / 100)) if cliente == "persona_moral" else "0.00",
            "rebasa_tope_sin_nota": "si" if D(ingresos_acumulados) > tope else "no",
            "rebasa_tope_con_nota": "si" if D(ingresos_acumulados) - reduccion > tope else "no"}


# ---------- derecho fiscal-penal (CFF 108, 113 Bis, 69-B) ----------
def _meses(x):
    return format(x.normalize(), "f")


def calc_cff_defraudacion_pena(b, f, monto="", calificado="no"):
    """CFF 108: pena de la defraudación fiscal según el monto defraudado en un mismo ejercicio (sin contar pagos provisionales). Sin monto
    determinable: de 3 meses a 6 años. Calificado (documentos falsos, datos falsos para acreditar, omitir contribuciones retenidas, etc.):
    la pena sube una mitad. La restitución inmediata en una sola exhibición PUEDE atenuarla hasta 50 %: es facultad del juez y no se calcula.
    Describe la pena que la ley prevé; que haya delito lo decide una autoridad (se requiere engaño o aprovechamiento de error)."""
    penas = {t: (D(a), D(c)) for t, a, c in b.valor("CFF_DEFRAUDACION_PENAS", f)}
    tope1, tope2 = b.valor("CFF_DEFRAUDACION_TOPES", f)[0]
    if monto == "":
        tramo = "sin_cuantia"
    elif D(monto) <= tope1:
        tramo = "fraccion_i"
    elif D(monto) <= tope2:
        tramo = "fraccion_ii"
    else:
        tramo = "fraccion_iii"
    mn, mx = penas[tramo]
    ajustes = {a: D(v) for a, v in b.valor("CFF_DEFRAUDACION_AJUSTES_PCT", f)}
    if calificado == "si":
        factor = 1 + ajustes["calificado_aumento"] / 100
        mn, mx = mn * factor, mx * factor
    return {"tramo": tramo, "prision_minima_meses": _meses(mn), "prision_maxima_meses": _meses(mx),
            "atenuacion_maxima_pct": _meses(ajustes["restitucion_atenuacion_maxima"])}


def calc_cff_113bis_pena(b, f, conducta, comprobante):
    """CFF 113 Bis: 2 a 9 años de prisión por expedir, enajenar, comprar o adquirir comprobantes que amparan operaciones inexistentes, falsas
    o actos simulados; el segundo párrafo (DOF 07-nov-2025) agrega «dar efectos fiscales» a comprobantes FALSOS. Sólo con querella de la SHCP."""
    if conducta not in ("expedir", "enajenar", "comprar", "adquirir", "dar_efectos"):
        raise ValueError("conducta: expedir, enajenar, comprar, adquirir o dar_efectos")
    if comprobante not in ("operaciones_inexistentes", "falso"):
        raise ValueError("comprobante: operaciones_inexistentes o falso")
    mn, mx = b.valor("CFF_113BIS_PENA", f)[0]
    tipificado = conducta != "dar_efectos" or comprobante == "falso"
    return {"tipificada_esa_conducta": "si" if tipificado else "no", "prision_minima_meses": str(mn.normalize()) if tipificado else "",
            "prision_maxima_meses": str(mx.normalize()) if tipificado else "", "requiere_querella_shcp": "si" if tipificado else ""}


def calc_efos_plazo_receptor(b, f, publicacion_listado):
    """CFF 69-B, séptimo párrafo (el de «treinta días»): quien dio efectos fiscales a comprobantes de un contribuyente en el listado DEFINITIVO
    tiene 30 días siguientes a la publicación para acreditar la operación o corregir su situación con complementarias. Se cuentan como días
    del CFF 12 (hábiles; R-178). Después, la autoridad determina créditos y las operaciones se consideran actos simulados para los delitos."""
    dias = {c: int(d) for c, d in b.valor("CFF_69B_PLAZOS_DIAS", f)}["acreditar_o_corregir_receptor"]
    return {"vence": calc_plazo_dias_habiles(b, f, publicacion_listado, dias)["vence"], "dias_habiles": str(dias)}


def calc_efos_efectos_receptor(b, f, monto_sin_iva, iva_acreditado, acredito_materialidad, regimen="pm"):
    """CRITERIO. Si quien deduce y acredita con comprobantes de un 69-B DEFINITIVO no acredita la operación ni se corrige, la autoridad determina
    créditos: aquí una estimación del impuesto omitido, sin actualización ni recargos ni multas (ISR de personas morales a la tasa del art. 9 sobre lo
    deducido, más el IVA acreditado). Con eso se ve en qué fracción del CFF 108 caería el monto SI se configurara defraudación (para eso hace falta
    engaño; la presunción es del 69-B y no de este cálculo). Personas físicas: la tarifa progresiva depende del resto de sus ingresos, no se calcula."""
    if regimen != "pm":
        raise ValueError("Sólo se estima para personas morales: en personas físicas el ISR omitido depende de la tarifa y del resto de sus ingresos")
    if acredito_materialidad == "si":
        return {"isr_omitido": "0.00", "iva_omitido": "0.00", "impuesto_omitido_total": "0.00", "tramo_cff_108": ""}
    isr = red(D(monto_sin_iva) * b.valor("ISR_PM_TASA", f) / 100)
    total = isr + red(D(iva_acreditado))
    return {"isr_omitido": str(isr), "iva_omitido": str(red(D(iva_acreditado))), "impuesto_omitido_total": str(total),
            "tramo_cff_108": calc_cff_defraudacion_pena(b, f, str(total))["tramo"]}


# ---------- comercio exterior, sociedades y estados financieros (plan de 8 fases, fase 6) ----------
def calc_contribuciones_importacion(b, f, valor_aduana, tasa_igi, regimen="definitiva", otras_contribuciones="0.00", trato=None):
    """Importación: IGI (tasa de la LIGIE o de un tratado, la da quien captura), DTA (LFD 49 fr. I u II, con la cuota de la fr. III
    como mínimo) e IVA (LIVA 27: valor en aduana + IGI + DTA + demás contribuciones, por la tasa general). Al centavo: el pedimento
    redondea cada contribución con las reglas de su Anexo 22, que no se cargan aquí."""
    v = D(valor_aduana)
    igi = red(v * D(tasa_igi) / 100)
    millar = {"definitiva": "DTA_TASA_GENERAL_MILLAR", "temporal_activo_fijo": "DTA_TASA_ACTIVO_FIJO_IMMEX_MILLAR"}
    if regimen not in millar:
        raise SinValor(f"régimen {regimen!r}: solo definitiva o temporal_activo_fijo (las cuotas fijas de la LFD 49 se actualizan por el Anexo 19)")
    if trato == "tmec":  # mercancía originaria con trato T-MEC: arancel de la Lista de México (0 para EE. UU.) y DTA de cuota fija
        if D(tasa_igi) != 0:
            raise SinValor("trato T-MEC: la Lista de México (Anexo 2-B) da 0 a toda mercancía originaria de EE. UU.; revisa la tasa")
        dta = red(b.valor("DTA_CUOTA_FIJA_TRATADO", f))
    elif trato is not None:
        raise SinValor(f"trato {trato!r}: solo «tmec» está cargado")
    else:
        dta = red(v * b.valor(millar[regimen], f) / 1000)
        minimo = b.valor("DTA_CUOTA_MINIMA", f)
        if dta < minimo:
            dta = minimo
    base_iva = v + igi + dta + D(otras_contribuciones)
    iva = red(base_iva * b.valor("IVA_TASA_GENERAL", f) / 100)
    return {"igi": str(igi), "dta": str(dta), "base_iva": str(red(base_iva)), "iva": str(iva), "total": str(igi + dta + iva)}


# ---------- T-MEC (México - Estados Unidos - Canadá) ----------
def _pct2(x):
    return D(x).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def calc_tmec_vcr(b, f, metodo, base, vmno, umbral_pct):
    """T-MEC art. 4.5: valor de contenido regional. Valor de transacción: (VT − VMNO) / VT × 100; costo neto: (CN − VMNO) / CN × 100.
    El umbral lo da la regla de origen específica de la fracción (Anexo 4-B), no hay uno general."""
    if metodo not in ("valor_transaccion", "costo_neto"):
        raise SinValor("método: valor_transaccion o costo_neto (art. 4.5.2 y 4.5.3)")
    base, vmno = D(base), D(vmno)
    if base <= 0 or vmno < 0 or vmno > base:
        raise SinValor("la base (VT o CN) debe ser positiva y el VMNO estar entre 0 y la base")
    vcr = _pct2((base - vmno) / base * 100)
    return {"vcr_pct": str(vcr), "cumple": "si" if vcr >= D(umbral_pct) else "no"}


def calc_tmec_de_minimis(b, f, vmn_sin_cambio, base):
    """T-MEC art. 4.12: la mercancía sigue siendo originaria si los materiales no originarios que NO cumplen el cambio de
    clasificación no pasan del 10 % del valor de transacción (sin el flete internacional) o del costo total."""
    base = D(base)
    if base <= 0:
        raise SinValor("la base debe ser positiva")
    pct = _pct2(D(vmn_sin_cambio) / base * 100)
    tope = b.valor("TMEC_DE_MINIMIS_PCT", f)
    return {"pct": str(pct), "tope_pct": str(_pct2(tope)), "cumple": "si" if D(vmn_sin_cambio) * 100 <= base * D(tope) else "no"}


def calc_tmec_plazos(b, f, fecha_importacion, fecha_certificacion):
    """T-MEC: hasta cuándo aceptar la certificación (art. 5.3.6), pedir el trato después de importar (art. 5.11.2) y conservar
    los registros (art. 5.8.1). Fechas AAAA-MM-DD."""
    imp, cert = dt.date.fromisoformat(fecha_importacion), dt.date.fromisoformat(fecha_certificacion)
    vig = _mas_meses(cert, 12 * int(b.valor("TMEC_CERTIFICACION_VIGENCIA_ANIOS", f)))
    return {"certificacion_aceptada_hasta": vig.isoformat(),
            "certificacion_vigente_al_importar": "si" if cert <= imp <= vig else "no",
            "solicitud_posterior_hasta": _mas_meses(imp, 12 * int(b.valor("TMEC_SOLICITUD_POSTERIOR_ANIOS", f))).isoformat(),
            "conservar_hasta": _mas_meses(imp, 12 * int(b.valor("TMEC_CONSERVACION_REGISTROS_ANIOS", f))).isoformat()}


def calc_tmec_entrega_rapida(b, f, pais_importador, valor):
    """T-MEC art. 7.8: montos mínimos del tratado para un envío de entrega rápida (valor en la moneda del país importador)."""
    tabla = {r[0]: r for r in b.valor("TMEC_ENTREGA_RAPIDA_TABLA", f)}
    if pais_importador not in tabla:
        raise SinValor(f"país {pais_importador!r}: MEX, USA o CAN")
    _p, moneda, sin_arancel, sin_impuesto, simplificado = tabla[pais_importador]
    v = D(valor)
    r = {"moneda": moneda, "sin_aranceles": "si" if v <= D(sin_arancel) else "no", "sin_impuestos": "si" if v <= D(sin_impuesto) else "no",
         "tramite_simplificado": "si" if v < D(simplificado) else "no"}
    if pais_importador == "USA":
        r["aviso"] = "EE. UU. suspendió su monto de 800 USD para todos los países (2025): por confirmar en su fuente oficial"
    return r


def calc_reserva_legal(b, f, utilidad_neta, capital_social, reserva_actual="0.00", tipo_sociedad="sa"):
    """LGSM 20: separar al menos el 5 % de la utilidad neta del ejercicio hasta que la reserva llegue a la quinta parte del capital social.
    La sociedad por acciones simplificada no está obligada."""
    tope = red(D(capital_social) * b.valor("LGSM_RESERVA_LEGAL_TOPE_PCT_CAPITAL", f) / 100)
    if tipo_sociedad == "sas" or D(utilidad_neta) <= 0:
        return {"separar_minimo": "0.00", "reserva_despues": str(red(D(reserva_actual))), "tope": str(tope)}
    falta = max(D(0), tope - D(reserva_actual))
    separar = min(red(D(utilidad_neta) * b.valor("LGSM_RESERVA_LEGAL_PCT", f) / 100), falta)
    return {"separar_minimo": str(red(separar)), "reserva_despues": str(red(D(reserva_actual) + separar)), "tope": str(tope)}


def calc_estados_financieros_obligatorios(b, f, tipo_sociedad, cierre_ejercicio):
    """LGSM 172 (S.A.; el art. 86 no lo extiende a la S. de R.L.), 181 (asamblea ordinaria dentro de los 4 meses siguientes al cierre)
    y 272 (S.A.S.: informe anual de situación financiera en el sistema electrónico de la Secretaría de Economía)."""
    cierre = dt.date.fromisoformat(cierre_ejercicio)
    meses = int(b.valor("LGSM_ASAMBLEA_ANUAL_MESES", f))
    limite = _mas_meses(cierre, meses)
    if tipo_sociedad == "sa":
        return {"estados": "situacion_financiera;resultados;cambios_situacion_financiera;cambios_capital;notas;politicas_contables;informe_administradores;informe_comisarios",
                "fundamento": "LGSM 172", "aprobar_a_mas_tardar": limite.isoformat()}
    if tipo_sociedad == "sas":
        return {"estados": "situacion_financiera_anual_publicada_en_sistema_se", "fundamento": "LGSM 272", "aprobar_a_mas_tardar": ""}
    if tipo_sociedad == "srl":
        return {"estados": "", "fundamento": "LGSM 86 (no remite al 172: lo fijan los estatutos)", "aprobar_a_mas_tardar": ""}
    raise SinValor(f"tipo de sociedad {tipo_sociedad!r}: solo sa, srl o sas")


# ---------- civil y mercantil (plan de 8 fases, fase 6) ----------
def calc_interes_legal(b, f, monto, vencimiento, pago, materia="civil"):
    """Interés legal cuando no se pactó: CCF 2395 (civil, 9 % anual) o CCom 362 (mora mercantil, 6 % anual, desde el día siguiente
    al vencimiento). Interés simple sobre año de 365 días (criterio: ninguno de los dos códigos fija la base)."""
    pid = {"civil": "CCF_INTERES_LEGAL_PCT", "mercantil": "CCOM_INTERES_MORATORIO_LEGAL_PCT"}
    if materia not in pid:
        raise SinValor(f"materia {materia!r}: solo civil o mercantil")
    dias = max(0, (dt.date.fromisoformat(pago) - dt.date.fromisoformat(vencimiento)).days)
    tasa = b.valor(pid[materia], f)
    return {"dias": str(dias), "tasa_anual": str(tasa), "interes": str(red(D(monto) * tasa / 100 * dias / 365))}


def calc_conservacion_documentos(b, f, fecha_operacion, fecha_declaracion):
    """Hasta cuándo se guarda: CFF 30 (5 años desde la declaración relacionada) y CCom 38 (10 años como mínimo; se cuentan desde
    la operación, criterio). Gana el plazo más largo."""
    fiscal = _mas_meses(dt.date.fromisoformat(fecha_declaracion), 12 * int(b.valor("CFF_CONSERVACION_ANIOS", f)))
    mercantil = _mas_meses(dt.date.fromisoformat(fecha_operacion), 12 * int(b.valor("CCOM_CONSERVACION_ANIOS", f)))
    return {"fiscal_hasta": fiscal.isoformat(), "mercantil_hasta": mercantil.isoformat(), "conservar_hasta": max(fiscal, mercantil).isoformat()}


# ---------- medios de defensa (después del plan de 8 fases) ----------
def calc_medio_defensa(b, f, medio, surte_efectos, monto=None, fecha_emision=None):
    """Plazo para impugnar: recurso de revocación (CFF 121, días hábiles del CFF 12: se calcula el vencimiento), juicio de nulidad
    (LFPCA 13 y 58-2; vía sumaria si el importe no pasa de 30 UMA anuales a la emisión) y amparo (LAmp 17). En nulidad y amparo
    cuentan los días hábiles del TFJA y del Poder Judicial, que no están cargados: se da el número de días, no la fecha."""
    if medio == "revocacion":
        dias = int(b.valor("CFF_REVOCACION_PLAZO_DIAS", f))
        r = calc_plazo_dias_habiles(b, f, surte_efectos, dias)
        return {"plazo_dias_habiles": str(dias), "via": "", "vence": r["vence"], "aviso": r["aviso"]}
    if medio == "nulidad":
        dias = int(b.valor("LFPCA_DEMANDA_PLAZO_DIAS", f))
        via = ""
        if monto is not None:
            fe = fecha_emision or f
            tope = b.valor("LFPCA_SUMARIA_VECES_UMA_ANUAL", fe) * b.valor("UMA_ANUAL", fe)
            via = "sumaria" if D(monto) <= tope else "ordinaria"
        return {"plazo_dias_habiles": str(dias), "via": via, "vence": "", "aviso": "Calendario del TFJA no cargado: cuenta los días hábiles del Tribunal."}
    if medio == "amparo":
        dias = int(b.valor("LAMP_PLAZO_DIAS", f))
        return {"plazo_dias_habiles": str(dias), "via": "", "vence": "", "aviso": "Días inhábiles de la Ley de Amparo (art. 19) no cargados."}
    raise SinValor(f"medio {medio!r}: solo revocacion, nulidad o amparo")


# ---------- tiempo extra y prima dominical (después del plan de 8 fases) ----------
def calc_horas_extra(b, f, salario_hora, horas_extra_semana, salario_minimo="no"):
    """LFT 66 y 68 (reforma DOF 01-05-2026: tope gradual de horas dobles por semana; las que lo pasan se pagan triples, hasta 4)
    y LISR 93 fr. I: del tiempo doble se exenta todo si gana el salario mínimo; si no, el 50 % sin pasar de 5 UMA por semana."""
    h, sh = D(horas_extra_semana), D(salario_hora)
    limite = b.valor("LFT_HORAS_EXTRA_DOBLES_SEMANA", f)
    dobles = min(h, limite)
    triples = h - dobles
    pago_d, pago_t = red(dobles * sh * 2), red(triples * sh * 3)
    try:
        excede = "si" if triples > b.valor("LFT_HORAS_EXTRA_TRIPLES_MAX_SEMANA", f) else "no"
    except SinValor:
        excede = ""
    if salario_minimo == "si":
        exento = pago_d
    else:
        exento = min(red(pago_d * b.valor("LISR_EXENTO_TIEMPO_EXTRA_PCT", f) / 100),
                     red(b.valor("LISR_EXENTO_TIEMPO_EXTRA_VECES_UMA", f) * b.valor("UMA_DIARIA", f)))
    total = pago_d + pago_t
    return {"horas_dobles": str(dobles), "horas_triples": str(triples), "pago_dobles": str(pago_d), "pago_triples": str(pago_t),
            "total": str(total), "exento_isr": str(exento), "gravado_isr": str(total - exento), "excede_maximo_legal": excede}


def calc_prima_dominical(b, f, salario_diario, domingos):
    """LFT 71 (prima de al menos 25 % del salario diario por domingo laborado) y LISR 93 fr. XIV (exenta hasta 1 UMA por domingo)."""
    n = int(domingos)
    prima = red(D(salario_diario) * b.valor("LFT_PRIMA_DOMINICAL_PCT", f) / 100 * n)
    exento = min(prima, red(b.valor("EXENTO_PRIMA_DOMINICAL_VECES_UMA", f) * b.valor("UMA_DIARIA", f) * n))
    return {"prima": str(prima), "exento_isr": str(exento), "gravado_isr": str(prima - exento)}


# ---------- multas por omisión (después del plan de 8 fases) ----------
def calc_multa_omision(b, f, omitido, momento):
    """CFF 76 y LFDC 17: multa por omitir contribuciones (no de comercio exterior) según el momento en que se paga.
    espontaneo: sin multa (CFF 73); antes_acta_final: 20 %; despues_acta_final: 30 %; determinada: 55 % a 75 %;
    pago_45_dias: la de la resolución menos 20 % de lo omitido."""
    o = D(omitido)
    if momento == "espontaneo":
        a = z = D(0)
    elif momento == "antes_acta_final":
        a = z = b.valor("LFDC_MULTA_AUTOCORRECCION_PCT", f)
    elif momento == "despues_acta_final":
        a = z = b.valor("LFDC_MULTA_DESPUES_ACTA_PCT", f)
    elif momento in ("determinada", "pago_45_dias"):
        a, z = b.valor("CFF_MULTA_OMISION_MIN_PCT", f), b.valor("CFF_MULTA_OMISION_MAX_PCT", f)
        if momento == "pago_45_dias":
            r = b.valor("CFF_MULTA_REDUCCION_45_DIAS_PCT", f)
            a, z = a - r, z - r
    else:
        raise SinValor(f"momento {momento!r}: espontaneo, antes_acta_final, despues_acta_final, determinada o pago_45_dias")
    return {"multa_minima": str(red(o * a / 100)), "multa_maxima": str(red(o * z / 100))}


# ---------- IEPS ad valorem (después del plan de 8 fases) ----------
def calc_ieps_ad_valorem(b, f, concepto, valor):
    """LIEPS 2: tasa ad valorem del bien o servicio sobre el valor del acto (sin IVA). Las cuotas por litro, por cigarro o por
    tonelada se actualizan cada año por acuerdo en el DOF y no se calculan aquí."""
    tasas = {c: D(t) for c, t in b.valor("IEPS_TASAS_AD_VALOREM", f)}
    if concepto not in tasas:
        raise SinValor(f"IEPS: concepto {concepto!r} sin tasa ad valorem cargada")
    return {"tasa": str(tasas[concepto]), "ieps": str(red(D(valor) * tasas[concepto] / 100))}


CALC = {k[5:]: v for k, v in globals().items() if k.startswith("calc_")}


# ---------- comandos ----------
def probar(b):
    ok = falla = pendiente = 0
    for r in b.r:
        for c in r.get("casos", []):
            etiqueta = f"{r['id']} · {c['nombre']}"
            try:
                res = CALC[c.get("calculadora", r.get("calculadora"))](b, c["fecha"], **c.get("entradas", {}))
                res = {k: str(v) for k, v in res.items()} if isinstance(res, dict) else str(res)
                bien = "espera_error" not in c and res == c.get("esperado")
            except SinValor as e:
                res, bien = f"SinValor ({e})", c.get("espera_error") == "SinValor"
            if bien:
                ok += 1
                marca = "PASA*    " if c.get("confirmado") is False else "PASA     "
                print(f"  {marca}{etiqueta} → {res}")
            elif c.get("confirmado") is False:
                pendiente += 1
                print(f"  PENDIENTE {etiqueta} → {res} (esperado {c.get('esperado')})")
            else:
                falla += 1
                print(f"  FALLA    {etiqueta} → {res} (esperado {c.get('esperado', c.get('espera_error'))})")
    print(f"\n{ok} pasan · {falla} fallan · {pendiente} pendientes   (* = pasa contra un esperado aún no confirmado)")
    return falla == 0


def vigencias(b, fecha):
    hoy = dt.date.today().isoformat()
    sin, arr = [], []
    for pid, p in b.p.items():
        try:
            if b.detalle(pid, fecha)["estado"] == "arrastrado":
                arr.append(pid)
        except SinValor:
            prop = [v for v in p.get("valores", []) if v.get("estado") in ESTADOS_NO_APLICABLES]
            sin.append(f"{pid}: {p['nombre']}" + (f"  · reforma pendiente ({prop[0]['estado']}): {prop[0]['valor']}" if prop else ""))
    print(f"VENCEN al {fecha} (la app avisa y no calcula):\n  - " + "\n  - ".join(sin or ["nada"]))
    print(f"\nSe ARRASTRAN al {fecha} (se calcula como estimación hasta cargar el valor nuevo):\n  - " + "\n  - ".join(arr or ["nada"]))
    rev = [f"{pid} (desde {p['revisar_antes']})" for pid, p in b.p.items() if p.get("revisar_antes") and p["revisar_antes"] <= hoy]
    print(f"\nPOR REVISAR hoy ({hoy}):\n  - " + "\n  - ".join(rev or ["nada"]))


def a_json(x):
    if isinstance(x, D):
        return str(x)
    if isinstance(x, list):
        return [a_json(i) for i in x]
    if isinstance(x, dict):
        return {k: a_json(v) for k, v in x.items()}
    return x


def exportar(b, desde, hasta):
    """Un bloque por mes (fecha = último día del mes). Es lo que debe regresar GET /api/fiscal/parametros."""
    y, m = map(int, desde.split("-"))
    y2, m2 = map(int, hasta.split("-"))
    out = {"version_motor": VERSION_MOTOR, "meses": {}}
    while (y, m) <= (y2, m2):
        fin = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).isoformat()
        mes = {}
        for pid in b.p:
            try:
                d = b.detalle(pid, fin)
                mes[pid] = {k: a_json(v) for k, v in d.items() if v is not None}
            except SinValor:
                mes[pid] = {"estado": "sin_valor"}
        out["meses"][f"{y:04d}-{m:02d}"] = mes
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main(args):
    for flujo in (sys.stdout, sys.stderr):  # la consola de Windows (cp1252) no imprime «→»
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8")
    if not args or args[0] == "probar":
        sys.exit(0 if probar(Base()) else 1)
    cmd = args[0]
    if cmd == "valor":
        d = Base().detalle(args[1], args[2])
        print(json.dumps({k: a_json(v) for k, v in d.items()}, ensure_ascii=False, indent=1))
    elif cmd == "impacto":
        params, reglas = Base().impacto(args[1])
        print("Parámetros que cambian solos:", ", ".join(params) or "ninguno")
        print("Reglas a re-probar:\n  " + "\n  ".join(reglas))
    elif cmd == "vigencias":
        vigencias(Base(), args[1])
    elif cmd == "simular":
        cambios, fecha = dict(a.split("=") for a in args[1:-1]), args[-1]
        real, sim = Base(), Base(simular=cambios, propuestas=True)
        print(f"Simulación al {fecha} con {cambios}:")
        for pid in sorted({d for c in cambios for d in real.impacto(c)[0]} | set(cambios)):
            try:
                antes = real.valor(pid, fecha)
            except SinValor:
                antes = "sin valor"
            print(f"  {pid}: {antes} → {sim.valor(pid, fecha)}")
    elif cmd == "exportar":
        exportar(Base(), args[1], args[2] if len(args) > 2 else args[1])
    else:
        print(__doc__)


def cli():
    """Comando `timbra-reglas`: probar | valor | impacto | vigencias | simular | exportar."""
    main(sys.argv[1:])


if __name__ == "__main__":
    cli()
