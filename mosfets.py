#!/usr/bin/env python3
"""mosfets.py — Base de datos de MOSFETs y drivers (mosfets.toml).

Cada bloque [mosfet.NOMBRE] de mosfets.toml se convierte en un Mosfet. Los
campos desconocidos y los valores inválidos hacen fallar la carga con un mensaje
que nombra el MOSFET y el campo, para que las erratas no pasen en silencio.
Si faltan Qg, tf, RthJC o RthJA se usan estimaciones y se marcan en `estimated`.
Los campos que el fabricante no especifica se listan en `derived` (valor deducido de la hoja).
Los bloques [buck.NOMBRE] (Q2 y Q3 del modulador EER) y [driver.NOMBRE] (excitación de
compuerta) se validan igual y se entregan como diccionarios.
"""
import math
import os
import sys
from dataclasses import dataclass, field

from nlsolver import coss_table, fit_junction

try:
    import tomllib as _toml          # Python 3.11+
except ModuleNotFoundError:           # Python 3.8–3.10: pip install tomli
    try:
        import tomli as _toml
    except ModuleNotFoundError:
        _toml = None

BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PATH = os.path.join(BASE_DIR, "mosfets.toml")

# Estimaciones cuando la base no trae el dato (se avisan en el diseño):
QG_PER_CISS_NC_PER_PF = 0.07   # Qg ≈ 0,07 nC/pF · Ciss (de los FET con datos completos)
TF_DEFAULT_NS = 25.0           # caída de corriente típica de los FET de la lista
MOUNT_BY_PACKAGE = {"TO-92": "air", "PW-Mold": "pcb", "SOT-23": "pcb"}   # el resto lleva disipador
RTHJA_DEFAULT = {"air": 200.0, "pcb": 125.0, "heatsink": 62.0}           # °C/W sin disipador
VGS_MAX = 20.0                 # V: límite de compuerta habitual en FET de conmutación
COSS_VJ, COSS_M = .7, .5       # Coss(v) = Cj0/(1 + v/Vj)^m si la base no da la curva

REQUIRED = ("vdss_v", "id_a", "coss_pf")
NUMERIC = ("vdss_v", "id_a", "ipm_a", "rds_on_ohm", "ciss_pf", "coss_pf", "pd_w", "ft_mhz",
           "tj_max_c", "coss_scale", "rds_t_exp", "qg_nc", "tf_ns", "rthjc_c_w",
           "id100_a", "coss_vds_v", "rthja_c_w", "coss_vj_v", "coss_m", "rg_ohm", "vgs_max_v",
           "qgd_nc", "qgs_nc", "gfs_s", "vth_v", "ciss0_pf", "crss_pf", "crss0_pf", "ls_nh", "rg_test_ohm")
TEXT = ("package", "p_rf_typ", "rf_range", "notes", "vgs_th_v", "device_type", "source", "mount", "tab")
COSS_MISMATCH = .1            # diferencia entre la curva de Coss y la tabla que se informa
MOUNTS = ("heatsink", "air", "pcb")
TABS = ("drain", "source")    # terminal unido a la aleta o brida
KNOWN = set(REQUIRED) | set(NUMERIC) | set(TEXT) | {"obsolete", "coss_points", "derived"}
# Campos que usa el cálculo; con mount = "heatsink" se suma rthjc_c_w:
CALC_FIELDS = ("vdss_v", "id_a", "ipm_a", "id100_a", "rds_on_ohm", "rds_t_exp", "coss_pf", "coss_vds_v", "coss_points",
               "qg_nc", "qgd_nc", "tf_ns", "rg_ohm", "gfs_s", "vth_v", "ciss0_pf", "ls_nh", "vgs_max_v", "tj_max_c", "rthja_c_w")
# Datos informativos (no los usa el cálculo, se muestran o se guardan tal cual):
INFO_KEYS = ("package", "ciss_pf", "pd_w", "ft_mhz", "p_rf_typ", "rf_range", "tj_max_c",
             "vgs_th_v", "device_type", "coss_scale", "rds_t_exp", "rg_test_ohm", "source", "notes")


class MosfetDataError(ValueError):
    """Error en mosfets.toml; el mensaje nombra el MOSFET y el campo."""


@dataclass
class Mosfet:
    name: str
    vdss: float                     # V
    id_a: float                     # A continua
    ipm_a: float                    # A pulsada (si falta: id_a)
    rds_on: float                   # Ω a 25 °C (None: no se puede elegir)
    coss: float                     # pF (Coss usado para C1 = C1 total − Coss)
    qg_nc: float
    tf_s: float
    rthjc: float                    # °C/W
    obsolete: bool = False
    estimated: tuple = ()           # campos estimados por falta de dato
    id100_a: float = 0.0            # A continua a Tc = 100 °C (si falta: 0,7·id_a)
    rds_t_exp: float = 2.3
    coss_vds: float = 25.0          # Vds a la que se especifica coss
    coss_vj: float = COSS_VJ        # V, ley de juntura de Coss
    coss_m: float = COSS_M
    coss_curve: bool = False        # True si Coss(v) sale de la curva de la hoja
    coss_points: tuple = ()         # puntos (V, pF) de esa curva
    coss_table: float = 0.0         # pF de la tabla de la hoja si contradice a la curva; 0 si coinciden
    coss_fig: float = 0.0           # pF que da la curva a coss_vds (sin curva: coss)
    rg_ohm: float = 0.0             # Ω, resistencia interna de compuerta máxima (0: sin dato)
    vgs_max: float = VGS_MAX        # V, límite positivo de VGS
    # excitación y modelo SPICE; 0: la base no trae el dato
    qgd_nc: float = 0.0             # carga de Miller
    qgs_nc: float = 0.0
    gfs: float = 0.0                # S
    vth: float = 0.0                # V, umbral típico
    ciss0: float = 0.0              # pF a Vds = 1 V
    ciss: float = 0.0               # pF a coss_vds
    crss0: float = 0.0              # pF a Vds = 1 V
    crss: float = 0.0               # pF a coss_vds
    ls_nh: float = 0.0              # nH, inductancia de source
    derived: tuple = ()             # campos que la hoja no especifica (valor deducido)
    mount: str = "heatsink"         # heatsink, air (TO-92) o pcb (SMD)
    rthja: float = 62.0             # °C/W sin disipador
    tab: str = "drain"              # terminal de la aleta: drain o source (se atornilla a masa sin aislante)
    pd_w: float = 0.0
    tj_max: float = 150.0
    info: dict = field(default_factory=dict)

    @property
    def selectable(self):
        return self.rds_on is not None

    @property
    def has_drive(self):
        """True si están los datos para estimar la caída de corriente con un driver."""
        return min(self.rg_ohm, self.gfs, self.vth, self.ciss0) > 0

    @property
    def has_vdmos(self):
        """True si están los datos para el modelo VDMOS de SPICE."""
        return self.has_drive and bool(self.coss_points) and \
            min(self.qgs_nc, self.qgd_nc, self.ciss, self.crss, self.crss0) > 0


def _num(name, key, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MosfetDataError(f"[mosfet.{name}] «{key}» debe ser un número")
    if value < 0:
        raise MosfetDataError(f"[mosfet.{name}] «{key}» no puede ser negativo")
    return float(value)


def _points(name, raw):
    """Valida coss_points: tres o más pares [Vds en V, Coss en pF] de la curva de la hoja."""
    ok = isinstance(raw, list) and len(raw) >= 3 and all(
        isinstance(q, list) and len(q) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in q)
        and q[0] >= 0 and q[1] > 0 for q in raw)
    if not ok:
        raise MosfetDataError(f"[mosfet.{name}] «coss_points» debe tener al menos 3 pares [V, pF]")
    return [(float(a), float(b)) for a, b in raw]


def _mount(raw):
    package = raw.get("package", "")
    return raw.get("mount") or next((v for k, v in MOUNT_BY_PACKAGE.items() if package.startswith(k)), "heatsink")


def missing_fields(raw):
    """Campos del cálculo que no trae un bloque [mosfet.NOMBRE] leído de mosfets.toml."""
    fields = CALC_FIELDS + (("rthjc_c_w",) if _mount(raw) == "heatsink" else ())
    return tuple(k for k in fields if k not in raw)


def _build(name, raw):
    if not isinstance(raw, dict):
        raise MosfetDataError(f"[mosfet.{name}] debe ser una tabla")
    unknown = sorted(set(raw) - KNOWN)
    if unknown:
        raise MosfetDataError(f"[mosfet.{name}] claves desconocidas: {', '.join(unknown)}")
    for key in REQUIRED:
        if key not in raw:
            raise MosfetDataError(f"[mosfet.{name}] falta «{key}»")
    for key in NUMERIC:
        if key in raw:
            _num(name, key, raw[key])
    for key in TEXT:
        if key in raw and not isinstance(raw[key], str):
            raise MosfetDataError(f"[mosfet.{name}] «{key}» debe ser texto")
    if raw["vdss_v"] <= 0 or raw["id_a"] <= 0 or raw["coss_pf"] <= 0:
        raise MosfetDataError(f"[mosfet.{name}] vdss_v, id_a y coss_pf deben ser > 0")
    if "rds_on_ohm" in raw and raw["rds_on_ohm"] <= 0:
        raise MosfetDataError(f"[mosfet.{name}] rds_on_ohm debe ser > 0")
    if "vgs_max_v" in raw and raw["vgs_max_v"] <= 0:
        raise MosfetDataError(f"[mosfet.{name}] vgs_max_v debe ser > 0")
    if raw.get("qgd_nc", 0) > raw.get("qg_nc", math.inf):
        raise MosfetDataError(f"[mosfet.{name}] qgd_nc no puede superar a qg_nc")
    derived = raw.get("derived", [])
    if not isinstance(derived, list) or any(k not in raw or k not in NUMERIC for k in derived):
        raise MosfetDataError(f"[mosfet.{name}] «derived» debe ser una lista de campos numéricos presentes en el bloque")

    estimated = []
    ciss = raw.get("ciss_pf")
    if "qg_nc" in raw:
        qg = float(raw["qg_nc"])
    elif ciss:
        qg = QG_PER_CISS_NC_PER_PF * float(ciss)
        estimated.append("qg_nc")
    else:
        raise MosfetDataError(f"[mosfet.{name}] falta «qg_nc» (o «ciss_pf» para estimarlo)")
    if "tf_ns" in raw:
        tf = float(raw["tf_ns"])
    else:
        tf = TF_DEFAULT_NS
        estimated.append("tf_ns")
    tj_max = float(raw.get("tj_max_c", 150))
    mount = _mount(raw)
    if mount not in MOUNTS:
        raise MosfetDataError(f"[mosfet.{name}] «mount» debe ser uno de: {', '.join(MOUNTS)}")
    tab = raw.get("tab", "drain")
    if tab not in TABS:
        raise MosfetDataError(f"[mosfet.{name}] «tab» debe ser uno de: {', '.join(TABS)}")
    if "rthja_c_w" in raw:
        rthja = float(raw["rthja_c_w"])
    else:
        rthja = RTHJA_DEFAULT[mount]
        if mount != "heatsink":
            estimated.append("rthja_c_w")
    if "rthjc_c_w" in raw:
        rthjc = float(raw["rthjc_c_w"])
    elif mount != "heatsink":
        rthjc = 0.0                  # sin disipador el cálculo usa RthJA
    elif raw.get("pd_w"):
        # P_D referida a la cápsula: de Tc = 25 °C a Tj máx
        rthjc = (tj_max - 25) / float(raw["pd_w"])
        estimated.append("rthjc_c_w")
    else:
        raise MosfetDataError(f"[mosfet.{name}] falta «rthjc_c_w» (o «pd_w» para estimarlo)")

    coss, coss_vds = float(raw["coss_pf"]), float(raw.get("coss_vds_v", 25.0))
    vj, mj = float(raw.get("coss_vj_v", COSS_VJ)), float(raw.get("coss_m", COSS_M))
    if not (vj > 0 and 0 <= mj < 1):
        raise MosfetDataError(f"[mosfet.{name}] debe cumplirse coss_vj_v > 0 y 0 ≤ coss_m < 1")
    points = ()
    if "coss_points" in raw:
        points = tuple(sorted(_points(name, raw["coss_points"])))
        cj0, vj, mj = fit_junction(points)
        coss = cj0 / (1 + coss_vds / vj) ** mj
    table = float(raw["coss_pf"])
    # la tabla se compara con los puntos leídos de la figura, no con la ley ajustada
    fig = coss_table(points, True, cj0, vj, mj)(coss_vds) if points else coss

    return Mosfet(
        name=name,
        vdss=float(raw["vdss_v"]),
        id_a=float(raw["id_a"]),
        ipm_a=float(raw.get("ipm_a", raw["id_a"])),
        rds_on=float(raw["rds_on_ohm"]) if "rds_on_ohm" in raw else None,
        coss=coss,
        qg_nc=qg,
        tf_s=tf * 1e-9,
        rthjc=rthjc,
        obsolete=bool(raw.get("obsolete", False)),
        estimated=tuple(estimated),
        id100_a=float(raw.get("id100_a", .7 * raw["id_a"])),
        rds_t_exp=float(raw.get("rds_t_exp", 2.3)),
        coss_vds=coss_vds,
        coss_vj=vj,
        coss_m=mj,
        coss_curve="coss_points" in raw,
        coss_points=points,
        coss_table=table if abs(fig / table - 1) > COSS_MISMATCH else 0.0,
        coss_fig=fig,
        rg_ohm=float(raw.get("rg_ohm", 0)),
        vgs_max=float(raw.get("vgs_max_v", VGS_MAX)),
        qgd_nc=float(raw.get("qgd_nc", 0)),
        qgs_nc=float(raw.get("qgs_nc", 0)),
        gfs=float(raw.get("gfs_s", 0)),
        vth=float(raw.get("vth_v", 0)),
        ciss0=float(raw.get("ciss0_pf", 0)),
        ciss=float(raw.get("ciss_pf", 0)),
        crss0=float(raw.get("crss0_pf", 0)),
        crss=float(raw.get("crss_pf", 0)),
        ls_nh=float(raw.get("ls_nh", 0)),
        derived=tuple(k for k in derived if k != "rthja_c_w" or mount != "heatsink"),   # con disipador no se usa RthJA
        mount=mount,
        rthja=rthja,
        tab=tab,
        pd_w=float(raw.get("pd_w", 0)),
        tj_max=tj_max,
        info={k: raw[k] for k in INFO_KEYS if k in raw},
    )


BUCK_REQUIRED = ("vdss_v", "id100_a", "rds_on_ohm", "qg_nc", "qsw_nc", "coss_pf", "coss_vds_v", "qrr_nc",
                 "vsd_v", "rg_ohm", "rthja_c_w", "tj_max_c")
BUCK_OPTIONAL = ("rthjc_c_w",)
DRIVER_REQUIRED = ("ipk_a", "rthja_c_w")
# channels: canales del encapsulado, que se usan en paralelo (1 si falta); min_pulse_ns: pulso mínimo, máximo de hoja
DRIVER_OPTIONAL = ("channels", "min_pulse_ns")


def _read(path):
    if _toml is None:
        raise MosfetDataError("se necesita Python 3.11 o superior, o el paquete «tomli»")
    try:
        with open(path, "rb") as fh:
            return _toml.load(fh)
    except OSError as exc:
        raise MosfetDataError(f"no se puede leer {path}: {exc}") from exc
    except _toml.TOMLDecodeError as exc:
        raise MosfetDataError(f"{path}: {exc}") from exc


def load_mosfets(path=DEFAULT_PATH):
    """Lee mosfets.toml y devuelve {nombre: Mosfet} en el orden del archivo."""
    table = _read(path).get("mosfet")
    if not isinstance(table, dict) or not table:
        raise MosfetDataError(f"{path}: no hay ningún bloque [mosfet.NOMBRE]")
    return {name: _build(name, raw) for name, raw in table.items()}


def _load_simple(path, section, required, optional=()):
    """Bloques [section.NOMBRE] con campos numéricos > 0; `package` y `source` son texto."""
    table = _read(path).get(section, {})
    out = {}
    for name, raw in table.items():
        where = f"[{section}.{name}]"
        if not isinstance(raw, dict):
            raise MosfetDataError(f"{where} debe ser una tabla")
        unknown = sorted(set(raw) - set(required) - set(optional) - {"package", "source"})
        if unknown:
            raise MosfetDataError(f"{where} claves desconocidas: {', '.join(unknown)}")
        for key in required:
            if key not in raw:
                raise MosfetDataError(f"{where} falta «{key}»")
        for key, value in raw.items():
            if key in ("package", "source"):
                if not isinstance(value, str):
                    raise MosfetDataError(f"{where} «{key}» debe ser texto")
            elif isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise MosfetDataError(f"{where} «{key}» debe ser un número > 0")
        out[name] = {k: v if isinstance(v, str) else float(v) for k, v in raw.items()}
    return out


def load_buck(path=DEFAULT_PATH):
    """{nombre: datos} de los MOSFET del modulador EER."""
    return _load_simple(path, "buck", BUCK_REQUIRED, BUCK_OPTIONAL)


def load_drivers(path=DEFAULT_PATH):
    """{nombre: datos} de los drivers de compuerta."""
    return _load_simple(path, "driver", DRIVER_REQUIRED, DRIVER_OPTIONAL)
