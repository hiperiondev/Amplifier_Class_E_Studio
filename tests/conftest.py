"""Prepara el entorno de pruebas: el cálculo no necesita la interfaz gráfica.

Si tkinter o customtkinter no están instalados (p. ej. en un servidor de CI),
se sustituyen por módulos vacíos para poder importar el cálculo y los esquemas.
"""
import importlib.util
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _stub(name, **attrs):
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


class _Dummy:
    def __init__(self, *a, **k):
        pass


_HAS_TK = importlib.util.find_spec("tkinter") is not None

if not _HAS_TK:
    tk = _stub("tkinter", Canvas=_Dummy, Toplevel=_Dummy, StringVar=_Dummy, TclError=Exception)
    _stub("tkinter.filedialog")
    _stub("tkinter.messagebox")
    _stub("tkinter.font")
    tk.filedialog = sys.modules["tkinter.filedialog"]
    tk.messagebox = sys.modules["tkinter.messagebox"]

if not _HAS_TK or importlib.util.find_spec("customtkinter") is None:
    _stub("customtkinter", CTk=_Dummy, CTkFrame=_Dummy)
