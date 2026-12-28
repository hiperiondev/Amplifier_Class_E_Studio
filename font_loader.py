#!/usr/bin/env python3
"""font_loader.py — Carga la tipografía Orbitron en tiempo de ejecución,
SIN instalarla en el sistema operativo.

Estrategia por plataforma (todas son "privadas al proceso": no tocan el
registro de Windows, no escriben en /usr/share/fonts ni en ~/.fonts, y no
requieren permisos de administrador):

  Windows -> gdi32.AddFontResourceExW(..., FR_PRIVATE, ...)
  Linux   -> fontconfig FcConfigAppFontAddFile() (fuente "de aplicación")
  macOS   -> CoreText CTFontManagerRegisterFontsForURL(..., Process, ...)

Si por algún motivo la carga falla (plataforma no soportada, librería no
encontrada, etc.) la aplicación sigue funcionando: Tk usará la mejor
fuente disponible como reemplazo (ver FALLBACK_FAMILIES).
"""
import ctypes
import os
import sys

BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
FONTS_DIR = os.path.join(BASE_DIR, "fonts")

FONT_FAMILY = "Orbitron"
FONT_FILES = [
    os.path.join(FONTS_DIR, "Orbitron-Regular.ttf"),
    os.path.join(FONTS_DIR, "Orbitron-Bold.ttf"),
]

# Si Orbitron no pudiera registrarse, se intenta con estas (en orden) antes
# de resignarse a la fuente por defecto del sistema.
FALLBACK_FAMILIES = ["Eurostile", "Consolas", "DejaVu Sans Mono", "Courier New"]

_loaded = False
_handles = []  # rutas registradas; el registro es privado al proceso y el SO lo libera al salir


def _load_windows():
    FR_PRIVATE = 0x10
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    gdi32.AddFontResourceExW.restype = ctypes.c_int
    ok_any = False
    for path in FONT_FILES:
        if not os.path.isfile(path):
            continue
        n = gdi32.AddFontResourceExW(ctypes.c_wchar_p(path), FR_PRIVATE, 0)
        if n > 0:
            ok_any = True
            _handles.append(("win", path))
    return ok_any


def _load_linux():
    lib = None
    for name in ("libfontconfig.so.1", "libfontconfig.so"):
        try:
            lib = ctypes.CDLL(name)
            break
        except OSError:
            continue
    if lib is None:
        return False
    lib.FcConfigGetCurrent.restype = ctypes.c_void_p
    lib.FcConfigAppFontAddFile.restype = ctypes.c_int
    lib.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    cfg = lib.FcConfigGetCurrent()
    ok_any = False
    for path in FONT_FILES:
        if not os.path.isfile(path):
            continue
        res = lib.FcConfigAppFontAddFile(cfg, path.encode("utf-8"))
        if res:
            ok_any = True
            _handles.append(("linux", path))
    return ok_any


def _load_macos():
    try:
        coretext = ctypes.CDLL(
            "/System/Library/Frameworks/CoreText.framework/CoreText"
        )
        corefoundation = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
    except OSError:
        return False

    corefoundation.CFRelease.argtypes = [ctypes.c_void_p]
    corefoundation.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
    corefoundation.CFURLCreateFromFileSystemRepresentation.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool,
    ]
    kCTFontManagerScopeProcess = 1
    coretext.CTFontManagerRegisterFontsForURL.restype = ctypes.c_bool
    coretext.CTFontManagerRegisterFontsForURL.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
    ]
    ok_any = False
    for path in FONT_FILES:
        if not os.path.isfile(path):
            continue
        encoded = path.encode("utf-8")
        url = corefoundation.CFURLCreateFromFileSystemRepresentation(
            None, encoded, len(encoded), False
        )
        if not url:
            continue
        ok = coretext.CTFontManagerRegisterFontsForURL(
            url, kCTFontManagerScopeProcess, None
        )
        corefoundation.CFRelease(url)  # CFURLCreate... devuelve una referencia que debe liberarse
        if ok:
            ok_any = True
            _handles.append(("mac", path))
    return ok_any


def load_fonts():
    """Registra Orbitron para este proceso únicamente. Devuelve True si al
    menos un estilo se pudo cargar. Es seguro llamarla varias veces."""
    global _loaded
    if _loaded:
        return True
    try:
        if sys.platform.startswith("win"):
            _loaded = _load_windows()
        elif sys.platform.startswith("linux"):
            _loaded = _load_linux()
        elif sys.platform == "darwin":
            _loaded = _load_macos()
        else:
            _loaded = False
    except Exception:
        _loaded = False
    return _loaded


def resolve_family(tk_root=None):
    """Devuelve el nombre de familia a usar: 'Orbitron' si la carga
    funcionó y Tk la reconoce, o la mejor alternativa disponible."""
    load_fonts()
    try:
        import tkinter.font as tkfont
        families = set(tkfont.families(tk_root))
    except Exception:
        families = set()
    if FONT_FAMILY in families:
        return FONT_FAMILY
    # Puede que Tk aún no haya refrescado su caché de familias; igual se
    # intenta usar Orbitron (muchas plataformas la resuelven en el momento
    # de dibujar aunque no figure todavía en tkfont.families()).
    if _loaded:
        return FONT_FAMILY
    for fam in FALLBACK_FAMILIES:
        if fam in families:
            return fam
    return _tk_named_family("TkDefaultFont", tk_root)


def _tk_named_family(name, tk_root=None):
    """Familia real de una fuente con nombre de Tk (no es un nombre de familia)."""
    try:
        import tkinter.font as tkfont
        return tkfont.nametofont(name, root=tk_root).actual("family")
    except Exception:
        return "TkDefaultFont"


MONO_FAMILIES = ["Consolas", "DejaVu Sans Mono", "Menlo", "Courier New"]


def resolve_mono(tk_root=None):
    """Familia monoespaciada para reportes con columnas alineadas por espacios."""
    try:
        import tkinter.font as tkfont
        families = set(tkfont.families(tk_root))
    except Exception:
        families = set()
    for fam in MONO_FAMILIES:
        if fam in families:
            return fam
    return _tk_named_family("TkFixedFont", tk_root)
