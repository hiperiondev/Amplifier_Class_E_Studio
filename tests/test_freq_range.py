"""Rango de frecuencias práctico de cada FET y datos de los MOSFET de la base."""
import json
import math
import re
from pathlib import Path

import pytest

import Amplifier_Class_E_Studio as A
import mosfets as M
import nlsolver
from i18n import I18N

RAW = M._read(M.DEFAULT_PATH)["mosfet"]
FREQ_KEYS = {"warn_ftf", "warn_coss", "warn_rg", "warn_rg_slow", "warn_ig", "warn_driver", "warn_l1_finite"}


def test_limits_of_irf510():
    r = A.freq_range("IRF510", 13.8, 5)
    m = A.FETS["IRF510"]
    assert r["limits"]["tf"] == pytest.approx(.17 / A.fall_time(m, A.IOFF_PO * 5 / 13.8, 1, 10 / A.DRIVER_IMAX))
    assert A.freq_range("IRF510", 13.8, 5, tf_ns=9.4)["limits"]["tf"] == pytest.approx(.17 / (1.25 * 9.4e-9))
    # 8,3 nC a 10 V, 11,6 Ω internos y dos canales de 5 A
    t = math.log(9) * 8.3e-9 / 10 * (11.6 + 10 / 10)
    assert r["limits"]["gate"] == pytest.approx(.3 / t)
    assert r["by"] == "gate" and r["hi"] == pytest.approx(13.1e6, rel=.01)
    assert r["ok"] and r["lo"] == A.F_MIN < r["easy"] < r["hi"]


@pytest.mark.parametrize("fet, vcc, po", [("IRF510", 13.8, 5), ("IRF640N", 28, 30), ("IRFZ24N", 12, 10), ("IRF830", 60, 40)])
def test_no_frequency_warning_up_to_easy_and_some_above_the_range(fet, vcc, po):
    r = A.freq_range(fet, vcc, po)
    keys = lambda f: FREQ_KEYS & {k for k, _ in A.design(f, vcc, po, 5, fet, 1, 180, core="T130-2")["checks"]}
    assert not keys(.95 * r["easy"])
    assert keys(1.3 * r["hi"])


def test_range_follows_the_design_data():
    base = A.freq_range("IRF640N", 40, 50)
    assert A.freq_range("IRF640N", 40, 50, n=2)["hi"] < base["hi"]                       # doble Qg
    assert A.freq_range("IRF530", 13.8, 20, tf_ns=30)["by"] == "tf"                       # manda el tf cargado
    assert A.freq_range("IRF540", 25, 1)["by"] == "coss"                                 # poca potencia: Coss no entra
    assert A.freq_range("IRF540", 25, 1, feed="RFC")["hi"] < A.freq_range("IRF540", 25, 1)["hi"]


def test_voltage_makes_a_fet_unsuitable():
    tight, over = A.freq_range("IRFZ24N", 13.8, 5), A.freq_range("IRFZ24N", 20, 5)
    assert tight["ok"] and tight["tight"] and not over["ok"]
    assert A.range_text(over) == "—"


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("f, vcc, po", [(1.8e6, 13.8, 5), (7.1e6, 13.8, 5), (28e6, 13.8, 5), (7.1e6, 40, 5), (.1e6, 13.8, .001)])
def test_range_lines_have_no_missing_text(lang, f, vcc, po):
    text = "\n".join(A.frange_lines(A.freq_range("IRF510", vcc, po), f, I18N(lang).t))
    assert text and "{" not in text and "frange_" not in text


def test_design_tab_shows_the_range():
    t = I18N("es").t
    assert t("frange_title", fet="IRF510", n=1) in A.t_design(A.design(3.6e6, 13.8, 5, 5, "IRF510", 1, 180), t)
    slow = A.design(14.1e6, 7.9, 2.36, 3.5, "2SK2231", 1, 120, core="T50-6", poles=5, tf_ns=55)     # sin modelo
    assert t("frange_title", fet="2SK2231", n=1) in A.t_design(slow, t)


def test_range_in_the_database_matches_the_calculation():
    for name, m in A.FETS.items():
        limits = A.freq_range(name, .5 * m.vdss / 3.56, 1, vgs=min(A.VGS_DRIVE, m.vgs_max))["limits"]
        hi = min(v for k, v in limits.items() if k != "coss") / 1e6
        assert float(re.fullmatch(r"0\.1–([\d.]+) MHz", RAW[name]["rf_range"])[1]) == pytest.approx(hi, rel=.05), name


def test_every_fet_has_the_informative_fields():
    fields = ("package", "source", "notes", "ciss_pf", "pd_w", "vgs_th_v", "device_type", "p_rf_typ", "rf_range", "coss_scale")
    assert {n: [k for k in fields if k not in b] for n, b in RAW.items() if any(k not in b for k in fields)} == {}


@pytest.mark.parametrize("name", [n for n, b in RAW.items() if "figura 4" in b["source"]])
def test_added_fets_are_consistent(name):
    b, m = RAW[name], A.FETS[name]
    assert m.rthjc * m.pd_w == pytest.approx(m.tj_max - 25, rel=.03)                    # P_D, RthJC y Tj máx
    assert m.id100_a < m.id_a < m.ipm_a and 1.8 < m.rds_t_exp < 3
    caps = [c for _, c in m.coss_points]
    assert caps == sorted(caps, reverse=True) and m.coss_points[-1][0] >= 44
    # la ley ajustada guarda la carga de la curva hasta el último punto
    cap = nlsolver.coss_table(m.coss_points, True, m.coss * (1 + m.coss_vds / m.coss_vj) ** m.coss_m, m.coss_vj, m.coss_m)
    v, n = m.coss_points[-1][0], 2000
    q = sum(cap((k + .5) * v / n) for k in range(n)) / n
    assert A.coss_equivalent(m.coss, m.coss_vds, v, m.coss_vj, m.coss_m) == pytest.approx(q, rel=.06)
    assert b["qg_nc"] > 0 and b["vgs_max_v"] == 20


def test_translations_have_the_same_range_keys():
    folder = Path(A.__file__).parent / "translations"
    es, en = (json.loads((folder / f"{x}.json").read_text(encoding="utf-8")) for x in ("es", "en"))
    assert set(es) == set(en)


def test_default_still_uses_the_driver_pulse_limit():
    r = A.freq_range("RD15HVF1", 6, 5)
    assert r["by"] == "pulse" and r["hi"] == pytest.approx(33.3e6, rel=.01) and not r["pulse_off"]


def test_maximum_frequency_option_lifts_only_the_pulse_limit():
    base, mx = A.freq_range("RD15HVF1", 6, 5), A.freq_range("RD15HVF1", 6, 5, pulse=False)
    assert mx["hi"] > 100e6 and mx["by"] != "pulse" and mx["by"] in ("tf", "gate", "driver", "coss")
    assert mx["pulse_off"] and mx["pulse_cap"] == pytest.approx(base["hi"] / 1e6, rel=.01)
    assert "pulse" not in mx["limits"] and set(mx["limits"]) == set(base["limits"]) - {"pulse"}
    assert all(mx["limits"][k] == pytest.approx(base["limits"][k]) for k in mx["limits"])


@pytest.mark.parametrize("lang", ["es", "en"])
def test_maximum_frequency_shows_its_warnings(lang):
    t = I18N(lang).t
    text = "\n".join(A.frange_lines(A.freq_range("RD15HVF1", 6, 5, pulse=False), 100e6, t))
    assert t("frange_pulse_off", cap="33.3") in text and t("frange_fmax_rf") in text
    default = "\n".join(A.frange_lines(A.freq_range("RD15HVF1", 6, 5), 10e6, t))
    assert t("frange_pulse_off", cap="33.3") not in default


def test_design_passes_the_option_through():
    d = A.design(100e6, 6, 5, 5, "RD15HVF1", 1, 180, fpulse=False)
    assert d["frange"]["pulse_off"] and d["frange"]["hi"] > 100e6
    assert not A.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180)["frange"]["pulse_off"]
