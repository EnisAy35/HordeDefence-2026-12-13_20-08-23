"""HordeDefence - bina yukseltme insanlari: pencerede / catida duran SABIT (animasyonsuz) dusuk poligonlu figurler.

  blender -b -P Tools/Blender/build_upgrade_people.py -- <cikti klasoru> [--only Ad,Ad] [--preview yalniz render]
  (--factory-startup KULLANMA: siviller MPFB eklentisi + MakeHuman CC0 paketiyle uretilir.)

Askerler: ArtSource/Blender/Characters/Upgraded_<Sinif>.blend (salt okunur eklenir) + T_Operator_*_BaseColor.png.
Siviller: MPFB govdesi (saglikli ten), gunluk kiyafet, sac kabugu. Ayni game_engine iskeletiyle pozlanir, iskelet atilir.
Cikti: SM_*.fbx (tek yuva "People"), T_UpPeople_Albedo.png (ortak atlas), preview_*.png.
Calisma uzayi: karakter -Y'ye bakar, sol = +X, Z yukari. Yazmadan once 180 derece doner -> Unity'de on yuz -Z (hd_env.U).
"""
import bpy, bmesh, glob, json, math, os, random, sys
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import hd_env as E

A = sys.argv[sys.argv.index("--") + 1:]
OUT = os.path.abspath(A[0]); ONLY = A[A.index("--only") + 1].split(",") if "--only" in A else None
ATLAS, MAXTRI = 1024, 2450
CHARS = os.path.join(E.ROOT, "ArtSource", "Blender", "Characters")
OPTEX = os.path.join(E.ROOT, "Assets", "Art", "Characters", "Operators", "Textures", "T_Operator_%s_BaseColor.png")
V = Vector
R = lambda d: math.radians(d)


# ================================================================ poz yardimcilari
class Pose:
    def __init__(s, rig):
        s.rig, s.p = rig, rig.pose.bones; rig.animation_data_clear(); rig.data.pose_position = "POSE"
        for b in s.p: b.matrix_basis = Matrix()
        s.up()

    def up(s): bpy.context.view_layer.update()
    def head(s, b): return s.p[b].head.copy()

    def rot(s, b, axis, deg):
        """Kemigi iskelet uzayindaki eksen etrafinda kendi basindan dondurur."""
        pb = s.p[b]; h = pb.head.copy(); pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(R(deg), 4, V(axis)) @ Matrix.Translation(-h) @ pb.matrix; s.up()

    def aim(s, b, d):
        pb = s.p[b]; q = (pb.tail - pb.head).normalized().rotation_difference(V(d).normalized()); s.rot(b, q.axis, math.degrees(q.angle))

    def frame(s, sd):
        """El: (parmak yonu, avuc normali)."""
        al = (s.head("middle_01_" + sd) - s.head("hand_" + sd)).normalized(); ac = s.head("index_01_" + sd) - s.head("pinky_01_" + sd)
        n = al.cross(ac).normalized(); return al, (n if sd == "l" else -n)

    def hand(s, sd, along, palm, curl=20, thumb=10):
        al, pn = V(along).normalized(), V(palm); pn = (pn - al * pn.dot(al)).normalized()
        ax = (s.p["lowerarm_" + sd].tail - s.p["lowerarm_" + sd].head).normalized(); _, c = s.frame(sd)
        a, b = c - ax * c.dot(ax), pn - ax * pn.dot(ax)
        if a.length > .2 and b.length > .2:                       # donusun bir kismi on kola: bilek burusmasin
            t = math.degrees(math.atan2(a.cross(b).dot(ax), a.dot(b))); s.rot("lowerarm_" + sd, ax, max(-70, min(70, t * .6)))
        c0, c1 = s.frame(sd); M0 = Matrix((c0, c1, c0.cross(c1))).transposed(); M1 = Matrix((al, pn, al.cross(pn))).transposed()
        q = (M1 @ M0.inverted()).to_quaternion(); s.rot("hand_" + sd, q.axis, math.degrees(q.angle))
        for f in ("index", "middle", "ring", "pinky"):
            for i in (1, 2, 3):
                al, pn = s.frame(sd); s.rot("%s_%02d_%s" % (f, i, sd), al.cross(pn), curl * (1 if i < 3 else .7))
        for i in (2, 3): al, pn = s.frame(sd); s.rot("thumb_%02d_%s" % (i, sd), al.cross(pn), thumb)

    def arm(s, sd, upper, lower, **h):
        s.aim("upperarm_" + sd, upper); s.aim("lowerarm_" + sd, lower)
        if h: s.hand(sd, **h)

    def reach(s, sd, target, pole, **h):
        """Iki kemikli IK: bilek -> target, dirsek pole yonune."""
        a = s.head("upperarm_" + sd); l1, l2 = s.p["upperarm_" + sd].length, (s.head("hand_" + sd) - s.head("lowerarm_" + sd)).length
        d = V(target) - a; L = min(d.length, (l1 + l2) * .995); d.normalize(); x = (l1 * l1 - l2 * l2 + L * L) / (2 * L); y = math.sqrt(max(0, l1 * l1 - x * x))
        po = V(pole); po = (po - d * po.dot(d)).normalized(); el = a + d * x + po * y; s.arm(sd, el - a, a + d * L - el, **h)

    def bend(s, deg, neck=0, turn=0, side=0):
        for b in ("spine_01", "spine_02", "spine_03"): s.rot(b, (1, 0, 0), deg / 3); s.rot(b, (0, 0, 1), turn / 3); s.rot(b, (0, 1, 0), side / 3)
        for b in ("neck_01", "head"): s.rot(b, (1, 0, 0), neck / 2)

    def look(s, yaw=0, pitch=0, tilt=0):
        for b, k in (("neck_01", .4), ("head", .6)): s.rot(b, (0, 0, 1), yaw * k); s.rot(b, (1, 0, 0), pitch * k); s.rot(b, (0, 1, 0), tilt * k)


# ================================================================ basit silah / durbun (kutu + silindir), yerel: ileri -Y, ust Z
def gadget(name, build, M):
    bm = bmesh.new(); cl = bm.loops.layers.color.new("hd_col")
    def tag(vs, c):
        for f in {f for v in vs for f in v.link_faces}:
            for l in f.loops: l[cl] = (*c, 1)
    def box(c, sz, col, rx=0):
        r = bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation(V(c)) @ Matrix.Rotation(R(rx), 4, "X") @ Matrix.Diagonal((*sz, 1))); tag(r["verts"], col)
    def cyl(c, rad, ln, col, n=6, r2=None):
        r = bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=rad, radius2=r2 or rad, depth=ln, matrix=Matrix.Translation(V(c)) @ Matrix.Rotation(R(90), 4, "X")); tag(r["verts"], col)
    build(box, cyl); bm.transform(M); bmesh.ops.triangulate(bm, faces=bm.faces); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.append(emat("gadget", attr="hd_col")); smart_uv(o); return o


BLK, GUN, TAN = (.022, .023, .025), (.045, .047, .05), (.125, .108, .078)
def rifle(box, cyl):
    """M4 benzeri: kabza ustu orijin."""
    box((0, -.06, .035), (.036, .24, .062), GUN); box((0, -.31, .045), (.046, .27, .052), TAN); cyl((0, -.53, .045), .010, .18, BLK); cyl((0, -.63, .045), .015, .05, BLK)
    box((0, .015, -.045), (.030, .042, .095), BLK, -18); box((0, -.125, -.045), (.026, .062, .11), BLK, 8); box((0, -.145, -.125), (.026, .060, .07), BLK, 20)
    cyl((0, .10, .045), .014, .12, BLK); box((0, .21, .025), (.036, .15, .085), TAN); box((0, .28, .012), (.038, .016, .125), BLK)
    box((0, -.055, .075), (.026, .055, .02), BLK); cyl((0, -.055, .100), .021, .07, BLK, 8); box((0, -.40, .083), (.010, .014, .032), BLK)
def binoc(box, cyl):
    for x in (-.034, .034): cyl((x, -.055, 0), .029, .09, BLK, 8, .024); cyl((x, .010, 0), .019, .05, GUN, 8)
    box((0, -.035, .004), (.045, .05, .024), GUN)


# ================================================================ pozlar (P, karakter boyu olculeri P'den okunur) -> ek parcalar
def hold(P, pos, yaw, pitch, roll=0, fore=.30, pole_r=(-.7, .5, -1), pole_l=(.8, .2, -1), palm_l=(-.3, 0, 1)):
    """Tufegi yerlestirir, iki eli kabza ve el kundagina goturur."""
    M = Matrix.Translation(V(pos)) @ Matrix.Rotation(R(yaw), 4, "Z") @ Matrix.Rotation(R(pitch), 4, "X") @ Matrix.Rotation(R(roll), 4, "Y"); Q = M.to_3x3(); f, u, l = Q @ V((0, -1, 0)), Q @ V((0, 0, 1)), Q @ V((1, 0, 0))
    ar = (f * .75 - u * .65).normalized(); P.reach("r", V(pos) - u * .045 - ar * .085 - l * .028, pole_r, along=ar, palm=l, curl=48, thumb=20)
    pl = (u + l * palm_l[0]).normalized(); al = (f * .55 - l * .85).normalized(); P.reach("l", M @ V((0, -fore, .012)) - pl * .035 - al * .08, pole_l, along=al, palm=pl, curl=42, thumb=15)
    return [gadget("rifle", rifle, M)]


def p_sol_a(P):
    P.bend(6); P.look(18, 4); c = P.head("spine_03"); return hold(P, (-.13, c.y - .30, c.z - .13), 52, -20)
def p_sol_b(P):
    P.bend(3); P.look(-8, 2); h = P.head("head"); M = P.p["head"].matrix; e = P.eyes(); f = P.face(); s = f.cross(V((0, 0, 1))).normalized(); c = e + f * .075
    F = Matrix((-s, -f, V((-s).cross(-f)))).transposed().to_4x4()
    if F.determinant() < 0: F = Matrix((s, -f, s.cross(-f))).transposed().to_4x4()
    for sd, k in (("l", 1), ("r", -1)):
        lat = V((k, 0, 0)); al = (V((0, 0, 1)) * .75 - lat * .15 + f * .55).normalized(); pn = (-lat + V((0, .1, 0))).normalized()
        P.reach(sd, c + f * .03 + lat * .072 - al * .085, (k * .75, -.1, -1), along=al, palm=pn, curl=34, thumb=15)
    return [gadget("binoc", binoc, Matrix.Translation(c) @ F)]
def p_sol_roof(P):
    P.look(-22, 3); stance(P, -3, 6); c = P.head("spine_03"); return hold(P, (-.12, c.y - .27, c.z - .10), 62, 28, fore=.29)
def stance(P, out, back=0):
    for sd, k in (("l", 1), ("r", -1)):
        P.rot("thigh_" + sd, (0, 1, 0), -k * out); P.rot("thigh_" + sd, (1, 0, 0), -4 if sd == "l" else 4); P.rot("foot_" + sd, (0, 1, 0), k * out); P.rot("foot_" + sd, (1, 0, 0), 4 if sd == "l" else -4); P.rot("foot_" + sd, (0, 0, 1), k * back)
def p_civ_a(P):
    P.bend(24, -16); P.look(-16, -4)
    P.arm("l", (.42, -.62, -.70), (-.93, -.34, -.10), along=(-1, -.05, -.05), palm=(0, .2, -1), curl=14)
    P.arm("r", (-.42, -.62, -.70), (.95, -.16, .12), along=(1, .1, -.12), palm=(0, .25, -1), curl=16); return []
def p_civ_b(P):
    P.bend(8, -4, side=-3); P.look(8, 2, 5); P.arm("r", (-.72, -.50, .20), (-.10, -.28, 1), along=(-.12, -.05, 1), palm=(.1, -1, 0), curl=5, thumb=0)
    P.arm("l", (.34, -.40, -.95), (-.18, -.85, -.36), along=(-.2, -1, -.10), palm=(0, 0, -1), curl=10); return []
def p_civ_c(P):
    P.bend(4); P.look(14, 26); P.arm("l", (.34, -.42, -1), (-1, -.20, .12), along=(-1, .1, .1), palm=(0, 1, 0), curl=18)
    P.arm("r", (-.34, -.52, -1), (1, -.26, .02), along=(1, .1, .1), palm=(0, 1, 0), curl=18); return []
def sit(P, spread, knee, dz):
    for sd, k in (("l", 1), ("r", -1)):
        P.aim("thigh_" + sd, (k * spread, -1, dz)); P.aim("calf_" + sd, (k * .02, -knee[k < 0], -1)); d = V((k * .16, -1, 0)); f = P.p["foot_" + sd]; r = P.rest_foot[sd]; P.aim("foot_" + sd, d.normalized() * r[0] + V((0, 0, r[1])))
def p_sit_a(P):
    sit(P, .10, (.10, -.12), -.17); P.bend(4); P.look(24, 4, 4)
    for sd, k in (("l", 1), ("r", -1)):
        t = P.head("calf_" + sd) + V((-k * .01, .17, .135)); P.reach(sd, t, (k * .8, .7, -.5), along=(-k * .30, -1, -.12), palm=(0, 0, -1), curl=14)
    return []
def p_sit_b(P):
    sit(P, .30, (.02, .08), .09); P.bend(34, -22); P.look(-20, -4)
    for sd, k in (("l", 1), ("r", -1)):
        el = P.head("calf_" + sd) + V((-k * .01, .10, .10)); a = P.head("upperarm_" + sd); w = V((k * .045, el.y - .19, el.z + .03)); P.arm(sd, el - a, w - (a + (el - a).normalized() * P.p["upperarm_" + sd].length), along=(-k * .75, -.6, -.25), palm=(-k * .5, .5, -.3), curl=32)
    return []
def p_stand(P):
    stance(P, -6, 10); P.bend(-2, side=3); P.look(-18, 4); h = P.head("thigh_l")
    P.reach("l", h + V((.135, .03, .13)), (1, .45, .1), along=(-.75, -.5, -.45), palm=(-.7, .5, 0), curl=18)
    P.arm("r", (-.20, .05, -1), (-.05, -.20, -1), along=(.02, -.15, -1), palm=(1, .1, 0), curl=20); return []


# race: (caucasian, african, asian). top: tint (None = dokunun kendisi). hair: (ag, renk)
FIG = {
    "SM_Win_Soldier_A": dict(op="Rifleman", pose=p_sol_a, win=1), "SM_Win_Soldier_B": dict(op="HeavyGunner", pose=p_sol_b, win=1), "SM_Roof_Soldier": dict(op="Engineer", pose=p_sol_roof),
    "SM_Win_Civ_A": dict(pose=p_civ_a, win=1, rest=1, m=(1., .74, .5, .6, .55), race=(.9, .05, .05), skin="middleage_caucasian_male", eyes="grey", cloth="male_casualsuit03", shoes="shoes01", hair=("short02", (.21, .20, .185)), top=None, legs=(.9, .9, .9)),
    "SM_Win_Civ_B": dict(pose=p_civ_b, win=1, m=(0., .5, .5, .45, .55), race=(.05, .9, .05), skin="young_african_female", eyes="brown", cloth="female_casualsuit01", shoes="shoes06", hair=("afro01", (.018, .013, .010)), top=(.72, .40, .06), legs=(.8, .85, 1.)),
    "SM_Win_Civ_C": dict(pose=p_civ_c, win=1, back=.16, m=(1., .6, .4, .9, .5), race=(.1, .05, .85), skin="middleage_asian_male", eyes="brown", cloth="male_casualsuit06", shoes="shoes04", hair=("short04", (.016, .015, .015)), top=(.10, .27, .20), legs=(.62, .55, .45)),
    "SM_Roof_Civ_Sit_A": dict(pose=p_sit_a, seat=.45, m=(0., .52, .5, .5, .5), race=(.95, .0, .05), skin="young_caucasian_female", eyes="bluegreen", cloth="female_casualsuit01", shoes="shoes05", hair=("ponytail01", (.19, .075, .030)), top=(.62, .58, .52), legs=(.55, .60, .75)),
    "SM_Roof_Civ_Sit_B": dict(pose=p_sit_b, seat=.45, m=(1., .55, .65, .4, .6), race=(.05, .9, .05), skin="young_african_male", eyes="brown", cloth="male_casualsuit02", shoes="shoes05", hair=("short01", (.014, .012, .011)), top=(.48, .085, .055), legs=(.45, .45, .48)),
    "SM_Roof_Civ_Stand": dict(pose=p_stand, m=(0., .72, .4, .72, .56), race=(.15, .05, .8), skin="middleage_asian_female", eyes="brown", cloth="female_elegantsuit01", shoes="shoes04", hair=("bob02", (.032, .022, .018)), top=None, legs=(1., 1., 1.)),
}


# ================================================================ malzeme (hepsi emission; bake kaynagi)
def emat(name, img=None, tint=None, ao=None, attr=None, brow=None, strands=None):
    mt = bpy.data.materials.new("src_" + name); mt.use_nodes = True; nt = mt.node_tree; nt.nodes.clear(); N, K = nt.nodes.new, nt.links.new; out = N("ShaderNodeOutputMaterial"); em = N("ShaderNodeEmission"); K(em.outputs[0], out.inputs[0])
    def tex(p, uv="UVMap"):
        t = N("ShaderNodeTexImage"); t.image = bpy.data.images.load(p, check_existing=True); u = N("ShaderNodeUVMap"); u.uv_map = uv; K(u.outputs[0], t.inputs[0]); return t.outputs[0]
    def mul(a, c):
        m = N("ShaderNodeVectorMath"); m.operation = "MULTIPLY"; K(a, m.inputs[0])
        if isinstance(c, tuple): m.inputs[1].default_value = c
        else: K(c, m.inputs[1])
        return m.outputs[0]
    if attr: a = N("ShaderNodeVertexColor"); a.layer_name = attr; c = a.outputs[0]
    elif strands:
        u = N("ShaderNodeAttribute"); u.attribute_name = "rest"; sc = mul(u.outputs["Vector"], (150., 150., 16.)); n = N("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1; n.inputs["Detail"].default_value = 2; K(sc, n.inputs["Vector"])
        r = N("ShaderNodeMapRange"); r.inputs["From Min"].default_value = .3; r.inputs["From Max"].default_value = .7; r.inputs["To Min"].default_value = .55; r.inputs["To Max"].default_value = 1.5; K(n.outputs[0], r.inputs["Value"])
        cc = N("ShaderNodeCombineXYZ"); [K(r.outputs[0], cc.inputs[i]) for i in range(3)]; c = mul(cc.outputs[0], strands)
    else:
        c = tex(ao if ao else img); c = mul(c, tint) if tint else c
        if brow:                                                  # kaslar: MakeHuman teninde yok (alfa kart kullanmiyoruz)
            col, (ex, ey, ez) = brow; u = N("ShaderNodeAttribute"); u.attribute_name = "rest"; q = N("ShaderNodeSeparateXYZ"); K(u.outputs["Vector"], q.inputs[0])
            def M(op, a, b=0., cl=False):
                n = N("ShaderNodeMath"); n.operation = op; n.use_clamp = cl
                for i, v in enumerate((a, b)):
                    if isinstance(v, (int, float)): n.inputs[i].default_value = v
                    else: K(v, n.inputs[i])
                return n.outputs[0]
            dx = M("ABSOLUTE", M("SUBTRACT", M("ABSOLUTE", q.outputs[0]), ex + .002)); dz = M("ABSOLUTE", M("ADD", M("SUBTRACT", q.outputs[2], ez + .021), M("MULTIPLY", dx, .12)))
            fac = M("MULTIPLY", M("SUBTRACT", 1.6, M("DIVIDE", dz, .0036), True), M("MULTIPLY", M("LESS_THAN", dx, .023), M("LESS_THAN", q.outputs[1], ey + .014))); fac = M("MULTIPLY", fac, .8); mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; K(fac, mx.inputs[0]); K(c, mx.inputs[6]); mx.inputs[7].default_value = (*col, 1); c = mx.outputs[2]
    K(c, em.inputs[0]); return mt


# ================================================================ mesh yardimcilari
def only(o):
    bpy.context.view_layer.update()
    for x in bpy.context.view_layer.objects: x.select_set(False)
    o.hide_set(False); o.select_set(True); bpy.context.view_layer.objects.active = o
def apply(o, kind, **kw):
    only(o); md = o.modifiers.new("x", kind); [setattr(md, k, v) for k, v in kw.items()]; bpy.ops.object.modifier_apply(modifier=md.name)
def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
def smart_uv(o):
    if "UVMap" not in o.data.uv_layers: o.data.uv_layers.new(name="UVMap")
    only(o); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(angle_limit=R(60), island_margin=.01); bpy.ops.object.mode_set(mode="OBJECT")
def attr(o, name, vals, kind="FLOAT"):
    a = o.data.attributes.new(name, kind, "POINT"); a.data.foreach_set("vector" if kind == "FLOAT_VECTOR" else "value", np.asarray(vals, "f").ravel())
def coords(o): a = np.empty(len(o.data.vertices) * 3, "f"); o.data.vertices.foreach_get("co", a); return a.reshape(-1, 3)
def groups(o, prefixes):
    """Kose basina verilen onekli kemiklerin toplam agirligi."""
    ix = {g.index for g in o.vertex_groups if g.name.startswith(prefixes)}; return np.array([sum(g.weight for g in v.groups if g.group in ix) for v in o.data.vertices])
def split(o, mask, name):
    """mask'li yuzleri (yuz indeksi dizisi) ayri objeye alir."""
    n = o.copy(); n.data = o.data.copy(); n.name = name; bpy.context.scene.collection.objects.link(n)
    for ob, kill in ((o, mask), (n, ~mask)):
        bm = bmesh.new(); bm.from_mesh(ob.data); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[f for f, k in zip(bm.faces, kill) if k], context="FACES"); bm.to_mesh(ob.data); bm.free()
    return n
def face_mask(o, vmask): return np.array([all(vmask[i] for i in p.vertices) for p in o.data.polygons])
def islands(o):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); idx = np.full(len(bm.faces), -1); n = 0
    for f in bm.faces:
        if idx[f.index] >= 0: continue
        q = [f]; idx[f.index] = n
        while q:
            for e in q.pop().edges:
                for g in e.link_faces:
                    if idx[g.index] < 0: idx[g.index] = n; q.append(g)
        n += 1
    bm.free(); return idx, n


def uv_islands(o):
    uv = o.data.uv_layers.active.data; par = {}
    def f(x):
        while par.setdefault(x, x) != x: x = par[x]
        return x
    key = [[(o.data.loops[l].vertex_index, round(uv[l].uv[0], 5), round(uv[l].uv[1], 5)) for l in p.loop_indices] for p in o.data.polygons]
    for ks in key:
        for k in ks[1:]: par[f(k)] = f(ks[0])
    ids = {}; return np.array([ids.setdefault(f(ks[0]), len(ids)) for ks in key]), len(ids)


DIRS = [V((math.cos(i * 2.39996) * math.sqrt(1 - z * z), math.sin(i * 2.39996) * math.sqrt(1 - z * z), z)) for i in range(40) for z in [1 - (i + .5) / 20]]
def cull_hidden(parts):
    """Disaridan hicbir yonden gorunmeyen yuzleri siler (yelek / kiyafet altinda kalan govde)."""
    vs, fs = [], []
    for o in parts: b = len(vs); vs += [v.co.copy() for v in o.data.vertices]; fs += [[b + i for i in p.vertices] for p in o.data.polygons]
    bv = BVHTree.FromPolygons(vs, fs)
    for o in parts:
        kill = []
        for p in o.data.polygons:
            c = p.center + p.normal * .0015; kill.append(not any(d.dot(p.normal) > .05 and bv.ray_cast(c, d)[0] is None for d in DIRS))
        bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); k = np.array(kill)
        dead = [f for f in bm.faces if k[f.index] and all(k[g.index] for e in f.edges for g in e.link_faces)]   # kenarda bir sira birak
        bmesh.ops.delete(bm, geom=dead, context="FACES"); bm.to_mesh(o.data); bm.free()


def under(o, covers, dist=.035, rows=3):
    """Kiyafet / sac / ayakkabinin hemen altinda kalan ten: sadelesince disari tasmasin diye sil (acik kenarda 'rows' sira kalir)."""
    vs, fs = [], []
    for x in covers: b = len(vs); vs += [v.co.copy() for v in x.data.vertices]; fs += [[b + i for i in p.vertices] for p in x.data.polygons]
    bv = BVHTree.FromPolygons(vs, fs); k = np.array([bv.ray_cast(p.center - p.normal * .006, p.normal, dist)[0] is not None for p in o.data.polygons]); bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table()
    dead = [f for f in bm.faces if k[f.index]]
    for _ in range(rows): d = set(dead); dead = [f for f in dead if all(g in d for v in f.verts for g in v.link_faces)]
    bmesh.ops.delete(bm, geom=dead, context="FACES"); bm.to_mesh(o.data); bm.free()


def lowpoly(o, target, keep=None):
    """keep: kose basina 0..1 koruma (kafa, eller). Tek parca kalir ki ekler catlamasin."""
    dense = o.copy(); dense.data = o.data.copy(); bpy.context.scene.collection.objects.link(dense)
    apply(o, "TRIANGULATE")
    if keep is not None:
        vg = o.vertex_groups.new(name="_dec"); [vg.add([i], float(k), "REPLACE") for i, k in enumerate(keep)]; lo, hi = 0., 1.; kw = dict(vertex_group="_dec", invert_vertex_group=True, vertex_group_factor=1.)
        for _ in range(12):
            md = o.modifiers.new("d", "DECIMATE"); md.ratio = (lo + hi) / 2; [setattr(md, k, v) for k, v in kw.items()]; dg = bpy.context.evaluated_depsgraph_get(); dg.update(); n = sum(len(p.vertices) - 2 for p in o.evaluated_get(dg).data.polygons); lo, hi = (lo, md.ratio) if n > target else (md.ratio, hi); o.modifiers.remove(md)
        apply(o, "DECIMATE", ratio=lo, **kw)
    for _ in range(4):
        if tris(o) <= target: break
        apply(o, "DECIMATE", ratio=target / tris(o))
    for p in o.data.polygons: p.use_smooth = True
    apply(o, "DATA_TRANSFER", object=dense, use_loop_data=True, data_types_loops={"CUSTOM_NORMAL"}, loop_mapping="POLYINTERP_NEAREST"); bpy.data.objects.remove(dense, do_unlink=True)


def freeze(o):
    """Modifier'lari (maske + iskelet) uygula, dunya uzayina al, iskeletten kopar."""
    dg = bpy.context.evaluated_depsgraph_get(); dg.update(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    me.transform(o.matrix_world); n = bpy.data.objects.new("f_" + o.name, me); bpy.context.scene.collection.objects.link(n)
    for g in o.vertex_groups: n.vertex_groups.new(name=g.name)
    return n


# ================================================================ kaynak karakterler
def soldier(c):
    key = c["op"]
    with bpy.data.libraries.load(os.path.join(CHARS, "Upgraded_%s.blend" % key)) as (src, dst): dst.objects = [n for n in src.objects if n in ("OP_" + key, "SK_Operator_" + key)]
    rig, body = bpy.data.objects["OP_" + key], bpy.data.objects["SK_Operator_" + key]
    for o in (rig, body): bpy.context.scene.collection.objects.link(o)
    rig.location = (0, 0, 0); body.data.materials.clear(); body.data.materials.append(emat(key, OPTEX % key)); return rig, {"body": body}


def civilian(c):
    from bl_ext.user_default.mpfb.services.humanservice import HumanService as H
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    ud = LocationService.get_user_data(); P = lambda *a: os.path.join(ud, *a); g, age, mus, wei, hei = c["m"]
    body = H.create_human(scale=0.1, macro_detail_dict=dict(gender=g, age=age, muscle=mus, weight=wei, height=hei, proportions=.6, race=dict(zip(("caucasian", "african", "asian"), c["race"]))), feet_on_ground=True)
    rig = H.add_builtin_rig(body, "game_engine"); add = lambda k, n, t: H.add_mhclo_asset(P(k, n, n + ".mhclo"), body, asset_type=t, subdiv_levels=0)
    parts = dict(body=body, eyes=add("eyes", "low-poly", "Eyes"), cloth=add("clothes", c["cloth"], "Clothes"), shoes=add("clothes", c["shoes"], "Clothes"), hair=add("hair", c["hair"][0], "Hair"))
    png = lambda k, n, s="": sorted(f for f in glob.glob(P(k, n, "*.png")) if s in f)[0]; skin = [f for f in glob.glob(P("skins", c["skin"], "*.png")) if "diffuse" in f] or glob.glob(P("skins", c["skin"], "*.png"))
    col = tuple(x * .8 for x in c["hair"][1])
    # kas maskesi + dinlenme koordinati
    rest = coords(body); ix = {n: body.vertex_groups[n].index for n in ("joint-l-eye", "joint-r-eye")}; ey = {}
    for n, i in ix.items(): ey[n] = rest[[v.index for v in body.data.vertices if any(q.group == i for q in v.groups)]].mean(0)
    c["eyes_rest"] = V(sum(ey.values()) / 2); e = ey["joint-l-eye"]; brow = (col, (abs(float(e[0])), float(e[1]), float(e[2])))
    for o in (body, parts["hair"]): attr(o, "rest", coords(o), "FLOAT_VECTOR")
    def mats(o, *m): o.data.materials.clear(); [o.data.materials.append(x) for x in m]
    mats(body, emat("skin", skin[0], brow=brow)); mats(parts["eyes"], emat("eye", P("eyes", "materials", c["eyes"] + "_eye.png"))); mats(parts["shoes"], emat("shoe", png("clothes", c["shoes"], "diffuse")))
    cl = parts["cloth"]; dif, ao = png("clothes", c["cloth"], "diffuse"), png("clothes", c["cloth"], "_ao")
    mats(cl, emat("legs", dif, tint=c["legs"]), emat("top", dif) if c["top"] is None else emat("top", ao=ao, tint=c["top"]))
    idx, n = islands(cl); co = coords(cl); zc = np.array([co[list(p.vertices)].mean(0)[2] for p in cl.data.polygons]); pel = rig.data.bones["pelvis"].head_local.z
    for i in range(n):
        f = np.where(idx == i)[0]; top = zc[f].max() > pel + .25; print("  kumas adasi", i, len(f), round(zc[f].min(), 2), round(zc[f].max(), 2), "ust" if top else "alt")
        for k in f: cl.data.polygons[k].material_index = int(top)
    # sac: alfasi dusuk yuzleri at
    h = parts["hair"]; img = bpy.data.images.load(png("hair", c["hair"][0])); W, Hh = img.size; px = np.empty(W * Hh * 4, "f"); img.pixels.foreach_get(px); al = px.reshape(Hh, W, 4)[..., 3]; uv = h.data.uv_layers[0].data
    low = np.array([np.mean([al[int(uv[l].uv[1] % 1 * (Hh - 1)), int(uv[l].uv[0] % 1 * (W - 1))] for l in p.loop_indices]) < .45 for p in h.data.polygons]); print("  sac", len(low), "atilan", low.sum())
    if 0 < low.sum() < len(low) * .7: bm = bmesh.new(); bm.from_mesh(h.data); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[f for f, k in zip(bm.faces, low) if k], context="FACES"); bm.to_mesh(h.data); bm.free()
    mats(h, emat("hair", strands=c["hair"][1])); return rig, parts


def solid_hair(o):
    """Sac kartlari -> tek kapali kabuk (alfa yok)."""
    src = o.copy(); src.data = o.data.copy(); bpy.context.scene.collection.objects.link(src)
    apply(o, "SOLIDIFY", thickness=.012, offset=-.4); apply(o, "REMESH", mode="VOXEL", voxel_size=.0055); apply(o, "SMOOTH", factor=.5, iterations=3)
    apply(o, "DATA_TRANSFER", object=src, use_vert_data=False, use_loop_data=False); bv = BVHTree.FromObject(src, bpy.context.evaluated_depsgraph_get()); a = src.data.attributes["rest"].data; out = []
    for v in o.data.vertices: _, _, fi, _ = bv.find_nearest(v.co); vi = min(src.data.polygons[fi].vertices, key=lambda i: (src.data.vertices[i].co - v.co).length); out.append((V(a[vi].vector) + v.co - src.data.vertices[vi].co)[:])
    if "rest" in o.data.attributes: o.data.attributes.remove(o.data.attributes["rest"])
    attr(o, "rest", out, "FLOAT_VECTOR"); mt = src.data.materials[0]; bpy.data.objects.remove(src, do_unlink=True); o.data.materials.clear(); o.data.materials.append(mt)
    for p in o.data.polygons: p.material_index = 0; p.use_smooth = True
    # ic yuzeyi (kafaya bakan) atmak icin gizli yuz elemesi yeterli


def shell(o):
    """Asker: 29 bin ucgenlik ust uste parcalar dogrudan sadelesince kiymik kiymik oluyor. Voxel ile tek kabuk yap, rengi yogun halden ara dokuya bake et."""
    src = o.copy(); src.data = o.data.copy(); bpy.context.scene.collection.objects.link(src); src.name = "dense"
    apply(o, "SOLIDIFY", thickness=.012, offset=-1); apply(o, "REMESH", mode="VOXEL", voxel_size=.0075); apply(o, "SMOOTH", factor=.5, iterations=2)
    idx, n = islands(o); ar = np.array([p.area for p in o.data.polygons]); small = np.array([ar[idx == i].sum() < .012 for i in range(n)])[idx]; print("  kabuk", tris(o), "ada", n)
    if small.any(): bpy.data.objects.remove(split(o, small, "x"), do_unlink=True)
    cull_hidden([o]); return src


def pull(src, parts, name):
    """Yogun modelin rengi -> sade kabugun ara dokusu (secili -> etkin bake)."""
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 4; sc.render.bake.margin = 8; im = bpy.data.images.new("mid_" + name, 1024, 1024); im.generated_color = (.05, .05, .035, 1)
    only(parts[0]); [p.select_set(True) for p in parts]; bpy.ops.object.join(); o = parts[0]; smart_uv(o); mt = bpy.data.materials.new("tmp"); mt.use_nodes = True; t = mt.node_tree.nodes.new("ShaderNodeTexImage"); t.image = im; mt.node_tree.nodes.active = t; o.data.materials.clear(); o.data.materials.append(mt)
    for p in o.data.polygons: p.material_index = 0
    hid = [x for x in bpy.data.objects if x not in (src, o) and not x.hide_render]
    for x in hid: x.hide_render = True
    only(o); src.select_set(True); sc.render.bake.use_clear = True; bpy.ops.object.bake(type="EMIT", use_selected_to_active=True, cage_extrusion=.025, max_ray_distance=.06)
    for x in hid: x.hide_render = False
    bpy.data.objects.remove(src, do_unlink=True); path = os.path.join(OUT, "work", "mid_%s.png" % name); os.makedirs(os.path.dirname(path), exist_ok=True); im.filepath_raw = path; im.file_format = "PNG"; im.save(); o.data.materials.clear(); o.data.materials.append(emat("mid_" + name, path)); return o


def build(name, c):
    print("==", name, flush=True); random.seed(name); rig, src = soldier(c) if "op" in c else civilian(c)
    P = Pose(rig); er = c.get("eyes_rest"); hb = rig.data.bones["head"]
    if er is None: er = hb.head_local + V((0, -.09, .075))
    P.eyes = lambda: P.p["head"].matrix @ hb.matrix_local.inverted() @ er
    P.face = lambda: ((P.p["head"].matrix @ hb.matrix_local.inverted()).to_3x3() @ V((0, -1, 0))).normalized(); P.rest_foot = {}
    for sd in "lr": d = (rig.data.bones["foot_" + sd].tail_local - rig.data.bones["foot_" + sd].head_local).normalized(); P.rest_foot[sd] = (math.hypot(d.x, d.y), d.z)
    extra = c["pose"](P); parts = {k: freeze(o) for k, o in src.items()}; pelvis = P.head("pelvis"); neckz = P.head("neck_01").z
    for o in list(src.values()) + [rig]: bpy.data.objects.remove(o, do_unlink=True)
    # yerlesim
    allv = np.concatenate([coords(o) for o in parts.values()]); body = parts["body"]
    if c.get("win"):
        core = np.concatenate([coords(o)[groups(o, ("spine", "pelvis", "neck", "head", "clavicle", "breast")) > .6] for k, o in parts.items() if k in ("body", "cloth")]); core = core[core[:, 2] > pelvis.z - .1]; dy = c.get("back", .02) - core[:, 1].min()
        if c.get("rest"): fa = np.concatenate([coords(o)[groups(o, ("lowerarm",)) > .7] for k, o in parts.items() if k in ("body", "cloth")]); dz = .003 - fa[:, 2].min()
        else: dz = -pelvis.z + .02
        if c["pose"] is p_civ_b: ha = coords(body)[groups(body, ("hand_l", "index_01_l", "middle_01_l")) > .5]; dz = .004 - ha[:, 2].min()
        dy = max(dy, -.245 - min([allv[:, 1].min()] + [coords(g)[:, 1].min() for g in extra]))      # kol / silah pencereden en cok 0.25 m tassin
        off = V((-pelvis.x, dy, dz))
    elif c.get("seat"):
        o = parts["cloth"]; q = coords(o); hip = q[(groups(o, ("pelvis", "thigh")) > .7) & (q[:, 1] > pelvis.y - .12)]; off = V((-pelvis.x, -pelvis.y, c["seat"] - np.percentile(hip[:, 2], 1)))
        print("  oturma: ayak tabani z", round(float(allv[:, 2].min() + off.z), 3))
    else: off = V((-pelvis.x, -pelvis.y, -allv[:, 2].min()))
    obs = {**parts, **{"g%d" % i: o for i, o in enumerate(extra)}}
    for o in obs.values(): o.data.transform(Matrix.Translation(off))
    if "hair" in obs: solid_hair(obs["hair"])
    if c.get("win"):
        for k, o in list(obs.items()):
            bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, -.35), plane_no=(0, 0, -1), clear_outer=True); bm.to_mesh(o.data); bm.free()
            if not o.data.polygons: bpy.data.objects.remove(o, do_unlink=True); del obs[k]
    if "op" in c:
        from mathutils.kdtree import KDTree
        o = obs["body"]; co = coords(o); W = {k: groups(o, g) > .5 for k, g in (("head", ("head", "neck")), ("hands", ("hand", "index", "middle", "ring", "pinky", "thumb")))}; kd = KDTree(len(co)); [kd.insert(q, i) for i, q in enumerate(co)]; kd.balance(); dense = shell(o)
    else:
        if c.get("seat"):                                         # gomlek etegi bacak arasina sarkmasin, kucaga otursun
            o = obs["cloth"]
            for i in {i for p in o.data.polygons if p.material_index for i in p.vertices}:
                q = o.data.vertices[i].co
                if q.y < -.05: q.z = max(q.z, c["seat"] + .115)
        cull_hidden(list(obs.values())); under(obs["body"], [obs[k] for k in ("cloth", "hair", "shoes") if k in obs])
        if "shoes" in obs: under(obs["shoes"], [obs["cloth"]], rows=1)
    fixed = sum(tris(o) for k, o in obs.items() if k[0] == "g")
    if "op" in c:                                                 # kafa (kask) daha yogun kalsin; ufak kopuk parcalar gitsin
        o = obs["body"]; lowpoly(o, 14000); near = np.array([kd.find(v.co)[1] for v in o.data.vertices]); keep = np.maximum(W["head"][near] * .55, W["hands"][near] * .5); T = dict(body=MAXTRI - fixed)
    else:
        o = obs["body"]; keep = np.maximum(groups(o, ("head", "neck")) * .6, groups(o, ("hand", "index", "middle", "ring", "pinky", "thumb")) * .35); left = MAXTRI - fixed; T = dict(body=1020, eyes=40, hair=400, shoes=200); T = {k: min(t, tris(obs[k])) for k, t in T.items() if k in obs}; T["cloth"] = left - sum(T.values())
    print("  yogun", {k: tris(o) for k, o in obs.items()}, "hedef", T)
    for k, t in T.items():
        if len(obs[k].data.polygons): lowpoly(obs[k], max(t, 8), keep if k == "body" else None)
    if "op" in c: obs["body"] = pull(dense, [obs["body"]], name)
    if "hair" in obs: smart_uv(obs["hair"])
    zneck = neckz + off.z
    for k, o in obs.items():                                      # atlas agirligi: yuz > sac/kiyafet
        ll = o.data.uv_layers; keep = "UVMap" if "UVMap" in ll else ll[0].name; ll[keep].name = "UVMap"
        for l in [l.name for l in ll if l.name != "UVMap"]: ll.remove(ll[l])
        n = ll.new(name="Atlas"); buf = np.empty(len(o.data.loops) * 2, "f"); ll["UVMap"].data.foreach_get("uv", buf); n.data.foreach_set("uv", buf)
        wt = np.full(len(o.data.polygons), {"hair": .8, "shoes": .8}.get(k, 1.))
        if k == "body" and "op" not in c:                         # yuz adasi daha buyuk
            idx, m = uv_islands(o); up = np.array([p.center.z for p in o.data.polygons]) > zneck
            for i in range(m): wt[idx == i] = 1.7 if up[idx == i].mean() > .5 else 1.
        w = o.data.attributes.new("uvw", "FLOAT", "FACE"); w.data.foreach_set("value", wt)
    for k, o in obs.items(): o.vertex_groups.clear(); o.select_set(False)
    first = next(iter(obs.values())); only(first); [o.select_set(True) for o in obs.values()]; bpy.ops.object.join(); first.name = name; first.data.name = name
    first.data.transform(Matrix.Rotation(math.pi, 4, "Z")); first.data.update()
    for i in range(len(first.data.materials)): first.data.materials[i].name = name + "_%d" % i
    return first


# ================================================================ atlas
def pack(obs):
    bpy.context.view_layer.update()
    for o in bpy.context.view_layer.objects: o.select_set(False)
    for o in obs: o.select_set(True); o.data.uv_layers.active = o.data.uv_layers["Atlas"]
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.mode_set(mode="EDIT"); bpy.context.scene.tool_settings.use_uv_select_sync = True; bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode="OBJECT")
    for o in obs:                                                 # agirlik: ada olcegi (ada ici sabit oldugu icin bozulmaz)
        w = o.data.attributes["uvw"].data; uv = o.data.uv_layers["Atlas"].data
        for p in o.data.polygons:
            for l in p.loop_indices: uv[l].uv = uv[l].uv * w[p.index].value
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin_method="FRACTION", margin=.0022, rotate=True, scale=True); bpy.ops.object.mode_set(mode="OBJECT")


def bake(obs):
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.render.bake.use_clear = False; sc.render.bake.margin = 6; got = {}
    if sc.world is None: sc.world = bpy.data.worlds.new("w")
    sc.world.light_settings.distance = .35
    for what, spp in (("EMIT", 4), ("AO", 48)):
        im = bpy.data.images.new("bk_" + what, ATLAS, ATLAS, float_buffer=True); im.colorspace_settings.name = "Non-Color"; im.generated_color = (0, 0, 0, 0); sc.cycles.samples = spp
        for o in obs:
            for x in obs: x.hide_render = x != o
            for mt in o.data.materials: t = mt.node_tree.nodes.new("ShaderNodeTexImage"); t.image = im; u = mt.node_tree.nodes.new("ShaderNodeUVMap"); u.uv_map = "Atlas"; mt.node_tree.links.new(u.outputs[0], t.inputs[0]); mt.node_tree.nodes.active = t
            only(o); o.data.uv_layers.active = o.data.uv_layers["Atlas"]; bpy.ops.object.bake(type=what)
        a = np.empty(ATLAS * ATLAS * 4, "f"); im.pixels.foreach_get(a); got[what] = a.reshape(-1, 4)
    lin = np.clip(got["EMIT"][:, :3], 0, 1) * (1 - .55 * (1 - np.clip(got["AO"][:, :1], 0, 1))); empty = got["EMIT"][:, 3] < .01; lin[empty] = (.10, .085, .07)
    s = np.where(lin <= .0031308, lin * 12.92, 1.055 * np.power(np.maximum(lin, 1e-6), 1 / 2.4) - .055); print("ATLAS doluluk", round(1 - empty.mean(), 3))
    img = bpy.data.images.new("T_UpPeople_Albedo", ATLAS, ATLAS, alpha=False); img.pixels.foreach_set(np.concatenate([s, np.ones((len(s), 1))], 1).astype("f").ravel()); img.filepath_raw = os.path.join(OUT, "T_UpPeople_Albedo.png"); img.file_format = "PNG"; img.save()
    for x in obs: x.hide_render = False


def finish(obs):
    mt = bpy.data.materials.new("People"); mt.use_nodes = True; nt = mt.node_tree; t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(OUT, "T_UpPeople_Albedo.png")); b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Roughness"].default_value = .8; nt.links.new(t.outputs[0], b.inputs["Base Color"])
    rep = {}
    for o in obs:
        for a in [a.name for a in o.data.attributes if a.name in ("uvw", "rest", "hd_col")]: o.data.attributes.remove(o.data.attributes[a])
        for a in [a.name for a in o.data.color_attributes]: o.data.color_attributes.remove(o.data.color_attributes[a])
        o.data.uv_layers.remove(o.data.uv_layers["UVMap"]); o.data.uv_layers["Atlas"].name = "UVMap"; o.data.materials.clear(); o.data.materials.append(mt)
        for p in o.data.polygons: p.material_index = 0
        E.OUT = OUT; n = E.export(o); c = coords(o); u = np.stack([-c[:, 0], c[:, 2], -c[:, 1]], 1); rep[o.name] = dict(tris=n, min=[round(float(x), 3) for x in u.min(0)], max=[round(float(x), 3) for x in u.max(0)])
    json.dump(rep, open(os.path.join(OUT, "people_report.json"), "w"), indent=1); return rep


# ================================================================ onizleme: FBX'ler geri okunur
def preview():
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; mt = bpy.data.materials.new("Pv"); mt.use_nodes = True; nt = mt.node_tree; t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(OUT, "T_UpPeople_Albedo.png")); b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Roughness"].default_value = .8; nt.links.new(t.outputs[0], b.inputs["Base Color"]); mt.use_backface_culling = True
    wall = bpy.data.materials.new("Wall"); wall.use_nodes = True; wall.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.30, .27, .24, 1); dark = bpy.data.materials.new("Dark"); dark.use_nodes = True; dark.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.05, .05, .055, 1)
    def cube(c, s, m): bpy.ops.mesh.primitive_cube_add(size=1, location=c); o = bpy.context.object; o.scale = s; o.data.materials.append(m)
    names = [n for n in FIG if os.path.exists(os.path.join(OUT, n + ".fbx"))]; wins = [n for n in names if FIG[n].get("win")]; roofs = [n for n in names if n not in wins]
    for row, (lst, z0) in enumerate(((wins, 0.), (roofs, -4.))):
        for i, n in enumerate(lst):
            for k, yaw in enumerate((0, 40)):
                bpy.ops.object.select_all(action="DESELECT"); bpy.ops.import_scene.fbx(filepath=os.path.join(OUT, n + ".fbx")); o = bpy.context.selected_objects[0]; o.data.materials.clear(); o.data.materials.append(mt); x = (i * 2 + k) * 1.75
                # iceri alinan FBX Blender'da on yuzu +Y'ye verir; kamera +Y'den bakar
                T = Matrix.Translation((-x, 0, z0)) @ Matrix.Rotation(R(yaw), 4, "Z"); o.matrix_world = T @ o.matrix_world
                n0 = len(bpy.data.objects); before = set(bpy.data.objects)
                if row == 0:
                    for c_, s_ in (((0, -.05, -.25), (1.6, .3, .5)), ((0, -.05, 1.8), (1.6, .3, .2)), ((-.7, -.05, .85), (.2, .3, 1.7)), ((.7, -.05, .85), (.2, .3, 1.7))): cube((c_[0], c_[1], c_[2]), s_, wall)
                    cube((0, -1.2, .8), (1.6, .05, 2.4), dark)
                else:
                    cube((0, 0, -.03), (1.5, 1.5, .06), wall)
                    if "Sit" in n: cube((0, -.10, .215), (.5, .42, .43), dark)
                for q in set(bpy.data.objects) - before: bpy.context.view_layer.update(); q.matrix_world = T @ q.matrix_world
    sun = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN")); sun.data.energy = 3.2; sun.data.angle = .05; sun.rotation_euler = V((.5, 1, 1.1)).to_track_quat("Z", "Y").to_euler(); sc.collection.objects.link(sun)
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True; sc.world.node_tree.nodes["Background"].inputs[0].default_value = (.55, .62, .72, 1); sc.world.node_tree.nodes["Background"].inputs[1].default_value = .7
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; sc.render.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = 24; sc.view_settings.view_transform = "Standard"
    def shot(f, c, wd, res, el=8, persp=None):
        cam.data.type = "PERSP" if persp else "ORTHO"; cam.data.ortho_scale = wd; d = V((0, math.cos(R(el)), math.sin(R(el)))); cam.location = V(c) + d * (persp or 20); cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        if persp: cam.data.angle = R(40)
        sc.render.resolution_x, sc.render.resolution_y = res; sc.render.filepath = os.path.join(OUT, f); bpy.ops.render.render(write_still=True)
    shot("preview_win_1.png", (-4.375, 0, .75), 10.5, (1800, 420)); shot("preview_win_2.png", (-13.125, 0, .75), 7, (1500, 520))
    shot("preview_roof.png", (-3.5 * 1.75, 0, -4 + .9), 14, (1900, 330), 15); shot("preview_game_25m.png", (-7.5, 0, -1.2), 0, (1280, 720), 40, 25)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if "--preview" not in A:
        bpy.ops.wm.read_homefile(use_empty=True); obs = [build(n, c) for n, c in FIG.items() if not ONLY or n in ONLY]; pack(obs); bake(obs)
        for n, r in finish(obs).items(): print("SONUC", n, r)
    preview()
