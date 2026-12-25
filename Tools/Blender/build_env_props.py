"""HordeDefence - sokak/us nesneleri: araba enkazlari, kamyon, moloz, siper, kapi, lamba... (noise displacement'li)
Calistirma (proje kokunden):
  blender -b --factory-startup -P Tools/Blender/build_env_props.py [-- <ad parcasi> ... [--preview yol.png]]
Cikti: Assets/Art/Models/Env/Props/SM_*.fbx  (Unity metre; carpisma kutusunun merkezine gore)
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
import hd_env as H
from hd_env import U, box, cyl, fbm


def uni(v): return Vector((-v.x, v.z, -v.y))          # Blender -> Unity


def fit(bm, size, center=(0, 0, 0)):
    """Kose bulutunu tam istenen kutuya oturtur (Unity boyutu)."""
    P = [uni(v.co) for v in bm.verts]
    lo = [min(p[i] for p in P) for i in range(3)]; hi = [max(p[i] for p in P) for i in range(3)]
    for v, p in zip(bm.verts, P):
        v.co = U(*[(p[i] - (lo[i] + hi[i]) / 2) * size[i] / (hi[i] - lo[i]) + center[i] for i in range(3)])


def grid_box(size, segs):
    """Yuzleri bolunmus kutu (merkezde, Unity eksenleri)."""
    bm = bmesh.new(); seen = {}
    def vert(i, j, k):
        key = (i, j, k)
        if key not in seen: seen[key] = bm.verts.new(U(*[(q / segs[a] - .5) * size[a] for a, q in enumerate(key)]))
        return seen[key]
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        for side in (0, segs[a]):
            for p in range(segs[b]):
                for q in range(segs[c]):
                    vs = []
                    for dp, dq in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        k = [0, 0, 0]; k[a], k[b], k[c] = side, p + dp, q + dq; vs.append(vert(*k))
                    bm.faces.new(vs)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def chip_box(size, segs, chip, seed, rough=.004):
    """Kenarlari kirik beton kutu: kenar koseleri gurultuyle iceri cekilir."""
    bm = grid_box(size, segs)
    for v in bm.verts:
        p = uni(v.co); at = [abs(abs(p[i]) - size[i] / 2) < 1e-4 for i in range(3)]
        n = fbm(p, 2.7, seed); n2 = fbm(p, 9, seed + 5)
        if sum(at) >= 2:
            k = chip * (.25 + max(0, n) * 2.2 + max(0, n2) * .9)
            for i in range(3):
                if at[i]: p[i] -= math.copysign(min(k, size[i] * .4), p[i])
        else:
            p += Vector([math.copysign(rough * n2, p[i]) if at[i] else 0 for i in range(3)])
        v.co = U(*p)
    return bm


# ------------------------------------------------------------------ moloz, torba, bariyer, beton
def rubble(i):
    r = random.Random(100 + i); bm = grid_box((1, 1, 1), (6, 6, 6))
    planes = []
    for _ in range(9):
        n = Vector((r.uniform(-1, 1), r.uniform(-.15, 1), r.uniform(-1, 1))).normalized()
        planes.append((n, r.uniform(.34, .52)))
    for v in bm.verts:
        for n, d in planes:                                  # kirilma yuzeyleri: duzlemin disi duzleme yapisir
            k = v.co.dot(n) - d
            if k > 0: v.co -= n * k
    bm.normal_update(); mv = []
    for v in bm.verts:
        c = abs(fbm(v.co, 1.7, i * 3 + 1, 3))
        crack = -.07 * max(0, 1 - c / .07)
        mv.append((v, v.normal * (fbm(v.co, 3.2, i) * .055 + crack)))
    for v, d in mv: v.co += d
    fit(bm, (1, 1, 1))
    return H.obj(f"SM_Rubble_{i:02}", bm, ["Concrete"], 28)


def sandbag(i):
    r = random.Random(i); bm = bmesh.new(); N, M = 16, 9
    rows = []
    for a in range(1, M):
        t = a / M * math.pi; ring = []
        for b in range(N):
            f = b / N * math.tau
            s = abs(math.sin(t)) ** .55
            cx, cz, cy = -math.cos(t), math.cos(f), math.sin(f)
            p = Vector((math.copysign(abs(cx) ** .75, cx), math.copysign(abs(cy) ** .7, cy) * s, math.copysign(abs(cz) ** .6, cz) * s))
            p.y -= .16 * (1 - p.x * p.x) * (p.y > 0)           # ortasi cokuk
            p *= 1 + fbm(p, 1.6, i, 3) * .16
            ring.append(bm.verts.new(U(p.x * .27, p.y * .13, p.z * .19)))
        rows.append(ring)
    for a in range(len(rows) - 1):
        for b in range(N): bm.faces.new((rows[a][b], rows[a][(b + 1) % N], rows[a + 1][(b + 1) % N], rows[a + 1][b]))
    bm.faces.new(rows[0]); bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for sx in (-1, 1):                                         # dikisli uc / bagli agiz
        w = .15 if sx < 0 else .07
        box(bm, (sx * .262, -.01 + r.uniform(-.02, .02), 0), (.03, .022, w), 0, (0, r.uniform(-8, 8), r.uniform(-15, 15)))
    fit(bm, (.58, .26, .38))
    return H.obj(f"SM_Sandbag_{i:02}", bm, ["Sand"], 55)


def jersey(i):
    prof = [(.30, -.45), (.30, -.36), (.235, -.27), (.165, -.13), (.13, .1), (.105, .3), (.095, .43), (.06, .45)]
    prof = prof + [(-z, y) for z, y in reversed(prof)]
    bm = bmesh.new(); L, S = 1.9, 18; rings = []
    broken = i == 3
    for s in range(S + 1):
        x = -L / 2 + L * s / S; ring = []
        for z, y in prof:
            p = Vector((x, y, z)); n = fbm(p, 2.6, i * 7); n2 = fbm(p, 8, i)
            top = max(0, (y - .3) / .15); end = max(0, 1 - (L / 2 - abs(x)) / .1)
            k = max(0, n + .05) * .09 * max(top, end) + max(0, n2) * .025
            p.y -= k * top; p.z *= 1 - k * 2.2; p.x -= math.copysign(end * max(0, n2) * .06, x)
            if broken and x > .45:                              # kopmus kose: demir gorunur
                lim = .45 - (x - .45) * 1.15 + n * .12
                p.y = min(p.y, max(lim, -.2))
            ring.append(bm.verts.new(U(*p)))
        rings.append(ring)
    m = len(prof)
    for a in range(S):
        for b in range(m - 1): bm.faces.new((rings[a][b], rings[a][b + 1], rings[a + 1][b + 1], rings[a + 1][b]))
        bm.faces.new((rings[a][m - 1], rings[a][0], rings[a + 1][0], rings[a + 1][m - 1]))
    bm.faces.new(rings[0]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if broken:
        for z, x0, h, lean in ((-.05, .55, .42, .1), (.05, .66, .3, -.06), (0, .8, .36, .13), (-.04, .88, .16, .02)):
            cyl(bm, (x0, -.2, z), (x0 + lean * .3, h * .6, z), .009, n=5, mat=1)
            cyl(bm, (x0 + lean * .3, h * .6, z), (min(x0 + lean, .95), h, z + lean * .4), .009, n=5, mat=1)
    else:                                                       # kaldirma halkalari
        for x in (-.5, .5): cyl(bm, (x, .44, -.05), (x, .44, .05), .012, n=5, mat=1)
    fit(bm, (1.9, .9, .6))
    return H.obj(f"SM_Jersey_{i:02}", bm, ["Trim", "Rust"], 32)


def merlon(name, w, seed):
    bm = chip_box((w, .68, .4), (int(8 * w), 6, 4), .03, seed); fit(bm, (w, .68, .4))
    return H.obj(name, bm, ["Concrete"], 35)


def parapet_cap():
    bm = chip_box((28, .08, .5), (112, 1, 2), .022, 9, .003); fit(bm, (28, .08, .5))
    return H.obj("SM_ParapetCap", bm, ["Concrete"], 35)


def crate(i):
    r = random.Random(40 + i); bm = bmesh.new(); t = .03
    box(bm, (0, 0, 0), (.9, .9, .9), 0)
    core = len(bm.faces)
    def face(axis, sg):                                         # yuz basina 4 tahta + cerceve
        def put(u, v, du, dv, d, th, rot=0):
            c = [0, 0, 0]; s = [0, 0, 0]; a, b = (axis + 1) % 3, (axis + 2) % 3
            c[axis], s[axis] = sg * d, th; c[a], c[b], s[a], s[b] = u, v, du, dv
            box(bm, c, s, 0)
        n = 3
        for k in range(n): put((k + .5) / n * .9 - .45, 0, .9 / n - .012 - r.uniform(0, .008), .9 - r.uniform(0, .02), .455 + r.uniform(0, .006), .03)
        for e in (-1, 1): put(e * .45, 0, .1, 1, .485, t); put(0, e * .45, .8, .1, .485, t)
        if i == 2 and axis != 1: put(0, 0, .8, .1, .485, t)
    sides = [(0, 1), (0, -1), (1, 1), (2, 1), (2, -1)]
    for a, s in sides: face(a, s)
    bm.faces.ensure_lookup_table(); bm.normal_update()          # ice bakan (gorunmez) yuzler atilir
    bmesh.ops.delete(bm, geom=[f for f in list(bm.faces)[core:] if f.normal.dot(f.calc_center_median()) < -.3 and f.calc_area() > .02], context="FACES")
    if i == 1:
        for q in (-1, 1): box(bm, (q * .455, .455, q * .455), (.1, .1, .1), 1)
    fit(bm, (1, 1, 1))
    return H.obj(f"SM_Crate_{i:02}", bm, ["Wood", "Steel"], None)


def gate():
    bm = bmesh.new(); W, HH = 6.0, 2.8
    box(bm, (0, 0, 0), (W, HH, .1), 0)
    for s in (-1, 1):                                           # iki yuz
        z = s * .085
        for y in (-1.33, 1.33): box(bm, (0, y, z), (W, .14, .075), 0)
        for x in (-2.93, -1.5, 0, 1.5, 2.93): box(bm, (x, 0, z), (.14, HH - .28, .075), 0)
        for x in (-2.215, -.75, .75, 2.215):
            for y in (-.62, .62): box(bm, (x, y, s * .062), (1.18, 1.08, .025), 0)
            box(bm, (x, 0, s * .08), (1.3, .09, .055), 0)
        for x, a in ((-2.215, 1), (2.215, -1)):                 # capraz
            ang = math.degrees(math.atan2(2.4, 1.29)) * a
            box(bm, (x, 0, s * .098), (2.72, .09, .04), 0, (0, 0, ang))
        for k in range(20):                                     # tehlike seridi
            box(bm, (-2.85 + k * .3, -1.18, s * .118), (.13, .19, .008), 1, (0, 0, -35))
        box(bm, (0, -1.18, s * .107), (5.8, .17, .02), 2)
        for x in (-.75, .75):                                   # gozetleme yarigi
            box(bm, (x, .62, s * .085), (.62, .2, .05), 0); box(bm, (x, .62, s * .108), (.48, .07, .012), 2)
        for x in (-2.93, -1.5, 0, 1.5, 2.93):
            for k in range(6): box(bm, (x, -1.1 + k * .44, s * .123), (.04, .04, .012), 0)
    fit(bm, (6, 2.8, .25))
    return H.obj("SM_Gate", bm, ["Steel", "Hazard", "Dark"], None)


def street_lamp():
    bm = bmesh.new()
    box(bm, (0, .04, 0), (.42, .08, .42), 0); cyl(bm, (0, .08, 0), (0, .75, 0), .13, .1, 10); cyl(bm, (0, .75, 0), (0, 5.3, 0), .075, .05, 10)
    for x in (-.15, .15):
        for z in (-.15, .15): cyl(bm, (x, .08, z), (x, .12, z), .025, n=5)
    pts = [(0, 5.3), (.06, 5.6), (.25, 5.8), (.55, 5.89), (.95, 5.89)]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]): cyl(bm, (x0, y0, 0), (x1, y1, 0), .045, .042, 8, 0, True)
    prev = None                                                 # kobra kafa: x boyunca kesitler
    for x, w, top, bot in ((.9, .05, .05, .05), (1.05, .11, .06, .05), (1.3, .15, .07, .03), (1.52, .13, .055, .02), (1.62, .05, .02, .015)):
        y = 5.87 - (x - .9) * .08
        ring = [bm.verts.new(U(x, y + (top if math.sin(a) > 0 else bot) * math.sin(a), w * math.cos(a))) for a in [k * math.tau / 10 for k in range(10)]]
        fs = [bm.faces.new((prev[k], prev[(k + 1) % 10], ring[(k + 1) % 10], ring[k])) for k in range(10)] if prev else [bm.faces.new(ring)]
        prev = ring
    bm.faces.new(prev[::-1]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    box(bm, (1.33, 5.795, 0), (.36, .045, .2), 1)
    return H.obj("SM_StreetLamp", bm, ["Steel", "Lamp"], 40)


def flood_light():
    """Duvar ustu projektor. Orijin = direk tepesi, on = +Z; kafa (0, .5, 0) cevresinde 17.4 derece asagi bakar. Cam merkezi yerelde z = .24."""
    bm = bmesh.new(); T = 17.4; c, s = math.cos(math.radians(T)), math.sin(math.radians(T))
    def h(x, y, z): return (x, .5 + y * c - z * s, y * s + z * c)
    def hb(p, d, m=0, r=(0, 0, 0)): box(bm, h(*p), d, m, (T + r[0], r[1], r[2]))
    cyl(bm, (0, -.12, 0), (0, .03, 0), .125, .125, 14); cyl(bm, (0, .03, 0), (0, .09, 0), .08, .08, 12)      # direk bilezigi
    box(bm, (0, .1, 0), (1.12, .045, .13), 0)                                                                # U kol
    for x in (-.54, .54):
        box(bm, (x, .31, 0), (.045, .46, .13), 0); cyl(bm, (x - .05, .5, 0), (x + .05, .5, 0), .075, .075, 12, 2)
    hb((0, 0, .06), (.94, .56, .26))                                                                         # govde
    hb((0, 0, -.1), (.8, .44, .1)); hb((0, .02, -.3), (.34, .26, .14), 2)                                    # sirt + surucu kutusu
    for k in range(11): hb((-.38 + k * .076, 0, -.19), (.018, .42, .16))                                     # sogutma kanatlari
    for y in (-.265, .265): hb((0, y, .215), (.98, .05, .07), 2)                                             # cam cercevesi
    for x in (-.465, .465): hb((x, 0, .215), (.05, .5, .07), 2)
    hb((0, 0, .2), (.88, .48, .02), 1)                                                                       # cam
    for x in (-.29, 0, .29): hb((x, 0, .222), (.014, .48, .014), 2)                                          # koruma teli
    hb((0, 0, .222), (.88, .014, .014), 2)
    hb((0, .33, .36), (.98, .02, .3), 0, (-24, 0, 0))                                                        # ust siperlik
    for q in (-1, 1): hb((q * .53, 0, .35), (.02, .5, .26), 0, (0, q * 22, 0))                               # yan kapakciklar
    cyl(bm, h(.1, -.1, -.34), (.05, .06, -.05), .014, .014, 6, 2, True)                                      # kablo
    return H.obj("SM_FloodLight", bm, ["Steel", "Lamp", "Dark"], 35)


def fire_barrel():
    bm = bmesh.new(); N = 18
    ys = [0, .03, .27, .3, .33, .57, .6, .63, .87, .9]; rs = [.29, .285, .285, .3, .285, .285, .3, .285, .285, .3]
    rows = []
    for y, r in zip(ys, rs):
        row = []
        for k in range(N):
            a = k / N * math.tau; p = Vector((math.cos(a), y, math.sin(a)))
            d = max(0, fbm(p, 1.3, 4, 3)) * .09 * math.sin(max(.05, y / .9) * math.pi)
            row.append(bm.verts.new(U(p.x * (r - d), y, p.z * (r - d))))
        rows.append(row)
    for a in range(len(rows) - 1):
        for b in range(N):
            f = bm.faces.new((rows[a][b], rows[a][(b + 1) % N], rows[a + 1][(b + 1) % N], rows[a + 1][b]))
            if a == 1 and b % 3 == 0: f.material_index = 1  # hava delikleri
    inner = [bm.verts.new(U(math.cos(k / N * math.tau) * .27, .9, math.sin(k / N * math.tau) * .27)) for k in range(N)]
    deep = [bm.verts.new(U(math.cos(k / N * math.tau) * .26, .62, math.sin(k / N * math.tau) * .26)) for k in range(N)]
    for b in range(N):
        bm.faces.new((rows[-1][b], rows[-1][(b + 1) % N], inner[(b + 1) % N], inner[b]))
        bm.faces.new((inner[b], inner[(b + 1) % N], deep[(b + 1) % N], deep[b])).material_index = 1
    bm.faces.new(deep).material_index = 1; bm.faces.new(rows[0])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for x, z, a in ((.05, .06, 20), (-.08, -.04, 100)): box(bm, (x, .72, z), (.07, .5, .07), 1, (18, a, 12))
    return H.obj("SM_FireBarrel", bm, ["Rust", "Dark"], 40)


def trash_bag(i):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=9, radius=.3)
    for v in bm.verts:
        p = uni(v.co); y = p.y / .3
        k = 1 + fbm(p, 4, i) * .22 + abs(fbm(p, 9, i + 3)) * .1
        neck = max(0, y - .55) / .45
        p = Vector((p.x * k * (1 - neck * .75), (max(p.y * k, -.2) + .2) * (1 + neck * .25), p.z * k * (1 - neck * .75) * (.85 if i == 2 else 1)))
        v.co = U(*p)
    cyl(bm, (0, .5, 0), (.03, .6, .02), .03, .08, 6)
    return H.obj(f"SM_TrashBag_{i:02}", bm, ["Plastic"], 38)


# ------------------------------------------------------------------ arabalar
PAINT, GLASS, RUBBER, STEEL, DARK, RED, LAMP = range(7)
# (z, yari genislik, alt, omuz, ust, cati yari genisligi ya da None = kaput/bagaj)
CARS = {
    "Sedan": [(2.15, .64, -.27, -.02, .03, None), (2.08, .80, -.34, .07, .13, None), (1.8, .87, -.36, .14, .21, None), (1.35, .9, -.36, .19, .27, None),
              (.98, .9, -.36, .215, .305, None), (.8, .9, -.36, .225, .32, None), (.12, .9, -.36, .25, .83, .6), (-.3, .9, -.36, .26, .87, .63),
              (-.72, .9, -.36, .265, .855, .62), (-1.02, .9, -.36, .27, .79, .59), (-1.52, .9, -.36, .27, .355, None), (-1.62, .9, -.36, .265, .345, None),
              (-1.92, .87, -.35, .255, .33, None), (-2.1, .82, -.32, .2, .27, None), (-2.15, .7, -.26, .1, .14, None)],
    "Hatch": [(2.15, .62, -.26, .0, .05, None), (2.06, .8, -.34, .1, .17, None), (1.8, .87, -.36, .17, .25, None), (1.4, .9, -.36, .22, .31, None),
              (1.12, .9, -.36, .24, .34, None), (.98, .9, -.36, .25, .355, None), (.34, .9, -.36, .27, .85, .61), (-.15, .9, -.36, .28, .88, .64),
              (-.62, .9, -.36, .285, .875, .64), (-1.15, .9, -.36, .295, .85, .62), (-1.6, .89, -.36, .3, .8, .59), (-2.0, .86, -.35, .3, .4, None),
              (-2.1, .82, -.33, .2, .27, None), (-2.15, .72, -.27, .05, .1, None)],
    "Pickup": [(2.15, .74, -.26, .06, .1, None), (2.1, .84, -.3, .17, .24, None), (1.85, .89, -.32, .23, .31, None), (1.4, .9, -.32, .26, .35, None),
               (1.05, .9, -.32, .275, .37, None), (.92, .9, -.32, .28, .375, None), (.38, .9, -.32, .29, .84, .62), (.05, .9, -.32, .3, .87, .65),
               (-.35, .9, -.32, .3, .865, .65), (-.6, .9, -.32, .3, .83, .63), (-.72, .9, -.32, .3, .345, None), (-.8, .9, -.32, .3, .34, None),
               (-1.4, .9, -.32, .3, .34, None), (-1.95, .9, -.32, .3, .34, None), (-2.12, .88, -.3, .29, .33, None), (-2.15, .84, -.26, .25, .3, None)],
}
G0 = 10                                                          # gecici cam bolgesi yuvalari


def section(w, yb, sh, top, wr):
    base = [(0, yb), (w * .55, yb), (w * .88, yb + .015), (w * .975, yb + .1), (w, (yb + sh) * .5 + .04), (w * .985, sh - .05), (w * .93, sh)]
    if wr is None:
        h = top - sh
        return base + [(w * .84, sh + h * .45), (w * .66, sh + h * .8), (w * .36, sh + h * .96), (0, top)]
    return base + [(w * .86, sh + .03), (wr, top - .065), (wr * .72, top - .012), (0, top)]


def car(name, seed):
    st = CARS[name]; bm = bmesh.new(); cr = bm.edges.layers.float.new("crease_edge")
    rings = []
    for z, w, yb, sh, top, wr in st:
        s = section(w, yb, sh, top, wr); n = len(s)
        ring = [bm.verts.new(U(x, y, z)) for x, y in s] + [bm.verts.new(U(-x, y, z)) for x, y in reversed(s[1:-1])]
        rings.append(ring)
    m = len(rings[0]); top_i = n - 1                             # halka: 0 alt orta .. n-1 ust orta .. geri
    cab = [i for i, s in enumerate(st) if s[5]]; c0, c1 = cab[0], cab[-1]
    split = c0 + 1 if name != "Sedan" else c0 + 1
    for a in range(len(rings) - 1):
        for b in range(m):
            f = bm.faces.new((rings[a][b], rings[a][(b + 1) % m], rings[a + 1][(b + 1) % m], rings[a + 1][b]))
            hb = b if b < top_i else m - 1 - b                   # yarim kesit indeksi (kenar b..b+1)
            if a == c0 - 1 and hb >= 8: f.material_index = G0            # on cam
            elif a == c1 and hb >= 8: f.material_index = G0 + 1          # arka cam
            elif c0 <= a < c1 and hb == 7:
                rear = a > split
                f.material_index = G0 + 2 + (1 if rear else 0) + (2 if b >= top_i else 0)
    bm.faces.new(rings[0]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    def crease(v1, v2, k):
        e = bm.edges.get((v1, v2))
        if e: e[cr] = k
    for a in range(len(rings)):
        for j in range(m):                                       # kesit yonu: on cam dibi, cati onu/arkasi
            hb = j if j < top_i else m - 1 - j
            if a in (c0 - 1, c0, c1, c1 + 1) and hb >= 7: crease(rings[a][j], rings[a][(j + 1) % m], .75)
            if a in (0, len(rings) - 1): crease(rings[a][j], rings[a][(j + 1) % m], .45)
        if a < len(rings) - 1:
            for j, k in ((6, .55), (3, .35), (7, .6 if c0 - 1 <= a <= c1 else .2), (8, .55 if c0 - 1 <= a <= c1 else .1)):
                for q in (j, m - j): crease(rings[a][q], rings[a + 1][q], k)
    me = bpy.data.meshes.new("body"); bm.to_mesh(me); bm.free()
    tmp = [bpy.data.materials.get(f"tmp{i}") or bpy.data.materials.new(f"tmp{i}") for i in range(20)]   # boolean yuva numarasini adla korur
    for t in tmp: me.materials.append(t)
    o = bpy.data.objects.new("body", me); bpy.context.scene.collection.objects.link(o)
    o.modifiers.new("s", "SUBSURF").levels = 1
    # tekerlek yuvalari
    cb = bmesh.new()
    for z in (1.4, -1.4):
        for s in (-1, 1): cyl(cb, (s * .56, -.27, z), (s * 1.2, -.27, z), .405, n=22, mat=DARK)
    if name == "Pickup": box(cb, (0, .45, -1.43), (1.46, .98, 1.16), DARK)       # kasa boslugu
    cm = bpy.data.meshes.new("cut"); cb.to_mesh(cm); cb.free()
    for t in tmp: cm.materials.append(t)
    co = bpy.data.objects.new("cut", cm); bpy.context.scene.collection.objects.link(co)
    bo = o.modifiers.new("b", "BOOLEAN"); bo.operation = "DIFFERENCE"; bo.object = co; bo.solver = "EXACT"
    dg = bpy.context.evaluated_depsgraph_get(); ev = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    bm = bmesh.new(); bm.from_mesh(ev); names = [int(q.name[3:]) for q in ev.materials]
    for f in bm.faces: f.material_index = names[f.material_index]
    bpy.data.objects.remove(o); bpy.data.objects.remove(co)
    r = random.Random(seed)
    # gocukler: genel dalga + on kosede ezilme
    side = r.choice((-1, 1)); bm.normal_update(); mv = []
    for v in bm.verts:
        p = uni(v.co); k = fbm(p, 1.1, seed, 3) * .035 + min(0, fbm(p, 2.6, seed + 4, 3) + .12) * .07
        d = v.normal * k
        hit = max(0, 1 - (Vector((p.x - side * .75, (p.y) * .7, p.z - 2.05))).length / .95)
        d += U(-side * .07, -.04, -.22) * hit * (1 + fbm(p, 2.2, seed, 2) * .5)
        if p.y > .4: d *= .45
        mv.append((v, d))
    for v, d in mv: v.co += d
    # camlar: cerceve (inset) + kirik/eksik camlar
    glass = {}
    for f in bm.faces:
        if f.material_index >= G0: glass.setdefault(f.material_index - G0, []).append(f)
    gone = {"Sedan": (0, 3), "Hatch": (1, 4), "Pickup": (2,)}[name]
    for g, fs in glass.items():
        for f in fs: f.material_index = PAINT
        bmesh.ops.inset_region(bm, faces=fs, thickness=.038, depth=-.014, use_even_offset=False)
        for f in fs: f.material_index = DARK if g in gone else GLASS
        if g in gone:
            bmesh.ops.inset_region(bm, faces=fs, thickness=.012, depth=-.05, use_even_offset=False)
            for f in r.sample(fs, max(1, len(fs) // 6)): f.material_index = GLASS   # cercevede kalan kirik parca
    tree = BVHTree.FromBMesh(bm)
    cowl = st[c0 - 1][0]
    if name == "Hatch":                                          # acik kaput
        hood = [f for f in bm.faces if f.normal.z > .6 and cowl - .02 < uni(f.calc_center_median()).z < 2.0 and abs(uni(f.calc_center_median()).x) < .74 and f.material_index == PAINT]
        dup = bmesh.ops.duplicate(bm, geom=hood); nv = [g for g in dup["geom"] if isinstance(g, bmesh.types.BMVert)]; nf = [g for g in dup["geom"] if isinstance(g, bmesh.types.BMFace)]
        ang = math.radians(52); hy = .36
        for v in nv:
            p = uni(v.co); y, z = p.y - hy, p.z - cowl
            v.co = U(p.x, hy + y * math.cos(ang) + z * math.sin(ang), cowl + z * math.cos(ang) - y * math.sin(ang))
        back = bmesh.ops.duplicate(bm, geom=nf); bf = [g for g in back["geom"] if isinstance(g, bmesh.types.BMFace)]
        for g in back["geom"]:
            if isinstance(g, bmesh.types.BMVert): g.co += U(0, -.012, .014)
        bmesh.ops.reverse_faces(bm, faces=bf)
        for f in bf: f.material_index = DARK
        bmesh.ops.inset_region(bm, faces=hood, thickness=.03, depth=0, use_even_offset=False); bmesh.ops.inset_region(bm, faces=hood, thickness=.01, depth=-.16, use_even_offset=False)
        for f in hood: f.material_index = DARK
        box(bm, (0, .14, 1.5), (.62, .2, .5), STEEL); box(bm, (.02, .25, 1.5), (.3, .06, .4), DARK); box(bm, (-.5, .13, 1.35), (.22, .2, .3), DARK)
        cyl(bm, (.45, .1, 1.7), (.45, .24, 1.7), .1, n=8, mat=STEEL); cyl(bm, (.62, .3, 1.75), (.6, .84, 1.42), .008, n=4, mat=STEEL)
    # yuzeye yapisan ince cizgi (kapi arasi, kaput arasi) ve parcalar
    def hit(axis, a, b, s=1):
        if axis == "side": q = tree.ray_cast(U(s * 2, a, b), U(-s, 0, 0))
        elif axis == "top": q = tree.ray_cast(U(a, 2, b), U(0, -1, 0))
        else: q = tree.ray_cast(U(a, b, s * 3.2), U(0, 0, -s))
        return (q[0], q[1]) if q[0] is not None else None
    def strip(axis, pts, w=.014, mat=DARK, s=1, off=.004, step=.12):
        P = []
        for (a0, b0), (a1, b1) in zip(pts, pts[1:]):
            k = max(1, round(math.hypot(a1 - a0, b1 - b0) / step))
            P += [(a0 + (a1 - a0) * t / k, b0 + (b1 - b0) * t / k) for t in range(k)]
        P.append(pts[-1]); prev = None
        hs = [hit(axis, a, b, s) for a, b in P]
        for i, h in enumerate(hs):
            if h is None: prev = None; continue
            j = i + 1 if i + 1 < len(hs) and hs[i + 1] else i - 1
            if j < 0 or hs[j] is None: prev = None; continue
            t = (hs[j][0] - h[0]) * (1 if j > i else -1)
            if t.length < 1e-6: continue
            sd = t.normalized().cross(h[1]).normalized() * w / 2; c = h[0] + h[1] * off
            cur = (bm.verts.new(c - sd), bm.verts.new(c + sd))
            if prev:
                f = bm.faces.new((prev[0], prev[1], cur[1], cur[0])); f.material_index = mat; f.normal_update()
                if f.normal.dot(h[1]) < 0: f.normal_flip()
            prev = cur
    def decal(axis, pts4, mat, s=1, off=.012, nu=4, nv=2):       # yuzeye oturan dortgen yama (far, stop, izgara)
        g = []
        for i in range(nu + 1):
            col = []
            for j in range(nv + 1):
                u, v = i / nu, j / nv
                a, b = [(pts4[0][k] * (1 - u) + pts4[1][k] * u) * (1 - v) + (pts4[3][k] * (1 - u) + pts4[2][k] * u) * v for k in (0, 1)]
                h = hit(axis, a, b, s)
                if h is None: return
                edge = i in (0, nu) or j in (0, nv)
                col.append(bm.verts.new(h[0] + h[1] * (0.001 if edge else off)))
            g.append(col)
        for i in range(nu):
            for j in range(nv):
                f = bm.faces.new((g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1])); f.material_index = mat; f.normal_update()
                h = hit(axis, *pts4[0], s)
                if f.normal.dot(h[1]) < 0: f.normal_flip()
    belt = st[c0][3]
    zf, zr = cowl - .12, st[c1][0] + (.1 if name == "Sedan" else .35 if name == "Hatch" else .05)
    zm = st[split + 1][0] + .02 if name != "Pickup" else None
    for s in (-1, 1):
        strip("side", [(belt - .03, zf), (-.22, zf + .02), (-.27, zf - .1), (-.27, zr + .22 if zm else zr), (-.1, zr), (belt - .03, zr)], s=s)
        if zm: strip("side", [(belt - .02, zm), (-.27, zm)], s=s)
        for z in ([zm + .12, zr + .14] if zm else [zr + .14]):
            h = hit("side", belt - .1, z, s)
            if h: q = uni(h[0]); box(bm, (q.x + s * .012, q.y, q.z), (.03, .028, .15), DARK)
        strip("side", [(-.1, 1.0), (-.12, -1.0)], w=.035, s=s, off=.012)       # yan cita
        strip("side", [(-.3, .96), (-.3, -.96)], w=.07, s=s, off=.006)
        if not (name == "Sedan" and s < 0):                       # ayna (biri kopuk)
            z = st[c0][0] + .3; h = hit("side", belt - .01, z, s)
            if h:
                q = uni(h[0]).x
                box(bm, (q - s * .01, belt + .035, z), (.12, .03, .04), DARK); box(bm, (q + s * .055, belt + .075, z), (.16, .11, .07), PAINT)
                box(bm, (q + s * .055, belt + .075, z - .037), (.14, .085, .006), GLASS)
    if name != "Hatch": strip("top", [(-.7, 2.0), (-.74, cowl + .06), (0, cowl + .03), (.74, cowl + .06), (.7, 2.0)])
    if name == "Sedan": strip("top", [(-.7, -2.05), (-.72, -1.6), (.72, -1.6), (.7, -2.05)])
    # on: izgara, farlar, tampon, plaka
    y0 = st[1][3] - .1
    decal("front", [(-.4, y0 - .1), (.4, y0 - .1), (.43, y0 + .06), (-.43, y0 + .06)], DARK, off=.006)
    for k in range(3): strip("front", [(-.39, y0 - .065 + k * .042), (.39, y0 - .065 + k * .042)], w=.012, mat=STEEL, off=.014)
    for s in (-1, 1):
        decal("front", [(s * .48, y0 - .06), (s * .76, y0 - .03), (s * .75, y0 + .08), (s * .48, y0 + .07)], DARK if s == side else LAMP, off=.018)
        decal("front", [(s * .56, st[-2][3] - .22), (s * .76, st[-2][3] - .22), (s * .75, st[-2][3] - .03), (s * .56, st[-2][3] - .05)], RED, s=-1, off=.016)
    def bumper(z, sg, tilt):
        prev = None; n = 8
        for k in range(n + 1):
            x = -.86 + 1.72 * k / n; zz = z - sg * .2 * abs(x / .86) ** 3.5; yy = -.21 + tilt * x + fbm((x, 0, sg), 2, seed) * .02
            cur = [bm.verts.new(U(x, yy + dy, zz + sg * dz)) for dy, dz in ((-.075, -.06), (-.06, .035), (.045, .035), (.07, -.06))]
            for f in ([bm.faces.new((prev[q], prev[(q + 1) % 4], cur[(q + 1) % 4], cur[q])) for q in range(4)] if prev else [bm.faces.new(cur)]): f.material_index = DARK if name != "Pickup" else STEEL
            prev = cur
        bm.faces.new(prev).material_index = DARK
    bumper(2.15, 1, side * -.07); bumper(-2.15, -1, 0)
    box(bm, (0, -.2, 2.2), (.36, .09, .01), LAMP if name == "Pickup" else STEEL, (0, 0, side * -4)); box(bm, (0, -.02, -2.2 + .04), (.36, .09, .02), STEEL)
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if False])
    # tekerlekler
    flat = (r.choice((-1, 1)), 1.4)
    for z in (1.4, -1.4):
        for s in (-1, 1):
            isflat = (s, z) == flat; yaw = side * 16 if z > 0 else 0; cx, cy = s * .8, -.27 - (.045 if isflat else 0); N = 18
            ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw)); rows = []
            def P(t, rad, a):                                    # t: eksen boyunca (dis +)
                y, zz = rad * math.sin(a), rad * math.cos(a)
                if isflat and y < -.22: t *= 1.35; y = max(y, -.285)
                x = s * t; return U(cx + x * ca + zz * sa, cy + y, z - x * sa + zz * ca)
            prof = [(-.1, .2, RUBBER), (-.1, .3, RUBBER), (-.06, .33, RUBBER), (.06, .33, RUBBER), (.1, .3, RUBBER), (.1, .215, RUBBER), (.075, .2, STEEL), (.05, .185, STEEL), (.055, .05, STEEL)]
            for t, rad, _ in prof: rows.append([bm.verts.new(P(t, rad, k * math.tau / N)) for k in range(N)])
            fs = []
            for a in range(len(rows) - 1):
                for b in range(N):
                    f = bm.faces.new((rows[a][b], rows[a][(b + 1) % N], rows[a + 1][(b + 1) % N], rows[a + 1][b])); fs.append(f)
                    f.material_index = DARK if a == 7 and b % 4 == 0 else prof[a + 1][2] if a > 4 else RUBBER
            for ring, mt in ((rows[0], DARK), (rows[-1], DARK)): f = bm.faces.new(ring); f.material_index = mt; fs.append(f)
            bmesh.ops.recalc_face_normals(bm, faces=fs)
    # yalniz govde kutusunu olculere oturt: x ekseni 1.8 (aynalar haric), zemin -0.6
    return H.obj("SM_Car_" + name, bm, ["Paint", "Glass", "Rubber", "Steel", "Dark", "LightRed", "Lamp"], 38)


# ------------------------------------------------------------------ kamyon
def truck():
    OL, GL, RU, ST, CA, LA, DK = range(7); bm = bmesh.new()
    for x in (-.45, .45): box(bm, (x, .92, -.05), (.14, .24, 7.35), ST)
    for z in (-3.6, -1.5, .6, 3.55): box(bm, (0, .92, z), (.9, .16, .12), ST)
    for z in (2.6, -.4, -2.6): cyl(bm, (-1, .55, z), (1, .55, z), .08, n=8, mat=ST); cyl(bm, (0, .55, z - .16), (0, .55, z + .16), .2, n=10, mat=ST)
    # kabin: yan profil (z, y) genislige ekstruzyon; on cam egik, burun kisa
    prof = [(1.62, 1.12), (1.62, 2.68), (1.8, 2.76), (2.75, 2.74), (2.9, 2.68), (3.18, 1.98), (3.62, 1.86), (3.7, 1.75), (3.7, 1.12)]
    xs = [-1.17, -1.1, 1.1, 1.17]; ring = []
    for i, x in enumerate(xs):
        k = .965 if i in (0, 3) else 1
        ring.append([bm.verts.new(U(x, 1.12 + (y - 1.12) * k, 2.6 + (z - 2.6) * k)) for z, y in prof])
    fs = []; n = len(prof)
    for a in range(3):
        for b in range(n): f = bm.faces.new((ring[a][b], ring[a][(b + 1) % n], ring[a + 1][(b + 1) % n], ring[a + 1][b])); fs.append(f)
    for q in (ring[0], ring[-1]): fs.append(bm.faces.new(q))
    bmesh.ops.recalc_face_normals(bm, faces=fs); bm.normal_update()
    ws = [f for f in fs if .35 < f.normal.dot(U(0, 0, 1)) < .98 and uni(f.calc_center_median()).y > 2.2 and f.calc_area() > .5]
    if ws:
        bmesh.ops.inset_region(bm, faces=ws, thickness=.09, depth=-.02)
        for f in ws: f.material_index = GL
    box(bm, (0, 2.32, 3.06), (.05, .8, .05), OL, (-22, 0, 0))
    for s in (-1, 1):
        box(bm, (s * 1.17, 2.3, 2.3), (.03, .55, .85), GL); box(bm, (s * 1.175, 1.62, 2.3), (.03, .7, 1.0), OL); box(bm, (s * 1.2, 1.82, 1.95), (.04, .04, .16), DK)
        for y, h in ((2.6, .05), (2.0, .05)): box(bm, (s * 1.185, y, 2.3), (.04, h, .95), OL)
        for z in (1.84, 2.76): box(bm, (s * 1.185, 2.3, z), (.04, .6, .06), OL)
        box(bm, (s * 1.02, 1.2, 2.6), (.36, .1, 1.45), OL); box(bm, (s * 1.02, 1.02, 3.36), (.36, .4, .1), OL, (-20, 0, 0)); box(bm, (s * 1.02, 1.0, 1.84), (.36, .42, .1), OL, (20, 0, 0))
        box(bm, (s * 1.0, .72, 1.6), (.34, .05, .3), ST); box(bm, (s * 1.36, 2.35, 3.0), (.16, .34, .05), DK); cyl(bm, (s * 1.14, 2.55, 2.95), (s * 1.34, 2.5, 3.0), .015, n=5, mat=DK)
        cyl(bm, (s * .82, 1.42, 3.68), (s * .82, 1.42, 3.76), .15, n=12, mat=DK); cyl(bm, (s * .82, 1.42, 3.7), (s * .82, 1.42, 3.775), .115, n=12, mat=LA)
        cyl(bm, (s * .8, .88, .15), (s * .8, .88, 1.2), .27, n=12, mat=ST)
        box(bm, (s * .95, 1.0, -3.72), (.18, .12, .05), LA if s > 0 else DK)
        box(bm, (s * .8, .8, -3.45), (.5, .5, .03), RU)
    for k in range(9): box(bm, (-.5 + k * .125, 1.42, 3.72), (.045, .52, .04), DK)
    box(bm, (0, 1.42, 3.705), (1.16, .6, .02), ST); box(bm, (0, .95, 3.76), (2.3, .26, .14), ST); box(bm, (0, 1.9, 3.25), (1.5, .03, .6), OL, (15, 0, 0))
    cyl(bm, (-.7, 1.7, 1.5), (-.7, 3.0, 1.5), .06, n=8, mat=ST)
    for x in (-.5, .5): box(bm, (x, .92, 3.85), (.06, .12, .1), DK)
    # kasa
    box(bm, (0, 1.17, -1.2), (2.5, .12, 4.8), ST)
    for s in (-1, 1):
        for k in range(3): box(bm, (s * 1.22, 1.38 + k * .3, -1.2), (.05, .26, 4.76), OL)
        for z in (-3.5, -2.35, -1.2, -.05, 1.1): box(bm, (s * 1.25, 1.72, z), (.05, 1.08, .09), OL)
        cyl(bm, (s * .95, 1.0, -3.0), (s * 1.12, 1.0, .2), .02, n=5, mat=ST)
    for z in (-3.58, 1.18):
        for k in range(3): box(bm, (0, 1.38 + k * .3, z), (2.46, .26, .05), OL)
    box(bm, (0, 1.72, -3.62), (.08, 1.05, .04), OL)
    # branda: kaburgalar arasi sarkan kemer (gurultulu)
    NZ, NA = 21, 14; g = []
    for i in range(NZ):
        z = -3.6 + 4.8 * i / (NZ - 1); rib = abs(math.cos(i / (NZ - 1) * math.pi * 4)); row = []
        for j in range(NA + 1):
            a = math.pi * j / NA; x = math.cos(a); y = math.sin(a)
            X = math.copysign(abs(x) ** .55, x) * 1.27; Y = 2.12 + 1.18 * abs(y) ** .6
            sag = (1 - rib) * .055 + fbm((X, Y, z), 1.4, 3, 4) * .035
            row.append(bm.verts.new(U(X * (1 - sag * .6), Y - sag * (.4 + abs(y)), z)))
        g.append(row)
    fs = [bm.faces.new((g[i][j], g[i][j + 1], g[i + 1][j + 1], g[i + 1][j])) for i in range(NZ - 1) for j in range(NA)]
    fs += [bm.faces.new(g[0]), bm.faces.new(g[-1])]
    for f in fs: f.material_index = CA
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    bm.faces.ensure_lookup_table(); bk = fs[-2]
    bmesh.ops.inset_region(bm, faces=[bk], thickness=.22, depth=0); bmesh.ops.inset_region(bm, faces=[bk], thickness=.01, depth=-.3); bk.material_index = DK
    for z in (2.6, -.4, -2.6):
        for s in (-1, 1):
            N = 18; rows = []
            prof = [(-.17, .3), (-.17, .5), (-.12, .55), (.12, .55), (.17, .5), (.17, .32), (.1, .28), (.02, .25), (.06, .12), (.12, .1)]
            for t, rad in prof: rows.append([bm.verts.new(U(s * (1.08 + t), .55 + rad * math.sin(k * math.tau / N), z + rad * math.cos(k * math.tau / N))) for k in range(N)])
            fs = []
            for a in range(len(rows) - 1):
                for b in range(N):
                    f = bm.faces.new((rows[a][b], rows[a][(b + 1) % N], rows[a + 1][(b + 1) % N], rows[a + 1][b])); f.material_index = RU if a < 5 else OL; fs.append(f)
            for q in (rows[0], rows[-1]): f = bm.faces.new(q); f.material_index = ST; fs.append(f)
            bmesh.ops.recalc_face_normals(bm, faces=fs)
            for k in range(12):                                   # lastik disleri
                a = k * math.tau / 12; box(bm, (s * 1.08, .55 + .545 * math.sin(a), z + .545 * math.cos(a)), (.3, .035, .1), RU, (-math.degrees(a) + 90, 0, 0))
    return H.obj("SM_MilitaryTruck", bm, ["Olive", "Glass", "Rubber", "Steel", "Canvas", "Lamp", "Dark"], 38)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    pv = args[args.index("--preview") + 1] if "--preview" in args else None
    pick = [a for a in args if not a.startswith("--") and a != pv]
    jobs = [(f"SM_Rubble_{i:02}", lambda i=i: rubble(i)) for i in range(1, 7)]
    jobs += [(f"SM_Sandbag_{i:02}", lambda i=i: sandbag(i)) for i in range(1, 4)] + [(f"SM_Jersey_{i:02}", lambda i=i: jersey(i)) for i in range(1, 4)]
    jobs += [("SM_Car_Sedan", lambda: car("Sedan", 3)), ("SM_Car_Hatch", lambda: car("Hatch", 8)), ("SM_Car_Pickup", lambda: car("Pickup", 14)), ("SM_MilitaryTruck", truck)]
    jobs += [(f"SM_Crate_{i:02}", lambda i=i: crate(i)) for i in (1, 2)] + [("SM_Merlon", lambda: merlon("SM_Merlon", 1, 1)), ("SM_MerlonDouble", lambda: merlon("SM_MerlonDouble", 2, 2))]
    jobs += [("SM_ParapetCap", parapet_cap), ("SM_Gate", gate), ("SM_StreetLamp", street_lamp), ("SM_FloodLight", flood_light), ("SM_FireBarrel", fire_barrel)] + [(f"SM_TrashBag_{i:02}", lambda i=i: trash_bag(i)) for i in (1, 2)]
    H.reset(); objs = []
    for n, fn in jobs:
        if pick and not any(p in n for p in pick): continue
        o = fn(); H.export(o, "Props"); P = [uni(v.co) for v in o.data.vertices]
        print("  sinir", n, [(round(min(p[i] for p in P), 3), round(max(p[i] for p in P), 3)) for i in range(3)], flush=True)
        objs.append(o)
    if pv: H.preview(objs, pv, cols=min(4, max(2, math.ceil(math.sqrt(len(objs))))), gap=1.12)


main()
