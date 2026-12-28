#!/usr/bin/env python3
"""i18n.py — Sistema de traducción con archivos separados por idioma.

Cada idioma vive en su propio archivo JSON dentro de translations/
(es.json, en.json, ...). Para agregar un idioma nuevo alcanza con copiar
uno de esos archivos, traducir sus valores y agregar el código de idioma
a LANGUAGES más abajo: no hace falta tocar el resto del programa.
"""
import json
import os
import sys

BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
TRANSLATIONS_DIR = os.path.join(BASE_DIR, "translations")

# código -> nombre visible en el selector de idioma
LANGUAGES = {
    "es": "Español",
    "en": "English",
}
DEFAULT_LANG = "es"
FALLBACK_LANG = "es"

_reported = set()


def _report(msg):
    """Registra un problema de traducción una sola vez."""
    if msg not in _reported:
        _reported.add(msg)
        print(f"[i18n] {msg}", file=sys.stderr)


class I18N:
    def __init__(self, lang=DEFAULT_LANG):
        self._cache = {}
        self.lang = lang if lang in LANGUAGES else DEFAULT_LANG

    def _load(self, lang):
        if lang in self._cache:
            return self._cache[lang]
        path = os.path.join(TRANSLATIONS_DIR, f"{lang}.json")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            _report(f"no se pudo leer {path}: {exc}")
            data = {}
        self._cache[lang] = data
        return data

    def set_language(self, lang):
        if lang in LANGUAGES:
            self.lang = lang

    def t(self, key, **kwargs):
        """Devuelve la cadena traducida para `key`, interpolando `kwargs`
        con str.format si se proveen. Si falta en el idioma activo, cae en
        FALLBACK_LANG; si falta en ambos, devuelve la propia key y lo registra."""
        data = self._load(self.lang)
        text = data.get(key)
        if text is None and self.lang != FALLBACK_LANG:
            text = self._load(FALLBACK_LANG).get(key)
        if text is None:
            _report(f"clave de traducción ausente: {key}")
            text = key
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError, ValueError) as exc:
                _report(f"formato inválido en «{key}»: {exc!r}")
                return text
        return text
