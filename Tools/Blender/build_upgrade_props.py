"""HordeDefence - bina yukseltme parcalari (Kisla / Sivil Merkez / Teknoloji Merkezi): sarkan bayrak, radar, bacali cati parcalari, bayrak dokulari.
  blender -b -P Tools/Blender/build_upgrade_props.py -- --export <klasor> --preview <klasor>
Unity uzayi, metre: on yuz -Z, cati parcalari y=0'a oturur, bayragin merkezi ust ortasidir (asagi y=-7).
"""
import sys, os, math, random, zlib, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh, numpy as np, hd_env as H
from hd_env import box, cyl, U, fbm
from mathutils import Vector

# hd_env'de olmayan yuvalar: ad -> (renk, puruz, metal)
NEW = {"Banner": (.5, .5, .5), "PaintPale": (.52, .52, .48), "ClothBlue": (.13, .24, .36), "ClothCream": (.60, .54, .42)}
V = Vector
MOUNT = (0, 4.6, 0)                                                # SM_Up_RadarDish buraya oturur
SMOKE = (0, 2.4, 0)
SEATS = [((-.95, .46, .72), "-Z"), ((-.15, .46, .72), "-Z"), ((-.75, .46, -.82), "+Z"), ((.05, .46, -.82), "+Z"), ((1.28, .44, -.1), "-X")]
STAND = ((0, 0, -.08), "-Z")


# ------------------------------------------------------------------ yardimcilar
def mb(name, bm, slots, smooth=35): return H.obj(name, bm, slots, smooth)


def tube(bm, pts, r, n=5, mat=0):
    for i in range(len(pts) - 1): cyl(bm, pts[i], pts[i + 1], r, n=n, mat=mat, caps=i in (0, len(pts) - 2))


def sag(a, b, d, k=6): return [tuple(V(a).lerp(V(b), i / k) - V((0, 4 * d * (i / k) * (1 - i / k), 0))) for i in range(k + 1)]


def strut(bm, a, b, w=.05, mat=0): cyl(bm, a, b, w * .7, n=4, mat=mat)


def sheet(bm, P, nu, nv, face, mat=0, two=True, th=.014, skip=None, uv=False):
    """P(u, v) -> Unity noktasi olan izgara yuzey. face: on yuzun baktigi yon. two: arka yuz ayri kabuk (malzemeler arkayi cizmez)."""
    g = [[bm.verts.new(U(*P(i / nu, j / nv))) for j in range(nv + 1)] for i in range(nu + 1)]; fs = []; f0 = U(*face); lay = bm.loops.layers.uv.verify() if uv else None
    a = g[nu // 2][nv // 2].co; flip = (g[nu // 2 + 1][nv // 2].co - a).cross(g[nu // 2][nv // 2 + 1].co - a).dot(f0) < 0 if nu > 1 and nv > 1 else (g[1][0].co - g[0][0].co).cross(g[0][1].co - g[0][0].co).dot(f0) < 0
    for i in range(nu):
        for j in range(nv):
            if skip and skip(i, j): continue
            c = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            if flip: c.reverse()
            f = bm.faces.new([g[a][b] for a, b in c]); f.material_index = mat(i, j) if callable(mat) else mat; fs.append(f)
            if uv:
                for l, (a, b) in zip(f.loops, c): l[lay].uv = (a / nu, b / nv)
    if two:
        for f in fs: f.normal_update()
        off = {}
        for f in fs:
            for v in f.verts: off[v] = off.get(v, V((0, 0, 0))) + f.normal
        new = {v: bm.verts.new(v.co - n.normalized() * th) for v, n in off.items()}
        for f in fs: bm.faces.new([new[v] for v in reversed(f.verts)]).material_index = f.material_index
    for row in g:
        for v in row:
            if not v.link_faces: bm.verts.remove(v)
    return fs


def reflector(bm, a, b, depth, T, rings=5, seg=24, mat=0, rim=.02, rmat=0):
    """Canak: yerel -Z'ye acik paraboloit; T yerel noktayi Unity uzayina tasir."""
    def layer(dz, front):
        c = bm.verts.new(U(*T((0, 0, dz)))); R = [[bm.verts.new(U(*T((a * r / rings * math.cos(t * math.tau / seg), b * r / rings * math.sin(t * math.tau / seg), dz - depth * (r / rings) ** 2)))) for t in range(seg)] for r in range(1, rings + 1)]
        fs = [(c, R[0][t], R[0][(t + 1) % seg]) for t in range(seg)] + [(R[r][t], R[r + 1][t], R[r + 1][(t + 1) % seg], R[r][(t + 1) % seg]) for r in range(rings - 1) for t in range(seg)]
        d = (U(*T((0, 0, -1))) - U(*T((0, 0, 0)))) * (1 if front else -1)
        for q in fs:
            f = bm.faces.new(q); f.material_index = mat; f.normal_update()
            if f.normal.dot(d) < 0: f.normal_flip()
    layer(0, True); layer(.025, False)
    pts = [T((a * math.cos(t * math.tau / seg), b * math.sin(t * math.tau / seg), .012 - depth)) for t in range(seg)]
    for i in range(seg): cyl(bm, pts[i], pts[(i + 1) % seg], rim, n=4, mat=rmat, caps=False)


def tilt(c, deg):
    """Yerel nokta -> x ekseni etrafinda deg derece yukari bakan, c merkezli."""
    k, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return lambda p: (c[0] + p[0], c[1] + p[1] * k - p[2] * s, c[2] + p[1] * s + p[2] * k)


def bag(bm, c, yaw, r, mat=0, L=.56, h=.25, w=.38, N=8, M=6):
    """Az ucgenli kum torbasi (76 ucgen): ortasi cokuk, uclari sikik."""
    ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw)); s0 = r.uniform(0, 9); rows = []
    for a in range(1, M):
        t = a / M * math.pi; ring = []
        for b in range(N):
            f = (b + .5) / N * math.tau; s = abs(math.sin(t)) ** .5; x = -math.copysign(abs(math.cos(t)) ** .7, math.cos(t)) if a * 2 != M else 0
            y = math.copysign(abs(math.sin(f)) ** .7, math.sin(f)) * s; z = math.copysign(abs(math.cos(f)) ** .6, math.cos(f)) * s
            k = 1 + fbm((x + s0, y, z), 1.6, 3, 2) * .10; x, y, z = x * k * L * .55, y * k * h * .5, z * k * w * .5
            ring.append(bm.verts.new(U(c[0] + x * ca + z * sa, c[1] + y, c[2] - x * sa + z * ca)))
        rows.append(ring)
    fs = [bm.faces.new((rows[a][b], rows[a][(b + 1) % N], rows[a + 1][(b + 1) % N], rows[a + 1][b])) for a in range(len(rows) - 1) for b in range(N)] + [bm.faces.new(rows[0]), bm.faces.new(rows[-1])]
    for f in fs: f.material_index = mat
    bmesh.ops.recalc_face_normals(bm, faces=fs)


def leaf(bm, p, yaw, up, L, W, mat):
    """Ortadan katli, ucu sarkan yaprak; iki yuzlu."""
    y, u = math.radians(yaw), math.radians(up); d = V((math.cos(y) * math.cos(u), math.sin(u), math.sin(y) * math.cos(u))); s = V((-math.sin(y), 0, math.cos(y))); p = V(p)
    P = lambda a, b: tuple(p + d * L * b + s * (a - .5) * W * (.35 if b == 0 else 1 if b < 1 else .3) + V((0, abs(a - .5) * W * .5 - .35 * L * b * b, 0)))
    sheet(bm, P, 2, 2, tuple(V((0, 1, 0)) - d * d.y), mat, th=.004)


# ------------------------------------------------------------------ parcalar
def banner():
    bm = bmesh.new(); W, T, B = 3., -.17, -7.; r = random.Random(4); NU, NV = 22, 42
    hem = [fbm((i * .9, 0, 0), .8, 6, 4) * .07 + (.06 if i in (4, 15) else 0) for i in range(NU + 1)]
    def P(u, v):
        d = 1 - v; x = (u - .5) * W; amp = .35 + .65 * min(1, d * 2.2)
        f = .5 + .5 * math.sin(x * 5.2 + .5 * math.sin(d * 3.1) + .4); g = .5 + .5 * math.sin(x * 11.3 + 1.7 + d * 1.6)
        z = -.03 - amp * (.10 * f + .035 * g) - .05 * math.sin(d * math.pi) * (1 - (2 * u - 1) ** 2) - (.02 if v < .012 else 0)
        y = B + (T - B) * v + max(0, hem[round(u * NU)] + .05) * max(0, 1 - v * 9) - .03 * abs(math.sin(u * math.pi * 6)) * max(0, 1 - d * 14)
        return x * (1 - .025 * math.sin(d * math.pi) - .012 * d * (1 + math.sin(d * 9 + u))), y, z
    sheet(bm, P, NU, NV, (0, 0, -1), 0, two=False, uv=True)
    cyl(bm, (-1.62, -.04, -.03), (1.62, -.04, -.03), .035, n=10, mat=1)
    for s in (-1, 1): cyl(bm, (s * 1.62, -.04, -.03), (s * 1.67, -.04, -.03), .055, n=10, mat=1)
    for i in range(7):                                              # kayis + halka
        x = (i - 3) * .475; z = P(x / W + .5, 1)[2]
        for dz in (-.038, .038): box(bm, (x, -.115, -.03 + dz + (z + .03) * .3), (.07, .17, .006), 1)
        box(bm, (x, .001, -.03), (.07, .006, .082), 1); cyl(bm, (x, -.205, z - .018), (x, -.205, z + .012), .042, n=8, mat=1)
    for x in (-1.2, 0, 1.2): box(bm, (x, -.04, .035), (.05, .05, .09), 1); box(bm, (x, -.04, .075), (.16, .16, .01), 1)   # duvar ayagi
    return mb("SM_Up_Banner", bm, ["Banner", "WallTrim"], 60)


def radar_tower():
    bm = bmesh.new(); TR, ST, HZ, RD, OL, RB, DK = range(7); Ht = 4.34; half = lambda y: .82 - .30 * y / Ht; lv = [.1, 1.2, 2.25, 3.3, Ht]
    c4 = [(-1, -1), (1, -1), (1, 1), (-1, 1)]; pt = lambda k, y: (c4[k][0] * half(y), y, c4[k][1] * half(y))
    for k in range(4):
        strut(bm, pt(k, 0), pt(k, Ht), .085, TR); x, _, z = pt(k, 0); box(bm, (x, .03, z), (.36, .06, .36), ST)
        for i in range(4):
            a, b = lv[i], lv[i + 1]; n = (k + 1) % 4
            strut(bm, pt(k, a), pt(n, b), .038, TR); strut(bm, pt(n, a), pt(k, b), .038, TR); strut(bm, pt(k, b), pt(n, b), .045, TR)
            if i == 0: strut(bm, pt(k, a), pt(n, a), .05, TR)
    box(bm, (0, 4.38, 0), (1.5, .08, 1.5), ST)
    for s in (-1, 1): box(bm, (s * .755, 4.41, 0), (.03, .17, 1.54), HZ); box(bm, (0, 4.41, s * .755), (1.54, .17, .03), HZ)
    cyl(bm, (0, 4.42, 0), (0, 4.5, 0), .34, n=16, mat=TR); cyl(bm, (0, 4.5, 0), (0, MOUNT[1], 0), .24, n=16, mat=ST)
    for x, z in ((-.66, -.66), (.66, .66)): cyl(bm, (x, 4.42, z), (x, 4.58, z), .05, n=8, mat=DK); cyl(bm, (x, 4.58, z), (x, 4.76, z), .075, .055, 10, RD)
    zl = lambda y: half(y) + .07                                    # arka merdiven
    for s in (-.2, .2): strut(bm, (s, .05, zl(0)), (s, 4.42, zl(Ht)), .03, TR)
    for i in range(14): y = .3 + i * .3; cyl(bm, (-.2, y, zl(y)), (.2, y, zl(y)), .012, n=4, mat=TR, caps=False)
    box(bm, (-.1, 1.62, -half(1.6) - .06), (.5, .7, .2), OL); box(bm, (-.1, 1.62, -half(1.6) - .165), (.42, .6, .015), OL); box(bm, (.0, 1.8, -half(1.6) - .178), (.07, .05, .012), RD)
    for s in (-1, 1): box(bm, (-.1, 1.62 + s * .3, -half(1.6) + .02), (1.35, .05, .05), TR)
    e = half(1.6)
    tube(bm, [(.12, 4.4, -.2), (.2, 4.1, -.42), (.1, 3.3, -.56), (.05, 2.6, -.62), (-.02, 2.15, -.75), (-.02, 1.96, -e - .06)], .03, 6, RB)
    tube(bm, [(-.2, 1.28, -e - .06), (-.22, .8, -.86), (-.1, .2, -.95), (.1, .035, -1.0), (.55, .035, -1.02), (.9, .035, -.85)], .03, 6, RB)
    box(bm, (.98, .14, -.78), (.3, .28, .24), OL)
    return mb("SM_Up_RadarTower", bm, ["WallTrim", "WallSteel", "Hazard", "LightRed", "Olive", "Rubber", "Dark"])


def radar_dish():
    bm = bmesh.new(); PA, TR, DK, OL, RD = range(5); T = tilt((0, 1.22, .22), 10)
    cyl(bm, (0, 0, 0), (0, .16, 0), .30, n=18, mat=TR); cyl(bm, (0, .16, 0), (0, .3, 0), .2, .15, 14, TR); box(bm, (0, .68, .37), (.24, .82, .2), OL); box(bm, (0, .33, .16), (.34, .1, .5), OL)
    reflector(bm, 1.4, .74, .42, T, 5, 28, PA, .026, TR)
    P = lambda x, y, d=.03: T((x, y, d - .42 * ((x / 1.4) ** 2 + (y / .74) ** 2)))
    for y in (-.34, 0, .34):                                        # arka kaburgalar
        m = 1.4 * math.sqrt(1 - (y / .74) ** 2) * .96; tube(bm, [P(m * k / 4, y, .06) for k in range(-4, 5)], .03, 4, TR)
    for x in (-.75, -.25, .25, .75): m = .74 * math.sqrt(1 - (x / 1.4) ** 2) * .95; tube(bm, [P(x, m * k / 2, .07) for k in range(-2, 3)], .026, 4, TR)
    F = T((0, -.08, -1.02))                                         # besleme kollari + boynuz
    for q in ((0, -.72), (-.95, .38), (.95, .38)): strut(bm, P(*q, 0), F, .036, TR)
    a, b = T((0, -.08, -1.12)), T((0, -.07, -.80)); cyl(bm, a, b, .10, .16, 10, OL); cyl(bm, T((0, -.07, -.803)), T((0, -.07, -.79)), .13, n=10, mat=DK)
    box(bm, (0, .9, .62), (.62, .34, .34), OL); strut(bm, (0, .9, .4), (0, .9, .6), .1, TR); box(bm, (0, .9, .80), (.5, .2, .02), DK)
    cyl(bm, P(0, .72, .02), tuple(V(P(0, .72, .02)) + V((0, .12, 0))), .04, n=8, mat=RD)
    return mb("SM_Up_RadarDish", bm, ["PaintPale", "WallTrim", "Dark", "Olive", "LightRed"], 40)


def tech_rack():
    bm = bmesh.new(); TR, ST, OL, DK, CO, WM, RD, RB, PA = range(9); r = random.Random(3)
    for z in (-.5, 0, .5): box(bm, (0, .05, z), (2.2, .1, .1), TR)
    for x in (-1.05, -.4, .35, 1.05): box(bm, (x, .115, 0), (.1, .03, 1.18), TR)
    for i, (x, h, m) in enumerate(((-.76, 1.75, PA), (-.10, 1.95, ST))):                               # kabinler
        w, d = .62, .86; y0 = .13; zf = -.02 - d / 2; box(bm, (x, y0 + h / 2, -.02), (w, h, d), m); box(bm, (x, y0 + h + .03, -.02), (w + .06, .06, d + .08), TR)
        box(bm, (x, y0 + h / 2, zf - .012), (w - .08, h - .1, .03), DK)
        for k in range(9):                                                                             # cekmeceler + durum isiklari
            y = y0 + .14 + k * (h - .28) / 8; box(bm, (x, y, zf - .035), (w - .13, (h - .28) / 8 - .035, .03), ST if (k + i) % 4 else PA)
            for q in range(r.choice((2, 3, 4))): box(bm, (x - .19 + q * .07, y, zf - .055), (.042, .04, .014), r.choice((CO, CO, CO, WM)))
            if k % 3 == 1: box(bm, (x + .16, y, zf - .055), (.13, .07, .014), CO)
        for k in range(8): box(bm, (x + (-1 if i == 0 else 1) * (w / 2 + .008), y0 + h - .25 - k * .075, -.02), (.02, .035, d * .7), TR, (0, 0, 20))
        cyl(bm, (x, y0 + h + .06, .12), (x, y0 + h + .15, .12), .19, n=14, mat=TR); cyl(bm, (x, y0 + h + .15, .12), (x, y0 + h + .156, .12), .155, n=14, mat=DK)
        for a in (0, 60, 120): box(bm, (x, y0 + h + .16, .12), (.33, .014, .045), ST, (0, a, 0))
    cyl(bm, (-.28, 2.14, -.33), (-.28, 2.24, -.33), .03, n=8, mat=TR); cyl(bm, (-.28, 2.24, -.33), (-.28, 2.4, -.33), .065, .05, 10, CO)
    x = .74; box(bm, (x, .53, .0), (.66, .72, 1.02), OL); box(bm, (x, .92, 0), (.7, .06, 1.08), OL)     # jenerator
    for k in range(7): box(bm, (x, .3 + k * .075, -.52), (.5, .03, .03), DK, (25, 0, 0))
    box(bm, (x + .335, .6, -.2), (.02, .3, .4), DK); box(bm, (x + .35, .66, -.28), (.015, .06, .1), WM); box(bm, (x + .35, .66, -.1), (.015, .06, .06), RD)
    cyl(bm, (x + .12, .95, .28), (x + .12, 1.35, .28), .045, n=8, mat=TR); cyl(bm, (x + .12, 1.05, .28), (x + .12, 1.28, .28), .075, n=10, mat=TR); cyl(bm, (x + .12, 1.35, .28), (x + .12, 1.43, .20), .045, n=8, mat=TR)
    cyl(bm, (x - .17, .95, -.2), (x - .17, 1.0, -.2), .07, n=10, mat=RD)
    for k, (za, zb) in enumerate(((.24, .2), (.32, .34), (.38, .1))): tube(bm, sag((x - .2 + k * .06, .94, za), (.06, 1.80 + .03 * k, zb), .22, 6), .024, 5, RB)
    for k in range(3): tube(bm, sag((-.74 + .05 * k, 1.93, -.25 - .06 * k), (-.18 + .05 * k, 2.13, -.22 - .06 * k), .03, 4), .022, 5, RB)
    tube(bm, [(-.76, .5, .4), (-.72, .3, .5), (-.6, .16, .53), (.1, .15, .55), (.5, .16, .54), (.6, .3, .5)], .03, 5, RB)
    return mb("SM_Up_TechRack", bm, ["WallTrim", "WallSteel", "Olive", "Dark", "WindowCool", "Lamp", "LightRed", "Rubber", "PaintPale"])


def antennas():
    bm = bmesh.new(); TR, PA, CN, RB, RD, OL = range(6)
    for a in (0, 90): box(bm, (0, .035, 0), (1.5, .07, .1), TR, (0, a, 0))
    for x, z in ((-.56, 0), (.56, 0), (0, -.56), (0, .56)): box(bm, (x, .142, z), (.34, .15, .34), CN)
    cyl(bm, (0, .06, 0), (0, 3.1, 0), .05, n=10, mat=TR); cyl(bm, (0, 3.1, 0), (0, 3.36, 0), .02, n=6, mat=TR); cyl(bm, (0, 3.36, 0), (0, 3.48, 0), .05, .04, 8, RD)
    for a in range(3): t = math.radians(30 + 120 * a); strut(bm, (.6 * math.cos(t), .1, .6 * math.sin(t)), (0, 1.25, 0), .035, TR)
    for a in range(3):                                              # sektor panelleri
        yaw = 120 * a; t = math.radians(yaw); d = V((-math.sin(t), 0, -math.cos(t))); p = d * .36
        box(bm, (p.x, 2.5, p.z), (.27, 1.05, .11), PA, (0, yaw, 0))
        q = d * .29; box(bm, (q.x, 2.5, q.z), (.16, .9, .04), TR, (0, yaw, 0))
        for y in (2.15, 2.85): strut(bm, (0, y, 0), (q.x, y, q.z), .04, TR)
        tube(bm, [(q.x, 1.98, q.z), (q.x * .8, 1.8, q.z * .8), (d.x * .06, 1.65, d.z * .06), (d.x * .06, .3, d.z * .06)], .014, 4, RB)
    strut(bm, (-.62, 1.5, .08), (.62, 1.5, .08), .045, TR)         # kamci antenler
    for x, h in ((-.6, 3.5), (.6, 3.05)): cyl(bm, (x, 1.46, .08), (x, 1.9, .08), .035, n=8, mat=RB); cyl(bm, (x, 1.9, .08), (x * 1.06, h, .1), .016, .008, 5, PA)
    cyl(bm, (.0, 1.42, -.08), (.0, 1.42, -.26), .2, .2, 14, PA); cyl(bm, (0, 1.42, -.26), (0, 1.42, -.30), .2, .12, 14, PA)      # mikrodalga davulu
    box(bm, (0, .55, .13), (.36, .46, .2), OL); box(bm, (.1, .68, .235), (.05, .05, .01), RD)
    return mb("SM_Up_Antennas", bm, ["WallTrim", "PaintPale", "Concrete", "Rubber", "LightRed", "Olive"])


def sat_dish():
    bm = bmesh.new(); PA, TR, CN, DK, RB = range(5); C = (0, 1.02, -.06); T = tilt(C, 38)
    for a in range(3): t = math.radians(90 + 120 * a); p = (.48 * math.cos(t), .06, .48 * math.sin(t)); strut(bm, p, (0, .62, .1), .045, TR); box(bm, (p[0], .06, p[2]), (.26, .12, .26), CN)
    cyl(bm, (0, .4, .1), (0, .86, .1), .045, n=8, mat=TR); box(bm, (0, .9, .1), (.16, .18, .18), TR, (-38, 0, 0))
    reflector(bm, .58, .62, .2, T, 4, 22, PA, .016, TR); cyl(bm, T((0, 0, .02)), T((0, 0, .12)), .13, n=10, mat=TR)
    F = T((0, -.1, -.62))
    for q in ((0, -.6), (-.5, .2), (.5, .2)): strut(bm, T((q[0], q[1], -.18)), F, .02, TR)
    cyl(bm, T((0, -.1, -.68)), T((0, -.09, -.54)), .05, .065, 10, DK)
    tube(bm, [(0, .8, .15), (.06, .4, .18), (.1, .05, .3), (.2, .02, .5)], .013, 4, RB)
    return mb("SM_Up_SatDish", bm, ["PaintPale", "WallTrim", "Concrete", "Dark", "Rubber"], 40)


def chimney():
    bm = bmesh.new(); BR, TR, CN, RU, DK = range(5); r = random.Random(8); w = .74
    box(bm, (0, .06, 0), (w + .2, .12, w + .2), TR); box(bm, (0, .16, 0), (w + .09, .1, w + .09), TR); box(bm, (0, .86, 0), (w, 1.5, w), BR)
    for k, (y, e) in enumerate(((1.62, .06), (1.72, .14), (1.82, .22))): box(bm, (0, y, 0), (w + e, .1, w + e), BR)
    box(bm, (0, 1.91, 0), (w + .28, .09, w + .28), CN)
    for _ in range(26):                                             # kabarik tuglalar
        s = r.randrange(4); a = r.choice((-.25, -.08, .08, .25)); y = .28 + r.randrange(16) * .08; d = w / 2 + r.uniform(.0, .012); q = (a, d) if s < 2 else (d, a); g = 1 if s % 2 else -1
        box(bm, (q[0] * (1 if s < 2 else g), y, q[1] * (g if s < 2 else 1)), (.17, .065, .03) if s < 2 else (.03, .065, .17), BR)
    for y in (.62, 1.34):                                           # celik kusak
        for g in (-1, 1): box(bm, (0, y, g * (w / 2 + .012)), (w + .05, .045, .02), RU); box(bm, (g * (w / 2 + .012), y, 0), (.02, .045, w + .05), RU)
    n = 14; prof = [(.21, 1.95), (.21, 2.02), (.175, 2.06), (.165, 2.3), (.2, 2.33), (.2, 2.4), (.15, 2.4), (.14, 2.12)]
    R = [[bm.verts.new(U(p * math.cos(k * math.tau / n), y, p * math.sin(k * math.tau / n))) for k in range(n)] for p, y in prof]
    fs = [bm.faces.new((R[i][k], R[i][(k + 1) % n], R[i + 1][(k + 1) % n], R[i + 1][k])) for i in range(len(prof) - 1) for k in range(n)]; cap = bm.faces.new(R[-1])
    bmesh.ops.recalc_face_normals(bm, faces=fs + [cap]); cap.normal_update()
    if cap.normal.z < 0: bmesh.ops.reverse_faces(bm, faces=fs + [cap])
    for f in fs: f.material_index = RU
    for f in fs[-n:] + [cap]: f.material_index = DK
    cyl(bm, (.24, 1.95, .24), (.24, 2.2, .24), .07, n=10, mat=RU); cyl(bm, (.24, 2.2, .24), (.24, 2.27, .24), .12, .02, 10, RU)
    return mb("SM_Up_Chimney", bm, ["Wall", "WallTrim", "Concrete", "Rust", "Dark"])


def bench(bm, x, z, L, W, back=0):
    for k in range(3): box(bm, (x, .44, z + (k - 1) * .13), (L, .04, .115), W)
    for s in (-1, 1): box(bm, (x + s * (L / 2 - .16), .21, z), (.07, .42, .34), W); box(bm, (x + s * (L / 2 - .16), .4, z), (.08, .05, .4), W)
    if back:
        for y in (.68, .86): box(bm, (x, y, z + back * .235), (L, .11, .03), W, (back * 8, 0, 0))
        for s in (-1, 1): box(bm, (x + s * (L / 2 - .16), .67, z + back * .215), (.06, .55, .045), W, (back * 8, 0, 0))


def slat_box(bm, c, s, W, n=3, yaw=0):
    """Tahta kasa: koyu cekirdek yerine kapali govde + citalar."""
    box(bm, c, (s[0] - .03, s[1] - .02, s[2] - .03), W, (0, yaw, 0)); ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    at = lambda x, y, z: (c[0] + x * ca + z * sa, c[1] + y, c[2] - x * sa + z * ca)
    for k in range(n):
        y = -s[1] / 2 + (k + .5) * s[1] / n
        for g in (-1, 1): box(bm, at(0, y, g * s[2] / 2), (s[0], s[1] / n - .025, .025), W, (0, yaw, 0)); box(bm, at(g * s[0] / 2, y, 0), (.025, s[1] / n - .025, s[2]), W, (0, yaw, 0))
    for k in range(4): box(bm, at(-s[0] / 2 + (k + .5) * s[0] / 4, s[1] / 2, 0), (s[0] / 4 - .015, .025, s[2] + .02), W, (0, yaw, 0))


def civ_roof():
    bm = bmesh.new(); WO, BL, CR, RE, LA, TR, DK, SA = range(8)
    sheet(bm, lambda u, v: (-1.6 + 2.45 * u, .022 + .012 * fbm((u * 3, 0, v * 3), 1, 2, 2), -.55 + 1.1 * v), 8, 4, (0, 1, 0), lambda i, j: RE if i not in (1, 6) else CR, two=False)
    sheet(bm, lambda u, v: (-1.6 + 2.45 * u, .022 * v, -.55), 8, 1, (0, 0, -1), RE, two=False)
    bench(bm, -.55, .72, 1.75, WO, 1); bench(bm, -.35, -.82, 1.65, WO)
    slat_box(bm, (-.4, .21, -.06), (.85, .42, .56), WO, 2, 4)
    # masa: fener, kupa, tencere
    x, z, y = -.2, -.02, .435; cyl(bm, (x, y, z), (x, y + .04, z), .085, n=10, mat=TR); cyl(bm, (x, y + .04, z), (x, y + .2, z), .06, n=10, mat=LA); cyl(bm, (x, y + .2, z), (x, y + .27, z), .085, .03, 10, TR)
    for k in range(4): t = k * math.pi / 2; cyl(bm, (x + .07 * math.cos(t), y + .03, z + .07 * math.sin(t)), (x + .07 * math.cos(t), y + .21, z + .07 * math.sin(t)), .007, n=4, mat=TR, caps=False)
    tube(bm, [(x + .07 * math.cos(t), y + .22 + .13 * math.sin(t), z) for t in [math.pi * k / 6 for k in range(7)]], .007, 4, TR)
    for a, b, m in ((-.62, -.18, CR), (-.52, .1, BL), (-.05, -.2, CR)): cyl(bm, (a, y, b), (a, y + .09, b), .036, .04, 8, m)
    cyl(bm, (-.68, y, .02), (-.68, y + .11, .02), .1, n=12, mat=TR); cyl(bm, (-.68, y + .11, .02), (-.68, y + .125, .02), .105, .02, 12, TR)
    slat_box(bm, (1.28, .2, -.1), (.46, .40, .46), WO, 3, -8); box(bm, (1.28, .425, -.1), (.42, .05, .42), BL, (0, -8, 0))      # tabure kasa + minder
    box(bm, (-1.12, .475, .72), (.5, .035, .40), RE); box(bm, (.12, .475, -.82), (.46, .035, .38), BL)
    slat_box(bm, (.95, .19, .85), (.6, .38, .44), WO, 2, 6); slat_box(bm, (.93, .53, .86), (.44, .3, .36), WO, 2, -9)              # erzak
    for k in range(2): cyl(bm, (1.45, 0, .55 + .34 * k), (1.45, .44, .55 + .34 * k), .14, n=12, mat=BL); cyl(bm, (1.45, .44, .55 + .34 * k), (1.45, .5, .55 + .34 * k), .13, .05, 12, BL)
    X0, X1, Z0, Z1 = -1.68, 1.68, .08, 1.2; HF, HB = 2.32, 1.92     # tente yalniz arka yari: onde oturan gorunur
    def P(u, v):
        s = math.sin(u * math.pi) * math.sin(v * math.pi); e = .05 * math.sin(u * math.pi * 3) ** 2 * (1 - v)
        return X0 + (X1 - X0) * u, HF + (HB - HF) * v - .2 * s - e + .018 * fbm((u * 5, 0, v * 3), 1, 4, 3), Z0 + (Z1 - Z0) * v
    sheet(bm, P, 14, 7, (0, 1, 0), lambda i, j: CR if (i // 2) % 3 == 1 else BL)
    sheet(bm, lambda u, v: (P(u, 0)[0], P(u, 0)[1] - (.17 + .05 * math.sin(u * 40)) * v, Z0 - .01 - .02 * v), 14, 1, (0, 0, -1), lambda i, j: CR if (i // 2) % 3 == 1 else BL)
    for x, z, h in ((X0, Z0, HF), (X1, Z0, HF), (X0, Z1, HB), (X1, Z1, HB)): cyl(bm, (x, 0, z), (x, h + .07, z), .03, n=7, mat=WO); box(bm, (x, .07, z), (.24, .14, .24), DK)
    line = sag((X0, HF - .17, Z0 - .05), (X1, HF - .17, Z0 - .05), .16, 10); tube(bm, line, .007, 4, DK)
    for p in line[1:-1]: cyl(bm, p, (p[0], p[1] - .05, p[2]), .014, n=5, mat=DK); cyl(bm, (p[0], p[1] - .05, p[2]), (p[0], p[1] - .13, p[2]), .034, .02, 7, LA)
    return mb("SM_Up_CivRoof", bm, ["Wood", "ClothBlue", "ClothCream", "Awning", "Lamp", "WallTrim", "Dark", "Sand"])


def laundry():
    bm = bmesh.new(); WO, TR, BL, CR, RE, CA, CN = range(7); r = random.Random(12); H0 = 1.95
    for s in (-1, 1):
        x = s * 1.5; cyl(bm, (x, 0, 0), (x, 2.1, 0), .038, n=8, mat=WO); box(bm, (x, H0, 0), (.06, .06, .8), WO); box(bm, (x, .1, 0), (.36, .2, .36), CN); strut(bm, (x, .2, s * 0 + .16), (x, .75, 0), .035, WO); strut(bm, (x, .2, -.16), (x, .75, 0), .035, WO)
    y = lambda x: H0 + .02 - .12 * (1 - (x / 1.5) ** 2)
    for z in (-.34, .34): tube(bm, sag((-1.5, H0 + .02, z), (1.5, H0 + .02, z), .12, 8), .008, 4, TR)
    def cloth(x, z, w, h, m, seed, shirt=False):
        def P(u, v):
            a = (u - .5) * w; d = 1 - v; k = 1
            if shirt: k = 1 if v > .68 else .62                      # kol / govde
            return x + a * k, y(x + a * k) - d * h, z + d * (.055 * math.sin(a * 13 + seed) + .10 * d * math.sin(seed)) * min(1, h)
        sheet(bm, P, 8, 6, (0, 0, -1), m, th=.01, skip=(lambda i, j: j == 5 and i in (3, 4)) if shirt else None)
        for q in (-.42, .42): box(bm, (x + q * w * (1 if not shirt else .9), y(x + q * w), z), (.022, .09, .03), WO)
    for i, a in enumerate(((-.92, -.34, .95, 1.15, CR), (.02, -.34, .72, .78, BL, 1), (.86, -.34, .74, .8, RE, 1), (-.95, .34, .7, .76, CA, 1), (.0, .34, .9, 1.2, BL), (.95, .34, .8, .95, CR))): cloth(*a[:5], i * 1.9 + .6, len(a) > 5)
    n = 12; cyl(bm, (.75, 0, 0), (.75, .24, 0), .17, .23, n, BL); cyl(bm, (.75, .2, 0), (.75, .3, 0), .2, .1, 9, CR)              # camasir sepeti
    return mb("SM_Up_Laundry", bm, ["Wood", "WallTrim", "ClothBlue", "ClothCream", "Awning", "Canvas", "Concrete"], 50)


def planters():
    bm = bmesh.new(); WO, SO, LF, RE, BL, TR = range(6); r = random.Random(21)
    def crate(xc, zc, w, d, h):
        for k in range(3): y = .04 + (k + .5) * h / 3; [(box(bm, (xc, y, zc + g * d / 2), (w, h / 3 - .02, .03), WO), box(bm, (xc + g * w / 2, y, zc), (.03, h / 3 - .02, d), WO)) for g in (-1, 1)]
        for a in (-1, 1):
            for b in (-1, 1): box(bm, (xc + a * (w / 2 - .01), h / 2 + .03, zc + b * (d / 2 - .01)), (.075, h + .06, .075), WO)
        box(bm, (xc, h / 2, zc), (w - .03, h - .04, d - .03), SO)
        sheet(bm, lambda u, v: (xc + (u - .5) * (w - .04), h - .02 + .035 * math.sin(v * math.pi) + .02 * fbm((u * 7, xc, v * 4), 1, 2, 2), zc + (v - .5) * (d - .04)), 8, 3, (0, 1, 0), SO, two=False)
    crate(0, -.27, 1.94, .4, .3); crate(-.3, .25, 1.34, .42, .42)
    for i in range(6):                                              # marul
        x = -.8 + i * .32; s = r.uniform(.85, 1.15)
        for k in range(8): leaf(bm, (x, .31, -.27 + r.uniform(-.02, .02)), k * 45 + r.uniform(-15, 15) + (22 if k % 2 else 0), 62 if k % 2 else 34, .19 * s, .15 * s, LF)
    for i in range(4):                                              # domates
        x = -.8 + i * .33; top = r.uniform(1.15, 1.35); cyl(bm, (x, .3, .25), (x + r.uniform(-.03, .03), top, .25), .012, n=5, mat=WO)
        for k in range(15): t = k / 14; leaf(bm, (x, .5 + (top - .55) * t, .25), k * 137 + i * 40, 25 - 20 * (1 - t), .23 * (1.05 - .45 * t), .14 * (1.1 - .4 * t), LF)
        for k in range(4): t = r.uniform(0, 6.28); y = r.uniform(.58, .95); p = (x + .1 * math.cos(t), y, .25 + .1 * math.sin(t)); q = (p[0], y + .035, p[2]); cyl(bm, (p[0], y - .035, p[2]), p, .02, .04, 7, RE); cyl(bm, p, q, .04, .018, 7, RE)
    cyl(bm, (.68, 0, .24), (.68, .33, .24), .19, n=14, mat=BL); cyl(bm, (.68, .33, .24), (.68, .335, .24), .165, n=14, mat=SO)      # varil saksi
    for k in range(12): leaf(bm, (.68, .33, .24), k * 137, 75 - 4 * k, .42 - .012 * k, .1, LF)
    return mb("SM_Up_Planters", bm, ["Wood", "Dark", "Foliage", "Awning", "ClothBlue", "WallTrim"], 50)


def roof_post():
    bm = bmesh.new(); SA, CA, OL, TR, WO, HZ, DK = range(7); r = random.Random(31); hh = .225; j = lambda a=.015: r.uniform(-a, a)
    for k in range(4):
        y = .12 + k * hh; odd = k % 2
        for x in ([-.78, -.26, .26, .78] if odd else [-1.04, -.52, 0, .52, 1.04]):
            if k == 3 and abs(x) < .5: continue                     # mazgal bosluğu
            bag(bm, (x + j(), y + j(.006), -.6 + j(.02)), r.uniform(-5, 5), r, SA)
        for g in (-1, 1):
            for z in ([-.53, -.01, .51] if odd else [-.15, .37]): bag(bm, (g * 1.1 + j(), y + j(.006), z + j()), 90 + r.uniform(-5, 5), r, SA)
    X, Z0, Z1, HF, HB = 1.33, .1, .82, 2.45, 2.02; jit = {}
    def P(u, v):
        a, b, c = jit.setdefault((round(u * 18), round(v * 12)), (r.uniform(-.42, .42), r.uniform(-.42, .42), j(.05))); u = min(1, max(0, u + a / 18)); v = min(1, max(0, v + b / 12))
        q = math.sin(u * math.pi) * math.sin(v * math.pi); n = fbm((u * 6, 0, v * 4), 1, 5, 3)
        z = Z0 - .08 + (Z1 - Z0 + .16) * min(1, v * 1.35); dr = max(0, v - .74) / .26                                            # arkada asagi sarkar
        return -X - .06 + (2 * X + .12) * u, HF + c + (HB - HF) * min(1, v * 1.35) - .2 * q - dr * (.6 + .12 * n) + .05 * n, z + .05 * n * dr + .06 * dr
    hole = {(r.randrange(18), r.randrange(12)) for _ in range(38)}
    sheet(bm, P, 18, 12, (0, 1, -.1), lambda a, b: [CA, OL, SA][0 if (n := fbm((a * .33, 0, b * .33), 1, 9, 2)) < .06 else 1 if n < .34 else 2], skip=lambda a, b: (a, b) in hole or ((a in (0, 17) or b in (0, 11)) and (a * 7 + b * 5) % 3 == 0))
    for x, z, h in ((-X, Z0, HF), (X, Z0, HF), (-X, Z1, HB), (X, Z1, HB)): cyl(bm, (x, 0, z), (x, h + .1, z), .028, n=7, mat=TR); box(bm, (x, .02, z), (.2, .04, .2), TR)
    cyl(bm, (-X, HF - .02, Z0), (X, HF - .02, Z0), .018, n=5, mat=TR); cyl(bm, (-X, HB - .02, Z1), (X, HB - .02, Z1), .018, n=5, mat=TR)
    box(bm, (.62, .17, .52), (.5, .3, .3), OL); box(bm, (.62, .335, .52), (.53, .05, .33), OL); box(bm, (.62, .2, .362), (.2, .1, .012), HZ); box(bm, (-.62, .06, .5), (.62, .1, .4), WO); box(bm, (-.62, .25, .52), (.34, .28, .24), OL); box(bm, (-.62, .3, .395), (.24, .12, .012), DK); cyl(bm, (-.5, .39, .56), (-.48, 1.3, .58), .009, .005, 4, TR)
    return mb("SM_Up_RoofPost", bm, ["Sand", "Canvas", "Olive", "WallTrim", "Wood", "Hazard", "Dark"], 50)


def ammo():
    bm = bmesh.new(); OL, WO, TR, HZ, DK, CA = range(6)
    def mil(c, s, yaw=0, lid=True):
        ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw)); at = lambda x, y, z: (c[0] + x * ca + z * sa, c[1] + y, c[2] - x * sa + z * ca); R = (0, yaw, 0); w, h, d = s
        box(bm, at(0, -.03, 0), (w - .02, h - .06, d - .02), OL, R); box(bm, at(0, h / 2 - .035, 0), (w + .01, .07, d + .01), OL, R)
        for g in (-1, 1):
            box(bm, at(g * w * .3, -.01, 0), (.06, h + .005, d + .025), OL, R); box(bm, at(g * w * .3, h * .22, -d / 2 - .018), (.05, .12, .02), TR, R)
            box(bm, at(g * (w / 2 + .02), 0, 0), (.03, .035, d * .5), WO, R)
        box(bm, at(0, -.03, -d / 2 + .003), (w * .3, h * .3, .012), HZ, R)
    for k in (-1, 1): box(bm, (0, .05, k * .36), (1.36, .1, .1), WO)
    for k in range(6): box(bm, (-.57 + k * .228, .115, 0), (.19, .03, .98), WO)
    mil((-.02, .29, -.24), (1.2, .32, .42), 1); mil((.02, .29, .24), (1.2, .32, .42), -2); mil((-.12, .61, .02), (1.0, .32, .44), 5)
    slat_box(bm, (.13, .95, .04), (.52, .34, .4), WO, 2, -14)
    x, z = -.36, -.02                                                # acik mermi kutusu
    for g in (-1, 1): box(bm, (x + g * .14, .87, z), (.02, .2, .22), OL); box(bm, (x, .87, z + g * .1), (.28, .2, .02), OL)
    box(bm, (x, .84, z), (.26, .1, .18), DK); box(bm, (x, 1.0, z + .17), (.3, .02, .22), OL, (-65, 0, 0))
    for i in range(6):
        for k in range(3): p = (x - .1 + i * .04, .89, z - .055 + k * .055); cyl(bm, p, (p[0], .955, p[2]), .014, n=5, mat=HZ); cyl(bm, (p[0], .955, p[2]), (p[0], .985, p[2]), .011, .003, 5, TR)
    for q in (-.33, .3): box(bm, (q, .455, 0), (.05, .012, .94), CA); box(bm, (q, .29, -.465), (.05, .34, .012), CA); box(bm, (q, .29, .465), (.05, .34, .012), CA)
    return mb("SM_Up_AmmoCrates", bm, ["Olive", "Wood", "WallTrim", "Hazard", "Dark", "Canvas"])


# ------------------------------------------------------------------ bayrak dokulari (numpy, 2 kat ornekleme)
TW, TH, SS = 512, 1194, 2


def png(path, a):
    """a: (y, x, 3) uint8, ust satir once."""
    h, w, _ = a.shape; ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    raw = np.concatenate([np.zeros((h, 1), np.uint8), a.reshape(h, -1)], 1).tobytes()
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"sRGB", b"\0") + ch(b"IDAT", zlib.compress(raw, 9)) + ch(b"IEND", b""))


def vnoise(rng, ny, nx, octaves=4):
    """0..1 yumusak deger gurultusu; ny, nx ilk oktav hucre sayisi."""
    out = 0; amp = 1; tot = 0
    for _ in range(octaves):
        g = rng.random((ny + 2, nx + 2)); y = np.linspace(0, ny, TH, endpoint=False); x = np.linspace(0, nx, TW, endpoint=False); iy, ix = y.astype(int), x.astype(int); fy, fx = (y - iy)[:, None], (x - ix)[None]; fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
        a, b, c, d = g[iy][:, ix], g[iy][:, ix + 1], g[iy + 1][:, ix], g[iy + 1][:, ix + 1]; out = out + amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy); tot += amp; amp *= .5; ny *= 2; nx *= 2
    return out / tot


X, Y = np.meshgrid((np.arange(TW * SS) + .5) / (TW * SS) * 3 - 1.5, 7 - (np.arange(TH * SS) + .5) / (TH * SS) * 7)   # metre: x -1.5..1.5, y 0..7


def poly(P, x=None, y=None, grow=0.):
    """Cokgen maskesi (cift-tek kurali); grow > 0 kenari o kadar disari tasirir."""
    x = X if x is None else x; y = Y if y is None else y; ins = np.zeros(x.shape, bool); d2 = np.full(x.shape, 1e9) if grow else None
    for (ax, ay), (bx, by) in zip(P, P[1:] + P[:1]):
        if ay != by: ins ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
        if grow: t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1); d2 = np.minimum(d2, (x - ax - t * (bx - ax)) ** 2 + (y - ay - t * (by - ay)) ** 2)
    return ins | (d2 < grow * grow) if grow else ins


disc = lambda cx, cy, r: (X - cx) ** 2 + (Y - cy) ** 2 < r * r
rect = lambda x0, x1, y0, y1: (X > x0) & (X < x1) & (Y > y0) & (Y < y1)
star = lambda cx, cy, R, k=.42: [(cx + (R if i % 2 == 0 else R * k) * math.sin(i * math.pi / 5), cy + (R if i % 2 == 0 else R * k) * math.cos(i * math.pi / 5)) for i in range(10)]
RIFLE = [(-1.25, .10), (-1.25, -.20), (-1.1, -.22), (-.72, -.08), (-.52, -.08), (-.60, -.34), (-.44, -.37), (-.32, -.09), (-.10, -.09), (-.06, -.30), (.04, -.50), (.20, -.44), (.12, -.26), (.10, -.09), (.62, -.08), (.62, -.03), (1.3, -.03), (1.3, .05), (1.08, .05), (1.06, .17), (.99, .17), (.97, .05), (.62, .07), (.2, .10), (.1, .19), (-.3, .19), (-.38, .10)]


def emblem_barracks():
    m = np.zeros(X.shape, bool); m |= poly(star(0, 5.75, .72))
    c, s = math.cos(math.radians(50)), math.sin(math.radians(50)); k = 1.12
    for g in (1, -1): x, y = g * X / k, (Y - 3.98) / k; lx, ly = x * c + y * s + .38, -x * s + y * c; m &= ~poly(RIFLE, lx, ly, .055); m |= poly(RIFLE, lx, ly)
    for i in range(3): y0 = 1.62 - i * .42; m |= poly([(-1.0, y0 - .42), (0, y0 + .18), (1.0, y0 - .42), (1.0, y0 - .66), (0, y0 - .06), (-1.0, y0 - .66)])
    return [(m, (.76, .73, .56))]


def emblem_civil():
    blue = rect(-2, 2, 6.0, 7) | rect(-2, 2, 5.72, 5.86) | rect(-2, 2, 0, 1.15) | rect(-2, 2, 1.29, 1.43)
    h = poly([(-1.28, 3.92), (0, 5.3), (1.28, 3.92), (1.06, 3.72), (0, 4.86), (-1.06, 3.72)]) | rect(.62, .86, 4.25, 5.12); h |= rect(-.98, -.80, 2.0, 3.95) | rect(.80, .98, 2.0, 3.95) | rect(-.98, .98, 1.86, 2.04)
    def man(x, y, s): return disc(x, y + 1.12 * s, .23 * s) | ((Y < y + .84 * s) & (Y > y) & (np.abs(X - x) < .34 * s) & ((np.abs(X - x) < .16 * s) | (Y < y + .66 * s) | ((np.abs(X - x) - .16 * s) ** 2 + (Y - y - .66 * s) ** 2 < (.18 * s) ** 2)))
    p = man(-.41, 2.04, 1.12) | man(.41, 2.04, 1.03); kid = man(0, 2.04, .70); ring = disc(0, 2.824, .23) | ((np.abs(X) < .31) & (Y < 2.62)) | disc(0, 2.62, .31) & (Y < 2.75)
    return [(blue | h | kid, (.13, .27, .43)), (p & ~ring, (.66, .33, .15))]


def emblem_tech():
    cx, cy = 0, 4.3; r = np.hypot(X - cx, Y - cy); a = np.arctan2(Y - cy, X - cx); tooth = np.cos(a * 12) > .05
    m = (r < 1.13) & (r > .92) | (r < 1.32) & (r > 1.0) & tooth; m |= (r < .68) & (r > .61) | (r < .36) & (r > .30) | (r < .10)
    da = (math.radians(68) - a) % math.tau; sweep = (r < .84) & (da < .85); beam = (r < .84) & (da < .07)
    t = rect(-.05, .05, 1.0, 3.0)
    for g in (-1, 1): t |= poly([(g * .30, 3.05), (g * .40, 3.05), (g * .40, 2.33), (g * .85, 1.88), (g * .85, 1.35), (g * .75, 1.35), (g * .75, 1.84), (g * .30, 2.29)]) | (np.hypot(X - g * .8, Y - 1.25) < .15)
    t |= disc(0, .92, .17); t &= r > 1.3; top = rect(-1.0, 1.0, 6.05, 6.17) | rect(-.6, .6, 6.29, 6.41)
    return [(sweep, (.17, .50, .48)), (m | t | top | beam, (.62, .83, .76)), (disc(.36, 4.62, .085) | disc(-.42, 4.06, .07), (.92, .58, .18))]


def textures(folder):
    n01 = lambda a, lo, hi: np.clip((a - lo) / (hi - lo), 0, 1)[..., None]
    for k, (name, base, emb) in enumerate((("Barracks", (.215, .235, .145), emblem_barracks), ("Civilian", (.74, .67, .53), emblem_civil), ("Tech", (.055, .20, .215), emblem_tech))):
        rng = np.random.default_rng(70 + k); base = np.array(base); img = np.ones((TH, TW, 3)) * base; y = np.linspace(1, 0, TH)[:, None]; x = np.linspace(-1.5, 1.5, TW)[None]
        img *= (.82 + .36 * vnoise(rng, 5, 3, 5))[..., None]
        for m, col in emb():                                        # baski: catlamis, yer yer dokulmus boya
            cov = m.astype(np.float32).reshape(TH, SS, TW, SS).mean((1, 3)); wear = np.clip((vnoise(rng, 60, 26, 3) - .215) / .08, 0, 1) * (.80 + .2 * np.clip(vnoise(rng, 14, 6, 3) * 2 - .3, 0, 1)); a = (cov * np.maximum(wear, .25))[..., None]; img = img * (1 - a) + a * np.array(col) * (.86 + .28 * vnoise(rng, 9, 5, 4))[..., None]
        lum = img.mean(2, keepdims=True); fade = n01(vnoise(rng, 4, 3, 4) + .25 * y, .45, .95) * .33; img = img * (1 - fade) + fade * (lum * .55 + .22 + .25 * img)            # gunes solmasi
        streak = vnoise(rng, 3, 60, 3) * vnoise(rng, 2, 9, 3); img *= 1 - .75 * n01(streak, .28, .60) * np.array([.75, .85, 1.])                                     # dikey su izi
        dirt = n01(vnoise(rng, 8, 5, 5) * .5 + np.clip(.30 - y, 0, 1) * 1.7, .34, .95); img = img * (1 - .62 * dirt) + .62 * dirt * np.array([.135, .11, .08])                      # etekte kir
        for _ in range(5):                                          # lekeler: kenari koyu halka
            cy, cx, rr = rng.uniform(.1, .9), rng.uniform(-1.2, 1.2), rng.uniform(.12, .38); d = np.hypot(x - cx, (y - cy) * 7 * .7) / rr + (vnoise(rng, 24, 10, 3) - .5) * .8; img *= 1 - (.10 * (d < 1) + .16 * np.exp(-((d - 1) / .07) ** 2))[..., None]
        px = np.minimum(np.arange(TW), np.arange(TW)[::-1])[None]; py = np.minimum(np.arange(TH), np.arange(TH)[::-1])[:, None]; e = np.minimum(px, py); hemm = e < 17
        img *= np.where(hemm, .80, 1.)[..., None]; img *= np.where((e > 16) & (e < 20), .62, 1.)[..., None]                                                                   # dikis payi
        along = np.where(px < py, np.arange(TH)[:, None], np.arange(TW)[None]); st = ((e == 10) | (e == 11) | (e == 5)) & (along % 11 < 7); img = np.where(st[..., None], img * .4 + .6 * np.array([.62, .58, .46]), img)
        for sy in (TH // 3 + 9, 2 * TH // 3 - 14): img[sy:sy + 2] *= .72; img[sy + 2:sy + 4] *= 1.08                                                               # enine ek dikisi
        i, j = np.arange(TH)[:, None], np.arange(TW)[None]; img *= (1 + .055 * np.sin(i * math.pi * .5) * np.where((j // 2) % 2, 1, -1) + .05 * (rng.random((TH, 1)) - .5) + .05 * (rng.random((1, TW)) - .5) + .05 * (rng.random((TH, TW)) - .5))[..., None]   # dokuma
        png(os.path.join(folder, f"T_Banner_{name}.png"), (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)); print("DOKU", name, flush=True)


# ------------------------------------------------------------------ onizleme
def look(o, eye, at): o.location = eye; o.rotation_euler = (V(at) - V(eye)).to_track_quat("-Z", "Y").to_euler()


def preview(folder, tex, P):
    sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = .5
    met = {"WallSteel": (.5, .75), "WallTrim": (.45, .8), "Rust": (.8, .3), "Glass": (.1, .1)}; em = {"Lamp": (1, .66, .32, 8), "WindowCool": (.3, .58, 1, 3), "LightRed": (1, .06, .03, 6)}
    def mat(n, c, r=.85, me=0., noisy=True, e=None):
        m = bpy.data.materials.get(n) or bpy.data.materials.new(n); m.use_nodes = True; m.use_backface_culling = n != "Banner"; t = m.node_tree; b = t.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = r; b.inputs["Metallic"].default_value = me; b.inputs["Base Color"].default_value = (*c, 1)
        if noisy:
            ns = t.nodes.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 2.5; ns.inputs["Detail"].default_value = 8; g = t.nodes.new("ShaderNodeTexCoord"); t.links.new(g.outputs["Object"], ns.inputs["Vector"]); q = t.nodes.new("ShaderNodeValToRGB"); q.color_ramp.elements[0].position, q.color_ramp.elements[1].position = .35, .7
            q.color_ramp.elements[0].color = (*(x * .6 for x in c), 1); q.color_ramp.elements[1].color = (*(min(1, x * 1.35) for x in c), 1); t.links.new(ns.outputs["Fac"], q.inputs["Fac"]); t.links.new(q.outputs["Color"], b.inputs["Base Color"])
        if e: b.inputs["Emission Color"].default_value = (*e[:3], 1); b.inputs["Emission Strength"].default_value = e[3]
        return m
    for n, c in {**H.SLOTS, **NEW}.items():
        if n != "Banner": mat(n, (.36, .17, .115) if n == "Wall" else c, *met.get(n, (.85, 0.)), n not in em, em.get(n))
    ban = []
    for n in ("Barracks", "Civilian", "Tech"):
        m = bpy.data.materials.new("B_" + n); m.use_nodes = True; t = m.node_tree; i = t.nodes.new("ShaderNodeTexImage"); i.image = bpy.data.images.load(os.path.join(tex, f"T_Banner_{n}.png")); t.links.new(i.outputs["Color"], t.nodes["Principled BSDF"].inputs["Base Color"]); t.nodes["Principled BSDF"].inputs["Roughness"].default_value = .9; ban.append(m)
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.42, .46, .58, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .8
    mat("zemin", (.10, .10, .105)); mat("duvar", (.30, .26, .21)); mat("insan", (.45, .33, .22), noisy=False)
    scn = []
    def put(o, p, m=None):
        c = bpy.data.objects.new(o.name + "_p", o.data); sc.collection.objects.link(c); c.location = U(*p); scn.append(c)
        if m: c.material_slots[0].link = "OBJECT"; c.material_slots[0].material = m
        return c
    def solid(bm, m): o = H.obj("s", bm, ["Sand"], 40); o.data.materials.clear(); o.data.materials.append(bpy.data.materials[m]); scn.append(o)
    def person(p, seat=None):
        bm = bmesh.new(); x, y, z = p
        if seat:                                                    # oturan kukla: p kalca, seat bakis yonu
            d = {"-Z": V((0, 0, -1)), "+Z": V((0, 0, 1)), "-X": V((-1, 0, 0))}[seat]; s = V((d.z, 0, -d.x)); p = V(p) + V((0, .08, 0))
            for g in (-.1, .1): k = p + s * g + d * .42; cyl(bm, p + s * g, k, .085, .07, 8); cyl(bm, k, k - V((0, .46, 0)), .065, .05, 8)
            cyl(bm, p - V((0, .06, 0)), p + V((0, .55, 0)), .16, .2, 10); cyl(bm, p + V((0, .6, 0)), p + V((0, .86, 0)), .11, .09, 10)
        else:
            for a in (-.1, .1): cyl(bm, (x + a, y, z), (x + a, y + .88, z), .07, .1, 8)
            cyl(bm, (x, y + .84, z), (x, y + 1.48, z), .17, .21, 10); cyl(bm, (x, y + 1.52, z), (x, y + 1.8, z), .115, .09, 10)
        solid(bm, "insan")
    def light(ty, e, col, eye, at, size): l = bpy.data.lights.new("l", ty); l.energy = e; l.color = col; o = bpy.data.objects.new("l", l); sc.collection.objects.link(o); look(o, U(*eye), U(*at)); setattr(l, "angle" if ty == "SUN" else "size", size)
    light("SUN", 3.4, (1, .76, .52), (-8, 12, -9), (0, 0, 0), .04)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = "ORTHO"; cam.data.clip_end = 500
    for o in P.values(): o.hide_render = True
    def group(name, x, y, z, m=None):
        if name == "SM_Up_RadarTower": put(P["SM_Up_RadarDish"], (x, y + MOUNT[1], z)).rotation_euler.z = -.45
        put(P[name], (x, y, z), m)
        if name == "SM_Up_CivRoof":
            for p, f in SEATS[:4]: person((x + p[0], y + p[1], z + p[2]), f)
        if name == "SM_Up_RoofPost": person((x + STAND[0][0], y, z + STAND[0][2]))
    rows = [[("SM_Up_RadarTower", 0), ("SM_Up_TechRack", 3.6), ("SM_Up_Antennas", 6.7), ("SM_Up_SatDish", 9.0), ("SM_Up_Chimney", 11.2)], [("SM_Up_CivRoof", 0), ("SM_Up_Laundry", 4.3), ("SM_Up_Planters", 7.9), ("SM_Up_RoofPost", 11.4), ("SM_Up_AmmoCrates", 14.3)]]
    def shoot(fn, eye, at, scale, res): look(cam, U(*eye), U(*at)); cam.data.ortho_scale = scale; sc.render.resolution_x, sc.render.resolution_y = res; sc.render.filepath = os.path.join(folder, fn); bpy.ops.render.render(write_still=True)
    def clear():
        for o in scn: bpy.data.objects.remove(o)
        scn.clear()
    def floor(x0, x1, y, z0, z1, m="zemin"): bm = bmesh.new(); box(bm, ((x0 + x1) / 2, y - .1, (z0 + z1) / 2), (x1 - x0, .2, z1 - z0)); solid(bm, m)
    gap = {"SM_Up_RadarTower": 1.7, "SM_Up_TechRack": 1.5, "SM_Up_Antennas": 1.1, "SM_Up_SatDish": 1., "SM_Up_Chimney": .9, "SM_Up_CivRoof": 2.1, "SM_Up_Laundry": 1.9, "SM_Up_Planters": 1.4, "SM_Up_RoofPost": 1.7, "SM_Up_AmmoCrates": 1.}
    def sheet_rows(ang, tag):
        for r, row in enumerate(rows):
            floor(-30, 40, 0, -40, 40)
            for n, x in row: group(n, x, 0, 0); person((x + gap[n], 0, -.5))
            a = math.radians(ang); mid = 5.6 if r == 0 else 7.2; h = (3. if ang < 90 else 2.) if r == 0 else 1.1
            shoot(f"yukseltme_{tag}_{r + 1}.png", (mid, h + 40 * math.sin(a), -40 * math.cos(a)), (mid, h, 0), 16.5 if r == 0 else 19.5, (1600, 860 if r == 0 else 560)); clear()
    sheet_rows(50, "oyun"); sheet_rows(6, "on"); sheet_rows(180 - 40, "arka")
    for ang, tag in ((50, "oyun"), (4, "on")):                      # bayraklar: 10 m cephede
        floor(-30, 40, 0, -40, 40); bm = bmesh.new(); box(bm, (0, 4.6, 2.09), (13.5, 9.2, 4)); solid(bm, "duvar")
        for i in range(3): put(P["SM_Up_Banner"], ((i - 1) * 4.2, 8.6, 0), ban[i]); person(((i - 1) * 4.2 + 2.1, 0, -.6))
        a = math.radians(ang); shoot(f"yukseltme_bayrak_{tag}.png", (0, 4.6 + 40 * math.sin(a), -40 * math.cos(a)), (0, 4.6, 0), 14.5, (1300, 940)); clear()


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []; H.reset()
    for n, c in NEW.items(): bpy.data.materials.new(n).diffuse_color = (*c, 1)
    parts = [f() for f in (banner, radar_tower, radar_dish, tech_rack, antennas, sat_dish, chimney, civ_roof, laundry, planters, roof_post, ammo)]; out = None
    for o in parts:
        c = [(-v.co.x, v.co.z, -v.co.y) for v in o.data.vertices]; lo = [round(min(p[i] for p in c), 3) for i in range(3)]; hi = [round(max(p[i] for p in c), 3) for i in range(3)]
        print("PARCA", o.name, "tris", sum(len(p.vertices) - 2 for p in o.data.polygons), "min", lo, "max", hi, [m.name for i, m in enumerate(o.data.materials) if any(p.material_index == i for p in o.data.polygons)], flush=True)
    print("NOKTA baglanti", MOUNT, "duman", SMOKE, "oturma", SEATS, "nobet", STAND)
    if "--export" in a:
        out = os.path.abspath(a[a.index("--export") + 1]); os.makedirs(out, exist_ok=True); textures(out)
        for o in parts: H.export(o, out)
    if "--preview" in a:
        d = os.path.abspath(a[a.index("--preview") + 1]); os.makedirs(d, exist_ok=True)
        if not out: out = d; textures(out)
        preview(d, out, {o.name: o for o in parts})


main()
