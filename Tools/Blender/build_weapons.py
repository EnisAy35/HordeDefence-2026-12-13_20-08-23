"""HordeDefence - Gercek silahlara dayali sinif silahlari: model + doku atlasi + Unity FBX + nokta tablosu.

  Rifleman    -> M4A1   (12,25" ray el kundagi, SOPMOD dipcik; toplam 838 mm, namlu 368 mm)
  HeavyGunner -> M249   (sabit dipcik, besleme kapagi, serit, 200'luk kutu, iki ayak; 1038 mm, namlu 465 mm)
  Engineer    -> UMP45  (yana katlanir dipcik, duz 25'lik sarjor; 690 mm, namlu 200 mm)

Calistirma (yalniz arka planda, sahneyi sifirlar):
  blender -b -P Tools/Blender/build_weapons.py -- [--out KLASOR] [--only Rifleman,Engineer] [--no-bake] [--size 2048]
Cikti (--out verilmezse Assets/Art/Weapons):
  SM_Weapon_<Sinif>.fbx, Textures/T_Weapon_<Sinif>_{BaseColor,Normal,Mask}.png, WeaponPoints.json
  Mask: R metallik, G ortam golgesi, A puruzsuzluk (URP Lit _MetallicGlossMap / _OcclusionMap)
Materyal yuvalari: HD_Weapon_<Sinif> (atlas) ve HD_LensGlass (mercek).

Parcalar AYRI cocuk nesnelerdir, orijinleri donme/kayma noktasidir; hareket tablosu JSON'daki "motion" blogundadir.
  Magazine / AmmoBox / FeedCover -> WeaponHolder.Reload oynatir; adlari ve orijinleri sabit kalmali
  Att_Optic / Att_Muzzle / Att_Underbarrel / Att_Side -> varsayilan ekler (WeaponInstance ile degistirilir)
Yerel eksen: +X namlu, +Y sol, +Z ust, orijin kabza ustu. Blender'da namlu +Y, ust +Z
(FBX + bakeAxisConversion ile Unity'de namlu +Z, ust +Y, sol -X).

Yontem: gercek pahli orta poligon; vida, dikis ve yazilar "yuzer" (yalniz bake edilen) seritlerdir: yuzeye
izdusurulur, yukseklikleri atlasa pisirilir ve normal haritasina cevrilir. FBX'e girmezler.
"""
import argparse
import json
import math
import os
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = r"C:\Users\enisa\HordeDefence"
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(ROOT, "Assets", "Art", "Weapons"))
ap.add_argument("--only", default="")
ap.add_argument("--no-bake", action="store_true")
ap.add_argument("--size", type=int, default=2048)
ARGS = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
OUT = ARGS.out
if not bpy.app.background:
    raise RuntimeError("build_weapons.py sahneyi sifirlar: yalniz 'blender -b -P' ile calistir")

TYPES = ["anod", "fdeal", "steel", "bare", "poly", "grip", "fde", "rubber", "brass", "copper", "cordura", "glass"]
RAIL_H = 0.0085   # Picatinny toplam yukseklik


def to_b(p):
    """yerel (x ileri, y sol, z ust) -> Blender (namlu +Y)."""
    x, y, z = p
    return Vector((-y, x, z))


def unity(p):
    """yerel (x ileri, y sol, z ust) -> Unity silah uzayi (sag +X, ust +Y, namlu +Z)."""
    x, y, z = p
    return [round(-y, 4) + 0.0, round(z, 4) + 0.0, round(x, 4) + 0.0]


# yuzer ayrintilarin bakis cerceveleri: (disa, saga, yukari)
FRAMES = {"R": ((0, -1, 0), (1, 0, 0), (0, 0, 1)), "L": ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
          "T": ((0, 0, 1), (0, -1, 0), (1, 0, 0)), "B": ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
          "K": ((-1, 0, 0), (0, -1, 0), (0, 0, 1)), "F": ((1, 0, 0), (0, 1, 0), (0, 0, 1))}


class Part:
    """Tek nesnenin geometrisi (yerel koordinatlar, orijine gore)."""

    def __init__(self, name, origin=(0, 0, 0), parent=None):
        self.name, self.origin, self.parent = name, Vector(origin), parent
        self.bm = bmesh.new()
        self.edge = self.bm.faces.layers.float.new("edge")
        self.wear = self.bm.faces.layers.float.new("wear")
        self.floats = []      # (cerceve, merkez, [(u,v,fa,fb)], yuzler, kat, mesafe)

    # ---- ilkel -> ana aga ekle
    def _add(self, t, m, w, cuts=None):
        """t: yerel koordinatli gecici bmesh ('edge' katmanli)."""
        bmesh.ops.recalc_face_normals(t, faces=t.faces)
        if cuts:
            t = self._cut(t, cuts)
        bmesh.ops.triangulate(t, faces=[f for f in t.faces if len(f.verts) > 4])
        bmesh.ops.dissolve_degenerate(t, dist=2e-5, edges=t.edges)
        bmesh.ops.triangulate(t, faces=t.faces)
        te = t.faces.layers.float.get("edge")
        vm = {v: self.bm.verts.new(to_b(v.co - self.origin)) for v in t.verts}
        mi = TYPES.index(m)
        for f in t.faces:
            if f.calc_area() < 1e-10:
                continue
            n = self.bm.faces.new([vm[v] for v in f.verts])
            n.material_index, n.smooth = mi, True
            n[self.edge] = f[te] if te else 0.0
            n[self.wear] = w
        t.free()

    def _cut(self, t, cuts):
        def ob(bm, n):
            me = bpy.data.meshes.new(n)
            bm.to_mesh(me)
            o = bpy.data.objects.new(n, me)
            bpy.context.scene.collection.objects.link(o)
            return o
        a = ob(t, "_a")
        t.free()
        tmp = [a]
        for c in cuts:
            b = bmesh.new()
            b.faces.layers.float.new("edge")
            if c[0] == "box":
                bmesh.ops.create_cube(b, size=1.0)
                R = Matrix.Rotation(math.radians(-(c[3] if len(c) > 3 else 0)), 4, "Y")
                for v in b.verts:
                    v.co = (R @ Vector((v.co.x * c[2][0], v.co.y * c[2][1], v.co.z * c[2][2]))) + Vector(c[1])
            else:
                p0, p1 = Vector(c[1]), Vector(c[2])
                d = p1 - p0
                bmesh.ops.create_cone(b, cap_ends=True, segments=c[4] if len(c) > 4 else 12, radius1=c[3], radius2=c[3], depth=d.length,
                                      matrix=Matrix.Translation((p0 + p1) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())
            bmesh.ops.recalc_face_normals(b, faces=b.faces)
            o = ob(b, "_b")
            b.free()
            tmp.append(o)
            md = a.modifiers.new("c", "BOOLEAN")
            md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", o
        bpy.context.view_layer.update()
        ev = a.evaluated_get(bpy.context.evaluated_depsgraph_get())
        r = bmesh.new()
        r.from_mesh(ev.data)
        for o in tmp:
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
        bmesh.ops.remove_doubles(r, verts=r.verts, dist=1e-5)
        return r

    @staticmethod
    def _bevel(t, b, seg):
        e = t.faces.layers.float.get("edge") or t.faces.layers.float.new("edge")
        if b <= 0:
            return
        t.normal_update()
        ed = [x for x in t.edges if len(x.link_faces) == 2 and x.calc_face_angle(0) > math.radians(28)]
        r = bmesh.ops.bevel(t, geom=ed, offset=b, offset_type="OFFSET", segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
        for f in r["faces"]:
            f[e] = 1.0

    def box(self, c, s, m, b=0.0012, seg=1, ry=0.0, rx=0.0, rz=0.0, w=0.4, cuts=None):
        """c merkez, s (x,y,z) boyut; ry: yan eksende egim (derece, + = ust one)."""
        t = bmesh.new()
        bmesh.ops.create_cube(t, size=1.0)
        R = Matrix.Rotation(math.radians(rz), 4, "Z") @ Matrix.Rotation(math.radians(-ry), 4, "Y") @ Matrix.Rotation(math.radians(rx), 4, "X")
        for v in t.verts:
            v.co = Vector((v.co.x * s[0], v.co.y * s[1], v.co.z * s[2]))
        bmesh.ops.recalc_face_normals(t, faces=t.faces)
        self._bevel(t, b, seg)
        for v in t.verts:
            v.co = R @ v.co + Vector(c)
        self._add(t, m, w, cuts)

    def lathe(self, p0, axis, prof, m, segs=14, w=0.4, cuts=None, roll=0.0):
        """Eksen boyunca donel govde: prof = [(t, r), ...]."""
        t = bmesh.new()
        t.faces.layers.float.new("edge")
        q = Vector(axis).normalized().to_track_quat("Z", "Y").to_matrix()
        rings = []
        for d, r in prof:
            if r < 1e-6:
                rings.append([t.verts.new(q @ Vector((0, 0, d)) + Vector(p0))])
            else:
                rings.append([t.verts.new(q @ Vector((r * math.cos(roll + 2 * math.pi * i / segs), r * math.sin(roll + 2 * math.pi * i / segs), d)) + Vector(p0))
                              for i in range(segs)])
        for a, b in zip(rings, rings[1:]):
            for i in range(segs):
                j = (i + 1) % segs
                if len(a) == 1 and len(b) == 1:
                    continue
                if len(a) == 1:
                    t.faces.new((a[0], b[i], b[j]))
                elif len(b) == 1:
                    t.faces.new((a[i], a[j], b[0]))
                else:
                    t.faces.new((a[i], a[j], b[j], b[i]))
        for r in (rings[0], rings[-1]):
            if len(r) > 1 and prof[0] != prof[-1]:       # ilk = son: kapali halka
                t.faces.new(r)
        self._add(t, m, w, cuts)

    def cyl(self, a, b, r, m, segs=12, ch=0.0008, w=0.4, r1=None, cuts=None):
        d = (Vector(b) - Vector(a)).length
        r1 = r if r1 is None else r1
        ch = min(ch, d * 0.4, r * 0.5)
        prof = [(0, r - ch), (ch, r), (d - ch, r1), (d, r1 - ch)] if ch > 0 else [(0, r), (d, r1)]
        self.lathe(a, Vector(b) - Vector(a), prof, m, segs, w, cuts)

    def _extrude(self, a, b, m, bev, seg, w, cuts):
        t = bmesh.new()
        va, vb = [t.verts.new(p) for p in a], [t.verts.new(p) for p in b]
        n = len(a)
        t.faces.new(va[::-1])
        t.faces.new(vb)
        for i in range(n):
            j = (i + 1) % n
            t.faces.new((va[i], va[j], vb[j], vb[i]))
        bmesh.ops.recalc_face_normals(t, faces=t.faces)
        self._bevel(t, bev, seg)
        self._add(t, m, w, cuts)

    def prism(self, pts, y0, y1, m, b=0.0012, seg=1, w=0.4, cuts=None):
        """Yan profil (x,z) cokgeni, y0..y1 arasinda kalinlik."""
        self._extrude([(x, y0, z) for x, z in pts], [(x, y1, z) for x, z in pts], m, b, seg, w, cuts)

    def slab(self, pts, wd, m, b=0.0012, seg=1, w=0.4, cuts=None, yc=0.0):
        self.prism(pts, yc - wd / 2, yc + wd / 2, m, b, seg, w, cuts)

    def xprism(self, pts, x0, x1, m, b=0.0012, seg=1, w=0.4, cuts=None):
        """On kesit (y,z) cokgeni, x0..x1 boyunca."""
        self._extrude([(x0, y, z) for y, z in pts], [(x1, y, z) for y, z in pts], m, b, seg, w, cuts)

    def strip(self, path, th, wd, m, b=0.0008, w=0.4, yc=0.0):
        """(x,z) yolu boyunca sabit kalinlikta serit (tetik korkulugu, dipcik kollari)."""
        P = [Vector(p) for p in path]
        lo, hi = [], []
        for i, p in enumerate(P):
            d0 = (P[i] - P[i - 1]).normalized() if i else (P[1] - P[0]).normalized()
            d1 = (P[i + 1] - P[i]).normalized() if i < len(P) - 1 else d0
            n0, n1 = Vector((-d0.y, d0.x)), Vector((-d1.y, d1.x))
            n = (n0 + n1).normalized()
            k = th / 2 / max(0.5, n.dot(n0))
            lo.append(p - n * k)
            hi.append(p + n * k)
        self.slab([tuple(p) for p in lo + hi[::-1]], wd, m, b, 1, w, yc=yc)

    def rail(self, x0, x1, base, m, out="T", w=0.45, wd=0.0212):
        """Picatinny: base = oturma yuzeyinin eksene uzakligi (T/B icin z, L/R icin y)."""
        o, _, _ = FRAMES[out]
        o = Vector(o)
        s = Vector((0, 1, 0)) if out in "TB" else Vector((0, 0, 1))
        c = Vector((0, 0, base)) if out in "TB" else Vector((0, base[0], base[1]))
        h = wd / 2

        def sect(p, x):
            q = c + s * p[0] + o * p[1]
            return (x, q.y, q.z)
        bs = [(-h * 0.74, -0.001), (-h, 0.0032), (h, 0.0032), (h * 0.74, -0.001)]
        self._extrude([sect(p, x0) for p in bs], [sect(p, x1) for p in bs], m, 0, 1, w, None)
        th = [(-h, 0.0032), (-h, 0.0056), (-h * 0.76, RAIL_H), (h * 0.76, RAIL_H), (h, 0.0056), (h, 0.0032)]
        n = int((x1 - x0 + 0.0052) / 0.01001)
        off = (x1 - x0 - ((n - 1) * 0.01001 + 0.0048)) / 2
        for i in range(n):
            x = x0 + off + i * 0.01001
            self._extrude([sect(p, x) for p in th], [sect(p, x + 0.0048) for p in th], m, 0, 1, w, None)

    # ---- yuzer ayrintilar (yalniz bake). fa = (cikinti, oyuk, celik), fb = (beyaz boya, koyu, kirmizi)
    def _fl(self, side, c, verts, faces, lift=0.0, dist=0.1):
        self.floats.append((side, Vector(c), verts, faces, lift, dist))

    def seam(self, side, pts, wd=0.0009, depth=1.0, ridge=False, c=None, dist=0.1, dark=0.0):
        """Panel araligi / ek cizgisi. pts: L,R,K,F icin (x|y, z); T,B icin (x, y)."""
        P = [self._pt(side, p, c) for p in pts]
        _, r, u = (Vector(a) for a in self._frame(side))
        vs, fs = [], []
        for a, b in zip(P, P[1:]):
            d = b - a
            L_ = d.length
            n = max(1, int(L_ / 0.004))
            t = Vector((d.dot(r), d.dot(u))).normalized()
            q = Vector((-t.y, t.x)) * wd / 2
            for i in range(n + 1):
                p = a + d * i / n
                uv = Vector((p.dot(r), p.dot(u)))
                k = len(vs)
                mid = ((depth, 0, 0) if ridge else (0, depth, 0))
                for s, col in ((-1, (0, 0, 0)), (0, mid), (1, (0, 0, 0))):
                    e = uv + q * s
                    vs.append((e.x, e.y, col, (0, dark if s == 0 else 0, 0)))
                if i:
                    fs += [(k - 3, k - 2, k + 1, k), (k - 2, k - 1, k + 2, k + 1)]
        base = P[0] - r * P[0].dot(r) - u * P[0].dot(u)
        self._fl(side, base, vs, fs, 0, dist)

    def _frame(self, side):
        if isinstance(side, str):
            return FRAMES[side]
        a = math.radians(side)     # x ekseni cevresinde aci: 0 = ust, 90 = sol
        return ((0, math.sin(a), math.cos(a)), (0, -math.cos(a), math.sin(a)), (1, 0, 0))

    def _pt(self, side, p, c=None):
        c = Vector(c) if c is not None else Vector((0, 0, 0))
        if side in ("L", "R"):
            return Vector((p[0], c.y, p[1]))
        if side in ("T", "B"):
            return Vector((p[0], p[1], c.z))
        if side in ("K", "F"):
            return Vector((c.x, p[0], p[1]))
        o, r, u = self._frame(side)
        return c + Vector(u) * p[0] + Vector(r) * p[1]

    def poly(self, side, pts, fa=(0, 1, 0), fb=(0, 0, 0), rim=0.0006, lift=0.0, c=None, dist=0.1):
        """Dolu oyuk/cikinti bolgesi (delik, pencere); kenarda rim kadar egim."""
        _, r, u = (Vector(a) for a in self._frame(side))
        P = [self._pt(side, p, c) for p in pts]
        U = [Vector((p.dot(r), p.dot(u))) for p in P]
        ce = sum(U, Vector((0, 0))) / len(U)
        n = len(U)
        vs = [(p.x, p.y, (0, 0, 0), (0, 0, 0)) for p in U]
        inn = [p + (ce - p).normalized() * rim * 1.3 for p in U]
        vs += [(p.x, p.y, fa, fb) for p in inn] + [(ce.x, ce.y, fa, fb)]
        fs = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [(n + i, n + (i + 1) % n, 2 * n) for i in range(n)]
        self._fl(side, P[0] - r * P[0].dot(r) - u * P[0].dot(u), vs, fs, lift, dist)

    def slot(self, side, p, ln, wd, depth=1.0, c=None, dark=0.0, along=True, dist=0.1):
        """Yuvarlak uclu yarik."""
        pts = []
        for i in range(12):
            a = 2 * math.pi * i / 12 + math.pi / 12
            x = math.cos(a) * wd / 2 + math.copysign(max(0, ln - wd) / 2, math.cos(a))
            y = math.sin(a) * wd / 2
            pts.append((p[0] + x, p[1] + y) if along else (p[0] + y, p[1] + x))
        self.poly(side, pts, (0, depth, 0), (0, dark, 0), c=c, dist=dist)

    def screw(self, side, p, r=0.0028, kind="hex", steel=1.0, c=None, ang=20, dist=0.1):
        """kind: hex, slot, pin, rivet."""
        _, rr, uu = (Vector(a) for a in self._frame(side))
        P = self._pt(side, p, c)
        o = Vector((P.dot(rr), P.dot(uu)))
        base = P - rr * o.x - uu * o.y
        n = 16
        if kind == "rivet":
            rings = [(1.25, (0, 0, 0)), (1.0, (0, 0.5, 0)), (0.85, (0.45, 0, steel * 0.4)), (0.45, (0.95, 0, steel * 0.6))]
        elif kind == "pin":
            rings = [(1.25, (0, 0, 0)), (1.05, (0, 1, 0)), (0.85, (0.15, 0, steel)), (0.5, (0.35, 0, steel)), (0.38, (0, 0.25, steel))]
        else:
            rings = [(1.3, (0, 0, 0)), (1.08, (0, 1, 0)), (0.92, (0.2, 0, steel)), (0.8, (0.45, 0, steel))]
        vs, fs = [], []
        for k, col in rings:
            for i in range(n):
                a = 2 * math.pi * i / n
                vs.append((o.x + math.cos(a) * r * k, o.y + math.sin(a) * r * k, col, (0, 0, 0)))
        vs.append((o.x, o.y, rings[-1][1], (0, 0, 0)))
        for k in range(len(rings) - 1):
            for i in range(n):
                j = (i + 1) % n
                fs.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
        k = len(rings) - 1
        fs += [(k * n + i, k * n + (i + 1) % n, len(vs) - 1) for i in range(n)]
        self._fl(side, base, vs, fs, 0, dist)
        a0 = math.radians(ang)
        if kind == "hex":
            q = [(o.x + math.cos(a0 + i * math.pi / 3) * r * 0.5, o.y + math.sin(a0 + i * math.pi / 3) * r * 0.5, (0, 1, 0), (0, 0.8, 0)) for i in range(6)]
            self._fl(side, base, q, [tuple(range(6))], 0.0001, dist)
        elif kind == "slot":
            d, e = Vector((math.cos(a0), math.sin(a0))) * r * 0.85, Vector((-math.sin(a0), math.cos(a0))) * r * 0.17
            q = [(*(o + s * d + t * e), (0, 1, 0), (0, 0.8, 0)) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            self._fl(side, base, q, [(0, 1, 2, 3)], 0.0001, dist)

    def text(self, side, p, s, h=0.0040, paint=(0.45, 0, 0), depth=0.7, align="CENTER", c=None, dist=0.1):
        """Kazinmis yazi; paint = (beyaz, koyu, kirmizi) dolgu, h = buyuk harf yuksekligi."""
        cu = bpy.data.curves.new("_t", "FONT")
        cu.body, cu.size, cu.align_x, cu.align_y = s, h / 0.7, align, "CENTER"
        cu.resolution_u, cu.offset, cu.space_character = 2, 0.0, 1.14
        ob = bpy.data.objects.new("_t", cu)
        bpy.context.scene.collection.objects.link(ob)
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        _, r, u = (Vector(a) for a in self._frame(side))
        P = self._pt(side, p, c)
        o = Vector((P.dot(r), P.dot(u)))
        vs = [(o.x + v.co.x, o.y + v.co.y, (0, depth, 0), paint) for v in me.vertices]
        self._fl(side, P - r * o.x - u * o.y, vs, [tuple(f.vertices) for f in me.polygons], 0.00015, dist)
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)
        bpy.data.meshes.remove(me)

    # ---- nesne uret
    def _floaters(self):
        bvh = BVHTree.FromBMesh(self.bm)
        f = bmesh.new()
        A, B = f.loops.layers.float_color.new("fa"), f.loops.layers.float_color.new("fb")
        for side, base, vs, fs, lift, dist in self.floats:
            o, r, u = (Vector(a) for a in self._frame(side))
            bo = to_b(o)
            out = []
            for a, b, ca, cb in vs:
                p = base + r * a + u * b
                hit = bvh.ray_cast(to_b(p - self.origin) + bo * dist, -bo, dist * 2 + 0.2)
                out.append((f.verts.new(hit[0] + hit[1].lerp(bo, 0.3).normalized() * (0.00022 + lift)) if hit[0] is not None else None, ca, cb))
            for q in fs:
                t = [out[i] for i in q]
                if any(x[0] is None for x in t):
                    continue
                pts = [x[0].co for x in t]
                if max((pts[i] - pts[i - 1]).dot(bo) for i in range(len(pts))) > 0.004:     # basamak ustunden atlayan yuz
                    continue
                try:
                    fc = f.faces.new([x[0] for x in t])
                except ValueError:
                    continue
                for lp, x in zip(fc.loops, t):
                    lp[A], lp[B] = (*x[1], 1), (*x[2], 1)
        return f

    def _cull(self):
        """Baska ilkellerin icinde kalan (hicbir yerden gorunmeyen) yuzleri siler: ucgen ve doku alani kazanir."""
        bvh = BVHTree.FromBMesh(self.bm)
        rays = []
        for i in range(40):       # Fibonacci kure
            z = 1 - (2 * i + 1) / 40
            a = i * 2.399963
            q = math.sqrt(1 - z * z)
            rays.append(Vector((q * math.cos(a), q * math.sin(a), z)))
        dead = []
        for f in self.bm.faces:
            n, c = f.normal, f.calc_center_median()
            pts = [c] + [c.lerp(v.co, 0.9) for v in f.verts] + [c.lerp((f.verts[i].co + f.verts[i - 1].co) / 2, 0.92) for i in range(3)]
            if not any(bvh.ray_cast(p + n * 5e-5, d)[0] is None for p in pts for d in [n] + [d for d in rays if d.dot(n) > 0.05]):
                dead.append(f)
        bmesh.ops.delete(self.bm, geom=dead, context="FACES")
        return len(dead)

    def build(self, coll, parent=None):
        self.bm.normal_update()
        self.fl = self._floaters() if self.floats else None
        self._cull()
        bmesh.ops.triangulate(self.bm, faces=self.bm.faces)
        bmesh.ops.dissolve_degenerate(self.bm, dist=1e-5, edges=self.bm.edges)
        bmesh.ops.triangulate(self.bm, faces=self.bm.faces)
        bmesh.ops.delete(self.bm, geom=[v for v in self.bm.verts if not v.link_faces], context="VERTS")
        for e in self.bm.edges:
            e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for t in TYPES:
            me.materials.append(TM[t])
        ob = bpy.data.objects.new(self.name, me)
        coll.objects.link(ob)
        po = parent["_origin"] if parent is not None else (0, 0, 0)
        ob.parent = parent
        ob.location = to_b(self.origin - Vector(tuple(po)))
        ob["_origin"] = tuple(self.origin)
        md = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
        md.mode, md.keep_sharp, md.weight = "FACE_AREA_WITH_ANGLE", True, 60
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
            bpy.ops.object.modifier_apply(modifier="wn")
        self.ob = ob
        return ob


# ---------------------------------------------------------------- malzemeler (bake kaynagi)
# taban (dogrusal), metallik, puruzsuzluk, asinma rengi, asinma metallik, asinma puruzsuzluk, kabartma, asinma carpani
SPEC = {
    "anod":    ((0.030, 0.031, 0.034), 0.45, 0.36, (0.36, 0.36, 0.37), 1.0, 0.52, "fine", 1.0),
    "fdeal":   ((0.215, 0.152, 0.092), 0.25, 0.34, (0.42, 0.40, 0.37), 0.9, 0.50, "fine", 0.95),
    "steel":   ((0.058, 0.056, 0.054), 0.80, 0.44, (0.33, 0.32, 0.30), 1.0, 0.60, "fine", 1.0),
    "bare":    ((0.40, 0.39, 0.375), 1.0, 0.62, (0.55, 0.54, 0.52), 1.0, 0.72, "fine", 0.8),
    "poly":    ((0.021, 0.021, 0.022), 0.0, 0.30, (0.046, 0.045, 0.044), 0.0, 0.44, "poly", 0.7),
    "grip":    ((0.018, 0.018, 0.019), 0.0, 0.24, (0.045, 0.044, 0.042), 0.0, 0.42, "stipple", 0.7),
    "fde":     ((0.235, 0.168, 0.100), 0.0, 0.28, (0.33, 0.26, 0.175), 0.0, 0.40, "poly", 0.8),
    "rubber":  ((0.014, 0.014, 0.014), 0.0, 0.13, (0.040, 0.038, 0.036), 0.0, 0.18, "poly", 0.6),
    "brass":   ((0.60, 0.40, 0.145), 1.0, 0.64, (0.72, 0.52, 0.25), 1.0, 0.72, "fine", 0.6),
    "copper":  ((0.52, 0.245, 0.125), 1.0, 0.60, (0.62, 0.34, 0.20), 1.0, 0.66, "fine", 0.5),
    "cordura": ((0.185, 0.140, 0.085), 0.0, 0.10, (0.27, 0.22, 0.15), 0.0, 0.10, "weave", 0.7),
    "glass":   ((0.03, 0.06, 0.08), 0.7, 0.95, (0.03, 0.06, 0.08), 0.7, 0.95, "fine", 0.0),
}


def make_type(name):
    base, metal, smooth, wc, wm, ws, bump, wk = SPEC[name]
    mt = bpy.data.materials.new("BK_" + name)
    mt.use_nodes = True
    nt = mt.node_tree
    nt.nodes.clear()
    N, LK = nt.nodes, nt.links

    def node(t, **k):
        n = N.new(t)
        for a, v in k.items():
            setattr(n, a, v)
        return n

    def put(sock, v):
        if hasattr(v, "node"):
            LK.new(v, sock)
        else:
            sock.default_value = v

    def math_(op, a, b=0.0, c=0.0, clamp=False):
        n = node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            put(n.inputs[i], v)
        return n.outputs[0]

    def step(v, lo, hi):
        n = node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        put(n.inputs["Value"], v)
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = lo, hi
        return n.outputs[0]

    def mix(f, a, b):
        n = node("ShaderNodeMix", data_type="RGBA")
        put(n.inputs[0], f)
        put(n.inputs[6], (*a, 1) if isinstance(a, tuple) else a)
        put(n.inputs[7], (*b, 1) if isinstance(b, tuple) else b)
        return n.outputs[2]

    def lerp(f, a, b):
        return math_("ADD", math_("MULTIPLY", b, f), math_("MULTIPLY", a, math_("SUBTRACT", 1.0, f)))
    co = node("ShaderNodeTexCoord").outputs["Object"]

    def noise(scale, detail=4.0, rough=0.55, stretch=None, rot=(0, 0, 0)):
        v = co
        if stretch:
            mp = node("ShaderNodeMapping", vector_type="POINT")
            LK.new(co, mp.inputs["Vector"])
            mp.inputs["Rotation"].default_value, mp.inputs["Scale"].default_value = rot, stretch
            v = mp.outputs[0]
        n = node("ShaderNodeTexNoise")
        LK.new(v, n.inputs["Vector"])
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = scale, detail, rough
        return n.outputs[0]
    ed = node("ShaderNodeAttribute", attribute_name="edge").outputs["Fac"]
    wr = node("ShaderNodeAttribute", attribute_name="wear").outputs["Fac"]
    geo = node("ShaderNodeNewGeometry")
    bv = node("ShaderNodeBevel", samples=8)
    bv.inputs["Radius"].default_value = 0.0008
    dot = node("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    LK.new(bv.outputs[0], dot.inputs[0])
    LK.new(geo.outputs["Normal"], dot.inputs[1])
    ao1 = node("ShaderNodeAmbientOcclusion", samples=8, only_local=True)
    ao1.inputs["Distance"].default_value = 0.004
    ao2 = node("ShaderNodeAmbientOcclusion", samples=8, only_local=True)
    ao2.inputs["Distance"].default_value = 0.022
    aof, aow = ao1.outputs["AO"], ao2.outputs["AO"]
    conv = step(aof, 0.62, 0.9)
    e2 = step(math_("SUBTRACT", 1.0, dot.outputs["Value"]), 0.03, 0.14)
    E = math_("MULTIPLY", math_("MAXIMUM", ed, e2), conv)
    fine = noise(210, 6, 0.65)
    big = noise(22, 3)
    # asinma: kenar + (cok tutulan parcalarda) yuzey lekeleri + cizikler
    amt = math_("MULTIPLY", E, math_("MULTIPLY_ADD", wr, 0.50, 0.14))
    w1 = step(math_("ADD", amt, math_("MULTIPLY", math_("SUBTRACT", math_("MULTIPLY_ADD", big, 0.35, math_("MULTIPLY", fine, 0.65)), 0.5), 1.5)), 0.40, 0.56)
    w1 = math_("MULTIPLY", w1, step(E, 0.05, 0.4))
    patch = math_("MULTIPLY", step(math_("MULTIPLY_ADD", fine, 0.6, math_("MULTIPLY", noise(60, 4), 0.4)), 0.53, 0.66), math_("MULTIPLY", step(wr, 0.6, 1.0), 0.55))
    s1 = step(noise(1.0, 2, 0.5, (26, 1100, 900), (0.3, 0.5, 0.35)), 0.68, 0.74)
    s2 = step(noise(1.0, 2, 0.5, (900, 34, 1300), (0.2, -0.4, 0.75)), 0.69, 0.75)
    scr = math_("MULTIPLY", math_("MULTIPLY", math_("MAXIMUM", s1, s2), step(noise(38, 2), 0.50, 0.66)), 0.45)
    W = math_("MULTIPLY", math_("MAXIMUM", math_("MAXIMUM", w1, patch), scr), wk, clamp=True)
    # kir/toz: girintilerde
    dust = math_("MULTIPLY", math_("SUBTRACT", 1.0, step(aow, 0.35, 0.85)), step(noise(95, 5), 0.36, 0.62))
    dust = math_("MULTIPLY", dust, 0.0 if name == "glass" else 0.42)
    v = math_("MULTIPLY_ADD", big, 0.5, 0.75)
    hsv = node("ShaderNodeHueSaturation")
    hsv.inputs["Color"].default_value = (*base, 1)
    put(hsv.inputs["Value"], v)
    col = mix(dust, mix(W, hsv.outputs[0], wc), (0.105, 0.080, 0.052))
    met = math_("MULTIPLY", lerp(W, metal, wm), math_("SUBTRACT", 1.0, dust))
    smo = lerp(dust, lerp(W, math_("MULTIPLY_ADD", math_("SUBTRACT", noise(70, 5), 0.5), 0.28, smooth), ws), 0.12)
    # kabartma
    bp = node("ShaderNodeBump")
    LK.new(bv.outputs[0], bp.inputs["Normal"])
    if bump == "stipple":
        vo = node("ShaderNodeTexVoronoi", feature="SMOOTH_F1")
        LK.new(co, vo.inputs["Vector"])
        vo.inputs["Scale"].default_value = 820
        h, dist, st = math_("MULTIPLY", vo.outputs[0], -1.0), 0.0006, 0.6
    elif bump == "weave":
        a = node("ShaderNodeTexWave", bands_direction="Y")
        b = node("ShaderNodeTexWave", bands_direction="Z")
        for q in (a, b):
            LK.new(co, q.inputs["Vector"])
            q.inputs["Scale"].default_value = 170
        h, dist, st = math_("ADD", math_("MULTIPLY", a.outputs[1], b.outputs[1]), noise(60, 3)), 0.0008, 0.6
    elif bump == "poly":
        h, dist, st = noise(900, 2), 0.0005, 0.35
    else:
        h, dist, st = noise(1100, 2), 0.0003, 0.2
    put(bp.inputs["Height"], h)
    bp.inputs["Distance"].default_value, bp.inputs["Strength"].default_value = dist, st
    out = node("ShaderNodeOutputMaterial")
    ec, em = node("ShaderNodeEmission", name="E_col"), node("ShaderNodeEmission", name="E_mask")
    LK.new(col, ec.inputs[0])
    cb = node("ShaderNodeCombineColor")
    for s, x in zip(cb.inputs, (met, aow, smo)):
        put(s, x)
    LK.new(cb.outputs[0], em.inputs[0])
    df = node("ShaderNodeBsdfDiffuse", name="E_nrm")
    LK.new(bp.outputs[0], df.inputs["Normal"])
    img = node("ShaderNodeTexImage", name="IMG")
    N.active = img
    out.name = "OUT"
    return mt


# ---------------------------------------------------------------- UV + bake
def select(obs):
    for o in bpy.context.view_layer.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]


def unwrap(obs):
    select(obs)
    for o in obs:
        o.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=0.0, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="CARDINAL", margin_method="FRACTION", margin=0.0016, shape_method="CONVEX")
    bpy.ops.object.mode_set(mode="OBJECT")
    a3 = au = 0.0
    rat = []
    cov = np.zeros((1024, 1024), np.int32)       # UV cakisma denetimi (piksel merkezleri)
    for o in obs:
        uv = o.data.uv_layers[0].data
        for p in o.data.polygons:
            a, b, c = (uv[i].uv for i in p.loop_indices)
            au += abs((b - a).cross(c - a)) / 2
            a3 += p.area
            rat.append((abs((b - a).cross(c - a)) / 2 / max(p.area, 1e-12), p.area))
            A, B, C = (np.array(q) * 1024 for q in (a, b, c))
            lo, hi = np.floor(np.minimum(np.minimum(A, B), C)).astype(int), np.ceil(np.maximum(np.maximum(A, B), C)).astype(int)
            X, Y = np.meshgrid(np.arange(lo[0], hi[0]) + 0.5, np.arange(lo[1], hi[1]) + 0.5)
            d = [(Q[0] - P[0]) * (Y - P[1]) - (Q[1] - P[1]) * (X - P[0]) for P, Q in ((A, B), (B, C), (C, A))]
            m = ((d[0] > 1e-6) & (d[1] > 1e-6) & (d[2] > 1e-6)) | ((d[0] < -1e-6) & (d[1] < -1e-6) & (d[2] < -1e-6))
            cov[lo[1]:hi[1], lo[0]:hi[0]] += m[:1024 - lo[1], :1024 - lo[0]]
    rat = np.array(rat)
    ezik = rat[:, 0] < 0.25 * au / a3
    print("UV_EZIK yuz", int(ezik.sum()), "alan mm2", round(float(rat[ezik, 1].sum()) * 1e6, 1))
    print("UV_CAKISMA %", round(100 * float((cov > 1).sum()) / float((cov > 0).sum()), 3))
    return a3, au


def new_img(name, k=1):
    im = bpy.data.images.new(name, ARGS.size * k, ARGS.size * k, alpha=True, float_buffer=True, is_data=True)
    im.generated_color = (0, 0, 0, 0)
    return im


def px(im):
    n = im.size[0]
    a = np.empty(n * n * 4, np.float32)
    im.pixels.foreach_get(a)
    return np.nan_to_num(a.reshape(n, n, 4))


def dilate(a, mask, n=12):
    """Ada disina tasma payi. Blender'in kendi payi cok nesneli bake'te komsu nesnenin piksellerini ezdigi icin burada yapilir."""
    a, m = a * mask[..., None], mask.astype(np.float32)
    for _ in range(n):
        A, M_ = np.pad(a, ((1, 1), (1, 1), (0, 0))), np.pad(m, 1)
        sa = A[:-2, 1:-1] + A[2:, 1:-1] + A[1:-1, :-2] + A[1:-1, 2:] + A[:-2, :-2] + A[2:, 2:] + A[:-2, 2:] + A[2:, :-2]
        sm = M_[:-2, 1:-1] + M_[2:, 1:-1] + M_[1:-1, :-2] + M_[1:-1, 2:] + M_[:-2, :-2] + M_[2:, 2:] + M_[:-2, 2:] + M_[2:, :-2]
        new = (m == 0) & (sm > 0)
        a[new] = sa[new] / sm[new][:, None]
        m[new] = 1
    return a


def set_img(im):
    for t in TYPES:
        n = TM[t].node_tree.nodes
        n["IMG"].image = im
        n.active = n["IMG"]


def blur(a, n):
    for _ in range(n):
        p = np.pad(a, 1, mode="edge")
        a = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4 * a) / 8
    return a


def save(name, rgb, alpha=None, srgb=False):
    d = os.path.join(OUT, "Textures")
    os.makedirs(d, exist_ok=True)
    rgb = np.clip(rgb, 0, 1)
    if srgb:
        rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(np.maximum(rgb, 1e-8), 1 / 2.4) - 0.055)
    im = bpy.data.images.new(name, ARGS.size, ARGS.size, alpha=alpha is not None, is_data=not srgb)
    im.alpha_mode = "CHANNEL_PACKED"
    a = np.ones((ARGS.size, ARGS.size, 4), np.float32)
    a[..., :3] = rgb
    if alpha is not None:
        a[..., 3] = np.clip(alpha, 0, 1)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw = os.path.join(d, name + ".png")
    im.file_format = "PNG"
    im.save()


def bake(cls, parts, m_px):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        pr.compute_device_type = "OPTIX"
        pr.get_devices()
        for d in pr.devices:
            d.use = d.type != "CPU"
        sc.cycles.device = "GPU"
    except Exception as ex:
        print("GPU yok, CPU:", ex)
    sc.cycles.use_denoising = False
    obs = [p.ob for p in parts]
    res = {}
    for key, nd, typ, smp in (("col", "E_col", "EMIT", 48), ("mask", "E_mask", "EMIT", 64), ("nrm", "E_nrm", "NORMAL", 48)):
        im = new_img(f"{cls}_{key}")
        set_img(im)
        for t in TYPES:
            n = TM[t].node_tree
            n.links.new(n.nodes[nd].outputs[0], n.nodes["OUT"].inputs[0])
        sc.cycles.samples = smp
        select(obs)
        bpy.ops.object.bake(type=typ, margin=0, use_clear=True, normal_space="TANGENT")
        a = px(im)
        res[key], mask = a[..., :3], a[..., 3] > 0.5
        print("BAKE", cls, key, "dolu %", round(100 * float(mask.mean()), 1))
    # yuzer ayrintilar: secili (yuzer) -> etkin (dusuk poligon)
    fm = bpy.data.materials.new("BK_float")
    fm.use_nodes = True
    nt = fm.node_tree
    nt.nodes.clear()
    at, em, o_ = nt.nodes.new("ShaderNodeAttribute"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(at.outputs["Color"], em.inputs[0])
    nt.links.new(em.outputs[0], o_.inputs[0])
    fl = []
    for p in parts:
        if p.fl:
            me = bpy.data.meshes.new("_fl")
            p.fl.to_mesh(me)
            p.fl.free()
            me.materials.append(fm)
            f = bpy.data.objects.new("_fl", me)
            sc.collection.objects.link(f)
            f.matrix_world = p.ob.matrix_world
            fl.append((p.ob, f))
    sc.cycles.samples = 24
    for key in ("fa", "fb"):
        at.attribute_name = key
        im = new_img(f"{cls}_{key}", 2)          # iki kat cozunurluk: yazi kenarlari yumusar
        set_img(im)
        acc = np.zeros((ARGS.size * 2, ARGS.size * 2, 3), np.float32)
        for low, f in fl:
            select([low, f])
            bpy.ops.object.bake(type="EMIT", margin=0, use_clear=True, use_selected_to_active=True,
                                cage_extrusion=0.0007, max_ray_distance=0.0010)
            acc = np.maximum(acc, px(im)[..., :3])
        acc = np.clip(acc, 0, 1)
        res[key] = (acc[::2, ::2] + acc[1::2, ::2] + acc[::2, 1::2] + acc[1::2, 1::2]) / 4
        bpy.data.images.remove(im)
    for _, f in fl:
        bpy.data.objects.remove(f)
    # birlestir
    pos, neg, stl = (res["fa"][..., i] for i in range(3))
    wht, drk, red = (res["fb"][..., i:i + 1] for i in range(3))
    h = blur((pos * 0.00045 - neg * 0.00055), 1)
    gy, gx = np.gradient(h / m_px)
    n = res["nrm"] * 2 - 1
    n[..., 0] -= gx * 1.5
    n[..., 1] -= gy * 1.5
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
    n = dilate(n, mask)
    n[~n.any(axis=2)] = (0, 0, 1)
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
    save(f"T_Weapon_{cls}_Normal", n * 0.5 + 0.5)
    col, met, ao, smo = res["col"], res["mask"][..., 0], res["mask"][..., 1], res["mask"][..., 2]
    s = stl[..., None]
    col = col * (1 - s) + np.array([0.13, 0.128, 0.122]) * s
    met = met * (1 - stl) + 0.92 * stl
    smo = smo * (1 - stl) + 0.55 * stl
    cav = np.clip(neg * 1.1, 0, 1)
    halo = np.clip(blur(neg, 5) - neg * 0.5, 0, 1)
    col = col * (1 - 0.72 * cav[..., None]) + np.array([0.105, 0.080, 0.052]) * (0.16 * halo[..., None])
    p = np.clip(wht + red + drk, 0, 1)
    pc = wht * np.array([0.62, 0.61, 0.57]) + red * np.array([0.45, 0.02, 0.012]) + drk * np.array([0.008, 0.008, 0.008])
    col = col * (1 - p) + pc
    met = met * (1 - p[..., 0])
    smo = np.clip(smo * (1 - 0.5 * cav), 0, 1)
    ao = np.clip(ao, 0, 1) * (1 - 0.55 * cav)
    save(f"T_Weapon_{cls}_BaseColor", dilate(col, mask), srgb=True)
    k = dilate(np.stack([np.clip(met, 0, 1), ao, smo], 2), mask)
    a = k[..., 2].copy()
    k[..., 2] = 0
    save(f"T_Weapon_{cls}_Mask", k, a)


# ---------------------------------------------------------------- ortak parcalar
def fan(c, r, n, a0=0.0, a1=360.0):
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + (a1 - a0 < 360))]


def cartridge(p, base, d, L_, case_r, neck_r, neck_at, segs=8, neck_end=None, axis=(1, 0, 0)):
    """Fisek: pirinc kovan + bakir cekirdek; base = dip noktasi."""
    ax = Vector(axis)
    ne = neck_end or neck_at
    p.lathe(base, ax, [(0, case_r * 0.92), (0.0007, case_r), (0.0016, case_r * 0.84), (0.0028, case_r), (neck_at, case_r * 0.95), (ne, neck_r), (d, neck_r)], "brass", segs, 0.3)
    p.lathe(Vector(base) + ax * (d - 0.0006), ax, [(0, neck_r * 0.9), ((L_ - d) * 0.45, neck_r * 0.82), ((L_ - d) * 0.85, neck_r * 0.35), (L_ - d, 0)], "copper", segs, 0.3)


def red_dot(x, z, ln=0.086, r=0.019, up=0.038):
    """Tup kirmizi nokta: ayak + kelepce, ici oyuk govde, kapli mercek, ayar kapaklari."""
    p = Part("Att_Optic", (x, 0, z))
    a = z + up
    f = x + ln
    p.xprism([(-0.0135, z + 0.0015), (-0.0135, z - 0.004), (-0.0105, z - 0.0055), (0.0105, z - 0.0055), (0.0135, z - 0.004), (0.0135, z + 0.0015),
              (0.0095, z + 0.006), (0.0095, a - r * 0.7), (-0.0095, a - r * 0.7), (-0.0095, z + 0.006)], x + ln * 0.22, x + ln * 0.72, "anod", 0.001, w=0.5)
    p.lathe((x, 0, a), (1, 0, 0), [(0.009, r - 0.0045), (0, r - 0.0045), (0, r - 0.0012), (0.0012, r), (0.010, r), (0.012, r - 0.0014), (ln - 0.018, r - 0.0014),
                                   (ln - 0.015, r + 0.0012), (ln - 0.001, r + 0.0012), (ln, r), (ln, r - 0.0035), (ln - 0.011, r - 0.0035)], "anod", 20, 0.55)
    for t, d in ((0.0085, 1), (ln - 0.0105, -1)):       # mercekler (hafif bombeli)
        p.lathe((x + t, 0, a), (-d, 0, 0), [(-0.0002, r - 0.0036), (0.0004, r * 0.45), (0.0008, 0)], "glass", 20, 0)
    m = x + ln * 0.5
    p.cyl((m, 0, a + r - 0.003), (m, 0, a + r + 0.0065), 0.0075, "anod", 12, 0.001, 0.7)                 # yukseklik
    p.cyl((m, -(r - 0.003), a), (m, -(r + 0.0065), a), 0.0075, "anod", 12, 0.001, 0.7)                   # yan
    p.cyl((x + ln * 0.2, -(r - 0.006), a + 0.012), (x + ln * 0.45, -(r - 0.006), a + 0.012), 0.0062, "anod", 10, 0.001, 0.5)   # pil yuvasi
    p.cyl((x + ln * 0.47, -0.0125, z - 0.002), (x + ln * 0.47, -0.0195, z - 0.002), 0.0055, "steel", 10, 0.001, 0.8)            # kelepce somunu
    p.screw("T", (m, 0), 0.0045, "slot", ang=35)
    p.screw("R", (m, a), 0.0045, "slot", ang=70)
    p.screw("R", (x + ln * 0.47, z - 0.002), 0.0036, "slot", ang=10)
    p.seam("L", [(x + ln * 0.24, z + 0.0015), (x + ln * 0.70, z + 0.0015)])
    p.screw("L", (x + ln * 0.33, z + 0.012), 0.002, "hex")
    p.screw("L", (x + ln * 0.61, z + 0.012), 0.002, "hex")
    p.text("L", (x + ln * 0.48, a + 0.003), "RD-2 MOA", 0.0042, (0.55, 0, 0))
    p.text("L", (x + ln * 0.48, a - 0.0035), "NO 11873", 0.0036)
    return p


def vgrip(x, z, h=0.085):
    p = Part("Att_Underbarrel", (x, 0, z))
    p.box((x, 0, z - 0.0055), (0.044, 0.029, 0.011), "poly", 0.0022, 1, w=0.5)
    k = h - 0.012
    prof = [(0, 0.0125), (0.004, 0.0145), (0.010, 0.0150)]
    for i in range(4):
        t = 0.020 + i * (k - 0.030) / 3
        prof += [(t - 0.004, 0.0140), (t, 0.0152)]
    prof += [(k - 0.002, 0.0148), (k, 0.0135)]
    p.lathe((x, 0, z - 0.010), (-0.06, 0, -1), prof, "grip", 14, 0.5)
    b = Vector((x, 0, z - 0.010)) + Vector((-0.06, 0, -1)).normalized() * (k - 0.0005)
    p.lathe(b, (-0.06, 0, -1), [(0, 0.0128), (0.0006, 0.0140), (0.0035, 0.0138), (0.0045, 0.0125)], "rubber", 14, 0.6)
    p.screw("R", (x + 0.014, z - 0.0055), 0.0026, "slot")
    p.screw("L", (x + 0.014, z - 0.0055), 0.0026, "hex")
    p.seam("L", [(x - 0.02, z - 0.0085), (x + 0.02, z - 0.0085)])
    p.seam("R", [(x - 0.02, z - 0.0085), (x + 0.02, z - 0.0085)])
    return p


def selector(name, p0, m="steel", ln=0.017, side=1, ang=0):
    """Emniyet mandali: gobek + kol; orijin donme ekseni."""
    p = Part(name, p0)
    x, y, z = p0
    p.cyl((x, y - side * 0.002, z), (x, y + side * 0.0035, z), 0.0052, m, 10, 0.0008, 0.7)
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    p.box((x + c * ln * 0.45, y + side * 0.0042, z + s * ln * 0.45), (ln, 0.003, 0.0058), m, 0.001, ry=ang, w=0.95)
    p.screw("L" if side > 0 else "R", (x, z), 0.0024, "slot", ang=ang)
    return p


# ---------------------------------------------------------------- M4A1
def m4a1():
    zb = 0.042
    B = Part("SM_Weapon_Rifleman")
    # ---- ust govde (0,20 m) + fisek atma penceresi
    sec = [(-0.0125, 0.0215), (-0.0165, 0.028), (-0.0168, 0.050), (-0.0115, 0.0605), (0.0115, 0.0605), (0.0168, 0.050), (0.0165, 0.028), (0.0125, 0.0215)]
    B.xprism(sec, -0.078, 0.124, "anod", 0.0014, w=0.45, cuts=[("box", (0.052, -0.010, 0.0425), (0.064, 0.026, 0.0195)), ("box", (-0.078, 0, 0.0575), (0.03, 0.014, 0.0075))])
    B.rail(-0.077, 0.1235, 0.0602, "anod")
    B.prism([(0.004, 0.031), (0.018, 0.031), (0.018, 0.055), (0.013, 0.055)], -0.0245, -0.015, "anod", 0.0015, w=0.75)           # kovan saptirici
    B.lathe((-0.016, -0.012, 0.047), (-1, -0.75, 0.12), [(0, 0.0072), (0.020, 0.0072), (0.021, 0.0066)], "anod", 12, 0.5)          # ileri itme
    B.lathe((-0.0315, -0.0237, 0.0489), (-1, -0.75, 0.12), [(0, 0.0052), (0.004, 0.0052), (0.005, 0.0066), (0.009, 0.0066), (0.010, 0.0055)], "steel", 12, 0.85)
    B.cyl((0.0205, -0.0172, 0.0318), (0.0835, -0.0172, 0.0318), 0.0013, "steel", 6, 0, 0.6)                                        # kapak mili
    # ---- alt govde: tetik yuvasi + sarjor yuvasi (icinde gercek bosluk)
    B.slab([(-0.078, 0.0212), (0.058, 0.0212), (0.058, -0.006), (0.020, -0.006), (-0.012, -0.0015), (-0.066, 0.000), (-0.080, 0.006), (-0.083, 0.014)], 0.0245, "anod", 0.0018)
    B.slab([(0.054, 0.0212), (0.128, 0.0212), (0.131, 0.012), (0.1285, -0.029), (0.130, -0.034), (0.053, -0.034), (0.0545, -0.028)], 0.0305, "anod", 0.0018, w=0.7,
           cuts=[("box", (0.0925, 0, -0.012), (0.0625, 0.0238, 0.062))])
    B.lathe((0.121, 0.0165, 0.0165), (0, -1, 0), [(0, 0.0045), (0.001, 0.0053), (0.032, 0.0053), (0.033, 0.0045)], "anod", 10, 0.5)  # on mafsal
    B.box((0.0475, -0.0128, 0.0035), (0.011, 0.0035, 0.008), "steel", 0.0010, w=0.95)                                              # sarjor birakma
    B.prism([(0.036, 0.010), (0.057, 0.010), (0.057, -0.003), (0.042, -0.003)], -0.0140, -0.011, "anod", 0.0008)                    # birakma cercevesi
    B.strip([(0.0555, -0.006), (0.0550, -0.028), (0.0500, -0.0345), (0.012, -0.0360), (0.0055, -0.030)], 0.0032, 0.0125, "anod", 0.0008, 0.6)
    # ---- kabza
    B.slab([(0.016, -0.002), (0.0135, -0.014), (0.0085, -0.022), (0.006, -0.040), (-0.003, -0.066), (-0.0125, -0.097), (-0.018, -0.1035), (-0.036, -0.1015), (-0.0465, -0.092),
            (-0.040, -0.066), (-0.034, -0.040), (-0.034, -0.016), (-0.046, -0.004), (-0.046, 0.001)], 0.0290, "grip", 0.0068, 2, 0.45)
    B.box((-0.031, 0, -0.0985), (0.028, 0.0215, 0.006), "poly", 0.0016, ry=8)
    # ---- el kundagi: 12,25 inc dort rayli, hafif taban
    R_ = 0.0205
    oc = [(R_ * math.sin(math.radians(a)), zb + R_ * math.cos(math.radians(a))) for a in (22, 68, 112, 158, 202, 248, 292, 338)]
    B.xprism(oc, 0.1275, 0.438, "fdeal", 0.0012, w=0.55, cuts=[("cyl", (0.415, 0, zb), (0.45, 0, zb), 0.0160, 16)])
    B.rail(0.1275, 0.438, 0.0602, "fdeal", "T")
    B.rail(0.1275, 0.438, zb - 0.0182, "fdeal", "B")
    for s, o in ((1, "L"), (-1, "R")):
        B.rail(0.150, 0.436, (s * 0.0182, zb), "fdeal", o, 0.6)
    B.box((0.134, 0, zb - 0.021), (0.017, 0.030, 0.012), "anod", 0.0016)                                                            # namlu somunu kelepcesi
    # ---- namlu, on/arka katlanir nisangah
    B.lathe((0.40, 0, zb), (1, 0, 0), [(0, 0.0098), (0.032, 0.0098), (0.036, 0.0089), (0.060, 0.0089), (0.063, 0.0096), (0.079, 0.0096), (0.083, 0.0080)], "steel", 14, 0.5)
    B.box((0.424, 0, 0.0710), (0.021, 0.026, 0.0065), "anod", 0.0012)
    for s in (1, -1):
        B.prism([(0.418, 0.072), (0.431, 0.072), (0.428, 0.092), (0.4235, 0.105), (0.420, 0.103), (0.4205, 0.090)], s * 0.0095 - 0.0015, s * 0.0095 + 0.0015, "anod", 0.0006, w=0.75)
    B.cyl((0.4245, 0, 0.072), (0.4245, 0, 0.1035), 0.0013, "steel", 6, 0, 0.8, r1=0.0009)
    B.box((0.4245, 0, 0.076), (0.008, 0.018, 0.006), "steel", 0.0008)
    B.box((-0.058, 0, 0.0712), (0.030, 0.026, 0.0065), "anod", 0.0012)                                                              # arka gez (katli)
    B.box((-0.055, 0, 0.0765), (0.026, 0.0165, 0.0048), "anod", 0.0011, w=0.7)
    B.cyl((-0.067, -0.0165, 0.0745), (-0.067, 0.0165, 0.0745), 0.0042, "steel", 10, 0.0008, 0.7)
    # ---- tampon tupu, ic halka, somun, kayis halkasi
    zt = 0.040
    B.lathe((-0.078, 0, zt), (-1, 0, 0), [(0, 0.0165), (0.0035, 0.0165), (0.0045, 0.0190), (0.0125, 0.0190), (0.0135, 0.0150), (0.170, 0.0150), (0.172, 0.0135)], "anod", 16, 0.5)
    B.box((-0.0805, 0, 0.030), (0.0042, 0.034, 0.046), "steel", 0.0012, w=0.6)
    B.strip([(-0.081, 0.022), (-0.081, 0.010), (-0.088, 0.0095)], 0.0040, 0.012, "steel", 0.0008, 0.8, yc=0.0185)
    # ---- yuzer ayrintilar: govde
    for s in "LR":
        B.seam(s, [(-0.077, 0.0214), (0.127, 0.0214)], 0.0011)
        B.screw(s, (-0.068, 0.0135), 0.0034, "pin")
        B.screw(s, (0.121, 0.0165), 0.0032, "slot" if s == "R" else "pin")
        B.screw(s, (0.027, 0.0055), 0.0021, "pin")
        B.screw(s, (0.0045, 0.0085), 0.0021, "pin")
        for i in range(4):
            B.seam(s, [(0.1195 + i * 0.0022, -0.026), (0.1205 + i * 0.0022, 0.004)], 0.0010)
        B.seam(s, [(0.057, -0.0295), (0.127, -0.0295)], 0.0010, 0.6)
        B.seam(s, [(0.0445, 0.023), (0.0445, 0.030)] if s == "L" else [(-0.060, 0.030), (-0.060, 0.045)], 0.0008, 0.5)
        for z in (0.013, -0.013):
            B.screw(s, (0.140, zb + z), 0.0022, "hex")
        for i in range(3):
            B.seam(s, [(-0.006 - i * 0.0075, -0.036 - i * 0.022), (-0.034 - i * 0.005, -0.040 - i * 0.022)], 0.0012, 0.5)
    for a in (45, 135, 225, 315):
        for i in range(8):
            B.slot(a, (0.172 + i * 0.0335, 0), 0.021, 0.0072, 1.0, c=(0, 0, zb), dark=0.85)
        B.screw(a, (0.137, 0), 0.0024, "hex", c=(0, 0, zb))
    B.seam("L", [(-0.020, 0.0245), (0.118, 0.0245)], 0.0006, 0.35)
    B.text("L", (0.0860, -0.0030), "R-4 CARBINE", 0.0045, (0.55, 0, 0))
    B.text("L", (0.0860, -0.0100), "CAL 5.56 MM", 0.0040)
    B.text("L", (0.0860, -0.0170), "SER HD 004217", 0.0042, (0.6, 0, 0))
    B.text("L", (0.0860, -0.0240), "NORTH WALL ARMORY", 0.0034)
    B.text("R", (0.0890, -0.006), "HD 004217", 0.0042)
    B.text("R", (0.0890, -0.014), "LOT 26-B", 0.0038)
    B.text("L", (-0.0035, 0.0163), "SAFE", 0.0040, (0.95, 0, 0))
    B.text("L", (-0.0275, 0.0182), "SEMI", 0.0036, (0.95, 0, 0))
    B.text("L", (-0.0510, 0.0095), "AUTO", 0.0040, (0.0, 0, 1))
    # ---- hareketli parcalar
    bolt = Part("Bolt", (0.052, 0, zb))
    bolt.lathe((0.018, -0.0015, zb), (1, 0, 0), [(0, 0.0095), (0.001, 0.0105), (0.042, 0.0105), (0.043, 0.0092), (0.048, 0.0092), (0.049, 0.0080), (0.058, 0.0080), (0.0588, 0.0070)], "bare", 14, 0.5)
    bolt.box((0.046, -0.0095, zb + 0.0055), (0.026, 0.0042, 0.0045), "steel", 0.0008, w=0.8)
    for i in range(5):
        bolt.seam("R", [(0.024 + i * 0.0036, zb - 0.006), (0.0225 + i * 0.0036, zb + 0.003)], 0.0014)
    bolt.screw("R", (0.054, zb - 0.002), 0.0018, "pin")
    cover = Part("DustCover", (0.052, -0.0172, 0.0318))
    cover.prism([(0.0215, 0.0322), (0.0825, 0.0322), (0.0825, 0.0525), (0.0215, 0.0525)], -0.0182, -0.0168, "anod", 0.0005, w=0.7)
    cover.box((0.050, -0.0185, 0.0425), (0.013, 0.0016, 0.010), "anod", 0.0006, w=0.8)
    cover.seam("R", [(0.0245, 0.0355), (0.0795, 0.0355)], 0.0012, 0.7, True)
    cover.seam("R", [(0.0245, 0.0495), (0.0795, 0.0495)], 0.0012, 0.7, True)
    ch = Part("ChargingHandle", (-0.084, 0, 0.0578))
    ch.box((-0.066, 0, 0.0573), (0.028, 0.012, 0.0055), "anod", 0.0008, w=0.6)
    ch.slab([(-0.078, 0.0540), (-0.078, 0.0610), (-0.0905, 0.0610), (-0.0925, 0.0540)], 0.0360, "anod", 0.0014, w=0.9)
    ch.box((-0.084, 0.0205, 0.0575), (0.013, 0.012, 0.0072), "steel", 0.0014, w=1.0)
    ch.box((-0.084, -0.0200, 0.0575), (0.011, 0.008, 0.0068), "anod", 0.0014, w=1.0)
    ch.screw("T", (-0.084, 0.0165), 0.0016, "pin")
    for i in range(4):
        ch.seam("K", [(0.0175 + i * 0.0022, 0.0550), (0.0175 + i * 0.0022, 0.0600)], 0.0011)
    trig = Part("Trigger", (0.027, 0, 0.0055))
    trig.slab([(0.0215, 0.003), (0.0320, 0.003), (0.0300, -0.010), (0.0305, -0.018), (0.0345, -0.0265), (0.0320, -0.0280), (0.0268, -0.0195), (0.0250, -0.010)], 0.0068, "steel", 0.0011, w=0.95)
    sel = selector("Selector", (-0.0275, 0.0123, 0.0095), ang=0)
    bc = Part("BoltCatch", (0.078, 0.0150, 0.0110))
    bc.box((0.078, 0.0163, 0.0135), (0.0150, 0.0030, 0.0085), "steel", 0.0010, w=0.95)
    bc.box((0.080, 0.0163, 0.0062), (0.0100, 0.0032, 0.0070), "steel", 0.0010, w=1.0)
    bc.screw("L", (0.078, 0.0108), 0.0014, "pin")
    for i in range(3):
        bc.seam("L", [(0.0725, 0.0128 + i * 0.0018), (0.0835, 0.0128 + i * 0.0018)], 0.0010)
    # ---- dipcik (SOPMOD): tup kilifi + iki yan pil tupu + govde
    st = Part("Stock", (-0.200, 0, zt))
    st.lathe((-0.150, 0, zt), (-1, 0, 0), [(0, 0.0180), (0.002, 0.0195), (0.155, 0.0195)], "poly", 14, 0.5)
    for s in (1, -1):
        st.lathe((-0.168, s * 0.0195, zt + 0.003), (-1, 0, 0), [(0, 0.0065), (0.004, 0.0105), (0.134, 0.0105), (0.137, 0.0085)], "poly", 12, 0.6)
    st.slab([(-0.160, 0.058), (-0.303, 0.060), (-0.306, -0.062), (-0.296, -0.069), (-0.282, -0.062), (-0.236, -0.002), (-0.222, 0.0115), (-0.160, 0.018)], 0.0310, "poly", 0.0050, 2, 0.5,
            cuts=[("box", (-0.289, 0, -0.040), (0.0065, 0.06, 0.024))])
    st.slab([(-0.303, 0.0625), (-0.3115, 0.0600), (-0.315, 0.040), (-0.315, -0.050), (-0.309, -0.0700), (-0.302, -0.0700)], 0.0360, "rubber", 0.0036, 2, 0.6)
    st.slab([(-0.170, 0.018), (-0.214, 0.018), (-0.216, 0.0065), (-0.200, 0.0080), (-0.178, 0.0125)], 0.0140, "poly", 0.0018, w=0.8)
    for s in "LR":
        st.seam(s, [(-0.3025, -0.060), (-0.3025, 0.056)], 0.0012)
        st.screw(s, (-0.196, 0.0125), 0.0020, "pin")
        st.screw(s, (-0.276, 0.0130), 0.0034, "slot")
        for i in range(4):
            st.seam(s, [(-0.236 - i * 0.012, 0.018), (-0.246 - i * 0.012, 0.004 - i * 0.013)], 0.0014, 0.7)
        st.seam(s, [(-0.292, 0.031), (-0.292, 0.056)], 0.0010)
        st.seam(s, [(-0.176, 0.034), (-0.176, 0.054)], 0.0010)
    for i in range(9):
        st.seam("K", [(-0.0145, -0.056 + i * 0.0130), (0.0145, -0.056 + i * 0.0130)], 0.0022)
    st.text("L", (-0.232, 0.0435), "1 2 3 4 5 6", 0.0040, (0.3, 0, 0))
    # ---- sarjor: 30'luk, 13 derece kavis; ustte iki fisek
    mag = Part("Magazine", (0.093, 0, 0.018))
    mag.slab([(0.0625, 0.0175), (0.1225, 0.0175), (0.1230, -0.020), (0.1255, -0.050), (0.1310, -0.082), (0.1390, -0.115), (0.1490, -0.146), (0.1545, -0.1605),
              (0.0960, -0.1750), (0.0885, -0.150), (0.0790, -0.118), (0.0710, -0.085), (0.0655, -0.052), (0.0630, -0.020)], 0.0225, "fde", 0.0022, w=0.55)
    mag.slab([(0.0925, -0.1665), (0.1555, -0.1510), (0.1600, -0.1645), (0.1580, -0.1690), (0.0980, -0.1835), (0.0945, -0.1800)], 0.0265, "fde", 0.0020, w=0.75)
    mag.box((0.066, 0, 0.0195), (0.007, 0.018, 0.006), "fde", 0.001)
    for y, z in ((0.0045, 0.0205), (-0.0050, 0.0150)):
        cartridge(mag, (0.0655, y, z), 0.0445, 0.0555, 0.0048, 0.0029, 0.0345, 8, 0.0385)
    cur = [(0.0930, -0.036), (0.0965, -0.066), (0.1030, -0.098), (0.1120, -0.130), (0.1210, -0.156)]
    for s in "LR":
        for k in (-0.0205, 0.0, 0.0205):
            mag.seam(s, [(x + k, z - k * 0.22) for x, z in cur], 0.0034, 0.9, True)
        mag.seam(s, [(0.0940, -0.1655), (0.1545, -0.1505)], 0.0011)
        for n, (x, z) in zip(("10", "20", "30"), ((0.1070, -0.071), (0.1130, -0.101), (0.1235, -0.133))):
            mag.text(s, (x, z), n, 0.0050, (0.05, 0.75, 0))
    mag.text("L", (0.0835, -0.052), "5.56", 0.0036, (0.05, 0.7, 0))
    mag.screw("B", (0.128, 0), 0.0030, "pin", steel=0)
    # ---- ekler
    mz = Part("Att_Muzzle", (0.479, 0, zb))
    mz.lathe((0.477, 0, zb), (1, 0, 0), [(0, 0.0095), (0.001, 0.0108), (0.008, 0.0108), (0.009, 0.0100), (0.011, 0.0100), (0.012, 0.0111), (0.0445, 0.0111), (0.0460, 0.0100),
                                         (0.0460, 0.0068), (0.016, 0.0068)], "steel", 16, 0.75,
             cuts=[("box", (0.507, 0, zb), (0.021, 0.03, 0.0030)), ("box", (0.507, 0, zb + 0.008), (0.021, 0.0030, 0.02)),
                   ("box", (0.507, 0.0085, zb + 0.0085), (0.021, 0.0062, 0.0062))])
    mz.seam("R", [(0.4835, zb - 0.005), (0.4835, zb + 0.005)], 0.0010)
    sd = Part("Att_Side", (0.34, 0, 0.072))
    x0, x1 = 0.292, 0.388
    sd.box((0.340, 0, 0.0715), (0.050, 0.0262, 0.0085), "anod", 0.0014)
    sd.slab([(x0, 0.075), (x0, 0.090), (x0 + 0.006, 0.0955), (x0 + 0.030, 0.0975), (x1 - 0.004, 0.0975), (x1, 0.094), (x1, 0.075)], 0.0540, "fde", 0.0024, 1, 0.65)
    sd.cyl((x1 - 0.002, 0.0165, 0.0862), (x1 + 0.0065, 0.0165, 0.0862), 0.0082, "anod", 14, 0.001, 0.6, cuts=[("cyl", (x1 + 0.003, 0.0165, 0.0862), (x1 + 0.01, 0.0165, 0.0862), 0.0062, 14)])
    sd.cyl((x1 - 0.002, -0.0145, 0.0862), (x1 + 0.0065, -0.0145, 0.0862), 0.0100, "anod", 14, 0.001, 0.6, cuts=[("cyl", (x1 + 0.003, -0.0145, 0.0862), (x1 + 0.01, -0.0145, 0.0862), 0.0080, 14)])
    sd.lathe((x1 + 0.0032, 0.0165, 0.0862), (1, 0, 0), [(0, 0.0063), (0.0008, 0.003), (0.001, 0)], "glass", 14, 0)
    sd.lathe((x1 + 0.0032, -0.0145, 0.0862), (1, 0, 0), [(0, 0.0081), (0.0010, 0.004), (0.0012, 0)], "glass", 14, 0)
    sd.box((0.318, 0.010, 0.0985), (0.013, 0.010, 0.0035), "rubber", 0.0012, w=0.8)
    sd.cyl((0.350, -0.012, 0.096), (0.350, -0.012, 0.1015), 0.0062, "poly", 12, 0.001, 0.8)
    sd.cyl((0.334, -0.026, 0.0730), (0.334, -0.0335, 0.0730), 0.0062, "anod", 12, 0.0012, 0.8)
    for s in "LR":
        sd.seam(s, [(x0 + 0.002, 0.0830), (x1 - 0.002, 0.0830)], 0.0010)
        for x in (x0 + 0.008, x1 - 0.008):
            sd.screw(s, (x, 0.0785), 0.0020, "hex")
    for x, y in ((x1 - 0.008, 0.022), (x1 - 0.008, -0.022), (x0 + 0.034, -0.022)):
        sd.screw("T", (x, y), 0.0020, "hex")
    sd.poly("T", [(0.355, 0.004), (0.378, 0.004), (0.378, 0.021), (0.355, 0.021)], (0, 0.15, 0), (0, 0.75, 0))
    sd.text("L", (0.340, 0.0895), "IR AIM MOD 7", 0.0042, (0.1, 0.75, 0))
    sd.text("T", (0.350, -0.021), "OFF AIM HI", 0.0032, (0.1, 0.8, 0), dist=0.02)
    parts = [bolt, cover, ch, trig, sel, bc, st, mag, red_dot(0.030, 0.068), mz, vgrip(0.300, zb - 0.026), sd]
    pts = {
        "gripR": (-0.03, 0, -0.045), "gripL": (0.294, 0, -0.06), "gripLAim": (0.13, 0, -0.03),
        "muzzle": (0.524, 0, zb), "butt": (-0.296, 0, 0.012),
        "railRear": (0.12, 0, -0.032), "railFront": (0.4, 0, -0.032),
        "magGrip": (0.115, 0.012, -0.09), "magPull": (0.0, 0, -0.06),
        "boltCatch": (0.082, 0.017, 0.006), "charge": (-0.092, 0, 0.06), "chargeRear": (-0.172, 0, 0.06),
        "Slot_Optic": (0.03, 0, 0.068), "Slot_Muzzle": (0.479, 0, zb), "Slot_Underbarrel": (0.3, 0, zb - 0.026),
        "Slot_Side": (0.34, 0, zb + 0.03), "Slot_Magazine": (0.093, 0, 0.018), "ejection": (0.052, -0.018, 0.043),
    }
    motion = [
        ("Bolt", "slide", (-1, 0, 0), 0.066, "atis basina geri-ileri; kapak acikken gorunur"),
        ("ChargingHandle", "slide", (-1, 0, 0), 0.080, "geri cek-birak"),
        ("DustCover", "rotate", (1, 0, 0), 165, "kapali modellendi; ilk atista asagi acilir"),
        ("Trigger", "rotate", (0, 1, 0), 14, "tetik geri"),
        ("Selector", "rotate", (0, -1, 0), 90, "0 SAFE, 90 SEMI, 180 AUTO"),
        ("BoltCatch", "rotate", (1, 0, 0), 8, "ust pedal iceri"),
        ("Stock", "slide", (1, 0, 0), 0.082, "acik modellendi; ileri = kapali (756 mm)"),
    ]
    return B, parts, pts, motion


# ---------------------------------------------------------------- UMP45
def ump45():
    zb = 0.042
    B = Part("SM_Weapon_Engineer")
    # ---- ust govde (polimer) + celik tasiyici; pencere ve kurma yarigi
    B.xprism([(-0.0195, 0.012), (-0.0225, 0.018), (-0.0225, 0.062), (-0.0165, 0.0725), (0.0165, 0.0725), (0.0225, 0.062), (0.0225, 0.018), (0.0195, 0.012)], -0.100, 0.252, "poly", 0.0022, w=0.5,
             cuts=[("box", (0.0730, -0.014, 0.0515), (0.058, 0.030, 0.0215)), ("box", (0.166, 0.0225, 0.060), (0.098, 0.014, 0.0078)),
                   ("box", (0.262, 0, 0.066), (0.05, 0.06, 0.024), -38)])
    B.box((-0.1015, 0, 0.0420), (0.007, 0.0465, 0.0580), "steel", 0.0016, w=0.6)                      # arka plaka
    B.rail(-0.080, 0.215, 0.0720, "anod")
    # ---- alt grup: tetik govdesi, sarjor yuvasi, el kundagi
    B.slab([(-0.100, 0.0150), (0.050, 0.0150), (0.050, -0.0055), (0.020, -0.0050), (-0.020, -0.0010), (-0.060, 0.0010), (-0.100, 0.0070)], 0.0400, "poly", 0.0030)
    B.slab([(0.0390, 0.0150), (0.1060, 0.0150), (0.1060, -0.0400), (0.1080, -0.0460), (0.0365, -0.0460), (0.0395, -0.0390)], 0.0405, "poly", 0.0026, w=0.65,
           cuts=[("box", (0.0725, 0, -0.020), (0.0545, 0.0312, 0.062))])
    B.xprism([(-0.0170, -0.0180), (-0.0215, -0.0110), (-0.0225, 0.0130), (0.0225, 0.0130), (0.0215, -0.0110), (0.0170, -0.0180)], 0.104, 0.250, "poly", 0.0026, w=0.55)
    B.rail(0.128, 0.243, -0.0178, "poly", "B")
    for i in range(6):                                                                               # kundak kaymaz kaburgalari
        for s in (1, -1):
            B.box((0.120 + i * 0.0215, s * 0.0222, 0.0005), (0.0100, 0.0030, 0.0170), "grip", 0.0010, w=0.7)
    B.strip([(0.0405, -0.0360), (0.0320, -0.0440), (0.0080, -0.0455), (-0.0030, -0.0380)], 0.0045, 0.0170, "poly", 0.0012, 0.6)
    B.slab([(0.0175, 0.002), (0.0140, -0.014), (0.0080, -0.024), (0.0030, -0.046), (-0.0030, -0.070), (-0.0100, -0.098), (-0.0160, -0.1050), (-0.0360, -0.1040), (-0.0465, -0.0950),
            (-0.0400, -0.068), (-0.0350, -0.040), (-0.0360, -0.016), (-0.0480, -0.002), (-0.0480, 0.004)], 0.0320, "grip", 0.0072, 2, 0.45)
    B.slab([(0.0355, -0.0040), (0.0400, -0.0040), (0.0395, -0.0300), (0.0350, -0.0350), (0.0335, -0.0310)], 0.0150, "poly", 0.0011, w=0.9)      # sarjor birakma dili
    # ---- namlu + on nisangah halkasi + arka gez
    B.lathe((0.225, 0, zb), (1, 0, 0), [(0, 0.0150), (0.028, 0.0150), (0.030, 0.0122), (0.045, 0.0122), (0.0465, 0.0108), (0.080, 0.0108)], "steel", 16, 0.55)
    B.box((0.231, 0, 0.0755), (0.020, 0.0180, 0.0080), "steel", 0.0014)
    B.lathe((0.2270, 0, 0.0920), (1, 0, 0), [(0, 0.0095), (0, 0.0112), (0.0008, 0.0120), (0.0082, 0.0120), (0.0090, 0.0112), (0.0090, 0.0095), (0, 0.0095)], "steel", 16, 0.75)
    B.cyl((0.2315, 0, 0.0780), (0.2315, 0, 0.0920), 0.0014, "steel", 6, 0, 0.8, r1=0.001)
    B.box((-0.0870, 0, 0.0765), (0.0220, 0.0240, 0.0080), "steel", 0.0014)
    B.slab([(-0.0930, 0.0790), (-0.0800, 0.0790), (-0.0830, 0.0965), (-0.0900, 0.0965)], 0.0170, "steel", 0.0016, w=0.8, cuts=[("box", (-0.0865, 0, 0.0935), (0.03, 0.0052, 0.012))])
    B.cyl((-0.0865, -0.0085, 0.0840), (-0.0865, -0.0135, 0.0840), 0.0048, "steel", 10, 0.0008, 0.8)
    # ---- yuzer ayrintilar
    for s in "LR":
        B.seam(s, [(-0.097, 0.0145), (0.249, 0.0145)], 0.0013)
        B.seam(s, [(0.1135, 0.0120), (0.1135, -0.0140)], 0.0011)
        B.seam(s, [(-0.092, 0.0655), (0.225, 0.0655)], 0.0009, 0.5)
        B.seam(s, [(-0.092, 0.0240), (0.0300, 0.0240)], 0.0022, 0.6, True)
        B.seam(s, [(0.120, 0.0240), (0.238, 0.0240)], 0.0022, 0.6, True)
        for x, z, k in ((-0.0840, 0.0095, "pin"), (0.0290, 0.0045, "pin"), (0.0085, 0.0070, "pin"), (0.1095, 0.0045, "slot"), (0.2420, 0.0040, "hex"), (-0.0880, 0.0420, "hex")):
            B.screw(s, (x, z), 0.0034 if k != "pin" else 0.0028, k)
        B.seam(s, [(0.042, -0.0400), (0.104, -0.0400)], 0.0010, 0.6)
        for i in range(3):
            B.seam(s, [(-0.007 - i * 0.0070, -0.040 - i * 0.022), (-0.034 - i * 0.004, -0.043 - i * 0.022)], 0.0012, 0.5)
    B.seam("R", [(0.0410, 0.0385), (0.1050, 0.0385), (0.1050, 0.0645)], 0.0009, 0.6)
    B.text("L", (0.0530, 0.0555), "U-45 SMG", 0.0060, (0.6, 0, 0))
    B.text("L", (0.0530, 0.0465), "CAL .45 AUTO", 0.0044)
    B.text("L", (0.0530, 0.0385), "SER HD 45-0862", 0.0044, (0.6, 0, 0))
    B.text("L", (0.0530, 0.0310), "EAST GATE WORKS", 0.0036)
    B.text("R", (-0.0350, 0.0480), "HD 45-0862", 0.0044)
    B.text("R", (-0.0350, 0.0400), "PROOF 26", 0.0040)
    B.text("L", (0.0070, 0.0190), "SAFE", 0.0042, (0.95, 0, 0))
    B.text("L", (-0.0205, 0.0310), "SEMI", 0.0042, (0.95, 0, 0))
    B.text("L", (-0.0420, 0.0190), "AUTO", 0.0042, (0, 0, 1))
    # ---- hareketli parcalar
    bolt = Part("Bolt", (0.073, 0, 0.0515))
    bolt.box((0.073, -0.0060, 0.0515), (0.054, 0.0240, 0.0190), "bare", 0.0014, w=0.5)
    bolt.box((0.090, -0.0180, 0.0500), (0.017, 0.0020, 0.0060), "steel", 0.0006, w=0.8)
    for i in range(6):
        bolt.seam("R", [(0.050 + i * 0.0034, 0.0440), (0.050 + i * 0.0034, 0.0590)], 0.0015)
    bolt.screw("R", (0.0885, 0.0565), 0.0014, "pin")
    ch = Part("ChargingHandle", (0.200, 0.0200, 0.0600))
    ch.cyl((0.200, 0.0160, 0.060), (0.200, 0.0400, 0.060), 0.0035, "steel", 8, 0, 0.6)
    ch.lathe((0.200, 0.0290, 0.060), (0, 1, 0), [(0, 0.0045), (0.001, 0.0058), (0.012, 0.0062), (0.016, 0.0080), (0.0205, 0.0080), (0.0225, 0.0062)], "poly", 12, 0.95)
    ch.box((0.200, 0.0185, 0.060), (0.016, 0.0040, 0.0070), "steel", 0.0008, w=0.7)
    ch.screw("L", (0.200, 0.060), 0.0030, "slot")
    trig = Part("Trigger", (0.0230, 0, 0.0040))
    trig.slab([(0.0170, 0.002), (0.0280, 0.002), (0.0265, -0.010), (0.0265, -0.018), (0.0300, -0.0290), (0.0275, -0.0305), (0.0225, -0.0205), (0.0205, -0.010)], 0.0085, "steel", 0.0013, w=0.95)
    sel = selector("Selector", (-0.0205, 0.0200, 0.0165), "poly", 0.019)
    # ---- yana katlanir dipcik (mentese sag arkada)
    st = Part("Stock", (-0.108, -0.0190, 0.030))
    st.cyl((-0.108, -0.0190, 0.0040), (-0.108, -0.0190, 0.0600), 0.0062, "steel", 12, 0.001, 0.6)
    st.box((-0.1140, 0, 0.0320), (0.0140, 0.0420, 0.0480), "poly", 0.0034, 1, 0.55)
    st.slab([(-0.112, 0.0560), (-0.334, 0.0590), (-0.334, 0.0400), (-0.300, 0.0385), (-0.150, 0.0360), (-0.112, 0.0300)], 0.0250, "poly", 0.0050, 2, 0.6)
    st.slab([(-0.113, 0.0200), (-0.113, 0.0060), (-0.150, -0.0060), (-0.300, -0.0560), (-0.334, -0.0600), (-0.334, -0.0420), (-0.302, -0.0400), (-0.150, 0.0100)], 0.0210, "poly", 0.0042, 2, 0.6)
    st.slab([(-0.322, 0.0660), (-0.336, 0.0660), (-0.336, -0.0700), (-0.322, -0.0700), (-0.318, -0.0500), (-0.318, 0.0460)], 0.0340, "poly", 0.0030, w=0.6)
    st.slab([(-0.334, 0.0690), (-0.345, 0.0660), (-0.350, 0.0480), (-0.350, -0.0540), (-0.345, -0.0720), (-0.334, -0.0740)], 0.0380, "rubber", 0.0038, 2, 0.6)
    st.box((-0.1120, 0.0205, 0.0320), (0.0110, 0.0060, 0.0150), "steel", 0.0014, w=0.95)             # kilit dugmesi
    for s in "LR":
        st.seam(s, [(-0.3350, -0.0680), (-0.3350, 0.0640)], 0.0012)
        st.seam(s, [(-0.150, 0.0470), (-0.300, 0.0490)], 0.0040, 0.8)
        st.screw(s, (-0.3265, 0.0500), 0.0030, "hex")
        st.screw(s, (-0.3265, -0.0520), 0.0030, "hex")
        st.screw(s, (-0.128, 0.0440), 0.0030, "slot")
        st.screw(s, (-0.126, 0.0100), 0.0026, "slot")
    for i in range(10):
        st.seam("K", [(-0.0155, -0.0580 + i * 0.0128), (0.0155, -0.0580 + i * 0.0128)], 0.0022)
    # ---- sarjor
    mag = Part("Magazine", (0.072, 0, -0.008))
    mag.slab([(0.0470, 0.0080), (0.0975, 0.0080), (0.0990, -0.060), (0.1030, -0.1720), (0.0540, -0.1800), (0.0500, -0.100), (0.0480, -0.040)], 0.0290, "poly", 0.0030, w=0.55)
    mag.slab([(0.0500, -0.1740), (0.1045, -0.1655), (0.1070, -0.1800), (0.1050, -0.1850), (0.0530, -0.1930), (0.0505, -0.1890)], 0.0335, "poly", 0.0024, w=0.75)
    for y, z in ((0.0050, 0.0100), (-0.0055, 0.0040)):
        cartridge(mag, (0.0545, y, z), 0.0228, 0.0322, 0.0060, 0.0057, 0.020, 8)
    for s in "LR":
        for i in range(5):
            mag.slot(s, (0.0765 + i * 0.0010, -0.066 - i * 0.0200), 0.0125, 0.0044, 1.0, dark=0.3, along=False)
            mag.text(s, (0.0885 + i * 0.0010, -0.066 - i * 0.0200), str(5 + i * 5), 0.0046, (0.7, 0, 0))
        mag.seam(s, [(0.0560, -0.055), (0.0605, -0.168)], 0.0030, 0.9, True)
        mag.seam(s, [(0.0520, -0.1745), (0.1025, -0.1665)], 0.0011)
    mag.text("L", (0.0760, -0.182), ".45 X 25", 0.0044, (0.5, 0, 0))
    # ---- ekler
    mz = Part("Att_Muzzle", (0.302, 0, zb))
    mz.lathe((0.300, 0, zb), (1, 0, 0), [(0, 0.0122), (0.0012, 0.0136), (0.010, 0.0136), (0.0115, 0.0122), (0.0145, 0.0122), (0.016, 0.0136), (0.0368, 0.0136), (0.0385, 0.0120),
                                         (0.0385, 0.0062), (0.022, 0.0062)], "steel", 16, 0.7, cuts=[("box", (0.326, 0, zb), (0.0105, 0.04, 0.0036))])
    for a in range(0, 360, 45):
        mz.seam(a, [(0.3025, 0), (0.3095, 0)], 0.0016, c=(0, 0, zb))
    sd = Part("Att_Side", (0.190, -0.022, -0.008))
    y, z = -0.0400, -0.0065
    sd.box((0.180, -0.0275, z), (0.036, 0.0120, 0.0200), "anod", 0.0016)
    sd.lathe((0.128, y, z), (1, 0, 0), [(0, 0.0085), (0.0015, 0.0100), (0.011, 0.0100), (0.0125, 0.0115), (0.060, 0.0115), (0.068, 0.0145), (0.092, 0.0145), (0.0935, 0.0135), (0.0935, 0.0118), (0.084, 0.0112)], "anod", 16, 0.6)
    sd.lathe((0.2120, y, z), (1, 0, 0), [(0, 0.0113), (0.0008, 0.006), (0.0012, 0)], "glass", 16, 0)
    sd.lathe((0.1285, y, z), (-1, 0, 0), [(0, 0.0070), (0.003, 0.0070), (0.004, 0.0055)], "rubber", 12, 0.7)
    for i in range(4):
        sd.seam("R", [(0.1445 + i * 0.004, z - 0.009), (0.1445 + i * 0.004, z + 0.009)], 0.0013)
        sd.seam("T", [(0.1445 + i * 0.004, y - 0.009), (0.1445 + i * 0.004, y + 0.009)], 0.0013)
        sd.seam("B", [(0.1445 + i * 0.004, y - 0.009), (0.1445 + i * 0.004, y + 0.009)], 0.0013)
    sd.screw("T", (0.180, -0.0275), 0.0026, "hex")
    sd.text("R", (0.176, z), "600 LM", 0.0044, (0.6, 0, 0))
    parts = [bolt, ch, trig, sel, st, mag, red_dot(0.0, 0.080, 0.066, 0.0165, 0.032), mz, vgrip(0.185, -0.026, 0.075), sd]
    pts = {
        "gripR": (-0.03, 0, -0.045), "gripL": (0.18, 0, -0.07), "gripLAim": (0.13, 0, -0.04),
        "muzzle": (0.339, 0, zb), "butt": (-0.34, 0, 0.0),
        "railRear": (0.13, 0, -0.04), "railFront": (0.21, 0, -0.04),
        "magGrip": (0.077, 0.015, -0.1), "magPull": (0.0, 0, -0.06),
        "charge": (0.2, 0.05, 0.06), "chargeBack": (0.13, 0.05, 0.06),
        "Slot_Optic": (0.0, 0, 0.08), "Slot_Muzzle": (0.302, 0, zb), "Slot_Underbarrel": (0.185, 0, -0.026),
        "Slot_Side": (0.19, -0.022, -0.008), "Slot_Magazine": (0.072, 0, -0.008), "ejection": (0.073, -0.022, 0.0515),
    }
    motion = [
        ("Bolt", "slide", (-1, 0, 0), 0.056, "atis basina geri-ileri"),
        ("ChargingHandle", "slide", (-1, 0, 0), 0.070, "charge -> chargeBack"),
        ("Trigger", "rotate", (0, 1, 0), 14, "tetik geri"),
        ("Selector", "rotate", (0, -1, 0), 90, "0 SAFE, 90 SEMI, 180 AUTO"),
        ("Stock", "rotate", (0, 0, 1), 175, "acik modellendi; saga katlanir (450 mm)"),
    ]
    return B, parts, pts, motion


# ---------------------------------------------------------------- M249
PITCH = 0.0116   # serit adimi


def linked_round(p, x, y, z, ang):
    """Fisek + mayon halkasi; ang: seridin o noktadaki yonu (derece, y-z duzlemi)."""
    cartridge(p, (x, y, z), 0.0445, 0.0565, 0.0047, 0.0029, 0.0345, 8, 0.0385)
    p.lathe((x + 0.0125, y, z), (1, 0, 0), [(0, 0.0052), (0.0125, 0.0052)], "steel", 8, 0.6)
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    p.box((x + 0.0225, y + c * PITCH / 2, z + s * PITCH / 2), (0.0060, 0.0085, 0.0070), "steel", 0, rx=ang, w=0.6)


def m249():
    zb = 0.05
    B = Part("SM_Weapon_HeavyGunner")
    # ---- sac govde: kovan penceresi + kurma yarigi (sag), kapak alti besleme yuvasi
    B.xprism([(-0.0310, -0.0130), (-0.0345, -0.0095), (-0.0345, 0.0750), (0.0345, 0.0750), (0.0345, -0.0095), (0.0310, -0.0130)], -0.095, 0.236, "steel", 0.0014, w=0.55,
             cuts=[("box", (0.068, -0.030, 0.0465), (0.074, 0.030, 0.0200)), ("box", (0.055, -0.0345, 0.0200), (0.140, 0.010, 0.0085)),
                   ("box", (0.0785, 0.010, 0.0750), (0.066, 0.060, 0.0040))])
    B.prism([(0.040, 0.0745), (0.117, 0.0745), (0.117, 0.0705), (0.112, 0.0480), (0.045, 0.0480), (0.040, 0.0705)], 0.0335, 0.0400, "steel", 0.0012, w=0.6)           # besleme agzi
    B.box((0.0785, 0, 0.0720), (0.0660, 0.0660, 0.0030), "bare", 0.0006, w=0.6)                                                                   # besleme tablasi
    B.box((0.0700, 0.0380, -0.0125), (0.0950, 0.0130, 0.0060), "steel", 0.0012, w=0.7)                                                            # kutu askisi
    B.box((0.2300, 0, 0.0300), (0.0170, 0.0600, 0.0700), "steel", 0.0024, w=0.5)                                                                  # on kovan
    # ---- tetik grubu
    B.slab([(-0.0780, -0.0110), (0.0680, -0.0110), (0.0660, -0.0250), (0.0560, -0.0320), (0.0200, -0.0330), (-0.0200, -0.0310), (-0.0640, -0.0310), (-0.0760, -0.0220)], 0.0400, "poly", 0.0034, 1, 0.5)
    B.strip([(0.0480, -0.0310), (0.0440, -0.0560), (0.0350, -0.0625), (0.0000, -0.0635), (-0.0120, -0.0560)], 0.0042, 0.0160, "poly", 0.0011, 0.6)
    B.slab([(0.0020, -0.0280), (-0.0050, -0.0440), (-0.0100, -0.0620), (-0.0170, -0.0880), (-0.0260, -0.1210), (-0.0320, -0.1290), (-0.0520, -0.1290), (-0.0640, -0.1190),
            (-0.0570, -0.0900), (-0.0520, -0.0620), (-0.0540, -0.0440), (-0.0660, -0.0300), (-0.0660, -0.0260)], 0.0330, "grip", 0.0074, 2, 0.45)
    # ---- el kundagi, isi kalkani, namlu, gaz tupu
    B.xprism([(-0.0170, -0.0240), (-0.0240, -0.0150), (-0.0265, 0.0050), (-0.0265, 0.0360), (0.0265, 0.0360), (0.0265, 0.0050), (0.0240, -0.0150), (0.0170, -0.0240)], 0.2380, 0.4020, "poly", 0.0030, w=0.5)
    for i in range(7):
        B.box((0.2580 + i * 0.0210, 0, -0.0235), (0.0100, 0.0300, 0.0044), "grip", 0.0014, w=0.7)
    arc = [(0.0215 * math.cos(math.radians(a)), zb + 0.0215 * math.sin(math.radians(a))) for a in (-25, 10, 40, 70, 90, 110, 140, 170, 205)]
    inn = [(0.0198 * math.cos(math.radians(a)), zb + 0.0198 * math.sin(math.radians(a))) for a in (205, 170, 140, 110, 90, 70, 40, 10, -25)]
    B.xprism(arc + inn, 0.2420, 0.4180, "steel", 0, w=0.6)
    B.lathe((0.215, 0, zb), (1, 0, 0), [(0, 0.0140), (0.040, 0.0140), (0.045, 0.0115), (0.235, 0.0115), (0.240, 0.0125), (0.268, 0.0125), (0.270, 0.0100), (0.420, 0.0092)], "steel", 14, 0.5)
    B.lathe((0.390, 0, 0.0200), (1, 0, 0), [(0, 0.0100), (0.012, 0.0100), (0.013, 0.0085), (0.080, 0.0085), (0.081, 0.0100), (0.118, 0.0100), (0.120, 0.0080), (0.126, 0.0080), (0.127, 0.0100), (0.134, 0.0100), (0.1355, 0.0088)], "steel", 14, 0.55)
    B.slab([(0.4550, 0.0080), (0.4850, 0.0080), (0.4870, 0.0300), (0.4860, 0.0600), (0.4800, 0.0640), (0.4600, 0.0640), (0.4530, 0.0580), (0.4530, 0.0140)], 0.0280, "steel", 0.0026, w=0.55)  # gaz blogu
    for s in (1, -1):                                                                                                                             # arpacik kulaklari
        B.prism([(0.4600, 0.0620), (0.4810, 0.0620), (0.4760, 0.0900), (0.4720, 0.0985), (0.4670, 0.0985), (0.4650, 0.0880)], s * 0.0085 - 0.0014, s * 0.0085 + 0.0014, "steel", 0.0006, w=0.75)
    B.cyl((0.4710, 0, 0.0620), (0.4710, 0, 0.0970), 0.0016, "steel", 6, 0, 0.8, r1=0.0011)
    # ---- ayrintilar
    for s in "LR":
        for x in (-0.082, -0.050, -0.018, 0.150, 0.180, 0.212):
            B.screw(s, (x, -0.0030), 0.0030, "rivet")
        for x in (-0.082, -0.050, 0.150, 0.180, 0.212):
            B.screw(s, (x, 0.0660), 0.0030, "rivet")
        B.seam(s, [(-0.090, 0.0085), (-0.030, 0.0085)], 0.0030, 0.8, True)
        B.seam(s, [(0.140, 0.0085), (0.222, 0.0085)], 0.0030, 0.8, True)
        B.seam(s, [(0.2210, -0.0100), (0.2210, 0.0640)], 0.0011)
        B.seam(s, [(-0.075, -0.0125), (0.066, -0.0125)], 0.0012)
        B.screw(s, (-0.0580, -0.0210), 0.0032, "slot")
        B.screw(s, (0.0560, -0.0200), 0.0032, "pin")
        B.screw(s, (-0.0860, 0.0440), 0.0040, "slot")
        B.seam(s, [(0.2400, 0.0140), (0.3990, 0.0140)], 0.0016, 0.8)
        B.screw(s, (0.2520, 0.0260), 0.0032, "pin")
        B.screw(s, (0.3900, 0.0260), 0.0028, "hex")
        B.screw(s, (0.4700, 0.0350), 0.0034, "pin")
        for i in range(3):
            B.seam(s, [(-0.022 - i * 0.0070, -0.062 - i * 0.022), (-0.052 - i * 0.004, -0.065 - i * 0.022)], 0.0012, 0.5)
    for a in (-52, 0, 52):
        for i in range(7):
            B.slot(a, (0.2600 + i * 0.0230, 0), 0.0135, 0.0058, 1.0, c=(0, 0, zb), dark=0.85, dist=0.06)
    B.text("L", (-0.0380, 0.0540), "L-249 LMG", 0.0062, (0.6, 0, 0))
    B.text("L", (-0.0380, 0.0445), "CAL 5.56 MM LINKED", 0.0044)
    B.text("L", (-0.0380, 0.0360), "SER HD 249-0316", 0.0048, (0.6, 0, 0))
    B.text("L", (-0.0380, 0.0280), "SOUTH TOWER ARSENAL", 0.0038)
    B.text("R", (-0.0480, 0.0500), "HD 249-0316", 0.0048)
    B.text("R", (-0.0480, 0.0410), "OPEN BOLT", 0.0042)
    B.text("L", (0.0160, -0.0215), "SAFE", 0.0044, (0.95, 0, 0))
    B.text("R", (0.0160, -0.0215), "FIRE", 0.0044, (0, 0, 1))
    B.text("R", (0.4700, 0.0520), "1  2", 0.0042, (0.6, 0, 0))
    # ---- hareketli parcalar
    bolt = Part("Bolt", (0.068, 0, 0.0465))
    bolt.box((0.068, -0.0170, 0.0465), (0.070, 0.0230, 0.0180), "bare", 0.0014, w=0.6)
    bolt.box((0.090, -0.0290, 0.0470), (0.020, 0.0024, 0.0070), "steel", 0.0008, w=0.8)
    bolt.seam("R", [(0.036, 0.0420), (0.074, 0.0420)], 0.0030, 1)
    bolt.screw("R", (0.0400, 0.0510), 0.0018, "pin")
    ch = Part("ChargingHandle", (0.110, -0.0345, 0.0200))
    ch.box((0.110, -0.0340, 0.0200), (0.026, 0.0060, 0.0075), "steel", 0.0010, w=0.7)
    ch.slab([(0.1000, 0.0150), (0.1210, 0.0150), (0.1210, 0.0250), (0.1040, 0.0250)], 0.0060, "steel", 0.0014, w=0.8, yc=-0.0385)
    ch.lathe((0.112, -0.0400, 0.0200), (0, -1, 0), [(0, 0.0048), (0.003, 0.0055), (0.016, 0.0068), (0.0185, 0.0058)], "poly", 12, 0.95)
    trig = Part("Trigger", (0.0090, 0, -0.0260))
    trig.slab([(0.0020, -0.0280), (0.0150, -0.0280), (0.0125, -0.0390), (0.0125, -0.0460), (0.0165, -0.0560), (0.0140, -0.0575), (0.0085, -0.0490), (0.0060, -0.0390)], 0.0085, "steel", 0.0013, w=0.95)
    sf = Part("Selector", (0.0330, 0, -0.0205))
    sf.cyl((0.0330, -0.0195, -0.0205), (0.0330, 0.0240, -0.0205), 0.0044, "steel", 12, 0.0008, 0.9)
    # ---- dipcik
    st = Part("Stock", (-0.095, 0, 0.030))
    st.slab([(-0.0930, 0.0690), (-0.1450, 0.0690), (-0.1900, 0.0640), (-0.3480, 0.0580), (-0.3500, -0.0620), (-0.3420, -0.0740), (-0.3250, -0.0760), (-0.2900, -0.0600), (-0.2300, -0.0290), (-0.1500, -0.0160), (-0.0930, -0.0110)],
            0.0440, "poly", 0.0078, 2, 0.5, cuts=[("box", (-0.3260, 0, -0.0480), (0.0070, 0.08, 0.0230))])
    st.slab([(-0.3470, 0.0605), (-0.3560, 0.0580), (-0.3600, 0.0420), (-0.3600, -0.0560), (-0.3550, -0.0740), (-0.3470, -0.0760)], 0.0460, "rubber", 0.0042, 2, 0.6)
    st.box((-0.0980, 0, 0.0290), (0.0100, 0.0600, 0.0760), "steel", 0.0026, w=0.6)
    st.strip([(-0.2700, 0.0610), (-0.3480, 0.0597), (-0.3600, 0.0560)], 0.0030, 0.0300, "steel", 0.0008, 0.8)                                      # omuz destegi
    for s in "LR":
        st.seam(s, [(-0.1700, 0.0400), (-0.3300, 0.0350), (-0.3300, -0.0250), (-0.2500, -0.0120), (-0.1700, 0.0020), (-0.1700, 0.0400)], 0.0016, 0.8)
        st.seam(s, [(-0.3480, -0.0700), (-0.3480, 0.0560)], 0.0012)
        for x, z in ((-0.1200, 0.0550), (-0.1200, 0.0020), (-0.3350, 0.0480)):
            st.screw(s, (x, z), 0.0036, "slot", ang=x * 900)
        for i in range(5):
            st.seam(s, [(-0.1950 - i * 0.0240, 0.0280), (-0.2060 - i * 0.0240, 0.0000 - i * 0.003)], 0.0024, 0.6, True)
    for i in range(9):
        st.seam("K", [(-0.0190, -0.0590 + i * 0.0130), (0.0190, -0.0590 + i * 0.0130)], 0.0024)
    # ---- besleme kapagi (mentese arkada; ust ray + arka gez + mandal)
    cov = Part("FeedCover", (-0.072, 0, 0.075))
    cov.xprism([(-0.0330, 0.0755), (-0.0340, 0.0850), (-0.0270, 0.0910), (0.0270, 0.0910), (0.0340, 0.0850), (0.0330, 0.0755)], -0.0780, 0.1560, "steel", 0.0020, w=0.45,
               cuts=[("box", (0.0785, 0.010, 0.0780), (0.0660, 0.070, 0.0210))])
    cov.slab([(0.1500, 0.0755), (0.1500, 0.0905), (0.1640, 0.0850), (0.1720, 0.0755)], 0.0600, "steel", 0.0022, w=0.7)
    cov.box((0.0785, -0.0060, 0.0880), (0.0580, 0.0120, 0.0030), "bare", 0.0005)                                                                  # besleme pabucu (alt)
    cov.rail(-0.0300, 0.1310, 0.0900, "anod")
    cov.cyl((-0.0740, -0.0355, 0.0800), (-0.0740, 0.0355, 0.0800), 0.0050, "steel", 12, 0.001, 0.7)
    cov.box((-0.0800, 0.0300, 0.0880), (0.0120, 0.0120, 0.0100), "steel", 0.0016, w=1.0)
    cov.box((-0.0800, -0.0300, 0.0880), (0.0120, 0.0120, 0.0100), "steel", 0.0016, w=1.0)
    cov.box((-0.0500, 0, 0.0935), (0.0300, 0.0320, 0.0070), "steel", 0.0014)                                                                      # gez
    for s in (1, -1):
        cov.prism([(-0.0600, 0.0950), (-0.0420, 0.0950), (-0.0460, 0.1130), (-0.0560, 0.1130)], s * 0.0125 - 0.0016, s * 0.0125 + 0.0016, "steel", 0.0008, w=0.8)
    cov.slab([(-0.0530, 0.0960), (-0.0500, 0.0960), (-0.0500, 0.1140), (-0.0530, 0.1140)], 0.0130, "steel", 0.0008, w=0.7, cuts=[("cyl", (-0.07, 0, 0.1080), (-0.03, 0, 0.1080), 0.0022, 8)])
    cov.cyl((-0.0510, -0.0135, 0.1020), (-0.0510, -0.0205, 0.1020), 0.0062, "steel", 12, 0.001, 0.9)
    for y in (0.0190, -0.0190):
        cov.seam("T", [(-0.0250, y), (0.1450, y)], 0.0034, 0.9, True)
    for s in "LR":
        cov.screw(s, (-0.0740, 0.0800), 0.0032, "slot")
        cov.screw(s, (0.1440, 0.0820), 0.0026, "rivet")
        cov.screw(s, (-0.0100, 0.0820), 0.0026, "rivet")
    cov.text("T", (0.1500, 0.0), "LIFT", 0.0034, (0.8, 0, 0))
    # ---- 200'luk cephane kutusu (sol alt) + serit
    bx = Part("AmmoBox", (0.07, 0.045, -0.015))
    bx.box((0.0700, 0.0460, -0.0800), (0.1300, 0.0780, 0.1220), "cordura", 0.0110, 2, 0.6)
    bx.box((0.0700, 0.0460, -0.0230), (0.1340, 0.0820, 0.0140), "poly", 0.0030, 1, 0.7, cuts=[("box", (0.0785, 0.0520, -0.0150), (0.0660, 0.0160, 0.0120))])
    for x in (0.0300, 0.1100):
        bx.box((x, 0.0862, -0.0790), (0.0190, 0.0034, 0.1000), "cordura", 0.0010, w=0.9)
        bx.box((x, 0.0885, -0.0520), (0.0240, 0.0050, 0.0150), "poly", 0.0014, w=0.8)
        bx.box((x, 0.0460, -0.1415), (0.0190, 0.0760, 0.0034), "cordura", 0.0010, w=0.9)
    bx.seam("L", [(0.0120, -0.1240), (0.1280, -0.1240)], 0.0014, 0.7)
    bx.seam("L", [(0.0120, -0.0420), (0.1280, -0.0420)], 0.0014, 0.7)
    bx.text("L", (0.0700, -0.0740), "200", 0.0120, (0.0, 0.85, 0), 0.1)
    bx.text("L", (0.0700, -0.0890), "CARTRIDGES", 0.0050, (0.0, 0.85, 0), 0.1)
    bx.text("L", (0.0700, -0.0980), "5.56 MM LINKED", 0.0046, (0.0, 0.85, 0), 0.1)
    bx.text("L", (0.0700, -0.1070), "LOT HD 26-12", 0.0046, (0.0, 0.85, 0), 0.1)
    for s in "FK":
        bx.seam(s, [(0.0150, -0.1300), (0.0150, -0.0360)], 0.0014, 0.7)
        bx.seam(s, [(0.0770, -0.1300), (0.0770, -0.0360)], 0.0014, 0.7)
    zt = 0.0790
    belt = Part("Belt", (0.0785, 0.0100, zt), "AmmoBox")
    for i in range(5):
        linked_round(belt, 0.0510, -0.0140 + i * PITCH, zt, 0 if i < 4 else -38)
    drop = Part("BeltDrop", (0.0785, 0.0480, 0.0300), "AmmoBox")
    for i in range(8):
        linked_round(drop, 0.0510, 0.0480 if i else 0.0440, 0.0695 - i * PITCH, -90 if i else -70)
    # ---- tasima kolu, iki ayak
    hd = Part("CarryHandle", (0.3300, 0, 0.0720))
    t = math.radians(40)
    dy, dz = -math.sin(t), math.cos(t)
    hd.box((0.3300, 0, 0.0735), (0.0300, 0.0200, 0.0070), "steel", 0.0014, w=0.6)
    hd.lathe((0.3300, 0, 0.0720), (-0.25, dy, dz), [(0, 0.0052), (0.0340, 0.0045)], "steel", 10, 0.6)
    e = Vector((0.3300, 0, 0.0720)) + Vector((-0.25, dy, dz)).normalized() * 0.0340
    hd.lathe(e + Vector((0.012, 0, 0)), (-1, 0, 0), [(0, 0.0060), (0.0015, 0.0078), (0.030, 0.0088), (0.060, 0.0084), (0.092, 0.0090), (0.100, 0.0078), (0.1015, 0.0060)], "grip", 12, 0.6)
    hd.screw("L", (0.3300, 0.0740), 0.0022, "hex", dist=0.05)
    bp = Part("Bipod", (0.4950, 0, 0.0200))
    bp.lathe((0.4850, 0, 0.0200), (1, 0, 0), [(0, 0.0125), (0.0015, 0.0138), (0.0180, 0.0138), (0.0195, 0.0125)], "steel", 14, 0.6)
    bp.box((0.4950, 0, 0.0055), (0.0160, 0.0540, 0.0090), "steel", 0.0018, w=0.7)
    bp.screw("B", (0.4950, 0), 0.0030, "slot")
    legs = []
    for s, n in ((1, "L"), (-1, "R")):
        g = Part("Bipod_" + n, (0.4950, s * 0.0275, 0.0050), "Bipod")
        y = s * 0.0290
        g.cyl((0.4950, s * 0.0215, 0.0050), (0.4950, s * 0.0335, 0.0050), 0.0062, "steel", 10, 0.001, 0.7)
        g.lathe((0.4950, y, 0.0050), (-1, 0, -0.045), [(0, 0.0055), (0.125, 0.0055), (0.126, 0.0066), (0.136, 0.0066), (0.137, 0.0043), (0.205, 0.0043)], "steel", 10, 0.7)
        g.box((0.2850, y, -0.0050), (0.0200, 0.0130, 0.0170), "rubber", 0.0030, w=0.8)
        for i in range(4):
            g.slot(n, (0.3000 + i * 0.0120, -0.0033 + i * 0.0005), 0.0045, 0.0026, 1.0, dark=0.6)
        g.screw(n, (0.4950, 0.0050), 0.0030, "slot")
        legs.append(g)
    mz = Part("Att_Muzzle", (0.634, 0, zb))
    mz.lathe((0.632, 0, zb), (1, 0, 0), [(0, 0.0100), (0.001, 0.0116), (0.009, 0.0116), (0.0105, 0.0104), (0.013, 0.0104), (0.0145, 0.0118), (0.0445, 0.0114), (0.0460, 0.0100),
                                         (0.0460, 0.0070), (0.018, 0.0070)], "steel", 16, 0.75,
             cuts=[("box", (0.662, 0, zb), (0.020, 0.04, 0.0032)), ("box", (0.662, 0, zb), (0.020, 0.0032, 0.04))])
    parts = [bolt, ch, trig, sf, st, cov, bx, belt, drop, hd, bp] + legs + [mz]
    pts = {
        "gripR": (-0.04, 0, -0.06), "gripL": (0.31, 0, -0.03), "gripLAim": (0.25, 0, -0.03),
        "muzzle": (0.679, 0, zb), "butt": (-0.352, 0, 0.015),
        "railRear": (0.25, 0, -0.03), "railFront": (0.39, 0, -0.03),
        "boxGrip": (0.075, 0.09, -0.08), "coverLatch": (-0.08, 0, 0.1), "coverFront": (0.12, 0, 0.1),
        "feedTray": (0.05, 0.03, 0.075), "charge": (0.11, -0.048, 0.02), "chargeRear": (0.0, -0.048, 0.02),
        "Slot_Optic": (0.04, 0, 0.098), "Slot_Muzzle": (0.634, 0, zb), "Slot_Magazine": (0.07, 0.045, -0.015), "ejection": (0.068, -0.036, 0.0465),
    }
    motion = [
        ("Bolt", "slide", (-1, 0, 0), 0.072, "acik surgu: bekleme = geride, atista ileri carpar"),
        ("ChargingHandle", "slide", (-1, 0, 0), 0.110, "geri cek, one it; atista oynamaz"),
        ("FeedCover", "rotate", (0, -1, 0), 70, "mentese arkada (oyun sozlesmesi); gercek silahta onde"),
        ("Belt", "slide", (0, -1, 0), PITCH, "atis basina bir adim saga, sonra basa al"),
        ("BeltDrop", "slide", (0, 0, 1), PITCH, "Belt ile ayni anda bir adim yukari, sonra basa al"),
        ("Trigger", "rotate", (0, 1, 0), 14, "tetik geri"),
        ("Selector", "slide", (0, 1, 0), 0.004, "emniyet pimi sola = FIRE"),
        ("Bipod_L", "rotate", (0, -1, 0), 95, "katli modellendi; asagi acilir"),
        ("Bipod_R", "rotate", (0, -1, 0), 95, "katli modellendi; asagi acilir"),
        ("CarryHandle", "rotate", (-1, 0, 0), 40, "saga yatik modellendi; 40 = dik"),
    ]
    return B, parts, pts, motion


# ---------------------------------------------------------------- disa aktar
def export(obs):
    os.makedirs(OUT, exist_ok=True)
    select(obs)
    path = os.path.join(OUT, obs[0].name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH", "EMPTY"},
                             apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                             mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP", bake_anim=False)
    return path


def finish(cls, obs):
    """Bake turlerini tek atlas materyaline (+ mercek) indirir."""
    atlas = bpy.data.materials.new("HD_Weapon_" + cls)
    glass = bpy.data.materials.get("HD_LensGlass") or bpy.data.materials.new("HD_LensGlass")
    gi = TYPES.index("glass")
    for o in obs:
        me = o.data
        idx = np.empty(len(me.polygons), np.int32)
        me.polygons.foreach_get("material_index", idx)
        g = idx == gi
        me.materials.clear()
        me.materials.append(atlas)
        if g.any():
            me.materials.append(glass)
        me.polygons.foreach_set("material_index", g.astype(np.int32))
        for a in ("edge", "wear"):
            if a in me.attributes:
                me.attributes.remove(me.attributes[a])


table, report = {"weapons": []}, []
old = os.path.join(OUT, "WeaponPoints.json")
only = [c for c in ARGS.only.split(",") if c]
if only and os.path.exists(old):
    table = json.load(open(old, encoding="utf-8"))
for cls, fn, model in (("Rifleman", m4a1, "M4A1"), ("HeavyGunner", m249, "M249"), ("Engineer", ump45, "UMP45")):
    if only and cls not in only:
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    TM = {t: make_type(t) for t in TYPES}
    coll = bpy.context.scene.collection
    body, parts, pts, motion = fn()
    root = body.build(coll)
    by = {}
    for p in parts:
        by[p.name] = p.build(coll, by[p.parent] if p.parent else root)
    bpy.context.view_layer.update()
    allp = [body] + parts
    obs = [p.ob for p in allp]
    tris = {o.name: len(o.data.polygons) for o in obs}
    bad = sum(1 for o in obs for p in o.data.polygons if p.area < 1e-11 or len(p.vertices) != 3)
    co = [o.matrix_world @ v.co for o in obs for v in o.data.vertices]
    dim = [round(max(c[i] for c in co) - min(c[i] for c in co), 4) for i in range(3)]
    a3, au = unwrap(obs)
    m_px = math.sqrt(a3 / max(au, 1e-9)) / ARGS.size
    if not ARGS.no_bake:
        bake(cls, allp, m_px)
    finish(cls, obs)
    path = export(obs)
    info = {"class": cls, "model": model, "total": sum(tris.values()), "tris": tris, "bozuk": bad, "en_boy_yuk_m": dim,
            "uv_doluluk": round(au, 3), "px_mm": round(0.001 / m_px, 2)}
    report.append(info)
    print("WEAPON", json.dumps(info))
    # donme eksenleri: el yonu degistigi icin isaret ters (Unity Quaternion.AngleAxis(angle, axis))
    row = {"cls": cls, "model": model, "points": [{"name": k, "p": unity(v)} for k, v in pts.items()],
           "parts": [{"name": p.name, "p": unity(p.origin)} for p in parts],
           "motion": [{"name": n, "type": t, "axis": unity(a) if t == "slide" else unity(-Vector(a)), ("angle" if t == "rotate" else "distance"): d, "note": s} for n, t, a, d, s in motion]}
    table["weapons"] = [w for w in table["weapons"] if w["cls"] != cls] + [row]
with open(old, "w", encoding="utf-8") as f:
    json.dump(table, f, indent=1)
