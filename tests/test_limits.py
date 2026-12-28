"""Botones de banda y tensión y potencia máximas anunciadas para cada FET."""
import pytest

import Amplifier_Class_E_Studio as A
from i18n import I18N


def test_bands_go_from_160_m_to_70_cm():
    names = list(A.HAM_BANDS)
    assert (names[0], names[-1], len(names)) == ("160 m", "70 cm", 14)
    edges = [x for band in A.HAM_BANDS.values() for x in band]
    assert edges == sorted(edges)
    assert A.band_fields("40 m") == {"f": "7.15", "fmin": "7", "fmax": "7.3"}
    assert A.band_fields("60 m") == {"f": "5.359", "fmin": "5.3515", "fmax": "5.3665"}


@pytest.mark.parametrize("name", list(A.HAM_BANDS))
def test_design_accepts_every_band(name):
    q = {k: float(v) for k, v in A.band_fields(name).items()}
    assert .5 * q["f"] <= q["fmin"] < q["f"] < q["fmax"] <= 2 * q["f"]
    assert {k: float(v) for k, v in A.band_fields(name).items()}["fmin"] == A.HAM_BANDS[name][0]


def test_power_grows_with_parallel_fets_and_voltage():
    one, two = (A.power_limit("IRF640N", 28, 1.9e6, n)["po"] for n in (1, 2))
    assert one < two < 2 * one                                           # el disipador es común
    assert A.power_limit("IRF510", 20, 7.1e6)["po"] > A.power_limit("IRF510", 13.8, 7.1e6)["po"]
    assert A.power_limit("IRF640N", 28, 1.9e6, rth_cs=.5)["po"] > one


def test_voltage_limits_follow_the_share_of_coss():
    a, b = (A.fet_limits("IRF510", 13.8, 7.1e6, n, po=5) for n in (1, 3))
    assert b["vmax"] < a["vmax"] < .8 * 100 / A.VPK_BASE                 # con más FET, más Coss y más pico
    assert a["vmax"] == pytest.approx(A.freq_range("IRF510", 13.8, 5, f=7.1e6)["vdd_max"])
    assert A.fet_limits("IRF510", 13.8, 7.1e6)["vmax"] == pytest.approx(80 / (A.VPK_BASE + A.VPK_COSS))     # sin Po: peor caso
    assert A.freq_range("IRF510", 13.8, 5)["vdd_max"] == pytest.approx(80 / 3.56)                          # Coss despreciable


@pytest.mark.parametrize("fet, f, vcc, n", [("IRF510", 7.1e6, 13.8, 1), ("IRF640N", 3.6e6, 28, 1), ("BS170", 7.1e6, 12, 4)])
def test_simulated_design_agrees_with_the_announced_power(fet, f, vcc, n):
    limits = {"warn_idc", "warn_pcon", "warn_rth", "warn_tj", "warn_ipk", "warn_ipk_swr", "warn_eta", "warn_ftf"}
    po = A.power_limit(fet, vcc, f, n)["po"]
    d = A.design(f, vcc, po, 5, fet, n, 180, core="T200-2")
    assert d["solved"] and not limits & {k for k, _ in d["checks"]}
    if d["mount"] == "heatsink":
        assert A.build_data(d)["rth"] > .5 * A.RTH_SINK
    over = A.design(f, vcc, 1.6 * po, 5, fet, n, 180, core="T200-2")
    assert limits & {k for k, _ in over["checks"]}


def test_no_power_above_the_frequency_range():
    q = A.fet_limits("IRF510", 13.8, 146e6)
    assert q["now"]["po"] == 0 and q["low"]["po"] > 5 and q["flow"] < 14e6
    assert A.limit_state(q, 5) == "over"


def test_states():
    q = A.fet_limits("IRF510", 13.8, 7.1e6, po=5)
    assert A.limit_state(q, 5) == "ok" and A.limit_state(q, 50) == "over"
    assert A.limit_state(A.fet_limits("IRF510", 20.6, 7.1e6, po=15), 15) == "tight"
    assert A.limit_state(A.fet_limits("IRF510", 30, 7.1e6, po=5), 5) == "over"


@pytest.mark.parametrize("lang", ["es", "en"])
def test_lines_have_no_missing_text(lang):
    t = I18N(lang).t
    for fet in A.FIELD_OPTIONS["fet"]:
        for f in (1.9e6, 7.15e6, 28.85e6, 435e6):
            for vcc in (5, 13.8, 50, 200):
                text = "\n".join(A.limit_lines(A.fet_limits(fet, vcc, f, 2), t))
                assert fet in text and "{" not in text and "limit_" not in text and "frange_" not in text and ": ." not in text


def test_floor_text_never_rounds_up():
    assert [A.floor_text(x) for x in (12.56, .837, 99.9, 187.6, 9.0)] == ["12", "0.83", "99", "187", "9"]
    assert A.floor_text(22.47, 3) == "22.4"
