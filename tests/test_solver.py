"""Pruebas del solver no lineal, L1 finita, robustez, térmica, avisos y EER."""
import math

import pytest

import Amplifier_Class_E_Studio as A
import nlsolver
from i18n import I18N

T_ES = I18N("es").t


def ref(**kw):
    return A.design(**{**dict(f=7.1e6, vcc=13.8, po=5, ql=5, fet="IRF510", n=1, qu=180, rl=50), **kw})


def keys(d):
    return {k for k, _ in d["checks"]}


# (f, L1, C1 externo, C2, L2, Lm, Cm, Vds pico): ZVS exacto con apertura ideal, obtenido con un
# integrador independiente (SciPy LSODA) y confirmado en ngspice
REFERENCE = [(3.6e6, 4.34538e-5, 410.1e-12, 677.0e-12, 50.2), (7.1e6, 2.20328e-5, 155.4e-12, 358.6e-12, 52.2),
             (14e6, 1.11738e-5, 27.7e-12, 194.9e-12, 57.0)]
COILS = {3.6e6: (3.8416e-6, 1.1025e-6, 1218.8e-12), 7.1e6: (1.96e-6, 4.9e-7, 625.8e-12),
         14e6: (9.604e-7, 2.401e-7, 324.5e-12)}


@pytest.mark.parametrize("f, l1, c1x, c2, vpk", REFERENCE)
def test_period_matches_independent_integrator(f, l1, c1x, c2, vpk):
    w = 2 * math.pi * f
    l2, lm, cm = COILS[f]
    r2 = w * l2 / 180
    p = dict(kind=1, f=f, vcc=13.8, ron=.54 * (373.15 / 298.15) ** 2.3, rl=50.0, L1=l1, rp=math.inf, C1x=c1x,
             cj0=81e-12 * (1 + 25 / .7) ** .5, vj=.7, mj=.5, C2=c2, rc2=0.0, L2=l2, rl2=r2, r2=r2,
             lm=lm, rm=0.0, cm=cm, gcm=0.0, tf=0.0, lpf=None, xl=0.0, cl=0.0)
    r = nlsolver.simulate(p, [13.8, .4, .4, 0.0], 720)
    assert max(r["vd"]) == pytest.approx(vpk, rel=0.005)
    assert abs(r["vds0"]) < .05
    assert r["po"] == pytest.approx(5, rel=0.003)


@pytest.mark.parametrize("kw", [{}, dict(f=3.6e6, vcc=48, feed="RFC"), dict(po=1, vcc=12, feed="RFC"),
                                dict(f=3.6e6, po=100, vcc=50, fet="IRF640", n=3, feed="RFC"), dict(f=14e6)])
def test_energy_balance_with_and_without_zvs(kw):
    s = (d := ref(**kw))["sim"]
    loss = sum(s[k] for k in ("p_ron", "p_off", "p_on", "p_diode", "p_l1", "p_l2", "p_lm", "p_c2", "p_cm"))
    assert s["po_stage"] + loss == pytest.approx(d["vcc"] * s["idc"], rel=0.005)


def test_discharge_spike_is_not_the_peak_current():
    d = ref(f=3.6e6, vcc=48, feed="RFC")
    assert d["sim"]["zvs"] > 10 and d["sim"]["ion_pk"] > 10
    assert d["ipk"] < 2 and "warn_ipk" not in keys(d)


def test_body_diode_limits_negative_voltage():
    d = ref(po=40)
    assert not d["solved"]
    assert d["sim"]["vmin"] >= -nlsolver.DIODE_VF - 1e-6
    assert d["sim"]["p_diode"] > 0


def test_peak_voltage_grows_with_coss_share():
    assert ref(f=3.6e6)["vpk"] < ref(f=7.1e6)["vpk"] < ref(f=10.1e6)["vpk"]


def test_vds_warning_uses_nonlinear_peak():
    assert "warn_vds" in keys(ref(f=10.1e6, vcc=20, po=10))


def test_fall_time_is_part_of_the_design():
    slow, fast = ref(tf_ns=15), ref(tf_ns=1)
    for d in (slow, fast):
        assert d["solved"] and abs(d["sim"]["zvs"]) < 1e-3 * d["vcc"]
    assert slow["sim"]["p_off"] > 10 * fast["sim"]["p_off"]
    assert slow["tf"] == pytest.approx(1.25 * 15e-9)


@pytest.mark.parametrize("kw", [dict(f=14e6, tf_ns=9.4), dict(fet="IRF530"), dict(po=1, vcc=12)])
def test_finite_feed_absorbs_coss(kw):
    assert ref(feed="RFC", **kw)["coss_bad"]
    d = ref(**kw)
    assert d["solved"] and d["feed"] == "res" and d["C1x"] >= 0
    assert "warn_l1_finite" in keys(d)
    assert A.real_inductance(d["L1"], "T50-2") == pytest.approx(d["L1"])
    assert "Oe" not in A.t_parts(d, "T50-2", T_ES)


def test_requested_power_is_at_the_antenna():
    d = ref()
    assert d["sim"]["po"] == pytest.approx(5, rel=1e-3)
    assert 1.01 < d["sim"]["po_stage"] / d["sim"]["po"] < 1.1
    assert ref(quf=60)["sim"]["po_stage"] > d["sim"]["po_stage"]


def test_rfc_inductance_is_the_wound_one():
    d = ref()
    al = A.FERRITES[d["l1"]["core"]][0]
    L0, lp, rp = A.rfc_model(d["l1"]["core"], d["l1"]["N"], d["f"])
    assert L0 == pytest.approx(al * d["l1"]["N"] ** 2 * 1e-9)
    assert (d["L1"], d["rp"]) == pytest.approx((lp, rp))


def test_reported_load_includes_reactance():
    d = ref(core="T106-2")
    w = 2 * math.pi * d["f"]
    a, b, c, dd = A._ladder(d["lpf"][1], d["f"], d["f"], d["quf"], d["qc"])
    y = (c * d["rl"] + dd) / (a * d["rl"] + b) + w * d["cm"] / d["qc"]
    z = 1 / (y + 1j * w * d["cm"]) + w * d["lm"] / d["qum"] + 1j * w * d["lm"]
    assert (d["R"], d["X"]) == pytest.approx((z.real, z.imag))


def test_sensitivity_and_swr_tables():
    d = ref()
    assert [n for n, _ in d["sens"]] == ["C1 ext", "C2", "L2", "Lm", "Cm"]
    lo, hi = dict(d["sens"])["L2"]
    assert lo["po"] > 5.3 and hi["po"] < 4.7
    assert [r for r, _ in d["vswr"]] == [2, 3]
    assert d["vswr"][1][1]["vpk"] > d["vswr"][0][1]["vpk"] > d["vpk"]


def test_coil_warnings_reach_the_summary():
    d = ref()
    assert "warn_coil_flux" in keys(d)
    assert "Sin advertencias" not in A.t_design(d, T_ES)
    assert "warn_core_range" in keys(ref(f=28e6))


def test_thermal_model_depends_on_mounting():
    d = ref(fet="BS170", po=2, vcc=12, f=3.6e6)
    b = A.build_data(d)
    hot = d["pcon"] * ((273.15 + b["tj"]) / (273.15 + A.TJ_DESIGN)) ** 2.5 + b["pd"] - d["pcon"]
    assert b["tj"] == pytest.approx(A.TA_DESIGN + hot * 150, abs=.1)
    assert "warn_tj" in keys(d) and "warn_rth" not in keys(d)
    assert "RthJA" in A.t_build(d, "T50-2", T_ES)


def test_lpf_loss_is_computed():
    d = ref(quf=100, qc=1e9)
    assert 10 * math.log10(d["lpf_loss"]) == pytest.approx(.26, abs=.03)


@pytest.mark.parametrize("value, text", [(999.6e-12, "1 nF"), (9.996e-7, "1 µF"), (47e-12, "47 pF"), (0.0, "0 F")])
def test_engineering_rounding(value, text):
    assert A.eng(value, "F") == text


# --- EER ---------------------------------------------------------------------
@pytest.mark.parametrize("b_dt", [.02, .04, .08])
def test_delay_imd_is_an_amplitude_ratio(b_dt):
    got = A.two_tone_imd(1e6, b_dt)[3]
    assert got == pytest.approx(20 * math.log10(2 * math.pi * b_dt ** 2), abs=.3)


def test_joint_imd_reproduces_single_defects():
    assert A.joint_imd(1e6, .04) == pytest.approx(-40, abs=.2)
    assert A.joint_imd(3.22) == pytest.approx(max(A.two_tone_imd(3.22).values()), abs=.1)
    assert A.joint_imd(1e6, 0, 3 / 13.8) == pytest.approx(-37.3, abs=.3)


def test_budget_meets_target_with_all_defects():
    """Cada defecto a −40 dBc por separado da −32 dBc en conjunto; el reparto lo corrige."""
    assert max(A.joint_imd(3.22, s * .0399) for s in (1, -1)) == pytest.approx(-32, abs=.3)
    e = A.eer_data(ref(), 1.0, 3000, 3000, -40, 200e3)
    assert -41.5 < e["imd_total"] <= -40
    assert e["dt"] < 13.3e-6 and e["ratio"] > 3.3


def test_high_envelope_floor_is_reported():
    d = ref()
    assert A.eer_data(d, 3.0, 3000, 3000, -40, 200e3)["imd_total"] > -40
    assert "No se llega" in A.t_eer(d, "SSB", 3.0, 3000, 3000, -40, 200e3, T_ES)

@pytest.mark.parametrize("ratio, worst", [(2, -31.6), (3, -38.8), (4, -43.6), (5, -47.5), (8, -55.9)])
def test_filter_imd_table(ratio, worst):
    """Valores obtenidos aparte por FFT."""
    assert max(A.two_tone_imd(ratio).values()) == pytest.approx(worst, abs=.3)


@pytest.mark.parametrize("imd", [-30, -40, -50])
def test_filter_meets_target(imd):
    e = A.eer_data(ref(), 1.0, 3000, 3000, imd, 1e6)
    assert e["imd_filter"] <= imd + .01


def test_supply_sweep_shows_phase_distortion():
    table, imd = A.supply_sweep(ref(), 1.0)
    assert table[0][1:3] == (0.0, 0.0)
    assert table[-1][2] < -10 and imd[0] > -40
    text = A.t_eer(ref(), "SSB", 1.0, 3000, 3000, -40, 200e3, T_ES)
    assert "predistorsión de amplitud y de fase" in text
