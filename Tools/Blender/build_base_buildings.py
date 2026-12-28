"""HordeDefence - us icine kurulan binalar (kisla, arac garaji, santiye) ve uretilen devriye araci.
  blender -b -P Tools/Blender/build_base_buildings.py -- [--export klasor] [--preview klasor] [--only Ad,Ad] [--shots ad,ad]
Unity uzayi, metre: on yuz -Z, merkez zeminde. Kule: donme ekseni; tekerlek: gobek merkezi (dis yuz +X).
"""
import sys, os, math, random, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh, hd_env as H
from hd_env import U, fbm
from mathutils import Vector, Matrix
from mathutils.geometry import delaunay_2d_cdt

V = Vector; TAU = math.tau
# hd_env'de olmayan yuvalar (PaintPale ve ClothBlue build_upgrade_props.py ile ortak)
NEW = {"PaintPale": (.52, .52, .48), "ClothBlue": (.13, .24, .36), "SheetMetal": (.30, .32, .32)}
WHEEL_R, WHEELS = .46, [(-.86, .46, -1.45), (.86, .46, -1.45), (-.86, .46, 1.45), (.86, .46, 1.45)]
TURRET, PIVOT, MUZZLE = (0, 1.98, .28), (0, .42, -.30), (0, 0, -1.22)       # PIVOT kuleye, MUZZLE silaha (pivota) gore yerel


def sg(x): return 1 if x >= 0 else -1


class B:
    """Unity uzayinda parca toplayici: yuva adlari, donusum yigini, pahli kutu / levha / torna / boru."""
    def __init__(self): self.bm = bmesh.new(); self.s = []; self.T = Matrix.Identity(4)

    def m(self, n):
        if n not in self.s: self.s.append(n)
        return self.s.index(n)

    @contextlib.contextmanager
    def at(self, p, yaw=0, rx=0, rz=0):
        o = self.T; r = math.radians
        self.T = o @ Matrix.Translation(V(p)) @ Matrix.Rotation(r(yaw), 4, "Y") @ Matrix.Rotation(r(rx), 4, "X") @ Matrix.Rotation(r(rz), 4, "Z")
        yield; self.T = o

    def w(self, p): return U(*(self.T @ V(p)))
    def v(self, p): return self.bm.verts.new(self.w(p))
    def d(self, n): return U(*(self.T.to_3x3() @ V(n)))

    def f(self, vs, mat, out=None, c=None):
        """out: disa bakan yon (Unity, yerel); c: disbukey parcanin merkezi (Blender)."""
        try: f = self.bm.faces.new(vs)
        except ValueError: return None
        f.material_index = self.m(mat); f.normal_update()
        ref = self.d(out) if out is not None else (f.calc_center_median() - c if c is not None else None)
        if ref is not None and f.normal.dot(ref) < 0: f.normal_flip()
        return f

    def poly(self, pts, mat, out): return self.f([self.v(p) for p in pts], mat, out)

    def box(self, c, s, mat, rot=None, b=.012):
        R = Matrix.Identity(3)
        if rot: r = math.radians; R = Matrix.Rotation(r(rot[1]), 3, "Y") @ Matrix.Rotation(r(rot[0]), 3, "X") @ Matrix.Rotation(r(rot[2]), 3, "Z")
        h = [x / 2 for x in s]; b = min(b, min(h) * .45); c = V(c); C = self.w(c); P = {}
        S = [(i, j, k) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
        if b < .003:
            for q in S: P[q] = self.v(c + R @ V([q[a] * h[a] for a in range(3)]))
            for a in range(3):
                e, g = [x for x in range(3) if x != a]
                for t in (-1, 1):
                    vs = []
                    for se, sg_ in ((-1, -1), (1, -1), (1, 1), (-1, 1)): q = [0] * 3; q[a] = t; q[e] = se; q[g] = sg_; vs.append(P[tuple(q)])
                    self.f(vs, mat, c=C)
            return
        for q in S:
            for a in range(3): P[q, a] = self.v(c + R @ V([q[x] * (h[x] - (0 if x == a else b)) for x in range(3)]))
        for a in range(3):
            e, g = [x for x in range(3) if x != a]
            def Q(t, se, sg_): q = [0] * 3; q[a] = t; q[e] = se; q[g] = sg_; return tuple(q)
            for t in (-1, 1): self.f([P[Q(t, *k), a] for k in ((-1, -1), (1, -1), (1, 1), (-1, 1))], mat, c=C)
            for se in (-1, 1):                                              # a eksenine paralel 4 kenar
                for sg_ in (-1, 1): p, q = Q(-1, se, sg_), Q(1, se, sg_); self.f([P[p, e], P[q, e], P[q, g], P[p, g]], mat, c=C)
        for q in S: self.f([P[q, 0], P[q, 1], P[q, 2]], mat, c=C)

    def cyl(self, a, b, r, rb=None, n=10, mat="Steel", caps=True): self.lathe(a, V(b) - V(a), [(0, r), (1, r if rb is None else rb)], n, mat, caps, unit=True)

    def lathe(self, o, ax, prof, n=16, mat="Steel", caps=True, unit=False, ph=0.):
        """prof: (t, yaricap[, yuva]); disaridan gidis yonu t artisi. unit: t eksenin boyuyla olculur."""
        o, ax = V(o), V(ax); L = ax.length if unit else 1.; d = ax.normalized(); t = d.orthogonal().normalized(); w = d.cross(t)
        rad = [t * math.cos(ph + k * TAU / n) + w * math.sin(ph + k * TAU / n) for k in range(n)]
        R = [[self.v(o + d * p[0] * L + q * p[1]) for q in rad] for p in prof]
        for i in range(len(prof) - 1):
            p, q = prof[i], prof[i + 1]; dt, dr = (q[0] - p[0]) * L, q[1] - p[1]; mt = q[2] if len(q) > 2 else mat
            for k in range(n): g = (rad[k] + rad[(k + 1) % n]); self.f((R[i][k], R[i][(k + 1) % n], R[i + 1][(k + 1) % n], R[i + 1][k]), mt, g.normalized() * dt - d * dr)
        if caps:
            if prof[0][1] > .001: self.f(R[0], prof[0][2] if len(prof[0]) > 2 else mat, -d)
            if prof[-1][1] > .001: self.f(R[-1], prof[-1][2] if len(prof[-1]) > 2 else mat, d)

    def tube(self, pts, r, n=6, mat="Steel", caps=True):
        pts = [V(p) for p in pts]; prev = None; t = None
        for i, p in enumerate(pts):
            a = (pts[i] - pts[i - 1]).normalized() if i else None; b = (pts[i + 1] - pts[i]).normalized() if i < len(pts) - 1 else None
            d = ((a or b) + (b or a)).normalized(); t = (t - d * t.dot(d)).normalized() if t else d.orthogonal().normalized(); w = d.cross(t)
            k = 1 / max(.5, d.dot(a or b)); q = [(t * math.cos(j * TAU / n) + w * math.sin(j * TAU / n)) for j in range(n)]
            R = [self.v(p + x * r * (k if i not in (0, len(pts) - 1) else 1)) for x in q]
            if prev:
                for j in range(n): self.f((prev[j], prev[(j + 1) % n], R[(j + 1) % n], R[j]), mat, q[j] + q[(j + 1) % n])
            if caps and i in (0, len(pts) - 1): self.f(R, mat, -d if i == 0 else d)
            prev = R

    def plate(self, pts, th, mat, b=.008, out=None):
        """Disbukey cokgen levha: pts arka yuzde; out yonunde th kalinlik, on kenari pahli."""
        P = [V(p) for p in pts]; n = (P[1] - P[0]).cross(P[2] - P[0]).normalized(); c = sum(P, V((0, 0, 0))) / len(P)
        if out is not None and n.dot(V(out)) < 0: n = -n
        A = [self.v(p) for p in P]; M = [self.v(p + n * (th - b)) for p in P]; I = [self.v(p + n * th) for p in inset(P, b)]; C = self.w(c + n * th * .2); k = len(P)
        for i in range(k): j = (i + 1) % k; self.f((A[i], A[j], M[j], M[i]), mat, c=C); self.f((M[i], M[j], I[j], I[i]), mat, n + (P[i] + P[j]) / 2 - c)
        self.f(I, mat, n)

    def frame(self, pts, wd, th, mat, glass=None, out=None, dep=0.):
        """Cerceve: dis cokgen pts, wd genislik; ici cam (dep: duzlemden cikinti)."""
        P = [V(p) for p in pts]; n = (P[1] - P[0]).cross(P[2] - P[0]).normalized(); c = sum(P, V((0, 0, 0))) / len(P); k = len(P)
        if out is not None and n.dot(V(out)) < 0: n = -n
        b = min(.01, th * .3, wd * .25); Q = [(P, 0), (P, th - b), (inset(P, b), th), (inset(P, wd - b), th), (inset(P, wd), th - b), (inset(P, wd), dep)]; R = [[self.v(p + n * h) for p in q] for q, h in Q]
        for a in range(5):
            for i in range(k):
                j = (i + 1) % k; o = (P[i] + P[j]) / 2 - c; self.f((R[a][i], R[a][j], R[a + 1][j], R[a + 1][i]), mat, (o, o.normalized() + n, n, n - o.normalized(), -o)[a])
        if glass: self.poly([p + n * dep for p in inset(P, wd)], glass, n)
        return n

    def chunk(self, pts, mat, b=.02, seg=1, out=None):
        """Nokta bulutunun disbukey kabugu, tum kenarlar pahli."""
        t = bmesh.new(); vs = [t.verts.new(self.w(p)) for p in pts]; bmesh.ops.convex_hull(t, input=vs)
        for v in [v for v in t.verts if not v.link_faces]: t.verts.remove(v)
        bmesh.ops.dissolve_limit(t, angle_limit=.02, verts=t.verts[:], edges=t.edges[:]); bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
        if b: bmesh.ops.bevel(t, geom=t.edges[:], offset=b, segments=seg, affect="EDGES", clamp_overlap=True)
        mp = {v: self.bm.verts.new(v.co) for v in t.verts}; k = self.m(mat)
        for f in t.faces: self.bm.faces.new([mp[v] for v in f.verts]).material_index = k
        t.free()

    def bolt(self, p, n, r=.018, h=.014, mat="WallTrim"): self.lathe(V(p) - V(n) * .002, n, [(0, r), (h, r * .82)], 6, mat, False); self._cap(V(p) + V(n) * (h - .002), n, r * .82, mat)

    def _cap(self, p, n, r, mat):
        d = V(n).normalized(); t = d.orthogonal().normalized(); w = d.cross(t); self.poly([V(p) + (t * math.cos(k * TAU / 6) + w * math.sin(k * TAU / 6)) * r for k in range(6)], mat, d)

    def corr(self, o, u, v, L, h, out, mat, pitch=.28, d=.04, seams=5, alt=None, seed=0):
        """Trapez oluklu sac: o kosesinden u boyunca L, v boyunca h. alt: bazi levhalar icin ikinci yuva."""
        o, u, v, z = V(o), V(u), V(v), V(out); n = max(1, round(L / pitch)); p = L / n; r = random.Random(seed); prev = None; mt = mat
        for i in range(n):
            if i % seams == 0: e = r.uniform(-.004, .006); mt = alt if alt and r.random() < .22 else mat
            for t, k in ((0, 0), (.32, 0), (.46, 1), (.86, 1), (1, 0)):
                q = o + u * (i + t) * p + z * (k * d + e); cur = (self.v(q), self.v(q + v * h))
                if prev and t > 0: self.f((prev[0], cur[0], cur[1], prev[1]), mt, z)
                prev = cur

    def surf(self, us, vs, P, out, base, polys=(), folds=False):
        """P(u, v) yuzeyi; polys: [(cokgen, yuva)] boya alanlari yuzeyin ucgenlerine islenir (cakisma, titreme yok)."""
        pts = [V((a, b)) for a in us for b in vs]; m = len(vs); ed = []
        if folds: ed = [(i * m + j, i * m + j + 1) for i in range(len(us)) for j in range(m - 1)]
        if not folds: polys = [(split(q, .24), n) for q, n in polys]             # egri yuzeyde uzun boya kenari kirislemesin
        for q, _ in polys: k = len(pts); pts += [V(p) for p in q]; ed += [(k + i, k + (i + 1) % len(q)) for i in range(len(q))]
        X, _, F, *_ = delaunay_2d_cdt(pts, ed, [], 0, 1e-5); W = [self.v(P(p.x, p.y)) for p in X]
        for f in F:
            e = [X[i] for i in f]
            if abs((e[1] - e[0]).cross(e[2] - e[0])) < 2e-4 * max((e[i] - e[i - 1]).length for i in range(3)): continue          # sinirdaki sifir alanli ucgenler
            c = sum((X[i] for i in f), V((0, 0))) / 3; mt = base
            for q, n in polys:
                if inside(c, q): mt = n
            self.f([W[i] for i in f], mt, out(c) if callable(out) else out)

    def stripes(self, o, u, v, L, h, out, w=.14, mats=("Hazard", "Dark"), slant=.7):
        """Dikdortgene kirpilmis egik uyari seritleri."""
        o, u, v = V(o), V(u), V(v); k = 0; x = -h * slant
        while x < L:
            q = [V((x, 0)), V((x + w, 0)), V((x + w + h * slant, h)), V((x + h * slant, h))]
            for a, s in ((0, 1), (L, -1)): q = clip(q, a, s)
            if len(q) > 2: self.poly([o + u * p.x + v * p.y for p in q], mats[k % 2], out)
            x += w; k += 1

    def beam(self, a, b, w=.16, t=.018, mat="WallTrim", up=(0, 1, 0)):
        """I profil, herhangi bir yon."""
        a, b = V(a), V(b); d = (b - a).normalized(); s = V(up).cross(d); s = (s if s.length > .1 else V((1, 0, 0))).normalized(); n = d.cross(s)
        for c, x, y in ((n * w / 2, w, t), (-n * w / 2, w, t), (V((0, 0, 0)), t, w)):
            q = [c + s * i * x / 2 + n * j * y / 2 for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; A = [self.v(a + p) for p in q]; E = [self.v(b + p) for p in q]; C = self.w((a + b) / 2 + c)
            for i in range(4): self.f((A[i], A[(i + 1) % 4], E[(i + 1) % 4], E[i]), mat, c=C)
            self.f(A, mat, -d); self.f(E, mat, d)

    def bag(self, c, yaw, r, L=.56, h=.21, wd=.36, mat="Sand"):
        N, M = 8, 6; s0 = r.uniform(0, 9); R = []
        with self.at(c, yaw):
            for a in range(1, M):
                t = a / M * math.pi; g = []
                for b in range(N):
                    f = (b + .5) / N * TAU; s = abs(math.sin(t)) ** .5; x = -sg(math.cos(t)) * abs(math.cos(t)) ** .7 if a * 2 != M else 0
                    y = sg(math.sin(f)) * abs(math.sin(f)) ** .7 * s; z = sg(math.cos(f)) * abs(math.cos(f)) ** .6 * s; k = 1 + fbm((x + s0, y, z), 1.6, 3, 2) * .1
                    if y > 0: y -= .22 * (1 - x * x)
                    g.append(self.v((x * k * L * .55, y * k * h * .5, z * k * wd * .5)))
                R.append(g)
            C = self.w((0, 0, 0))
            for a in range(M - 2):
                for b in range(N): self.f((R[a][b], R[a][(b + 1) % N], R[a + 1][(b + 1) % N], R[a + 1][b]), mat, c=C)
            self.f(R[0], mat, c=C); self.f(R[-1], mat, c=C)

    def bags(self, a, b, layers, r, h=.18):
        """a -> b arasi orgulu kum torbasi duvari."""
        a, b = V(a), V(b); L = (b - a).length; n = max(1, round(L / .52)); d = (b - a) / n; yaw = -math.degrees(math.atan2(d.z, d.x))
        for k in range(layers):
            o = .5 if k % 2 else 0
            for i in range(n - (1 if k % 2 else 0)): self.bag(a + d * (i + .5 + o) + V((0, h * (k + .5), 0)) + V((r.uniform(-.02, .02), 0, r.uniform(-.02, .02))), yaw + r.uniform(-7, 7), r)

    # ---- hazir kucuk parcalar (yerel on yuz -Z)
    def lamp(self, p, yaw=0):
        """Kafesli duvar lambasi."""
        with self.at(p, yaw):
            self.box((0, 0, -.02), (.16, .24, .04), "WallTrim"); self.lathe((0, .0, -.04), (0, 0, -1), [(0, .07), (.05, .066), (.085, .035)], 10, "Lamp")
            for x in (-.04, .04): self.tube([(x, -.09, -.04), (x, -.075, -.14), (x, .075, -.14), (x, .09, -.04)], .007, 4, "Dark", False)
            self.plate([(-.1, .1, -.02), (.1, .1, -.02), (.1, .1, -.17), (-.1, .1, -.17)], .02, "WallTrim", .005, (0, 1, 0))

    def window(self, p, w, h, yaw=0, glass="WindowLit", bars=(1, 1), shutter=0., frame="WallTrim"):
        with self.at(p, yaw):
            q = [(-w / 2 - .07, -h / 2 - .07, .02), (w / 2 + .07, -h / 2 - .07, .02), (w / 2 + .07, h / 2 + .07, .02), (-w / 2 - .07, h / 2 + .07, .02)]; self.frame(q, .07, .12, frame, glass, (0, 0, -1), .078)
            for i in range(bars[0]): self.box((-w / 2 + (i + 1) * w / (bars[0] + 1), 0, -.065), (.03, h, .03), frame, b=0)
            for i in range(bars[1]): self.box((0, -h / 2 + (i + 1) * h / (bars[1] + 1), -.065), (w, .03, .03), frame, b=0)
            self.box((0, -h / 2 - .1, -.09), (w + .22, .05, .14), frame)
            if shutter:                                                      # ustten menteseli zirh kapak
                a = math.radians(shutter); y, z = h / 2 + .09, -.1; L = h * .72; e = (0, y - L * math.cos(a), z - L * math.sin(a)); W = w / 2 + .05; n = (0, math.sin(a), -math.cos(a))
                self.plate([(-W, y, z), (W, y, z), (W, e[1], e[2]), (-W, e[1], e[2])], .035, "Olive", .008, n); self.plate([(-W, y, z), (W, y, z), (W, e[1], e[2]), (-W, e[1], e[2])], .002, "Dark", .0005, V(n) * -1)
                self.tube([(-W, y + .01, z), (W, y + .01, z)], .018, 6, "WallTrim")
                for s in (-1, 1): self.tube([(s * (W - .03), -h * .12, -.08), (s * (W - .03), e[1] + .06, e[2] + .02)], .01, 4, "Steel")
                for x in (-.6, 0, .6): c = V((x * W, y, z)) * .5 + V((x * W, e[1], e[2])) * .5 + V(n) * .036; self.box(c, (.09, .16, .012), "WallTrim", (shutter, 0, 0), .004)

    def digits(self, p, txt, h, yaw=0, mat="PaintPale", rx=0):
        SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abfgcd"}; w = h * .5; t = h * .16
        S = {"a": (0, h / 2, 1), "g": (0, 0, 1), "d": (0, -h / 2, 1), "f": (-w / 2, h / 4, 0), "b": (w / 2, h / 4, 0), "e": (-w / 2, -h / 4, 0), "c": (w / 2, -h / 4, 0)}
        with self.at(p, yaw, rx):
            for i, c in enumerate(txt):
                x0 = (i - (len(txt) - 1) / 2) * h * .85
                for s in SEG[c]: x, y, k = S[s]; self.box((x0 + x, y, -.004), ((w - t * .6, t, .008) if k else (t, h / 2 - t * .6, .008)), mat, b=0)

    def ac(self, p, yaw=0, w=.95, h=.62, d=.8):
        with self.at(p, yaw):
            for x in (-1, 1): self.box((x * w * .36, .04, 0), (.08, .08, d), "Dark", b=0)
            self.box((0, .08 + h / 2, 0), (w, h, d), "SheetMetal", b=.025); top = .08 + h; r = min(w, d) * .39
            self.lathe((0, top - .01, 0), (0, 1, 0), [(0, r + .03), (.07, r + .02), (.07, r - .01), (.012, r - .015), (.012, .001)], 16, "WallTrim", False)
            for k in range(5): a = k * 72; self.box((math.cos(math.radians(a)) * r * .52, top + .03, -math.sin(math.radians(a)) * r * .52), (r * .85, .008, r * .42), "Dark", (22, a, 0), 0)
            for k in (-1, 0, 1): self.box((0, top + .075, k * r * .55), (2 * r * math.sqrt(1 - .3 * abs(k)), .01, .014), "Steel", b=0)
            self.box((0, top + .075, 0), (.014, .012, 2 * r), "Steel", b=0); self.cyl((0, top + .02, 0), (0, top + .08, 0), .07, n=8, mat="WallTrim")
            for s in (-1, 1):
                for k in range(5): self.box((0, .2 + k * (h - .2) / 5, s * (d / 2 + .004)), (w - .16, .035, .03), "WallTrim", (s * 30, 0, 0), 0)
            self.box((w / 2 + .005, .08 + h * .5, 0), (.02, h * .6, d * .5), "WallTrim"); self.tube([(w / 2, .25, d * .3), (w / 2 + .12, .25, d * .3), (w / 2 + .12, .02, d * .3)], .022, 6, "Dark")

    def crate(self, p, yaw=0, s=(.8, .34, .42), mat="Olive", lid=True):
        with self.at(p, yaw):
            w, h, d = s; self.box((0, h / 2, 0), (w - .03, h, d - .03), mat, b=.01)
            for x in (-1, 1): self.box((x * (w / 2 - .06), h / 2, 0), (.05, h + .012, d), "Wood" if mat == "Olive" else "Steel", b=.006); self.box((x * (w / 2), h * .6, 0), (.03, .04, d * .4), "Dark", b=0)
            self.box((0, h * .78, 0), (w - .02, .014, d - .02), "Dark", b=0)
            for x in (-.2, .2): self.box((x * w, h * .78, -d / 2), (.05, .09, .025), "Steel", b=0)
            self.box((0, h * .4, -d / 2 + .012), (w * .34, h * .3, .012), "PaintPale", b=0)

    def drum(self, p, mat="Olive", band=None, r=.29, h=.86, n=14, axis=(0, 1, 0)):
        o = V(p); a = V(axis); g = [(0, r - .015), (.0, r), (.025, r + .008), (.05, r - .008), (h * .33, r - .008), (h * .34 + .015, r + .008), (h * .34 + .03, r - .008), (h * .66, r - .008, band or mat), (h * .66 + .015, r + .008, mat), (h * .66 + .03, r - .008), (h - .04, r - .008), (h - .015, r + .008), (h, r), (h, r - .025), (h - .03, r - .03), (h - .03, .001)]
        self.lathe(o, a, g, n, mat, False); t = a.orthogonal().normalized(); self.lathe(o + a * (h - .03) + t * r * .55, a, [(0, .035), (.025, .033)], 8, "Steel")

    def tyre(self, p, axis=(0, 1, 0), R=.42, w=.24, n=16):
        self.lathe(V(p) - V(axis) * w / 2, axis, [(0, R * .58), (0, R * .9), (w * .2, R), (w * .8, R), (w, R * .9), (w, R * .58), (w * .75, R * .55), (w * .25, R * .55), (0, R * .58)], n, "Rubber", False)

    def jerry(self, p, yaw=0, mat="Olive"):
        with self.at(p, yaw):
            self.box((0, .21, 0), (.34, .40, .15), mat, b=.03); self.box((0, .46, 0), (.22, .025, .03), mat, b=0)
            for x in (-.1, .1): self.box((x, .43, 0), (.025, .06, .03), mat, b=0)
            self.cyl((.12, .40, 0), (.15, .47, 0), .03, n=6, mat="Steel")
            for s in (-1, 1):
                for a in (-1, 1): self.box((0, .21, s * .076), (.32, .025, .012), mat, (0, 0, a * 45), 0)

    def flood(self, p, yaw=0, tilt=35, h=.0):
        """Ayakli projektor; mercek FloodLens degil Lamp yuvasi."""
        with self.at(p, yaw):
            if h: self.cyl((0, 0, 0), (0, h, 0), .028, n=8, mat="WallTrim"); self.box((0, .01, 0), (.2, .02, .2), "WallTrim")
            for s in (-1, 1): self.box((s * .19, h + .1, 0), (.02, .2, .06), "WallTrim", b=0)
            self.box((0, h + .01, 0), (.4, .025, .06), "WallTrim", b=0)
            with self.at((0, h + .18, 0), 0, -tilt):
                self.box((0, 0, 0), (.34, .24, .14), "Dark", b=.02); self.box((0, 0, -.075), (.28, .18, .012), "Lamp", b=0); self.plate([(-.18, .125, -.05), (.18, .125, -.05), (.18, .14, -.2), (-.18, .14, -.2)], .012, "WallTrim", .003, (0, 1, 0))
                for k in range(4): self.box((-.12 + k * .08, 0, .085), (.016, .2, .04), "WallTrim", b=0)

    def ladder(self, a, b, w=.4, yaw=0, step=.3):
        with self.at(a, yaw):
            h = b - a[1]
            for s in (-1, 1): self.cyl((s * w / 2, 0, 0), (s * w / 2, h, 0), .02, n=6, mat="WallTrim"); [self.box((s * w / 2, y, .06), (.04, .04, .14), "WallTrim", b=0) for y in (.3, h - .5)]
            for k in range(int((h - .1) / step)): self.cyl((-w / 2, .25 + k * step, 0), (w / 2, .25 + k * step, 0), .013, n=5, mat="Steel", caps=False)

    def net(self, P, nu, nv, r, hole=.2, mats=("Canvas", "Olive", "Canvas", "Olive", "Canvas", "Olive", "Sand"), k=(5, 4)):
        """Kamuflaj agi: delikli, iki yuzlu, gurultuyle lekeli."""
        g = [[P(i / nu + (r.uniform(-.25, .25) / nu if 0 < i < nu else 0), j / nv + (r.uniform(-.25, .25) / nv if 0 < j < nv else 0)) for j in range(nv + 1)] for i in range(nu + 1)]; A = [[self.v(p) for p in q] for q in g]; C = [[self.v(V(p) - V((0, .012, 0))) for p in q] for q in g]
        for i in range(nu):
            for j in range(nv):
                if r.random() < hole and 0 < i < nu - 1 and 0 < j < nv - 1: continue
                t = fbm((i * .33, j * .33, 5), 1, 9, 3); mt = mats[0] if t < -.05 else mats[1] if t < .22 else mats[3] if t > .36 else mats[2]
                c = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]; self.f([A[a][b] for a, b in c], mt, (0, 1, 0)); self.f([C[a][b] for a, b in c], mt, (0, -1, 0))
                if r.random() < .42:                                          # sarkan yaprak seritler
                    p = V(g[i][j]).lerp(V(g[i + 1][j + 1]), .5); a = r.uniform(0, TAU); q = V((math.cos(a), 0, math.sin(a))) * .10; e = p + V((q.z, 0, -q.x)) * .8 + V((0, .045, 0)); self.poly([p - q * .6 + V((0, .01, 0)), p + q * .6 + V((0, .01, 0)), e + q * .4, e - q * .4], r.choice(mats), (0, 1, 0))

    def done(self, name, ang=50):
        loose = [v for v in self.bm.verts if not v.link_faces]
        for v in loose: self.bm.verts.remove(v)
        o = H.obj(name, self.bm, self.s, ang); md = o.modifiers.new("wn", "WEIGHTED_NORMAL"); md.keep_sharp = True; md.weight = 60
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); old = o.data; o.modifiers.clear(); o.data = me; bpy.data.meshes.remove(old); me.name = name
        return o


def inset(P, d):
    """Duzlemsel disbukey cokgeni iceri kaydir."""
    n = (P[1] - P[0]).cross(P[2] - P[0]).normalized(); k = len(P); R = []
    for i in range(k):
        a, b, c = P[i - 1], P[i], P[(i + 1) % k]; e, f = (b - a).normalized(), (c - b).normalized(); p, q = n.cross(e), n.cross(f); m = (p + q).normalized(); R.append(b + m * d / max(.3, m.dot(p)))
    return R


def split(q, d):
    R = []
    for a, b in zip(q, q[1:] + q[:1]): n = max(1, math.ceil(math.dist(a, b) / d)); R += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    return R


def inside(p, q):
    r = False
    for i in range(len(q)):
        a, b = q[i], q[i - 1]
        if (a[1] > p.y) != (b[1] > p.y) and p.x < (b[0] - a[0]) * (p.y - a[1]) / (b[1] - a[1]) + a[0]: r = not r
    return r


def clip(q, a, s):
    R = []
    for i in range(len(q)):
        p, n = q[i - 1], q[i]; dp, dn = (p.x - a) * s, (n.x - a) * s
        if (dp >= 0) != (dn >= 0): R.append(p.lerp(n, dp / (dp - dn)))
        if dn >= 0: R.append(n)
    return R


def star(c, r, rot=0.): return [(c[0] + math.sin(rot + k * math.pi / 5) * r * (1 if k % 2 == 0 else .42), c[1] + math.cos(rot + k * math.pi / 5) * r * (1 if k % 2 == 0 else .42)) for k in range(10)]
def rects(x0, x1, y0, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
def xf(q, c, a): return [(c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a)) for x, y in q]
def disc(c, r, n=28): return [(c[0] + r * math.cos(k * TAU / n), c[1] + r * math.sin(k * TAU / n)) for k in range(n)]


def gear(c, r, bg, t=10):
    """Disli + anahtar amblemi: boya cokgenleri (sonraki ustte)."""
    q = []
    for k in range(t):
        a = k * TAU / t
        for da, m in ((-.24, .80), (-.15, 1), (.15, 1), (.24, .80)): b = a + da * TAU / t * 1.35; q.append((c[0] + r * m * math.cos(b), c[1] + r * m * math.sin(b)))
    w = r * .115; J = r * .29
    head = [(-w, -r * .52), (-J * .75, -r * .60), (-J, -r * .80), (-J * .8, -r * 1.0), (-J * .36, -r * 1.06), (-J * .36, -r * .80), (0, -r * .72), (J * .36, -r * .80), (J * .36, -r * 1.06), (J * .8, -r * 1.0), (J, -r * .80), (J * .75, -r * .60), (w, -r * .52)]
    wr = head + [(-x, -y) for x, y in head]
    rim = [(x * 1.55 if abs(x) <= w * 1.01 else x * 1.22, y * 1.045) for x, y in wr]
    return [(disc(c, r * 1.16), bg), (q, "PaintPale"), (disc(c, r * .52), bg), (xf(rim, c, -.72), bg), (xf(wr, c, -.72), "Hazard")]


def rifle():
    """Tufek silueti: x boyunca, namlu +x (birim boy ~2)."""
    return [(-1, -.17), (-.62, -.13), (-.46, -.05), (-.38, -.05), (-.44, -.27), (-.33, -.27), (-.25, -.05), (-.13, -.05), (-.10, -.30), (.02, -.33), (.04, -.05), (.45, -.04), (.45, .01), (1, .01), (1, .055), (.86, .055), (.84, .12), (.80, .12), (.79, .055), (.45, .08), (.12, .09), (.10, .15), (-.22, .15), (-.24, .09), (-.5, .08), (-1, .07)]


# ------------------------------------------------------------------ kisla
def container(b, cx, cz, w, L, y0, h, inner, seed):
    """Zirhli konteyner modulu. inner: salona bakan yan (+1/-1), orada duvar cizilmez."""
    x0, x1, z0, z1, y1 = cx - w / 2, cx + w / 2, cz - L / 2, cz + L / 2, y0 + h; o = -inner
    for x in (x0, x1):
        for z in (z0, z1): b.box((x - sg(x - cx) * .06, y0 + h / 2, z - sg(z - cz) * .06), (.15, h, .15), "Olive", b=.02)
        b.box((x - sg(x - cx) * .05, y1 - .07, cz), (.12, .15, L - .2), "Olive", b=.015); b.box((x - sg(x - cx) * .05, y0 + .08, cz), (.12, .16, L - .2), "WallTrim", b=.015)
        for z in (z0, z1):
            for y in (y0 + .06, y1 - .05): b.box((x - sg(x - cx) * .075, y, z - sg(z - cz) * .075), (.19, .13, .19), "WallTrim", b=.015); b.box((x - sg(x - cx) * .075, y, z + sg(z - cz) * .021), (.08, .045, .004), "Dark", b=0)
    for z in (z0, z1): b.box((cx, y1 - .07, z - sg(z - cz) * .05), (w - .2, .15, .12), "Olive", b=.015); b.box((cx, y0 + .08, z - sg(z - cz) * .05), (w - .2, .16, .12), "WallTrim", b=.015)
    xs = x1 if o > 0 else x0; b.corr((xs - o * .075, y0 + .15, z0 + .12), (0, 0, 1), (0, 1, 0), L - .24, h - .28, (o, 0, 0), "Olive", .27, .045, seed=seed)
    b.corr((x0 + .12, y0 + .15, z0 + .075), (1, 0, 0), (0, 1, 0), w - .24, h - .28, (0, 0, -1), "Olive", .27, .045, seed=seed + 1)
    b.corr((x0 + .1, y1 - .045, z0 + .1), (0, 0, 1), (1, 0, 0), L - .2, w - .2, (0, 1, 0), "Olive", .3, .022, seed=seed + 2)
    # arka: konteyner kapilari
    zb = z1 - .05; b.poly([(x0 + .1, y0 + .1, zb - .02), (x1 - .1, y0 + .1, zb - .02), (x1 - .1, y1 - .1, zb - .02), (x0 + .1, y1 - .1, zb - .02)], "Dark", (0, 0, 1))
    for s in (-1, 1):
        q = w / 2 - .14; c = cx + s * (q / 2 + .012); b.frame([(c - q / 2, y0 + .17, zb - .02), (c + q / 2, y0 + .17, zb - .02), (c + q / 2, y1 - .16, zb - .02), (c - q / 2, y1 - .16, zb - .02)], .07, .05, "Olive", "Olive", (0, 0, 1), .02)
        for y in (.3, .5, .7): b.box((c, y0 + h * y, zb + .01), (q - .16, .05, .03), "Olive", b=.008)
        for t in (-.2, .2): x = c + t * q * 1.1; b.cyl((x, y0 + .12, zb + .045), (x, y1 - .1, zb + .045), .016, n=6, mat="Steel"); b.box((x, y0 + h * .42, zb + .06), (.04, .05, .03), "WallTrim", b=0); b.box((x + .09, y0 + h * .42, zb + .075), (.2, .03, .012), "Steel", b=0)
        for y in (.18, .5, .82): b.box((c + s * q / 2, y0 + h * y, zb + .03), (.07, .11, .04), "WallTrim", b=.006)


def barracks():
    b = B(); r = random.Random(7); Y0, HC = .14, 2.46; YT = Y0 + HC; CX, CW, CZ, CL = 2.2, 1.86, .28, 4.9; Z0, Z1 = CZ - CL / 2, CZ + CL / 2
    b.box((0, .07, .28), (6.55, .14, 5.2), "Concrete", b=.03)
    for s in (-1, 1): container(b, s * CX, CZ, CW, CL, Y0, HC, -s, 11 + s)
    # --- giris holu
    zd = -2.0; b.poly([(-1.3, Y0 + .012, zd - .05), (1.3, Y0 + .012, zd - .05), (1.3, Y0 + .012, -.8), (-1.3, Y0 + .012, -.8)], "WallTrim", (0, 1, 0))
    for s in (-1, 1):
        b.box((s * 1.13, Y0 + 1.2, zd), (.34, 2.4, .12), "Olive", b=.02); b.box((s * .92, Y0 + 1.12, zd - .05), (.11, 2.24, .16), "WallTrim", b=.015)
        b.poly([(s * .96, Y0, zd), (s * .96, Y0, -.8), (s * .96, 2.45, -.8), (s * .96, 2.45, zd)], "SheetMetal", (-s, 0, 0))
        b.stripes((s * .92 - .05, Y0 + .02, zd - .1335), (1, 0, 0), (0, 1, 0), .10, 1.1, (0, 0, -1), .16)
        for k in range(4): b.bolt((s * 1.2, Y0 + .35 + k * .55, zd - .06), (0, 0, -1))
    b.box((0, 2.42, zd - .05), (2.0, .16, .18), "WallTrim", b=.02); b.poly([(-.96, 2.44, zd), (.96, 2.44, zd), (.96, 2.44, -.8), (-.96, 2.44, -.8)], "SheetMetal", (0, -1, 0)); b.poly([(-1, Y0, -.8), (1, Y0, -.8), (1, 2.45, -.8), (-1, 2.45, -.8)], "Dark", (0, 0, -1))
    for s in (-1, 1):                                                        # icerideki cift kanat celik kapi
        x = s * .46; b.frame([(x - .44, Y0 + .02, -.81), (x + .44, Y0 + .02, -.81), (x + .44, 2.3, -.81), (x - .44, 2.3, -.81)], .08, .06, "Olive", "Olive", (0, 0, -1), .025); b.box((x, 1.0, -.85), (.7, .06, .04), "WallTrim"); b.box((x - s * .28, 1.2, -.88), (.03, .26, .04), "Steel")
        b.frame([(x - .2, 1.55, -.835), (x + .2, 1.55, -.835), (x + .2, 1.95, -.835), (x - .2, 1.95, -.835)], .04, .04, "WallTrim", "WindowLit", (0, 0, -1), .01)
    b.box((0, 2.38, -1.4), (.12, .05, .8), "WallTrim"); b.box((0, 2.35, -1.4), (.08, .03, .7), "Lamp", b=0)
    # basamak ve izgara paspas
    b.box((0, .05, -2.62), (1.9, .10, .5), "Concrete", b=.025); b.box((0, .105, -2.62), (1.5, .012, .38), "WallTrim", b=0)
    for k in range(9): b.box((-.66 + k * .165, .116, -2.62), (.03, .014, .36), "Steel", b=0)
    # sacak: branda, borulu cerceve
    aw = lambda x, t: (x, 2.66 - .27 * t - .035 * math.sin(t * math.pi) - .03 * (1 - math.cos(x * TAU / .95)) * .5 * math.sin(t * math.pi), -2.1 - .84 * t)
    for up in (1, -1): b.surf([-1.2 + i * .24 for i in range(11)], [0, .25, .5, .75, .86, 1], lambda x, t, up=up: V(aw(x, t)) + V((0, .012 * up, 0)), (0, up, 0), "Canvas", [(rects(-1.2, 1.2, .86, 1), "PaintPale")] if up > 0 else [])
    for i in range(8): x = -1.05 + i * .3; e = aw(x, 1); b.plate([(x - .148, e[1], e[2]), (x + .148, e[1], e[2]), (x + .12, e[1] - .13, e[2] - .01), (x - .12, e[1] - .13, e[2] - .01)], .012, "Canvas" if i % 2 else "PaintPale", .003, (0, 0, -1))
    b.tube([(-1.2, 2.65, -2.1), (-1.2, 2.37, -2.94), (1.2, 2.37, -2.94), (1.2, 2.65, -2.1)], .02, 6, "Steel")
    for s in (-1, 1): b.tube([(s * 1.2, 1.95, -2.1), (s * 1.2, 2.39, -2.86)], .015, 6, "Steel"); b.lamp((s * 1.14, 2.02, zd - .06))
    # --- gergi branda cati: tonoz + boyali yildiz ve rutbe cizgileri
    W, YE, HV, ZA, ZB = 1.5, YT + .05, 1.02, -2.42, 2.86; ARC = 3.75
    def vault(u, v, o=0.):
        a = math.pi * (.5 + u / ARC); x, y = math.cos(a), max(0, math.sin(a)); X = -sg(x) * abs(x) ** .8 * W if abs(x) > 1e-6 else 0; Y = YE + HV * y ** .75; k = (v - ZA) / (ZB - ZA)
        sag = (.5 - .5 * math.cos(k * 5 * TAU)) * .06 * y + fbm((X, Y, v), 1.3, 4, 3) * .022 * min(1, y * 3); return X * (1 - sag * .4), Y - sag + o, v
    us = [-ARC / 2 + ARC * i / 22 for i in range(23)]; vs = [ZA + (ZB - ZA) * i / 25 for i in range(26)]; pal = []
    st, wd = .27, 1.22
    for k in range(3):                                                       # sivri uc arkaya (+Z): on taraftan bakinca yukari
        z = -1.62 + k * .62; pal.append(([(-wd, z - .52), (-.03, z), (-.03, z + st + .06), (-wd, z - .52 + st + .06)], "PaintPale")); pal.append(([(wd, z - .52), (.03, z), (.03, z + st + .06), (wd, z - .52 + st + .06)], "PaintPale"))
    pal += [(star((0, 1.42), .80), "PaintPale")] + [(rects(-ARC / 2, ARC / 2, z - .045, z + .045), "Olive") for z in (ZA + .06, ZB - .06)]
    b.surf(us, vs, vault, lambda c: (math.sin(c.x / ARC * math.pi), .3, 0), "Canvas", pal)
    for i in range(12):                                                      # ic yuz (uclardan gorunur)
        u0, u1 = us[0] + ARC * i / 12, us[0] + ARC * (i + 1) / 12; m_ = (u0 + u1) / 2
        for z0, z1 in ((ZA, ZA + .7), (ZB - .4, ZB)): b.poly([vault(u0, z0, -.03), vault(u1, z0, -.03), vault(u1, z1, -.03), vault(u0, z1, -.03)], "Canvas", (-math.sin(m_ / ARC * math.pi), -.3, 0))
    for z in (ZA, ZB): b.tube([vault(u, z, -.015) for u in us[::2]], .03, 6, "Steel")
    for z in (-2.2, .32, 2.45): b.tube([V(vault(u, z, .012)) for u in us[1:-1:2]], .016, 4, "Olive", False)
    for s in (-1, 1):                                                        # etek borusu, ip gergiler, kazik
        b.tube([(s * (W + .0), YE + .01, ZA), (s * (W + .0), YE + .01, ZB)], .028, 6, "Steel")
        for k in range(9): z = ZA + .25 + k * .6; b.box((s * W, YE + .03, z), (.07, .075, .05), "WallTrim", b=0); b.tube([(s * W, YE + .04, z), (s * (W + .23), YT + .02, z + .06)], .009, 4, "Sand", False); b.box((s * (W + .24), YT + .015, z + .06), (.07, .05, .05), "Steel", b=0)
    for z, d in ((-2.12, -1), (2.62, 1)):                                    # alinliklar
        q = [vault(u, z, -.05) for u in us[::2]]; b.poly([(p[0], p[1], z) for p in q], "Canvas", (0, 0, d))
    # capraz tufek tabelasi
    b.plate([(-.82, 2.73, -2.13), (.82, 2.73, -2.13), (.66, 3.40, -2.13), (-.66, 3.40, -2.13)], .04, "WallTrim", .01, (0, 0, -1)); sc = .60
    for m in (-1, 1):
        q = [V((m * p[0], p[1], 0)) for p in xf([(x * sc, y * sc) for x, y in rifle()], (0, 0), .42)]; tri = delaunay_2d_cdt([V((p.x, p.y)) for p in q], [(i, (i + 1) % len(q)) for i in range(len(q))], [], 1, 1e-5); z = -2.177 - (.006 if m > 0 else 0)
        for f in tri[2]: b.poly([(tri[0][i].x, 3.06 + tri[0][i].y, z) for i in f], "PaintPale", (0, 0, -1))
    # --- on yuz: pencereler, stencil plaka, kum torbalari
    for s in (-1, 1):
        x = s * CX; b.window((x, 1.62, Z0 + .055), .86, .62, 0, "WindowLit", (1, 1), 58)
        b.plate([(x - .42, 2.13, Z0 + .03), (x + .42, 2.13, Z0 + .03), (x + .42, 2.4, Z0 + .03), (x - .42, 2.4, Z0 + .03)], .02, "WallTrim", .005, (0, 0, -1)); b.digits((x, 2.265, Z0 + .008), "17" if s < 0 else "18", .17)
        b.bags((s * 1.22, .0, -2.52), (s * 3.38, 0, -2.52), 4, r); b.bags((s * 1.75, .0, -2.80), (s * 3.38, 0, -2.80), 2, r)
        # yanlar
        w = s * (CX + CW / 2); yaw = -90 * s
        for z in (-.95, 1.35): b.window((w - s * .055, 1.62, z), .78, .55, yaw, "WindowLit" if z * s < 1 else "Glass", (1, 1), 50)
        b.bags((s * 3.31, 0, -2.25), (s * 3.31, 0, .1), 3, r); b.bags((s * 3.31, 0, .15), (s * 3.31, 0, 2.6), 2, r); b.lamp((w, 2.12, .2), yaw)
        b.tube([(w + s * .02, .5, 2.35), (w + s * .02, 2.3, 2.35), (w + s * .02, 2.3, .55), (w + s * .02, 2.12, .3)], .018, 6, "Dark")
        b.box((w + s * .03, 1.05, 2.35), (.12, .42, .3), "SheetMetal", b=.015); b.box((w + s * .092, 1.05, 2.35), (.006, .12, .1), "Hazard", b=0)
    # --- arka
    zb = 2.6; b.corr((-1.28, Y0, zb), (1, 0, 0), (0, 1, 0), 2.56, YT - Y0 + .1, (0, 0, 1), "SheetMetal", .27, .045, seed=4); b.window((-.55, 1.7, zb + .02), .7, .5, 180, "WindowLit", (1, 1), 45)
    b.frame([(.15, 1.25, zb + .03), (1.05, 1.25, zb + .03), (1.05, 2.15, zb + .03), (.15, 2.15, zb + .03)], .07, .1, "WallTrim", "Dark", (0, 0, 1), .02)
    for k in range(6): b.box((.6, 1.38 + k * .13, zb + .1), (.78, .1, .016), "SheetMetal", (-35, 0, 0), 0)
    b.crate((-.75, Y0, 2.66), 0, (.8, .34, .3)); b.box((.55, .5, 2.72), (1.0, .66, .22), "Olive", b=.03); [b.box((.2 + k * .14, .52, 2.84), (.07, .42, .02), "Dark", b=0) for k in range(4)]; b.box((.85, .62, 2.84), (.22, .2, .015), "Hazard", b=0); b.cyl((.95, .8, 2.75), (.95, 1.12, 2.75), .035, n=8, mat="Rust")
    # --- sol cati: nobet yuvasi, projektor, kamuflaj agi
    y = YT + .02; x0, x1, z0, z1 = -3.0, -1.86, -2.02, -.35
    b.bags((x0 - .0, y, z0), (x1, y, z0), 3, r); b.bags((x0, y, z0 + .3), (x0, y, z1), 3, r); b.bags((x1 + .02, y, z0 + .3), (x1 + .02, y, z1), 2, r)
    P4 = [(-3.05, -2.1), (-1.72, -2.1), (-1.72, .25), (-3.05, .25)]; T4 = (2.02, 2.12, 1.95, 1.88)
    for (x, z), h in zip(P4, T4): b.cyl((x, y - .02, z), (x, y + h + .06, z), .024, n=6, mat="Wood")
    def net(u, v):
        a, c = T4[0] * (1 - u) + T4[1] * u, T4[3] * (1 - u) + T4[2] * u; X, Z = -3.38 + 1.95 * u, -2.42 + 2.95 * v; e = max(0, abs(u - .5) * 2 - .8) / .2, max(0, abs(v - .5) * 2 - .8) / .2
        return X, y + a * (1 - v) + c * v - .16 * math.sin(u * math.pi) * math.sin(v * math.pi) - .20 * e[0] ** 2 - .20 * e[1] ** 2 + fbm((X, 0, Z), 1.4, 2, 3) * .07, Z
    b.net(net, 14, 19, r, .3)
    b.crate((-2.45, y, -.75), 12, (.62, .28, .34)); b.crate((-2.42, y + .29, -.76), -9, (.5, .22, .3), "Wood"); b.flood((-1.62, YT + .02, -2.05), -14, 28, .55)
    # arka kisim: kapak, cephane sandiklari, tente rulolari
    b.box((-2.45, y + .06, 1.0), (.8, .14, .8), "WallTrim", b=.02); b.box((-2.45, y + .15, 1.0), (.7, .05, .7), "Olive", b=.015); b.tube([(-2.6, y + .17, 1.0), (-2.6, y + .22, 1.0), (-2.3, y + .22, 1.0), (-2.3, y + .17, 1.0)], .012, 5, "Steel")
    for (x, z, a, h) in ((-2.72, 2.0, 4, 0), (-2.72, 2.42, -3, 0), (-2.68, 2.2, 8, .35), (-2.02, 2.25, 88, 0)): b.crate((x, y + h, z), a)
    for k in range(4): b.jerry((-2.15 + (k % 2) * .4, y, 1.55 + (k // 2) * .19), 2 * k)
    b.tube([(-3.1, y, .55), (-3.1, y + .8, .55), (-3.1, y + .8, 2.66), (-1.6, y + .8, 2.66), (-1.6, y, 2.66)], .02, 6, "WallTrim"); b.tube([(-3.1, y + .42, .55), (-3.1, y + .42, 2.66), (-1.6, y + .42, 2.66)], .016, 6, "WallTrim"); [b.cyl((x, y, z), (x, y + .8, z), .018, n=6, mat="WallTrim") for x, z in ((-3.1, 1.6), (-3.1, 2.66), (-2.35, 2.66))]
    # --- sag cati: klimalar, depo, anten, havalandirma
    b.ac((2.5, y, -1.5)); b.ac((2.5, y, -.45), 0); b.box((1.85, y + .1, -1.0), (.16, .16, 1.9), "SheetMetal", b=.02); b.box((2.0, y + .1, .05), (.4, .15, .15), "SheetMetal", b=.02)
    b.drum((2.45, y + .38, .55), "Olive", "PaintPale", .34, 1.0, 16, (0, 0, 1)); [b.box((2.45, y + .1, z), (.62, .22, .08), "WallTrim", b=.01) for z in (.75, 1.35)]; [b.lathe((2.45, y + .38, z), (0, 0, 1), [(0, .355), (.05, .355)], 16, "Steel", False) for z in (.72, 1.32)]
    b.tube([(2.45, y + .05, .55), (2.1, y + .05, .5), (1.85, y + .05, .3)], .025, 6, "Dark")
    ax, az = 2.1, 2.2; b.box((ax, y + .02, az), (.4, .05, .4), "WallTrim"); b.cyl((ax, y, az), (ax, y + 1.0, az), .04, n=8, mat="WallTrim"); b.cyl((ax, y + .95, az), (ax, y + 1.85, az), .022, .015, 6, "WallTrim"); b.cyl((ax + .3, y + .8, az), (ax + .3, y + 2.3, az), .011, .004, 5, "Dark"); b.box((ax + .15, y + .82, az), (.34, .03, .03), "WallTrim", b=0)
    for k in range(5): b.box((ax, y + 1.15 + k * .15, az), (.62 - k * .07, .014, .014), "Steel", b=0)
    for a in (40, 160, 280): c = math.radians(a); b.tube([(ax, y + 1.3, az), (ax + .62 * math.cos(c), y + .02, az + .52 * math.sin(c))], .005, 3, "Dark", False)
    b.lathe((ax, y + 1.85, az), (0, 1, 0), [(0, .03), (.05, .03), (.08, .01)], 8, "LightRed")
    b.lathe((2.82, y, 1.95), (0, 1, 0), [(0, .13), (.3, .13), (.3, .22), (.36, .22), (.46, .04)], 12, "SheetMetal"); b.box((2.85, y + .13, 2.45), (.42, .26, .36), "Olive", b=.02); b.tube([(2.85, y + .1, 2.2), (2.6, y + .03, 1.95), (2.2, y + .03, 2.15)], .014, 5, "Dark")
    return b.done("SM_Base_Barracks")


# ------------------------------------------------------------------ garaj
GX, GZ, EAVE, RIDGE, DW, DH = 3.35, 3.7, 4.02, 4.98, 2.15, 3.36       # hol yarim olculeri, sacak, mahya, kapi yarim genislik / ust


def garage():
    b = B(); r = random.Random(3); FY = .08; k = (RIDGE - EAVE) / GZ; roofy = lambda z: RIDGE + .06 - abs(z) * k
    b.box((0, FY / 2, -.05), (2 * GX + .5, FY, 7.9), "Concrete", b=.03)
    # tasiyici: disa vuran I kolonlar
    for s in (-1, 1):
        for z in (-3.62, -1.85, 0, 1.85, 3.62): b.beam((s * (GX + .06), FY, z), (s * (GX + .06), roofy(z) - .16, z), .19, .022, "WallTrim", (1, 0, 0)); b.box((s * (GX + .06), FY + .02, z), (.34, .04, .34), "WallTrim"); [b.bolt((s * (GX + .06) + i * .12, FY + .04, z + j * .12), (0, 1, 0), .02) for i in (-1, 1) for j in (-1, 1)]
        for z in (-GZ, GZ): b.box((s * (GX - .02), EAVE / 2, z), (.2, EAVE, .2), "WallTrim", b=.02)
        # yan duvar: beton etek, oluklu sac, ic kaplama
        b.box((s * GX, .42, 0), (.16, .7, 2 * GZ - .1), "Concrete", b=.03)
        for j, (z0, z1) in enumerate(((-3.6, -1.85), (-1.85, 0), (0, 1.85), (1.85, 3.6))):
            zz = [z0 + (z1 - z0) * i / 24 for i in range(25)]; n = max(1, round((z1 - z0) / .29)); p = (z1 - z0) / n; prev = None; mt = "Rust" if (s, j) in ((-1, 2),) else "Olive"
            for i in range(n):
                for t, d in ((0, 0), (.32, 0), (.46, 1), (.86, 1), (1, 0)):
                    z = z0 + (i + t) * p; x = s * (GX + d * .045); cur = (b.v((x, .78, z)), b.v((x, roofy(z) - .1, z)))
                    if prev and t: b.f((prev[0], cur[0], cur[1], prev[1]), mt, (s, 0, 0))
                    prev = cur
        q = [(s * (GX - .09), FY, -GZ), (s * (GX - .09), FY, GZ), (s * (GX - .09), roofy(GZ) - .1, GZ), (s * (GX - .09), roofy(0) - .1, 0), (s * (GX - .09), roofy(GZ) - .1, -GZ)]; b.poly(q, "SheetMetal", (-s, 0, 0))
        b.box((s * (GX + .03), .79, 0), (.15, .05, 2 * GZ - .1), "WallTrim"); b.box((s * (GX - .1), 1.36, 0), (.03, .05, 2 * GZ - .3), "PaintPale", b=0); b.poly([(s * (GX - .095), FY, -GZ), (s * (GX - .095), FY, GZ), (s * (GX - .095), 1.34, GZ), (s * (GX - .095), 1.34, -GZ)], "Olive", (-s, 0, 0)); [b.beam((s * (GX - .17), FY, z), (s * (GX - .17), EAVE - .1, z), .13, .016, "WallTrim", (1, 0, 0)) for z in (-1.85, 0, 1.85)]; [b.box((s * (GX - .12), y, 0), (.05, .08, 2 * GZ - .2), "WallTrim", b=0) for y in (2.4, 3.3)]
        b.box((s * (GX + .07), 2.36, 0), (.05, .09, 2 * GZ - .1), "WallTrim")
    # on cephe
    for s in (-1, 1):
        a, c = (DW, GX) if s > 0 else (-GX, -DW); m = s * (DW + GX) / 2; b.box((m, .42, -GZ), (GX - DW, .7, .18), "Concrete", b=.03); b.corr((a, .78, -GZ), (1, 0, 0), (0, 1, 0), GX - DW, EAVE - .82, (0, 0, -1), "Olive", .29, .045, seed=5 + s)
        b.poly([(a, FY, -GZ + .1), (c, FY, -GZ + .1), (c, EAVE, -GZ + .1), (a, EAVE, -GZ + .1)], "SheetMetal", (0, 0, 1))
        b.box((m, .79, -GZ - .03), (GX - DW, .05, .15), "WallTrim")
        x = s * (DW + .03); b.box((x, DH / 2 + .1, -GZ + .02), (.22, DH + .12, .34), "WallTrim", b=.02); b.stripes((x - .1, FY + .02, -GZ - .155), (1, 0, 0), (0, 1, 0), .2, 1.7, (0, 0, -1), .17); b.stripes((x - s * .115, FY + .02, -GZ - .13), (0, 0, 1), (0, 1, 0), .28, 1.7, (-s, 0, 0), .17)
        b.lathe((s * 2.42, 0, -3.86), (0, 1, 0), [(0, .1), (.72, .1), (.78, .06)], 12, "Hazard"); b.lathe((s * 2.42, .42, -3.86), (0, 1, 0), [(0, .103), (.14, .103)], 12, "Dark", False)
        b.window((s * 2.83, 1.75, -GZ - .02), .62, .8, 0, "WindowLit", (1, 2)); b.lamp((s * 2.83, 2.72, -GZ - .05))
    b.box((0, EAVE - .32, -GZ + .06), (2 * DW + .3, .66, .16), "SheetMetal", b=.015); b.poly([(-GX, DH, -GZ + .15), (GX, DH, -GZ + .15), (GX, EAVE + .02, -GZ + .15), (-GX, EAVE + .02, -GZ + .15)], "SheetMetal", (0, 0, 1))
    # makara kutusu + motor
    pr = [(DH - .02, -GZ - .02), (DH - .02, -GZ - .20), (DH + .1, -GZ - .28), (DH + .34, -GZ - .28), (DH + .46, -GZ - .18), (DH + .46, -GZ - .02)]
    b.chunk([(x, y, z) for x in (-DW - .16, DW + .16) for y, z in pr], "SheetMetal", .015); b.stripes((-DW - .13, DH + .115, -GZ - .2825), (1, 0, 0), (0, 1, 0), 2 * DW + .26, .23, (0, 0, -1), .2)
    for x in (-1.4, 0, 1.4): b.chunk([(x + e, y + .012 * (1 if y > DH + .2 else -1), z - .014) for e in (-.035, .035) for y, z in pr], "WallTrim", 0)
    b.cyl((DW + .16, DH + .2, -GZ - .15), (DW + .5, DH + .2, -GZ - .15), .12, n=12, mat="WallTrim"); b.box((DW + .32, DH + .38, -GZ - .2), (.2, .12, .16), "Dark"); b.tube([(DW + .32, DH + .1, -GZ - .2), (DW + .32, DH - .15, -GZ - .09), (DW + .32, 1.35, -GZ - .09)], .018, 6, "Dark"); b.box((DW + .32, 1.25, -GZ - .1), (.14, .24, .08), "Hazard"); [b.lathe((DW + .32, 1.2 + i * .09, -GZ - .14), (0, 0, -1), [(0, .022), (.02, .02)], 8, m) for i, m in ((0, "LightRed"), (1, "Dark"))]
    # arka duvar
    b.box((0, .79, GZ + .03), (2 * GX, .05, .15), "WallTrim"); b.poly([(-GX, FY, GZ - .105), (GX, FY, GZ - .105), (GX, 1.34, GZ - .105), (-GX, 1.34, GZ - .105)], "Olive", (0, 0, -1)); b.box((0, 1.36, GZ - .11), (2 * GX, .05, .03), "PaintPale", b=0); [b.box((0, y, GZ - .12), (2 * GX - .2, .08, .05), "WallTrim", b=0) for y in (2.4, 3.3)]
    b.box((0, .42, GZ), (2 * GX, .7, .18), "Concrete", b=.03); b.corr((-GX, .78, GZ), (1, 0, 0), (0, 1, 0), 2 * GX, EAVE - .82, (0, 0, 1), "Olive", .29, .045, alt="SheetMetal", seed=8); b.poly([(-GX, FY, GZ - .1), (GX, FY, GZ - .1), (GX, EAVE, GZ - .1), (-GX, EAVE, GZ - .1)], "SheetMetal", (0, 0, -1)); b.box((0, 2.36, GZ + .06), (2 * GX, .09, .05), "WallTrim")
    for x in (-2.2, 0, 2.2): b.window((x, 3.0, GZ + .02), 1.25, .62, 180, "WindowLit", (3, 1))
    b.box((-1.5, 1.12, GZ + .05), (1.0, 2.08, .08), "WallTrim", b=.015); b.box((-1.5, 1.1, GZ + .1), (.86, 1.96, .05), "Olive", b=.015); b.box((-1.18, 1.1, GZ + .15), (.05, .18, .05), "Steel"); b.lamp((-1.5, 2.45, GZ + .08), 180); b.box((-1.5, .04, GZ + .16), (1.2, .08, .26), "Concrete")
    b.box((1.2, 1.25, GZ + .14), (.7, 1.0, .22), "SheetMetal", b=.02); b.box((1.2, 1.45, GZ + .255), (.16, .16, .01), "Hazard", b=0); [b.tube([(1.0 + i * .13, .75, GZ + .12), (1.0 + i * .13, .2, GZ + .12)], .02, 6, "Dark") for i in range(4)]; b.tube([(1.2, 1.75, GZ + .12), (1.2, 2.2, GZ + .12), (2.9, 2.2, GZ + .12), (2.9, 3.85, GZ + .12)], .025, 6, "WallTrim")
    # --- cati: oluklu, boyali disli amblemi her iki yamacta
    X = GX + .28; ZE = GZ + .16; n = 26; p = 2 * X / n; us, hh = [], {}
    for i in range(n):
        for t, d in ((0, 0), (.3, 0), (.42, 1), (.82, 1)): u = -X + (i + t) * p; us.append(u); hh[len(us) - 1] = d
    us.append(X)
    def hgt(u): i = min(n - 1, int((u + X) / p)); t = (u + X) / p - i; return .04 * (0 if t < .3 else (t - .3) / .12 if t < .42 else 1 if t < .82 else (1 - t) / .18)
    for s in (-1, 1):
        em = gear((0, s * 2.33), 1.28, "WallSteel"); lines = [(rects(-X, X, *sorted((s * (ZE - .16), s * ZE))), "Rust")] if s > 0 else []
        b.surf(us, sorted([s * .02, s * ZE]), lambda u, v: (u, roofy(v) + hgt(u), v), (0, 1, 0), "SheetMetal", lines + em, True)
        b.poly([(-X, roofy(0) - .05, 0), (X, roofy(0) - .05, 0), (X, roofy(ZE) - .05, s * ZE), (-X, roofy(ZE) - .05, s * ZE)], "SheetMetal", (0, -1, 0))
        # oluk + inis borusu
        g = roofy(ZE) - .03; b.box((0, g - .02, s * (ZE + .01)), (2 * X, .13, .05), "WallTrim"); b.box((0, g - .075, s * (ZE + .07)), (2 * X + .04, .03, .14), "WallTrim", b=0); b.box((0, g - .02, s * (ZE + .13)), (2 * X + .04, .11, .025), "WallTrim", b=0)
        for x in (-1, 1): b.tube([(x * (X - .1), g - .08, s * (ZE + .06)), (x * (X - .1), g - .28, s * (ZE - .02)), (x * (GX + .16), g - .5, s * (GZ + .08)), (x * (GX + .16), .25, s * (GZ + .08)), (x * (GX + .16), .12, s * (GZ + .16))], .045, 8, "WallTrim")
        for x in (-1, 1): b.plate([(x * (X - .02), roofy(0) + .06, 0), (x * (X - .02), roofy(ZE) + .06, s * ZE), (x * (X - .02), roofy(ZE) - .14, s * ZE), (x * (X - .02), roofy(0) - .14, 0)], .05, "WallTrim", .01, (x, 0, 0))
        # tepe pencereleri
        a = math.degrees(math.atan(k)) * s
        for x in (-2.55, 2.55):
            z = s * 2.25
            with b.at((x, roofy(z) + .03, z), 0, a):
                b.frame([(-.5, 0, -.95), (.5, 0, -.95), (.5, 0, .95), (-.5, 0, .95)], .07, .13, "WallTrim", "WindowLit", (0, 1, 0), .07); b.box((0, .1, 0), (.03, .03, 1.76), "WallTrim", b=0); [b.box((0, .1, j * .44), (.86, .03, .03), "WallTrim", b=0) for j in (-1, 0, 1)]
    # isiklik (mahya boyunca)
    LX, LZ = 2.35, .52; yb, yt = roofy(LZ) + .02, RIDGE + .47
    b.box((0, yb + .03, 0), (2 * LX + .1, .16, 2 * LZ + .1), "WallTrim", b=.02)
    for s in (-1, 1):
        b.poly([(-LX, yb + .08, s * (LZ - .03)), (LX, yb + .08, s * (LZ - .03)), (LX, yt, s * (LZ - .03)), (-LX, yt, s * (LZ - .03))], "WindowLit", (0, 0, s)); b.poly([(s * LX, yb, -LZ), (s * LX, yb, LZ), (s * LX, yt, LZ), (s * LX, yt + .16, 0), (s * LX, yt, -LZ)], "Olive", (s, 0, 0))
        for i in range(11): b.box((-LX + i * LX / 5, (yb + yt) / 2 + .04, s * LZ), (.05 if i % 5 else .09, yt - yb, .06), "WallTrim", b=0)
        b.box((0, (yb + yt) / 2 + .06, s * LZ), (2 * LX, .03, .05), "WallTrim", b=0)
        b.corr((-LX - .16, yt + .02, s * (LZ + .16)), (1, 0, 0), V((0, .19, -s * (LZ + .16))).normalized(), 2 * LX + .32, math.hypot(.19, LZ + .16), V((0, 1, s * .28)).normalized(), "SheetMetal", .28, .03, alt="Rust", seed=12 + s); b.box((0, yt + .005, s * (LZ + .15)), (2 * LX + .32, .06, .03), "WallTrim", b=0)
    b.tube([(-LX - .18, yt + .24, 0), (LX + .18, yt + .24, 0)], .05, 6, "WallTrim")
    for x in (-3.0, 3.0): b.tube([(x - .55 if x < 0 else x - .58, roofy(0) + .05, 0), (x + .55 if x > 0 else x + .58, roofy(0) + .05, 0)], .06, 6, "WallTrim")
    # cati ustu: turbin havalandirmalar, egzoz bacasi, kablo
    for x, z in ((3.0, -.85), (-3.05, .85), (3.0, .75)):
        y = roofy(z); b.box((x, y + .03, z), (.44, .16, .44), "WallTrim", b=.02); b.cyl((x, y, z), (x, y + .26, z), .14, n=12, mat="SheetMetal"); b.lathe((x, y + .26, z), (0, 1, 0), [(0, .12), (.03, .2), (.14, .235), (.25, .2), (.31, .07)], 14, "Steel")
        for i in range(14): a = i * TAU / 14; b.box((x + .228 * math.cos(a), y + .4, z + .228 * math.sin(a)), (.02, .24, .03), "Dark", (0, -math.degrees(a) + 35, 0), 0)
    # --- sag: sundurma ek bina
    x0, x1, z0, z1 = GX + .1, 4.28, -1.2, 3.45; ys = lambda x: 2.72 - (x - x0) * .42
    b.box(((x0 + x1) / 2, .06, (z0 + z1) / 2), (x1 - x0 + .1, .12, z1 - z0 + .1), "Concrete", b=.02); b.corr((x1, .1, z0), (0, 0, 1), (0, 1, 0), z1 - z0, ys(x1) - .12, (1, 0, 0), "Olive", .29, .04, alt="Rust", seed=21)
    for z, d in ((z0, -1), (z1, 1)): b.poly([(x0, .1, z), (x1, .1, z), (x1, ys(x1) - .03, z), (x0, ys(x0) - .03, z)], "Olive", (0, 0, d)); [b.box((x, ys(x) / 2, z), (.08, ys(x) - .06, .08), "WallTrim") for x in (x0 + .06, x1 - .02)]
    b.corr((x0 - .02, ys(x0) + .0, z0 - .15), (0, 0, 1), V((1, -.42, 0)).normalized(), z1 - z0 + .3, (x1 - x0 + .13) * 1.085, V((.42, 1, 0)).normalized(), "SheetMetal", .28, .035, alt="Rust", seed=2); b.box((x1 + .1, ys(x1) - .055, (z0 + z1) / 2), (.04, .1, z1 - z0 + .3), "WallTrim"); b.box((x0, ys(x0) + .03, (z0 + z1) / 2), (.12, .08, z1 - z0 + .3), "WallTrim")
    b.window((x1 + .02, 1.5, .1), .8, .6, -90, "WindowLit", (1, 1)); b.window((x1 + .02, 1.5, 1.7), .8, .6, -90, "Glass", (1, 1)); b.box((x1 + .02, 1.02, 2.85), (.05, 1.9, .78), "WallTrim", b=.01); b.box((x1 + .05, 1.0, 2.85), (.04, 1.8, .66), "Olive", b=.01); b.lamp((x1 + .03, 1.98, .9), -90)
    # egzoz: ek binadan catiya
    ex, ez = 3.95, .55; ye = ys(ex); b.box((ex, ye + .06, ez), (.5, .2, .5), "WallTrim", b=.02); b.lathe((ex, ye, ez), (0, 1, 0), [(0, .17), (1.0, .17), (1.0, .19), (1.06, .19), (1.06, .17), (2.45, .165), (2.45, .19), (2.5, .19), (2.5, .15), (2.35, .14, "Dark"), (2.35, .001, "Dark")], 14, "Rust", False)
    for a in range(3): c = a * TAU / 3 + .4; b.box((ex + .16 * math.cos(c), ye + 2.6, ez + .16 * math.sin(c)), (.02, .22, .02), "Steel", b=0)
    b.lathe((ex, ye + 2.68, ez), (0, 1, 0), [(0, .27), (.02, .27), (.14, .02)], 14, "Rust"); b.tube([(ex, ye + 1.6, ez), (GX - .1, ye + 1.55, ez)], .02, 6, "Steel")
    b.ac((3.9, ys(3.9) + .03, 2.35), 0, .7, .45, .7)
    # --- sag on: gaz tupleri kafesi
    for i, (m, h) in enumerate((("ClothBlue", 1.3), ("PaintPale", 1.22), ("Olive", 1.3), ("ClothBlue", 1.26))): x, z = 3.72 + (i % 2) * .3, -2.2 + (i // 2) * .3; b.lathe((x, 0, z), (0, 1, 0), [(0, .115), (h, .115), (h + .1, .06), (h + .14, .035), (h + .22, .035)], 10, m)
    b.tube([(3.52, .8, -2.42), (4.2, .8, -2.42), (4.2, .8, -1.68), (3.52, .8, -1.68)], .012, 5, "Steel"); b.tube([(3.5, 0, -2.44), (3.5, 1.05, -2.44), (4.23, 1.05, -2.44), (4.23, 0, -2.44)], .02, 6, "Hazard")
    for i in range(3): b.tyre((3.98, .13 + i * .25, -3.2), (0, 1, 0), .42, .24)
    b.tyre((4.02 + .03, .86, -3.17), (.05, 1, .03), .40, .22)
    # --- sol: yakit varilleri, ikmal pompasi, palet
    b.box((-3.98, .06, 1.9), (1.0, .12, 2.7), "WallTrim", b=.02)
    for i, (x, z, m, bd) in enumerate(((-3.72, .9, "Rust", None), (-4.24, 1.05, "Olive", "Hazard"), (-3.74, 1.55, "Olive", "Hazard"), (-4.22, 1.7, "ClothBlue", None), (-3.72, 2.2, "Olive", "Hazard"), (-4.23, 2.34, "Rust", None), (-3.76, 2.86, "Olive", "Hazard"))): b.drum((x, .12, z), m, bd, .26, .82, 12)
    b.drum((-3.55, 1.2, 1.55), "Olive", "Hazard", .26, .82, 12, V((-1, .06, .05)).normalized()); [b.box((x, .97, 1.55), (.06, .07, .66), "Wood", b=0) for x in (-3.7, -4.2)]
    b.box((-3.95, .6, -.2), (.5, 1.2, .42), "Hazard", b=.03); b.box((-3.95, .95, -.415), (.36, .3, .02), "Dark", b=0); b.box((-3.95, .95, .015), (.36, .3, .02), "Dark", b=0); b.box((-3.95, 1.26, -.2), (.56, .1, .48), "WallTrim", b=.02); b.tube([(-4.2, .9, -.2), (-4.34, .7, -.2), (-4.34, .25, -.25), (-4.2, .1, -.45), (-3.95, .06, -.55), (-3.8, .3, -.5), (-3.7, .8, -.3)], .022, 6, "Dark"); b.box((-3.95, .03, -.2), (.7, .06, .6), "Concrete")
    b.crate((-3.95, 0, -1.45), 88, (.9, .4, .5), "Wood"); b.crate((-3.98, 0, -2.2), 95, (.8, .34, .42)); b.crate((-3.95, .35, -2.18), 80, (.7, .3, .36)); [b.jerry((-4.12 + i * .02, 0, -2.85 - i * .2), 4 * i - 3) for i in range(3)]; b.lamp((-GX - .05, 2.62, -.95), 90); b.lamp((-GX - .05, 2.62, 2.75), 90)
    b.ladder((-GX - .24, 0, 3.3), roofy(3.3) + .5, .42, 90)
    # --- ic mekan
    for s in (-1, 1): b.poly([(s * 1.42 - .05, FY + .006, -3.6), (s * 1.42 + .05, FY + .006, -3.6), (s * 1.42 + .05, FY + .006, 2.1), (s * 1.42 - .05, FY + .006, 2.1)], "Hazard", (0, 1, 0))
    b.stripes((-1.47, FY + .006, 2.1), (1, 0, 0), (0, 0, 1), 2.94, .22, (0, 1, 0), .16); b.stripes((-DW + .1, FY + .006, -3.95), (1, 0, 0), (0, 0, 1), 2 * DW - .2, .3, (0, 1, 0), .22); b.poly([(p[0], FY + .004, p[1]) for p in [(.35 + (.42 + .09 * math.sin(i * 2.3)) * math.cos(i * TAU / 14), -1.2 + (.5 + .1 * math.sin(i * 1.7)) * math.sin(i * TAU / 14)) for i in range(14)]], "Dark", (0, 1, 0))
    b.box((0, FY + .004, 0), (.34, .012, 2.6), "Dark", b=0); [b.box((0, FY + .012, -1.2 + i * .2), (.32, .012, .05), "Steel", b=0) for i in range(13)]
    b.box((-2.9, .95, -1.0), (.66, .07, 3.2), "Wood", b=.01); [b.box((x, .5, z), (.06, .86, .06), "WallTrim", b=0) for x in (-3.16, -2.63) for z in (-2.5, -1.0, .5)]; b.box((-2.9, .55, .1), (.56, .7, .7), "Awning", b=.015); [b.box((-2.61, .32 + i * .2, .1), (.02, .025, .4), "Steel", b=0) for i in range(4)]; b.box((-2.9, .3, -1.6), (.6, .03, 1.7), "WallTrim", b=0)
    b.box((-2.8, 1.05, -2.2), (.16, .14, .22), "ClothBlue", b=.015); b.box((-2.66, 1.13, -2.2), (.1, .1, .2), "Steel", b=.01); b.box((-2.9, 1.08, -1.4), (.4, .2, .26), "Awning", b=.015); b.jerry((-3.0, .985, -.7), 90); b.box((-3.22, 1.75, -1.2), (.03, 1.1, 2.4), "Wood", b=.01)
    for i in range(9): b.box((-3.19, 1.7 + .24 * math.sin(i * 2.2), -2.2 + i * .25), (.02, .34 + .1 * math.sin(i), .05), "Steel", b=0); b.box((-3.185, 1.9 + .24 * math.sin(i * 2.2), -2.2 + i * .25), (.025, .07, .13), "Steel", b=0)
    for i in range(3): b.tyre((2.75, FY + .13 + i * .25, -2.55), (0, 1, 0), .42, .24)
    b.tyre((2.85, .52, -1.75), V((1, .22, 0)).normalized(), .44, .26)
    [b.box((3.0, y, .4), (.5, .04, 2.6), "WallTrim", b=0) for y in (.4, 1.1, 1.8)]; [b.box((x, 1.1, z), (.05, 2.1, .05), "WallTrim", b=0) for x in (2.78, 3.22) for z in (-.88, .4, 1.68)]
    for i in range(9): y = (.42, 1.12, 1.82)[i % 3]; s = r.uniform(.24, .36); b.box((3.0, y + s / 2, -.6 + (i // 3) * .85 + r.uniform(-.1, .1)), (.38, s, r.uniform(.35, .6)), r.choice(("Wood", "Olive", "SheetMetal", "Canvas")), (0, r.uniform(-6, 6), 0), .01)
    # motor vinci + motor
    hx, hz = 2.0, 2.85; [b.box((hx + s * .4, FY + .07, hz - .1), (.07, .08, 1.3), "Hazard", b=.01) for s in (-1, 1)]; b.box((hx, FY + .07, hz + .5), (.9, .08, .08), "Hazard", b=.01); b.box((hx, 1.0, hz + .5), (.1, 1.85, .1), "Hazard", b=.01); b.box((hx, 1.98, hz + .02), (.09, .1, 1.15), "Hazard", (-9, 0, 0), .01); b.tube([(hx, .7, hz + .44), (hx, 1.88, hz + .05)], .035, 6, "Steel"); b.tube([(hx, 2.02, hz - .5), (hx, 1.5, hz - .5)], .012, 4, "Steel"); b.box((hx, 1.15, hz - .5), (.42, .46, .62), "Steel", b=.03); b.box((hx, 1.42, hz - .5), (.26, .14, .5), "Dark", b=.02); [b.cyl((hx + s * .2, 1.25, hz - .68 + j * .18), (hx + s * .32, 1.12, hz - .68 + j * .18), .035, n=6, mat="Rust") for s in (-1, 1) for j in range(3)]
    b.lathe((-2.4, .5, 2.75), (1, 0, 0), [(0, .02), (.06, .24), (1.1, .24), (1.16, .02)], 14, "ClothBlue"); b.box((-1.8, .85, 2.75), (.4, .24, .3), "Dark", b=.02); [b.box((x, .2, 2.75), (.06, .3, .4), "WallTrim", b=0) for x in (-2.15, -1.5)]
    # makaslar, vinc kirisi, sarkit lambalar
    for z in (-1.85, 0, 1.85): b.beam((-GX + .1, EAVE - .22, z), (GX - .1, EAVE - .22, z), .14); [b.tube([(x, EAVE - .15, z), (x + .55 * sg(-x), roofy(z) - .08, z)], .025, 4, "WallTrim", False) for x in (-2.6, -1.3, 1.3, 2.6)]
    b.beam((0, EAVE - .4, -2.6), (0, EAVE - .4, 3.0), .18, .02, "Hazard"); b.box((0, EAVE - .62, 1.6), (.26, .26, .4), "Hazard", b=.02); b.tube([(0, EAVE - .75, 1.6), (0, 2.75, 1.6)], .014, 4, "Steel"); b.tube([(0, 2.75, 1.6), (.06, 2.68, 1.6), (.04, 2.6, 1.6), (-.05, 2.62, 1.6)], .018, 5, "Steel")
    for x in (-1.75, 1.75):
        for z in (-2.4, .6): b.box((x, 3.42, z), (.2, .06, 1.3), "SheetMetal", b=.01); b.box((x, 3.385, z), (.1, .02, 1.2), "Lamp", b=0); [b.tube([(x, 3.45, z + s * .5), (x, 3.95, z + s * .5)], .006, 3, "Dark", False) for s in (-1, 1)]
    return b.done("SM_Base_Garage")


def garage_door():
    b = B(); z = -GZ + .06; w = DW - .06; y = .30; n = 21; h = (DH + .1 - y) / n                      # kilavuzlarin icinde
    b.box((0, .19, z), (2 * w, .22, .08), "WallTrim", b=.012); b.stripes((-w + .02, .10, z - .0425), (1, 0, 0), (0, 1, 0), 2 * w - .04, .18, (0, 0, -1), .2); b.box((0, .06, z), (2 * w, .05, .06), "Rubber", b=0)
    for i in range(n):
        y0 = y + i * h; pr = [(0, 0), (.02, -.028), (h * .5, -.036), (h - .02, -.028), (h, 0)]
        for (a, c), (d, e) in zip(pr, pr[1:]): b.poly([(-w, y0 + a, z + c), (w, y0 + a, z + c), (w, y0 + d, z + e), (-w, y0 + d, z + e)], "SheetMetal", (0, (c - e) * -10 if a else -.7, -1))
    b.poly([(-w, y, z + .012), (w, y, z + .012), (w, DH + .1, z + .012), (-w, DH + .1, z + .012)], "SheetMetal", (0, 0, 1))
    for i in range(4): x = -1.35 + i * .9; b.frame([(x - .27, 1.72, z - .02), (x + .27, 1.72, z - .02), (x + .27, 1.96, z - .02), (x - .27, 1.96, z - .02)], .035, .035, "WallTrim", "WindowLit", (0, 0, -1), .012)
    for s in (-1, 1): b.box((s * (w - .04), 1.85, z - .025), (.07, 3.1, .05), "WallTrim", b=.01); b.tube([(s * 1.1 - .12, .2, z - .04), (s * 1.1 - .12, .2, z - .1), (s * 1.1 + .12, .2, z - .1), (s * 1.1 + .12, .2, z - .04)], .013, 5, "Steel")
    b.digits((0, 2.6, z - .036), "04", .62)
    return b.done("SM_Base_Garage_Door")


# ------------------------------------------------------------------ santiye
def site():
    b = B(); r = random.Random(11)
    b.box((-.25, .12, .15), (5.6, .24, 4.3), "Concrete", b=.03)
    for s in (-1, 1): b.box((-.25, .16, .15 + s * 2.2), (5.8, .3, .05), "Wood", b=.008); b.box((-.25 + s * 2.86, .16, .15), (.05, .3, 4.4), "Wood", b=.008); [b.box((-2.6 + i * 1.17, .15, .15 + s * 2.27), (.06, .34, .08), "Wood", (s * 12, 0, 0), 0) for i in range(5)]
    for i in range(9): b.tube([(-2.9 + i * .34, .28, -1.8), (-2.9 + i * .34, .28, 2.05)], .011, 4, "Rust", False)
    for i in range(10): b.tube([(-2.98, .30, -1.72 + i * .4), (.05, .30, -1.72 + i * .4)], .011, 4, "Rust", False)
    for x, z, h in ((-2.7, 2.0, 1.5), (-.25, 2.0, 1.1), (2.2, 2.0, 1.75), (-2.7, -1.6, .8), (2.2, -1.6, 1.2)):       # kolon + filiz demir, bir kismi kalipli
        b.box((x, .24 + h / 2, z), (.32, h, .32), "Concrete", b=.025); [b.tube([(x + i * .1, .24 + h, z + j * .1), (x + i * .1 + r.uniform(-.03, .03), .7 + h, z + j * .1 + r.uniform(-.03, .03))], .012, 4, "Rust") for i in (-1, 1) for j in (-1, 1)]; b.tube([(x + i * .11, .42 + h, z + j * .11) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))], .007, 3, "Rust", False)
        if h < 1.3: [b.box((x, .24 + y, z), (.46, .06, .46), "Wood", b=.008) for y in (.2, h - .15)]
    b.box((1.3, .24 + .55, 2.0), (1.5, 1.1, .2), "Concrete", b=.02); [b.box((.72 + i * .4, 1.42, 2.0), (.38, .18, .2), "Concrete", (0, r.uniform(-3, 3), 0), .012) for i in range(3)]
    # iskele (arka + sag)
    xs, zs = (-3.1, -1.05, 1.0, 3.05), (2.5, 2.95)
    for x in xs:
        for z in zs: b.cyl((x, .03, z), (x, 3.25 if z > 2.7 else 2.95, z), .026, n=6, mat="Steel"); b.box((x, .02, z), (.18, .04, .18), "WallTrim", b=0)
        for y in (1.25, 2.4): b.cyl((x, y, zs[0] - .05), (x, y, zs[1] + .05), .02, n=5, mat="Steel")
    for z in zs:
        for y in (1.25, 2.4): b.cyl((xs[0] - .12, y, z), (xs[-1] + .12, y, z), .02, n=5, mat="Steel")
    for y in (1.75, 2.9, 3.2): b.cyl((xs[0] - .1, y, zs[1]), (xs[-1] + .1, y, zs[1]), .018, n=5, mat="Hazard" if y > 3 else "Steel")
    for i in (0, 2): b.cyl((xs[i], .1, zs[1] + .03), (xs[i + 1], 2.4, zs[1] + .03), .016, n=5, mat="Steel"); b.cyl((xs[i + 1], .1, zs[1] + .05), (xs[i], 2.4, zs[1] + .05), .016, n=5, mat="Steel")
    for y in (1.29, 2.44):
        for i in range(3):
            if (y, i) == (2.44, 0): continue
            for j in range(2): b.box(((xs[i] + xs[i + 1]) / 2 + r.uniform(-.05, .05), y, 2.6 + j * .24), (2.12, .04, .22), "Wood", (0, r.uniform(-1, 1), 0), .006)
    b.ladder((-2.05, 0, 2.44), 2.75, .38, 0)
    def tarp(u, v): x = -3.05 + 2.0 * u; return x, 3.2 - 1.75 * v - .05 * math.sin(u * math.pi * 3) * v, 3.0 + .05 * math.sin(u * 9 + v * 2) + .06 * v * math.sin(u * 5) - .01
    for d in (1, -1): b.surf([i / 12 for i in range(13)], [i / 8 for i in range(9)], lambda u, v, d=d: V(tarp(u, v)) + V((0, 0, .006 * d)), (0, 0, d), "ClothBlue")
    # kucuk doner vinc
    mx, mz = 2.62, .55; b.box((mx, .1, mz), (.9, .2, .9), "Concrete", b=.03); H_ = 3.7; hw = .15
    for i in (-1, 1):
        for j in (-1, 1): b.box((mx + i * hw, H_ / 2 + .1, mz + j * hw), (.05, H_, .05), "Hazard", b=0)
    for k in range(9):
        y0, y1 = .25 + k * .38, .63 + k * .38; a = 1 if k % 2 else -1
        for j in (-1, 1): b.tube([(mx - a * hw, y0, mz + j * hw), (mx + a * hw, y1, mz + j * hw)], .014, 4, "Hazard", False); b.tube([(mx + j * hw, y0, mz - a * hw), (mx + j * hw, y1, mz + a * hw)], .014, 4, "Hazard", False)
    b.cyl((mx, H_ + .08, mz), (mx, H_ + .2, mz), .24, n=14, mat="WallTrim")
    with b.at((mx, H_ + .2, mz), 14):
        for z in (-.12, .12): b.box((-1.2, .06, z), (3.9, .06, .06), "Hazard", b=.008)
        b.box((-1.05, .38, 0), (3.9, .05, .05), "Hazard", b=.008); [b.tube([(-3.0 + k * .39, .08 if k % 2 else .37, z if k % 2 else 0), (-2.61 + k * .39, .37 if k % 2 else .08, 0 if k % 2 else z)], .012, 4, "Hazard", False) for k in range(10) for z in (-.12, .12)]
        b.box((.6, .12, 0), (.42, .46, .46), "Concrete", b=.03); b.box((-.12, .3, .28), (.42, .5, .3), "SheetMetal", b=.02); b.box((-.12, .36, .435), (.3, .24, .012), "Glass", b=0)
        b.box((-2.2, .02, 0), (.26, .1, .3), "WallTrim", b=.01); b.tube([(-2.2, 0, 0), (-2.2, -1.5, 0)], .01, 4, "Dark", False); b.box((-2.2, -1.55, 0), (.1, .16, .06), "Hazard", b=.01); [b.tube([(-2.2, -1.62, 0), (-2.2 + s * .62, -1.98, 0)], .008, 3, "Dark", False) for s in (-1, 1)]; b.beam((-3.1, -2.08, 0), (-1.3, -2.08, 0), .18, .02, "Rust")
    # malzeme paletleri
    def pallet(x, z, a, fn):
        with b.at((x, 0, z), a):
            for k in (-1, 0, 1): b.box((k * .42, .05, 0), (.09, .08, .82), "Wood", b=0)
            for k in range(5): b.box((0, .105, -.36 + k * .18), (1.02, .022, .13), "Wood", b=0)
            fn()
    def blocks():
        for y in range(3):
            for i in range(3):
                for j in range(2 if y < 2 else 1): b.box((-.32 + i * .32, .21 + y * .185, -.19 + j * .38), (.3, .17, .35), "Concrete", (0, r.uniform(-3, 3), 0), .012)
    def sacks():
        for y in range(3):
            for i in range(2):
                for j in range(2 if y < 2 else 1): b.bag((-.24 + i * .48, .19 + y * .13, -.2 + j * .4 + (y == 2) * .15), r.uniform(-6, 6), r, .5, .15, .4, "PaintPale")
    def bundle():
        for i in range(6):
            for j in range(3): b.box((0, .15 + j * .065, -.33 + i * .13), (1.9, .05, .11), "Wood", (0, r.uniform(-1.2, 1.2), 0), 0)
        for x in (-.5, .5): b.box((x, .215, 0), (.03, .22, .8), "Dark", b=0)
    pallet(-2.75, -2.45, 6, blocks); pallet(-1.45, -2.5, -5, sacks); pallet(1.1, -2.52, 3, bundle)
    def cover(u, v):
        x, z = (u - .5) * 1.7, (v - .5) * 1.35; e = max(abs(u - .5) * 1.7 / .55, abs(v - .5) * 1.35 / .45); k = min(1, max(0, (e - 1) / .45)); return -.1 + x * (1 - .16 * k), .24 + .66 * (1 - k) + .05 * fbm((x, 0, z), 2.2, 3, 3) * (1 - k * .5) - .015 * k, .9 + z * (1 - .14 * k)
    b.surf([i / 12 for i in range(13)], [i / 10 for i in range(11)], cover, (0, 1, 0), "ClothBlue"); b.tube([(-.62, .89, .9), (-.1, .93, .9), (.42, .89, .9)], .012, 4, "Sand", False)
    # beton mikseri
    with b.at((2.72, 0, -2.2), 28):
        for s in (-1, 1): b.tube([(s * .34, 0, -.36), (s * .3, .72, 0), (s * .34, 0, .4)], .025, 6, "Hazard")
        b.lathe((0, .52, .1), V((0, .62, -.78)).normalized(), [(0, .14), (.12, .33), (.42, .35), (.72, .19), (.72, .16), (.45, .29, "Dark"), (.3, .001, "Dark")], 14, "Hazard"); b.box((0, .42, .42), (.34, .34, .3), "Dark", b=.03); [b.tyre((s * .4, .17, .38), (1, 0, 0), .17, .08, 12) for s in (-1, 1)]
    # emniyet seridi, koni, isik
    ps = [(-3.36, -.9), (-3.36, -2.86), (-.75, -2.86), (1.9, -2.86), (3.36, -2.84), (3.36, -.7)]
    for x, z in ps: b.cyl((x, 0, z), (x, 1.0, z), .022, n=6, mat="Hazard"); b.lathe((x, 0, z), (0, 1, 0), [(0, .14), (.05, .13), (.07, .03)], 10, "Dark")
    for (x0, z0), (x1, z1) in zip(ps, ps[1:]):
        n = 10
        for i in range(n):
            P = lambda t, h: (x0 + (x1 - x0) * t, .92 - .16 * 4 * t * (1 - t) * .8 + h, z0 + (z1 - z0) * t); q = [P(i / n, 0), P((i + 1) / n, 0), P((i + 1) / n, -.07), P(i / n, -.07)]; o = V((z1 - z0, 0, x0 - x1)); [b.poly(q, "Hazard" if i % 2 else "PaintPale", o * d) for d in (1, -1)]
    for x, z in ((.0, -2.72), (3.2, -1.2), (-3.25, .4)): b.box((x, .015, z), (.3, .03, .3), "Dark", b=0); b.lathe((x, .03, z), (0, 1, 0), [(0, .12), (.17, .078), (.30, .05, "PaintPale"), (.45, .022, "Hazard")], 10, "Hazard")
    b.flood((-3.05, 2.95, 2.5), 160 + 40, 40); b.flood((3.05, 2.95, 2.5), 160, 40)
    return b.done("SM_Base_Site")


# ------------------------------------------------------------------ devriye araci
def patrol_body():
    b = B(); O = "Olive"
    # sasi ve V govde
    b.chunk([(s * x, y, z) for s in (-1, 1) for x, y, z in ((.30, .42, -1.75), (.30, .42, 1.8), (.63, .74, -2.1), (.63, .74, 2.12), (.63, 1.06, -2.12), (.63, 1.06, 2.15))], O, .025)
    for z in (-1.45, 1.45):
        b.cyl((-.8, .46, z), (.8, .46, z), .06, n=8, mat="Dark"); b.lathe((0, .46, z - .17), (0, 0, 1), [(0, .08), (.08, .17), (.26, .17), (.34, .08)], 10, "WallTrim")
        for s in (-1, 1): b.cyl((s * .58, .46, z + .14), (s * .60, .95, z + .1), .05, n=8, mat="WallTrim"); b.cyl((s * .58, .6, z + .137), (s * .59, .8, z + .12), .075, n=8, mat="Dark")
    # yan govde (tekerlekler arasi) + kabin: bel alti disa, bel ustu ice egik
    for s in (-1, 1):
        b.chunk([(s * x, y, z) for x, y in ((.55, .56), (.84, .62), (.94, .98), (.55, .98)) for z in ((-.80, .82) if y < .9 else (-.9, .92))], O, .02)
    zf, zr, YB, YR, XB, XR = -.92, 1.52, 1.40, 1.95, .95, .74
    b.chunk([(s * x, y, z) for s in (-1, 1) for x, y, z in ((.93, .98, zf - .02), (.93, .98, zr + .06), (XB, YB, zf), (XB, YB, zr + .06), (XR, YR, -.46), (XR, YR, zr - .08))], O, .03, 2)
    # motor kaputu
    b.chunk([(s * x, y, z) for s in (-1, 1) for x, y, z in ((.74, .98, -.85), (.74, .98, -2.12), (.72, 1.20, -2.17), (.66, 1.27, -2.08), (.80, 1.41, -.88), (.86, 1.32, -.88), (.86, .98, -.88))], O, .03, 2)
    hy = lambda z: 1.27 + (z + 2.08) * .14 / 1.2; sl = math.degrees(math.atan(.14 / 1.2))
    b.plate([(-.50, hy(-1.98), -1.98), (.50, hy(-1.98), -1.98), (.62, hy(-.98), -.98), (-.62, hy(-.98), -.98)], .022, O, .008, (0, 1, 0))
    for s in (-1, 1):
        with b.at((s * .30, hy(-1.25) + .02, -1.25), 0, -sl):
            b.frame([(-.17, 0, -.2), (.17, 0, -.2), (.17, 0, .2), (-.17, 0, .2)], .025, .03, O, "Dark", (0, 1, 0), .004); [b.box((0, .014, -.13 + i * .065), (.28, .01, .04), "WallTrim", (32, 0, 0), 0) for i in range(5)]
        b.box((s * .57, hy(-1.8) + .02, -1.8), (.05, .04, .12), "Dark", (-sl, 0, 0)); b.tube([(s * .2, hy(-1.9) + .02, -1.93), (s * .2, hy(-1.9) + .06, -1.93), (s * .34, hy(-1.9) + .06, -1.93), (s * .34, hy(-1.9) + .02, -1.93)], .01, 4, "Dark")
    with b.at((0, hy(-1.68) + .022, -1.68), 0, -sl):                          # kaputta rutbe cizgisi
        for k in range(2):
            for s in (-1, 1): b.poly([(0, .003, .12 - k * .13), (s * .22, .003, .0 - k * .13), (s * .22, .003, -.075 - k * .13), (0, .003, .045 - k * .13)], "PaintPale", (0, 1, 0))
    # on yuz: izgara, farlar, tampon, bull bar, vinc
    zg = -2.17; b.frame([(-.44, .84, zg + .04), (.44, .84, zg + .04), (.44, 1.19, zg + .01), (-.44, 1.19, zg + .01)], .035, .06, O, "Dark", (0, 0, -1), .012); [b.box((-.35 + i * .1, 1.01, zg - .012), (.035, .29, .03), "WallTrim", (-5, 0, 0), .006) for i in range(8)]
    for s in (-1, 1):
        b.box((s * .60, 1.04, zg + .02), (.25, .25, .1), O, b=.02); b.lathe((s * .60, 1.04, zg - .03), (0, 0, -1), [(0, .105), (.035, .105), (.035, .085), (.012, .08, "Dark")], 14, "Dark", False); b.lathe((s * .60, 1.04, zg - .035), (0, 0, -1), [(0, .082), (.02, .06), (.026, .001)], 14, "Lamp", False)
        [b.tube([(s * .60 + x, .92, zg - .04), (s * .60 + x, .93, zg - .10), (s * .60 + x, 1.15, zg - .10), (s * .60 + x, 1.16, zg - .04)], .008, 4, "WallTrim", False) for x in (-.05, .05)]
        b.box((s * .60, .87, zg - .02), (.18, .05, .03), "Hazard", b=.006)
    b.chunk([(s * x, y, z) for s in (-1, 1) for x, y, z in ((.98, .60, -2.12), (.98, .80, -2.12), (.72, .60, -2.33), (.72, .80, -2.33), (.72, .60, -2.05), (.72, .80, -2.05), (.98, .60, -2.0), (.98, .80, -2.0))], "WallTrim", .02)
    b.box((0, .70, -2.36), (.62, .16, .1), "Dark", b=.015); b.cyl((-.24, .70, -2.40), (.24, .70, -2.40), .055, n=10, mat="Steel"); b.box((0, .70, -2.445), (.2, .07, .03), "WallTrim", b=.006)
    for s in (-1, 1):
        b.tube([(s * .42, .62, -2.34), (s * .42, .80, -2.40), (s * .42, 1.16, -2.36), (s * .36, 1.26, -2.30)] + [(0, 1.26, -2.30)], .028, 6, "WallTrim"); b.tube([(s * .42, 1.0, -2.385), (s * .80, 1.0, -2.30), (s * .86, .92, -2.24), (s * .86, .80, -2.2)], .02, 6, "WallTrim"); b.tube([(s * .36, 1.25, -2.30), (s * .44, 1.18, -2.12)], .016, 5, "WallTrim")
        b.box((s * .80, .70, -2.33), (.05, .12, .1), "WallTrim"); b.tube([(s * .80, .72, -2.36), (s * .80, .74, -2.45), (s * .80, .66, -2.46), (s * .80, .63, -2.40)], .018, 6, "Steel")
        [b.bolt((s * x, .70, -2.33 if x < .75 else -2.24), (0, 0, -1), .02) for x in (.52, .66)]
    b.tube([(-.42, .98, -2.39), (.42, .98, -2.39)], .02, 6, "WallTrim")
    # camurluklar: tekerlek etrafinda kirik kemer
    arc = [(.575, 160), (.575, 128), (.585, 100), (.585, 75), (.575, 48), (.575, 20)]
    for s in (-1, 1):
        for zc in (-1.45, 1.45):
            pts = [(.46 + rr * math.sin(math.radians(a)), zc - rr * math.cos(math.radians(a))) for rr, a in arc]
            for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
                n = V((0, z0 - z1, y1 - y0)).normalized(); n = n if n.dot(V((0, (y0 + y1) / 2 - .46, (z0 + z1) / 2 - zc))) > 0 else -n; q = [(s * x, y, z) for x, y, z in ((.60, y0, z0), (1.03, y0, z0), (1.03, y1, z1), (.60, y1, z1))]; b.plate(q, .035, O, .01, n); b.poly(q, "Dark", -n)
                b.plate([(s * 1.03, y0, z0), (s * 1.03, y1, z1), V((s * 1.03, y1, z1)) + n * .035, V((s * 1.03, y0, z0)) + n * .035], .018, "Rubber", .005, (s, 0, 0))
            b.box((s * .84, .50, zc + .60), (.32, .36, .018), "Rubber", (8, 0, 0), .004); b.box((s * .84, .67, zc + .585), (.34, .04, .03), "WallTrim", b=.006)
        b.box((s * .86, 1.07, -1.45), (.16, .02, .34), "WallTrim", b=.005); b.box((s * .9, 1.085, -1.66), (.09, .07, .1), "Dark", b=.012); b.box((s * .9, 1.085, -1.715), (.07, .05, .01), "Hazard", b=0)
    # yan kapilar, camlar, zirh
    def side(s, z, t): return V((s * (XB + (XR - XB) * t), YB + (YR - YB) * t, z))
    def low(s, z, t): return V((s * (.93 + (XB - .93) * t), .98 + (YB - .98) * t, z))
    for s in (-1, 1):
        on = V((s * .55, .21, 0)).normalized()
        for a0, a1, c0, c1 in ((-.60, .22, -.33, .22), (.32, 1.02, .32, 1.02)):              # alt/ust z sinirlari
            q = [side(s, a0, .10), side(s, a1, .10), side(s, c1, .88), side(s, c0, .88)]; q = [p + on * .002 for p in q]; b.frame(q, .06, .05, O, "Glass", on, .015)
            for p, d in zip(inset(q, .03), range(4)): b.bolt(p + on * .05, on, .013, .01)
            zz0, zz1 = (-.72, .24) if a0 < 0 else (.30, 1.06)
            b.plate([low(s, zz0, .06), low(s, zz1, .06), low(s, zz1, .95), low(s, zz0, .95)], .032, O, .01, (s, 0, 0))
            b.plate([(s * .855, .66, zz0 + .03), (s * .855, .66, zz1 - .03), (s * .95, .96, zz1), (s * .95, .96, zz0)], .03, O, .01, (s, -.3, 0))
            b.box((s * .99, 1.27, zz1 - .14), (.03, .035, .17), "Dark", b=.008); b.box((s * .982, 1.27, zz1 - .14), (.02, .09, .22), O, b=.006)
            for y in (1.06, 1.33): b.box((s * .985, y, zz0 + .02), (.04, .08, .07), "WallTrim", b=.01); b.cyl((s * 1.0, y - .045, zz0 - .02), (s * 1.0, y + .045, zz0 - .02), .014, n=6, mat="Steel")
            for z in (zz0 + .16, zz1 - .1): b.bolt((s * .982, 1.05, z), (s, 0, 0), .016); b.bolt((s * .934, .82, z), V((s, -.3, 0)).normalized(), .016)
        b.digits((s * .9775, 1.17, -.28), "07", .17, -90 * s)
        # basamak, ayna, serit
        b.box((s * .93, .53, 0), (.2, .035, 1.4), "WallTrim", b=.008); [b.box((s * .86, .57, z), (.05, .12, .06), "WallTrim", b=0) for z in (-.55, 0, .55)]; [b.box((s * .95, .552, -.6 + i * .15), (.13, .01, .05), "Steel", b=0) for i in range(9)]
        b.tube([(s * .93, 1.36, -.86), (s * 1.04, 1.44, -.92), (s * 1.04, 1.62, -.93)], .011, 5, "Dark"); b.box((s * 1.045, 1.60, -.935), (.13, .2, .05), "Dark", b=.015); b.box((s * 1.045, 1.60, -.908), (.11, .17, .006), "Glass", b=0)
        b.box((s * .985, 1.02, 1.32), (.025, .06, .3), "WallTrim", b=.006)
    # on cam (iki panel)
    wn = V((0, .46, -.55)).normalized(); W0 = lambda x, t: V((x, YB + (YR - YB) * t, zf + (-.46 - zf) * t)) + wn * .003
    for s in (-1, 1):
        q = [W0(s * .03, .10), W0(s * .86, .10), W0(s * .70, .88), W0(s * .03, .88)]; b.frame(q, .055, .05, O, "Glass", wn, .015); [b.bolt(p + wn * .05, wn, .013, .01) for p in inset(q if s > 0 else q[::-1], .028)]
        p, e = W0(s * .42, .08) + wn * .06, W0(s * .16, .62) + wn * .05; b.tube([p, e], .008, 4, "Dark"); b.tube([W0(s * .06, .5) + wn * .04, W0(s * .30, .74) + wn * .04], .009, 4, "Dark")
    b.plate([W0(-.80, .90), W0(.80, .90), W0(.76, 1.0) + V((0, .0, 0)), W0(-.76, 1.0)], .09, O, .015, wn)                      # guneslik
    # cati: kapak halkasi, raf, isik cubugu, anten, sis havani
    y = YR; b.lathe((TURRET[0], y - .01, TURRET[2]), (0, 1, 0), [(0, .52), (.03, .52), (.04, .50)], 24, "WallTrim"); [b.bolt((.49 * math.cos(k * TAU / 12), y + .03, TURRET[2] + .49 * math.sin(k * TAU / 12)), (0, 1, 0), .014, .012) for k in range(12)]
    b.box((0, y + .05, -.40), (.92, .05, .06), "WallTrim", b=.01); [b.box((-.34 + i * .227, y + .11, -.40), (.15, .09, .09), "Dark", b=.015) for i in range(4)]; [b.box((-.34 + i * .227, y + .11, -.448), (.12, .06, .008), "Lamp", b=0) for i in range(4)]
    for s in (-1, 1):
        b.tube([(s * .66, y, .92), (s * .66, y + .12, .92), (s * .66, y + .12, 1.40), (s * .66, y, 1.40)], .015, 5, "WallTrim")
        for k in range(3):                                                    # sis havanlari
            d = V((s * (.35 + k * .22), .55, -1)).normalized(); p = V((s * (.60 + k * .035), y + .05, -.22 + k * .1)); b.lathe(p, d, [(0, .036), (.15, .036), (.15, .026), (.1, .024, "Dark"), (.1, .001, "Dark")], 6, "WallTrim")
        b.box((s * .63, y + .02, -.12), (.14, .05, .32), "WallTrim", b=.01)
    [b.cyl((-.66, y + .115, .98 + i * .12), (.66, y + .115, .98 + i * .12), .011, n=4, mat="WallTrim", caps=False) for i in range(4)]
    b.lathe((-.52, y + .235, 1.15), (1, 0, 0), [(0, .02), (0, .10), (.03, .112), (.5, .105), (.97, .112), (1.0, .10), (1.0, .02)], 10, "Canvas"); [b.lathe((x, y + .235, 1.15), (1, 0, 0), [(0, .117), (.035, .117)], 10, "Dark", False) for x in (-.3, .3)]
    b.box((.28, y + .19, 1.36), (.42, .13, .2), "Olive", b=.012)
    b.box((-.3, y + .17, 1.36), (.36, .1, .18), "Sand", b=.03)
    for x, z, h, l in ((-.72, 1.36, 0, .95), (.70, 1.44, 0, .65)): b.lathe((x, y - .02, z), (0, 1, 0), [(0, .05), (.05, .05), (.09, .028), (.2, .022), (.22, .012)], 8, "Dark"); b.tube([(x, y + .2, z), (x + .01, y + .2 + l * .5, z + .02), (x + .02, y + .2 + l, z + .10)], .007, 4, "Dark")
    # arka: kasa, bidonlar, stepne, lambalar
    b.chunk([(s * x, yy, z) for s in (-1, 1) for x, yy, z in ((.90, 1.02, 1.5), (.90, 1.02, 2.16), (.90, 1.40, 1.5), (.90, 1.40, 2.10))], O, .02)
    for s in (-1, 1):
        [b.jerry((s * (.70 - i * .2), 1.40, 1.86), 90) for i in range(2)]; b.tube([(s * .82, 1.40, 2.06), (s * .82, 1.64, 2.06), (s * .38, 1.64, 2.06), (s * .38, 1.40, 2.06)], .014, 5, "WallTrim")
        b.box((s * .78, 1.12, 2.15), (.14, .2, .04), "Dark", b=.01); b.box((s * .78, 1.16, 2.172), (.1, .08, .01), "LightRed", b=0); b.box((s * .78, 1.06, 2.172), (.1, .05, .01), "Hazard", b=0)
        b.box((s * .55, .66, 2.17), (.08, .14, .12), "WallTrim"); b.tube([(s * .55, .68, 2.2), (s * .55, .70, 2.29), (s * .55, .62, 2.30), (s * .55, .60, 2.24)], .018, 6, "Steel")
        b.frame([(s * .47 - .19, 1.52, 1.545), (s * .47 + .19, 1.52, 1.545), (s * .47 + .19, 1.84, 1.47), (s * .47 - .19, 1.84, 1.47)], .05, .045, O, "Glass", (0, .2, 1), .012)
    b.box((0, .78, 2.17), (1.72, .16, .1), "WallTrim", b=.02); b.lathe((0, 1.18, 2.12), (0, 0, 1), [(0, .1), (.1, .09)], 10, "WallTrim")
    wheel(b, (0, 1.22, 2.30), 90, .42, tread=0, nut=0); b.tube([(0, 1.66, 2.10), (0, 1.67, 2.3), (0, 1.62, 2.44)], .016, 5, "WallTrim")
    # egzoz / snorkel
    b.tube([(.88, 1.12, -.98), (.99, 1.14, -.98), (.99, 1.42, -.95), (.90, 1.98, -.56)], .042, 8, "Dark"); b.lathe((.90, 1.98, -.56), (0, 1, 0), [(0, .05), (.02, .068), (.11, .068), (.14, .03)], 10, "Dark"); b.tube([(-.5, .55, 1.75), (-.5, .52, 2.26), (-.52, .49, 2.34)], .038, 8, "Rust")
    # kurek ve balta (sag govde yan, arka kasa ustu)
    b.tube([(-.925, 1.30, 1.56), (-.925, 1.30, 2.05)], .014, 5, "Wood"); b.box((-.925, 1.30, 1.62), (.015, .15, .16), "Steel", b=.004); b.box((.92, 1.22, 1.82), (.05, .2, .34), "Olive", b=.012); b.box((.948, 1.24, 1.82), (.006, .06, .12), "Hazard", b=0)
    return b.done("SM_Veh_Patrol_Body")


def wheel(b, c, yaw=0, R=WHEEL_R, tread=1, nut=1):
    with b.at(c, yaw):
        k = R / .46; n = 24 if tread else 14; w = .145 * k
        b.lathe((0, 0, 0), (1, 0, 0), [(-w, .25 * k), (-w, .39 * k), (-.105 * k, .44 * k), (.105 * k, .44 * k), (w, .39 * k), (w, .265 * k), (.125 * k, .25 * k), (.13 * k, .235 * k, "Olive"), (.10 * k, .22 * k, "Olive"), (.04 * k, .20 * k, "Olive"), (.055 * k, .10 * k, "Olive"), (.11 * k, .085 * k, "Olive"), (.125 * k, .06 * k, "WallTrim"), (.125 * k, .001, "WallTrim")], n, "Rubber", False)
        b._cap((-w + .03, 0, 0), (-1, 0, 0), .25 * k, "Dark"); b.lathe((-w, 0, 0), (1, 0, 0), [(.0, .25 * k), (.03, .24 * k), (.03, .001)][::-1], 12, "Dark", False)
        for i in range(6): a = (i + .5) * TAU / 6; y, z = math.cos(a), math.sin(a); b.lathe((.045 * k, y * .15 * k, z * .15 * k), (1, 0, 0), [(0, .02 * k), (.03 * k, .017 * k), (.03 * k, .001)], 6 if nut else 4, "WallTrim", False)
        if tread:
            for i in range(20):                                               # kaburgali arazi disleri: donusumlu yarim bloklar
                for s in (-1, 1):
                    a = (i + (0 if s > 0 else .5)) * TAU / 20; d = lambda x, q, r: (s * x, r * math.cos(a + q), r * math.sin(a + q)); T = [d(.008, -.085, .462), d(.105, -.06, .458), d(.105, .06, .458), d(.008, .035, .462)]; Bt = [d(.004, -.095, .432), d(.142, -.07, .398), d(.142, .07, .398), d(.004, .045, .432)]; TV, BV = [b.v(p) for p in T], [b.v(p) for p in Bt]; C = b.w(d(.06, 0, .40)); b.f(TV, "Rubber", c=C)
                    for j in range(4): b.f((TV[j], TV[(j + 1) % 4], BV[(j + 1) % 4], BV[j]), "Rubber", c=C)


def patrol_wheel(): b = B(); wheel(b, (0, 0, 0)); return b.done("SM_Veh_Patrol_Wheel", 40)


def patrol_turret():
    """Orijin: donme ekseni, cati duzeyi. Namlu -Z."""
    b = B(); O = "Olive"
    b.lathe((0, .045, 0), (0, 1, 0), [(0, .47), (.05, .47), (.065, .455), (.065, .37), (.0, .365), (0, .47)], 24, "WallTrim", False); b.lathe((0, .015, 0), (0, 1, 0), [(0, .44), (.03, .44)], 20, "Dark"); b._cap((0, .047, 0), (0, 1, 0), .365, "Dark"); b.lathe((0, .046, 0), (0, 1, 0), [(0, .37), (.0, .001)], 20, "Dark", False)
    [b.box((.42 * math.cos(k * TAU / 10), .112, .42 * math.sin(k * TAU / 10)), (.05, .02, .05), "Steel", (0, -math.degrees(k * TAU / 10), 0), 0) for k in range(10)]
    # zirh siperligi: duz levhalar, ustu hafif ice kirik
    P = [(-.42, .42), (-.50, .05), (-.40, -.34), (-.13, -.47)]
    for s in (-1, 1):
        for (x0, z0), (x1, z1), h in zip(P, P[1:], (.40, .50, .56)):
            a, c = V((-s * x0, .10, z0)), V((-s * x1, .10, z1)); n = V((-s * (x0 + x1) / 2, 0, (z0 + z1) / 2)).normalized(); up = V((0, h, 0)) - n * .06
            b.plate([a, c, c + up, a + up - (V((0, .1, 0)) if h == .40 else V((0, 0, 0)))], .028, O, .008, n); b.plate([a, c, c + up, a + up - (V((0, .1, 0)) if h == .40 else V((0, 0, 0)))], .003, O, .001, -n)
            m = (a + c) / 2 + n * .028; [b.bolt(m + (c - a) * t + up * u, n, .015) for t in (-.38, .38) for u in (.12, .85 if h > .4 else .6)]
            if h == .50: q = [a.lerp(c, .2) + up * .42, a.lerp(c, .8) + up * .42, a.lerp(c, .8) + up * .84, a.lerp(c, .2) + up * .84]; b.frame([p + n * .026 for p in q], .035, .03, "WallTrim", "Glass", n, .006)
            b.box(m - n * .05 + V((0, .02, 0)), (.07, .07, .05), "WallTrim", b=.01)
        b.plate([(s * .13, .12, -.47), (s * .13, .60, -.41), (s * .055, .60, -.42), (s * .055, .12, -.48)], .025, O, .006, (0, 0, -1))
    # makineli: besik, govde, namlu, sarjor, kabza
    px, py, pz = PIVOT; b.box((0, .18, pz + .02), (.1, .16, .12), "WallTrim", b=.015); [b.box((s * .055, py - .06, pz), (.018, .2, .1), "WallTrim", b=.005) for s in (-1, 1)]; b.cyl((-.075, py, pz), (.075, py, pz), .025, n=8, mat="Steel")
    b.box((-.2, .20, .05), (.12, .16, .22), O, b=.012); b.lathe((-.30, .60, -.32), (0, 0, -1), [(0, .05), (.02, .065), (.10, .065), (.10, .055), (.09, .001, "Lamp")], 10, "Dark"); b.box((-.30, .53, -.33), (.03, .1, .03), "WallTrim", b=0)
    b.box((0, .13, .40), (.5, .04, .06), "Canvas", b=.015)
    return b.done("SM_Veh_Patrol_Turret")


def patrol_gun():
    """Yunuslayan silah: orijin namlu pivotu (kulede PIVOT), namlu -Z. Yukari 35, asagi 22 derece serbest."""
    b = B(); O = "Olive"; px, py, pz = 0, 0, 0
    b.box((0, py, pz + .12), (.082, .12, .52), "Dark", b=.012); b.box((0, py + .07, pz + .08), (.07, .03, .34), "WallTrim", b=.008); b.box((0, py + .01, pz - .22), (.06, .08, .2), "Dark", b=.01)
    b.lathe((0, py, pz - .28), (0, 0, -1), [(0, .036), (.42, .036), (.44, .022), (.80, .020), (.80, .034), (.88, .034), (.93, .026), (.94, .012)], 10, "WallSteel"); [b.lathe((0, py, pz - .33 - i * .065), (0, 0, -1), [(0, .04), (.03, .04)], 10, "Dark", False) for i in range(6)]
    b.box((0, py + .05, pz - 1.02), (.008, .06, .03), "Dark", b=0); b.box((0, py + .10, pz + .22), (.03, .05, .04), "Dark", b=0)
    b.box((.17, py - .06, pz + .20), (.16, .2, .3), O, b=.015); b.box((.17, py + .05, pz + .20), (.165, .025, .305), "WallTrim", b=.005); b.box((.09, py + .055, pz + .16), (.1, .025, .08), "Hazard", (0, 0, -20), 0); [b.tube([(s * .05, py - .02, pz + .38), (s * .06, py - .02, pz + .47), (s * .06, py + .09, pz + .47)], .014, 5, "Dark") for s in (-1, 1)]
    return b.done("SM_Veh_Patrol_Gun")


JOBS = [("SM_Base_Barracks", barracks), ("SM_Base_Garage", garage), ("SM_Base_Garage_Door", garage_door), ("SM_Base_Site", site), ("SM_Veh_Patrol_Body", patrol_body), ("SM_Veh_Patrol_Wheel", patrol_wheel), ("SM_Veh_Patrol_Turret", patrol_turret), ("SM_Veh_Patrol_Gun", patrol_gun)]


# ------------------------------------------------------------------ onizleme: oyunun dokulari ve renkleri (VisualUpgrade.cs) ile
LOOK = {"Steel": ("Metal", 1.8, (.24, .25, .26), .42, .75), "Rust": ("Metal", 1.1, (.32, .17, .1), .22, .3), "Olive": ("Metal", 2.6, (.2, .22, .13), .3, .1), "Canvas": ("Burlap", .9, (.19, .2, .12), .12, 0), "Sand": ("Burlap", .55, (.42, .35, .23), .1, 0), "Wood": ("Wood", 1, (.36, .25, .14), .2, 0),
        "Hazard": ("Metal", 1.6, (.55, .38, .05), .35, .1), "Concrete": ("Concrete", 3.2, (.4, .39, .37), .22, 0), "Trim": ("Concrete", 2.4, (.46, .44, .4), .18, 0), "Awning": ("Burlap", 1, (.36, .07, .05), .1, 0), "WallSteel": ("Metal", 2.4, (.075, .08, .088), .4, .5), "WallTrim": ("Metal", 1.8, (.13, .135, .14), .45, .6),
        "PaintPale": ("Metal", 1.6, (.52, .52, .48), .25, 0), "ClothBlue": ("Burlap", .8, (.13, .24, .36), .1, 0), "SheetMetal": ("Metal", 2.6, (.30, .32, .32), .4, .35), "Asphalt": ("Asphalt", 3.6, (.15, .15, .155), .32, 0)}
PLAIN = {"Glass": ((.025, .035, .045), .9, None), "Rubber": ((.025, .025, .025), .25, None), "Dark": ((.012, .012, .013), .3, None), "Plastic": ((.018, .018, .022), .6, None), "Lamp": ((1, .85, .6), .5, (1, .66, .32, 9)), "WindowLit": ((.2, .12, .06), .8, (1, .5, .17, 1.5)), "WindowCool": ((.06, .1, .16), .8, (.3, .58, 1, 1.1)), "LightRed": ((.3, .02, .02), .6, (1, .06, .03, 5))}


def materials():
    td = os.path.join(H.ROOT, "Assets", "Art", "Textures", "Env")
    for n, (tx, tile, c, sm, me) in LOOK.items():
        m = bpy.data.materials.get(n) or bpy.data.materials.new(n); m.use_nodes = True; m.use_backface_culling = True; t = m.node_tree; L = t.links.new; bs = t.nodes["Principled BSDF"]; bs.inputs["Metallic"].default_value = me
        g = t.nodes.new("ShaderNodeTexCoord"); mp = t.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / tile,) * 3; L(g.outputs["Object"], mp.inputs["Vector"]); im = []
        for k in ("Albedo", "Mask"): i = t.nodes.new("ShaderNodeTexImage"); i.image = bpy.data.images.load(os.path.join(td, f"T_{tx}_{k}.png"), check_existing=True); i.projection = "BOX"; i.projection_blend = .25; L(mp.outputs[0], i.inputs[0]); im.append(i)
        im[1].image.colorspace_settings.name = "Non-Color"; mx = t.nodes.new("ShaderNodeVectorMath"); mx.operation = "MULTIPLY"; mx.inputs[1].default_value = [2 * x ** 2.2 for x in c]; L(im[0].outputs[0], mx.inputs[0])
        ns = t.nodes.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = .8; ns.inputs["Detail"].default_value = 6; L(g.outputs["Object"], ns.inputs["Vector"]); mr = t.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value, mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = .3, .7, .7, 1.25; L(ns.outputs[0], mr.inputs[0])
        sc = t.nodes.new("ShaderNodeVectorMath"); sc.operation = "SCALE"; L(mx.outputs[0], sc.inputs[0]); L(mr.outputs[0], sc.inputs["Scale"]); L(sc.outputs[0], bs.inputs["Base Color"])
        sp = t.nodes.new("ShaderNodeSeparateColor"); L(im[1].outputs[0], sp.inputs[0]); ro = t.nodes.new("ShaderNodeMath"); ro.operation = "MULTIPLY_ADD"; ro.use_clamp = True; ro.inputs[1].default_value = -2 * sm; ro.inputs[2].default_value = 1; L(sp.outputs[1], ro.inputs[0]); L(ro.outputs[0], bs.inputs["Roughness"]); bu = t.nodes.new("ShaderNodeBump"); bu.inputs["Distance"].default_value = .01; bu.inputs["Strength"].default_value = .5; L(sp.outputs[2], bu.inputs["Height"]); L(bu.outputs[0], bs.inputs["Normal"])
    for n, (c, sm, e) in PLAIN.items():
        m = bpy.data.materials.get(n) or bpy.data.materials.new(n); m.use_nodes = True; m.use_backface_culling = True; bs = m.node_tree.nodes["Principled BSDF"]; bs.inputs["Base Color"].default_value = (*(x ** 2.2 for x in c), 1); bs.inputs["Roughness"].default_value = 1 - sm
        if e: bs.inputs["Emission Color"].default_value = (*e[:3], 1); bs.inputs["Emission Strength"].default_value = e[3]


def look(o, eye, at): o.location = U(*eye); o.rotation_euler = (U(*at) - U(*eye)).to_track_quat("-Z", "Y").to_euler()


def preview(folder, O, shots):
    os.makedirs(folder, exist_ok=True); sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = 24; sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = 1.5
    before = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=os.path.join(H.OUT, "Props", "SM_MilitaryTruck.fbx")); tr = [o for o in set(bpy.data.objects) - before if o.type == "MESH"][0]
    for s in tr.material_slots: s.material = bpy.data.materials[s.material.name.split(".")[0]]
    O["truck"] = tr; materials(); w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (.36, .43, .62, 1); bg.inputs[1].default_value = .75
    g = B(); g.box((0, -.05, 0), (120, .1, 120), "Concrete", b=0); gr = g.done("zemin"); gr.data.materials[0] = bpy.data.materials["Asphalt"]
    m = B()
    for a in (-.1, .1): m.cyl((a, 0, 0), (a, .88, 0), .07, .1, 8, "Sand")
    m.cyl((0, .84, 0), (0, 1.48, 0), .17, .21, 10, "Olive"); m.cyl((0, 1.52, 0), (0, 1.8, 0), .115, .09, 10, "Sand"); m.box((.12, 1.35, -.4), (.05, .1, .8), "Dark"); m.cyl((.2, 1.38, 0), (.12, 1.33, -.4), .05, n=6, mat="Olive"); m.cyl((-.2, 1.38, 0), (.1, 1.33, -.5), .05, n=6, mat="Olive"); O["man"] = m.done("man")
    for o in O.values(): o.hide_render = True
    def light(ty, e, col, eye, at, size=1.):
        l = bpy.data.lights.new("l", ty); l.energy = e; l.color = col; o = bpy.data.objects.new("l", l); sc.collection.objects.link(o); look(o, eye, at)
        if ty == "SUN": l.angle = .04
        elif ty == "AREA": l.size = size
        else: l.shadow_soft_size = .1
        return o
    sun = light("SUN", 3.2, (1, .74, .5), (-9, 9, -8), (0, 0, 0)); cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 400
    tmp = []
    def put(n, p=(0, 0, 0), yaw=0, spin=0):
        c = bpy.data.objects.new(n, O[n].data); sc.collection.objects.link(c); c.matrix_world = Matrix.Translation(U(*p)) @ Matrix.Rotation(-math.radians(yaw), 4, "Z") @ (O[n].matrix_world.to_3x3().to_4x4() if n == "truck" else Matrix.Identity(4)); tmp.append(c); return c
    def car(p, yaw=0, ty=0, pitch=0):
        a = math.radians(yaw); R = lambda q: (p[0] + q[0] * math.cos(a) + q[2] * math.sin(a), p[1] + q[1], p[2] - q[0] * math.sin(a) + q[2] * math.cos(a))
        put("SM_Veh_Patrol_Body", p, yaw); put("SM_Veh_Patrol_Turret", R(TURRET), yaw + ty); t = math.radians(ty); g = put("SM_Veh_Patrol_Gun", R((TURRET[0] + PIVOT[2] * math.sin(t), TURRET[1] + PIVOT[1], TURRET[2] + PIVOT[2] * math.cos(t))), yaw + ty); g.matrix_world = g.matrix_world @ Matrix.Rotation(math.radians(pitch), 4, "X"); [put("SM_Veh_Patrol_Wheel", R(q), yaw + (0 if q[0] > 0 else 180)) for q in WHEELS]
    def warm(pts, e=25):
        for p in pts: l = light("POINT", e, (1, .62, .3), p, (p[0], 0, p[2] - .01)); tmp.append(l)
    BL = [(-1.14, 1.95, -2.4), (1.14, 1.95, -2.4), (0, 2.1, -1.4), (3.5, 2.0, .2), (-3.5, 2.0, .2)]; GL = [(-2.83, 2.6, -4.05), (2.83, 2.6, -4.05), (-1.5, 3.1, -2.4), (1.5, 3.1, -2.4), (0, 3.1, .6), (-1.5, 2.3, 4.05), (-3.7, 2.5, -.95), (-3.7, 2.5, 2.75), (4.7, 1.9, .9)]
    S = {}
    def shot(n): return lambda f: S.__setitem__(n, f)
    def view(d, at, dist, el=50, lens=40): e = math.radians(el); a = math.radians(d); return tuple(at[i] + dist * (math.sin(a) * math.cos(e), math.sin(e), -math.cos(a) * math.cos(e))[i] for i in range(3)), at, lens
    @shot("barracks_front")
    def _(): put("SM_Base_Barracks"); put("man", (0, 0, -3.6)); put("man", (-2.45, 2.62, -1.3)); put("man", (.9, 0, -4.6), 160); warm(BL); return view(-22, (0, 1.5, 0), 13.5)
    @shot("barracks_back")
    def _(): put("SM_Base_Barracks"); put("man", (1.6, 0, 3.7)); warm(BL); return view(155, (0, 1.5, 0), 13.5)
    @shot("barracks_close")
    def _(): put("SM_Base_Barracks"); put("man", (.2, .14, -2.7)); warm(BL); return view(-28, (-.3, 1.7, -1.4), 9.5, 22)
    @shot("garage_front")
    def _(): put("SM_Base_Garage"); car((0, .08, -1.0)); put("man", (-2.6, 0, -4.9)); warm(GL); return view(-24, (0, 1.9, 0), 16.5)
    @shot("garage_back")
    def _(): put("SM_Base_Garage"); put("SM_Base_Garage_Door"); put("man", (1.6, 0, 4.7)); warm(GL); return view(152, (0, 1.9, 0), 16.5)
    @shot("garage_close")
    def _(): put("SM_Base_Garage"); car((0, .08, -.6)); put("man", (-2.4, .08, -1.6), 90); warm(GL); return view(14, (0, 1.6, -2), 11, 11, 30)
    @shot("garage_closed")
    def _(): put("SM_Base_Garage"); put("SM_Base_Garage_Door"); put("man", (-1, 0, -5)); warm(GL); return view(30, (0, 2, -1), 15, 26)
    @shot("site")
    def _(): put("SM_Base_Site"); put("man", (.6, .24, -.9)); return view(-24, (0, 1.4, 0), 13.5)
    @shot("site_back")
    def _(): put("SM_Base_Site"); put("man", (-3, 0, 3.8)); return view(150, (0, 1.4, 0), 13.5)
    @shot("patrol_front")
    def _(): car((0, 0, 0)); put("man", (-1.7, 0, -1.2)); return view(-34, (0, .9, 0), 8.2, 34)
    @shot("patrol_back")
    def _(): car((0, 0, 0), 0, 25); put("man", (1.7, 0, .6)); return view(146, (0, .9, 0), 8.2, 34)
    @shot("patrol_side")
    def _(): car((0, 0, 0), 0, 0, 30); return view(-78, (0, 1.0, 0), 7.6, 10)
    @shot("compare")
    def _(): car((-2.6, 0, 0)); put("truck", (1.2, 0, .6)); put("man", (-.9, 0, -2.6)); return view(-26, (-.6, 1, 0), 12, 50)
    @shot("lineup")
    def _(): put("SM_Base_Barracks", (-9, 0, 0)); put("SM_Base_Garage"); put("SM_Base_Site", (8.8, 0, 0)); put("truck", (-4.2, 0, -8)); car((0, 0, -7), 10); put("man", (-9, 0, -4)); put("man", (2.5, 0, -7)); warm(GL[:5]); warm([(p[0] - 9, p[1], p[2]) for p in BL]); return view(-8, (0, 0, -2.6), 34, 50)
    for n, f in S.items():
        if shots and not any(n.startswith(s) for s in shots): continue
        eye, at, lens = f(); look(cam, eye, at); cam.data.lens = lens; sun.rotation_euler = (-U(-9 if eye[2] < 0 else 9, 9, -8 if eye[2] < 0 else 8)).to_track_quat("-Z", "Y").to_euler()
        sc.render.resolution_x, sc.render.resolution_y = (1400, 800) if n == "lineup" else (1000, 720); sc.render.filepath = os.path.join(folder, f"base_{n}.png"); bpy.ops.render.render(write_still=True)
        for o in tmp: bpy.data.objects.remove(o)
        tmp.clear()


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []; arg = lambda k: a[a.index(k) + 1] if k in a else None
    H.reset()
    for n, c in NEW.items(): bpy.data.materials.new(n).diffuse_color = (*c, 1)
    only = (arg("--only") or "").split(",") if arg("--only") else None; O = {}
    for n, f in JOBS:
        if only and not any(x in n for x in only): continue
        o = f(); O[n] = o; P = [(-v.co.x, v.co.z, -v.co.y) for v in o.data.vertices]
        print("PARCA", n, "ucgen", sum(len(p.vertices) - 2 for p in o.data.polygons), "sinir", [(round(min(p[i] for p in P), 2), round(max(p[i] for p in P), 2)) for i in range(3)], "yuva", [m.name for m in o.data.materials], flush=True)
    if arg("--export"):
        H.OUT, old = arg("--export"), H.OUT
        for o in O.values():
            m = o.modifiers.new("Ucgen", "TRIANGULATE"); m.min_vertices = 5   # Unity cok kenarli yuzeyleri "self-intersecting" diye atiyor
            if hasattr(m, "keep_custom_normals"): m.keep_custom_normals = True
            H.export(o)
        H.OUT = old
    if arg("--preview"): preview(arg("--preview"), O, (arg("--shots") or "").split(",") if arg("--shots") else None)


main()
