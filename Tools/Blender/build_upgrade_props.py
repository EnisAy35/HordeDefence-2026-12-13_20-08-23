"""HordeDefence - bina yukseltme parcalari (Baraka / Sivil Merkez / Teknoloji Merkezi): sarkan afis, radar, bacali cati parcalari, afis dokulari.
  blender -b -P Tools/Blender/build_upgrade_props.py -- --export <klasor> --preview <klasor> [--from <fbx klasoru>]
Unity uzayi, metre: on yuz -Z, cati parcalari y=0'a oturur, afisin merkezi ust ortasidir (asagi y=-7).
--from: onizleme bu betigin urettigi yerine verilen klasordeki FBX'lerle yapilir (once/sonra karsilastirmasi).
"""
import sys, os, math, random, zlib, struct
from contextlib import contextmanager
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh, numpy as np, hd_env as H
from hd_env import U, fbm
from mathutils import Vector, Matrix

V = Vector
NEW = {"Banner": (.5, .5, .5), "PaintPale": (.52, .52, .48), "ClothBlue": (.13, .24, .36), "ClothCream": (.60, .54, .42), "Facade_Dark": (.2, .185, .18)}
MOUNT = (0, 4.6, 0)                                                # SM_Up_RadarDish buraya oturur
SMOKE = (0, 2.4, 0)
SEATS = [((-.95, .46, .72), "-Z"), ((-.15, .46, .72), "-Z"), ((-.75, .46, -.82), "+Z"), ((.05, .46, -.82), "+Z"), ((1.28, .44, -.1), "-X")]
STAND = ((0, 0, -.08), "-Z")
LIGHT = ((0, .80, -.20), "-Z, 32 derece asagi")


# ------------------------------------------------------------------ yardimcilar
FR = [Matrix.Identity(4)]


def rotm(rot):
    rx, ry, rz = (math.radians(a) for a in rot); cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return Matrix(((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))) @ Matrix(((1, 0, 0), (0, cx, -sx), (0, sx, cx))) @ Matrix(((cz, -sz, 0), (sz, cz, 0), (0, 0, 1)))


@contextmanager
def at(c=(0, 0, 0), rot=(0, 0, 0)):
    """Yerel cerceve: icindeki tum parcalar c'ye tasinir ve (x, y, z) derece doner (Unity uzayi)."""
    FR.append(FR[-1] @ Matrix.Translation(c) @ rotm(rot).to_4x4())
    try: yield
    finally: FR.pop()


def T(p): return FR[-1] @ V(p)
def W(p): return U(*T(p))


def mb(name, bm, slots, smooth=50, weighted=True):
    """Objeyi kurar; pahli kenarlar duz yuzleri bozmadan parlasin diye alan agirlikli normal yazar."""
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")      # Unity kendini kesen / dejenere cokgeni atiyor
    bad = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad: print("DEJENERE silindi", name, len(bad)); bmesh.ops.delete(bm, geom=bad, context="FACES")
    o = H.obj(name, bm, slots, smooth)
    if weighted:
        m = o.modifiers.new("wn", "WEIGHTED_NORMAL"); m.keep_sharp = True; m.weight = 60
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); old = o.data; o.data = me; bpy.data.meshes.remove(old); me.name = name
    return o


def bx(bm, c, s, mat=0, rot=(0, 0, 0), b=.008, warp=0., r=None):
    """Pahli kutu (44 ucgen; uzun cubukta yalniz boy kenarlari pahli: 28; b=0: 12). warp: koseler rastgele bu kadar oynar (el isi tahta)."""
    M = rotm(rot); h = [x / 2 for x in s]; b = min(b, .42 * min(h) * 2); k = {}
    J = {q: V([r.uniform(-warp, warp) for _ in range(3)]) if warp and r else V((0, 0, 0)) for q in [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]}
    P = lambda p: W(V(c) + M @ p); cc = P(V((0, 0, 0)))
    a = max(range(3), key=lambda i: s[i]); e, d = (a + 1) % 3, (a + 2) % 3
    if b > 0 and s[a] > 2.6 * max(s[e], s[d]):
        def end(sa):
            out = []
            for se, sd, first in ((-1, -1, d), (1, -1, e), (1, 1, d), (-1, 1, e)):                      # kose basina iki nokta, cevre sirasiyla
                q = [0, 0, 0]; q[a], q[e], q[d] = sa, se, sd; o = []
                for t in (e, d): v = [0, 0, 0]; v[a] = sa * h[a]; v[e], v[d] = se * (h[e] - (b if t == d else 0)), sd * (h[d] - (b if t == e else 0)); o.append(bm.verts.new(P(V(v) + J[tuple(q)])))
                out += o if first == d else o[::-1]
            return out
        A, B = end(-1), end(1)
        for vs in [A, B] + [[A[i], A[(i + 1) % 8], B[(i + 1) % 8], B[i]] for i in range(8)]:
            f = bm.faces.new(vs); f.material_index = mat; f.normal_update()
            if f.normal.dot(f.calc_center_median() - cc) < 0: f.normal_flip()
        return
    if b <= 0:
        for q in J: k[q] = bm.verts.new(P(V([q[i] * h[i] for i in range(3)]) + J[q]))
        g = lambda a, q: k[q]
    else:
        for q in J:
            for a in range(3): k[a, q] = bm.verts.new(P(V([q[i] * (h[i] if i == a else h[i] - b) for i in range(3)]) + J[q]))
        g = lambda a, q: k[a, q]
    def face(vs):
        f = bm.faces.new(vs); f.material_index = mat; f.normal_update()
        if f.normal.dot(f.calc_center_median() - cc) < 0: f.normal_flip()
    def q3(a, sa, e, se, d, sd): q = [0, 0, 0]; q[a], q[e], q[d] = sa, se, sd; return tuple(q)
    for a in range(3):
        e, d = (a + 1) % 3, (a + 2) % 3
        for sa in (-1, 1):
            face([g(a, q3(a, sa, e, x, d, y)) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            if b > 0:
                for se in (-1, 1): p, q = q3(a, sa, e, se, d, -1), q3(a, sa, e, se, d, 1); face([g(a, p), g(a, q), g(e, q), g(e, p)])
    if b > 0:
        for q in J: face([g(0, q), g(1, q), g(2, q)])


def cy(bm, a, b, ra, rb=None, n=10, mat=0, caps=True): return H.cyl(bm, tuple(T(a)), tuple(T(b)), ra, rb, n, mat, caps)


def drum(bm, a, b, r, n=16, mat=0, bev=.01):
    """Kenari pahli silindir."""
    a, b = V(a), V(b); d = (b - a).normalized() * bev; lathe(bm, a, b, [(r - bev, 0), (r, bev), (r, (b - a).length - bev), (r - bev, (b - a).length)], n, mat)


def lathe(bm, a, b, prof, n=16, mat=0, cap=True):
    """a'dan b yonune donel govde; prof: (yaricap, a'dan mesafe) listesi. mat: sayi ya da dilim -> yuva."""
    A, B = W(a), W(b); d = (B - A).normalized(); t = d.orthogonal().normalized(); w = d.cross(t)
    R = [[bm.verts.new(A + d * h + (t * math.cos(k * math.tau / n) + w * math.sin(k * math.tau / n)) * r) for k in range(n)] for r, h in prof]
    m = mat if callable(mat) else (lambda i: mat); fs = []
    for i in range(len(R) - 1):
        for k in range(n): f = bm.faces.new((R[i][k], R[i][(k + 1) % n], R[i + 1][(k + 1) % n], R[i + 1][k])); f.material_index = m(i); fs.append(f)
    if cap: f = bm.faces.new(R[0][::-1]); f.material_index = m(0); f = bm.faces.new(R[-1]); f.material_index = m(len(R) - 2)


def rope(bm, pts, r, n=5, mat=0, caps=True):
    """Noktalar boyunca kesintisiz boru / halat; r sayi ya da liste."""
    p = [W(q) for q in pts]; N = len(p); r = r if isinstance(r, (list, tuple)) else [r] * N; R = []; u = None
    for i in range(N):
        d = (p[min(N - 1, i + 1)] - p[max(0, i - 1)]).normalized(); u = d.orthogonal().normalized() if u is None else (u - d * u.dot(d)).normalized(); w = d.cross(u)
        R.append([bm.verts.new(p[i] + (u * math.cos(k * math.tau / n) + w * math.sin(k * math.tau / n)) * r[i]) for k in range(n)])
    for i in range(N - 1):
        for k in range(n): bm.faces.new((R[i][k], R[i][(k + 1) % n], R[i + 1][(k + 1) % n], R[i + 1][k])).material_index = mat
    if caps: bm.faces.new(R[0][::-1]).material_index = mat; bm.faces.new(R[-1]).material_index = mat


def sag(a, b, d, k=6): return [tuple(V(a).lerp(V(b), i / k) - V((0, 4 * d * (i / k) * (1 - i / k), 0))) for i in range(k + 1)]
def smooth(pts, k=3):
    """Catmull-Rom ile yumusatilmis nokta dizisi."""
    p = [V(q) for q in pts]; p = [p[0] * 2 - p[1]] + p + [p[-1] * 2 - p[-2]]; out = []
    for i in range(1, len(p) - 2):
        for j in range(k): t = j / k; out.append(.5 * (2 * p[i] + (p[i + 1] - p[i - 1]) * t + (2 * p[i - 1] - 5 * p[i] + 4 * p[i + 1] - p[i + 2]) * t * t + (3 * p[i] - p[i - 1] - 3 * p[i + 1] + p[i + 2]) * t ** 3))
    return [tuple(q) for q in out + [p[-2]]]
def strut(bm, a, b, w=.05, mat=0): cy(bm, a, b, w * .7, n=4, mat=mat)
def ring(bm, c, r, w, axis="y", n=14, m=4, mat=0, arc=(0, 1)):
    e, f = {"y": ((1, 0, 0), (0, 0, 1)), "z": ((1, 0, 0), (0, 1, 0)), "x": ((0, 0, 1), (0, 1, 0))}[axis]
    rope(bm, [tuple(V(c) + (V(e) * math.cos(t) + V(f) * math.sin(t)) * r) for t in [math.tau * (arc[0] + (arc[1] - arc[0]) * k / n) for k in range(n + 1)]], w, m, mat, caps=arc != (0, 1))


def sheet(bm, P, nu, nv, face, mat=0, two=True, th=.014, skip=None, uv=False, rim=False):
    """P(u, v) -> yerel nokta olan izgara yuzey. face: on yuzun baktigi yon. two: arka yuz ayri kabuk; rim: iki kabugun kenari kapanir (kalin kumas)."""
    g = [[bm.verts.new(W(P(i / nu, j / nv))) for j in range(nv + 1)] for i in range(nu + 1)]; fs = []; f0 = W(face) - W((0, 0, 0)); lay = bm.loops.layers.uv.verify() if uv else None
    mu, mv = max(0, nu // 2 - 1), max(0, nv // 2 - 1); a = g[mu][mv].co; flip = (g[mu + 1][mv].co - a).cross(g[mu][mv + 1].co - a).dot(f0) < 0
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
        if rim:
            for f in fs:
                for l in f.loops:
                    if len(l.edge.link_faces) == 1: a, b = l.vert, l.link_loop_next.vert; bm.faces.new((b, a, new[a], new[b])).material_index = f.material_index
        for f in fs: bm.faces.new([new[v] for v in reversed(f.verts)]).material_index = f.material_index
    for row in g:
        for v in row:
            if not v.link_faces: bm.verts.remove(v)


def reflector(bm, a, b, depth, G, rings=6, seg=32, mat=0, rim=.02, rmat=0):
    """Canak: yerel -Z'ye acik paraboloit; G yerel noktayi ust cerceveye tasir."""
    def layer(dz, front):
        c = bm.verts.new(W(G((0, 0, dz)))); R = [[bm.verts.new(W(G((a * r / rings * math.cos(t * math.tau / seg), b * r / rings * math.sin(t * math.tau / seg), dz - depth * (r / rings) ** 2)))) for t in range(seg)] for r in range(1, rings + 1)]
        fs = [(c, R[0][t], R[0][(t + 1) % seg]) for t in range(seg)] + [(R[r][t], R[r + 1][t], R[r + 1][(t + 1) % seg], R[r][(t + 1) % seg]) for r in range(rings - 1) for t in range(seg)]
        d = (W(G((0, 0, -1))) - W(G((0, 0, 0)))) * (1 if front else -1)
        for q in fs:
            f = bm.faces.new(q); f.material_index = mat; f.normal_update()
            if f.normal.dot(d) < 0: f.normal_flip()
    layer(0, True); layer(.03, False)
    rope(bm, [G((a * math.cos(t * math.tau / seg), b * math.sin(t * math.tau / seg), .015 - depth)) for t in range(seg + 1)], rim, 6, rmat, False)


def tilt(c, deg):
    """Yerel nokta -> x ekseni etrafinda deg derece yukari bakan, c merkezli."""
    k, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return lambda p: (c[0] + p[0], c[1] + p[1] * k - p[2] * s, c[2] + p[1] * s + p[2] * k)


BN = 9
BAG = [(-1.0, .30, .80), (-.90, .74, .95), (-.52, 1.0, 1.0), (0, .95, 1.03), (.50, 1.0, 1.0), (.82, .74, .86), (.94, .26, .30), (1.05, .36, .46)]


def bag(bm, c, yaw, r, mat=0, L=.56, h=.25, w=.39, N=10, droop=.03, tie=True):
    """Kum torbasi: sikismis karin, dikisli duz uc, boguk agiz; uclari alttaki torbalarin arasina sarkar."""
    s0 = r.uniform(0, 9); rows = []; prof = BAG if tie else BAG[:6] + [(1.0, .30, .70)]; L *= .5 if tie else .52
    for i, (x, sy, sz) in enumerate(prof):
        R = []
        for b in range(N):
            f = (b + .5) / N * math.tau; s, k = math.sin(f), math.cos(f); y = math.copysign(abs(s) ** .62, s) * sy; z = math.copysign(abs(k) ** .72, k) * sz
            if y < 0: y *= .92; z *= 1.05                              # agirlik karni disari iter
            q = 1 + fbm((x * 1.2 + s0, y, z), 1.5, 3, 2) * .16 + (.07 * (-1) ** b if tie and i >= 5 else 0)
            R.append(bm.verts.new(W(V(c) + rotm((0, yaw, 0)) @ V((x * L, y * q * h * .5 - droop * x * x + (.02 if i == len(prof) - 1 and tie else 0), z * q * w * .5)))))
        rows.append(R)
    fs = [bm.faces.new((rows[a][b], rows[a][(b + 1) % N], rows[a + 1][(b + 1) % N], rows[a + 1][b])) for a in range(len(rows) - 1) for b in range(N)] + [bm.faces.new(rows[0]), bm.faces.new(rows[-1])]
    for f in fs: f.material_index = mat
    bmesh.ops.recalc_face_normals(bm, faces=fs)


def leaf(bm, p, yaw, up, L, Wd, mat, seg=2, curl=.35):
    """Ortadan katli, ucu sarkan yaprak; iki yuzlu."""
    y, u = math.radians(yaw), math.radians(up); d = V((math.cos(y) * math.cos(u), math.sin(u), math.sin(y) * math.cos(u))); s = V((-math.sin(y), 0, math.cos(y))); p = V(p); wd = [.25, 1, .12] if seg == 2 else [.2, .85, 1, .1]
    pts = [[p + d * L * j / seg + s * (i - 1) * .5 * Wd * wd[j] + V((0, abs(i - 1) * Wd * .28 * wd[j] - curl * L * (j / seg) ** 2, 0)) for i in range(3)] for j in range(seg + 1)]; up_ = W((0, 1, 0)) - W((0, 0, 0))
    for back in (0, 1):
        g = [[bm.verts.new(W(q)) for q in row] for row in pts]
        for j in range(seg):
            for i in range(2):
                f = bm.faces.new((g[j][i], g[j + 1][i], g[j + 1][i + 1], g[j][i + 1])); f.material_index = mat; f.normal_update()
                if (f.normal.dot(up_) < 0) != bool(back): f.normal_flip()


def boards(bm, c, s, mat, r, n=3, core=None, posts=None, top=True, gap=.018, metal=None, handle=None):
    """Tahta sandik: aralikli tahtalar, kose dikmeleri, istege bagli metal kose ve halat kulp. c: taban merkezi."""
    X, Y, Z = s; posts = mat if posts is None else posts; t = .024; p = .05
    with at(c):
        bx(bm, (0, Y / 2, 0), (X - .06, Y - .03, Z - .06), core if core is not None else mat, b=0)
        for a in (-1, 1):
            for b in (-1, 1): bx(bm, (a * (X / 2 - p / 2 - .004), Y / 2, b * (Z / 2 - p / 2 - .004)), (p, Y - .004, p), posts, b=0)
        hb = (Y - gap * (n - 1)) / n
        for k in range(n):
            y = hb / 2 + k * (hb + gap)
            for g in (-1, 1):
                bx(bm, (r.uniform(-.004, .004), y, g * (Z / 2 + t / 2 - .008)), (X + r.uniform(-.012, .01), hb, t), mat, (0, r.uniform(-.4, .4), r.uniform(-.7, .7)), .005, .003, r)
                bx(bm, (g * (X / 2 + t / 2 - .008), y, 0), (t, hb, Z + r.uniform(-.012, .004)), mat, (r.uniform(-.7, .7), 0, 0), 0, .003, r)
        if top:
            m = max(3, round(Z / .13)); w = (Z + .04 - gap * (m - 1)) / m
            for k in range(m): bx(bm, (r.uniform(-.006, .006), Y + t / 2, -Z / 2 - .02 + w / 2 + k * (w + gap)), (X + .035 + r.uniform(-.02, .012), t, w), mat, (0, r.uniform(-.8, .8), r.uniform(-.4, .4)), .005, .003, r)
        if metal is not None:
            for a in (-1, 1):
                for b in (-1, 1):
                    for y in (Y - .035,): bx(bm, (a * (X / 2 - .02), y, b * (Z / 2 + .018)), (.085, .07, .008), metal, b=0); bx(bm, (a * (X / 2 + .018), y, b * (Z / 2 - .02)), (.008, .07, .085), metal, b=0)
        if handle is not None:
            for g in (-1, 1): rope(bm, smooth([(g * (X / 2 + .012), Y * .68, -.09), (g * (X / 2 + .05), Y * .60, -.07), (g * (X / 2 + .062), Y * .52, 0), (g * (X / 2 + .05), Y * .60, .07), (g * (X / 2 + .012), Y * .68, .09)], 2), .011, 4, handle, False)


# ------------------------------------------------------------------ afis
CT, CB = -.17, -7.                                                  # kumasin ust ve alt kenari


def fold(x, d, m=math):
    """Kumas kati: 0 (duvara yakin) .. 1 (disari). Geometri ve dokudaki golge ayni egriyi kullanir."""
    return .72 * (.5 + .5 * m.sin(x * 5.2 + .5 * m.sin(d * 3.1) + .4)) + .28 * (.5 + .5 * m.sin(x * 11.3 + 1.7 + d * 1.6))


def banner():
    bm = bmesh.new(); Wd = 3.; NU, NV = 30, 52
    hem = [fbm((i * .66, 0, 0), .8, 6, 4) * .06 + (.045 if i in (5, 21) else 0) for i in range(NU + 1)]
    def P(u, v):
        d = 1 - v; x = (u - .5) * Wd; amp = .40 + .60 * min(1, d * 2.2); f = fold(x, d)
        gather = .035 * math.cos((x / .475) * math.tau) * max(0, 1 - d * 9)                                # halkalar arasinda bosalan ust kenar
        z = -.03 - amp * .155 * f - .035 * math.sin(d * math.pi) * (1 - (2 * u - 1) ** 2) - .012 * fbm((x * 1.6, d * 5, 0), 1, 7, 3) * min(1, d * 6)
        if v < .02: z -= .018 * math.sin(v / .02 * math.pi) + .004                                        # agirlikli etek: rulo
        y = CB + (CT - CB) * v + max(0, hem[round(u * NU)] + .045) * max(0, 1 - v * 9) - .028 * (1 - abs(math.cos(x / .475 * math.pi))) * max(0, 1 - d * 14)
        return x * (1 - .025 * math.sin(d * math.pi) - .012 * d * (1 + math.sin(d * 9 + u))), y, min(-.012, z + gather * .4)
    sheet(bm, P, NU, NV, (0, 0, -1), 0, two=False, uv=True)
    lathe(bm, (-1.67, -.04, -.03), (1.67, -.04, -.03), [(.03, 0), (.055, .012), (.055, .05), (.03, .062), (.034, .064), (.034, 3.276), (.03, 3.278), (.055, 3.29), (.055, 3.328), (.03, 3.34)], 12, 1)
    for i in range(7):                                              # kayis: cubuga dolanir, iki ucu halkada
        x = (i - 3) * .475; z = P(x / Wd + .5, 1)[2]; y0 = CT - .055; w = .062
        path = [(y0 + .02, z - .012), (-.10, -.072), (-.055, -.074), (-.012, -.055), (0, -.03), (-.012, -.005), (-.055, .012), (-.12, .006), (y0, z + .012)]
        sheet(bm, lambda u, v: (x + (u - .5) * w, *path[round(v * 8)]), 1, 8, (0, 0, -1), 1, True, .006)
        with at((x, y0, z - .014)): ring(bm, (0, 0, 0), .036, .011, "z", 12, 5, 1)
    for x in (-1.42, -.24, 1.2):                                    # duvar konsolu
        bx(bm, (x, -.05, .072), (.13, .24, .012), 1, b=.003); bx(bm, (x, -.09, .03), (.03, .05, .085), 1, b=.004); rope(bm, [(x, -.04 + .046 * math.sin(t), -.03 + .046 * math.cos(t)) for t in [math.pi * (.15 - k * .19) for k in range(7)]], .012, 4, 1)
        for y in (.045, -.145): cy(bm, (x, y, .068), (x, y, .055), .014, n=6, mat=1)
    return mb("SM_Up_Banner", bm, ["Banner", "WallTrim"], 60)


# ------------------------------------------------------------------ teknoloji
def bolts(bm, pts, d, r=.014, mat=0, n=6):
    for p in pts: cy(bm, p, tuple(V(p) + V(d) * .014), r, r * .8, n, mat)


def radar_tower():
    bm = bmesh.new(); TR, ST, HZ, RD, OL, RB, DK = range(7); Ht = 4.34; half = lambda y: .82 - .30 * y / Ht; lv = [.16, 1.2, 2.25, 3.3, Ht - .04]
    c4 = [(-1, -1), (1, -1), (1, 1), (-1, 1)]; pt = lambda k, y: (c4[k][0] * half(y), y, c4[k][1] * half(y))
    lean = math.degrees(math.atan(.30 / Ht))
    for k in range(4):
        x, _, z = pt(k, 0); a, b = pt(k, .06), pt(k, Ht); sx, sz = c4[k]
        with at(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2), (-lean * sz, 0, lean * sx)):          # kosebent ayak
            bx(bm, (sx * .035, 0, 0), (.014, Ht - .04, .10), TR, b=.003); bx(bm, (0, 0, sz * .035), (.10, Ht - .04, .014), TR, b=.003)
        bx(bm, (x, .03, z), (.36, .06, .36), ST, b=.012); bolts(bm, [(x + i * .13, .06, z + j * .13) for i in (-1, 1) for j in (-1, 1)], (0, 1.6, 0), .02, TR)
        for g in (0, 1): bx(bm, (x - sx * (.09 if g else 0), .13, z - sz * (0 if g else .09)), (.12, .13, .012) if g else (.012, .13, .12), TR, b=.003)
        n = (k + 1) % 4; out = V((c4[k][0] + c4[n][0], 0, c4[k][1] + c4[n][1])) / 2; al = V((c4[n][0] - c4[k][0], 0, c4[n][1] - c4[k][1])) / 2
        for i in range(4):
            a, b = lv[i], lv[i + 1]; o1, o2 = out * .012, out * -.012
            strut(bm, V(pt(k, a)) + o1, V(pt(n, b)) + o1, .032, TR); strut(bm, V(pt(n, a)) + o2, V(pt(k, b)) + o2, .032, TR); strut(bm, pt(k, b), pt(n, b), .038, TR)
            if i == 0: strut(bm, pt(k, a), pt(n, a), .045, TR)
            m = V(pt(k, a)).lerp(V(pt(n, a)), .5); ha, hb_ = half(a), half(b); yc = a + (b - a) * ha / (ha + hb_)                         # caprazin kesistigi yer
            for q, w_ in ((V((0, yc, 0)) + out * half(yc), .13),) + tuple((V((0, b, 0)) + out * half(b) + al * s * (half(b) - .10), .19) for s in (-1, 1)):    # guse levhalari
                sz_ = (w_, w_ * .85, .012) if abs(out.z) > .5 else (.012, w_ * .85, w_); q = q + out * .045; bx(bm, q, sz_, ST, b=0)
                bolts(bm, [q + al * e * w_ * .3 + V((0, f * w_ * .22, 0)) + out * .004 for e, f in ((-1, 1), (1, -1))], out, .013, TR, 4)
    # platform: cerceve, izgara, sari kenar, korkuluk
    bx(bm, (0, 4.355, 0), (1.44, .04, 1.44), DK, b=0)
    for s in (-1, 1): bx(bm, (s * .72, 4.36, 0), (.07, .11, 1.5), ST, b=.006); bx(bm, (0, 4.36, s * .72), (1.38, .11, .07), ST, b=.006); bx(bm, (s * .758, 4.44, 0), (.014, .13, 1.53), HZ, b=.004)
    bx(bm, (0, 4.44, -.758), (1.5, .13, .014), HZ, b=.004); bx(bm, (-.52, 4.44, .758), (.48, .13, .014), HZ, b=.004); bx(bm, (.52, 4.44, .758), (.48, .13, .014), HZ, b=.004)
    for i in range(15): bx(bm, (-.665 + i * .095, 4.39, 0), (.055, .04, 1.40), ST, b=0)
    top = 4.90; P4 = [(-.72, -.72), (.72, -.72), (.72, .72), (-.72, .72)]
    for x, z in P4 + [(0, -.72), (-.72, 0), (.72, 0), (-.27, .72), (.27, .72)]: cy(bm, (x, 4.4, z), (x, top, z), .017, n=8, mat=TR, caps=False); bx(bm, (x, 4.425, z), (.07, .015, .07), TR, b=0)
    for y, w_ in ((top, .02), (4.67, .013)): rope(bm, [(.27, y, .72), (.70, y, .72), (.72, y, .70), (.72, y, -.70), (.70, y, -.72), (-.70, y, -.72), (-.72, y, -.70), (-.72, y, .70), (-.70, y, .72), (-.27, y, .72)], w_, 6, TR)
    rope(bm, sag((-.27, 4.84, .72), (.27, 4.84, .72), .07, 6), .008, 4, HZ)
    drum(bm, (0, 4.40, 0), (0, 4.46, 0), .36, 20, TR, .012); lathe(bm, (0, 4.46, 0), (0, 4.6, 0), [(.27, 0), (.25, .03), (.25, .10), (.28, .11), (.28, .14)], 20, ST); bolts(bm, [(.315 * math.cos(t), 4.46, .315 * math.sin(t)) for t in [k * math.tau / 8 for k in range(8)]], (0, 1.5, 0), .018, TR)
    for a in range(4):
        with at((0, 0, 0), (0, 45 + 90 * a, 0)): bx(bm, (.40, 4.43, 0), (.16, .05, .012), TR, b=0)
    for x, z in ((-.66, -.66), (.66, .66)):                          # ikaz lambasi: taban, fanus, tel kafes
        lathe(bm, (x, 4.88, z), (x, 5.0, z), [(.05, 0), (.05, .035), (.035, .045)], 10, DK); lathe(bm, (x, 4.92, z), (x, 5.05, z), [(.042, 0), (.045, .05), (.034, .085), (.012, .10)], 10, RD)
        for k in (0, 90):
            with at((x, 4.92, z), (0, k + 45, 0)): ring(bm, (0, .045, 0), .062, .005, "z", 8, 3, TR, (0, .5))
        cy(bm, (x, 4.42, z), (x, 4.88, z), .02, n=8, mat=TR, caps=False)
    # arka merdiven + sirt kafesi
    zl = lambda y: half(y) + .10
    for s in (-.2, .2): rope(bm, [(s, .04, zl(0)), (s, 4.36, zl(Ht)), (s, 4.95, .80), (s, 5.02, .76), (s, 5.0, .72)], .019, 6, TR)
    for i in range(16): y = .28 + i * .27; cy(bm, (-.2, y, zl(y)), (.2, y, zl(y)), .012, n=6, mat=TR, caps=False)
    for y in lv[1:4]: [bx(bm, (s, y, zl(y) - .05), (.025, .05, .11), ST, b=0) for s in (-.2, .2)]
    # kablo kanali: arka sol ayak boyunca
    kx = lambda y: -half(y) * .55; ang = math.degrees(math.atan(.30 * .55 / Ht))
    with at((kx(2.3), 2.3, -half(2.3) + .06), (lean, 0, -ang)):
        bx(bm, (0, 0, .02), (.17, 4.0, .012), ST, b=0)
        for s in (-1, 1): bx(bm, (s * .085, 0, -.005), (.012, 4.0, .06), ST, b=0)
        for i in range(9): bx(bm, (0, -1.8 + i * .45, -.018), (.18, .035, .014), TR, b=0)
        for k, (dx, w_) in enumerate(((-.05, .020), (-.008, .016), (.032, .022))): rope(bm, [(dx + .006 * math.sin(i * 1.3 + k), -2.0 + i * .5, -.004) for i in range(9)], w_, 6, RB, False)
    for k in range(3): rope(bm, smooth([(-.49 + .04 * k, 4.25, -.47), (-.44 + .05 * k, 4.33, -.40), (-.3 + .05 * k, 4.34, -.26), (-.16 + .06 * k, 4.42, -.2)], 3), .018, 6, RB)
    e = half(1.35)                                                   # dagitim panosu
    with at((.22, 1.42, -e - .10)):
        bx(bm, (0, 0, 0), (.52, .74, .20), OL, b=.014); bx(bm, (0, 0, -.108), (.45, .66, .018), OL, b=.006); bx(bm, (0, .385, -.02), (.58, .02, .28), OL, (6, 0, 0), .004)
        bx(bm, (.17, 0, -.125), (.028, .13, .022), DK, b=.005); bx(bm, (-.08, .17, -.119), (.17, .10, .006), HZ, b=0); cy(bm, (.12, .24, -.115), (.12, .24, -.13), .016, n=8, mat=RD)
        for y in (-.24, .24): cy(bm, (-.232, y - .04, -.108), (-.232, y + .04, -.108), .012, n=6, mat=TR)
        for i in range(4): bx(bm, (-.06, -.13 - i * .035, -.12), (.22, .013, .014), DK, (30, 0, 0), 0)
        for s in (-1, 1): bx(bm, (0, s * .28, .115), (1.02, .05, .03), TR, b=.004)
        for k in range(2): rope(bm, smooth([(-.12 + .1 * k, -.36, 0), (-.13 + .1 * k, -.60, -.02), (-.05 + .12 * k, -1.02, -.06), (.05 + .1 * k, -1.33 + .0 * k, -.10), (.35, -1.385, -.09 + .06 * k), (.62, -1.33, .06 + .06 * k)], 3), .02, 6, RB)
        rope(bm, smooth([(-.18, .36, .03), (-.22, .55, .05), (-.45, .62, .10), (-.62, .66, .14)], 3), .018, 6, RB)
    bx(bm, (.97, .15, -.78), (.30, .26, .24), OL, b=.012); bx(bm, (.97, .29, -.78), (.33, .025, .27), OL, b=.006); bx(bm, (.97, .16, -.905), (.1, .06, .01), HZ, b=0)
    return mb("SM_Up_RadarTower", bm, ["WallTrim", "WallSteel", "Hazard", "LightRed", "Olive", "Rubber", "Dark"])


def radar_dish():
    bm = bmesh.new(); PA, TR, DK, OL, RD = range(5); G = tilt((0, 1.22, .22), 10); A, B, D = 1.39, .74, .42
    P = lambda x, y, d=.0: G((x, y, d - D * ((x / A) ** 2 + (y / B) ** 2)))
    lathe(bm, (0, 0, 0), (0, .3, 0), [(.30, 0), (.32, .015), (.32, .10), (.29, .125), (.22, .13), (.20, .17), (.17, .30)], 22, TR); bolts(bm, [(.27 * math.cos(t), .118, .27 * math.sin(t)) for t in [k * math.tau / 10 for k in range(10)]], (0, 1.4, 0), .014, DK)
    reflector(bm, A, B, D, G, 6, 40, PA, .026, TR)
    for x in (-.93, -.46, 0, .46, .93): m = B * math.sqrt(1 - (x / A) ** 2); rope(bm, [P(x, m * k / 4, -.003) for k in range(-4, 5)], .006, 3, TR, False)      # panel ekleri
    m = A; rope(bm, [P(m * k / 10, 0, -.003) for k in range(-10, 11)], .006, 3, TR, False)
    for y in (-.42, 0, .42):                                        # arka kafes: iki kademeli kaburga
        m = A * math.sqrt(1 - (y / B) ** 2) * .97; rope(bm, [P(m * k / 8, y, .055) for k in range(-8, 9)], .02, 4, TR)
        q = [(m * k / 6, .055 + .13 * (1 - (k / 6) ** 2)) for k in range(-6, 7)]; rope(bm, [P(x, y, dz) for x, dz in q], .016, 4, TR)
        for k in range(1, 12): x, dz = q[k]; strut(bm, P(x, y, .05), P(q[k][0], y, dz), .014, TR)
    for x in (-.93, -.46, .46, .93): m = B * math.sqrt(1 - (x / A) ** 2) * .95; rope(bm, [P(x, m * k / 4, .06) for k in range(-4, 5)], .018, 4, TR)
    # catal govde ve tahrik kutusu
    for s in (-1, 1):
        with at((s * .20, .66, .36), (0, 0, s * -4)): bx(bm, (0, 0, 0), (.05, .80, .24), OL, b=.012)
        drum(bm, (s * .16, 1.02, .37), (s * .30, 1.02, .37), .10, 14, TR, .012)
    bx(bm, (0, .34, .20), (.46, .10, .56), OL, b=.014); cy(bm, (-.2, 1.02, .37), (.2, 1.02, .37), .05, n=10, mat=TR)
    for s in (-1, 1): strut(bm, (s * .1, 1.02, .37), P(s * .46, .2, .19), .03, TR); strut(bm, (s * .1, 1.02, .37), P(s * .46, -.2, .19), .03, TR)
    with at((0, .82, .60)):
        bx(bm, (0, 0, 0), (.56, .36, .34), OL, b=.02); bx(bm, (0, .195, 0), (.60, .025, .38), OL, b=.006)
        for i in range(6): bx(bm, (0, -.12 + i * .045, .172), (.40, .012, .016), DK, (-30, 0, 0), 0)
        for s in (-1, 1): bx(bm, (s * .29, 0, 0), (.02, .20, .20), TR, b=.005); bx(bm, (s * .235, .0, .178), (.02, .30, .012), TR, b=0)
    drum(bm, (.12, .46, .48), (.12, .46, .74), .09, 14, TR, .012); [ring(bm, (.12, .46, .52 + i * .045), .093, .007, "z", 12, 3, DK) for i in range(4)]
    for s in (-1, 1): drum(bm, (s * .40, .52, .30), (s * .52, .52, .30), .13, 14, TR, .014); cy(bm, (s * .22, .52, .30), (s * .4, .52, .30), .03, n=8, mat=TR, caps=False)       # karsi agirlik
    F = G((0, -.06, -.98))                                          # besleme ayagi, boynuz ve dalga kilavuzu
    for q in ((0, -.69), (-.98, .40), (.98, .40)): rope(bm, [P(*q, -.0), V(P(*q, 0)).lerp(V(F), .5) + V((0, .012, 0)), F], .02, 6, TR)
    lathe(bm, G((0, -.06, -1.09)), G((0, -.05, -.74)), [(.05, 0), (.075, .02), (.075, .16), (.05, .18), (.05, .21), (.13, .33), (.14, .345)], 14, OL); cy(bm, G((0, -.05, -.748)), G((0, -.05, -.742)), .118, n=14, mat=DK)
    ring(bm, F, .082, .012, "z", 12, 4, TR); rope(bm, smooth([G((0, -.13, -1.02)), G((0, -.30, -.96)), P(0, -.60, -.10), P(0, -.71, -.02), G((0, -.76, -.30)), G((0, -.62, .10)), (0, .55, .30)], 3), .015, 5, DK)
    lathe(bm, P(0, .71, .01), tuple(V(P(0, .71, .01)) + V((0, .14, 0))), [(.03, 0), (.03, .04), (.042, .045), (.042, .10), (.02, .135)], 10, lambda i: TR if i < 2 else RD)
    return mb("SM_Up_RadarDish", bm, ["PaintPale", "WallTrim", "Dark", "Olive", "LightRed"], 50)


def fan(bm, c, r, mat, dk, yaw=0):
    """Cati fani: halka govde, kanatlar, koruma telleri."""
    with at(c, (0, yaw, 0)):
        lathe(bm, (0, 0, 0), (0, .1, 0), [(r * 1.08, 0), (r * 1.08, .07), (r * 1.02, .085), (r * .94, .085), (r * .92, .02)], 18, mat, False); cy(bm, (0, .0, 0), (0, .016, 0), r * .95, n=18, mat=dk); drum(bm, (0, .01, 0), (0, .07, 0), r * .24, 10, mat, .008)
        for k in range(5):
            with at((0, .045, 0), (0, 72 * k, 0)): bx(bm, (r * .56, 0, 0), (r * .66, .008, r * .36), mat, (24, 0, 0), 0)
        for q in (.42, .72): ring(bm, (0, .09, 0), r * q, .005, "y", 14, 3, mat)
        for k in range(4): a = k * math.pi / 4; cy(bm, (r * math.cos(a), .092, r * math.sin(a)), (-r * math.cos(a), .092, -r * math.sin(a)), .005, n=3, mat=mat, caps=False)


def tech_rack():
    bm = bmesh.new(); TR, ST, OL, DK, CO, WM, RD, RB, PA = range(9); r = random.Random(3)
    for z in (-.52, .52): bx(bm, (0, .06, z), (2.2, .12, .08), TR, b=.01)
    for x in (-1.06, -.42, .30, 1.06): bx(bm, (x, .06, 0), (.08, .10, .98), TR, b=.008)
    for i in range(9): bx(bm, (0, .118, -.44 + i * .11), (2.1, .02, .085), ST, b=.004)
    zf = -.45
    # sol kabin: kapali kapi, panjur, kucuk ekran
    with at((-.75, .13, -.02)):
        w, h = .64, 1.72; bx(bm, (0, h / 2, 0), (w, h, .84), PA, b=.014); bx(bm, (0, h + .035, -.02), (w + .10, .045, .98), PA, (3, 0, 0), .010); bx(bm, (0, .05, -.422), (w - .04, .07, .012), DK, b=0)
        bx(bm, (0, h / 2 + .04, -.432), (w - .07, h - .16, .03), PA, b=.008)
        bx(bm, (.02, 1.30, -.452), (.36, .25, .02), DK, b=.008); bx(bm, (.02, 1.30, -.464), (.29, .18, .008), CO, b=0)                 # ekran
        for k in range(3): bx(bm, (.02 - .1 + k * .1, 1.345 - .035 * k, -.470), (.09, .01, .004), DK, b=0)
        for g in (.92, .36):                                         # panjur bolgesi
            bx(bm, (.02, g, -.449), (.42, .40, .008), DK, b=0)
            for k in range(8): bx(bm, (.02, g - .17 + k * .048, -.456), (.42, .036, .010), PA, (32, 0, 0), .003)
        bx(bm, (.255, .92, -.462), (.035, .20, .02), TR, b=.006); cy(bm, (.255, .97, -.47), (.255, .97, -.50), .014, n=8, mat=DK); bx(bm, (.255, .935, -.497), (.022, .11, .014), DK, b=.004)
        for y in (.25, .86, 1.5): cy(bm, (-.292, y - .05, -.436), (-.292, y + .05, -.436), .014, n=8, mat=TR)
        cy(bm, (.24, 1.40, -.447), (.24, 1.40, -.462), .012, n=8, mat=WM); cy(bm, (.24, 1.34, -.447), (.24, 1.34, -.462), .012, n=8, mat=CO)
        for s in (-1, 1): bx(bm, (s * .325, h - .3, .05), (.012, .30, .46), TR, b=.004); [bx(bm, (s * .333, h - .41 + k * .055, .05), (.010, .035, .40), PA, (0, 0, s * 28), 0) for k in range(5)]
        fan(bm, (0, h + .055, .16), .20, TR, DK, 10)
        for s in (-1, 1): ring(bm, (s * .22, h + .06, -.32), .035, .009, "x", 8, 4, TR, (0, .5))
    # orta kabin: acik raf; cihazlar, seyrek isiklar, kablo demeti
    with at((-.06, .13, -.02)):
        w, h = .64, 1.92; DKz = -.40
        for s in (-1, 1): bx(bm, (s * (w / 2 - .015), h / 2, 0), (.03, h, .84), ST, b=.006); bx(bm, (s * (w / 2 - .035), h / 2, -.41), (.05, h - .06, .02), TR, b=.004)
        bx(bm, (0, h / 2, .09), (w - .05, h - .04, .62), DK, b=0); bx(bm, (0, h - .02, 0), (w, .05, .86), ST, b=.010); bx(bm, (0, .04, 0), (w, .08, .84), ST, b=.010); bx(bm, (0, h / 2, .41), (w - .04, h - .06, .02), ST, b=.005)
        y = .14; units = [(.17, "vent"), (.09, "led"), (.17, "disk"), (.09, "patch"), (.13, "vent"), (.09, "led"), (.22, "disk"), (.09, "patch"), (.17, "vent"), (.13, "led"), (.17, "disk")]
        for n, (hh, kind) in enumerate(units):
            z = -.30 - (.0 if n % 3 else .02); bx(bm, (0, y + hh / 2, z), (w - .10, hh - .014, .10), ST if n % 4 != 1 else PA, b=.005); f = z - .053
            for s in (-1, 1): bx(bm, (s * .245, y + hh / 2, f - .008), (.012, hh * .55, .022), TR, b=0)
            if kind == "vent":
                for k in range(3): bx(bm, (-.04, y + hh * (.28 + .22 * k), f), (.30, .012, .008), DK, b=0)
            elif kind == "disk":
                for k in range(5): bx(bm, (-.17 + k * .078, y + hh / 2, f - .002), (.064, hh - .05, .012), TR, b=.003)
                bx(bm, (.205, y + hh * .7, f - .002), (.012, .012, .008), CO, b=0)
            elif kind == "led": bx(bm, (-.13, y + hh / 2, f), (.14, hh * .42, .006), DK, b=0); bx(bm, (-.17, y + hh / 2, f - .004), (.012, .012, .006), CO, b=0); bx(bm, (.12, y + hh / 2, f), (.012, .012, .008), WM if n > 6 else CO, b=0)
            else:
                bx(bm, (0, y + hh / 2, f), (.38, .03, .006), DK, b=0)
                for k in range(6): x = -.16 + k * .064; rope(bm, smooth([(x, y + hh / 2, f - .004), (x + .02, y + .02, f - .05), (x + .10, y - .07, f - .055), (.215, y - .16 - .01 * k, f - .02)], 2), .008, 4, RB, False)
            y += hh
        for k in range(3): rope(bm, [(.232 - .017 * k, .15 + j * .28, -.385 - .012 * (k % 2) + .006 * math.sin(j + k)) for j in range(7)], .013, 5, RB)
        fan(bm, (0, h + .004, .14), .20, TR, DK, 40)
        lathe(bm, (-.21, h, -.31), (-.21, h + .3, -.31), [(.04, 0), (.04, .02), (.018, .03), (.018, .12), (.05, .13), (.05, .15)], 10, TR); lathe(bm, (-.21, h + .15, -.31), (-.21, h + .4, -.31), [(.045, 0), (.048, .06), (.038, .10), (.014, .118)], 10, CO)
    # jenerator: boru kafes icinde
    with at((.77, .13, .02)):
        bx(bm, (0, .36, 0), (.54, .56, .86), OL, b=.022); bx(bm, (0, .66, .02), (.42, .10, .60), OL, b=.03)
        for s in (-1, 1): rope(bm, smooth([(s * .30, .0, -.47), (s * .30, .62, -.47), (s * .30, .79, -.38), (s * .30, .79, .38), (s * .30, .62, .47), (s * .30, .0, .47)], 3), .02, 6, TR)
        for y, z in ((.79, -.36), (.79, .36), (.06, -.47), (.06, .47), (.45, -.475)): cy(bm, (-.3, y, z), (.3, y, z), .017, n=8, mat=TR, caps=False)
        bx(bm, (0, .33, -.432), (.44, .40, .012), DK, b=0)
        for k in range(8): bx(bm, (0, .17 + k * .046, -.442), (.44, .034, .010), OL, (32, 0, 0), .003)
        with at((.275, .42, -.12)):                                   # kumanda paneli
            bx(bm, (0, 0, 0), (.025, .26, .40), DK, b=.006)
            for z, m in ((-.12, PA), (0, PA)): cy(bm, (.012, .05, z), (.022, .05, z), .042, n=12, mat=m); cy(bm, (.02, .05, z), (.024, .06, z + .01), .008, n=4, mat=DK)
            bx(bm, (.016, .05, .12), (.012, .05, .05), RD, b=.004); [bx(bm, (.016, -.07, -.13 + k * .085), (.014, .05, .05), TR, b=.004) for k in range(4)]
        lathe(bm, (-.13, .70, -.16), (-.13, .78, -.16), [(.055, 0), (.055, .02), (.07, .025), (.07, .05), (.05, .06)], 12, TR)
        rope(bm, smooth([(.14, .62, .20), (.14, .80, .20), (.14, 1.06, .20), (.14, 1.16, .17), (.14, 1.20, .10)], 3), .032, 8, TR); lathe(bm, (.14, .80, .20), (.14, 1.04, .20), [(.04, 0), (.07, .02), (.07, .22), (.04, .24)], 14, TR)
        for k in range(4): ring(bm, (.14, .84 + k * .05, .20), .072, .006, "y", 12, 3, DK)
        for k in range(3): bx(bm, (.02 + k * .0, .36, .434 + .004), (.40, .02, .012), DK, (0, 0, 0), 0) if k == 0 else bx(bm, (.02, .36 - .1 * k, .438), (.40, .02, .012), DK, b=0)
    for k in range(4): rope(bm, smooth([(.60 + .035 * k, .80, .16 + .05 * k), (.52 + .02 * k, 1.05, .20 + .05 * k), (.36, 1.32 - .05 * k, .22 + .04 * k), (.27, 1.55 - .04 * k, .20 + .04 * k)], 3), .02, 6, RB)
    for y in (1.0, 1.22): ring(bm, (.47 if y < 1.1 else .385, y + .03, .285), .062, .010, "y", 8, 3, TR)
    for k in range(3): rope(bm, smooth([(-.74 + .06 * k, 1.90, -.12 - .07 * k), (-.62 + .06 * k, 2.02, -.13 - .07 * k), (-.45 + .05 * k, 2.10, -.14 - .07 * k), (-.24 + .05 * k, 2.06, -.15 - .07 * k)], 3), .017, 6, RB)
    rope(bm, smooth([(-.74, .5, .42), (-.74, .24, .50), (-.62, .16, .545), (-.1, .15, .55), (.40, .16, .55), (.60, .28, .53)], 3), .024, 6, RB); rope(bm, smooth([(-.05, .5, .42), (-.05, .24, .48), (.1, .155, .51), (.42, .155, .51), (.64, .30, .48)], 3), .018, 6, RB)
    with at((-.75, .13, .43)): bx(bm, (0, .9, 0), (.50, 1.3, .016), PA, b=.005); [bx(bm, (0, .5 + k * .06, .012), (.36, .026, .012), DK, b=0) for k in range(4)]
    return mb("SM_Up_TechRack", bm, ["WallTrim", "WallSteel", "Olive", "Dark", "WindowCool", "Lamp", "LightRed", "Rubber", "PaintPale"])


def paver(bm, c, r, mat, s=(.36, .085, .36)): bx(bm, c, s, mat, (0, r.uniform(-3, 3), 0), .014, .006, r)


def antennas():
    bm = bmesh.new(); TR, PA, CN, RB, RD, OL = range(6); r = random.Random(5)
    for a in (0, 90):
        with at((0, .036 + (.004 if a else 0), 0), (0, a, 0)): bx(bm, (0, 0, 0), (1.46, .064, .09), TR, b=.008)
    for x, z in ((-.55, 0), (.55, 0), (0, -.55), (0, .55)):
        paver(bm, (x, .11, z), r, CN); paver(bm, (x + r.uniform(-.02, .02), .195, z + r.uniform(-.02, .02)), r, CN); bx(bm, (x, .245, z), (.05, .012, .40) if x else (.40, .012, .05), TR, b=0)
    lathe(bm, (0, .06, 0), (0, 3.36, 0), [(.15, 0), (.15, .02), (.058, .03), (.058, 1.7), (.066, 1.70), (.066, 1.80), (.046, 1.81), (.046, 3.04), (.02, 3.06), (.02, 3.27)], 12, TR); lathe(bm, (0, 3.32, 0), (0, 3.5, 0), [(.04, 0), (.04, .04), (.05, .045), (.05, .11), (.018, .16)], 10, lambda i: TR if i < 2 else RD)
    for a in range(3): t = math.radians(30 + 120 * a); q = (.60 * math.cos(t), .1, .60 * math.sin(t)); cy(bm, q, (.05 * math.cos(t), 1.28, .05 * math.sin(t)), .021, n=8, mat=TR); bx(bm, (q[0], .085, q[2]), (.10, .03, .10), TR, b=.004)
    ring(bm, (0, 1.27, 0), .066, .02, "y", 12, 5, TR)
    for a in range(3):                                              # sektor panelleri
        with at((0, 0, 0), (0, 120 * a, 0)):
            with at((0, 2.5, -.36), (-4, 0, 0)):
                bx(bm, (0, 0, 0), (.27, 1.05, .10), PA, b=.028); bx(bm, (0, 0, .056), (.20, .98, .02), TR, b=.004); bx(bm, (0, -.535, 0), (.23, .03, .08), TR, b=.006)
                for k in (-.07, 0, .07): cy(bm, (k, -.55, 0), (k, -.60, 0), .013, n=8, mat=TR)
            for y in (2.15, 2.85): bx(bm, (0, y, -.17), (.05, .03, .28), TR, b=.005); bx(bm, (0, y, -.29), (.12, .07, .025), TR, b=.005); ring(bm, (0, y, 0), .056, .016, "y", 10, 4, TR)
            bx(bm, (0, 1.95, -.13), (.15, .24, .09), OL if a else PA, b=.010)                                       # uzak radyo kutusu
            for k in (-.07, .07): rope(bm, smooth([(k, 1.93, -.38), (k * 1.2, 1.76, -.36), (k * .8, 1.70, -.22), (k * .5, 1.83, -.14)], 3), .011, 5, RB)
            rope(bm, smooth([(.03, 1.83, -.12), (.03, 1.70, -.12), (.02, 1.5, -.068), (.02, 1.0, -.068), (.02, .35, -.068)], 2), .013, 5, RB)
    with at((0, 1.5, .08)):
        bx(bm, (0, 0, 0), (1.26, .045, .045), TR, b=.005); ring(bm, (0, 0, -.08), .062, .014, "y", 10, 4, TR)
        for s in (-1, 1): cy(bm, (s * .55, 0, 0), (0, -.32, -.03), .013, n=6, mat=TR, caps=False)
    for x, h in ((-.6, 3.5), (.6, 3.05)):                             # kamci antenler: yay + ince cubuk
        lathe(bm, (x, 1.50, .08), (x, 2.0, .08), [(.045, 0), (.045, .06), (.03, .07), (.03, .36), (.018, .40)], 10, RB); [ring(bm, (x, 1.93 + k * .022, .08), .022, .006, "y", 8, 3, TR) for k in range(4)]
        rope(bm, [(x, 1.88, .08), (x * 1.01, 2.4, .082), (x * 1.03, 2.9, .09), (x * 1.06, h, .105)], [.014, .011, .008, .004], 6, PA)
    with at((0, 1.42, -.08), (-6, 0, 0)): lathe(bm, (0, 0, 0), (0, 0, -.24), [(.10, 0), (.19, .05), (.20, .06), (.20, .17), (.19, .185), (.10, .22), (.02, .23)], 18, PA); ring(bm, (0, 0, -.165), .203, .01, "z", 18, 4, TR)
    with at((0, .60, .15)):
        bx(bm, (0, 0, 0), (.38, .48, .19), OL, b=.014); bx(bm, (0, -.01, .1), (.33, .41, .014), OL, b=.005); bx(bm, (0, .255, .01), (.42, .018, .25), OL, b=.005); bx(bm, (.13, 0, .112), (.022, .09, .016), TR, b=.004); cy(bm, (.09, .14, .105), (.09, .14, .118), .013, n=8, mat=RD)
        for k in range(3): rope(bm, smooth([(-.1 + .08 * k, -.24, 0), (-.1 + .08 * k, -.38, .02), (-.05 + .06 * k, -.50, .10), (.05 + .06 * k, -.585, .22), (.2 + .05 * k, -.588, .40)], 3), .013, 5, RB)
    return mb("SM_Up_Antennas", bm, ["WallTrim", "PaintPale", "Concrete", "Rubber", "LightRed", "Olive"])


def sat_dish():
    bm = bmesh.new(); PA, TR, CN, DK, RB = range(5); G = tilt((0, 1.02, -.06), 38); r = random.Random(9); A, B, D = .575, .62, .2
    P = lambda x, y, d=0.: G((x, y, d - D * ((x / A) ** 2 + (y / B) ** 2)))
    for a in range(3):
        t = math.radians(90 + 120 * a); c, s = math.cos(t), math.sin(t); p = (.46 * c, .04, .46 * s); rope(bm, [(p[0], .05, p[2]), (.05 * c, .60, .1 + .05 * s)], .022, 8, TR)
        with at((p[0], 0, p[2]), (0, 90 - math.degrees(t), 0)): bx(bm, (0, .018, 0), (.14, .03, .20), TR, b=.005); paver(bm, (0, .075, .0), r, CN, (.28, .08, .24)); bx(bm, (0, .122, 0), (.05, .012, .26), TR, b=0)
    lathe(bm, (0, .34, .1), (0, .92, .1), [(.045, 0), (.05, .01), (.05, .22), (.075, .23), (.075, .28), (.05, .29), (.05, .56), (.03, .575)], 14, TR)
    for s in (-1, 1): bx(bm, (s * .075, .90, .09), (.016, .24, .22), TR, (-20, 0, 0), .005); drum(bm, (s * .08, .90, .10), (s * .105, .90, .10), .03, 8, TR, .005)       # aci ayar kelepcesi
    rope(bm, [(0, .68, .17), G((0, -.24, .06))], .014, 8, TR)
    reflector(bm, A, B, D, G, 6, 36, PA, .017, PA)
    lathe(bm, G((0, 0, .02)), G((0, 0, .13)), [(.22, 0), (.20, .03), (.10, .045), (.10, .10), (.08, .11)], 14, TR)
    for k in range(6): a = k * math.tau / 6; rope(bm, [P(A * q * math.cos(a), B * q * math.sin(a), .04) for q in (.3, .6, .93)], .012, 4, PA)
    F = G((0, -.10, -.60))
    rope(bm, smooth([P(0, -.60, .03), G((0, -.60, -.24)), G((0, -.36, -.46)), F], 3), .018, 8, TR)
    for s in (-1, 1): rope(bm, [P(s * .50, .16, 0), F], .009, 5, TR)
    lathe(bm, G((0, -.10, -.68)), G((0, -.08, -.48)), [(.035, 0), (.045, .012), (.045, .09), (.03, .10), (.03, .12), (.06, .165), (.06, .18)], 12, DK); bx(bm, G((0, -.155, -.62)), (.05, .07, .09), PA, (-38, 0, 0), .008)
    rope(bm, smooth([G((0, -.19, -.62)), G((.02, -.42, -.50)), G((.02, -.63, -.24)), G((.02, -.70, -.06)), (.05, .52, .12), (.065, .40, .14), (.09, .16, .26), (.16, .03, .40), (.34, .018, .56)], 3), .011, 5, RB)
    return mb("SM_Up_SatDish", bm, ["PaintPale", "WallTrim", "Concrete", "Dark", "Rubber"], 50)


# ------------------------------------------------------------------ sivil
def chimney():
    bm = bmesh.new(); BR, TR, CN, RU, DK, SO = range(6); r = random.Random(8); w = .74
    # govde: 3 cm'lik kotlarda koseleri kirik izgara
    N, M = 8, 20; y0, y1 = .10, 1.56; hv = {}
    def body(k, i, j):
        a = -1 + 2 * i / N; x, z = [(a, -1), (1, a), (-a, 1), (-1, -a)][k]; y = y0 + (y1 - y0) * j / M; key = (round(x, 3), round(z, 3), j)
        if key not in hv:
            c = max(0, abs(a) - .80) / .2; e = max(0, fbm((x * 1.3 + 5, y * 5.2, z * 1.3), 1, 4, 3) + .12) * .11 * c; n = fbm((x * 3, y * 6, z * 3), 1, 2, 3) * .007
            hv[key] = bm.verts.new(W((x * (w / 2 - e + n), y, z * (w / 2 - e + n))))
        return hv[key]
    for k in range(4):
        for i in range(N):
            for j in range(M):
                f = bm.faces.new((body(k, i, j), body(k, i + 1, j), body(k, i + 1, j + 1), body(k, i, j + 1))); f.normal_update(); c = f.calc_center_median(); soot = fbm((i * .5 + k * 7, j * .22, 0), 1, 6, 3) * .55 + j / M
                f.material_index = SO if soot > .93 else BR
                if f.normal.dot(V((c.x, c.y, 0))) < 0: f.normal_flip()
    def brick(k, u, y, out, m, L=.17, h=.066, D=.12):                # yuz k uzerinde tek tugla
        with at((0, 0, 0), (0, 90 * k, 0)): bx(bm, (u, y, -(w / 2 + out - D / 2)), (L, h, D), m, (r.uniform(-1, 1), r.uniform(-2.2, 2.2), r.uniform(-.8, .8)), .007, .004, r)
    for lv, (y, out) in enumerate(((1.60, .03), (1.676, .062), (1.752, .10), (1.828, .125))):                      # bindirme siralari: tek tek tugla, birkac eksik
        bx(bm, (0, y, 0), (w + 2 * out - .05, .07, w + 2 * out - .05), CN, b=0); L = (w + 2 * out) / 5
        for k in range(4):
            for i in range(5):
                if lv != 3 and r.random() < .06: continue
                u = -(w / 2 + out) + (i + .5) * L; brick(k, u, y, out + r.uniform(-.006, .008), SO if r.random() < .28 + .17 * lv else BR, L - .012)
    for _ in range(18): k = r.randrange(4); brick(k, r.choice((-.27, -.09, .09, .27)), .30 + r.randrange(15) * .08, r.uniform(.006, .020), BR if r.random() < .8 else SO)
    # harc sapka: kirik kenarli, ortaya dogru yukselen
    def cap(u, v):
        x, z = (u - .5) * 2, (v - .5) * 2; q = max(abs(x), abs(z)); e = .50 + .014 * fbm((x * 3, 0, z * 3), 1, 4, 3) - (.04 if q > .95 and fbm((x * 2.1, 3, z * 2.1), 1, 8, 2) > .22 else 0); return x * e, 1.875 + .085 * (1 - q) ** .6 * (q < 1) + .035 * (q < .99) + .008 * fbm((x * 4, 1, z * 4), 1, 5, 3), z * e
    sheet(bm, cap, 10, 10, (0, 1, 0), CN, two=False); bx(bm, (0, 1.868, 0), (.955, .03, .955), CN, b=0)
    # kursun etek: basamakli
    bx(bm, (0, .03, 0), (1.0, .05, 1.0), TR, b=.012)
    for k in range(4):
        with at((0, 0, 0), (0, 90 * k, 0)):
            sheet(bm, lambda u, v: ((u - .5) * (.98 - .20 * v), .05 + .20 * v + .006 * math.sin(u * 30), -(.49 - .105 * v ** .6)), 8, 3, (0, .4, -1), TR, two=False)
            for i in range(4): bx(bm, (-.285 + i * .19, .265 + .0 * i, -.384), (.18, .085 + (.03 if i % 2 else 0), .012), TR, (3, 0, r.uniform(-2, 2)), .003)
    for y in (.66, 1.36):                                           # paslanmis kusak, cirtli
        for k in range(4):
            with at((0, y, 0), (0, 90 * k, 0)): bx(bm, (0, 0, -(w / 2 + .012)), (w + .05, .045, .014), RU, b=.003); bx(bm, (.31, 0, -(w / 2 + .024)), (.05, .06, .02), RU, b=.004)
    # kunkler: pismis toprak, icleri isli
    def pot(x, z, r0, y, h):
        lathe(bm, (x, y, z), (x, y + h, z), [(r0 * 1.12, 0), (r0 * 1.12, h * .14), (r0 * .92, h * .24), (r0 * .84, h * .70), (r0 * .90, h * .76), (r0 * 1.02, h * .80), (r0 * 1.02, h * .97), (r0 * .97, h), (r0 * .80, h), (r0 * .74, h * .6)], 18, lambda i: DK if i >= 7 else RU); cy(bm, (x, y + h * .58, z), (x, y + h * .6, z), r0 * .76, n=18, mat=DK)
    pot(0, 0, .20, 1.95, .45); pot(.29, .27, .085, 1.92, .30); lathe(bm, (.29, 2.235, .27), (.29, 2.36, .27), [(.125, 0), (.13, .008), (.02, .085)], 12, TR); [cy(bm, (.29 + .06 * math.cos(a), 2.2, .27 + .06 * math.sin(a)), (.29 + .06 * math.cos(a), 2.25, .27 + .06 * math.sin(a)), .006, n=4, mat=TR, caps=False) for a in (.5, 2.6, 4.7)]
    return mb("SM_Up_Chimney", bm, ["Wall", "WallTrim", "Concrete", "Rust", "Dark", "Facade_Dark"])


def bench(bm, x, z, L, WO, r, back=0):
    with at((x, 0, z)):
        for k in range(3): bx(bm, (r.uniform(-.01, .01), .44, (k - 1) * .137), (L + r.uniform(-.03, .02), .038, .122), WO, (0, r.uniform(-.5, .5), r.uniform(-.3, .3)), .007, .003, r)
        for s in (-1, 1):
            q = s * (L / 2 - .17)
            for e in (-1, 1): bx(bm, (q, .205, e * .135), (.065, .43, .06), WO, (e * -5, 0, 0), 0)
            bx(bm, (q, .395, 0), (.06, .06, .38), WO, b=0); bx(bm, (q, .15, 0), (.04, .055, .30), WO, b=0)
        bx(bm, (0, .15, 0), (L - .38, .05, .04), WO, b=0)
        if back:
            for i, y in enumerate((.62, .745, .87)): bx(bm, (r.uniform(-.01, .01), y, back * (.205 + .017 * i)), (L + r.uniform(-.03, .02), .10, .026), WO, (back * 8, 0, r.uniform(-.4, .4)), .006, .003, r)
            for s in (-1, 1): bx(bm, (s * (L / 2 - .17), .66, back * .238), (.055, .58, .04), WO, (back * 8, 0, 0), .006)


def ball(bm, c, r, mat, n=6, m=4): lathe(bm, (c[0], c[1] - r, c[2]), (c[0], c[1] + r, c[2]), [(max(.002, r * math.sin(math.pi * k / m)), r - r * math.cos(math.pi * k / m)) for k in range(m + 1)], n, mat, False)


def civ_roof():
    bm = bmesh.new(); WO, BL, CR, RE, LA, TR, DK, SA = range(8); r = random.Random(17)
    # kilim: burusuk, seritli, sacakli
    def rug(u, v): c = max(0, u + v - 1.80) * 1.2; return -1.62 + 2.45 * u - .22 * c, .012 + .016 * abs(fbm((u * 4, 0, v * 3), 1, 2, 2)) + .22 * c * (1 - c), -.56 + 1.12 * v - .22 * c
    strip = [RE, CR, RE, BL, RE, RE, CR, RE, RE, BL, RE, CR, RE]
    sheet(bm, rug, 26, 4, (0, 1, 0), lambda i, j: strip[i // 2] if 0 < j < 3 else RE, two=False); sheet(bm, lambda u, v: (rug(u, 0)[0], rug(u, 0)[1] * v, -.561), 26, 1, (0, 0, -1), RE, two=False)
    for s, x in ((-1, -1.62), (1, .83)):
        for k in range(11): z = -.53 + k * .102; bx(bm, (x + s * .035, .008, z), (.08, .008, .034), CR, (0, r.uniform(-18, 18), 0), 0) if s < 0 or k < 9 else None
    bench(bm, -.55, .72, 1.75, WO, r, 1); bench(bm, -.35, -.82, 1.65, WO, r)
    boards(bm, (-.4, .0, -.06), (.80, .40, .52), WO, r, 3, DK, metal=TR, handle=SA)
    # masa ustu
    x, z, y = -.2, -.02, .428
    lathe(bm, (x, y, z), (x, y + .3, z), [(.085, 0), (.09, .03), (.062, .045)], 12, TR); lathe(bm, (x, y + .04, z), (x, y + .3, z), [(.05, 0), (.064, .05), (.064, .11), (.048, .165)], 12, LA); lathe(bm, (x, y + .2, z), (x, y + .34, z), [(.052, 0), (.088, .008), (.088, .02), (.04, .055), (.04, .075), (.05, .08), (.02, .095)], 10, TR)
    for k in range(4): t = k * math.pi / 2 + .4; rope(bm, [(x + q * math.cos(t), y + h, z + q * math.sin(t)) for q, h in ((.082, .03), (.082, .21))], .006, 4, TR, False)
    for h in (.12,): ring(bm, (x, y + h, z), .08, .005, "y", 12, 3, TR)
    ring(bm, (x, y + .235, z), .095, .006, "z", 10, 4, TR, (0, .5))
    for a, b, m in ((-.62, -.19, CR), (-.50, .12, BL), (-.05, -.2, RE)): lathe(bm, (a, y, b), (a, y + .1, b), [(.034, 0), (.038, .006), (.042, .09), (.036, .09), (.032, .03)], 8, lambda i, m=m: m if i < 2 else DK); ring(bm, (a - .045, y + .048, b), .024, .007, "z", 6, 3, m)
    lathe(bm, (-.68, y, .02), (-.68, y + .2, .02), [(.09, 0), (.105, .015), (.10, .10), (.108, .105), (.10, .118), (.03, .135), (.014, .137), (.02, .16), (.012, .168)], 12, TR); rope(bm, smooth([(-.58, y + .04, .02), (-.535, y + .06, .02), (-.52, y + .11, .02)], 3), [.02, .018, .016, .014, .012, .011, .010], 7, TR); ring(bm, (-.68, y + .10, .02), .10, .007, "z", 10, 4, DK, (0, .5))
    # tabure sandik + minderler, sirtliga atilmis battaniye
    with at((1.28, 0, -.1), (0, -8, 0)): boards(bm, (0, 0, 0), (.44, .375, .44), WO, r, 3, DK, metal=TR); bag(bm, (0, .425, 0), 0, r, BL, .47, .075, .45, 10, 0, False)
    bag(bm, (-1.12, .478, .71), 90, r, RE, .42, .05, .44, 10, 0, False); bag(bm, (.14, .478, -.82), 90, r, BL, .42, .05, .44, 10, 0, False)
    def throw(u, v):
        a = v * 1.12; x = -.02 + .52 * u + .02 * math.sin(a * 5); w_ = .014 * math.sin(u * 17 + a * 3) + .008 * math.sin(u * 31)
        if a < .46: return x, .47 + a, .72 + .165 + a * .13 + w_ - .012
        if a < .56: t = (a - .46) / .10 * math.pi; return x, .93 + .025 * math.sin(t), .72 + .245 - .035 * math.cos(t)
        return x, .93 - (a - .56) * (1 + .06 * math.sin(u * 6)), .72 + .29 + w_ + (a - .56) * -.05
    sheet(bm, throw, 8, 12, (0, 0, -1), lambda i, j: CR if j in (2, 10) else RE if j in (4, 8) else BL, th=.012)
    # erzak: sandiklar, cuval, bidonlar
    with at((.92, 0, .86), (0, 6, 0)): boards(bm, (0, 0, 0), (.56, .36, .40), WO, r, 3, DK, metal=TR, handle=SA)
    with at((.90, .39, .87), (0, -11, 0)):
        boards(bm, (0, 0, 0), (.42, .20, .32), WO, r, 2, DK, top=False); [ball(bm, (-.13 + .13 * (k % 3), .20 + r.uniform(-.01, .02), -.075 + .13 * (k // 3)), .066, RE if k % 4 else CR, 6, 3) for k in range(6)]
    for z in (.55, .90):
        lathe(bm, (1.46, 0, z), (1.46, .5, z), [(.13, 0), (.14, .02), (.14, .17), (.132, .19), (.14, .21), (.14, .37), (.10, .42), (.05, .435), (.056, .465), (.056, .50)], 10, lambda i: BL if i < 7 else CR); ring(bm, (1.46, .44, z), .07, .009, "x", 8, 4, BL, (0, .5))
    bag(bm, (1.14, .13, 1.12), 20, r, SA, .42, .26, .26)
    # tente: direkler arasinda gerilmis, kenarlari kavisli, ortasi sarkik; dikisli seritler
    X, Z0, Z1, HF, HB = 1.68, .08, 1.2, 2.32, 1.92; NU, NV = 24, 6
    def cloth(u, v):
        eu, ev = 4 * u * (1 - u), 4 * v * (1 - v); x = -X + 2 * X * u; z = Z0 + (Z1 - Z0) * v; ridge = .0
        x += (.10 * ev) * (1 - 2 * u) * (1 if True else 0); z += .075 * eu * (1 - 2 * v)                      # kenar yayi
        y = HF + (HB - HF) * v - .10 * eu * (1 - .35 * ev) - .09 * eu * ev - .05 * ev
        y += .012 * math.sin(u * math.pi * 13 + v * 2) * (1 - ev * .4) * eu + .010 * fbm((u * 7, 0, v * 4), 1, 4, 3)   # gergi kirisigi
        return x, y, z
    band = lambda i: CR if (i // 2) % 4 in (1,) else BL
    sheet(bm, cloth, NU, NV, (0, 1, 0), lambda i, j: band(i), th=.012)
    lift = lambda p, d=.008: (p[0], p[1] + d, p[2])
    for i in [q for q in range(2, NU, 2) if band(q) != band(q - 1)]: rope(bm, [lift(cloth(i / NU, j / NV), .003) for j in range(NV + 1)], .007, 3, band(i), False)      # dikis
    for v in (0, 1): rope(bm, [cloth(i / NU, v) for i in range(NU + 1)], .013, 4, SA, False)
    for u in (0, 1): rope(bm, [cloth(u, j / NV) for j in range(NV + 1)], .013, 4, SA, False)
    S = 12; K = 4                                                    # dalgali etek: serit basina bir yarim daire
    def val(u, v):
        p = cloth(u, 0); q = (u * S) % 1 if u < 1 else 0; drop = .085 + .10 * math.sin(q * math.pi) ** .6; return p[0], p[1] - drop * v, p[2] - .012 - .022 * v * math.sin(u * 23) - .012 * v
    sheet(bm, val, S * K, 1, (0, 0, -1), lambda i, j: band(min(NU - 1, int((i + .5) / (S * K) * NU))), th=.008); 
    for x, z, h in ((-X, Z0, HF), (X, Z0, HF), (-X, Z1, HB), (X, Z1, HB)):                                              # direk, ayak, gergi ipi, kazik
        s = 1 if x > 0 else -1; lathe(bm, (x, 0, z), (x, h + .09, z), [(.038, 0), (.034, h * .5), (.030, h + .06), (.018, h + .09)], 8, WO); ring(bm, (x, h, z), .036, .018, "y", 8, 4, SA)
        lathe(bm, (x, 0, z), (x, .3, z), [(.115, 0), (.13, .222), (.138, .235), (.115, .235), (.112, .20)], 9, DK); cy(bm, (x, .19, z), (x, .205, z), .122, n=8, mat=SA)
        e = (s * 1.76, .02, -.42) if z == Z0 else (s * 1.76, .02, 1.30)
        if z == Z1: e = (s * 1.76, .02, .72)
        rope(bm, sag((x, h, z), (e[0], .10, e[2]), .03, 3), .008, 4, SA, False); bx(bm, (e[0], .02, e[2]), (.09, .03, .12), TR, b=0); bx(bm, (e[0], .065, e[2]), (.014, .07, .05), TR, b=0); bx(bm, (e[0], .30, e[2] + (z - e[2]) * .09), (.02, .06, .014), WO, b=0)
    line = [V(cloth(i / 36, 0)) + V((0, -.12 - .10 * abs(math.sin(i / 36 * math.pi * 3)), -.055)) for i in range(37)]; rope(bm, line[::2], .006, 3, DK)
    for i in (4, 8, 16, 20, 28, 32):
        p = line[i]; cy(bm, p, p - V((0, .045, 0)), .013, n=6, mat=DK); lathe(bm, p - V((0, .04, 0)), p - V((0, .2, 0)), [(.012, 0), (.032, .045), (.022, .08), (.004, .09)], 6, LA, False)
    return mb("SM_Up_CivRoof", bm, ["Wood", "ClothBlue", "ClothCream", "Awning", "Lamp", "WallTrim", "Dark", "Sand"])


def laundry():
    bm = bmesh.new(); WO, TR, BL, CR, RE, CA, CN = range(7); r = random.Random(12); H0 = 1.95
    for s in (-1, 1):
        x = s * 1.5
        with at((x, 0, 0), (0, 0, s * -1.2)):
            lathe(bm, (0, .0, 0), (0, 2.12, 0), [(.046, 0), (.042, 1.0), (.038, 2.08), (.024, 2.12)], 10, WO); bx(bm, (0, H0, 0), (.055, .06, .86), WO, b=.008); rope(bm, [(0, 1.62, 0), (0, H0 - .02, -.30)], .018, 6, WO); rope(bm, [(0, 1.62, 0), (0, H0 - .02, .30)], .018, 6, WO); ring(bm, (0, H0, 0), .05, .012, "y", 10, 4, CA); ring(bm, (0, H0 - .025, 0), .05, .012, "y", 10, 4, CA)
            for z in (-.34, .34): ring(bm, (0, H0 + .035, z), .02, .006, "x", 8, 4, TR)
        lathe(bm, (x, 0, 0), (x, .3, 0), [(.145, 0), (.15, .01), (.17, .24), (.18, .245), (.18, .265), (.165, .265), (.155, .22)], 16, TR); cy(bm, (x, .20, 0), (x, .235, 0), .16, n=16, mat=CN); ring(bm, (x, .20, 0), .178, .006, "x", 8, 4, TR, (0, .5))
    ln = lambda x: H0 + .035 - .11 * (1 - (x / 1.5) ** 2)
    for z in (-.34, .34): rope(bm, [(x, ln(x), z) for x in [-1.5 + .25 * k for k in range(13)]], .007, 5, CR)
    def peg(x, z): bx(bm, (x, ln(x) - .012, z - .014), (.018, .085, .012), WO, (6, 0, r.uniform(-8, 8)), 0); bx(bm, (x, ln(x) - .012, z + .014), (.018, .085, .012), WO, (-6, 0, r.uniform(-8, 8)), 0)
    def hang(x, z, w, h, m, seed, shape, pegs, nu=14, nv=12, A=.055, th=.014, skip=None, stripe=None):
        """shape(a -1..1, d 0..1) -> (x carpani, ek dusus). Kivrimlar mandallarda toplanir, asagi inince acilir."""
        def P(u, v):
            a, d = 2 * u - 1, 1 - v; k, ex = shape(a, d); X_ = x + a * w / 2 * k; near = min(abs(a - p) for p in pegs); slack = .045 * min(1, near * 2.2) * max(0, 1 - d * 2.5)
            q = d ** .7; f = math.sin(a * 6.5 + seed) * .6 + math.sin(a * 13 + seed * 2.3 + d * 1.5) * .4 * (1 - .4 * d); return X_ + .012 * math.sin(d * 7 + seed) * d, ln(X_) - slack - d * h - ex, z + A * q * f + .10 * d * d * math.sin(seed) * h + .008 * fbm((a * 3, d * 4, seed), 1, 3, 2)
        sheet(bm, P, nu, nv, (0, 0, -1), (lambda i, j: stripe if stripe is not None and j in (1, 2, 9) else m), th=th, rim=True, skip=skip)
        for p in pegs: peg(x + p * w / 2 * shape(p, 0)[0], z)
    rect = lambda a, d: (1 - .04 * d, .03 * a * a * d)
    def shirt(a, d):                                                 # govde + yana inen kollar
        if d < .34: return 1, .10 * max(0, abs(a) - .5) + (.035 if abs(a) < .2 and d < .05 else 0)
        return .58 + .03 * d, 0
    def trouser(a, d): return (.92 + .10 * d if d > .25 else .92), 0
    # carsaf: ipin ustunden katli (arkada kisa kat)
    hang(-.93, -.34, .98, 1.16, CR, .6, rect, (-.92, 0, .92), 14, 11, .06, stripe=BL)
    sheet(bm, lambda u, v: (-.93 + (u - .5) * .98, ln(-.93 + (u - .5) * .98) - .03 * abs(math.sin(u * math.tau)) - v * .42, -.34 + .03 + .02 * math.sin(u * 15) * v), 12, 4, (0, 0, 1), CR, two=False)
    hang(-.02, -.34, .78, .80, BL, 2.4, shirt, (-.80, .80), 16, 12, .035, skip=lambda i, j: j == 11 and i in (7, 8))
    hang(.62, -.34, .40, .98, CA, 4.1, trouser, (-.8, .8), 12, 14, .028, skip=lambda i, j: j < 9 and i in (5, 6))
    hang(1.13, -.34, .46, .62, RE, 1.3, rect, (-.85, .85), 10, 8, .04, stripe=CR)
    hang(-1.0, .34, .74, .78, RE, 3.2, shirt, (-.80, .80), 16, 12, .035, skip=lambda i, j: j == 11 and i in (7, 8))
    hang(-.12, .34, .92, 1.22, BL, 5.0, rect, (-.92, 0, .92), 14, 11, .065, stripe=CR)
    def dress(a, d): return ((1, .08 * max(0, abs(a) - .5)) if d < .2 else (.50 + .42 * (d - .2), .02 * math.sin(a * 9)))
    hang(.72, .34, .62, 1.02, CR, .9, dress, (-.7, .7), 14, 14, .04, skip=lambda i, j: j == 13 and i in (6, 7))
    for k in range(2): hang(1.18 + .15 * k, .34, .09, .30, CA if k else RE, 1 + k, lambda a, d: (1, 0) if d < .7 else (1.25, 0), (0,), 3, 5, .01)         # corap
    # sepet: hasir orgu, icinde camasir
    lathe(bm, (.75, 0, -.02), (.75, .3, -.02), [(.17, 0), (.18, .01), (.225, .25), (.24, .255), (.24, .275), (.22, .275), (.20, .20)], 18, WO)
    for k in range(5): ring(bm, (.75, .035 + k * .045, -.02), .188 + .0085 * k, .010, "y", 14, 3, WO)
    for s in (-1, 1): ring(bm, (.75 + s * .235, .27, -.02), .05, .010, "x", 8, 4, WO, (0, .5))
    for k, (dx, dz, m) in enumerate(((-.06, .03, CR), (.07, -.03, BL), (.0, .07, RE))): bag(bm, (.75 + dx, .265 + .02 * k, -.02 + dz), 50 * k, r, m, .27, .12, .20, 10, .03, False)
    return mb("SM_Up_Laundry", bm, ["Wood", "WallTrim", "ClothBlue", "ClothCream", "Awning", "Canvas", "Concrete"], 60)


def planters():
    bm = bmesh.new(); WO, SO, LF, RE, BL, TR = range(6); r = random.Random(21)
    def crate(xc, zc, w, d, h, n):
        with at((xc, 0, zc)):
            hb = (h - .05 - .014 * (n - 1)) / n
            for k in range(n):
                y = .05 + hb / 2 + k * (hb + .014)
                for g in (-1, 1): bx(bm, (r.uniform(-.006, .006), y, g * d / 2), (w + r.uniform(-.02, .012), hb, .026), WO, (r.uniform(-1, 1), 0, r.uniform(-.5, .5)), .006, .004, r); bx(bm, (g * w / 2, y, 0), (.026, hb, d - .01), WO, (0, 0, r.uniform(-1, 1)), .006, .004, r)
            for a in (-1, 1):
                for b in (-1, 1): bx(bm, (a * (w / 2 + .004), h / 2 + .02, b * (d / 2 + .004)), (.062, h + .04, .062), WO, (0, 0, r.uniform(-1, 1)), .007); bx(bm, (a * (w / 2 - .06), h * .72, b * (d / 2 + .018)), (.10, .035, .008), TR, b=0)
            for g in (-1, 1): bx(bm, (0, h * .55, g * (d / 2 + .018)), (.055, h * .92, .022), WO, b=.005)
            bx(bm, (0, h / 2, 0), (w - .02, h - .07, d - .02), SO, b=0)
            sheet(bm, lambda u, v: ((u - .5) * (w - .03), h - .035 + .035 * math.sin(v * math.pi) + .028 * fbm((u * 9, xc, v * 5), 1, 2, 3), (v - .5) * (d - .03)), 16, 5, (0, 1, 0), SO, two=False)
    crate(0, -.27, 1.90, .36, .30, 3); crate(-.31, .25, 1.30, .37, .42, 4)
    for i in range(6):                                              # marul: icten disa acilan yapraklar
        x = -.79 + i * .316; s = r.uniform(.85, 1.15)
        for k in range(11): q = k / 10; leaf(bm, (x, .285, -.27 + r.uniform(-.015, .015)), k * 137 + r.uniform(-12, 12), 22 + 56 * q, (.20 - .06 * q) * s, (.17 - .05 * q) * s, LF, 2, .30)
    for i in range(4):                                              # domates: kazik, ip, uclu yaprak, salkim
        x = -.80 + i * .325; top = (1.30, 1.18, 1.32, 1.22)[i]; lean = r.uniform(-.03, .03); lathe(bm, (x, .25, .27), (x + lean, top, .27), [(.013, 0), (.011, top - .25)], 6, WO)
        rope(bm, smooth([(x + .02, .38, .25), (x - .02, .6, .255), (x + .025 + lean * .5, .85, .25), (x + lean, top - .08, .255)], 3), .008, 5, LF)
        for k in range(9):
            t = k / 8; a = k * 137 + i * 47; L = .20 * (1.1 - .5 * t); c = math.cos(math.radians(a)); s = math.sin(math.radians(a)); p = (x + lean * t, .52 + (top - .60) * t, .25); q = (p[0] + c * L * .55, p[1] + .01, p[2] + s * L * .45); leaf(bm, p, a, 8, L * 1.15, .085, LF, 2, .45); leaf(bm, q, a + 55, 0, L * .62, .075, LF, 2, .4); leaf(bm, q, a - 55, 0, L * .62, .075, LF, 2, .4)
        for k in range(5): t = r.uniform(0, 6.28); ball(bm, (x + .085 * math.cos(t), r.uniform(.56, .98), .25 + .085 * math.sin(t)), r.uniform(.030, .042), RE, 7, 4)
        if i: rope(bm, sag((x - .325, .78, .27), (x, .78, .27), .01, 2), .004, 3, TR, False)
    lathe(bm, (.62, 0, .27), (.62, .4, .27), [(.17, 0), (.18, .012), (.18, .10), (.172, .11), (.18, .12), (.18, .22), (.172, .23), (.18, .24), (.18, .32), (.19, .325), (.19, .34), (.17, .34), (.165, .28)], 18, BL); cy(bm, (.62, .28, .27), (.62, .305, .27), .168, n=18, mat=SO)      # varil saksi
    for k in range(14): leaf(bm, (.62 + r.uniform(-.03, .03), .30, .27), k * 137, 82 - 4.2 * k, .46 - .014 * k, .075, LF, 3, .30)
    # sulama kovasi
    with at((.90, 0, .12), (0, 35, 0)):
        lathe(bm, (0, 0, 0), (0, .2, 0), [(.07, 0), (.075, .01), (.068, .16), (.074, .165), (.074, .175), (.062, .175), (.06, .13)], 14, TR); cy(bm, (0, .12, 0), (0, .132, 0), .064, n=14, mat=SO); ring(bm, (0, .165, 0), .068, .007, "x", 8, 4, TR, (0, .5))
    return mb("SM_Up_Planters", bm, ["Wood", "Dark", "Foliage", "Awning", "ClothBlue", "WallTrim"], 60)


# ------------------------------------------------------------------ baraka
def strip_leaf(bm, p, d, n, L, Wd, mat, r):
    """Kamuflaj seridi: aga bagli ucu dar, sarkan ucu genis ve egri kesik bez parcasi; iki yuzlu (4 ucgen)."""
    p, d, n = V(p), V(d).normalized(), V(n).normalized(); s = d.cross(n).normalized(); drop = V((0, -L * r.uniform(.05, .40), 0)); e = p + d * L + drop + n * L * r.uniform(-.1, .15); t = r.uniform(-.35, .35)
    q = [p - s * Wd * .30, p + s * Wd * .30, e + s * Wd * .5 + d * Wd * t, e - s * Wd * .5 - d * Wd * t + n * Wd * r.uniform(-.4, .4)]; f0 = W(n) - W((0, 0, 0))
    for back in (0, 1):
        f = bm.faces.new([bm.verts.new(W(x)) for x in q]); f.material_index = mat; f.normal_update()
        if (f.normal.dot(f0) < 0) != bool(back): f.normal_flip()


def roof_post():
    bm = bmesh.new(); SA, CA, OL, TR, WO, HZ, DK = range(7); r = random.Random(31); hh = .215; j = lambda a=.012: r.uniform(-a, a)
    for k in range(4):
        y = .118 + k * hh; odd = k % 2
        for x in ([-.78, -.26, .26, .78] if odd else [-1.04, -.52, 0, .52, 1.04]):
            if k == 3 and abs(x) < .5: continue                     # mazgal boslugu
            bag(bm, (x + j(), y + j(.006), -.6 + j(.018)), r.uniform(-5, 5) + (180 if r.random() < .5 else 0), r, SA, N=BN, droop=.03 if k else .004, L=.565, tie=k > 0)
        for g in (-1, 1):
            for z in ([-.53, -.01, .51] if odd else [-.15, .37]): bag(bm, (g * 1.1 + j(), y + j(.006), z + j()), (90 if z < .3 or r.random() < .5 else -90) + r.uniform(-5, 5), r, SA, N=BN, droop=.03 if k else .004, L=.565, tie=k > 0)
    # ag: direklerden sarkan halat izgara, uzerinde uc tonda kumas dilleri; arkada yere dogru dokulur
    X, Z0, Z1, HF, HB = 1.33, .1, .82, 2.45, 2.02
    def net(u, v):
        eu = 4 * u * (1 - u); t = min(1, v / .66); d = max(0, v - .66) / .34; ev = 4 * t * (1 - t); wave = .05 * fbm((u * 5, 0, v * 4), 1, 5, 3)
        x = -X + 2 * X * u + (.07 * ev) * (1 - 2 * u) * (1 - d); z = Z0 + (Z1 - Z0) * t + .05 * eu * (1 - 2 * t) + .05 * math.sin(u * 9 + 1) * d + .05 * d
        return x, HF + (HB - HF) * t - .13 * eu - .12 * eu * ev - d * (.62 + .10 * math.sin(u * 8)) + wave * min(1, 4 * eu), z
    for i in range(8): u = i / 7; rope(bm, [net(u, k / 7) for k in range(8)], .012 if i in (0, 7) else .006, 4 if i in (0, 7) else 3, CA, False)
    for k in range(6): v = k / 5; rope(bm, [net(i / 10, v) for i in range(11)], .014 if k in (0, 5) else .006, 4 if k in (0, 5) else 3, CA, False)
    for a in range(29):
        for b in range(16):
            u, v = min(.97, max(.03, (a + .5 + r.uniform(-.55, .55)) / 29)), min(.99, max(.01, (b + .5 + r.uniform(-.55, .55)) / 16)); p = V(net(u, v)); du = V(net(min(1, u + .02), v)) - V(net(u - .01, v)); dv = V(net(u, min(1, v + .02))) - V(net(u, v - .01)); n = dv.cross(du).normalized(); n = n if n.y > 0 or v > .7 and n.z > 0 else -n
            if fbm((u * 6, 2, v * 5), 1, 3, 2) < -.36: continue                                             # seyrek yer
            t = r.uniform(0, math.tau); d = du.normalized() * math.cos(t) + dv.normalized() * math.sin(t); m = fbm((u * 4.2, 0, v * 3.4), 1, 9, 2) + r.uniform(-.22, .22); strip_leaf(bm, p + n * r.uniform(-.012, .02), d, n, r.uniform(.13, .25), r.uniform(.07, .12), CA if m < .10 else OL if m < .40 else SA, r)
    for x, z, h in ((-X, Z0, HF), (X, Z0, HF), (-X, Z1, HB), (X, Z1, HB)):
        s = 1 if x > 0 else -1; lathe(bm, (x, 0, z), (x, h + .1, z), [(.030, 0), (.030, h * .52), (.036, h * .52 + .005), (.036, h * .52 + .07), (.024, h * .52 + .075), (.024, h + .08), (.03, h + .085), (.03, h + .1)], 8, TR); bx(bm, (x, .012, z), (.17, .022, .17), TR, b=.004); ring(bm, (x, h - .01, z), .030, .014, "y", 8, 3, CA)
    for z, h in ((Z0, HF), (Z1, HB)): cy(bm, (-X, h + .05, z), (X, h + .05, z), .014, n=6, mat=TR)
    # icerisi: mermi sandigi, telsiz, palet
    with at((.62, 0, .52), (0, -6, 0)):
        bx(bm, (0, .15, 0), (.50, .27, .28), OL, b=.012); bx(bm, (0, .30, 0), (.53, .05, .31), OL, b=.012); bx(bm, (0, .16, -.143), (.18, .09, .008), HZ, b=0); [bx(bm, (s * .17, .26, -.152), (.035, .09, .018), TR, b=.004) for s in (-1, 1)]; [ring(bm, (s * .265, .17, 0), .05, .009, "x", 7, 4, CA, (.5, 1)) for s in (-1, 1)]
    for k in range(4): bx(bm, (-.62, .085, .36 + k * .10), (.62, .022, .082), WO, (0, r.uniform(-1, 1), 0), .004, .003, r)
    for q in (-.26, .26): bx(bm, (-.62 + q, .037, .51), (.06, .075, .40), WO, b=.005)
    with at((-.62, .10, .52), (0, 8, 0)):
        bx(bm, (0, .14, 0), (.34, .27, .22), OL, b=.012); bx(bm, (0, .14, -.115), (.29, .21, .012), DK, b=.004); [cy(bm, (-.09 + .09 * k, .19, -.12), (-.09 + .09 * k, .19, -.14), .022, n=8, mat=TR) for k in range(3)]; bx(bm, (.0, .10, -.122), (.20, .05, .008), OL, b=0)
        rope(bm, [(.12, .27, .05), (.125, .7, .05), (.14, 1.18, .055)], [.008, .006, .003], 5, TR); rope(bm, smooth([(-.13, .10, -.13), (-.20, .03, -.17), (-.24, .10, -.10), (-.21, .20, -.02)], 3), .008, 4, DK)
    return mb("SM_Up_RoofPost", bm, ["Sand", "Canvas", "Olive", "WallTrim", "Wood", "Hazard", "Dark"], 60)


def ammo():
    bm = bmesh.new(); OL, WO, TR, HZ, DK, CA = range(6); r = random.Random(41)
    def mil(c, s, yaw=0):
        """Uzun cephane sandigi: pahli govde, kapak, kusak citalari, mandal, mentese, halat kulp, etiket."""
        w, h, d = s
        with at(c, (0, yaw, 0)):
            bx(bm, (0, -.04, 0), (w - .02, h - .08, d - .02), OL, b=.008); bx(bm, (0, h / 2 - .038, 0), (w + .012, .066, d + .012), OL, b=.010); bx(bm, (0, h / 2 - .078, 0), (w - .035, .012, d - .035), DK, b=0)
            for g in (-1, 1):
                q = g * w * .31; bx(bm, (q, -.045, 0), (.07, h - .10, d + .022), OL, b=.007); bx(bm, (q, h / 2 + .004, 0), (.07, .022, d + .02), OL, b=.006)
                bx(bm, (q, h / 2 - .085, -d / 2 - .016), (.045, .11, .014), TR, b=.004); bx(bm, (q, h / 2 - .065, -d / 2 - .026), (.028, .035, .016), TR, b=.004); bx(bm, (q, h / 2 - .06, d / 2 + .012), (.09, .07, .012), TR, b=.003)
                bx(bm, (g * (w / 2 - .004), h * .04, 0), (.022, .05, d * .74), OL, b=.005); rope(bm, smooth([(g * (w / 2 + .004), .045, -d * .24), (g * (w / 2 + .035), .0, -d * .17), (g * (w / 2 + .042), -.03, 0), (g * (w / 2 + .035), .0, d * .17), (g * (w / 2 + .004), .045, d * .24)], 2), .012, 6, CA)
                for b in (-1, 1): bx(bm, (g * (w / 2 - .018), -h / 2 + .035, b * (d / 2 - .010)), (.07, .07, .010), TR, b=.003)
            bx(bm, (0, -.05, -d / 2 + .006), (w * .24, h * .22, .008), HZ, b=0); bx(bm, (0, -.05, -d / 2 + .0035), (w * .27, h * .30, .008), DK, b=0)
    for k in (-1, 0, 1): bx(bm, (0, .045, k * .40), (1.34, .09, .09), WO, (0, r.uniform(-.6, .6), 0), .008, .004, r)
    for k in range(7): bx(bm, (-.575 + k * .1917, .101, 0), (.15, .022, .97 + r.uniform(-.02, .01)), WO, (0, r.uniform(-1, 1), 0), .005, .004, r)
    mil((-.02, .275, -.24), (1.18, .32, .42), 1); mil((.02, .275, .24), (1.18, .32, .42), -2); mil((-.12, .60, .02), (1.0, .31, .42), 5)
    with at((.14, .775, .05), (0, -14, 0)): boards(bm, (0, 0, 0), (.48, .30, .36), WO, r, 3, DK, metal=TR, handle=CA)
    with at((-.36, .765, -.02), (0, 8, 0)):                          # acik mermi kutusu
        for g in (-1, 1): bx(bm, (g * .135, .095, 0), (.014, .19, .20), OL, b=.004); bx(bm, (0, .095, g * .10), (.284, .19, .014), OL, b=.004); bx(bm, (0, .16, g * .108), (.25, .014, .010), OL, b=.003)
        bx(bm, (0, .06, 0), (.26, .11, .19), DK, b=0); bx(bm, (0, .275, .148), (.30, .20, .022), OL, (12, 0, 0), .006); bx(bm, (0, .365, .155), (.12, .012, .028), TR, b=.003); cy(bm, (-.14, .185, .115), (.14, .185, .115), .009, n=6, mat=TR)
        for i in range(8):
            for k in range(2): p = V((-.112 + i * .032, .11, -.045 + k * .075)); lathe(bm, p, p + V((0, .11, 0)), [(.0125, 0), (.0125, .058), (.008, .068), (.008, .078), (.002, .105)], 6, lambda i_: HZ if i_ < 2 else TR, False)
        rope(bm, [(-.10, .175, -.07), (.02, .182, -.105), (.06, .12, -.125), (.09, .03, -.125), (.13, .012, -.15)], .012, 5, HZ)
    for q in (-.36, .34):                                           # kolon + toka
        path = [(.10, -.468), (.30, -.468), (.443, -.462), (.452, -.40), (.448, 0), (.452, .40), (.443, .466), (.30, .47), (.10, .47)]; sheet(bm, lambda u, v: (q + (u - .5) * .045, *path[round(v * 8)]), 1, 8, (0, 1, -.2), CA, two=False); bx(bm, (q, .30, -.474), (.065, .06, .014), TR, b=.004)
    return mb("SM_Up_AmmoCrates", bm, ["Olive", "Wood", "WallTrim", "Hazard", "Dark", "Canvas"])


def lights():
    """Cati kenari projektoru: agirlikli ayak, catal, sogutmali govde, kapakli sicak lamba. Mercek LIGHT noktasinda."""
    bm = bmesh.new(); TR, ST, LA, DK, RB, CN = range(6); r = random.Random(2)
    bx(bm, (0, .02, .04), (.46, .035, .09), TR, b=.006); bx(bm, (0, .02, .04), (.09, .036, .46), TR, b=.006); [paver(bm, (s * .16, .075, .04), r, CN, (.17, .075, .30)) for s in (-1, 1)]
    lathe(bm, (0, .03, .04), (0, .62, .04), [(.06, 0), (.06, .02), (.026, .03), (.026, .50), (.045, .505), (.045, .56), (.03, .575)], 12, TR); cy(bm, (0, .10, .22), (0, .42, .05), .012, n=6, mat=TR)
    rope(bm, [(-.24, .82, 0), (-.24, .66, 0), (-.22, .625, 0), (.22, .625, 0), (.24, .66, 0), (.24, .82, 0)], .016, 6, TR)
    with at((0, .82, 0), (32, 0, 0)):                                 # -Z'ye 32 derece asagi
        bx(bm, (0, 0, -.02), (.42, .30, .17), ST, b=.02); bx(bm, (0, 0, -.115), (.46, .34, .03), TR, b=.008); bx(bm, (0, 0, -.128), (.39, .27, .012), LA, b=0)
        for x in (-.13, 0, .13): cy(bm, (x, -.15, -.145), (x, .15, -.145), .005, n=4, mat=TR, caps=False)
        cy(bm, (-.21, 0, -.145), (.21, 0, -.145), .005, n=4, mat=TR, caps=False)
        for i in range(9): bx(bm, (-.16 + i * .04, 0, .10), (.012, .25, .09), ST, b=0)
        bx(bm, (0, .185, -.20), (.46, .014, .20), TR, (-12, 0, 0), .004); [bx(bm, (s * .232, .10, -.18), (.012, .19, .14), TR, b=.003) for s in (-1, 1)]
        for s in (-1, 1): drum(bm, (s * .215, 0, 0), (s * .275, 0, 0), .035, 10, DK, .006)
        bx(bm, (0, -.03, .165), (.14, .12, .05), DK, b=.01)
    rope(bm, smooth([(0, .84, .19), (.03, .70, .24), (.05, .50, .12), (.035, .30, .085), (.05, .10, .10), (.09, .022, .24), (.2, .014, .34)], 3), .012, 6, RB)
    return mb("SM_Up_Lights", bm, ["WallTrim", "WallSteel", "Lamp", "Dark", "Rubber", "Concrete"])


# ------------------------------------------------------------------ afis dokulari (numpy)
TW, TH, SS = 1024, 2388, 2
PX = TW / 3.                                                       # piksel / metre


def png(path, a):
    """a: (y, x, 3) uint8, ust satir once."""
    h, w, _ = a.shape; ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    raw = np.concatenate([np.zeros((h, 1), np.uint8), a.reshape(h, -1)], 1).tobytes()
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 7)) + ch(b"IEND", b""))


def vnoise(rng, ny, nx, octaves=4):
    """0..1 yumusak deger gurultusu; ny, nx ilk oktav hucre sayisi."""
    out = 0; amp = 1; tot = 0
    for _ in range(octaves):
        g = rng.random((ny + 2, nx + 2)); y = np.linspace(0, ny, TH, endpoint=False); x = np.linspace(0, nx, TW, endpoint=False); iy, ix = y.astype(int), x.astype(int); fy, fx = (y - iy)[:, None], (x - ix)[None]; fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
        a, b, c, d = g[iy][:, ix], g[iy][:, ix + 1], g[iy + 1][:, ix], g[iy + 1][:, ix + 1]; out = out + amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy); tot += amp; amp *= .5; ny *= 2; nx *= 2
    return out / tot


def blur(a, r):
    k = np.exp(-.5 * (np.arange(-2 * r, 2 * r + 1) / r) ** 2); k /= k.sum(); p = 2 * r
    for ax in (0, 1): q = np.pad(a, [(p, p) if i == ax else (0, 0) for i in range(2)], mode="edge"); a = sum(w * np.take(q, np.arange(i, i + a.shape[ax]), ax) for i, w in enumerate(k))
    return a


step = lambda a, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((a - lo) / (hi - lo), 0, 1))
X, Y = np.meshgrid((np.arange(TW * SS) + .5) / (TW * SS) * 3 - 1.5, 7 - (np.arange(TH * SS) + .5) / (TH * SS) * 7)   # metre: x -1.5..1.5, y 0..7


def poly(P, x=None, y=None, grow=0.):
    """Cokgen maskesi (cift-tek kurali); grow > 0 kenari o kadar disari tasirir."""
    x = X if x is None else x; y = Y if y is None else y; ins = np.zeros(x.shape, bool); d2 = np.full(x.shape, 1e9) if grow else None
    for (ax, ay), (bx_, by) in zip(P, P[1:] + P[:1]):
        if ay != by: ins ^= ((ay > y) != (by > y)) & (x < (bx_ - ax) * (y - ay) / (by - ay) + ax)
        if grow: t = np.clip(((x - ax) * (bx_ - ax) + (y - ay) * (by - ay)) / ((bx_ - ax) ** 2 + (by - ay) ** 2), 0, 1); d2 = np.minimum(d2, (x - ax - t * (bx_ - ax)) ** 2 + (y - ay - t * (by - ay)) ** 2)
    return ins | (d2 < grow * grow) if grow else ins


disc = lambda cx, cy_, r: (X - cx) ** 2 + (Y - cy_) ** 2 < r * r
rect_ = lambda x0, x1, y0, y1: (X > x0) & (X < x1) & (Y > y0) & (Y < y1)
star = lambda cx, cy_, R, k=.42: [(cx + (R if i % 2 == 0 else R * k) * math.sin(i * math.pi / 5), cy_ + (R if i % 2 == 0 else R * k) * math.cos(i * math.pi / 5)) for i in range(10)]
RIFLE = [(-1.25, .10), (-1.25, -.20), (-1.1, -.22), (-.72, -.08), (-.52, -.08), (-.60, -.34), (-.44, -.37), (-.32, -.09), (-.10, -.09), (-.06, -.30), (.04, -.50), (.20, -.44), (.12, -.26), (.10, -.09), (.62, -.08), (.62, -.03), (1.3, -.03), (1.3, .05), (1.08, .05), (1.06, .17), (.99, .17), (.97, .05), (.62, .07), (.2, .10), (.1, .19), (-.3, .19), (-.38, .10)]


def emblem_barracks():
    m = poly(star(0, 5.75, .72)) & ~(poly(star(0, 5.75, .60)) & ~poly(star(0, 5.75, .55)))                                    # yildizda ince ic kontur
    c, s = math.cos(math.radians(50)), math.sin(math.radians(50)); k = 1.12
    for g in (1, -1):
        x, y = g * X / k, (Y - 3.98) / k; lx, ly = x * c + y * s + .38, -x * s + y * c; m &= ~poly(RIFLE, lx, ly, .055); q = poly(RIFLE, lx, ly)
        for a, b, w in ((-.30, .10, .012), (.18, .60, .012)): q &= ~((lx > a) & (lx < b) & (np.abs(ly - .02) < w))                                              # govde cizgisi
        m |= q
    for i in range(3): y0 = 1.62 - i * .42; m |= poly([(-1.0, y0 - .42), (0, y0 + .18), (1.0, y0 - .42), (1.0, y0 - .66), (0, y0 - .06), (-1.0, y0 - .66)])
    return [(m, (.70, .67, .51))]


def emblem_civil():
    blue = rect_(-2, 2, 6.0, 7) | rect_(-2, 2, 5.72, 5.86) | rect_(-2, 2, 0, 1.15) | rect_(-2, 2, 1.29, 1.43)
    h = poly([(-1.28, 3.92), (0, 5.3), (1.28, 3.92), (1.06, 3.72), (0, 4.86), (-1.06, 3.72)]) | rect_(.62, .86, 4.25, 5.12); h |= rect_(-.98, -.80, 2.0, 3.95) | rect_(.80, .98, 2.0, 3.95) | rect_(-.98, .98, 1.86, 2.04)
    def man(x, y, s): return disc(x, y + 1.12 * s, .23 * s) | ((Y < y + .84 * s) & (Y > y) & (np.abs(X - x) < .34 * s) & ((np.abs(X - x) < .16 * s) | (Y < y + .66 * s) | ((np.abs(X - x) - .16 * s) ** 2 + (Y - y - .66 * s) ** 2 < (.18 * s) ** 2)))
    p = man(-.41, 2.04, 1.12) | man(.41, 2.04, 1.03); kid = man(0, 2.04, .70); ring_ = disc(0, 2.824, .23) | ((np.abs(X) < .31) & (Y < 2.62)) | disc(0, 2.62, .31) & (Y < 2.75)
    return [(blue | h | kid, (.135, .245, .375)), (p & ~ring_, (.60, .31, .16))]


def emblem_tech():
    cx, cy_ = 0, 4.3; r = np.hypot(X - cx, Y - cy_); a = np.arctan2(Y - cy_, X - cx); tooth = np.cos(a * 12) > .05
    m = (r < 1.13) & (r > .92) | (r < 1.32) & (r > 1.0) & tooth; m &= ~((np.hypot(r * np.cos(a), r * np.sin(a)) > 1.015) & (r < 1.035)); m |= (r < .68) & (r > .61) | (r < .36) & (r > .30) | (r < .10)
    da = (math.radians(68) - a) % math.tau; sweep = (r < .84) & (da < .85); beam = (r < .84) & (da < .07)
    t = rect_(-.05, .05, 1.0, 3.0)
    for g in (-1, 1): t |= poly([(g * .30, 3.05), (g * .40, 3.05), (g * .40, 2.33), (g * .85, 1.88), (g * .85, 1.35), (g * .75, 1.35), (g * .75, 1.84), (g * .30, 2.29)]) | (np.hypot(X - g * .8, Y - 1.25) < .15) & (np.hypot(X - g * .8, Y - 1.25) > .055)
    t |= disc(0, .92, .17) & ~disc(0, .92, .065); t &= r > 1.3; top = rect_(-1.0, 1.0, 6.05, 6.17) | rect_(-.6, .6, 6.29, 6.41)
    return [(sweep, (.15, .42, .41)), (m | t | top | beam, (.56, .75, .69)), (disc(.36, 4.62, .085) | disc(-.42, 4.06, .07), (.82, .50, .17))]


def cloth_common():
    """Uc afiste ortak kumas yapisi: dokuma, dikis, etek, ek yerleri, katlama izi. Normal harita ile renk ayni seyi gosterir."""
    rng = np.random.default_rng(5); i, j = np.arange(TH)[:, None], np.arange(TW)[None]; K = {}
    wob = (vnoise(rng, 40, 18, 3) - .5) * 5; p = 6.; a = (j + wob) * math.tau / p; b = (i + wob * .7) * math.tau / p
    over = ((np.floor((j + wob) / (p / 2)) + np.floor((i + wob * .7) / (p / 2))) % 2) > 0; K["weave"] = np.where(over, .5 + .5 * np.abs(np.sin(a)), .5 + .5 * np.abs(np.sin(b))) * np.where(over, 1, .86)
    slub = .5 * np.repeat(rng.random((TH // 3 + 1, 1)), 3, 0)[:TH] + .5 * np.repeat(rng.random((1, TW // 3 + 1)), 3, 1)[:, :TW]; K["slub"] = slub * .6 + .4 * vnoise(rng, 300, 12, 2)
    ex = np.minimum(j, TW - 1 - j); et, eb = i, TH - 1 - i; K["edge"] = np.minimum(ex, np.minimum(et, eb)); K["ex"], K["et"], K["eb"] = ex, et, eb
    st = np.zeros((TH, TW)); seam = np.zeros((TH, TW)); line = lambda d, w: np.clip(1 - np.abs(d) / w, 0, 1)
    dash = lambda t, L=15., g=.62: step(((t / L) % 1), 0, .12) * (1 - step(((t / L) % 1), g, g + .12))
    for c in (8, 26): st = np.maximum(st, line(ex - c, 2.2) * dash(i))                                                                                  # yan kivrim: cift dikis
    for c in (10, 48): st = np.maximum(st, line(et - c, 2.4) * dash(j)); st = np.maximum(st, line(eb - c - 6, 2.4) * dash(j + 5))
    cut = [TH // 3 + 18, 2 * TH // 3 - 28]                                                                                                             # uc top kumas ek yeri
    for y in cut: seam = np.maximum(seam, line(i - y, 3.)); st = np.maximum(st, np.maximum(line(i - y + 9, 2.) * dash(j, 13), line(i - y - 9, 2.) * dash(j + 6, 13)))
    seam = np.maximum(seam, np.maximum(line(ex - 32, 2.5), np.maximum(line(et - 56, 2.5), line(eb - 62, 2.5)))); K["stitch"], K["seam"] = st, seam
    d = i / TH; xm = (j + .5) / TW * 3 - 1.5; f = fold(xm, d, np); K["fold"] = f; K["amp"] = .40 + .60 * np.minimum(1, d * 2.2)
    # burusukluk: sivri sirtli gurultu, katin yonunde uzar + eski katlama cizgileri
    R = 0
    for ny, nx, w in ((7, 9, 1.), (15, 22, .6), (34, 50, .3)): n = vnoise(rng, ny, nx, 2); R = R + w * (1 - np.abs(n - .5) * 2 / .5).clip(0, 1) ** 4
    K["crease"] = R / 1.9; packed = np.zeros((TH, TW))
    for y in (.17, .355, .53, .71, .87): packed = np.maximum(packed, line(i - y * TH - wob * .8, 5) * (.4 + .6 * vnoise(rng, 3, 9, 2)))
    for x in (.34, .665): packed = np.maximum(packed, line(j - x * TW - wob, 5) * (.3 + .7 * vnoise(rng, 14, 3, 2)))
    K["packed"] = packed; K["rings"] = [((n - 3) * .475 / 3 + .5) * TW for n in range(7)]; K["ry"] = .062 / 6.83 * TH
    G = np.zeros((TH, TW)); Dd = np.full((TH, TW), 1e9)
    for x in K["rings"]: Dd = np.minimum(Dd, np.hypot(j - x, i - K["ry"]))
    K["ringd"] = Dd; return K


def textures(folder):
    K = cloth_common(); i, j = np.arange(TH)[:, None], np.arange(TW)[None]; d = i / TH; xm = (j + .5) / TW * 3 - 1.5
    # normal harita (Unity: +Y yukari). Dokuma + dikis + ek yeri + burusukluk; buyuk katlar geometride
    h = K["weave"] * .55 + K["slub"] * .35 + blur(K["stitch"], 1) * 2.0 - K["seam"] * 2.2 + step(K["edge"], 34, 28) * 1.6 + K["crease"] * 3.4 + K["packed"] * 2.4 + step(K["ringd"], 34, 26) * 2.0 + (vnoise(np.random.default_rng(8), 22, 10, 4) - .5) * 9
    gy, gx = np.gradient(h); n = np.stack([-gx * 1.25, gy * 1.25, np.ones_like(h)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True); png(os.path.join(folder, "T_Banner_Normal.png"), ((n * .5 + .5) * 255 + .5).clip(0, 255).astype(np.uint8)); print("DOKU Normal", flush=True)
    valley = 1 - K["fold"]; peak = K["fold"] ** 5
    for k, (name, base, emb) in enumerate((("Barracks", (.205, .222, .140), emblem_barracks), ("Civilian", (.655, .595, .475), emblem_civil), ("Tech", (.060, .180, .195), emblem_tech))):
        rng = np.random.default_rng(170 + k); base = np.array(base); img = np.ones((TH, TW, 3)) * base
        big, mid, fine, grit = vnoise(rng, 5, 3, 5), vnoise(rng, 16, 8, 4), vnoise(rng, 230, 100, 2), vnoise(rng, 520, 240, 1); fib = vnoise(rng, 60, 260, 2) * .5 + vnoise(rng, 560, 30, 2) * .5       # iplik yonunde lif
        img *= (.80 + .40 * big)[..., None]; panel = np.where(i < TH // 3 + 18, 1.03, np.where(i < 2 * TH // 3 - 28, .955, 1.0))[..., None]; img *= panel                                              # ek yerinde ton farki
        thread = K["weave"] * .6 + K["slub"] * .4
        for m, col in emb():
            cov = m.astype(np.float32).reshape(TH, SS, TW, SS).mean((1, 3)); soft = blur(cov, 4); wide = blur(cov, 13)
            # boya lif boyunca yayilir: kenar dokumanin tumsegine gore tirtikli; ince sis halinde sizma
            edge = step(soft + (thread - .55) * .22 + (fib - .5) * .42 + (fine - .5) * .16, .38, .62)
            thin = .93 - .50 * step(mid, .46, .74) - .34 * peak * step(big, .35, .65) - .30 * K["packed"] - .22 * step(fib, .52, .72)                                      # surtunen yerde incelir
            show = step(thin + (thread - .55) * .75 + (grit - .5) * .35, .22, .62)                                                                                           # ince boya yalniz iplik sirtinda kalir
            loss = step(mid * .55 + vnoise(rng, 44, 20, 4) * .45 + .13 * peak + .20 * K["packed"] + (fine - .5) * .14, .645, .70)
            a = (edge * np.clip(.30 + .70 * show, 0, 1) * (1 - .72 * loss) * (.86 + .14 * fine) + .10 * wide * (1 - edge) * fib)[..., None]
            brush = .86 + .20 * vnoise(rng, 8, 40, 3) + .10 * (vnoise(rng, 6, 4, 4) - .5); rimw = np.clip(edge - blur(edge, 6), 0, 1) * .25; img = img * (1 - a) + a * np.array(col) * (brush - rimw)[..., None]
        # gunes solmasi: katin disari bakan sirtlari ve ust yari
        lum = img.mean(2, keepdims=True); fade = (step(vnoise(rng, 4, 3, 4) * .6 + .30 * (1 - d) + .28 * K["fold"], .42, .95) * .36)[..., None]; img = img * (1 - fade) + fade * (lum * .45 + .15 + .40 * img)
        img *= (1 - .30 * valley * K["amp"] * (.7 + .6 * big))[..., None]                                                                                                    # kat golgesi
        img *= (1 + .10 * (blur(K["crease"], 2) - .45) + .10 * K["packed"])[..., None]
        # ust cubuktan akan pas ve kurum
        wob = (vnoise(rng, 9, 6, 3) - .5) * 34
        for x in K["rings"]:
            for _ in range(3): x0 = x + rng.normal(0, 13); L = rng.uniform(.05, .34); w = rng.uniform(3, 11); g = np.exp(-((j - x0 - wob * np.minimum(1, d * 5)) / (w * (1 + d * 2.5))) ** 2) * np.exp(-np.maximum(0, d - .012) / L) * (d > .010) * (.35 + .9 * vnoise(rng, 30, 40, 2)) * rng.uniform(.35, .75); g = np.clip(g, 0, .85)[..., None]; img = img * (1 - g) + g * img * np.array([.62, .44, .30])
        for _ in range(26): x0 = rng.uniform(0, TW); y0 = rng.choice([0, .34, .655, rng.uniform(0, .6)]); L = rng.uniform(.04, .22); w = rng.uniform(2, 9); g = np.exp(-((j - x0 - wob) / w) ** 2) * np.exp(-np.maximum(0, d - y0) / L) * step(d, y0, y0 + .012) * rng.uniform(.12, .38); img *= 1 - g[..., None] * np.array([.8, .88, 1.])
        img *= (1 - .42 * np.exp(-d / .035) * (.5 + big))[..., None]                                                                                                          # cubugun altinda kurum
        dirt = step(mid * .45 + np.clip(d - .72, 0, 1) * 2.0 + (fib - .5) * .30, .34, 1.0) * .66; img = img * (1 - dirt[..., None]) + dirt[..., None] * np.array([.125, .100, .072]) * (.7 + .6 * fine[..., None])            # etekte camur
        for _ in range(2):                                          # su lekesi: solgun, kirik halka
            cy_, cx, rr = rng.uniform(.25, .8), rng.uniform(-1.2, 1.2), rng.uniform(.2, .42); q = np.hypot((xm - cx) * 1.2, (d - cy_) * 7 * .6) / rr + (vnoise(rng, 14, 6, 5) - .5) * 1.1; img *= 1 - (.05 * step(q, 1.05, .9) + .11 * np.exp(-((q - 1) / .06) ** 2) * step(mid, .4, .6))[..., None]
        # yamalar
        for cx, cy_, w, hh in ((rng.uniform(-1.15, -.95), rng.uniform(.56, .62), .20, .17), (rng.uniform(.95, 1.12), rng.uniform(.14, .2), .16, .21)):
            t = math.radians(rng.uniform(-7, 7)); px, py = xm - cx, (d - cy_) * 7; u, v = px * math.cos(t) + py * math.sin(t), -px * math.sin(t) + py * math.cos(t); q = np.maximum(np.abs(u) - w, np.abs(v) - hh) * PX + (fib - .5) * 5; ins = step(q, 1, -1)[..., None]; img *= 1 - .35 * np.exp(-((q - 2) / 4) ** 2)[..., None]
            img = img * (1 - ins) + ins * (base * (.62 + .40 * big[..., None]) * np.array([1.12, 1.02, .88]) * (1 - .25 * valley[..., None])); per = np.where(np.abs(u) - w > np.abs(v) - hh, v, u) * PX; s = (np.clip(1 - np.abs(q + 9) / 2.2, 0, 1) * ((per / 13) % 1 < .6))[..., None]; img = img * (1 - .7 * s) + .7 * s * np.array([.50, .47, .38])
        for _ in range(4): cx, cy_, rr = rng.uniform(-1.3, 1.3), rng.uniform(.3, .95), rng.uniform(.012, .026); q = np.hypot(xm - cx, (d - cy_) * 7) / rr + (fine - .5) * 1.2; img *= 1 - (.88 * step(q, 1.05, .8) + .35 * np.exp(-np.maximum(0, q - 1) * 1.1) * (q > 1))[..., None]      # yanik delik
        # etek, dikis, kopca
        hemm = step(K["edge"], 36, 30); hemm = np.maximum(hemm, np.maximum(step(K["et"], 58, 54), step(K["eb"], 64, 60))); img *= (1 - .16 * hemm)[..., None]; img *= (1 - .42 * K["seam"])[..., None]; sh = blur(K["stitch"], 3); img *= (1 - .45 * np.clip(sh - K["stitch"], 0, 1))[..., None]
        s = (K["stitch"] * (.55 + .45 * step(vnoise(rng, 60, 30, 2), .3, .5)) * .72)[..., None]; img = img * (1 - s) + s * np.array([.52, .485, .385]) * (.75 + .4 * big[..., None])
        fray = step(K["edge"] + (fib - .5) * 9 + (grit - .5) * 4, 5, 1); img = img * (1 - .55 * fray[..., None]) + .55 * fray[..., None] * np.array([.42, .39, .31])                                                      # sacaklanmis kenar
        rd = K["ringd"]; img *= (1 - .45 * np.exp(-((rd - 19) / 8) ** 2))[..., None]; rg = step(rd, 17, 15)[..., None]; img = img * (1 - rg) + rg * np.array([.20, .185, .165]); hole = step(rd, 8.5, 7)[..., None]; img *= 1 - .85 * hole
        img *= (.80 + .30 * K["weave"] + .10 * (K["slub"] - .5) + .10 * (grit - .5))[..., None]
        png(os.path.join(folder, f"T_Banner_{name}.png"), (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)); print("DOKU", name, flush=True)


# ------------------------------------------------------------------ onizleme: oyunun kendi dokulari ve renkleriyle
# yuva -> (doku, dose m, sRGB renk, puruzsuzluk, metal, isima); Tools/Unity/VisualUpgrade.cs ve BuildingUpgrades.cs ile ayni
GAME = {"WallSteel": ("SteelPaint", 1.8, (.115, .121, .132), .40, .55), "WallTrim": ("SteelPaint", 1.8, (.185, .192, .205), .48, .65), "Hazard": ("Metal", 1.6, (.55, .38, .05), .35, .1), "Rust": ("Metal", 1.1, (.32, .17, .1), .22, .3), "Steel": ("Metal", 1.8, (.24, .25, .26), .42, .75),
        "Olive": ("Metal", 2.6, (.2, .22, .13), .3, .1), "Canvas": ("Burlap", .9, (.19, .2, .12), .12, 0), "Sand": ("Burlap", .55, (.42, .35, .23), .1, 0), "Wood": ("Wood", 1., (.36, .25, .14), .2, 0), "Concrete": ("Concrete", 3.2, (.4, .39, .37), .22, 0), "Wall": ("Brick", 1.6, (.36, .17, .115), .2, 0),
        "Facade_Dark": ("Brick", 1.6, (.2, .185, .18), .2, 0), "Awning": ("Burlap", 1., (.36, .07, .05), .1, 0), "PaintPale": ("Metal", 1.8, (.52, .52, .48), .35, .1), "ClothBlue": ("Burlap", 1., (.13, .24, .36), .1, 0), "ClothCream": ("Burlap", 1., (.60, .54, .42), .1, 0),
        "Dark": (None, 1, (.012, .012, .013), .3, 0), "Rubber": (None, 1, (.025, .025, .025), .25, 0), "Glass": (None, 1, (.025, .035, .045), .9, .1), "Foliage": (None, 1, (.16, .26, .08), .2, 0), "Paint": (None, 1, (.2, .2, .2), .3, 0), "Plastic": (None, 1, (.018, .018, .022), .6, 0),
        "Lamp": (None, 1, (1., .85, .6), .5, 0, (1., .66, .32, 5)), "WindowCool": (None, 1, (.06, .1, .16), .8, 0, (.3, .58, 1., 1.1)), "LightRed": (None, 1, (.3, .02, .02), .6, 0, (1., .06, .03, 5)),
        "zemin": ("Asphalt", 3., (.17, .165, .16), .25, 0), "duvar": ("Plaster", 4.2, (.35, .37, .38), .18, 0), "insan": (None, 1, (.42, .33, .25), .2, 0)}
lin = lambda c: tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)


def look(o, eye, at_): o.location = eye; o.rotation_euler = (V(at_) - V(eye)).to_track_quat("-Z", "Y").to_euler()


def preview(folder, src, tex):
    sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = 1.1
    P = {}; ED = os.path.join(H.ROOT, "Assets", "Art")
    for o in list(sc.objects): bpy.data.objects.remove(o)
    def load(path):
        old = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=path); o = next(x for x in bpy.data.objects if x not in old and x.type == "MESH"); o.hide_render = True; n = os.path.basename(path)[:-4]; P[n] = o; o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
        for s in o.material_slots: s.material = bpy.data.materials.get(s.material.name.split(".")[0]) or s.material
    for f in sorted(os.listdir(src)):
        if f.startswith("SM_Up") and f.endswith(".fbx"): load(os.path.join(src, f))
    for n in ("SM_MilitaryTruck", "SM_Sandbag_01", "SM_Sandbag_02", "SM_Crate_01"): load(os.path.join(ED, "Models", "Env", "Props", n + ".fbx"))
    imgs = {}
    def img(n, cs="sRGB"):
        if n not in imgs: i = bpy.data.images.load(n); i.colorspace_settings.name = cs; imgs[n] = i
        return imgs[n]
    for n, (t, tile, c, sm, me, *e) in GAME.items():
        m = bpy.data.materials.get(n) or bpy.data.materials.new(n); m.use_nodes = True; m.use_backface_culling = True; N = m.node_tree; b = N.nodes["Principled BSDF"]; b.inputs["Metallic"].default_value = me; b.inputs["Roughness"].default_value = 1 - sm; b.inputs["Base Color"].default_value = (*lin(c), 1)
        if t:
            g = N.nodes.new("ShaderNodeNewGeometry"); mp = N.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / tile,) * 3; N.links.new(g.outputs["Position"], mp.inputs["Vector"]); base = "Metal" if t == "SteelPaint" else t
            def tx(kind, cs, nm=base): x = N.nodes.new("ShaderNodeTexImage"); x.projection = "BOX"; x.projection_blend = .2; x.image = img(os.path.join(ED, "Textures", "Env", f"T_{nm}_{kind}.png"), cs); N.links.new(mp.outputs["Vector"], x.inputs["Vector"]); return x
            mx = N.nodes.new("ShaderNodeVectorMath"); mx.operation = "MULTIPLY"; mx.inputs[1].default_value = [2 * x for x in lin(c)]; N.links.new(tx("Albedo", "sRGB", t).outputs["Color"], mx.inputs[0]); N.links.new(mx.outputs[0], b.inputs["Base Color"])
            bp = N.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .35; bp.inputs["Distance"].default_value = .01; N.links.new(tx("Albedo", "sRGB", t).outputs["Color"], bp.inputs["Height"]); N.links.new(bp.outputs["Normal"], b.inputs["Normal"])
        if e: b.inputs["Emission Color"].default_value = (*e[0][:3], 1); b.inputs["Emission Strength"].default_value = e[0][3]
    ban = []
    for n in ("Barracks", "Civilian", "Tech"):
        m = bpy.data.materials.new("B_" + n); m.use_nodes = True; t = m.node_tree; i = t.nodes.new("ShaderNodeTexImage"); i.image = bpy.data.images.load(os.path.join(tex, f"T_Banner_{n}.png")); b = t.nodes["Principled BSDF"]; t.links.new(i.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .88; q = os.path.join(tex, "T_Banner_Normal.png")
        if os.path.exists(q): x = t.nodes.new("ShaderNodeTexImage"); x.image = img(q, "Non-Color"); y = t.nodes.new("ShaderNodeNormalMap"); t.links.new(x.outputs["Color"], y.inputs["Color"]); t.links.new(y.outputs["Normal"], b.inputs["Normal"])
        ban.append(m)
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.34, .40, .60, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .55
    scn = []
    def put(o, p, m=None, yaw=0):
        c = bpy.data.objects.new(o.name + "_p", o.data); sc.collection.objects.link(c); c.matrix_world = Matrix.Translation(U(*p)) @ Matrix.Rotation(-math.radians(yaw), 4, "Z") @ o.matrix_world; scn.append(c)
        if m:
            for s in c.material_slots:
                if s.material.name.startswith("Banner"): s.link = "OBJECT"; s.material = m
    def solid(bm, m): me = bpy.data.meshes.new("s"); bm.to_mesh(me); bm.free(); me.materials.append(bpy.data.materials[m]); me.shade_smooth(); me.set_sharp_from_angle(angle=.7); o = bpy.data.objects.new("s", me); sc.collection.objects.link(o); scn.append(o)
    def person(p, seat=None):
        bm = bmesh.new(); x, y, z = p; cyl = H.cyl
        if seat:
            d = {"-Z": V((0, 0, -1)), "+Z": V((0, 0, 1)), "-X": V((-1, 0, 0))}[seat]; s = V((d.z, 0, -d.x)); p = V(p) + V((0, .08, 0))
            for g in (-.1, .1): k = p + s * g + d * .42; cyl(bm, p + s * g, k, .085, .07, 8); cyl(bm, k, k - V((0, .46, 0)), .065, .05, 8)
            cyl(bm, p - V((0, .06, 0)), p + V((0, .55, 0)), .16, .2, 10); cyl(bm, p + V((0, .6, 0)), p + V((0, .86, 0)), .11, .09, 10)
        else:
            for a in (-.1, .1): cyl(bm, (x + a, y, z), (x + a, y + .88, z), .07, .1, 8)
            cyl(bm, (x, y + .84, z), (x, y + 1.48, z), .17, .21, 10); cyl(bm, (x, y + 1.52, z), (x, y + 1.8, z), .115, .09, 10)
        solid(bm, "insan")
    def light(ty, e, col, eye, at_, size): l = bpy.data.lights.new("l", ty); l.energy = e; l.color = col; o = bpy.data.objects.new("l", l); sc.collection.objects.link(o); look(o, U(*eye), U(*at_)); setattr(l, "angle" if ty == "SUN" else "size", size); return o
    sun = light("SUN", 5.5, (1, .70, .42), (-9, 9, -8), (0, 0, 0), .04)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = "ORTHO"; cam.data.clip_end = 500
    def shoot(fn, eye, at_, scale, res): look(cam, U(*eye), U(*at_)); cam.data.ortho_scale = scale; sc.render.resolution_x, sc.render.resolution_y = res; sc.render.filepath = os.path.join(folder, fn); bpy.ops.render.render(write_still=True)
    def clear():
        for o in scn: bpy.data.objects.remove(o)
        scn.clear()
    def floor(x0=-40, x1=50, y=0, z0=-40, z1=40, m="zemin"): bm = bmesh.new(); H.box(bm, ((x0 + x1) / 2, y - .1, (z0 + z1) / 2), (x1 - x0, .2, z1 - z0)); solid(bm, m)
    def group(n, x):
        if n == "SM_Up_RadarTower": put(P["SM_Up_RadarDish"], (x, MOUNT[1], 0), yaw=26)
        if n in P: put(P[n], (x, 0, 0))
        if n == "SM_Up_CivRoof": [person((x + p[0], p[1], p[2]), f) for p, f in SEATS[:2] + SEATS[3:4]]
        if n == "SM_Up_RoofPost": person((x + STAND[0][0], 0, STAND[0][2]))
        if n == "bags": [put(P["SM_Sandbag_0" + str(1 + (i + k) % 2)], (x + i * .5 + .25 * (k % 2) - .5, .12 + k * .22, 0), yaw=i * 4) for k in range(3) for i in range(3 - k % 2)]; put(P["SM_Crate_01"], (x + 1.7, .5, 0), yaw=12)
    rows = [[("SM_Up_RadarTower", 0), ("SM_Up_TechRack", 3.1), ("SM_Up_Antennas", 5.9), ("SM_Up_SatDish", 7.9), ("SM_Up_Chimney", 9.7), ("SM_Up_Lights", 11.1)], [("SM_Up_CivRoof", 0), ("SM_Up_Laundry", 4.0), ("SM_Up_Planters", 7.2)], [("SM_Up_RoofPost", 0), ("SM_Up_AmmoCrates", 2.9), ("bags", 5.2)]]
    gap = {"SM_Up_RadarTower": 1.5, "SM_Up_Antennas": 1.1, "SM_Up_Laundry": 1.95, "SM_Up_RoofPost": 1.85, "bags": 2.9}
    for ang, tag in ((50, "oyun"), (8, "on"), (140, "arka")):
        a = math.radians(ang); sun.rotation_euler = (-U(*((-9, 9, -8) if ang < 90 else (-9, 9, 8)))).to_track_quat("-Z", "Y").to_euler()
        for r_, row in enumerate(rows):
            floor(); mid, h, sc_, res = ((5.4, 3.0 if ang < 90 else 1.8, 14.4, (1600, 850)), (3.6, 1., 11.0, (1600, 620)), (3.0, 1.0, 9.4, (1600, 700)))[r_]
            for n, x in row:
                group(n, x)
                if n in gap: person((x + gap[n], 0, -.5))
            shoot(f"yukseltme_{tag}_{r_ + 1}.png", (mid, h + 40 * math.sin(a), -40 * math.cos(a)), (mid, h, 0), sc_, res); clear()
    sun.rotation_euler = (-U(-9, 9, -8)).to_track_quat("-Z", "Y").to_euler()
    for ang, tag in ((50, "oyun"), (15, "on")):                     # afisler: 10 m cephede, onunde oyunun kamyonu
        floor(z1=0); bm = bmesh.new(); H.box(bm, (0, 4.6, 2.09), (13.5, 9.2, 4)); solid(bm, "duvar")
        for i in range(3): put(P["SM_Up_Banner"], ((i - 1) * 4.2, 8.6, 0), ban[i]); person(((i - 1) * 4.2 + 2.1, 0, -.6))
        put(P["SM_MilitaryTruck"], (0, 0, -3.4), yaw=90); a = math.radians(ang); shoot(f"yukseltme_bayrak_{tag}.png", (0, 4.2 + 40 * math.sin(a), -40 * math.cos(a)), (0, 4.2, 0), 14.5, (1400, 1000)); clear()
    floor(); group("SM_Up_RoofPost", 0); group("SM_Up_AmmoCrates", 2.6); put(P["SM_MilitaryTruck"], (6.5, 0, 1.5), yaw=20); a = math.radians(42); shoot("yukseltme_kamyon.png", (3.4, 1 + 40 * math.sin(a), -40 * math.cos(a)), (3.4, 1, 0), 11.5, (1600, 800))


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []; H.reset(); opt = lambda k: os.path.abspath(a[a.index(k) + 1]) if k in a else None
    for n, c in NEW.items(): bpy.data.materials.new(n).diffuse_color = (*c, 1)
    out, src, prev = opt("--export"), opt("--from"), opt("--preview")
    if not src:
        parts = [f() for f in (banner, radar_tower, radar_dish, tech_rack, antennas, sat_dish, chimney, civ_roof, laundry, planters, roof_post, ammo, lights)]
        for o in parts:
            c = [(-v.co.x, v.co.z, -v.co.y) for v in o.data.vertices]; lo = [round(min(p[i] for p in c), 3) for i in range(3)]; hi = [round(max(p[i] for p in c), 3) for i in range(3)]
            print("PARCA", o.name, "tris", sum(len(p.vertices) - 2 for p in o.data.polygons), "min", lo, "max", hi, "bos yuva:", [m.name for i, m in enumerate(o.data.materials) if not any(p.material_index == i for p in o.data.polygons)], flush=True)
        print("NOKTA baglanti", MOUNT, "duman", SMOKE, "oturma", SEATS, "nobet", STAND, "projektor", LIGHT)
        if out:
            os.makedirs(out, exist_ok=True)
            for o in parts: H.export(o, out)
            if "--notex" not in a: textures(out)
    if prev: os.makedirs(prev, exist_ok=True); preview(prev, src or out, src or out)


main()
