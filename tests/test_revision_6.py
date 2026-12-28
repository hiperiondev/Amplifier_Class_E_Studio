"""Pruebas de aceptación de REVISION_TECNICA_6.md."""
import dataclasses
import math
import re
import shutil
import subprocess

import pytest

import Amplifier_Class_E_Studio as app
import mosfets
from i18n import I18N


def keys(d):
    return [k for k, _ in d["checks"]]


def test_irf510_at_20_m_uses_the_real_current_fall():
    d = app.design(14.1e6, 13.8, 5, 5, "IRF510", 1, 180, core="T50-6")
    assert d["solved"] and d["feed"] == "rfc"
    assert d["vpk"] == pytest.approx(58.5, rel=.05)
    assert "warn_ftf" not in keys(d)


def test_default_design_has_no_gate_warning():
    assert "warn_rg" not in keys(app.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180))


def test_drive_power_with_zvs():
    d = app.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180)
    assert .28 < d["pg"] < .42


def test_coss_follows_the_datasheet_points():
    d = app.design(3.6e6, 14, 3, 5, "IRF830", 1, 180, core="T130-2")
    cap = app.nlsolver._cap(dict(d["nl"], C1x=0.0))
    for v, c in app.FETS["IRF830"].coss_points:
        assert cap(v) == pytest.approx(c * 1e-12, rel=.03)


def test_resistance_exponents_from_the_datasheet():
    db = mosfets.load_mosfets()
    for fet, value in {"IRF510": 2.15, "IRF540": 1.95, "IRF640": 2.2, "IRFP250": 2.55}.items():
        assert db[fet].rds_t_exp == pytest.approx(value, abs=.06)


def test_driver_limit_comes_from_the_database():
    assert app.DRIVER_IMAX == max(q["ipk_a"] for q in app.DRIVERS.values())


def test_solver_still_agrees_with_itself():
    d = app.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180, tf_ns=2)
    assert d["solved"] and d["vpk"] == pytest.approx(52.7, rel=.02)


# ---------------------------------------------------------------- tiempo de caída
def test_fall_time_follows_driver_current_and_paralleling():
    m = app.FETS["IRF540"]
    t = app.fall_time(m, 8, 1, 1)
    vgp = m.vth + 8 / m.gfs
    assert t == pytest.approx((m.rg_ohm + 1) * m.ciss0 * 1e-12 * math.log(vgp / m.vth) + m.ls_nh * 1e-9 * 8 / vgp)
    assert app.fall_time(m, 16, 1, 1) > t and app.fall_time(m, 8, 1, 3) > t
    assert app.fall_time(m, 16, 2, .5) == pytest.approx(t)               # el doble de FET, corriente y driver
    assert app.fall_time(m, .001, 1, 1) == app.TF_MIN


def test_entered_fall_time_wins_and_missing_data_falls_back(monkeypatch):
    args = (3.6e6, 14, 20, 5, "IRF530", 1, 180)
    kw = dict(core="T130-2")
    est, user = app.design(*args, **kw), app.design(*args, tf_ns=20, **kw)
    assert est["tf_src"] == "drive" and user["tf_src"] == "user" and user["tf"] == pytest.approx(25e-9)
    assert est["tf"] == pytest.approx(app.fall_time(app.FETS["IRF530"], est["ioff"], 1, est["rdrv"]), rel=app.TF_TOL)
    monkeypatch.setitem(app.FETS, "IRF530", dataclasses.replace(app.FETS["IRF530"], gfs=0.0))
    sheet = app.design(*args, **kw)
    assert sheet["tf_src"] == "sheet" and sheet["tf"] == pytest.approx(1.25 * app.FETS["IRF530"].tf_s)


# ---------------------------------------------------------------- estabilidad
UNSTABLE = dict(f=3.23e6, vcc=68.3, po=20.34, ql=6.7, fet="IRF830", n=1, qu=200, core="T200-2", poles=5, tf_ns=16)


def test_spectral_radius():
    assert app.nlsolver.spectral_radius([[0, 1], [-.81, 0]]) == pytest.approx(.9, rel=1e-3)
    assert app.nlsolver.spectral_radius([[-1.1, 5], [0, .2]]) == pytest.approx(1.1, rel=1e-3)


def test_unstable_regime_is_rejected_with_its_cause():
    d = app.design(**UNSTABLE)
    assert d["floquet"] > 1 and not d["solved"]
    assert d["fail"] == "warn_unstable" and keys(d)[0] == "warn_unstable"
    lower = app.design(**dict(UNSTABLE, vcc=50))
    assert lower["solved"] and lower["floquet"] < 1


# ---------------------------------------------------------------- pérdidas, compuerta y drivers
def test_coss_loss_uses_its_own_q():
    a, b = (app.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180, qoss=q) for q in (200, 100))
    assert b["pcoss"] == pytest.approx(2 * a["pcoss"], rel=.01) and b["pcap"] == pytest.approx(a["pcap"], rel=.01)
    assert app.build_data(b)["pd"] - app.build_data(a)["pd"] == pytest.approx(a["pcoss"], rel=.05)
    with pytest.raises(app.DesignError):
        app.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180, qoss=0)


def test_dual_drivers_count_both_channels():
    raw = mosfets.load_drivers()
    assert raw["UCC27524A"]["channels"] == 2
    assert app.DRIVERS["UCC27524A"]["ipk_a"] == 2 * raw["UCC27524A"]["ipk_a"]
    assert app.DRIVERS["UCC27517"]["ipk_a"] == raw["UCC27517"]["ipk_a"]


def test_gate_warnings_by_share_of_the_period():
    found = {}
    for f in (3.6e6, 10.1e6, 14.1e6):
        d = app.design(f, 13.8, 5, 5, "IRF510", 1, 180, core="T50-6")
        share = app.build_data(d)["share"]
        found[f] = [k for k in keys(d) if k.startswith("warn_rg")]
        assert found[f] == (["warn_rg_slow"] if share > app.GATE_TMAX else ["warn_rg"] if share > app.GATE_WARN else [])
    assert list(found.values()) == [[], ["warn_rg"], ["warn_rg_slow"]]


def test_typical_fet_is_part_of_the_sensitivity():
    d = app.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180)
    assert d["ron_sens"]["po"] > d["sim"]["po"] and d["ron_sens"]["eta"] > d["eta"]
    assert "Ron ×0.6" in app.t_design(d, I18N("es").t)


def test_every_fet_has_the_gate_data():
    fields = ("qgd_nc", "gfs_s", "vth_v", "ciss0_pf", "ls_nh", "ft_mhz")
    raw = mosfets._read(mosfets.DEFAULT_PATH)["mosfet"]
    assert {n: [k for k in fields if k not in b] for n, b in raw.items() if any(k not in b for k in fields)} == {}
    for name, b in raw.items():
        assert b["ft_mhz"] == pytest.approx(b["gfs_s"] / (2 * math.pi * b["ciss_pf"] * 1e-6), rel=.05), name
        assert b["ciss0_pf"] >= b["ciss_pf"] and b["qgd_nc"] < b["qg_nc"], name


# ---------------------------------------------------------------- ngspice
def spice(text, tmp_path):
    path = tmp_path / "a.cir"
    path.write_text(text, encoding="utf-8")
    out = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True, timeout=300).stdout
    return {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-+\d.eE]+)", out, re.M)}


needs_ngspice = pytest.mark.skipif(not shutil.which("ngspice"), reason="sin ngspice")


@needs_ngspice
@pytest.mark.parametrize("args, core", [((7.1e6, 13.8, 5, 5, "IRF510", 1, 180), "T50-2"), ((3.6e6, 28, 30, 5, "IRF640", 1, 180), "T200-2"),
                                        ((1.85e6, 60, 100, 5, "IRF840", 1, 180), "T200-2")])
def test_switch_and_vdmos_netlists_agree_with_the_solver(args, core, tmp_path):
    d = app.design(*args, core=core)
    ideal = spice(app.netlist(d, True), tmp_path)
    assert ideal["vdpk"] == pytest.approx(d["vpk"], rel=.01) and ideal["pload"] == pytest.approx(d["sim"]["po"], rel=.01)
    assert ideal["vdpk_a"] == pytest.approx(ideal["vdpk_b"], rel=.01)
    fet = spice(app.netlist(d, True, vdmos=True), tmp_path)
    assert fet["vdpk"] == pytest.approx(d["vpk"], rel=.05) and fet["pload"] == pytest.approx(d["sim"]["po"], rel=.08)


@needs_ngspice
def test_unstable_design_alternates_peaks_in_spice(tmp_path):
    r = spice(app.netlist(app.design(**UNSTABLE), True), tmp_path)
    assert abs(r["vdpk_a"] / r["vdpk_b"] - 1) > .01


def test_vdmos_netlist_needs_the_data():
    d = app.design(7.1e6, 12, .5, 5, "BS170", 1, 200)
    with pytest.raises(app.DesignError) as exc:
        app.netlist(d, True, vdmos=True)
    assert exc.value.key == "no_vdmos"
