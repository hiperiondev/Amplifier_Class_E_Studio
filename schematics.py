#!/usr/bin/env python3
"""schematics.py — Esquemas eléctricos vectoriales con los valores calculados.

Cada esquema es una lista de primitivas (líneas, rectángulos, círculos, texto)
en coordenadas lógicas; la misma lista se dibuja en un Canvas de Tk (pantalla)
o se convierte a SVG (informe HTML). Sin dependencias adicionales."""
import math
import tkinter as tk
from html import escape

W = 1000
PAPER, DOT, INK, SOFT = "#fbfcfe", "#dfe5ee", "#17233b", "#6b778c"
VALUE, STRESS, ACCENT, BOX = "#0b5cad", "#b3261e", "#0f7b6c", "#eef3fa"


class Sheet:
    def __init__(self, title, h=470):
        self.h, self.items = h, []
        self.rect(0, 0, W, h, fill=PAPER, color=PAPER)
        for x in range(20, W, 20):
            for y in range(60, h - 80, 20):
                self.items.append(("rect", (x, y, x + 1, y + 1), DOT, DOT, 0))
        self.text(24, 27, title, 18, INK, bold=True)
        self.line(24, 46, W - 24, 46, color=INK, width=1.5)

    # ---------------- primitivas ----------------
    def line(self, *p, color=INK, width=2, dash=False):
        self.items.append(("line", p, color, width, dash))

    def rect(self, x1, y1, x2, y2, fill="", color=INK, width=1.5):
        self.items.append(("rect", (x1, y1, x2, y2), fill, color, width))

    def circle(self, x, y, r, fill="", color=INK, width=2):
        self.items.append(("circle", (x, y, r), fill, color, width))

    def text(self, x, y, s, size=13, color=INK, anchor="w", bold=False):
        self.items.append(("text", (x, y), str(s), size, color, anchor, bold))

    def lines(self, x, y, rows, anchor="w", size=13):
        """Designador (negrita) y debajo sus valores."""
        for k, s in enumerate(rows):
            self.text(x, y + k * 18, s, size if k == 0 else size - 1,
                      INK if k == 0 else VALUE, anchor, k == 0)

    # ---------------- símbolos ----------------
    def dot(self, x, y):
        self.circle(x, y, 4, fill=INK)

    def port(self, x, y):
        self.circle(x, y, 5, fill=PAPER)

    def ground(self, x, y):
        self.line(x, y, x, y + 8)
        for k, half in enumerate((13, 8, 3)):
            self.line(x - half, y + 8 + 5 * k, x + half, y + 8 + 5 * k)

    def supply(self, x, y, label):
        self.line(x, y, x, y - 12)
        self.line(x - 14, y - 12, x + 14, y - 12, width=3)
        self.text(x, y - 25, label, 14, STRESS, "c", True)

    def arrow(self, x1, y1, x2, y2, color=SOFT, dash=False):
        self.line(x1, y1, x2, y2, color=color, width=1.5, dash=dash)
        a = math.atan2(y2 - y1, x2 - x1)
        for s in (-.45, .45):
            self.line(x2, y2, x2 - 9 * math.cos(a + s), y2 - 9 * math.sin(a + s), color=color, width=1.5)

    def _two(self, x1, y1, x2, y2, body):
        """Coloca un bipolo de largo `body` centrado; devuelve (mapa, semilargo)."""
        ln = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / ln, (y2 - y1) / ln
        cx, cy, hb = (x1 + x2) / 2, (y1 + y2) / 2, body / 2

        def at(s, t=0):  # s a lo largo del eje, t transversal
            return cx + s * ux + t * uy, cy + s * uy - t * ux
        self.line(x1, y1, *at(-hb))
        self.line(*at(hb), x2, y2)
        return at, hb

    def cap(self, x1, y1, x2, y2, dash=False):
        at, hb = self._two(x1, y1, x2, y2, 10)
        for s in (-hb, hb):
            self.line(*at(s, -15), *at(s, 15), width=3, dash=dash)

    def ind(self, x1, y1, x2, y2):
        body = min(72, math.hypot(x2 - x1, y2 - y1))
        at, hb = self._two(x1, y1, x2, y2, body)
        r, pts = body / 8, []
        for k in range(4):
            c = -hb + r * (2 * k + 1)
            for j in range(13):
                a = math.pi * (1 - j / 12)
                pts += at(c + r * math.cos(a), r * 1.25 * math.sin(a))
        self.line(*pts)

    def res(self, x1, y1, x2, y2):
        at, hb = self._two(x1, y1, x2, y2, 54)
        pts = list(at(-hb))
        for k in range(6):
            pts += at(-hb + 9 * k + 4.5, 9 if k % 2 == 0 else -9)
        self.line(*pts, *at(hb))

    def mosfet(self, x, y):
        """Canal N. Drenador (x, y-40), fuente (x, y+40), compuerta (x-48, y)."""
        self.circle(x - 10, y, 29, fill=BOX, color=SOFT, width=1)
        self.line(x - 48, y, x - 24, y)
        self.line(x - 24, y - 18, x - 24, y + 18, width=2.5)
        for dy in (-15, 0, 15):
            self.line(x - 17, y + dy - 6, x - 17, y + dy + 6, width=3)
        self.line(x - 17, y - 15, x, y - 15, x, y - 40)
        self.line(x - 17, y + 15, x, y + 15, x, y + 40)
        self.line(x - 17, y, x, y, x, y + 15)
        self.line(x - 7, y - 5, x - 16, y, x - 7, y + 5)

    def block(self, x1, y1, x2, y2, *rows):
        self.rect(x1, y1, x2, y2, fill=BOX)
        y = (y1 + y2) / 2 - 8 * (len(rows) - 1)
        for k, s in enumerate(rows):
            self.text((x1 + x2) / 2, y + 16 * k, s, 12, INK if k == 0 else VALUE, "c", k == 0)

    def strip(self, cells, cols=4):
        """Cuadro de resultados al pie: lista de (nombre, valor, es_estrés)."""
        rows = math.ceil(len(cells) / cols)
        top, cw = self.h - 14 - 40 * rows, (W - 48) / cols
        for k, (name, value, hot) in enumerate(cells):
            x, y = 24 + cw * (k % cols), top + 40 * (k // cols)
            self.rect(x, y, x + cw, y + 40, fill="#ffffff", color="#c9d3e3", width=1)
            self.text(x + 9, y + 12, name, 11, SOFT)
            self.text(x + 9, y + 28, value, 14, STRESS if hot else VALUE, bold=True)


# ---------------- salidas ----------------
def draw(canvas, sheet, family):
    """Dibuja ajustando al tamaño actual del canvas, centrado."""
    canvas.delete("all")
    cw, ch = canvas.winfo_width(), canvas.winfo_height()
    if cw < 50 or ch < 50:
        return
    z = min(cw / W, ch / sheet.h)
    ox, oy = (cw - W * z) / 2, (ch - sheet.h * z) / 2

    def m(p):
        return [(v * z + (ox if i % 2 == 0 else oy)) for i, v in enumerate(p)]
    for it in sheet.items:
        kind = it[0]
        if kind == "line":
            _, p, color, width, dash = it
            canvas.create_line(*m(p), fill=color, width=max(1, width * z),
                               capstyle="round", joinstyle="round", **({"dash": (5, 4)} if dash else {}))
        elif kind == "rect":
            _, p, fill, color, width = it
            canvas.create_rectangle(*m(p), fill=fill, outline=color, width=width * z)
        elif kind == "circle":
            _, (x, y, r), fill, color, width = it
            canvas.create_oval(*m((x - r, y - r, x + r, y + r)), fill=fill, outline=color, width=max(1, width * z))
        else:
            _, p, s, size, color, anchor, bold = it
            canvas.create_text(*m(p), text=s, fill=color, anchor={"w": "w", "c": "center", "e": "e"}[anchor],
                               font=(family, -max(6, round(size * z)), "bold" if bold else "normal"))


def to_svg(sheet, family="Orbitron"):
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {sheet.h}" '
           f'font-family="{family}, sans-serif" stroke-linecap="round" stroke-linejoin="round">']
    for it in sheet.items:
        kind = it[0]
        if kind == "line":
            _, p, color, width, dash = it
            pts = " ".join(f"{p[i]:.1f},{p[i + 1]:.1f}" for i in range(0, len(p), 2))
            d = ' stroke-dasharray="6 5"' if dash else ""
            out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}"{d}/>')
        elif kind == "rect":
            _, (x1, y1, x2, y2), fill, color, width = it
            out.append(f'<rect x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" '
                       f'fill="{fill or "none"}" stroke="{color}" stroke-width="{width}"/>')
        elif kind == "circle":
            _, (x, y, r), fill, color, width = it
            out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill or "none"}" '
                       f'stroke="{color}" stroke-width="{width}"/>')
        else:
            _, (x, y), s, size, color, anchor, bold = it
            a = {"w": "start", "c": "middle", "e": "end"}[anchor]
            out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{a}" '
                       f'dominant-baseline="central" font-weight="{700 if bold else 400}">{escape(s)}</text>')
    return "".join(out) + "</svg>"


class SchematicView(tk.Canvas):
    """Canvas que se adapta a su contenedor; doble clic abre una ampliación."""

    def __init__(self, master, family, max_fraction=.64):
        super().__init__(master, bg=PAPER, highlightthickness=0, height=300, cursor="hand2")
        self.family, self.sheet, self.fraction = family, None, max_fraction
        self.bind("<Configure>", lambda e=None: self.redraw())
        self.bind("<Double-Button-1>", lambda e: self.enlarge())
        master.bind("<Configure>", lambda e=None: self.fit(), add="+")

    def fit(self):
        w, h = self.master.winfo_width(), self.master.winfo_height()
        if self.sheet and w > 50 and h > 50:
            target = int(min(w * self.sheet.h / W, h * self.fraction))
            if abs(int(self.cget("height")) - target) > 1:
                self.configure(height=target)

    def show(self, sheet):
        self.sheet = sheet
        self.fit()
        self.redraw()

    def redraw(self):
        if self.sheet:
            draw(self, self.sheet, self.family)

    def enlarge(self):
        if not self.sheet:
            return
        top = tk.Toplevel(self)
        w = min(1500, self.winfo_screenwidth() - 80)
        h = min(int(w * self.sheet.h / W), self.winfo_screenheight() - 120)
        top.geometry(f"{w}x{h}")
        c = tk.Canvas(top, bg=PAPER, highlightthickness=0)
        c.pack(fill="both", expand=True)
        sheet = self.sheet
        c.bind("<Configure>", lambda e: draw(c, sheet, self.family))


# ---------------- circuitos ----------------
def _decoupling(s, x, y, values=("10 nF", "100 nF", "100 µF")):
    s.line(x, y, x + 210, y)
    for k, v in enumerate(values):
        cx = x + 60 + 75 * k
        s.cap(cx, y, cx, y + 55)
        s.ground(cx, y + 55)
        s.text(cx + 19, y + 32, v, 11, VALUE)
    s.dot(x + 60, y)
    s.dot(x + 135, y)


def _amplifier(s, d, lab, decoupling=False):
    """Etapa clase E: RFC, FET, C1, Coss, C2, L2, red L y carga."""
    bus, gnd = 205, 345
    s.supply(220, 85, lab["vdd"])
    s.ind(220, 85, 220, bus)
    s.lines(202, 130, lab["rfc"], "e")
    if decoupling:
        _decoupling(s, 220, 85)
    s.mosfet(220, 265)
    s.line(220, bus, 220, 225)
    s.line(220, 305, 220, gnd)
    s.ground(220, gnd)
    s.port(75, 265)
    s.line(80, 265, 172, 265)
    s.line(72, 248, 92, 248, 92, 230, 112, 230, 112, 248, 132, 248, color=ACCENT)
    s.text(70, 290, lab["gate"], 11, SOFT)
    s.lines(244, 252, lab["q"])
    for x, key, dash in ((345, "c1", False), (455, "coss", True)):
        s.cap(x, bus, x, gnd, dash=dash)
        s.ground(x, gnd)
        s.lines(x + 22, 256, lab[key])
        s.dot(x, bus)
    s.dot(220, bus)
    s.line(220, bus, 505, bus)
    s.cap(505, bus, 595, bus)
    s.lines(550, 148, lab["c2"], "c")
    s.ind(595, bus, 715, bus)
    s.lines(655, 148, lab["l2"], "c")
    matched = d["lm"] > 1e-10
    s.line(715, bus, 755, bus)
    if matched:
        s.ind(755, bus, 865, bus)
        s.lines(810, 148, lab["lm"], "c")
        xc = 865 if d["up"] else 755
        s.cap(xc, bus, xc, gnd)
        s.ground(xc, gnd)
        s.lines(xc + 20, 256 if not d["up"] else 300, lab["cm"])
        s.dot(xc, bus)
    else:
        s.line(755, bus, 865, bus)
    s.line(865, bus, 940, bus)
    s.res(940, bus, 940, gnd)
    s.ground(940, gnd)
    s.lines(956, 262, ["LPF", f"+ {d['rl']:.0f} Ω"])


def _labels(d, t, eng):
    return {
        "vdd": f"+Vdd {d['vcc']:g} V", "gate": t("sch_gate"),
        "rfc": ["RFC" if d["feed"] == "rfc" else "L1", eng(d["L1"], "H")],
        "q": ["Q1", f"{d['n']}× {d['fet']}" if d["n"] > 1 else d["fet"]],
        "c1": ["C1 ext", eng(d["C1m"], "F") if d["C1m"] > 0 else "—"],
        "coss": ["Coss", eng(d["coss"], "F")],
        "c2": ["C2", eng(d["C2"], "F")], "l2": ["L2", eng(d["L2"], "H")],
        "lm": ["Lm", eng(d["lm"], "H")], "cm": ["Cm", eng(d["cm"], "F")],
    }


def _no_model(cells, d):
    """Sin modelo (la caída no entra en el semiperíodo) las cifras de la tira se muestran como —."""
    return [(label, "—", hot) for label, _, hot in cells] if d.get("ftf_bad") else cells


def _stress_cells(d, t):
    vc2 = d["vc2pk"]
    eta = "—" if d["f"] * d["tf"] > .17 else f"{d['eta'] * 100:.1f} %"
    cells = [
        (t("sch_idc"), f"{d['idc']:.2f} A", False), (t("sch_ipk"), f"{d['ipk']:.2f} A", True),
        (t("sch_vpk"), f"{d['vpk']:.0f} V / {d['vds']:g} V", True), (t("sch_irf"), f"{d['irf_pk'] / math.sqrt(2):.2f} A", False),
        (t("sch_vc2"), f"{vc2:.0f} V", True), (t("sch_eta"), eta, False),
        (t("sch_losses"), f"{d['pcon']:.2f} / {d['psw']:.2f} / {d['pind']:.2f} W", False),
    ]
    return _no_model(cells, d) + [(t("sch_out"), f"{d['po']:g} W · {d['f'] / 1e6:g} MHz", False)]


def design_sheet(d, t, eng):
    s = Sheet(t("sch_title_design"))
    _amplifier(s, d, _labels(d, t, eng))
    s.arrow(735, 252, 735, 213, ACCENT)
    s.text(735, 366, f"R = {d['R']:.2f} Ω", 14, ACCENT, "c", True)
    s.line(735, 252, 735, 354, color=ACCENT, width=1, dash=True)
    if d.get("checks"):  # las advertencias también se ven en el esquema
        s.text(W - 24, 27, t("sch_warn_count", n=len(d["checks"])), 13, STRESS, "e", True)
    s.strip(_stress_cells(d, t))
    return s


def waveform_sheet(d, t, eng):
    s = Sheet(t("sch_title_wave"), 420)
    _amplifier(s, d, _labels(d, t, eng))
    if d.get("ftf_bad"):
        return s
    s.circle(280, 205, 9, color="#1f6feb")
    s.arrow(283, 175, 281, 195, "#1f6feb")
    s.text(245, 164, f"Vds {d['vpk']:.0f} V pk", 13, "#1f6feb", bold=True)
    s.arrow(206, 209, 206, 233, "#d1242f")
    s.text(196, 222, f"I {d['ipk']:.2f} A pk", 13, "#d1242f", "e", True)
    return s


def components_sheet(d, t, eng, coil):
    """coil = {'l2': (núcleo, N, awg), 'lm': (...)}."""
    lab = _labels(d, t, eng)
    turns = t("sch_turns")
    for key, val in (("l2", d["L2"]), ("lm", d["lm"])):
        core, n, awg = coil[key]
        lab[key] = [key.replace("l", "L"), eng(val, "H"), core, f"{n} {turns} AWG{awg}"]
    known = not d.get("ftf_bad")
    rating = lambda v: f"≥ {v:.0f} V" if v and known else "—"
    lab["c1"] = lab["c1"] + [rating(d["vc1r"])]
    lab["c2"] = lab["c2"] + [rating(d["vc2r"] if d["C2"] > 0 else None)]
    lab["cm"] = lab["cm"] + [rating(d["vcm"])]
    lab["rfc"] = lab["rfc"] + [d["l1"]["core"], f"{d['l1']['N']} {turns}"]
    s = Sheet(t("sch_title_components"), 440)
    # etiquetas de 4 renglones: se dibujan aparte, por encima de la línea
    hi = {k: lab.pop(k) for k in ("l2", "lm")}
    lab["l2"], lab["lm"] = [], []
    rfc, lab["rfc"] = lab["rfc"], []
    _amplifier(s, d, lab, decoupling=True)
    s.lines(202, 108, rfc, "e")
    s.lines(668, 112, hi["l2"], "c")
    if d["lm"] > 1e-10:
        s.lines(810, 112, hi["lm"], "c")
    s.text(W / 2, 415, t("sch_note_caps"), 12, SOFT, "c")
    return s


def lpf_sheet(d, t, eng, elements, atten, fc):
    """elements = [('L', valor, N, awg, núcleo) | ('C', valor)]."""
    s = Sheet(t("sch_title_lpf", n=len(elements), fc=f"{fc / 1e6:.3f}"), 440)
    bus, gnd = 205, 310
    nl = (len(elements) + 1) // 2
    step = 760 / nl
    s.port(60, bus)
    s.text(48, bus - 36, t("sch_from_pa"), 12, SOFT)
    s.text(48, bus - 18, f"{d['po']:g} W", 13, VALUE, bold=True)
    s.line(65, bus, 100, bus)
    for k, el in enumerate(elements, 1):
        slot = (k - 1) // 2
        x = 100 + slot * step
        if el[0] == "L":
            s.ind(x, bus, x + step, bus)
            s.lines(x + step / 2, 90, [f"L{k}", eng(el[1], "H"), el[4], f"{el[2]} {t('sch_turns')} AWG{el[3]}"], "c")
        else:
            xc = x + step
            s.cap(xc, bus, xc, gnd)
            s.ground(xc, gnd)
            s.dot(xc, bus)
            s.lines(xc + 22, 250, [f"C{k}", eng(el[1], "F")])
    s.line(860, bus, 940, bus)
    s.res(940, bus, 940, gnd)
    s.ground(940, gnd)
    s.lines(922, 250, ["RL", f"{d['rl']:.0f} Ω"], "e")
    s.strip([(t("sch_atten", h=h, f=f"{freq / 1e6:.3f}"), f"{db:.1f} dB", False) for h, freq, db in atten])
    return s


def eer_sheet(d, t, eng, e):
    """e: resultado de eer_data()."""
    s = Sheet(t("sch_title_eer"), 520)
    sw, gnd = 205, 345
    s.supply(190, 85, f"Vin ≥ {e['vin']:.1f} V")
    s.line(190, 85, 190, 95)
    s.mosfet(190, 135)
    s.mosfet(190, 275)
    s.line(190, 175, 190, 235)
    s.line(190, 315, 190, gnd)
    s.ground(190, gnd)
    fet = e["buck"]["name"] if e["buck"] else "—"
    s.lines(212, 98, ["Q2", fet])
    s.lines(212, 275, ["Q3", fet])
    s.block(20, 176, 110, 234, "PWM", f"{e['fsw'] / 1e3:.0f} kHz")
    s.line(65, 176, 65, 135, 142, 135, color=ACCENT)
    s.line(65, 234, 65, 275, 142, 275, color=ACCENT)
    s.arrow(65, 390, 65, 282, ACCENT)
    s.text(24, 405, "A(t)", 15, ACCENT, bold=True)
    s.dot(190, sw)
    l1, c2, l3, _ = e["comp"]
    s.ind(190, sw, 320, sw)
    s.lines(262, 150, ["Lb1", eng(l1, "H")], "c")
    s.ind(320, sw, 450, sw)
    s.lines(385, 150, ["Lb3", eng(l3, "H")], "c")
    for x, name, val in ((320, "Cb2", c2), (450, t("sch_cb4"), e["cb4_ext"])):
        s.cap(x, sw, x, gnd)
        s.ground(x, gnd)
        s.dot(x, sw)
        s.lines(x + 20, 250, [name, eng(val, "F")])
    s.ind(450, sw, 730, sw)
    s.lines(590, 150, ["RFC" if d["feed"] == "rfc" else "L1", eng(e["l1"], "H")], "c")
    s.mosfet(730, 270)
    s.line(730, sw, 730, 230)
    s.line(730, 310, 730, gnd)
    s.ground(730, gnd)
    s.lines(746, 270, ["Q1", f"{d['n']}× {d['fet']}" if d["n"] > 1 else d["fet"]])
    s.block(555, 245, 655, 295, "Driver", t("sch_phase_drv"))
    s.line(655, 270, 682, 270, color=ACCENT)
    s.arrow(605, 390, 605, 297, ACCENT)
    s.text(520, 405, "φ = cte" if e["dt"] is None else f"φ(t) − τ = {e['tau'] * 1e6:.2f} µs", 14, ACCENT, bold=True)
    s.dot(730, sw)
    s.line(730, sw, 790, sw)
    s.block(790, 178, 895, 232, t("sch_network"), "C1 · C2 · L2", "LPF")
    s.line(895, sw, 950, sw)
    s.res(950, sw, 950, gnd)
    s.ground(950, gnd)
    s.lines(945, 148, ["RL", f"{d['rl']:.0f} Ω"], "c")
    cells = [
        (t("sch_fc"), f"{e['fc'] / 1e3:.1f} kHz", False), ("Rdc", f"{e['rdc']:.2f} Ω", False),
        (t("sch_duty"), f"{e['dutymin']:.1%} – {e['duty']:.0%}", False),
        (t("sch_vrange"), f"{e['vmin']:.1f} – {d['vcc']:.1f} V", False),
        (t("sch_l1pk"), f"{e['ipk']:.2f} A", True), (t("sch_buckv"), f"≥ {e['vds']:.0f} V", True),
        (t("sch_delay"), f"{e['tau'] * 1e6:.2f} µs", False), (t("sch_dterr"), f"≤ {e['dt'] * 1e6:.1f} µs" if e["dt"] else "—", True),
    ]
    s.strip(_no_model(cells, d))
    return s


def build_sheet(d, t, eng, b):
    """b: resultado de build_data()."""
    s = Sheet(t("sch_title_build"), 520)
    bus, gnd, gy = 205, 345, 265
    s.supply(360, 85, f"+Vdd {d['vcc']:g} V")
    s.text(292, 78, t("sch_limit", a=f"{b['ilim']:.2f}"), 12, STRESS, "e")
    _decoupling(s, 360, 85)
    s.ind(360, 85, 360, bus)
    s.lines(342, 135, ["RFC" if d["feed"] == "rfc" else "L1", eng(d["L1"], "H")], "e")
    s.port(35, gy)
    s.line(40, gy, 60, gy)
    s.block(60, 236, 170, 294, "Driver", b["driver"][0] if b["driver"] else "—")
    s.text(35, 215, f"{d['f'] / 1e6:g} MHz 50 %", 11, SOFT)
    s.text(115, 312, f"0–{d['vgs']:g} V · {b['pg']:.2f} W", 11, VALUE, "c")
    s.res(170, gy, 260, gy)
    s.lines(215, 224, ["Rg", f"total ≤ {b['rg_max']:.1f} Ω"], "c")
    s.line(260, gy, 312, gy)
    s.dot(275, gy)
    s.res(275, gy, 275, gnd)
    s.ground(275, gnd)
    s.lines(260, 320, ["10 kΩ"], "e")
    s.mosfet(360, gy)
    s.line(360, bus, 360, 225)
    s.line(360, 305, 360, gnd)
    s.ground(360, gnd)
    s.lines(378, 254, ["Q1", f"{d['n']}× {d['fet']}" if d["n"] > 1 else d["fet"]])
    sink = d["mount"] == "heatsink"
    if sink:
        for k in range(5):
            s.line(378 + 9 * k, 292, 378 + 9 * k, 312, color=SOFT, width=3)
        s.line(375, 292, 417, 292, color=SOFT, width=3)
    thermal = f"Rth ≤ {b['rth']:.1f} °C/W" if sink else f"Tj ≈ {min(b['tj'], 999):.0f} °C"
    s.text(374, 328, "—" if d.get("ftf_bad") or (sink and b["rth"] <= 0) else thermal, 12, STRESS, bold=True)
    s.dot(360, bus)
    s.line(360, bus, 560, bus)
    s.dot(520, bus)
    s.arrow(520, 250, 520, 212, ACCENT)
    s.lines(520, 263, [t("sch_probe"), f"< {b['vdslimit']:.0f} V"], "c")
    s.block(560, 175, 740, 235, t("sch_network"), "C1 · C2 · L2 · Lm · Cm")
    s.line(740, bus, 770, bus)
    s.block(770, 175, 850, 235, "LPF", "SMA/BNC")
    s.line(850, bus, 940, bus)
    s.res(940, bus, 940, gnd)
    s.ground(940, gnd)
    s.lines(924, 258, [t("sch_dummy"), f"{d['rl']:.0f} Ω ≥ {b['po2']:.0f} W"], "e")
    cells = [(t("sch_pd"), f"{b['pd']:.2f} W", False), (t("sch_vstart"), f"{b['vstart']:.1f} V", False),
             (t("sch_vpk"), f"{d['vpk']:.0f} V", True)]
    s.strip([(t("sch_ig"), f"{b['ig_pk']:.2f} A", False)] + _no_model(cells, d))
    return s
