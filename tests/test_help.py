"""Textos de ayuda de los campos de Configuración."""
import json
from pathlib import Path

import pytest

import Amplifier_Class_E_Studio as A
import help_icon


@pytest.mark.parametrize("lang", ["es", "en"])
def test_every_field_has_help_within_the_limit(lang):
    texts = json.loads((Path(A.__file__).parent / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
    assert {k[5:] for k in texts if k.startswith("help_")} == set(A.FIELDS)
    for key in A.FIELDS:
        assert 0 < len(texts[f"help_{key}"]) <= help_icon.HELP_MAX == 1024, key
