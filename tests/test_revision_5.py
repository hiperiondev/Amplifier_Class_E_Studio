"""Pruebas de aceptación de REVISION_TECNICA_5.md. Copiar a tests/."""
import json
import math
import os
import re

import pytest

import Amplifier_Class_E_Studio as app
import nlsolver

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def keys(d):
    return [k for k, _ in d["checks"]]


def texts(lang):
    with open(os.path.join(ROOT, "translations", lang + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


def warning_keys():
    with open(os.path.join(ROOT, "Amplifier_Class_E_Studio.py"), encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def _checks(d):"):src.index("def _currents(d):")]
    return sorted(set(re.findall(r'"(warn_\w+)"', body)))


def test_rfc_field_uses_real_dc_current():                       # J02
    d = app.design(3.6e6, 20.6, 10.5, 3.2, "IRF520", 1, 180, core="T68-2")
    l1 = d["l1"]
    le = app.FERRITES[l1["core"].split("×")[-1]][1]
    real = .4 * math.pi * l1["N"] * d["idc"] / le
    assert l1["h"] == pytest.approx(real, rel=.03)
    assert real <= l1["hmax"] * 1.03 or "warn_rfc_sat" in keys(d)


def test_drain_current_limit_is_rms():                           # J03
    d = app.design(3.6e6, 15, 22.5, 5.6, "IRF510", 1, 180, core="T68-2")
    st = nlsolver.simulate(d["nl"], d["x0"], 720)
    irms = math.sqrt(sum(i * i for i in st["isw"]) / len(st["isw"]))
    assert d["idc"] < d["idc_max"] < irms
    assert "warn_idc" in keys(d)


def test_gate_resistance_gives_the_target_transition():        # J04
    d = app.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180)
    cg = d["qg"] / app.VGS_DRIVE
    assert math.log(9) * app.build_data(d)["rg_max"] * cg * d["f"] <= 1.01 * app.GATE_T


def test_only_one_reason_when_lpf_blocks_the_design():           # J08
    d = app.design(7.1e6, 20.2, 57.2, 8.6, "IRF640", 1, 120, core="T68-2", tf_ns=36)
    assert not d["solved"]
    assert len({"warn_lpf", "warn_solver", "warn_retune", "warn_coss"} & set(keys(d))) == 1


def test_no_numbers_when_fall_time_exceeds_half_period():        # J09
    d = app.design(14.1e6, 7.9, 2.36, 3.5, "2SK2231", 1, 120, core="T50-6", poles=5, tf_ns=55)
    assert d["f"] * d["tf"] >= .5
    assert d["sim"] is None and "warn_ftf" in keys(d)


@pytest.mark.parametrize("lang", ["es", "en"])
def test_every_warning_has_a_fix_text(lang):                     # J01
    t = texts(lang)
    missing = [k for k in warning_keys() if not t.get("fix_" + k[5:], "").strip()]
    assert not missing


def test_every_shown_warning_carries_its_fix():                  # J01
    tr = lambda k, **kw: texts("es")[k].format(**kw)
    d = app.design(1.85e6, 40, 60, 5, "IRFP250", 1, 180)
    report = app.t_design(d, tr)
    assert d["checks"] and report.count("→") >= len(d["checks"])
    assert "{" not in report


def test_suggested_vdd_clears_voltage_warnings():                # J01
    d = app.design(3.6e6, 25.5, 7.8, 3.9, "IRF510", 1, 180, core="T68-2", tf_ns=9.4)
    assert "warn_vds_break" in keys(d)
    worst = max(d["vpk"], d["vpk_p95"])
    swr = max(q["vpk"] for _, q in d["vswr"])
    vdd = .97 * d["vcc"] * min(1, .8 * d["vds"] / max(worst, swr))
    again = app.design(3.6e6, round(vdd, 1), 7.8, 3.9, "IRF510", 1, 180, core="T68-2", tf_ns=9.4)
    assert again["solved"] and not [k for k in keys(again) if k.startswith("warn_vds")]


@pytest.mark.parametrize("f, po, lim", [(7.1e6, 5, 50), (7.1e6, .5, 43), (50e6, 100, 60)])
def test_harmonic_limit_depends_on_band_and_power(f, po, lim):   # J07
    assert app.harm_limit(f, po) == lim


def test_coss_beyond_datasheet_is_reported_as_a_range():         # J05
    d = app.design(1.85e6, 40, 60, 5, "IRFP250", 1, 180)
    low, high = d["coss_ext"]["vpk"]
    assert low == pytest.approx(160, abs=3) and d["vpk"] < high < 1.03 * d["vpk"]
    wide = app.design(3.23e6, 68.3, 20.34, 6.7, "IRF830", 1, 200, core="T200-2", poles=5)
    assert "warn_coss_range" in keys(wide)


def test_suggested_toroid_clears_every_coil_warning():           # J11
    d = app.design(1.85e6, 40, 60, 5, "IRFP250", 1, 180)
    core = app._core_for(d)
    again = app.design(1.85e6, 40, 60, 5, "IRFP250", 1, 180, core=core)
    assert not {"warn_coil_temp", "warn_coil_flux", "warn_coil_layer"} & set(keys(again))


def test_spice_is_refused_without_a_model():                     # J09
    d = app.design(14.1e6, 7.9, 2.36, 3.5, "2SK2231", 1, 120, core="T50-6", poles=5, tf_ns=55)
    with pytest.raises(app.DesignError):
        app.netlist(d)


def test_tried_solutions_report_each_change():                   # J11
    tr = lambda k, **kw: texts("es")[k].format(**kw) if kw else texts("es")[k]
    d = app.design(1.85e6, 40, 60, 5, "IRFP250", 1, 180)
    lines = app.try_solutions(d, tr)
    assert any(line.startswith("✓") for line in lines) and not any("{" in line for line in lines)
