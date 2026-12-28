"""Pestaña de configuración, escalas y textos de la interfaz (sin abrir ventanas)."""
import json
from pathlib import Path

import Amplifier_Class_E_Studio as A
from i18n import I18N


def test_config_tab_sits_between_theory_and_design():
    k = A.TAB_NAMES.index("config")
    assert A.TAB_NAMES[k - 1:k + 2] == ("theory", "config", "design")


def test_every_field_is_in_one_group_with_default_and_label():
    keys = [k for group in A.CONFIG_GROUPS.values() for k in group]
    assert len(keys) == len(set(keys)) and set(keys) == set(A.FIELD_DEFAULTS) == set(A.FIELDS)
    for lang in ("es", "en"):
        texts = json.loads((Path(A.__file__).parent / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
        assert {f"field_{k}" for k in keys} | {f"cfg_{g}" for g in A.CONFIG_GROUPS} <= set(texts)
        names = [texts[f"tab_{k}"] for k in A.TAB_NAMES]
        assert len(names) == len(set(names))


def test_scales_offered_fit_the_window():
    assert A.fitting_scales(160) == [80, 90, 100, 125, 150]
    assert A.fitting_scales(1000) == list(A.SCALES)
    assert A.fitting_scales(40) == [80]


def test_html_report_has_only_result_sections():
    t = I18N("es").t
    d = A.design(7.1e6, 13.8, 5, 5, "IRF510", 1, 180, 50)
    sheets = A.build_sheets(d, "T50-2", 7, 1.0, 3000, 3000, -40, 200e3, t)
    texts = {k: "texto" for k in A.RESULT_TABS if k != "waveforms"}
    html = A.html_report(d, sheets, texts, t, "es")
    assert t("tab_design") in html and t("tab_config") not in html
