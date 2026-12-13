"""HordeDefence - Operator ekipmani ve materyaller (build_operators.py'den sonra calistir).

Modern ozel kuvvet tarzi, ozgun tasarim: multicam desen, plaka tasiyici, high-cut kask + NVG,
kulaklik, eldiven, dizlik, palaska, silahlar. Ekipman vucuda isin (raycast) atilarak oturtulur
ve ilgili kemige baglanir. Dokular: Poly Haven (CC0), ArtSource/Textures/PolyHaven.
"""
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

TEX = r"C:\Users\enisa\HordeDefence\ArtSource\Textures\PolyHaven"

# ============================================================== materyaller
def _img(name):
    p = os.path.join(TEX, name)
    img = bpy.data.images.get(name) or bpy.data.images.load(p, check_existing=True)
    if "_diff" not in name:
        img.colorspace_settings.name = "Non-Color"
    return img


def _new_mat(name):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], nt.nodes["Material Output"].inputs[0])
    return m, nt, bsdf


def _fabric_normal(nt, bsdf, tex, scale, strength, coord="Object"):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs[coord], mp.inputs[0])
    it = nt.nodes.new("ShaderNodeTexImage")
    it.image = _img(f"{tex}_nor_gl_1k.jpg")
    it.projection = "BOX"
    it.projection_blend = 0.3
    nt.links.new(mp.outputs[0], it.inputs[0])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = strength
    nt.links.new(it.outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
    rt = nt.nodes.new("ShaderNodeTexImage")
    rt.image = _img(f"{tex}_rough_1k.jpg")
    rt.projection = "BOX"
    nt.links.new(mp.outputs[0], rt.inputs[0])
    return rt


def _rgb(c):
    return (*c, 1.0)


def mat_multicam(name, scale=1.0, webbing=False, detail_image=None):
    """Prosedurel cok renkli kamuflaj (ozgun desen): kum zemin + yesil/kahve lekeler + koyu dallar."""
    m, nt, bsdf = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    coord = tc.outputs["Object"]

    def layer(sc, detail, thr, soft=0.02, distort=0.4, w=0.0):
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.noise_dimensions = "4D"
        nz.inputs["W"].default_value = w
        nz.inputs["Scale"].default_value = sc * scale
        nz.inputs["Detail"].default_value = detail
        nz.inputs["Distortion"].default_value = distort
        nt.links.new(coord, nz.inputs["Vector"])
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position = thr
        cr.color_ramp.elements[1].position = thr + soft
        nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"])
        return cr.outputs["Color"]

    def mix(a, b, fac):
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        nt.links.new(fac, mx.inputs["Factor"])
        if isinstance(a, tuple):
            mx.inputs["A"].default_value = _rgb(a)
        else:
            nt.links.new(a, mx.inputs["A"])
        mx.inputs["B"].default_value = _rgb(b)
        return mx.outputs["Result"]

    col = mix((0.165, 0.128, 0.078), (0.25, 0.21, 0.135), layer(9.0, 3, 0.52, w=1.0))        # acik kum
    col = mix(col, (0.075, 0.095, 0.04), layer(11.0, 4, 0.57, w=2.0))                      # zeytin yesil
    col = mix(col, (0.12, 0.07, 0.035), layer(13.0, 4, 0.61, w=3.0))                      # kahve
    col = mix(col, (0.23, 0.20, 0.13), layer(15.0, 3, 0.64, w=4.0))                      # bej
    col = mix(col, (0.03, 0.022, 0.015), layer(26.0, 6, 0.69, soft=0.01, distort=1.4, w=5.0))  # koyu dallar

    if webbing:  # MOLLE seritleri (2.5 cm aralik)
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.wave_type = "BANDS"
        wv.bands_direction = "Z"
        wv.inputs["Scale"].default_value = 40.0
        wv.inputs["Distortion"].default_value = 0.0
        nt.links.new(coord, wv.inputs["Vector"])
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position = 0.88
        cr.color_ramp.elements[1].position = 0.92
        nt.links.new(wv.outputs["Fac"], cr.inputs["Fac"])
        dark = nt.nodes.new("ShaderNodeMix")
        dark.data_type = "RGBA"
        dark.blend_type = "MULTIPLY"
        dark.inputs["Factor"].default_value = 0.3
        nt.links.new(col, dark.inputs["A"])
        nt.links.new(cr.outputs["Color"], dark.inputs["B"])
        inv = nt.nodes.new("ShaderNodeInvert")
        nt.links.new(cr.outputs["Color"], inv.inputs["Color"])
        nt.links.new(inv.outputs[0], dark.inputs["B"])
        col = dark.outputs["Result"]

    if detail_image is not None:  # orijinal kiyafet dokusundan kirisik/dikis detayini al
        uv = nt.nodes.new("ShaderNodeTexCoord")
        it = nt.nodes.new("ShaderNodeTexImage")
        it.image = detail_image
        nt.links.new(uv.outputs["UV"], it.inputs[0])
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(it.outputs["Color"], bw.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.15
        mr.inputs["From Max"].default_value = 0.75
        mr.inputs["To Min"].default_value = 0.6
        mr.inputs["To Max"].default_value = 1.05
        nt.links.new(bw.outputs[0], mr.inputs[0])
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        nt.links.new(col, mul.inputs["A"])
        nt.links.new(mr.outputs[0], mul.inputs["B"])
        col = mul.outputs["Result"]

    nt.links.new(col, bsdf.inputs["Base Color"])
    rt = _fabric_normal(nt, bsdf, "denim_fabric_05" if webbing else "cotton_jersey", 9.0 if webbing else 14.0, 0.6)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.72
    mr.inputs["To Max"].default_value = 0.95
    nt.links.new(rt.outputs["Color"], mr.inputs[0])
    nt.links.new(mr.outputs[0], bsdf.inputs["Roughness"])
    return m


def mat_plain(name, color, rough=0.6, metal=0.0, tex=None, tex_scale=10.0, nstrength=0.5, tint_image=None):
    m, nt, bsdf = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = _rgb(color)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if tex:
        _fabric_normal(nt, bsdf, tex, tex_scale, nstrength)
        bsdf.inputs["Roughness"].default_value = rough
    if tint_image is not None:  # orijinal dokunun parlakligini koru, rengi degistir
        tc = nt.nodes.new("ShaderNodeTexCoord")
        it = nt.nodes.new("ShaderNodeTexImage")
        it.image = tint_image
        nt.links.new(tc.outputs["UV"], it.inputs[0])
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(it.outputs["Color"], bw.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 0.35
        mr.inputs["To Max"].default_value = 1.6
        nt.links.new(bw.outputs[0], mr.inputs[0])
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        mul.inputs["A"].default_value = _rgb(color)
        nt.links.new(mr.outputs[0], mul.inputs["B"])
        nt.links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])
    return m


def build_materials():
    M = {}
    M["camo_gear"] = mat_multicam("HD_Multicam_Gear", scale=1.0, webbing=True)
    M["camo_plain"] = mat_multicam("HD_Multicam_Pouch", scale=1.0)
    M["coyote"] = mat_plain("HD_Coyote_Nylon", (0.24, 0.19, 0.12), 0.85, tex="denim_fabric_05", tex_scale=9.0)
    M["ranger"] = mat_plain("HD_RangerGreen", (0.07, 0.08, 0.05), 0.85, tex="denim_fabric_05", tex_scale=9.0)
    M["helmet"] = mat_plain("HD_HelmetPaint", (0.22, 0.18, 0.12), 0.55, tex="metal_plate_02", tex_scale=6.0, nstrength=0.15)
    M["polymer"] = mat_plain("HD_Polymer_Black", (0.025, 0.025, 0.027), 0.55)
    M["fde"] = mat_plain("HD_Polymer_FDE", (0.32, 0.26, 0.17), 0.6)
    M["gunmetal"] = mat_plain("HD_Gunmetal", (0.05, 0.05, 0.055), 0.38, metal=0.85, tex="metal_plate_02", tex_scale=8.0, nstrength=0.2)
    M["steel"] = mat_plain("HD_Steel", (0.45, 0.45, 0.47), 0.35, metal=1.0)
    M["rubber"] = mat_plain("HD_Rubber", (0.035, 0.037, 0.035), 0.75)
    M["glove"] = mat_plain("HD_Gloves", (0.09, 0.08, 0.06), 0.7, tex="fabric_leather_02", tex_scale=12.0, nstrength=0.7)
    M["kneepad"] = mat_plain("HD_KneePad", (0.17, 0.14, 0.10), 0.5)
    M["glass"] = mat_plain("HD_LensGlass", (0.008, 0.01, 0.01), 0.04, metal=0.6)
    M["shirt"] = mat_plain("HD_CombatShirt_Torso", (0.16, 0.155, 0.13), 0.9, tex="cotton_jersey", tex_scale=14.0, nstrength=0.6)
    for k, c in (("acc_green", (0.10, 0.45, 0.12)), ("acc_red", (0.55, 0.06, 0.04)), ("acc_orange", (0.85, 0.35, 0.03))):
        M[k] = mat_plain("HD_Patch_" + k, c, 0.8, tex="denim_fabric_05", tex_scale=20.0)
    return M


# ============================================================== geometri yardimcilari
def world_bvh(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in objs:
        eo = o.evaluated_get(dg)
        me = eo.to_mesh()
        off = len(verts)
        verts.extend([eo.matrix_world @ v.co for v in me.vertices])
        polys.extend([[off + i for i in p.vertices] for p in me.polygons])
        eo.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys)


def outer_hit(bvh, c, d, maxd=0.6, gap=0.045):
    """c (govde icinde) noktasindan d yonune: bitisik yuzeylerin en distaki."""
    t, last = 0.0, None
    for _ in range(12):
        hit, n, i, dist = bvh.ray_cast(c + d * (t + 1e-4), d, maxd - t)
        if hit is None:
            break
        ht = (hit - c).length
        if last is not None and ht - last > gap:
            break
        last, t = ht, ht
    return last


class Mesh:
    def __init__(self, name, coll):
        self.name, self.coll = name, coll
        self.bm = bmesh.new()
        self.mats = []

    def _mi(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def _tag(self, verts, mat, smooth=False):
        mi = self._mi(mat)
        vs = set(verts)
        for f in {f for v in verts for f in v.link_faces}:
            if all(v in vs for v in f.verts):
                f.material_index = mi
                f.smooth = smooth

    def grid(self, rows, mat, closed=False, smooth=True, outward_hint=None):
        vv = [[self.bm.verts.new(p) for p in r] for r in rows]
        nr, nc = len(vv), len(vv[0])
        faces = []
        for i in range(nr - 1):
            for j in range(nc - (0 if closed else 1)):
                j2 = (j + 1) % nc
                faces.append(self.bm.faces.new((vv[i][j], vv[i][j2], vv[i + 1][j2], vv[i + 1][j])))
        if outward_hint is not None:
            f = faces[len(faces) // 2]
            f.normal_update()
            c = f.calc_center_median()
            if f.normal.dot(c - outward_hint(c)) < 0:
                for ff in faces:
                    ff.normal_flip()
        flat = [v for r in vv for v in r]
        self._tag(flat, mat, smooth)
        return flat

    def box(self, M, size, mat, smooth=False):
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M @ Matrix.Diagonal((*size, 1)))
        self._tag(r["verts"], mat, smooth)
        return r["verts"]

    def cyl(self, p0, p1, r0, r1, mat, segs=12, smooth=True):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        M = Matrix.Translation((p0 + p1) / 2) @ rot
        r = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=segs, radius1=r0, radius2=r1, depth=d.length, matrix=M)
        self._tag(r["verts"], mat, smooth)
        return r["verts"]

    def done(self, rig, bone, solidify=0.0, bevel=0.0, subsurf=0):
        me = bpy.data.meshes.new(self.name)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        self.coll.objects.link(ob)
        if solidify:
            s = ob.modifiers.new("Solidify", "SOLIDIFY")
            s.thickness = solidify
            s.offset = 1.0
            s.use_even_offset = True
        if bevel:
            b = ob.modifiers.new("Bevel", "BEVEL")
            b.width = bevel
            b.segments = 2
            b.limit_method = "ANGLE"
            b.harden_normals = False
        if subsurf:
            s = ob.modifiers.new("Subsurf", "SUBSURF")
            s.levels = s.render_levels = subsurf
        bpy.context.view_layer.update()
        ob.parent = rig
        ob.parent_type = "BONE"
        ob.parent_bone = bone
        bpy.context.view_layer.update()
        ob.matrix_world = Matrix.Identity(4)
        return ob


def frame(p, n, up=Vector((0, 0, 1))):
    """Yuzey noktasi p, disa normal n: X=teget, Y=normal, Z=yukari."""
    n = Vector(n).normalized()
    x = up.cross(n)
    if x.length < 1e-4:
        x = Vector((1, 0, 0))
    x.normalize()
    z = n.cross(x).normalized()
    M = Matrix((x, n, z)).transposed().to_4x4()
    M.translation = p
    return M


def offset_frame(F, dx=0.0, dy=0.0, dz=0.0):
    return F @ Matrix.Translation((dx, dy, dz))


# ============================================================== silahlar (yerel: +X namlu, +Z ust, orijin kabza)
def weapon_parts(kind, M):
    """(fonksiyon, argumanlar) listesi uretir; tum koordinatlar yerel."""
    P = []
    B = lambda c, s, m, rx=0.0, ry=0.0: P.append(("box", c, s, m, ry))
    C = lambda a, b, r0, r1, m, seg=12: P.append(("cyl", a, b, r0, r1, m, seg))
    if kind in ("carbine", "sbr"):
        hg_end = 0.42 if kind == "carbine" else 0.32
        B((0.02, 0, 0.0), (0.20, 0.03, 0.06), M["polymer"])                 # alt govde
        B((0.05, 0, 0.045), (0.24, 0.033, 0.042), M["gunmetal"])           # ust govde
        B((0.05, 0, 0.07), (0.24, 0.02, 0.009), M["gunmetal"])             # ray
        C((0.16, 0, 0.042), (hg_end, 0, 0.042), 0.023, 0.023, M["fde"], 8)  # el kundagi
        B(((0.16 + hg_end) / 2, 0, 0.068), (hg_end - 0.16, 0.018, 0.008), M["gunmetal"])
        C((hg_end, 0, 0.042), (hg_end + 0.12, 0, 0.042), 0.009, 0.009, M["gunmetal"])
        if kind == "sbr":
            C((hg_end + 0.10, 0, 0.042), (hg_end + 0.27, 0, 0.042), 0.019, 0.019, M["polymer"], 14)  # susturucu
        else:
            C((hg_end + 0.12, 0, 0.042), (hg_end + 0.17, 0, 0.042), 0.012, 0.011, M["gunmetal"])
        B((0.07, 0, 0.088), (0.05, 0.03, 0.02), M["polymer"])               # nisangah tabani
        B((0.075, 0, 0.115), (0.06, 0.036, 0.04), M["polymer"])             # holografik nisangah
        B((0.104, 0, 0.115), (0.004, 0.028, 0.03), M["glass"])
        B((-0.025, 0, -0.05), (0.035, 0.028, 0.09), M["polymer"], ry=-20)   # tabanca kabza
        B((0.085, 0, -0.085), (0.036, 0.024, 0.15), M["fde"], ry=12)        # sarjor
        C((-0.08, 0, 0.035), (-0.27, 0, 0.035), 0.015, 0.015, M["gunmetal"])  # tampon tupu
        B((-0.23, 0, 0.018), (0.16, 0.036, 0.07), M["polymer"])             # dipcik
        B((-0.315, 0, 0.012), (0.02, 0.04, 0.12), M["rubber"])
        C((0.30, 0, 0.015), (0.30, 0, -0.06), 0.013, 0.013, M["polymer"], 10)  # on tutamak
        B((0.04, 0, -0.03), (0.06, 0.008, 0.012), M["polymer"])             # tetik korkulugu
        B((0.26, 0.026, 0.045), (0.05, 0.02, 0.025), M["polymer"])          # fener
    elif kind == "lmg":
        B((0.0, 0, 0.03), (0.32, 0.07, 0.10), M["gunmetal"])
        B((0.03, 0, 0.095), (0.17, 0.075, 0.03), M["polymer"])
        C((0.16, 0, 0.05), (0.52, 0, 0.05), 0.024, 0.024, M["polymer"], 10)
        C((0.52, 0, 0.05), (0.72, 0, 0.05), 0.012, 0.012, M["gunmetal"])
        C((0.72, 0, 0.05), (0.77, 0, 0.05), 0.017, 0.016, M["gunmetal"])
        B((0.34, 0, 0.09), (0.12, 0.012, 0.012), M["polymer"])
        B((0.0, 0.075, -0.035), (0.12, 0.08, 0.13), M["camo_plain"])         # cephane kesesi
        B((-0.03, 0, -0.06), (0.04, 0.03, 0.10), M["polymer"], ry=-20)
        B((-0.27, 0, 0.02), (0.22, 0.045, 0.09), M["polymer"])
        B((-0.385, 0, 0.015), (0.02, 0.05, 0.13), M["rubber"])
        B((0.08, 0, 0.13), (0.07, 0.035, 0.035), M["polymer"])
        B((0.107, 0, 0.13), (0.004, 0.028, 0.026), M["glass"])
        B((0.48, 0.015, 0.012), (0.24, 0.01, 0.012), M["gunmetal"])          # katlanmis iki ayak
        B((0.48, -0.015, 0.012), (0.24, 0.01, 0.012), M["gunmetal"])
    elif kind == "pistol":
        B((0.0, 0, 0.0), (0.19, 0.03, 0.035), M["polymer"])
        B((-0.05, 0, -0.06), (0.04, 0.028, 0.10), M["polymer"], ry=-15)
    elif kind == "halligan":
        C((-0.38, 0, 0), (0.38, 0, 0), 0.014, 0.014, M["steel"], 8)
        B((0.40, 0, 0.0), (0.05, 0.012, 0.03), M["steel"])
        B((-0.40, 0, 0.03), (0.03, 0.012, 0.08), M["steel"], ry=20)
    return P


def add_weapon(mesh, kind, W, M):
    for part in weapon_parts(kind, M):
        if part[0] == "box":
            _, c, s, m, ry = part
            L = Matrix.Translation(c) @ Matrix.Rotation(math.radians(ry), 4, "Y")
            mesh.box(W @ L, s, m)
        else:
            _, a, b, r0, r1, m, seg = part
            mesh.cyl(W @ Vector(a), W @ Vector(b), r0, r1, m, segs=seg)


def weapon_matrix(origin, barrel_dir, side_dir):
    x = Vector(barrel_dir).normalized()
    y = Vector(side_dir)
    y = (y - x * y.dot(x)).normalized()
    z = x.cross(y)
    R = Matrix((x, y, z)).transposed().to_4x4()
    R.translation = origin
    return R


# ============================================================== ana kurulum
CLASS_GEAR = {
    "Rifleman": dict(accent="acc_green", weapon="carbine", nvg=True, glasses=False, pouches=3, extra="radio"),
    "HeavyGunner": dict(accent="acc_red", weapon="lmg", nvg=False, glasses=False, pouches=2, extra="ammo"),
    "Engineer": dict(accent="acc_orange", weapon="sbr", nvg=True, glasses=False, pouches=2, extra="tools"),
}


def recolor_clothes(rig, M):
    suit = next(c for c in rig.children if "casualsuit" in c.name)
    shoes = next(c for c in rig.children if "shoes" in c.name)
    body = next(c for c in rig.children if c.name.endswith("_Body"))

    # orijinal kiyafet dokusu (kirisik/dikis detayi icin)
    detail = None
    for n in suit.material_slots[0].material.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image and "normal" not in n.image.name.lower():
            detail = n.image
            break
    camo_cloth = mat_multicam("HD_Multicam_Cloth_" + rig.name, scale=1.0, detail_image=detail)

    # govde gomlegi (orta govde) gri-bej, kollar + pantolon multicam
    bones = rig.data.bones
    inv = rig.matrix_world
    pelvis_z = (inv @ bones["pelvis"].head_local).z
    sh_x = abs(bones["upperarm_l"].head_local.x)
    me = suit.data
    me.materials.clear()
    me.materials.append(camo_cloth)
    me.materials.append(M["shirt"])
    for p in me.polygons:
        c = p.center
        p.material_index = 1 if (c.z > pelvis_z - rig.matrix_world.translation.z + 0.12 and abs(c.x) < sh_x * 0.78) else 0

    boot_img = None
    for n in shoes.material_slots[0].material.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            boot_img = n.image
            break
    shoes.data.materials.clear()
    shoes.data.materials.append(mat_plain("HD_Boots_" + rig.name, (0.26, 0.20, 0.13), 0.75, tint_image=boot_img))

    # eldivenler: el/parmak kemiklerine bagli yuzler
    hand_groups = {g.index for g in body.vertex_groups if g.name.startswith(("hand_", "index_", "middle_", "ring_", "pinky_", "thumb_"))}
    me = body.data
    if M["glove"].name not in [m.name for m in me.materials if m]:
        me.materials.append(M["glove"])
    gi = [m.name for m in me.materials].index(M["glove"].name)
    vhand = [sum(g.weight for g in v.groups if g.group in hand_groups) > 0.5 for v in me.vertices]
    for p in me.polygons:
        if all(vhand[i] for i in p.vertices):
            p.material_index = gi
    return suit, shoes, body


def build_gear(rig, M):
    key = rig.get("hd_class", rig.name.replace("OP_", ""))
    cfg = CLASS_GEAR[key]
    coll = rig.users_collection[0]
    for ob in [o for o in coll.objects if o.name.startswith(rig.name + "_G_")]:
        bpy.data.objects.remove(ob, do_unlink=True)

    suit, shoes, body = recolor_clothes(rig, M)
    hair = next((c for c in rig.children if c.name.split(".")[-1].startswith(("short", "afro"))), None)
    if hair is not None:  # kask altinda koyu, kisa sac (orijinal dokunun alfa kanali korunur)
        old = hair.material_slots[0].material
        img = next((n.image for n in old.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
        hm, hnt, hb = _new_mat("HD_Hair_" + rig.name)
        hb.inputs["Base Color"].default_value = (0.018, 0.013, 0.009, 1)
        hb.inputs["Roughness"].default_value = 0.6
        if img is not None:
            it = hnt.nodes.new("ShaderNodeTexImage")
            it.image = img
            hnt.links.new(it.outputs["Alpha"], hb.inputs["Alpha"])
            mr = hnt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.4
            mr.inputs["To Max"].default_value = 1.4
            bw = hnt.nodes.new("ShaderNodeRGBToBW")
            hnt.links.new(it.outputs["Color"], bw.inputs[0])
            hnt.links.new(bw.outputs[0], mr.inputs[0])
            mul = hnt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs["Factor"].default_value = 1.0
            mul.inputs["A"].default_value = (0.018, 0.013, 0.009, 1)
            hnt.links.new(mr.outputs[0], mul.inputs["B"])
            hnt.links.new(mul.outputs["Result"], hb.inputs["Base Color"])
        try:
            hm.surface_render_method = "DITHERED"
        except AttributeError:
            hm.blend_method = "HASHED"
        hair.data.materials.clear()
        hair.data.materials.append(hm)
    bvh_torso = world_bvh([body, suit])
    bvh_head = world_bvh([body] + ([hair] if hair else []))
    bpy.context.view_layer.update()

    W = rig.matrix_world
    bh = lambda n: W @ rig.data.bones[n].head_local
    bt = lambda n: W @ rig.data.bones[n].tail_local
    base = W.translation
    cx, cy = base.x, bh("spine_02").y
    z_pel, z_s1, z_s2, z_s3, z_neck = bh("pelvis").z, bh("spine_01").z, bh("spine_02").z, bh("spine_03").z, bh("neck_01").z
    acc = M[cfg["accent"]]

    def ring(zs, angs, off, cxy=None):
        ccx, ccy = cxy or (cx, cy)
        rows = []
        for z in zs:
            row, last = [], 0.14
            for a in angs:
                d = Vector((math.cos(math.radians(a)), math.sin(math.radians(a)), 0))
                c = Vector((ccx, ccy, z))
                r = outer_hit(bvh_torso, c, d) or last
                last = r
                row.append(c + d * (r + off))
            rows.append(row)
        return rows

    def lin(a, b, n):
        return [a + (b - a) * i / (n - 1) for i in range(n)]

    def surf(z, a, off, cxy=None):
        ccx, ccy = cxy or (cx, cy)
        d = Vector((math.cos(math.radians(a)), math.sin(math.radians(a)), 0))
        c = Vector((ccx, ccy, z))
        r = outer_hit(bvh_torso, c, d) or 0.15
        return c + d * (r + off), d

    hint = lambda p: Vector((cx, cy, p.z))

    # ---------------- plaka tasiyici
    vest = Mesh(rig.name + "_G_PlateCarrier", coll)
    top = z_neck - 0.10
    vest.grid(ring(lin(z_s1 + 0.02, top, 9), lin(-90 - 40, -90 + 40, 13), 0.018), M["camo_gear"], outward_hint=hint)
    vest.grid(ring(lin(z_s1, top + 0.01, 9), lin(90 - 42, 90 + 42, 13), 0.018), M["camo_gear"], outward_hint=hint)
    ob_vest = vest.done(rig, "spine_03", solidify=0.03)
    cumm = Mesh(rig.name + "_G_Cummerbund", coll)
    cumm.grid(ring(lin(z_s1 - 0.01, z_s1 + 0.15, 4), lin(-180, 180, 37)[:-1], 0.014), M["camo_gear"], closed=True, outward_hint=hint)
    cumm.done(rig, "spine_02", solidify=0.012)

    # omuz askilari: on plakadan arkaya omuz ustunden
    straps = Mesh(rig.name + "_G_Straps", coll)
    for sx in (-1, 1):
        rows = []
        for t in lin(0.0, 1.0, 9):
            y = -0.11 + 0.24 * t
            row = []
            for dx in (-0.025, 0.025):
                x = cx + sx * 0.115 + dx
                hit, n, i, dist = bvh_torso.ray_cast(Vector((x, cy + y, z_neck + 0.03)), Vector((0, 0, -1)), 0.5)
                row.append((hit or Vector((x, cy + y, top))) + Vector((0, 0, 0.012)))
            rows.append(row)
        straps.grid(rows, M["camo_gear"], outward_hint=lambda p: p - Vector((0, 0, 0.1)))
    straps.done(rig, "spine_03", solidify=0.012)

    # cepler
    pouch = Mesh(rig.name + "_G_Pouches", coll)
    pz = z_s1 + 0.09
    n_p = cfg["pouches"]
    for i in range(n_p):
        a = -90 + (i - (n_p - 1) / 2) * 13
        p, d = surf(pz, a, 0.018 + 0.03)
        F = frame(p, d)
        pouch.box(offset_frame(F, dy=0.025), (0.072, 0.05, 0.13), M["camo_plain"])
        pouch.box(offset_frame(F, dy=0.03, dz=0.06), (0.076, 0.058, 0.03), M["camo_plain"])   # kapak
        pouch.box(offset_frame(F, dy=0.056, dz=0.0), (0.012, 0.006, 0.11), M["rubber"])      # lastik
    p, d = surf(z_s3 + 0.06, -90, 0.048)
    F = frame(p, d)
    pouch.box(offset_frame(F, dy=0.018), (0.16, 0.03, 0.10), M["camo_plain"])                   # idari cep
    pouch.box(offset_frame(F, dy=0.035, dz=0.02), (0.07, 0.005, 0.045), acc)                     # kimlik paneli
    if cfg["extra"] == "radio":
        p, d = surf(z_s2, 140, 0.048)
        F = frame(p, d)
        pouch.box(offset_frame(F, dy=0.03), (0.07, 0.05, 0.16), M["camo_plain"])
        pouch.cyl(F @ Vector((0, 0.03, 0.08)), F @ Vector((0, 0.03, 0.42)), 0.004, 0.003, M["rubber"], segs=6)
    if cfg["extra"] == "ammo":
        for a in (-150, -30):
            p, d = surf(z_s1 + 0.04, a, 0.03)
            F = frame(p, d)
            pouch.box(offset_frame(F, dy=0.04), (0.13, 0.08, 0.13), M["camo_plain"])
    if cfg["extra"] == "tools":
        for a in (-150, -30):
            p, d = surf(z_s1 + 0.05, a, 0.03)
            F = frame(p, d)
            pouch.box(offset_frame(F, dy=0.035), (0.10, 0.06, 0.12), M["coyote"])
        p, d = surf(z_s2, -60, 0.05)
        pouch.cyl(p + d * 0.03 + Vector((0, 0, -0.06)), p + d * 0.03 + Vector((0, 0, 0.08)), 0.008, 0.008, M["steel"], segs=6)  # tornavida/kesici
    p, d = surf(z_s2 + 0.04, 90, 0.05)
    F = frame(p, d)
    pouch.box(offset_frame(F, dy=0.03), (0.24, 0.05, 0.30), M["camo_gear"])                     # sirt hidrasyon paneli
    pouch.done(rig, "spine_03", bevel=0.006)

    # ---------------- palaska
    belt = Mesh(rig.name + "_G_Belt", coll)
    zb = z_pel + 0.015
    belt.grid(ring(lin(zb - 0.028, zb + 0.028, 3), lin(-180, 180, 37)[:-1], 0.01), M["ranger"], closed=True, outward_hint=hint)
    ob_belt = belt.done(rig, "pelvis", solidify=0.012)
    bp = Mesh(rig.name + "_G_BeltPouches", coll)
    for a in (-60, -45):
        p, d = surf(zb, a, 0.04)
        bp.box(offset_frame(frame(p, d), dy=0.02, dz=-0.01), (0.04, 0.03, 0.09), M["camo_plain"])
    p, d = surf(zb, -150, 0.04)
    bp.box(offset_frame(frame(p, d), dy=0.03, dz=-0.04), (0.13, 0.06, 0.12), M["camo_plain"])   # bosaltma cebi
    p, d = surf(zb, 0, 0.04)
    bp.box(offset_frame(frame(p, d), dy=0.02), (0.11, 0.04, 0.03), M["polymer"])               # toka
    bp.done(rig, "pelvis", bevel=0.005)

    # bacak tabanca kilifi (sag uyluk)
    th = bh("thigh_r")
    p, d = surf(th.z - 0.12, 180 + 10, 0.02, cxy=(th.x, th.y))
    F = frame(p, d)
    leg = Mesh(rig.name + "_G_Holster", coll)
    leg.box(offset_frame(F, dy=0.025), (0.06, 0.05, 0.20), M["polymer"])
    leg.box(offset_frame(F, dy=0.03, dz=0.13) @ Matrix.Rotation(math.radians(-15), 4, "X"), (0.035, 0.03, 0.09), M["polymer"])
    leg.box(offset_frame(F, dy=0.003, dz=0.05), (0.05, 0.01, 0.015), M["rubber"])
    leg.box(offset_frame(F, dy=0.003, dz=-0.04), (0.05, 0.01, 0.015), M["rubber"])
    leg.done(rig, "thigh_r", bevel=0.004)

    # ---------------- dizlikler
    for s in ("l", "r"):
        k = bh("calf_" + s)
        kp = Mesh(rig.name + f"_G_KneePad_{s}", coll)
        kp.grid(ring(lin(k.z - 0.07, k.z + 0.06, 5), lin(-90 - 60, -90 + 60, 9), 0.008, cxy=(k.x, k.y)), M["kneepad"],
                outward_hint=lambda p, k=k: Vector((k.x, k.y, p.z)))
        kp.done(rig, "calf_" + s, solidify=0.02)

    # ---------------- omuz armasi (sol kol)
    a0, a1 = bh("upperarm_l"), bt("upperarm_l")
    mid = a0.lerp(a1, 0.35)
    axis = (a1 - a0).normalized()
    out = Vector((1, 0, 0.6))
    out = (out - axis * out.dot(axis)).normalized()
    r = outer_hit(bvh_torso, mid, out) or 0.06
    patch = Mesh(rig.name + "_G_ShoulderPatch", coll)
    patch.box(frame(mid + out * (r + 0.004), out, up=axis), (0.07, 0.006, 0.05), acc)
    patch.done(rig, "upperarm_l", bevel=0.002)

    # ---------------- kask (high-cut) + kulaklik + NVG
    hd = bh("head")
    hc = Vector((hd.x, hd.y + 0.012, hd.z + 0.072))

    def ray_r(d, default):
        return outer_hit(bvh_head, hc, Vector(d).normalized(), maxd=0.3, gap=0.06) or default

    R = dict(x=max(ray_r((1, 0, 0), 0.08), ray_r((-1, 0, 0), 0.08)), yf=ray_r((0, -1, 0.35), 0.10),
             yb=ray_r((0, 1, 0), 0.10), z=ray_r((0, 0, 1), 0.12))

    def head_pt(theta, phi, off):
        t, f = math.radians(theta), math.radians(phi)
        sy = math.sin(f)
        ry = R["yf"] if sy < 0 else R["yb"]
        p = Vector(((R["x"] + off) * math.sin(t) * math.cos(f), (ry + off) * math.sin(t) * sy, (R["z"] + off) * math.cos(t)))
        n = Vector((p.x / (R["x"] + off) ** 2, p.y / (ry + off) ** 2, p.z / (R["z"] + off) ** 2)).normalized()
        return hc + p, n

    def theta_max(phi):
        f = math.radians(phi)
        front = max(0.0, -math.sin(f)) ** 2
        back = max(0.0, math.sin(f)) ** 2
        return 70 + 9 * front + 26 * back

    rows = []
    for u in lin(0.0, 1.0, 14):
        rows.append([head_pt(max(u, 0.02) * theta_max(phi), phi, 0.016)[0] for phi in lin(-180, 180, 49)[:-1]])
    hel = Mesh(rig.name + "_G_Helmet", coll)
    hel.grid(rows, M["helmet"], closed=True, outward_hint=lambda p: hc)
    hel.done(rig, "head", solidify=0.012)

    hx = Mesh(rig.name + "_G_HelmetKit", coll)
    for phi in (0, 180):  # yan raylar
        p, d = head_pt(62, phi, 0.031)
        hx.box(frame(p, d), (0.10, 0.012, 0.022), M["polymer"])
    p, d = head_pt(62, -90, 0.028)
    hx.box(frame(p, d), (0.05, 0.012, 0.04), M["polymer"])           # NVG yuvasi
    p_cw, d_cw = head_pt(70, 90, 0.03)
    hx.box(frame(p_cw, d_cw), (0.11, 0.035, 0.06), M["camo_plain"])  # denge agirligi cebi
    p, d = head_pt(28, 110, 0.03)
    hx.box(frame(p, d), (0.03, 0.02, 0.025), M["polymer"])           # IR flasor
    p, d = head_pt(40, 30, 0.031)
    hx.box(frame(p, d), (0.05, 0.004, 0.035), acc)                   # sinif bandi / cirt
    if cfg["nvg"]:  # yukari kaldirilmis cift tup gece gorus
        p, d = head_pt(55, -90, 0.05)
        up = Vector((0, -0.55, 1)).normalized()
        for sx in (-0.032, 0.032):
            a = p + Vector((sx, -0.02, 0.0))
            hx.cyl(a, a + up * 0.10, 0.018, 0.017, M["polymer"], segs=14)
            hx.cyl(a + up * 0.10, a + up * 0.106, 0.016, 0.016, M["glass"], segs=14)
        hx.box(frame(p + Vector((0, -0.03, 0.01)), Vector((0, -1, 0))), (0.09, 0.02, 0.03), M["polymer"])
    # kulaklik kupalari
    ez = hd.z + 0.07
    for sx in (-1, 1):
        d = Vector((sx, 0.05, 0)).normalized()
        c = Vector((hd.x, hd.y + 0.01, ez))
        r = outer_hit(bvh_head, c, d, maxd=0.3, gap=0.06) or 0.08
        pc = c + d * (r + 0.005)
        hx.cyl(pc, pc + d * 0.035, 0.045, 0.04, M["rubber"], segs=16)
        hx.cyl(pc + d * 0.035, pc + d * 0.04, 0.03, 0.028, M["ranger"], segs=16)
    hx.done(rig, "head", bevel=0.003)

    if cfg["glasses"]:  # balistik gozluk
        eyes = next((c for c in rig.children if c.name.endswith(("high-poly", "low-poly"))), None)
        if eyes:
            bb = [eyes.matrix_world @ Vector(v) for v in eyes.bound_box]
            ec = sum(bb, Vector()) / 8
            ymin = min(v.y for v in bb)
            gl = Mesh(rig.name + "_G_Glasses", coll)
            F = frame(Vector((ec.x, ymin - 0.006, ec.z - 0.002)), Vector((0, -1, 0)))
            gl.box(F, (0.125, 0.003, 0.03), M["glass"])
            gl.box(offset_frame(F, dz=0.016), (0.128, 0.005, 0.004), M["polymer"])
            for sx in (-1, 1):
                gl.box(offset_frame(F, dx=sx * 0.067, dy=0.05), (0.005, 0.10, 0.006), M["polymer"])
            gl.done(rig, "head")

    # ---------------- silah: tek noktali kayisla govde onunde
    vest_front, dfront = surf(z_s1 + 0.04, -90, 0.06)
    origin = Vector((cx - 0.16, vest_front.y - 0.05, z_s1 + 0.02))
    W8 = weapon_matrix(origin, Vector((0.78, -0.12, -0.62)), Vector((0, -1, 0)))
    wpn = Mesh(rig.name + "_G_Weapon_" + cfg["weapon"], coll)
    add_weapon(wpn, cfg["weapon"], W8, M)
    wpn.done(rig, "spine_02", bevel=0.0035)
    sling = Mesh(rig.name + "_G_Sling", coll)
    sp, sd = surf(z_s3 + 0.08, -60, 0.05)
    sling.cyl(W8 @ Vector((-0.08, 0, 0.04)), sp, 0.006, 0.006, M["ranger"], segs=6)
    sling.done(rig, "spine_03")
    if cfg["extra"] == "tools":  # sirtta kirici bar
        p, d = surf(z_s2 + 0.05, 90, 0.10)
        Wb = weapon_matrix(p, Vector((0.55, 0, 0.8)), Vector((0, 1, 0)))
        tool = Mesh(rig.name + "_G_Halligan", coll)
        add_weapon(tool, "halligan", Wb, M)
        tool.done(rig, "spine_03", bevel=0.002)
    return key


def main():
    M = build_materials()
    out = []
    for rig in [o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith("OP_")]:
        out.append(build_gear(rig, M))
    return out


result = {"geared": main()}
