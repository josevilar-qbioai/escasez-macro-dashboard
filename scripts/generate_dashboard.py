#!/usr/bin/env python3
"""
Genera docs/index.html — Dashboard Validación Tesis Escasez y Resiliencia
Sin dependencias externas. Lee historico/macro_snapshot.json.
Uso: python3 scripts/generate_dashboard.py
"""
import json, math, os, sys
import datetime as _dt
from datetime import datetime
from pathlib import Path

ROOT     = Path(__file__).parent.parent
SNAP     = ROOT / "historico" / "macro_snapshot.json"
OUT_DIR  = ROOT / "docs"
OUT_FILE = OUT_DIR / "index.html"

# ── Cargar datos ──────────────────────────────────────────────────────────────
if not SNAP.exists():
    print(f"ERROR: {SNAP} no existe. Ejecuta primero macro_recorder.py")
    sys.exit(1)

with open(SNAP, encoding="utf-8") as f:
    snap = json.load(f)

ind     = snap.get("indicadores", {})
updated = snap.get("updated", "—")

# ── Helpers ───────────────────────────────────────────────────────────────────
def gv(k):
    """(valor, chg_1m, nombre)"""
    v = ind.get(k, {})
    return v.get("valor"), v.get("chg_1mes"), v.get("nombre", k)

def num_es(v, dec=2):
    """9491.35 -> 9.491,35. Punto para los miles y coma para los decimales. Antes se
    cambiaba la coma por punto y quedaban dos puntos: 9.491.35."""
    return f"{v:,.{dec}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def fval(v, dec=2, unit=""):
    if v is None: return "—"
    return f"{num_es(v, dec)}{unit}"

def fchg(c, unit="%"):
    if c is None: return '<span style="color:#888">—</span>'
    col = "#6cc08a" if c >= 0 else "#d96a5e"
    sign = "+" if c >= 0 else ""
    return f'<span style="color:{col}">{sign}{num_es(abs(c), 1) if c >= 0 else "−" + num_es(abs(c), 1)}{unit}</span>'


# ── Motor de disparo por desviación ───────────────────────────────────────────
# Antes cada señal se encendía con una subida de un 2 o un 3 % en un mes. Un mes
# bueno no es una tendencia, así que ahora hay dos formas de encenderse:
#   · desviación: la variable está a 1,5σ o más de su media de 10 años
#   · tendencia:  el interanual va en la dirección de la tesis en dos lecturas seguidas
# Para un precio la variable NO es el nivel, que no vuelve a su media y estaría
# siempre disparado, sino el retorno a 12 meses, comparado con la distribución de
# los retornos a 12 meses de los últimos 10 años. Para el VIX y la pendiente de
# tipos, que sí revierten, la variable es el nivel y se conserva su umbral.
SERIES_DIR = ROOT / "historico" / "series"
SESIONES_ANIO = 252
Z_UMBRAL = 1.5
DIAS_CICLO = {"diaria": 5, "semanal": 21, "mensual": 70, "trimestral": 200, "anual": 460}


def leer_serie(clave):
    if clave == "SPREAD":   # derivada: no se descarga, es 10 años menos 13 semanas
        a, b = dict(leer_serie("US10Y")), dict(leer_serie("US13W"))
        return [(f, a[f] - b[f]) for f in sorted(set(a) & set(b))]
    f = SERIES_DIR / f"{clave}.csv"
    if not f.exists():
        return []
    out = []
    for i, ln in enumerate(f.read_text(encoding="utf-8").splitlines()):
        if i == 0 or not ln.strip():
            continue
        fecha, _, val = ln.partition(",")
        try:
            out.append((fecha, float(val)))
        except ValueError:
            pass
    return out


def _stats(xs):
    n = len(xs)
    if n < 2:
        return None, None
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m, math.sqrt(var)


def _anios(pts):
    try:
        d0 = _dt.date.fromisoformat(pts[0][0])
        d1 = _dt.date.fromisoformat(pts[-1][0])
        return round((d1 - d0).days / 365.25, 1)
    except (ValueError, IndexError):
        return 0.0


def retornos(pts, dias=365):
    """Retornos a `dias` naturales. La ventana va por FECHA, no por número de filas:
    una serie diaria de cripto tiene 365 filas al año y una mensual de FRED tiene 12,
    así que contar filas daría ventanas de meses o de décadas según la serie."""
    fechas = [f for f, _ in pts]
    vals = [v for _, v in pts]
    out, j = [], 0
    for i, f in enumerate(fechas):
        try:
            objetivo = (_dt.date.fromisoformat(f) - _dt.timedelta(days=dias)).isoformat()
        except ValueError:
            continue
        while j + 1 < len(fechas) and fechas[j + 1] <= objetivo:
            j += 1
        if fechas[j] <= objetivo and vals[j]:
            out.append((f, vals[i] / vals[j] - 1))
    return out


def z_retorno(clave, dias=365):
    """z del retorno a 12 meses frente a la distribución de retornos a 12 meses."""
    pts = leer_serie(clave)
    if len(pts) < 30:
        return None
    rets = retornos(pts, dias)
    if len(rets) < 60:
        return None
    m, s = _stats([x for _, x in rets])
    if not s:
        return None
    return {"z": (rets[-1][1] - m) / s, "r12": rets[-1][1], "fecha": pts[-1][0],
            "n_obs": len(rets), "anios": _anios(pts), "tipo": "retorno"}


def z_nivel(clave, dias=None):
    """z del nivel frente a su media. Para variables que sí revierten a la media."""
    pts = leer_serie(clave)
    if len(pts) < 30:
        return None
    sub = pts[-dias:] if dias else pts
    vals = [v for _, v in sub]
    m, s = _stats(vals)
    if not s:
        return None
    return {"z": (vals[-1] - m) / s, "nivel": vals[-1], "fecha": pts[-1][0],
            "n_obs": len(vals), "anios": _anios(sub), "tipo": "nivel"}


def z_diferencia(clave_a, clave_b, dias=365):
    """z de la diferencia entre los retornos a 12 meses de dos series."""
    a, b = dict(leer_serie(clave_a)), dict(leer_serie(clave_b))
    comunes = sorted(set(a) & set(b))
    if len(comunes) < 30:
        return None
    ra = dict(retornos([(f, a[f]) for f in comunes], dias))
    rb = dict(retornos([(f, b[f]) for f in comunes], dias))
    fechas = sorted(set(ra) & set(rb))
    difs = [ra[f] - rb[f] for f in fechas]
    if len(difs) < 60:
        return None
    m, s = _stats(difs)
    if not s:
        return None
    return {"z": (difs[-1] - m) / s, "r12": difs[-1], "fecha": fechas[-1],
            "n_obs": len(difs), "anios": _anios([(f, 0) for f in comunes]), "tipo": "diferencia"}


def fila_anterior():
    """Última fila guardada de serie.jsonl que no sea la de hoy."""
    f = ROOT / "historico" / "serie.jsonl"
    if not f.exists():
        return {}
    hoy = _dt.date.today().isoformat()
    prev = {}
    for ln in f.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            row = json.loads(ln)
        except ValueError:
            continue
        if row.get("fecha_dato") != hoy:
            prev = row
    return prev


PREV = fila_anterior()
PREV_R12 = (PREV.get("r12") or {}) if isinstance(PREV.get("r12"), dict) else {}


def atrasada(fecha, ciclo):
    if not fecha:
        return True
    try:
        d = _dt.date.fromisoformat(fecha)
    except ValueError:
        return True
    return (_dt.date.today() - d).days > DIAS_CICLO.get(ciclo, 70)


# sid, pilar, etiqueta, clave, modo, dirección, evidencia, ciclo, decimales, unidad
SENALES_DEF = [
    ("S1",  "AUTOREPLICACIÓN IA", "SOX Semiconductores", "SOX",     "retorno",    +1, "M", "diaria", 2, ""),
    ("S2",  "AUTOREPLICACIÓN IA", "NASDAQ Tech",         "NASDAQ",  "retorno",    +1, "M", "diaria", 0, ""),
    ("S3",  "AUTOREPLICACIÓN IA", "ROBO Robótica",       "ROBO",    "retorno",    +1, "M", "diaria", 2, ""),
    ("S4",  "AUTOREPLICACIÓN IA", "QTUM Cuántica",       "QTUM",    "retorno",    +1, "M", "diaria", 2, ""),
    ("S5",  "ESCASEZ DIGITAL",    "BTC momentum",        "BTC",     "retorno",    +1, "M", "diaria", 0, "€"),
    ("S6",  "ESCASEZ DIGITAL",    "BTC frente a NASDAQ", "BTC",     "diferencia", +1, "D", "diaria", 0, ""),
    ("S7",  "ENERGÍA Y RED",      "Uranio (Cameco)",     "URANIUM", "retorno",    +1, "M", "diaria", 2, "$"),
    ("S8",  "ENERGÍA Y RED",      "XLU Utilities",       "XLU",     "retorno",    +1, "M", "diaria", 2, "$"),
    ("S9",  "ESCASEZ FÍSICA",     "Cobre",               "COPPER",  "retorno",    +1, "M", "diaria", 3, "$"),
    ("S10", "ESCASEZ FÍSICA",     "Oro",                 "GOLD",    "retorno",    +1, "M", "diaria", 0, "$"),
    ("S11", "RESILIENCIA",        "Pendiente 10Y − 13W", "SPREAD",  "umbral",     +1, "D", "diaria", 2, "%"),
    ("S12", "RESILIENCIA",        "VIX Volatilidad",     "VIX",     "umbral",     -1, "M", "diaria", 1, ""),
]
UMBRALES = {"S11": ("> 0,3 %", lambda v: v is not None and v > 0.3),
            "S12": ("< 20", lambda v: v is not None and v < 20)}

senales = []
for sid, pilar, etiqueta, clave, modo, direccion, evid, ciclo, dec, unidad in SENALES_DEF:
    valor = ind.get(clave, {}).get("valor")
    fecha_v = ind.get(clave, {}).get("fecha")
    st = None
    if modo == "retorno":
        st = z_retorno(clave)
    elif modo == "diferencia":
        st = z_diferencia("BTC", "NASDAQ")
    r12 = (st or {}).get("r12")
    z = (st or {}).get("z")

    # tendencia: el interanual va en la dirección de la tesis en dos lecturas seguidas
    prev_r12 = PREV_R12.get(sid)
    tendencia = (r12 is not None and prev_r12 is not None
                 and r12 * direccion > 0 and prev_r12 * direccion > 0)
    desviacion = z is not None and z * direccion >= Z_UMBRAL

    if modo == "umbral":
        regla, test = UMBRALES[sid]
        nivel = z_nivel(clave)
        zn = (nivel or {}).get("z")
        activa = bool(test(valor))
        detalle = (f"nivel {valor:.2f}" if valor is not None else "sin valor")
        if zn is not None:
            detalle += f" · {zn:+.2f}σ frente a su media de 10 años"
        estado = "activa" if activa else "no_activa"
        if valor is None:
            estado = "sin_dato"
        fecha_s = fecha_v
    else:
        regla = "1,5σ o tendencia interanual en 2 lecturas"
        if st is None:
            estado, detalle, fecha_s = "sin_dato", "sin histórico suficiente para calcular σ", fecha_v
        else:
            estado = "activa" if (desviacion or tendencia) else "no_activa"
            porqué = []
            if desviacion:
                porqué.append("desviación")
            if tendencia:
                porqué.append("tendencia")
            detalle = (f"interanual {r12*100:+.1f} % · {z:+.2f}σ sobre {st['anios']} años"
                       + (" · " + " y ".join(porqué) if porqué else ""))
            fecha_s = st["fecha"]

    if estado != "sin_dato" and atrasada(fecha_s, ciclo):
        estado, detalle = "gris", (detalle + " · dato atrasado: no cuenta").strip(" ·")

    senales.append(dict(sid=sid, pilar=pilar, etiqueta=etiqueta, clave=clave, modo=modo,
                        evidencia=evid, ciclo=ciclo, valor=valor, dec=dec, unidad=unidad,
                        z=z, r12=r12, estado=estado, detalle=detalle, regla=regla,
                        fecha=fecha_s))

RECIENTES = [s for s in senales if s["estado"] in ("activa", "no_activa")]
ACTIVAS = [s for s in senales if s["estado"] == "activa"]
FUERA = [s["sid"] for s in senales if s["estado"] in ("gris", "sin_dato")]
recuento_txt = f"{len(ACTIVAS)} activas / {len(RECIENTES)} con dato reciente"
recuento_det = ("fuera del recuento: " + ", ".join(FUERA)) if FUERA else "todas las señales con dato reciente"
EVID_TXT = {"M": "M · medido", "D": "D · derivado", "E": "E · escenario"}

if os.environ.get("DASH_DEBUG"):
    for s in senales:
        print(f"  {s['sid']:4s} {s['etiqueta']:22s} {s['estado']:9s} {s['detalle']}")
    print(f"  → {recuento_txt} · {recuento_det}")

# ── Señales con las reglas antiguas (v1), solo para no romper la serie ──────────────────────────────────────────────────────────
sox_v,   sox_1m,  _  = gv("SOX")
cop_v,   cop_1m,  _  = gv("COPPER")
nas_v,   nas_1m,  _  = gv("NASDAQ")
robo_v,  robo_1m, _  = gv("ROBO")
qtum_v,  qtum_1m, _  = gv("QTUM")
btc_v,   btc_1m,  _  = gv("BTC")
ur_v,    ur_1m,   _  = gv("URANIUM")
xlu_v,   xlu_1m,  _  = gv("XLU")
gold_v,  gold_1m, _  = gv("GOLD")
sp_v,    sp_1m,   _  = gv("SPREAD")
vix_v,   vix_1m,  _  = gv("VIX")

sox_up   = sox_1m  is not None and sox_1m  >= 2
cop_up   = cop_1m  is not None and cop_1m  >= 2
nas_ok   = nas_1m  is not None and nas_1m  >= 2
robo_ok  = robo_1m is not None and robo_1m >= 2
qtum_ok  = qtum_1m is not None and qtum_1m >= 3
btc_mom  = btc_1m  is not None and btc_1m  >= 5
btc_beat = btc_1m  is not None and nas_1m  is not None and btc_1m > nas_1m
ur_ok    = ur_1m   is not None and ur_1m   >= 2
xlu_ok   = xlu_1m  is not None and xlu_1m  >= 1
gold_ok  = gold_1m is not None and gold_1m >= 2
spr_ok   = sp_v    is not None and sp_v    > 0.3
vix_ok   = vix_v   is not None and vix_v   < 20

checks = [sox_up, nas_ok, robo_ok, qtum_ok, btc_mom, btc_beat, ur_ok, xlu_ok, cop_up, gold_ok, spr_ok, vix_ok]
score_n   = sum(1 for c in checks if c)
score_pct = score_n / len(checks) * 100

# El rotulo sale del recuento nuevo, no del porcentaje de las reglas viejas.
_frac = (len(ACTIVAS) / len(RECIENTES)) if RECIENTES else 0
if not RECIENTES:
    score_label, score_col = "SIN DATO RECIENTE", "#5c626c"
elif _frac >= 0.65:
    score_label, score_col = "TESIS EN MARCHA", "#6cc08a"
elif _frac >= 0.40:
    score_label, score_col = "SEÑALES MIXTAS", "#d9a85e"
else:
    score_label, score_col = "POCAS SEÑALES ACTIVAS", "#d96a5e"

# Correlación SOX/Cobre
if sox_up and cop_up:
    corr_icon, corr_label, corr_col, corr_msg = (
        "●", "ERA DE CONSTRUCCIÓN", "#6cc08a",
        "Mantener metales + IA — tesis completa en marcha")
elif sox_up and not cop_up:
    corr_icon, corr_label, corr_col, corr_msg = (
        "●", "DIVERGENCIA · ALERTA", "#d96a5e",
        "Vigilar rotación: reducir mineras, reforzar IA pura")
elif not sox_up and cop_up:
    corr_icon, corr_label, corr_col, corr_msg = (
        "●", "ESCASEZ FÍSICA", "#d9a85e",
        "Metales fuertes — esperar confirmación de rebote en SOX")
else:
    corr_icon, corr_label, corr_col, corr_msg = (
        "●", "CONTRACCIÓN", "#d96a5e",
        "Modo defensivo — esperar estabilización")

# ── Frescura del dato y fuentes que no respondieron ──────────────────────────
# El flujo de GitHub Actions lleva continue-on-error: si una fuente falla, el
# dashboard se publicaba igual, con datos viejos y sin avisar. Esto lo marca.
FUENTES_ESPERADAS = {
    "Yahoo Finance":      ["SOX", "COPPER", "NASDAQ", "ROBO", "QTUM", "BTC",
                           "URANIUM", "XLU", "GOLD", "VIX"],
    "FRED":               ["FEDBS", "HYSPREAD", "M2", "BREAKEVEN", "REAL10Y"],
    "LME / Westmetall":   ["COPPER_STOCK"],
    "Yellowcake":         ["URANIUM_SPOT"],
}
fuentes_caidas = []
for _fuente, _claves in FUENTES_ESPERADAS.items():
    _presentes = [k for k in _claves if ind.get(k, {}).get("valor") is not None]
    if not _presentes:
        fuentes_caidas.append(_fuente)
    elif len(_presentes) < len(_claves):
        _faltan = [k for k in _claves if k not in _presentes]
        fuentes_caidas.append(f"{_fuente} (faltan {', '.join(_faltan)})")

_fechas = [v.get("fecha") for v in ind.values() if v.get("fecha")]
fecha_dato = max(_fechas) if _fechas else None
dias_dato = None
if fecha_dato:
    try:
        dias_dato = (_dt.date.today()
                     - _dt.date.fromisoformat(fecha_dato)).days
    except ValueError:
        pass

edad_txt = f" · hace {dias_dato} d" if (dias_dato or 0) > 1 else ""

avisos = []
if dias_dato is not None and dias_dato > 4:
    avisos.append(f"El dato más reciente es del <b>{fecha_dato}</b>, hace "
                  f"<b>{dias_dato} días</b>. El flujo diario puede estar parado: "
                  f"GitHub desactiva las tareas programadas tras 60 días sin "
                  f"actividad en el repositorio.")
if fuentes_caidas:
    avisos.append("No respondieron: <b>" + " · ".join(fuentes_caidas) + "</b>. "
                  "Las señales que dependen de esas fuentes no son fiables hoy.")

if avisos:
    aviso_html = ('<div class="card" style="border-color:#d9a85e;background:#241f0e">'
                  '<div style="color:#d9a85e;font-size:.72rem;letter-spacing:.12em;'
                  'text-transform:uppercase;margin-bottom:8px">Aviso de datos</div>'
                  + "".join(f'<p style="margin:0 0 6px;font-size:.88rem;'
                            f'color:#e8dfc0">{a}</p>' for a in avisos)
                  + '</div>')
else:
    aviso_html = ""

# ── Serie histórica acumulada ────────────────────────────────────────────────
# macro_snapshot.json solo guarda la foto del día: cada ejecución pisa la
# anterior. Sin serie no se puede medir si el Score anticipa nada, ni fechar los
# estados del detector, ni calibrar K y t0. Aquí se acumula una fila por FECHA
# DE DATO (no por ejecución); si el mismo día se vuelve a correr, se reemplaza.
SERIE = ROOT / "historico" / "serie.jsonl"

def guardar_serie():
    if not fecha_dato:
        print("AVISO  sin fecha de dato: no se añade fila a la serie")
        return
    fila = {
        "fecha_dato": fecha_dato,
        "actualizado": updated,
        "reglas": "v1+v2",
        "score_n": score_n,
        "score_pct": round(score_pct, 2),
        "activas": len(ACTIVAS),
        "recientes": len(RECIENTES),
        "fuera_recuento": FUERA,
        "r12": {s["sid"]: (round(s["r12"], 4) if s["r12"] is not None else None) for s in senales},
        "z": {s["sid"]: (round(s["z"], 2) if s["z"] is not None else None) for s in senales},
        "estado_senal": {s["sid"]: s["estado"] for s in senales},
        "estado_detector": corr_label,
        "sox_up": bool(sox_up),
        "cobre_up": bool(cop_up),
        "senales": {
            "sox": bool(sox_up), "nasdaq": bool(nas_ok), "robo": bool(robo_ok),
            "qtum": bool(qtum_ok), "btc_mom": bool(btc_mom),
            "btc_beat": bool(btc_beat), "uranio": bool(ur_ok),
            "xlu": bool(xlu_ok), "cobre": bool(cop_up), "oro": bool(gold_ok),
            "spread": bool(spr_ok), "vix": bool(vix_ok),
        },
        "valores":  {k: v.get("valor")    for k, v in ind.items()},
        "chg_1mes": {k: v.get("chg_1mes") for k, v in ind.items()},
        "fuentes_caidas": fuentes_caidas,
    }
    filas = []
    if SERIE.exists():
        for linea in SERIE.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if not linea:
                continue
            try:
                anterior = json.loads(linea)
            except json.JSONDecodeError:
                continue
            if anterior.get("fecha_dato") != fecha_dato:
                filas.append(anterior)
    filas.append(fila)
    filas.sort(key=lambda f: f.get("fecha_dato") or "")
    SERIE.parent.mkdir(parents=True, exist_ok=True)
    with open(SERIE, "w", encoding="utf-8") as f:
        for fl in filas:
            f.write(json.dumps(fl, ensure_ascii=False) + "\n")
    print(f"OK  serie: {len(filas)} filas  ->  {SERIE}")
    return filas

serie_filas = guardar_serie() or []

bar_pct = int(len(ACTIVAS) / len(RECIENTES) * 100) if RECIENTES else 0
# El porcentaje de las reglas viejas se sigue calculando y guardando en la serie,
# para no romper el historico, pero ya no encabeza la tarjeta.
nota_v1 = (f"Con las reglas anteriores, que se encendían con una subida del 2 o el 3 % en un mes, "
           f"la lectura de hoy sería {score_pct:.0f} % ({score_n}/12). Se sigue guardando en la serie "
           f"para poder comparar, pero no se muestra como titular: un mes bueno no es una tendencia.")

# ── Modelo TESIS ───────────────────────────────────────────────────────────────
import math as _math

TESIS_CAPITAL = 10_000   # inversión ejemplo en €
TESIS_T0      = 5        # año de inflexión (2026 + 5 = 2031)
TESIS_YEARS   = 10

TESIS_SCEN = {
    "BASE":      {"r": 0.20, "K": 2.0, "gamma": 0.50, "col": "#6cc08a",  "col_bg": "#6cc08a22"},
    "ÓPTIMO":    {"r": 0.25, "K": 4.0, "gamma": 0.90, "col": "#d9a85e",  "col_bg": "#d9a85e22"},
    "ACELERADO": {"r": 0.30, "K": 6.0, "gamma": 1.50, "col": "#8b909a",  "col_bg": "#8b909a22"},
}

def phi_L(t, K, gamma, t0=TESIS_T0):
    return 1.0 + K / (1.0 + _math.exp(-gamma * (t - t0)))

def tesis_proj(r, K, gamma, t):
    phi0 = phi_L(0, K, gamma)
    return TESIS_CAPITAL * ((1 + r) ** t) * phi_L(t, K, gamma) / phi0

# Proyecciones año a año
tesis_data = {}
for name, sc in TESIS_SCEN.items():
    tesis_data[name] = [tesis_proj(sc["r"], sc["K"], sc["gamma"], t)
                        for t in range(TESIS_YEARS + 1)]

# SVG líneas (multi-serie)
def svg_line_chart(series, w=640, h=220):
    """series = [(label, [values], color)] — eje X = años 0..N"""
    if not series: return ""
    n_pts = len(series[0][1])
    all_vals = [v for _, vals, _ in series for v in vals]
    mn, mx = min(all_vals), max(all_vals)
    rng = mx - mn or 1
    pad_l, pad_r, pad_t, pad_b = 60, 20, 20, 30

    def cx(i): return pad_l + i * (w - pad_l - pad_r) / (n_pts - 1)
    def cy(v): return pad_t + (1 - (v - mn) / rng) * (h - pad_t - pad_b)

    elems = []
    # Grid lines horizontales
    for frac in [0, 0.25, 0.5, 0.75, 1.0]:
        y = pad_t + (1 - frac) * (h - pad_t - pad_b)
        val = mn + frac * rng
        elems.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w-pad_r}" y2="{y:.1f}" stroke="#262a31" stroke-width="1"/>')
        label = f"€{val/1000:.0f}K" if val >= 1000 else f"€{val:.0f}"
        elems.append(f'<text x="{pad_l-4}" y="{y+4:.1f}" text-anchor="end" font-size="9" fill="#8b909a">{label}</text>')
    # Eje X: años
    for i in range(n_pts):
        x = cx(i)
        yr = 2026 + i
        if i % 2 == 0:
            elems.append(f'<text x="{x:.1f}" y="{h-6}" text-anchor="middle" font-size="9" fill="#8b909a">{yr}</text>')
    # Curvas
    for lbl, vals, col in series:
        pts = " ".join(f"{cx(i):.1f},{cy(v):.1f}" for i, v in enumerate(vals))
        elems.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.5" stroke-linejoin="round"/>')
        # Punto final con etiqueta
        xf, yf = cx(n_pts-1), cy(vals[-1])
        elems.append(f'<circle cx="{xf:.1f}" cy="{yf:.1f}" r="4" fill="{col}"/>')

    return (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
            f'style="width:100%;height:{h}px;display:block">'
            + "".join(elems) + "</svg>")

tesis_svg = svg_line_chart([
    (name, tesis_data[name], sc["col"])
    for name, sc in TESIS_SCEN.items()
])

# Tabla de proyección HTML
def tesis_table_html():
    rows = ""
    for t in range(TESIS_YEARS + 1):
        yr = 2026 + t
        bold = ' style="font-weight:700"' if t in (0, 5, 10) else ""
        row = f'<tr{bold}><td style="padding:4px 10px;color:#8b909a">{yr}</td>'
        for name, sc in TESIS_SCEN.items():
            v = tesis_data[name][t]
            vs = f"€{num_es(v, 0)}"
            mult = v / TESIS_CAPITAL
            row += (f'<td style="padding:4px 10px;text-align:right;color:{sc["col"]}">'
                    f'{vs} <span style="color:#8b909a;font-size:.8em">×{num_es(mult, 1)}</span></td>')
        rows += row + "</tr>\n"
    return rows

tesis_rows = tesis_table_html()

# Tabla parámetros
def tesis_params_html():
    rows = ""
    for name, sc in TESIS_SCEN.items():
        f5  = tesis_data[name][5]
        f10 = tesis_data[name][10]
        rows += (f'<tr>'
                 f'<td style="padding:6px 10px;color:{sc["col"]};font-weight:700">{name}</td>'
                 f'<td style="padding:6px 10px;text-align:right;color:#6cc08a">{sc["r"]:.0%}</td>'
                 f'<td style="padding:6px 10px;text-align:right;color:#6cc08a">{num_es(sc["K"], 1)}</td>'
                 f'<td style="padding:6px 10px;text-align:right;color:#6cc08a">{num_es(sc["gamma"], 2)}</td>'
                 f'<td style="padding:6px 10px;text-align:right;color:{sc["col"]}">€{num_es(f5, 0)}</td>'
                 f'<td style="padding:6px 10px;text-align:right;color:{sc["col"]}">€{num_es(f10, 0)}</td>'
                 f'</tr>\n')
    return rows

tesis_params_rows = tesis_params_html()

# ── Panel de parametros del modelo ───────────────────────────────────────────
# El dashboard decia si el entorno es favorable, no que valores implican los
# datos para los parametros del modelo. Esto es lo segundo.
_sox_12m = ind.get("SOX", {}).get("chg_12m")
r_implicito = (_sox_12m / 100.0) if _sox_12m is not None else None

# Dias en el estado actual del detector, contando filas consecutivas al final
dias_estado = None
if serie_filas:
    _n = 0
    for _f in reversed(serie_filas):
        if _f.get("estado_detector") == corr_label:
            _n += 1
        else:
            break
    dias_estado = _n

_cob = ""
if serie_filas:
    _cob = f"{len(serie_filas)} obs · desde {serie_filas[0].get('fecha_dato','?')}"
else:
    _cob = "sin histórico todavía"

def _kv(label, valor, nota=""):
    return (f'<div style="display:flex;justify-content:space-between;gap:12px;'
            f'padding:7px 0;border-bottom:1px solid var(--border)">'
            f'<span style="color:var(--muted)">{label}</span>'
            f'<span style="text-align:right"><b>{valor}</b>'
            + (f'<br><span style="color:var(--faint);font-size:.76rem">{nota}</span>' if nota else '')
            + '</span></div>')

_r_txt  = f"{r_implicito:.0%}" if r_implicito is not None else "—"
_r_nota = ("SOX 12m / 100 · escenarios: "
           + " · ".join(f"{n} {sc['r']:.0%}" for n, sc in TESIS_SCEN.items())) if r_implicito is not None \
          else "falta la variación a 12 meses del SOX"

params_card = f"""
  <div class="card">
    <h2>Parámetros del modelo</h2>
    {_kv("r implícito (ecosistema IA)", _r_txt, _r_nota)}
    {_kv("Estado del detector", corr_label,
         (f"{dias_estado} obs. consecutivas en este estado" if dias_estado else "serie recién iniciada"))}
    {_kv("t₀ asumido", f"{2026 + TESIS_T0}", "el detector marca el t₀ empírico al entrar en Divergencia")}
    {_kv("Cobertura de la serie", _cob, "historico/serie.jsonl · una fila por fecha de dato")}
    <p style="color:var(--faint);font-size:.78rem;margin-top:10px">
      γ y K no se miden aquí: γ se calibra con la cadencia de versiones de modelos y K es un
      escenario. Lo que esta tarjeta compara es el r observado frente al r supuesto.</p>
  </div>"""

# ── Desplazamiento hacia capital energetico ──────────────────────────────────
_ener = [("ELECPROD",  "Utilities eléctricas y de gas", 1, ""),
         ("ELECPRICE", "Precio del kWh",              3, " $"),
         ("COMPUTEPPI","Precio del procesamiento de datos", 1, "")]
_filas_ener = ""
for _k, _lab, _dec, _u in _ener:
    _v = ind.get(_k, {})
    if _v.get("valor") is None:
        _filas_ener += _kv(_lab, "—", "aún sin dato")
        continue
    _c12 = _v.get("chg_12m")
    _c1m = _v.get("chg_1mes")
    _nota = " · ".join(x for x in (
        (f"12m {'+' if _c12 >= 0 else '−'}{num_es(abs(_c12), 1)} %" if _c12 is not None else ""),
        (f"1m {'+' if _c1m >= 0 else '−'}{num_es(abs(_c1m), 1)} %" if _c1m is not None else ""),
        _v.get("fecha", "")) if x)
    _filas_ener += _kv(_lab, f"{num_es(_v['valor'], _dec)}{_u}", _nota)

energia_card = f"""
  <div class="card">
    <h2>Desplazamiento hacia capital energético</h2>
    {_filas_ener}
    <p style="color:var(--faint);font-size:.78rem;margin-top:10px">
      Si el trabajo cognitivo se abarata mientras la electricidad sube en producción y en precio,
      el desplazamiento aparece aquí. Series mensuales de FRED, con retardo de semanas, y solo de
      EE.UU.: sirven para ver la dirección, no para fechar nada.</p>
  </div>"""



# ── SVG helpers ───────────────────────────────────────────────────────────────
def svg_bar_chart(data, w=640, h=160):
    """data = [(label, value, color)] — valores pueden ser negativos."""
    if not data: return ""
    vals   = [d[1] for d in data if d[1] is not None]
    if not vals: return ""
    mn, mx = min(min(vals), 0), max(max(vals), 0)
    rng    = mx - mn or 1
    pad    = 40
    bw     = (w - pad*2) / len(data)
    zero_y = pad + (mx / rng) * (h - pad*2)

    bars = []
    for i, (lbl, v, col) in enumerate(data):
        if v is None: continue
        x      = pad + i * bw + bw * 0.1
        bw2    = bw * 0.8
        bar_h  = abs(v) / rng * (h - pad*2)
        y      = zero_y - max(v, 0) / rng * (h - pad*2)
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw2:.1f}" height="{bar_h:.1f}" '
            f'fill="{col}" rx="3"/>')
        lbl_y  = h - 4
        bars.append(
            f'<text x="{x+bw2/2:.1f}" y="{lbl_y}" text-anchor="middle" '
            f'font-size="9" fill="#888">{lbl}</text>')
        sign = "+" if v >= 0 else ""
        val_y = y - 4 if v >= 0 else y + bar_h + 10
        bars.append(
            f'<text x="{x+bw2/2:.1f}" y="{val_y:.1f}" text-anchor="middle" '
            f'font-size="9" fill="{col}">{sign}{num_es(abs(v), 1)}%</text>')

    # Zero line
    bars.append(
        f'<line x1="{pad}" y1="{zero_y:.1f}" x2="{w-pad}" y2="{zero_y:.1f}" '
        f'stroke="#444" stroke-width="1"/>')

    return (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
            f'style="width:100%;height:{h}px;display:block">'
            + "".join(bars) + "</svg>")


# Datos para el gráfico de barras (variación 1M de los indicadores clave)
chart_data = []
for k, lbl in [("SOX","SOX"), ("COPPER","Cobre"), ("NASDAQ","NASDAQ"),
                ("BTC","BTC"), ("URANIUM","Uranio"), ("XLU","XLU"),
                ("GOLD","Oro"), ("SP500","S&P500")]:
    v = ind.get(k, {}).get("chg_1mes")
    col = "#6cc08a" if (v is not None and v >= 0) else "#d96a5e"
    chart_data.append((lbl, v, col))

chart_svg = svg_bar_chart(chart_data)

# ── Señales por pilar (HTML) ──────────────────────────────────────────────────
def signal_row(icon, label, val_s, chg_html, condition, ok):
    dot = '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#6cc08a;vertical-align:middle"></span>' if ok else \
          '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#d96a5e;vertical-align:middle"></span>'
    return f"""
        <tr>
          <td style="padding:6px 10px;color:#ccc">{icon} {label}</td>
          <td style="padding:6px 10px;color:#fff;text-align:right">{val_s}</td>
          <td style="padding:6px 10px;text-align:right">{chg_html}</td>
          <td style="padding:6px 10px;color:#666;font-size:.85em">{condition}</td>
          <td style="padding:6px 10px;text-align:center">{dot}</td>
        </tr>"""

COLOR_PILAR = {"AUTOREPLICACIÓN IA": "#d98a5e", "ESCASEZ DIGITAL": "#d9a85e",
               "ENERGÍA Y RED": "#fb923c", "ESCASEZ FÍSICA": "#6cc08a",
               "RESILIENCIA": "#8b909a"}
PUNTO = {"activa": "#6cc08a", "no_activa": "#d96a5e", "gris": "#5c626c", "sin_dato": "#5c626c"}


ESTADO_TXT = {"activa": "activa", "no_activa": "no", "gris": "atrasado", "sin_dato": "sin dato"}


def esc_attr(s):
    return (s or "").replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def fila_senal(s):
    col = PUNTO[s["estado"]]
    opaco = ' style="opacity:.5"' if s["estado"] in ("gris", "sin_dato") else ""
    val = fval(s["valor"], s["dec"], s["unidad"])

    # Interanual y desviación, cada uno en su columna y con su signo.
    if s["r12"] is not None:
        c_r12 = "#6cc08a" if s["r12"] >= 0 else "#d96a5e"
        r12_s = f'<span style="color:{c_r12}">{"+" if s["r12"] >= 0 else "−"}{num_es(abs(s["r12"]*100), 1)} %</span>'
    else:
        r12_s = '<span style="color:#5c626c">—</span>'
    if s["z"] is not None:
        fuerte = abs(s["z"]) >= Z_UMBRAL
        z_s = (f'<span style="color:{"#d98a5e" if fuerte else "#8b909a"};'
               f'font-weight:{700 if fuerte else 400}">{"+" if s["z"] >= 0 else "−"}{num_es(abs(s["z"]), 2)}σ</span>')
    elif s["modo"] == "umbral":
        z_s = f'<span style="color:#8b909a">{s["regla"]}</span>'
    else:
        z_s = '<span style="color:#5c626c">—</span>'

    return f"""
        <tr{opaco} title="{esc_attr(s['detalle'])}">
          <td style="padding:7px 10px;color:#e7e8ea">{s['etiqueta']}
              <div style="color:#5c626c;font-size:.72em">{s['evidencia']} · {s['fecha'] or '—'}</div></td>
          <td style="padding:7px 10px;color:#fff;text-align:right">{val}</td>
          <td style="padding:7px 10px;text-align:right">{r12_s}</td>
          <td style="padding:7px 10px;text-align:right">{z_s}</td>
          <td style="padding:7px 10px;text-align:right;color:{col};font-size:.8em;white-space:nowrap">
              <span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:{col};vertical-align:middle;margin-right:5px"></span>{ESTADO_TXT[s['estado']]}</td>
        </tr>"""


signals_html = ""
_pilar = None
for s in senales:
    if s["pilar"] != _pilar:
        _pilar = s["pilar"]
        c = COLOR_PILAR.get(_pilar, "#8b909a")
        signals_html += (f'<tr><td colspan="5" style="padding:8px 10px 2px;color:{c};font-weight:bold;'
                         f'font-size:.8em;letter-spacing:.1em">{_pilar}</td></tr>')
    signals_html += fila_senal(s)

# Contexto
def ctx_row(k, label, dec=2, unit=""):
    v, c1m, _ = gv(k)
    return f"""<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid #262a31">
      <span style="color:#8b909a">{label}</span>
      <span style="color:#fff">{fval(v,dec,unit)}&nbsp;&nbsp;{fchg(c1m)}</span>
    </div>"""

ctx_html  = ctx_row("SP500",  "S&P 500",    0)
ctx_html += ctx_row("VIX",    "VIX",        1)
ctx_html += ctx_row("SPREAD", "Spread 10Y-13W", 2, "%")
ctx_html += ctx_row("EURUSD", "EUR/USD",    4)
ctx_html += ctx_row("GOLD",   "Oro (USD)",  0, "$")
ctx_html += ctx_row("OIL",    "Petróleo WTI", 1, "$")

# ── Régimen macro (FRED) ───────────────────────────────────────────────────────
def fred_row(k, label, cond, ok_fn, dec=2, unit=""):
    v, c1m, _ = gv(k)
    u  = ind.get(k, {}).get("chg_unit", "%")
    ok = ok_fn(v, c1m) if v is not None else False
    return signal_row("", label, fval(v, dec, unit), fchg(c1m, u), cond, ok)

fred_present = ind.get("REAL10Y") is not None
fred_html = ""
if fred_present:
    fred_html += fred_row("REAL10Y",   "Tipos reales 10a (TIPS)", "cae = favorable",       lambda v, c: c is not None and c <= 0, 2, "%")
    fred_html += fred_row("M2",        "M2 EE.UU.",               "sube = favorable",      lambda v, c: c is not None and c >= 0, 1)
    fred_html += fred_row("FEDBS",     "Balance Fed",             "sube = favorable",      lambda v, c: c is not None and c >= 0, 0)
    fred_html += fred_row("HYSPREAD",  "Spread High Yield",       "< 4% = sano",           lambda v, c: v is not None and v < 4.0, 2, "%")
    fred_html += fred_row("BREAKEVEN", "Inflación esperada 10a",  "sube = activos reales", lambda v, c: c is not None and c >= 0, 2, "%")

fred_card = f"""
  <div class="card">
    <h2 style="color:#8b909a">RÉGIMEN MACRO · FRED</h2>
    <div style="overflow-x:auto">
    <table>
      <thead><tr style="border-bottom:1px solid #262a31">
        <th style="padding:6px 10px;text-align:left;color:#8b909a;font-weight:500;font-size:.8em">SEÑAL</th>
        <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">VALOR</th>
        <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">1 MES</th>
        <th style="padding:6px 10px;color:#8b909a;font-weight:500;font-size:.8em">CONDICIÓN</th>
        <th style="padding:6px 10px;text-align:center;color:#8b909a;font-weight:500;font-size:.8em"></th>
      </tr></thead>
      <tbody>{fred_html}</tbody>
    </table>
    </div>
    <p style="color:#262a31;font-size:.72rem;margin-top:8px">Fuente: FRED (Fed de San Luis). Los «gates» del régimen: tipos reales, liquidez (M2), balance de la Fed, crédito e inflación esperada.</p>
  </div>""" if fred_present else ""

# ── Escasez física: inventarios (cobre LME, uranio spot) ───────────────────────
fund_html = ""
if ind.get("COPPER_STOCK") is not None:
    fund_html += fred_row("COPPER_STOCK", "Inventario cobre LME", "cae = escasez", lambda v, c: c is not None and c < 0, 0, " t")
if ind.get("URANIUM_SPOT") is not None:
    fund_html += fred_row("URANIUM_SPOT", "Uranio spot U3O8",     "sube = déficit", lambda v, c: c is not None and c > 0, 2, "$")

fund_card = f"""
  <div class="card">
    <h2 style="color:#8b909a">ESCASEZ FÍSICA · INVENTARIOS</h2>
    <div style="overflow-x:auto">
    <table>
      <thead><tr style="border-bottom:1px solid #262a31">
        <th style="padding:6px 10px;text-align:left;color:#8b909a;font-weight:500;font-size:.8em">SEÑAL</th>
        <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">VALOR</th>
        <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">CAMBIO</th>
        <th style="padding:6px 10px;color:#8b909a;font-weight:500;font-size:.8em">CONDICIÓN</th>
        <th style="padding:6px 10px;text-align:center;color:#8b909a;font-weight:500;font-size:.8em"></th>
      </tr></thead>
      <tbody>{fund_html}</tbody>
    </table>
    </div>
    <p style="color:#262a31;font-size:.72rem;margin-top:8px">Inventario de cobre en almacenes LME (Westmetall) y precio spot del uranio U3O8 (Yellowcake plc). Stock de cobre cayendo o uranio al alza = escasez física.</p>
  </div>""" if fund_html else ""

# ── Generar HTML ──────────────────────────────────────────────────────────────
html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<title>⚡ Tesis Escasez y Resiliencia</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0}}
  :root{{
    --bg:#0d0e11; --card:#14161a; --card2:#191c21; --border:#262a31;
    --text:#e7e8ea; --muted:#8b909a; --faint:#5c626c; --accent:#d98a5e;
  }}
  html,body{{background:#0d0e11}}
  body{{background:#0d0e11;
    color:var(--text);font-family:"IBM Plex Mono",ui-monospace,monospace;min-height:100vh;
    text-shadow:0 0 4px rgba(57,255,136,.5),0 0 12px rgba(57,255,136,.22);
    -webkit-font-smoothing:antialiased;animation:flick 7s infinite steps(60)}}
  @keyframes flick{{0%,96%,100%{{opacity:1}}97%{{opacity:.94}}98%{{opacity:.99}}}}
  body::before{{content:"";position:fixed;inset:0;pointer-events:none;z-index:9999;
    background:repeating-linear-gradient(0deg,rgba(0,0,0,0) 0,rgba(0,0,0,0) 2px,rgba(0,0,0,.22) 3px,rgba(0,0,0,.22) 4px);
    mix-blend-mode:multiply}}
  body::after{{content:"";position:fixed;inset:0;pointer-events:none;z-index:9998;
    background:none}}
  .num,.val,.kpi .val,table td,table th{{font-variant-numeric:tabular-nums}}
  .wrap{{max-width:920px;margin:0 auto;padding:30px 18px 56px;position:relative;z-index:1}}
  h1{{font-family:"Space Grotesk",system-ui,sans-serif;font-size:2.5rem;font-weight:400;letter-spacing:1px;color:var(--accent);line-height:.95}}
  h2{{font-size:.72rem;font-weight:600;letter-spacing:.2em;text-transform:uppercase;color:var(--muted);margin-bottom:14px}}
  .card{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:20px 22px;margin-bottom:16px}}
  .grid2{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
  @media(max-width:600px){{.grid2{{grid-template-columns:1fr}}.wrap{{padding:20px 12px 44px}}}}
  .kpi{{text-align:center}}
  .kpi .val{{font-family:"Space Grotesk",system-ui,sans-serif;font-size:2.3rem;font-weight:400;line-height:1;color:var(--accent)}}
  .kpi .lbl{{font-size:.7rem;color:var(--muted);margin-top:5px;text-transform:uppercase;letter-spacing:.12em}}
  table{{width:100%;border-collapse:collapse;font-size:.9rem}}
  .bar-bg{{background:#1d2127;border:1px solid var(--border);border-radius:4px;height:14px;overflow:hidden;margin:10px 0}}
  .bar-fg{{height:14px;transition:width .4s;}}
  .tag{{display:inline-block;padding:3px 12px;border:1px solid currentColor;border-radius:4px;font-size:.72rem;font-weight:600;letter-spacing:.12em;text-transform:uppercase}}
  .upd{{color:var(--muted);font-size:.78rem}}
  a{{color:var(--accent)}}
</style>
</head>
<body>
<div class="wrap">

  <!-- Header -->
  <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:20px;flex-wrap:wrap;gap:8px">
    <div>
      <h1>⚡ Tesis Escasez y Resiliencia</h1>
      <p style="color:#8b909a;font-size:.85rem;margin-top:4px">
        V(t) = Capital × (1+r)ᵗ × Φ_L(t) &nbsp;·&nbsp; Qmetrika Labs
      </p>
    </div>
    <div style="text-align:right">
      <span class="tag" style="background:{score_col}22;color:{score_col};border:1px solid {score_col}44">
        {score_label}
      </span>
      <p class="upd" style="margin-top:6px">Datos: {updated}{edad_txt}</p>
    </div>
  </div>

  {aviso_html}

  <!-- Score y correlación SOX/Cobre -->
  <div class="card">
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;flex-wrap:wrap;gap:8px">
      <h2 style="margin:0;color:#d98a5e">⚡ SEÑALES ACTIVAS</h2>
      <span style="font-size:1.5rem;font-weight:700;color:{score_col}">{recuento_txt}</span>
    </div>
    <div class="bar-bg">
      <div class="bar-fg" style="width:{bar_pct}%;background:{score_col}"></div>
    </div>
    <p style="color:#8b909a;font-size:.8rem;margin-top:8px">{recuento_det}. Una señal se enciende si
      se aparta 1,5σ o más de su media de diez años, o si su interanual va en la dirección de la tesis
      en dos lecturas seguidas. Para un precio la variable es el retorno a doce meses, no el nivel.</p>
    <p style="color:#5c626c;font-size:.78rem;margin-top:6px">{nota_v1}</p>
    <div style="margin-top:16px;padding:14px;background:#020703;border-radius:8px;border-left:3px solid {corr_col}">
      <div style="font-size:1rem;font-weight:700;color:{corr_col}">
        {corr_icon} CORRELACIÓN SOX/COBRE — {corr_label}
      </div>
      <div style="color:#8b909a;font-size:.85rem;margin-top:6px">{corr_msg}</div>
      <div style="color:#8b909a;font-size:.8rem;margin-top:8px">
        SOX {fval(sox_v,2)} ({fchg(sox_1m)}/1M) &nbsp;·&nbsp; Cobre {fval(cop_v,3,"$")} ({fchg(cop_1m)}/1M)
      </div>
    </div>
  </div>

  <!-- KPIs rápidos -->
  <div class="grid2">
    <div class="card kpi">
      <div class="val" style="color:#d98a5e">{fval(sox_v,0)}</div>
      <div class="lbl">SOX Semiconductores</div>
      <div style="margin-top:6px">{fchg(sox_1m)} en 1 mes</div>
    </div>
    <div class="card kpi">
      <div class="val" style="color:#fb923c">{fval(cop_v,3,"$")}</div>
      <div class="lbl">Cobre (USD/lb)</div>
      <div style="margin-top:6px">{fchg(cop_1m)} en 1 mes</div>
    </div>
    <div class="card kpi">
      <div class="val" style="color:#d9a85e">₿ {fval(btc_v,0,"€")}</div>
      <div class="lbl">Bitcoin (EUR)</div>
      <div style="margin-top:6px">{fchg(btc_1m)} en 1 mes</div>
    </div>
    <div class="card kpi">
      <div class="val" style="color:#8b909a">{fval(vix_v,1)}</div>
      <div class="lbl">VIX Volatilidad</div>
      <div style="margin-top:6px;color:{'#6cc08a' if vix_ok else '#d96a5e'}">
        {'< 20 — entorno favorable' if vix_ok else '≥ 20 — precaución'}
      </div>
    </div>
  </div>

  <!-- Gráfico variación 1M -->
  <div class="card">
    <h2 style="color:#8b909a">VARIACIÓN 1 MES — INDICADORES CLAVE</h2>
    {chart_svg}
  </div>

  <!-- Señales por pilar -->
  <div class="card">
    <h2 style="color:#8b909a">SEÑALES POR PILAR</h2>
    <div style="overflow-x:auto">
    <table>
      <thead>
        <tr style="border-bottom:1px solid #262a31">
          <th style="padding:6px 10px;text-align:left;color:#8b909a;font-weight:500;font-size:.8em">SEÑAL</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">VALOR</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">INTERANUAL</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">DESVIACIÓN</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-weight:500;font-size:.8em">ESTADO</th>
        </tr>
      </thead>
      <tbody>{signals_html}</tbody>
    </table>
    </div>
    <p style="color:#5c626c;font-size:.75rem;margin-top:10px">Interanual: variación a doce meses.
      Desviación: a cuántas σ está ese interanual de su media de diez años; en naranja cuando llega
      a 1,5σ. En las dos señales de resiliencia la variable es el nivel, no el retorno, y en esa
      columna va su umbral. M es dato medido y D derivado; la fecha es la del dato, no la de hoy.</p>
  </div>

  <!-- Régimen macro (FRED) -->
  {fred_card}

  <!-- Escasez física · inventarios -->
  {fund_card}

  <!-- Contexto -->
  <div class="card">
    <h2 style="color:#8b909a">CONTEXTO DE MERCADO</h2>
    {ctx_html}
  </div>

  {params_card}

  {energia_card}

  <!-- Tesis: proyección logística -->
  <div class="card">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
      <h2 style="color:#8b909a;margin:0">TESIS — V(t) = Capital × (1+r)ᵗ × Φ_L(t) / Φ_L(0)</h2>
      <span class="tag" style="background:#d9a85e22;color:#d9a85e;border:1px solid #d9a85e44">ESCENARIO · NO ES UN DATO</span>
    </div>
    <p style="color:#d9a85e;font-size:.8rem;margin:8px 0 0">Lo de abajo es una proyección con
      parámetros elegidos a mano, no una medición. Ninguna de sus cifras entra en el recuento de
      señales.</p>
    <p style="color:#8b909a;font-size:.8rem;margin-bottom:16px">
      Φ_L(t) = 1 + K / (1 + e<sup>−γ·(t−t₀)</sup>) &nbsp;·&nbsp;
      t₀ = {TESIS_T0} (año {2026 + TESIS_T0}) &nbsp;·&nbsp;
      Inversión ejemplo: €{num_es(TESIS_CAPITAL, 0)}
    </p>

    <!-- Leyenda -->
    <div style="display:flex;gap:20px;margin-bottom:12px;flex-wrap:wrap">
      {"".join(
        f'<span style="color:{sc["col"]};font-weight:700;font-size:.85rem">▬ {name}</span>'
        for name, sc in TESIS_SCEN.items()
      )}
    </div>

    <!-- Gráfico curvas -->
    {tesis_svg}

    <!-- Parámetros -->
    <div style="overflow-x:auto;margin-top:16px">
    <table>
      <thead>
        <tr style="border-bottom:1px solid #262a31">
          <th style="padding:6px 10px;text-align:left;color:#8b909a;font-size:.8em">ESCENARIO</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-size:.8em">r</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-size:.8em">K</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-size:.8em">γ</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-size:.8em">€ año 5</th>
          <th style="padding:6px 10px;text-align:right;color:#8b909a;font-size:.8em">€ año 10</th>
        </tr>
      </thead>
      <tbody>{tesis_params_rows}</tbody>
    </table>
    </div>

    <!-- Tabla año a año -->
    <details style="margin-top:16px">
      <summary style="color:#8b909a;font-size:.8rem;cursor:pointer;user-select:none">
        Ver proyección año a año ▸
      </summary>
      <div style="overflow-x:auto;margin-top:10px">
      <table>
        <thead>
          <tr style="border-bottom:1px solid #262a31">
            <th style="padding:4px 10px;text-align:left;color:#8b909a;font-size:.8em">AÑO</th>
            {"".join(f'<th style="padding:4px 10px;text-align:right;color:{sc["col"]};font-size:.8em">{name}</th>' for name, sc in TESIS_SCEN.items())}
          </tr>
        </thead>
        <tbody>{tesis_rows}</tbody>
      </table>
      </div>
    </details>
  </div>

  <!-- Footer -->
  <div style="text-align:center;color:#262a31;font-size:.75rem;margin-top:24px;line-height:1.8">
    V(t) = Capital × (1+r)ᵗ × Φ_L(t) &nbsp;·&nbsp; Φ_L(t) = 1 + K/(1+e^(−γ·(t−t₀)))<br>
    Fuente: Yahoo Finance · Actualizado: {updated}<br>
    Qmetrika Labs
  </div>

</div>
</body>
</html>"""

# ── Guardar ───────────────────────────────────────────────────────────────────
OUT_DIR.mkdir(exist_ok=True)
OUT_FILE.write_text(html, encoding="utf-8")
print(f"OK  {len(html):,} chars  →  {OUT_FILE}")
