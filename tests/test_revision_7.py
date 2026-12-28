"""Pruebas de aceptación de REVISION_TECNICA_7.md."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

import Amplifier_Class_E_Studio as app
from i18n import I18N

ROOT = os.path.dirname(os.path.abspath(app.__file__))
needs_spice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="sin ngspice")


def spice(text, path):
    path.write_text(text)
    out = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True, timeout=400).stdout
    return {m[1]: float(m[2]) for m in re.finditer(r"^(\w+)\s*=\s*([-\d.eE+]+)", out, re.M)}


@pytest.mark.parametrize("fet,f,vcc,po,watts", [                    # L01: disipación del VDMOS de ngspice
    ("IRF540N", 3.5e6, 14, 30, 2.95), ("IRF540", 3.6e6, 14, 30, 3.66), ("IRF530", 7.1e6, 20, 25, 2.54),
    ("IRF640", 3.6e6, 28, 30, 1.73), ("IRFP250N", 1.85e6, 30, 80, 4.77), ("IRF510", 7.1e6, 13.8, 5, .42)])
def test_fet_dissipation_includes_the_real_gate(fet, f, vcc, po, watts):
    d = app.design(f, vcc, po, 5, fet, 1, 200, core="2×T200-2")
    assert app.build_data(d)["pd"] == pytest.approx(watts, rel=.15)


@needs_spice
@pytest.mark.parametrize("f,po", [(2.85e6, 26.8), (4.75e6, 43.9)])   # L02
def test_vdmos_netlist_uses_the_solver_coss(f, po, tmp_path):
    d = app.design(f, 69.7, po, 5, "IRF840", 1, 200, core="2×T200-2")
    r = spice(app.netlist(d, True, vdmos=True), tmp_path / "v.cir")
    assert r["vdpk_a"] == pytest.approx(r["vdpk_b"], rel=.01)
    assert r["vdpk"] == pytest.approx(d["vpk"], rel=.03)


@pytest.mark.parametrize("fet,f,po", [("IRF640", 3.6e6, 38.4), ("IRF840", 1.85e6, 42.3), ("IRF630", 7.1e6, 26.3)])
def test_announced_voltage_keeps_the_margin(fet, f, po):              # L03
    vmax = app.fet_limits(fet, 28, f, 1)["vmax"]
    d = app.design(f, vmax, po, 5, fet, 1, 200, core="2×T200-2")
    assert d["vpk"] <= .88 * d["vds"]


def test_drive_power_of_large_gates():                                # L04
    assert app.design(3.6e6, 14, 30, 5, "IRF540", 1, 200, core="2×T200-2")["pg"] == pytest.approx(2.0, rel=.12)


def test_coss_range_covers_both_sides():                              # L05
    d = app.design(2.85e6, 69.7, 26.8, 5, "IRF840", 1, 200, core="2×T200-2")
    assert d["coss_ext"]["vpk"][1] > 1.05 * d["vpk"]


def test_source_tab_needs_no_insulator():                             # L06
    for name in ("RD16HHF1", "RD06HVF1", "MRF101AN", "BLF574"):
        assert app.FETS[name].tab == "source"
    assert app.FETS["IRF510"].tab == "drain"


def test_coss_limit_follows_ql():                                     # L08
    top = [app.freq_range("IRF640", 28, 20, 1, ql, feed="RFC")["limits"]["coss"] for ql in (5, 10, 20)]
    assert top[1] == pytest.approx(.9 * top[0], rel=.04) and top[2] == pytest.approx(.84 * top[0], rel=.04)


def test_calculation_imports_without_tkinter():                       # L10
    code = ("import sys, runpy; sys.modules['tkinter'] = None; sys.path.insert(0, 'tests'); import importlib.util as u; "
            "f = u.find_spec; u.find_spec = lambda n, *a: None if n in ('tkinter', 'customtkinter') else f(n, *a); "
            "del sys.modules['tkinter']; import conftest, Amplifier_Class_E_Studio")
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True).returncode == 0


def test_translations_stay_aligned():                                 # no debe cambiar
    es, en = (json.load(open(f"{ROOT}/translations/{k}.json", encoding="utf-8")) for k in ("es", "en"))
    assert es.keys() == en.keys()


def test_solver_does_not_change():                                    # no debe cambiar
    d = app.design(2.85e6, 69.7, 26.8, 5, "IRF840", 1, 200, core="2×T200-2")
    assert d["solved"] and d["vpk"] == pytest.approx(366, rel=.01)


# ---------------------------------------------------------------- modelo de compuerta y canal
@needs_spice
@pytest.mark.parametrize("fet,f,vcc,po", [("IRF510", 7.1e6, 13.8, 5), ("IRF640", 3.6e6, 28, 30), ("IRF540N", 3.5e6, 14, 30)])
def test_gate_model_agrees_with_the_vdmos_netlist(fet, f, vcc, po, tmp_path):
    d = app.design(f, vcc, po, 5, fet, 1, 200, core="2×T200-2")
    text = re.sub(r"^M1 (\w+) g s FET", r"Vsd \1 dm 0\nM1 dm g s FET", app.netlist(d, True, vdmos=True), flags=re.M)
    span = f"FROM={280 / f:.9g} TO={300 / f:.9g}"
    r = spice(text.replace(".end\n", f".meas tran pfet AVG par('v(d)*i(Vsd)') {span}\n"
                                     f".meas tran pdrv AVG par('-v(gd)*i(Vg)') {span}\n.end\n"), tmp_path / "g.cir")
    g = d["gate"]
    assert g["p_fet"] == pytest.approx(r["pfet"], rel=.12) and g["p_drive"] == pytest.approx(r["pdrv"], rel=.08)
    assert g["po"] == pytest.approx(r["pload"], rel=.03) and g["vpk"] == pytest.approx(r["vdpk"], rel=.03)


def test_slow_gate_reaches_the_report_and_the_heatsink():
    d = app.design(3.5e6, 14, 30, 5, "IRF540N", 1, 200, core="2×T200-2")
    b = app.build_data(d)
    assert d["pgate"] > 1 and b["pd"] > d["pcon"] + d["psw"] + d["pgate"]
    assert b["pd3"] > b["pd2"] > b["pd"]
    for lang in ("es", "en"):
        t = I18N(lang).t
        text = app.t_design(d, t) + app.t_build(d, "2×T200-2", t)
        assert f"{d['pgate']:.2f} W" in text and "{" not in text


def test_fets_without_vdmos_data_say_so():
    d = app.design(12e6, 12, 3, 5, "2SK2231", 1, 200, core="T106-6")
    assert d["solved"] and d["gate"] is None and d["pgate"] == 0
    assert "warn_gate_model" in [k for k, _ in d["checks"]]
    assert app.t_eer(d, "SSB", 2, 3e3, 2.7e3, -30, 250e3, I18N("es").t).count("Interruptor ideal") == 1


def test_low_supply_gain_stops_falling():
    d = app.design(3.6e6, 28, 30, 5, "IRF640", 1, 200, core="T106-2")
    gain = [g for _, g, _, _ in app.supply_sweep(d, 2.8)[0]]
    assert min(gain) > -.8 and gain[-1] > min(gain)


def test_power_limit_allows_for_the_slow_gate(monkeypatch):
    real = app.power_limit("IRF540N", 14, 2.5e6)["po"]
    monkeypatch.setattr(app, "GATE_FIT", (0.0, 1.0, 1.0))
    assert real < app.power_limit("IRF540N", 14, 2.5e6)["po"]


def test_ferrite_choke_flux_is_reported():
    d = app.design(1.85e6, 40, 60, 5, "IRF640", 1, 200, core="2×T200-2")
    assert d["l1"]["b"] > app.B_RFC and "warn_rfc_flux" in [k for k, _ in d["checks"]]


def test_source_tab_is_mounted_without_insulator():
    d = app.design(7.1e6, 11, 6, 5, "RD16HHF1", 1, 200)
    assert d["rth_cs"] == app.RTH_CS["Direct"] and app.interface_rth("IRF510", "Mica") == app.RTH_CS["Mica"]
    assert I18N("es").t("tim_note_source") in app.t_build(d, "T50-2", I18N("es").t)
