"""Pruebas de la base mosfets.toml y de su cargador."""
import os

import pytest

import Amplifier_Class_E_Studio as A
import mosfets as M
from i18n import I18N

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOML = os.path.join(ROOT, "mosfets.toml")
SHEET_PARTS = {"BS170", "2N7000", "IRF510", "IRF520", "IRF530", "IRF540", "IRFZ44N", "FQP13N10",
               "RD16HHF1", "RD06HVF1", "BLF574", "IXFN55N50", "2SK2231", "MRF101AN", "IRFP250",
               "VN66AF"}


def _write(tmp_path, text):
    p = tmp_path / "test.toml"
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_all_sheet_parts_load():
    db = M.load_mosfets(TOML)
    assert SHEET_PARTS <= set(db)
    assert {"IRF630", "IRF640"} <= set(db)


def test_irf510_values_from_sheet():
    m = M.load_mosfets(TOML)["IRF510"]
    assert (m.vdss, m.id_a, m.ipm_a) == (100, 5.6, 20)
    assert m.rds_on == pytest.approx(0.54)
    assert m.coss == pytest.approx(81, rel=.02)          # curva de la figura 5 a 25 V
    assert m.coss_curve and m.tj_max == 175
    assert m.tf_s == pytest.approx(9.4e-9)
    assert m.estimated == ()


def test_pulsed_current_from_datasheet():
    assert M.load_mosfets(TOML)["IRF540"].ipm_a == 110


def test_every_fet_has_all_calculation_fields():
    raw = M._read(TOML)["mosfet"]
    assert {name: M.missing_fields(block) for name, block in raw.items() if M.missing_fields(block)} == {}
    db = M.load_mosfets(TOML)
    assert all(m.estimated == () and m.selectable and m.coss_curve and m.rg_ohm > 0 for m in db.values())
    assert A.FIELD_OPTIONS["fet"] == list(db)


def test_missing_fields_depend_on_mounting():
    assert "rthjc_c_w" in M.missing_fields({"package": "TO-220"})
    assert "rthjc_c_w" not in M.missing_fields({"package": "TO-92"})


def test_curve_agrees_with_table():
    # hojas cuya figura 5 se aparta más de 10 % de su propia tabla
    assert {name for name, m in M.load_mosfets(TOML).items() if m.coss_table} == {"IRF530", "IRF740", "IRF820", "IRF840"}


@pytest.mark.parametrize("fet, vcc, po", [("BS170", 12, .5), ("RD16HHF1", 12.5, 8), ("MRF101AN", 28, 50), ("BLF574", 28, 200)])
def test_formerly_incomplete_fets_design_without_missing_data(fet, vcc, po):
    d = A.design(7.1e6, vcc, po, 5, fet, 1, 200)
    checks = [k for k, _ in d["checks"]]
    assert d["solved"] and "warn_estimated" not in checks
    assert ("warn_vgs" in checks) == (fet != "BS170")
    text = A.t_build(d, "T50-2", I18N("es").t)
    assert "rg_ohm" in text and "ciss0_pf" in text and "tf_ns" not in text            # valores deducidos, nombrados en el informe


def test_derived_tf_not_listed_when_user_gives_it():
    d = A.design(7.1e6, 12, .5, 5, "BS170", 1, 200, tf_ns=5)
    assert d["derived"] == ("rg_ohm", "qgd_nc")


def test_fet_without_rds_not_selectable(tmp_path, monkeypatch):
    m = M.load_mosfets(_write(tmp_path, '[mosfet.XTEST]\nvdss_v = 60\nid_a = 1\ncoss_pf = 10\nqg_nc = 3\nrthjc_c_w = 5\n'))["XTEST"]
    assert not m.selectable
    monkeypatch.setitem(A.FETS, "XTEST", m)
    with pytest.raises(A.DesignError) as exc:
        A.design(7.1e6, 13.8, 5, 5, "XTEST", 1, 180)
    assert exc.value.key == "fet_no_rds"


def test_estimates_are_flagged(tmp_path, monkeypatch):
    text = '[mosfet.XTEST]\nvdss_v = 100\nid_a = 5\ncoss_pf = 80\nrds_on_ohm = 0.5\nciss_pf = 180\npd_w = 40\n'
    monkeypatch.setitem(A.FETS, "XTEST", M.load_mosfets(_write(tmp_path, text))["XTEST"])
    d = A.design(7.1e6, 13.8, 5, 5, "XTEST", 1, 180)
    assert "rthjc_c_w" in d["estimated"]
    assert "warn_estimated" in [k for k, _ in d["checks"]]


@pytest.mark.parametrize("line", ['derived = ["tf_ns"]', 'derived = "qg_nc"', 'derived = ["package"]', "vgs_max_v = 0"])
def test_bad_derived_and_vgs_rejected(tmp_path, line):
    base = '[mosfet.XTEST]\npackage = "TO-220"\nvdss_v = 80\nid_a = 4\ncoss_pf = 50\nqg_nc = 3\nrthjc_c_w = 2\n'
    with pytest.raises(M.MosfetDataError, match="XTEST"):
        M.load_mosfets(_write(tmp_path, base + line + "\n"))


def test_verified_fet_has_no_estimate_warning():
    d = A.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180)
    assert "warn_estimated" not in [k for k, _ in d["checks"]]


def test_obsolete_flag_warns():
    d = A.design(7.1e6, 13.8, 2, 5, "VN66AF", 1, 180)
    assert "warn_obsolete" in [k for k, _ in d["checks"]]


def test_missing_required_field_names_fet_and_field(tmp_path):
    path = _write(tmp_path, '[mosfet.XTEST]\nvdss_v = 60\nid_a = 1\n')
    with pytest.raises(M.MosfetDataError, match="XTEST.*coss_pf"):
        M.load_mosfets(path)


def test_unknown_key_rejected(tmp_path):
    path = _write(tmp_path, '[mosfet.XTEST]\nvdss_v = 60\nid_a = 1\ncoss_pf = 10\n'
                            'qg_nc = 3\nrthjc_c_w = 5\nvdsss = 60\n')
    with pytest.raises(M.MosfetDataError, match="XTEST.*vdsss"):
        M.load_mosfets(path)


@pytest.mark.parametrize("bad", ["vdss_v = -60", "vdss_v = true", 'vdss_v = "60"', "rds_on_ohm = 0"])
def test_invalid_values_rejected(tmp_path, bad):
    good = {"vdss_v": "60", "id_a": "1", "coss_pf": "10", "qg_nc": "3", "rthjc_c_w": "5"}
    key = bad.split(" = ")[0]
    good.pop(key, None)
    lines = [f"{k} = {v}" for k, v in good.items()] + [bad]
    path = _write(tmp_path, "[mosfet.XTEST]\n" + "\n".join(lines) + "\n")
    with pytest.raises(M.MosfetDataError, match="XTEST"):
        M.load_mosfets(path)


def test_new_fet_can_be_added(tmp_path):
    path = _write(tmp_path, '[mosfet.NEWFET]\nvdss_v = 80\nid_a = 4\ncoss_pf = 50\n'
                            'rds_on_ohm = 0.3\nciss_pf = 400\npd_w = 40\n')
    m = M.load_mosfets(path)["NEWFET"]
    assert m.selectable and m.vdss == 80
    assert m.qg_nc == pytest.approx(0.07 * 400)           # estimado desde Ciss
    assert m.rthjc == pytest.approx(125 / 40)              # estimado desde P_D y Tj máx = 150 °C
    assert set(m.estimated) == {"qg_nc", "tf_ns", "rthjc_c_w"}


def test_empty_database_rejected(tmp_path):
    with pytest.raises(M.MosfetDataError, match="mosfet"):
        M.load_mosfets(_write(tmp_path, "[meta]\nschema_version = 1\n"))


def test_junction_fit_recovers_curve(tmp_path):
    pts = [[v, 400 / (1 + v / .9) ** .42] for v in (0, 1, 5, 10, 25, 50)]
    text = ", ".join(f"[{v}, {c:.6f}]" for v, c in pts)
    path = _write(tmp_path, '[mosfet.CURVA]\nvdss_v = 80\nid_a = 4\ncoss_pf = 1\nqg_nc = 3\nrthjc_c_w = 2\n'
                            f'coss_points = [{text}]\n')
    m = M.load_mosfets(path)["CURVA"]
    for v, c in pts:
        fit = m.coss * (1 + m.coss_vds / m.coss_vj) ** m.coss_m / (1 + v / m.coss_vj) ** m.coss_m
        assert fit == pytest.approx(c, rel=0.03)


def test_bad_curve_and_mount_rejected(tmp_path):
    base = '[mosfet.XTEST]\nvdss_v = 80\nid_a = 4\ncoss_pf = 50\nqg_nc = 3\nrthjc_c_w = 2\n'
    for line in ("coss_points = [[1, 2]]", 'mount = "pared"', "coss_m = 1.5"):
        with pytest.raises(M.MosfetDataError, match="XTEST"):
            M.load_mosfets(_write(tmp_path, base + line + "\n"))


def test_mounting_follows_package():
    db = M.load_mosfets(TOML)
    assert (db["BS170"].mount, db["2SK2231"].mount, db["IRF510"].mount) == ("air", "pcb", "heatsink")
    assert db["BS170"].rthja == 150


@pytest.mark.parametrize("fet, attr, value", [
    ("IRF630", "qg_nc", 43), ("IRF540", "tf_s", 43e-9), ("IXFN55N50", "rds_on", 0.09),
    ("IXFN55N50", "id100_a", 36), ("BLF574", "tj_max", 225), ("RD16HHF1", "rthjc", 2.2), ("IRFZ44N", "pd_w", 94), ("IRF520", "pd_w", 60)])
def test_datasheet_values(fet, attr, value):
    assert getattr(M.load_mosfets(TOML)[fet], attr) == pytest.approx(value)


@pytest.mark.parametrize("fet, field, value", [("RD06HVF1", "pd_w", 27.8), ("RD06HVF1", "id_a", 3), ("RD06HVF1", "tj_max", 150),
                                               ("2N7000", "rds_on", 5), ("IRF640", "pd_w", 125)])
def test_more_datasheet_values(fet, field, value):
    assert getattr(M.load_mosfets(TOML)[fet], field) == pytest.approx(value)


@pytest.mark.parametrize("fet, points", [
    ("IRF510", {1: 298, 10: 124, 50: 59}), ("IRF530", {1: 1284, 10: 499, 50: 232}), ("IRF640", {1: 2325, 10: 789, 50: 244})])
def test_coss_law_follows_datasheet_curve(fet, points):
    m = M.load_mosfets(TOML)[fet]
    for v, c in points.items():
        law = m.coss * ((1 + m.coss_vds / m.coss_vj) / (1 + v / m.coss_vj)) ** m.coss_m
        assert law == pytest.approx(c, rel=0.06)


def test_buck_and_driver_tables():
    buck, drivers = M.load_buck(TOML), M.load_drivers(TOML)
    assert {"Si2308BDS", "CSD18537NKCS", "IRFB4212", "IRFB4019", "IRFB5620"} <= set(buck)
    assert drivers["UCC27517"]["rthja_c_w"] == pytest.approx(217.6)


def test_buck_errors_name_the_block(tmp_path):
    good = {k: 1 for k in M.BUCK_REQUIRED}
    text = lambda d: "[buck.XQ]\n" + "\n".join(f"{k} = {v}" for k, v in d.items()) + "\n"
    assert M.load_buck(_write(tmp_path, text(good)))["XQ"]["qg_nc"] == 1
    for bad in (dict(good, erratum=1), dict(good, qg_nc=-1), {k: v for k, v in good.items() if k != "qrr_nc"}):
        with pytest.raises(M.MosfetDataError, match="XQ"):
            M.load_buck(_write(tmp_path, text(bad)))
