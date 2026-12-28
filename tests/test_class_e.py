"""Pruebas de cálculo de Clase-E Studio.

Ejecutar desde la carpeta del proyecto:  python3 -m pytest tests -q
"""
import math
import os
import re
import shutil
import subprocess
import json

import pytest

import Amplifier_Class_E_Studio as A
import schematics
from i18n import I18N

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T_ES = I18N("es").t
T_EN = I18N("en").t


def _design(po=5, ql=5, fet="IRF510", n=1, f=7.1e6, vcc=13.8, qu=180, rl=50, **kw):
    return A.design(f, vcc, po, ql, fet, n, qu, rl, **kw)


# --- Solver exacto: ZVS+ZdVS y potencia -----------------------
@pytest.mark.parametrize("ql", [2, 2.5, 3, 5, 8, 10])
def test_solver_zvs_and_power_for_QL_range(ql):
    d = _design(po=5, ql=ql)
    assert d["solved"], "el solver debe converger en el rango de QL del audit"
    assert abs(d["sim"]["zvs"]) / d["vcc"] < 1e-2          # |vds_on| < 1 % Vcc
    assert abs(d["sim"]["po"] / d["po"] - 1) < 1e-2        # |P/Po − 1| < 1 %


@pytest.mark.parametrize("args", [
    dict(po=5, fet="IRF510"), dict(po=10, f=7.1e6, fet="IRF520"),
    dict(po=20, f=3.6e6, vcc=24), dict(po=5, f=3.6e6)])
def test_design_matches_sim(args):
    d = _design(**args)
    assert d["solved"]
    assert abs(d["sim"]["po"] / d["po"] - 1) < 0.02
    assert abs(d["sim"]["zvs"]) / d["vcc"] < 0.03


def losses(d):
    """Suma de las pérdidas que el solver simula, incluida la del LPF."""
    s = d["sim"]
    return sum(s[k] for k in ("p_ron", "p_off", "p_on", "p_diode", "p_l1", "p_l2", "p_lm", "p_c2", "p_cm")) \
        + s["po_stage"] - s["po"]


def test_energy_balance_of_solver():
    """Pdc = Po en la antena + todas las pérdidas (conservación de energía)."""
    d = _design(po=5, ql=5)
    assert d["sim"]["po"] + losses(d) == pytest.approx(d["vcc"] * d["sim"]["idc"], rel=2e-3)


def test_ideal_ron_coefficient_analytic():
    """Isw,rms²/Idc² = 2,367 con la forma de onda ideal de Sokal."""
    v, i = A.waveforms({"vcc": 1.0, "idc": 1.0})
    i = i[:720]
    ratio = (sum(x * x for x in i) / 720) / (sum(i) / 720) ** 2
    assert abs(ratio - 2.367) < 0.01


def test_solver_nonconvergence_is_reported_not_silent():
    """100 W con 1×IRF510: sin η = 0 % ni Rth < 0 sin aviso."""
    d = _design(po=100)
    assert d["eta"] > 0.1
    keys = [k for k, _ in d["checks"]]
    if not d["solved"]:
        assert d["fail"] and d["fail"] in keys
    assert keys, "debe haber advertencias"
    assert "warn_rth" in keys or "warn_pcon" in keys


def test_infeasible_checks_present():
    d = _design(po=100)
    keys = {k for k, _ in d["checks"]}
    assert {"warn_pcon", "warn_idc"} & keys


def test_ftf_marks_efficiency_unreliable():
    d = _design(po=5, f=28e6, tf_ns=9.4)
    assert ("warn_ftf" in [k for k, _ in d["checks"]])
    assert "no fiable" in T_ES("eta_unreliable") or "unreliable" in T_EN("eta_unreliable")
    assert "no fiable" in A.t_design(d, T_ES)


# --- Validaciones -----------------------------------------------------
def test_qu_must_exceed_ql():
    with pytest.raises(A.DesignError) as e:
        A.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 4, 50)
    assert e.value.key == "qu_le_ql"


def test_ql_minimum_is_two():
    with pytest.raises(A.DesignError) as e:
        A.design(7.1e6, 13.8, 5, 1.79, "IRF510", 1, 180, 50)
    assert e.value.key == "ql_min"


def test_non_integer_parallel_fets():
    with pytest.raises(A.DesignError) as e:
        A.design(7.1e6, 13.8, 5, 5, "IRF510", 1.5, 180, 50)
    assert e.value.key == "n_int"


# --- Psw, pérdidas y Ron ----------------------------------------
def test_conduction_loss_matches_sokal_coefficient():
    """La pérdida simulada en Ron queda cerca de 1,365·Ron·I_RF²."""
    d = _design(po=5, ql=5)
    assert d["pcon"] == pytest.approx(1.365 * d["ron"] * d["sim"]["rms2"] ** 2, rel=0.15)


def test_tf_values_match_datasheet():
    assert A.FETS["IRF510"].tf_s == pytest.approx(9.4e-9)
    assert A.FETS["IRF520"].tf_s == pytest.approx(20e-9)
    assert A.FETS["IRF530"].tf_s == pytest.approx(24e-9)


# --- Núcleos y bobinado -----------------------------------------
def test_mlt_t37_is_per_turn_length():
    assert 1.3 <= A.mlt_cm("T37-6", 26) <= 1.7


def test_wire_length_order_of_magnitude():
    # T37-6, N = 11, AWG26 ≈ 21 cm (±10 %) según el audit
    length = 11 * A.mlt_cm("T37-6", 26) + 5
    assert 18.9 <= length <= 23.1


def test_t106_area_matches_micrometals():
    assert A.CORES["T106-6"][4] == pytest.approx(0.659)


# --- EER -------------------------------------------------------------
def test_eer_buck_ripple_and_names():
    d = _design(po=5)
    e = A.eer_data(d, 1.0, 3000, 3000, -40, 200e3)
    assert e["ipk"] > d["idc"]          # rizado incluido, ya no 1,5·Idc
    assert e["comp"][3] == pytest.approx(A.BW_G[e["order"]][3] / (2 * math.pi * e["fc"] * e["rdc"]), rel=1e-9)
    text = A.t_eer(d, "SSB", 1.0, 3000, 3000, -40, 200e3, T_ES)
    assert "Lb1" in text and "Cb4" in text and "Cb2" in text and "Lb3" in text


def test_eer_decoupling_note():
    d = _design(po=5)
    txt = A.t_parts(d, "T50-2", T_ES)
    assert "Cb4" in txt and "En EER quitar los 100 µF" in txt


# --- LPF -------------------------------------------------------------
def test_lpf_uses_user_selected_core():
    d = _design(po=5)
    _, elements, _ = A.lpf_data(d, 7, "T106-6")
    cores = {el[-1] for el in elements if el[0] == "L"}
    assert cores == {"T106-6"}


def test_lpf_default_core_rule_kept():
    d = _design(po=5, f=14e6)
    _, elements, _ = A.lpf_data(d, 5)
    assert {el[-1] for el in elements if el[0] == "L"} == {"T50-6"}


# --- Netlist ------------------------------------------------------------
def test_netlist_has_meas_options_and_body_diode():
    d = _design(po=5, ql=5)
    net = A.netlist(d)
    for token in (".options", ".meas tran pload", ".meas tran pdc", ".meas tran vdpk",
                  ".meas tran vdon", "Dbody 0 d DBODY", "RL2s a a2"):
        assert token in net


def test_netlist_without_L_network_has_no_Lm():
    d = dict(_design(po=5, ql=5), lm=0.0, cm=0.0, up=False)   # R = RL: sin red L
    net = A.netlist(d)
    assert "Lm " not in net and "Cm " not in net


# --- Textos, claves de traducción y esquemas -------------------------
def _keys_used():
    src = ""
    for name in ("Amplifier_Class_E_Studio.py", "schematics.py"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            src += fh.read()
    keys = set(re.findall(r'(?:\btr|\bt)\(\s*"([a-z_0-9]+)"', src))
    keys |= set(re.findall(r'"(warn_[a-z_0-9]+|sim_[a-z_0-9]+|eta_unreliable|coil_[a-z_0-9]+|err_[a-z_0-9]+)"', src))
    return keys


def test_translation_files_have_same_keys():
    es = json.load(open(os.path.join(ROOT, "translations", "es.json"), encoding="utf-8"))
    en = json.load(open(os.path.join(ROOT, "translations", "en.json"), encoding="utf-8"))
    assert set(es) == set(en)


def test_every_used_key_exists_in_both_languages():
    es = json.load(open(os.path.join(ROOT, "translations", "es.json"), encoding="utf-8"))
    en = json.load(open(os.path.join(ROOT, "translations", "en.json"), encoding="utf-8"))
    missing = {k for k in _keys_used() if k not in es or k not in en}
    assert not missing, missing


def test_full_text_pipeline_in_both_languages():
    d = _design(po=5, ql=5)
    for t in (T_ES, T_EN):
        assert "Traceback" not in A.t_design(d, t)
        A.t_parts(d, "T50-2", t)
        A.t_lpf(d, 7, t, "T50-2")
        A.t_eer(d, "AM", 1.0, 3000, 3000, -40, 200e3, t)
        A.t_build(d, "T50-2", t)
        sheets = A.build_sheets(d, "T50-2", 7, 1.0, 3000, 3000, -40, 200e3, t)
        for s in sheets.values():
            assert schematics.to_svg(s).startswith("<svg")


def test_missing_key_is_reported(capsys):
    i = I18N("es")
    assert i.t("clave_que_no_existe") == "clave_que_no_existe"
    assert "clave de traducción ausente" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice no instalado")
def test_netlist_ngspice_power():
    d = _design(po=5, ql=5)
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as fh:
        fh.write(A.netlist(d, True))
        path = fh.name
    out = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True, timeout=300).stdout
    m = re.search(r"pload\s*=\s*([0-9.eE+-]+)", out)
    assert m, out[-500:]
    assert abs(float(m.group(1)) / d["sim"]["po"] - 1) < 0.01
