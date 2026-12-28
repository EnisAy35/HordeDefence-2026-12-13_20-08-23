"""HordeDefence - operator ekipmani v2 (upgrade_characters.py cagirir; Operators.blend degismez).

Tarz: yesil plaka tasiyici + gorunur MOLLE, onde acik agizli sarjor cepleri, taba kemer cepleri, telsiz + anten + kablo,
yuksek kesim kask, kulaklik + mikrofon, taba sert dizlik, uyluk kilifi ve kayislari. Tasarim ozgun; arma uydurma (bayrak yok).
  Rifleman    kask + balistik gozluk + yukari kaldirilmis NVG, 3 sarjor cebi               (yesil arma)
  HeavyGunner kask + kar maskesi + sert yarim maske + gozluk; omuzluk, muhimmat kutusu/seridi (kirmizi arma)
  Engineer    sapka + kulaklik, taba alet cepleri, telsiz, sirtta kirici bar               (turuncu arma)
"""
import math
import bmesh, bpy
from mathutils import Matrix, Vector

DROP = ("_G_Pouches", "_G_BeltPouches", "_G_LegGear", "_G_KneePad", "_G_HelmetKit", "_G_ShoulderPatch", "_G_Belt", "_G_Collar", "_G_Helmet")
ACC = {"Rifleman": "green", "HeavyGunner": "red", "Engineer": "orange"}


def lin(a, b, n): return [a + (b - a) * i / (n - 1) for i in range(n)]
def pol(a): return Vector((math.cos(math.radians(a)), math.sin(math.radians(a)), 0))


def build(rig, key, G, objs):
    Mesh, frame, off, outer = G["Mesh"], G["frame"], G["offset_frame"], G["outer_hit"]
    coll = rig.users_collection[0]
    for o in list(rig.children):
        if any(d in o.name for d in DROP): bpy.data.objects.remove(o, do_unlink=True)
    def mat(n, c=(.1, .1, .1)):
        r = bpy.data.materials.get(n)
        return r or G["mat_plain"](n, c)
    RG, CO, RP, CP = mat("HD_RangerGreen_Molle"), mat("HD_Coyote_Molle"), mat("HD_RangerGreen"), mat("HD_Coyote_Nylon")
    PO, RU, ST, BI, GL = mat("HD_Polymer_Black"), mat("HD_Rubber"), mat("HD_Steel"), mat("HD_Binding"), mat("HD_LensGlass")
    KP, FD, BR = mat("HD_KneePad"), mat("HD_Polymer_FDE", (.20, .15, .095)), mat("HD_Steel_Brass", (.45, .28, .10))
    CV, AC, UN = mat("HD_Multicam_HelmetCover"), mat("HD_Patch_acc_" + ACC[key]), mat("HD_Patch_Unit", (.17, .14, .095))
    CM = mat("HD_Multicam_Cloth_OP_" + key)
    body = next(c for c in rig.children if c.name.endswith("_Body"))
    T, FACE = G["world_bvh"](objs), G["world_bvh"]([body])
    b = {x.name: x.head_local.copy() for x in rig.data.bones}; t = {x.name: x.tail_local.copy() for x in rig.data.bones}
    cy = b["spine_02"].y; zp, z1, z2, z3, zn = (b[n].z for n in ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01")); top = zn - .075

    def surf(z, a, o, c=None, maxd=.6):
        c = Vector((*(c or (0, cy)), z)); d = pol(a)
        return c + d * ((outer(T, c, d, maxd=maxd) or .10) + o), d

    def soft(M_, F, size, mt, n=5., cuts=2, taper=0.):
        """Yastik gibi yuvarlatilmis kutu (super-elipsoid)."""
        tb = bmesh.new(); bmesh.ops.create_cube(tb, size=2.0); bmesh.ops.subdivide_edges(tb, edges=tb.edges[:], cuts=cuts, use_grid_fill=True); seen = []
        for v in tb.verts:                                                                     # ayri bmesh: subdivide eski vert sarmalayicilarini gecersiz kilar
            p = v.co; k = max(abs(p.x), abs(p.y), abs(p.z)) / (abs(p.x) ** n + abs(p.y) ** n + abs(p.z) ** n) ** (1 / n); q = p * k; w = 1 - taper * (q.z * .5 + .5)
            seen.append(M_.bm.verts.new(F @ Vector((q.x * size[0] / 2 * w, q.y * size[1] / 2, q.z * size[2] / 2)))); v.index = len(seen) - 1
        for f in tb.faces: M_.bm.faces.new([seen[v.index] for v in f.verts])
        tb.free()
        M_._tag(seen, mt, True)

    def tube(M_, pts, r, mt, seg=5):
        for p, q in zip(pts, pts[1:]): M_.cyl(p, q, r, r, mt, segs=seg)

    def flap(M_, F, w, h, d, mt, strap=BI):
        soft(M_, F, (w, d, h), mt); soft(M_, off(F, dy=.004, dz=h * .34), (w * 1.05, d * 1.02, h * .34), mt, 6, 1)
        M_.box(off(F, dy=d * .5 + .006, dz=h * .16), (.020, .005, h * .42), strap); M_.box(off(F, dy=d * .5 + .010, dz=h * .02), (.026, .007, .014), PO)

    def mag(M_, F, h, mt, w=.052):
        M_.box(off(F, dz=h * .5), (w, .022, h), mt); M_.box(off(F, dz=h + .004), (w * .92, .017, .010), PO if mt != PO else RU)
        for k in (.35, .65): M_.box(off(F, dz=h * k, dy=.0115), (w * .72, .003, .006), mt)

    def open_pouch(M_, z, a, mt, magm, w=.074, h=.115, lift=.066, n=1):
        p, d = surf(z, a, lift); F = off(frame(p, d), dy=.022)
        soft(M_, F, (w, .044, h), mt, 7)
        for i in range(n): mag(M_, off(F, dz=h * .30, dx=(i - (n - 1) / 2) * .03, dy=(i % 2) * .004), h * .62, magm, .058 if n == 1 else .026)
        M_.box(off(F, dy=.0235, dz=h * .26), (w * 1.03, .005, .012), RU)                       # lastik
        M_.box(off(F, dy=.0235, dz=-h * .12), (w * .30, .004, h * .60), BI)

    def ring(M_, mt, zc, h, o, c, n=20, tilt=0., maxd=.17):
        rows = [[surf(zc + dz + tilt * math.cos(math.radians(a)), a, o, c, maxd)[0] for a in lin(-180, 180, n + 1)[:-1]] for dz in (-h / 2, h / 2)]
        M_.grid(rows, mt, closed=True, outward_hint=lambda p: Vector((c[0], c[1], p.z)))

    N = lambda s: Mesh(rig.name + "_G_" + s, coll)
    # ------------------------------------------------ on panel
    ch = N("Pouches")
    if key == "Rifleman":
        for a in (-104, -90, -76): open_pouch(ch, z1 + .085, a, RG, FD if a == -90 else PO)
        for a in (-140, -40): p, d = surf(z1 + .09, a, .034); flap(ch, off(frame(p, d), dy=.028), .078, .115, .056, CP)
    elif key == "HeavyGunner":
        for a in (-107, -90, -73): open_pouch(ch, z1 + .085, a, CP, ST if a == -90 else PO, w=.088, h=.135, lift=.068)
        p, d = surf(z1 + .06, -146, .034); flap(ch, off(frame(p, d), dy=.045), .13, .165, .085, CP)
        path = lambda u: surf(z1 + .172 + .075 * math.sin(u * 2.5) + .03 * u, -132 + 72 * u, .052 + .022 * math.sin(u * 3.14))
        up = Vector((0, 0, 1)); ch.grid([[path(u)[0] + path(u)[1] * .004 + up * dz for u in lin(0, 1, 13)] for dz in (-.012, .010)], BI, outward_hint=lambda p: Vector((0, cy, p.z)))
        for i in range(24):                                                                    # kutudan cikan fisek seridi
            p, d = path(i / 23); q = p + d * .010; ch.cyl(q - up * .030, q + up * .012, .0062, .0062, BR, segs=5); ch.cyl(q + up * .012, q + up * .030, .0046, .0008, BR, segs=5)
    else:
        p, d = surf(z1 + .075, -90, .066); flap(ch, off(frame(p, d), dy=.028), .15, .115, .056, CP)
        for a in (-116, -64): p, d = surf(z1 + .085, a, .062); flap(ch, off(frame(p, d), dy=.028), .070, .13, .054, CP)
        p, d = surf(z1 + .08, -143, .034); F = off(frame(p, d), dy=.026); soft(ch, F, (.10, .05, .12), CP)
        for dx, l, m_ in ((-.030, .085, ST), (-.008, .065, AC), (.016, .10, ST), (.036, .055, PO)):   # alet saplari
            ch.cyl(F @ Vector((dx, 0, .03)), F @ Vector((dx, 0, .055 + l)), .0075, .0065, m_, segs=8)
        p, d = surf(z2 - .02, -30, .05); F = frame(p, d)                                       # sarili kablo
        for r in (.052, .043):
            tube(ch, [F @ Vector((r * math.cos(k * .5236), .020 + (.052 - r), r * math.sin(k * .5236))) for k in range(13)], .0062, RU, 5)
        soft(ch, off(F, dy=.02, dz=.045), (.022, .034, .045), AC, 6, 1)
    ch.box(off(frame(*surf(z1 + .02, -90, .064)), dy=.004), (.27, .008, .018), BI)
    p, d = surf(z3 + .005, -90, .066); F = frame(p, d)                                         # idari cep + kirt panel
    soft(ch, off(F, dy=.012), (.165, .028, .080), RG, 7); ch.box(off(F, dy=.028, dz=.030), (.15, .004, .006), PO)
    p, d = surf(top - .035, -90, .064); F = frame(p, d); ch.box(off(F, dy=.003), (.185, .007, .055), RP)
    ch.box(off(F, dy=.008, dx=.045), (.066, .005, .040), UN); ch.box(off(F, dy=.008, dx=-.045), (.066, .005, .036), AC)
    for x in (-.075, .075):                                                                    # omuz tokalari + fener / PTT
        p, d = surf(top + .005, -90 + x * 380, .050); ch.box(off(frame(p, d), dy=.012), (.034, .016, .030), PO)
    side = 38 if key != "Engineer" else 142                                                    # telsiz: yan-arka, anten yukari
    p, d = surf(z2 + .03, side, .046); F = off(frame(p, d), dy=.026); soft(ch, F, (.070, .050, .135), RG if key == "Rifleman" else CP, 7)
    ch.box(off(F, dz=.082), (.055, .036, .050), PO); ch.cyl(F @ Vector((-.016, 0, .105)), F @ Vector((-.016, 0, .135)), .007, .006, PO, segs=8)
    tube(ch, [F @ Vector((-.016, 0, .13)), F @ Vector((-.018, .004, .30)), F @ Vector((-.026, .018, .44 if key == "Engineer" else .36))], .0036, RU, 5)
    q, dq = surf(z3 + .03, -66, .066); ch.box(off(frame(q, dq), dy=.012), (.032, .024, .055), PO)    # PTT + kablolar
    cab = [q + dq * .02]
    for a, z in ((-52, z3 - .02), (-30, z2 + .06), (0, z2 + .07), (20, z2 + .08)): cab.append(surf(z, a, .052)[0])
    if key != "Engineer": tube(ch, cab + [F @ Vector((0, .012, .10))], .0042, RU)
    tube(ch, [q + Vector((0, 0, .02)), surf(top + .02, -58, .050)[0], surf(zn - .015, -48, .030)[0]], .0040, RU)
    p, d = surf(z2 + .04, 90, .064); F = frame(p, d)                                           # sirt
    if key == "Engineer":
        soft(ch, off(F, dy=.060), (.27, .120, .33), CP, 5); soft(ch, off(F, dy=.128, dz=-.045), (.19, .045, .15), CP, 6); ch.box(off(F, dy=.124, dz=.09), (.15, .008, .055), AC)
        for dx in (-.075, .075): ch.box(off(F, dy=.125, dx=dx, dz=-.01), (.022, .006, .27), BI)
    elif key == "HeavyGunner":
        soft(ch, off(F, dy=.055), (.29, .110, .31), RG, 6); ch.box(off(F, dy=.112, dz=.085), (.15, .008, .055), AC)
        for dz in (-.09, .02): ch.box(off(F, dy=.111, dz=dz), (.27, .006, .022), BI)
    else:
        soft(ch, off(F, dy=.026), (.25, .052, .29), RG, 6); soft(ch, off(F, dy=.060, dz=-.05), (.18, .035, .14), RP, 6); ch.box(off(F, dy=.056, dz=.085), (.14, .008, .050), AC)
    ch.done(rig, "spine_03")

    # ------------------------------------------------ kemer
    zb = zp + .015; bl = N("BeltLine")
    bl.grid([[surf(zb + dz, a, .012)[0] for a in lin(-180, 180, 41)[:-1]] for dz in (-.030, 0, .030)], CO, closed=True, outward_hint=lambda p: Vector((0, cy, p.z)))
    bl.done(rig, "pelvis", solidify=.018, rim=BI); bp = N("BeltPouch")
    p, d = surf(zb, -90, .030); bp.box(off(frame(p, d), dy=.008), (.072, .018, .044), PO)
    for a, w, h, dp in {"Rifleman": ((-128, .055, .10, .042), (-52, .055, .10, .042), (150, .10, .12, .06), (62, .09, .12, .055)),
                        "HeavyGunner": ((-130, .08, .13, .055), (120, .13, .13, .065), (60, .10, .13, .06)),
                        "Engineer": ((-130, .075, .13, .055), (-52, .085, .14, .06), (150, .11, .13, .06), (62, .11, .13, .06), (-12, .08, .12, .05))}[key]:
        p, d = surf(zb, a, .026); flap(bp, off(frame(p, d), dy=dp / 2, dz=-h * .28), w, h, dp, CP)
    if key == "HeavyGunner":                                                                   # muhimmat kutusu (sol kalca)
        p, d = surf(zb, -14, .030); F = off(frame(p, d), dy=.060, dz=-.050); soft(bp, F, (.165, .115, .175), RP, 9); bp.box(off(F, dz=.092), (.170, .120, .022), PO)
        bp.box(off(F, dy=.060, dz=.01), (.08, .006, .045), AC); bp.box(off(F, dy=.060, dz=.088), (.03, .014, .05), ST)
    bp.done(rig, "pelvis")

    # ------------------------------------------------ bacak: kargo cebi, kilif / sarjorluk, kayis, sert dizlik
    for s, sg in (("l", 1), ("r", -1)):
        th, kn = b["thigh_" + s], b["calf_" + s]; at = lambda u: th.lerp(kn, u)
        lg = N("Thigh_" + s); c = at(.62); p, d = surf(c.z, 90 - sg * 72, .004, (c.x, c.y), .17); F = off(frame(p, d), dy=.012)
        soft(lg, F, (.135, .034, .165), CM, 7); soft(lg, off(F, dy=.004, dz=.062), (.142, .036, .050), CM, 7, 1)
        for u in (.24, .40):
            c = at(u); ring(lg, BI, c.z, .032, .008, (c.x, c.y)); p, d = surf(c.z, -90 + sg * 25, .010, (c.x, c.y), .17); lg.box(off(frame(p, d), dy=.004), (.034, .010, .038), PO)
        c = at(.32); p, d = surf(c.z, 0 if sg > 0 else 180, .016, (c.x, c.y), .17); F = off(frame(p, d), dy=.018); lg.box(off(F, dy=-.012), (.105, .008, .17), RP if s == "l" else PO)
        if s == "r":                                                                           # tabanca kilifi
            lg.box(off(F, dz=-.02, dy=.006), (.052, .036, .170), PO); lg.box(off(F, dy=.008, dz=.078) @ Matrix.Rotation(-.30, 4, "Y"), (.036, .026, .085), RU); lg.box(off(F, dy=.026, dz=.02), (.058, .004, .024), BI)
        else:
            for dx in (-.026, .026): soft(lg, off(F, dx=dx, dy=.012), (.046, .036, .120), CP, 7); mag(lg, off(F, dx=dx, dy=.012, dz=.04), .065, PO, .034)
        lg.done(rig, "thigh_" + s)
        kp = N("KneePlate_" + s); R, C = 7, 9; rows, core = [], []
        for i, u in enumerate(lin(-1, 1, R)):
            row = []
            for j, v in enumerate(lin(-1, 1, C)):
                z = kn.z + .004 + u * .082; w = 50 - 13 * abs(u) ** 2.5; e = (1 - abs(u) ** 3) * (1 - abs(v) ** 3)
                p, d = surf(z, -90 + v * w, .006 + .022 * e + (.006 if abs(u) < .6 and abs(v) < .62 else 0), (kn.x, kn.y), .14); row.append(p)
            rows.append(row)
        kp.grid(rows, KP, outward_hint=lambda p: Vector((kn.x, kn.y, p.z)))
        kp.done(rig, "calf_" + s, solidify=.010, rim=RU); ks = N("KneeStrap_" + s); ca = kn.lerp(b["foot_" + s], .15); ring(ks, BI, ca.z, .028, .007, (ca.x, ca.y)); ks.done(rig, "calf_" + s)

    # ------------------------------------------------ kol: arma, saat, (makineli) omuzluk
    for s, sg in (("l", 1), ("r", -1)):
        a0, a1 = b["upperarm_" + s], t["upperarm_" + s]; ax = (a1 - a0).normalized(); o = Vector((sg, 0, .6)); o = (o - ax * o.dot(ax)).normalized()
        ar = N("ArmPatch_" + s)
        if key == "HeavyGunner":                                                               # sert omuzluk
            sd = ax.cross(o).normalized(); rows = []
            for u in lin(-.10, .50, 6):
                c = a0.lerp(a1, u); row = []
                for f in lin(-62, 62, 9):
                    dv = o * math.cos(math.radians(f)) + sd * math.sin(math.radians(f)); row.append(c + dv * ((outer(T, c, dv, maxd=.16) or .07) + .016))
                rows.append(row)
            ar.grid(rows, RG, outward_hint=lambda p: a0.lerp(a1, max(0, min(1, (p - a0).dot(ax) / (a1 - a0).length))))
            c = a0.lerp(a1, .22); ar.box(frame(c + o * ((outer(T, c, o, maxd=.16) or .07) + .034), o, up=ax), (.075, .006, .055), AC); ar.done(rig, "upperarm_" + s, solidify=.012, rim=BI)
        else:
            c = a0.lerp(a1, .34); ar.box(frame(c + o * ((outer(T, c, o, maxd=.16) or .07) + .005), o, up=ax), (.072, .007, .055), AC if s == "l" else UN); ar.done(rig, "upperarm_" + s)
    l0, l1 = b["lowerarm_l"], t["lowerarm_l"]; ax = (l1 - l0).normalized(); c = l0.lerp(l1, .90); o = Vector((.45, -.3, 1)); o = (o - ax * o.dot(ax)).normalized(); sd = ax.cross(o); wt = N("Watch")
    rr = lambda dv: (outer(T, c, dv, maxd=.10) or .032) + .004
    wt.grid([[c + ax * dz + dv * rr(dv) for dv in (o * math.cos(k * .5236) + sd * math.sin(k * .5236) for k in range(12))] for dz in (-.011, .011)], RU, closed=True, outward_hint=lambda p: c)
    p = c + o * rr(o); wt.cyl(p, p + o * .011, .021, .019, PO, segs=12); wt.cyl(p + o * .011, p + o * .012, .016, .016, GL, segs=12); wt.done(rig, "lowerarm_l")

    # ------------------------------------------------ bas
    hd = b["head"]; hc = Vector((hd.x, hd.y + .012, hd.z + .072)); eyes = next(c for c in rig.children if "low-poly" in c.name); bb = [eyes.matrix_world @ Vector(v) for v in eyes.bound_box]
    ec = sum(bb, Vector()) / 8; ef = min(v.y for v in bb); fr = lambda d, k: outer(FACE, hc, Vector(d).normalized(), maxd=.3, gap=.06) or k
    Rx, Rf, Rb, Rz = max(fr((1, 0, 0), .08), fr((-1, 0, 0), .08)), fr((0, -1, .35), .10), fr((0, 1, 0), .10), fr((0, 0, 1), .12)
    def hp(th, ph, o):
        a, f = math.radians(th), math.radians(ph); sy = math.sin(f); ry = Rf if sy < 0 else Rb; e = Vector((Rx + o, ry + o, Rz + o))
        p = Vector((e.x * math.sin(a) * math.cos(f), e.y * math.sin(a) * sy, e.z * math.cos(a))); return hc + p, Vector((p.x / e.x ** 2, p.y / e.y ** 2, p.z / e.z ** 2)).normalized()
    def hq(th, ph, o):
        """hp gibi, ama 82 dereceden sonra kivrilmaz: kabuk kafanin yanindan duz asagi iner (kask kafayi kavrar)."""
        p, n = hp(min(th, 82), ph, o); return p - Vector((0, 0, math.radians(max(0, th - 82)) * (Rz + o))), n
    def skin(p, o):
        """Nokta tenin icinde ya da cok yakininda kaldiysa disari iter (kayis yuze gomulmesin)."""
        q, n, _, _ = FACE.find_nearest(p); k = (p - q).dot(n); return p + n * (o - k) if abs(k) < .03 and k < o else p
    def strip(pts, w, mt, o=.004):
        """Yuze yatan kayis: noktalar kafanin ekseninden disari dogru tene oturtulur."""
        q = []
        for a in pts:
            c = Vector((0, a.y * .35 + (hd.y + .005) * .65, a.z)); dv = Vector((a.x, a.y - c.y, 0)).normalized(); h, _, _, _ = FACE.ray_cast(c + dv * .25, -dv, .25); q.append((c + dv * (((h - c).length if h else (a - c).length) + o), dv))  # disaridan iceri: agzin ic yuzeyine takilmaz
        rows = [[], []]
        for i, (a, dv) in enumerate(q):
            t_ = (q[min(i + 1, len(q) - 1)][0] - q[max(i - 1, 0)][0]).normalized(); sd_ = t_.cross(dv).normalized() * w / 2; rows[0].append(skin(a - sd_, o * .8)); rows[1].append(skin(a + sd_, o * .8))
        ax_ = Vector((0, hd.y, 0)); hx.grid(rows, mt, outward_hint=lambda p: Vector((0, ax_.y, p.z))); hx.grid([[x + dv * -.002 for x, (_, dv) in zip(rw, q)] for rw in rows[::-1]], mt)
        return [x for x, _ in q]
    hx = N("HeadKit"); nk = b["neck_01"]; co = N("NeckBand"); rows = []
    for z, o in ((nk.z + .000, .010), (nk.z + .020, .008), (nk.z + .040, .009)):
        c = Vector((nk.x, nk.y, z)); rows.append([c + dv * ((outer(FACE, c, dv, maxd=.2, gap=.02) or .06) + o) for dv in (pol(a) for a in lin(-180, 180, 25)[:-1])])
    co.grid(rows, CM, closed=True, outward_hint=lambda p: Vector((nk.x, nk.y, p.z))); co.done(rig, "neck_01", solidify=.005)
    if key != "Engineer":                                                                      # yuksek kesim: yanlar kulak ustunde, arka ensede
        SH = .025                                                                              # kabugun kafadan uzakligi; arka enseye, yanlar kulakligin ustune kadar iner
        def cut(ph): s_ = math.sin(math.radians(ph)); k = min(1, max(0, (s_ - .12) / .5)); return 80 + (6 * s_ * s_ if s_ < 0 else 29 * k * k * (3 - 2 * k))
        A = lin(-180, 180, 41)[:-1]
        he = N("Shell"); he.grid([[hq(max(u, .02) * cut(ph), ph, SH)[0] for ph in A] for u in lin(0, 1, 13)], CV, closed=True, outward_hint=lambda p: hc); he.done(rig, "head", solidify=.009, rim=RU)
        li = N("Liner"); li.grid([[hq(cut(ph) - 1 - 22 * (1 - u), ph, .004 + (SH - .005) * (1 - u) ** .5 * .8)[0] for ph in A] for u in lin(0, 1, 4)], RU, closed=True, outward_hint=lambda p: hc); li.done(rig, "head", solidify=.004)
    if key != "Engineer":
        for ph in (0, 180):
            p, d = hp(68, ph, .037); F = frame(p, d); hx.box(F, (.125, .012, .020), PO); hx.box(off(F, dy=.007), (.115, .006, .008), RU)
            for dx in (-.045, 0, .045): hx.box(off(F, dy=.008, dx=dx), (.012, .006, .024), PO)
        for th, ph, sz in ((8, 0, (.070, .005, .050)), (42, 28, (.055, .005, .038)), (42, 152, (.055, .005, .038)), (44, 90, (.07, .005, .04))): p, d = hp(th, ph, .034); hx.box(frame(p, d, up=Vector((0, -1, 0)) if th < 20 else Vector((0, 0, 1))), sz, RP)
        p, d = hp(8, 0, .038); hx.box(frame(p, d, up=Vector((0, -1, 0))), (.050, .004, .030), AC); p, d = hp(44, 90, .038); hx.box(frame(p, d), (.05, .004, .026), AC)
        p, d = hp(63, -90, .036); hx.box(frame(p, d), (.052, .014, .044), PO); hx.box(off(frame(p, d), dy=.012), (.030, .016, .026), PO)
        p, d = hp(78, 90, .036); soft(hx, off(frame(p, d), dy=.009), (.105, .034, .058), CP, 6); p, d = hp(28, 118, .036); soft(hx, off(frame(p, d), dy=.008), (.030, .024, .050), RP, 6, 1)
        if key == "Rifleman":                                                                  # yukari kaldirilmis cift tup
            p, d = hp(50, -90, .062); fw = Vector((0, -.80, .62)).normalized(); hx.box(frame(p, Vector((0, -1, .2)).normalized()), (.075, .034, .030), PO)
            for x in (-.027, .027): a = p + Vector((x, -.006, .004)); hx.cyl(a, a + fw * .058, .0165, .0150, PO, segs=10); hx.cyl(a + fw * .058, a + fw * .074, .0185, .0185, RU, segs=10); hx.cyl(a + fw * .074, a + fw * .076, .015, .015, GL, segs=10)
        up_ = .0075 if key != "HeavyGunner" else .014                                           # dort noktali cene kayisi: kasktan iki kayis cene kosesinde birlesir
        J = Vector((.075, hd.y - .022, ec.z - .062))
        for sx in (-1, 1):
            j_ = Vector((sx * J.x, J.y, J.z))
            for ph in (-38, 42):
                a = hq(cut(ph) - 4, ph if sx > 0 else 180 - ph, .012)[0]; q = strip([a.lerp(j_, u) for u in lin(0, 1, 12)], .015, BI, up_); hx.cyl(q[0], q[0] + Vector((sx * .004, 0, 0)), .007, .007, PO, segs=8)
            F = frame(q[-1], Vector((sx, -.2, 0)).normalized()); hx.box(off(F, dy=.002), (.024, .007, .022), PO)
        cn = Vector((0, J.y, J.z)); pts = [cn + dv * ((outer(FACE, cn, dv, maxd=.16, gap=.03) or .07) + up_) for dv in (Vector((math.cos(math.radians(a)), 0, math.sin(math.radians(a)))) for a in lin(-180, 0, 21))]
        hx.grid([[skin(p + Vector((0, dy, 0)), up_ * .8) for p in pts] for dy in (-.008, .008)], BI, outward_hint=lambda p: cn)   # cenenin altindan
        hx.grid([[p + (p - cn).normalized() * -.002 + Vector((0, dy, 0)) for p in pts] for dy in (.008, -.008)], BI)
        if key != "HeavyGunner":                                                               # cenenin onunden (yarim maske varsa gorunmez)
            zc = ec.z - .104; strip([Vector((.09 * math.cos(math.radians(a)), hd.y - .02 + .10 * math.sin(math.radians(a)), J.z + (zc - J.z) * math.sin(math.radians(-a)) ** .8)) for a in lin(-180, 0, 27)], .014, BI, up_)
    for sx in (-1, 1):                                                                         # kulaklik + mikrofon
        d = Vector((sx, .05, 0)).normalized(); c = Vector((hd.x, hd.y + .010, hd.z + (.062 if key == "Engineer" else .054))); r = outer(FACE, c, d, maxd=.3, gap=.06) or .08; p = c + d * (r - .002); F = frame(p, d)
        soft(hx, off(F, dy=.010), (.076, .026, .092), RU, 3.2); soft(hx, off(F, dy=.030), (.066, .030, .082), RP if key != "Engineer" else CP, 3.6); hx.box(off(F, dy=.046), (.030, .006, .045), PO if key != "Engineer" else AC)
        if sx > 0: tube(hx, [F @ Vector((0, .030, -.03)), Vector((ec.x + .062, ef + .035, ec.z - .058)), Vector((ec.x + .030, ef - .006, ec.z - .072))], .0032, PO); soft(hx, Matrix.Translation((ec.x + .024, ef - .009, ec.z - .073)), (.024, .014, .014), RU, 3, 1)
        if key == "Engineer": tube(hx, [F @ Vector((0, .026, .04))] + [hp(th, 0 if sx > 0 else 180, .012 + .006 * math.sin(th / 84 * 3.1) + .009)[0] for th in (76, 62, 48, 34, 20, 8, 0)], .0058, PO, 6)

    def lens(h, o, w, mt, notch=0., sol=.003, name="Lens"):
        c = Vector((ec.x, ec.y + .060)).to_tuple() if False else (ec.x, ec.y + .060); r = ec.y + .060 - ef + o; rows = []
        for v in lin(-1, 1, 5):
            row = []
            for a in lin(-w, w, 15):
                z = ec.z + v * h * (1 - .18 * (abs(a) / w) ** 2) - .003; z += notch * max(0, 1 - abs(a) / 16) if v < 0 else 0
                row.append(Vector((c[0] + math.sin(math.radians(a)) * r * 1.06, c[1] - math.cos(math.radians(a)) * r, z)))
            rows.append(row)
        g = N(name); g.grid(rows, mt, outward_hint=lambda p: Vector((c[0], c[1], p.z))); g.done(rig, "head", solidify=sol, rim=PO); return r
    if key == "Rifleman":
        r = lens(.0160, .011, 60, GL, .012)
        for sx in (-1, 1): a = Vector((ec.x + sx * math.sin(math.radians(60)) * r * 1.06, ec.y + .060 - math.cos(math.radians(60)) * r, ec.z + .010)); hx.cyl(a, Vector((sx * (abs(a.x) + .004), hd.y - .012, ec.z + .012)), .0032, .0032, PO, segs=6)
    if key == "HeavyGunner":
        lens(.036, .016, 68, RU, .020, .012, "GoggleFrame"); lens(.027, .031, 58, GL, .016, .003)
        g = N("HalfMask"); rows = []; c0 = Vector((0, ec.y + .060, 0)); zt, zl = ec.z - .024, ec.z - .118          # sert yarim maske
        for i, z in enumerate(lin(zl, zt, 8)):
            row = []
            for a in lin(-1, 1, 15):
                a *= 50 + 24 * min(1, i / 4); dv = pol(-90 + a); c = Vector((0, c0.y, z)); h, _, _, _ = FACE.ray_cast(c + dv * .25, -dv, .25); rr = min(.125, (h - c).length if h else .055)
                row.append(c + dv * (max(rr, .052) + .010 + .008 * math.exp(-(a / 15) ** 2) * min(1, i / 2)))
            rows.append(row)
        g.grid(rows, FD, outward_hint=lambda p: Vector((0, c0.y, p.z)))
        g.done(rig, "head", solidify=.006, rim=RU)
        for sx in (-1, 1):
            dv = pol(-90 + sx * 34); c = Vector((0, c0.y, ec.z - .082)); h, _, _, _ = FACE.ray_cast(c + dv * .25, -dv, .25); p = c + dv * ((h - c).length if h else .08); hx.cyl(p + dv * .012, p + dv * .027, .017, .015, PO, segs=12)
        rows = [[Vector((hd.x, hd.y + .02, ec.z + dz)) + dv * ((outer(FACE, Vector((hd.x, hd.y + .02, ec.z + dz)), dv, maxd=.2, gap=.03) or .09) + .011) for dv in (pol(a) for a in lin(-52, 232, 25))] for dz in (-.012, .014)]
        hx.grid(rows, RU, outward_hint=lambda p: Vector((hd.x, hd.y + .02, p.z)))
    if key == "Engineer":                                                                      # beyzbol sapkasi
        tm = lambda ph: 84 + 2 * max(0, -math.sin(math.radians(ph))) + 15 * max(0, math.sin(math.radians(ph))) ** .7
        cap = N("Cap"); cap.grid([[hq(max(u, .02) * tm(ph), ph, .012 + .006 * math.sin(u * 3.1) - .004 * u ** 4)[0] for ph in lin(-180, 180, 37)[:-1]] for u in lin(0, 1, 11)], CV, closed=True, outward_hint=lambda p: hc); cap.done(rig, "head", solidify=.004)
        br = N("CapBill"); rows = []
        for u in lin(0, 1, 6):
            row = []
            for ph in lin(-152, -28, 15):
                p, _ = hq(tm(ph) - 3, ph, .010); k = math.sin(math.radians((ph + 152) / 124 * 180)) ** .7; row.append(p + Vector((0, -.078 * u * k, -.022 * u * k - .016 * u * ((ph + 90) / 62) ** 2)))
            rows.append(row)
        br.grid(rows, CV, outward_hint=lambda p: p - Vector((0, 0, .1))); br.done(rig, "head", solidify=.004, rim=BI)
        p, d = hp(54, -90, .021); hx.box(frame(p, d), (.062, .005, .036), AC); p, d = hp(1, 0, .021); hx.cyl(p, p + d * .004, .007, .005, CP, segs=8)
    hx.done(rig, "head")
