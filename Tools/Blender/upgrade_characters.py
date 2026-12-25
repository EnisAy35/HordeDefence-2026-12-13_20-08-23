"""HordeDefence - Karakter yukseltme: prosedurel yuksek detay -> BaseColor / Normal / Mask bake + FBX.

  blender -b -P upgrade_characters.py -- <Anahtar> <cikti klasoru> [--res 2048] [--blend kayit.blend]
  Anahtar: Rifleman | HeavyGunner | Engineer | Walker | Runner | Female | Fat | Brute
  (--factory-startup KULLANMA: zombiler MPFB eklentisiyle yeniden uretilir.)

Kaynak: operatorler ArtSource/Blender/Characters/Operators.blend (degistirilmez) + operator_gear_v2.py; zombiler build_zombies.py.
Iskelet, kemik adlari, dinlenme pozu, obje/dosya adlari export_operators_unity.py ile aynidir.
Dokular (FBX ile ayni UV):
  T_*_BaseColor.png  sRGB, isiksiz
  T_*_Normal.png     teget uzay, OpenGL Y+ (mesh bake'ten once ucgenlenir)
  T_*_Mask.png       dogrusal; R=AO  G=puruzsuzluk  B=ten  A=metal
"""
import math, os, random, sys
import bmesh, bpy
import numpy as np
from mathutils import Vector, noise as mnoise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OPS = ("Rifleman", "HeavyGunner", "Engineer")

# ---- tur basina hikaye. Konumlar: (kemik/isaret, ofset m, yaricap). Karakter -Y'ye bakar, sol = +X.
Z = {
    "Walker": dict(tint=(.62, .50, .40), sat=.55, vmax=.24, pants=(.62, .62, .60), skin=(.40, .37, .28), hair="balding", hcol=(0.034, 0.028, 0.022),
                   wounds=[("mouth", (.052, .022, .032), .026), ("neck_01", (-.045, -.05, .03), .030), ("hand_r", (0, 0, .02), .022)],
                   tears=[("calf_l", (.0, -.07, .02), .062), ("spine_02", (.09, -.13, .0), .060), ("lowerarm_r", (0, -.03, 0), .05)],
                   bib=.75, hands=.8, mud=.5),
    "Runner": dict(tint=(1.15, .78, .52), sat=.55, vmax=.20, pants=(.42, .44, .50), skin=(.23, .165, .12), hair="crop", hcol=(0.008, 0.007, 0.006),
                   wounds=[("mouth", (-.047, .020, .010), .030), ("lowerarm_l", (.05, -.03, -.05), .034), ("spine_03", (-.09, -.10, .06), .045)],
                   tears=[("spine_03", (-.09, -.12, .05), .075), ("calf_r", (0, -.07, .03), .06), ("thigh_l", (.02, -.09, -.2), .055)],
                   bib=.95, hands=1.0, mud=.75),
    "Female": dict(tint=(.62, .80, .74), sat=.55, vmax=.26, pants=(.62, .56, .60), skin=(.43, .37, .33), hair="long", hcol=(0.023, 0.013, 0.009),
                   wounds=[("neck_01", (.045, -.035, .035), .034), ("spine_01", (-.07, -.12, .03), .044), ("mouth", (-.047, .024, .022), .020)],
                   tears=[("calf_r", (0, -.05, -.10), .06), ("thigh_l", (.03, -.08, -.18), .07)],
                   bib=.7, hands=.7, mud=.45),
    "Fat": dict(tint=(.40, .325, .17), sat=.9, vmax=.27, pants=(.50, .47, .42), skin=(.42, .38, .27), hair="messy", hcol=(0.038, 0.023, 0.012),
                wounds=[("spine_01", (.05, -.23, .05), .072), ("mouth", (.05, .02, .02), .020), ("lowerarm_r", (-.04, -.03, -.05), .035)],
                tears=[("spine_01", (.05, -.23, .05), .105), ("spine_03", (-.10, -.14, .02), .05), ("calf_l", (0, -.08, .02), .05)],
                bib=1.0, hands=.9, mud=.35),
    "Brute": dict(tint=(.24, .27, .33), sat=.55, vmax=.135, pants=(1, 1, 1), skin=(.25, .195, .15), hair="none", hcol=(0.009, 0.008, 0.007),
                  wounds=[("head", (-.045, -.045, .135), .030), ("upperarm_l", (.03, -.045, .015), .052), ("mouth", (.045, .015, .01), .022), ("lowerarm_r", (-.05, -.04, -.06), .040)],
                  tears=[("calf_r", (0, -.09, .03), .075), ("thigh_l", (.03, -.12, -.16), .06), ("spine_02", (-.11, -.17, -.02), .05)],
                  bib=.85, hands=1.0, mud=.65),
}

# ================================================================ dugum yardimcilari
nt = None


class V:
    def __init__(s, k): s.s = k
    def __add__(a, b): return m("ADD", a, b)
    __radd__ = __add__
    def __sub__(a, b): return m("SUBTRACT", a, b)
    def __rsub__(a, b): return m("SUBTRACT", b, a)
    def __mul__(a, b): return m("MULTIPLY", a, b)
    __rmul__ = __mul__
    def __truediv__(a, b): return m("DIVIDE", a, b)
    def __rtruediv__(a, b): return m("DIVIDE", b, a)


def put(x, sock):
    if isinstance(x, V): x = x.s
    if isinstance(x, bpy.types.NodeSocket): nt.links.new(x, sock)
    elif isinstance(x, (tuple, list, Vector)) and sock.type == "RGBA": sock.default_value = (*x[:3], 1)
    elif isinstance(x, (tuple, list, Vector)): sock.default_value = x[:3]
    elif sock.type == "RGBA": sock.default_value = (x, x, x, 1)
    else: sock.default_value = x


def m(op, *a, clamp=False):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, x in enumerate(a): put(x, n.inputs[i])
    return V(n.outputs[0])


def vm(op, *a, out=0, scale=None):
    n = nt.nodes.new("ShaderNodeVectorMath"); n.operation = op
    for i, x in enumerate(a): put(x, n.inputs[i])
    if scale is not None: put(scale, n.inputs["Scale"])
    return n.outputs[out]


def mx(a, b): return m("MAXIMUM", a, b)
def mn(a, b): return m("MINIMUM", a, b)
def ab(a): return m("ABSOLUTE", a)
def fr(a): return m("FRACT", a)
def sat(a): return m("ADD", a, 0, clamp=True)
def dot(a, b): return V(vm("DOT_PRODUCT", a, b, out=1))


def sm(x, lo, hi):
    n = nt.nodes.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"
    put(x, n.inputs["Value"]); inv = lo > hi
    n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = (hi, lo) if inv else (lo, hi)
    return 1 - V(n.outputs[0]) if inv else V(n.outputs[0])


def noise(p, f, detail=4, rough=.55, seed=0., dist=0.):
    n = nt.nodes.new("ShaderNodeTexNoise"); n.noise_dimensions = "4D"
    put(p, n.inputs["Vector"]); n.inputs["W"].default_value = seed * 7.13 + .37
    n.inputs["Scale"].default_value = f; n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough; n.inputs["Distortion"].default_value = dist
    return m("ADD", (V(n.outputs[0]) - .5) * 1.7, .5, clamp=True)


def nvec(p, f):
    n = nt.nodes.new("ShaderNodeTexNoise"); put(p, n.inputs["Vector"]); n.inputs["Scale"].default_value = f; n.inputs["Detail"].default_value = 2
    return vm("SUBTRACT", n.outputs["Color"], (.5, .5, .5))


def voro(p, f, edge=False):
    n = nt.nodes.new("ShaderNodeTexVoronoi"); n.feature = "DISTANCE_TO_EDGE" if edge else "F1"
    put(p, n.inputs["Vector"]); n.inputs["Scale"].default_value = f
    return V(n.outputs["Distance"])


def mix(a, b, t, mode="MIX"):
    n = nt.nodes.new("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = mode
    put(t, n.inputs[0]); put(a, n.inputs[6]); put(b, n.inputs[7])
    return n.outputs[2]


def mul(c, f): return mix(c, f, 1.0, "MULTIPLY")
def shade(c, tint, t): return mix(c, mix(c, tint, 1., "MULTIPLY"), t)
def st(p, x, y, z_): return vm("MULTIPLY", p, (x, y, z_))


def hsv(c, s, v=1.0):
    n = nt.nodes.new("ShaderNodeHueSaturation"); put(c, n.inputs["Color"])
    n.inputs["Saturation"].default_value = s; n.inputs["Value"].default_value = v
    return n.outputs[0]


def lum(c):
    n = nt.nodes.new("ShaderNodeRGBToBW"); put(c, n.inputs[0]); return V(n.outputs[0])


def sep(v):
    n = nt.nodes.new("ShaderNodeSeparateXYZ"); put(v, n.inputs[0]); return [V(o) for o in n.outputs]


def attr(name, fac=False):
    n = nt.nodes.new("ShaderNodeAttribute"); n.attribute_name = name
    return V(n.outputs["Fac"]) if fac else n.outputs["Vector"]


def uvmap():
    u = nt.nodes.new("ShaderNodeUVMap"); u.uv_map = "UVMap"; return u.outputs[0]


def image(img, data=False):
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = img
    if data: img.colorspace_settings.name = "Non-Color"
    nt.links.new(uvmap(), n.inputs[0]); return n.outputs[0]


def ball(p, c, r, sq=(1, 1, 1), warp=None, soft=.5):
    """1 merkezde, 0 disarida; warp kenari duzensizlestirir."""
    d = V(vm("LENGTH", vm("MULTIPLY", vm("SUBTRACT", p, c), sq), out=1)) / r
    if warp is not None: d = d + warp
    return sm(d, 1, 1 - soft)


def total(xs):
    r = xs[0]
    for x in xs[1:]: r = mx(r, x)
    return r


# ================================================================ kaynak
def module(fn, drop, **env):
    src = open(os.path.join(HERE, fn), encoding="utf8").read()
    assert drop[0] in src, fn
    ns = {"__name__": "hd_mod", **env}; exec(src.replace(*drop), ns); return ns


def load(key):
    if key in OPS:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "ArtSource", "Blender", "Characters", "Operators.blend")); rig = bpy.data.objects["OP_" + key]
    else:
        bpy.ops.wm.read_homefile(use_empty=True)
        module("build_zombies.py", ('zombify_material(slot.material, is_skin or is_eye, cfg["seed"])', "pass"), HD_ONLY=[key]); rig = bpy.data.objects["ZB_" + key]
    for o in [o for o in bpy.data.objects if o.type == "ARMATURE" and o != rig]:
        for c in list(o.children_recursive): bpy.data.objects.remove(c, do_unlink=True)
        bpy.data.objects.remove(o, do_unlink=True)
    rig.location = (0, 0, 0); rig.hide_set(False); rig.hide_viewport = False
    bpy.context.view_layer.update(); return rig


def landmarks(rig, body):
    """Kemik baslari + MPFB joint gruplari (agiz, gozler), rig uzayinda."""
    L = {b.name: b.head_local.copy() for b in rig.data.bones}
    ms = [x for x in body.modifiers if x.show_viewport]
    for x in ms: x.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get(); dg.update(); me = body.evaluated_get(dg).to_mesh()
    for short, g in (("mouth", "joint-mouth"), ("eye_l", "joint-l-eye"), ("eye_r", "joint-r-eye")):
        gi = body.vertex_groups[g].index; co = [body.matrix_world @ v.co for v in me.vertices if any(q.group == gi for q in v.groups)]
        L[short] = sum(co, Vector()) / len(co)
    body.evaluated_get(dg).to_mesh_clear()
    for x in ms: x.show_viewport = True
    dg.update()
    if L["eye_l"].x < 0: L["eye_l"], L["eye_r"] = L["eye_r"], L["eye_l"]
    e = (L["eye_l"] + L["eye_r"]) / 2; L["eyes"] = e; L["skull"] = Vector((0, e.y + .085, e.z + .025)); return L


# ================================================================ kivrim alani
ARM, LEG = ("upperarm_", "lowerarm_"), ("thigh_", "calf_")


def find_mouth(b, L):
    """Agiz cizgisi: yuz profilinde burun ile cene arasindaki en derin girinti."""
    bv = BVHTree.FromPolygons([v.co for v in b.data.vertices], [p.vertices[:] for p in b.data.polygons]); pr = []
    for i in range(46):
        dz = .045 + i * .001; h = bv.ray_cast(Vector((.001, L["eyes"].y - .3, L["eyes"].z - dz)), Vector((0, 1, 0)))[0]; pr.append(h)
    ys = [h.y for h in pr]; best = max(range(6, 40), key=lambda i: ys[i] - (ys[i - 6] + ys[min(45, i + 6)]) / 2 - .0002 * abs(i - 22)); L["mouth"] = pr[best] + Vector((0, .004, 0))
    print("HD mouth", round(L["eyes"].z - L["mouth"].z, 3), flush=True)


def outward(ob):
    """Kapali parcalarda ters yuzleri duzelt (gear frame() sol elli)."""
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges); bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3]); seen = set()
    for f in bm.faces:
        if f in seen: continue
        q, isl = [f], [f]; seen.add(f)
        while q:
            for e in q.pop().edges:
                for o in e.link_faces:
                    if o not in seen: seen.add(o); q.append(o); isl.append(o)
        if all(len(e.link_faces) == 2 for g in isl for e in g.edges):
            c = isl[0].verts[0].co
            if sum((g.verts[0].co - c).dot((g.verts[1].co - c).cross(g.verts[2].co - c)) for g in isl) < 0:
                for g in isl: g.normal_flip()
    bm.to_mesh(ob.data); bm.free()


HAIR = {"crop": ([.52, .46, .34, .24, -.18, -.42], .007, 0, .014), "long": ([.60, .44, .28, .20, -.30, -.55], .009, 26, .15), "messy": ([.66, .52, .30, .20, -.25, -.50], .009, 105, .040), "balding": ([.95, .8, .22, .14, -.25, -.48], .006, 85, .036)}


def hair_cover(p, L, style):
    d = (p - L["skull"]).normalized(); a = math.degrees(math.atan2(abs(d.x), -d.y)); c = d.z - float(np.interp(a, [0, 50, 80, 105, 130, 180], HAIR[style][0])) - .10 * mnoise.noise(p * 38)
    return (min(c, .55 + .14 * mnoise.noise(p * 30) - d.z) if style == "balding" else c), d


def fold_basis(rig):
    B = {}
    for b in rig.data.bones:
        h, ax, off = b.head_local.copy(), Vector((0, 0, 1)), b.head_local.z
        for chain in (ARM, LEG):
            for i, c in enumerate(chain):
                if b.name.startswith(c):
                    ax = (b.tail_local - b.head_local).normalized(); off = sum((rig.data.bones[chain[j] + b.name[-1]].length for j in range(i)), 0.)
        B[b.name] = (h, ax, off)
    return B


def fold_coord(p, ws, B):
    """Kemik boyunca tam, cevresinde sikistirilmis koordinat: kivrimlar uzuvu saran halkalar olur."""
    out, w = Vector(), 0
    for n, wt in ws:
        h, ax, off = B[n]; d = p - h; a = d.dot(ax); out += wt * ((d - ax * a) * .22 + ax * (a + off)); w += wt
    return out / w if w else p.copy()


def fold_amp(p, L):
    a = .14
    for s in "lr":
        for n, dz, r, k in (("lowerarm_", 0, .085, 1.), ("calf_", 0, .12, 1.), ("hand_", 0, .07, .7), ("foot_", .06, .13, 1.1), ("upperarm_", -.06, .09, .8), ("thigh_", 0, .13, .55)):
            a = max(a, k * math.exp(-((p - L[n + s] - Vector((0, 0, dz))).length / r) ** 2))
    return max(a, .55 * math.exp(-((p.z - L["pelvis"].z - .06) / .05) ** 2))


def ridge(q, f, seed): return max(0., 1 - abs(mnoise.noise(q * f + Vector((seed, seed * .7, -seed)))) * 2.6) ** 1.6


def vweights(ob):
    names = [g.name for g in ob.vertex_groups]
    return [[(names[g.group], g.weight) for g in v.groups if g.weight > 1e-4] for v in ob.data.vertices]


# ================================================================ mesh araclari
def only(ob):
    for o in bpy.context.view_layer.objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob


def apply(ob, kind, **kw):
    md = ob.modifiers.new("t", kind)
    for k, v in kw.items(): setattr(md, k, v)
    only(ob); bpy.ops.object.modifier_apply(modifier=md.name)


def tris(ob): return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def lowpoly(ob, target, protect=None):
    """Yogun mesh -> hedef ucgen; golgeleme normalleri yogun halden aktarilir."""
    dense = ob.copy(); dense.data = ob.data.copy(); bpy.context.scene.collection.objects.link(dense); kw = {}
    if target < tris(ob):
        lo, hi = 0., 1.
        if protect:
            vg = ob.vertex_groups.new(name="_dec"); kw = dict(vertex_group="_dec", invert_vertex_group=True, vertex_group_factor=1.0)
            for i, w in enumerate(protect): vg.add([i], w, "REPLACE")
        for _ in range(10):  # koruma agirligi orani kaydirir: ikili arama
            md = ob.modifiers.new("d", "DECIMATE"); md.ratio = (lo + hi) / 2
            for k, v in kw.items(): setattr(md, k, v)
            dg = bpy.context.evaluated_depsgraph_get(); dg.update(); n = sum(len(p.vertices) - 2 for p in ob.evaluated_get(dg).data.polygons)
            if n > target: hi = md.ratio
            else: lo = md.ratio
            ob.modifiers.remove(md)
        apply(ob, "DECIMATE", ratio=max(lo, .01), **kw)
        if protect: ob.vertex_groups.remove(ob.vertex_groups["_dec"])
    apply(ob, "TRIANGULATE")
    for p in ob.data.polygons: p.use_smooth = True
    apply(ob, "DATA_TRANSFER", object=dense, use_loop_data=True, data_types_loops={"CUSTOM_NORMAL"}, loop_mapping="POLYINTERP_NEAREST")
    bpy.data.objects.remove(dense, do_unlink=True)


def displace_cloth(ob, rig, L, amp, seed, torso=1., blouse=0.):
    B, W = fold_basis(rig), vweights(ob); nr = [v.normal.copy() for v in ob.data.vertices]
    for v, ws in zip(ob.data.vertices, W):
        q = fold_coord(v.co, ws, B); t = sum(w for n, w in ws if n.startswith(("spine", "neck", "clavicle", "pelvis"))); lg = sum(w for n, w in ws if n.startswith(("calf", "thigh", "foot")))
        a = fold_amp(v.co, L) * (1 - t * (1 - torso)); h = amp * a * (ridge(q, 13, seed) - .25 + .4 * ridge(q, 27, seed + 3))
        if blouse:  # paca bot uzerinde torbalanir
            z = v.co.z - L["foot_l"].z; h += lg * blouse * (math.exp(-((z - .135) / .055) ** 2) - 1.5 * math.exp(-((z - .045) / .025) ** 2)) + lg * amp * .35 * ridge(q, 9, seed + 7)
        v.co += nr[v.index] * h
    ob.data.update()


def tear_hems(ob, L, seed, depth):
    """Paca / kol / etek uclarindan duzensiz parcalar kopar (yaka haric)."""
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="ALTERNATE"); zmax = max(v.co.z for v in bm.verts); names = [g.name for g in ob.vertex_groups]; dl = bm.verts.layers.deform.active
    arm = lambda v: sum(w for g, w in v[dl].items() if names[g].startswith(("lowerarm", "upperarm", "hand"))) > .5
    zb = min((v.co.z for v in bm.verts if v.is_boundary and not arm(v) and v.co.z > L["pelvis"].z - .16), default=0)              # etek ucu
    kd = tree([v.co.copy() for v in bm.verts if v.is_boundary and (arm(v) or v.co.z < L["calf_l"].z or v.co.z < zb + .045)]); kill = []
    for f in bm.faces:
        c = f.calc_center_median(); n = mnoise.noise(c * 21 + Vector((seed, 0, seed))) + .5 * mnoise.noise(c * 55 + Vector((0, seed, 0)))
        if kd.find(c)[2] < depth * max(0, .12 + 1.25 * n): kill.append(f)
    ks = set(kill); q = [f for f in kill if any(e.is_boundary for e in f.edges)]; kill = set(q)                                # yalniz uctan iceri yirtilir, ortada delik yok
    while q:
        for e in q.pop().edges:
            for f in e.link_faces:
                if f in ks and f not in kill: kill.add(f); q.append(f)
    kill = list(kill)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    seen, dead = set(), []                                                                     # kopan kirintilar
    for v in bm.verts:
        if v in seen: continue
        q, isl = [v], [v]; seen.add(v)
        while q:
            for e in q.pop().link_edges:
                for o in e.verts:
                    if o not in seen: seen.add(o); q.append(o); isl.append(o)
        if len(isl) < 12: dead += isl
    bmesh.ops.delete(bm, geom=dead, context="VERTS"); bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if v.is_boundary and kd.find(v.co)[2] < depth * 2 and kd.find(v.co)[2] > .004], factor=.45, use_axis_x=True, use_axis_y=True, use_axis_z=True); bm.to_mesh(ob.data); bm.free()


def tree(pts):
    kd = KDTree(len(pts))
    for i, p in enumerate(pts): kd.insert(p, i)
    kd.balance(); return kd


def unhide_skin(body, kd, rng):
    """Yirtik kenarin altinda deri olsun: MPFB silme maskesini kenar civarinda kaldir."""
    dg = bpy.context.evaluated_depsgraph_get(); ms = list(body.modifiers); vis = [x.show_viewport for x in ms]
    for x in ms: x.show_viewport = False
    dg.update(); me = body.evaluated_get(dg).to_mesh(); idx = [v.index for v in me.vertices if kd.find(body.matrix_world @ v.co)[2] < rng]
    body.evaluated_get(dg).to_mesh_clear()
    for x, s in zip(ms, vis): x.show_viewport = s
    for g in body.vertex_groups:
        if g.name.startswith("Delete.") and "shoe" not in g.name: g.remove(idx)


def tuck_skin(body, cloth, kd, gap=.005):
    bvh = BVHTree.FromPolygons([v.co for v in cloth.data.vertices], [p.vertices[:] for p in cloth.data.polygons])
    for v in body.data.vertices:
        p, n, _, d = bvh.find_nearest(v.co, .03)
        if p is None: continue
        s = (v.co - p).dot(n); e = min(1, kd.find(p)[2] / .012)
        if s > -gap * e and abs(d - abs(s)) < .004: v.co -= n * (s + gap) * e


def sculpt_zombie(body, L, cfg, seed):
    """Cokuk yanak/goz/sakak, yara cukurlari; asimetrik."""
    push = []
    for s, e in ((1, L["eye_l"]), (-1, L["eye_r"])):
        push += [(L["mouth"] + Vector((s * .046, .030, .026)), .019, -.0075 if s > 0 else -.0060), (e + Vector((s * .004, -.004, -.020)), .012, -.0028),
                 (e + Vector((s * .034, .028, .030)), .017, -.0045), (e + Vector((s * .024, .004, -.018)), .010, .0022)]
    W = [(L[a] + Vector(o), r) for a, o, r in cfg["wounds"]]; nr = [v.normal.copy() for v in body.data.vertices]
    for v in body.data.vertices:
        h = sum(k * math.exp(-((v.co - c).length / r) ** 2) for c, r, k in push)
        for c, r in W:
            d = (v.co - c).length / r + .35 * mnoise.noise(v.co * 60 + Vector((seed, 0, 0)))
            if d < 1.5: h += -.0065 * max(0, 1 - d * 1.1) ** .6 + .0025 * math.exp(-((d - 1.05) / .16) ** 2)
        near = min((v.co - L[q]).length for q in ("eye_l", "eye_r", "mouth"))                  # goz/agiz kenarini delme
        v.co += nr[v.index] * h * min(1, max(0, (near - .016) / .014))
    body.data.update()


def long_locks(caps, skull, L, rnd, count):
    """Uzun sac: ortadan ayrilan tek parca ortu (kivrimlari tutam tutam) + ustunde 'count' daginik ince tutam. Teller dokudan gelir."""
    C = L["skull"]; neck = L["neck_01"].z; vs, fs = [], []; cols, rows, drop = 20, 9, 7; off = rnd.uniform(0, 50)
    def scalp(d, lift):
        hit, _, _, _ = skull.ray_cast(C + d * .4, -d); return (hit if hit else C + d * .1) + d * lift
    def strand(side, u, extra=0.):
        """Ayrim cizgisinden asagi tek hat; u=0 yuz kenari, 1 ense ortasi."""
        out = []; clump = mnoise.noise(Vector((u * 6.5 + off, side * 7, 0))); end = neck + .012 + .055 * abs(mnoise.noise(Vector((u * 13 + off, side * 3, 5)))) + .030 * (1 - u) ** 2 + rnd.uniform(-.012, .012)
        for i in range(rows):
            th = math.radians(4 + 88 * i / (rows - 1)); e = math.radians(float(np.interp(math.degrees(th), [0, 38, 60, 92], [2, 6, 48, 84]))); ph = e + (math.pi - e) * u
            d = Vector((side * math.sin(ph) * math.sin(th), -math.cos(ph) * math.sin(th), math.cos(th))); k = i / (rows - 1); lift = .004 + min(1, u * 7 + .15) * (.007 + k * (.004 + .015 * clump)); out.append(scalp(d, lift + extra))
        pt = out[-1].copy(); st = max(.008, (pt.z - end) / drop)
        for i in range(drop):
            w = i / drop; pt = pt + Vector((-(pt.x - C.x) * .055 + .0035 * math.sin(i * 1.3 + clump * 9), -(pt.y - C.y - .01) * .035, -st)); hit, hn, _, _ = skull.find_nearest(pt)
            if (pt - hit).dot(hn) < .010: pt = hit + hn * .010
            out.append(pt.copy())
        return out
    S = [strand(-1, u / cols) for u in range(cols)] + [strand(1, 1 - u / cols) for u in range(cols + 1)]; R = rows + drop
    for q in S: vs += q
    cen = [Vector((C.x, C.y + .01, q.z)) for q in vs]; n0 = len(vs); vs += [q + (c_ - q).normalized() * .004 for q, c_ in zip(vs, cen)]
    for a in range(len(S) - 1):
        for i in range(R - 1):
            q = (a * R + i, a * R + i + 1, (a + 1) * R + i + 1, (a + 1) * R + i); f = [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
            if (vs[q[1]] - vs[q[0]]).cross(vs[q[2]] - vs[q[0]]).dot(vs[q[0]] - cen[q[0]]) < 0: f = [t[::-1] for t in f]
            fs += f
            if i >= rows - 4: fs += [tuple(n0 + v for v in t[::-1]) for t in f]      # ic yuz (alttan ve onden gorunen kisim)
    for _ in range(count):
        side = rnd.choice((-1, 1)); q = strand(side, rnd.choice((rnd.uniform(0, .12), rnd.uniform(0, 1))), rnd.uniform(.001, .005))[rnd.randint(2, 5):]; w0 = rnd.uniform(.0035, .007); b = len(vs); N = len(q); jit = Vector((rnd.uniform(-.022, .022), rnd.uniform(-.022, .022), rnd.uniform(-.03, .0)))
        for i, pt in enumerate(q):
            k = i / (N - 1); t = (q[min(i + 1, N - 1)] - q[max(i - 1, 0)]).normalized(); m = (pt - Vector((C.x, C.y + .01, min(pt.z, C.z)))).normalized(); sd = t.cross(m).normalized(); pt = pt + jit * k * k; w = w0 * (1 - .8 * k)
            vs += [pt - sd * w, pt + m * .0022, pt + sd * w] if i < N - 1 else [pt]
        for i in range(N - 1):
            for j in range(3):
                x, y = b + i * 3 + j, b + i * 3 + (j + 1) % 3; fs += [(x, y, len(vs) - 1)] if i == N - 2 else [(x, y, y + 3), (x, y + 3, x + 3)]
    return vs, fs


def hair_geo(body, L, style, seed):
    """Alfasiz sac: kafa derisinden kabuk + sivrilen tutamlar, hepsi head kemigine %100."""
    rnd = random.Random(seed); C = L["skull"]; _, thick, nl, ln = HAIR[style]; cover = lambda p: hair_cover(p, L, style)
    skull = BVHTree.FromPolygons([v.co for v in body.data.vertices], [p.vertices[:] for p in body.data.polygons])
    bm = bmesh.new(); bm.from_mesh(body.data)
    dead = [f for f in bm.faces if cover(f.calc_center_median())[0] <= 0 or (f.calc_center_median() - C).length > .17]
    bmesh.ops.delete(bm, geom=dead, context="FACES"); bm.normal_update(); caps = [(f.calc_center_median().copy(), f.normal.copy()) for f in bm.faces]
    for v in bm.verts:
        c, d = cover(v.co); k = min(1, max(0, c / .22)) * (0 if v.is_boundary else 1)
        v.co += (v.normal * .5 + d * .5) * (-.0015 + k * thick * (.75 + .7 * mnoise.noise(v.co * 55)))
    me = bpy.data.meshes.new("hair"); bm.to_mesh(me); bm.free(); cap = bpy.data.objects.new("hair", me); bpy.context.scene.collection.objects.link(cap)
    if tris(cap) > 420: apply(cap, "DECIMATE", ratio=420 / tris(cap))
    apply(cap, "TRIANGULATE"); vs, fs = [], []
    if style == "long": vs, fs = long_locks(caps, skull, L, rnd, nl); nl = 0
    for _ in range(nl):
        p, n = rnd.choice(caps); d = (p - C).normalized(); fl = Vector((d.x * .55, .35 if d.y > -.2 else -.10, -1)); fl -= n * fl.dot(n)
        if fl.length < .15: fl = Vector((rnd.uniform(-1, 1), rnd.uniform(-.3, 1), 0))
        dr = (fl.normalized() + Vector([rnd.uniform(-.5, .5) for _ in range(3)])).normalized(); big = style == "long"
        length = ln * rnd.uniform(.55, 1.15) * (.55 if big and d.y < -.45 else 1); w = (.0125 if big else .0085) * rnd.uniform(.7, 1.3); seg = 4 if big else 2; pt = p + n * thick * .5; base = len(vs)
        for i in range(seg):
            sd = dr.cross(n).normalized(); k = 1 - .75 * i / seg; vs += [pt + sd * math.cos(a) * w * k + n * math.sin(a) * w * .5 * k for a in (0, 2.09, 4.19)]
            pt = pt + dr * length / seg; dr = (dr + Vector((0, 0, -.55)) + n * -.02).normalized(); o = pt - C; o.z = max(o.z, -.02) * .8; hit, hn, _, _ = skull.find_nearest(pt)
            if not big and hit: pt = hit + hn * thick * (1.15 - .75 * i); dr = (dr - hn * dr.dot(hn)).normalized()      # deriye yatik tutam
            if big and o.length < .098: pt += o.normalized() * (.098 - o.length)                       # kafanin icine girmesin
        vs.append(pt)
        for i in range(seg):
            for j in range(3):
                a, b = base + i * 3 + j, base + i * 3 + (j + 1) % 3
                fs += [(a, b, len(vs) - 1)] if i == seg - 1 else [(a, b, b + 3), (a, b + 3, a + 3)]
    lm = bpy.data.meshes.new("locks"); lm.from_pydata(vs, [], fs); lk = bpy.data.objects.new("locks", lm); bpy.context.scene.collection.objects.link(lk)
    if style != "long": b2 = bmesh.new(); b2.from_mesh(lm); bmesh.ops.recalc_face_normals(b2, faces=b2.faces); b2.to_mesh(lm); b2.free()   # ortunun yonleri zaten dogru
    for o in (cap, lk):
        o.vertex_groups.clear(); o.vertex_groups.new(name="head").add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        for p in o.data.polygons: p.use_smooth = True
        o.data.materials.clear(); o.data.materials.append(bpy.data.materials.get("HD_ZHair") or bpy.data.materials.new("HD_ZHair"))
    return [cap, lk]


# ================================================================ parca hazirligi
KINDS = (("Multicam_Cloth", "camo"), ("CombatShirt", "shirt"), ("HelmetCover", "helmet"), ("Molle", "molle"), ("Binding", "nylon"), ("RangerGreen", "nylon"), ("Coyote_Nylon", "nylon"),
         ("Polymer", "polymer"), ("LensGlass", "glass"), ("Rubber", "rubber"), ("Steel", "metal"), ("KneePad", "kneepad"), ("Patch", "patch"), ("Knuckle", "knuckle"), ("Gloves", "glove"),
         ("Boots", "boots"), ("Balaclava", "knit"), ("ZHair", "hair"))


def prepare(rig, key, X, dg):
    zombie = key in Z; cfg = Z.get(key); seed = sum(map(ord, key)) % 97; coll = bpy.context.scene.collection
    kids = lambda: [c for c in rig.children if c.type == "MESH" and not c.hide_render and not any(k in c.name.split(".")[-1] for k in X["SKIP"])]
    body = next(c for c in kids() if c.name.endswith("_Body")); suit = next(c for c in kids() if "suit" in c.name); L = landmarks(rig, body)
    s = X["baked_copy"](suit, coll, dg); apply(s, "SUBSURF", levels=1)
    if zombie:
        displace_cloth(s, rig, L, .0085, seed); tear_hems(s, L, seed, .046)
        bm = bmesh.new(); bm.from_mesh(s.data); kd = tree([v.co.copy() for v in bm.verts if v.is_boundary]); bm.free(); unhide_skin(body, kd, .075)
    else:
        displace_cloth(s, rig, L, .013, seed, torso=.25, blouse=.016)
        G = module("build_operator_gear.py", ('result = {"geared": main()}', "")); V2 = module("operator_gear_v2.py", ("import math", "import math"))
        V2["build"](rig, key, G, [body, s]); bpy.context.view_layer.update()
    ch = kids(); b = X["baked_copy"](body, coll, dg); parts = []; find_mouth(b, L)
    if key == "HeavyGunner":                                                                   # yesil tasiyici, cepler taba
        for c in ch:
            for i, q in enumerate(c.data.materials):
                if q and q.name == "HD_Coyote_Molle" and c.name.endswith(("PlateCarrier", "Cummerbund", "Straps")): c.data.materials[i] = bpy.data.materials["HD_RangerGreen_Molle"]
    for c in ch:
        for md in c.modifiers:
            if c.name.endswith("Straps") and md.type == "SOLIDIFY": md.thickness = .011
    if zombie:
        tuck_skin(b, s, kd); sculpt_zombie(b, L, cfg, seed)
        if cfg["hair"] != "none": parts += [(h, "hair") for h in hair_geo(b, L, cfg["hair"], seed)]
    pr = []
    for v, ws in zip(b.data.vertices, vweights(b)):
        h = sum(w for n, w in ws if n == "head"); f = sum(w for n, w in ws if n.startswith(("index", "middle", "ring", "pinky", "thumb"))); pr.append(min(1, h * (.85 if v.co.y < L["skull"].y + .01 else .35) + f * .30))
    lowpoly(b, 11900 - 4300 - 950 - 172 - sum(tris(h) for h, _ in parts) if zombie else 6200, pr); (lowpoly(s, 4300) if zombie else None); parts += [(b, "skin"), (s, "zcloth")]
    for c in ch:
        if c in (body, suit): continue
        o = X["baked_copy"](c, coll, dg); k = "eye" if "low-poly" in c.name else "zshoe" if "shoes" in c.name else "gear"
        if k == "zshoe": lowpoly(o, 950 if zombie else 1500)
        elif "Balaclava" in c.name: lowpoly(o, 1000)
        else: apply(o, "TRIANGULATE"); outward(o)
        parts.append((o, k))
    print("HD parts", {o.name.replace("OP_" + key, "").replace("_bake", ""): tris(o) for o, _ in parts}, flush=True); cache = {}
    if not zombie:                                                                             # kalan butce giysiye (yuvarlak siluet)
        lowpoly(s, 29400 - sum(tris(o) for o, _ in parts if o != s))
    for o, k in parts:
        if not o.data.uv_layers: o.data.uv_layers.new(name="UVMap")
        o.data.uv_layers[0].name = "UVMap"
        for u in [u.name for u in o.data.uv_layers][1:]: o.data.uv_layers.remove(o.data.uv_layers[u])
        o.data.attributes.new("hd_org", "FLOAT", "FACE").data.foreach_set("value", [0. if k in ("gear", "hair") else 1.] * len(o.data.polygons))
        for i, src in enumerate(list(o.data.materials)):
            nm = src.name if src else "none"
            if nm not in cache:
                cache[nm] = src.copy() if src else bpy.data.materials.new("none"); cache[nm]["k"] = next((q for t_, q in KINDS if t_ in nm), k if k != "gear" else "nylon"); cache[nm]["src"] = nm
            o.data.materials[i] = cache[nm]
    obs = [o for o, _ in parts]
    with bpy.context.temp_override(active_object=b, selected_editable_objects=obs, selected_objects=obs): bpy.ops.object.join()
    used = {p.material_index for p in b.data.polygons}
    for i in reversed(range(len(b.data.materials))):
        if i not in used: b.data.materials.pop(index=i)
    return b, L, seed


def finish_mesh(ob, rig, L, key):
    only(ob)
    for g in [g for g in ob.vertex_groups if g.name not in rig.data.bones]: ob.vertex_groups.remove(g)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4); bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    B, W, me = fold_basis(rig), vweights(ob), ob.data; fc, fa, sl, hr = [], [], [], []; hs = Z.get(key, {}).get("hair", "none")
    up = {s: (rig.data.bones["upperarm_" + s].head_local, rig.data.bones["upperarm_" + s].tail_local) for s in "lr"}
    for v, ws in zip(me.vertices, W):
        hr.append(hair_cover(v.co, L, hs)[0] if hs != "none" and (v.co - L["skull"]).length < .17 else -1.); fc += fold_coord(v.co, ws, B)[:]; fa.append(fold_amp(v.co, L)); s = "l" if v.co.x > 0 else "r"; a, c = up[s]; ax = (c - a).normalized(); t = (v.co - a).dot(ax) / (c - a).length
        o = Vector((1 if s == "l" else -1, .25, .75)); o = (o - ax * o.dot(ax)).normalized(); r = v.co - a; r = r - ax * r.dot(ax)
        sl.append(min((.20 - r.normalized().dot(o)) * 1.0, (t - .02) * 3, (.90 - t) * 3) if abs(v.co.x) > abs(a.x) * .75 else -.5)
    for n, ty, f, d in (("hd_fc", "FLOAT_VECTOR", "vector", fc), ("hd_fa", "FLOAT", "value", fa), ("hd_sl", "FLOAT", "value", sl), ("hd_hr", "FLOAT", "value", hr)): me.attributes.new(n, ty, "POINT").data.foreach_set(f, d)


# ================================================================ UV
def make_uv(ob, L):
    """Giysi/deri kendi UV'sini korur, ekipman smart project; ada yogunlugu esitlenir, yuz x1.9."""
    me = ob.data; nl = len(me.loops); F = len(me.polygons); src = np.zeros(nl * 2, "f"); me.uv_layers["UVMap"].data.foreach_get("uv", src); src = src.reshape(-1, 2)
    me.uv_layers.active = me.uv_layers.new(name="BakeUV"); me.uv_layers["UVMap"].active_render = True; org = np.zeros(F, "f"); me.attributes["hd_org"].data.foreach_get("value", org)
    only(ob); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_mode(type="FACE"); bpy.ops.mesh.select_all(action="DESELECT"); bpy.ops.object.mode_set(mode="OBJECT")
    me.polygons.foreach_set("select", org < .5); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=.002); bpy.ops.object.mode_set(mode="OBJECT")
    uv = me.uv_layers["BakeUV"]; co = np.zeros(nl * 2, "f"); uv.data.foreach_get("uv", co); co = co.reshape(-1, 2); lp = np.repeat(org > .5, 3); co[lp] = src[lp]
    par = list(range(F))
    def find(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    lv = np.zeros(nl, "i"); me.loops.foreach_get("vertex_index", lv); keys = [(int(v), round(float(c[0]), 5), round(float(c[1]), 5)) for v, c in zip(lv, co)]; edge = {}
    for f in range(F):
        for j in range(3):
            k = tuple(sorted((keys[f * 3 + j], keys[f * 3 + (j + 1) % 3])))
            if k in edge: par[find(f)] = find(edge[k])
            else: edge[k] = f
    isl = np.array([find(f) for f in range(F)]); vc = np.zeros(len(me.vertices) * 3, "f"); me.vertices.foreach_get("co", vc); P = vc.reshape(-1, 3)[lv].reshape(F, 3, 3); T = co.reshape(F, 3, 2)
    a3 = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1); e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; a2 = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    names = [mt["k"] for mt in me.materials]; kinds = np.array([names[p.material_index] for p in me.polygons]); w = np.ones(F)
    w[(kinds == "skin") & (P.mean(1)[:, 2] > L["neck_01"].z)] = 1.9; w[kinds == "eye"] = 1.6; w[np.isin(kinds, ["boots", "zshoe", "hair"])] = .8; w[np.isin(kinds, ["polymer", "rubber", "metal", "nylon"])] = .8; w[kinds == "patch"] = 1.3
    for i in np.unique(isl):
        s = isl == i; q = P[s].reshape(-1, 3)
        if kinds[s][0] == 'skin' and np.ptp(q, 0).max() < .10 and np.linalg.norm(q.mean(0) - np.array(L['mouth']) - (0, .035, 0)) < .045: w[s] = .4          # agiz ici
        k = math.sqrt(a3[s].sum() / max(a2[s].sum(), 1e-9)) * np.average(w[s], weights=a3[s] + 1e-9); T[s] = (T[s] - T[s].reshape(-1, 2).mean(0)) * min(k, 1e4)
    uv.data.foreach_set("uv", T.reshape(-1).astype("f")); me.uv_layers.active = uv
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=.0022, shape_method="CONCAVE"); bpy.ops.object.mode_set(mode="OBJECT"); return len(np.unique(isl))


# ================================================================ yuzeyler
def base_source(mt):
    imgs = []
    def walk(t):
        for n in t.nodes:
            if n.type == "TEX_IMAGE" and n.image: imgs.append(n.image)
            if n.type == "GROUP" and n.node_tree: walk(n.node_tree)
    walk(mt.node_tree); dif = next((i for i in imgs if "diff" in i.name.lower() or "eye" in i.name.lower()), None); nrm = None
    if dif:
        p = bpy.path.abspath(dif.filepath); q = p.replace("_diffuse", "_normal")
        if q != p and os.path.exists(q): nrm = bpy.data.images.load(q, check_existing=True)
    b = next((n for n in mt.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None); col = (.2, .2, .2)
    if b: i = b.inputs["Base Color"]; col = i.links[0].from_socket if i.is_linked else tuple(i.default_value[:3])
    return col, dif, nrm


def camouflage(P, seed):
    """Ozgun kuru orman deseni: taba zemin, 8-15 cm zeytin/kahve lekeler, koyu dallar, acik benekler (RTS'de okunur)."""
    q = vm("ADD", st(P, 1, 1, .72), vm("SCALE", nvec(P, 24), scale=.020)); n = lambda f, s, d=3, r=.5: noise(q, f, d, r, seed + s)
    c = mix((.205, .155, .092), (.145, .117, .066), sm(n(6, 1), .42, .58)); c = mix(c, (.078, .088, .042), sm(n(8.5, 2), .555, .590)); c = mix(c, (.122, .070, .036), sm(n(10.5, 3), .600, .630))
    c = mix(c, (.034, .024, .015), sm(noise(st(q, .8, .8, 1.5), 15, 4, .55, seed + 4, .8), .675, .695)); return mix(c, (.345, .285, .190), sm(n(27, 5, 2), .715, .735))


def surface(mt, L, key, seed):
    """Malzemeyi yeniden kurar; bake icin soketleri dondurur."""
    global nt
    nt = mt.node_tree; k = mt["k"]; nm_ = mt["src"]; col, dif, nrm = base_source(mt); zb = Z.get(key)
    P = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]; G = nt.nodes.new("ShaderNodeNewGeometry"); N = G.outputs["Normal"]; x, y, z = sep(P); nx, ny, nz = sep(N)
    low, mid, hi = noise(P, 3.5, 5, seed=seed), noise(P, 15, 5, seed=seed + 1), noise(P, 70, 4, seed=seed + 2)
    an = nt.nodes.new("ShaderNodeAmbientOcclusion"); an.samples = 16; an.inputs["Distance"].default_value = .11; ao = V(an.outputs["AO"]) * (.72 if zb else .82) + (.28 if zb else .18); cavity = sm(ao, .75, .25)
    H, rough, metal, skin, nbase, edge, stitch = low * 0, low * 0 + .85, low * 0, low * 0, None, None, None
    if k in ("molle", "nylon", "polymer", "metal", "kneepad", "rubber", "patch", "knuckle", "glass"):
        def bev(r): n = nt.nodes.new("ShaderNodeBevel"); n.samples = 12; n.inputs["Radius"].default_value = r; return n.outputs[0]
        nbase = bev(.0028); edge = sm(dot(nbase, G.outputs["True Normal"]), .985, .80); wide = dot(bev(.0085), G.outputs["True Normal"])
        stitch = sm(wide, .9995, .994) * sm(wide, .955, .975) * sm(m("SINE", (x + y + z) * 1100), -.2, .3)

    def lines(pitch, w):  # eksene dik yuzeyde o eksenin cizgisi kapanir
        return total([sm(ab(fr(a / pitch) - .5) * 2, 1 - w, 1 - w * .35) * sm(ab(n_), .82, .60) for a, n_ in ((x, nx), (y, ny), (z, nz))])

    def folds(k_):
        fa = attr("hd_fa", True); wq = vm("ADD", attr("hd_fc"), vm("SCALE", nvec(P, 9), scale=.016)); r = [m("POWER", sat(1 - ab(noise(wq, f, 2, .48, seed + s) - .5) * 4.2), 1.5) for f, s in ((21, 0), (47, 5))]
        return (r[0] * .0030 + r[1] * .0012) * mn(fa, 1) * k_ + (low - .5) * .003 * k_, r[0] * sat(fa)

    kn = total([ball(P, L["calf_" + s] + Vector((0, -.06, 0)), .13, (1, .8, .8), (mid - .5) * .5) for s in "lr"]); ground = sm(z + (low - .5) * .22, .42, .03)
    dust = sat(kn * .55 + ground * .85 + sm(nz, .55, .95) * .16) * (mid * .7 + .45); dustc = (.105, .080, .055) if zb else (.185, .148, .100); mud = dust * (zb["mud"] if zb else .70)
    if zb:
        wounds = [(L[a] + Vector(o), r) for a, o, r in zb["wounds"]]; tears = [(L[a] + Vector(o), r) for a, o, r in zb["tears"]]
        wound = total([ball(P, c, r * 1.02, warp=(noise(P, 55, 4, .6, seed) - .5) * .9, soft=.28) for c, r in wounds]); core = total([ball(P, c, r * .62, warp=(noise(P, 70, 4, .6, seed + 1) - .5) * .8) for c, r in wounds])
        halo = total([ball(P, c - Vector((0, 0, r * .6)), r * 2.2, (1, 1, .62), (noise(st(P, 1, 1, .22), 34, 5, .6, seed) - .5) * 1.6, .6) for c, r in wounds])
        hands = total([ball(P, L["hand_" + s] + (L["middle_03_" + s] - L["hand_" + s]) * .75, .15, warp=(low - .5) * .6, soft=.8) for s in "lr"]) * zb["hands"]
        mth = ball(P, L["mouth"] + Vector((0, -.012, -.022)), .060, (1.05, .8, .85), (mid - .5) * .6, .75); bib = ball(P, L["spine_03"] + Vector((.02, -.16, .05)), .24, (1.35, .8, .72), (low - .5) * .8, .9) * zb["bib"]

    def blood(c, rg, ht, amount):
        """Kurumus koyu kenar + yas parlak ic + sicrama."""
        a = sat(amount); t = a + (mid - .5) * .55 + (noise(st(P, 1, 1, .16), 42, 4, .6, seed + 3) - .5) * .6 - .42; dry = sm(t, -.02, .10) * sm(a, .02, .12); wet = sm(t, .16, .34)
        c = mix(c, mix((.034, .009, .005), (.060, .0045, .0035), wet), dry * .94); c = mix(c, (.042, .007, .005), sm(voro(P, 85), .20, .13) * sm(a, .04, .3) * sm(hi, .45, .6) * .85)
        return c, rg * (1 - dry) + dry * (.70 - wet * .24 + (hi - .5) * .25), ht + wet * .0005

    if k in ("camo", "shirt", "helmet", "knit", "zcloth"):
        plain = (.170, .145, .110)
        if k == "zcloth":
            col = image(dif); up = sm(z, L["pelvis"].z - .005, L["pelvis"].z + .02); lu = lum(col)
            if key == "Fat": up = sm(sep(uvmap())[1], .565, .575); col = mix(col, (.62, .62, .60), up)      # tisortte logo yok
            c1 = mix(hsv(col, zb["sat"]), zb["tint"], 1., "MULTIPLY"); c2 = mix(hsv(col, .55), zb["pants"], 1., "MULTIPLY"); col = c1 if key == "Brute" else mix(c2, c1, up)
            col = mul(col, mn(1, zb["vmax"] / mx(lum(col), .001)) * .9); H = H + (lu - .5) * .0007  # beyaz kumas projektorde parlamasin
        elif k in ("camo", "helmet"): col = camouflage(P, seed)
        elif k == "shirt": col = mul(plain, .85 + mid * .3)
        if k == "camo":  # ust kolun ic/on yuzu duz kumas, dikisle ayrilir
            sl = attr("hd_sl", True); col = mix(col, mul(plain, .85 + mid * .3), sm(sl, -.012, .012)); H = H - sm(ab(sl), .035, .010) * .0008; col = mul(col, 1 - sm(ab(sl), .040, .012) * .35)
        if nrm and k in ("zcloth", "camo", "shirt"):
            n = nt.nodes.new("ShaderNodeNormalMap"); n.uv_map = "UVMap"; n.inputs["Strength"].default_value = {"zcloth": 1.35, "camo": 2.3, "shirt": .9}[k]; put(image(nrm, True), n.inputs["Color"]); nbase = n.outputs[0]
        f, r1 = folds({"zcloth": .9, "camo": 2.0, "shirt": 1.2}.get(k, .22)); H = H + f
        if k in ("camo", "helmet"): H = H + lines(.0075, .30) * .00022
        elif k == "knit": H = H + m("SINE", z * 1900) * m("SINE", (x + y) * 1900) * .00035; col = (.036, .034, .030)
        else: H = H + (noise(st(P, 1, 1, .25), 420, 2, seed=1) - .5) * .00045
        col = mul(col, .80 + r1 * .34 + (mid - .5) * .22); rough = .93 - r1 * .05 + (hi - .5) * .06
        if k == "helmet":  # kilif dikisleri + surtunme
            seam = mx(sm(ab(ab(x) - .045), .0035, .001), sm(ab(y - L["skull"].y - .02), .0035, .001)); scf = sm(mid * hi, .42, .52); H = H - seam * .0009; col = mix(mul(col, 1 - seam * .45), (.20, .17, .12), scf * .5); rough = rough - scf * .12
        else:
            sweat = total([ball(P, L["upperarm_" + s] + Vector((0, 0, -.10)), .12, (1, 1, .8), (low - .5) * .7, .7) for s in "lr"] + [ball(P, L["neck_01"] + Vector((0, -.05, -.05)), .13, warp=(low - .5) * .7, soft=.7), ball(P, L["spine_01"] + Vector((0, .13, .02)), .14, warp=(low - .5) * .7, soft=.7)])
            col = mul(col, 1 - sweat * .32); rough = rough - sweat * .16; col = mix(col, (.085, .070, .048), sm(low * .6 + mid * .4, .44, .68) * (.58 if zb else .38))
        if zb:
            tw = (noise(P, 38, 4, .62, seed + 9) - .5) * 1.5; T = total([ball(P, c, r, (1.25, .55, .8), tw, .16) for c, r in tears]); rim = total([ball(P, c, r * 1.22, (1.25, .55, .8), tw, .30) for c, r in tears])
            T = sat(T - sm(noise(st(P, 1, 1, .12), 330, 2, seed=2), .60, .72) * sm(rim, 1, .97) * .5); col = mix(col, hsv(col, .5, 1.55), sat(rim - T) * .75)
            fl = mix(tuple(c * .30 for c in zb["skin"]), (.075, .008, .006), sat(sm(mid, .28, .52) + core)); col = mix(col, mix(fl, (.030, .004, .003), core * .7), T); H = H + sat(rim - T) * .0012 - T * .0030 + T * (hi - .5) * .0012
            rough = rough * (1 - T) + T * (.40 + hi * .2); skin = T * .8; col, rough, H = blood(col, rough, H, total([hands, mth, bib, halo * .95, sm(low, .70, .86) * .55]))
        else: col = mix(col, (.075, .060, .042), cavity * .35)
        col = mix(col, dustc, sat(mud) * .80); rough = mx(rough, mud * .9)
    elif k == "skin":
        img = image(dif); li = lum(img); wr = noise(st(P, 1, 1, 2.4), 95, 4, .6, seed); H = H + (voro(P, 620) - .4) * .00022 + (wr - .5) * .0011 + (noise(P, 260, 3, seed=4) - .5) * .0005; br = []
        eyes = total([ball(P, L["eye_" + s] + Vector((0, -.006, -.003)), .026, (.85, .8, 1.15), (mid - .5) * .3, .85) for s in "lr"])
        for s, e in ((1, L["eye_l"]), (-1, L["eye_r"])):
            d = sep(vm("SUBTRACT", P, e + Vector((s * .003, 0, .0235)))); br.append(sm(ab(d[2] + d[0] * d[0] * 7.0), .0062, .0025) * sm(ab(d[0]), .026, .018) * sm(d[1], .03, .015))
        brow = mx(*br) * sm(noise(st(P, .45, 1, 1.2), 330, 2, seed=8), .05, .40); beard = ball(P, L["mouth"] + Vector((0, .035, -.025)), .082, (1, .75, 1.05), (mid - .5) * .4, .6) * sm(hi, .25, .7)
        if zb:
            col = mix(mul(tuple(c * .50 for c in zb["skin"]), .55 + li * (.9 if key in ("Walker", "Female", "Fat") else 2.6)), hsv(img, .35, .34), .25); mot = sm(noise(P, 11, 6, .6, seed + 2), .42, .72); col = shade(col, (.62, .60, .48), mot * .9); col = shade(col, (.50, .55, .40), sm(noise(P, 5, 4, .6, seed + 11), .5, .75) * .7)
            col = shade(col, (.58, .38, .46), sat(sm(noise(P, 7, 5, .6, seed + 6), .55, .80) * .7 + total([ball(P, L["hand_" + s], .24, warp=(low - .5) * .8, soft=.9) for s in "lr"]) * .55) * .8)
            vein = sm(voro(vm("ADD", P, vm("SCALE", nvec(P, 16), scale=.045)), 24, True), .034, .006) * sm(noise(P, 8, 3, seed=seed + 7), .50, .72); col = shade(col, (.42, .44, .55), vein * .65); H = H + vein * .0004
            col = shade(col, (.16, .10, .11), sat(eyes * 1.3) * .95); col = mix(col, (.10, .035, .035), ball(P, L["mouth"] + Vector((0, -.006, 0)), .026, (.95, .5, 2.3), (hi - .5) * .3) * .7)
            col = shade(col, (.55, .47, .47), total([ball(P, L["mouth"] + Vector((s * .046, .022, .028)), .030, warp=(mid - .5) * .3, soft=.9) for s in (1, -1)]) * .8)
            if key != "Fat": rz = m("SINE", (z + ab(x) * .55) * 235); rib = ball(P, L["spine_02"] + Vector((0, -.05, .03)), .20, (.95, .6, 1)) * sm(ab(x), .03, .07); H = H + rz * rib * .0015; col = mul(col, 1 - sm(rz, .1, -.9) * rib * .10)
            col = mix(col, zb["hcol"], sat(brow * .75 + (beard * .55 if key != "Female" and key != "Runner" else 0)))
            col = mix(col, mul(zb["hcol"], .8 + hi * .8), sm(attr("hd_hr", True) + (hi - .5) * .10, -.05, .09) * .92)
            crust = wound * (1 - wound) * 4; fl = mix((.095, .009, .007), (.19, .034, .022), noise(st(P, 1, 1, .3), 160, 3, seed=5)); col = mix(mix(col, (.045, .010, .008), crust * .8), mix(fl, (.028, .004, .003), core * .8), wound)
            H = H - wound * .0022 - core * .003 + crust * .0014 + wound * (hi - .5) * .0026; rough = (.60 - mot * .06 + (hi - .5) * .12) * (1 - wound) + wound * (.34 + hi * .15)
            col, rough, H = blood(col, rough, H, total([hands, mth, halo * .8, bib * .75]) * (1 - wound * .9)); col = mix(col, (.06, .045, .035), sat(cavity * .5 + sm(low * mid, .34, .5) * .45))
        else:
            col = shade(hsv(img, .92, .56), (.70, .60, .58), eyes * .5); hairy = sm(z + (mid - .5) * .02, L["eyes"].z - .004, L["eyes"].z + .022) * sm(y, L["skull"].y - .050, L["skull"].y - .036) * sm(hi, .15, .5)
            col = mix(col, (.075, .055, .042), sat(beard * (.75 if key == "Engineer" else .42))); col = mix(col, (.045, .031, .022), sat(brow * .9 + hairy * .85))
            dirt = sm(noise(P, 17, 5, .6, seed + 4), .50, .74); col = mix(col, (.115, .088, .062), dirt * .55); rough = .56 - sm(noise(st(P, 1, 1, .3), 26, 3, seed=6), .45, .7) * .20 + dirt * .22
        skin = low * 0 + 1
        if key == "HeavyGunner": col = mul((.036, .034, .030), .8 + mid * .4); H = m("SINE", z * 1900) * m("SINE", (x + y) * 1900) * .00035; rough = low * 0 + .94; skin = low * 0   # yuz/boyun tamamen kar maskesi
    elif k == "eye":
        col = image(dif); col = mix(mix(col, (.17, .165, .12), .80), (.20, .03, .02), sm(mid, .62, .8) * .5) if zb else hsv(col, .55, .5); rough = low * 0 + .10
    elif k == "hair":
        s = noise(st(P, 1, 1, .10), 230, 3, .6, seed); H = H + (s - .5) * .0030; rough = .74 - s * .20; col = mix(mix(mul(zb["hcol"], .45 + s * 1.5), (.05, .008, .006), sm(low, .55, .7) * .7), (.10, .085, .065), sm(mid, .62, .8) * .35)
    elif k in ("boots", "zshoe"):
        li = lum(image(dif)) if dif else mid; col = mul((.215, .150, .088), .62 + li * .8) if k == "boots" else mix(hsv(image(dif), .35), (.42, .36, .30), 1., "MULTIPLY"); col = mul(col, .75 + (mid - .5) * .4)
        H = H + (li - .4) * .0022 + (hi - .5) * .0005 + m("SINE", y * 520 + (mid - .5) * 5) * total([ball(P, L["ball_" + s] + Vector((0, .01, .05)), .05, (.6, 1, 1), None, .8) for s in "lr"]) * .0012
        col = mix(col, (.26, .205, .14), sm(hi * mid, .36, .48) * sm(z, .16, .03) * .5); rough = (.88 if k == "boots" else .66) + (hi - .5) * .15 - li * .08
        if k == "boots": sole = sm(z, .030, .024); col = mix(col, (.045, .038, .030), sole); H = H + sm(ab(fr(y / .016) - .5), .2, .1) * sole * .002
        if zb: col, rough, H = blood(col, rough, H, sm(low, .55, .8) * .6)
        col = mix(col, dustc, sat(mud) * .80); rough = mx(rough, sat(mud) * .92)
    elif k in ("glove", "knuckle"):
        gr = voro(P, 330); col = mul((.060, .052, .040) if k == "glove" else (.045, .043, .040), .8 + mid * .5); H = H + (noise(attr("hd_fc"), 60, 3, seed=3) - .5) * .0016; rough = .62 + (hi - .5) * .25; col = mix(col, (.17, .14, .095), sm(mid, .5, .75) * .55)
        if k == "glove": H = H + (gr - .4) * .0004
        else: rough = rough - .14; col = mix(col, (.12, .12, .115), edge * .7)
    elif k == "molle":
        col = (.165, .118, .064) if "Coyote" in nm_ else (.054, .062, .036)
        v_ = fr((z + (low - .5) * .004) / .038); band = sm(v_, .10, .17) * sm(v_, .80, .73) * sm(ab(nz), .75, .5); tk = sm(ab(fr((ab(nx) * y + ab(ny) * x) / .038) - .5), .44, .475) * band
        H = H + band * .0017 - tk * .0013 + (noise(st(P, .3, .3, 1), 520, 2, seed=1) - .5) * .0004 + stitch * .0008 + (low - .5) * .004
        col = mul(col, .66 + band * .44 + (mid - .5) * .35 - tk * .22); col = mix(col, hsv(col, .7, 1.9), sat(edge * sm(mid, .30, .6) * .75 + stitch * .30)); rough = .84 - band * .05 + (hi - .5) * .08
    elif k in ("nylon", "patch"):
        col = (.165, .118, .064) if "Coyote" in nm_ else (.054, .062, .036) if "Ranger" in nm_ else (.040, .038, .030) if "Binding" in nm_ else col
        if "Unit" in nm_: ch = sm(ab(fr((z - ab(ab(x) - .045) * .9) / .017) - .5), .20, .16); col = mix((.17, .135, .085), (.050, .045, .034), ch); H = H + ch * .0006      # uydurma sevron arma
        H = H + lines(.0036, .5) * .00035 + stitch * .0008 + (low - .5) * .003 + (noise(st(P, 1, 1, 1.8), 30, 3, seed=2) - .5) * .0040; col = mul(col, .86 + (mid - .5) * .45)
        col = mix(col, hsv(col, .8, 1.8), sat(edge * sm(mid, .35, .6) * .6 + stitch * .35)); rough = .86 + (hi - .5) * .08
        if "acc" in nm_: col = mul(col, .46)
        if k == "patch": col = mix(col, (.05, .045, .04), sm(mid, .55, .8) * .30)
    elif k in ("polymer", "rubber", "kneepad"):
        if k == "kneepad": col = (.150, .106, .058); H = H + sm(ab(fr(z / .021) - .5), .10, .16) * .0010 * sm(ab(x - m("SIGN", x) * L["calf_l"].x), .030, .036)
        elif "FDE" in nm_: col = (.175, .130, .078)
        scr = sm(noise(st(P, 1, 1, .06), 150, 2, seed=2), .70, .76) + sm(noise(st(P, .07, 1, 1), 170, 2, seed=3), .72, .78); wear = sat(edge * sm(mid, .25, .55) + scr * (.9 if k == "kneepad" else .55) * sm(low, .35, .6))
        col = mix(mul(col, .85 + (mid - .5) * .5), {"rubber": (.10, .10, .095), "kneepad": (.24, .185, .12), "polymer": (.20, .195, .18)}[k], wear * .65); H = H + (noise(P, 700, 2, seed=1) - .5) * .00025 - scr * .0004; rough = {"polymer": .48, "rubber": .72, "kneepad": .60}[k] + (hi - .5) * .22 - wear * .12
    elif k == "metal":
        gr = sm(low * .5 + mid * .5, .42, .66); br_ = "Brass" in nm_; col = mix(mix((.50, .30, .10) if br_ else (.36, .35, .33), (.75, .52, .24) if br_ else (.62, .60, .56), edge), (.10, .075, .055), gr * .8); metal = sat(1 - gr * .85); rough = .34 + gr * .4 + (hi - .5) * .15 - edge * .1; H = H + (hi - .5) * .0004
    elif k == "glass":
        smg = sm(mid, .5, .8); col = mix((.016, .022, .024), (.09, .08, .065), smg * .4); rough = .08 + smg * .30
    if k in ("molle", "nylon", "patch", "polymer", "rubber", "kneepad", "metal", "glove", "knuckle"): d = sat(cavity * .22 + dust * .70) * (.40 if k in ('polymer', 'metal', 'rubber') else .60); col = mix(col, dustc, d); rough = mx(rough, d * .95); metal = metal * (1 - d)

    b = nt.nodes.new("ShaderNodeBsdfPrincipled"); bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 1; bp.inputs["Distance"].default_value = 1; put(H, bp.inputs["Height"])
    if nbase is not None: put(nbase, bp.inputs["Normal"])
    nt.links.new(bp.outputs[0], b.inputs["Normal"]); cc = nt.nodes.new("ShaderNodeCombineColor"); put(ao, cc.inputs[0]); put(sat(1 - rough), cc.inputs[1]); put(sat(skin), cc.inputs[2])
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) or nt.nodes.new("ShaderNodeOutputMaterial")
    for l in list(out.inputs[2].links): nt.links.remove(l)
    return dict(nt=nt, col=col, mask=cc.outputs[0], metal=sat(metal), e=nt.nodes.new("ShaderNodeEmission"), b=b, out=out, t=nt.nodes.new("ShaderNodeTexImage"))


# ================================================================ bake
def bake(ob, S, res, what, samples):
    global nt
    img = bpy.data.images.new("bk_" + what, res, res, alpha=False)
    if what != "col": img.colorspace_settings.name = "Non-Color"
    for s in S:
        nt = s["nt"]
        if what == "normal": nt.links.new(s["b"].outputs[0], s["out"].inputs[0])
        else:
            for l in list(s["e"].inputs[0].links): nt.links.remove(l)
            put(s[what], s["e"].inputs[0]); nt.links.new(s["e"].outputs[0], s["out"].inputs[0])
        s["t"].image = img; nt.nodes.active = s["t"]
    bpy.context.scene.cycles.samples = samples; only(ob)
    bpy.ops.object.bake(type="NORMAL" if what == "normal" else "EMIT", margin=10, use_clear=True, normal_space="TANGENT")
    a = np.zeros(res * res * 4, "f"); img.pixels.foreach_get(a); return img, a.reshape(-1, 4)


def gpu():
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "OPTIX"; p.get_devices()
    for d in p.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"; sc.render.bake.use_selected_to_active = False


def save(img, path): img.filepath_raw = path; img.file_format = "PNG"; img.save()


def main():
    a = sys.argv[sys.argv.index("--") + 1:]; key, out = a[0], a[1]; res = int(a[a.index("--res") + 1]) if "--res" in a else 2048
    X = module("export_operators_unity.py", ('result = {"exported": main()}', "")); rig = load(key); name = ("Zombie_" if key in Z else "Operator_") + key; os.makedirs(os.path.join(out, "Textures"), exist_ok=True)
    ob, L, seed = prepare(rig, key, X, bpy.context.evaluated_depsgraph_get()); ob.name = ob.data.name = "SK_" + name
    finish_mesh(ob, rig, L, key); n = make_uv(ob, L); print("HD", key, "tris", tris(ob), "islands", n, flush=True)
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o != ob]: bpy.data.objects.remove(o, do_unlink=True)  # cakisan kaynaklar AO/bevel'i bozar
    bpy.context.view_layer.update()
    gpu(); S = [surface(mt, L, key, seed) for mt in ob.data.materials]; tp = lambda s: os.path.join(out, "Textures", f"T_{name}_{s}.png")
    save(bake(ob, S, res, "col", 16)[0], tp("BaseColor")); save(bake(ob, S, res, "normal", 24)[0], tp("Normal"))
    me_ = bake(ob, S, res, "metal", 8)[1]; mk = bake(ob, S, res, "mask", 32)[1]; mk[:, 3] = me_[:, 0]
    full = bpy.data.images.new("mask_full", res, res, alpha=True); full.colorspace_settings.name = "Non-Color"; full.alpha_mode = "CHANNEL_PACKED"; full.pixels.foreach_set(mk.reshape(-1)); full.update(); save(full, tp("Mask"))

    me = ob.data; me.materials.clear(); me.materials.append(bpy.data.materials.new("M_" + name)); me.uv_layers.remove(me.uv_layers["UVMap"]); me.uv_layers[0].name = "UVMap"
    for q in ("hd_org", "hd_fc", "hd_fa", "hd_sl", "hd_hr"): me.attributes.remove(me.attributes[q])
    me.polygons.foreach_set("material_index", [0] * len(me.polygons)); me.update(); ob.parent = rig; ob.matrix_parent_inverse = rig.matrix_world.inverted(); ob.modifiers.new("Armature", "ARMATURE").object = rig
    if "--blend" in a: bpy.ops.wm.save_as_mainfile(filepath=a[a.index("--blend") + 1], copy=True)
    rig.rotation_euler.z += math.pi; bpy.context.view_layer.update(); only(rig); ob.select_set(True)  # Unity'de ileri yon +Z
    bpy.ops.export_scene.fbx(filepath=os.path.join(out, f"SK_{name}.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"}, apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                             add_leaf_bones=False, use_armature_deform_only=True, bake_anim=False, mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP")
    print("HD", key, "DONE", flush=True)


if __name__ == "__main__": main()
