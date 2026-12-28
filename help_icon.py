#!/usr/bin/env python3
"""help_icon.py — Ícono «?» con ventana de ayuda para los campos de Configuración."""
import tkinter as tk
import customtkinter as ctk

HELP_MAX = 1024              # caracteres máximos de un texto de ayuda
ICON_COLOR = "#b34700"       # naranja oscuro
ICON_SIZE = 20               # diámetro del círculo a escala 100 %
MARK_FONT = "Arial"          # el «?» de Orbitron se confunde con un 7
SHOW_MS = 150                # demora antes de mostrar, para que no parpadee al cruzar el ícono
HIDE_MS = 50                 # demora antes de cerrar: el puntero cruza entre las partes del ícono
WRAP = 440                   # ancho del texto a escala 100 %


class Tooltip:
    """Única ventana de ayuda de la aplicación, sin bordes y junto al ícono que la pide."""

    def __init__(self, app, family):
        self.app, self.family = app, family
        self.win = self.owner = self._show = self._hide = None

    def enter(self, icon, text):
        """El puntero entra en icon; text() devuelve la ayuda en el idioma activo."""
        self._cancel("_hide")
        if self.owner is icon:
            return
        self.hide()
        self.owner = icon
        self._show = self.app.after(SHOW_MS, lambda: self._open(icon, text()))

    def leave(self):
        self._cancel("_hide")
        self._hide = self.app.after(HIDE_MS, self.hide)

    def hide(self, *_):
        self._cancel("_show")
        self._cancel("_hide")
        if self.win is not None:
            self.win.destroy()
        self.win = self.owner = None

    def _cancel(self, name):
        job = getattr(self, name)
        if job is not None:
            self.app.after_cancel(job)
            setattr(self, name, None)

    def _open(self, icon, text):
        self._show = None
        if not icon.winfo_exists() or not icon.winfo_viewable():
            self.owner = None
            return
        app = self.app
        s = ctk.ScalingTracker.get_widget_scaling(app)         # escala elegida × la del sistema
        win = self.win = tk.Toplevel(app)
        win.withdraw()
        win.wm_overrideredirect(True)
        label = tk.Label(win, text=text[:HELP_MAX], justify="left", anchor="w", bg="#fffaf3", fg="#1a1a1a",
                         font=(self.family, -round(13 * s)), wraplength=round(WRAP * s), padx=round(10 * s),
                         pady=round(8 * s), highlightthickness=max(1, round(s)), highlightbackground=ICON_COLOR)
        label.pack()
        # los límites son los de la ventana principal: así queda en la misma pantalla
        left, top, width, height = app.winfo_rootx(), app.winfo_rooty(), app.winfo_width(), app.winfo_height()
        win.update_idletasks()
        wrap = round(WRAP * s)
        while win.winfo_reqheight() > height and wrap < .8 * width:     # escalas grandes: ventana más ancha
            wrap = round(1.25 * wrap)
            label.configure(wraplength=wrap)
            win.update_idletasks()
        w, h, gap = win.winfo_reqwidth(), win.winfo_reqheight(), round(8 * s)
        x, y = icon.winfo_rootx(), icon.winfo_rooty()
        iw, ih = icon.winfo_width(), icon.winfo_height()
        clamp = lambda v, lo, hi: max(lo, min(v, hi))
        # a la derecha del ícono, si no a la izquierda y si no debajo o encima, sin taparlo
        if x + iw + gap + w <= left + width:
            x, y = x + iw + gap, clamp(y, top, top + height - h)
        elif x - gap - w >= left:
            x, y = x - gap - w, clamp(y, top, top + height - h)
        else:
            x = clamp(x + iw - w, left, left + width - w)
            y = y + ih + gap if y + ih + gap + h <= top + height else y - gap - h
        win.wm_geometry(f"+{x}+{y}")
        win.deiconify()
        win.lift()


class HelpIcon(ctk.CTkFrame):
    """Círculo naranja oscuro con «?»; muestra la ayuda mientras el puntero está encima."""

    def __init__(self, master, tooltip, text, font):
        super().__init__(master, width=ICON_SIZE, height=ICON_SIZE, corner_radius=ICON_SIZE, fg_color=ICON_COLOR)
        mark = ctk.CTkLabel(self, text="?", width=8, height=12, text_color="white", font=font)
        mark.place(relx=.5, rely=.5, anchor="center")
        for part in (self, mark):
            part.bind("<Enter>", lambda e: tooltip.enter(self, text), add="+")
            part.bind("<Leave>", lambda e: tooltip.leave(), add="+")
            for wheel in ("<MouseWheel>", "<Button-4>", "<Button-5>"):     # al desplazar, el ícono se mueve
                part.bind(wheel, tooltip.hide, add="+")
            part.configure(cursor="question_arrow")
