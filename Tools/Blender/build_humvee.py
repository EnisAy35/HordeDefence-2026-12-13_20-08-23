"""HordeDefence - devriye aracinin yeni modeli: genis, alcak, koseli askeri arazi araci + icinde nisanci duran acik taret.
  blender -b -P Tools/Blender/build_humvee.py -- --out KLASOR [--no-bake] [--size 2048]      model + doku + FBX + humvee_points.json + humvee.blend
  blender -b -P Tools/Blender/build_humvee.py -- --out KLASOR --preview [--shots front,rear]  yalniz onizleme + carpisma sinavi (humvee.blend'den), previews/*.png, clearance.json
Uzay: build_base_buildings.py ile ayni (Unity, metre, on yuz -Z, merkez zeminde). Taret: orijin donme ekseni; silah: orijin yunuslama pivotu; teker: gobek, dis yuz +X.
Doku: tek atlas HD_Humvee: BaseColor (sRGB), Normal (OpenGL Y+), Mask (R metal, G ortam golgesi, A puruzsuzluk). Isikli mercekler ayri yuva: Lamp, LightRed.
Vida, dikis ve yazilar 'yuzer' yuzlerdir: yalniz atlasa pisirilir, FBX'e girmez.
"""
import sys, os, math, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
_src = open(os.path.join(HERE, "build_base_buildings.py"), encoding="utf-8").read().rstrip(); assert _src.endswith("main()")
BB = {"__file__": os.path.join(HERE, "build_base_buildings.py"), "__name__": "bb"}; exec(compile(_src[:-len("main()")], "build_base_buildings.py", "exec"), BB)   # ortak parca toplayici B (main calismaz)
H, U, V, TAU, B0, inset = BB["H"], BB["U"], Vector, math.tau, BB["B"], BB["inset"]

A = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []; arg = lambda k, d=None: A[A.index(k) + 1] if k in A else d
OUT = arg("--out"); SIZE = int(arg("--size", 2048)); NAME = "HD_Humvee"
if not bpy.app.background or not OUT: raise RuntimeError("yalniz 'blender -b -P ... -- --out KLASOR' ile calistir")

WHEEL_R, WX, WZ = .46, .86, 1.62                                             # aks araligi 3.24 m (eskisi 2.90)
WHEELS = [(-WX, .46, -WZ), (WX, .46, -WZ), (-WX, .46, WZ), (WX, .46, WZ)]
TURRET, PIVOT, MUZZLE = (0, 1.98, .28), (0, .42, -.70), (0, 0, -1.22)        # PIVOT kuleye, MUZZLE silaha gore
FEET = (0, -.96, .10); GRIP = [(.072, 0, .325), (-.072, 0, .325)]            # kuleye / silaha gore; asker -Z'ye bakar, solu +X
ROOF, BELT, RI = 1.86, 1.34, .43
POINTS = {"Turret": {"GunnerFeet": FEET}, "Gun": {"GripL": GRIP[0], "GripR": GRIP[1], "Muzzle": MUZZLE, "Ejection": (-.05, -.035, -.10), "BeltFeed": (.055, .045, -.10)},
          "Body": {"Headlight_L": (.64, 1.0, -2.26), "Headlight_R": (-.64, 1.0, -2.26), "Exhaust": (.62, .50, 2.33)}}

# taban (sRGB), metallik, puruzsuzluk, asinma rengi, asinma metallik, asinma puruzsuzluk
SPEC = {"Olive": ((.238, .255, .160), .05, .27, (.37, .37, .30), .25, .36), "OliveDk": ((.188, .203, .130), .05, .26, (.33, .33, .27), .25, .36), "Steel": ((.21, .21, .205), .75, .42, (.46, .45, .43), .95, .55),
        "Gun": ((.115, .115, .12), .65, .40, (.42, .41, .39), .95, .56), "Rubber": ((.085, .083, .08), 0, .14, (.17, .16, .15), 0, .16), "Dark": ((.06, .06, .058), 0, .18, (.11, .11, .10), 0, .22),
        "Glass": ((.075, .115, .125), .0, .66, (.11, .14, .145), .0, .60), "Canvas": ((.29, .275, .19), 0, .10, (.37, .35, .26), 0, .10), "Tan": ((.44, .37, .25), 0, .14, (.52, .45, .33), 0, .16),
        "Brass": ((.72, .54, .25), .95, .58, (.82, .66, .38), 1, .66), "Copper": ((.68, .40, .26), .95, .55, (.75, .5, .36), 1, .6), "Pale": ((.56, .56, .50), 0, .24, (.35, .35, .28), .1, .3),
        "Inside": ((.17, .18, .13), .05, .2, (.24, .24, .2), .2, .3), "Hazard": ((.55, .38, .06), 0, .28, (.4, .33, .2), .1, .3), "Lens": ((.45, .44, .40), 0, .6, (.5, .5, .46), 0, .6), "Red": ((.36, .035, .03), 0, .55, (.4, .08, .06), 0, .5)}
SPEC["Lamp"], SPEC["LightRed"] = SPEC["Lens"], SPEC["Red"]; KEEP = ["Lamp", "LightRed"]


class B(B0):
    """Ortak toplayici + icbukey prizma, oyuk, yuzer ayrinti."""
    def __init__(self): super().__init__(); self.fl = bmesh.new(); self.fa = self.fl.loops.layers.float_color.new("fa"); self.fb = self.fl.loops.layers.float_color.new("fb")

    def ext(self, pts, vec, mat, b=.015, seg=1, cuts=(), inner="Inside", room=None):
        """pts (icbukey olabilir) cokgenini vec boyunca kati yapar; cuts: cikarilacak kati nokta kumeleri / ('cyl', ...); room(p): oyuk yuzu mu (yerel nokta)."""
        t = bmesh.new(); P = [V(p) for p in pts]; a = [t.verts.new(self.w(p)) for p in P]; c = [t.verts.new(self.w(p + V(vec))) for p in P]; k = len(P); t.faces.new(a); t.faces.new(c[::-1])
        for i in range(k): j = (i + 1) % k; t.faces.new((a[j], a[i], c[i], c[j]))
        bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
        if b: bmesh.ops.bevel(t, geom=[e for e in t.edges if e.calc_face_angle(0) > .12], offset=b, segments=seg, affect="EDGES", clamp_overlap=True)
        self.join(t, mat, cuts, inner, room)

    def join(self, t, mat, cuts=(), inner="Inside", room=None):
        if cuts:
            def ob(bm): me = bpy.data.meshes.new("t"); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new("t", me); bpy.context.scene.collection.objects.link(o); return o
            bmesh.ops.triangulate(t, faces=[f for f in t.faces if len(f.verts) > 4]); o = ob(t); cs = []
            for c in cuts:
                q = bmesh.new(); vs = [q.verts.new(self.w(p)) for p in c]; bmesh.ops.convex_hull(q, input=vs); bmesh.ops.dissolve_limit(q, angle_limit=.02, verts=q.verts[:], edges=q.edges[:]); bmesh.ops.recalc_face_normals(q, faces=q.faces[:]); co = ob(q); cs.append(co)
                m = o.modifiers.new("b", "BOOLEAN"); m.operation = "DIFFERENCE"; m.solver = "EXACT"; m.object = co
            e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); t = bmesh.new(); t.from_mesh(e.to_mesh()); e.to_mesh_clear()
            for x in [o] + cs: me = x.data; bpy.data.objects.remove(x); bpy.data.meshes.remove(me)
            bmesh.ops.dissolve_limit(t, angle_limit=.01, verts=t.verts[:], edges=t.edges[:]); bmesh.ops.triangulate(t, faces=[f for f in t.faces if len(f.verts) > 4])
        mp = {v: self.bm.verts.new(v.co) for v in t.verts}; k = self.m(mat); inv = self.T.inverted()
        for f in t.faces:
            try: g = self.bm.faces.new([mp[v] for v in f.verts])
            except ValueError: continue
            g.material_index = k
            if room: c = f.calc_center_median(); c = inv @ V((-c.x, c.z, -c.y)); g.material_index = self.m(inner) if room(c) else k
        t.free()

    def prism(self, prof, x0, x1, mat, b=.02, **k): self.ext([(x0, y, z) for z, y in prof], (x1 - x0, 0, 0), mat, b, **k)

    # ---- yuzer ayrintilar: fa = (cikinti, oyuk, celik), fb = (acik boya, koyu, sari)
    def mark(self, pts, out, fa=(0, 0, 0), fb=(0, 0, 0), lift=.003):
        n = V(out).normalized(); f = self.fl.faces.new([self.fl.verts.new(self.w(V(p) + n * lift)) for p in pts]); f.normal_update()
        if f.normal.dot(self.d(n)) < 0: f.normal_flip()
        for l in f.loops: l[self.fa] = (*fa, 1); l[self.fb] = (*fb, 1)

    def seam(self, a, b, out, w=.008, **k):
        a, b = V(a), V(b); s = (b - a).cross(V(out)).normalized() * w / 2; self.mark([a - s, b - s, b + s, a + s], out, **(k or {"fa": (0, 1, 0)}))

    def loop(self, pts, out, w=.008, **k): [self.seam(p, q, out, w, **k) for p, q in zip(pts, list(pts[1:]) + [pts[0]])]

    def ring(self, p, r, n=10):
        d = V(p[1]).normalized(); t = d.orthogonal().normalized(); w = d.cross(t); return [V(p[0]) + (t * math.cos(i * TAU / n) + w * math.sin(i * TAU / n)) * r for i in range(n)]

    def screw(self, p, out, r=.011):
        self.mark(self.ring((p, out), r * 1.45, 12), out, (0, .5, 0), lift=.002); self.mark(self.ring((p, out), r, 6), out, (1, 0, .35), lift=.003)

    def screws(self, a, b, n, out, r=.011): [self.screw(V(a).lerp(V(b), i / max(1, n - 1)), out, r) for i in range(n)]

    def text(self, s, p, h, right, up, fb=(1, 0, 0), fa=(0, 0, 0), stencil=True):
        """p: orta nokta; up: yazinin yukarisi, right: bakanin SOLU (Unity uzayi sol elli)."""
        cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.size = h; cu.align_x, cu.align_y = "CENTER", "CENTER"; cu.resolution_u = 3; cu.offset = h * .012; o = bpy.data.objects.new("t", cu); bpy.context.scene.collection.objects.link(o)
        me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); r, u = V(right).normalized(), V(up).normalized(); q = [V(p) - r * v.co.x * .88 + u * v.co.y for v in me.vertices]; n = u.cross(r)
        for f in me.polygons: self.mark([q[i] for i in f.vertices], n, fa, fb)
        bpy.data.objects.remove(o); bpy.data.curves.remove(cu)
        return n

    def done(self, name, ang=40):
        me = bpy.data.meshes.new(name + "_fl"); self.fl.to_mesh(me); self.fl.free(); o = super().done(name, ang); o["fl"] = me.name; me.use_fake_user = True; return o


def lerp(a, b, t): return a + (b - a) * t


# ================================================================ govde
def body():
    b = B(); O = "Olive"; nose, tail = -2.17, 2.24
    room = [(x, y, z) for x in (-.62, .62) for y in (.98, 1.79) for z in (-.26, .98)]                                    # nisancinin durdugu bolme
    hole = [(math.cos(i * TAU / 28) * .47, y, TURRET[2] + math.sin(i * TAU / 28) * .47) for i in range(28) for y in (1.5, 2.2)]
    inroom = lambda c: abs(c.x) < .625 and .975 < c.y < 1.795 and -.265 < c.z < .985 or (math.hypot(c.x, c.z - TURRET[2]) < .475 and 1.6 < c.y < ROOF - .004)
    # orta govde ve teker yuvali yanlar
    b.prism([(-2.06, .72), (-2.06, 1.12), (-.80, 1.30), (2.16, 1.30), (2.20, .74), (1.95, .54), (-1.75, .54)], -.44, .44, "Dark", .02, cuts=[room], room=inroom)
    fy = lambda z: lerp(1.09, 1.33, (z - nose) / (-.80 - nose))
    arch = [(-.56, .20), (-.55, .28), (-.45, .47), (-.27, .59), (.27, .59), (.45, .47), (.55, .28), (.58, .06)]             # teker yuvasi (dz, dy)
    prof = [(nose, .93), (nose, fy(nose)), (-.80, BELT), (tail, BELT), (tail, .90)] + [(WZ - z, .46 + y) for z, y in arch[1:-1]] + [(WZ - .58, .50), (-WZ + .58, .50)] + [(-WZ - z, .46 + y) for z, y in [(-q[0], q[1]) for q in arch[1:-1]][::-1]]
    for s in (-1, 1):
        b.prism(prof, s * .43, s * 1.02, O, .018, cuts=[room], room=inroom)
        for zc in (-WZ, WZ):                                                                                              # camurluk dudagi: lastik serit
            q = [(zc + z, .46 + y) for z, y in arch[1:-1]]
            for (z0, y0), (z1, y1) in zip(q, q[1:]):
                n = V((0, z0 - z1, z1 - z0)); n = V((0, abs(z1 - z0), (z0 + z1) / 2 - zc)).normalized(); e = V((0, y1 - y0, z1 - z0)).normalized(); n = V((0, e.z, -e.y)); n = n if n.y > 0 else -n
                p0, p1 = V((s * .98, y0, z0)), V((s * .98, y1, z1)); b.ext([p0 - n * .012, p1 - n * .012, p1 + n * .022, p0 + n * .022], (s * .065, 0, 0), "Rubber", .006)
            b.poly([(s * .435, .46 + y, zc + z) for z, y in arch[1:-1]], "Dark", (s, 0, 0))
            b.box((s * WX, .60, zc + .535 + (.03 if zc > 0 else 0)), (.34, .44, .016), "Rubber", (6, 0, 0), .004); b.box((s * WX, .82, zc + .53 + (.03 if zc > 0 else 0)), (.34, .04, .03), "Steel", b=.006)
        # esik borusu / basamak
        b.box((s * .97, .47, 0), (.10, .07, 1.92), "Steel", b=.018); [b.box((s * .90, .52, z), (.10, .05, .06), "Steel", b=.008) for z in (-.75, 0, .75)]
        b.box((s * 1.045, .475, -.42), (.09, .025, .42), "Steel", b=.006); b.box((s * 1.045, .475, .52), (.09, .025, .42), "Steel", b=.006)
    # sasi, akslar, yaylar
    for s in (-1, 1): b.box((s * .36, .50, 0), (.10, .14, 4.1), "Dark", b=.015)
    for z in (-WZ, WZ):
        b.lathe((0, .56, z - .15), (0, 0, 1), [(0, .07), (.06, .13), (.24, .13), (.30, .07)], 10, "Steel")
        for s in (-1, 1): b.cyl((s * .10, .56, z), (s * .72, .46, z), .035, n=8, mat="Steel"); b.ext([(s * .34, .44, z - .16), (s * .34, .44, z + .16), (s * .70, .36, z + .03), (s * .70, .36, z - .03)], (0, .04, 0), "Steel", .008); b.cyl((s * .56, .40, z + .06), (s * .50, .92, z + .04), .045, n=8, mat="Dark"); b.cyl((s * .55, .48, z + .058), (s * .515, .78, z + .045), .072, n=10, mat="Steel")
    b.cyl((0, .50, -1.5), (0, .50, 1.5), .04, n=8, mat="Steel"); b.box((0, .50, -.65), (.5, .16, .8), "Dark", b=.03)
    # kaput: genis, on tarafa alcalan, ortasi yuksek
    hy = lambda z: lerp(1.15, 1.43, (z + 2.16) / 1.36)
    b.chunk([(s * x, y, z) for s in (-1, 1) for x, y, z in ((.80, 1.06, -2.18), (.80, hy(-2.16) - .02, -2.18), (.74, hy(-2.12) + .01, -2.12), (.84, 1.2, -.80), (.84, hy(-.82) - .03, -.80), (.78, hy(-.82) + .01, -.80))], O, .025, 2)
    sl = math.degrees(math.atan(.28 / 1.36)); T = lambda x, z: V((x, hy(z) + .012, z)); up = V((0, 1.36, -.28)).normalized()
    b.ext([T(-.44, -2.02), T(.44, -2.02), T(.50, -.92), T(-.50, -.92)], up * .035, O, .012)                                 # yuksek orta bolum
    T2 = lambda x, z: T(x, z) + up * .035
    with b.at(T2(0, -1.28), 0, -sl):                                                                                      # hava izgarasi
        b.frame([(-.34, 0, -.20), (.34, 0, -.20), (.34, 0, .20), (-.34, 0, .20)], .03, .022, O, "Dark", (0, 1, 0), .003); [b.box((0, .012, -.145 + i * .058), (.62, .008, .034), O, (30, 0, 0), 0) for i in range(6)]
    for s in (-1, 1):
        b.loop([T2(s * .06, -1.95), T2(s * .38, -1.95), T2(s * .40, -1.56), T2(s * .06, -1.56)], up, .007); b.screws(T2(s * .46, -1.05), T2(s * .415, -1.92), 6, up, .010)
        b.box(T(s * .66, -1.9) + up * .012, (.045, .035, .13), "Dark", (-sl, 0, 0)); b.box(T(s * .70, -1.1) + up * .012, (.045, .035, .13), "Dark", (-sl, 0, 0))
        b.tube([T(s * .56, -2.06), T(s * .56, -2.06) + up * .05, T(s * .68, -2.06) + up * .05, T(s * .68, -2.06)], .010, 5, "Steel")
        b.box(T(s * .24, -.88) + up * .04, (.12, .03, .07), "Steel", (-sl, 0, 0), .006)
    b.text("07", T2(0, -1.76), .24, (-1, 0, 0), (0, .28, 1.36))
    # on yuz: dikey yarikli izgara, farlar
    zg = -2.19; b.box((0, .955, zg + .04), (1.66, .42, .10), O, b=.018)
    n = 6; w = .095
    b.box((0, .985, zg - .012), (.80, .315, .02), "Dark", b=0)
    for i in range(n + 1): b.box((-.36 + i * .12, .985, zg - .022), (.048, .30, .04), O, b=.008)
    for y in (.835, 1.135): b.box((0, y, zg - .022), (.80, .034, .04), O, b=.008)
    for s in (-1, 1):
        x = s * .62; b.lathe((x, 1.0, zg - .008), (0, 0, -1), [(0, .125), (.04, .118), (.045, .098), (.018, .093, "Dark")], 20, "Steel", False); b.lathe((x, 1.0, zg - .022), (0, 0, -1), [(0, .094), (.018, .068), (.024, .001)], 16, "Lamp", False)
        b.box((x, 1.0, zg - .062), (.012, .22, .010), "Steel", b=0); b.box((x, 1.0, zg - .062), (.22, .012, .010), "Steel", b=0)
        b.box((s * .765, .84, zg - .015), (.075, .06, .035), "Dark", b=.008); b.box((s * .765, .84, zg - .034), (.055, .04, .008), "Hazard", b=0); b.screws((s * .46, .80, zg - .01), (s * .70, .80, zg - .01), 3, (0, 0, -1), .010)
        # yan on: uyari lambasi
        b.box((s * 1.028, 1.0, -2.09), (.025, .05, .09), "Dark", b=.006); b.box((s * 1.042, 1.0, -2.09), (.008, .034, .07), "Hazard", b=0)
    # tampon, cekme halkalari, vinc, bogaburun
    zb = -2.31; b.ext([(-.96, .56, zb + .07), (-.96, .56, zb + .03), (-.82, .56, zb - .045), (.82, .56, zb - .045), (.96, .56, zb + .03), (.96, .56, zb + .07)], (0, .20, 0), "OliveDk", .016)
    [b.box((s * .36, .66, -2.19), (.12, .14, .16), "Dark", b=.01) for s in (-1, 1)]
    b.box((0, .665, zb - .055), (.50, .13, .05), "Dark", b=.012); b.cyl((-.20, .665, zb - .075), (.20, .665, zb - .075), .040, n=12, mat="Steel"); b.box((0, .60, zb - .09), (.14, .03, .03), "Steel", b=.006)
    for s in (-1, 1):
        b.box((s * .70, .66, zb - .06), (.045, .11, .05), "Steel", b=.008); b.tube([(s * .67, .665, zb - .07), (s * .67, .665, zb - .13), (s * .70, .665, zb - .155), (s * .73, .665, zb - .13), (s * .73, .665, zb - .07)], .014, 6, "Steel")
        b.screws((s * .44, .72, zb - .045), (s * .60, .72, zb - .045), 2, (0, 0, -1), .015); b.screws((s * .44, .60, zb - .045), (s * .60, .60, zb - .045), 2, (0, 0, -1), .015)
        b.tube([(s * .40, .76, zb - .01), (s * .40, .80, zb - .045), (s * .40, 1.10, zb - .045), (s * .34, 1.20, zb - .02), (0, 1.20, zb - .02)], .024, 8, "Steel", False)
        b.tube([(s * .40, 1.06, zb - .045), (s * .76, 1.06, zb - .045), (s * .83, 1.0, zb - .035), (s * .83, .80, zb - .02), (s * .83, .74, zb)], .018, 6, "Steel", False); b.tube([(s * .40, .92, zb - .045), (s * .83, .92, zb - .035)], .013, 6, "Steel", False)
        b.tube([(s * .36, 1.17, zb - .02), (s * .42, 1.13, -2.17)], .014, 6, "Steel")
    b.tube([(-.40, .92, zb - .045), (.40, .92, zb - .045)], .013, 6, "Steel", False)
    # ---- kabin: dik on cam, egik arka
    XB, XR, zf, zt, zr = 1.0, .90, -.80, -.63, 1.26
    pts = [(s * x, y, z) for s in (-1, 1) for x, y, z in ((XB, 1.28, zf), (XB, BELT, zf), (XR, ROOF, zt), (XR, ROOF, zr), (.97, 1.40, 2.17), (XB, BELT, 2.20), (XB, 1.28, 2.20))]
    t = bmesh.new(); vs = [t.verts.new(b.w(p)) for p in pts]; bmesh.ops.convex_hull(t, input=vs); bmesh.ops.dissolve_limit(t, angle_limit=.02, verts=t.verts[:], edges=t.edges[:]); bmesh.ops.recalc_face_normals(t, faces=t.faces[:]); bmesh.ops.bevel(t, geom=t.edges[:], offset=.028, segments=2, affect="EDGES", clamp_overlap=True)
    b.join(t, O, [room, hole], "Inside", inroom)
    # ic: koltuklar, zemin plakasi
    b.poly([(-.6, .985, -.25), (.6, .985, -.25), (.6, .985, .97), (-.6, .985, .97)], "Dark", (0, 1, 0))
    for s in (-1, 1): b.box((s * .53, 1.16, .72), (.16, .34, .40), "Canvas", b=.03); b.box((s * .53, 1.12, -.10), (.16, .26, .28), "Canvas", b=.03)
    # yan yuz yardimcilari: ust (cam) ve alt (kapi)
    def side(s, z, t): return V((s * lerp(XB, XR, t), lerp(BELT, ROOF, t), z))
    doors = ((-.74, .20), (.26, 1.16))
    for s in (-1, 1):
        on = V((s * (ROOF - BELT), XB - XR, 0)).normalized(); vu = (side(s, 0, 1) - side(s, 0, 0)).normalized()
        for k, (z0, z1) in enumerate(doors):
            # ust: zirhli cam cercevesi
            c0 = z0 + (.13 if k == 0 else .0); q = [side(s, z0 + .02, .05), side(s, z1 - .02, .05), side(s, z1 - .02, .93), side(s, c0 + .02, .93)]; b.ext(q, on * .030, O, .009)
            g = [side(s, z0 + .09, .15), side(s, z1 - .08, .15), side(s, z1 - .08, .82), side(s, c0 + .08, .82)]; g = [p + on * .030 for p in g]; b.frame(g, .045, .030, "OliveDk", "Glass", on, .010)
            b.screws(q[0] + on * .03 + vu * .035 + V((0, 0, .05)), q[1] + on * .03 + vu * .035 - V((0, 0, .05)), 6, on, .009)
            # alt: kapi levhasi + X nervur
            Y0, Y1 = .56, 1.325; X = s * 1.02; b.ext([(X, Y0 + .02, z0), (X, Y0 + .02, z1), (X, Y1, z1), (X, Y1, z0)], (s * .032, 0, 0), O, .011); X = s * 1.052; out = (s, 0, 0)
            ya, yb, za, zb_ = .64, 1.16, z0 + .08, z1 - .08; zm, ym = (za + zb_) / 2, (ya + yb) / 2
            for (p0, r0), (p1, r1) in (((ya, za), (yb, zb_)), ((yb, za), (ya, zb_))):
                a, e = V((X, p0, r0)), V((X, p1, r1)); d = (e - a).normalized(); w_ = d.cross(V((1, 0, 0))) * .024; b.ext([a - w_, e - w_, e + w_, a + w_], (s * .014, 0, 0), O, .008)
            b.lathe((X - s * .002, ym, zm), out, [(0, .075), (.018, .068)], 14, O)
            b.loop([(X, ya - .035, za - .035), (X, ya - .035, zb_ + .035), (X, yb + .035, zb_ + .035), (X, yb + .035, za - .035)], out, .007)
            b.box((X + s * .010, 1.245, z1 - .17), (.02, .075, .20), "OliveDk", b=.006); b.box((X + s * .032, 1.245, z1 - .165), (.022, .026, .15), "Dark", b=.007)                          # kol
            for y in (.74, 1.22): b.box((X + s * .004, y, z0 + .015), (.03, .10, .06), "Steel", b=.007); b.cyl((X + s * .022, y - .055, z0 - .012), (X + s * .022, y + .055, z0 - .012), .013, n=6, mat="Steel")
            b.screws((X, 1.29, z0 + .10), (X, 1.29, z1 - .30), 5, out, .010); b.screws((X, .595, z0 + .08), (X, .595, z1 - .08), 6, out, .010)
        b.text("07", (s * 1.02, 1.17, 1.80), .15, (0, 0, -s), (0, 1, 0)); b.text("HD-0417", (s * 1.02, 1.135, -1.22), .062, (0, 0, -s), (0, 1, 0)); b.text("LASTIK 2.4 BAR", (s * 1.02, 1.115, -1.62), .034, (0, 0, -s), (0, 1, 0))
        b.seam((s * 1.02, .60, 1.215), (s * 1.02, 1.33, 1.215), (s, 0, 0)); b.seam((s * 1.02, 1.05, -.80), (s * 1.02, 1.32, -.80), (s, 0, 0)); b.screws((s * 1.02, 1.30, 1.32), (s * 1.02, 1.30, 2.14), 7, (s, 0, 0), .010); b.screws((s * 1.02, .62, -.98), (s * 1.02, 1.02, -.86), 3, (s, 0, 0), .012)
        # arka yan panel (ust): egik cam yok, havalandirma
        q = [side(s, 1.30, .14), side(s, 1.78, .14), side(s, 1.36, .80), side(s, 1.30, .80)]; b.ext([p + on * .0 for p in q], on * .022, O, .008); [b.box(side(s, 1.42, .26 + i * .11) + on * .026, (.012, .018, .20 - i * .03), "Dark", (0, 0, s * -11), 0) for i in range(4)]
        # ayna
        b.tube([(s * 1.03, 1.36, -.77), (s * 1.10, 1.44, -.83), (s * 1.10, 1.74, -.82), (s * .95, 1.79, -.66)], .011, 6, "Dark", False); b.box((s * 1.105, 1.60, -.845), (.14, .22, .045), "Dark", b=.014); b.box((s * 1.105, 1.60, -.820), (.115, .19, .006), "Glass", b=0)
        # kabin ustu tutamak ve tasima rayi
        b.tube([(s * .80, ROOF - .01, .98), (s * .80, ROOF + .045, 1.0), (s * .80, ROOF + .045, 1.20), (s * .80, ROOF - .01, 1.22)], .011, 6, "Steel", False)
    # on cam: iki duz panel
    wn = V((0, zt - zf, -(ROOF - BELT))).normalized(); W0 = lambda x, t: V((x * lerp(1, .90, t), lerp(BELT, ROOF, t), lerp(zf, zt, t)))
    for s in (-1, 1):
        q = [W0(s * .035, .12), W0(s * .93, .12), W0(s * .93, .88), W0(s * .035, .88)]; b.frame([p + wn * .002 for p in q], .06, .042, O, "Glass", wn, .012); iq = inset(q if s > 0 else q[::-1], .03); [b.screws(iq[i] + wn * .042, iq[(i + 1) % 4] + wn * .042, 5 if i % 2 == 0 else 3, wn, .009) for i in range(4)]
        b.tube([W0(s * .50, .07) + wn * .055, W0(s * .26, .62) + wn * .038], .007, 4, "Dark", False); b.tube([W0(s * .13, .56) + wn * .032, W0(s * .39, .68) + wn * .032], .009, 4, "Dark"); b.cyl(W0(s * .50, .05), W0(s * .50, .05) + wn * .07, .018, n=8, mat="Dark")
    b.ext([W0(-.94, .90) + wn * .0, W0(.94, .90) + wn * .0, W0(.94, .985), W0(-.94, .985)], wn * .10, O, .012)
    # cati: sabit bilezik, dikisler, antenler
    y = ROOF; b.lathe((0, y - .015, TURRET[2]), (0, 1, 0), [(.075, .47), (-.06, .47), (-.06, .56), (0, .585), (.045, .575), (.065, .555), (.075, .53), (.075, .47)], 36, "OliveDk", False)
    b.loop([(-.70, y, -.50), (.70, y, -.50), (.70, y, 1.12), (-.70, y, 1.12)], (0, 1, 0), .008); [b.screws((s * .82, y, -.5), (s * .82, y, .90), 9, (0, 1, 0), .010) for s in (-1, 1)]
    b.box((0, y + .012, 1.10), (.50, .04, .10), "Dark", b=.012)
    for s, z, l in ((-1, 2.02, 1.15), (1, 2.02, .80)):
        x = s * .82; yy = 1.45; b.lathe((x, yy - .03, z), (0, 1, 0), [(0, .055), (.05, .052), (.07, .032), (.10, .036), (.13, .028), (.17, .034), (.22, .014)], 10, "Dark"); b.tube([(x, yy + .16, z), (x + .01 * s, yy + .16 + l * .5, z + .03), (x + .03 * s, yy + .16 + l, z + .15)], .0075, 5, "Dark")
    # arka egik yuz: bagaj kapagi, panjur, sarili branda
    R = lambda x, t: V((x, lerp(ROOF, 1.40, t), lerp(zr, 2.17, t))); rn = V((0, 2.17 - zr, ROOF - 1.40)).normalized(); rd = (R(0, 1) - R(0, 0)).normalized()
    b.ext([R(-.68, .08), R(.68, .08), R(.70, .93), R(-.70, .93)], rn * .024, O, .010); b.loop([R(x, t) + rn * .024 for x, t in ((-.60, .14), (.60, .14), (.62, .52), (-.62, .52))], rn, .007)
    for x in (-.42, 0, .42): b.ext([R(x - .02, .16), R(x + .02, .16), R(x + .02, .50), R(x - .02, .50)], rn * .038, O, .008)
    for s in (-1, 1): b.box(R(s * .45, .06) + rn * .02, (.12, .04, .06), "Steel", (26, 0, 0), .008); b.box(R(s * .45, .93) + rn * .03, (.08, .03, .05), "Steel", (26, 0, 0), .006); b.screws(R(s * .655, .14) + rn * .024, R(s * .67, .88) + rn * .024, 6, rn, .010)
    p = R(0, .70) + rn * .10; b.lathe(p - V((.56, 0, 0)), (1, 0, 0), [(0, .02), (0, .085), (.025, .10), (.28, .094), (.55, .101), (.84, .095), (1.095, .10), (1.12, .085), (1.12, .02)], 12, "Canvas")
    for x in (-.36, .36): b.lathe(p + V((x - .02, 0, 0)), (1, 0, 0), [(0, .099), (.001, .106), (.039, .106), (.04, .099)], 12, "Dark", False)
    # arka yuz
    z = tail; b.ext([(-.80, .84, z - .02), (.80, .84, z - .02), (.80, 1.30, z - .02), (-.80, 1.30, z - .02)], (0, 0, .035), O, .010); z += .015
    for s in (-1, 1): a, e = V((s * -.30, .92, z)), V((s * .30, 1.24, z)); w_ = (e - a).normalized().cross(V((0, 0, 1))) * .022; b.ext([a - w_, e - w_, e + w_, a + w_], (0, 0, .013), O, .007)
    b.loop([(-.36, .88, z), (.36, .88, z), (.36, 1.275, z), (-.36, 1.275, z)], (0, 0, 1), .007); b.box((0, 1.265, z + .01), (.20, .035, .03), "Dark", b=.008)
    b.box((0, .69, z + .05), (1.80, .17, .11), "OliveDk", b=.016); b.lathe((0, .69, z + .10), (0, 0, 1), [(0, .07), (.03, .065), (.03, .035), (.09, .035)], 10, "Steel")
    for s in (-1, 1):
        b.box((s * .92, 1.02, z), (.13, .25, .045), "Dark", b=.010); b.lathe((s * .92, 1.08, z + .022), (0, 0, 1), [(0, .046), (.012, .036), (.016, .001)], 12, "LightRed", False); b.lathe((s * .92, .965, z + .022), (0, 0, 1), [(0, .040), (.010, .032), (.014, .001)], 12, "Hazard", False)
        with b.at((s * .57, .0, 0)): b.jerry((0, .80, z + .115), 0, "OliveDk")
        b.tube([(s * .57 - .19, .98, z + .02), (s * .57 - .19, .98, z + .20), (s * .57 + .19, .98, z + .20), (s * .57 + .19, .98, z + .02)], .010, 5, "Steel", False); b.box((s * .57, .785, z + .115), (.38, .02, .19), "Steel", b=.005)
        b.box((s * .76, .69, z + .12), (.05, .12, .05), "Steel", b=.008); b.tube([(s * .73, .69, z + .13), (s * .73, .69, z + .18), (s * .76, .69, z + .205), (s * .79, .69, z + .18), (s * .79, .69, z + .13)], .013, 6, "Steel", False)
        b.screws((s * .20, .69, z + .105), (s * .42, .69, z + .105), 2, (0, 0, 1), .015)
    b.box((0, 1.08, z + .010), (.40, .115, .022), "OliveDk", b=.005); [b.screw((x, 1.08, z + .021), (0, 0, 1), .008) for x in (-.18, .18)]; b.text("HD-0417", (0, 1.08, z + .021), .070, (1, 0, 0), (0, 1, 0))
    b.tube([(.40, .50, 1.75), (.60, .50, 2.05), (.62, .50, 2.33)], .036, 10, "Steel", False); b.poly(b.ring(((.62, .50, 2.31), (0, 0, 1)), .034, 8), "Dark", (0, 0, 1))
    # derin su hava girisi (sag on direk onunde)
    x, z = -.90, -.94; b.box((x, 1.37, z), (.16, .06, .16), "OliveDk", b=.012); b.lathe((x, 1.36, z), (0, 1, 0), [(0, .062), (.44, .062), (.44, .070), (.47, .070), (.47, .098), (.49, .106), (.57, .106), (.61, .075), (.62, .001)], 14, "OliveDk", False); [b.lathe((x, 1.36 + h, z), (0, 1, 0), [(0, .067), (.022, .067)], 14, "Steel", False) for h in (.12, .34)]
    # kurek ve kazma (sol arka yan), mataralik sandik
    b.tube([(1.045, 1.245, 1.30), (1.045, 1.245, 1.98)], .014, 6, "Tan"); b.box((1.038, 1.245, 2.06), (.018, .15, .20), "Steel", b=.006); [b.box((1.035, 1.245, z_), (.04, .055, .03), "Dark", b=.005) for z_ in (1.42, 1.84)]
    return b.done("SM_Veh_Patrol_Body")


# ================================================================ teker
def wheel():
    b = B(); R, w, n = WHEEL_R, .155, 32
    b.lathe((0, 0, 0), (1, 0, 0), [(-w + .01, .24), (-w, .30), (-w + .003, .385), (-.115, .432), (.115, .432), (w - .003, .385), (w, .30), (w - .01, .245), (.12, .238)], n, "Rubber", False)
    b.lathe((0, 0, 0), (1, 0, 0), [(.118, .245), (.140, .238), (.140, .222), (.085, .212), (.045, .195), (.052, .125), (.085, .105), (.090, .075)], 24, "Olive", False); b.lathe((.085, 0, 0), (1, 0, 0), [(0, .078), (.045, .070), (.055, .055), (.055, .001)], 14, "Steel", False)
    b.lathe((0, 0, 0), (1, 0, 0), [(-.06, .001), (-.06, .20), (-w + .02, .245)], 20, "Dark", False)
    for i in range(8): a = i * TAU / 8; b.lathe((.046, .160 * math.cos(a), .160 * math.sin(a)), (1, 0, 0), [(0, .017), (.022, .015), (.022, .001)], 6, "Steel", False)
    for i in range(16): a = (i + .5) * TAU / 16; b.screw((.140, .230 * math.cos(a), .230 * math.sin(a)), (1, 0, 0), .007)
    b.tube([(.13, .06, 0), (.10, .10, .02), (.12, .222, .03)], .006, 4, "Dark", False)
    m = 20
    for i in range(m):                                                                                                    # arazi disleri: V dizilis + omuz blogu
        for s in (-1, 1):
            a = (i + (0 if s > 0 else .5)) * TAU / m; d = lambda x, q, r: (s * x, r * math.cos(a + q), r * math.sin(a + q))
            T = [d(.010, -.115, R), d(.118, -.050, R - .003), d(.118, .070, R - .003), d(.010, .010, R)]; Q = [d(.006, -.130, .428), d(.152, -.060, .392), d(.152, .082, .392), d(.006, .022, .428)]; TV, QV = [b.v(p) for p in T], [b.v(p) for p in Q]; C = b.w(d(.06, 0, .40)); b.f(TV, "Rubber", c=C)
            for j in range(4): b.f((TV[j], TV[(j + 1) % 4], QV[(j + 1) % 4], QV[j]), "Rubber", c=C)
    for s in (-1, 1): b.loop([(s * w, .335 * math.cos(k * TAU / 24), .335 * math.sin(k * TAU / 24)) for k in range(24)], (s, 0, 0), .006, fa=(.7, 0, 0))
    b.text("HD 37x12.5 R16", (w, -.345, 0), .036, (0, 0, -1), (0, 1, 0), fb=(0, 0, 0), fa=(1, 0, 0))
    return b.done("SM_Veh_Patrol_Wheel")


# ================================================================ taret (orijin: eksen, y = 1.98; namlu -Z)
def turret():
    b = B(); O = "Olive"; px, py, pz = PIVOT
    b.lathe((0, 0, 0), (0, 1, 0), [(-.055, RI), (-.055, .54), (.0, .55), (.030, .54), (.045, .52), (.045, RI + .015), (.035, RI), (-.055, RI)], 36, "Steel", False)
    b.lathe((0, 0, 0), (0, 1, 0), [(-.10, RI + .012), (-.055, RI + .012)], 28, "Dark", False)
    [b.screw((.497 * math.cos(k * TAU / 24), .045, .497 * math.sin(k * TAU / 24)), (0, 1, 0), .012) for k in range(24)]
    arc = [(.455 * math.sin(math.radians(a)), .045, -.455 * math.cos(math.radians(a))) for a in range(66, -67, -12)]
    b.ext([(-.56, .045, -.30), (-.60, .045, -.60), (-.36, .045, -1.0), (.36, .045, -1.0), (.60, .045, -.60), (.56, .045, -.30)] + arc, (0, .028, 0), "OliveDk", .008)          # on tabla
    for s in (-1, 1): b.box((s * .28, .02, -.70), (.05, .05, .52), "Steel", b=.01)
    # zirh siperligi: kalin duz levhalar, arasi acik namlu yarigi
    fr = V((0, 0, .035))
    def slab(a, c, ha, hc, lean, mat=O, th=.022):
        a, c = V(a), V(c); n = V((a.z - c.z, 0, c.x - a.x)).normalized(); m = (a + c) / 2; n = n if n.dot(V((m.x, 0, m.z))) > 0 else -n; ta, tc = a + V((0, ha, 0)) - n * lean, c + V((0, hc, 0)) - n * lean; b.ext([a, c, tc, ta], n * th, mat, .007); k = (c - a).cross(ta - a).normalized(); k = k if k.dot(n) > 0 else -k; return a, c, tc, ta, n * th, k
    Y = .068
    for s in (-1, 1):
        fa = slab((s * .115, Y, -.985), (s * .355, Y, -.985), .52, .52, .03); co = slab((s * .355, Y, -.985), (s * .585, Y, -.60), .52, .49, .04); sd = slab((s * .585, Y, -.60), (s * .585, Y, .10), .49, .27, .03)
        for (a, c, tc, ta, n, k), (u0, u1, v0, v1), g in ((fa, (.12, .88, .48, .91), 1), (co, (.14, .86, .50, .92), 1), (sd, (.08, .46, .48, .88), 1)):
            Q = lambda u, v: a.lerp(c, u).lerp(ta.lerp(tc, u), v)
            f = [Q(u0, v0), Q(u1, v0), Q(u1, v1), Q(u0, v1)]; b.frame([p + n for p in f], .030, .022, "OliveDk", "Glass", k, .006); b.frame(f[::-1], .030, .012, "OliveDk", "Glass", -k, .004)
            b.screws(Q(.12, .10) + n, Q(.88, .10) + n, 4 if (c - a).length > .3 else 3, k, .012); b.screws(Q(.12, .40) + n, Q(.88, .40) + n, 4 if (c - a).length > .3 else 3, k, .012)
            b.box(Q(.5, .03) - n * .6, (.06, .07, .05), "Steel", (0, math.degrees(math.atan2(k.x, k.z)), 0), .008)
        b.tube([V((s * .575, Y + .02, -.02)), V((s * .555, Y + .26, .0)), V((s * .50, .06, .20))], .012, 5, "Steel", False)
        a, c, tc, ta, n, k = sd; b.text("07", a.lerp(c, .80).lerp(ta.lerp(tc, .8), .60) + n, .10, (0, 0, -s), ta - a)
        rr = [(s * .585, Y, .12), (s * .48, Y, .42)]; slab(rr[0], rr[1], .20, .16, .02); 
    slab((-.48, Y, .42), (-.12, Y, .53), .16, .14, .02); slab((.12, Y, .53), (.48, Y, .42), .14, .16, .02); slab((-.12, Y, .53), (.12, Y, .53), .14, .14, .02); b.lathe((0, .045, 0), (0, 1, 0), [(0, .53), (.022, .53)], 24, "OliveDk", False)
    b.ext([(-.52, .045, .10), (-.60, .045, .10), (-.50, .045, .45), (-.12, .045, .56), (.12, .045, .56), (.50, .045, .45), (.60, .045, .10), (.52, .045, .10)] + [(.50 * math.sin(math.radians(a)), .045, .50 * math.cos(math.radians(a))) for a in range(75, -76, -15)], (0, .024, 0), "OliveDk", .006)
    slab((-.125, Y, -.975), (.125, Y, -.975), .16, .16, .01)                                                             # yarigin alti
    # acik kapak (arkaya yatik)
    with b.at((0, .10, .60), 0, -24):
        b.ext([(x, 0, z) for x, z in ((-.30, 0), (.30, 0), (.38, .10), (.38, .28), (.26, .40), (-.26, .40), (-.38, .28), (-.38, .10))], (0, .024, 0), O, .008); b.ext([(-.24, .024, .07), (.24, .024, .07), (.24, .024, .32), (-.24, .024, .32)], (0, .016, 0), "Canvas", .01); [b.box((s * .20, 0, -.01), (.10, .05, .05), "Steel", b=.01) for s in (-1, 1)]
    # ayak platformu: halkaya asili
    b.lathe((0, FEET[1], .06), (0, 1, 0), [(-.022, .33), (0, .33), (0, .001)], 20, "Steel"); [b.tube([(s * .415, -.05, .06), (s * .40, -.60, .06), (s * .315, FEET[1] - .01, .06)], .013, 5, "Steel", False) for s in (-1, 1)]; [b.seam((x, FEET[1], -.2), (x, FEET[1], .32), (0, 1, 0), .010, fa=(1, 0, .3)) for x in (-.2, -.1, 0, .1, .2)]
    # silah ayagi: kaide + catal
    b.lathe((0, .07, pz), (0, 1, 0), [(0, .085), (.03, .085), (.045, .05), (.15, .042), (.165, .055), (.19, .055)], 14, "Steel"); [b.box((s * .068, .345, pz), (.018, .20, .070), "Steel", b=.006) for s in (-1, 1)]; b.box((0, .262, pz), (.15, .022, .070), "Steel", b=.006); [b.lathe((s * .076, py, pz), (s, 0, 0), [(0, .030), (.014, .026)], 10, "Steel") for s in (-1, 1)]
    [b.ext([(s * .02 - .008, .07, pz + .16), (s * .02 - .008, .07, pz + .04), (s * .02 - .008, .19, pz + .035)], (.016, 0, 0), "Steel", .003) for s in (-1, 1)]
    return b.done("SM_Veh_Patrol_Turret")


# ================================================================ silah (orijin: yunuslama pivotu; namlu -Z)
def gun():
    b = B(); G = "Gun"
    b.box((0, .010, -.075), (.078, .125, .62), G, b=.007); b.box((0, .078, -.13), (.070, .022, .34), G, b=.007); b.box((0, .084, .09), (.060, .014, .11), G, b=.004)
    for s in (-1, 1):
        n = (s, 0, 0); X = s * .039; b.screws((X, -.035, -.34), (X, -.035, .20), 7, n, .007); b.screws((X, .055, -.36), (X, .055, .20), 5, n, .006); b.loop([(X, -.015, .0), (X, -.015, .17), (X, .035, .17), (X, .035, .0)], n, .005); b.seam((X, .068, -.38), (X, .068, .22), n, .004)
    b.text("HD-50  NO 0417", (.039, .012, .085), .022, (0, 0, -1), (0, 1, 0), fb=(0, 0, 0), fa=(0, 1, .4)); b.text("ATIM YONU", (-.039, .012, .085), .018, (0, 0, 1), (0, 1, 0), fb=(.8, 0, 0))
    b.box((-.043, -.030, -.10), (.012, .036, .13), "Dark", b=.003)                                                        # kovan atma agzi
    # namlu kundagi (delikli) + namlu + alev gizleyen
    b.box((0, .010, -.41), (.066, .090, .08), G, b=.012); b.lathe((0, 0.0, -.44), (0, 0, -1), [(0, .040), (.24, .040), (.25, .034), (.25, .022)], 16, G, False)
    for k in range(4):
        for a in range(8): q = (a + .5 * (k % 2)) * TAU / 8; n = V((math.cos(q), math.sin(q), 0)); b.mark(b.ring((n * .040 + V((0, 0, -.475 - k * .052)), n), .0115, 10), n, (0, 1, 0), (0, 1, 0), .002)
    b.lathe((0, 0, -.68), (0, 0, -1), [(0, .024), (.05, .0225), (.40, .0185), (.40, .026), (.42, .027), (.44, .023), (.50, .030), (.54, .031), (.54, .017), (.48, .012, "Dark"), (.48, .001, "Dark")], 14, G, False)
    b.tube([(.0, .022, -.80), (.045, .055, -.80), (.06, .06, -.80), (.06, .06, -.92), (.045, .055, -.92), (0, .022, -.92)], .009, 6, "Dark", False); b.box((0, .037, -1.09), (.010, .036, .022), G, b=.002)
    # gez, kapak mandali
    b.box((0, .100, .07), (.036, .026, .05), G, b=.004); b.box((0, .135, .085), (.032, .055, .008), G, b=.002); b.mark(b.ring(((0, .140, .089), (0, 0, 1)), .008, 8), (0, 0, 1), (0, 1, 0), (0, 1, 0), .001)
    # besleme: tepsi, serit, sandik
    b.box((.062, .030, -.115), (.055, .014, .110), G, b=.004); b.box((.062, .080, -.115), (.055, .012, .10), G, b=.004)
    b.box((0, -.072, -.08), (.060, .040, .34), "Steel", b=.008); b.box((0, -.070, .0), (.10, .05, .055), "Steel", b=.008); b.box((.09, -.072, -.13), (.13, .024, .07), "Steel", b=.004); b.box((.150, -.10, -.13), (.012, .10, .10), "Steel", b=.003)
    cx, cw = .205, .115; b.box((cx, -.075, -.06), (cw, .165, .230), "OliveDk", b=.008); b.box((cx + .004, .008, .012), (cw + .012, .014, .095), "OliveDk", b=.004); [b.box((cx, -.11 + i * .07, -.06), (cw + .008, .010, .236), "OliveDk", b=.003) for i in range(2)]
    b.box((cx + .062, -.02, -.03), (.012, .06, .05), "Steel", b=.003); b.text("12.7", (cx + cw / 2 + .004, -.070, -.125), .036, (0, 0, -1), (0, 1, 0), fb=(0, 0, 1)); b.text("100 ADET", (cx, -.075, .0555), .020, (1, 0, 0), (0, 1, 0), fb=(0, 0, 1))
    path = [(.232, -.012), (.226, .022), (.206, .046), (.180, .060), (.153, .066), (.126, .066), (.100, .062), (.075, .056), (.050, .052)]
    for i, (x, y) in enumerate(path):
        z = -.045; b.lathe((x, y, z), (0, 0, -1), [(0, .0095), (.004, .0105), (.075, .0098), (.088, .0068), (.100, .0066)], 7, "Brass"); b.lathe((x, y, z - .10), (0, 0, -1), [(0, .0062), (.018, .0048), (.036, .001)], 6, "Copper", False)
        if i: q = path[i - 1]; m = ((x + q[0]) / 2, (y + q[1]) / 2, z - .034); b.box(m, (.020, .013, .030), "Dark", (0, 0, math.degrees(math.atan2(y - q[1], x - q[0]))), .002)
    # arka levha ve iki kurek kabza
    b.box((0, .010, .245), (.088, .140, .022), G, b=.006)
    for y in (-.056, .060): b.box((0, y + (.0 if y < 0 else 0), .285), (.040, .016, .075), G, b=.004); b.box((0, y, .325), (.178, .016, .026), G, b=.005)
    for x, _, z in GRIP: b.lathe((x, -.052, z), (0, 1, 0), [(0, .014), (.012, .0175), (.035, .0165), (.055, .0185), (.075, .0165), (.098, .0175), (.108, .014)], 10, "Rubber")
    return b.done("SM_Veh_Patrol_Gun")


def trigger():
    """Kelebek tetik: orijin mili (silah pivotuna gore TRIG); basinca +X etrafinda ~8 derece one doner."""
    b = B(); b.box((0, .0, .0), (.030, .05, .016), "Steel", b=.004)
    for s in (-1, 1): b.box((s * .032, .010, .004), (.040, .030, .010), "Steel", b=.004)
    return b.done("Gun_Trigger")


def charger():
    """Kurma kolu (sag yan): orijin kolun kendisi; +Z yonunde 0.14 m kayar."""
    b = B(); b.box((-.006, 0, .0), (.012, .022, .07), "Steel", b=.003); b.lathe((-.010, 0, .02), (-1, 0, 0), [(0, .009), (.03, .008), (.032, .013), (.070, .014), (.074, .009)], 10, "Dark"); return b.done("Gun_ChargingHandle")


TRIG, CHRG = (0, .004, .285), (-.040, .030, -.02)
PARTS = [("Body", body), ("Wheel", wheel), ("Turret", turret), ("Gun", gun), ("Trigger", trigger), ("Charger", charger)]
AT = {"Body": (0, 0, 0), "Wheel": WHEELS[1], "Turret": TURRET}; AT["Gun"] = tuple(V(TURRET) + V(PIVOT)); AT["Trigger"] = tuple(V(AT["Gun"]) + V(TRIG)); AT["Charger"] = tuple(V(AT["Gun"]) + V(CHRG))


# ================================================================ temizlik, UV, bake
def cull(o, block, keep_dark=False):
    """Hicbir yerden gorunmeyen (govdenin icinde kalan) yuzleri siler: ucgen ve atlas alani kazanir."""
    trees = []
    for x in block: bm = bmesh.new(); bm.from_mesh(x.data); bm.transform(x.matrix_world); trees.append(BVHTree.FromBMesh(bm)); bm.free()
    r = random.Random(1); D = []
    while len(D) < 90:
        d = V((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)))
        if d.length > .01: D.append(d.normalized())
    bm = bmesh.new(); bm.from_mesh(o.data); M = o.matrix_world; dead = []
    for f in bm.faces:
        a, e, g = (v.co for v in f.verts); k = min(14, max(2, math.ceil(max((a - e).length, (e - g).length, (g - a).length) / .045))); P = [a + (e - a) * ((i + 1 / 3) / k) + (g - a) * ((j + 1 / 3) / k) for i in range(k) for j in range(k - i)]; n = (M.to_3x3() @ f.normal).normalized(); vis = False
        for p in P:
            p = M @ p + n * .0015
            for d in D:
                if d.dot(n) < .03: continue
                if all(t.ray_cast(p, d, 12)[0] is None for t in trees): vis = True; break
            if vis: break
        if not vis: dead.append(f)
    k = len(dead)
    # sekil normallerini koru: silmeden once ozel normaller mesh'te; bmesh silmede kaybolmasin diye maske ile sil
    idx = {f.index for f in dead}; bm.free(); me = o.data
    if not idx: return 0
    nr = [me.corner_normals[i].vector.copy() for p in me.polygons if p.index not in idx for i in p.loop_indices]
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.faces[i] for i in idx], context="FACES"); bm.to_mesh(me); bm.free()
    me.normals_split_custom_set([tuple(n) for n in nr]); return k


def triangulate(o):
    m = o.modifiers.new("Ucgen", "TRIANGULATE"); m.min_vertices = 4;  m.keep_custom_normals = True; me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); old, nm = o.data, o.data.name; o.modifiers.clear(); o.data = me; bpy.data.meshes.remove(old); me.name = nm
    bad = [p.index for p in me.polygons if p.area < 1e-9]                                                                  # sifir alanli kirintilar
    if bad: nr = [me.corner_normals[i].vector.copy() for p in me.polygons if p.area >= 1e-9 for i in p.loop_indices]; bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.faces[i] for i in bad], context="FACES"); bm.to_mesh(me); bm.free(); me.normals_split_custom_set([tuple(n) for n in nr])


def select(obs):
    for o in bpy.context.view_layer.objects: o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]


def unwrap(obs):
    for o in obs: o.data.uv_layers.new(name="UVMap")
    select(obs); ed = lambda m: bpy.ops.object.mode_set(mode=m)
    ed("EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0., area_weight=0., correct_aspect=True, scale_to_bounds=False); bpy.ops.uv.select_all(action="SELECT"); bpy.ops.uv.average_islands_scale(); ed("OBJECT")
    IN = {"SM_Veh_Patrol_Gun": 1.9, "Gun_Trigger": 1.5, "Gun_ChargingHandle": 1.5, "SM_Veh_Patrol_Turret": 1.2, "SM_Veh_Patrol_Wheel": 1.15}
    for o in obs:                                                                                                         # onemli yuzlere daha cok piksel: ada basina olcek
        me = o.data; bm = bmesh.new(); bm.from_mesh(me); uv = bm.loops.layers.uv[0]; seen = set(); base = IN.get(o.name, 1.); names = [m.name for m in me.materials]; bm.faces.ensure_lookup_table()
        for f0 in bm.faces:
            if f0.index in seen: continue
            st, isl = [f0], []; seen.add(f0.index)
            while st:
                f = st.pop(); isl.append(f)
                for l in f.loops:
                    for m in l.edge.link_loops:
                        g = m.face
                        if g.index in seen: continue
                        a, c = (l, l.link_loop_next), (m.link_loop_next, m)
                        if all((x[uv].uv - y[uv].uv).length < 1e-5 for x, y in zip(a, c)): seen.add(g.index); st.append(g)
            ar = sum(f.calc_area() for f in isl) or 1e-9; dn = sum(f.normal.z * f.calc_area() for f in isl) / ar; mt = names[isl[0].material_index]; k = base
            if o.name.endswith("Body") and (dn < -.6 or mt in ("Dark", "Inside")): k *= .45
            if mt == "Inside": k *= .8
            if k != 1:
                for f in isl:
                    for l in f.loops: l[uv].uv *= k
        bm.to_mesh(me); bm.free()
    select(obs); ed("EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.select_all(action="SELECT"); bpy.ops.uv.pack_islands(rotate=True, rotate_method="CARDINAL", margin_method="FRACTION", margin=.0012, shape_method="CONCAVE"); ed("OBJECT")
    a3 = au = 0.
    for o in obs:
        uv = o.data.uv_layers[0].data
        for p in o.data.polygons: a, b, c = (uv[i].uv for i in p.loop_indices); au += abs((b - a).cross(c - a)) / 2; a3 += p.area
    print("UV doluluk %", round(100 * au, 1), "ortalama piksel/m", round(math.sqrt(au / a3) * SIZE), flush=True); return math.sqrt(a3 / au) / SIZE


def lin(c): return tuple(x ** 2.2 for x in c)


def bake_mat(name):
    base, met, smo, wc, wm, ws = SPEC[name]; mt = bpy.data.materials.new("BK_" + name); mt.use_nodes = True; nt = mt.node_tree; nt.nodes.clear(); N, L = nt.nodes, nt.links.new
    def put(s, v):
        if hasattr(v, "node"): L(v, s)
        else: s.default_value = v
    def M(op, a, b=0., c=0., clamp=False):
        n = N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b, c)): put(n.inputs[i], v)
        return n.outputs[0]
    def step(v, lo, hi): n = N.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"; put(n.inputs["Value"], v); n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = lo, hi; return n.outputs[0]
    def mix(f, a, b): n = N.new("ShaderNodeMix"); n.data_type = "RGBA"; put(n.inputs[0], f); put(n.inputs[6], (*a, 1) if isinstance(a, tuple) else a); put(n.inputs[7], (*b, 1) if isinstance(b, tuple) else b); return n.outputs[2]
    def lp(f, a, b): return M("ADD", M("MULTIPLY", b, f), M("MULTIPLY", a, M("SUBTRACT", 1., f)))
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    def noise(sc, det=4., ro=.55, st=None):
        v = co
        if st: mp = N.new("ShaderNodeMapping"); L(co, mp.inputs["Vector"]); mp.inputs["Scale"].default_value = st; v = mp.outputs[0]
        n = N.new("ShaderNodeTexNoise"); L(v, n.inputs["Vector"]); n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = sc, det, ro; return n.outputs[0]
    geo = N.new("ShaderNodeNewGeometry"); bv = N.new("ShaderNodeBevel"); bv.samples = 8; bv.inputs["Radius"].default_value = .004 if name not in ("Gun", "Brass", "Copper") else .0015; dt = N.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; L(bv.outputs[0], dt.inputs[0]); L(geo.outputs["Normal"], dt.inputs[1])
    def ao(d, s=16): n = N.new("ShaderNodeAmbientOcclusion"); n.samples = s; n.only_local = True; n.inputs["Distance"].default_value = d; return n.outputs["AO"]
    near, far = ao(.03), ao(.30); big, mid, fine = noise(2.2, 4), noise(11, 5, .6), noise(70, 6, .65); soft = name in ("Rubber", "Canvas", "Glass", "Tan", "Dark")
    edge = M("MULTIPLY", step(M("SUBTRACT", 1., dt.outputs["Value"]), .015, .10), step(near, .55, .85)); W = M("MULTIPLY", edge, step(M("MULTIPLY_ADD", fine, .6, M("MULTIPLY", mid, .4)), .47, .60))
    scr = M("MULTIPLY", step(noise(1., 2, .5, (9, 260, 210)), .70, .76), step(mid, .52, .66)); W = M("MULTIPLY", M("MAXIMUM", W, M("MULTIPLY", scr, 0. if soft else .45)), .35 if soft else .85, clamp=True)
    mud = N.new("ShaderNodeAttribute"); mud.attribute_name = "mud"; mud = mud.outputs["Fac"]; upz = N.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"], upz.inputs[0]); upz = upz.outputs[2]
    splash = step(M("ADD", mud, M("MULTIPLY", M("SUBTRACT", M("MULTIPLY_ADD", mid, .55, M("MULTIPLY", fine, .45)), .5), 1.5)), .32, .92)                        # altta camur
    cav = M("MULTIPLY", M("SUBTRACT", 1., step(near, .35, .9)), step(mid, .30, .62)); film = M("MULTIPLY", step(upz, .2, .95), step(big, .36, .68)); streak = M("MULTIPLY", step(noise(1., 3, .5, (26, 26, 1.6)), .54, .72), M("SUBTRACT", 1., step(M("ABSOLUTE", upz), .3, .7)))
    k = {"Glass": .9, "Brass": .3, "Copper": .3, "Gun": .55, "Inside": .5}.get(name, 1.); dust = M("MULTIPLY", M("MAXIMUM", M("MAXIMUM", M("MULTIPLY", splash, .80), M("MULTIPLY", cav, .50)), M("MAXIMUM", M("MULTIPLY", film, .19), M("MULTIPLY", streak, .15))), k, clamp=True)
    hsv = N.new("ShaderNodeHueSaturation"); hsv.inputs["Color"].default_value = (*lin(base), 1); put(hsv.inputs["Value"], M("MULTIPLY_ADD", big, .55, M("MULTIPLY_ADD", mid, .28, .60)))
    col = mix(W, hsv.outputs[0], lin(wc)); col = mix(dust, col, lin((.43, .375, .285))); shade = M("MULTIPLY_ADD", step(far, .0, .75), .45, .55); sc = N.new("ShaderNodeVectorMath"); sc.operation = "SCALE"; L(col, sc.inputs[0]); put(sc.inputs["Scale"], shade)
    me = M("MULTIPLY", lp(W, met, wm), M("SUBTRACT", 1., dust)); sm = lp(dust, lp(W, M("MULTIPLY_ADD", M("SUBTRACT", mid, .5), .22, smo), ws), .10)
    bp = N.new("ShaderNodeBump"); L(bv.outputs[0], bp.inputs["Normal"])
    if name == "Canvas": h, d, s = M("ADD", noise(9, 4), M("MULTIPLY", noise(1., 2, .5, (5, 40, 40)), .8)), .012, .7
    elif name in ("Glass", "Lens", "Red", "Lamp", "LightRed"): h, d, s = 0., .001, 0.
    elif name == "Rubber": h, d, s = noise(120, 3), .002, .5
    else: h, d, s = M("ADD", M("MULTIPLY", noise(3.2, 2), 6.), noise(260, 2)), .0016, .45                                  # hafif dalgali sac + boya dokusu
    put(bp.inputs["Height"], h); bp.inputs["Distance"].default_value, bp.inputs["Strength"].default_value = d, s
    out = N.new("ShaderNodeOutputMaterial"); out.name = "OUT"; e1, e2 = N.new("ShaderNodeEmission"), N.new("ShaderNodeEmission"); e1.name, e2.name = "E_col", "E_mask"; L(sc.outputs[0], e1.inputs[0]); cb = N.new("ShaderNodeCombineColor"); [put(q, x) for q, x in zip(cb.inputs, (me, M("MULTIPLY", far, M("MULTIPLY_ADD", near, .5, .5)), sm))]; L(cb.outputs[0], e2.inputs[0])
    df = N.new("ShaderNodeBsdfDiffuse"); df.name = "E_nrm"; L(bp.outputs[0], df.inputs["Normal"]); im = N.new("ShaderNodeTexImage"); im.name = "IMG"; N.active = im; return mt


def pix(im): n = im.size[0]; a = np.empty(n * n * 4, np.float32); im.pixels.foreach_get(a); return np.nan_to_num(a.reshape(n, n, 4))


def dilate(a, mask, n=10):
    a, m = a * mask[..., None], mask.astype(np.float32); S = [(slice(None, -2), slice(1, -1)), (slice(2, None), slice(1, -1)), (slice(1, -1), slice(None, -2)), (slice(1, -1), slice(2, None)), (slice(None, -2), slice(None, -2)), (slice(2, None), slice(2, None)), (slice(None, -2), slice(2, None)), (slice(2, None), slice(None, -2))]
    for _ in range(n): P, Q = np.pad(a, ((1, 1), (1, 1), (0, 0))), np.pad(m, 1); sa, sm = sum(P[s] for s in S), sum(Q[s] for s in S); new = (m == 0) & (sm > 0); a[new] = sa[new] / sm[new][:, None]; m[new] = 1
    return a


def blur(a, n):
    for _ in range(n): p = np.pad(a, 1, mode="edge"); a = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4 * a) / 8
    return a


def save(name, rgb, alpha=None, srgb=False):
    d = os.path.join(OUT, "Textures"); os.makedirs(d, exist_ok=True); rgb = np.clip(rgb, 0, 1)
    if srgb: rgb = np.where(rgb <= .0031308, rgb * 12.92, 1.055 * np.power(np.maximum(rgb, 1e-8), 1 / 2.4) - .055)
    im = bpy.data.images.new(name, SIZE, SIZE, alpha=alpha is not None, is_data=not srgb); im.alpha_mode = "CHANNEL_PACKED"; a = np.ones((SIZE, SIZE, 4), np.float32); a[..., :3] = rgb
    if alpha is not None: a[..., 3] = np.clip(alpha, 0, 1)
    im.pixels.foreach_set(a.ravel()); im.filepath_raw = os.path.join(d, name + ".png"); im.file_format = "PNG"; im.save(); bpy.data.images.remove(im)


def bake(obs, m_px):
    sc = bpy.context.scene; sc.render.engine = "CYCLES"
    try:
        p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "OPTIX"; p.get_devices()
        for d in p.devices: d.use = d.type != "CPU"
        sc.cycles.device = "GPU"
    except Exception as ex: print("GPU yok:", ex)
    sc.cycles.use_denoising = False; mats = {n: bake_mat(n) for n in SPEC}; org = {}
    for i, o in enumerate(obs):
        org[o] = [m.name for m in o.data.materials]; [o.data.materials.__setitem__(j, mats[n]) for j, n in enumerate(org[o])]; o.location.x += i * 20          # birbirini golgelemesin
        at = o.data.attributes.new("mud", "FLOAT", "POINT"); z = np.array([v.co.z for v in o.data.vertices]); at.data.foreach_set("value", np.clip(1.02 - z * .92, 0, 1).astype(np.float32) if o.name.endswith("Body") else np.full(len(z), .50 if o.name.endswith("Wheel") else .0, np.float32))
    def img(k=1): return bpy.data.images.new("bk", SIZE * k, SIZE * k, alpha=True, float_buffer=True, is_data=True)
    def use(im, nd=None):
        for m in mats.values():
            n = m.node_tree.nodes; n["IMG"].image = im; n.active = n["IMG"]
            if nd: m.node_tree.links.new(n[nd].outputs[0], n["OUT"].inputs[0])
    res = {}
    for key, nd, ty, s in (("col", "E_col", "EMIT", 40), ("mask", "E_mask", "EMIT", 40), ("nrm", "E_nrm", "NORMAL", 32)):
        im = img(); im.generated_color = (0, 0, 0, 0); use(im, nd); sc.cycles.samples = s; select(obs); bpy.ops.object.bake(type=ty, margin=0, use_clear=True, normal_space="TANGENT"); a = pix(im); res[key], mask = a[..., :3], a[..., 3] > .5; bpy.data.images.remove(im); print("BAKE", key, round(100 * float(mask.mean()), 1), flush=True)
    fm = bpy.data.materials.new("BK_float"); fm.use_nodes = True; nt = fm.node_tree; nt.nodes.clear(); at, em, o_ = nt.nodes.new("ShaderNodeAttribute"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(at.outputs["Color"], em.inputs[0]); nt.links.new(em.outputs[0], o_.inputs[0]); fl = []
    for o in obs:
        me = bpy.data.meshes[o["fl"]]
        if me.polygons: me.materials.append(fm); f = bpy.data.objects.new("_fl", me); sc.collection.objects.link(f); f.matrix_world = o.matrix_world; f.location = o.location; fl.append((o, f))
    sc.cycles.samples = 16
    for key in ("fa", "fb"):
        at.attribute_name = key; im = img(2); use(im); acc = np.zeros((SIZE * 2, SIZE * 2, 3), np.float32)
        for lo, f in fl: select([lo, f]); bpy.ops.object.bake(type="EMIT", margin=0, use_clear=True, use_selected_to_active=True, cage_extrusion=.0045, max_ray_distance=.0075); acc = np.maximum(acc, pix(im)[..., :3])
        res[key] = np.clip((acc[::2, ::2] + acc[1::2, ::2] + acc[::2, 1::2] + acc[1::2, 1::2]) / 4, 0, 1); bpy.data.images.remove(im)
    for _, f in fl: bpy.data.objects.remove(f)
    pos, neg, stl = (res["fa"][..., i] for i in range(3)); wht, drk, yel = (res["fb"][..., i:i + 1] for i in range(3)); h = blur(pos * .0045 - neg * .0045, 1); gy, gx = np.gradient(h / m_px); n = res["nrm"] * 2 - 1; n[..., 0] -= gx; n[..., 1] -= gy; n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
    n = dilate(n, mask); n[~n.any(axis=2)] = (0, 0, 1); n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6); save("T_Humvee_Normal", n * .5 + .5)
    col, met, ao, smo = res["col"], res["mask"][..., 0], res["mask"][..., 1], res["mask"][..., 2]; s = stl[..., None] * .6; col = col * (1 - s) + np.array(lin((.42, .41, .38))) * s; met = met * (1 - stl * .6) + .5 * stl; cav = np.clip(neg, 0, 1); halo = np.clip(blur(np.maximum(neg, pos), 5) - np.maximum(neg, pos), 0, 1); col = col * (1 - .62 * cav[..., None]) * (1 - .30 * halo[..., None])
    r = np.random.default_rng(4); w = blur(np.kron(r.random((SIZE // 4, SIZE // 4)), np.ones((4, 4))), 3) * .6 + blur(r.random((SIZE, SIZE)), 1) * .4; worn = np.clip((w - .33) * 7, 0, 1)[..., None]                     # sablon boya yer yer dokulmus
    pc = np.clip(wht + yel + drk, 0, 1) * (.25 + .65 * worn); pc = np.maximum(pc, drk); col = col * (1 - pc) + pc * (wht * np.array(lin((.60, .60, .53))) + yel * np.array(lin((.62, .46, .10))) + drk * .006); met = met * (1 - pc[..., 0]); smo = np.clip(smo * (1 - .5 * cav), 0, 1); ao = np.clip(ao, 0, 1) * (1 - .5 * cav)
    save("T_Humvee_BaseColor", dilate(col, mask), srgb=True); k = dilate(np.stack([np.clip(met, 0, 1), ao, smo], 2), mask); a = k[..., 2].copy(); k[..., 2] = 0; save("T_Humvee_Mask", k, a)
    for i, o in enumerate(obs): [o.data.materials.__setitem__(j, bpy.data.materials[q]) for j, q in enumerate(org[o])]; o.location.x -= i * 20; o.data.attributes.remove(o.data.attributes["mud"])


def atlas_mat():
    """Bake sonrasi tek malzeme (onizleme de bunu kullanir)."""
    m = bpy.data.materials.get(NAME) or bpy.data.materials.new(NAME); m.use_nodes = True; m.use_backface_culling = True; t = m.node_tree; t.nodes.clear(); N, L = t.nodes, t.links.new; bs, o = N.new("ShaderNodeBsdfPrincipled"), N.new("ShaderNodeOutputMaterial"); L(bs.outputs[0], o.inputs[0]); im = {}
    for k in ("BaseColor", "Normal", "Mask"):
        i = N.new("ShaderNodeTexImage"); p = os.path.join(OUT, "Textures", f"T_Humvee_{k}.png")
        if not os.path.exists(p): return m
        i.image = bpy.data.images.load(p, check_existing=True); i.image.reload(); i.image.alpha_mode = "CHANNEL_PACKED"; i.image.colorspace_settings.name = "sRGB" if k == "BaseColor" else "Non-Color"; im[k] = i
    s = N.new("ShaderNodeSeparateColor"); L(im["Mask"].outputs[0], s.inputs[0]); ao = N.new("ShaderNodeMix"); ao.data_type = "RGBA"; ao.blend_type = "MULTIPLY"; ao.inputs[0].default_value = .6; L(im["BaseColor"].outputs[0], ao.inputs[6]); c = N.new("ShaderNodeCombineColor"); [L(s.outputs[1], x) for x in c.inputs]; L(c.outputs[0], ao.inputs[7]); L(ao.outputs[2], bs.inputs["Base Color"]); L(s.outputs[0], bs.inputs["Metallic"])
    r = N.new("ShaderNodeMath"); r.operation = "SUBTRACT"; r.inputs[0].default_value = 1; L(im["Mask"].outputs[1], r.inputs[1]); L(r.outputs[0], bs.inputs["Roughness"]); n = N.new("ShaderNodeNormalMap"); L(im["Normal"].outputs[0], n.inputs["Color"]); L(n.outputs[0], bs.inputs["Normal"]); return m


def finish(o):
    me = o.data; old = [m.name for m in me.materials]; use = [k for k in KEEP if k in old]; idx = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", idx); new = np.array([1 + use.index(n) if n in use else 0 for n in old])[idx]; me.materials.clear(); me.materials.append(atlas_mat()); [me.materials.append(bpy.data.materials[k]) for k in use]; me.polygons.foreach_set("material_index", new.astype(np.int32)); me.update()


# ================================================================ disa aktarim
def fbx(objs, name):
    select(objs); bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, object_types={"MESH", "EMPTY"}, apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y", bake_space_transform=True, mesh_smooth_type="OFF", use_mesh_modifiers=True, path_mode="STRIP", bake_anim=False)


def build():
    H.reset(); [bpy.data.materials.new(n) for n in SPEC if n not in bpy.data.materials]; O = {}
    for k, f in PARTS: O[k] = f(); O[k].location = U(*AT[k])
    bpy.context.view_layer.update(); [triangulate(o) for o in O.values()]; print("SILINEN gizli yuz", {k: cull(O[k], [O[k]]) for k in ("Body", "Turret", "Gun")}, flush=True); obs = list(O.values())
    T = {k: len(o.data.polygons) for k, o in O.items()}; tot = sum(T.values()) + 3 * T["Wheel"]; dim = {}
    for k, o in O.items(): P = [(-v.co.x, v.co.z, -v.co.y) for v in o.data.vertices]; dim[k] = [[round(min(p[i] for p in P), 3), round(max(p[i] for p in P), 3)] for i in range(3)]; print("PARCA", k, "ucgen", T[k], "sinir xyz", dim[k], "bozuk", sum(p.area < 1e-9 for p in o.data.polygons), flush=True)
    print("TOPLAM ucgen", tot, flush=True); m_px = unwrap(obs)
    for o in obs: o.location = (0, 0, 0)
    if "--no-bake" not in A: bake(obs, m_px)
    [finish(o) for o in obs]; bpy.context.view_layer.update()
    # bos nesneler ve hareketli alt parcalar, FBX
    for k in ("Body", "Turret", "Gun"):
        kids = []
        for n, p in POINTS[k].items(): e = bpy.data.objects.new(n, None); e.empty_display_size = .05; bpy.context.scene.collection.objects.link(e); e.parent = O[k]; e.location = U(*p); kids.append(e)
        if k == "Gun": O["Trigger"].parent = O["Charger"].parent = O[k]; O["Trigger"].location, O["Charger"].location = U(*TRIG), U(*CHRG); kids += [O["Trigger"], O["Charger"]]
        fbx([O[k]] + kids, O[k].name)
    fbx([O["Wheel"]], O["Wheel"].name)
    pf = lambda p: [round(-p[0], 4) + 0., round(p[1], 4), round(-p[2], 4) + 0.]; fw = lambda p: [round(x, 4) for x in p]; add = lambda *q: tuple(sum(x) for x in zip(*q))
    pt = lambda p: {"prefab": pf(p), "model": fw(p)}
    J = {"note": "prefab = arac/taret/silah Empty'sine gore yerel konum (on yuz +Z, sag +X); model = FBX mesh uzayi (on yuz -Z, Turned(180) altinda).", "triangles": {**T, "total_with_4_wheels": tot}, "bounds_model": dim, "wheelRadius": WHEEL_R,
         "wheels": [pf(p) for p in (WHEELS[1], WHEELS[0], WHEELS[3], WHEELS[2])], "turret": {"parent": "Body", **pt(TURRET)}, "gun": {"parent": "Turret", **pt(PIVOT)}, "muzzle": {"parent": "Gun", **pt(MUZZLE)}, "points": {k: {n: pt(p) for n, p in q.items()} for k, q in POINTS.items()},
         "moving": {"Gun_Trigger": {"parent": "Gun", **pt(TRIG), "motion": "yerel X etrafinda 8 derece"}, "Gun_ChargingHandle": {"parent": "Gun", **pt(CHRG), "motion": "geriye 0.14 m (prefab -Z)"}},
         "gunner": {"faces": "prefab +Z (silahla ayni yon)", "ring_inner_diameter": 2 * RI, "ring_top_above_feet": round(.045 - FEET[1], 3), "grip_height_above_feet": round(PIVOT[1] - FEET[1], 3)}}
    J["points_at_rest_in_vehicle_prefab"] = {n: pf(add(AT[k], p)) for k, q in POINTS.items() for n, p in q.items()}
    json.dump(J, open(os.path.join(OUT, "humvee_points.json"), "w", encoding="utf-8"), indent=1); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "humvee.blend"), compress=True)


# ================================================================ onizleme ve carpisma sinavi
def preview():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, "humvee.blend")); O = {k: bpy.data.objects[n] for k, n in (("Body", "SM_Veh_Patrol_Body"), ("Wheel", "SM_Veh_Patrol_Wheel"), ("Turret", "SM_Veh_Patrol_Turret"), ("Gun", "SM_Veh_Patrol_Gun"), ("Trigger", "Gun_Trigger"), ("Charger", "Gun_ChargingHandle"))}
    sc = bpy.context.scene; F = os.path.join(OUT, "previews"); os.makedirs(F, exist_ok=True); want = (arg("--shots") or "").split(",") if arg("--shots") else None; atlas_mat()
    for n, c in {**H.SLOTS, **BB["NEW"]}.items():
        if n not in bpy.data.materials: bpy.data.materials.new(n)
    G = BB["garage"](); BB["materials"](); D = {"garage": G}
    bpy.data.materials["Lamp"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = .7; bpy.data.materials["LightRed"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = .8
    def imp(p): a = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=p); return [o for o in bpy.data.objects if o not in a]
    for k in ("Body", "Wheel", "Turret", "Gun"):
        o = [x for x in imp(os.path.join(H.OUT, "Base", f"SM_Veh_Patrol_{k}.fbx")) if x.type == "MESH"][0]; o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4); D["old" + k] = o
        for s in o.material_slots: s.material = bpy.data.materials[s.material.name.split(".")[0]]
    # oyunun askeri: ayaklar GunnerFeet'te, eller kabzalarda (kaba IK)
    A_ = os.path.join(H.ROOT, "Assets", "Art", "Characters", "Operators"); new = imp(os.path.join(A_, "SK_Operator_HeavyGunner.fbx")); rig = [o for o in new if o.type == "ARMATURE"][0]; man = [o for o in new if o.type == "MESH"][0]
    m = bpy.data.materials.new("asker"); m.use_nodes = True; t = m.node_tree; i = t.nodes.new("ShaderNodeTexImage"); i.image = bpy.data.images.load(os.path.join(A_, "Textures", "T_Operator_HeavyGunner_BaseColor.png")); t.links.new(i.outputs[0], t.nodes["Principled BSDF"].inputs["Base Color"]); t.nodes["Principled BSDF"].inputs["Roughness"].default_value = .75; man.data.materials.clear(); man.data.materials.append(m)
    rig.location = U(*FEET); tg = {}
    for s, g in (("l", GRIP[0]), ("r", GRIP[1])):
        for k in ("w", "f"): tg[s + k] = bpy.data.objects.new("tg", None); sc.collection.objects.link(tg[s + k])
        c = rig.pose.bones["lowerarm_" + s].constraints.new("IK"); c.target = tg[s + "w"]; c.chain_count = 2; c = rig.pose.bones["hand_" + s].constraints.new("DAMPED_TRACK"); c.target = tg[s + "f"]; c.track_axis = "TRACK_Y"
    Gm = lambda pitch: Matrix.Translation(U(*PIVOT)) @ Matrix.Rotation(math.radians(-pitch), 4, "X")                        # Unity: eksi = namlu yukari
    arm = {g.index for g in man.vertex_groups if any(x in g.name for x in ("lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky"))}; poses = {}
    def soldier(pitch):
        if pitch in poses: return poses[pitch]
        for s, g in (("l", GRIP[0]), ("r", GRIP[1])): sx = 1 if g[0] > 0 else -1; tg[s + "w"].location = Gm(pitch) @ U(g[0] + sx * .035, g[1] - .012, g[2] + .085); tg[s + "f"].location = Gm(pitch) @ U(g[0] + sx * .012, g[1], g[2] - .02)
        bpy.context.view_layer.update(); e = man.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = bpy.data.meshes.new_from_object(e); me.transform(man.matrix_world); me.materials.clear(); me.materials.append(m); o = bpy.data.objects.new("man", me); sc.collection.objects.link(o); o.hide_render = True; poses[pitch] = o; return o
    # ---- sinav: taret uzayinda
    def tree(me, M=Matrix.Identity(4), keep=None): vs = [M @ v.co for v in me.vertices]; return BVHTree.FromPolygons(vs, [tuple(p.vertices) for p in me.polygons if keep is None or keep(p)]), vs
    core = {v.index for v in man.data.vertices if sum(g.weight for g in v.groups if g.group in arm) < .3 and (rig.matrix_world.inverted() @ man.matrix_world @ v.co).z > .16}; TT, _ = tree(O["Turret"].data); yoke = lambda p: abs(p.x) < .12 and abs(-p.y - PIVOT[2]) < .12; res = []
    for pit in (-35, -25, -10, 0, 10, 20):
        s = soldier(pit); BT, bv = tree(s.data, keep=lambda p: all(v in core for v in p.vertices)); GT, gv = tree(O["Gun"].data, Gm(pit)); d = min(BT.find_nearest(v)[3] for v in gv); pairs = GT.overlap(TT); gp = O["Gun"].data.polygons; n = sum(1 for a, _ in pairs if not yoke(sum((gv[i] for i in gp[a].vertices), V()) / 3)); sh = min(TT.find_nearest(v)[3] for v in gv if not yoke(v) and v.y > .8)
        fv = [bv[i] for i in core]; res.append({"pitch": pit, "gun_hits_soldier_faces": len(BT.overlap(GT)), "gun_to_soldier_min_m": round(d, 3), "gun_hits_turret_faces_outside_yoke": n, "barrel_to_shield_min_m": round(sh, 3), "soldier_body_hits_turret_faces": len(BT.overlap(TT)), "soldier_body_to_turret_min_m": round(min(TT.find_nearest(q)[3] for q in fv), 3)}); print("SINAV", res[-1], flush=True)
    BO, _ = tree(O["Body"].data, Matrix.Translation(U(*TURRET)).inverted()); s0 = soldier(0); ST, _ = tree(s0.data); GT, _ = tree(O["Gun"].data, Gm(0)); sw = {}
    for y in range(0, 360, 15):
        R = Matrix.Rotation(math.radians(-y), 4, "Z"); sw[y] = (len(BO.overlap(tree(O["Turret"].data, R)[0])), len(BO.overlap(tree(s0.data, R)[0])), len(BO.overlap(tree(O["Gun"].data, R @ Gm(0 if 145 < y < 215 else 20))[0])))
    BG = O["Body"].data; ws = {}
    for lean in (-4, 0, 4):
        BL, _ = tree(BG, Matrix.Rotation(math.radians(lean), 4, "X"))
        for q in WHEELS:
            for st in ((-28, 0, 28) if q[2] < 0 else (0,)): ws[f"{'on' if q[2] < 0 else 'arka'}{'+x' if q[0] > 0 else '-x'} direksiyon {st} yatma {lean}"] = len(BL.overlap(tree(O["Wheel"].data, Matrix.Translation(U(*q)) @ Matrix.Rotation(math.radians(-st - (0 if q[0] > 0 else 180)), 4, "Z"))[0]))
    print("TEKER govdeye degen (aks ucu haric tutulmadi)", ws, flush=True)
    print("DONUS yaw:(taret,asker,silah) govdeye degen", {k: v for k, v in sw.items() if any(v)} or "yok", flush=True); json.dump({"pitch": res, "yaw_hits": {str(k): v for k, v in sw.items() if any(v)}}, open(os.path.join(OUT, "clearance.json"), "w"), indent=1)
    for o in bpy.data.objects: o.hide_render = True
    # ---- sahne
    sc.render.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = 32; sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = .9; sc.render.resolution_x, sc.render.resolution_y = 1080, 760; w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.46, .53, .68, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .85
    g = B0(); g.box((0, -.05, 0), (120, .1, 120), "Concrete", b=0); gr = g.done("zemin"); gr.data.materials[0] = bpy.data.materials["Asphalt"]; l = bpy.data.lights.new("s", "SUN"); l.energy = 4; l.color = (1, .86, .70); l.angle = .03; sun = bpy.data.objects.new("s", l); sc.collection.objects.link(sun); cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; tmp = []
    def put(o, M): c = bpy.data.objects.new("x", o.data); sc.collection.objects.link(c); c.matrix_world = M; tmp.append(c); return c
    base = lambda p, yaw: Matrix.Translation(U(*p)) @ Matrix.Rotation(-math.radians(yaw), 4, "Z"); Tr = lambda p: Matrix.Translation(U(*p)); RZ = lambda a: Matrix.Rotation(-math.radians(a), 4, "Z")
    def car(p=(0, 0, 0), yaw=0, ty=0, pitch=0, gunner=True, steer=0, shell=True):
        M = base(p, yaw); Tu = M @ Tr(TURRET) @ RZ(ty)
        if shell: put(O["Body"], M); [put(O["Wheel"], M @ Tr(q) @ RZ((steer if q[2] < 0 else 0) + (0 if q[0] > 0 else 180))) for q in WHEELS]
        put(O["Turret"], Tu); Gu = Tu @ Gm(pitch); put(O["Gun"], Gu); put(O["Trigger"], Gu @ Tr(TRIG)); put(O["Charger"], Gu @ Tr(CHRG))
        if gunner: put(soldier(pitch), Tu)
    def oldcar(p, yaw=0): M = base(p, yaw); put(D["oldBody"], M); put(D["oldTurret"], M @ Tr(BB["TURRET"])); put(D["oldGun"], M @ Tr(BB["TURRET"]) @ Tr(BB["PIVOT"])); [put(D["oldWheel"], M @ Tr(q) @ RZ(0 if q[0] > 0 else 180)) for q in BB["WHEELS"]]
    def view(d, at, dist, el, lens=50): e, a = math.radians(el), math.radians(d); return tuple(at[i] + dist * (math.sin(a) * math.cos(e), math.sin(e), -math.cos(a) * math.cos(e))[i] for i in range(3)), at, lens
    def fit(): put(G, Matrix.Identity(4)); car((0, .08, -4.4)); return view(0, (0, 1.9, -3.7), 13.5, 7, 50)
    C = (0, 1.15, 0); S = {"front34": lambda: (car(steer=14), view(-36, C, 9.6, 20))[1], "rear34": lambda: (car(ty=0), view(146, C, 9.6, 22))[1], "front": lambda: (car(), view(0, (0, 1.3, 0), 12, 4, 80))[1], "side": lambda: (car(), view(-90, (0, 1.3, -.1), 12, 4, 70))[1], "rear": lambda: (car(), view(180, (0, 1.3, 0), 12, 4, 80))[1], "right34": lambda: (car(ty=50, pitch=8), view(38, C, 9.6, 26))[1],
        "turret": lambda: (car(gunner=False), view(150, (0, 2.2, .1), 4.2, 38, 60))[1], "turret_front": lambda: (car(gunner=False), view(-32, (0, 2.3, -.1), 4.0, 16, 60))[1], "gunner": lambda: (car(), view(128, (0, 2.4, .1), 4.4, 20, 60))[1],
        "gun_up": lambda: (car(shell=False, pitch=-25), view(-90, (0, 2.1, -.2), 7, 0, 70))[1], "gun_level": lambda: (car(shell=False), view(-90, (0, 2.1, -.2), 7, 0, 70))[1], "gun_down": lambda: (car(shell=False, pitch=20), view(-90, (0, 2.1, -.2), 7, 0, 70))[1],
        "game32": lambda: (car((-2.2, 0, 0), 25, 15), oldcar((2.4, 0, 0), 25), view(0, (0, .6, 0), 32, 50, GAME))[2], "game_near": lambda: (car((-2.2, 0, 0), 25, 15), oldcar((2.4, 0, 0), 25), view(0, (0, .6, 0), 14, 50, GAME))[2], "garage": fit, "wheel": lambda: (car(gunner=False), view(-70, (-1, .8, -1.5), 3.4, 14, 50))[1]}
    GAME = 1080 / 760 and 36 / (2 * math.tan(math.radians(FOV / 2)) * 1080 / 760)
    for n, f in S.items():
        if want and n not in want: continue
        eye, at, lens = f(); cam.location = U(*eye); cam.rotation_euler = (U(*at) - U(*eye)).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; sx, sz = (eye[0] - at[0], eye[2] - at[2]); a = math.atan2(sx, sz) + .75; sun.rotation_euler = (-U(math.sin(a) * 8, 9, math.cos(a) * 8)).to_track_quat("-Z", "Y").to_euler()
        gr.hide_render = n.startswith("gun_"); sc.render.filepath = os.path.join(F, n + ".png"); bpy.ops.render.render(write_still=True); [bpy.data.objects.remove(o) for o in tmp]; tmp.clear()


FOV = 45.                                                                    # oyun kamerasi (BuildTestArena)
if "--preview" in A: preview()
else: build()
