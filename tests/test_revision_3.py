"""Pruebas del diseño con LPF, RFC con pérdidas, térmica, flujo, EER y MOSFET del modulador."""
import dataclasses
import math
import random
import re
import shutil
import subprocess

import pytest

import Amplifier_Class_E_Studio as A
from i18n import I18N


def ref(**kw):
    return A.design(**{**dict(f=7.1e6, vcc=13.8, po=5, ql=5, fet="IRF510", n=1, qu=180, rl=50), **kw})


def spice(tmp_path, text):
    path = tmp_path / "a.cir"
    path.write_text(text)
    out = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True, timeout=250).stdout
    return {k: float(v) for k, v in re.findall(r"^(pload|pdc|vdpk|vdon)\s*=\s*([-0-9.eE+]+)", out, re.M)}


needs_spice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="sin ngspice")

LPF_CASES = [
    dict(f=3.11e6, vcc=12.2, po=1.61, ql=3.05, qu=163, poles=5),
    dict(f=7.29e6, vcc=11.1, po=2.95, ql=3.4, qu=100, rl=25, poles=7),
    dict(f=3.32e6, vcc=23, po=7.4, ql=7.55, qu=166, fet="IRF520", poles=7),
    dict(f=6.29e6, vcc=20.4, po=1.46, ql=2.56, qu=178, rl=75, poles=7),
]


def check_with_lpf(tmp_path, d):
    r = spice(tmp_path, A.netlist(d, True))
    assert r["pload"] == pytest.approx(d["po"], rel=0.015)
    assert r["vdpk"] == pytest.approx(d["vpk"], rel=0.015)
    assert abs(r["vdon"]) < 0.01 * d["vcc"] + .1


@needs_spice
@pytest.mark.parametrize("kw", LPF_CASES[:3])
def test_design_works_with_its_lpf(tmp_path, kw):
    """La red resuena cerca de 2f con el LPF: aun así cumple Po y ZVS en ngspice."""
    d = ref(**kw)
    assert d["solved"]
    check_with_lpf(tmp_path, d)


@needs_spice
def test_random_solved_designs_work_with_their_lpf(tmp_path):
    rnd, done = random.Random(7), 0
    while done < 12:
        vcc = rnd.uniform(9, 30)
        d = ref(f=10 ** rnd.uniform(6.26, 7.32), vcc=vcc, ql=rnd.uniform(2.2, 10), po=vcc ** 2 / 10 ** rnd.uniform(1.2, 2.2),
                fet=rnd.choice(["IRF510", "IRF520", "FQP13N10"]), rl=rnd.choice([25, 50, 75]),
                poles=rnd.choice([5, 7]), feed="RFC")
        if d["solved"]:
            check_with_lpf(tmp_path, d)
            done += 1


def test_unrealizable_design_is_flagged():
    d = ref(**LPF_CASES[3], feed="RFC")
    assert not d["solved"]
    assert {"warn_coss", "warn_lpf", "warn_retune", "warn_solver"} & {k for k, _ in d["checks"]}


def test_material_43_model():
    """A 7,1 MHz µ' = µ'' = 394: 7 espiras en FT50-43 dan Rp ≈ 950 Ω."""
    assert A.mu43(7.11e6) == pytest.approx((394, 394.4), rel=.01)
    L0, lp, rp = A.rfc_model("FT50-43", 7, 7.11e6)
    assert (L0, lp, rp) == pytest.approx((21.56e-6, 21.3e-6, 949), rel=.02)


def test_rfc_loss_is_simulated_and_bounded():
    d = ref()
    vac2 = sum((d["vcc"] - v) ** 2 for v in d["wave"][0][:-1]) / 720
    assert d["pchoke"] == pytest.approx(vac2 / d["rp"], rel=1e-6)
    assert .02 < d["pchoke"] < 1.2 * A.RFC_PMAX * d["po"]
    assert d["l1"]["h"] <= A.H_MAX


def test_thermal_covers_mismatch():
    d = ref()
    b = A.build_data(d)
    assert b["pd3"] > b["pd2"] > b["pd"]
    assert b["tj3"] > d["tj_max"] and "warn_tj_swr" in [k for k, _ in d["checks"]]
    assert "no hace falta disipador" not in A.t_build(d, "T50-2", I18N("es").t)
    assert b["pd2"] * (b["rth"] + d["rjc"] + d["rth_cs"]) <= A.TJ_DESIGN - A.TA_DESIGN + 1e-6


@pytest.mark.parametrize("f, lim", [(1e6, 150), (3.6e6, 79), (7e6, 57), (14e6, 42), (28e6, 30)])
def test_flux_limit_follows_table(f, lim):
    assert A.coil_data(1e-6, f, 1.0, "T50-2")["blim"] == pytest.approx(lim, rel=0.05)


def test_mode_changes_the_requirements():
    t, d = I18N("es").t, ref()
    ssb, am, dig = (A.eer_data(d, 1.0, 3000, 3000, -40, 200e3, m) for m in ("SSB", "AM", "Digital"))
    assert am["dt"] is None and am["fc"] == pytest.approx(1.3 * 3000)
    assert 20 * math.log10(abs(A._bw(1 / 1.3))) == pytest.approx(-.5, abs=.05)
    assert dig["dt"] == ssb["dt"]
    text = A.t_eer(d, "AM", 1.0, 3000, 3000, -40, 200e3, t)
    assert "Error máximo de alineación" not in text and "distorsión del audio" in text
    assert "FT8" in A.t_eer(d, "Digital", 1.0, 3000, 3000, -40, 200e3, t)


def test_cb4_discounts_rf_decoupling():
    e = A.eer_data(ref(), 1.0, 3000, 3000, -40, 200e3, "AM")
    assert e["cb4_ext"] + e["decouple"] == pytest.approx(e["comp"][3])


def test_buck_mosfets_are_proposed():
    d = ref()
    e = A.eer_data(d, 1.0, 3000, 3000, -40, 200e3)
    pick = e["buck_fets"][0]
    assert pick["name"] == "Si2308BDS"
    assert pick["vdss"] >= e["vds"] and pick["id100"] >= 1.25 * e["ipk"]
    assert pick["p_q2"] > 0 and pick["p_q3"] > 0
    text = A.t_eer(d, "SSB", 1.0, 3000, 3000, -40, 200e3, I18N("es").t)
    assert "Q2 y Q3: Si2308BDS" in text
    assert "IRFB4212" in A.t_eer(d, "SSB", 1.0, 3000, 3000, -40, 200e3, I18N("es").t, "IRFB4212")


@pytest.mark.parametrize("vin, rdc, name", [(26.7, 19.1, "CSD18537NKCS"), (44.4, 16.9, "IRFB4212"), (83.3, 25.1, "IRFB4019"),
                                            (111.0, 29.8, "IRFB5620")])
def test_buck_choice_by_voltage(vin, rdc, name):
    assert A.buck_select(A.BUCK, vin, rdc, 6e-4, .92 * vin / rdc, 1.6 * vin, 200e3)[0]["name"] == name


def test_no_buck_candidate_is_a_warning():
    e = dict(buck_fets=A.buck_select(A.BUCK, 300, 30, 6e-4, 10, 480, 200e3), buck=None, vds=480, ipk=10)
    assert "ningún MOSFET" in A._buck_text(e, "Auto", I18N("es").t)


def test_efficiency_with_gate_drive_and_driver_choice():
    d = ref()
    assert d["eta_tot"] == pytest.approx(d["po"] / (d["po"] / d["eta"] + d["pg"]), rel=1e-3)
    name, tj = A.build_data(d)["driver"]
    assert tj <= A.TJ_DRIVER and name == d["tf_driver"]
    hot = ref(f=10.1e6)                                  # a esta frecuencia el SOT-23 queda muy caliente
    assert A.build_data(hot)["driver"][0] != "UCC27517"


def test_band_and_tolerances():
    d = ref(fmin=7.0e6, fmax=7.3e6)
    po = [r["po"] for _, r in d["band"]]
    assert d["band"][0][0] == 7.0e6 and d["band"][-1][0] == 7.3e6
    assert po[0] > 5.5 and po[-1] < 4
    assert d["vpk"] + 3 < d["vpk_p95"] < d["vpk"] + 8
    with pytest.raises(A.DesignError):
        ref(fmin=8e6)


def test_coss_law_range_only_without_curve(monkeypatch):
    assert ref()["vpk_law"] is None
    m = dataclasses.replace(A.FETS["FQP13N10"], coss=100.0, coss_vj=.7, coss_m=.5, coss_curve=False)
    monkeypatch.setitem(A.FETS, "XTEST", m)
    lo, hi = (d := ref(fet="XTEST"))["vpk_law"]
    assert lo <= d["vpk"] <= hi and hi - lo > 2


@pytest.mark.parametrize("c", [86.9e-12, 299e-12, 572e-12, 1.23e-9, 4.4e-12])
def test_e24_pairs(c):
    assert sum(A.e24_pair(c)) == pytest.approx(c, rel=.02)


@needs_spice
def test_lead_inductance_reaches_the_netlist(tmp_path):
    d = ref(f=14e6, ld_nh=12)
    assert "Ld d di 1.2e-08" in A.netlist(d, True)
    assert .93 < spice(tmp_path, A.netlist(d, True))["pload"] / 5 < .98


def test_2n7000_rds_at_10v():
    assert A.FETS["2N7000"].rds_on == pytest.approx(5.0)
