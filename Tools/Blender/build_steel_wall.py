"""HordeDefence - moduler demir savunma duvari (iki katli, dikey kalkan kapi).
  blender -b -P Tools/Blender/build_steel_wall.py -- [--preview klasor] [--export [--only Tower]]
Unity uzayi, metre: X duvar boyunca, Y yukari, disari = -Z. Kat dosemeleri y=3 ve y=6; on yuz z=-0.6, arka z=2.4.
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh, hd_env as H
from hd_env import box, cyl
from mathutils import Vector

ST, TR, HZ, RU, DK, LP = range(6); MATS = ["WallSteel", "WallTrim", "Hazard", "Rust", "Dark", "LightRed"]
FRONT, BACK, X0, X1, D1, D2 = -.6, 2.4, 3.55, 14., 1.9, 4.3; N = 5; MW = (X1 - X0) / N
GW, GH = 6., 3.7                                                 # kapi acikligi; iki kanat ust uste kayar
SHIELDS = (-13.5, -10.5, -7.5, -4.5, -1.5, 1.5, 4.5, 7.5, 10.5, 13.5)


def bolts(bm, x0, x1, y0, y1, z, nx, ny, r=.022):
    for i in range(nx):
        for j in range(ny):
            if 0 < i < nx - 1 and 0 < j < ny - 1: continue
            x = x0 + (x1 - x0) * i / max(1, nx - 1); y = y0 + (y1 - y0) * j / max(1, ny - 1); cyl(bm, (x, y, z), (x, y, z - .022), r, r * .8, 6, TR)


def ribbed(bm, xc, y0, y1, z, w, out=-1, mat=ST, pitch=.36):
    """Kivrimli sac panel: duz levha + dikey kaburgalar."""
    box(bm, (xc, (y0 + y1) / 2, z), (w, y1 - y0, .05), mat); n = max(1, int(w / pitch))
    for i in range(n):
        x = xc - w / 2 + (i + .5) * w / n; b = .055
        q = [(x - .12, 0), (x - .07, b), (x + .07, b), (x + .12, 0)]; vs = [[bm.verts.new(H.U(a, y, z + out * (.025 + d))) for a, d in q] for y in (y0 + .06, y1 - .06)]
        fs = [bm.faces.new((vs[0][k], vs[0][k + 1], vs[1][k + 1], vs[1][k])) for k in range(3)] + [bm.faces.new(vs[0]), bm.faces.new(vs[1])]
        for f in fs: f.material_index = mat
        c = H.U(x, (y0 + y1) / 2, z)
        for f in fs:
            f.normal_update()
            if f.normal.dot(f.calc_center_median() - c) < 0: f.normal_flip()


def beam(bm, a, b, w=.14, t=.02, mat=TR):
    """I profil (eksen hizali)."""
    a, b = Vector(a), Vector(b); d = b - a; L = d.length; c = (a + b) / 2; k = max(range(3), key=lambda i: abs(d[i]))
    if k == 1: box(bm, c, (w, L, t), mat); box(bm, (c.x, c.y, c.z - w / 2), (w, L, t), mat); box(bm, (c.x, c.y, c.z + w / 2), (w, L, t), mat); box(bm, c, (t, L, w), mat)
    elif k == 0: box(bm, c, (L, w, t), mat); box(bm, (c.x, c.y - w / 2, c.z), (L, t, w), mat); box(bm, (c.x, c.y + w / 2, c.z), (L, t, w), mat)
    else: box(bm, c, (t, w, L), mat); box(bm, (c.x, c.y - w / 2, c.z), (w, t, L), mat); box(bm, (c.x, c.y + w / 2, c.z), (w, t, L), mat)


def deck(bm, x0, x1, y, z0=-.48, z1=BACK):
    """Izgara doseme: enine citalar + kenar kirisleri."""
    w = z1 - z0; n = 13; L = x1 - x0
    for i in range(n): box(bm, ((x0 + x1) / 2, y - .025, z0 + (i + .5) * w / n), (L, .05, w / n - .035), ST)
    for z in (z0 + .06, (z0 + z1) / 2, z1 - .06): beam(bm, (x0, y - .13, z), (x1, y - .13, z), .13)


def rail(bm, x0, x1, y, z):
    n = max(2, round((x1 - x0) / 2.1) + 1)
    for i in range(n): x = x0 + (x1 - x0) * i / (n - 1); cyl(bm, (x, y, z), (x, y + 1.02, z), .022, n=6, mat=TR)
    for h in (.52, 1.02): cyl(bm, (x0, y + h, z), (x1, y + h, z), .02, n=6, mat=TR)


def shield(bm, x, w):
    """Ust kat mazgali: ustu geriye kirik zirh levhasi + arkadan payanda."""
    y = D2 + 1.04; z = FRONT + .1
    box(bm, (x, y + .27, z), (w, .54, .06), ST); box(bm, (x, y + .60, z + .055), (w, .17, .05), ST, (32, 0, 0))
    for sx in (-1, 1): box(bm, (x + sx * (w / 2 - .03), y + .27, z + .16), (.04, .54, .26), TR); box(bm, (x + sx * (w / 2 - .14), y + .2, z + .2), (.05, .05, .42), TR, (40, 0, 0))
    bolts(bm, x - w / 2 + .08, x + w / 2 - .08, y + .07, y + .46, z - .03, 4, 2)


SB, ST_, HOLE = 9.7, 5.5, 9.9                                      # merdiven alt / ust ucu ve doseme boslugunun dis kenari (x)


def stair(bm, a, b, z, w):
    """x boyunca basamakli merdiven: a, b = (x, y)."""
    L = math.hypot(b[0] - a[0], b[1] - a[1]); n = max(4, round((b[1] - a[1]) / .23)); ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    for k in (-1, 1):
        box(bm, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - .08, z + k * w / 2), (L, .2, .04), TR, (0, 0, ang))
    for i in range(n): t = (i + .5) / n; box(bm, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z), (.27, .035, w - .04), ST)


def topdeck(s):
    """Ust doseme ayri parca: altinda asker varken saydamlasir. Merdiven ustu acik."""
    bm = bmesh.new(); q = lambda a, b: sorted((s * a, s * b))
    deck(bm, *q(X0, X1), D2, -.48, 1.38); deck(bm, *q(X0, ST_ - .1), D2, 1.38, BACK); deck(bm, *q(HOLE, X1), D2, 1.38, BACK)
    rail(bm, *q(X0, ST_ - .1), D2, BACK - .06); rail(bm, *q(ST_ + .3, 9.05), D2, 1.40)
    rail(bm, *q(HOLE, X1), D2, BACK - .06)
    return H.obj(f"SM_SteelDeck_{'L' if s < 0 else 'R'}", bm, MATS, 35)


TX, TZ, TD, TW = 8.95, 3.75, 6.4, 2.1                              # kule merkezi (kullanicinin X isaretleri), kat yuksekligi, genislik


def wing(s):
    """Duvarin bir kanadi (s=-1 sol, 1 sag). Her modul ayri sokulup tasinabilir: forklift cepleri, kaldirma halkasi, civatali ek."""
    bm = bmesh.new(); rnd = random.Random(5 + s)
    for i in range(N + 1):
        x = s * (X0 + i * MW)
        beam(bm, (x, 0, FRONT + .12), (x, D2, FRONT + .12), .17)
        beam(bm, (x, 0, BACK - .1), (x, D1 - .02 if i == 4 else D2, BACK - .1), .17)               # i=4: rampa agzi acik
        box(bm, (x, .03, FRONT + .12), (.42, .06, .5), TR); box(bm, (x, .03, BACK - .1), (.42, .06, .4), TR)
        for y in (.6, D1 - .35, D1 + 1.43, D2 - .3): box(bm, (x, y, FRONT + .02), (.3, .22, .03), TR); bolts(bm, x - .1, x + .1, y - .06, y + .06, FRONT + .005, 2, 2)
    for i in range(N):
        x = s * (X0 + (i + .5) * MW); w = MW - .19; m = ST
        box(bm, (x, .13, FRONT + .1), (w, .24, .2), TR)                                              # kizak
        for k in (-1, 1): box(bm, (x + k * .5, .13, FRONT - .003), (.34, .13, .02), DK)              # forklift cebi
        ribbed(bm, x, .26, D1 - .1, FRONT + .1, w, mat=m); ribbed(bm, x, .1, D1 - .22, BACK - .1, w, 1)
        # orta kat: alt zirh, ates yarigi, ust zirh ve disari acilan kapak
        ribbed(bm, x, D1 + .06, D1 + .98, FRONT + .1, w); ribbed(bm, x, D1 + 1.88, D2 - .1, FRONT + .1, w)
        op = 1.36
        for k in (-1, 1): box(bm, (x + k * (op / 2 + (w - op) / 4), D1 + 1.43, FRONT + .1), ((w - op) / 2, .92, .07), ST)
        for y in (D1 + .99, D1 + 1.87): box(bm, (x, y, FRONT + .06), (w, .07, .2), TR)
        for k in (-1, 1): box(bm, (x + k * op / 2, D1 + 1.43, FRONT + .06), (.06, .86, .2), TR)
        box(bm, (x, D1 + 2.05, FRONT - .26), (op + .1, .045, .56), ST, (-38, 0, 0))
        for k in (-1, 1): cyl(bm, (x + k * op * .46, D1 + 1.88, FRONT - .42), (x + k * op * .46, D1 + 1.58, FRONT), .016, n=5, mat=TR)
        box(bm, (x, D1 + .96, FRONT + .24), (op, .05, .26), TR)                                      # nisan rafi
        box(bm, (x - s * w * .36, D1 - .4, FRONT + .015), (.3, .2, .012), HZ)                           # modul plakasi
        if i % 2 == 0:                                                                               # arka capraz
            a = math.degrees(math.atan2(D1 - .4, w)); box(bm, (x, D1 / 2, BACK - .0), (math.hypot(w, D1 - .4), .08, .03), TR, (0, 0, a))
    a, b = sorted((s * X0, s * X1)); deck(bm, a, b, D1)
    for y in (D1 - .02, D2 - .02): beam(bm, (a, y - .06, FRONT + .1), (b, y - .06, FRONT + .1), .2)
    ends = s * X1                                                                                     # yan kapak
    box(bm, (ends, D1 / 2, .9), (.05, D1 - .1, 2.8), ST)
    box(bm, (ends, D2 - .3, .9), (.05, .5, 2.8), ST)
    rail(bm, *sorted((s * 4.2, s * 10.15)), D1, BACK - .06)
    stair(bm, (s * SB, D1), (s * ST_, D2), 1.875, .85)                                                # orta kattan uste
    return H.obj(f"SM_SteelWall_{'L' if s < 0 else 'R'}", bm, MATS, 35)


def top():
    """Ust katin parapeti ve mazgallari: bugunku duvarla ayni aralik."""
    bm = bmesh.new()
    for i in range(12): x = -14 + (i + .5) * 28 / 12; box(bm, (x, D2 + .5, FRONT + .1), (28 / 12 - .03, .98, .07), ST); box(bm, (x - 28 / 24 + .02, D2 + .5, FRONT + .18), (.09, .98, .16), TR); bolts(bm, x - 1., x + 1., D2 + .1, D2 + .9, FRONT + .06, 6, 2)
    box(bm, (0, D2 + 1.01, FRONT + .15), (28, .06, .3), TR); box(bm, (0, D2 + .175, .3), (28, .05, 1.), ST); beam(bm, (-14, D2 + .1, .78), (14, D2 + .1, .78), .12)
    for x in SHIELDS: shield(bm, x, 2. if x == 1.5 else 1.)
    return H.obj("SM_SteelWall_Top", bm, MATS, 35)


def gatehouse():
    """Kapi kulesi: iki kilavuz kolon, ust kiris, vinc tamburlari, halat, uyari isiklari."""
    bm = bmesh.new(); HT = D2 + 1.6
    for s in (-1, 1):
        x = s * 3.27
        box(bm, (x, HT / 2, FRONT + .12), (.5, HT, .12), ST); box(bm, (x, HT / 2, FRONT - .3), (.5, HT, .1), ST); box(bm, (x + s * .2, HT / 2, FRONT - .09), (.1, HT, .4), ST)     # U kilavuz
        for k in range(5): box(bm, (x, .5 + k * 1.2, FRONT - .36), (.56, .1, .05), TR)
        for k in range(6): box(bm, (x, .32 + k * .3, FRONT - .357), (.5, .13, .012), HZ, (0, 0, 32))
        box(bm, (x, .1, FRONT - .1), (.8, .2, .9), TR); box(bm, (s * 3.0, GH / 2, .95), (.07, GH, 2.9), ST)                   # gecit yan sac
        for z in (.2, 1.3, 2.35): beam(bm, (s * 3.1, 0, z), (s * 3.1, D2, z), .14)
        box(bm, (x, D2 + 1.25, FRONT + .33), (.1, .5, .3), TR)
        cyl(bm, (s * 2.98, HT + .1, FRONT - .3), (s * 3.56, HT + .1, FRONT - .3), .17, n=14, mat=TR); box(bm, (x, HT + .03, FRONT - .09), (.6, .06, .62), TR)   # vinc tamburu
        cyl(bm, (x, HT, FRONT - .1), (x, HT + .16, FRONT - .1), .1, n=10, mat=TR); cyl(bm, (x, HT + .16, FRONT - .1), (x, HT + .38, FRONT - .1), .085, .06, 10, LP)
    box(bm, (0, GH + (D2 - GH) / 2, FRONT + .16), (6.2, D2 - GH, .08), ST); beam(bm, (-3.1, GH + .1, FRONT + .2), (3.1, GH + .1, FRONT + .2), .2)
    deck(bm, -X0, X0, D2); rail(bm, -X0, X0, D2, BACK - .06)
    return H.obj("SM_SteelWall_Gatehouse", bm, MATS, 35)


def leaf(k):
    """Kapi kanadi (k=0 alt, 1 ust). Merkez kanadin altinda; ust kanat arkada kayar."""
    bm = bmesh.new(); h = GH / 2 + (.1 if k else 0); w = 6.02
    box(bm, (0, h / 2, 0), (w, h, .06), ST)
    for y in (.09, h - .09): box(bm, (0, y, -.06), (w, .18, .1), TR)
    for i in range(7): box(bm, (-w / 2 + .08 + i * (w - .16) / 6, h / 2, -.055), (.14, h - .3, .09), TR)
    for i in range(6):
        x = -w / 2 + .08 + (i + .5) * (w - .16) / 6; a = math.degrees(math.atan2(h - .4, .84)); box(bm, (x, h / 2, -.04), (math.hypot(.84, h - .4), .07, .05), ST, (0, 0, a if i % 2 else -a))
    if k == 0:
        box(bm, (0, .3, -.115), (w - .1, .24, .015), DK)
        for i in range(20): box(bm, (-2.85 + i * .3, .3, -.125), (.13, .25, .01), HZ, (0, 0, -35))
        for x in (-1.6, 1.6): box(bm, (x, 1.55, -.1), (.7, .22, .06), TR); box(bm, (x, 1.55, -.132), (.54, .08, .01), DK)
    for s in (-1, 1): box(bm, (s * 2.25, h - .05, -.08), (.22, .22, .12), TR)
    return H.obj(f"SM_SteelGate_{'Ust' if k else 'Alt'}", bm, MATS, 35)


def tower(s):
    """Tek askerlik gozetleme kulesi: capraz bagli ayaklar, zirhli kabin, sac cati, ust kata kopru yerine kendi merdiveni."""
    bm = bmesh.new(); x, z, h = s * TX, TZ, TW / 2
    for a in (-1, 1):
        for b in (-1, 1): beam(bm, (x + a * (h - .1), 0, z + b * (h - .1)), (x + a * (h - .1), TD + 2.2, z + b * (h - .1)), .15); box(bm, (x + a * (h - .1), .04, z + b * (h - .1)), (.42, .08, .42), TR)
    for y in (1.6, 3.2, 4.8):                                                                         # kat zemini 6,4: ust kattaki askerin (4,3 + 1,8) basinin ustunde
        for a in (-1, 1): beam(bm, (x - h + .1, y, z + a * (h - .1)), (x + h - .1, y, z + a * (h - .1)), .11); beam(bm, (x + a * (h - .1), y, z - h + .1), (x + a * (h - .1), y, z + h - .1), .11)
    w = TW - .3; ang = math.degrees(math.atan2(1.6, w)); L = math.hypot(1.6, w)
    for k, y in enumerate((.82, 2.4, 4., 5.55)):
        g = 1 if k % 2 else -1
        for a in (-1, 1): box(bm, (x + a * (h - .06), y, z), (.03, .08, L), TR, (ang * g * a, 0, 0))
        box(bm, (x, y, z - h + .06), (L, .08, .03), TR, (0, 0, ang * g))
    deck(bm, x - h - .12, x + h + .12, TD, z - h - .12, z + h + .12)
    for a in (-1, 1):                                                                                # kabin: gogus hizasi zirh, dort yone acik
        box(bm, (x + a * (h + .05), TD + .52, z), (.06, 1., TW + .1), ST); box(bm, (x + a * (h + .05), TD + 1.04, z), (.16, .06, TW + .2), TR)
    ribbed(bm, x, TD + .02, TD + 1.02, z - h - .04, TW + .1); box(bm, (x, TD + 1.04, z - h - .05), (TW + .3, .06, .18), TR); rail(bm, x - s * .45 - .63, x - s * .45 + .63, TD, z + h + .05)   # arka parmaklik: kuledeki asker usse de ates eder; merdiven agzi acik
    for a in (-1, 1): box(bm, (x + a * .72, TD + 1.36, z - h - .06), (.62, .6, .05), ST)     # on zirh kanatlari, arasi ates yarigi
    for i in range(8): box(bm, (x - 1.05 + i * .3, TD - .12, z - h - .145), (.13, .2, .012), HZ, (0, 0, -35))
    lz = z + h + .2; lx = x + s * .56                                                                # arka merdiven + sirt kafesi
    for a in (-.31, .31): cyl(bm, (lx + a, 0, lz), (lx + a, TD + 1.1, lz), .026, n=6, mat=TR)
    for i in range(20): cyl(bm, (lx - .31, .32 + i * .3, lz), (lx + .31, .32 + i * .3, lz), .016, n=5, mat=TR)
    for i in range(4):
        y = 2.4 + i * 1.12; q = [(lx + .46 * math.cos(t), y, lz + 1.02 * math.sin(t)) for t in [math.pi * k / 6 for k in range(7)]]
        for a, b in zip(q, q[1:]): cyl(bm, a, b, .014, n=4, mat=HZ)
    return H.obj(f"SM_SteelTower_{'L' if s < 0 else 'R'}", bm, MATS, 35)


def roof(s):
    """Kule catisi: icinde asker varken saydamlasir."""
    bm = bmesh.new(); x, z, h = s * TX, TZ, TW / 2
    box(bm, (x, TD + 2.27, z - .1), (TW + .7, .06, TW + .9), ST, (7, 0, 0))
    for i in range(7): box(bm, (x - 1.2 + i * .4, TD + 2.32, z - .1), (.07, .05, TW + .88), TR, (7, 0, 0))
    cyl(bm, (x + s * .7, TD + 2.3, z - .6), (x + s * .7, TD + 3.3, z - .6), .018, .008, 5, TR)       # anten
    cyl(bm, (x, TD + 2.05, z - h + .1), (x, TD + 2.18, z - h + .1), .09, .13, 10, LP)
    return H.obj(f"SM_SteelRoof_{'L' if s < 0 else 'R'}", bm, MATS, 35)


def place_gate(leaves, t):
    """t=0 kapali, 1 acik: once alt kanat ust kanadin onune cikar, sonra ikisi birlikte kalkar."""
    lo = t * GH; hi = GH / 2 + max(0, t - .5) * GH
    leaves[0].location = H.U(0, lo, FRONT - .14); leaves[1].location = H.U(0, hi, FRONT - .02)


def look(o, eye, at): o.location = eye; o.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()


def preview(folder, leaves):
    sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = 1280, 720; sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = .35
    for n, (col, rough, metal) in {"WallSteel": ((.052, .056, .062), .5, .75), "WallTrim": ((.10, .105, .112), .42, .85), "Hazard": ((.62, .40, .04), .55, 0), "Rust": ((.075, .045, .032), .8, .3), "Dark": ((.01, .01, .01), .8, 0), "LightRed": ((1, .06, .03), .4, 0)}.items():
        m = bpy.data.materials[n]; m.use_nodes = True; t = m.node_tree; b = t.nodes["Principled BSDF"]; ns = t.nodes.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 1.7; ns.inputs["Detail"].default_value = 9; g = t.nodes.new("ShaderNodeTexCoord"); t.links.new(g.outputs["Object"], ns.inputs["Vector"])
        r = t.nodes.new("ShaderNodeValToRGB"); r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = .35, .7; r.color_ramp.elements[0].color = (*(c * .55 for c in col), 1); r.color_ramp.elements[1].color = (*(min(1, c * 1.5) for c in col), 1); t.links.new(ns.outputs["Fac"], r.inputs["Fac"]); t.links.new(r.outputs["Color"], b.inputs["Base Color"])
        q = t.nodes.new("ShaderNodeMapRange"); q.inputs["To Min"].default_value, q.inputs["To Max"].default_value = rough - .2, min(1, rough + .25); t.links.new(ns.outputs["Fac"], q.inputs["Value"]); t.links.new(q.outputs["Result"], b.inputs["Roughness"]); b.inputs["Metallic"].default_value = metal
        if n == "LightRed": b.inputs["Emission Color"].default_value = (1, .05, .02, 1); b.inputs["Emission Strength"].default_value = 6
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.30, .36, .50, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .9
    def mat(n, c, r=.9): m = bpy.data.materials.new(n); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Roughness"].default_value = r; return m
    bm = bmesh.new(); box(bm, (0, -.05, 0), (90, .1, 90)); o = H.obj("zemin", bm, ["Concrete"], None); o.data.materials.clear(); o.data.materials.append(mat("z", (.07, .07, .075), .8))
    man = mat("insan", (.36, .29, .19))                                                                  # olcek icin 1.8 m asker silueti
    def person(x, y, z):
        bm = bmesh.new()
        for a in (-.1, .1): cyl(bm, (x + a, y, z), (x + a, y + .88, z), .07, .1, 8)
        cyl(bm, (x, y + .84, z), (x, y + 1.48, z), .17, .21, 10); cyl(bm, (x, y + 1.52, z), (x, y + 1.8, z), .115, .09, 10); box(bm, (x + .12, y + 1.4, z - .42), (.05, .1, .8)); cyl(bm, (x + .2, y + 1.38, z), (x + .12, y + 1.36, z - .4), .05, n=6); cyl(bm, (x - .2, y + 1.38, z), (x + .1, y + 1.36, z - .5), .05, n=6)
        p = H.obj("insan", bm, ["Sand"], 40); p.data.materials.clear(); p.data.materials.append(man)
    mod = lambda i, s: s * (X0 + (i + .5) * MW)
    for i, s in ((0, -1), (2, -1), (4, -1), (1, 1), (3, 1)): person(mod(i, s), D1, .05)
    for x in (-12, -6, 0, 3.1, 9): person(x, D2 + .2, .15)
    for s in (-1, 1): person(s * TX, TD, TZ - .45)
    person(1.2, 0, -5.5); person(-4.6, 0, 6)
    def light(n, ty, e, col, eye, at, size=1.): l = bpy.data.lights.new(n, ty); l.energy = e; l.color = col; o = bpy.data.objects.new(n, l); sc.collection.objects.link(o); look(o, eye, at); (setattr(l, "angle", .03) if ty == "SUN" else setattr(l, "size", size)); return o
    sun = light("g", "SUN", 3.6, (1, .74, .5), H.U(-9, 14, -12), (0, 0, 0)); light("a", "AREA", 900, (.6, .75, 1), H.U(14, 9, -14), H.U(0, 3, 0), 8)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam
    for n, eye, at, lens, t in (("1_on_kapali", (-13, 5.2, -21), (.4, 4.9, 0), 28, 0), ("2_kapi_acik", (3.5, 1.9, -15.5), (0, 5.2, 0), 25, 1), ("3_oyun_acisi", (0, 25.2, 23.7), (0, 2.5, 1.5), 30, .5), ("4_kule_yakin", (-3.2, 11.5, 11.5), (-8.8, 5.4, 1.6), 26, 0)):
        place_gate(leaves, t); look(cam, H.U(*eye), H.U(*at)); cam.data.lens = lens; sun.rotation_euler = (Vector((0, 0, 0)) - H.U(*((-9, 14, -12) if eye[2] < 0 else (9, 14, 12)))).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(folder, f"duvar_{n}.png"); bpy.ops.render.render(write_still=True)


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []; H.reset()
    parts = [wing(-1), wing(1), top(), gatehouse(), tower(-1), tower(1), topdeck(-1), topdeck(1), roof(-1), roof(1)]; leaves = [leaf(0), leaf(1)]
    for o in parts + leaves: print("PARCA", o.name, sum(len(p.vertices) - 2 for p in o.data.polygons))
    if "--export" in a:
        only = a[a.index("--only") + 1] if "--only" in a else ""                                    # --only Tower: yalniz adinda gecenler
        for o in parts + leaves:
            if only in o.name: H.export(o, "Props")
    if "--preview" in a: preview(a[a.index("--preview") + 1], leaves)


main()
