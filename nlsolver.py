#!/usr/bin/env python3
"""nlsolver.py — Simulación periódica no lineal de la etapa clase E (Python puro).

Modelo del circuito:
- Interruptor: Ron durante medio período; al abrir, su corriente cae en rampa
  lineal desde el valor que tenía hasta cero en el tiempo tf.
- Capacidad de drenador: C1 externo + Coss(v), de los puntos de la hoja (p["coss_tab"]) o de la ley
  cj0 / (1 + v/vj)^m si no los hay.
- Diodo de cuerpo: no deja que Vds baje de −DIODE_VF.
- L1 con su resistencia de pérdidas rp en paralelo (no agrega caída de continua).
- L2, Lm, C2 y Cm con pérdidas; carga RL, directa o a través del LPF.

Si Vds no es cero al cerrar, la capacidad de drenador se descarga de golpe en el
interruptor: esa energía se contabiliza aparte (p_on) y no forma parte de isw.

Red de salida (clave `kind`), sin LPF:
  0  L2 → RL                         sin red L
  1  L2 + Lm → Cm ∥ RL               Cm del lado de la carga
  2  L2 → Cm ; Lm → RL               Cm del lado del drenador
Con la clave `lpf`, [("L", L, r) | ("C", C, g), …], el filtro queda entre la red y RL.
Toda la red es una cadena de ramas serie y nodos en paralelo (ver chain()).

gate_regime() repite la simulación con la compuerta real en lugar de la llave: driver y Rg cargando
Ciss, Cgd(v) y canal cuadrático. Da la disipación del FET y la salida con Vdd baja.

Estados al cierre: (vc2, iL1, y0, y1, …), con y = corriente de cada rama y tensión de
cada nodo de la cadena, alternadas. Vds no es estado: el cierre la anula.
"""
import math
from functools import lru_cache

DIODE_VF = .7        # V: caída del diodo de cuerpo
RK_LIMIT = 1.5       # máximo de h·λ admitido por paso de Runge-Kutta
SUB_MAX = 40         # subpasos máximos por muestra
GATE_STEPS = 1000    # pasos por período de gate_regime()
GATE_RATE = .15      # máximo de h·λ de la cadena de salida en gate_regime()
GATE_RING = .5       # ídem para la resonancia de la inductancia de source con la capacidad de drenador
GATE_PERIODS = 300   # períodos que se integran como mucho
GATE_TOL = 3e-4      # cambio relativo entre períodos con el que se da por alcanzado el régimen


def lin_solve(a, rhs_list):
    """Resuelve a·x = b para cada b de rhs_list (Gauss con pivoteo parcial)."""
    n = len(a)
    out = []
    for b in rhs_list:
        m = [list(a[i]) + [b[i]] for i in range(n)]
        for c in range(n):
            p = max(range(c, n), key=lambda r: abs(m[r][c]))
            if abs(m[p][c]) < 1e-300:
                raise ArithmeticError("singular")
            m[c], m[p] = m[p], m[c]
            for r in range(c + 1, n):
                f = m[r][c] / m[c][c]
                if f:
                    m[r] = [x - f * y for x, y in zip(m[r], m[c])]
        x = [0.0] * n
        for r in range(n - 1, -1, -1):
            x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
        out.append(x)
    return out


def newton(x, resid, n_samp, tol=1e-6, iters=30):
    """Newton amortiguado. resid(x, n_muestras) → residuos; None si no converge."""
    def safe(v):
        try:
            r = resid(v, n_samp)
            return r if all(math.isfinite(q) for q in r) else [1e6] * len(v)
        except (ArithmeticError, ValueError, OverflowError):
            return [1e6] * len(v)

    m, fx = len(x), safe(x)
    for _ in range(iters):
        if max(abs(v) for v in fx) < tol:
            return x
        jac = [[0.0] * m for _ in range(m)]
        for j in range(m):
            xp = x[:]
            xp[j] += 1e-6
            fp = safe(xp)
            for i in range(m):
                jac[i][j] = (fp[i] - fx[i]) / 1e-6
        try:
            dx = lin_solve(jac, [[-v for v in fx]])[0]
        except ArithmeticError:
            return None
        big = max(abs(v) for v in dx)
        if big > .5:
            dx = [v * .5 / big for v in dx]
        step = 1.0
        for _ in range(10):
            xn = [a + step * b for a, b in zip(x, dx)]
            fn = safe(xn)
            if max(abs(v) for v in fn) < max(abs(v) for v in fx):
                break
            step *= .5
        else:
            return None
        x, fx = xn, fn
    return None


def chain(p):
    """Cadena de salida como escalera uniforme.

    Con y = (i0, v0, i1, v1, …), y[−1] = Vds − vC2 y cero después del último:
        dy_k/dt = (y[k−1] − y[k+1] − a_k·y_k)·b_k
    con a = resistencia y b = 1/L en las ramas, a = conductancia y b = 1/C en los nodos.

    Devuelve (a, b, k_o, z_o, lpf_terms): vo = z_o·y[k_o], y lpf_terms = [(k, a del LPF)]
    para calcular la pérdida del filtro."""
    kind, rl = p["kind"], p["rl"]
    ser = [[p["L2"], p["r2"]]]           # ramas [L, r]
    par = []                             # nodos [C, g]
    if kind == 1:
        ser[0][0] += p["lm"]
        ser[0][1] += p["rm"]
    if kind:
        par.append([p["cm"], p["gcm"]])
    if kind == 2:
        ser.append([p["lm"], p["rm"]])
    terms = []
    for el in p["lpf"] or ():
        if el[0] == "L":
            if len(ser) == len(par):
                ser.append([0.0, 0.0])
            ser[-1][0] += el[1]
            ser[-1][1] += el[2]
            terms.append((2 * len(ser) - 2, el[2]))
        else:
            par.append([el[1], el[2]])
            terms.append((2 * len(par) - 1, el[2]))
    if len(ser) == len(par):             # termina en un nodo: RL en paralelo
        par[-1][1] += 1 / rl
        out = (2 * len(par) - 1, 1.0)
    else:                                # termina en una rama: RL en serie
        ser[-1][0] += p["xl"]
        ser[-1][1] += rl
        out = (2 * len(ser) - 2, rl)
        if p["cl"]:                      # reactancia capacitiva de la carga, en serie
            par.append([p["cl"], 0.0])
    a, b = [], []
    for k, (ind, r) in enumerate(ser):
        a.append(r)
        b.append(1 / ind)
        if k < len(par):
            a.append(par[k][1])
            b.append(1 / par[k][0])
    return a, b, out[0], out[1], terms


def lpf_stress(p, ys):
    """Corriente eficaz y tensión pico de cada elemento del LPF: [(A rms, V pico), …].

    ys: valores de la cadena en cada muestra de un período. En las bobinas la tensión es 0."""
    a, out, n = chain(p)[0], [], len(ys)
    for (k, _), el in zip(chain(p)[4], p["lpf"] or ()):
        if el[0] == "L":
            out.append((math.sqrt(sum(y[k] ** 2 for y in ys) / n), 0.0))
        else:                                # corriente del capacitor: la que entra menos la que sale
            last = k + 1 == len(a)
            i2 = sum((y[k - 1] - (0.0 if last else y[k + 1]) - a[k] * y[k]) ** 2 for y in ys)
            out.append((math.sqrt(i2 / n), max(abs(y[k]) for y in ys)))
    return out


def n_states(p):
    return 2 + len(chain(p)[0])


def _rate(a, b):
    """Mayor velocidad propia de la cadena (1/s), para acotar el paso."""
    return max([x * y for x, y in zip(a, b)] + [math.sqrt(x * y) for x, y in zip(b, b[1:])])


def coss_table(points, flat, cj0, vj, m):
    """Coss(v) a partir de los puntos (V, F) de la hoja en lugar de la ley ajustada.

    Entre puntos interpola en log-log (en línea recta si el primero está en 0 V); por debajo del
    primero usa la ley cj0, vj, m escalada para pasar por él; sobre el último sigue la pendiente
    de los dos últimos o, con flat=True, queda constante."""
    def law(v):
        return cj0 / (1 + max(v, -.5 * vj) / vj) ** m

    v0, c0 = points[0]
    scale = c0 / law(v0)
    (va, ca), (vb, cb) = points[-2:]
    slope = 0.0 if flat or not 0 < va < vb else math.log(cb / ca) / math.log(vb / va)

    def cap(v):
        if v <= v0:
            return scale * law(v)
        if v >= vb:
            return cb * (v / vb) ** slope
        for (a, p), (b, q) in zip(points, points[1:]):
            if v <= b:
                return p * (q / p) ** (math.log(v / a) / math.log(b / a)) if a > 0 else p + (q - p) * (v - a) / (b - a)
    return cap


def charge_energy(p, v):
    """Energía ∫ v·C(v) dv acumulada en el nodo de drenador entre 0 y v."""
    n = 40
    h = v / n
    cap = _cap(p)
    s = sum((1 if k in (0, n) else 4 if k % 2 else 2) * k * h * cap(k * h) for k in range(n + 1))
    return s * h / 3


class CossCurve:
    """Coss(v) de coss_table() tabulada para evaluarla rápido, con su carga acumulada.

    La grilla es uniforme en √(v + vj/2): más fina donde la capacidad cambia rápido."""
    SIZE = 3000

    def __init__(self, points, flat, cj0, vj, m):
        self.law, self.off = coss_table(points, flat, cj0, vj, m), .5 * vj
        self.top = max(10 * points[-1][0], 100.0)
        self.step = self.SIZE / math.sqrt(self.top + self.off)
        volts = [(k / self.step) ** 2 - self.off for k in range(self.SIZE + 2)]
        self.c = [self.law(v) for v in volts]
        self.dc = [b - a for a, b in zip(self.c, self.c[1:])]
        q, self.q = 0.0, [0.0]
        for v0, v1, c0, c1 in zip(volts, volts[1:], self.c, self.c[1:]):
            q += (v1 - v0) * (c0 + c1) / 2
            self.q.append(q)
        self.q0 = self._charge(0.0)

    def __call__(self, v):
        if v > self.top:
            return self.law(v)
        u = math.sqrt(v + self.off) * self.step if v > -self.off else 0.0
        k = int(u)
        return self.c[k] + (u - k) * self.dc[k]

    def _charge(self, v):
        u = math.sqrt(min(v, self.top) + self.off) * self.step
        k = int(u)
        return self.q[k] + (u - k) * (self.q[k + 1] - self.q[k])

    def mean(self, v):
        """Capacidad lineal con la misma carga entre 0 y v."""
        q = self._charge(v) - self.q0
        if v > self.top:
            q += (v - self.top) * (self.law(self.top) + 4 * self.law((v + self.top) / 2) + self.law(v)) / 6
        return q / v


@lru_cache(maxsize=256)
def coss_curve(points, flat, cj0, vj, m):
    """CossCurve compartida entre circuitos con los mismos datos."""
    return CossCurve(points, flat, cj0, vj, m)


def _cap(p):
    """Capacidad total del nodo de drenador en función de Vds.

    Con p["coss_tab"] = (puntos, flat, cj0 de referencia) la Coss sale de los puntos de la hoja; un
    p["cj0"] distinto del de referencia la escala. Sin esa clave sale de la ley cj0, vj, mj."""
    c1x, cj0, vj, m = p["C1x"], p["cj0"], p["vj"], p["mj"]
    floor = -.5 * vj           # la ley de juntura se prolonga constante en directa
    if not cj0:
        return lambda v: c1x
    if p.get("coss_tab"):
        points, flat, ref = p["coss_tab"]
        curve = coss_curve(points, flat, ref, vj, m)
        c, dc, step, off, top, k = curve.c, curve.dc, curve.step, curve.off, curve.top, cj0 / ref

        def cap(v):
            if v > top:
                return c1x + k * curve.law(v)
            u = math.sqrt(v + off) * step if v > -off else 0.0
            i = int(u)
            return c1x + k * (c[i] + (u - i) * dc[i])
        return cap
    return lambda v: c1x + cj0 / (1 + (v if v > floor else floor) / vj) ** m


def cap_current(p, x, v_end):
    """Corriente en la capacidad de drenador justo antes de cerrar, con estados x."""
    return x[1] - x[2] + (p["vcc"] - v_end) / p["rp"]


def period(p, x0, n_samp, diode=True, record=False):
    """Integra un período desde el cierre con estados x0.

    Devuelve (estados finales, Vds final, Po en RL, registro). `registro` es None salvo
    record=True."""
    vcc, ron, L1, c2, gp = p["vcc"], p["ron"], p["L1"], p["C2"], 1 / p["rp"]
    a, b, ko, zo, _ = chain(p)
    cap = _cap(p)
    T = 1.0 / p["f"]
    half = n_samp // 2
    h0 = T / n_samp
    sub = max(1, math.ceil(h0 * _rate(a, b) / RK_LIMIT))
    if sub > SUB_MAX:
        raise ArithmeticError("red de salida demasiado rápida para el paso")
    tf = p["tf"]
    i_rev = -DIODE_VF / ron if diode else -math.inf   # con más corriente inversa conduce el diodo
    kon = 1 / (1 + ron * gp)
    ko += 3                                           # posición en el vector de estados completo

    def i_on(s):
        """Corriente que llega al interruptor cerrado (canal más diodo)."""
        return (s[2] + vcc * gp - s[3]) * kon

    def rhs(s, isw, mode):
        """mode: 0 = cerrado, 1 = abierto, 2 = diodo en conducción."""
        v, i1, y = s[0], s[2], s[3:]
        dv = 0.0
        if mode == 0:
            i = (i1 + vcc * gp - y[0]) * kon
            v = ron * (i if i > i_rev else i_rev)
        elif mode == 1:
            dv = (i1 + (vcc - v) * gp - y[0] - isw) / cap(v)
        return [dv, y[0] / c2, (vcc - v) / L1] + [
            (q - r - ak * yk) * bk
            for q, yk, r, ak, bk in zip([v - s[1]] + y, y, y[1:] + [0.0], a, b)]

    def rk(s, t, h, i0, mode):
        """Paso RK4. t se cuenta desde la apertura; devuelve estado y ∫v·i_sw dt."""
        a0 = am = a1 = 0.0
        if mode and t < tf:
            a0 = i0 * (1 - t / tf)
            am = i0 * max(1 - (t + h / 2) / tf, 0.0)
            a1 = i0 * max(1 - (t + h * (1 - 1e-12)) / tf, 0.0)
        h2 = h / 2
        k1 = rhs(s, a0, mode)
        s2 = [x + h2 * k for x, k in zip(s, k1)]
        k2 = rhs(s2, am, mode)
        s3 = [x + h2 * k for x, k in zip(s, k2)]
        k3 = rhs(s3, am, mode)
        s4 = [x + h * k for x, k in zip(s, k3)]
        k4 = rhs(s4, a1, mode)
        h6 = h / 6
        out = [x + h6 * (q + 2 * (r + u) + w) for x, q, r, u, w in zip(s, k1, k2, k3, k4)]
        return out, h6 * (s[0] * a0 + 2 * (s2[0] + s3[0]) * am + out[0] * a1)

    s = [0.0] + list(x0)
    e_off = e_diode = po = 0.0
    rec = dict(vd=[], vo=[], isw=[], i1=[], ic1=[], vc2=[], y=[]) if record else None

    def log(isw, on, clamped=False):
        nonlocal po
        vo = zo * s[ko]
        po += vo * vo
        if record:
            sw = max(i_on(s), i_rev) if on else isw
            v = ron * sw if on else s[0]
            rec["vd"].append(v)
            rec["vo"].append(vo)
            rec["isw"].append(sw)
            rec["i1"].append(s[2])
            rec["ic1"].append(0.0 if on or clamped else s[2] + (vcc - v) * gp - s[3] - isw)
            rec["vc2"].append(abs(s[1]))
            rec["y"].append(s[3:])

    h = h0 / sub
    for _ in range(half):
        log(0.0, True)
        e_diode += DIODE_VF * max(i_rev - i_on(s), 0.0) * h0
        for _ in range(sub):
            s, _e = rk(s, 0.0, h, 0.0, 0)
    ioff = i_on(s)
    s[0] = ron * ioff
    mode, t = 1, 0.0
    for k in range(half):
        log(ioff * (1 - t / tf) if t < tf else 0.0, False, mode == 2)
        end = (k + 1) * h0
        while t < end - 1e-9 * h0:
            dt = min(h, end - t)
            if t < tf < t + dt * (1 - 1e-9):
                dt = tf - t                      # el fin de la rampa cae en un borde de paso
            sn, e = rk(s, t, dt, ioff, mode)
            if diode and mode == 1 and sn[0] < -DIODE_VF:
                frac = min(max((s[0] + DIODE_VF) / max(s[0] - sn[0], 1e-30), 0.0), 1.0)
                dt *= frac
                if dt > 1e-9 * h0:
                    sn, e = rk(s, t, dt, ioff, 1)
                else:
                    sn, e, dt = list(s), 0.0, 0.0
                sn[0] = -DIODE_VF
                mode = 2
            elif mode == 2:
                i = sn[2] + (vcc + DIODE_VF) * gp - sn[3]
                e_diode += DIODE_VF * max(-i, 0.0) * dt
                if i >= 0:
                    mode = 1
            e_off += e
            s = sn
            t = t + dt
    if record:
        rec.update(ioff=ioff, p_off=e_off * p["f"], p_diode=e_diode * p["f"])
    return s[1:], s[0], po / n_samp / p["rl"], rec


def _inverse(m):
    """Inversa de una matriz, por columnas."""
    n = len(m)
    cols = lin_solve(m, [[float(i == j) for i in range(n)] for j in range(n)])
    return [list(r) for r in zip(*cols)]


def steady(p, x0, n_samp, diode=True, cache=None, settle=True):
    """Régimen permanente con componentes fijos.

    Newton con jacobiano reutilizado: se recalcula solo si la convergencia se frena.
    `cache` (lista) comparte la inversa entre circuitos parecidos. Si Newton no
    converge, integra hasta que el transitorio se extinga (salvo con settle=False)."""
    n = n_states(p)
    x = (list(x0) + [0.0] * n)[:n]
    vs, cur = p["vcc"], max(abs(x[1]), 1e-3 * p["vcc"] / p["rl"], 1e-9)
    scale = [vs, cur] + [vs if k % 2 else cur for k in range(n - 2)]
    z = [q / c for q, c in zip(x, scale)]

    def resid(v):
        xe = period(p, [q * c for q, c in zip(v, scale)], n_samp, diode)[0]
        return [q / c - w for q, c, w in zip(xe, scale, v)]

    def norm(f):
        m = max(abs(q) for q in f)
        return m if math.isfinite(m) else math.inf

    inv = cache[0] if cache and len(cache[0]) == n else None
    try:
        fx = resid(z)
        err, fresh = norm(fx), False
        for _ in range(60 if settle else 15):
            if err < 1e-7:
                return [q * c for q, c in zip(z, scale)]
            if inv is None:
                cols = []
                for j in range(n):
                    zp = z[:]
                    zp[j] += 1e-6
                    cols.append([(q - r) / 1e-6 for q, r in zip(resid(zp), fx)])
                inv, fresh = _inverse([list(r) for r in zip(*cols)]), True
                if cache is not None:
                    cache[:] = [inv]
            dz = [-sum(q * r for q, r in zip(row, fx)) for row in inv]
            step = 1.0
            while True:
                zn = [q + step * r for q, r in zip(z, dz)]
                fn = resid(zn)
                en = norm(fn)
                if en < (.5 if step == 1.0 else 1.0) * err or not fresh or step < .01:
                    break
                step *= .5
            if en < err:
                z, fx = zn, fn
                if en > .5 * err:
                    inv, fresh = None, False
                err = en
            elif fresh:
                break
            else:
                inv = None
    except (ArithmeticError, ValueError):
        pass
    x = [q * c for q, c in zip(z, scale)]
    for _ in range(600 if settle else 0):
        xe = period(p, x, n_samp, diode)[0]
        if not all(math.isfinite(v) for v in xe):
            break
        err = max(abs(q - r) / c for q, r, c in zip(xe, x, scale))
        x = xe
        if err < 1e-5:
            return x
    raise ArithmeticError("sin régimen permanente")


def spectral_radius(m):
    """Mayor módulo de los autovalores de m, como límite de ‖m^k‖^(1/k) (cuadrados sucesivos)."""
    n, log, k = len(m), 0.0, 1
    for _ in range(12):
        big = max(sum(abs(v) for v in row) for row in m)
        if big == 0:
            return 0.0
        m = [[v / big for v in row] for row in m]
        log += math.log(big) / k
        m = [[sum(m[i][q] * m[q][j] for q in range(n)) for j in range(n)] for i in range(n)]
        k *= 2
    return math.exp(log + math.log(max(max(sum(abs(v) for v in row) for row in m), 1e-300)) / k)


def multiplier(p, x, n_samp, diode=True):
    """Mayor multiplicador de Floquet (módulo) del régimen permanente x.

    Mide cuánto queda de una perturbación pequeña después de un período. Con más de 1 el régimen no se
    sostiene: el circuito real pasa a otro, por ejemplo con un período de por medio."""
    n, vs = len(x), p["vcc"]
    cur = max(abs(x[1]), 1e-3 * vs / p["rl"], 1e-9)
    scale = [vs, cur] + [vs if k % 2 else cur for k in range(n - 2)]
    cols = []
    for j in range(n):
        ends = []
        for sign in (1, -1):
            xp = list(x)
            xp[j] += sign * 1e-5 * scale[j]
            ends.append(period(p, xp, n_samp, diode)[0])
        cols.append([(a - b) / 2e-5 / c for a, b, c in zip(*ends, scale)])
    return spectral_radius([list(r) for r in zip(*cols)])


def simulate(p, x0, n_samp, diode=True, cache=None):
    """Régimen permanente con formas de onda, potencias y pérdidas de un período."""
    x = steady(p, x0, n_samp, diode, cache)
    _, v_end, po, r = period(p, x, n_samp, diode, True)
    half, vcc = n_samp // 2, p["vcc"]

    def ms(q):
        return sum(v * v for v in q) / n_samp

    on = [q * q for q in r["isw"][:half]] + [r["ioff"] ** 2]
    p_ron = p["ron"] * (sum(on) - (on[0] + on[-1]) / 2) / n_samp
    ms_y = [ms(c) for c in zip(*r["y"])]
    kind = p["kind"]
    ms3 = ms_y[2] if kind == 2 else ms_y[0]
    # con el diodo en conducción la descarga desde −VF es despreciable frente a su pérdida
    r.update(x0=x, po=po, vds0=v_end, ic1_end=cap_current(p, x, v_end), p_ron=p_ron,
             idc=sum(r["i1"]) / n_samp + sum(vcc - v for v in r["vd"]) / n_samp / p["rp"],
             p_on=charge_energy(p, v_end) * p["f"], ion_pk=max(v_end, 0.0) / p["ron"],
             ms1=ms(r["i1"]), ms2=ms_y[0], ms3=ms3, msc1=ms(r["ic1"]), irms=math.sqrt(ms(r["isw"])),
             vcm=max(abs(y[1]) for y in r["y"]) if kind else 0.0)
    r["p_l1"] = sum((vcc - v) ** 2 for v in r["vd"]) / n_samp / p["rp"]
    r["p_l2"], r["p_c2"], r["p_lm"] = p["rl2"] * r["ms2"], p["rc2"] * r["ms2"], p["rm"] * ms3
    r["p_cm"] = p["gcm"] * ms_y[1] if kind else 0.0
    r["lpf"] = lpf_stress(p, r["y"])
    r["p_lpf"] = sum(g * ms_y[k] for k, g in chain(p)[4])
    return r


def cgd_law(low, top, slope):
    """Cgd en función de Vgd: de `low` (Vds alta) a `top` (canal formado), con la transición `slope` en 1/V."""
    s = (top - low) / (1 + math.pi / 2)
    return lambda v: low + s * (math.pi / 2 + (math.atan(slope * v) if v < 0 else math.tanh(slope * v)))


def gate_regime(p, g, x0, v0=0.0, n=GATE_STEPS, periods=GATE_PERIODS):
    """Régimen de los componentes p con compuerta y canal reales, integrando desde el estado x0.

    g: r (Ω, driver más Rg interna), vgs (V de la onda cuadrada), vth, kp (A/V²), rs (Ω en serie con el
    canal), ls (H de source), cgs (F) y cgd = (low, top, slope) de cgd_law() en F, F y 1/V.
    El driver sube en t = 0 y baja en T/2. La corriente del canal es un estado: ls no la deja saltar, salvo
    que Vgs no alcance para sostenerla y el canal sature. La tensión en ls se resta del driver y del drenador.
    La cadena avanza por punto medio y Vgs relaja en forma exacta con las capacidades congeladas.

    Devuelve dict: p_fet (W que el FET toma del drenador: canal, diodo y lo que Cgd pasa a la compuerta), po (W en RL), pin (W de Vdd), vpk (V), v_on (Vds cuando la
    compuerta llega a Vth al cerrar), p_drive (W del driver), vo (complejo, fundamental de la salida en V
    pico), x y v (estado final). None si no llega al régimen en `periods` períodos."""
    a, b, ko, zo, _ = chain(p)
    cap, cgd, cgs = _cap(p), cgd_law(*g["cgd"]), g["cgs"]
    vcc, gp, rl, c2, l1 = p["vcc"], 1 / p["rp"], p["rl"], p["C2"], p["L1"]
    r, vth, kp, rs, ls, rd = g["r"], g["vth"], g["kp"], g["rs"], g["ls"], .1 * p["ron"] + .01
    span = 1 / p["f"]
    fast = max(_rate(a, b) / GATE_RATE, 1 / math.sqrt(ls * cap(1.0)) / GATE_RING)
    n = max(n, 2 * math.ceil(span * fast / 2))
    h, turn = span / n, [2 * math.pi * k / n for k in range(n)]
    turn = [complex(math.cos(q), -math.sin(q)) for q in turn]

    def channel(i, vov, vd):
        """Un paso de la corriente de canal con la tensión vd entre drenador y masa: (corriente, tensión en ls,
        dI/dVgs, que solo es distinta de 0 en saturación)."""
        if vov <= 0:
            return 0.0, 0.0, 0.0
        sat = .5 * kp * vov * vov
        if i < sat:
            root = math.sqrt(vov * vov - 2 * i / kp)                      # sobretensión en el extremo de drenador
            new = i + (vd - vov + root - rs * i) * h / (ls + h * (rs + 1 / (kp * max(root, .05 * vov))))
            if new < sat:
                return new, ls * (new - i) / h, 0.0
        return sat, 0.0, kp * vov

    def rates(x, v):
        """Derivadas de vC2, iL1 y la cadena de salida."""
        y = x[2:]
        return [y[0] / c2, (vcc - v) / l1] + [
            (u - w - ak * yk) * bk for u, yk, w, ak, bk in zip([v - x[0]] + y, y, y[1:] + [0.0], a, b)]

    v, vg, dv, i, x, last = v0, 0.0, 0.0, 0.0, list(x0), None
    for turns in range(periods):
        e = po = pin = drive = vpk = 0.0
        first, v_on = 0j, None
        for k in range(n):
            drv = g["vgs"] if k < n // 2 else 0.0
            xm = [u + .5 * h * w for u, w in zip(x, rates(x, v))]
            i, vs, gm = channel(i, vg - vth, v)
            cg = cgd(vg - v)
            ct = max(cap(v) - cgd(-max(v, 0.0)), 0.0) + cg        # la hoja da Coss con Vgs = 0: Cgd sigue a la compuerta
            # Vgs: driver sobre r, menos la tensión en ls, más la corriente de Miller sobre r
            target = drv - vs + r * cg * dv
            vgn = target + (vg - target) * math.exp(-h / (r * (cgs + cg) + gm * ls))
            # Vds: con tensión bajo −DIODE_VF el diodo conduce sobre rd
            z = h / (rd * ct) if v < -DIODE_VF else 0.0
            flow = xm[1] - xm[2] + (vcc - v) * gp - i + cg * (vgn - vg) / h
            vn = v + flow * h / ct if not z else -DIODE_VF + rd * flow + (v + DIODE_VF - rd * flow) * math.exp(-z)
            vm, dv = .5 * (v + vn), (vn - v) / h
            x = [u + h * w for u, w in zip(x, rates(xm, vm))]
            if v_on is None and drv and vgn >= vth:
                v_on = v
            # lo que sale del nodo de drenador hacia el FET, sin la carga de Cds
            e += vm * (i + cg * (dv - (vgn - vg) / h) + min(vm + DIODE_VF, 0.0) / rd)
            drive += drv * (drv - vs - vg) / r
            vo = zo * x[2 + ko]
            po += vo * vo
            first += vo * turn[k]
            pin += vcc * (x[1] + (vcc - vm) * gp)
            v, vg, vpk = vn, vgn, max(vpk, vn)
        if not math.isfinite(v + vg + po + e):
            return None
        now = dict(p_fet=e / n, po=po / n / rl, pin=pin / n, vpk=vpk, v_on=v if v_on is None else v_on,
                   p_drive=drive / n, vo=2 * first / n, x=x, v=v)
        if last and turns > 5 and all(abs(now[q] - last[q]) < GATE_TOL * abs(last[q]) for q in ("p_fet", "po")):
            return now
        last = now
    return None


def fit_junction(points):
    """Ajusta (cj0, vj, m) de C = cj0/(1 + v/vj)^m a pares (v, C) de la hoja de datos."""
    best = None
    for a in range(29):
        vj = .2 * 10 ** (a / 20)
        for b in range(61):
            m = .2 + .01 * b
            g = [(1 + v / vj) ** -m for v, _ in points]
            lg = sum(math.log(c / q) for (_, c), q in zip(points, g)) / len(points)
            err = sum((math.log(c / q) - lg) ** 2 for (_, c), q in zip(points, g))
            if best is None or err < best[0] - 1e-15:
                best = (err, math.exp(lg), vj, m)
    return best[1:]
