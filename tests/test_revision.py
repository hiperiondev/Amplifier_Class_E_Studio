"""Pruebas de realizabilidad, netlist y filtros."""
import math
import re
import shutil
import subprocess

import pytest

import Amplifier_Class_E_Studio as A


def ref(**kw):
    return A.design(**{**dict(f=7.1e6, vcc=13.8, po=5, ql=5, fet="IRF510", n=1, qu=180, rl=50), **kw})


def test_eer_filter_is_butterworth():
    """5.º orden con L1 (RFC, a baja frecuencia) como último elemento."""
    d = ref()
    e = A.eer_data(d, 1.0, 3000, 3000, -40, 200e3)
    assert e["order"] == 5
    L1, C2, L3, C4 = e["comp"]
    s = 2j * math.pi * e["fc"]
    za = e["rdc"] + s * d["l1"]["L0"]
    z = 1 / (1 / za + s * C4)
    zb = z + s * L3
    zp = 1 / (1 / zb + s * C2)
    h = zp / (zp + s * L1) * z / zb * e["rdc"] / za
    assert 20 * math.log10(abs(h)) == pytest.approx(-3.01, abs=0.1)


def test_2sk2231_is_60v():
    assert A.FETS["2SK2231"].vdss == 60


@pytest.mark.parametrize("kw", [dict(f=28e6), dict(f=3.6e6, po=100, vcc=50, fet="IRF640", n=4),
                                dict(vcc=48, f=3.6e6)])
def test_c1_below_coss_is_not_solved(kw):
    d = ref(feed="RFC", **kw)
    assert d["coss_bad"] and not d["solved"]
    assert d["C1"] >= d["coss"] * (1 - 1e-9)
    assert "warn_coss" in [k for k, _ in d["checks"]]


def test_capacitor_ratings_cover_simulated_peaks():
    for kw in ({}, dict(ql=10), dict(po=0.5, fet="BS170")):
        d = ref(**kw)
        assert d["vc2pk"] > d["irf_pk"] / (2 * math.pi * d["f"] * d["C2"])
        assert d["vcm"] >= A.CM_MARGIN * d["sim"]["vcmpk"] * 0.999


def test_coils_are_windable_and_design_still_meets_po():
    for f in (3.6e6, 7.1e6, 14e6):
        d = ref(f=f)
        assert d["solved"] and not d["retune_bad"]
        for L in (d["L2"], d["lm"]):
            assert A.real_inductance(L, "T50-2") == pytest.approx(L)
        assert d["sim"]["po"] == pytest.approx(5, rel=1e-4)


def test_fallback_is_flagged_invalid():
    d = ref(po=100)
    assert not d["solved"]
    keys = [k for k, _ in d["checks"]]
    assert {"warn_solver", "warn_coss", "warn_rload"} & set(keys)


def test_fallback_waveform_is_one_period():
    v, _ = A.waveforms({"vcc": 1.0, "idc": 1.0})
    assert sum(1 for a, b in zip(v, v[1:]) if a > 0 and b == 0) == 1


def spice(tmp_path, text):
    p = tmp_path / "a.cir"
    p.write_text(text)
    out = subprocess.run(["ngspice", "-b", str(p)], capture_output=True, text=True, timeout=250).stdout
    return {k: float(v) for k, v in
            re.findall(r"^(pload|pdc|vdpk|vdon)\s*=\s*([-0-9.eE+]+)", out, re.M)}


needs_spice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="sin ngspice")


@needs_spice
@pytest.mark.parametrize("kw", [dict(f=3.6e6), dict(), dict(f=10.1e6), dict(f=14e6), dict(ql=2), dict(fet="IRF530")])
def test_netlist_matches_solver(tmp_path, kw):
    """Con el LPF puesto ngspice da la misma potencia, consumo, pico y Vds al cerrar."""
    d = ref(**kw)
    assert d["solved"]
    r = spice(tmp_path, A.netlist(d, True))
    assert r["pload"] == pytest.approx(d["sim"]["po"], rel=0.01)
    assert r["pdc"] == pytest.approx(d["vcc"] * d["sim"]["idc"], rel=0.01)
    assert r["vdpk"] == pytest.approx(d["vpk"], rel=0.01)
    assert abs(r["vdon"]) < 0.01 * d["vcc"]


@needs_spice
@pytest.mark.parametrize("f", [3.6e6, 7.1e6, 10.1e6, 14e6])
@pytest.mark.parametrize("poles", [5, 7])
def test_netlist_with_lpf(tmp_path, f, poles):
    """Con el LPF puesto llega a la antena la potencia pedida y se conserva el ZVS."""
    d = ref(f=f, poles=poles)
    r = spice(tmp_path, A.netlist(d, True))
    assert r["pload"] == pytest.approx(5, rel=0.02)
    assert r["vdpk"] == pytest.approx(d["vpk"], rel=0.02)
    assert abs(r["vdon"]) < 0.05 * d["vcc"]


@pytest.mark.parametrize("f", [3.6e6, 7.1e6, 14e6])
@pytest.mark.parametrize("poles", [5, 7])
def test_lpf_with_integer_turns_presents_rl(f, poles):
    d = ref(f=f)
    _, elements, atten = A.lpf_data(d, poles)
    a, b, c, dd = A._ladder(elements, f)
    assert (a * d["rl"] + b) / (c * d["rl"] + dd) == pytest.approx(d["rl"], rel=1e-4)
    assert atten[0][2] > 20
