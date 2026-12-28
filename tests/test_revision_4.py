"""Pruebas de la revisión técnica 4: modulador con L1 real, LPF, ROE, tolerancias, armónicos y ferrita."""
import cmath
import dataclasses
import math

import pytest

import Amplifier_Class_E_Studio as A
import nlsolver
from i18n import I18N


def ref(**kw):
    return A.design(**{**dict(f=7.1e6, vcc=13.8, po=5, ql=5, fet="IRF510", n=1, qu=180, rl=50), **kw})


def keys(d):
    return {k for k, _ in d["checks"]}


def l1_audio(d):
    """Inductancia de L1 a frecuencia de audio: L0 en la RFC de ferrita, L1 en la bobina resonante."""
    return d["l1"].get("L0", d["L1"])


def modulator_response(e, l1, f):
    """V(Rdc)/V(nodo conmutado): Lb1, Cb2, Lb3, Cb4 y después L1 en serie con Rdc."""
    s, r, c = 2j * math.pi * f, e["rdc"], e["comp"]
    y = 1 / (s * l1 + r)
    i = y + s * c[3]
    v = 1 + s * c[2] * i
    i += s * c[1] * v
    return r * y / (v + s * c[0] * i)


def two_tone(e, l1, brf, delay, floor, n=1024, kmax=64):
    """Peor producto de 3.er a 7.o orden (dBc) con la fase de RF retrasada `delay`."""
    tone = [math.cos(2 * math.pi * (i + .5) / n) for i in range(n)]
    env = [max(abs(t), floor) for t in tone]
    out = [0.0] * n
    for k in range(kmax + 1):
        rot = [cmath.exp(4j * math.pi * k * (i + .5) / n) for i in range(n)]
        c = sum(a / b for a, b in zip(env, rot)) / n * (2 if k else 1)
        c *= modulator_response(e, l1, max(k * brf, 1e-3)) * cmath.exp(2j * math.pi * k * brf * delay)
        for i, b in enumerate(rot):
            out[i] += (c * b).real
    y = [v * (1 if t > 0 else -1) for v, t in zip(out, tone)]

    def level(m):
        return max(abs(sum(v * cmath.exp(2j * s * math.pi * m * (i + .5) / n) for i, v in enumerate(y)))
                   for s in (1, -1))
    return max(20 * math.log10(level(m) / level(1)) for m in (3, 5, 7))


EER_CASES = [{}, dict(f=1.85e6), dict(f=.475e6, fet="IRF540", po=20, core="T106-2")]


@pytest.mark.parametrize("kw", EER_CASES)
def test_h01_reported_imd_includes_l1(kw):
    """La IMD informada es la del modulador con L1 conectada, llegue o no al objetivo."""
    d = ref(**kw)
    e = A.eer_data(d, 1.0, 3000, 3000, -40, 200e3)
    got = max(two_tone(e, l1_audio(d), 3000, e["tau"] + s * e["dt"], 1 / 13.8) for s in (1, -1))
    assert e["imd_total"] == pytest.approx(got, abs=1)


def test_h01_reference_design_meets_the_target():
    d = ref()
    e = A.eer_data(d, 1.0, 3000, 3000, -40, 200e3)
    assert max(two_tone(e, l1_audio(d), 3000, e["tau"] + s * e["dt"], 1 / 13.8) for s in (1, -1)) <= -39.5


@pytest.mark.parametrize("kw", EER_CASES)
def test_h01_filter_delay_includes_l1(kw):
    d = ref(**kw)
    e = A.eer_data(d, 1.0, 3000, 3000, -40, 200e3)
    delay = -cmath.phase(modulator_response(e, l1_audio(d), 10.0)) / (2 * math.pi * 10)
    assert e["tau"] == pytest.approx(delay, rel=.03)


@pytest.mark.parametrize("poles", [5, 7])
def test_h02_lpf_coils_use_their_own_current(poles):
    d = ref(poles=poles)
    r = nlsolver.simulate(d["nl"], d["x0"], 720, True, list(d["cache"]))
    cols = list(zip(*r["y"]))
    coils = dict(A._coils(d))
    for k in range(1, poles + 1, 2):
        rms = math.sqrt(sum(v * v for v in cols[1 + k]) / 720)
        assert coils[f"L{k} LPF"]["irms"] == pytest.approx(rms, rel=.03)


def test_h03_swr_overvoltage_is_not_hidden_by_other_vds_warnings():
    d = ref(f=1.53285e6, vcc=25.62, ql=5.21, po=11.5, fet="IRF520", qu=243)
    assert d["vpk"] < d["vds"] < d["vswr"][-1][1]["vpk"]
    assert "warn_vds_swr" in keys(d)


def test_h03_nominal_overvoltage_has_its_own_warning():
    d = ref(f=3.6e6, vcc=24, po=20, fet="IRF530", tf_ns=24)
    assert d["vpk"] > d["vds"]
    assert "warn_vds_break" in keys(d)


def test_h04_harmonics_above_limit_are_reported(monkeypatch):
    m = dataclasses.replace(A.FETS["FQP13N10"], coss=100.0, coss_vj=.7, coss_m=.5, coss_curve=False, coss_points=())
    monkeypatch.setitem(A.FETS, "XTEST", m)
    d = ref(tf_ns=25, f=7.9505e6, vcc=11.511, po=1.3895, ql=8.553, fet="XTEST", rl=25, poles=5, qu=183.2)
    assert max(d["sim"]["harm"].values()) > -43
    assert "warn_harm" in keys(d)


def test_h05_finite_l1_is_in_the_tolerance_analysis():
    d = ref(f=14e6, tf_ns=9.4)
    assert d["feed"] == "res"
    assert "L1" in [n for n, _ in d["sens"]]


def test_h08_output_capacitor_ratings_cover_mismatch():
    d = ref()
    p, w, peak = d["nl"], 2 * math.pi * d["f"], 0.0
    for k in range(24):
        g = .5 * cmath.exp(1j * k * math.pi / 12)
        z = 50 * (1 + g) / (1 - g)
        x = z.imag if abs(z.imag) > 1e-4 else 0.0
        q = dict(p, rl=z.real, xl=max(x, 0.0) / w, cl=-1 / (w * x) if x < 0 else 0.0)
        s = nlsolver.steady(q, d["x0"], 240, True, [])
        rec = nlsolver.period(q, s, 240, True, True)[3]
        peak = max(peak, max(abs(y[1]) for y in rec["y"]))
    assert d["vcm"] >= peak


@pytest.mark.parametrize("f, im", [(.3e6, 13.1), (.5e6, 18.9), (1e6, 48.0), (50.558e6, 151.0)])
def test_h10_mu43_follows_the_published_table(f, im):
    assert A.mu43(f)[1] == pytest.approx(im, rel=.05)


def test_h01_smaller_rfc_recovers_the_target_on_low_bands():
    kw = dict(f=.475e6, fet="IRF540", po=20, core="T106-2")
    d = ref(**kw)
    e = A.eer_data(d, 1.0, 3000, 3000, -40, 200e3)
    assert e["l1_max"] and "ωL1/R" in A.t_eer(d, "SSB", 1.0, 3000, 3000, -40, 200e3, I18N("es").t)
    e = A.eer_data(ref(xl1=14, **kw), 1.0, 3000, 3000, -40, 200e3)
    assert e["imd_total"] <= -40 and e["order"] == 5 and e["l1_max"] is None


def test_h05_tolerance_of_c1_excludes_coss():
    d = ref()
    lo, hi = dict(d["sens"])["C1 ext"]
    q = dict(d["nl"], C1x=d["C1x"] * 1.05)
    r = nlsolver.simulate(q, d["x0"], A.SIM_N_FIT)
    assert hi["vpk"] == pytest.approx(max(r["vd"]), rel=1e-3) and lo["vpk"] > hi["vpk"]


def test_h06_mounting_capacitance_is_deducted():
    a, b = ref(), ref(cs_pf=40)
    assert b["C1m"] == pytest.approx(a["C1x"] - 40e-12, rel=1e-6)
    assert (b["sim"]["po"], b["vpk"]) == pytest.approx((a["sim"]["po"], a["vpk"]))
    assert "Cmnt d 0 4e-11" in A.netlist(b, True)
    assert sum(b["e24"][0][0][2]) == pytest.approx(b["C1m"], rel=.02)


def test_h06_finite_feed_leaves_room_for_the_mounting():
    d = ref(f=14e6, cs_pf=40)
    assert d["solved"] and d["C1x"] >= 40e-12
    assert ref(f=14e6, cs_pf=40, feed="RFC")["coss_bad"]


def test_h07_gate_resistance_limit():
    d = ref(f=14e6)
    assert A.build_data(d)["rg_max"] == pytest.approx(3.91, abs=.04)
    assert "warn_rg_slow" in keys(d) and "3.9 Ω" in A.t_build(d, "T50-2", I18N("es").t)
    assert [m for m, _ in d["tf_sens"]] == [.5, 2]
    assert d["tf_sens"][1][1]["eta"] < d["eta"]
    assert not {"warn_rg", "warn_rg_slow"} & set(keys(ref(f=1.85e6)))


def test_h08_lpf_capacitors_have_ratings():
    d = ref()
    assert len(d["vlpf"]) == 7 and d["vlpf"][0] == 0
    assert all(d["vlpf"][k] > 60 for k in (1, 3, 5))
    assert "V, 0.50 A rms" in A.t_lpf(d, 7, I18N("es").t, "T50-2")


def test_h09_rfc_core_stays_cool_at_high_power():
    d = ref(f=1.85e6, vcc=50, po=100, fet="IRF640", n=2, core="T106-2")
    l1 = d["l1"]
    assert l1["dt"] <= 1.1 * A.DT_MAX and l1["h"] <= l1["hmax"] and l1["N"] <= l1["nmax"]
    assert "warn_rfc_temp" not in keys(d)


def test_h09_hot_rfc_is_reported(monkeypatch):
    monkeypatch.setattr(A, "RFC_CORES", [("FT82-43", 1)])
    d = ref(f=1.85e6, vcc=50, po=100, fet="IRF640", n=2, core="T106-2")
    assert d["l1"]["dt"] > 50 and "warn_rfc_temp" in keys(d)


def test_h09_heating_formula():
    assert A.heating(1.0, 10.0) == pytest.approx(100 ** .833)


def test_h11_curve_against_table():
    assert A.FETS["IRF530"].coss_table == 250 and A.FETS["IRF510"].coss_table == 0
    d = ref(f=3.6e6, vcc=20, po=15, fet="IRF530", core="T106-2")
    assert d["coss_data"]["vpk"] > d["vpk"] + 3
    assert "se contradice" in A.t_design(d, I18N("es").t)


def test_h12_failed_variants_are_not_counted_as_zero(monkeypatch):
    d = ref()
    real = nlsolver.steady
    d.update(sens=[], tf_sens=[], band=[], vswr=[], vpk_p95=0.0)

    def flaky(p, *a, **k):
        if p["C2"] > 1.04 * d["C2"]:
            raise ArithmeticError("sin régimen permanente")
        return real(p, *a, **k)
    monkeypatch.setattr(nlsolver, "steady", flaky)
    A._robustness(d, 2 * math.pi * d["f"])
    assert d["sens_miss"] == 1 and d["vpk_p95"] == 0
    assert "no se calcula" in A.t_design(d, I18N("es").t)
