"""HordeDefence - prosedurel bina detaylari (cephe, cati), Kontrol Merkezi, arka plan binalari, sokak kablolari.
Calistirma (proje kokunden, arayuzsuz):
  blender -b --factory-startup -P Tools/Blender/build_env_buildings.py [-- SM_Bld_7 SM_ControlCenter ...] [preview=C:/yol/on.png]
Girdi: ArtSource/Blender/Environment/layout.json (Tools/Unity/ExportEnvLayout.cs). Cikti: Assets/Art/Models/Env/Buildings/*.fbx
Oyundaki dolu kutu duvar olarak kalir; burada yalniz cevresine giydirilen kabuk uretilir. Orijin: kutunun alt orta noktasi.
Kural: y < 2.6'da duvardan en cok 0.35 m, ustunde 1.2 m cikinti (kaldirimda birimler yurur).
"""
import sys, os, json, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector
import hd_env as E
from hd_env import U, box, cyl

SLOTS = ["Wall", "Trim", "Glass", "WindowLit", "WindowCool", "Steel", "Rust", "Roof", "Wood", "Awning", "Dark", "Concrete"]
WALL, TRIM, GLASS, LIT, COOL, STEEL, RUST, ROOF, WOOD, AWN, DARK, CONC, LAMP, RED = range(14)
FLOOR0, STOREY = 3.4, 3.2


class Face:
    """Cephe duzlemi: s = cephe boyunca, y = yukari, d = duvardan disari."""
    def __init__(self, bm, origin, normal, width):
        self.bm, self.o, self.n, self.w = bm, Vector(origin), Vector(normal), width
        self.t = Vector((self.n.z, 0, -self.n.x))

    def p(self, s, y, d):
        return self.o + self.t * s + self.n * d + Vector((0, y, 0))

    def box(self, s, y, d0, d1, w, h, mat, ang=0, back=False):
        """Merkez (s, y), boyut w x h, derinlik d0..d1; ang: cephe duzleminde derece. Duvara bakan yuz cizilmez."""
        a = math.radians(ang); ca, sa = math.cos(a), math.sin(a); v = []
        for d in (d0, d1):
            for u, q in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                x, z = u * w / 2, q * h / 2
                v.append(self.bm.verts.new(U(*self.p(s + x * ca - z * sa, y + x * sa + z * ca, d))))
        c = sum((k.co for k in v), Vector()) / 8
        quads = [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)] + ([(3, 2, 1, 0)] if back else [])
        for q in quads: self.quad([v[i] for i in q], mat, c)

    def quad(self, vs, mat, centre=None):
        f = self.bm.faces.new(vs); f.material_index = mat; f.normal_update()
        ref = (f.calc_center_median() - centre) if centre is not None else (U(*self.n) - U(0, 0, 0))
        if f.normal.dot(ref) < 0: f.normal_flip()
        return f

    def pane(self, s, y, d, w, h, mat):
        self.quad([self.bm.verts.new(U(*self.p(s + a * w / 2, y + b * h / 2, d))) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], mat)

    def pipe(self, a, b, r, mat, n=6):
        cyl(self.bm, self.p(*a), self.p(*b), r, n=n, mat=mat, caps=False)


# ------------------------------------------------------------------ pencereler
def pane_mat(r, lit=.12):
    k = r.random()
    return LIT if k < lit * .78 else COOL if k < lit else GLASS


def window(F, r, s, y, w, h, st):
    k = r.random()
    m = pane_mat(r)
    broken, boarded = k < .1, .1 <= k < .21
    F.pane(s, y, .03, w, h, DARK if broken or (boarded and m == GLASS) else m)
    fr = st["frame"]; t = .09
    F.box(s, y + h / 2, 0, .13, w + t * 2, t, fr); F.box(s, y - h / 2, 0, .13, w + t * 2, t, fr)
    for q in (-1, 1): F.box(s + q * w / 2, y, 0, .13, t, h, fr)
    if not broken:
        for i in range(1, st["mull"] + 1): F.box(s - w / 2 + w * i / (st["mull"] + 1), y, 0, .085, .05, h, fr)
        if st["rail"]: F.box(s, y + h * st["rail"], 0, .095, w, .055, fr)
    else:   # kirik cam: cercevede kalan parcalar
        for _ in range(3):
            q = r.choice((-1, 1)); a = s + q * w / 2; b = y + r.uniform(-.5, .5) * h
            vs = [F.bm.verts.new(U(*F.p(x, z, .05))) for x, z in ((a, b - r.uniform(.1, .3)), (a, b + r.uniform(.1, .35)), (a - q * r.uniform(.15, w * .55), b + r.uniform(-.2, .2)))]
            F.quad(vs, GLASS)
    F.box(s, y - h / 2 - .1, 0, .24, w + .34, .11, st["trim"])
    if st["lintel"]:
        F.box(s, y + h / 2 + .17, 0, .19, w + .4, .24, st["trim"])
        if st["lintel"] > 1: F.box(s, y + h / 2 + .19, 0, .25, .2, .32, st["trim"])
    if boarded:
        for i in range(r.randint(2, 4)):
            F.box(s + r.uniform(-.08, .08), y + (i - 1.2) * h * .27, .13, .17, w + r.uniform(.15, .4), .2, WOOD, r.uniform(-13, 13))


def simple_windows(F, r, y0, y1, style_w=1.1, h=1.5, mat=TRIM, lit=.12, sill=True, smin=None, smax=None):
    """Yan / arka cephe: cerceve + cam + denizlik."""
    lo, hi = (smin if smin is not None else -F.w / 2), (smax if smax is not None else F.w / 2)
    n = max(1, int((hi - lo - 1) / 3.1)); y = FLOOR0
    while y + h / 2 + .3 < y1:
        if y - h / 2 > y0:
            for i in range(n):
                s = lo + (hi - lo) * (i + .5) / n
                if r.random() < .12: continue
                F.box(s, y, 0, .07, style_w + .2, h + .2, mat); F.pane(s, y, .075, style_w, h, pane_mat(r, lit))
                F.box(s, y, 0, .1, .05, h, mat)
                if sill: F.box(s, y - h / 2 - .14, 0, .18, style_w + .35, .1, TRIM)
        y += STOREY


# ------------------------------------------------------------------ zemin kat
def shutter(F, r, s, w, y0, y1, d=.05):
    n = 11; op = r.choice((0, 0, .25, .5)); lo = y0 + (y1 - y0) * op
    F.pane(s, (y0 + y1) / 2, .02, w, y1 - y0, DARK)
    m = STEEL if r.random() < .7 else RUST
    for i in range(n):
        q = (y1 - lo) / n; F.box(s, lo + q * (i + .5), .02, d + (.05 if i % 2 else .02), w, q * .94, m)
    F.box(s, y1 + .1, 0, .28, w + .1, .26, STEEL)


def door(F, r, s, y0, w=1.05, h=2.15, d=.1):
    F.box(s, y0 + h / 2, 0, .06, w, h, r.choice((WOOD, STEEL, DARK, RUST)))
    for q in (-1, 1): F.box(s + q * (w / 2 + .06), y0 + h / 2, 0, .16, .13, h + .1, TRIM)
    F.box(s, y0 + h + .08, 0, .2, w + .3, .17, TRIM)
    F.pane(s, y0 + h * .72, .07, w * .6, h * .32, GLASS); F.box(s + w * .38, y0 + h * .47, .06, .13, .05, .18, STEEL)
    F.box(s, y0 + .06, 0, .32, w + .4, .13, CONC)


def shopfront(F, r, w, st):
    """Tum zemin kat dukkan (0,2 - 4,4 m): vitrin, kepenk, kapi, tabela, tente."""
    g = .2; n = max(2, round((w - .8) / 3.4)); bay = (w - .8) / n; di = r.randrange(n)
    F.box(0, 4.52, 0, .3, w, .22, TRIM); F.box(0, g + .14, 0, .12, w - .3, .28, CONC)
    for i in range(n + 1): F.box(-w / 2 + .4 + bay * i, 2.3, 0, .24, .42, 4.3, st["pier"])
    for i in range(n):
        s = -w / 2 + .4 + bay * (i + .5); bw = bay - .52; kind = r.random(); top = 2.62
        if i == di:
            door(F, r, s + bw * .28, g); bw2 = bw * .5; s2 = s - bw * .22
        else: bw2, s2 = bw, s
        if kind < .36: shutter(F, r, s2, bw2, g + .1, top)
        else:
            m = pane_mat(r, .16); brk = r.random() < .3
            F.pane(s2, (g + .55 + top) / 2, .03, bw2, top - g - .55, DARK if brk else m)
            F.box(s2, g + .33, 0, .14, bw2, .5, r.choice((WOOD, CONC, TRIM)))
            k = max(1, round(bw2 / 1.15))
            for j in range(k + 1): F.box(s2 - bw2 / 2 + bw2 * j / k, (g + .55 + top) / 2, 0, .12, .07, top - g - .55, STEEL)
            F.box(s2, top, 0, .14, bw2 + .07, .08, STEEL); F.box(s2, 2.1, 0, .1, bw2, .05, STEEL)
            if brk:
                for j in range(r.randint(2, 4)): F.box(s2 + r.uniform(-.1, .1), 1.05 + j * .42, .13, .18, bw2 * r.uniform(.8, 1.02), .24, WOOD, r.uniform(-9, 9))
        # tabela + tente
        F.box(s, 3.62, 0, .16, bw + .1, .74, r.choice((DARK, AWN, STEEL, WOOD, TRIM)))
        F.box(s, 3.62, .16, .19, bw - .15, .52, r.choice((TRIM, DARK, AWN, LIT if r.random() < .25 else TRIM)))
        if r.random() < .5:
            aw, m = bw + .05, r.choice((AWN, AWN, TRIM, WALL)); k = 6
            for j in range(k):   # tente seritleri, bir kismi yirtik
                if r.random() < .12: continue
                a, b = s - aw / 2 + aw * j / k, s - aw / 2 + aw * (j + 1) / k; q = AWN if j % 2 else m
                y1 = 2.72 + r.uniform(0, .06)
                vs = [F.bm.verts.new(U(*F.p(x, y, d))) for x, y, d in ((a, 3.3, .12), (b, 3.3, .12), (b, y1, 1.05), (a, y1, 1.05))]
                f = F.quad(vs, q)
                if f.normal.z < 0: f.normal_flip()
                F.box((a + b) / 2, y1 - .05, 1.03, 1.06, b - a, .16, q, back=True)
            for q in (-1, 1): F.pipe((s + q * aw / 2, 3.2, .1), (s + q * aw / 2, 2.74, 1.02), .018, STEEL, 4)
        elif r.random() < .5:
            F.box(s, 4.12, .12, .5, .1, .06, STEEL); F.box(s, 4.02, .38, .56, .34, .12, STEEL); F.pane(s, 3.955, .47, .01, .01, LIT)


def residential(F, r, w, st, slots_s, bw):
    """Giris kati: kapi + parmaklikli kucuk pencereler (ilk kat pencereleri 3,4 m'de)."""
    F.box(0, .55, 0, .14, w - .1, .75, CONC); F.box(0, .96, 0, .19, w - .1, .1, TRIM)
    di = r.randrange(len(slots_s))
    for i, s in enumerate(slots_s):
        if i == di: door(F, r, s, .2, 1.15, 2.0); continue
        F.pane(s, 1.65, .03, .95, .85, pane_mat(r)); F.box(s, 2.13, 0, .15, 1.2, .12, TRIM); F.box(s, 1.17, 0, .18, 1.2, .1, TRIM)
        for q in range(-2, 3): F.box(s + q * .2, 1.65, .08, .11, .03, .9, RUST)


# ------------------------------------------------------------------ cephe ekleri
def fire_escape(F, r, s, floors, y_top, m):
    w, d0, d1 = 3.5, .12, 1.1; ys = [FLOOR0 + STOREY * k - 1.12 for k in floors]
    for j, y in enumerate(ys):
        F.box(s, y, d1 - .05, d1, w, .1, m, back=True); F.box(s, y, d0, d0 + .05, w, .1, m)
        for q in (-1, 1):
            F.box(s + q * w / 2, y, d0, d1, .06, .1, m, back=True); F.pipe((s + q * w * .42, y - .75, .02), (s + q * w * .42, y - .04, d1 - .1), .025, m, 4)
        hole = 1 if j % 2 else -1          # merdiven bosluğu
        for k in range(7):
            dd = d0 + .09 + k * .135
            if k < 3: F.box(s, y + .02, dd, dd + .07, w, .025, m, back=True)
            else: F.box(s - hole * w * .16, y + .02, dd, dd + .07, w * .68, .025, m, back=True)
        for yy in (.5, .98):
            F.box(s, y + yy, d1 - .04, d1, w, .035, m, back=True)
            for q in (-1, 1): F.box(s + q * w / 2, y + yy, d0, d1, .035, .035, m, back=True)
        for k in range(9): F.box(s - w / 2 + w * k / 8, y + .5, d1 - .035, d1, .028, .98, m, back=True)
        if j + 1 < len(ys):                # caprak merdiven
            dy = ys[j + 1] - y; run = 2.5; hs = -1 if (j + 1) % 2 == 0 else 1
            a0, a1 = s + hs * (w * .5 - .15 - run), s + hs * (w * .5 - .15)
            L = math.hypot(run, dy); ang = math.degrees(math.atan2(dy, a1 - a0))
            for dd in (.55, 1.0): F.box((a0 + a1) / 2, y + dy / 2, dd, dd + .035, L, .11, m, ang, back=True)
            for k in range(9): F.box(a0 + (a1 - a0) * (k + .5) / 9, y + dy * (k + .5) / 9, .58, 1.0, .2, .025, m, back=True)
    y = ys[0]
    for q in (-.2, .2): F.box(s - w * .33 + q, (y + 2.7) / 2 + .25, .9, .93, .03, y - 2.7 + .5, m, back=True)
    yy = 2.75
    while yy < y + .3: F.box(s - w * .33, yy, .9, .93, .4, .025, m, back=True); yy += .28


def balcony(F, r, s, y, w):
    F.box(s, y, 0, 1.05, w, .14, CONC); F.box(s, y - .05, 1.0, 1.1, w + .06, .2, TRIM)
    for q in (-1, 1): F.box(s + q * w * .36, y - .2, 0, .6, .14, .28, TRIM)
    for yy in (.95,):
        F.box(s, y + yy, .99, 1.05, w, .05, STEEL, back=True)
        for q in (-1, 1): F.box(s + q * (w / 2 - .02), y + yy, 0, 1.05, .05, .05, STEEL, back=True)
    n = int(w / .22)
    for k in range(n + 1): F.box(s - w / 2 + w * k / n, y + .5, 1.0, 1.03, .025, .88, STEEL, back=True)
    for q in (-1, 1):
        for k in range(3): F.box(s + q * (w / 2 - .02), y + .5, .25 + k * .28, .275 + k * .28, .025, .88, STEEL, back=True)
    if r.random() < .5: F.box(s + r.uniform(-.4, .4), y + .28, .3, .75, .7, .42, r.choice((WOOD, RUST, CONC)), back=True)
    if r.random() < .4: F.box(s + r.uniform(-.3, .3), y + .6, 1.03, 1.07, .8, .75, r.choice((AWN, TRIM)), back=True)


def wall_ac(F, r, s, y):
    F.box(s, y, .02, .47, .82, .56, STEEL); F.pane(s - .1, y, .475, .46, .46, DARK)
    for q in (-1, 1): F.box(s + q * .3, y - .34, 0, .45, .05, .1, RUST)
    F.pipe((s + .35, y - .2, .06), (s + .35, y - 1.0, .06), .02, DARK, 4)


# ------------------------------------------------------------------ cati
class RoofPlan:
    """Cati yerlesimi: cakismayan dikdortgenler (yerel x, z)."""
    def __init__(self, r, x0, x1, z0, z1, taken=()):
        self.r, self.b, self.t = r, (x0, x1, z0, z1), list(taken)

    def spot(self, w, d, edge=.25, tries=40):
        x0, x1, z0, z1 = self.b
        if x1 - x0 < w + edge * 2 or z1 - z0 < d + edge * 2: return None
        for _ in range(tries):
            x, z = self.r.uniform(x0 + edge + w / 2, x1 - edge - w / 2), self.r.uniform(z0 + edge + d / 2, z1 - edge - d / 2)
            if all(abs(x - a) > (w + c) / 2 + .15 or abs(z - b) > (d + e) / 2 + .15 for a, b, c, e in self.t):
                self.t.append((x, z, w, d)); return x, z
        return None


def ac_unit(bm, r, x, y, z, w, h, d, fans):
    for a in (-1, 1): box(bm, (x + a * w * .4, y + .07, z), (.12, .14, d), CONC)
    box(bm, (x, y + .14 + h / 2, z), (w, h, d), STEEL); box(bm, (x, y + .17 + h, z), (w + .06, .06, d + .06), STEEL)
    for k in range(4): box(bm, (x, y + .3 + h * .19 * k, z), (w + .03, .05, d + .03), DARK)
    for k in range(fans):
        fx = x + (k - (fans - 1) / 2) * w / fans; rr = min(w / fans, d) * .4; t = y + .2 + h
        cyl(bm, (fx, t, z), (fx, t + .14, z), rr, n=12, mat=STEEL); cyl(bm, (fx, t + .141, z), (fx, t + .143, z), rr * .86, n=12, mat=DARK)
        for a in (0, 60, 120): box(bm, (fx, t + .16, z), (rr * 1.6, .02, .1), STEEL, (0, a + r.uniform(0, 50), 0))


def water_tank(bm, r, x, y, z, big=1.0):
    R, H, L = 1.25 * big, 2.3 * big, 1.7
    for a in (-1, 1):
        for b in (-1, 1): cyl(bm, (x + a * R * .8, y, z + b * R * .8), (x + a * R * .62, y + L, z + b * R * .62), .07, n=5, mat=RUST)
    for a in (-1, 1):
        box(bm, (x, y + L * .5, z + a * R * .71), (R * 1.9, .06, .05), RUST, (0, 0, a * 38)); box(bm, (x + a * R * .71, y + L * .5, z), (.05, .06, R * 1.9), RUST, (a * 38, 0, 0))
    box(bm, (x, y + L, z), (R * 2.05, .14, R * 2.05), WOOD)
    cyl(bm, (x, y + L + .07, z), (x, y + L + H, z), R, R * .95, 16, WOOD)
    for k in range(4): cyl(bm, (x, y + L + .3 + k * H * .24, z), (x, y + L + .36 + k * H * .24, z), R * 1.02, n=16, mat=RUST, caps=False)
    cyl(bm, (x, y + L + H, z), (x, y + L + H + .75 * big, z), R * 1.1, .06, 16, RUST)
    cyl(bm, (x + R * .5, y, z), (x + R * .5, y + L, z), .07, n=6, mat=STEEL, caps=False)


def stair_hut(bm, r, x, y, z, w, d, h, ns):
    box(bm, (x, y + h / 2, z), (w, h, d), WALL); box(bm, (x, y + h + .06, z), (w + .3, .14, d + .3), TRIM); box(bm, (x, y + h + .135, z), (w + .1, .02, d + .1), ROOF)
    fx = x + ns * w / 2
    box(bm, (fx, y + 1.0, z), (.08, 2.0, 1.0), r.choice((RUST, STEEL, DARK))); box(bm, (fx, y + 2.08, z), (.3, .1, 1.3), TRIM); box(bm, (fx + ns * .35, y + .06, z), (.7, .12, 1.2), CONC)
    cyl(bm, (x, y + h, z + d * .25), (x, y + h + 1.5, z + d * .25), .03, n=5, mat=STEEL)


def rubble(bm, r, x, y, z, n, spread, mats=(CONC, WALL, RUST)):
    for _ in range(n):
        s = r.uniform(.12, .42)
        box(bm, (x + r.gauss(0, spread), y + s * .18, z + r.gauss(0, spread)), (s, s * r.uniform(.3, .7), s * r.uniform(.6, 1.3)), r.choice(mats), (r.uniform(-20, 20), r.uniform(0, 180), r.uniform(-20, 20)))


def roof(bm, r, x0, x1, z0, z1, y, ns, kind, ph):
    """x0..x1, z0..z1: cati alani; y: cati yuzeyi; ns: sokak yonu (+1/-1, x)."""
    T = .24; cx, cz, w, d = (x0 + x1) / 2, (z0 + z1) / 2, x1 - x0, z1 - z0
    fs = box(bm, (cx, y - .005, cz), (w - .02, .01, d - .02), ROOF)
    for a, (px, pz, sx, sz) in enumerate(((x0 + T / 2, cz, T, d), (x1 - T / 2, cz, T, d), (cx, z0 + T / 2, w - T * 2, T), (cx, z1 - T / 2, w - T * 2, T))):
        broken = r.random() < .22
        if not broken:
            box(bm, (px, y + ph / 2, pz), (sx, ph, sz), WALL); box(bm, (px, y + ph + .05, pz), (sx + (.12 if sx < 1 else .0), .1, sz + (.12 if sz < 1 else 0)), TRIM)
        else:   # yikik korkuluk: iki parca + moloz
            along = sz if sx < 1 else sx; g = r.uniform(.3, .6); gap = r.uniform(1.0, 2.2); ln = (along * g - gap / 2, along * (1 - g) - gap / 2)
            for q, L in zip((-1, 1), ln):
                c = q * (along / 2 - L / 2); mx, mz, bx, bz = (px, pz + c, T, L) if sx < 1 else (px + c, pz, L, T)
                box(bm, (mx, y + ph / 2, mz), (bx, ph, bz), WALL); box(bm, (mx, y + ph + .05, mz), (bx + (.12 if sx < 1 else 0), .1, bz + (.12 if sx >= 1 else 0)), TRIM)
            c = -along / 2 + ln[0] + gap / 2; mx, mz = (px, pz + c) if sx < 1 else (px + c, pz)
            box(bm, (mx, y + ph * .16, mz), (T, ph * .32, gap) if sx < 1 else (gap, ph * .32, T), WALL)
            inx = 1 if px < cx else -1; inz = 1 if pz < cz else -1
            rubble(bm, r, mx + (inx * .8 if sx < 1 else 0), y, mz + (0 if sx < 1 else inz * .8), 9, .4)
    # membran ek yerleri ve yamalar
    k = x0 + 1.6
    while k < x1 - .8: box(bm, (k, y + .008, cz), (.1, .016, d - T * 2), DARK); k += 2.0
    P = RoofPlan(r, x0 + T, x1 - T, z0 + T, z1 - T)
    if min(w, d) > 6:
        hw, hd = r.uniform(2.2, 2.8), r.uniform(2.6, 3.4); s = P.spot(hw + .9, hd + .3)
        if s: stair_hut(bm, r, s[0], y, s[1], hw, hd, r.uniform(2.2, 2.6), ns)
    if (kind == "Brick" and r.random() < .85) or r.random() < .25:
        s = P.spot(3.0, 3.0)
        if s: water_tank(bm, r, s[0], y, s[1], r.uniform(.85, 1.05))
    acs = []
    for _ in range(r.randint(2, 4)):
        f = r.choice((1, 1, 2)); aw, ad = 1.25 * f, 1.2; s = P.spot(aw + .3, ad + .4)
        if s: ac_unit(bm, r, s[0], y, s[1], aw, r.uniform(.75, 1.05), ad, f); acs.append(s)
    if len(acs) > 1:   # havalandirma kanali: iki uniteyi L seklinde baglar
        (ax, az), (bx, bz) = acs[0], acs[1]
        for c, s in (((ax + bx) / 2, az), (abs(bx - ax) + .4, .38)), ((bx, (az + bz) / 2), (.38, abs(bz - az) + .4)):
            box(bm, (c[0], y + .38, c[1]), (s[0], .34, s[1]), STEEL)
            L = max(s)
            for q in range(1, int(L / 1.2) + 1):
                o = -L / 2 + q * L / (int(L / 1.2) + 1)
                box(bm, (c[0] + (o if s[0] > s[1] else 0), y + .38, c[1] + (0 if s[0] > s[1] else o)), (.07, .4, .44) if s[0] > s[1] else (.44, .4, .07), STEEL)
                box(bm, (c[0] + (o if s[0] > s[1] else 0), y + .1, c[1] + (0 if s[0] > s[1] else o)), (.1, .2, .1), RUST)
    if r.random() < .6:
        s = P.spot(2.6, 1.8)
        if s:
            box(bm, (s[0], y + .2, s[1]), (2.3, .4, 1.5), TRIM)
            for q in (-1, 1): box(bm, (s[0], y + .55, s[1] + q * .36), (2.2, .05, .85), r.choice((GLASS, GLASS, LIT)), (q * 28, 0, 0))
            for q in range(4): box(bm, (s[0] - 1.05 + q * .7, y + .57, s[1]), (.06, .06, 1.4), STEEL)
    for _ in range(r.randint(3, 5)):
        s = P.spot(.6, .6)
        if s:
            hh = r.uniform(.5, 1.1); cyl(bm, (s[0], y, s[1]), (s[0], y + hh, s[1]), .13, n=8, mat=STEEL); cyl(bm, (s[0], y + hh + .02, s[1]), (s[0], y + hh + .22, s[1]), .26, .08, 8, r.choice((STEEL, RUST)))
    s = P.spot(.8, .8)
    if s:   # anten
        hh = r.uniform(2.6, 4.5); cyl(bm, (s[0], y, s[1]), (s[0], y + hh, s[1]), .035, .02, 5, STEEL)
        for q in range(4): box(bm, (s[0], y + hh - .25 - q * .32, s[1]), (1.3 - q * .18, .025, .025), STEEL, (0, 25, 0))
        for a in (0, 120, 240): cyl(bm, (s[0], y + hh * .7, s[1]), (s[0] + math.cos(math.radians(a)) * .9, y, s[1] + math.sin(math.radians(a)) * .9), .01, n=3, mat=DARK, caps=False)
    if r.random() < .6:
        s = P.spot(1.5, 1.3)
        if s:
            for q in range(r.randint(1, 4)):
                for k in range(5): box(bm, (s[0], y + .16 + q * .17, s[1] - .5 + k * .25), (1.2, .025, .17), WOOD, (0, q * 7, 0))
                for k in (-1, 0, 1): box(bm, (s[0] + k * .5, y + .08 + q * .17, s[1]), (.09, .12, 1.15), WOOD, (0, q * 7, 0))
    if r.random() < .6:
        s = P.spot(2.6, .9)
        if s:
            for q in range(4): box(bm, (s[0] + r.uniform(-.2, .2), y + .04 + q * .02, s[1] + (q - 1.5) * .22), (r.uniform(1.6, 2.6), .045, .19), WOOD, (0, r.uniform(-14, 14), 0))
    if r.random() < .45:
        s = P.spot(3.2, 2.2)
        if s: box(bm, (s[0], y + .012, s[1]), (3.0, .024, 2.0), r.choice((AWN, STEEL, RUST)), (0, r.uniform(-15, 15), 0))   # branda / sac yama
    for _ in range(2): rubble(bm, r, r.uniform(x0 + 1, x1 - 1), y, r.uniform(z0 + 1, z1 - 1), 6, .5)


# ------------------------------------------------------------------ bina
STYLES = {
    "Brick": dict(ww=1.15, wh=1.7, frame=TRIM, trim=TRIM, mull=1, rail=.02, lintel=2, pier=WALL, bay=2.35),
    "Beige": dict(ww=1.2, wh=1.75, frame=WOOD, trim=TRIM, mull=1, rail=.22, lintel=1, pier=TRIM, bay=2.6),
    "Gray": dict(ww=1.75, wh=1.6, frame=STEEL, trim=CONC, mull=2, rail=0, lintel=0, pier=CONC, bay=2.7),
    "Dark": dict(ww=1.5, wh=1.95, frame=STEEL, trim=CONC, mull=1, rail=.2, lintel=0, pier=CONC, bay=2.4),
}


def building(e, entries):
    r = random.Random(1000 + e["i"] * 17); bm = bmesh.new()
    kind = e["mat"].split("_")[-1]; st = STYLES[kind]
    D, H, W = e["size"]; ns = 1 if e["name"].endswith("L") else -1     # sokak yonu (x)
    F = Face(bm, (ns * D / 2, 0, 0), (ns, 0, 0), W)
    nb = max(1, int((W - .7) / st["bay"])); bay = (W - .7) / nb; ss = [-W / 2 + .35 + bay * (i + .5) for i in range(nb)]
    floors = []; k = 0
    while FLOOR0 + STOREY * k < H - 1.5: floors.append(k); k += 1
    shop = W > 7 and r.random() < .72
    if shop: shopfront(F, r, W, st)
    else: residential(F, r, W, st, ss, bay)
    top = floors[1:] if shop else floors
    fe = None
    if kind == "Brick" and nb >= 3 and len(top) >= 2 and r.random() < .8: fe = r.randrange(nb - 1)
    bal = {b for b in range(nb) if kind == "Beige" and r.random() < .5}
    ww = min(st["ww"], bay - .55)
    for f in top:
        y = FLOOR0 + STOREY * f
        for b, s in enumerate(ss):
            window(F, r, s, y, ww, st["wh"], st)
            if b in bal and y > 5: balcony(F, r, s, y - st["wh"] / 2 - .22, min(bay - .25, 2.2))
            elif r.random() < .13 and y > 5 and (fe is None or b not in (fe, fe + 1)): wall_ac(F, r, s, y - st["wh"] / 2 - .55)
        if kind in ("Gray", "Dark"):
            for s in ss: F.box(s, y - STOREY / 2 - .03, 0, .06, bay - .5, .7, STEEL if kind == "Dark" else CONC)
        elif f != top[-1] and f % 2 == 0: F.box(0, y + STOREY / 2, 0, .17, W, .2, TRIM)
    y0, y1 = (4.6 if shop else 2.35), H
    if kind in ("Gray", "Dark"):
        for i in range(nb + 1): F.box(-W / 2 + .35 + bay * i, (y0 + y1) / 2, 0, .28 if kind == "Dark" else .22, .3, y1 - y0, CONC if kind == "Gray" else st["pier"])
        F.box(0, H - .45, 0, .3, W, .3, CONC)
    else:
        for q in (-1, 1):
            F.box(q * (W / 2 - .2), (y0 + y1) / 2, 0, .2, .4, y1 - y0, WALL)
            if kind == "Beige":
                yy = y0 + .3
                while yy < H - .8: F.box(q * (W / 2 - .28), yy, 0, .25, .56, .34, TRIM); yy += .72
        F.box(0, H - .72, 0, .16, W, .16, TRIM); F.box(0, H - .1, 0, .26, W, .2, TRIM)
        gap = H - .9 - (FLOOR0 + STOREY * floors[-1] + st["wh"] / 2 + .35)
        if gap > .9:                                          # son kat ile korniş arasi bosluk: friz panolari
            c = H - .9 - gap / 2
            F.box(0, c - gap / 2 + .1, 0, .14, W, .14, TRIM)
            for s in ss:
                F.box(s, c + .08, 0, .1, bay - .5, gap - .45, TRIM); F.box(s, c + .08, .1, .13, bay - .8, gap - .75, WALL)
        n = int(W / .62)
        for i in range(n): F.box(-W / 2 + W * (i + .5) / n, H - .4, 0, .27, .16, .44, TRIM)
    if fe is not None: fire_escape(F, r, (ss[fe] + ss[fe + 1]) / 2, top, H, r.choice((RUST, STEEL, RUST)))
    for q in (-1, 1) if r.random() < .4 else (r.choice((-1, 1)),):   # yagmur borusu
        s = q * (W / 2 - .12); m = r.choice((RUST, STEEL)); F.pipe((s, .3, .3), (s, H - .1, .3), .06, m)
        for yy in range(2, int(H), 3): F.box(s, yy, .2, .37, .2, .07, m)
    # komsulardan yuksek kalan yan yuzler + arka yuz
    same = [o for o in entries if o["name"] == e["name"] and o is not e]
    for dz in (-1, 1):
        near = [o for o in same if (o["pos"][2] - e["pos"][2]) * dz > 0]
        nh = min(near, key=lambda o: abs(o["pos"][2] - e["pos"][2]))["size"][1] if near else 0
        if H - nh < 2.2: continue
        S = Face(bm, (0, 0, dz * W / 2), (0, 0, dz), D)
        simple_windows(S, r, nh + .5 if near else 0, H - .4, mat=st["frame"])
        if H - nh > 4: S.pipe((D * .3, nh + .4, .1), (D * .3, H, .1), .07, RUST)
        S.box(0, H - .15, 0, .04, D, .3, TRIM)
    simple_windows(Face(bm, (-ns * D / 2, 0, 0), (-ns, 0, 0), W), r, 0, H - .4, mat=st["frame"])
    # cati: korniş kutusu sokak tarafina 0,3 m tasar (x), z'de 0,05
    xs = (-D / 2, D / 2 + .25) if ns > 0 else (-D / 2 - .25, D / 2)
    roof(bm, r, xs[0], xs[1], -W / 2, W / 2, H + .31, ns, kind, r.uniform(.5, .9))
    return E.obj(f"SM_Bld_{e['i']}", bm, SLOTS)


def control_center(e):
    r = random.Random(77); bm = bmesh.new(); W, H, D = e["size"]
    F = Face(bm, (0, 0, -D / 2), (0, 0, -1), W)
    n = 12; bay = W / n
    for i in range(n + 1):
        s = -W / 2 + bay * i
        if abs(s) < 3.6: F.box(s, (5.1 + H) / 2, 0, .42, .5, H - 5.1, CONC); continue
        F.box(s, H / 2, 0, .34, .6, H, CONC); F.box(s, H / 2 + 1.3, .34, .46, .22, H - 2.6, STEEL); F.box(s, .5, 0, .35, .9, 1.0, CONC)
    for y in (6, 9.5, 13):
        F.box(0, y + .95, 0, .3, W, .28, STEEL); F.box(0, y - .95, 0, .3, W, .28, STEEL)
        for i in range(n):
            s = -W / 2 + bay * (i + .5); m = pane_mat(r, .13); w = bay - .5
            F.pane(s, y, .115, w, 1.62, m)
            for q in (-.5, 0, .5): F.box(s + q * w * .66, y, .1, .2, .07, 1.62, STEEL)
            F.box(s, y + .2, .1, .17, w, .05, STEEL)
            if r.random() < .22: F.box(s, y, .2, .25, w * .96, 1.5, r.choice((STEEL, RUST)))   # celik panjur
        F.box(0, y - 1.62, 0, .1, W, .85, STEEL)
        for i in range(n * 3): F.box(-W / 2 + W * (i + .5) / (n * 3), y - 1.62, .1, .14, .08, .85, STEEL)
    F.box(0, H - .5, 0, .5, W, .8, CONC); F.box(0, H - .5, .5, .54, W, .14, AWN)
    # giris: zirhli cerceve, cam kapilar, sacak
    F.pane(0, 2.2, .265, 6, 4.4, GLASS)
    for q in (-1, 1):
        F.box(q * 3.2, 2.45, 0, .35, .5, 4.9, CONC); F.box(q * 3.2, 2.2, .35, .352, .2, 3.4, AWN)
        F.box(q * 2.0, 2.2, .27, .33, .12, 4.4, STEEL); F.box(q * 1.0, 1.3, .27, .35, .1, 2.5, STEEL); F.box(q * .5, 1.35, .3, .35, .82, .5, STEEL); F.box(q * .12, 1.3, .33, .35, .05, .7, TRIM)
        F.box(q * 2.55, 1.3, .27, .34, .95, 2.4, STEEL)
    F.box(0, 1.3, .27, .34, .08, 2.5, STEEL); F.box(0, 2.6, .27, .34, 6, .14, STEEL); F.box(0, 3.5, .27, .33, 6, .08, STEEL)
    F.box(0, 5.0, 0, 1.18, 7.6, .32, CONC); F.box(0, 5.0, 1.18, 1.2, 7.2, .2, AWN)
    for q in (-2.6, -.9, .9, 2.6): F.box(q, 4.8, .5, .95, .7, .09, LAMP, back=True)
    for q in (-3.4, 3.4): F.box(q, 4.6, 0, .9, .18, .5, STEEL)
    F.box(0, 5.55, .42, .5, 3.4, .62, DARK); F.box(0, 5.55, .5, .52, 3.0, .1, TRIM); F.box(0, 5.72, .5, .52, 2.4, .1, TRIM); F.box(0, 5.38, .5, .52, 1.6, .1, TRIM)
    for q in (-1, 1):
        for x in (5.5, 9.5, 13):   # duvar lambalari + kum rengi zirh plakalari
            F.box(q * x, 4.35, 0, .5, .12, .1, STEEL); F.box(q * x, 4.24, .3, .62, .5, .14, STEEL); F.box(q * x, 4.15, .34, .58, .42, .04, LAMP, back=True)
            F.box(q * x, 1.7, 0, .16, 1.9, 2.6, STEEL)
            for a in (-1, 1):
                for b in (-1, 1): F.box(q * x + a * .8, 1.7 + b * 1.1, .16, .2, .1, .1, RUST)
    # yan ve arka yuz
    for nx in (-1, 1): simple_windows(Face(bm, (nx * W / 2, 0, 0), (nx, 0, 0), D), r, 5, H - 1, 1.6, 1.4, STEEL, .15)
    B = Face(bm, (0, 0, D / 2), (0, 0, 1), W); simple_windows(B, r, 5, H - 1, 1.8, 1.4, STEEL, .15)
    # cati
    y = H + .01; T = .35
    box(bm, (0, y - .005, 0), (W - .02, .01, D - .02), ROOF)
    for px, pz, sx, sz in ((-W / 2 + T / 2, 0, T, D), (W / 2 - T / 2, 0, T, D), (0, -D / 2 + T / 2, W, T), (0, D / 2 - T / 2, W, T)):
        box(bm, (px, y + .45, pz), (sx, .9, sz), CONC); box(bm, (px, y + .95, pz), (sx + .1, .1, sz + .1), STEEL)
    for i in range(1, 12): box(bm, (-W / 2 + i * 3, y + .01, 0), (.1, .02, D - .8), DARK)
    for i in range(9):
        x = -16 + i * 4
        for z in (-D / 2 + T / 2, D / 2 - T / 2): cyl(bm, (x, y + 1.0, z), (x, y + 1.18, z), .09, n=6, mat=RED if i % 2 == 0 else LAMP)
    # komuta kulesi
    box(bm, (0, y + 1.5, 2.2), (9, 3, 5.2), CONC); box(bm, (0, y + 3.1, 2.2), (9.6, .25, 5.8), STEEL); box(bm, (0, y + 3.24, 2.2), (9.2, .03, 5.4), ROOF)
    C = Face(bm, (0, y, 2.2 - 2.6), (0, 0, -1), 9)
    for i in range(6): C.pane(-3.75 + i * 1.5, 1.9, .06, 1.25, 1.1, LIT if i in (1, 4) else COOL if i == 2 else GLASS); C.box(-4.5 + i * 1.5, 1.5, 0, .16, .18, 3, STEEL)
    C.box(4.5, 1.5, 0, .16, .18, 3, STEEL); C.box(0, 1.22, 0, .2, 9, .16, STEEL); C.box(0, 2.58, 0, .2, 9, .16, STEEL)
    # radar: ayak + egik kafes canak
    cyl(bm, (0, y + 3.25, 2.6), (0, y + 5.2, 2.6), .45, .25, 10, STEEL); box(bm, (0, y + 5.35, 2.6), (.9, .4, .6), STEEL)
    for k in range(-5, 6): box(bm, (k * .52, y + 6.3, 2.2 + abs(k) ** 2 * -.022), (.07, 1.7 - abs(k) * .09, .09), STEEL, (14, 0, 0))
    for k in range(6):
        for q in (-1, 1): box(bm, (q * 1.35, y + 5.62 + k * .28, 2.05 - .24), (2.75, .05, .05), STEEL, (0, q * 11, 0))
    box(bm, (0, y + 5.9, 1.4), (.1, .1, 1.6), STEEL, (12, 0, 0)); box(bm, (0, y + 6.05, .65), (.3, .25, .2), DARK)
    # anten dizisi
    for i, (x, z, h) in enumerate(((-6.5, 3.5, 7.5), (-8, 4.6, 5.2), (6.2, 4.4, 6.4), (7.6, 2.8, 4.6), (10.4, 4.8, 5.6))):
        cyl(bm, (x, y, z), (x, y + h, z), .07, .03, 6, STEEL); cyl(bm, (x, y + h, z), (x, y + h + .16, z), .08, n=6, mat=RED); box(bm, (x, y + .1, z), (.6, .2, .6), CONC)
        for k in range(3): box(bm, (x, y + h * .92 - k * .5, z), (1.3 - k * .2, .035, .035), STEEL, (0, i * 37, 0))
        for a in (30, 150, 270): cyl(bm, (x, y + h * .75, z), (x + math.cos(math.radians(a)) * 1.3, y, z + math.sin(math.radians(a)) * 1.3), .012, n=3, mat=DARK, caps=False)
    for x, z in ((-15, 3.5), (-10.5, 1.2)):   # kucuk uydu canaklari
        cyl(bm, (x, y, z), (x, y + 1.3, z), .08, n=6, mat=STEEL); cyl(bm, (x, y + 1.45, z), (x, y + 1.8, z - .45), .25, .95, 14, TRIM, caps=False); cyl(bm, (x, y + 1.44, z + .01), (x, y + 1.79, z - .44), .24, .94, 14, TRIM, caps=False); cyl(bm, (x, y + 1.5, z - .1), (x, y + 2.0, z - .95), .02, n=4, mat=STEEL)
    for x, z, f in ((-7.5, -3.6, 2), (-3.6, -4.6, 1), (3.2, -4.4, 2), (7.5, -3.4, 2), (11.3, -3.6, 1), (-15.2, -4.4, 1)): ac_unit(bm, r, x, y, z, 1.4 * f, 1.1, 1.5, f)
    box(bm, (-.2, y + .5, -4.45), (4.4, .45, .5), STEEL); box(bm, (9.4, y + .5, -3.5), (2.6, .45, .5), STEEL)
    for q in range(3): box(bm, (10.6 + q * 1.15, y + .5, .6), (1.0, 1.0, 1.6), WOOD if q else STEEL)
    for i in range(16): box(bm, (-3.8 + (i % 8) * .62, y + .14 + (i // 8) * .24, -6.0), (.58, .24, .36), CONC, (0, r.uniform(-6, 6), 0))
    return E.obj("SM_ControlCenter", bm, SLOTS + ["Lamp", "LightRed"])


def back_building(k):
    r = random.Random(500 + k); bm = bmesh.new()
    W, D, H = r.uniform(12, 18), r.uniform(12, 18), (14, 19, 24, 29, 34)[k - 1]
    box(bm, (0, H / 2, 0), (W, H, D), WALL); nf = int((H - 2.5) / STOREY)
    for n, w, o in (((1, 0, 0), D, W), ((-1, 0, 0), D, W), ((0, 0, 1), W, D), ((0, 0, -1), W, D)):
        F = Face(bm, Vector(n) * o / 2, n, w); nb = max(2, min(4, int(w / 3.6)))
        for f in range(nf):
            y = 2.6 + f * STOREY
            for i in range(nb): F.pane(w * ((i + .5) / nb - .5), y, .04, w / nb * .62, 1.6, pane_mat(r, .1))
            F.box(0, y - 1.05, 0, .18, w, .22, TRIM)
            if k % 2: F.box(0, y + 1.0, 0, .12, w, .14, TRIM)
        for i in range(nb + 1): F.box(w * (i / nb - .5) * .985, H / 2, 0, .24, .32, H, CONC if k % 2 else WALL)
        F.box(0, H - .1, 0, .35, w + .6, .5, TRIM)
    y = H + .16; box(bm, (0, H + .08, 0), (W + .3, .15, D + .3), ROOF)
    for px, pz, sx, sz in ((-W / 2, 0, .3, D), (W / 2, 0, .3, D), (0, -D / 2, W, .3), (0, D / 2, W, .3)): box(bm, (px, y + .35, pz), (sx, .8, sz), WALL)
    P = RoofPlan(r, -W / 2 + .3, W / 2 - .3, -D / 2 + .3, D / 2 - .3); s = P.spot(3.5, 3.2)
    if s: stair_hut(bm, r, s[0], y, s[1], 2.6, 3.0, 2.5, 1)
    s = P.spot(3, 3)
    if s and k in (1, 3, 4): water_tank(bm, r, s[0], y, s[1])
    for _ in range(2):
        s = P.spot(1.6, 1.6)
        if s: ac_unit(bm, r, s[0], y, s[1], 1.3, .9, 1.2, 1)
    return E.obj(f"SM_BackBuilding_{k:02d}", bm, SLOTS)


def power_line():
    bm = bmesh.new(); n = 14
    for z, sag in ((-.35, .9), (0, .82), (.35, .9)):
        q = [(-14 + 28 * i / n, 9 - sag * (1 - (2 * i / n - 1) ** 2), z) for i in range(n + 1)]
        for a, b in zip(q, q[1:]): cyl(bm, a, b, .02, n=5, mat=0, caps=False)
    return E.obj("SM_PowerLine", bm, ["Dark"])


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    prev = next((a[8:] for a in args if a.startswith("preview=")), None); az = float(next((a[3:] for a in args if a.startswith("az=")), 0)); el = float(next((a[3:] for a in args if a.startswith("el=")), 35))
    pick = {a for a in args if "=" not in a}
    E.reset(); entries = [e for e in json.load(open(E.LAYOUT)) if e["name"].startswith("Building_")]
    cc = next(e for e in json.load(open(E.LAYOUT)) if e["name"] == "ControlCenter")
    jobs = [(f"SM_Bld_{e['i']}", lambda e=e: building(e, entries), e["size"], e["mat"].split("_")[-1]) for e in entries]
    jobs += [("SM_ControlCenter", lambda: control_center(cc), cc["size"], "Gray")]
    jobs += [(f"SM_BackBuilding_{k:02d}", lambda k=k: back_building(k), None, None) for k in range(1, 6)] + [("SM_PowerLine", power_line, None, None)]
    out = []
    for name, fn, size, kind in jobs:
        if pick and name not in pick: continue
        o = fn(); E.export(o, "Buildings"); out.append(o)
        if prev and size:                                      # onizleme: oyundaki dolu kutu
            bm = bmesh.new(); box(bm, (0, size[1] / 2, 0), size, 0)
            if name != "SM_ControlCenter": box(bm, (0, size[1] + .15, 0), (size[0] + .02, .3, size[2] + .1), 1)
            w = E.obj(name + "_wall", bm, ["Wall", "Trim"]); w.parent = o
    if prev:
        E.preview(out, prev, cols=min(4, len(out)), gap=1.05, az=az, el=el)


main()
