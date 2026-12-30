#!/usr/bin/env python3
"""Clase-E Studio: diseño de amplificadores clase E y EER (GPL v3).
Basado en hiperiondev/CLASS-E_DESIGN_CALCULATOR (Sokal/Raab, QEX 2001).
Requiere: pip install customtkinter

Interfaz en tipografía Orbitron (incrustada en fonts/, cargada en tiempo
de ejecución sin instalarla en el sistema — ver font_loader.py) y con
traducción español/inglés seleccionable (archivos separados en
translations/ — ver i18n.py).

Cálculo de la etapa clase E, en cuatro pasos:
1. ecuaciones de Sokal (semilla);
2. solver periódico lineal por exponencial de matriz (_solve_exact): C1, C2 y R
   para ZVS, ZdVS y potencia con C constante y conmutación ideal;
3. solver no lineal (nlsolver.py): C1 externo, C2 y Cm con bobinas de espiras
   enteras, Coss(v), tiempo de caída tf, pérdidas y el LPF real como carga; la
   potencia pedida es la que llega a RL después del filtro;
4. los mismos componentes con compuerta y canal reales (nlsolver.gate_regime), para
   la disipación del FET, la potencia del driver y la salida con Vdd baja.
Es Python puro (sin NumPy)."""
import base64
import math
import sys
import time
from html import escape
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

import font_loader
import help_icon
import nlsolver
import schematics
from i18n import I18N, LANGUAGES, DEFAULT_LANG
from mosfets import load_buck, load_drivers, load_mosfets, MosfetDataError
from nlsolver import lin_solve as _lin_solve, newton as _newton

PI = math.pi

# Base de MOSFETs: mosfets.toml (ver mosfets.py y README). Cada entrada es un
# objeto Mosfet con vdss, id_a, ipm_a, rds_on, coss (pF), qg_nc, tf_s, rthjc.
try:
    FETS, BUCK, DRIVERS = load_mosfets(), load_buck(), load_drivers()
except MosfetDataError as _exc:
    raise SystemExit(f"Error en la base de MOSFETs: {_exc}")
# corriente pico de cada encapsulado, con todos sus canales en paralelo
DRIVERS = {_k: dict(_q, ipk_a=_q["ipk_a"] * _q.get("channels", 1)) for _k, _q in DRIVERS.items()}
# núcleo: (AL µH por 100 espiras, ID mm, OD mm, alto mm, Ae cm2), tabla Micrometals.
# AL en µH/100 esp = AL/10 en nH/N² (ej.: T50-2 = 4.9 nH/N² = 49 µH/100 esp).
# "2×" son dos toroides apilados: doble AL, alto y Ae. Dentro de cada material van de menor a mayor.
CORES = {"T37-6": (30, 5.21, 9.53, 3.25, .064), "T50-6": (40, 7.70, 12.7, 4.83, .112),
         "T68-6": (47, 9.40, 17.5, 4.83, .179), "T106-6": (116, 14.5, 26.9, 11.1, .659),
         "T37-2": (40, 5.21, 9.53, 3.25, .064), "T50-2": (49, 7.70, 12.7, 4.83, .112),
         "T68-2": (57, 9.40, 17.5, 4.83, .179), "T106-2": (135, 14.5, 26.9, 11.1, .659),
         "T130-6": (96, 19.8, 33.0, 11.1, .698), "T200-6": (104, 31.8, 50.8, 14.0, 1.27),
         "2×T200-6": (208, 31.8, 50.8, 28.0, 2.54),
         "T130-2": (110, 19.8, 33.0, 11.1, .698), "T200-2": (120, 31.8, 50.8, 14.0, 1.27),
         "2×T200-2": (240, 31.8, 50.8, 28.0, 2.54)}
MIX_RANGE = {"2": (.25e6, 20e6), "6": (3e6, 40e6)}            # rango de uso por material (Hz)
# ferrita para la RFC: (AL nH/N² a baja señal, le cm, Ae cm², ID mm, OD mm, alto mm, material), Fair-Rite
FERRITES = {"FT50-43": (440, 2.95, .129, 7.15, 12.7, 4.9, "43"), "FT82-43": (470, 5.26, .246, 13.2, 21.0, 6.35, "43"),
            "FT100-43": (645, 6.2, .40, 15.5, 25.4, 8.15, "43"), "FT114-43": (510, 7.3, .37, 19.0, 29.0, 7.5, "43"),
            "FT140-43": (885, 8.9, .78, 23.0, 35.55, 12.7, "43"), "FT140-61": (140, 8.9, .78, 23.0, 35.55, 12.7, "61")}
# orden de preferencia (núcleo, cantidad apilada)
RFC_CORES = [(k, 1) for k in FERRITES] + [("FT140-43", 2), ("FT140-61", 2)]
H_MAX = 2.0           # Oe: campo continuo máximo del material 43 (criterio; µi cae al acercarse a saturación)
H_MAX61 = 8.0         # Oe: ídem para el 61 (≈ 1000 G; satura por encima de 2500 G)
# permeabilidad compleja: (MHz, µ', µ''), CSV de Fair-Rite
MU43 = ((.1, 809.4, 7.77), (.3, 808.5, 13.13), (.5, 812.5, 18.86), (.7, 830.0, 26.0), (1.0, 851.4, 48.0),
        (1.434, 895.4, 99.86), (1.823, 911.4, 182.7), (2.513, 851.9, 324.8), (3.459, 708.0, 417.7),
        (4.959, 533.3, 431.9), (7.110, 394.0, 394.4), (10.194, 292.6, 340.0), (14.043, 226.3, 292.6),
        (20.956, 163.4, 241.5), (27.734, 126.7, 210.8), (35.263, 99.05, 186.1), (50.558, 64.71, 151.0),
        (69.642, 40.86, 122.3), (99.849, 21.83, 92.81))
MU61 = ((1.0, 123.6, .497), (2.06, 123.7, .490), (4.23, 124.2, .671), (6.83, 125.8, .916), (11.1, 129.1, 1.758),
        (14.4, 134.6, 3.359), (18.0, 143.4, 7.752), (22.5, 156.5, 22.54), (28.1, 158.3, 57.41), (34.1, 132.2, 84.36),
        (41.1, 102.4, 88.90), (49.3, 81.28, 83.85), (59.8, 65.96, 76.54))
MATERIALS = {"43": (800.0, MU43, H_MAX), "61": (125.0, MU61, H_MAX61)}     # µi, tabla, campo continuo máximo
VAC_VDD = 1.45        # tensión eficaz de RF en el drenador / Vdd, primera estimación para bobinar la RFC
VAC_TOL = .15         # diferencia con la simulada a partir de la cual se vuelve a bobinar
DT_MAX = 40.0         # °C: calentamiento admitido en núcleos y bobinas
RFC_PMAX = .02        # pérdida de la RFC buscada, fracción de Po
RFC_PWARN = .05       # pérdida de la RFC que dispara el aviso, fracción de Po
# flujo pico admisible en polvo de hierro (guía de calentamiento de Amidon): MHz → G
FLUX_GUIDE = ((.1, 500.0), (1.0, 150.0), (7.0, 57.0), (14.0, 42.0), (21.0, 36.0), (28.0, 30.0))
AWG = {18: 1.09, 20: .89, 22: .71, 24: .57, 26: .46, 28: .37}  # diámetro esmaltado mm
IMAX_AWG = {28: .5, 26: .8, 24: 1.2, 22: 1.8, 20: 2.8}         # corriente RF máxima (A)

QL_MIN = 2.0          # mínimo práctico de QL
K_RON = 1.365         # Sokal: resistencia serie equivalente 1,365·Ron
TJ_DESIGN = 100.0     # °C: Tj de diseño para Ron y disipador; Ron(Tj) = Ron25·((273,15+Tj)/298,15)^rds_t_exp
TA_DESIGN = 40.0      # °C: temperatura ambiente
# °C/W de la interfaz cápsula-disipador (TO-220): con aislante de mica y pasta, o metal con metal y pasta
RTH_CS = {"Mica": 1.6, "Direct": .5}
TIM_OPTIONS = ("Mica", "Direct", "Manual")
RTH_SINK = 2.0        # °C/W: disipador supuesto para anunciar la potencia máxima (criterio)
VGS_DRIVE = 10.0      # V: excitación de compuerta por defecto
VGS_RATED = 10.0      # V: VGS al que las hojas especifican Rds(on) y Qg
GATE_T = .10          # transición de compuerta (10–90 %) buscada, fracción del período
GATE_WARN = .20       # transición desde la cual se avisa, fracción del período
VGS_MARGIN = .8       # fracción del VGS máximo a partir de la cual se avisa
TJ_DRIVER = 125.0     # °C: Tj máxima del driver
IOFF_PO = 2.6         # corriente al abrir / (Po/Vdd), primera estimación para el tiempo de caída
TF_MIN = 1e-9         # s: caída de corriente mínima que se supone
TF_TOL = .15          # diferencia del tiempo de caída con el recalculado que obliga a repetir el diseño
QOSS_DEFAULT = 200.0  # Q de Coss (criterio: la hoja no lo da; baja con la frecuencia)
QOSS_FNOTE = 15e6     # Hz: desde aquí se recuerda que la pérdida de Coss es incierta
RON_TYP = .6          # Rds(on) de un FET típico y frío / la de diseño (máxima, a TJ_DESIGN)
FLOQUET_MAX = 1.0005  # multiplicador de Floquet a partir del cual el régimen no es estable
VPK_SUSPECT = 5.0     # Vds pico / Vdd desde el cual se comprueba la estabilidad de una variante
TF_RAMP = 1.25        # tf de hoja (90–10 %) → rampa lineal completa (100–0 %)
TF_FMAX = .17         # f·tf máximo práctico de la topología de bajo orden
GATE_TMAX = .3        # transición de compuerta (10–90 %) máxima, fracción del período (Sokal, QEX 2001)
F_MIN = 1e5           # Hz: frecuencia más baja con datos de ferrita y de flujo
COSS_K = {"RFC": .063, "Auto": .10}    # f·C·Vdd²/Po máximo que absorbe Coss: con RFC y con L1 finita
COSS_QL = 5.0         # QL con el que se midieron los coeficientes de COSS_K
# pérdida por compuerta lenta / Po ≈ a·s^b·(Vth/Vdd)^c, con s = transición de compuerta / período: ajuste a 359
# diseños simulados con gate_regime(), para estimar sin simular
GATE_FIT = (.338, 1.31, .61)
GATE_NOTE = .12       # transición desde la cual se avisa que falta esa pérdida si no hay datos para simularla
GATE_PHASES = 3       # fases de cada ROE, las de más disipación, que se repiten con la compuerta real
COSS_TILT = .1        # cambio de la pendiente log-log de Coss sobre el último punto, para el rango de Vds pico
COSS_FAR = 1000.0     # V: hasta dónde se prolonga esa variante
FLOQUET_NOTE = .98    # multiplicador de esa variante a partir del cual se avisa que queda poco margen
B_RFC = 50.0          # G: flujo de RF en ferrita desde el cual µ'' de señal débil deja de ser fiable (criterio)
TF_FEED = .3          # f·tf a partir del cual no se busca L1 finita
ETA_MIN = .5          # rendimiento mínimo práctico
PCON_MAX = .25        # pérdida de conducción máxima, fracción de Po
# Vds pico / Vdd ≈ VPK_BASE + VPK_COSS·x, con x (hasta 1) la parte del C1 admisible que ocupa Coss; con ROE 3:1 se
# suma VPK_SWR. Ajuste a 45 diseños simulados de 100 a 500 V, desvío típico 0,31
VPK_BASE, VPK_COSS, VPK_SWR = 3.5, 1.4, 1.0
IPK_ROE = 2.0         # corriente pico con ROE 3:1 / adaptada (ídem, de 1,3 a 2,1)
PD_ROE = {2: (2.0, .08), 3: (3.0, .18)}    # pérdida del FET con ROE ≈ a·(pérdida adaptada) + b·Po (ajuste a simulaciones)
PO_STAGE = 1.03       # potencia de la etapa / potencia en la antena, para estimar sin simular
DRIVER_IMAX = max(_q["ipk_a"] for _q in DRIVERS.values())     # A: driver más fuerte de la base
IRMS_IDC = 1.537      # Isw eficaz / Idc de la clase E ideal, para cuando no hay simulación
FTF_MAX = .5          # f·tf desde el cual la caída no entra en el semiperíodo de apagado y no se simula
RFC_ROUNDS = 2        # veces que se puede volver a bobinar la RFC con los valores simulados
IDC_TOL = .05         # diferencia de Idc con la del bobinado a partir de la cual se revisa
# f se ubica en un cero de reflexión del Chebyshev (Zin = RL exacta): fc = f/cos(m·π/2n)
LPF_ZERO = {5: 1, 7: 3}
LPF_RIPPLE = .1       # dB de rizado del Chebyshev
CM_MARGIN = 2.0       # margen de tensión de Cm sobre el pico
QC_DEFAULT = 1000.0   # Q de los capacitores (mínimo habitual de C0G de más de 30 pF)
XL1_RFC = 50.0        # ω·L1/R de diseño con RFC, si no se indica otro
XL1_RFC_MIN = 10.0    # mínimo que se acepta para una RFC
XL1_RES = 8.0         # ω·L1/R máximo del modo L1 finita
XL1_MIN = .7          # ω·L1/R mínimo del modo L1 finita
DECOUPLE = 110e-9     # F: desacoplo de RF de Vdd (10 nF + 100 nF), en paralelo con Cb4
DT_SHARE = .5         # error de alineación mínimo que se reserva, fracción del que por sí solo da la IMD
AM_FLAT = 1.3         # fc / audio máximo en AM: 0,5 dB de caída con Butterworth de 4.º orden
BUCK_VDR = 12.0       # V: tensión de compuerta de Q2 y Q3
BUCK_RDR = 5.0        # Ω: driver del modulador más resistencia externa
BUCK_VPL = 5.0        # V: meseta de Miller supuesta
BUCK_TDEAD = 40e-9    # s: tiempo muerto por flanco
BUCK_RHOT = 1.6       # Rds(on) a la Tj de trabajo / Rds(on) a 25 °C
BUCK_IMARGIN = 1.25   # corriente a 100 °C / corriente pico de Lb1
TOL = .05             # tolerancia de componentes en la tabla de sensibilidad
TOL_COSS = .2         # dispersión supuesta de Coss
P95 = 1.645 / math.sqrt(3)   # desvío ±Δ uniforme → percentil 95 de la suma
COSS_LAWS = ((.7, .33), (.5, .6))   # (Vj, m) extremos cuando la base no trae la curva
BAND_AUTO = .01       # semiancho de banda si no se indican f mín y f máx
VHF = 30e6            # Hz: desde aquí rige el límite de armónicos de VHF
COSS_SPREAD = .10     # rango de Vds pico entre prolongaciones de Coss, fracción, que se avisa
COSS_ZVS = .05        # Vds al cerrar con esas prolongaciones, fracción de Vdd, que se avisa
PO_SPREAD = .3        # dispersión de Po (percentil 95) por tolerancias que se avisa
# orden de las advertencias: diseño no válido, riesgo para el FET, componentes y datos
WARNING_ORDER = (
    "warn_c2", "warn_rload", "warn_coss", "warn_lpf", "warn_retune", "warn_unstable", "warn_solver", "warn_vds_break",
    "warn_ftf", "warn_rg_slow", "warn_vds", "warn_vds_tol", "warn_vds_swr", "warn_vds_swr_margin", "warn_coss_range", "warn_floquet", "warn_ipk", "warn_ipk_swr",
    "warn_idc", "warn_rth", "warn_tj", "warn_tj_swr", "warn_sink", "warn_pcon", "warn_eta", "warn_ig", "warn_driver",
    "warn_rg", "warn_gate_model", "warn_vgs", "warn_vgs_ron", "warn_rfc_sat", "warn_rfc_temp", "warn_rfc_flux", "warn_rfc_layer", "warn_rfc_loss",
    "warn_mu43", "warn_coil_temp", "warn_coil_flux", "warn_coil_layer", "warn_coil_awg", "warn_core_range",
    "warn_c2_big", "warn_qu", "warn_l1_finite", "warn_harm", "warn_po_spread", "warn_partial", "warn_obsolete",
    "warn_estimated")
# argumentos de una advertencia que son claves de texto (<nombre>_<valor>)
TEXT_ARGS = ("shown", "state", "norm")
CAP_VMARGIN = 3.0     # ídem / pico adaptado, para el LPF sin ROE simulada
SWR_VMARGIN = 1.5     # tensión nominal de los capacitores / pico simulado con la peor ROE
TF_SPREAD = (.5, 2)   # factores de tf en la tabla de sensibilidad
CS_NOTE = 100e-12     # F: C1 externo por debajo del cual se recuerda la capacidad de montaje
LD_FMIN = 14e6        # Hz: desde aquí se advierte por la inductancia de terminales
PO_TOL, ZVS_TOL = .005, .01  # tolerancias para dar un diseño por resuelto (Po, Vds/Vdd)
E24 = (10, 11, 12, 13, 15, 16, 18, 20, 22, 24, 27, 30, 33, 36, 39, 43, 47, 51, 56, 62, 68, 75, 82, 91)
SIM_N = 720           # muestras por período del solver (paso T/720)
SIM_N_FIT = 240       # muestras por período durante el ajuste (más rápido)
G_OFF = 1e-6          # conductancia del interruptor abierto (Roff = 1 MΩ, como el netlist)


class DesignError(ValueError):
    """Error de validación; `key` es la clave de traducción err_<key>."""

    def __init__(self, key):
        super().__init__(key)
        self.key = key


def eng(v, u):
    """Notación de ingeniería con 3 cifras; el prefijo se elige después de redondear."""
    v = float(f"{v:.3g}")
    for k, p in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")):
        if abs(v) >= k * (1 - 1e-9):
            return f"{v / k:.3g} {p}{u}"
    return f"{v:.3g} {u}"  # menor que 1 fF: notación científica


def floor_text(x, digits=2):
    """x recortado hacia abajo a esa cantidad de cifras significativas (sin decimales desde 100)."""
    if x <= 0:
        return "0"
    step = 10.0 ** (min(math.floor(math.log10(x)), 2) + 1 - digits) if x < 100 else 1.0
    return f"{math.floor(x / step + 1e-9) * step:.10g}"


# ---------------------------------------------------------------------------
# Álgebra lineal mínima (Python puro): matrices como listas de filas
# ---------------------------------------------------------------------------
def _mat_mul(a, b):
    cols = list(zip(*b))
    return [[sum(x * y for x, y in zip(row, col)) for col in cols] for row in a]


def _mat_vec(a, v):
    return [sum(x * y for x, y in zip(row, v)) for row in a]


def _scale(a, s):
    return [[x * s for x in row] for row in a]


def _expm(a):
    """Exponencial de matriz por escalado y cuadrado con serie de Taylor."""
    n = len(a)
    norm = max(sum(abs(v) for v in row) for row in a)
    s = 0
    while norm / (2 ** s) > .5:
        s += 1
    As = _scale(a, 2.0 ** -s)
    e = [[float(i == j) for j in range(n)] for i in range(n)]
    term = [row[:] for row in e]
    for k in range(1, 20):
        term = _scale(_mat_mul(term, As), 1.0 / k)
        e = [[x + y for x, y in zip(re, rt)] for re, rt in zip(e, term)]
    for _ in range(s):
        e = _mat_mul(e, e)
    return e


# ---------------------------------------------------------------------------
# Solver periódico lineal de la etapa clase E (C constante, conmutación ideal)
# ---------------------------------------------------------------------------
def _stamp(g_mat, idx, p, q, g):
    i, j = idx.get(p), idx.get(q)
    if i is not None:
        g_mat[i][i] += g
    if j is not None:
        g_mat[j][j] += g
    if i is not None and j is not None:
        g_mat[i][j] -= g
        g_mat[j][i] -= g


def _incidence(idx, branches, n):
    """Matriz de incidencia nodos × ramas (+1 en el nodo de salida, −1 en el de llegada)."""
    b = [[0.0] * len(branches) for _ in range(n)]
    for j, (p, q) in enumerate(branches):
        if p in idx:
            b[idx[p]][j] += 1.0
        if q in idx:
            b[idx[q]][j] -= 1.0
    return b


def _model(p, g_sw):
    """Modelo MNA de la etapa con el interruptor en conductancia g_sw.

    Estados x = [tensiones de capacitores; corrientes de inductores]. Devuelve
    la matriz Ã (x' = Ã·[x; 1]) y Q, que da nodos, I_Vdd e I_C a partir de [x; 1]."""
    L1, L2, rL2, C1, C2 = p["L1"], p["L2"], p["rL2"], p["C1"], p["C2"]
    lm, cm, up, rLm = p["lm"], p["cm"], p["up"], p["rLm"]
    if lm <= 1e-10:            # R = RL: sin red L
        nodes = ["vdd", "d", "a", "o"]
        inds = [("vdd", "d", L1, 0.0), ("a", "o", L2, rL2)]
        caps = [("d", "0", C1), ("d", "a", C2)]
    elif up:                   # Cm en la carga: L2 y Lm quedan en serie sin nodo intermedio
        nodes = ["vdd", "d", "a", "o"]
        inds = [("vdd", "d", L1, 0.0), ("a", "o", L2 + lm, rL2 + rLm)]
        caps = [("d", "0", C1), ("d", "a", C2), ("o", "0", cm)]
    else:                      # Cm en el lado del drenador
        nodes = ["vdd", "d", "a", "b", "o"]
        inds = [("vdd", "d", L1, 0.0), ("a", "b", L2, rL2), ("b", "o", lm, rLm)]
        caps = [("d", "0", C1), ("d", "a", C2), ("b", "0", cm)]
    resistors = [("d", "0", g_sw), ("o", "0", 1.0 / p["rl"]), ("vdd", "d", 1.0 / p["rp"])]
    idx = {nd: i for i, nd in enumerate(nodes)}
    n, nj, nk = len(nodes), len(inds), len(caps)
    m, s = n + 1 + nk, nk + nj
    g_mat = [[0.0] * n for _ in range(n)]
    for a_, b_, g in resistors:
        _stamp(g_mat, idx, a_, b_, g)
    bi = _incidence(idx, [(e[0], e[1]) for e in inds], n)
    bc = _incidence(idx, [(e[0], e[1]) for e in caps], n)
    mat = [[0.0] * m for _ in range(m)]
    for i in range(n):              # KCL: G·V + e·I_Vdd + Bc·I_C = −Bi·i_L
        mat[i][:n] = g_mat[i]
        mat[i][n] = 1.0 if i == idx["vdd"] else 0.0
        for k in range(nk):
            mat[i][n + 1 + k] = bc[i][k]
    mat[n][idx["vdd"]] = 1.0        # V_vdd = Vcc
    for k in range(nk):             # V_p − V_q = v_C (restricción del capacitor)
        for j in range(n):
            mat[n + 1 + k][j] = bc[j][k]
    rhs = [[0.0] * (s + 1) for _ in range(m)]
    for i in range(n):
        for j in range(nj):
            rhs[i][nk + j] = -bi[i][j]
    for k in range(nk):
        rhs[n + 1 + k][k] = 1.0
    rhs[n][s] = p["vcc"]
    sol = _lin_solve(mat, [[rhs[r][c] for r in range(m)] for c in range(s + 1)])
    q_mat = [[sol[c][r] for c in range(s + 1)] for r in range(m)]
    # C·dv/dt = I_C ;  L·di/dt = V_p − V_q − r·i
    smat = [[0.0] * m for _ in range(s)]
    for k, e in enumerate(caps):
        smat[k][n + 1 + k] = 1.0 / e[2]
    for j, e in enumerate(inds):
        for i in range(n):
            smat[nk + j][i] = bi[i][j] / e[2]
    a_mat = [[0.0] * (s + 1) for _ in range(s + 1)]
    for r in range(s):
        for c in range(s + 1):
            a_mat[r][c] = sum(smat[r][k] * q_mat[k][c] for k in range(m))
    for j, e in enumerate(inds):
        a_mat[nk + j][nk + j] -= e[3] / e[2]
    return dict(A=a_mat, Q=q_mat, n=n, K=nk, d=idx["d"], o=idx["o"])


def _periodic_start(e_off, e_on):
    """Punto fijo del período: Φ = E_off·E_on (primero ON, luego OFF)."""
    phi = _mat_mul(e_off, e_on)
    s = len(phi) - 1
    am = [[phi[i][j] - (1.0 if i == j else 0.0) for j in range(s)] for i in range(s)]
    rhs = [-phi[i][s] for i in range(s)]
    return _lin_solve(am, [rhs])[0]


def _simulate(p, n_samp):
    """Estado estacionario periódico y muestras de un período (interruptor ideal + Ron)."""
    f, rl = p["f"], p["rl"]
    gon = 1.0 / p["ron"]
    m_on = _model(p, gon)
    m_off = _model(p, G_OFF)
    T = 1.0 / f
    h = T / n_samp
    x0 = _periodic_start(_expm(_scale(m_off["A"], T / 2)), _expm(_scale(m_on["A"], T / 2)))
    z0 = x0 + [1.0]
    ic1_end = _mat_vec(m_off["Q"], z0)[m_off["n"] + 1]   # I_C1 en T⁻ (switch abierto)
    e_on = _expm(_scale(m_on["A"], h))
    e_off = _expm(_scale(m_off["A"], h))
    half = n_samp // 2
    z = z0
    vd, vo = [], []
    for k in range(n_samp):
        on = k < half
        mm = m_on if on else m_off
        y = _mat_vec(mm["Q"], z)
        vd.append(y[mm["d"]])
        vo.append(y[mm["o"]])
        z = _mat_vec(e_on if on else e_off, z)
    return dict(x0=x0, vd=vd, vo=vo, po=sum(v * v for v in vo) / n_samp / rl,
                vds0=x0[0], ic1_end=ic1_end)


def _harmonics(v):
    """Niveles de H2…H5 en dBc respecto de la fundamental (DFT de un período)."""
    n = len(v)
    mags = {}
    for hn in (1, 2, 3, 4, 5):
        re = sum(x * math.cos(2 * PI * hn * k / n) for k, x in enumerate(v))
        im = sum(x * math.sin(2 * PI * hn * k / n) for k, x in enumerate(v))
        mags[hn] = 2 * math.hypot(re, im) / n
    return {hn: 20 * math.log10(max(mags[hn], 1e-30) / mags[1]) for hn in (2, 3, 4, 5)}


def _rms(x):
    return math.sqrt(sum(v * v for v in x) / len(x))


def _network(r, rl, w):
    """Red L de adaptación R→RL: (Lm, Cm, Cm en la carga?) como en Sokal."""
    q = math.sqrt(max(r, rl) / min(r, rl) - 1)
    return q * min(r, rl) / w, q / (w * max(r, rl)), r < rl


def _params(d, w, c1, c2, l2, lm, cm, up):
    """Componentes de la etapa para el solver lineal."""
    return dict(f=d["f"], vcc=d["vcc"], ron=d["ron"], L1=d["L1"], C1=c1, C2=c2, L2=l2,
                rp=d["rp"], rL2=w * l2 / d["qu"] + 1 / (w * c2 * d["qc"]), rLm=w * lm / d["qum"],
                lm=lm, cm=cm, up=up, rl=d["rl"])


def _solve_exact(d, w):
    """Ajusta (C1, C2, R) con L2 = QL·R/ω ideal: ZVS, ZdVS y potencia, modelo lineal."""
    def params(x):
        c1, c2, r = (math.exp(v) for v in x)
        return _params(d, w, c1, c2, d["ql"] * r / w, *_network(r, d["rl"], w)), r

    def resid(x, n):
        st = _simulate(params(x)[0], n)
        return [st["vds0"] / d["vcc"], st["ic1_end"] / (d["pos"] / d["vcc"]), st["po"] / d["pos"] - 1]

    x = _newton([math.log(d["C1"]), math.log(d["C2"]), math.log(d["R"])], resid, SIM_N_FIT)
    if x is None:
        return None
    p, r = params(x)
    return dict(p=p, R=r, vpk=max(_simulate(p, SIM_N_FIT)["vd"]))


def real_inductance(L, core):
    """Inductancia que resulta al bobinar un número entero de espiras."""
    return CORES[core][0] * (_turns(L, core) / 100) ** 2 * 1e-6


def _turns(L, core):
    return max(1, round(100 * math.sqrt(L * 1e6 / CORES[core][0])))


def permeability(material, f):
    """(µ', µ'') de una ferrita a la frecuencia f; interpolación log-log de su tabla.

    Por debajo de la tabla µ'' es proporcional a f; por encima se usa el último punto."""
    x, table = f / 1e6, MATERIALS[material][1]
    if x <= table[0][0]:
        return table[0][1], table[0][2] * x / table[0][0]
    for (a, r1, i1), (b, r2, i2) in zip(table, table[1:]):
        if x <= b:
            u = math.log(x / a) / math.log(b / a)
            return r1 * (r2 / r1) ** u, i1 * (i2 / i1) ** u
    return table[-1][1:]


def mu43(f):
    """(µ', µ'') del material 43 a la frecuencia f."""
    return permeability("43", f)


def rfc_model(core, turns, f, stack=1):
    """RFC de ferrita a la frecuencia f: (L0 de baja frecuencia, Lp, Rp en paralelo)."""
    al, mat = FERRITES[core][0], FERRITES[core][6]
    re, im = permeability(mat, f)
    L0 = al * stack * turns * turns * 1e-9
    q = (re * re + im * im) / MATERIALS[mat][0]
    return L0, L0 * q / re, 2 * PI * f * L0 * q / im


def toroid_area(idm, od, h):
    """Superficie de un toroide (cm²), medidas en mm."""
    return (PI * (od + idm) * h + PI / 2 * (od * od - idm * idm)) / 100


def heating(p, area):
    """Calentamiento (°C) de un toroide al aire con p vatios y area cm² (fórmula de Micrometals)."""
    return (1e3 * max(p, 0.0) / area) ** .833


def harm_limit(f, po):
    """Atenuación mínima de los armónicos (dB bajo la portadora) para po vatios a f hercios.

    Bajo 30 MHz, la más exigente entre FCC 97.307(d) (43 dB) y el apéndice 3 del Reglamento de
    Radiocomunicaciones (la menor entre 43 + 10·log10(P) y 50 dB). Desde 30 MHz, FCC 97.307(e):
    60 dB sobre 25 W; hasta 25 W, 40 dB y no más de 25 µW, sin exigir bajar de 10 µW."""
    if f < VHF:
        return round(max(43.0, min(43 + 10 * math.log10(po), 50.0)), 1)
    if po > 25:
        return 60.0
    return round(min(max(40.0, 10 * math.log10(po / 25e-6)), 10 * math.log10(po / 10e-6)), 1)


def warning_text(key, kw, tr):
    """Texto de una advertencia; los argumentos de TEXT_ARGS se traducen."""
    for name in TEXT_ARGS:
        if name in kw:
            label = f"{name}_{kw[name]}"
            kw = dict(kw, **{name: tr(label)})
    return tr(key, **kw)


def wire_awg(irms):
    """Calibre para una corriente eficaz, según IMAX_AWG."""
    return next((g for g in (28, 26, 24, 22, 20) if irms <= IMAX_AWG[g]), 18)


def wire_resistance(awg, cm):
    """Resistencia óhmica (Ω) de cm centímetros de alambre de cobre a unos 60 °C."""
    d = .0127 * 92 ** ((36 - awg) / 39)                 # diámetro desnudo en cm
    return 2.0e-6 * cm / (PI * d * d / 4)


def rfc_winding(L, idc, vcc, f, po, vac=VAC_VDD):
    """RFC sobre ferrita: el primer núcleo de RFC_CORES que cumple todos los límites.

    Límites: ω·L, pérdida ≤ RFC_PMAX·Po, calentamiento ≤ DT_MAX, campo continuo del material y
    una sola capa. vac: tensión eficaz de RF en el drenador / Vdd. Si ninguno cumple se toma
    el menos excedido; prevalece la inductancia y se limita el resto por el campo."""
    v2, awg, best = (vac * vcc) ** 2, wire_awg(idc), None
    for core, stack in RFC_CORES:
        _, le, ae, idm, od, h, mat = FERRITES[core]
        h *= stack
        area, hmax = toroid_area(idm, od, h), MATERIALS[mat][2]
        _, lp1, rp1 = rfc_model(core, 1, f, stack)
        p_max = min(RFC_PMAX * po, area * DT_MAX ** (1 / .833) / 1e3)
        n_l = max(1, math.ceil(math.sqrt(L / lp1) - .25))
        n = max(n_l, math.ceil(math.sqrt(v2 / p_max / rp1)))
        per_turn, nmax = .4 * PI * idc / le, int(PI * (idm - AWG[awg]) / AWG[awg])
        excess = max(n * per_turn / hmax, n / nmax)
        if best is None or excess < best[0]:
            best = (excess, core, stack, n, n_l, per_turn, hmax, nmax, area, ae * stack, h)
        if excess <= 1:
            break
    excess, core, stack, n, n_l, per_turn, hmax, nmax, area, ae, h = best
    if excess > 1:
        n = max(n_l, min(n, int(hmax / per_turn)))
    L0, lp, rp = rfc_model(core, n, f, stack)
    _, _, _, idm, od, _, mat = FERRITES[core]
    cm = n * (2 * h + od - idm + 4 * AWG[awg] + .6) / 10 + 5
    return dict(core=core if stack == 1 else f"{stack}×{core}", N=n, L0=L0, L=lp, rp=rp, h=n * per_turn, hmax=hmax,
                target=L, material=mat, awg=awg, nmax=nmax, wire=cm, rcu=wire_resistance(awg, cm), area=area, ae=ae,
                idc=idc, vac=vac)


# ---------------------------------------------------------------------------
# Solver no lineal: Coss(v), tf, pérdidas y bobinas de espiras enteras
# ---------------------------------------------------------------------------
def lpf_net(d):
    """LPF con pérdidas en el formato de nlsolver."""
    w = 2 * PI * d["f"]
    return [("L", el[1], w * el[1] / d["quf"]) if el[0] == "L" else ("C", el[1], w * el[1] / d["qc"])
            for el in d["lpf"][1]]


def nl_params(d, c1x, c2, l2, lm, cm, up):
    """Componentes de la etapa en el formato de nlsolver, terminada en RL."""
    w = 2 * PI * d["f"]
    kind = 0 if lm <= 1e-10 else 1 if up else 2
    rl2, rc2 = w * l2 / d["qu"], 1 / (w * c2 * d["qc"])
    return dict(kind=kind, f=d["f"], vcc=d["vcc"], ron=d["ron"], rl=d["rl"], L1=d["L1"], rp=d["rp"],
                coss_tab=(d["coss_points"], False, d["cj0"]) if d["coss_points"] else None, C1x=c1x, cj0=d["cj0"], vj=d["vj"], mj=d["mj"], C2=c2, rc2=rc2, L2=l2, rl2=rl2, r2=rl2 + rc2,
                lm=lm if kind else 0.0, rm=w * lm / d["qum"] if kind else 0.0, cm=cm if kind else 0.0,
                gcm=w * cm / d["qc"] if kind else 0.0, tf=d["tf"], lpf=None, xl=0.0, cl=0.0)


def _start(p):
    """Estados al cierre [vc2, iL1, iL2] según el modelo lineal."""
    x = _simulate(p, SIM_N_FIT)["x0"]
    return [x[1], x[2], x[3]] if p["lm"] <= 1e-10 else [x[1], x[3], x[4]]


def _nl_newton(d, make, x0, y0, ceq):
    """Busca estados e incógnitas de diseño con ZVS y ZdVS (y potencia con 3 incógnitas).

    make(y) → componentes. Primero prueba el modelo completo; si no converge llega a él
    por etapas desde C constante y apertura ideal. Devuelve (y, estados) o None."""
    ns, vcc, cur = len(x0), d["vcc"], d["pos"] / d["vcc"]
    scale = [vcc, cur, cur, vcc, cur][:ns]

    def solve(z, blend):
        def resid(v, n):
            p = make(v[ns:])
            p["C1x"] += (1 - blend) * ceq
            p["cj0"], p["tf"] = blend * p["cj0"], blend * p["tf"]
            xe, ve, po, _ = nlsolver.period(p, [a * b for a, b in zip(v, scale)], n, False)
            r = [a / c - b for a, b, c in zip(xe, v, scale)] + [ve / vcc, nlsolver.cap_current(p, xe, ve) / cur]
            return r + [po / d["pos"] - 1] if len(y0) == 3 else r
        return _newton(z, resid, SIM_N_FIT)

    z0 = [a / b for a, b in zip(x0, scale)] + list(y0)
    z = solve(z0, 1.0)
    if z is None:
        z = z0
        for blend in (0.0, .25, .5, .75, 1.0):
            z = solve(z, blend)
            if z is None:
                return None
    return z[ns:], [a * b for a, b in zip(z, scale)]


def _nl_ideal(d, w, g):
    """Ajusta C1 externo, C2 y R con L2 = QL·R/ω y la carga ya transformada a R.

    g: aproximación dict(C1x, C2, R, x0). Devuelve otro igual, o None."""
    unit = .2 / (w * g["R"])

    def make(y):
        r = math.exp(y[2])
        p = nl_params(d, y[0] * unit, math.exp(y[1]), d["ql"] * r / w, 0.0, 0.0, False)
        p["rl"] = r
        return p

    ceq = coss_mean(d, 3.7 * d["vcc"])
    sol = _nl_newton(d, make, g["x0"], [g["C1x"] / unit, math.log(g["C2"]), math.log(g["R"])], ceq)
    if sol is None:
        return None
    (a, b, c), x = sol
    return dict(C1x=a * unit, C2=math.exp(b), R=math.exp(c), x0=x)


def _with_lpf(d, make, x0, y0):
    """Reajusta C1 externo, C2 y Cm con el LPF como carga: ZVS, ZdVS y Po en la antena.

    Newton sobre los componentes; cada evaluación busca su régimen permanente. Devuelve
    (componentes, estados), o None si no hay solución realizable."""
    net, cur, cache, last = lpf_net(d), d["po"] / d["vcc"], [], [x0]

    def sim(y):
        p = dict(make(y), lpf=net)
        x = nlsolver.steady(p, last[0], SIM_N_FIT, False, cache, False)
        _, ve, po, _ = nlsolver.period(p, x, SIM_N_FIT, False)
        return p, x, ve, po

    def resid(y, _):
        p, x, ve, po = sim(y)
        last[0] = x
        r = [ve / d["vcc"], nlsolver.cap_current(p, x, ve) / cur, po / d["po"] - 1]
        return r[:len(y)]

    y = _newton(list(y0), resid, 0, 1e-5, 20)
    if y is None or make(y)["C1x"] < d["cs"]:
        return None
    p, x, ve, po = sim(y)
    # el ajuste no incluye el diodo: si llegara a conducir, la solución no vale
    xe, ve, po, _ = nlsolver.period(p, x, SIM_N_FIT, True)
    if abs(ve) > ZVS_TOL * d["vcc"] or abs(po / d["po"] - 1) > PO_TOL or \
            max(abs(a - b) for a, b in zip(xe[1:2], x[1:2])) > 1e-3 * cur:
        return None
    return p, x


def _fit(d, w, g, tries=7):
    """Fija L2 y Lm a espiras enteras (las ideales o vecinas) y reajusta C1 externo, C2 y Cm.

    Primero sobre RL y, desde ahí, con el LPF puesto. Devuelve (componentes, estados) o None.
    tries: combinaciones de espiras vecinas que se prueban."""
    core = d["core"]
    al = CORES[core][0]
    lm0, cm0, up = _network(g["R"], d["rl"], w)
    has_lm = lm0 > 1e-10
    n2, nm = _turns(d["ql"] * g["R"] / w, core), _turns(lm0, core) if has_lm else 0
    unit = .2 / (w * g["R"])
    ceq = coss_mean(d, 3.7 * d["vcc"])
    y0 = [g["C1x"] / unit, math.log(g["C2"])] + ([math.log(cm0)] if has_lm else [])
    for d2, dm in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1))[:tries]:
        if n2 + d2 < 1 or (has_lm and nm + dm < 1):
            continue
        l2 = al * ((n2 + d2) / 100) ** 2 * 1e-6
        lm = al * ((nm + dm) / 100) ** 2 * 1e-6 if has_lm else 0.0

        def make(y):
            return nl_params(d, y[0] * unit, math.exp(y[1]), l2, lm, math.exp(y[2]) if has_lm else 0.0, up)

        kind = make(y0)["kind"]
        try:
            x0 = nlsolver.steady(make(y0), g["x0"] + [0.0] * kind, SIM_N_FIT)
            sol = _nl_newton(d, make, x0, y0, ceq)
            sol = _with_lpf(d, make, sol[1], sol[0]) if sol else None
        except (ArithmeticError, ValueError, OverflowError):
            sol = None
        if sol:
            return sol
    return None


def _finite_feed(d, w, g, lin):
    """Reduce L1 hasta que el C1 necesario absorba Coss (clase E con L1 finita).

    g es la solución no lineal con RFC; si no existe se baja con el modelo lineal desde
    lin hasta el primer L1 donde el no lineal converge. Devuelve (d con L1 bobinable, aproximación, componentes y estados) o None."""
    r0 = d["vcc"] ** 2 / d["pos"] * .5168
    al = CORES[d["core"]][0]
    margin = d["cs"] + .05 * coss_mean(d, 3.7 * d["vcc"])

    def at(L1, last):
        dd = dict(d, L1=L1, rp=w * L1 * d["qu"], feed="res")
        return dd, _nl_ideal(dd, w, last)

    x, last, factor = w * d["L1"] / r0, g, .75
    if last is None:
        ceq = coss_mean(d, 3.7 * d["vcc"])
        cur, x = lin, XL1_RES
        while last is None:
            x *= .8
            if x <= XL1_MIN:
                return None
            q = cur["p"]
            cur = _solve_exact(dict(d, L1=x * r0 / w, rp=x * r0 * d["qu"], C1=q["C1"], C2=q["C2"], R=cur["R"]), w)
            if cur is None:
                return None
            q = cur["p"]
            if q["C1"] > ceq:
                last = at(x * r0 / w, dict(C1x=q["C1"] - ceq, C2=q["C2"], R=cur["R"], x0=_start(q)))[1]
    while x > XL1_RES or last["C1x"] < margin:
        if x <= XL1_MIN or factor > .97:
            return None
        new = at(x * factor * r0 / w, last)[1]
        if new is None:                  # paso demasiado largo: se acorta
            factor = math.sqrt(factor)
            continue
        x, last = x * factor, new
    n = int(100 * math.sqrt(x * r0 / w * 1e6 / al))
    for turns in range(n, max(n - 5, 0), -1):
        dd, new = at(al * (turns / 100) ** 2 * 1e-6, last)
        if new is None:
            return None
        last = new
        sol = _fit(dd, w, last, 3)
        if sol:
            dd["l1"] = dict(core=d["core"], N=turns, L=dd["L1"], h=0.0, target=dd["L1"])
            return dd, last, sol
    return None


def _apply(d, p, x0, solved):
    """Vuelca en d los componentes p (con su LPF) y todo lo que sale de simularlos."""
    cache = []
    st = nlsolver.simulate(p, nlsolver.steady(p, x0, SIM_N_FIT, True, cache), SIM_N, True, cache)
    w, cur = 2 * PI * d["f"], d["po"] / d["vcc"]
    a, b, c, dd = _ladder(d["lpf"][1], d["f"], d["f"], d["quf"], d["qc"])
    zl = (a * d["rl"] + b) / (c * d["rl"] + dd)
    ycm = p["gcm"] + 1j * w * p["cm"]
    ideal = 1 / (1 / zl + ycm) + p["rm"] + 1j * w * p["lm"] if p["kind"] < 2 else \
        1 / (1 / (zl + p["rm"] + 1j * w * p["lm"]) + ycm)
    vpk, stage = max(st["vd"]), st["po"] + st["p_lpf"]
    fc, elements, atten = d["lpf"]
    d["lpf"] = (fc, _rewire(elements, [i for i, _ in st["lpf"]]), atten)
    d.update(C1x=p["C1x"], C2=p["C2"], L2=p["L2"], lm=p["lm"], cm=p["cm"], up=p["kind"] == 1, solved=solved,
             R=ideal.real, X=ideal.imag, vpk=vpk, ipk=max(st["isw"]), ioff=st["ioff"], nl=p, x0=st["x0"],
             cache=cache, wave=(st["vd"] + st["vd"][:1], st["isw"] + st["isw"][:1]),
             sim=dict(zvs=st["vds0"], zdvs=st["ic1_end"] / cur, po=st["po"], po_stage=stage,
                      idc=st["idc"], vmin=min(st["vd"]), p_ron=st["p_ron"], p_off=st["p_off"], p_on=st["p_on"],
                      ion_pk=st["ion_pk"], p_diode=st["p_diode"], p_l1=st["p_l1"], p_l2=st["p_l2"], p_lm=st["p_lm"],
                      p_c2=st["p_c2"], p_cm=st["p_cm"], p_lpf=st["p_lpf"], lpf=st["lpf"], vc2pk=max(st["vc2"]),
                      vcmpk=st["vcm"] if p["kind"] else math.sqrt(2 * stage * d["rl"]),
                      irms=st["irms"], rms1=math.sqrt(st["msc1"]), rms2=math.sqrt(st["ms2"]), rms3=math.sqrt(st["ms3"]),
                      rmsl1=math.sqrt(max(st["ms1"] - st["idc"] ** 2, 0)),
                      harm=_harmonics(st["vo"]), harm_drain=_harmonics(st["vd"])))


# ---------------------------------------------------------------------------
# Diseño
# ---------------------------------------------------------------------------
def coss_equivalent(coss_ref, v_ref, v, vj=.7, m=.5):
    """Capacidad lineal que acumula la misma carga que Coss(v) entre 0 y v."""
    c0 = coss_ref * (1 + v_ref / vj) ** m
    return c0 * vj / (1 - m) * ((1 + v / vj) ** (1 - m) - 1) / v


def coss_mean(d, v):
    """Capacidad lineal con la misma carga que la Coss del diseño d entre 0 y v (F)."""
    if d["coss_points"]:
        return nlsolver.coss_curve(d["coss_points"], False, d["cj0"], d["vj"], d["mj"]).mean(v)
    return coss_equivalent(d["coss_ref"], d["coss_vds"], v, d["vj"], d["mj"])


def fet_coss_mean(m, v, n=1):
    """Ídem para n transistores Mosfet en paralelo."""
    c = m.coss * n * 1e-12
    return coss_mean(dict(coss_points=tuple((x, y * n * 1e-12) for x, y in m.coss_points), coss_ref=c, coss_vds=m.coss_vds,
                          vj=m.coss_vj, mj=m.coss_m, cj0=c * (1 + m.coss_vds / m.coss_vj) ** m.coss_m), v)


def gate_share(qg, vgs, r, f):
    """Transición de compuerta de 10 a 90 %, fracción del período, con r Ω entre el driver y el canal."""
    return math.log(9) * qg / vgs * r * f


def pick_driver(qg, qsw, vgs, f, rg):
    """(nombre, datos) del driver para el diseño: el primero de la base con corriente para GATE_T,
    temperatura admisible y transición de hasta GATE_WARN; si ninguno cumple todo, el de más corriente.

    qg: carga que fija el pico y la transición; qsw: la que se disipa; rg: Ω internos del FET."""
    need = math.log(9) * qg * f / GATE_T
    fits = [q for q in DRIVERS.items() if q[1]["ipk_a"] >= need and
            TA_DESIGN + qsw * vgs * f * q[1]["rthja_c_w"] <= TJ_DRIVER and
            gate_share(qg, vgs, rg + vgs / q[1]["ipk_a"], f) <= GATE_WARN]
    return fits[0] if fits else max(DRIVERS.items(), key=lambda q: q[1]["ipk_a"])


def fall_time(m, ioff, n, rdrv):
    """Caída de la corriente de drenador, rampa completa 100–0 % en s, con n FET Mosfet y un driver de rdrv Ω.

    La corriente ioff se reparte entre los n. Suma el paso de la compuerta desde la tensión que
    sostiene esa corriente (Vth + I/gfs) hasta Vth, con Ciss a baja Vds, y el retardo por la
    inductancia de source. Cada compuerta ve su Rg y n veces la resistencia del driver común."""
    i = ioff / n
    plateau = m.vth + i / m.gfs
    return max((m.rg_ohm + n * rdrv) * m.ciss0 * 1e-12 * math.log(plateau / m.vth) + m.ls_nh * 1e-9 * i / plateau, TF_MIN)


def charge_slope(m):
    """Pendiente de la carga de compuerta después de la meseta, en nC/V: Cgs más Cgd con Vds ≈ 0."""
    return (m.qg_nc - m.qgs_nc - m.qgd_nc) / max(VGS_RATED - m.vth - m.id_a / 2 / m.gfs, 2.0)


def gate_charge(m, n, vgs):
    """(carga máxima, carga con ZVS) de n compuertas en C.

    Con ZVS el drenador ya está en cero al cerrar: no hay meseta, y toda la excursión se hace con la
    pendiente alta de la curva de carga. Sin Qgs en la base se descuenta solo la carga de Miller."""
    full = m.qg_nc * max(1.0, vgs / VGS_RATED)
    zvs = full - m.qgd_nc
    if min(m.qgs_nc, m.gfs, m.vth) > 0:
        zvs = min(full, max(zvs, charge_slope(m) * vgs))
    return full * n * 1e-9, zvs * n * 1e-9


def gate_spec(m, n, ron, vgs, r):
    """Compuerta y canal de n FET Mosfet para nlsolver.gate_regime(), con r Ω entre la onda cuadrada y el canal.

    ron es la de diseño: un cuarto se reparte al canal con Vgs = vgs y tres cuartos quedan en serie. La
    inductancia de source se toma de 1 nH como mínimo."""
    low, top, slope = _crss_law(m)
    return dict(r=r, vgs=vgs, vth=m.vth, kp=1 / (.25 * ron * max(vgs - m.vth, 1.0)), rs=.75 * ron, ls=max(m.ls_nh, 1.0) * 1e-9 / n,
                cgs=(m.ciss - m.crss) * n * 1e-12, cgd=(low * n * 1e-12, top * n * 1e-12, slope))


def gate_real(d, p, x0, v0=0.0, **kw):
    """gate_regime() con la compuerta del diseño d y los componentes p. None si faltan datos o no converge."""
    m = FETS[d["fet"]]
    if not m.has_vdmos:
        return None
    try:
        return nlsolver.gate_regime(p, gate_spec(m, d["n"], d["ron"], d["vgs"], d["rg"] + d["rdrv"]), x0, v0, **kw)
    except (ArithmeticError, ValueError):
        return None


def coss_ql(ql):
    """Coeficiente ideal f·C1·Vdd²/Po para ese QL, de las ecuaciones de Sokal."""
    return (.99866 + .91424 / ql - 1.03175 / ql ** 2) / 34.2219 / (.576801 * (1.001245 - .451759 / ql - .402444 / ql ** 2))


def vpk_ratio(m, vcc, po, f, n=1, ql=5.0, cs=0.0):
    """Vds pico / Vdd estimado sin simular; crece con la parte de C1 que es Coss. Con po = 0, la mayor."""
    x = f * (fet_coss_mean(m, min(3.6 * vcc, m.vdss), n) + cs) * vcc ** 2 / (po * coss_ql(ql)) if po > 0 else 1.0
    return VPK_BASE + VPK_COSS * min(x, 1.0)


def safe_vdd(m, po, f, n=1, ql=5.0, cs=0.0, frac=.8, extra=0.0):
    """Vdd con la que el Vds pico estimado, con `extra` sumado a su cociente, llega a frac·Vdss."""
    lo, hi = 0.0, frac * m.vdss / VPK_BASE
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if mid * (vpk_ratio(m, mid, po, f, n, ql, cs) + extra) <= frac * m.vdss else (lo, mid)
    return lo


def interface_rth(fet, tim, manual=0.0):
    """°C/W cápsula-disipador. Con la aleta en source se atornilla a masa sin aislante: "Mica" vale como "Direct"."""
    return manual if tim == "Manual" else RTH_CS["Direct" if FETS[fet].tab == "source" else tim]


def freq_range(fet, vcc, po, n=1, ql=5.0, tf_ns=0.0, vgs=VGS_DRIVE, cs_pf=0.0, feed="Auto", f=0.0, pulse=True):
    """Rango de frecuencias práctico de n FET en paralelo para un diseño con esa Vdd y Po.

    Límites superiores ("limits", en Hz):
      tf      la caída de corriente ocupa TF_FMAX del período (tf_ns, o la estimada con el driver más fuerte);
      gate    la compuerta tarda GATE_TMAX del período en pasar de 10 a 90 % (Rg interna más el
              driver de mayor corriente de la base);
      driver  ningún driver de la base queda por debajo de TJ_DRIVER con (Qg − Qgd)·Vgs·f;
      pulse   medio período es el pulso más corto que admite el driver más rápido de la base;
      coss    Coss más el montaje ocupan todo el C1 que pide el circuito con ese QL (con feed="Auto", L1 finita).
    hi es el menor y by su nombre. easy: hasta dónde no hay advertencias por frecuencia. lo: la que
    fija L2, que debe entrar en una capa del toroide más grande, y nunca menos de F_MIN. ratio:
    Vds pico / Vdd, el de vpk_ratio() a la frecuencia f (Hz) o 3,56, el de una Coss despreciable, si f es 0.
    vdd_max: Vdd con la que ese pico llega a 0,8·Vdss; tight avisa que Vdd la supera. ok es False si no
    queda rango o si el pico pasa de Vdss.
    pulse=False (opción «Máxima»): no aplica el límite de pulso de los drivers; pulse_off avisa que se quitó
    y pulse_cap es el tope que habría dado (MHz). Sin esa opción el resultado no cambia."""
    m = FETS[fet]
    qg, qsw = gate_charge(m, n, vgs)
    sheet = not tf_ns and not m.has_drive                # sin datos de compuerta queda el tf de la hoja
    tf = TF_RAMP * (tf_ns * 1e-9 or m.tf_s) if tf_ns or sheet else \
        fall_time(m, IOFF_PO * po / vcc, n, vgs / DRIVER_IMAX)
    c = fet_coss_mean(m, min(3.6 * vcc, m.vdss), n) + cs_pf * 1e-12
    slow = gate_share(qg, vgs, m.rg_ohm / n + vgs / DRIVER_IMAX, 1.0)        # transición de 10 a 90 %, s
    heat = lambda q: (TJ_DRIVER - TA_DESIGN) / q["rthja_c_w"] / (qsw * vgs)
    drive = lambda q: q["ipk_a"] * GATE_T / (math.log(9) * qg)
    load = po / (c * vcc * vcc) * coss_ql(ql) / coss_ql(COSS_QL)
    limits = dict(tf=TF_FMAX / tf, gate=GATE_TMAX / slow, driver=max(heat(q) for q in DRIVERS.values()),
                  coss=COSS_K[feed] * load)
    pulses = [q["min_pulse_ns"] for q in DRIVERS.values() if "min_pulse_ns" in q]
    cap = 5e8 / min(pulses) if pulses else math.inf
    if pulses and pulse:
        limits["pulse"] = cap
    by = min(limits, key=limits.get)
    easy = [limits["tf"], COSS_K["RFC"] * load, GATE_WARN / slow,
            max(min(heat(q), drive(q)) for q in DRIVERS.values())]
    r = vcc ** 2 / po * .576801 * (1.001245 - .451759 / ql - .402444 / ql ** 2)
    d = AWG[wire_awg(math.sqrt(po / r))]
    lmax = max(al * (int(PI * (idm - d) / d) / 100) ** 2 * 1e-6 for al, idm, *_ in CORES.values())
    lo, hi = max(F_MIN, ql * r / (2 * PI * lmax)), limits[by]
    ratio = vpk_ratio(m, vcc, po, f, n, ql, cs_pf * 1e-12) if f else 3.56
    vdd_max = safe_vdd(m, po, f, n, ql, cs_pf * 1e-12) if f else .8 * m.vdss / 3.56
    return dict(lo=lo, hi=hi, by=by, easy=min(min(easy), hi), limits=limits, vdd_max=vdd_max, ratio=ratio,
                ok=lo < hi and ratio * vcc <= m.vdss, tight=vcc > vdd_max, derived=by == "tf" and sheet and "tf_ns" in m.derived,
                pulse_off=not pulse and bool(pulses), pulse_cap=cap / 1e6)


def range_text(r):
    """«lo–hi» en MHz de freq_range(), o «—» si el FET no sirve con esa Vdd y Po."""
    return f"{r['lo'] / 1e6:.2g}–{r['hi'] / 1e6:.3g}" if r["ok"] else "—"


def power_limit(fet, vcc, f, n=1, ql=5.0, tf_ns=0.0, vgs=VGS_DRIVE, cs_pf=0.0, feed="Auto", rth_cs=None):
    """Potencia máxima que admiten n FET en paralelo con esa Vdd (V) y frecuencia (Hz), sin simular.

    Es la mayor potencia que cumple a la vez, con Ron a TJ_DESIGN y descontando de Vdd lo que cae en ella:
      con   pérdida de conducción hasta PCON_MAX de Po;
      irms  corriente eficaz hasta la continua a 100 °C;
      ipk   corriente pico con ROE 3:1 hasta la pulsada;
      heat  Tj hasta TJ_DESIGN con ROE 2:1 y hasta Tj máx con ROE 3:1, con un disipador de RTH_SINK
            para todos los FET e interfaz de rth_cs °C/W (None: la de "Mica"), o al aire si el encapsulado
            no lleva disipador; incluye la pérdida por compuerta lenta, estimada con GATE_FIT;
      tf    f·tf hasta TF_FMAX.
    Devuelve po (0 si no hay ninguna) y by, el límite que manda: uno de esos o, sin potencia posible,
    también gate, driver o pulse de freq_range(). po_min es la potencia debajo de la cual Coss no entra en C1."""
    m = FETS[fet]
    rth_cs = interface_rth(fet, "Mica") if rth_cs is None else rth_cs
    ron = m.rds_on * ((273.15 + TJ_DESIGN) / 298.15) ** m.rds_t_exp / n
    qg, qsw = gate_charge(m, n, vgs)
    share = gate_share(qg, vgs, m.rg_ohm / n + vgs / pick_driver(qg, qsw, vgs, f, m.rg_ohm / n)[1]["ipk_a"], f)
    slow = GATE_FIT[0] * share ** GATE_FIT[1] * (m.vth / vcc) ** GATE_FIT[2]      # pérdida por compuerta lenta / Po
    r1 = vcc ** 2 * .576801 * (1.001245 - .451759 / ql - .402444 / ql ** 2)       # R·Po sin pérdidas
    if m.mount == "heatsink":
        rth = (m.rthjc + rth_cs) / n + RTH_SINK
        hot = ((273.15 + m.tj_max) / (273.15 + TJ_DESIGN)) ** m.rds_t_exp
        room = {2: (TJ_DESIGN - TA_DESIGN) / rth, 3: (m.tj_max - TA_DESIGN) / rth / hot}
    else:
        room = {2: (TJ_DESIGN - TA_DESIGN) * n / m.rthja}
    limits = lambda po: freq_range(fet, vcc, po, n, ql, tf_ns, vgs, cs_pf, feed)["limits"]

    def use(po):
        """Fracción usada de cada límite con la potencia po."""
        top = limits(po)
        out = {k: f / top[k] for k in ("tf", "gate", "driver", "pulse") if k in top}
        drop = K_RON * ron * PO_STAGE * po / r1                      # caída en Ron, con η = 1 − drop/η
        if drop >= .25:
            return dict(out, con=math.inf)
        eta = (1 + math.sqrt(1 - 4 * drop)) / 2
        pcon = PO_STAGE * po * (1 - eta) / eta
        irms = math.sqrt(pcon / ron)
        psw = po * (2 * PI * (1 + .82 / ql) * f * TF_FMAX / top["tf"]) ** 2 / 12 * (irms * vcc / (IRMS_IDC * po)) ** 2
        psw += slow * po
        heat = max((PD_ROE[k][0] * (pcon + psw) + PD_ROE[k][1] * po) / w for k, w in room.items())
        return dict(out, con=pcon / po / PCON_MAX, irms=irms / (m.id100_a * n), heat=heat,
                    ipk=IPK_ROE * 2.862 / IRMS_IDC * irms / (m.ipm_a * n))

    lo, hi = 1e-4, 1e5                                    # W
    worst = lambda po: max(use(po).values())
    po_min = lo * f / limits(lo)["coss"]                  # el límite por Coss es proporcional a Po
    if worst(lo) > 1:
        q = use(lo)
        return dict(po=0.0, by=max(q, key=q.get), po_min=po_min)
    for _ in range(40):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if worst(mid) <= 1 else (lo, mid)
    q = use(hi)
    return dict(po=lo, by=max(q, key=q.get), po_min=po_min)


def fet_limits(fet, vcc, f, n=1, *args, po=0.0):
    """Tensión y potencia máximas de n FET en paralelo; args sigue como en power_limit().

    vmax: Vdd con la que Vds pico, estimado con vpk_ratio() para la potencia po, llega a 80 % de Vdss con la
    carga adaptada; vroe: Vdd con la que llega a Vdss con ROE 3:1. Con po = 0 se supone el peor caso de Coss.
    ratio: Vds pico / Vdd con la Vdd vcc. now y top: power_limit() con la Vdd vcc y con vmax. Si a f no hay
    potencia posible, low es power_limit() a la frecuencia flow, que sí admite el FET; si no, None."""
    m, ql, cs = FETS[fet], args[0] if args else 5.0, args[3] * 1e-12 if len(args) > 3 else 0.0
    vmax = safe_vdd(m, po, f, n, ql, cs)
    vroe = safe_vdd(m, po, f, n, ql, cs, 1.0, VPK_SWR)
    now, flow, low = power_limit(fet, vcc, f, n, *args), 0.0, None
    if not now["po"]:
        top = freq_range(fet, vcc, 1e-3, n, *args[:5])["limits"]
        flow = float(floor_text(.8e-6 * min(v for k, v in top.items() if k != "coss"))) * 1e6
        low = power_limit(fet, vcc, flow, n, *args)
    return dict(flow=flow, low=low, now=now, fet=fet, n=n, f=f, vcc=vcc, vmax=vmax, vroe=vroe,
                ratio=vpk_ratio(m, vcc, po, f, n, ql, cs), heatsink=FETS[fet].mount == "heatsink",
                top=power_limit(fet, vmax, f, n, *args))


def design(f, vcc, po, ql, fet, n, qu, rl=50.0, core="T50-2", poles=7, tf_ns=0.0, qum=0.0, quf=0.0,
           qc=QC_DEFAULT, feed="Auto", fmin=0.0, fmax=0.0, ld_nh=0.0, cs_pf=0.0, xl1=0.0,
           vgs=VGS_DRIVE, tim="Mica", rth_cs=0.0, qoss=QOSS_DEFAULT, fpulse=True):
    """Diseño completo. po es la potencia en la antena, después del LPF.

    tf_ns: tiempo de caída 90–10 % en ns, medido (0: se estima con fall_time() para el driver y la
    corriente del diseño, o con el de la hoja si faltan datos del FET). qum y quf: Q sin carga de
    Lm y de las bobinas del LPF (0: igual a qu). qc: Q de los capacitores.
    qoss: Q de la capacidad de salida del FET.
    feed: "Auto" usa L1 finita si Coss no entra en el C1 del diseño con RFC; "RFC" no.
    fmin y fmax: banda para la tabla de respuesta, en Hz (0: f ± 1 %).
    ld_nh: inductancia de terminales de drenador y source; solo se usa en el netlist.
    cs_pf: capacidad de montaje en pF (aleta del FET a masa, pista y driver). Forma parte
    del C1 externo que necesita el circuito y se descuenta del capacitor a montar.
    xl1: ω·L1/R de la RFC (0: XL1_RFC). En EER un valor menor quita retardo de envolvente.
    vgs: tensión de excitación de compuerta en V, hasta el máximo del FET.
    tim: interfaz cápsula-disipador: "Mica" (aislada), "Direct" (sin aislante) o "Manual". En un FET con
    la aleta en source, "Mica" se calcula como "Direct".
    rth_cs: °C/W de esa interfaz con tim="Manual".

    d["args"] guarda los argumentos recibidos, para repetir el diseño con cambios."""
    args = dict(locals())
    m = FETS[fet]
    if not m.selectable:
        raise DesignError("fet_no_rds")
    if min(f, vcc, po, qu, n, rl, qc, qoss) <= 0 or min(tf_ns, qum, quf, fmin, fmax, ld_nh, cs_pf, xl1, rth_cs) < 0:
        raise DesignError("positive_values")
    if ql < QL_MIN:
        raise DesignError("ql_min")
    if qu <= ql:
        raise DesignError("qu_le_ql")
    fmin, fmax = fmin or f * (1 - BAND_AUTO), fmax or f * (1 + BAND_AUTO)
    if not .5 * f <= fmin <= f <= fmax <= 2 * f:
        raise DesignError("band")
    if abs(n - round(n)) > 1e-9:
        raise DesignError("n_int")
    if 0 < xl1 < XL1_RFC_MIN:
        raise DesignError("xl1")
    if not 0 < vgs <= m.vgs_max:
        raise DesignError("vgs")
    if tim not in TIM_OPTIONS or (tim == "Manual" and rth_cs <= 0):
        raise DesignError("rth_cs")
    n, w = int(round(n)), 2 * PI * f
    ron = m.rds_on * ((273.15 + TJ_DESIGN) / 298.15) ** m.rds_t_exp / n
    coss_ref = m.coss * n * 1e-12
    qg, qsw = gate_charge(m, n, vgs)
    driver, data = pick_driver(qg, qsw, vgs, f, m.rg_ohm / n)
    rdrv = vgs / data["ipk_a"]
    tf_src = "user" if tf_ns else "drive" if m.has_drive else "sheet"
    tf = fall_time(m, IOFF_PO * po / vcc, n, rdrv) if tf_src == "drive" else TF_RAMP * (tf_ns * 1e-9 or m.tf_s)
    # campos de la base que este diseño no usa, según de dónde sale el tiempo de caída
    skip = (("tf_ns",) if tf_src != "sheet" else ()) + (("gfs_s", "ciss0_pf", "ls_nh") if tf_src != "drive" else ())
    d = dict(f=f, vcc=vcc, po=po, ql=ql, fet=fet, n=n, qu=qu, qum=qum or qu, quf=quf or qu, qc=qc, rl=rl,
             ron=ron, core=core, poles=poles, coss_ref=coss_ref, coss_vds=m.coss_vds, vj=m.coss_vj, mj=m.coss_m,
             cj0=coss_ref * (1 + m.coss_vds / m.coss_vj) ** m.coss_m,
             tf=tf, tf_src=tf_src, tf_sheet=TF_RAMP * m.tf_s, tf_driver=driver, rdrv=rdrv, qoss=qoss, unstable=False,
             floquet=0.0, rjc=m.rthjc, rja=m.rthja, mount=m.mount, pd_w=m.pd_w,
             tj_max=m.tj_max, qg=qg, qg_zvs=qsw, vds=m.vdss, idc_max=m.id100_a * n, idm_max=m.ipm_a * n,
             solved=False, sim=None, wave=None, vpk=3.562 * vcc, ioff=0.0, X=0.0, feed="rfc", rp=math.inf,
             estimated=tuple(e for e in m.estimated if e not in skip), obsolete=m.obsolete,
             derived=tuple(e for e in m.derived if e not in skip), vgs_max=m.vgs_max,
             rload_bad=False, coss_bad=False, retune_bad=False, lpf_bad=False, sens=[], vswr=[], band=[], e24=None,
             fmin=fmin, fmax=fmax, ld=ld_nh * 1e-9, rds_exp=m.rds_t_exp, coss_curve=m.coss_curve,
             vpk_p95=0.0, vpk_law=None, cs=cs_pf * 1e-12, xl1=xl1 or XL1_RFC, rg=m.rg_ohm / n, sens_miss=0, tf_sens=[], ron_sens=None,
             coss_alt=m.coss_table / m.coss_fig if m.coss_table else 0.0, coss_fig=m.coss_fig * n * 1e-12, coss_data=None, pcu=0.0,
             vgs=vgs, tim=tim, rth_cs=interface_rth(fet, tim, rth_cs), tab=m.tab, args=args, gate=None, pgate=0.0,
             coss_points=tuple((v, c * n * 1e-12) for v, c in m.coss_points), coss_ext=None,
             coss_vmax=max((v for v, _ in m.coss_points), default=0.0),
             fail=None, shown="none", frange=freq_range(fet, vcc, po, n, ql, tf_ns, vgs, cs_pf, feed, f, pulse=fpulse))
    d["limits"] = fet_limits(fet, vcc, f, n, ql, tf_ns, vgs, cs_pf, feed, d["rth_cs"], po=po)
    d["lpf"] = lpf_data(d, poles, core)
    d["lpf_loss"] = lpf_loss(d, d["lpf"][1])
    d["pos"] = po * d["lpf_loss"]                 # potencia que debe entregar la etapa
    base = d
    for again in (True, False):
        base["ftf_bad"] = f * base["tf"] >= FTF_MAX
        d = _seed(dict(base), w, VAC_VDD)
        _solve(d, w, feed)
        d = _rewind(d, base, w, feed)
        # la corriente al abrir que da la simulación corrige el tiempo de caída estimado
        if tf_src != "drive" or not d["sim"] or not again:
            break
        tf = fall_time(m, d["ioff"], n, rdrv)
        if abs(tf / d["tf"] - 1) <= TF_TOL:
            break
        base["tf"] = tf
    d["coss"] = coss_mean(d, d["vpk"])
    if d["sim"]:
        d["C1"] = d["C1x"] + d["coss"]
    else:
        d["C1x"] = d["C1"] - d["coss"]
    if d["solved"] or "c1_need" not in d:
        d["c1_need"] = d["C1"]                    # capacidad total del drenador que pide el circuito
    d["C1m"] = max(d["C1x"] - d["cs"], 0.0)       # capacitor a montar
    s = d["sim"]
    d["irf_pk"] = math.sqrt(2) * s["rms2"] if s else math.sqrt(2 * d["pos"] / d["R"])
    d["qnet"] = math.sqrt(max(d["R"], rl) / min(d["R"], rl) - 1)
    vcm = math.sqrt(2 * d["pos"] * (rl if d["up"] else d["R"]))
    d["vc2pk"] = s["vc2pk"] if s else vcc + d["irf_pk"] / (w * d["C2"]) if d["C2"] > 0 else 0.0
    d["vcm"] = CM_MARGIN * max(vcm, s["vcmpk"] if s else 0)
    d["vc2r"] = max(100.0, 2 * d["vc2pk"])
    d["vc1r"] = SWR_VMARGIN * d["vpk"]           # C1: margen sobre el pico, también con ROE
    stress = lpf_used(d, poles, core)[1]
    d["vlpf"] = [CAP_VMARGIN * v for _, v in stress]
    _losses(d, w)
    if d["solved"]:
        _robustness(d, w)
    d["checks"] = _checks(d)
    return d


def _extra_power(d, w):
    """(pérdida de C1, de Coss, del cobre de la RFC con la continua) en W: no las incluye el solver."""
    s = d["sim"]
    coss = coss_mean(d, d["vpk"])
    i2 = s["rms1"] ** 2 / (w * max(d["C1x"] + coss, 1e-15) ** 2)          # la corriente se reparte según C
    return i2 * d["C1x"] / d["qc"], i2 * coss / d["qoss"], s["idc"] ** 2 * d["l1"]["rcu"] if d["feed"] == "rfc" else 0.0


def _rewind(d, base, w, feed):
    """Vuelve a bobinar la RFC con la corriente continua y la tensión de RF simuladas.

    Ambas dependen de Coss y de las pérdidas, así que el bobinado hecho con las semillas puede
    quedar fuera del campo admitido. base es el diseño antes de las semillas."""
    for _ in range(RFC_ROUNDS):
        if d["feed"] != "rfc" or not d["sim"]:
            break
        l1 = d["l1"]
        vac = math.sqrt(d["sim"]["p_l1"] * d["rp"]) / d["vcc"]
        idc = d["sim"]["idc"] + sum(_extra_power(d, w)) / d["vcc"]
        h = .4 * PI * l1["N"] * idc / FERRITES[l1["core"].split("×")[-1]][1]
        if abs(idc / l1["idc"] - 1) <= IDC_TOL and abs(vac / l1["vac"] - 1) <= VAC_TOL and h <= l1["hmax"]:
            break
        again = _seed(dict(base), w, vac, idc)
        if (again["l1"]["core"], again["l1"]["N"]) == (l1["core"], l1["N"]):
            break
        _solve(again, w, feed)
        if d["solved"] and not again["solved"]:
            break
        d = again
    return d


def _seed(d, w, vac, idc=None):
    """Semillas de Sokal con Vo = 0 (FET) y RFC bobinable; devuelve d completado.

    vac: tensión eficaz de RF en el drenador / Vdd; idc: corriente continua de la etapa
    (None: la ideal, potencia de la etapa / Vdd)."""
    f, vcc, ql, rl = d["f"], d["vcc"], d["ql"], d["rl"]
    R = vcc ** 2 / d["pos"] * .576801 * (1.001245 - .451759 / ql - .402444 / ql ** 2)
    d["l1"] = rfc_winding(d["xl1"] * R / w, idc or d["pos"] / vcc, vcc, f, d["po"], vac)
    L1, d["rp"] = d["l1"]["L"], d["l1"]["rp"]
    C1 = (.99866 + .91424 / ql - 1.03175 / ql ** 2) / (34.2219 * f * R) + .6 / (w * w * L1)
    C2 = (1.00121 + 1.01468 / (ql - 1.7879)) / (w * R * (ql - .104823)) - .2 / (w * w * L1)
    d.update(L1=L1, R=R, C1=C1, C2=C2, L2=ql * R / w)
    d["lm"], d["cm"], d["up"] = _network(R, rl, w)
    d["L2_ideal"], d["lm_ideal"] = d["L2"], d["lm"]
    return d


def _solve(d, w, feed):
    """Resuelve la etapa y deja en d componentes y simulación."""
    ceq = coss_mean(d, d["vpk"])
    if d["C2"] <= 0 or d["ftf_bad"]:
        return
    try:
        lin = _solve_exact(d, w)
    except (ArithmeticError, ValueError, OverflowError):
        lin = None
    try:
        if lin is None:       # respaldo: semillas con las resistencias parásitas descontadas
            R = d["R"]
            rload = R - K_RON * d["ron"] - d["ql"] * R / d["qu"]
            d["rload_bad"] = rload <= 0
            d["R"] = rload if rload > 0 else R
            lm, cm, up = _network(d["R"], d["rl"], w)
            q = _params(d, w, d["C1"], d["C2"], d["L2"], lm, cm, up)
            d["coss_bad"] = d["C1"] < ceq + d["cs"]
            d["c1_need"] = q["C1"]
            shown = "seed"
        else:
            shown = "linear"
            d["c1_need"] = lin["p"]["C1"]
            q = lin["p"]
            g = _nl_ideal(d, w, dict(C1x=q["C1"] - ceq, C2=q["C2"], R=lin["R"], x0=_start(q)))
            sol = _fit(d, w, g) if g and g["C1x"] >= d["cs"] else None
            if sol is None:
                d["coss_bad"] = g["C1x"] < d["cs"] + .02 * ceq if g else q["C1"] < ceq + d["cs"]
                d["lpf_bad"] = bool(g) and not d["coss_bad"]
                if feed == "Auto" and d["f"] * d["tf"] < TF_FEED:
                    res = _finite_feed(d, w, g, lin)
                    if res:
                        dd, g, sol = res
                        d.update(L1=dd["L1"], rp=dd["rp"], l1=dd["l1"], feed="res", coss_bad=False, lpf_bad=False)
            if sol:
                d["L2_ideal"], d["lm_ideal"] = d["ql"] * g["R"] / w, _network(g["R"], d["rl"], w)[0]
                _apply(d, *sol, True)
                d["floquet"] = nlsolver.multiplier(d["nl"], nlsolver.steady(
                    d["nl"], d["x0"], SIM_N_FIT, True, list(d["cache"])), SIM_N_FIT)
                if d["floquet"] > FLOQUET_MAX:
                    d.update(solved=False, unstable=True, shown="unstable")
                return
            d["retune_bad"] = not d["coss_bad"] and not d["lpf_bad"]
        # sin solución: se muestra lo que haría el circuito más parecido que se puede construir
        p = nl_params(d, max(q["C1"] - ceq, d["cs"]), q["C2"], q["L2"], q["lm"], q["cm"], q["up"])
        p["lpf"] = lpf_net(d)
        _apply(d, p, _start(q) + [0.0] * p["kind"], False)
        d["shown"] = shown
    except (ArithmeticError, ValueError, OverflowError):
        d.update(solved=False, sim=None, wave=None, shown="none")


def e24_pair(c):
    """Uno o dos capacitores E24 en paralelo para c (F): uno solo si queda a menos de 1 %."""
    if c < 1e-12:
        return ()
    values = [m * 10.0 ** k * 1e-13 for k in range(6) for m in E24]    # 1 pF … 0,9 µF
    best = min(values, key=lambda v: abs(v - c))
    if abs(best / c - 1) < .01:
        return (best,)
    big = [v for v in values if .5 * c <= v < c]
    pairs = [(v, min(values, key=lambda u: abs(u + v - c))) for v in big]
    return min(pairs, key=lambda q: abs(sum(q) - c)) if pairs else (best,)


def _robustness(d, w):
    """Tolerancias, banda, ROE, ley de Coss y valores comerciales, con el LPF en el circuito.

    Los componentes quedan fijos; cada variante se simula hasta el régimen permanente."""
    p, x0, base = d["nl"], d["x0"], d["cache"]

    caps = [k for k, el in enumerate(p["lpf"]) if el[0] == "C"]

    def run(q, cache=None):
        try:
            x = nlsolver.steady(q, x0, SIM_N_FIT, True, list(base) if cache is None else cache)
            _, ve, po, r = nlsolver.period(q, x, SIM_N_FIT, True, True)
            if max(r["vd"]) > VPK_SUSPECT * q["vcc"] and nlsolver.multiplier(q, x, SIM_N_FIT) > FLOQUET_MAX:
                return None                      # régimen que el circuito real no sostiene
        except (ArithmeticError, ValueError, OverflowError):
            return None
        half = SIM_N_FIT // 2
        pcon = q["ron"] * sum(i * i for i in r["isw"][:half]) / SIM_N_FIT
        i2 = sum(i * i for i in r["ic1"]) / SIM_N_FIT / (2 * PI * q["f"] * max(q["C1x"] + d["coss"], 1e-15) ** 2)
        pcoss = i2 * d["coss"] / d["qoss"]
        rest = r["p_off"] + r["p_diode"] + nlsolver.charge_energy(q, ve) * q["f"] + pcoss
        idc = sum(i + (q["vcc"] - v) / q["rp"] for i, v in zip(r["i1"], r["vd"])) / SIM_N_FIT
        stress = nlsolver.lpf_stress(q, r["y"])
        # como en el nominal: a la potencia de la fuente se suman C1, Coss, la compuerta y el cobre de la RFC
        extra = i2 * q["C1x"] / d["qc"] + pcoss + d["pgate"]
        if d["feed"] == "rfc":
            extra += idc * idc * d["l1"]["rcu"]
        return dict(po=po, zvs=ve, vpk=max(r["vd"]), ipk=max(r["isw"]), pd=pcon + rest, pcon=pcon,
                    eta=po / (q["vcc"] * idc + extra), vc2=max(r["vc2"]), vcm=max(abs(y[1]) for y in r["y"]) if q["kind"] else 0.0,
                    vlpf=[stress[k][1] for k in caps], pcoss=pcoss, p=q, x=x)

    def vary(key, s):
        """Componentes con key desviado s·TOL. C1 es el capacitor externo; L1 conserva su Q."""
        if key == "L1":
            return dict(p, L1=p["L1"] * (1 + s * TOL), rp=p["rp"] * (1 + s * TOL))
        return dict(p, **{key: p[key] * (1 + s * TOL)})

    names = ([("L1", "L1")] if d["feed"] == "res" else []) + [("C1 ext", "C1x"), ("C2", "C2"), ("L2", "L2")] + \
        ([("Lm", "lm"), ("Cm", "cm")] if p["kind"] else [])
    for name, key in names:
        d["sens"].append((name, [run(vary(key, s)) for s in (-1, 1)]))
    d["tf_sens"] = [(m, run(dict(p, tf=p["tf"] * m))) for m in TF_SPREAD]
    d["ron_sens"] = run(dict(p, ron=p["ron"] * RON_TYP))
    # percentil 95 de Vds pico y dispersión de Po: suma cuadrática de los desvíos de cada componente
    nominal = run(p)
    spread = [r for _, r in d["sens"]]
    spread.append([run(dict(p, cj0=p["cj0"] * (1 + s * TOL_COSS))) for s in (-1, 1)])
    spread.append([d["ron_sens"]])
    for k, el in enumerate(p["lpf"]):
        net = list(p["lpf"])
        net[k] = (el[0], el[1] * (1 + TOL), el[2])
        spread.append([run(dict(p, lpf=net))])
    d["sens_miss"] = sum(r is None for g in spread for r in g) + (nominal is None)
    if not d["sens_miss"]:
        rss = lambda key: math.sqrt(sum(max(abs(r[key] - nominal[key]) for r in g) ** 2 for g in spread))
        d["vpk_p95"] = d["vpk"] + P95 * rss("vpk")
        d["po_p95"] = P95 * rss("po")
    # curva y tabla de la hoja en desacuerdo: mismos componentes con la Coss de la tabla
    if d["coss_alt"]:
        r = run(dict(p, cj0=p["cj0"] * d["coss_alt"]))
        if r:
            d["coss_data"] = dict(fig=d["coss_fig"], tab=d["coss_fig"] * d["coss_alt"], vpk=r["vpk"], po=r["po"])
    # la curva de Coss no llega al pico: mismas piezas con Coss constante sobre el último punto y con una
    # pendiente más pronunciada, que dan el pico menor y el mayor
    if d["coss_points"] and d["vpk"] > d["coss_vmax"]:
        (va, ca), (vb, cb) = d["coss_points"][-2:]
        tilt = math.log(cb / ca) / math.log(vb / va) - COSS_TILT if va > 0 else -COSS_TILT
        far = d["coss_points"] + ((max(COSS_FAR, 2 * vb), cb * (max(COSS_FAR, 2 * vb) / vb) ** tilt),)
        steep = run(dict(p, coss_tab=(far, False, d["cj0"])))
        runs = [run(dict(p, coss_tab=(d["coss_points"], True, d["cj0"]))), steep]
        ok = [r for r in runs if r]
        if ok:
            span = lambda key, now: (min([now] + [r[key] for r in ok]), max([now] + [r[key] for r in ok]))
            d["coss_ext"] = dict(v=d["coss_vmax"], vpk=span("vpk", d["vpk"]), po=span("po", d["sim"]["po"]),
                                 zvs=max(abs(r["zvs"]) for r in ok), miss=len(runs) - len(ok),
                                 floquet=nlsolver.multiplier(steep["p"], steep["x"], SIM_N_FIT) if steep else 0.0)
    # respuesta en la banda
    for f in (d["fmin"], (d["fmin"] + d["f"]) / 2, d["f"], (d["f"] + d["fmax"]) / 2, d["fmax"]):
        d["band"].append((f, run(dict(p, f=f))))
    # ley de Coss desconocida: misma Coss especificada, C1 reajustado a la misma carga total
    if not d["coss_curve"]:
        peaks = []
        for vj, mj in COSS_LAWS:
            c = coss_equivalent(d["coss_ref"], d["coss_vds"], d["vpk"], vj, mj)
            r = run(dict(p, vj=vj, mj=mj, cj0=d["coss_ref"] * (1 + d["coss_vds"] / vj) ** mj,
                         C1x=max(p["C1x"] + d["coss"] - c, d["cs"])))
            if r:
                peaks.append(r["vpk"])
        if peaks:
            d["vpk_law"] = (min(peaks + [d["vpk"]]), max(peaks + [d["vpk"]]))
    # carga desadaptada en la antena, después del LPF
    for roe in (2, 3):
        res, caches = [], ([], [], [])
        for k in range(12):
            g = (roe - 1) / (roe + 1) * complex(math.cos(k * PI / 6), math.sin(k * PI / 6))
            z = d["rl"] * (1 + g) / (1 - g)
            x = z.imag if abs(z.imag) > 1e-6 * d["rl"] else 0.0
            res.append(run(dict(p, rl=z.real, xl=max(x, 0.0) / w, cl=-1 / (w * x) if x < 0 else 0.0),
                           caches[(x > 0) + 2 * (x < 0)]))
        res = [r for r in res if r]
        if res:
            for r in sorted(res, key=lambda r: -r["pd"])[:GATE_PHASES] if d["gate"] else ():
                g = gate_real(d, r["p"], r["x"], n=nlsolver.GATE_STEPS // 2)
                if g:
                    r["pd"] = max(r["pd"], g["p_fet"] + r["pcoss"])
            hot = max(res, key=lambda r: r["pd"])
            d["vswr"].append((roe, dict(vpk=max(r["vpk"] for r in res), ipk=max(r["ipk"] for r in res),
                                        pd=hot["pd"], pcon=hot["pcon"], n=len(res))))
            # tensión nominal de los capacitores de salida: SWR_VMARGIN sobre el pico con la peor carga
            top = lambda key: SWR_VMARGIN * max(r[key] for r in res)
            d["vc2r"], d["vcm"] = max(d["vc2r"], top("vc2")), max(d["vcm"], top("vcm"))
            d["vc1r"] = max(d["vc1r"], top("vpk"))
            if roe == 3:
                for k, v in zip(caps, zip(*(r["vlpf"] for r in res))):
                    d["vlpf"][k] = SWR_VMARGIN * max(v)
    # valores comerciales
    parts = [("C1 ext", d["C1m"]), ("C2", p["C2"])] + ([("Cm", p["cm"])] if p["kind"] else []) + \
        [(f"C{k} LPF", el[1]) for k, el in enumerate(p["lpf"], 1) if el[0] == "C"]
    pairs = [(name, c, e24_pair(c)) for name, c in parts]
    val = {name: sum(q) for name, _, q in pairs}
    q = dict(p, C1x=val["C1 ext"] + d["cs"], C2=val["C2"], cm=val.get("Cm", 0.0),
             lpf=[(el[0], val.get(f"C{k} LPF", el[1]), el[2]) for k, el in enumerate(p["lpf"], 1)])
    d["e24"] = (pairs, run(q))


def _losses(d, w):
    """Reparto de pérdidas a partir de la simulación (sin ella, fórmulas de Sokal).

    pgate es lo que el FET disipa de más con la compuerta real: el canal conduce mal mientras Vgs baja y, como
    abre tarde, cierra con tensión en el drenador. Queda en 0 si la base no trae los datos para simularlo."""
    s, out = d["sim"], d["po"]
    if not s:
        a = (1 + .82 / d["ql"]) * d["tf"] * d["f"]
        d.update(pcon=K_RON * d["ron"] * d["pos"] / d["R"], psw=out * (2 * PI * a) ** 2 / 12,
                 pind=d["pos"] * d["ql"] / d["qu"], plm=d["pos"] * d["qnet"] / d["qum"], pdiode=0.0,
                 pcap=0.0, pcoss=0.0, pchoke=(VAC_VDD * d["vcc"]) ** 2 / d["rp"], plpf=d["pos"] - out)
        total = d["pos"] + d["pcon"] + d["psw"] + d["pind"] + d["plm"] + d["pchoke"]
    else:
        out = s["po"]
        # C1, Coss y el cobre de la RFC no llevan resistencia en el solver: se suman aparte
        c1, d["pcoss"], d["pcu"] = _extra_power(d, w)
        d["gate"] = gate_real(d, d["nl"], d["x0"], s["zvs"]) if d["solved"] else None
        if d["gate"]:
            d["pgate"] = max(d["gate"]["p_fet"] - s["p_ron"] - s["p_off"] - s["p_on"] - s["p_diode"], 0.0)
        extra = c1 + d["pcoss"] + d["pcu"] + d["pgate"]
        d.update(pcon=s["p_ron"], psw=s["p_off"] + s["p_on"], pind=s["p_l2"], plm=s["p_lm"], pdiode=s["p_diode"],
                 pcap=s["p_c2"] + s["p_cm"] + c1, pchoke=s["p_l1"], plpf=s["p_lpf"])
        total = d["vcc"] * s["idc"] + extra
    d["pg_max"] = d["qg"] * d["vgs"] * d["f"]
    d["pg"] = d["gate"]["p_drive"] if d["gate"] else d["qg_zvs"] * d["vgs"] * d["f"] if d["solved"] else d["pg_max"]
    d["eta"], d["eta_tot"] = out / total, out / (total + d["pg"])
    d["idc"] = total / d["vcc"]
    if not s:
        d["ipk"] = 2.862 * d["idc"]
    d["irms"] = s["irms"] if s else IRMS_IDC * d["idc"]
    if d["feed"] == "rfc":
        l1 = d["l1"]
        vac = math.sqrt(d["pchoke"] * d["rp"])
        l1.update(h=.4 * PI * l1["N"] * d["idc"] / FERRITES[l1["core"].split("×")[-1]][1],
                  dt=heating(d["pchoke"] + d["pcu"], l1["area"]),
                  b=vac * 1e8 / (4.44 * d["f"] * l1["N"] * l1["ae"]))


def _checks(d):
    """Advertencias como (clave, argumentos) para los textos y los esquemas, en el orden de
    WARNING_ORDER. Cada clave warn_X tiene su recomendación en el texto fix_X.

    Deja en d["fail"] la única causa por la que el diseño no vale (None si vale). Los argumentos
    "shown", "state" y "norm" son claves de texto que traduce warning_text()."""
    po, sim = d["po"], d["sim"]
    real = {"po": f"{sim['po']:.2f}" if sim else "—", "zvs": f"{sim['zvs']:.1f}" if sim else "—"}
    ftf = d["f"] * d["tf"]
    d["fail"] = None
    if d["ftf_bad"]:
        d["fail"] = "warn_ftf"
    elif not d["solved"]:
        flags = (("warn_rload", "rload_bad"), ("warn_coss", "coss_bad"), ("warn_lpf", "lpf_bad"),
                 ("warn_retune", "retune_bad"), ("warn_unstable", "unstable"))
        d["fail"] = "warn_c2" if d["C2"] <= 0 else next((k for k, flag in flags if d[flag]), "warn_solver")
    out = []
    if d["fail"] not in (None, "warn_ftf"):
        out.append((d["fail"], dict(real, m=f"{d['floquet']:.2f}", coss=eng(d["coss"] + d["cs"], "F"), n=d["poles"], alt=12 - d["poles"],
                                    shown=d["shown"])))
    if ftf > TF_FMAX:
        out.append(("warn_ftf", {"ftf": f"{ftf:.2f}", "fmax": eng(TF_FMAX / d["tf"], "Hz"),
                                 "tfmax": eng(TF_FMAX / TF_RAMP / d["f"], "s"),
                                 "state": "nosim" if d["ftf_bad"] else "approx"}))
    b = build_data(d)
    # con f·tf fuera del modelo no hay tensiones, pérdidas ni corrientes que juzgar
    if not d["ftf_bad"]:
        out += _voltage_checks(d) + _circuit_checks(d, b) + _winding_checks(d)
    out += _gate_checks(d, b) + _data_checks(d)
    return sorted(out, key=lambda w: WARNING_ORDER.index(w[0]))


def _voltage_checks(d):
    """Vds frente a Vdss: nominal, con tolerancias, con desadaptación y sin datos de Coss."""
    out, vds, ext = [], d["vds"], d["coss_ext"]
    tol = max(d["vpk_p95"], (d["vpk_law"] or (0, 0))[1], d["coss_data"]["vpk"] if d["coss_data"] else 0,
              ext["vpk"][1] if ext else 0)
    if d["vpk"] > vds:
        out.append(("warn_vds_break", {"vpk": f"{d['vpk']:.0f}", "vds": f"{vds:g}"}))
    elif d["vpk"] > .8 * vds:
        out.append(("warn_vds", {}))
    elif tol > .8 * vds:
        out.append(("warn_vds_tol", {"vpk": f"{tol:.0f}", "lim": f"{.8 * vds:.0f}"}))
    over = next(((roe, q) for roe, q in d["vswr"] if q["vpk"] > vds), None)
    worst = max((q["vpk"] for _, q in d["vswr"]), default=0.0)
    if over:
        out.append(("warn_vds_swr", {"roe": over[0], "vpk": f"{over[1]['vpk']:.0f}", "vds": f"{vds:g}"}))
    elif not out and worst > .8 * vds:
        out.append(("warn_vds_swr_margin", {"vpk": f"{worst:.0f}", "vds": f"{vds:g}",
                                            "pct": f"{100 * (1 - worst / vds):.0f}"}))
    if ext:
        lo, hi = ext["vpk"]
        if hi - lo > COSS_SPREAD * d["vpk"] or ext["zvs"] > COSS_ZVS * d["vcc"]:
            out.append(("warn_coss_range", {"v": f"{ext['v']:.0f}", "lo": f"{lo:.0f}", "hi": f"{hi:.0f}",
                                            "zvs": f"{ext['zvs']:.1f}"}))
        if ext["floquet"] > max(FLOQUET_NOTE, d["floquet"] + .005):
            out.append(("warn_floquet", {"m": f"{ext['floquet']:.3f}", "m0": f"{d['floquet']:.3f}", "v": f"{ext['v']:.0f}"}))
    return out


def _circuit_checks(d, b):
    """Armónicos, red de salida, rendimiento, térmica, corrientes, RFC y dispersión."""
    po, out = d["po"], []
    if d["sim"]:
        h, level = max(d["sim"]["harm"].items(), key=lambda q: q[1])
        limit = harm_limit(d["f"], po)
        if level > -limit:
            out.append(("warn_harm", {"h": h, "db": f"{level:.0f}", "lim": f"{-limit:.0f}",
                                      "norm": "hf" if d["f"] < VHF else "vhf"}))
    if d["feed"] == "res":
        out.append(("warn_l1_finite", {"L1": eng(d["L1"], "H"), "coss": eng(d["coss"], "F")}))
    if d["C2"] > 0 and d["ql"] < 2.5 and d["C2"] > 3 * d["C1"]:
        out.append(("warn_c2_big", {"c2": eng(d["C2"], "F"), "ql": f"{d['ql']:g}"}))
    if d["qu"] < 2 * d["ql"]:
        out.append(("warn_qu", {"qu": f"{d['qu']:g}", "ql": f"{d['ql']:g}"}))
    # fuera de f·tf ≤ TF_FMAX el rendimiento estimado no es fiable y no se usa como dato
    if d["eta"] < ETA_MIN and d["f"] * d["tf"] <= TF_FMAX:
        out.append(("warn_eta", {"eta": f"{d['eta'] * 100:.0f}"}))
    if d["pcon"] > PCON_MAX * po:
        out.append(("warn_pcon", {"pcon": f"{d['pcon']:.1f}", "po": f"{po:g}"}))
    if d["mount"] == "heatsink":
        if b["rth"] <= 0:
            out.append(("warn_rth", {}))
        elif b["tj"] > TJ_DESIGN:
            out.append(("warn_sink", {"rth": f"{b['rth']:.1f}"}))
        elif b["tj3"] > d["tj_max"]:
            out.append(("warn_tj_swr", {"tj": f"{b['tj3']:.0f}" if b["tj3"] < 400 else "> 400", "tjmax": f"{d['tj_max']:.0f}"}))
    elif max(b["tj"], b["tj2"]) > TJ_DESIGN:
        out.append(("warn_tj", {"tj": f"{max(b['tj'], b['tj2']):.0f}" if b["tj2"] < 400 else "> 400", "rja": f"{d['rja']:.0f}"}))
    if d["irms"] > d["idc_max"]:
        out.append(("warn_idc", {"irms": f"{d['irms']:.2f}", "idc": f"{d['idc']:.2f}", "imax": f"{d['idc_max']:g}"}))
    if d["ipk"] > d["idm_max"]:
        out.append(("warn_ipk", {"ipk": f"{d['ipk']:.2f}", "imax": f"{d['idm_max']:g}"}))
    elif d["vswr"] and d["vswr"][-1][1]["ipk"] > d["idm_max"]:
        out.append(("warn_ipk_swr", {"ipk": f"{d['vswr'][-1][1]['ipk']:.1f}", "imax": f"{d['idm_max']:g}"}))
    if d["feed"] == "rfc":
        l1 = d["l1"]
        if l1["h"] > l1["hmax"] * 1.001:
            out.append(("warn_rfc_sat", {"h": f"{l1['h']:.1f}", "core": l1["core"], "hmax": f"{l1['hmax']:g}"}))
        if l1["dt"] > DT_MAX * 1.1:
            out.append(("warn_rfc_temp", {"dt": f"{l1['dt']:.0f}", "core": l1["core"], "b": f"{l1['b']:.0f}"}))
        if l1["b"] > B_RFC:
            out.append(("warn_rfc_flux", {"b": f"{l1['b']:.0f}", "core": l1["core"], "lim": f"{B_RFC:.0f}",
                                          "p": f"{d['pchoke']:.2f}"}))
        if l1["N"] > l1["nmax"]:
            out.append(("warn_rfc_layer", {"n": l1["N"], "nmax": l1["nmax"], "awg": l1["awg"], "core": l1["core"]}))
        if d["pchoke"] > RFC_PWARN * po:
            out.append(("warn_rfc_loss", {"p": f"{d['pchoke']:.2f}", "pct": f"{100 * d['pchoke'] / po:.0f}"}))
        top = MATERIALS[l1["material"]][1][-1][0]
        if d["f"] > top * 1.02e6:
            out.append(("warn_mu43", {"f": f"{top:.0f}", "mat": l1["material"]}))
    if d["solved"]:
        if d.get("po_p95", 0) > PO_SPREAD * po:
            out.append(("warn_po_spread", {"pct": f"{100 * d['po_p95'] / po:.0f}", "tol": f"{TOL * 100:g}"}))
        miss = d["sens_miss"] + sum(12 for _ in (2, 3)) - sum(w["n"] for _, w in d["vswr"]) + \
            (d["coss_ext"]["miss"] if d["coss_ext"] else 0)
        if miss:
            out.append(("warn_partial", {"n": miss}))
    return out


def _winding_checks(d):
    """Calentamiento, flujo, capas y calibre de las bobinas sobre polvo de hierro."""
    out, coils = [], _coils(d)
    flux = [f"{name} {c['b']:.0f} G" for name, c in coils if c["b"] > c["blim"]]
    layer = [f"{name} {c['N']}/{c['nmax']}" for name, c in coils if c["N"] > c["nmax"]]
    wire = [f"{name} {c['irms']:.1f} A" for name, c in coils if c["irms"] > IMAX_AWG[20]]
    hot = [f"{name} +{c['dt']:.0f} °C" for name, c in coils if c["dt"] > DT_MAX]
    if hot:
        out.append(("warn_coil_temp", {"coils": ", ".join(hot), "lim": f"{DT_MAX:.0f}"}))
    if flux:
        out.append(("warn_coil_flux", {"coils": ", ".join(flux), "lim": f"{coils[0][1]['blim']:.0f}"}))
    if layer:
        out.append(("warn_coil_layer", {"coils": ", ".join(layer)}))
    if wire:
        out.append(("warn_coil_awg", {"coils": ", ".join(wire)}))
    return out


def _gate_checks(d, b):
    """Excitación de compuerta: driver, resistencia interna y tensión."""
    out = []
    if b["ig_pk"] > DRIVER_IMAX:
        out.append(("warn_ig", {"ig": f"{b['ig_pk']:.1f}", "imax": f"{DRIVER_IMAX:g}"}))
    elif not b["driver"]:
        out.append(("warn_driver", {"pg": f"{b['pg']:.1f}", "tj": f"{TJ_DRIVER:.0f}"}))
    if b["share"] > GATE_WARN:
        out.append(("warn_rg_slow" if b["share"] > GATE_TMAX else "warn_rg",
                    {"rg": f"{d['rg']:.1f}", "rdrv": f"{d['rdrv']:.1f}", "driver": d["tf_driver"],
                     "pct": f"{100 * b['share']:.0f}", "lim": f"{100 * GATE_TMAX:.0f}"}))
    if d["solved"] and not d["gate"] and b["share"] > GATE_NOTE:
        out.append(("warn_gate_model", {"fet": d["fet"], "pct": f"{100 * b['share']:.0f}"}))
    if d["vgs"] > VGS_MARGIN * d["vgs_max"]:
        out.append(("warn_vgs", {"fet": d["fet"], "vgs": f"{d['vgs']:g}", "vmax": f"{d['vgs_max']:g}"}))
    if d["vgs"] < min(VGS_RATED, VGS_MARGIN * d["vgs_max"]):
        out.append(("warn_vgs_ron", {"vgs": f"{d['vgs']:g}", "rated": f"{VGS_RATED:g}"}))
    return out


def _data_checks(d):
    """Rango del material de los toroides y origen de los datos del FET."""
    out = []
    lo, hi = MIX_RANGE[d["core"].split("-")[1]]
    if not lo <= d["f"] <= hi:
        out.append(("warn_core_range", {"core": d["core"], "lo": f"{lo / 1e6:g}", "hi": f"{hi / 1e6:g}"}))
    if d["obsolete"]:
        out.append(("warn_obsolete", {"fet": d["fet"]}))
    if d["estimated"]:
        out.append(("warn_estimated", {"fet": d["fet"], "fields": ", ".join(d["estimated"])}))
    return out


def _currents(d):
    """Corriente rms en L2 y en Lm."""
    if d["sim"]:
        return d["sim"]["rms2"], d["sim"]["rms3"] if d["lm"] > 1e-10 and not d["up"] else d["sim"]["rms2"]
    i = d["irf_pk"] / math.sqrt(2)
    return i, max(i, math.sqrt(d["pos"] / d["rl"]))


def _coils(d):
    """(nombre, datos) de todas las bobinas sobre toroide de polvo de hierro."""
    i2, im = _currents(d)
    out = [("L2", coil_data(d["L2"], d["f"], i2, d["core"], d["qu"]))]
    if d["lm"] > 1e-10:
        out.append(("Lm", coil_data(d["lm"], d["f"], im, d["core"], d["qum"])))
    if d["feed"] == "res" and d["sim"]:
        # el flujo depende de la RF; el calibre, de la corriente total
        c = coil_data(d["L1"], d["f"], d["sim"]["rmsl1"], d["core"], d["qu"])
        c["irms"] = math.hypot(d["sim"]["rmsl1"], d["sim"]["idc"])
        out.append(("L1", c))
    (_, elements, _), stress = lpf_used(d, d["poles"], d["core"])
    out += [(f"L{k} LPF", coil_data(el[1], d["f"], i, el[4], d["quf"]))
            for k, (el, (i, _)) in enumerate(zip(elements, stress), 1) if el[0] == "L"]
    return out


# ---------------------------------------------------------------------------
# Recomendaciones: cómo resolver cada advertencia
# ---------------------------------------------------------------------------
def _limits(d):
    """Peor Vds pico y márgenes de Vdd del diseño.

    vmax: Vdd sobre la cual el pico, adaptado o con ROE, pasa de 0,8·Vdss. vcond y virms: Vdd en
    la que la conducción y la corriente eficaz quedan en su límite (conducción ∝ 1/Vdd²,
    Irms ∝ 1/Vdd); floor es la mayor de las dos."""
    ext, vcc = d["coss_ext"], d["vcc"]
    vpk = max(d["vpk"], d["vpk_p95"], (d["vpk_law"] or (0, 0))[1], d["coss_data"]["vpk"] if d["coss_data"] else 0,
              ext["vpk"][1] if ext else 0)
    swr = max((q["vpk"] for _, q in d["vswr"]), default=0.0)
    vmax = .97 * vcc * .8 * d["vds"] / max(vpk, swr)
    vcond = vcc * math.sqrt(d["pcon"] / (PCON_MAX * d["po"]))
    virms = vcc * d["irms"] / d["idc_max"]
    return dict(vpk=vpk, swr=swr, vmax=vmax, vcond=vcond, virms=virms, floor=max(vcond, virms))


def _alternatives(d, vdss=0.0, irms=0.0, ron_max=0.0, qg_max=0.0, rg_ok=False, heatsink=False, count=3):
    """FET de la base que podrían reemplazar al elegido, con la misma cantidad en paralelo.

    Exige tensión, corriente, f·tf ≤ TF_FMAX y que su Coss entre en el C1 que pide el diseño.
    Son candidatos sin simular, ordenados de menor a mayor tensión."""
    n, f = d["n"], d["f"]
    vdss, irms = vdss or _limits(d)["vpk"] / .8, irms or d["irms"]
    room = d["c1_need"] - d["cs"]
    amps, out = d["ioff"] or IOFF_PO * d["pos"] / d["vcc"], []
    for name, m in sorted(FETS.items(), key=lambda q: (q[1].vdss, q[1].coss * (q[1].rds_on or 0))):
        if name == d["fet"] or not m.selectable or m.obsolete or m.vgs_max < d["vgs"]:
            continue
        if m.vdss < vdss or m.id100_a * n < irms:
            continue
        tf = fall_time(m, amps, n, d["vgs"] / DRIVER_IMAX) if m.has_drive else TF_RAMP * m.tf_s
        if f * tf > TF_FMAX:
            continue
        if heatsink and m.mount != "heatsink":
            continue
        if fet_coss_mean(m, max(d["vpk"], d["vcc"]), n) > room:
            continue
        if ron_max and m.rds_on * ((273.15 + TJ_DESIGN) / 298.15) ** m.rds_t_exp / n > ron_max:
            continue
        if qg_max and m.qg_nc > qg_max:
            continue
        if rg_ok:
            r = m.rg_ohm / n + d["vgs"] / DRIVER_IMAX
            if not m.rg_ohm or gate_share(gate_charge(m, n, d["vgs"])[0], d["vgs"], r, f) > GATE_WARN:
                continue
        out.append(name)
    return out[:count]


def _next_core(core):
    """El toroide siguiente en tamaño del mismo material, o None."""
    same = [c for c in CORES if c.split("-")[1] == core.split("-")[1]]
    k = same.index(core) + 1
    return same[k] if k < len(same) else None


def _core_for(d):
    """El toroide más chico del mismo material en el que ninguna bobina calienta de más, pasa el
    flujo admisible ni necesita más de una capa; None si ninguno de la base alcanza."""
    i2, im = _currents(d)
    coils = [(d["L2"], i2, d["qu"])]
    if d["lm"] > 1e-10:
        coils.append((d["lm"], im, d["qum"]))
    if d["feed"] == "res" and d["sim"]:
        coils.append((d["L1"], d["sim"]["rmsl1"], d["qu"]))
    (_, elements, _), stress = lpf_used(d, d["poles"], d["core"])
    coils += [(el[1], i, d["quf"]) for el, (i, _) in zip(elements, stress) if el[0] == "L"]
    core = _next_core(d["core"])
    while core:
        data = (coil_data(L, d["f"], i, core, q) for L, i, q in coils)
        if all(c["b"] <= c["blim"] and c["N"] <= c["nmax"] and c["dt"] <= DT_MAX for c in data):
            return core
        core = _next_core(core)
    return None


def _other_mix(core, f):
    """El mismo tamaño en un material que sirva a la frecuencia f, o None."""
    size = core.split("-")[0]
    return next((f"{size}-{mix}" for mix, (lo, hi) in MIX_RANGE.items() if lo <= f <= hi and f"{size}-{mix}" in CORES),
                None)


def _main_loss(d):
    """(clave, W) de la mayor pérdida de la etapa y el LPF."""
    parts = dict(con=d["pcon"], sw=d["psw"], gate=d["pgate"], coss=d["pcoss"], ind=d["pind"] + d["plm"], rfc=d["pchoke"] + d["pcu"], lpf=d["plpf"])
    key = max(parts, key=parts.get)
    return key, parts[key]


def _xl_for(d, factor):
    """ωL1/R de la RFC que reduce las espiras en factor (espiras ∝ √L), entre el mínimo y 25."""
    return max(XL1_RFC_MIN, min(25.0, math.floor(d["xl1"] * factor ** 2)))


def _values(d):
    """Cambios numéricos que usan las recomendaciones y «Probar soluciones»."""
    L, b = _limits(d), build_data(d)
    f, vcc, po, n, ql = d["f"], d["vcc"], d["po"], d["n"], d["ql"]
    per_fet = d["idc_max"] / n
    fixed = (d["rjc"] + d["rth_cs"]) / n
    v = dict(
        L=L, b=b,
        vdd_down=math.floor(10 * min(vcc, L["vmax"])) / 10,
        tf_ns=math.floor(10 * min(TF_FMAX / TF_RAMP / f, d["tf"] / TF_RAMP / 2) * 1e9) / 10,
        n_cond=max(n + 1, math.ceil(n * d["pcon"] / (PCON_MAX * po))),
        n_irms=max(n + 1, math.ceil(d["irms"] / per_fet)),
        n_ipk=max(n + 1, math.ceil(n * d["ipk"] / d["idm_max"])),
        po_irms=math.floor(95 * po * d["idc_max"] / d["irms"]) / 100,
        ql_down=max(2.5, ql - 1), ql_up=ql + 2,
        xl_sat=_xl_for(d, d["l1"]["hmax"] / d["l1"]["h"] if d["l1"].get("h") else 1.0),
        xl_layer=_xl_for(d, d["l1"].get("nmax", 1) / max(d["l1"].get("N", 1), 1)),
        xl_flux=min(200, math.ceil(d["xl1"] * min(d["l1"].get("b", 0) / B_RFC, 2.0) ** 2)),
        next_core=_next_core(d["core"]),
        vgs=math.floor(10 * min(VGS_RATED, VGS_MARGIN * d["vgs_max"])) / 10,
    )
    if d["mount"] == "heatsink":
        room = max(b["rth"] + fixed, 1e-3)               # Rth total admisible junta-ambiente
        v.update(pmax=b["pd2"] * room / fixed, n_rth=max(n + 1, math.ceil(1.2 * n * fixed / room)))
    else:
        v.update(pmax=n * (TJ_DESIGN - TA_DESIGN) / d["rja"],
                 n_rth=max(n + 1, math.ceil(b["pd2"] * d["rja"] / (TJ_DESIGN - TA_DESIGN))))
    v["po_rth"] = math.floor(80 * po * min(v["pmax"] / b["pd2"], 1.0)) / 100
    return v


def _advice(d, key, kw, tr):
    """Argumentos del texto fix_ de la advertencia key (kw: los de la advertencia)."""
    v = _values(d)
    L, b = v["L"], v["b"]
    f, vcc, po, n, ql = d["f"], d["vcc"], d["po"], d["n"], d["ql"]

    def fets(**need):
        names = _alternatives(d, **need)
        return tr("fets_some", names=", ".join(names)) if names else tr("fets_none")

    def down(x):
        return tr("vdd_to", v=f"{math.floor(10 * x) / 10:.1f}") if x >= L["floor"] else tr("no_vdd_current")

    def up(x):
        return tr("vdd_to", v=f"{math.ceil(10 * x) / 10:.1f}") if x <= L["vmax"] else tr("no_vdd_voltage")

    def par(count):
        return tr("par_n" if count <= N_PAR_MAX else "par_many", n=count)

    name = key[5:]
    if name == "rload":
        r = vcc ** 2 / d["pos"] * .576801 * (1.001245 - .451759 / ql - .402444 / ql ** 2)
        return dict(r=f"{r:.2f}", rs=f"{K_RON * d['ron'] + ql * r / d['qu']:.2f}", vdd=f"{1.3 * vcc:.1f}",
                    po=f"{po / 2:.3g}")
    if name == "coss":
        opts = [tr("opt_feed_auto")] if d["args"]["feed"] != "Auto" else []
        opts.append(down(.8 * vcc))
        if n > 1:
            opts.append(tr("opt_fewer_fets", n=n - 1))
        opts.append(tr("opt_fet_coss", cmax=eng(max(d["c1_need"] - d["cs"], 0), "F"), fets=fets()))
        opts.append(tr("opt_f_down"))
        return dict(coss=eng(d["coss"] + d["cs"], "F"), c1=eng(d["c1_need"], "F"), opts="; ".join(opts))
    if name == "lpf":
        return dict(ql=f"{max(QL_MIN, ql - 1):.3g}", tf=f"{v['tf_ns']:g}")
    if name == "retune":
        return dict(ftf=f"{f * d['tf']:.2f}", tf=f"{v['tf_ns']:g}")
    if name == "solver":
        ratio = d["R"] / d["ron"]
        if ratio < 10:
            how = tr("solver_ron", k=f"{ratio:.1f}", vdd=f"{1.3 * vcc:.1f}", po=f"{po / 2:.3g}")
        elif f * d["tf"] > TF_FMAX:
            how = tr("solver_tf", tf=f"{v['tf_ns']:g}")
        else:
            how = tr("solver_other", lo=f"{.8 * vcc:.1f}", hi=f"{1.2 * vcc:.1f}")
        return dict(how=how)
    if name == "unstable":
        return dict(ql=f"{v['ql_down']:.3g}", vdd=f"{.8 * vcc:.1f}", fets=fets())
    if name == "c2":
        return dict(ql=f"{max(3.0, ql + 1):.3g}")
    if name in ("vds", "vds_break"):
        return dict(vdd=down(min(vcc, L["vmax"])), vcc=f"{vcc:g}", vdss=f"{L['vpk'] / .8:.0f}", fets=fets())
    if name in ("vds_tol", "vds_swr"):
        return dict(vdd=down(min(vcc, L["vmax"])))
    if name == "vds_swr_margin":
        return dict(pct=kw["pct"], vdd=down(min(vcc, .97 * vcc * .8 * d["vds"] / L["swr"])))
    if name == "coss_range":
        return dict(v=kw["v"], lo=kw["lo"], hi=kw["hi"])
    if name == "ftf":
        return dict(fmax=eng(TF_FMAX / d["tf"], "Hz"), f=f"{f / 1e6:g}", tf=eng(TF_FMAX / TF_RAMP / f, "s"),
                    fets=fets())
    if name == "idc":
        return dict(par=par(v["n_irms"]), vdd=up(1.05 * L["virms"]), po=f"{v['po_irms']:g}",
                    fets=fets(irms=d["irms"]))
    if name == "ipk":
        return dict(par=par(v["n_ipk"]), vdd=up(1.05 * vcc * d["ipk"] / d["idm_max"]))
    if name == "ipk_swr":
        return dict(ilim=f"{b['ilim']:.2f}", par=par(n + 1))
    if name == "rth":
        return dict(pd=f"{b['pd2']:.1f}", pmax=f"{v['pmax']:.1f}", par=par(v["n_rth"]), po=f"{v['po_rth']:g}")
    if name == "sink":
        higher = tr("opt_or_vdd", vdd=up(1.2 * vcc)) if 1.2 * vcc <= L["vmax"] else ""
        return dict(rth=f"{b['rth']:.1f}", rcs=f"{d['rth_cs']:g}", par=par(n + 1), vdd=higher)
    if name == "tj_swr":
        return dict(rth=f"{b['rth']:.1f}")
    if name == "tj":
        return dict(pmax=f"{v['pmax']:.2f}", pd=f"{b['pd2']:.2f}", po=f"{v['po_rth']:g}", par=par(v["n_rth"]),
                    fets=fets(heatsink=True))
    if name == "pcon":
        ron = d["ron"] * PCON_MAX * po / d["pcon"]
        ds = FETS[d["fet"]].rds_on * PCON_MAX * po / d["pcon"]
        return dict(vdd=up(1.02 * L["vcond"]), par=par(v["n_cond"]), ron=f"{ds:.3g}", fets=fets(ron_max=ron))
    if name == "eta":
        loss, watts = _main_loss(d)
        total = d["pos"] / d["eta"] - d["pos"] if d["eta"] > 0 else watts
        labels = dict(con=("loss_con", "hint_con"), coss=("loss_coss", "hint_coss"), sw=("loss_sw", "hint_sw"),
                      gate=("loss_gate", "hint_gate"), ind=("loss_ind", "hint_ind"),
                      rfc=("loss_rfc", "hint_rfc"), lpf=("loss_lpf", "hint_lpf"))
        label, hint = labels[loss]
        return dict(cause=tr(label), p=f"{watts:.2f}", pct=f"{min(100 * watts / max(total, watts), 100):.0f}",
                    hint=tr(hint))
    if name == "po_spread":
        return dict(pct=kw["pct"], ql=tr("opt_ql_also", ql=f"{v['ql_down']:.3g}") if ql > v["ql_down"] else "")
    if name == "partial":
        lim = .8 * d["vds"] / 1.3
        return dict(n=kw["n"], lim=f"{lim:.0f}", vdd=down(min(vcc, vcc * lim / L["vpk"])))
    if name == "ig":
        qg = DRIVER_IMAX * GATE_T / (math.log(9) * f) / n / max(1.0, d["vgs"] / VGS_RATED) * 1e9
        return dict(ig=f"{b['ig_pk']:.1f}", qg=f"{qg:.1f}", fets=fets(qg_max=qg))
    if name == "driver":
        return dict(pg=f"{b['pg']:.1f}", rth=f"{(TJ_DRIVER - TA_DESIGN) / b['pg']:.0f}")
    if name in ("rg", "rg_slow"):
        return dict(rg=f"{d['rg']:.1f}", ipk=f"{DRIVER_IMAX:g}", fets=fets(rg_ok=True))
    if name == "gate_model":
        return dict(fets=fets(rg_ok=True))
    if name == "floquet":
        return dict(ql=f"{v['ql_down']:.3g}", vdd=f"{.8 * vcc:.1f}")
    if name == "rfc_flux":
        return dict(xl=f"{v['xl_flux']:g}", vdd=down(.8 * vcc))
    if name == "vgs":
        return dict(v=f"{math.floor(10 * VGS_MARGIN * d['vgs_max']) / 10:g}")
    if name == "vgs_ron":
        return dict(rated=f"{VGS_RATED:g}", vgs=f"{d['vgs']:g}", v=f"{v['vgs']:g}")
    if name == "l1_finite":
        return dict(core=d["l1"]["core"], n=d["l1"]["N"])
    if name == "rfc_sat":
        power = tr("opt_po_down", po=f"{po * d['l1']['hmax'] / d['l1']['h']:.3g}")
        return dict(opts=(tr("opt_xl", xl=f"{v['xl_sat']:g}") + "; " if v["xl_sat"] < d["xl1"] else "") + power)
    if name == "rfc_temp":
        return dict(xl=f"{XL1_RFC_MIN:g}", vdd=down(.8 * vcc))
    if name == "rfc_loss":
        return dict(f=f"{f / 1e6:g}", mat=d["l1"]["material"], vdd=down(.8 * vcc))
    if name == "rfc_layer":
        return dict(idc=f"{d['idc']:.2f}", xl=f"{v['xl_layer']:g}")
    if name == "mu43":
        return dict(f=f"{f / 1e6:g}", l=eng(d["L1"], "H"))
    if key in ("warn_coil_temp", "warn_coil_flux", "warn_coil_layer"):
        core, extra = _core_for(d), ""
        if core is None:
            sizes = [c for c in CORES if c.split("-")[1] == d["core"].split("-")[1]]
            core = tr("core_not_enough", core=sizes[-1]) if v["next_core"] else tr("no_bigger_core")
            if v["ql_down"] < ql:
                extra = tr("opt_ql_down", ql=f"{v['ql_down']:.3g}")
        return dict(core=core) if key == "warn_coil_layer" else dict(core=core, ql=extra)
    if key == "warn_coil_awg":
        amps = max(c["irms"] for _, c in _coils(d))
        return dict(i=f"{amps:.1f}", k=math.ceil(amps / IMAX_AWG[22]), vdd=up(1.3 * vcc))
    if name == "qu":
        return dict(qu=f"{20 * ql:.0f}", ql=f"{max(2.5, d['qu'] / 20):.3g}")
    if name == "c2_big":
        return dict(ql=f"{v['ql_up']:.3g}")
    if name == "core_range":
        return dict(alt=_other_mix(d["core"], f) or tr("air_core"))
    if name == "harm":
        h = max(d["sim"]["harm"].items(), key=lambda q: q[1])[0]
        return dict(ql=f"{v['ql_up']:.3g}", poles=tr("opt_poles7") if d["poles"] == 5 else tr("opt_keep7"), h=h)
    if name == "obsolete":
        return dict(fets=fets())
    if name == "estimated":
        effects = dict(qg_nc="effect_qg", tf_ns="effect_tf", rthjc_c_w="effect_rthjc", rthja_c_w="effect_rthja")
        keys = [effects[e] for e in d["estimated"] if e in effects]
        return dict(fields=", ".join(d["estimated"]), effects="; ".join(tr(k) for k in keys))
    return {}


def advice_text(d, key, kw, tr):
    """Recomendación para la advertencia key."""
    fix = "fix_" + key[5:]
    return tr(fix, **_advice(d, key, kw, tr))


def warning_lines(d, tr, keys=None):
    """Advertencias numeradas, cada una con su recomendación debajo. keys limita cuáles."""
    shown = [(i, key, kw) for i, (key, kw) in enumerate(d["checks"], 1) if keys is None or key in keys]
    lines = [tr("fix_first")] if shown and d["fail"] else []
    for i, key, kw in shown:
        lines += [f"{i}. {warning_text(key, kw, tr)}", f"   → {advice_text(d, key, kw, tr)}"]
    return lines


def _remedies(d, key):
    """Cambios de diseño a probar para la advertencia key: lista de {argumento de design(): valor}."""
    v = _values(d)
    L, name = v["L"], key[5:]
    vcc, po, n, ql = d["vcc"], d["po"], d["n"], d["ql"]

    def fet(**need):
        return [{"fet": x} for x in _alternatives(d, count=1, **need)]

    def vdd(x):
        return [{"vcc": math.floor(10 * x) / 10}] if x > 0 else []

    def par(count):                   # más FET en paralelo, solo si la cantidad es práctica
        return [{"n": count}] if count <= N_PAR_MAX else []

    def volts(x):                     # tensión menor, solo si las corrientes lo permiten
        return vdd(x) if x >= L["floor"] else []

    def amps(x):                      # tensión mayor, solo si Vds lo permite
        return vdd(x) if x <= L["vmax"] else []

    ql_down = [{"ql": v["ql_down"]}] if v["ql_down"] < ql else []
    if name in ("vds", "vds_break", "vds_tol", "vds_swr"):
        return volts(min(vcc, L["vmax"])) + fet()
    if name == "vds_swr_margin":
        return volts(min(vcc, .97 * vcc * .8 * d["vds"] / L["swr"]))
    if name == "rload":
        return vdd(1.3 * vcc) + [{"po": po / 2}]
    if name == "coss":
        return ([{"feed": "Auto"}] if d["args"]["feed"] != "Auto" else []) + vdd(.8 * vcc) + \
            ([{"n": n - 1}] if n > 1 else []) + fet()
    if name in ("lpf", "retune"):
        return ql_down + [{"tf_ns": v["tf_ns"]}]
    if name == "solver":
        return vdd(1.3 * vcc) + [{"po": po / 2}]
    if name in ("unstable", "floquet"):
        return ql_down + vdd(.8 * vcc) + fet()
    if name == "c2":
        return [{"ql": max(3.0, ql + 1)}]
    if name in ("ftf", "ig", "obsolete"):
        return fet()
    if name in ("rg", "rg_slow", "gate_model"):
        return fet(rg_ok=True)
    if name == "rfc_flux":
        return ([{"xl1": v["xl_flux"]}] if v["xl_flux"] > d["xl1"] else []) + volts(.8 * vcc)
    if name == "idc":
        return par(v["n_irms"]) + amps(1.05 * L["virms"]) + [{"po": v["po_irms"]}]
    if name == "ipk":
        return par(v["n_ipk"]) + amps(1.05 * vcc * d["ipk"] / d["idm_max"])
    if name in ("ipk_swr", "tj_swr"):
        return par(n + 1)
    if name in ("rth", "tj"):
        return par(v["n_rth"]) + ([{"po": v["po_rth"]}] if v["po_rth"] > 0 else [])
    if name == "pcon":
        return amps(1.02 * L["vcond"]) + par(v["n_cond"]) + fet(ron_max=d["ron"] * PCON_MAX * po / d["pcon"])
    if name == "eta":
        loss = _main_loss(d)[0]
        return amps(1.3 * vcc) + (par(n + 1) if loss == "con" else fet() if loss == "sw" else fet(rg_ok=True) if loss == "gate" else [])
    if name == "vgs":
        return [{"vgs": math.floor(10 * VGS_MARGIN * d["vgs_max"]) / 10}]
    if name == "vgs_ron":
        return [{"vgs": v["vgs"]}]
    if name == "rfc_sat":
        return [{"xl1": v["xl_sat"]}] if v["xl_sat"] < d["xl1"] else [{"po": math.floor(
            100 * po * d["l1"]["hmax"] / d["l1"]["h"]) / 100}]
    if name in ("rfc_temp", "rfc_loss"):
        return ([{"xl1": XL1_RFC_MIN}] if d["xl1"] > XL1_RFC_MIN else []) + volts(.8 * vcc)
    if name == "rfc_layer":
        return [{"xl1": v["xl_layer"]}] if v["xl_layer"] < d["xl1"] else []
    if key in ("warn_coil_temp", "warn_coil_flux", "warn_coil_layer"):
        core = _core_for(d)
        if core:
            return [{"core": core}]
        sizes = [c for c in CORES if c.split("-")[1] == d["core"].split("-")[1]]
        larger = [{"core": sizes[-1]}] if v["next_core"] else []
        return larger if key == "warn_coil_layer" else larger + ql_down
    if key == "warn_coil_awg":
        return amps(1.3 * vcc)
    if name == "qu":
        return [{"ql": max(2.5, d["qu"] / 20)}]
    if name in ("c2_big", "harm"):
        return [{"ql": v["ql_up"]}] + ([{"poles": 7}] if name == "harm" and d["poles"] == 5 else [])
    if name == "po_spread":
        return ql_down
    if name == "core_range":
        alt = _other_mix(d["core"], d["f"])
        return [{"core": alt}] if alt else []
    return []


# argumentos de design() y el campo de configuración que los representa
ARG_FIELDS = dict(vcc="vcc", po="po", ql="ql", fet="fet", n="n", tf_ns="tf", vgs="vgs", feed="feed", xl1="xl1",
                  core="core", poles="poles")
TRY_MAX = 14          # cambios que prueba «Probar soluciones» como mucho
N_PAR_MAX = 4         # FET en paralelo que se llegan a proponer


def try_solutions(d, tr, progress=None):
    """Repite el diseño con cada cambio propuesto y dice qué advertencias quita.

    ✓ quita las advertencias que lo motivaron sin sumar otra más grave; ≈ las quita pero suma una
    más grave; ✗ no las quita. progress(k, total) se llama antes de cada cálculo. Devuelve líneas."""
    trials = []                                   # (cambio, [(número, clave) que motivan])
    for i, (key, _) in enumerate(d["checks"], 1):
        for change in _remedies(d, key):
            entry = next((t for t in trials if t[0] == change), None)
            if entry is None:
                trials.append((change, [(i, key)]))
            else:
                entry[1].append((i, key))
    if not trials:
        return [tr("try_none")]
    lines, before = [tr("try_title")], {key for key, _ in d["checks"]}
    skipped = len(trials) - TRY_MAX
    for k, (change, targets) in enumerate(trials[:TRY_MAX], 1):
        if progress:
            progress(k, min(len(trials), TRY_MAX))
        label = ", ".join(f"{tr(field)} = {value}" for field, value in
                          ((f"field_{ARG_FIELDS[a]}", x) for a, x in change.items()))
        try:
            new = design(**dict(d["args"], **change))
        except DesignError as exc:
            error = f"err_{exc.key}"
            lines.append(f"✗ {label}: {tr(error)}")
            continue
        except (ValueError, ArithmeticError, OverflowError) as exc:
            lines.append(f"✗ {label}: {tr('err_internal', detail=repr(exc))}")
            continue
        after = {key for key, _ in new["checks"]}
        gone = [i for i, key in targets if key not in after]
        rank = min(WARNING_ORDER.index(key) for _, key in targets)
        worse = [key for key in after - before if WARNING_ORDER.index(key) < rank]
        mark = "✗" if not gone or not new["solved"] else "≈" if worse else "✓"
        nums = ", ".join(map(str, gone)) or "—"
        state = tr("try_state_ok" if new["solved"] else "try_state_bad")
        line = tr("try_line", nums=nums, state=state, po=f"{new['po']:.3g}", vpk=f"{new['vpk']:.0f}",
                  eta="—" if new["f"] * new["tf"] > TF_FMAX else f"{100 * new['eta']:.0f} %", left=len(new["checks"]))
        if worse:
            line += " " + tr("try_worse", new=" ".join(warning_text(key, kw, tr) for key, kw in new["checks"]
                                                       if key in worse))
        lines.append(f"{mark} {label}: {line}")
    if skipped > 0:
        lines.append(tr("try_skipped", n=skipped))
    lines.append(tr("try_note"))
    return lines


def cheby(n, ripple=LPF_RIPPLE):
    b = math.log(1 / math.tanh(ripple / 17.37))
    y = math.sinh(b / (2 * n))
    a = [math.sin((2 * k - 1) * PI / (2 * n)) for k in range(1, n + 1)]
    g = [2 * a[0] / y]
    for k in range(1, n):
        g.append(4 * a[k - 1] * a[k] / ((y * y + math.sin(k * PI / n) ** 2) * g[-1]))
    return g


def winding(L, irms, core):
    """Espiras y calibre de una bobina toroidal."""
    N = max(1, round(100 * math.sqrt(L * 1e6 / CORES[core][0])))
    return N, wire_awg(irms)


def mlt_cm(core, awg):
    """Longitud media por vuelta (cm): 2·H + (OD − ID) + 4·d_alambre + 0,6 mm."""
    _, idm, od, h, _ = CORES[core]
    return (2 * h + (od - idm) + 4 * AWG[awg] + .6) / 10


def flux_limit(f):
    """Flujo pico admisible (G) a la frecuencia f: interpolación log-log de FLUX_GUIDE."""
    x = min(max(f / 1e6, FLUX_GUIDE[0][0]), FLUX_GUIDE[-1][0])
    for (a, p), (b, q) in zip(FLUX_GUIDE, FLUX_GUIDE[1:]):
        if x <= b:
            return p * (q / p) ** (math.log(x / a) / math.log(b / a))


def coil_data(L, f, irms, core, q=0.0):
    """Bobinado, flujo pico (G), sus límites y calentamiento (°C, con Q = q) de una bobina toroidal."""
    al, idm, od, h, ae = CORES[core]
    N, awg = winding(L, irms, core)
    return dict(N=N, awg=awg, irms=irms, real=al * (N / 100) ** 2, nmax=int(PI * (idm - AWG[awg]) / AWG[awg]),
                b=irms * 2 * PI * f * L * 1e8 / (4.44 * f * N * ae),
                blim=flux_limit(f), dt=heating(irms * irms * 2 * PI * f * L / q, toroid_area(idm, od, h)) if q else 0.0)


def coil(L, f, irms, core, tr, q=0.0):
    c = coil_data(L, f, irms, core, q)
    N, awg = c["N"], c["awg"]
    s = tr("coil_line", core=core, N=N, awg=awg, wire=N * mlt_cm(core, awg) + 5, real=c["real"], b=c["b"], dt=c["dt"])
    if N > c["nmax"]:
        s += tr("coil_warn_layer", nmax=c["nmax"])
    if c["b"] > c["blim"]:
        s += tr("coil_warn_flux")
    if irms > IMAX_AWG[20]:
        s += tr("coil_warn_awg", irms=f"{irms:.2f}")
    # alternativa al aire (Wheeler), diámetro 12 mm y paso 2 diámetros
    D, p = 12 / 25.4, 2 * AWG[awg] / 25.4
    k = L * 1e6 * 40 * p
    na = (k + math.sqrt(k * k + 4 * D * D * L * 1e6 * 18 * D)) / (2 * D * D)
    return s + tr("coil_air", na=na, largo=na * p * 25.4)


def _sim_text(d, tr):
    if not d["sim"]:
        return tr("sim_fail") + "\n\n"
    s, h, hd = d["sim"], d["sim"]["harm"], d["sim"]["harm_drain"]
    lines = [tr("sim_title") if d["solved"] else tr("sim_unstable" if d["unstable"] else "sim_fail"),
             tr("sim_ok", zvs=f"{round(s['zvs'], 2) + 0.0:.2f}", zdvs=f"{round(s['zdvs'], 3) + 0.0:.3f}"),
             tr("sim_power", po=f"{s['po']:.3f}", stage=f"{s['po_stage']:.3f}", idc=f"{s['idc']:.3f}"),
             tr("sim_peaks", vpk=f"{d['vpk']:.1f}", ratio=f"{d['vpk'] / d['vcc']:.2f}", ipk=f"{d['ipk']:.2f}")]
    if d["vpk"] > d["vds"]:
        lines.append(tr("sim_break", vds=f"{d['vds']:g}"))
    if d["coss_data"]:
        c = d["coss_data"]
        lines.append(tr("sim_coss_data", fig=eng(c["fig"], "F"), tab=eng(c["tab"], "F"), vpk=f"{c['vpk']:.0f}", po=f"{c['po']:.2f}"))
    if d["vpk_law"]:
        lines.append(tr("sim_coss_law", lo=f"{d['vpk_law'][0]:.0f}", hi=f"{d['vpk_law'][1]:.0f}"))
    if d["coss_ext"]:
        x = d["coss_ext"]
        lines.append(tr("sim_coss_ext", v=f"{x['v']:.0f}", lo=f"{x['vpk'][0]:.0f}", hi=f"{x['vpk'][1]:.0f}",
                        polo=f"{x['po'][0]:.2f}", pohi=f"{x['po'][1]:.2f}", zvs=f"{x['zvs']:.1f}"))
    lines.append(tr("sim_rms", c1=f"{s['rms1']:.2f}", c2=f"{s['rms2']:.2f}"))
    if s["zvs"] > .05 * d["vcc"]:
        lines.append(tr("sim_discharge", p=f"{s['p_on']:.2f}", i=f"{s['ion_pk']:.0f}"))
    if d["gate"]:
        g = d["gate"]
        lines.append(tr("sim_gate", r=f"{d['rg'] + d['rdrv']:.1f}", v=f"{max(g['v_on'], 0):.1f}", p=f"{d['pgate']:.2f}",
                        po=f"{g['po']:.2f}", vpk=f"{g['vpk']:.0f}"))
    if s["p_diode"] > 0:
        lines.append(tr("sim_diode", p=f"{s['p_diode']:.2f}"))
    lines += [tr("sim_harm_out", n=d["poles"], **{f"h{k}": f"{h[k]:.0f}" for k in (2, 3, 4, 5)}),
              tr("sim_harm_limit", lim=f"{harm_limit(d['f'], d['po']):.0f}"),
              tr("sim_harm_drain", h2=f"{hd[2]:.0f}", h3=f"{hd[3]:.0f}"),
              tr("sim_qnet", q=f"{d['qnet']:.2f}"),
              tr("sim_note")]
    if d["f"] >= LD_FMIN:
        lines.append(tr("sim_ld"))
    if d["f"] > QOSS_FNOTE:
        lines.append(tr("sim_qoss", q=f"{d['qoss']:g}", p=f"{d['pcoss']:.2f}"))
    if d["sens"]:
        lines += ["", tr("sens_title", tol=f"{TOL * 100:g}")]
        for name, runs in d["sens"]:
            lines.append(f"  {name:<7}" + " | ".join(
                tr("sens_cell", po=f"{r['po']:.2f}", zvs=f"{r['zvs']:+.1f}", vpk=f"{r['vpk']:.0f}") if r else "—"
                for r in runs))
        if d["sens_miss"]:
            lines.append(tr("sens_missing", n=d["sens_miss"]))
        else:
            lines.append(tr("sens_p95", lo=f"{max(s['po'] - d['po_p95'], 0):.2f}", hi=f"{s['po'] + d['po_p95']:.2f}",
                            vpk=f"{d['vpk_p95']:.0f}", tol=f"{TOL * 100:g}", coss=f"{TOL_COSS * 100:g}"))
        lines += [tr("sens_tf", m=f"{m:g}", po=f"{r['po']:.2f}", zvs=f"{r['zvs']:+.1f}", eta=f"{100 * r['eta']:.0f}")
                  for m, r in d["tf_sens"] if r]
        lines.append(tr("sens_tf_note"))
        if d["ron_sens"]:
            r = d["ron_sens"]
            lines.append(tr("sens_ron", m=f"{RON_TYP:g}", po=f"{r['po']:.2f}", zvs=f"{r['zvs']:+.1f}", vpk=f"{r['vpk']:.0f}",
                            eta=f"{100 * r['eta']:.0f}"))
        lines += ["", tr("band_title")]
        lines += [tr("band_row", f=f"{f / 1e6:.3f}", po=f"{r['po']:.2f}", zvs=f"{r['zvs']:+.1f}", vpk=f"{r['vpk']:.0f}",
                     eta=f"{100 * r['eta']:.0f}") for f, r in d["band"] if r]
        lines.append("")
    for roe, w in d["vswr"]:
        lines.append(tr("vswr_line", roe=roe, vpk=f"{w['vpk']:.0f}", ipk=f"{w['ipk']:.2f}", pd=f"{w['pd']:.2f}") +
                     (tr("vswr_missing", n=12 - w["n"]) if w["n"] < 12 else ""))
    return "\n".join(lines) + "\n\n"


def _no_model(d, tr):
    """Texto de una pestaña de resultados cuando la caída no entra en el semiperíodo."""
    return tr("no_model", ftf=f"{d['f'] * d['tf']:.2f}") + "\n\n" + "\n".join(warning_lines(d, tr)) + "\n"


def frange_lines(r, f, tr):
    """Líneas del rango práctico r de freq_range() y dónde queda la frecuencia f (Hz) en él.
    Con la opción «Máxima» (pulse_off) añade las advertencias de que el límite de pulso no está."""
    lines = _frange_core(r, f, tr)
    if r.get("pulse_off") and r["ok"]:
        lines += [tr("frange_pulse_off", cap=f"{r['pulse_cap']:.3g}"), tr("frange_fmax_rf")]
    return lines


def _frange_core(r, f, tr):
    if not r["ok"]:
        return [tr("frange_volts", vmax=f"{r['vdd_max']:.0f}", k=f"{r['ratio']:.1f}") if r["lo"] < r["hi"] else tr("frange_none")]
    state = "low" if f < r["lo"] else "high" if f > r["hi"] else "limit" if f > r["easy"] else "ok"
    label = f"frange_by_{r['by']}"
    return [tr("frange_line", rng=range_text(r), by=tr(label), vmax=f"{r['vdd_max']:.0f}") +
            (tr("frange_tight") if r["tight"] else "") + (tr("frange_derived") if r["derived"] else ""),
            tr(f"frange_{state}", f=f"{f / 1e6:g}", easy=f"{r['easy'] / 1e6:.3g}")]


def limit_lines(q, tr):
    """Líneas con la tensión y la potencia máximas q de fet_limits()."""
    def power(p, v):
        by = f"limit_by_{p['by']}" if p["by"] in ("con", "irms", "ipk", "heat") else f"frange_by_{p['by']}"
        key = "limit_none" if not p["po"] else "limit_coss" if p["po"] < p["po_min"] else "limit_power"
        return tr(key, po=floor_text(p["po"]), pmin=f"{p['po_min']:.3g}", v=v, by=tr(by))

    head = tr("limit_volts", n=f"{q['n']:g}", fet=q["fet"], vmax=floor_text(q["vmax"], 3), vroe=floor_text(q["vroe"], 3))
    parts = [power(q["now"], f"{q['vcc']:g}")] if q["vcc"] * q["ratio"] <= FETS[q["fet"]].vdss else []
    if abs(q["vcc"] / q["vmax"] - 1) > .01 and (q["now"]["po"] or not parts):
        parts.append(power(q["top"], floor_text(q["vmax"], 3)))
    if q["low"] and q["low"]["po"] > q["low"]["po_min"]:
        parts.append(tr("limit_low", f=f"{q['flow'] / 1e6:g}", po=floor_text(q["low"]["po"]), v=f"{q['vcc']:g}"))
    sink = tr("limit_sink", rth=f"{RTH_SINK:g}") if q["heatsink"] else tr("limit_air")
    return [head, tr("limit_head", f=f"{q['f'] / 1e6:g}") + " " + "; ".join(parts) + ". " + sink]


def limit_state(q, po):
    """«over» si la Vdd o la potencia po pasan del máximo, «tight» si no hay margen para ROE 3:1, «ok» si lo hay."""
    now = q["now"]
    if q["vcc"] > q["vmax"] or po > now["po"] or now["po"] < now["po_min"]:
        return "over"
    return "tight" if q["vcc"] > q["vroe"] else "ok"


def _frange_text(d, tr):
    """Tensión y potencia máximas del FET y rango práctico con el detalle de cada límite, para la pestaña Diseño."""
    r = d["frange"]
    out = [tr("limit_title", fet=d["fet"], n=d["n"])] + limit_lines(d["limits"], tr) + ["", tr("frange_title", fet=d["fet"], n=d["n"])] + frange_lines(r, d["f"], tr)
    for key, value in sorted(r["limits"].items(), key=lambda q: q[1]):
        label = f"frange_by_{key}"
        out.append(f"  {tr(label)}: {value / 1e6:.3g} MHz")
    return "\n".join(out) + "\n\n"


def _tf_text(d, tr):
    """Tiempo de caída que usa el cálculo y de dónde sale."""
    ns = lambda t: f"{t * 1e9:.1f}"
    if d["tf_src"] == "drive":
        return tr("tf_drive", tf=ns(d["tf"]), sheet=ns(d["tf_sheet"]), driver=d["tf_driver"], r=f"{d['rdrv']:.1f}") + "\n\n"
    return tr("tf_user" if d["tf_src"] == "user" else "tf_sheet", tf=ns(d["tf"]), sheet=ns(d["tf_sheet"])) + "\n\n"


def t_design(d, tr):
    ftf = d["f"] * d["tf"]
    if d["ftf_bad"]:
        seeds = tr("design_seeds", R=f"{d['R']:.2f}", C1=eng(d['C1'], 'F'), C2=eng(d['C2'], 'F'),
                   L2=eng(d['L2'], 'H'), L1=eng(d['L1'], 'H'), lm=eng(d['lm'], 'H'), cm=eng(d['cm'], 'F'))
        return seeds + _tf_text(d, tr) + _frange_text(d, tr) + _no_model(d, tr)
    err = lambda a, b: f"{(a / b - 1) * 100:+.1f}" if b > 1e-10 else "0"
    retune = tr("sim_retune", core=d["core"], e2=err(d["L2"], d["L2_ideal"]),
                em=err(d["lm"], d["lm_ideal"])) + "\n" if d["solved"] else ""
    head = tr(
        "design_report",
        R=f"{d['R']:.2f}", X=f"{d['X']:+.1f}", C1=eng(d['C1'], 'F'), n=d['n'], coss=eng(d['coss'], 'F'),
        C1x=eng(max(d['C1x'], 0), 'F') + (tr("mount_part", cs=eng(d['cs'], 'F'), c=eng(d['C1m'], 'F')) if d['cs'] else ""),
        C2=eng(d['C2'], 'F'), L2=eng(d['L2'], 'H'),
        l1name=tr("l1_name_rfc" if d["feed"] == "rfc" else "l1_name_res"),
        L1=eng(d['L1'], 'H'), rl=f"{d['rl']:.0f}", lm=eng(d['lm'], 'H'), cm=eng(d['cm'], 'F'),
        side=tr("side_load") if d['up'] else tr("side_drain"),
        idc=f"{d['idc']:.2f}", irms=f"{d['irms']:.2f}", ipk=f"{d['ipk']:.2f}", vpk=f"{d['vpk']:.0f}",
        vds=f"{d['vds']:g}",
        irf=f"{d['irf_pk'] / math.sqrt(2):.2f}",
        vc2pk=f"{d['vc2pk']:.0f}",
        eta="—" + tr("eta_unreliable") if ftf > TF_FMAX else f"{d['eta'] * 100:.1f}",
        etat="—" if ftf > TF_FMAX else f"{d['eta_tot'] * 100:.1f}", pg=f"{d['pg']:.2f}",
        pchoke=f"{d['pchoke'] + d['pcu']:.2f}",
        **{k: f"{d[k]:.2f}" for k in ("pcon", "psw", "pgate", "pdiode", "pind", "plm", "plpf", "pcap", "pcoss")},
    )
    return head + _tf_text(d, tr) + _frange_text(d, tr) + retune + _sim_text(d, tr) + "\n".join(warning_lines(d, tr) or [tr("warn_none")])


def t_parts(d, core, tr):
    if d["ftf_bad"]:
        return _no_model(d, tr)
    f = d["f"]
    i2, im = _currents(d)
    # sin red L (R = carga, Lm = 0) no se imprime una bobina de 0 H
    coil_lm = coil(d['lm'], f, im, core, tr, d['qum']) if d["lm"] > 1e-10 else tr("coil_no_lm")
    c2_ok = d["C2"] > 0
    l1 = d["l1"]
    if d["feed"] == "rfc":
        l1_text = tr("l1_rfc", L0=eng(l1["L0"], "H"), L1=eng(d["L1"], "H"), idc=f"{d['idc']:.2f}", core=l1["core"],
                     N=l1["N"], h=f"{l1['h']:.1f}", rp=eng(d["rp"], "Ω"), p=f"{d['pchoke']:.2f}",
                     f=f"{f / 1e6:g}", awg=l1["awg"], wire=f"{l1['wire']:.0f}", nmax=l1["nmax"], pcu=f"{d['pcu']:.2f}",
                     dt=f"{l1['dt']:.0f}", b=f"{l1['b']:.0f}")
    else:
        l1_text = tr("l1_res", coil=coil(d["L1"], f, math.hypot(d["sim"]["rmsl1"], d["sim"]["idc"]), core, tr, d["qu"]),
                     idc=f"{d['idc']:.2f}", irf=f"{d['sim']['rmsl1']:.2f}")
    return tr(
        "parts_report",
        coilL2=coil(d['L2'], f, i2, core, tr, d['qu']), coilLm=coil_lm, coilL1=l1_text,
        C1x=eng(d['C1m'], 'F'), vc1=f"{d['vc1r']:.0f}",
        C2=eng(d['C2'], 'F'), vc2=f"{d['vc2r']:.0f}" if c2_ok else "—",
        cm=eng(d['cm'], 'F'), vcm=f"{d['vcm']:.0f}",
    ) + (tr("mount_note") if d["mount"] == "heatsink" and d["tab"] == "drain" and not d["cs"] and d["C1x"] < CS_NOTE else "") + _e24_text(d, tr)


def _e24_text(d, tr):
    """Capacitores comerciales equivalentes y simulación con ellos."""
    if not d["e24"]:
        return ""
    pairs, r = d["e24"]
    lines = ["", "", tr("e24_title")]
    lines += [f"  {name:<7}{eng(c, 'F'):>8} → " + (" + ".join(eng(v, "F") for v in q) or "—") for name, c, q in pairs]
    if r:
        lines.append(tr("e24_result", po=f"{r['po']:.2f}", zvs=f"{r['zvs']:+.1f}", vpk=f"{r['vpk']:.0f}"))
    return "\n".join(lines)


def _ladder(elements, f, f0=0.0, ql=0.0, qc=0.0):
    """Matriz ABCD (a, b, c, d) de la escalera LPF en la frecuencia f.

    Con f0, ql y qc incluye las pérdidas: r = ω0·L/ql en serie y g = ω0·C/qc en paralelo."""
    a, b, c, dd = 1, 0, 0, 1
    for el in elements:
        if el[0] == "L":
            z = 2j * PI * f * el[1] + (2 * PI * f0 * el[1] / ql if ql else 0)
            b, dd = a * z + b, c * z + dd
        else:
            y = 2j * PI * f * el[1] + (2 * PI * f0 * el[1] / qc if qc else 0)
            a, c = a + b * y, c + dd * y
    return a, b, c, dd


def lpf_loss(d, elements):
    """Cociente entre la potencia que entra al LPF y la que llega a la carga, en f."""
    a, b, c, dd = _ladder(elements, d["f"], d["f"], d["quf"], d["qc"])
    z = d["rl"]
    return ((a * z + b) * (c * z + dd).conjugate()).real / z


def ladder_stress(elements, f, po, rl):
    """(A rms, V pico) de cada elemento con po en rl a la frecuencia f, sin pérdidas."""
    i, out = math.sqrt(po / rl) + 0j, []
    v = i * rl
    for el in reversed(elements):
        x = 2j * PI * f * el[1]
        if el[0] == "L":
            out.append((abs(i), 0.0))
            v += x * i
        else:
            out.append((abs(x * v), math.sqrt(2) * abs(v)))
            i += x * v
    return out[::-1]


def _rewire(elements, currents):
    """Calibre de cada bobina según su propia corriente."""
    return [(*el[:3], wire_awg(i), el[4]) if el[0] == "L" else el for el, i in zip(elements, currents)]


def lpf_used(d, n, core=None):
    """(lpf_data, esfuerzos de cada elemento): del diseño simulado si es ese filtro, o de la fundamental."""
    if n == d["poles"] and core == d["core"] and d["sim"]:
        return d["lpf"], d["sim"]["lpf"]
    data = lpf_data(d, n, core)
    return data, ladder_stress(data[1], d["f"], d["po"], d["rl"])


def lpf_data(d, n, core=None):
    """Chebyshev con bobinas de espiras enteras; los C se reajustan para Zin = RL en f.

    El reajuste es sin pérdidas: con las Q habituales Zin se aparta de RL alrededor de un 1 %."""
    fc, z = d["f"] / math.cos(LPF_ZERO[n] * PI / (2 * n)), d["rl"]
    irms = math.sqrt(d["po"] / z)
    core = core or ("T50-6" if d["f"] > 10e6 else "T50-2")   # el usuario puede elegir otro
    elements = []
    for k, g in enumerate(cheby(n, LPF_RIPPLE), 1):
        if k % 2:
            L = real_inductance(g * z / (2 * PI * fc), core)
            elements.append(("L", L, *winding(L, irms, core), core))
        else:
            elements.append(("C", g / (2 * PI * fc * z)))
    caps = [i for i, el in enumerate(elements) if el[0] == "C"]
    # 2 incógnitas (parte real e imaginaria de Zin): 5 polos C2 y C4; 7 polos C2=C6 y C4
    groups = [[caps[0]], [caps[1]]] if n == 5 else [[caps[0], caps[2]], [caps[1]]]

    def build(x):
        out = list(elements)
        for v, group in zip(x, groups):
            for i in group:
                out[i] = ("C", math.exp(v))
        return out

    def resid(x, _):
        a, b, c, dd = _ladder(build(x), d["f"])
        e = (a * z + b) / (c * z + dd) / z - 1
        return [e.real, e.imag]

    x = _newton([math.log(elements[g[0]][1]) for g in groups], resid, 0)
    if x is not None:
        elements = build(x)
    elements = _rewire(elements, [i for i, _ in ladder_stress(elements, d["f"], d["po"], z)])
    atten = []
    for h in (2, 3, 4, 5):
        a, b, c, dd = _ladder(elements, h * d["f"])
        atten.append((h, h * d["f"], 20 * math.log10(abs(a + b / z + c * z + dd) / 2)))
    return fc, elements, atten


def t_lpf(d, n, tr, core=None):
    (fc, elements, atten), stress = lpf_used(d, n, core)
    z, same = d["rl"], n == d["poles"] and core == d["core"]
    out = [tr("lpf_header", n=n, fc=fc / 1e6, z=z), tr("lpf_topology"), ""]
    for k, el in enumerate(elements, 1):
        if el[0] == "L":
            out.append(tr("lpf_series", k=k, L=eng(el[1], 'H'),
                          coil=coil(el[1], d['f'], stress[k - 1][0], el[4], tr, d['quf'])))
        else:
            i, v = stress[k - 1]
            out.append(tr("lpf_shunt", k=k, C=eng(el[1], 'F'), v=f"{d['vlpf'][k - 1] if same else CAP_VMARGIN * v:.0f}",
                          i=f"{i:.2f}"))
    out.append(tr("lpf_atten_header"))
    for h, freq, db in atten:
        out.append(tr("lpf_atten_line", h=h, freq=freq / 1e6, db=db))
    loss = lpf_loss(d, elements)
    out.append(tr("lpf_loss_note", db=10 * math.log10(loss), p=d["po"] * (loss - 1), ql=d["quf"], qc=d["qc"]))
    return "\n".join(out)


# Butterworth con UNA terminación (fuente de tensión): elementos normalizados y retardo·ωc por orden
BW_G = {4: (1.5307, 1.5772, 1.0824, .3827), 5: (1.5451, 1.6944, 1.3820, .8944, .3090)}
BW_DELAY = {4: 2.6131, 5: 3.2361}


def _bw(x, order=4):
    """Respuesta de un Butterworth del orden dado en f/fc = x."""
    h = 1
    for k in range(order):
        a = PI * (order + 1 + 2 * k) / (2 * order)
        q = complex(math.cos(a), math.sin(a))
        h *= -q / (1j * x - q)
    return h


def two_tone_imd(ratio, delay=0.0, order=4):
    """IMD (dBc) de órdenes 3, 5 y 7 con dos tonos iguales separados B.

    La envolvente |cos| pasa por un Butterworth con fc = ratio·B; la fase se retrasa lo que
    demora el filtro. `delay` es el error de alineación adicional, en unidades de 1/B.
    Se convolucionan las series de Fourier de la envolvente y del signo."""
    def env(k):                       # componente de la envolvente en k·B
        ph = BW_DELAY[order] * k / ratio - 2 * PI * k * delay
        return 2 / PI * (1 if k % 2 else -1) / (4 * k * k - 1) * _bw(k / ratio, order) * \
            complex(math.cos(ph), math.sin(ph))

    kmax = 300
    e = {k: env(k) for k in range(-kmax, kmax + 1)}

    def out(n):                       # componente de salida en n·B/2
        total = 0
        for k, v in e.items():
            m = abs(n - 2 * k)
            total += v * (2 / PI) * (-1 if (m - 1) // 2 % 2 else 1) / m
        return abs(total)

    ref = out(1)
    return {n: 20 * math.log10(max(out(n), 1e-12) / ref) for n in (3, 5, 7)}


def joint_imd(ratio, b_dt=0.0, floor=0.0, gain=None, n=1024, kmax=64, order=4, resp=None):
    """Peor producto (dBc, órdenes 3 a 7) de dos tonos con todos los defectos juntos.

    ratio = fc/B; b_dt = B·Δt residual; floor = piso de la envolvente respecto del pico;
    gain(a) = ganancia compleja de la etapa con la envolvente a. resp(k), si se da, reemplaza al
    Butterworth: respuesta en k·B con el retardo nominal ya compensado. Trabaja en el tiempo
    sobre un período de los tonos (2/B)."""
    th = [2 * PI * (i + .5) / n for i in range(n)]           # fase de cada tono: cos(θ)
    ct = [math.cos(2 * PI * i / n) for i in range(n)]
    tone = [math.cos(t) for t in th]
    env = [max(abs(t), floor) for t in tone]
    wave = [0.0] * n
    for k in range(kmax + 1):                                # armónicos de la envolvente, en k·B
        idx = [(2 * k * (2 * i + 1)) % (2 * n) for i in range(n)]     # 2k·θ en pasos de π/n
        c = [ct[j // 2] if j % 2 == 0 else math.cos(PI * j / n) for j in idx]
        e = sum(a * b for a, b in zip(env, c)) / n * (2 if k else 1)
        h, ph = (resp(k), 0.0) if resp else (_bw(k / ratio, order), BW_DELAY[order] * k / ratio)
        ph -= 2 * PI * k * b_dt
        h *= complex(math.cos(ph), math.sin(ph))
        re, im = e * h.real, e * h.imag
        for i, j in enumerate(idx):
            wave[i] += re * c[i] - im * math.sin(PI * j / n)
    y = [v * (1 if t > 0 else -1) * (gain(abs(v)) if gain else 1) for v, t in zip(wave, tone)]

    def level(m):
        return max(abs(sum(v * complex(math.cos(m * t), s * math.sin(m * t)) for v, t in zip(y, th)))
                   for s in (1, -1))

    ref = level(1)
    return max(20 * math.log10(max(level(m), 1e-12) / ref) for m in (3, 5, 7))


def _worst_shift(b_dt, floor, ratio=1.0, **kw):
    """IMD conjunta con el error de alineación en su peor sentido."""
    return max(joint_imd(ratio, s * b_dt, floor, **kw) for s in (1, -1))


def eer_budget(imd, floor, order=4):
    """Reparte el objetivo entre filtro y alineación, con un Butterworth del orden dado.

    Devuelve (fc/B, B·Δt máximo, IMD conjunta): el mayor margen de cada uno que, junto con el
    piso de envolvente, cumple imd. Si no existe, el reparto más exigente que se prueba."""
    def share(target):
        ratio, _ = eer_filter_ratio(target, order)
        b_dt = math.sqrt(10 ** (target / 20) / (2 * PI))
        return ratio, b_dt, _worst_shift(b_dt, floor, ratio=ratio, order=order)

    lo, hi = imd - 16, imd                  # lo cumple (si es posible), hi no
    best = share(lo)
    if best[2] > imd:
        return best
    for _ in range(5):
        mid = (lo + hi) / 2
        got = share(mid)
        if got[2] <= imd:
            lo, best = mid, got
        else:
            hi = mid
    return best


def l1_audio(d):
    """Inductancia de L1 a frecuencias de envolvente: L0 en la RFC de ferrita, L1 en la resonante."""
    return d["l1"].get("L0", d["L1"])


def filter_parts(order, fc, rdc):
    """[Lb1, Cb2, Lb3, Cb4] del Butterworth. En el de 5.º orden el quinto elemento es L1."""
    w = 2 * PI * fc
    return [g * rdc / w if k % 2 == 0 else g / (w * rdc) for k, g in enumerate(BW_G[order][:4])]


def mod_response(comp, l1, rdc, f):
    """V(Rdc)/V(nodo conmutado) del modulador: Lb1, Cb2, Lb3, Cb4 y L1 en serie con la etapa."""
    s = 2j * PI * f
    y = 1 / (s * l1 + rdc)
    i = y + s * comp[3]
    v = 1 + s * comp[2] * i
    i += s * comp[1] * v
    return rdc * y / (v + s * comp[0] * i)


def mod_delay(comp, l1, rdc):
    """Retardo de envolvente (s) a baja frecuencia: coeficiente lineal del denominador de mod_response()."""
    return (comp[0] + comp[2] + l1) / rdc


def eer_filter(rdc, l1, imd, floor, brf, bw, fsw):
    """Filtro del modulador con L1 incluida en la respuesta, el retardo y la IMD.

    Primera opción: Butterworth de 5.º orden con L1 como último elemento, que fija fc. Si no deja
    margen de alineación (L1 demasiado grande) o fc queda sobre fsw/5 (L1 demasiado chica), el de
    4.º orden de menor fc que cumple o, si no hay, el que más se acerca. `l1_max` da la inductancia
    con la que cumpliría el de 5.º orden."""
    b_top = math.sqrt(10 ** (imd / 20) / (2 * PI))       # B·Δt que por sí solo da imd

    def option(order, fc):
        comp = filter_parts(order, fc, rdc)
        tau = mod_delay(comp, l1, rdc)
        memo = {}

        def resp(k):
            if k not in memo:
                a = 2 * PI * k * brf * tau
                memo[k] = mod_response(comp, l1, rdc, k * brf) * complex(math.cos(a), math.sin(a))
            return memo[k]

        b_dt = DT_SHARE * b_top
        total = _worst_shift(b_dt, floor, resp=resp)
        if total <= imd:                 # el margen que sobra se da a la alineación
            lo, hi = b_dt, b_top
            for _ in range(5):
                mid = (lo + hi) / 2
                got = _worst_shift(mid, floor, resp=resp)
                if got <= imd:
                    lo, b_dt, total = mid, mid, got
                else:
                    hi = mid
        return dict(order=order, fc=fc, comp=comp, tau=tau, resp=resp, b_dt=b_dt, total=total, l1_max=None)

    fixed = BW_G[5][4] * rdc / (2 * PI * l1)
    if bw <= fixed <= fsw / 5:
        best = option(5, fixed)
        if best["total"] <= imd:
            return best
    fc = max(eer_budget(imd, floor)[0] * brf, bw)
    top, best = max(fsw / 5, fc), None
    while best is None or best["total"] > imd and fc < top:
        fc = min(1.15 * fc, top) if best else fc
        got = option(4, fc)
        if best is None or got["total"] < best["total"]:
            best = got
    ratio, _, reach = eer_budget(imd, floor, 5)
    need = max(ratio * brf, bw)
    if best["total"] > imd and reach <= imd and fixed < need:
        best["l1_max"] = l1 * fixed / need
    return best


EER_RATIOS = (1.0, 20.0)              # rango de fc/B explorado


def eer_filter_ratio(imd, order=4):
    """Menor fc/B cuyo peor producto de dos tonos no supera imd (dBc), y ese producto."""
    lo, hi = EER_RATIOS
    worst = lambda r: max(two_tone_imd(r, order=order).values())
    if worst(hi) > imd:
        return hi, worst(hi)
    if worst(lo) <= imd:
        return lo, worst(lo)
    for _ in range(12):
        mid = math.sqrt(lo * hi)
        if worst(mid) > imd:
            lo = mid
        else:
            hi = mid
    return hi, worst(hi)


def am_gain(table):
    """Ganancia compleja relativa en función de la envolvente (1 = Vdd máx), interpolada."""
    vcc, last = table[0][0], table[-1][0]

    def gain(a):
        v = min(max(a * vcc, last), vcc)
        for (v1, g1, p1, _), (v2, g2, p2, _) in zip(table, table[1:]):
            if v >= v2:
                u = (v - v2) / (v1 - v2)
                g, ph = 10 ** ((g2 + u * (g1 - g2)) / 20), math.radians(p2 + u * (p1 - p2))
                return g * complex(math.cos(ph), math.sin(ph))
        return 1.0
    return gain


def supply_sweep(d, vmin):
    """AM-AM y AM-PM: [(Vdd, ganancia relativa dB, fase relativa °, Vds al cerrar)] e IMD
    cuasiestática de dos tonos sin predistorsión. (None, None) si no hay diseño válido.

    Con los datos del FET usa la compuerta y el canal reales, que incluyen lo que pasa por Cgd con Vdd
    baja; sin ellos, el interruptor. am_real() dice cuál de los dos."""
    if not d["solved"]:
        return None, None
    if vmin in d.setdefault("am", {}):
        return d["am"][vmin]
    vcc, rows, x = d["vcc"], [], d["x0"]
    prev, cache = vcc, list(d["cache"])
    drain = 0.0
    for k in range(6):
        v = vcc * (vmin / vcc) ** (k / 5)
        if d["gate"]:
            real = gate_real(d, dict(d["nl"], vcc=v), [q * v / prev for q in x], drain * v / prev)
            if real is None:
                break
            x, drain, prev = real["x"], real["v"], v
            rows.append((v, abs(real["vo"]) / v, math.atan2(real["vo"].imag, real["vo"].real), real["v_on"]))
            continue
        p = dict(d["nl"], vcc=v)
        x = [q * v / prev for q in x]
        prev = v
        try:
            x = nlsolver.steady(p, x, SIM_N_FIT, True, cache)
        except (ArithmeticError, ValueError, OverflowError):
            break
        _, ve, _, r = nlsolver.period(p, x, SIM_N_FIT, True, True)
        c = sum(u * complex(math.cos(2 * PI * i / SIM_N_FIT), -math.sin(2 * PI * i / SIM_N_FIT))
                for i, u in enumerate(r["vo"]))
        rows.append((v, abs(c) / v, math.atan2(c.imag, c.real), ve))
    if len(rows) < 2:
        return None, None
    g0, a0 = rows[0][1], rows[0][2]
    table = [(v, 20 * math.log10(g / g0), math.degrees((a - a0 + PI) % (2 * PI) - PI), ve) for v, g, a, ve in rows]

    gain = am_gain(table)
    n = 720
    y = [math.cos(2 * PI * (i + .5) / n) for i in range(n)]
    y = [u * gain(abs(u)) for u in y]
    comp = [abs(sum(u * math.cos(2 * PI * h * (i + .5) / n) for i, u in enumerate(y))) for h in (1, 3, 5)]
    imd = tuple(20 * math.log10(max(c, 1e-12) / comp[0]) for c in comp[1:])
    d["am"][vmin] = (table, imd)
    return table, imd


def am_real(d):
    """True si supply_sweep() usa la compuerta y el canal reales."""
    return bool(d["gate"])


def buck_loss(m, vin, duty, i, di, fsw, vdr=BUCK_VDR):
    """Pérdidas (W) del medio puente con corriente media i y rizado di pico a pico.

    Devuelve (Q2, Q3, recuperación del diodo incluida en Q2, compuertas)."""
    ron, i2 = m["rds_on_ohm"] * BUCK_RHOT, i * i + di * di / 12
    # media de los dos flancos: al encender la corriente de compuerta la fija vdr − meseta; al apagar, la meseta
    tsw = m["qsw_nc"] * 1e-9 * (BUCK_RDR + m["rg_ohm"]) * (1 / max(vdr - BUCK_VPL, 1.0) + 1 / BUCK_VPL) / 2
    # Coss ∝ v^−0,5: Q(V) = 2·Coss(Vref)·√(Vref·V); Q2 disipa Q·Vin por ciclo
    qoss = 2e-12 * m["coss_pf"] * math.sqrt(m["coss_vds_v"] * vin)
    rr = m["qrr_nc"] * 1e-9 * vin * fsw        # cota superior: Qrr con la corriente y di/dt de la hoja
    q2 = duty * i2 * ron + vin * i * tsw * fsw + qoss * vin * fsw + rr
    q3 = (1 - duty) * i2 * ron + 2 * m["vsd_v"] * i * BUCK_TDEAD * fsw
    return q2, q3, rr, 2 * m["qg_nc"] * 1e-9 * vdr * fsw


def buck_select(table, vin, rdc, lb1, ipk, vds_min, fsw, duty_max=.9, vdr=BUCK_VDR):
    """Candidatos para Q2 = Q3 ordenados por pérdida total con la envolvente al máximo.

    p_q2 y p_q3 son las de su peor ciclo de trabajo; eta, la del máximo de envolvente."""
    out = []
    for name, m in table.items():
        if m["vdss_v"] < vds_min or m["id100_a"] < BUCK_IMARGIN * ipk:
            continue
        pts = [buck_loss(m, vin, x, x * vin / rdc, vin * x * (1 - x) / (lb1 * fsw), fsw, vdr)
               for x in (duty_max * k / 18 for k in range(1, 19))]
        p2, p3 = max(q[0] for q in pts), max(q[1] for q in pts)
        gate, po = pts[-1][3], (duty_max * vin) ** 2 / rdc
        out.append(dict(name=name, vdss=m["vdss_v"], id100=m["id100_a"], package=m.get("package", ""), p_q2=p2,
                        p_q3=p3, p_gate=gate, p_rr=pts[-1][2], eta=po / (po + pts[-1][0] + pts[-1][1] + gate),
                        tj2=TA_DESIGN + p2 * m["rthja_c_w"], tj3=TA_DESIGN + p3 * m["rthja_c_w"], tj_max=m["tj_max_c"]))
    return sorted(out, key=lambda r: r["p_q2"] + r["p_q3"] + r["p_gate"])


def am_figures(d, table, vmin):
    """AM al 100 %: distorsión del audio (%), excursión de fase (°) y disipación del FET en portadora."""
    if not table:
        return None
    gain, n, floor = am_gain(table), 512, vmin / d["vcc"]
    env = [max((1 + math.cos(2 * PI * i / n)) / 2, floor) for i in range(n)]
    y = [a * abs(gain(a)) for a in env]
    mag = [abs(sum(v * complex(math.cos(2 * PI * h * i / n), math.sin(2 * PI * h * i / n)) for i, v in enumerate(y)))
           for h in range(1, 6)]
    p = dict(d["nl"], vcc=d["vcc"] / 2)
    try:
        st = nlsolver.simulate(p, [v / 2 for v in d["x0"]], SIM_N_FIT, True, list(d["cache"]))
        pd = st["p_ron"] + st["p_off"] + st["p_on"] + st["p_diode"]
        real = gate_real(d, p, st["x0"]) if d["gate"] else None
        pd = max(pd, real["p_fet"]) if real else pd
    except (ArithmeticError, ValueError, OverflowError):
        pd = float("nan")
    return dict(thd=100 * math.sqrt(sum(v * v for v in mag[1:])) / mag[0], pd=pd,
                phase=max(r[2] for r in table) - min(r[2] for r in table))


def eer_data(d, vmin, bw, brf, imd, fsw, mode="SSB", buck="Auto", vdr=BUCK_VDR):
    """Modulador y presupuesto de distorsión.

    SSB y Digital: dos tonos separados brf; fc y Δt se eligen para que filtro, alineación y piso
    de envolvente cumplan juntos la IMD pedida. AM: la fase es constante, no hay requisito de
    alineación, y fc sale de la respuesta de audio."""
    memo = d.setdefault("eer", {})
    key = (vmin, bw, brf, imd, fsw, mode, buck, vdr)
    if key in memo:
        return memo[key]
    vmax, am_mode = d["vcc"], mode == "AM"
    rdc = vmax / d["idc"]
    table, am_imd = supply_sweep(d, vmin)
    floor = vmin / vmax
    total = total_am = worst = dt = am = l1_max = None
    l1 = l1_audio(d)
    if am_mode:
        fc, order = AM_FLAT * bw, 4
        comp = filter_parts(order, fc, rdc)
        tau = mod_delay(comp, l1, rdc)
        am = am_figures(d, table, vmin)
    else:
        q = eer_filter(rdc, l1, imd, floor, brf, bw, fsw)
        order, fc, comp, tau, total, l1_max = (q[k] for k in ("order", "fc", "comp", "tau", "total", "l1_max"))
        dt = q["b_dt"] / brf
        worst = joint_imd(1.0, resp=q["resp"])
        if table:
            total_am = _worst_shift(q["b_dt"], floor, gain=am_gain(table), resp=q["resp"])
    level = lambda f: 20 * math.log10(abs(mod_response(comp, l1, rdc, f)))
    duty = .9
    vin = vmax / duty
    dmin = vmin / vin
    ripple = lambda x: vin * x * (1 - x) / (comp[0] * fsw)
    d_i = ripple(min(max(.5, dmin), duty))            # el rizado máximo está en D = 0,5
    duties = [dmin + (duty - dmin) * k / 200 for k in range(201)]
    ipk = max(x * vin / rdc + ripple(x) / 2 for x in duties)
    vds = 1.6 * vin
    fets = buck_select(BUCK, vin, rdc, comp[0], ipk, vds, fsw, duty, vdr)
    pick = fets[0] if fets and buck == "Auto" else next((r for r in fets if r["name"] == buck), None)
    pdc = vmax * d["idc"]
    memo[key] = dict(
        rdc=rdc, fc=fc, ratio=fc / brf, imd_filter=worst, imd_total=total, imd_total_am=total_am, comp=comp,
        cb4_ext=max(comp[3] - DECOUPLE, 0.0), decouple=min(DECOUPLE, comp[3]), tau=tau, dt=dt,
        order=order, l1=l1, l1_max=l1_max, drop=level(bw), ripple=-level(fsw),
        duty=duty, vin=vin, dutymin=dmin, vmin=vmin, fsw=fsw, ipk=ipk, di=d_i, am=table, am_imd=am_imd, vds=vds,
        mode=mode, am_audio=am, buck_fets=fets, buck=pick, vpk_fault=d["vpk"] / duty,
        eta_sys=d["po"] / (pdc / pick["eta"] + d["pg"]) if pick else None)
    return memo[key]


def _buck_text(e, choice, tr):
    """Propuesta de Q2 y Q3 con sus pérdidas y alternativas."""
    if not e["buck_fets"]:
        return tr("eer_buck_none", vds=f"{e['vds']:.0f}", id=f"{BUCK_IMARGIN * e['ipk']:.1f}")
    row = lambda key, r: tr(
        key, name=r["name"], package=r["package"], vdss=f"{r['vdss']:g}", id100=f"{r['id100']:g}",
        p2=f"{r['p_q2']:.2f}", rr=f"{r['p_rr']:.2f}", p3=f"{r['p_q3']:.2f}", pg=f"{r['p_gate']:.2f}",
        eta=f"{100 * r['eta']:.0f}", tj2=f"{r['tj2']:.0f}", tj3=f"{r['tj3']:.0f}",
        hs=tr("eer_buck_sink") if r["tj2"] > TJ_DESIGN else tr("eer_buck_free"))
    out = []
    if e["buck"] is None:
        out.append(tr("eer_buck_bad", name=choice, vds=f"{e['vds']:.0f}", id=f"{BUCK_IMARGIN * e['ipk']:.1f}"))
    first = e["buck"] or e["buck_fets"][0]
    out.append(row("eer_buck_pick", first))
    others = [r for r in e["buck_fets"] if r is not first][:2]
    if others:
        out.append(tr("eer_buck_alt"))
        out += [row("eer_buck_row", r) for r in others]
    return "\n".join(out)


def t_eer(d, mode, vmin, bw, brf, imd, fsw, tr, buck="Auto", vdr=BUCK_VDR):
    if d["ftf_bad"]:
        return _no_model(d, tr)
    vmax = d["vcc"]
    pep = d["po"]
    e = eer_data(d, vmin, bw, brf, imd, fsw, mode, buck, vdr)
    rdc, fc, comp, tau, dt, duty, vin = (e[k] for k in ("rdc", "fc", "comp", "tau", "dt", "duty", "vin"))
    am_mode = mode == "AM"
    carrier = tr("eer_carrier_am", v=vmax / 2, p=pep / 4, pavg=pep * 3 / 8) if am_mode else \
        tr("eer_carrier_digital" if mode == "Digital" else "eer_carrier_other", mode=mode, pep=pep)
    warn = "" if fsw >= 5 * fc else tr("eer_warn_fsw")
    if e["l1_max"]:
        warn += tr("eer_warn_l1max", l1=eng(e["l1"], "H"), lim=eng(e["l1_max"], "H"),
                   xl=f"{max(XL1_RFC_MIN, math.floor(d['xl1'] * e['l1_max'] / e['l1'])):.0f}")
    elif not am_mode and e["imd_total"] > imd + .1:
        warn += tr("eer_warn_total", imd=imd, got=e["imd_total"], vmin=vmin)
    if comp[3] < DECOUPLE:
        warn += tr("eer_warn_cb4", c=eng(comp[3], "F"))
    if d["feed"] == "res":
        warn += tr("eer_warn_l1")
    if e["vpk_fault"] > d["vds"]:
        warn += tr("eer_warn_fault", vpk=f"{e['vpk_fault']:.0f}", vin=f"{vin:.1f}", vds=f"{d['vds']:g}")
    if e["am"] and e["am"][-1][0] > 1.01 * vmin:
        warn += tr("eer_warn_sweep", v=f"{e['am'][-1][0]:.1f}", vmin=vmin)
    if e["am"]:
        am = tr("eer_am_title") + "\n" + (tr("eer_am_real") if am_real(d) else tr("eer_am_ideal", v=f"{vmax / 4:.1f}")) + "\n" + "\n".join(
            tr("eer_am_row", v=v, g=g, ph=ph, zvs=ve) for v, g, ph, ve in e["am"]) + "\n"
        if am_mode:
            q = e["am_audio"]
            am += tr("eer_am_audio", thd=q["thd"], ph=q["phase"], pd=q["pd"])
        else:
            am += tr("eer_am_imd", i3=e["am_imd"][0], i5=e["am_imd"][1], total=e["imd_total_am"])
            if e["imd_total_am"] > imd:
                am += "\n" + tr("eer_warn_am", imd=imd)
    else:
        am = tr("eer_am_none")
    if am_mode:
        band, align = tr("eer_band_am", bw=bw / 1e3, db=f"{e['drop']:.1f}"), tr("eer_align_am", tau=tau * 1e6)
    else:
        band = tr("eer_band_env", ratio=e["ratio"], imdf=e["imd_filter"])
        align = tr("eer_align", tau=tau * 1e6, imd=imd, dt=dt * 1e6, total=e["imd_total"])
    return tr(
        "eer_report", carrier=carrier, vmax=vmax, vmin=vmin, range=20 * math.log10(vmax / vmin),
        rdc=rdc, vin=vin, duty=duty, dutymin=vmin / vin, fsw=fsw / 1e3, fcfilter=fc / 1e3, band=band,
        L1=eng(comp[0], 'H'), ipk=e["ipk"], C2=eng(comp[1], 'F'), L3=eng(comp[2], 'H'),
        C4=eng(comp[3], 'F'), C4x=eng(e["cb4_ext"], 'F'), dec=eng(e["decouple"], 'F'), ripple=max(e["ripple"], 0.0),
        buck=_buck_text(e, buck, tr), vdr=vdr, vboot=vin + vdr,
        sys=tr("eer_eta_sys", eta=100 * e["eta_sys"]) if e["eta_sys"] else "", warn=warn, align=align,
        order=tr("eer_order", n=e["order"]) + (tr("eer_order_l1") if e["order"] == 5 else ""),
        l1=eng(e["l1"], "H"), dl=e["l1"] / rdc * 1e6, am=am, tune=tr("eer_tune_am" if am_mode else "eer_tune"),
    )


def _tj_free(d, pcon, rest):
    """Tj (°C) sin disipador, iterando Ron(Tj). Infinito si no hay equilibrio térmico."""
    ref, tj = 273.15 + TJ_DESIGN, TJ_DESIGN
    for _ in range(100):
        new = TA_DESIGN + (pcon * ((273.15 + tj) / ref) ** d["rds_exp"] + rest) / d["n"] * d["rja"]
        if new > 400:
            return math.inf
        if abs(new - tj) < .01:
            break
        tj = new
    return new


def build_data(d):
    """Excitación y térmica, en el peor caso de ROE cuando está calculado.

    El disipador debe cumplir Tj ≤ TJ_DESIGN hasta ROE 2:1 y Tj ≤ Tj máx con ROE 3:1.
    Ron corresponde a TJ_DESIGN; sin disipador se itera con la temperatura."""
    pd = d["pcon"] + d["psw"] + d["pdiode"] + d["pcoss"] + d["pgate"]
    worst = {roe: (w["pcon"], w["pd"]) for roe, w in d["vswr"]}
    (c2, p2), (c3, p3) = (worst.get(r, (d["pcon"], pd)) for r in (2, 3))
    hot = p3 * ((273.15 + d["tj_max"]) / (273.15 + TJ_DESIGN)) ** d["rds_exp"]   # cota: toda la pérdida sube con Ron
    fixed = (d["rjc"] + d["rth_cs"]) / d["n"]                                # RthJC + interfaz (n FET en paralelo)
    ig = d["qg"] / (GATE_T / d["f"])                                         # corriente media en la transición
    ig_pk = math.log(9) * ig                                                 # pico de la carga RC de la compuerta
    rg_max = d["vgs"] / ig_pk                                                # driver + serie + interna
    share = gate_share(d["qg"], d["vgs"], d["rg"] + d["rdrv"], d["f"])        # con el driver elegido, sin Rg externa
    # el driver disipa a lo sumo toda la energía de compuerta
    fits = [(name, TA_DESIGN + d["pg"] * m["rthja_c_w"]) for name, m in DRIVERS.items() if m["ipk_a"] >= ig_pk]
    good = [q for q in fits if q[1] <= TJ_DRIVER]
    return dict(pg=d["pg"], pg_max=d["pg_max"], share=share, ig=ig, ig_pk=ig_pk, rg_max=rg_max, rg_ext=max(rg_max - d["rg"], 0.0), pd=pd, pd2=max(p2, pd), pd3=max(p3, pd),
                rth=min((TJ_DESIGN - TA_DESIGN) / max(p2, pd, .05), (d["tj_max"] - TA_DESIGN) / max(hot, .05)) - fixed,
                tj=_tj_free(d, d["pcon"], pd - d["pcon"]), tj2=_tj_free(d, c2, p2 - c2), tj3=_tj_free(d, c3, p3 - c3),
                driver=next((q for q in good if q[0] == d["tf_driver"]), good[0] if good else None), drivers=fits, po2=2 * d["po"],
                ilim=1.3 * d["idc"], vstart=d["vcc"] / 4, vdslimit=.8 * d["vds"])


# advertencias que se repiten en la pestaña de fabricación
BUILD_KEYS = ("warn_c2", "warn_rload", "warn_coss", "warn_lpf", "warn_retune", "warn_unstable", "warn_solver",
              "warn_vds_break", "warn_ftf", "warn_ipk_swr", "warn_rth", "warn_tj", "warn_tj_swr", "warn_sink", "warn_ig", "warn_driver", "warn_rg", "warn_rg_slow",
              "warn_vgs", "warn_vgs_ron")


def t_build(d, core, tr):
    if d["ftf_bad"]:
        return _no_model(d, tr)
    b = build_data(d)
    warn = warning_lines(d, tr, BUILD_KEYS)
    temp = lambda t: f"{t:.0f}" if t < 400 else "> 400"
    if d["mount"] == "heatsink":
        if max(b["tj"], b["tj2"]) <= TJ_DESIGN and b["tj3"] <= d["tj_max"]:
            note = tr("build_note_none")
        else:
            note = tr("build_note_small") if b["rth"] > 20 else tr("build_note_careful")
        labels = dict(Mica=("tim_Mica", "tim_note_iso"), Direct=("tim_Direct", "tim_note_direct"),
                      Manual=("tim_Manual", "tim_note_iso"))
        label, extra = labels[d["tim"]]
        if d["tab"] == "source":
            label, extra = "tim_Manual" if d["tim"] == "Manual" else "tim_Direct", "tim_note_source"
        sink = tr("thermal_sink", rth=b["rth"], note=note) if b["rth"] > 0 else tr("thermal_none")
        thermal = sink + "\n" + \
            tr("tim_line", name=tr(label), rcs=f"{d['rth_cs']:g}") + " " + tr(extra)
    else:
        thermal = tr("thermal_air" if d["mount"] == "air" else "thermal_pcb", rja=d["rja"])
    drivers = tr("driver_pick", name=b["driver"][0], tj=f"{b['driver'][1]:.0f}") if b["driver"] else tr("driver_none")
    drivers += "".join(tr("driver_other", name=n, tj=temp(t)) for n, t in b["drivers"]
                       if not b["driver"] or n != b["driver"][0])
    vals = {k: v for k, v in b.items() if k not in ("driver", "drivers", "tj", "tj2", "tj3")}
    gate = tr("gate_r", lim=f"{b['rg_max']:.1f}", pct=f"{100 * GATE_T:.0f}") + \
        (tr("gate_r_int", rg=f"{d['rg']:.1f}", ext=f"{b['rg_ext']:.1f}") if d["rg"] else tr("gate_r_unknown"))
    if GATE_T < b["share"] <= GATE_WARN:
        gate += " " + tr("gate_r_slow", pct=f"{100 * b['share']:.0f}", driver=d["tf_driver"])
    if d["vgs"] < VGS_RATED and VGS_MARGIN * d["vgs_max"] < VGS_RATED:
        gate += " " + tr("gate_vgs_fet", vgs=f"{d['vgs']:g}")
    if d["f"] * d["tf"] > TF_FMAX:
        thermal += "\n" + tr("build_approx")
    return tr("build_report", vpk=d["vpk"], gate=gate, vgs=f"{d['vgs']:g}", thermal=thermal, ta=TA_DESIGN, tjd=TJ_DESIGN, tjmax=d["tj_max"],
              drivers=drivers, tj=temp(b["tj"]), tj2=temp(b["tj2"]), tj3=temp(b["tj3"]), **vals) + \
        ("\n\n" + tr("fet_derived", fet=d["fet"], fields=", ".join(d["derived"])) if d["derived"] else "") + \
        ("\n\n" + "\n".join(warn) + "\n" if warn else "")


def _no_waveforms(d):
    """True si no hay formas de onda que mostrar (la caída no entra en el semiperíodo)."""
    return bool(d.get("ftf_bad"))


def waveforms(d):
    """Un período: tensión de drenador e corriente del interruptor. Simulado si el
    solver convergió; si no, ideal (QL → ∞) con dos puntos por grado."""
    if d.get("wave"):
        return d["wave"]
    a, phi = math.sqrt(1 + PI ** 2 / 4), PI - math.asin(1 / math.sqrt(1 + PI ** 2 / 4))
    v, i = [], []
    for k in range(721):
        tt = 2 * PI * (k % 720) / 720
        cur = 1 - a * math.sin(tt + phi)
        v.append(0 if tt < PI else PI * (tt - PI + a * (math.cos(tt + phi) + math.cos(phi))) * d["vcc"])
        i.append(cur * d["idc"] if tt < PI else 0)
    return v, i


def build_sheets(d, core, poles, vmin, bw, brf, imd, fsw, tr, mode="SSB", buck="Auto", vdr=BUCK_VDR):
    """Un esquema por sección de resultados, con los mismos valores del texto."""
    i2, im = _currents(d)
    coils = {"l2": (core, *winding(d["L2"], i2, core)),
             "lm": (core, *winding(max(d["lm"], 1e-12), im, core))}
    fc, elements, atten = lpf_used(d, poles, core)[0]
    return {
        "design": schematics.design_sheet(d, tr, eng),
        "components": schematics.components_sheet(d, tr, eng, coils),
        "lpf": schematics.lpf_sheet(d, tr, eng, elements, atten, fc),
        "waveforms": schematics.waveform_sheet(d, tr, eng),
        "eer": schematics.eer_sheet(d, tr, eng, eer_data(d, vmin, bw, brf, imd, fsw, mode, buck, vdr)),
        "build": schematics.build_sheet(d, tr, eng, build_data(d)),
    }


def html_report(d, sheets, texts, tr, lang):
    """Informe autónomo: cada sección empieza con su esquema (SVG incrustado)."""
    try:
        faces = ""
        for name, weight in (("Regular", 400), ("Bold", 700)):
            with open(f"{font_loader.FONTS_DIR}/Orbitron-{name}.ttf", "rb") as fh:
                faces += (f"@font-face{{font-family:Orbitron;font-weight:{weight};"
                          f"src:url(data:font/ttf;base64,{base64.b64encode(fh.read()).decode()})}}")
    except OSError as exc:  # sin la fuente embebida el informe usa una de reemplazo
        print(f"[aviso] fuente no incrustada en el informe: {exc}", file=sys.stderr)
        faces = ""
    body = []
    sim = bool(d.get("wave"))
    for key in RESULT_TABS:
        extra = ""
        if key == "waveforms" and _no_waveforms(d):
            extra = f"<pre>{escape(tr('no_model', ftf=format(d['f'] * d['tf'], '.2f')))}</pre>"
        elif key == "waveforms":
            for data, color, label in zip(waveforms(d), ("#1f6feb", "#d1242f"),
                                          (tr("plot_vds_sim" if sim else "plot_vds", v=d["vpk"]),
                                           tr("plot_current_sim" if sim else "plot_current", i=d["ipk"]))):
                top = max(data) or 1
                pts = " ".join(f"{30 + k * 940 / 720:.1f},{180 - y / top * 140:.1f}" for k, y in enumerate(data))
                extra += (f'<svg viewBox="0 0 1000 200"><text x="30" y="22" fill="{color}">{escape(label)}</text>'
                          f'<path d="M30 180H970" stroke="#999"/>'
                          f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/></svg>')
        else:
            extra = f"<pre>{escape(texts[key])}</pre>"
        body.append(f"<section><h2>{escape(tr('tab_' + key))}</h2>{schematics.to_svg(sheets[key])}{extra}</section>")
    return (f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{escape(tr("app_title"))}</title>'
            f"<style>{faces}body{{font-family:Orbitron,sans-serif;color:#17233b;max-width:1000px;margin:24px auto;"
            "padding:0 16px}svg{width:100%;height:auto;display:block}pre{font-family:ui-monospace,Consolas,monospace;white-space:pre-wrap;"
            "line-height:1.6;font-size:13px}section{margin-bottom:40px}@media print{section{break-before:page}"
            "section:first-of-type{break-before:auto}svg{break-inside:avoid}}</style>"
            f"<h1>{escape(tr('app_title'))}</h1>{''.join(body)}</html>")


def _coss_lines(d, node, less=None):
    """Coss(v) para ngspice: la misma tabla del solver, o la ley de juntura en el diodo si no hay puntos.

    less(v): capacidad que ya pone otro elemento del circuito y se descuenta de la tabla."""
    if not d["coss_points"]:
        return [], f"Cjo={d['cj0']:.6g} M={d['mj']:.4g} Vj={d['vj']:.4g}"
    curve = nlsolver.coss_curve(d["coss_points"], False, d["cj0"], d["vj"], d["mj"])
    top = max(4 * d["vpk"], d["vds"], 1.2 * d["coss_vmax"])
    volts = sorted({round(v, 4) for v in [-curve.off] + [top * (k / 60) ** 3 for k in range(61)]} |
                   {v for v, _ in d["coss_points"]})
    # pwl() prolonga la última pendiente: un punto más con el mismo valor la deja en cero
    cap = (lambda v: max(curve(v) - less(max(v, 0.0)), 1e-13)) if less else curve
    pairs = [(v, cap(v)) for v in [volts[0] - 1] + volts + [top + 1]]
    pairs[0], pairs[-1] = (pairs[0][0], pairs[1][1]), (pairs[-1][0], pairs[-2][1])
    rows = [", ".join(f"{v:.5g}, {c:.5g}" for v, c in pairs[k:k + 8]) for k in range(0, len(pairs), 8)]
    return ["* Coss(v): puntos de la hoja del FET" + (", sin la Cgd que ya trae el modelo" if less else ""),
            f"Coss {node} 0 C='pwl(v({node}), " + ",\n+ ".join(rows) + ")'"], "Cjo=0"


def _crss_law(m):
    """(Cgdmin, Cgdmax, a) en pF y 1/V de la Cgd(Vgd) del VDMOS de ngspice.

    Pasa por Crss a 1 V y a coss_vds; de esa familia toma la que mejor da el Cgdmax que sale de la
    pendiente de la carga de compuerta por encima de la meseta."""
    want = max(1e3 * charge_slope(m) - (m.ciss - m.crss), m.crss0)
    best = None
    for k in range(200):
        a = .001 * 10 ** (k / 40)
        g1, g2 = (PI / 2 - math.atan(a * v) for v in (1.0, m.coss_vds))
        s = (m.crss0 - m.crss) / (g1 - g2)
        low = m.crss - s * g2
        if low <= 0:
            continue
        top = low + s * (1 + PI / 2)
        if best is None or abs(math.log(top / want)) < best[0]:
            best = (abs(math.log(top / want)), low, top, a)
    if best is None:                             # caída más rápida que la de esta ley: solo pasa por 1 V
        a, low = 1.0, .1 * m.crss
        return low, low + (m.crss0 - low) / (PI / 4) * (1 + PI / 2), a
    return best[1:]


def vdmos_model(d):
    """Línea .model VDMOS de los n FET del diseño, a TJ_DESIGN, con los datos de gate_spec().

    Kp reparte un cuarto de Ron al canal. El modelo solo trae Cgs y Cgd: el resto de Coss va aparte, con la misma
    tabla del solver, porque la ley de juntura del diodo no sigue la curva sobre el último punto de la hoja."""
    ron, g = d["ron"], gate_spec(FETS[d["fet"]], d["n"], d["ron"], d["vgs"], d["rg"] + d["rdrv"])
    low, top, a = g["cgd"]
    return (f".model FET VDMOS(Rg=0 Vto={g['vth']:g} Kp={g['kp']:.5g} Lambda=0.003 "
            f"Rd={.67 * ron:.5g} Rs={.08 * ron:.5g} Rb={.1 * ron:.5g} Cgdmax={top:.5g} "
            f"Cgdmin={low:.5g} a={a:.4g} Cgs={g['cgs']:.5g} Cjo=1e-15 Is=1e-12 N=1.1 TT=1e-9)")


def netlist(d, realistic=False, poles=None, vdmos=False):
    """Netlist SPICE con el mismo modelo del solver: Coss(v), rampa de caída tf, diodo de
    cuerpo y pérdidas.

    Con vdmos=True el interruptor es un FET VDMOS con compuerta y driver, sin rampa impuesta: sirve
    para comprobar el tiempo de caída supuesto. Lanza DesignError("no_vdmos") si faltan datos del FET.

    Con realistic=True lleva el LPF y corresponde a lo que muestra el informe; agrega .four.
    Sin él la etapa termina en RL: sirve para comparar con una medición sin filtro, y no
    cumple exactamente ZVS ni Po porque los valores se ajustan con el LPF puesto.
    Lanza DesignError("ftf_netlist") si la rampa de caída no entra en el semiperíodo."""
    if d.get("ftf_bad"):
        raise DesignError("ftf_netlist")
    if vdmos and not FETS[d["fet"]].has_vdmos:
        raise DesignError("no_vdmos")
    T = 1 / d["f"]
    t0, t1 = 280 * T, 300 * T
    rl, vcc, w = d["rl"], d["vcc"], 2 * PI * d["f"]
    out = "x" if realistic else "o"
    load = "lp" if realistic else "o"
    # condiciones iniciales: el estado al cierre que da el solver (arranca en régimen)
    x = d["x0"] if d["sim"] else [vcc] + [0.0] * 20
    ic = lambda k: f" IC={x[k]:.6g}" if k < len(x) else ""
    tr_, edge = 1e-9, T * 1e-4
    net = [f"RL2s a a2 {w * d['L2'] / d['qu'] + 1 / (w * d['C2'] * d['qc']):.6g}"]
    if d["lm"] > 1e-10:
        node = load if d["up"] else "b"
        net += [f"L2 a2 b {d['L2']:.6g}{ic(2)}", f"RLms b bm {w * d['lm'] / d['qum']:.6g}",
                f"Lm bm {load} {d['lm']:.6g}{ic(2 if d['up'] else 4)}",
                f"Cm {node} 0 {d['cm']:.6g}{ic(3)}", f"RCm {node} 0 {d['qc'] / (w * d['cm']):.6g}"]
    else:
        net += [f"L2 a2 {load} {d['L2']:.6g}{ic(2)}"]
    if realistic:
        elements = d["lpf"][1] if not poles or poles == d["poles"] else lpf_data(d, poles, d["core"])[1]
        node = load
        state = 4 if d["lm"] > 1e-10 else 2      # posición en x0 de la primera corriente del LPF
        for k, el in enumerate(elements, 1):
            if el[0] == "L":
                nxt = out if k == len(elements) else f"f{k}"
                net += [f"RF{k} {node} {nxt}r {w * el[1] / d['quf']:.6g}",
                        f"LF{k} {nxt}r {nxt} {el[1]:.6g}{ic(state + k - 1)}"]
                node = nxt
            else:
                net += [f"CF{k} {node} 0 {el[1]:.6g}{ic(state + k - 1)}",
                        f"RCF{k} {node} 0 {d['qc'] / (w * el[1]):.6g}"]
    node = out
    # con inductancia de terminales, el chip queda en di y la red en d
    die = "di" if d["ld"] else "d"
    leads = [f"Ld d di {d['ld']:.6g}", "RLd d di 200"] if d["ld"] else []
    isw = "i(Ld)" if d["ld"] else f"i(L1)+(v(vdd)-v(d))/{d['rp']:.6g}-i(L2)"
    # rampa de apagado: la corriente del interruptor se memoriza al abrir y cae a cero en tf
    ramp = [
        f"Bsen sen 0 V={isw}",
        "Shold sen hold g 0 SWH",
        ".model SWH SW(Ron=1 Roff=1e12 Vt=2.5)",
        "Chold hold 0 10p",
        f"Vramp ramp 0 PULSE(0 1 {T / 2:.9g} {edge:.3g} {d['tf']:.6g} {edge:.3g} {T:.9g})",
        f"Boff {die} 0 I=v(hold)*v(ramp)"] if d["ioff"] > 0 else []
    if vdmos:
        m, lead = FETS[d["fet"]], T * .005
        cgd = nlsolver.cgd_law(*gate_spec(m, d["n"], d["ron"], d["vgs"], 1.0)["cgd"])
        device = [
            f"* {d['n']} x {d['fet']} con driver {d['tf_driver']}; la inductancia de source es la de la hoja",
            f"M1 {die} g s FET", f"Ls s 0 {max(m.ls_nh, 1.0) * 1e-9 / d['n']:.6g}", vdmos_model(d),
            *_coss_lines(d, die, lambda v: cgd(-v))[0],
            f"Vg gd 0 PULSE({d['vgs']:g} 0 {T / 2 - lead:.9g} {lead:.4g} {lead:.4g} {T / 2 - lead:.9g} {T:.9g})",
            f"Rg gd g {d['rg'] + d['rdrv']:.5g}"]
        ramp = []
    else:
        coss, junction = _coss_lines(d, die)
        device = [
            f"S1 {die} 0 g 0 SW",
            f".model SW SW(Ron={d['ron']:.6g} Roff=1Meg Vt=2.5)",
            f"Dbody 0 {die} DBODY",
            f".model DBODY D(Is=1e-12 N=1.1 Rs=0.01 {junction})",
            *coss,
            # cerrado en t = 0; el cruce de Vt cae exactamente en múltiplos de T/2
            f"Vg g 0 PULSE(5 0 {T / 2 - tr_ / 2:.9g} 1n 1n {T / 2 - tr_:.9g} {T:.9g})"]
    lines = [
        f"* Clase E {d['f'] / 1e6:g} MHz" + (" (etapa + LPF)" if realistic else " (etapa sobre RL)"),
        f"Vdd vdd 0 {vcc:g}",
        f"L1 vdd d {d['L1']:.6g}{ic(1)}",
        f"RpL1 vdd d {d['rp']:.6g}",
        *leads,
        *device,
        *ramp,
        f"C1 d 0 {max(d['C1m'], 1e-15):.6g}",
        *(["* capacidad de montaje: aleta, pista y driver", f"Cmnt d 0 {d['cs']:.6g}"] if d["cs"] else []),
        f"C2 d a {d['C2']:.6g}{ic(0)}",
        "* red de salida",
        *net,
        f"RL {node} 0 {rl:g}",
        ".options reltol=1e-4 abstol=1e-12",
        f".tran {T / 500:.6g} {300 * T:.9g} {280 * T:.9g} {T / 500:.6g} UIC",
        f".meas tran pload AVG par('v({node})*v({node})/{rl:g}') FROM={t0:.9g} TO={t1:.9g}",
        f".meas tran pdc AVG par('-i(Vdd)*{vcc:g}') FROM={t0:.9g} TO={t1:.9g}",
        f".meas tran vdpk MAX v({die}) FROM={t0:.9g} TO={t1:.9g}",
        "* si vdpk_a y vdpk_b difieren más de 1 %, el régimen no es periódico: el diseño no es estable",
        f".meas tran vdpk_a MAX v({die}) FROM={t1 - 2 * T:.9g} TO={t1 - T:.9g}",
        f".meas tran vdpk_b MAX v({die}) FROM={t1 - T:.9g} TO={t1:.9g}",
        f".meas tran vdmin MIN v({die}) FROM={t0:.9g} TO={t1:.9g}",
        f".meas tran vdon FIND v({die}) AT={t1 - 1e-10:.12g}",
        *([f".four {d['f']:.9g} v({node})"] if realistic else []),
        ".end",
    ]
    return "\n".join(lines) + "\n"


# campos de la pestaña Configuración, por sección
CONFIG_GROUPS = {
    "stage": ("f", "fmin", "fmax", "vcc", "po", "ql", "rl", "fet", "n", "tf", "vgs", "feed", "fpulse"),
    "parts": ("core", "poles", "qu", "qum", "quf", "qc", "qoss", "cs", "ld", "xl1", "tim", "rthcs"),
    "eer": ("mode", "vmin", "bw", "brf", "imd", "fsw", "buck", "vdr"),
}
FIELDS = tuple(k for keys in CONFIG_GROUPS.values() for k in keys)
FIELD_DEFAULTS = {
    "f": "7.1", "vcc": "13.8", "po": "5", "ql": "5", "fet": "IRF510", "n": "1", "tf": "0", "feed": "Auto",
    "qu": "180", "qum": "0", "quf": "0", "qc": "1000", "qoss": "200", "rl": "50", "core": "T50-2", "poles": "7", "mode": "SSB",
    "vmin": "1", "bw": "3000", "brf": "3000", "imd": "-40", "fsw": "200", "buck": "Auto", "vdr": "12",
    "fmin": "0", "fmax": "0", "fpulse": "Driver", "ld": "0", "cs": "0", "xl1": "0", "vgs": "10", "tim": "Mica", "rthcs": "0",
}
PULSE_BASE, PULSE_MAX = "Driver", "Máxima"      # límite de pulso de los drivers de la base, o quitarlo
FIELD_OPTIONS = {"fet": [k for k, m in FETS.items() if m.selectable], "core": list(CORES), "poles": ["5", "7"],
                 "feed": ["Auto", "RFC"], "tim": list(TIM_OPTIONS), "mode": ["SSB", "AM", "Digital"],
                 "buck": ["Auto"] + list(BUCK), "fpulse": [PULSE_BASE, PULSE_MAX]}
FRANGE_FIELDS = ("f", "vcc", "po", "ql", "fet", "n", "tf", "vgs", "cs", "feed", "fpulse")    # datos de freq_range()
LIMIT_FIELDS = FRANGE_FIELDS + ("tim", "rthcs")                                    # datos de fet_limits()
# bandas de radioaficionados: nombre → (inicio, fin) en MHz, plan de bandas de Argentina (ENACOM, CABFRA 2016)
HAM_BANDS = {"160 m": (1.8, 2.0), "80 m": (3.5, 4.0), "60 m": (5.3515, 5.3665), "40 m": (7.0, 7.3), "30 m": (10.1, 10.15),
             "20 m": (14.0, 14.35), "17 m": (18.068, 18.168), "15 m": (21.0, 21.45), "12 m": (24.89, 24.99),
             "10 m": (28.0, 29.7), "6 m": (50.0, 54.0), "2 m": (144.0, 148.0), "1.25 m": (220.0, 225.0), "70 cm": (430.0, 440.0)}
STATE_COLORS = {"over": "#d1242f", "tight": "#9a6700", "ok": "#1a7f37"}


def band_fields(name):
    """Textos de los campos f, fmin y fmax para una banda de HAM_BANDS; f es el centro."""
    lo, hi = HAM_BANDS[name]
    return {k: f"{x:.7g}" for k, x in (("f", (lo + hi) / 2), ("fmin", lo), ("fmax", hi))}


RESULT_TABS = ("design", "components", "lpf", "waveforms", "eer", "build")
TAB_NAMES = ("theory", "config") + RESULT_TABS


SCALES = (80, 90, 100, 125, 150, 175, 200, 250, 300)     # % de escala de la interfaz
MIN_HEIGHT = 420                                         # alto útil mínimo de la ventana a escala 100 %


def fitting_scales(limit):
    """Escalas (%) que no superan limit; si ninguna entra, la menor."""
    return [k for k in SCALES if k <= limit] or [SCALES[0]]


class NotNumberError(ValueError):
    def __init__(self, field):
        super().__init__("not_number")
        self.field = field


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.i18n = I18N(DEFAULT_LANG)
        self.d, self.s = None, 1.0
        self.frange_label = self.limit_label = self.fet_menu = None
        self.band_buttons = {}

        # --- tipografía Orbitron, embebida y cargada en tiempo de ejecución ---
        family = font_loader.resolve_family(self)
        self.font_normal = ctk.CTkFont(family=family, size=13)
        self.font_bold = ctk.CTkFont(family=family, size=16, weight="bold")
        self.font_mono = ctk.CTkFont(family=font_loader.resolve_mono(self), size=13)  # reportes alineados
        self._apply_tk_default_fonts(family)

        self.tooltip = help_icon.Tooltip(self, family)
        self.help_font = ctk.CTkFont(family=help_icon.MARK_FONT, size=13, weight="bold")
        self.help_icons = {}

        top = self.top = ctk.CTkFrame(self, height=40)
        top.pack(side="top", fill="x", padx=8, pady=(8, 0))
        self.title_label = ctk.CTkLabel(top, text="", font=self.font_bold)
        self.title_label.pack(side="left", padx=10)

        # las pantallas de 2000 px de alto o más arrancan en 175 % si el sistema no aplica su propia escala
        dpi = ctk.ScalingTracker.get_window_scaling(self)
        start = "175%" if self.winfo_screenheight() >= 2000 and dpi <= 1 else "100%"
        self.scale_var = tk.StringVar(value=start)
        self.scale_menu = ctk.CTkOptionMenu(top, width=90, variable=self.scale_var, command=self.set_scale,
                                            font=self.font_normal, dropdown_font=self.font_normal,
                                            values=[f"{k}%" for k in SCALES])
        self.scale_menu.pack(side="right", padx=8, pady=6)
        self.scale_label = ctk.CTkLabel(top, text="", font=self.font_normal)
        self.scale_label.pack(side="right")

        self._lang_by_name = {LANGUAGES[c]: c for c in LANGUAGES}
        self.lang_var = tk.StringVar(value=LANGUAGES[DEFAULT_LANG])
        ctk.CTkOptionMenu(top, width=120, variable=self.lang_var, command=self.on_language_change,
                          font=self.font_normal, dropdown_font=self.font_normal,
                          values=list(self._lang_by_name)).pack(side="right", padx=8, pady=6)
        self.lang_label = ctk.CTkLabel(top, text="", font=self.font_normal)
        self.lang_label.pack(side="right")

        self.v = {key: tk.StringVar(value=FIELD_DEFAULTS[key]) for key in FIELDS}
        for key in LIMIT_FIELDS:
            self.v[key].trace_add("write", lambda *_: self.update_frange())
        for key in ("f", "fmin", "fmax"):
            self.v[key].trace_add("write", lambda *_: self.update_bands())
        self.tabs_container = ctk.CTkFrame(self, fg_color="transparent")
        self.tabs_container.pack(side="top", fill="both", expand=True, padx=8, pady=8)
        self.tabview = None
        self.box, self.views, self.sheets, self.texts = {}, {}, {}, {}
        self.cv = None
        self.build_tabs()

        self.refresh_texts()
        # tamaño al que vuelve la ventana si se la restaura
        self.geometry(f"{int(.8 * self.winfo_screenwidth() / dpi)}x{int(.8 * self.winfo_screenheight() / dpi)}")
        self._settle()
        self.set_scale(start)
        self.calc()
        self.after(100, self.maximize)       # el gestor de ventanas puede ignorar pedidos previos a mainloop()

    # ------------------------------------------------------------------
    # Ventana
    # ------------------------------------------------------------------
    def maximize(self):
        """Maximiza en la pantalla donde está la ventana; sin gestor de ventanas ocupa la pantalla."""
        try:
            self.state("zoomed")             # Windows y macOS
        except tk.TclError:
            try:
                self.attributes("-zoomed", True)
                self._settle()
                if self.attributes("-zoomed"):
                    return
            except tk.TclError:
                pass
            dpi = ctk.ScalingTracker.get_window_scaling(self)
            self.geometry(f"{int(self.winfo_screenwidth() / dpi)}x{int(self.winfo_screenheight() / dpi)}+0+0")

    def _settle(self, quiet=.1, limit=1.0):
        """Procesa eventos hasta que el tamaño de la ventana no cambia durante quiet segundos."""
        size, t0 = None, time.monotonic()
        last = t0
        while time.monotonic() - last < quiet and time.monotonic() - t0 < limit:
            self.update()
            now = (self.winfo_width(), self.winfo_height())
            if now != size:
                size, last = now, time.monotonic()
            time.sleep(.01)

    def _set_scaling(self, *args, **kwargs):
        """Escala sin el cambio de tamaño que hace CTk, que sacaría a la ventana de maximizada."""
        super(ctk.CTk, self)._set_scaling(*args, **kwargs)
        self.after_idle(self.maximize)

    def max_scale(self):
        """Mayor escala (%) con la que la barra superior y las pestañas entran en la ventana."""
        self.update_idletasks()
        margin = 60 * self.s
        need = max(self.top.winfo_reqwidth(), self.tabview._segmented_button.winfo_reqwidth()) + margin
        dpi = ctk.ScalingTracker.get_widget_scaling(self) / self.s
        return 100 * min(self.winfo_width() * self.s / need, self.winfo_height() / (MIN_HEIGHT * dpi))

    def set_scale(self, value):
        """Maximiza y aplica la escala pedida o, si no entra en la pantalla, la mayor que entra."""
        self.tooltip.hide()
        self.maximize()
        self._settle()
        wanted = int(value.rstrip("%"))
        while True:                          # el ancho del texto no es proporcional a la escala: se mide ya aplicada
            wanted = fitting_scales(min(wanted, self.max_scale()))[-1]
            if wanted == round(100 * self.s):
                break
            self.s = wanted / 100
            ctk.set_widget_scaling(self.s)
            self.maximize()
            self._settle()
        self.scale_menu.configure(values=[f"{k}%" for k in fitting_scales(self.max_scale())])
        self.scale_var.set(f"{wanted}%")
        self.arrange_config()
        self.plot()                          # el Canvas de Tk no escala solo

    # ------------------------------------------------------------------
    # Tipografía
    # ------------------------------------------------------------------
    def _apply_tk_default_fonts(self, family):
        import tkinter.font as tkfont
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                     "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
            try:
                tkfont.nametofont(name).configure(family=family)
            except tk.TclError:
                pass

    # ------------------------------------------------------------------
    # Pestañas (se reconstruyen al cambiar de idioma para poder re-etiquetarlas)
    # ------------------------------------------------------------------
    def build_tabs(self):
        current = "theory"
        self.tooltip.hide()
        if self.tabview is not None:
            current = self._tab_keys[self.tabview.get()]
            self.tabview.destroy()
        tabview = ctk.CTkTabview(self.tabs_container, segmented_button_selected_color=None)
        tabview.pack(fill="both", expand=True)
        try:
            tabview._segmented_button.configure(font=self.font_normal)
        except Exception:
            pass
        self.tabview = tabview
        self.box, self.views = {}, {}
        self._tab_keys = {self.i18n.t(f"tab_{key}"): key for key in TAB_NAMES}
        family = self.font_normal.cget("family")
        for name, key in self._tab_keys.items():
            tab = tabview.add(name)
            if key == "config":
                self.build_config(tab)
                continue
            if key != "theory":  # cada sección de resultados empieza con su esquema
                view = self.views[key] = schematics.SchematicView(
                    tab, family, .55 if key == "waveforms" else .64)
                view.pack(side="top", fill="x", pady=(0, 4))
            if key == "waveforms":
                self.cv = tk.Canvas(tab, bg="white", highlightthickness=0)
                self.cv.pack(fill="both", expand=True)
                self.cv.bind("<Configure>", lambda e: self.plot())
            else:
                b = ctk.CTkTextbox(tab, font=self.font_mono, wrap="word")
                b.pack(fill="both", expand=True)
                self.box[key] = b
        tabview.set(self.i18n.t(f"tab_{current}"))

    def build_config(self, tab):
        """Campos por sección en columnas y, siempre visibles debajo, los botones y el resultado."""
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.pack(side="bottom", fill="x", pady=(6, 0))
        self.buttons = {}
        for col, (key, cmd) in enumerate((("btn_calc", self.calc), ("btn_try", self.try_fixes),
                                          ("btn_save_report", self.save_report),
                                          ("btn_export_spice", self.save_spice))):
            b = self.buttons[key] = ctk.CTkButton(bar, text="", command=cmd, font=self.font_normal)
            b.grid(row=0, column=col, sticky="ew", padx=4)
            bar.grid_columnconfigure(col, weight=1, uniform="btn")
        self.status = ctk.CTkLabel(bar, text="", anchor="w", font=self.font_normal)
        self.status.grid(row=1, column=0, columnspan=len(self.buttons), sticky="ew", padx=8, pady=(4, 0))

        area = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        area.pack(side="top", fill="both", expand=True)
        self.group_labels, self.field_labels, self.groups, self._columns = {}, {}, {}, 0
        for group, keys in CONFIG_GROUPS.items():
            title = self.group_labels[group] = ctk.CTkLabel(area, text="", anchor="w", font=self.font_bold)
            title.pack(fill="x", padx=8, pady=(8, 2))
            if group == "stage":
                bands = self.band_frame = ctk.CTkFrame(area, fg_color="transparent")
                bands.pack(fill="x", padx=4, pady=(0, 6))
                self.band_buttons = {name: ctk.CTkButton(bands, text=name, width=66, border_width=1, font=self.font_normal,
                                                         command=lambda name=name: self.pick_band(name)) for name in HAM_BANDS}
            frame = ctk.CTkFrame(area)
            frame.pack(fill="x", padx=4)
            cells = []
            for key in keys:
                cell = ctk.CTkFrame(frame, fg_color="transparent")
                lbl = self.field_labels[key] = ctk.CTkLabel(cell, text="", anchor="w", font=self.font_normal)
                lbl.grid(row=0, column=0, columnspan=2, sticky="ew")
                cell.grid_columnconfigure(0, weight=1)
                opts = FIELD_OPTIONS.get(key)
                if key == "fet":             # cada opción lleva su rango de frecuencias
                    w = self.fet_menu = ctk.CTkOptionMenu(cell, values=opts, command=self.pick_fet,
                                                          font=self.font_normal, dropdown_font=self.font_normal)
                elif opts:
                    w = ctk.CTkOptionMenu(cell, variable=self.v[key], values=opts,
                                          font=self.font_normal, dropdown_font=self.font_normal)
                else:
                    w = ctk.CTkEntry(cell, textvariable=self.v[key], font=self.font_normal)
                    w.bind("<Return>", lambda e: self.calc())
                w.grid(row=1, column=0, sticky="ew")
                icon = self.help_icons[key] = help_icon.HelpIcon(
                    cell, self.tooltip, lambda key=key: self.i18n.t(f"help_{key}"), self.help_font)
                icon.grid(row=1, column=1, padx=(6, 0))
                cells.append(cell)
            self.groups[group] = (frame, cells)
            if group == "stage":
                self.limit_label = ctk.CTkLabel(area, text="", anchor="w", justify="left", font=self.font_normal)
                self.limit_label.pack(fill="x", padx=12, pady=(4, 0))
                self.frange_label = ctk.CTkLabel(area, text="", anchor="w", justify="left", font=self.font_normal)
                self.frange_label.pack(fill="x", padx=12, pady=(4, 0))
        self.update_frange()
        self.update_bands()
        tab.bind("<Configure>", lambda e: self.arrange_config(), add="+")

    def pick_fet(self, label):
        """Elige el FET de una opción del menú: el nombre es la primera palabra."""
        self.v["fet"].set(label.split()[0])

    def pick_band(self, name):
        """Carga la frecuencia central, f mín y f máx de una banda."""
        for key, text in band_fields(name).items():
            self.v[key].set(text)

    def update_bands(self):
        """Resalta el botón de la banda que está cargada en los campos."""
        now = {k: self.v[k].get().strip().replace(",", ".") for k in ("f", "fmin", "fmax")}
        theme = ctk.ThemeManager.theme["CTkButton"]
        for name, button in self.band_buttons.items():
            on = band_fields(name) == now
            button.configure(fg_color=theme["fg_color"] if on else "transparent",
                             text_color=theme["text_color"] if on else ("gray10", "gray90"),
                             hover_color=theme["hover_color"] if on else ("gray75", "gray35"))

    def update_frange(self):
        """Tensión y potencia máximas del FET elegido, y rango práctico de frecuencias de cada FET con los
        datos cargados: en el menú y, para el elegido, debajo."""
        if self.frange_label is None:
            return
        name, t = self.v["fet"].get(), self.i18n.t
        try:
            q = {k: float(self.v[k].get().replace(",", ".")) for k in FRANGE_FIELDS if k not in ("fet", "feed", "fpulse")}
            if min(q["f"], q["vcc"], q["po"], q["n"], q["vgs"]) <= 0 or q["ql"] < QL_MIN or min(q["tf"], q["cs"]) < 0:
                raise ValueError
            ranges = {k: freq_range(k, q["vcc"], q["po"], q["n"], q["ql"], q["tf"], q["vgs"], q["cs"], self.v["feed"].get(),
                                    q["f"] * 1e6, pulse=self.v["fpulse"].get() == PULSE_MAX)
                      for k in FIELD_OPTIONS["fet"]}
            tim = self.v["tim"].get()
            rth = interface_rth(name, tim, float(self.v["rthcs"].get().replace(",", ".") or 0) if tim == "Manual" else 0.0)
            limits = fet_limits(name, q["vcc"], q["f"] * 1e6, q["n"], q["ql"], q["tf"], q["vgs"], q["cs"], self.v["feed"].get(),
                                max(rth, 0.0), po=q["po"])
        except (ValueError, ArithmeticError):
            self.fet_menu.configure(values=FIELD_OPTIONS["fet"])
            self.fet_menu.set(name)
            self.frange_label.configure(text="")
            self.limit_label.configure(text="")
            return
        labels = {k: f"{k}  ·  {range_text(r)} MHz" if r["ok"] else f"{k}  ·  —" for k, r in ranges.items()}
        self.fet_menu.configure(values=list(labels.values()))
        self.fet_menu.set(labels[name])
        r, f = ranges[name], q["f"] * 1e6
        good = r["ok"] and r["lo"] <= f <= r["hi"]
        color = STATE_COLORS["over" if not good else "tight" if f > r["easy"] or r["tight"] else "ok"]
        self.limit_label.configure(text="\n".join(limit_lines(limits, t)), text_color=STATE_COLORS[limit_state(limits, q["po"])])
        self.frange_label.configure(text=f"{name}: " + " ".join(frange_lines(r, f, t)), text_color=color)

    def arrange_config(self):
        """Reparte los campos en tantas columnas iguales como entran en el ancho disponible."""
        cells = [c for _, group in self.groups.values() for c in group]
        width = max(c.winfo_reqwidth() for c in cells) + 24 * self.s
        room = self.tabview.winfo_width() - 70 * self.s
        for label in (self.limit_label, self.frange_label):
            label.configure(wraplength=max(200, int(room / self.s)))
        per_row = max(1, int(room / (max(b.winfo_reqwidth() for b in self.band_buttons.values()) + 8 * self.s)))
        for k, button in enumerate(self.band_buttons.values()):
            button.grid(row=k // per_row, column=k % per_row, padx=4, pady=2)
        columns = max(1, min(int(room / width), max(len(g) for _, g in self.groups.values())))
        if columns == self._columns:
            return
        for frame, group in self.groups.values():
            for col in range(max(columns, self._columns)):
                used = col < columns
                frame.grid_columnconfigure(col, weight=int(used), uniform="field" if used else "")
            for k, cell in enumerate(group):
                cell.grid(row=k // columns, column=k % columns, sticky="ew", padx=8, pady=(2, 8))
        self._columns = columns

    # ------------------------------------------------------------------
    # Idioma
    # ------------------------------------------------------------------
    def on_language_change(self, display_name):
        code = self._lang_by_name.get(display_name, DEFAULT_LANG)
        self.i18n.set_language(code)
        self.build_tabs()
        self.refresh_texts()
        self.calc()
        self.set_scale(self.scale_var.get())     # el ancho de las pestañas depende del idioma

    def refresh_texts(self):
        t = self.i18n.t
        self.title(t("app_title"))
        self.title_label.configure(text=t("app_title"))
        self.scale_label.configure(text=t("scale_label"))
        self.lang_label.configure(text=t("lang_label"))
        for group, lbl in self.group_labels.items():
            lbl.configure(text=t(f"cfg_{group}"))
        for key in FIELDS:
            self.field_labels[key].configure(text=t(f"field_{key}"))
        for key, button in self.buttons.items():
            button.configure(text=t(key))
        if "theory" in self.box:
            self.put("theory", t("theory_text"))

    # ------------------------------------------------------------------
    def put(self, name, text):
        b = self.box[name]
        b.configure(state="normal")
        b.delete("1.0", "end")
        b.insert("1.0", text)
        b.configure(state="disabled")

    def calc(self):
        """Calcula y muestra todo; el cursor de espera cubre los segundos que puede tardar."""
        self.configure(cursor="watch")
        self.status.configure(text="")
        self.update_idletasks()
        try:
            return self._calc()
        finally:
            self.configure(cursor="")

    def _calc(self):
        t = self.i18n.t
        try:
            def g(k):
                try:
                    return float(self.v[k].get().replace(",", "."))
                except ValueError:
                    raise NotNumberError(k)
            core = self.v["core"].get()
            poles = int(self.v["poles"].get())
            d = design(g("f") * 1e6, g("vcc"), g("po"), g("ql"), self.v["fet"].get(), g("n"), g("qu"), g("rl"), core,
                       poles, g("tf"), g("qum"), g("quf"), g("qc"), self.v["feed"].get(), g("fmin") * 1e6, g("fmax") * 1e6, g("ld"),
                       g("cs"), g("xl1"), g("vgs"), self.v["tim"].get(), g("rthcs"), g("qoss"),
                       self.v["fpulse"].get() == PULSE_MAX)
            if not (0 < g("vmin") < d["vcc"]) or min(g("bw"), g("brf"), g("fsw")) <= 0 or g("imd") >= 0:
                raise DesignError("eer_data")
            if not 6 <= g("vdr") <= 20:
                raise DesignError("vdr")
            eer = (self.v["mode"].get(), self.v["buck"].get(), g("vdr"))
            texts = {
                "design": t_design(d, t),
                "components": t_parts(d, core, t),
                "lpf": t_lpf(d, poles, t, core),
                "eer": t_eer(d, eer[0], g("vmin"), g("bw"), g("brf"), g("imd"), g("fsw") * 1e3, t, *eer[1:]),
                "build": t_build(d, core, t),
            }
            sheets = build_sheets(d, core, poles, g("vmin"), g("bw"), g("brf"),
                                  g("imd"), g("fsw") * 1e3, t, *eer)
        except NotNumberError as e:
            messagebox.showerror(t("err_title"), t("err_not_number", field=t(f"field_{e.field}")))
            return False
        except DesignError as e:
            messagebox.showerror(t("err_title"), t(f"err_{e.key}"))
            return False
        except (ValueError, ArithmeticError, OverflowError) as e:
            messagebox.showerror(t("err_title"), t("err_internal", detail=repr(e)))
            return False
        self.d, self.sheets, self.texts = d, sheets, texts
        for k, view in self.views.items():
            view.show(sheets[k])
        for k, txt in texts.items():
            self.put(k, txt)
        n = len(d["checks"])
        vpk = "—" if d["ftf_bad"] else f"{d['vpk']:.0f}"
        self.status.configure(text=t("calc_status", po=f"{d['po']:g}", vpk=vpk, n=n),
                              text_color="#d1242f" if n else "#1a7f37")
        self.plot()
        return True

    def plot(self):
        c, d = self.cv, self.d
        if c is None:
            return
        c.delete("all")
        if not d:
            return
        t = self.i18n.t
        W, H = c.winfo_width(), c.winfo_height()
        z = self.s
        if _no_waveforms(d):
            c.create_text(W / 2, H / 2, text=t("no_model", ftf=f"{d['f'] * d['tf']:.2f}"), width=W - 40 * z,
                          fill="#d1242f", font=(self.font_normal.cget("family"), -round(14 * z)))
            return
        v, i = waveforms(d)
        sim = bool(d.get("wave"))
        names = (t("plot_vds_sim" if sim else "plot_vds", v=d['vpk']),
                 t("plot_current_sim" if sim else "plot_current", i=d['ipk']))
        for row, (data, color, name) in enumerate(((v, "#1f6feb", names[0]), (i, "#d1242f", names[1]))):
            base, top = (row + 1) * H / 2 - 25 * z, max(data) or 1
            pts = [p for k2, y in enumerate(data)
                   for p in (30 * z + k2 * (W - 50 * z) / 720, base - y / top * (H / 2 - 60 * z))]
            c.create_line(30 * z, base, W - 20 * z, base, fill="#999", width=z)
            c.create_line(*pts, fill=color, width=2 * z)
            c.create_text(40 * z, row * H / 2 + 18 * z, text=name, anchor="w", fill=color,
                          font=(self.font_normal.cget("family"), -round(14 * z)))  # tamaño negativo = píxeles

    def save(self, ext, text, title=None):
        path = filedialog.asksaveasfilename(defaultextension=ext, initialfile="clase_e" + ext, title=title)
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)

    def save_report(self):
        if not self.calc():
            return
        t = self.i18n.t
        path = filedialog.asksaveasfilename(
            title=t("save_dialog_report_title"), defaultextension=".html", initialfile="clase_e.html",
            filetypes=[("HTML", "*.html"), ("TXT", "*.txt")])
        if not path:
            return
        if path.lower().endswith(".txt"):  # solo texto, sin esquemas
            content = "\n\n".join(f"===== {t('tab_' + k)} =====\n{b.get('1.0', 'end').strip()}"
                                  for k, b in self.box.items())
        else:
            content = html_report(self.d, self.sheets, self.texts, t, self.i18n.lang)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)

    def save_spice(self):
        if not self.calc():
            return
        t = self.i18n.t
        try:
            full, stage = netlist(self.d, True, int(self.v["poles"].get())), netlist(self.d)
        except DesignError as e:
            key = f"err_{e.key}"
            messagebox.showerror(t("err_title"), t(key))
            return
        title = t("save_dialog_spice_title")
        self.save(".cir", full, title=title + " — LPF")
        self.save("_RL.cir", stage, title=title + " — RL")
        if FETS[self.d["fet"]].has_vdmos:
            self.save("_VDMOS.cir", netlist(self.d, True, int(self.v["poles"].get()), True), title=title + " — VDMOS")

    def try_fixes(self):
        """Recalcula cada solución propuesta y agrega el resultado a la pestaña Diseño."""
        if not self.calc():
            return
        t = self.i18n.t

        def progress(k, total):
            self.status.configure(text=t("try_progress", k=k, total=total))
            self.update()

        self.configure(cursor="watch")
        for b in self.buttons.values():
            b.configure(state="disabled")
        try:
            lines = try_solutions(self.d, t, progress)
        finally:
            self.configure(cursor="")
            for b in self.buttons.values():
                b.configure(state="normal")
        self.texts["design"] += "\n\n" + "\n".join(lines) + "\n"
        self.put("design", self.texts["design"])
        self.status.configure(text=t("try_done"))
        self.tabview.set(t("tab_design"))
        self.box["design"].see("end")


if __name__ == "__main__":
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    App().mainloop()
