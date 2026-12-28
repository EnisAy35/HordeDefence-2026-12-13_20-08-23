"""HordeDefence - bina yukseltme insanlari: pencerede / catida duran SABIT (animasyonsuz) figurler, normal ve maske haritali.

  blender -b -P Tools/Blender/build_upgrade_people.py -- <cikti klasoru> [--only Ad,Ad] [--preview yalniz render]
  (--factory-startup KULLANMA: siviller MPFB eklentisi + MakeHuman CC0 paketiyle uretilir. --only atlasi yalniz o figurlerle yazar.)

Askerler: Upgraded_<Sinif>.blend (salt okunur) -> voxel kabuk; renk/normal/maske yogun halden bake. Silah: Assets/Art/Weapons/SM_Weapon_*.fbx.
Siviller: MPFB govdesi; kiyafet A-pozunda dikilir, poz verilince KUMAS SIMULASYONU ile gercek kivrim alir (rest_shape_key), sonra bake.
Cikti: SM_*.fbx (tek yuva "People"), T_UpPeople_Albedo (sRGB), _Normal (OpenGL Y+), _Mask (dogrusal: R=AO, G=puruzsuzluk).
Calisma uzayi: karakter -Y'ye bakar, sol = +X, Z yukari. Yazmadan once 180 derece doner -> Unity'de on yuz -Z (hd_env.U).
"""
import bpy, bmesh, glob, json, math, os, random, shutil, subprocess, sys, tempfile, time
import numpy as np
from mathutils import Matrix, Vector, noise as mnoise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import hd_env as E

A = sys.argv[sys.argv.index("--") + 1:]
OUT = os.path.abspath(A[0]); ONLY = A[A.index("--only") + 1].split(",") if "--only" in A else None
ATLAS, PAD, ROOF, WIN = 2048, 8, 5950, 3950
if "--fast" in sys.argv: ATLAS = 1024                         # deneme: kucuk atlas, az ornek
CHARS = os.path.join(E.ROOT, "ArtSource", "Blender", "Characters")
OPTEX = os.path.join(E.ROOT, "Assets", "Art", "Characters", "Operators", "Textures", "T_Operator_%s_%s.png")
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


# ================================================================ mesh yardimcilari
def link(n, me): o = bpy.data.objects.new(n, me); bpy.context.scene.collection.objects.link(o); return o
def dup(o, n=None): c = o.copy(); c.data = o.data.copy(); c.name = n or o.name + "_c"; bpy.context.scene.collection.objects.link(c); return c
def kill(o): bpy.data.objects.remove(o, do_unlink=True)
def only(o):
    bpy.context.view_layer.update()
    for x in bpy.context.view_layer.objects: x.select_set(False)
    o.hide_set(False); o.select_set(True); bpy.context.view_layer.objects.active = o
def apply(o, kind, **kw):
    only(o); md = o.modifiers.new("x", kind); [setattr(md, k, v) for k, v in kw.items()]
    while o.modifiers[0] != md: bpy.ops.object.modifier_move_up(modifier=md.name)
    bpy.ops.object.modifier_apply(modifier=md.name)
def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
def coords(o): a = np.empty(len(o.data.vertices) * 3, "f"); o.data.vertices.foreach_get("co", a); return a.reshape(-1, 3)
def put(o, a): o.data.vertices.foreach_set("co", np.asarray(a, "f").ravel()); o.data.update()
def normals(o): a = np.empty(len(o.data.vertices) * 3, "f"); o.data.vertices.foreach_get("normal", a); return a.reshape(-1, 3)
def setmat(o, *m):
    o.data.materials.clear(); [o.data.materials.append(x) for x in m]
def attr(o, name, vals, kind="FLOAT"):
    if name in o.data.attributes: o.data.attributes.remove(o.data.attributes[name])
    a = o.data.attributes.new(name, kind, "POINT"); a.data.foreach_set("vector" if kind == "FLOAT_VECTOR" else "value", np.asarray(vals, "f").ravel())
def rest_of(o): a = np.empty(len(o.data.vertices) * 3, "f"); o.data.attributes["rest"].data.foreach_get("vector", a); return a.reshape(-1, 3)
def groups(o, prefixes):
    ix = {g.index for g in o.vertex_groups if g.name.startswith(prefixes)}; return np.array([sum(g.weight for g in v.groups if g.group in ix) for v in o.data.vertices])
def drop_faces(o, mask):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[f for f, k in zip(bm.faces, mask) if k], context="FACES"); bm.to_mesh(o.data); bm.free()
def split(o, mask, name):
    n = dup(o, name); drop_faces(o, mask); drop_faces(n, ~mask); return n
def tree(*obs):
    vs, fs = [], []
    for x in obs: b = len(vs); vs += [v.co.copy() for v in x.data.vertices]; fs += [[b + i for i in p.vertices] for p in x.data.polygons]
    return BVHTree.FromPolygons(vs, fs)
def weld(o, d=1e-5): bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=d); bm.to_mesh(o.data); bm.free()
def smooth(o):
    for p in o.data.polygons: p.use_smooth = True
def smart_uv(o, ang=66):
    if "UVMap" not in o.data.uv_layers: o.data.uv_layers.new(name="UVMap")
    only(o); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(angle_limit=R(ang), island_margin=.004); bpy.ops.object.mode_set(mode="OBJECT")
def cluster_uv(o, cone=.45, least=12):
    """Az ve buyuk ada: normal konisiyle bolge buyut, kucukleri komsuya kat, sinirlari dikis yapip ac."""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); lab = {}; reg = []
    def grow(seed, cone, free):
        i = len(reg); avg = seed.normal * seed.calc_area(); lab[seed] = i; fs = [seed]; q = [seed]
        while q:
            f = q.pop(0)
            for e in f.edges:
                for g in e.link_faces:
                    if g not in lab and g.normal.dot(avg.normalized()) > cone: lab[g] = i; avg += g.normal * g.calc_area(); fs.append(g); q.append(g)
        reg.append(fs)
    for f in sorted(bm.faces, key=lambda f: -f.calc_area()):
        if f not in lab: grow(f, cone, None)
    for _ in range(4):
        for i in sorted(range(len(reg)), key=lambda i: len(reg[i])):
            if not reg[i] or len(reg[i]) >= least: continue
            n = {}
            for f in reg[i]:
                for e in f.edges:
                    for g in e.link_faces:
                        if lab[g] != i: n[lab[g]] = n.get(lab[g], 0) + e.calc_length()
            if n: j = max(n, key=n.get); [lab.__setitem__(f, j) for f in reg[i]]; reg[j] += reg[i]; reg[i] = []
    for e in bm.edges: e.seam = len({lab[f] for f in e.link_faces}) > 1
    bm.to_mesh(o.data); bm.free(); [o.data.uv_layers.remove(l) for l in list(o.data.uv_layers)]; o.data.uv_layers.new(name="UVMap"); only(o); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", iterations=30, margin=.002); bpy.ops.object.mode_set(mode="OBJECT")
    idx, n = uv_islands(o); uv = o.data.uv_layers["UVMap"].data; me = o.data; q = np.array([[uv[l].uv[:] for l in p.loop_indices[:3]] for p in me.polygons]); ua = np.abs(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])) / 2; wa = np.array([max(p.area, 1e-9) for p in me.polygons]); lr = np.log(np.maximum(ua / wa, 1e-9)); bad = np.zeros(n, bool)
    for i in range(n): f = idx == i; w = wa[f] / wa[f].sum(); mu = (lr[f] * w).sum(); bad[i] = f.sum() > 3 and math.sqrt(((lr[f] - mu) ** 2 * w).sum()) > .55
    med = float(np.median(lr)); bad |= np.array([abs((lr[idx == i] * wa[idx == i]).sum() / wa[idx == i].sum() - med) > 2.2 or (ua[idx == i] < 1e-10).mean() > .2 for i in range(n)])      # tumuyle cokmus ada (acilim cozulemedi)
    if bad.any():
        me.polygons.foreach_set("select", bad[idx]); only(o); bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.uv.smart_project(angle_limit=R(72), island_margin=.002); bpy.ops.object.mode_set(mode="OBJECT")
    print("   bozuk ada", int(bad.sum()), "/", n, "bolge", sum(1 for x in reg if x))


def proj_uv(o, M):
    """Silah: yan / ust / on izdusum, metre olceginde. Ust uste binen adalar pack'te birlikte kalir -> yuzlerce kirinti yerine 3 parca."""
    if "UVMap" not in o.data.uv_layers: o.data.uv_layers.new(name="UVMap")
    uv = o.data.uv_layers["UVMap"].data; Q = M.to_3x3()
    for p in o.data.polygons:
        n = Q @ p.normal; a = max(range(3), key=lambda i: abs(n[i])); i, j, off = ((1, 2, (0, 0)), (0, 2, (0, .5)), (1, 0, (0, 1.)))[a]
        for l in p.loop_indices: c = M @ o.data.vertices[o.data.loops[l].vertex_index].co; uv[l].uv = (c[i] + off[0], c[j] + off[1])
    o["proj"] = 1


def ridge(p, seed=0.): return max(0., 1 - abs(mnoise.noise(p + V((seed, seed * .7, -seed)))) * 2.6) ** 1.6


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
def cull_hidden(parts, only=None, guard=()):
    """Disaridan hicbir yonden gorunmeyen yuzleri siler (yelek / kiyafet altinda kalan govde)."""
    vs, fs = [], []
    for o in parts: b = len(vs); vs += [v.co.copy() for v in o.data.vertices]; fs += [[b + i for i in p.vertices] for p in o.data.polygons]
    bv = BVHTree.FromPolygons(vs, fs)
    for o in only or parts:
        kill = []
        for p in o.data.polygons:
            c = p.center + p.normal * .0015; kill.append(not (guard and o.name == "f_body" and any((c - g).length < q for g, q in guard)) and not any(d.dot(p.normal) > .05 and bv.ray_cast(c, d)[0] is None for d in DIRS))
        bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); k = np.array(kill)
        dead = [f for f in bm.faces if k[f.index]]
        for _ in range(3 if o.name.startswith("f_") and o.name != "f_body" else 1): d = set(dead); dead = [f for f in dead if all(g in d for v in f.verts for g in v.link_faces)]   # kenarda sira birak: kivrimda delik acilmasin
        bmesh.ops.delete(bm, geom=dead, context="FACES"); bm.to_mesh(o.data); bm.free()


def under(o, covers, dist=.035, rows=3, guard=()):
    """Kiyafet / sac / ayakkabinin hemen altinda kalan ten: sadelesince disari tasmasin diye sil (acik kenarda 'rows' sira kalir)."""
    vs, fs = [], []
    for x in covers: b = len(vs); vs += [v.co.copy() for v in x.data.vertices]; fs += [[b + i for i in p.vertices] for p in x.data.polygons]
    bv = BVHTree.FromPolygons(vs, fs); k = np.array([bv.ray_cast(p.center - p.normal * .006, p.normal, dist)[0] is not None for p in o.data.polygons]); bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table()
    dead = [f for f in bm.faces if k[f.index]]
    for _ in range(rows): d = set(dead); dead = [f for f in dead if all(g in d for v in f.verts for g in v.link_faces)]
    if guard:
        near = lambda f: any((f.calc_center_median() - g).length < q for g, q in guard); bm.normal_update(); kept = {v for f in dead if near(f) for v in f.verts}; dead = [f for f in dead if not near(f)]
        for v, n in [(v, v.normal.copy()) for v in kept]: v.co -= n * .003      # ortulu kalan ten biraz iceri: sadelesince kumasi delmesin
    bmesh.ops.delete(bm, geom=dead, context="FACES"); bm.to_mesh(o.data); bm.free()


def lowpoly(o, target, keep=None):
    """keep: kose basina 0..1 koruma (kafa, eller)."""
    apply(o, "TRIANGULATE")
    if keep is not None and tris(o) > target:
        vg = o.vertex_groups.new(name="_dec"); [vg.add([i], float(k), "REPLACE") for i, k in enumerate(keep)]; lo, hi = 0., 1.; kw = dict(vertex_group="_dec", invert_vertex_group=True, vertex_group_factor=1.)
        for _ in range(11):
            md = o.modifiers.new("d", "DECIMATE"); md.ratio = (lo + hi) / 2; [setattr(md, k, v) for k, v in kw.items()]; dg = bpy.context.evaluated_depsgraph_get(); dg.update(); n = sum(len(p.vertices) - 2 for p in o.evaluated_get(dg).data.polygons); lo, hi = (lo, md.ratio) if n > target else (md.ratio, hi); o.modifiers.remove(md)
        apply(o, "DECIMATE", ratio=lo, **kw)
    for _ in range(4):
        if tris(o) <= target: break
        apply(o, "DECIMATE", ratio=target / tris(o))
    smooth(o)


def freeze(o, mask=True):
    """Modifier'lari uygula, iskeletten kopar. mask=False: MPFB'nin kiyafet alti maskeleri kapali."""
    ms = [m for m in o.modifiers if m.type == "MASK" and "helper" not in m.name.lower() and not mask]; st = [m.show_viewport for m in ms]
    for m in ms: m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get(); dg.update(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg); me.transform(o.matrix_world); n = link("f_" + o.name, me)
    for g in o.vertex_groups: n.vertex_groups.new(name=g.name)
    for m, x in zip(ms, st): m.show_viewport = x
    return n


# ================================================================ malzeme: her kaynak kendi renk / puruzsuzluk / normal kanallarini tasir
class Mat:
    """Kucuk dugum yazici. finish(col, smooth, normal) sonrasi set_pass() bake kanalini secer."""
    def __init__(s, name): s.m = bpy.data.materials.new("src_" + name); s.m.use_nodes = True; s.nt = s.m.node_tree; s.nt.nodes.clear()
    def n(s, t, **kw): x = s.nt.nodes.new("ShaderNode" + t); [setattr(x, k, v) for k, v in kw.items()]; return x
    def k(s, a, b): s.nt.links.new(a, b)
    def put(s, v, sock):
        if isinstance(v, (int, float)): sock.default_value = v if sock.type == "VALUE" else ((v, v, v, 1) if sock.type == "RGBA" else (v, v, v))
        elif isinstance(v, tuple): sock.default_value = (*v, 1) if sock.type == "RGBA" else v
        else: s.k(v, sock)
    def math(s, op, a, b=0., cl=False): x = s.n("Math", operation=op, use_clamp=cl); s.put(a, x.inputs[0]); s.put(b, x.inputs[1]); return x.outputs[0]
    def mix(s, a, b, f, mode="MIX"): x = s.n("Mix", data_type="RGBA", blend_type=mode); s.put(f, x.inputs[0]); s.put(a, x.inputs[6]); s.put(b, x.inputs[7]); return x.outputs[2]
    def mul(s, a, b): return s.mix(a, b, 1., "MULTIPLY")
    def tex(s, path, data=False):
        t = s.n("TexImage"); t.image = bpy.data.images.load(path, check_existing=True); u = s.n("UVMap", uv_map="UVMap"); s.k(u.outputs[0], t.inputs[0])
        if data: t.image.colorspace_settings.name = "Non-Color"
        return t.outputs[0]
    def uv(s): u = s.n("UVMap", uv_map="UVMap"); q = s.n("SeparateXYZ"); s.k(u.outputs[0], q.inputs[0]); return q.outputs[0], q.outputs[1]
    def at(s, name, vec=True): u = s.n("Attribute", attribute_name=name); return u.outputs["Vector" if vec else "Fac"]
    def xyz(s, v): q = s.n("SeparateXYZ"); s.k(v, q.inputs[0]); return q.outputs[0], q.outputs[1], q.outputs[2]
    def lum(s, c): x = s.n("RGBToBW"); s.k(c, x.inputs[0]); return x.outputs[0]
    def rng(s, v, a, b, c, d): x = s.n("MapRange"); [s.put(q, x.inputs[i]) for i, q in enumerate((v, a, b, c, d))]; return x.outputs[0]
    def noise(s, scale, stretch=(1, 1, 1), detail=4):
        v = s.n("VectorMath", operation="MULTIPLY"); s.k(s.at("rest"), v.inputs[0]); v.inputs[1].default_value = stretch; x = s.n("TexNoise"); x.inputs["Scale"].default_value = scale; x.inputs["Detail"].default_value = detail; s.k(v.outputs[0], x.inputs["Vector"]); return x.outputs[0]
    def bump(s, h, dist, nrm=None):
        b = s.n("Bump"); b.inputs["Distance"].default_value = dist; b.inputs["Strength"].default_value = 1; s.put(h, b.inputs["Height"])
        if nrm is not None: s.k(nrm, b.inputs["Normal"])
        return b.outputs[0]
    def nmap(s, path, k): x = s.n("NormalMap", uv_map="UVMap"); x.inputs["Strength"].default_value = k; s.k(s.tex(path, True), x.inputs["Color"]); return x.outputs[0]
    def grime(s, c, k=.35):
        """Buyuk lekeli kir + ince kumas solmasi (dinlenme uzayinda, dikislerde kopmaz)."""
        c = s.mix(c, s.mul(c, (.50, .43, .35)), s.math("MULTIPLY", s.rng(s.noise(5.5), .45, .68, 0., 1.), k)); return s.mul(c, s.rng(s.noise(38, detail=6), .3, .7, .82, 1.16))
    def finish(s, col, smooth=.2, nrm=None):
        out = s.n("OutputMaterial"); e1, e2, d = s.n("Emission"), s.n("Emission"), s.n("BsdfDiffuse"); s.put(col, e1.inputs[0]); s.put(smooth, e2.inputs[0])
        if nrm is not None: s.k(nrm, d.inputs["Normal"])
        s.m["n"] = [e1.name, e2.name, d.name, out.name]; return s.m
def set_pass(kind):
    for m in bpy.data.materials:
        if "n" in m: N = m.node_tree.nodes; q = list(m["n"]); m.node_tree.links.new(N[q[{"COL": 0, "SMO": 1}.get(kind, 2)]].outputs[0], N[q[3]].inputs[0])


# ================================================================ kumas
def drape(o, rest, body, stiff=1., grow=1.02, frames=22):
    """Pozlanmis kiyafeti simule eder: dinlenme boylari A-pozundan gelir, dirsek / kucak / koltuk altinda gercek kivrim olusur.
    Kucuk adalar (cep, kapak) en yakin kumasin hareketini izler."""
    P0 = coords(o); idx, n = islands(o); vi = np.zeros(len(P0), int); cnt = np.bincount(idx, minlength=n)
    for p, i in zip(o.data.polygons, idx): vi[list(p.vertices)] = i
    big = np.isin(vi, np.where(cnt > max(250, cnt.max() * .12))[0]); s = dup(o, "sim"); fm = np.array([not big[p.vertices[0]] for p in s.data.polygons]); drop_faces(s, fm); back = np.where(big)[0]
    # kopuk kose kalmasin diye indeks eslemesi: drop_faces kullanilmayan koseleri de siler, sira korunur
    s.shape_key_add(name="Basis"); k = s.shape_key_add(name="rest"); r = rest[back]; c = r.mean(0); k.data.foreach_set("co", ((r - c) * grow + c).astype("f").ravel()); k.value = 0
    bm = bmesh.new(); bm.from_mesh(s.data); edge = {v.index for v in bm.verts if v.is_boundary}; bm.free(); vg = s.vertex_groups.new(name="_pin"); [vg.add([i], .75, "REPLACE") for i in edge]
    cl = body.modifiers.new("col", "COLLISION"); body.collision.thickness_outer = .004; body.collision.cloth_friction = 12; body.collision.use_normal = False
    md = s.modifiers.new("cl", "CLOTH"); q = md.settings; q.quality = 8; q.mass = .25; q.tension_stiffness = q.compression_stiffness = 22 * stiff; q.shear_stiffness = 8 * stiff; q.bending_stiffness = .35 * stiff; q.tension_damping = q.compression_damping = 12; q.air_damping = 4
    q.rest_shape_key = k; q.vertex_group_mass = "_pin"; q.pin_stiffness = 6; q.effector_weights.gravity = .55; md.collision_settings.distance_min = .004; md.collision_settings.collision_quality = 3; md.collision_settings.use_self_collision = False
    sc = bpy.context.scene; sc.frame_start = 1; sc.frame_end = frames; md.point_cache.frame_start = 1; md.point_cache.frame_end = frames
    for f in range(1, frames + 1): sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); ev = s.evaluated_get(dg).data; Q = np.empty(len(ev.vertices) * 3, "f"); ev.vertices.foreach_get("co", Q); Q = Q.reshape(-1, 3); D = Q - P0[back]; ln = np.linalg.norm(D, axis=1); print("   kumas", len(back), "ort", round(float(ln.mean()), 4), "en cok", round(float(ln.max()), 3))
    bad = ~np.isfinite(ln) | (ln > .10); D[bad] *= 0 if not np.isfinite(ln).all() else (.10 / np.maximum(ln[bad], 1e-6))[:, None]; P = P0.copy(); P[back] += D; kd = KDTree(len(back)); [kd.insert(P0[b], i) for i, b in enumerate(back)]; kd.balance()
    for i in np.where(~big)[0]: near = kd.find_n(P0[i], 4); P[i] += np.mean([D[j] for _, j, _ in near], 0)
    kill(s); body.modifiers.remove(cl); sc.frame_set(1); put(o, P)


def push_out(o, bv, gap):
    """Kumas govdenin icinde kalmasin."""
    P = coords(o)
    for i, p in enumerate(P):
        h, n, _, d = bv.find_nearest(V(p), .05)
        if h and (V(p) - h).dot(n) < gap: P[i] = h + n * gap
    put(o, P)


# ================================================================ uretilen giysiler: UV'li izgara
def grid(name, P, mat, closed=False, thick=0., mask=None):
    """P: (nu, nv, 3) nokta dizisi -> yuzey; UV = izgara. closed: u yonunde kapali."""
    P = np.asarray(P, "f"); nu, nv = P.shape[:2]; vs = P.reshape(-1, 3); ix = lambda i, j: (i % nu) * nv + j; fs, uv = [], []
    for i in range(nu if closed else nu - 1):
        for j in range(nv - 1): fs.append((ix(i, j), ix(i + 1, j), ix(i + 1, j + 1), ix(i, j + 1))); uv += [(i / nu, j / (nv - 1)), ((i + 1) / nu, j / (nv - 1)), ((i + 1) / nu, (j + 1) / (nv - 1)), (i / nu, (j + 1) / (nv - 1))]
    me = bpy.data.meshes.new(name); me.from_pydata(vs.tolist(), [], fs); me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uv, "f").ravel()); o = link(name, me); attr(o, "rest", vs, "FLOAT_VECTOR"); setmat(o, mat); smooth(o)
    weld(o)
    if thick: apply(o, "SOLIDIFY", thickness=thick, offset=0)
    return o


def ring(name, frame, bv, mat, r, up, h=0., back=0., drop=0., rough=.006, seed=0., nu=112, nv=26, flat=1., open_=0., gap=.6):
    """Boyun halkasi (atki, kapuson, yaka). r(t): kesit yaricapi, t=0 on .. 1 arka."""
    c0, f, s, u = frame; P = np.zeros((nu, nv, 3))
    for i in range(nu):
        a = i / nu * math.tau; t = (1 - math.cos(a)) / 2; d = f * math.cos(a) + s * math.sin(a); rr = r(t); c = c0 + u * (h - drop * t) - f * back * t
        hit = bv.ray_cast(c + d * .30, -d, .30)[0]; rad = max(.045, (hit - c).dot(d) if hit else .06) + rr * gap
        for j in range(nv):
            b = j / (nv - 1) * math.tau; q = V((math.cos(a) * 2, math.sin(a) * 2, b * 1.3 + seed)); k = 1 + .22 * mnoise.noise(q * 1.6); w = ridge(V((math.cos(a) * 1.2 + b * .9, math.sin(a) * 1.2, b * 1.1 + seed)) * 1.5, seed) * rough
            P[i, j] = c + d * (rad + math.cos(b) * (rr * k + w)) + u * (math.sin(b) * (rr * k * up + w))
    return grid(name, P, mat, True)


def loops(o):
    """Acik kenar halkalari: sirali nokta dizileri (en uzun once)."""
    bm = bmesh.new(); bm.from_mesh(o.data); left = {e for e in bm.edges if e.is_boundary}; out = []
    while left:
        e = left.pop(); a, v = e.verts; L = [a, v]
        while True:
            q = next((x for x in v.link_edges if x in left), None)
            if q is None: break
            left.discard(q); v = q.other_vert(v)
            if v is a: break
            L.append(v)
        if len(L) > 5: out.append(np.array([x.co[:] for x in L]))
    bm.free(); return sorted(out, key=lambda q: -perim(q))
def perim(q): return float(np.linalg.norm(np.roll(q, -1, 0) - q, axis=1).sum())
def even(q, n, soft=2):
    """Kapali halkayi esit aralikli n noktaya indirir ve yumusatir."""
    d = np.linalg.norm(np.roll(q, -1, 0) - q, axis=1); t = np.concatenate([[0], np.cumsum(d)]); c = np.concatenate([q, q[:1]]); m = n * 4; w = np.linspace(0, t[-1], m, endpoint=False); z = np.stack([np.interp(w, t, c[:, i]) for i in range(3)], 1)
    for _ in range(soft * 6): z = z * .5 + (np.roll(z, 1, 0) + np.roll(z, -1, 0)) * .25
    return z[::4]
def iso_cut(o, vals, thr):
    """vals > thr bolgesini es deger cizgisinden keser: ucgen disli degil duz kenar."""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table(); val = {v: float(vals[v.index]) for v in bm.verts}; new = set()
    for e in list(bm.edges):
        a, b = e.verts; x, y = val[a] - thr, val[b] - thr
        if x * y < 0: _, v = bmesh.utils.edge_split(e, a, min(.95, max(.05, x / (x - y)))); val[v] = thr; new.add(v)
    for f in list(bm.faces):
        q = [v for v in f.verts if v in new]
        if len(q) == 2 and not any(set(e.verts) == set(q) for e in f.edges): bmesh.utils.face_split(f, q[0], q[1])
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if max(val[v] for v in f.verts) > thr + 1e-6], context="FACES"); bm.to_mesh(o.data); bm.free()
def snap(o, lines, dist):
    """Acik kenar koselerini biyenin orta cizgisine oturtur: kumas ile biye arasinda aralik kalmaz."""
    bm = bmesh.new(); bm.from_mesh(o.data)
    for v in bm.verts:
        if not v.is_boundary: continue
        best = min(((a + (b - a) * max(0, min(1, (v.co - a).dot(b - a) / max((b - a).length_squared, 1e-12))) for q in lines for a, b in zip(map(V, q), map(V, np.roll(q, -1, 0))))), key=lambda x: (x - v.co).length)
        if (best - v.co).length < dist: v.co = best
    bm.to_mesh(o.data); bm.free()
def piping(name, q, mat, rad=.009, n=20, sides=4, soft=1):
    """Kenar biyesi: halka boyunca ince boru."""
    q = even(q, n, soft); c = q.mean(0); T = np.roll(q, -1, 0) - np.roll(q, 1, 0); T /= np.linalg.norm(T, axis=1)[:, None]; A = q - c; A -= T * (A * T).sum(1)[:, None]; A /= np.linalg.norm(A, axis=1)[:, None]; Bn = np.cross(T, A); G = np.stack([q + (A * math.cos(b) + Bn * math.sin(b)) * rad for b in np.linspace(0, math.tau, sides + 1)], 1)
    o = grid(name, G, mat, True); C, N = coords(o), normals(o); kd = np.array([q[np.argmin(((q - x) ** 2).sum(1))] for x in C])
    if ((C - kd) * N).sum() < 0: o.data.flip_normals()
    return o
def lining(name, q, bv, to, mat, n=12):
    """Manset / yaka ici: kumasin agzindan tene inen halka; arasindan arka plan gorunmez. to: agiz yonu."""
    q = even(q, n, 0); c = q.mean(0); to = np.array(V(to).normalized()); A, Z = [], []
    for x in q:
        d = c - x; d /= np.linalg.norm(d); a = x - to * .014 + d * .002; h = bv.ray_cast(V(a), V(d), .12)[0]; A.append(a); Z.append(np.array(h) + d * .005 if h else a + (c - a) * .6)
    o = grid(name, np.stack([np.array(A), np.array(Z)], 1), mat, True)
    if (normals(o) @ to).sum() < 0: o.data.flip_normals()
    return o


HLINE = {   # sac cizgisi: |aci| (0 on, 90 kulak, 180 ense) -> goz hizasindan yukseklik (m)
    "men": ((0, .069), (20, .070), (38, .085), (54, .058), (66, .000), (75, -.008), (82, .038), (100, .043), (114, .010), (126, -.058), (180, -.076)),
    "pull": ((0, .072), (28, .068), (48, .050), (64, .012), (74, .006), (82, .041), (101, .046), (114, .006), (126, -.055), (180, -.072)),
    "long": ((0, .070), (28, .066), (48, .048), (64, .014), (74, .008), (82, .041), (103, .044), (113, -.030), (122, -.165), (180, -.175))}
STYLE = {"short02": "men", "braid01": "bun", "ponytail01": "pony", "long01": "long"}
def hline(st, a): k = HLINE.get(st, HLINE["pull"] if st in ("bun", "pony") else HLINE["men"]); return np.interp(np.abs(np.degrees(a)), [x for x, _ in k], [y for _, y in k])
def hjit(a): return .0045 * mnoise.noise(V((math.cos(a) * 3, math.sin(a) * 3, 2.))) + .0042 * mnoise.noise(V((math.cos(a) * 17, math.sin(a) * 17, 5.))) + .0025 * mnoise.noise(V((math.cos(a) * 45, math.sin(a) * 45, 9.)))
def sstep(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


class Head:
    """Kafa dinlenme uzayinda: icten disa isin (kulak kepcesi takilmaz)."""
    def __init__(s, full, c, HM):
        s.HM, s.I = HM, np.array(HM.inverted()); X = coords(full) @ s.I[:3, :3].T + s.I[:3, 3]; s.X, s.eye = X, np.array(c["eyes_rest"]); s.S = V(s.eye + (0, .088, .030)); s.bv = BVHTree.FromPolygons([V(x) for x in X], [p.vertices[:] for p in full.data.polygons])
    def r(s, o, d): h = s.bv.ray_cast(o, d, .16)[0]; return (h - o).length if h else None
    def out(s, o): o.data.transform(s.HM); o.data.update(); return o
def tint(full, H, st, k=1.):
    """Sac dibi rengi: cizgiye dogru yumusayan gecis; kulak haric."""
    t = np.zeros(len(H.X))
    for i in np.where((H.X[:, 2] > H.eye[2] - .10) & (np.linalg.norm(H.X - np.array(H.S), axis=1) < .16))[0]:
        d = V(H.X[i]) - H.S; q = H.r(H.S, d.normalized())
        if q is None or d.length > q + .005: continue
        a = math.atan2(d.x, -d.y); t[i] = np.clip((H.X[i][2] - H.eye[2] - hline("men" if st is None else st, a) + .010) / .018, 0, 1) * k
    attr(full, "hairtint", t)


def skullhair(full, c, H, st, roof):
    """Kafatasini izleyen sac: kenarda sifira inen kalinlik, ayrik cizgisi, tutam yonunde sirtlar, kirik sac cizgisi + tek tek teller."""
    long_, men = st == "long", st == "men"; part = {"men": .030, "long": .004, "bun": -.024}.get(st); top, side, back = {"men": (.017, .007, .011), "long": (.014, .010, .015)}.get(st, (.010, .007, .009)); nu, nv = 300, 84; Q = np.zeros((nu, nv, 3)); K = np.zeros((nu, nv)); S = H.S; Tie = np.array(S + V((0, 1, .12)).normalized() * ((H.r(S, V((0, 1, .12)).normalized()) or .1) + .008))
    for i in range(nu):
        a = i / nu * math.tau; aa = abs(math.degrees(math.atan2(math.sin(a), math.cos(a)))); h = V((math.sin(a), -math.cos(a), 0)); zl = H.eye[2] + float(hline(st, math.atan2(math.sin(a), math.cos(a)))) + hjit(a) * (1.6 if men and aa < 60 else 1); pts, last = [], .09
        for th in np.linspace(0, 125, 110):
            d = h * math.sin(R(th)) + V((0, 0, math.cos(R(th)))); q = H.r(S, d); last = q if q and q < .15 else last; x = S + d * last
            if long_ and aa > 108 and th > 88: break
            pts.append((x, d))
            if x.z < zl and th > 20: break
        if long_ and aa > 108:
            z0, rr = pts[-1][0].z, (pts[-1][0] - S).dot(h)
            for z in np.arange(z0 - .004, zl, -.004): q = H.r(V((S.x, S.y, z)), h); rr = max(rr - .0009, q if q and q < .14 else 0); pts.append((V((S.x, S.y, z)) + h * rr, h))
        L = np.array([p[:] for p, _ in pts]); D = np.array([d[:] for _, d in pts]); s_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]); w = np.linspace(0, s_[-1], nv)
        for j in range(nv):
            x = np.array([np.interp(w[j], s_, L[:, k]) for k in range(3)]); d = np.array([np.interp(w[j], s_, D[:, k]) for k in range(3)]); d /= np.linalg.norm(d); f = s_[-1] - w[j]; e = 1 - math.exp(-f / .013); e = max(e, float(sstep(110, 124, aa)) * .95) if long_ else e
            wt = float(sstep(.45, .85, d[2])); T = (side + (back - side) * float(sstep(105, 150, aa))) * (1 - wt) + top * wt
            if st in ("bun", "pony"): g = math.atan2(d[0], d[2]) * .10; al = np.linalg.norm(x - Tie); n1 = mnoise.noise(V((g / .0065, al / .07, 1.))); n2 = mnoise.noise(V((g / .0026, al / .05, 4.)))
            else:
                g1, l1 = x[1] + .4 * abs(x[0] - part), x[0]; g2, l2 = a, x[2]; F = lambda k, z_: mnoise.noise(V((g1 / k, l1 / .05, z_))) * wt + mnoise.noise(V((math.cos(g2) * .085 / k, math.sin(g2) * .085 / k, l2 / .06 + z_))) * (1 - wt); n1, n2 = F(.0075, 1.), F(.0028, 4.)
            sv = .5 + .55 * n1 + .35 * n2; T *= 1 + .30 * n1 + .12 * mnoise.noise(V(x * 22))
            if part is not None and x[1] < S.y + .035 and d[2] > .3: gr = math.exp(-((x[0] - part) / .0055) ** 2); T *= 1 - .72 * gr; sv -= .42 * gr
            sv -= .22 * math.exp(-f / .006) if not men else 0; Q[i, j] = x + d * (.0022 + T * e + .0011 * n2 * e); K[i, j] = np.clip(sv, 0, 1)
    m = Mat("hair_" + st); col = c["hair"][1]; lo_, hi_ = (.62, 1.36) if sum(col) > .4 else (.40, 2.0); mt = m.finish(m.mul(col, m.rng(m.at("streak", False), 0., 1., lo_, hi_)), .34)
    h = grid("f_hair", Q, mt, True)
    if ((coords(h) - np.array(S)) * normals(h)).sum() < 0: h.data.flip_normals()
    ni, nj = (34, 11) if roof else (28, 10)
    if st in ("bun", "pony"): ni, nj = (30, 10) if roof else (25, 9)
    I = np.linspace(0, nu, ni, endpoint=False).astype(int); jj = np.linspace(0, 1, nj) ** .85; Jx = (jj * (nv - 1)).round().astype(int); q = Q[I][:, Jx].copy(); av = sum(np.roll(Q, k, 0) for k in range(-3, 4)) / 7; q[:, 1:-1] = q[:, 1:-1] * .5 + av[I][:, Jx][:, 1:-1] * .5; lo = grid("f_hairlo", q, mt, True)
    for l in lo.data.uv_layers[0].data: l.uv = (l.uv[0] * .46, l.uv[1] * (.36 if long_ else .19))
    if ((coords(lo) - np.array(S)) * normals(lo)).sum() < 0: lo.data.flip_normals()
    attr(lo, "streak", np.full(len(lo.data.vertices), .5)); c["lo"] = H.out(lo)
    kd = KDTree(nu * nv); [kd.insert(x, i) for i, x in enumerate(Q.reshape(-1, 3))]; kd.balance(); attr(h, "streak", [K.reshape(-1)[kd.find(v.co)[1]] for v in h.data.vertices]); ex = {}
    # arkada toplanan sac
    if st in ("bun", "pony"):
        n, mm = 40, 40; G = np.zeros((n, mm, 3)); KK = np.zeros((n, mm)); C = []
        for j in range(mm):
            t = j / (mm - 1)
            if st == "bun": ph = math.pi * t; cc = Tie + (0, .020, -.004); ax, rad = np.array((0, -math.cos(ph) * .026, 0)), math.sin(ph) * .033
            else: cc = Tie + (0, .008 + .050 * math.sin(min(1, t * 1.6) * math.pi / 2), .016 * math.sin(min(1, t * 2.5) * math.pi) - .19 * t ** 1.5); ax = np.zeros(3); rad = np.interp(t, (0, .08, .35, .8, 1), (.013, .012, .023, .015, .002))
            for i in range(n):
                b = i / n * math.tau; q = b + (t * 4.5 if st == "bun" else .8 * t); n1 = mnoise.noise(V((math.cos(q) * 3.2, math.sin(q) * 3.2, t * 2.5))); n2 = mnoise.noise(V((math.cos(q) * 8, math.sin(q) * 8, t * 3))); rr = rad * (1 + .22 * n1 + .08 * n2); e1, e2 = np.array((1., 0, 0)), np.array((0, 0, 1.)) if st == "bun" or t < .15 else np.array((0, 1., .35)); G[i, j] = cc + ax + (e1 * math.cos(b) + e2 * math.sin(b)) * rr; KK[i, j] = np.clip(.5 + .6 * n1 + .35 * n2, 0, 1)
        k_ = grid("f_knot", G, mt, True); mid = G.mean(0)
        kd2 = KDTree(n * mm); [kd2.insert(x, i) for i, x in enumerate(G.reshape(-1, 3))]; kd2.balance(); ix = [kd2.find(v.co)[1] for v in k_.data.vertices]; attr(k_, "streak", KK.reshape(-1)[ix])
        if ((coords(k_) - mid[np.array(ix) % mm]) * normals(k_)).sum() < 0: k_.data.flip_normals()
        ex["knot"] = H.out(k_)
    # tek tek teller: alinda, sakakta, ensede; tene yatik
    rnd = random.Random(len(st) + roof); vs, fs, uv = [], [], []; want = 80 if roof else 60
    def on(a, z):
        """a yonunde, z yuksekligindeki ten noktasi."""
        q = None
        for th in np.linspace(8, 150, 143):
            d = V((math.sin(a) * math.sin(R(th)), -math.cos(a) * math.sin(R(th)), math.cos(R(th)))); l = H.r(S, d)
            if l and l < .15: q = S + d * l
            if q and q.z <= z: break
        return q
    def tel(a, dr, ln, wd, up=.004):
        x = on(a, H.eye[2] + float(hline(st, a)) + .006)
        if x is None: return
        row = []
        for k, hh in ((0, up), (.5, up * .9), (1, .0017)):
            y = x + V(dr).normalized() * ln * k; q, n_, _, _ = H.bv.find_nearest(y); row.append((q + n_ * hh, n_))
        t = (row[2][0] - row[0][0]); 
        if t.length < .004: return
        sd = row[1][1].cross(t).normalized(); b = len(vs); vs.extend([row[0][0] - sd * wd, row[0][0] + sd * wd, row[1][0] - sd * wd * .75, row[1][0] + sd * wd * .75, row[2][0]]); tr = [(b, b + 1, b + 3), (b, b + 3, b + 2), (b + 2, b + 3, b + 4)]; g = {b: (-wd, 0), b + 1: (wd, 0), b + 2: (-wd * .75, ln / 2), b + 3: (wd * .75, ln / 2), b + 4: (0, ln)}
        if (vs[b + 1] - vs[b]).cross(vs[b + 3] - vs[b]).dot(row[0][1]) < 0: tr = [q[::-1] for q in tr]
        fs.extend(tr); uv.extend(g[v] for q in tr for v in q)
    if men:
        for i in range(16): a = R(rnd.uniform(-38, 38)); tel(a, (-1.3 + rnd.uniform(-.5, .5), -.25, -1), rnd.uniform(.012, .034), rnd.uniform(.0025, .0045), .006)
    else:
        for sg in (-1, 1):
            for a, l_ in ((63, .055), (69, .034)): tel(sg * R(a + rnd.uniform(-2, 2)), (0, .22, -1), l_ * rnd.uniform(.85, 1.1), .0030, .005)
        for i in range(5): a = R(rnd.uniform(-45, 45)); tel(a, (math.copysign(1, a), .1, -.45), rnd.uniform(.014, .024), .0022)
    while len(fs) < want * 3 - 3:
        sg = rnd.choice((-1, 1)); a = sg * R(rnd.choice((rnd.uniform(44, 74), rnd.uniform(80, 106), rnd.uniform(118, 180)) if not long_ else (rnd.uniform(44, 74), rnd.uniform(80, 104)))); n0 = len(fs); tel(a, (0, .45, -1), rnd.uniform(.009, .017), rnd.uniform(.0028, .0045), .003)
        if len(fs) == n0: want -= 1
    me = bpy.data.meshes.new("locks"); me.from_pydata([tuple(v) for v in vs], [], fs); me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uv, "f").ravel()); k = link("f_locks", me); smooth(k); attr(k, "streak", np.full(len(vs), .5)); setmat(k, mt); k["proj"] = 1; ex["locks"] = H.out(k); ex["hair"] = H.out(h); return ex


def despike(o, keep, lim=2.3):
    """Sadelesmeden kalan igne / yuzgec koseler: toplam yuz acisi kucuk, kenarlari uzun -> komsularinin ortasina cek."""
    bm = bmesh.new(); bm.from_mesh(o.data); tot = 0
    for _ in range(12):
        bm.verts.ensure_lookup_table(); bad = []
        for v in bm.verts:
            if not v.link_faces or any((v.co - g).length < q for g, q in keep): continue
            ang = sum(l.calc_angle() for l in v.link_loops); ln = min(e.calc_length() for e in v.link_edges)
            if ang < lim and ln > .012: bad.append(v)
        if not bad: break
        for v in bad:
            if v.is_valid: q = [e.other_vert(v).co.copy() for e in v.link_edges]; v.co = sum(q, V()) / len(q)
        tot += len(bad); bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=.0015)
    bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(o.data); bm.free(); smooth(o); print("  igne", tot)
def tidy(o):
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=.0003); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 2e-8], context="FACES"); bm.to_mesh(o.data); bm.free()


def beanie(P, head, mat, c):
    """Orgu bere: kafaya dista isin atilip bulunan yuzeyin uzerine kalinlik + tepede bolluk + kivrik bant."""
    S = P.to_pose(c["eyes_rest"] + V((0, .088, .030))); M = P.head3; nu, nv = 96, 30; Q = np.zeros((nu, nv, 3)); bv = tree(head); last = {}
    for i in range(nu):
        a = i / nu * math.tau; t = (1 - math.cos(a)) / 2; brim = R(82 + 24 * t)
        for j in range(nv):
            k = j / (nv - 1); band = k > .72; th = brim * (min(k, .985) / .985) ** .92; d = M @ V((math.sin(a) * math.sin(th), -math.cos(a) * math.sin(th), math.cos(th))); hit = bv.ray_cast(S + d * .25, -d, .25)[0]; r = (hit - S).length if hit else last.get(j, .1); r = min(r, .128); last[j] = r
            extra = .011 + (.010 if band else 0) * min(1, (k - .72) / .03 if band else 0) - (.010 if k > .97 else 0); sl = max(0, 1 - k * 1.7); Q[i, j] = S + d * (r + extra) + M @ V((0, .030, .012)) * sl * sl + d * .006 * mnoise.noise(d * 6)
    for _ in range(2): Q[:, 1:-8] = (Q[:, 1:-8] + (np.roll(Q, 1, 0) + np.roll(Q, -1, 0))[:, 1:-8] * .5) / 2
    o = grid("beanie", Q, mat, True)
    if ((coords(o) - np.array(S)) * normals(o)).sum() < 0: o.data.flip_normals()
    return o


def blanket(P, bv, mat, seat, seed=3.):
    """Omuza sarilmis battaniye: govde + kollar etrafinda silindirik ortu, onde acik, asagi dogru kivrim acilir."""
    nu, nv = 120, 60; top = P.head("neck_01"); ch = P.head("spine_02"); z0, z1 = top.z + .035, seat + .015; Rr = np.zeros((nu, nv)); an = np.linspace(R(40), R(320), nu); cx = lambda z: ch.lerp(top, max(0, min(1, (z - ch.z) / (top.z - ch.z))))
    for i, a in enumerate(an):
        for j in range(nv):
            k = j / (nv - 1); z = z0 + (z1 - z0) * k ** 1.15; c = cx(z); c = V((c.x, c.y, z)); d = V((math.sin(a), -math.cos(a), 0)); hit = bv.ray_cast(c + d * .7, -d, .7)[0]; Rr[i, j] = (hit - c).length if hit else .05
    g = Rr.copy()
    for _ in range(3): g = np.maximum(g, (np.roll(g, 2, 0) + np.roll(g, -2, 0)) / 2 * .98)
    for j in range(1, nv): g[:, j] = np.maximum(g[:, j], g[:, j - 1] - .0035)
    g[:2] = Rr[:2].clip(.05); 
    for _ in range(5): q = np.pad(g, 1, mode="edge"); g = np.maximum(Rr + .004, (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]) / 4)
    Q = np.zeros((nu, nv, 3))
    for i, a in enumerate(an):
        for j in range(nv):
            k = j / (nv - 1); z = z0 + (z1 - z0) * k ** 1.15; c = cx(z); f = math.sin(a * 9 + 3 * mnoise.noise(V((a * 1.5, k, seed)))) * .5 + .5; amp = .004 + .030 * k; w = ridge(V((a * 2.2, k * 2.0, seed)), seed) * .012; roll = .010 * math.exp(-(k / .06) ** 2); hem = .014 * mnoise.noise(V((a * 2, 0, seed))) * k
            r = g[i, j] + .014 + f * amp + w + roll; Q[i, j] = (c.x + math.sin(a) * r, c.y - math.cos(a) * r, z + hem)
    o = grid("blanket", Q, mat); N = normals(o); C = coords(o); c = cx(z1)
    if ((C - np.array(c)) * N).sum() < 0: o.data.flip_normals(); N = -N
    return o


def scarf_tail(P, bv, mat, x, ln, frame, seed):
    c0, f, s, u = frame; nu, nv = 14, 44; Q = np.zeros((nu, nv, 3)); y = None
    for j in range(nv):
        k = j / (nv - 1)
        for i in range(nu):
            w = (i / (nu - 1) - .5) * (.085 + .03 * k); p = c0 + s * (x + w + .012 * math.sin(k * 5 + seed)) - u * (-.01 + ln * k); hit = bv.ray_cast(p + f * .35, -f, .5)[0]; q = (hit if hit else p + f * .1); Q[i, j] = q + f * (.014 + .007 * math.sin(i * 1.5 + 2 * mnoise.noise(V((k * 2, seed, 0)))) + .012 * math.exp(-(k / .1) ** 2))
    Q = (Q + np.pad(Q, ((0, 0), (1, 1), (0, 0)), mode="edge")[:, :-2] + np.pad(Q, ((0, 0), (1, 1), (0, 0)), mode="edge")[:, 2:]) / 3
    return grid("tail", Q, mat, thick=.011)


def m_knit(name, col, ribs=(44, 0), stripe=None, sm=.1):
    m = Mat(name); u, v = m.uv(); h = m.math("ABSOLUTE", m.math("SINE", m.math("MULTIPLY", u if ribs[0] else v, max(ribs) * math.pi))); c = m.mul(m.grime(col, .3), m.rng(h, 0, .5, .55, 1.05))
    if stripe: c = m.mix(c, m.mul(stripe, m.rng(h, 0, .5, .55, 1.05)), m.math("LESS_THAN", m.math("ABSOLUTE", m.math("SUBTRACT", v, .5)), .07))
    return m.finish(c, sm, m.bump(h, .004))
def m_cloth(name, col, sm=.15): m = Mat(name); return m.finish(m.grime(col, .4), sm, m.bump(m.noise(60, detail=5), .0025))
def plaid(m, x, y, base, a, b, f=9.):
    """Ekose: iki yonde genis + ince serit."""
    band = lambda t, w, o=0.: m.math("LESS_THAN", m.math("FRACT", m.math("ADD", m.math("MULTIPLY", t, f), o)), w)
    c = m.mix(base, a, m.math("MULTIPLY", band(x, .42), .62)); c = m.mix(c, a, m.math("MULTIPLY", band(y, .42), .62)); c = m.mix(c, b, m.math("MULTIPLY", band(x, .07, .3), .7)); return m.mix(c, b, m.math("MULTIPLY", band(y, .07, .3), .7))
def m_blanket(): m = Mat("blanket"); u, v = m.uv(); return m.finish(m.grime(plaid(m, u, v, (.115, .125, .135), (.035, .045, .062), (.30, .20, .10), 6.), .45), .08, m.bump(m.noise(80, detail=5), .003))
def m_plain(name, col, sm): return Mat(name).finish(tuple(col), sm)


def mug(P, sd, col=(.42, .40, .36)):
    """Emaye kupa: verilen elin avucunda."""
    al, pn = P.frame(sd); h = P.head("middle_01_" + sd); c = h + pn * .046 - al * .008 + V((0, 0, .008)); bm = bmesh.new()
    prof = [(.0, -.045), (.033, -.045), (.037, -.040), (.038, .045), (.034, .046), (.033, .030), (.0, .030)]; n = 20; vs = [[bm.verts.new((r * math.cos(k * math.tau / n), r * math.sin(k * math.tau / n), z)) for k in range(n)] for r, z in prof]
    fs = [bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k])) for a, b in zip(vs, vs[1:]) for k in range(n)]; [setattr(f, "material_index", 1) for f in fs[-n:]]
    out = V((-pn.x, -pn.y, 0)); out = out.normalized() if out.length > .1 else V((1, 0, 0)); sdv = V((-out.y, out.x, 0)); rr = []
    for i in range(9): b = -math.pi / 2 + math.pi * i / 8; q = sdv * (.036 + math.cos(b) * .026) + V((0, 0, math.sin(b) * .026)); t = (sdv * math.cos(b) + V((0, 0, math.sin(b)))); rr.append([bm.verts.new(q + t * .005 * math.cos(g) + out * .005 * math.sin(g)) for g in (0, 1.57, 3.14, 4.71)])
    [bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k])) for a, b in zip(rr, rr[1:]) for k in range(4)]
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.transform(Matrix.Translation(c)); me = bpy.data.meshes.new("mug"); bm.to_mesh(me); bm.free(); o = link("mug", me); smooth(o); me.set_sharp_from_angle(angle=R(50)); setmat(o, m_plain("mug", col, .6), m_plain("tea", (.05, .022, .009), .8)); smart_uv(o); attr(o, "rest", coords(o), "FLOAT_VECTOR"); return o


# ================================================================ silah / durbun
WMAT = {"Gunmetal": ((.050, .050, .055), .58), "Steel": ((.20, .20, .205), .6), "Polymer_Black": ((.025, .025, .027), .42), "Rubber": ((.03, .031, .03), .25), "Polymer_FDE": ((.32, .26, .17), .33), "LensGlass": ((.03, .06, .08), .9), "Multicam_Pouch": ((.21, .165, .10), .2)}
def rifle(M):
    """Oyunun kendi M4'u (SM_Weapon_Rifleman.fbx). Yerel: namlu -Y, ust Z, orijin kabza ustu."""
    old = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=os.path.join(E.ROOT, "Assets", "Art", "Weapons", "SM_Weapon_Rifleman.fbx")); new = [o for o in bpy.data.objects if o not in old]; parts = [o for o in new if o.type == "MESH"]; bpy.context.view_layer.update(); obs = []
    for o in parts: me = o.data.copy(); me.transform(o.matrix_world); obs.append(link("w", me))
    for o in new: kill(o)
    only(obs[0]); [o.select_set(True) for o in obs]; bpy.ops.object.join(); o = obs[0]; o.name = "rifle"; weld(o); ms = [m.name.split(".")[0].replace("HD_", "") for m in o.data.materials]; setmatkeep(o, [wmat(n) for n in ms]); o.data.transform(M @ Matrix.Rotation(math.pi, 4, "Z")); attr(o, "rest", coords(o), "FLOAT_VECTOR"); smooth(o); o.data.set_sharp_from_angle(angle=R(35)); return o
def setmatkeep(o, ms):
    for i, m in enumerate(ms): o.data.materials[i] = m
def wmat(n):
    m = Mat("w_" + n); c, s = WMAT.get(n, WMAT["Gunmetal"]); wear = m.rng(m.noise(30, detail=6), .56, .72, 0., 1.); return m.finish(m.mix(c, tuple(min(1, x * 2.6 + .03) for x in c), m.math("MULTIPLY", wear, .5)), s)
def binoc(M):
    bm = bmesh.new()
    def cyl(c, r, ln, n=14, r2=None): bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r2 or r, depth=ln, matrix=Matrix.Translation(V(c)) @ Matrix.Rotation(R(90), 4, "X"))
    for x in (-.034, .034): cyl((x, -.060, 0), .030, .085, 14, .025); cyl((x, -.104, 0), .032, .010); cyl((x, .010, 0), .019, .055); cyl((x, .040, 0), .023, .014)
    r = bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0, -.03, .004)) @ Matrix.Diagonal((.046, .055, .026, 1))); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.transform(M); me = bpy.data.meshes.new("binoc"); bm.to_mesh(me); bm.free(); o = link("binoc", me); smooth(o); me.set_sharp_from_angle(angle=R(40)); attr(o, "rest", coords(o), "FLOAT_VECTOR"); setmat(o, wmat("Polymer_Black")); return o


# ================================================================ pozlar -> [(ad, nesne)]
def hold(P, pos, yaw, pitch, roll=0, fore=.30, pole_r=(-.7, .5, -1), pole_l=(.8, .2, -1), palm_l=(-.3, 0, 1)):
    """Tufegi yerlestirir, iki eli kabza ve el kundagina goturur."""
    M = Matrix.Translation(V(pos)) @ Matrix.Rotation(R(yaw), 4, "Z") @ Matrix.Rotation(R(pitch), 4, "X") @ Matrix.Rotation(R(roll), 4, "Y"); Q = M.to_3x3(); f, u, l = Q @ V((0, -1, 0)), Q @ V((0, 0, 1)), Q @ V((1, 0, 0))
    ar = (f * .75 - u * .65).normalized(); P.reach("r", V(pos) - u * .045 - ar * .085 - l * .028, pole_r, along=ar, palm=l, curl=48, thumb=20)
    pl = (u + l * palm_l[0]).normalized(); al = (f * .55 - l * .85).normalized(); P.reach("l", M @ V((0, -fore, .012)) - pl * .035 - al * .08, pole_l, along=al, palm=pl, curl=42, thumb=15)
    P.gun = M; return [("rifle", rifle(M))]
def stance(P, out, back=0):
    for sd, k in (("l", 1), ("r", -1)):
        P.rot("thigh_" + sd, (0, 1, 0), -k * out); P.rot("thigh_" + sd, (1, 0, 0), -4 if sd == "l" else 4); P.rot("foot_" + sd, (0, 1, 0), k * out); P.rot("foot_" + sd, (1, 0, 0), 4 if sd == "l" else -4); P.rot("foot_" + sd, (0, 0, 1), k * back)

def p_sol_a(P):
    P.bend(6); P.look(18, 6); c = P.head("spine_03"); return hold(P, (-.13, c.y - .30, c.z - .13), 52, -20)
def p_sol_b(P):
    P.bend(3); P.look(-8, 2); e = P.eyes(); f = P.face(); s = f.cross(V((0, 0, 1))).normalized(); c = e + f * .075; F = Matrix((s, -f, s.cross(-f))).transposed().to_4x4()
    if F.determinant() < 0: F = Matrix((-s, -f, (-s).cross(-f))).transposed().to_4x4()
    for sd, k in (("l", 1), ("r", -1)): lat = V((k, 0, 0)); al = (V((0, 0, 1)) * .75 - lat * .15 + f * .55).normalized(); pn = (-lat + V((0, .1, 0))).normalized(); P.reach(sd, c + f * .03 + lat * .072 - al * .085, (k * .75, -.1, -1), along=al, palm=pn, curl=34, thumb=15)
    return [("binoc", binoc(Matrix.Translation(c) @ F))]
def p_sol_roof(P):
    P.bend(3); P.look(-26, 5); stance(P, -2, 8); c = P.head("spine_03"); return hold(P, (-.12, c.y - .28, c.z - .10), 62, 28, fore=.27)
def cup2(P, at, turn=0.):
    """Kupayi iki elle tut: sag el kupada, sol el ustune sarili."""
    c = V(at)
    for sd, k in (("r", -1), ("l", 1)): al = V((-k * .42, -.86, .25)).normalized(); pn = V((-k * 1, .10, .0)); pn = (pn - al * pn.dot(al)).normalized(); P.reach(sd, c - pn * .050 - al * (.082 if sd == "r" else .095), (k * .7, .25, -1), along=al, palm=pn, curl=33 if sd == "r" else 30, thumb=14)
    return [("mug", mug(P, "r"))]
def p_civ_a(P):
    P.bend(24, -16); P.look(-16, -2)
    P.arm("l", (.42, -.62, -.70), (-.93, -.34, -.10), along=(-1, -.10, -.10), palm=(0, .2, -1), curl=20); P.arm("r", (-.42, -.62, -.70), (.95, -.16, .12), along=(1, .1, -.16), palm=(0, .25, -1), curl=22); return []
def p_civ_b(P):
    P.bend(9, -4, side=-4); P.look(10, 4, 6); P.arm("r", (-.66, -.52, .02), (-.16, -.24, 1), along=(-.22, -.05, 1), palm=(.15, -1, 0), curl=9, thumb=4); P.arm("l", (.34, -.40, -.95), (-.18, -.85, -.36), along=(-.2, -1, -.14), palm=(0, 0, -1), curl=14); return []
def p_civ_c(P):
    P.bend(5, side=2); P.look(16, 22); P.arm("l", (.40, -.46, -1), (-1, -.34, .30), along=(-1, .10, .05), palm=(0, 1, 0), curl=24); P.arm("r", (-.40, -.52, -1), (1, -.62, -.12), along=(1, .15, .0), palm=(0, 1, 0), curl=24); return []
def p_civ_d(P):
    P.bend(8, -3, turn=6); P.look(-20, 7, -4); c = P.head("spine_03"); return cup2(P, (-.01, c.y - .30, c.z - .03))
def sit(P, spread, knee, dz):
    for sd, k in (("l", 1), ("r", -1)):
        P.aim("thigh_" + sd, (k * spread, -1, dz)); P.aim("calf_" + sd, (k * .02, -knee[k < 0], -1)); r = P.rest_foot[sd]; P.aim("foot_" + sd, V((k * .16, -1, 0)).normalized() * r[0] + V((0, 0, r[1])))
def p_sit_a(P):
    sit(P, .08, (.10, -.10), -.235); P.bend(13, -6, side=2); P.look(24, 2, 4); c = P.head("spine_03"); return cup2(P, (.0, c.y - .29, c.z - .07))
def p_sit_b(P):
    sit(P, .28, (.02, .12), .115); P.bend(33, -20, turn=-6); P.look(-26, -6, -4); el = P.head("calf_r") + V((.01, .11, .10)); a = P.head("upperarm_r"); w = V((-.05, el.y - .17, el.z + .05)); P.arm("r", el - a, w - (a + (el - a).normalized() * P.p["upperarm_r"].length), along=(.70, -.62, -.18), palm=(.35, .45, -.6), curl=26)
    P.arm("l", (.42, -.55, -.80), (-.30, -.86, .36), along=(-.12, -.96, .22), palm=(-.55, .1, .80), curl=15, thumb=4); return []     # acik elle anlatiyor
def p_sit_c(P):
    sit(P, .20, (-.06, .14), .02); P.bend(7, -2, side=-4); P.look(20, 6, 5); t = P.head("calf_l") + V((-.02, .17, .125)); P.reach("l", t, (.8, .7, -.4), along=(-.45, -1, -.16), palm=(0, 0, -1), curl=20)
    c = P.head("spine_02"); al = V((.42, -.88, .20)); P.reach("r", (-.13, c.y - .27, c.z + .05), (-.8, .3, -1), along=al, palm=(1, .4, 0), curl=36, thumb=14); return [("mug", mug(P, "r"))]
def p_stand(P):
    stance(P, -5, 10); P.bend(2, side=3); P.look(-24, 12, -3); P.arm("l", (.30, -.36, -1), (-1, -.42, .20), along=(-1, .15, .08), palm=(0, 1, 0), curl=22); P.arm("r", (-.30, -.44, -1), (1, -.52, .06), along=(1, .2, .12), palm=(0, 1, 0), curl=22); return []
def p_stand_b(P):
    stance(P, -4, 14); P.bend(6, -2, side=-2); P.look(26, 10, 3); c = P.head("spine_02")           # ellerini ovusturup isitiyor
    for sd, k in (("l", 1), ("r", -1)): al = V((-k * .30, -.80, .30)); P.reach(sd, (k * .055, c.y - .25, c.z + (.03 if k > 0 else .0)), (k * .7, .3, -1), along=al, palm=(-k, .15, .0), curl=16 if k > 0 else 26)
    return []


# m: (cinsiyet, yas, kas, kilo, boy). top: (tur, renk, ek renk). Renkler dogrusal, soluk ve kirli.
FIG = {
    "SM_Win_Soldier_A": dict(op="Rifleman", pose=p_sol_a, win=1), "SM_Win_Soldier_B": dict(op="HeavyGunner", pose=p_sol_b, win=1), "SM_Roof_Soldier": dict(op="Engineer", pose=p_sol_roof),
    "SM_Win_Civ_A": dict(pose=p_civ_a, win=1, rest=1, m=(1., .74, .5, .6, .55), race=(.9, .05, .05), skin="middleage_caucasian_male", eyes="grey", hair=("short02", (.20, .19, .175)), top=("jacket", (.150, .118, .070), (.085, .032, .026)), legs=(.42, .42, .42), shoes="shoes01", scarf=(.060, .066, .072)),
    "SM_Win_Civ_B": dict(pose=p_civ_b, win=1, m=(0., .52, .5, .45, .55), race=(.05, .9, .05), skin="young_african_female", eyes="brown", hair=("afro01", (.030, .021, .016)), top=("hoodie", (.235, .135, .040), None), legs=(.4, .42, .5), shoes="shoes06"),
    "SM_Win_Civ_C": dict(pose=p_civ_c, win=1, back=.16, m=(1., .6, .4, .85, .5), race=(.1, .05, .85), skin="middleage_asian_male", eyes="brown", hair=("short04", (.020, .018, .017)), top=("flannel", (.150, .030, .024), (.022, .024, .034)), legs=(.8, .72, .6), shoes="shoes04", beanie=(.075, .080, .080)),
    "SM_Win_Civ_D": dict(pose=p_civ_d, win=1, m=(0., .56, .45, .5, .5), race=(.7, .05, .25), skin="young_caucasian_female2", eyes="brownlight", hair=("braid01", (.075, .042, .024)), top=("puffer", (.050, .092, .098), None), legs=(.4, .42, .5), shoes="shoes04"),
    "SM_Roof_Civ_Sit_A": dict(pose=p_sit_a, seat=.45, m=(0., .54, .5, .5, .5), race=(.95, .0, .05), skin="young_caucasian_female", eyes="bluegreen", hair=("ponytail01", (.170, .070, .030)), top=("hoodie", (.125, .125, .118), None), legs=(.40, .42, .50), shoes="shoes01", blanket=1),
    "SM_Roof_Civ_Sit_B": dict(pose=p_sit_b, seat=.45, m=(1., .55, .65, .4, .6), race=(.05, .9, .05), skin="young_african_male", eyes="brown", hair=("short01", (.018, .015, .013)), top=("hoodie", (.165, .048, .026), None), vest=(.045, .058, .040), legs=(.34, .33, .33), shoes="shoes05", beanie=(.030, .042, .062)),
    "SM_Roof_Civ_Sit_C": dict(pose=p_sit_c, seat=.45, m=(1., .78, .5, .6, .52), race=(.75, .05, .2), skin="old_caucasian_male", eyes="grey", hair=("short02", (.27, .26, .245)), top=("jacket", (.050, .066, .092), (.12, .11, .10)), legs=(.62, .55, .44), shoes="shoes01", scarf=(.150, .055, .034)),
    "SM_Roof_Civ_Stand": dict(pose=p_stand, m=(0., .72, .4, .62, .56), race=(.15, .05, .8), skin="middleage_asian_female", eyes="brown", hair=("long01", (.034, .024, .020)), top=("jacket", (.215, .165, .100), (.06, .065, .075)), legs=(.36, .36, .40), shoes="shoes04", scarf=(.115, .035, .030)),
    "SM_Roof_Civ_Stand_B": dict(pose=p_stand_b, m=(1., .58, .6, .5, .58), race=(.6, .2, .2), skin="middleage_caucasian_male", eyes="brown", hair=("short04", (.045, .030, .020)), top=("puffer", (.058, .064, .040), None), legs=(.36, .37, .42), shoes="shoes03", beanie=(.190, .100, .035)),
}


# ================================================================ kaynak karakterler
def soldier(c):
    key = c["op"]
    def tx(k):
        """Upgraded_*.blend eski UV'yi tasir; 23713db operator dokularini yeni UV ile degistirdi. Blend'e uyan son dokular git gecmisinden okunur (Assets'e yazilmaz)."""
        rel = "Assets/Art/Characters/Operators/Textures/T_Operator_%s_%s.png" % (key, k); d = os.path.join(tempfile.gettempdir(), "hd_optex_dcfa150"); os.makedirs(d, exist_ok=True); f_ = os.path.join(d, os.path.basename(rel))
        if not os.path.exists(f_): data = subprocess.run(["git", "-C", E.ROOT, "show", "dcfa150:" + rel], capture_output=True, check=True).stdout; oid = data.decode().split("sha256:")[1].split()[0]; shutil.copyfile(os.path.join(E.ROOT, ".git", "lfs", "objects", oid[:2], oid[2:4], oid), f_)      # yerel LFS deposu
        return f_
    with bpy.data.libraries.load(os.path.join(CHARS, "Upgraded_%s.blend" % key)) as (src, dst): dst.objects = [n for n in src.objects if n in ("OP_" + key, "SK_Operator_" + key)]
    rig, body = bpy.data.objects["OP_" + key], bpy.data.objects["SK_Operator_" + key]; [bpy.context.scene.collection.objects.link(o) for o in (rig, body)]; rig.location = (0, 0, 0)
    if key == "Engineer":                                         # sirttaki 9 mm kablolar ve kemerdeki isik cubuklari dusuk poligonda igneye donusuyor
        idx, n = islands(body); C = coords(body); mask = np.zeros(len(idx), bool)
        for i in range(n):
            x = C[sorted({v for f in np.where(idx == i)[0] for v in body.data.polygons[f].vertices})]
            if len(x) > 3 and x[:, 2].min() > .8 and x[:, 2].mean() < 1.62: e = np.sqrt(np.maximum(np.linalg.eigvalsh(np.cov((x - x.mean(0)).T)), 0))[::-1] * 3.46; mask |= (idx == i) & bool(e[0] > .09 and e[1] < .019 or e[0] > 1 and e[1] < .04 and x[:, 1].min() > .2)      # ikinci kosul: canta arkasindaki boru cerceve
        print("  ince parca yuzu", int(mask.sum())); drop_faces(body, mask)
    m = Mat(key); q = m.n("SeparateColor"); m.k(m.tex(tx("Mask"), True), q.inputs[0]); setmat(body, m.finish(m.tex(tx("BaseColor")), q.outputs[1], m.nmap(tx("Normal"), 1.))); return rig, {"body": body}


def civilian(c):
    from bl_ext.user_default.mpfb.services.humanservice import HumanService as H
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    ud = LocationService.get_user_data(); P = lambda *a: os.path.join(ud, *a); g, age, mus, wei, hei = c["m"]
    body = H.create_human(scale=0.1, macro_detail_dict=dict(gender=g, age=age, muscle=mus, weight=wei, height=hei, proportions=.6, race=dict(zip(("caucasian", "african", "asian"), c["race"]))), feet_on_ground=True)
    rig = H.add_builtin_rig(body, "game_engine"); add = lambda k, n, t: H.add_mhclo_asset(P(k, n, n + ".mhclo"), body, asset_type=t, subdiv_levels=0); png = lambda k, n, s="": sorted(f for f in glob.glob(P(k, n, "*.png")) if s in f)[0]
    kind, col, col2 = c["top"]; suit = {"jacket": "male_casualsuit05", "flannel": "male_casualsuit01"}.get(kind, "male_casualsuit02"); parts = dict(body=body, eyes=add("eyes", "low-poly", "Eyes"), top=add("clothes", suit, "Clothes"), shoes=add("clothes", c["shoes"], "Clothes"), hair=add("hair", c["hair"][0], "Hair"))
    B = {b.name: b.head_local.copy() for b in rig.data.bones}; co = coords(body); ey = {}; ms = [x for x in body.modifiers if x.show_viewport]
    for x in ms: x.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get(); dg.update(); real = coords(type("O", (), {"data": body.evaluated_get(dg).data})); er = {}
    for x in ms: x.show_viewport = True
    dg.update()
    for n in ("joint-l-eye", "joint-r-eye"): i = body.vertex_groups[n].index; ey[n] = co[[v.index for v in body.data.vertices if any(q.group == i for q in v.groups)]].mean(0); er[n] = real[[v.index for v in body.data.vertices if any(q.group == i for q in v.groups)]].mean(0)      # ey: temel ag (doku uzayi), er: sekil anahtarlari uygulanmis gercek yer
    c["eyes_rest"] = V(sum(er.values()) / 2); rz = c["eyes_rest"].z; e = ey["joint-l-eye"]; ex, eyy, ez = abs(float(e[0])), float(e[1]), float(e[2]); hc = c["hair"][1]
    # ---- kiyafet: pantolon ve ust ayri; ayakkabi adalari (suit01) atilir
    cl = parts["top"]; idx, n = islands(cl); cc = coords(cl); fz = np.array([cc[list(p.vertices)].mean(0) for p in cl.data.polygons]); pel = B["pelvis"].z; legs = np.zeros(len(idx), bool); dead = legs.copy()
    for i in range(n): f = idx == i; zc = fz[f, 2]; (legs if zc.min() < pel * .45 and zc.max() > pel * .8 else dead if zc.max() < pel * .45 else np.zeros(len(idx), bool))[f] = True
    if kind == "flannel":                                         # suit01 tek ada: gomlek / kot / ayakkabi dokudaki yerinden ayrilir
        uv = cl.data.uv_layers[0].data; q = np.array([np.mean([uv[l].uv[:] for l in p.loop_indices], 0) for p in cl.data.polygons]); dead = ((q[:, 0] < .315) & (q[:, 1] > .68)) | ((q[:, 0] > .715) & (q[:, 1] > .80)); legs = ~dead & (q[:, 0] > .357) & (q[:, 0] < .712)
    print("  ada", n, "pantolon", legs.sum(), "ust", (~legs & ~dead).sum(), "atilan", dead.sum()); lg = split(cl, legs | dead, "legs")
    if kind == "flannel": drop_faces(lg, dead[legs | dead])
    idx2, n2 = islands(lg); lz = np.array([p.center.z for p in lg.data.polygons]); drop_faces(lg, np.array([lz[idx2 == i].max() < pel * .45 for i in range(n2)])[idx2]); parts["legs"] = lg
    for o in (cl, lg):
        if len(o.data.polygons) < 4500: apply(o, "SUBSURF", levels=1, render_levels=1)
    for o in parts.values(): attr(o, "rest", coords(o), "FLOAT_VECTOR")
    ax = {s: ((B["hand_" + s] - B["upperarm_" + s]).normalized(), B["upperarm_" + s]) for s in "lr"}; r = coords(cl); arm = groups(cl, ("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")); al = np.array([(V(p) - ax["l" if p[0] > 0 else "r"][1]).dot(ax["l" if p[0] > 0 else "r"][0]) for p in r]); attr(cl, "along", np.where(arm > .5, al, r[:, 2] - pel)); attr(cl, "arm", arm)
    dif, nrm, ao = (png("clothes", suit, s) for s in ("diffuse", "normal", "_ao"))
    m = Mat("legs"); t = m.tex(dif); t = m.mix(t, m.lum(t), .45); lm = m.grime(m.mul(t, c["legs"]), .5); _, _, z = m.xyz(m.at("rest")); lm = m.mix(lm, m.mul(lm, (.62, .52, .40)), m.rng(z, pel * .10, pel * .45, .75, 0.)); setmat(lg, m.finish(lm, .16, m.nmap(nrm, 1.1)))
    m = Mat("top"); a = m.lum(m.tex(ao)); _, _, z = m.xyz(m.at("rest")); al = m.at("along", False); weave = m.bump(m.noise(70, detail=5), .0022, m.nmap(nrm, 1.) if kind != "hoodie" and kind != "puffer" else None); seam = None
    if kind == "jacket":
        t = m.tex(dif); q = m.n("SeparateColor"); m.k(t, q.inputs[0]); red = m.rng(m.math("SUBTRACT", q.outputs[0], q.outputs[1]), .02, .05, 0., 1.); lum = m.lum(t); c1 = m.mul(col, m.rng(lum, .03, .13, .45, 1.30)); c2 = m.mul(col2, m.rng(lum, .02, .35, .55, 1.6)); shirt = m.at("shirt", False); cc_ = m.mix(c1, c2, shirt); sm = .2
    elif kind == "flannel":
        x, _, _ = m.xyz(m.at("rest")); arm_ = m.at("arm", False); y = m.xyz(m.at("rest"))[1]; st_ = m.math("GREATER_THAN", arm_, .5); ang = m.math("ADD", m.math("MULTIPLY", x, m.math("SUBTRACT", 1., st_)), m.math("MULTIPLY", y, st_)); cc_ = m.mul(plaid(m, ang, al, col, col2, (.30, .24, .16), 11.), m.rng(m.lum(m.tex(dif)), .03, .16, .45, 1.35)); sm = .12
    else:
        cc_ = m.mul(col, m.rng(a, .2, 1., .5, 1.05)); sm = .14 if kind == "hoodie" else .42
        cuff = m.math("MAXIMUM", m.math("LESS_THAN", m.at("hem", False), .055), 0.); rib = m.math("ABSOLUTE", m.math("SINE", m.math("MULTIPLY", m.math("ADD", m.xyz(m.at("rest"))[0], m.xyz(m.at("rest"))[1]), 520.)))
        if kind == "hoodie": cc_ = m.mul(cc_, m.mix(1., m.rng(rib, 0, .6, .45, .85), cuff)); weave = m.bump(m.math("MULTIPLY", rib, cuff), .003, weave)
        else: s_ = m.math("ABSOLUTE", m.math("SINE", m.math("MULTIPLY", al, math.pi / .068))); cc_ = m.mul(cc_, m.rng(s_, 0., .35, .42, 1.05))
    setmat(cl, m.finish(m.grime(cc_, .4), sm, weave)); c["B"] = B; c["ax"] = ax
    if kind == "jacket":                                          # ic gomlek: kirmizi cizgili kumasin UV'sinden ada bazinda bulunur
        im = bpy.data.images.load(dif, check_existing=True); w_, h_ = im.size; px = np.empty(w_ * h_ * 4, "f"); im.pixels.foreach_get(px); px = px.reshape(h_, w_, 4); uv = cl.data.uv_layers[0].data; idx, n = islands(cl); red = np.array([(lambda u: px[int(u[1] % 1 * (h_ - 1)), int(u[0] % 1 * (w_ - 1)), 0] - px[int(u[1] % 1 * (h_ - 1)), int(u[0] % 1 * (w_ - 1)), 1])(uv[p.loop_start].uv) for p in cl.data.polygons]); sh = np.zeros(len(cl.data.vertices))
        for i in range(n):
            if red[idx == i].mean() > .04: sh[[v for f in np.where(idx == i)[0] for v in cl.data.polygons[f].vertices]] = 1
        attr(cl, "shirt", sh); print("  ic gomlek kose", int(sh.sum()), "/", len(sh))
    # ---- ten: kas, sac altinda koyu deri, hafif kir
    skin = [f for f in glob.glob(P("skins", c["skin"], "*.png")) if "diffuse" in f] or glob.glob(P("skins", c["skin"], "*.png")); m = Mat("skin"); x, y, z = m.xyz(m.at("rest")); dx = m.math("ABSOLUTE", m.math("SUBTRACT", m.math("ABSOLUTE", x), ex + .002)); dz = m.math("ABSOLUTE", m.math("ADD", m.math("SUBTRACT", z, ez + .021), m.math("MULTIPLY", dx, .12)))
    fac = m.math("MULTIPLY", m.math("SUBTRACT", 1.6, m.math("DIVIDE", dz, .0036), True), m.math("MULTIPLY", m.math("LESS_THAN", dx, .023), m.math("LESS_THAN", y, eyy + .014))); t = m.mul(m.tex(skin[0]), .92); t = m.mix(t, tuple(v * .7 for v in hc), m.math("MULTIPLY", fac, .85)); t = m.mix(t, tuple(v * .75 for v in hc), m.math("MULTIPLY", m.math("SUBTRACT", m.math("MULTIPLY", m.at("hairtint", False), 1.7), m.math("MULTIPLY", m.noise(240, (1, 1, .35), 3), 1.1), True), .82))
    if g > .5: beard = m.math("MULTIPLY", m.rng(z, ez - .058, ez - .075, 0., 1.), m.math("MULTIPLY", m.rng(z, ez - .150, ez - .135, 0., 1.), m.rng(y, eyy + .075, eyy + .045, 0., 1.))); t = m.mix(t, m.mix(tuple(v * .6 for v in hc), t, .35), m.math("MULTIPLY", beard, m.rng(m.noise(420, detail=2), .35, .6, .15, .75)))
    setmat(body, m.finish(m.mix(t, m.mul(t, (.66, .56, .48)), m.math("MULTIPLY", m.rng(m.noise(16), .50, .68, 0., 1.), .35)), .36, m.bump(m.noise(300, detail=2), .0006)))
    setmat(parts["eyes"], Mat("eye").finish(None or 0.1, .8)); m = Mat("eye2"); setmat(parts["eyes"], m.finish(m.mul(m.tex(P("eyes", "materials", c["eyes"] + "_eye.png")), .75), .8)); m = Mat("shoe"); t = m.tex(png("clothes", c["shoes"], "diffuse")); t = m.mix(t, m.lum(t), .5); setmat(parts["shoes"], m.finish(m.grime(m.mul(t, (.62, .55, .47)), .7), .25))
    # ---- sac: alfasi dusuk alanlar ince bolunup kesilir -> dogal tel tel kenar
    h = parts["hair"]; png_ = png("hair", c["hair"][0]); 
    while tris(h) < 14000: apply(h, "SUBSURF", subdivision_type="SIMPLE", levels=1, render_levels=1)
    attr(h, "rest", coords(h), "FLOAT_VECTOR"); im = bpy.data.images.load(png_, check_existing=True); w_, h_ = im.size; px = np.empty(w_ * h_ * 4, "f"); im.pixels.foreach_get(px); px = px.reshape(h_, w_, 4); uv = h.data.uv_layers[0].data; al = np.array([px[int(v % 1 * (h_ - 1)), int(u % 1 * (w_ - 1)), 3] for u, v in (np.mean([uv[l].uv[:] for l in p.loop_indices], 0) for p in h.data.polygons)]); low = al < (0 if "afro" in c["hair"][0] else .34); print("  sac", len(low), "kesilen", low.sum())
    if low.mean() < .7: drop_faces(h, low)
    sel = px[..., 3] > .6; mean = float((px[sel][:, :3] @ np.array([.2126, .7152, .0722])).mean()) ** 2.2; m = Mat("hair"); l = m.lum(m.tex(png_)); setmat(h, m.finish(m.mul(hc, m.rng(l, 0., max(mean, .004) * 3.2, .30, 2.3)), .38, m.bump(m.math("POWER", l, .45), .004)))
    # bere altinda sac kalmaz ama ense / sakaktaki dip rengi kalir
    bv = tree(h); d = np.array([(bv.find_nearest(V(p))[3] if p[2] > rz - .09 else 9) for p in real]); attr(body, "hairtint", np.clip(1.5 - d / np.where(real[:, 2] > rz + .075, .028, .010), 0, 1)); return rig, parts


def quilt(o, c, amp, out, arms=True):
    """Sisme mont: yatay dolgu bogumlari (kolda kol ekseni boyunca)."""
    a = np.empty(len(o.data.vertices), "f"); o.data.attributes["along"].data.foreach_get("value", a); N = normals(o); P = coords(o); r = rest_of(o); q = np.abs(np.sin(a * math.pi / .068)) ** .55; jit = np.array([mnoise.noise(V(p) * 22) for p in r]); put(o, P + N * (out + amp * q * (1 + .5 * jit))[:, None])


def wrinkle(o, amp, seed):
    """Simulasyonun ustune ince kiris (yalniz yuksek detay)."""
    N = normals(o); P = coords(o); r = rest_of(o); put(o, P + N * np.array([ridge(V((p[0] * 9, p[1] * 9, p[2] * 15)), seed) * .7 + ridge(V((p[0] * 22, p[1] * 22, p[2] * 30)), seed + 5) * .3 for p in r])[:, None] * amp)


# ================================================================ figur
def shell(o):
    """Asker: ust uste binen 29 bin ucgenlik parcalar -> tek kapali kabuk."""
    apply(o, "SOLIDIFY", thickness=.010, offset=-1); apply(o, "REMESH", mode="VOXEL", voxel_size=.0040); apply(o, "SMOOTH", factor=.5, iterations=2); idx, n = islands(o); ar = np.empty(len(o.data.polygons), "f"); o.data.polygons.foreach_get("area", ar); sz = np.bincount(idx, ar, n); small = (sz < .012)[idx]
    if small.any(): drop_faces(o, small)
    lowpoly(o, 60000); cull_hidden([o])


def build(name, c):
    print("==", name, flush=True); T0 = time.time(); random.seed(name); op = "op" in c; budget = WIN if c.get("win") else ROOF; rig, src = soldier(c) if op else civilian(c); P = Pose(rig); hb = rig.data.bones["head"]; c.setdefault("eyes_rest", hb.head_local + V((0, -.09, .075)))
    HM = lambda: P.p["head"].matrix @ hb.matrix_local.inverted(); P.to_pose = lambda p: HM() @ p; P.eyes = lambda: HM() @ c["eyes_rest"]; P.face = lambda: (HM().to_3x3() @ V((0, -1, 0))).normalized(); P.rest_foot = {}
    for sd in "lr": d = (rig.data.bones["foot_" + sd].tail_local - rig.data.bones["foot_" + sd].head_local).normalized(); P.rest_foot[sd] = (math.hypot(d.x, d.y), d.z)
    extra = c["pose"](P); P.head3 = HM().to_3x3(); obs = {k: freeze(o) for k, o in src.items()}; full = None if op else freeze(src["body"], mask=False); pelvis = P.head("pelvis"); J = {b: P.head(b) for b in ("neck_01", "head", "spine_02", "spine_03")}
    ct = P.p["spine_03"].matrix.to_3x3() @ rig.data.bones["spine_03"].matrix_local.to_3x3().inverted(); f, s, u = ct @ V((0, -1, 0)), ct @ V((1, 0, 0)), ct @ V((0, 0, 1)); hi = {}
    if not op:
        gi = full.vertex_groups["body"].index if "body" in full.vertex_groups else None
        if gi is not None: inb = np.array([any(q.group == gi for q in v.groups) for v in full.data.vertices]); drop_faces(full, np.array([not all(inb[i] for i in p.vertices) for p in full.data.polygons]))
        kind = c["top"][0]; top, lg = obs["top"], obs["legs"]; B = c["B"]; r = rest_of(top); arm = np.empty(len(r), "f"); top.data.attributes["arm"].data.foreach_get("value", arm)
        if kind == "jacket":                                      # ic gomlek ayri parca: montun disina tasmasin, bake'te karismasin
            sh = np.empty(len(r), "f"); top.data.attributes["shirt"].data.foreach_get("value", sh); inn = split(top, np.array([sh[p.vertices[0]] > .5 for p in top.data.polygons]), "inner"); obs["inner"] = inn; r = rest_of(top); arm = np.empty(len(r), "f"); top.data.attributes["arm"].data.foreach_get("value", arm); put(inn, coords(inn) - normals(inn) * .004); push_out(inn, tree(full), .003)
        drape(lg, rest_of(lg), full, .8, 1.03); push_out(lg, tree(full), .004); drape(top, r, full, {"jacket": 1.8, "puffer": 2.2}.get(kind, .9), {"jacket": 1.03, "puffer": 1.03}.get(kind, 1.045)); push_out(top, tree(full, obs["inner"]) if "inner" in obs else tree(full), .009 if kind == "jacket" else .006)
        # etek / manset uzakligi (lastik ribana)
        alo = np.empty(len(r), "f"); top.data.attributes["along"].data.foreach_get("value", alo); zmin = r[arm < .3][:, 2].min(); amax = alo[arm > .8].max(); attr(top, "hem", np.where(arm > .6, amax - alo, r[:, 2] - zmin))
        if kind in ("hoodie", "puffer"): N = normals(top); hem = np.where(arm > .6, amax - alo, r[:, 2] - zmin); put(top, coords(top) + N * (.004 + .008 * np.clip(hem / .06, 0, 1))[:, None])
        if not c.get("seat"):                                     # etek kemerin uzerine insin
            h_ = np.where(arm > .3, 9, r[:, 2] - zmin); q = coords(top); q[:, 2] -= .055 * np.clip(1 - h_ / .22, 0, 1); put(top, q); push_out(top, tree(lg), .010)
        if c.get("seat"):
            q = coords(top); lapz = pelvis.z + .02; m_ = (arm < .3) & (q[:, 1] < pelvis.y - .05); q[m_, 2] = np.maximum(q[m_, 2], lapz); put(top, q)
        cen = J["neck_01"].lerp(J["head"], .22); fr = (cen, f, s, u); col = c["top"][1]
        if kind == "hoodie": obs["hood"] = ring("hood", (J["neck_01"] + u * .004, f, s, u), tree(full), m_cloth("hood", tuple(x * .95 for x in col)), lambda t: .014 + .036 * t ** 1.3, .85, h=.012, back=.030, drop=.020, rough=.010, seed=2.)
        if kind == "puffer": obs["collar"] = ring("collar", (cen, f, s, u), tree(full), m_cloth("collar", col, .4), lambda t: .013, 1.5, h=-.034 if c["pose"] is p_stand_b else -.016, back=.004, rough=.005, seed=4.)
        if "scarf" in c:
            sm = m_knit("scarf", c["scarf"], (0, 9)); obs["scarf"] = ring("scarf", (cen, f, s, u), tree(full), sm, lambda t: .023 + .002 * t, 1.0, h=-.022, rough=.013, seed=6.); obs["scarf2"] = ring("scarf2", (cen, f, s, u), tree(full), sm, lambda t: .023 + .003 * t, .9, h=-.052, drop=-.025, rough=.012, seed=9., gap=1.0)
            if not c.get("rest"): tl = m_knit("tail", c["scarf"], (7, 0)); obs["tail"] = scarf_tail(P, tree(full, top), tl, .045, .27, fr, 1.)
        if "vest" in c:
            fa = arm.copy(); ed = np.array([e.vertices[:] for e in top.data.edges]); deg = np.maximum(np.bincount(ed.ravel(), minlength=len(fa)), 1)
            for _ in range(14): fa = fa * .4 + .6 * (np.bincount(ed[:, 0], fa[ed[:, 1]], len(fa)) + np.bincount(ed[:, 1], fa[ed[:, 0]], len(fa))) / deg
            nk = np.array(B["neck_01"]); fa = np.maximum(fa, .46 + (.112 - np.linalg.norm(r - nk, axis=1)) * 4); v = dup(top, "vest"); iso_cut(v, fa, .46); bm = bmesh.new(); bm.from_mesh(v.data); bv_ = [x for x in bm.verts if x.is_boundary]
            for _ in range(10): bmesh.ops.smooth_vert(bm, verts=bv_, factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
            bm.to_mesh(v.data); bm.free(); quilt(v, c, .013, .012); m = Mat("vest"); s_ = m.math("ABSOLUTE", m.math("SINE", m.math("MULTIPLY", m.at("along", False), math.pi / .068))); x, y_, _ = m.xyz(m.at("rest")); zip_ = m.math("MULTIPLY", m.math("LESS_THAN", m.math("ABSOLUTE", x), .006), m.math("LESS_THAN", y_, 0.)); setmat(v, m.finish(m.mix(m.grime(m.mul(c["vest"], m.rng(s_, 0., .35, .42, 1.05)), .4), (.16, .15, .13), zip_), .4)); push_out(v, tree(top), .011); obs["vest"] = v; tm = m_cloth("trim", tuple(x * .62 for x in c["vest"]))
            sh_ = [P.head("upperarm_l"), P.head("upperarm_r"), J["neck_01"]]; done = set()
            for q in loops(v):                                    # kol oyuntusu ve yaka: temiz biye
                k = min(range(3), key=lambda i: (V(q.mean(0)) - sh_[i]).length)
                if perim(q) > .25 and (V(q.mean(0)) - sh_[k]).length < .13 and k not in done: done.add(k); obs["trim%d" % k] = piping("trim%d" % k, q, tm); P.lines = getattr(P, "lines", []) + [even(q, 20, 1)]; print("  biye", k, round(perim(q), 2))
            snap(v, P.lines, .04)
        if kind == "puffer": quilt(top, c, .012, .006)
        if "beanie" in c: kill(obs.pop("hair")); obs["beanie"] = beanie(P, obs["body"], m_knit("beanie", c["beanie"], (46, 0)), c)
        if c.get("blanket"): obs["blanket"] = blanket(P, tree(full, top, *[obs[k] for k in ("hood",) if k in obs]), m_blanket(), pelvis.z - .06)
        obs["body"], old = full, obs["body"]; kill(old); full.name = "f_body"; guard = [(P.head("hand_l"), .055), (P.head("hand_r"), .055), (J["neck_01"], .10)]; lm_ = m_cloth("lining", tuple(x * .55 for x in col)); hm_ = m_cloth("hem", tuple(x * .8 for x in col)); hems = P.hems = []; done = set()
        for q in loops(top):                                      # manset / yaka ici
            for k, (g, rad) in enumerate(guard):
                if k not in done and (.16 if k < 2 else .32) < perim(q) < (.6 if k < 2 else 1.1) and (V(q.mean(0)) - g).length < (.10 if k < 2 else .11): done.add(k); hems.append(even(q, 9 if k < 2 else 14, 1)); obs["hem%d" % k] = piping("hem%d" % k, q, hm_, .0055 if k < 2 else .007, 9 if k < 2 else 14, 3); obs["lining%d" % k] = lining("lining%d" % k, q, tree(full), (g - P.head(("lowerarm_l", "lowerarm_r")[k])) if k < 2 else u, lm_); break
        print("  astar", sorted(done))
        st = STYLE.get(c["hair"][0]); H = Head(full, c, HM())
        if "afro" not in c["hair"][0]: tint(full, H, st, .85 if st is None else 1.)
        if st and "hair" in obs: kill(obs.pop("hair")); obs.update(skullhair(full, c, H, st, not c.get("win")))
        if hems: snap(top, hems, .03)
    HL = [P.head("hand_l"), P.head("hand_r")]
    for o in list(src.values()) + [rig]: kill(o)
    if "afro" in str(c.get("hair")) and "hair" in obs:
        h = obs["hair"]; apply(h, "SOLIDIFY", thickness=.022, offset=-.2); apply(h, "REMESH", mode="VOXEL", voxel_size=.006); apply(h, "SMOOTH", factor=.5, iterations=6); smooth(h); N = normals(h); C = coords(h); put(h, C + N * np.array([.004 + .006 * mnoise.noise(V(p) * 55) + .004 * mnoise.noise(V(p) * 130) for p in C])[:, None]); attr(h, "rest", coords(h), "FLOAT_VECTOR"); m = Mat("afro"); n_ = m.noise(170, detail=5); setmat(h, m.finish(m.mul(c["hair"][1], m.rng(n_, .32, .68, .35, 1.9)), .25, m.bump(n_, .010))); h.data.polygons.foreach_set("material_index", [0] * len(h.data.polygons))
    obs.update(extra); allv = np.concatenate([coords(o) for k, o in obs.items() if k not in ("rifle", "mug", "binoc")]); body = obs["body"]
    # ---- yerlesim
    if c.get("win"):
        core = np.concatenate([coords(o)[(groups(o, ("spine", "pelvis", "neck", "head", "clavicle", "breast")) > .6)] for k, o in obs.items() if k in ("body", "top", "vest")] + [coords(o) for k, o in obs.items() if k in ("tail", "scarf2")]); core = core[core[:, 2] > pelvis.z - .1]; dy = c.get("back", .02) - core[:, 1].min(); dz = -pelvis.z + .02
        if c.get("rest"): dz = .003 - np.percentile(np.concatenate([coords(o)[groups(o, ("lowerarm",)) > .7] for k, o in obs.items() if k in ("body", "top")])[:, 2], 1)
        if c["pose"] is p_civ_b: dz = .004 - coords(body)[groups(body, ("hand_l", "index_01_l", "middle_01_l")) > .5][:, 2].min()
        dy = max(dy, -.245 - min(coords(g)[:, 1].min() for g in obs.values())); off = V((-pelvis.x, dy, dz))
    elif c.get("seat"): q = coords(obs["legs"]); hip = q[(groups(obs["legs"], ("pelvis", "thigh")) > .7) & (q[:, 1] > pelvis.y - .12)]; off = V((-pelvis.x, -pelvis.y, c["seat"] - np.percentile(hip[:, 2], 2))); print("  ayak tabani z", round(float(allv[:, 2].min() + off.z), 3))
    else: off = V((-pelvis.x, -pelvis.y, -allv[:, 2].min()))
    for o in list(obs.values()) + ([c["lo"]] if "lo" in c else []): o.data.transform(Matrix.Translation(off))
    guard = [] if op else [(g + off, q) for g, q in guard]
    if c.get("win"):
        for k, o in list(obs.items()):
            bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, -.35), plane_no=(0, 0, -1), clear_outer=True); bm.to_mesh(o.data); bm.free()
            if not o.data.polygons: kill(o); del obs[k]
    # ---- yuksek (hi) ve dusuk (lo) ciftleri
    src_rifle = Matrix.Translation(off) @ getattr(P, "gun", Matrix()); hi = {k: dup(o, "hi_" + k) for k, o in obs.items()}; keep = {}
    if "lo" in c: kill(obs["hair"]); obs["hair"] = c.pop("lo")
    if op:
        o = obs["body"]; co = coords(o); W = {k: groups(o, g) > .5 for k, g in (("head", ("head", "neck")), ("hand", ("hand", "index", "middle", "ring", "pinky", "thumb")))}; kd = KDTree(len(co)); [kd.insert(q, i) for i, q in enumerate(co)]; kd.balance(); shell(o); lowpoly(o, 22000); near = [kd.find(v.co)[1] for v in o.data.vertices]; keep["body"] = np.maximum(W["head"][near] * .68, W["hand"][near] * .5); T = {"body": budget - sum(tris(x) for k, x in obs.items() if k != "body")}
        g = obs.get("rifle")
        if g: lowpoly(g, 1150 if c.get("win") else 1500); g.data.set_sharp_from_angle(angle=R(35)); T["body"] = budget - tris(g)
    else:
        for k in ("top", "legs", "vest", "inner"):
            if k in hi: apply(hi[k], "SUBSURF", levels=1, render_levels=1); wrinkle(hi[k], .0028 if k != "legs" else .0022, len(name) + ord(k[0]))
        for k in ("body",): apply(hi[k], "SUBSURF", levels=1, render_levels=1)
        skinny = [obs[k] for k in ("top", "legs", "shoes", "beanie") if k in obs]; vis = [o for k, o in obs.items() if k not in ("hair", "locks", "knot")]; cull_hidden(vis, [o for o in vis if not o.name.startswith("lining")], guard)      # sac kafa derisini sildirmesin
        if "hair" in obs: cull_hidden(list(obs.values()), [obs["hair"]])      # ama sacin gorunmeyen ic katmanlari ucgen butcesini yemesin
        under(obs["body"], [x for x in skinny if x.data.polygons], rows=4, guard=guard)
        if "hair" in obs:                                         # kopuk ufak tutamlar atlasi parcalamasin
            h = obs["hair"]; idx, n = islands(h); sz = np.bincount(idx, [p.area for p in h.data.polygons], n); drop_faces(h, (sz < .0010)[idx])
        if "vest" in obs: under(obs["top"], [obs["vest"]], .05, 2)
        if "blanket" in obs: under(obs["top"], [obs["blanket"]], .06, 3)
        if len(obs["shoes"].data.polygons if "shoes" in obs else []): under(obs["shoes"], [obs["legs"]], rows=1)
        for k in [k for k, o in obs.items() if not o.data.polygons]: kill(obs.pop(k)); kill(hi.pop(k))
        o = obs["body"]; keep["body"] = np.maximum(groups(o, ("head", "neck")) * .7, groups(o, ("hand", "index", "middle", "ring", "pinky", "thumb")) * .62); win = c.get("win"); W = dict(body=(1500, 1900), eyes=(60, 70), hair=(620, 800), shoes=(0, 460), hood=(260, 300), collar=(190, 220), scarf=(340, 430), scarf2=(260, 320), tail=(110, 140), inner=(150, 180), blanket_in=(0, 260), beanie=(320, 380), blanket=(0, 950), vest=(520, 640), trim0=(160, 160), trim1=(160, 160), trim2=(160, 160), lining0=(24, 24), lining1=(24, 24), lining2=(24, 24), locks=(180, 240), mug=(150, 170)); W["hair"] = ((400, 560) if "knot" in obs else (500, 680)) if "locks" in obs else W["hair"]; W.update(knot=(130, 180), hem0=(60, 60), hem1=(60, 60), hem2=(90, 90)); W.update(dict(blanket=(0, 700), shoes=(0, 340), body=(0, 1800), locks=(0, 150)) if "blanket" in obs else {}); T = {k: min(W[k][not win], tris(o)) for k, o in obs.items() if k in W}; left = budget - sum(T.values()) - T.get("blanket", 0); lt = tris(obs["legs"]) if "legs" in obs else 0; T["legs"] = min(lt, 170 if win else int(left * .36)); T["top"] = left - T["legs"]
        if "legs" not in obs: del T["legs"]
        if P.hems: Z = np.concatenate([np.concatenate([q * (1 - t) + np.roll(q, -1, 0) * t for t in (0, .33, .66)]) for q in P.hems]) + np.array(off); keep["top"] = np.array([.6 if ((Z - x) ** 2).sum(1).min() < .008 ** 2 else 0. for x in coords(obs["top"])])
        if "vest" in obs: kt = KDTree(sum(len(o.data.vertices) for k, o in obs.items() if k[:4] == "trim")); [kt.insert(x, 0) for k, o in obs.items() if k[:4] == "trim" for x in coords(o)]; kt.balance(); keep["vest"] = np.array([.95 if (kt.find(x)[2] or 9) < .014 else 0. for x in coords(obs["vest"])])
    print("  yogun", {k: tris(o) for k, o in obs.items()}, "hedef", T)
    for k, t in T.items(): lowpoly(obs[k], max(t, 8), keep.get(k))
    if "vest" in obs: snap(obs["vest"], [q + np.array(off) for q in P.lines], .03)
    if not op and P.hems: snap(obs["top"], [q + np.array(off) for q in P.hems], .025)
    win_ = c.get("win")
    if op and not win_: despike(obs["body"], [(J["head"] + off + V((0, 0, .08)), .20), (HL[0] + off, .16), (HL[1] + off, .16)])
    for o in obs.values(): tidy(o)
    for o in obs.values(): apply(o, "TRIANGULATE")                # Unity cokgen atmasin, bake ve oyun ayni ucgenleri kullansin
    if "hair" in obs and ("afro" in str(c.get("hair")) or "shell" in obs["hair"]): smart_uv(obs["hair"], 70)
    if "mug" in obs: obs["mug"].data.set_sharp_from_angle(angle=R(50))
    if op: cluster_uv(obs["body"]); [proj_uv(obs[k], src_rifle.inverted() if k == "rifle" else Matrix()) for k in ("rifle", "binoc") if k in obs]
    zneck = J["neck_01"].z + off.z
    for i, (k, o) in enumerate(obs.items()):
        ll = o.data.uv_layers; base = "UVMap" if "UVMap" in ll else ll[0].name
        for x in (o, hi[k]):
            lx = x.data.uv_layers; b_ = base if base in lx else (lx[0].name if len(lx) else None)
            if b_: lx[b_].name = "UVMap"; [lx.remove(lx[q]) for q in [l.name for l in lx if l.name != "UVMap"]]
        n = ll.new(name="Atlas"); buf = np.empty(len(o.data.loops) * 2, "f"); ll["UVMap"].data.foreach_get("uv", buf); n.data.foreach_set("uv", buf); wt = np.full(len(o.data.polygons), {"hair": .85, "shoes": .7, "legs": .8, "blanket": .85, "blanket_in": .45, "inner": .8, "rifle": .9}.get(k, 1.))
        if k == "body":
            idx, m = uv_islands(o); up = np.array([p.center.z for p in o.data.polygons]) > zneck
            for q in range(m): wt[idx == q] = 1.55 if up[idx == q].mean() > .5 else 1.15 if op else 1.
        o.data.attributes.new("proj", "INT", "FACE").data.foreach_set("value", [1 if "proj" in o else 0] * len(o.data.polygons)); o.data.attributes.new("uvw", "FLOAT", "FACE").data.foreach_set("value", wt); o.data.attributes.new("part", "INT", "POINT").data.foreach_set("value", [i] * len(o.data.vertices)); o.vertex_groups.clear(); hi[k].vertex_groups.clear()
        for x in (o, hi[k]): x.data.transform(Matrix.Rotation(math.pi, 4, "Z")); x.data.transform(Matrix.Translation((0, 0, 3. * i)))      # bake sirasinda parcalar ayrik: isin baska parcaya carpmaz
        x.data.update()
    obs_i = {k: i for i, k in enumerate(obs)}; first = next(iter(obs.values())); only(first); [o.select_set(True) for o in obs.values()]; bpy.ops.object.join(); first.name = first.data.name = name
    for h in hi.values(): h.hide_render = True; h.hide_set(True)
    if "blanket" in obs_i: LINING[name] = obs_i["blanket"]
    HI[name] = list(hi.values()); print("  sure", round(time.time() - T0, 1), flush=True); return first


HI, LINING = {}, {}


# ================================================================ atlas
def pack(obs):
    bpy.context.view_layer.update()
    for o in bpy.context.view_layer.objects: o.select_set(False)
    for o in obs: o.select_set(True); o.data.uv_layers.active = o.data.uv_layers["Atlas"]
    def edit(fn): bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.mode_set(mode="EDIT"); bpy.context.scene.tool_settings.use_uv_select_sync = True; bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.select_all(action="SELECT"); fn(); bpy.ops.object.mode_set(mode="OBJECT")
    edit(lambda: bpy.ops.uv.average_islands_scale(scale_uv=True))
    tile, U3, W3, D = 0, 0., 0., []
    for o in obs:
        w = np.empty(len(o.data.polygons), "f"); o.data.attributes["uvw"].data.foreach_get("value", w); pj = np.empty(len(w), "i"); o.data.attributes["proj"].data.foreach_get("value", pj); L = o.data.uv_layers["Atlas"].data; uv = np.empty(len(L) * 2, "f"); L.foreach_get("uv", uv); uv = uv.reshape(-1, 3, 2); idx, n = uv_islands(o); wa = np.array([p.area for p in o.data.polygons]); fr = pj == 0
        U3 += np.abs(np.cross(uv[fr, 1] - uv[fr, 0], uv[fr, 2] - uv[fr, 0])).sum() / 2; W3 += wa[fr].sum(); D.append((o, w, pj, L, uv, idx, n))
    k = math.sqrt(U3 / W3); base = np.empty(0)
    for o, w, pj, L, uv, idx, n in D:                             # her ada kendi karesine: merge_overlap yalniz silah izdusumunu birlestirsin
        raw = np.empty(len(L) * 2, "f"); o.data.uv_layers["UVMap"].data.foreach_get("uv", raw); raw = raw.reshape(-1, 3, 2); step = 4 * max(1., k)
        for i in range(n):
            f = (idx == i) & (pj == 0)
            if f.any(): uv[f] = (uv[f] - uv[f].reshape(-1, 2).min(0)) * w[f][0]; uv[f] += (tile % 50 * step, tile // 50 * step); tile += 1
        f = pj == 1
        if f.any(): uv[f] = raw[f] * k * .95 + ((tile % 50) * step, (tile // 50) * step); tile += 1
        L.foreach_set("uv", uv.ravel().astype("f")); print("  uv adasi", o.name, n - len(set(idx[f])) + 3 * int(f.any()))
    edit(lambda: bpy.ops.uv.pack_islands(margin_method="FRACTION", margin=(PAD + .5) / ATLAS, rotate=True, scale=True, merge_overlap=True, shape_method="CONCAVE"))


def explode(o, sign):
    a = np.empty(len(o.data.vertices), "i"); o.data.attributes["part"].data.foreach_get("value", a); P = coords(o); P[:, 2] += sign * 3. * a; put(o, P)


def bake(obs):
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; b = sc.render.bake; b.use_clear = False; b.margin = PAD // 2 + 1; b.margin_type = "EXTEND"; b.normal_g = "POS_Y"; b.cage_extrusion = .016; b.max_ray_distance = .040
    if sc.world is None: sc.world = bpy.data.worlds.new("w")
    ims = {k: bpy.data.images.new("bk_" + k, ATLAS, ATLAS, alpha=True, float_buffer=True) for k in ("COL", "SMO", "NRM", "AOH", "AOL")}
    for k, im in ims.items(): im.colorspace_settings.name = "Non-Color"; im.generated_color = {"NRM": (.5, .5, 1, 0), "AOH": (1, 1, 1, 0), "AOL": (1, 1, 1, 0)}.get(k, (0, 0, 0, 0))
    tgt = bpy.data.materials.new("target"); tgt.use_nodes = True; tn = tgt.node_tree.nodes.new("ShaderNodeTexImage"); tgt.node_tree.nodes.active = tn; allo = list(bpy.data.objects)
    for x in allo: x.hide_render = True
    for o in obs: setmat(o, tgt); o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons)); o.data.uv_layers.active = o.data.uv_layers["Atlas"]; o.data.uv_layers["Atlas"].active_render = True
    for what, kind, spp, dist in (("COL", "EMIT", 6, 0), ("SMO", "EMIT", 2, 0), ("NRM", "NORMAL", 8, 0), ("AOH", "AO", 40, .06), ("AOL", "AO", 64, .40)):
        set_pass(what); tn.image = ims[what]; sc.cycles.samples = max(1, spp // 5) if "--fast" in sys.argv else spp; s2a = what != "AOL"; sc.world.light_settings.distance = dist or 1.; t0 = time.time()
        for o in obs:
            only(o); o.hide_render = False
            k_ = "Soldier" in o.name; b.cage_extrusion, b.max_ray_distance = (.030, .055) if k_ else (.016, .040)      # asker kabugu yelegin altina cokebiliyor: isin disaridan baslasin
            if s2a:
                for h in HI[o.name]: h.hide_set(False); h.hide_render = False; h.select_set(True)
                bpy.context.view_layer.objects.active = o
            else: explode(o, -1)
            bpy.ops.object.bake(type=kind, use_selected_to_active=s2a); o.hide_render = True
            for h in HI[o.name]: h.hide_render = True; h.hide_set(True)
        print("  bake", what, round(time.time() - t0, 1), flush=True)
    g = {k: (lambda a: (im.pixels.foreach_get(a), a.reshape(-1, 4))[1])(np.empty(ATLAS * ATLAS * 4, "f")) for k, im in ims.items()}; full = g["COL"][:, 3] > .01; ao = np.clip(g["AOL"][:, 0], 0, 1) * (.35 + .65 * np.clip(g["AOH"][:, 0], 0, 1)); lin = np.clip(g["COL"][:, :3], 0, 1) * (1 - .5 * (1 - ao))[:, None]; lin[~full] = (.07, .06, .05)
    srgb = np.where(lin <= .0031308, lin * 12.92, 1.055 * np.power(np.maximum(lin, 1e-6), 1 / 2.4) - .055); nm = g["NRM"][:, :3].copy(); nm[~full] = (.5, .5, 1); mk = np.stack([ao, np.clip(g["SMO"][:, 0], 0, 1), np.zeros_like(ao)], 1); mk[~full] = (1, .2, 0); print("ATLAS doluluk", round(float(full.mean()), 3))
    for n, a, data in (("Albedo", srgb, 0), ("Normal", nm, 1), ("Mask", mk, 1)):
        im = bpy.data.images.new("T_UpPeople_" + n, ATLAS, ATLAS, alpha=False)
        if data: im.colorspace_settings.name = "Non-Color"
        im.pixels.foreach_set(np.concatenate([a, np.ones((len(a), 1))], 1).astype("f").ravel()); im.filepath_raw = os.path.join(OUT, "T_UpPeople_%s.png" % n); im.file_format = "PNG"; im.save()


def people_mat(name="People"):
    mt = bpy.data.materials.new(name); mt.use_nodes = True; nt = mt.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); L = nt.links.new
    def t(n, data): x = nt.nodes.new("ShaderNodeTexImage"); x.image = bpy.data.images.load(os.path.join(OUT, "T_UpPeople_%s.png" % n)); x.image.colorspace_settings.name = "Non-Color" if data else "sRGB"; return x.outputs[0]
    L(t("Albedo", 0), b.inputs["Base Color"]); q = nt.nodes.new("ShaderNodeSeparateColor"); L(t("Mask", 1), q.inputs[0]); i = nt.nodes.new("ShaderNodeInvert"); L(q.outputs[1], i.inputs[1]); L(i.outputs[0], b.inputs["Roughness"]); n = nt.nodes.new("ShaderNodeNormalMap"); L(t("Normal", 1), n.inputs[1]); L(n.outputs[0], b.inputs["Normal"]); mt.use_backface_culling = True; return mt


def finish(obs):
    mt = people_mat(); rep = {}
    for o in obs:
        if o.name in LINING:                                      # battaniyenin ic yuzu: ayni UV, ters yuz
            bm = bmesh.new(); bm.from_mesh(o.data); pl = bm.verts.layers.int["part"]; fs = [f for f in bm.faces if f.verts[0][pl] == LINING[o.name]]; bm.normal_update(); g = bmesh.ops.duplicate(bm, geom=fs)["geom"]; vs = [x for x in g if isinstance(x, bmesh.types.BMVert)]; bm.normal_update()
            for v, n in [(v, v.normal.copy()) for v in vs]: v.co -= n * .005
            bmesh.ops.reverse_faces(bm, faces=[x for x in g if isinstance(x, bmesh.types.BMFace)]); bm.to_mesh(o.data); bm.free()
        for a in [a.name for a in o.data.attributes if a.name in ("uvw", "proj", "part", "rest", "along", "arm", "hem", "shirt", "hairtint", "streak")]: o.data.attributes.remove(o.data.attributes[a])
        for a in [a.name for a in o.data.color_attributes]: o.data.color_attributes.remove(o.data.color_attributes[a])
        o.data.uv_layers.remove(o.data.uv_layers["UVMap"]); o.data.uv_layers["Atlas"].name = "UVMap"; setmat(o, mt); E.OUT = OUT; n = E.export(o); c = coords(o); u = np.stack([-c[:, 0], c[:, 2], -c[:, 1]], 1); rep[o.name] = dict(tris=n, min=[round(float(x), 3) for x in u.min(0)], max=[round(float(x), 3) for x in u.max(0)])
    json.dump(rep, open(os.path.join(OUT, "people_report.json"), "w"), indent=1); return rep


# ================================================================ onizleme: FBX'ler geri okunur
def scene():
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; mt = people_mat("Pv")
    for e, col, d in ((2.6, (1, .82, .62), (.7, 1, .75)), (.9, (.55, .68, 1), (-1, .5, .8))): l = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN")); l.data.energy = e; l.data.color = col; l.data.angle = .06; l.rotation_euler = V(d).to_track_quat("Z", "Y").to_euler(); sc.collection.objects.link(l)
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True; q = sc.world.node_tree.nodes["Background"].inputs; q[0].default_value = (.42, .50, .64, 1); q[1].default_value = .55; cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; sc.render.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = 32; sc.view_settings.view_transform = "Standard"; return sc, cam, mt
def load(n, mt, x, yaw=0, z=0., y=0.):
    bpy.ops.object.select_all(action="DESELECT"); bpy.ops.import_scene.fbx(filepath=n if os.path.isabs(n) else os.path.join(OUT, n + ".fbx")); r = None
    for o in bpy.context.selected_objects:
        if o.type == "MESH": setmat(o, mt); r = o
        if o.parent is None: o.matrix_world = Matrix.Translation((-x, y, z)) @ Matrix.Rotation(R(yaw), 4, "Z") @ o.matrix_world
    return r
def shot(sc, cam, f, c, wd, res, el=8, persp=None, fov=40):
    cam.data.type = "PERSP" if persp else "ORTHO"; cam.data.ortho_scale = wd; d = V((0, math.cos(R(el)), math.sin(R(el)))); cam.location = V(c) + d * (persp or 20); cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    if persp: cam.data.angle = R(fov)
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.filepath = os.path.join(OUT, f); bpy.ops.render.render(write_still=True)
def cube(c, s, m): bpy.ops.mesh.primitive_cube_add(size=1, location=c); o = bpy.context.object; o.scale = s; o.data.materials.append(m); return o
def flat(n, c): m = bpy.data.materials.new(n); m.use_nodes = True; b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Roughness"].default_value = .85; return m


def preview():
    have = [n for n in FIG if os.path.exists(os.path.join(OUT, n + ".fbx")) and (not ONLY or n in ONLY)]; wins = [n for n in have if FIG[n].get("win")]; roofs = [n for n in have if n not in wins]
    for lst, tag, h, zc, st in ((wins, "win", 1.35, .27, 1.05), (roofs, "roof", 2.0, .95, 1.15)):      # yakin: on, 3/4, arka 3/4
        for b in range(0, len(lst), 3):
            sc, cam, mt = scene(); x = 0
            for n in lst[b:b + 3]:
                for yaw in (0, 42, -140): load(n, mt, x, yaw); x += st
            shot(sc, cam, "close_%s_%d.png" % (tag, b // 3 + 1), (-(x - st) / 2, 0, zc), x, (1900, int(1900 * h / x)), 12)
    if ONLY: return
    # oyun acisi: cati sohbeti + pencereler, 25 m, 50 derece; yaninda oyunun operatoru
    sc, cam, mt = scene(); fl, wd, dk = flat("floor", (.06, .062, .058)), flat("wood", (.16, .085, .04)), flat("dark", (.10, .055, .03)); cube((0, 0, -.05), (30, 30, .1), fl)
    seat = [("SM_Roof_Civ_Sit_A", -.55, -.95, 0), ("SM_Roof_Civ_Sit_B", .45, -.95, 0), ("SM_Roof_Civ_Sit_C", .1, .95, 180)]
    for n, x, y, r in seat: load(n, mt, x, r, 0, y)
    load("SM_Roof_Civ_Stand", mt, 1.9, 60, 0, .25); load("SM_Roof_Civ_Stand_B", mt, -1.75, -70, 0, .1); cube((0, -1.0, .22), (2.0, .36, .44), wd); cube((0, 1.0, .22), (2.0, .36, .44), wd); cube((0, 0, .2), (.9, .5, .4), dk); lt = bpy.data.objects.new("l", bpy.data.lights.new("l", "POINT")); lt.data.energy = 60; lt.data.color = (1, .6, .3); lt.location = (0, 0, .75); sc.collection.objects.link(lt)
    load("SM_Roof_Soldier", mt, 3.6, 0)
    op = bpy.data.materials.new("op"); op.use_nodes = True; nt = op.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(OPTEX % ("Engineer", "BaseColor")); nt.links.new(t.outputs[0], b.inputs["Base Color"]); q = nt.nodes.new("ShaderNodeTexImage"); q.image = bpy.data.images.load(OPTEX % ("Engineer", "Normal")); q.image.colorspace_settings.name = "Non-Color"; nn = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(q.outputs[0], nn.inputs[1]); nt.links.new(nn.outputs[0], b.inputs["Normal"]); b.inputs["Roughness"].default_value = .75
    load(os.path.join(E.ROOT, "Assets", "Art", "Characters", "Operators", "SK_Operator_Engineer.fbx"), op, 5.1, 0)
    shot(sc, cam, "preview_group_near.png", (-.2, 0, .55), 0, (1600, 1000), 50, 7); shot(sc, cam, "preview_game_25m.png", (-1.5, 0, .5), 0, (1600, 900), 50, 25, 32); shot(sc, cam, "preview_vs_operator.png", (-4.35, 0, .95), 0, (1200, 1000), 25, 4.2)
    # pencere sirasi
    sc, cam, mt = scene(); wall, dark = flat("wall", (.20, .18, .17)), flat("room", (.55, .36, .16))
    for i, n in enumerate(wins):
        load(n, mt, i * 1.7); x = -i * 1.7
        for c_, s_ in (((x, -.05, -.45), (1.7, .3, .9)), ((x, -.05, 1.8), (1.7, .3, .2)), ((x - .72, -.05, .85), (.24, .3, 1.7)), ((x + .72, -.05, .85), (.24, .3, 1.7))): cube(c_, s_, wall)
        cube((x, -1.2, .8), (1.7, .05, 2.4), dark)
    shot(sc, cam, "preview_windows.png", (-(len(wins) - 1) * .85, 0, .75), len(wins) * 1.75, (1900, int(1900 * 2.2 / (len(wins) * 1.75))), 10)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if "--preview" not in A:
        bpy.ops.wm.read_homefile(use_empty=True); obs = [build(n, c) for n, c in FIG.items() if not ONLY or n in ONLY]; pack(obs); bake(obs)
        for n, r in finish(obs).items(): print("SONUC", n, r)
    preview()
