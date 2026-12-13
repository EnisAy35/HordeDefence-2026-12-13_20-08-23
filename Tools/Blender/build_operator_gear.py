"""HordeDefence - Operator ekipmani ve materyaller (build_operators.py'den sonra calistir).

Modern ozel kuvvet tarzi, ozgun tasarim: multicam desen, plaka tasiyici, high-cut kask + NVG,
kulaklik, eldiven, dizlik, palaska. Silahlar ayri asset (el soketi); weapon_parts sadece referans. Ekipman vucuda isin (raycast) atilarak oturtulur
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


def grime(nt, col, coord, amount=0.28, dust=True):
    """Kir: dusuk frekansli koyulasma + alt kisimlarda toz (Object z = yerden yukseklik)."""
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.5
    nz.inputs["Detail"].default_value = 6
    nt.links.new(coord, nz.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.35
    mr.inputs["From Max"].default_value = 0.65
    mr.inputs["To Min"].default_value = 1.0 - amount
    mr.inputs["To Max"].default_value = 1.0
    nt.links.new(nz.outputs["Fac"], mr.inputs[0])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    nt.links.new(col, mul.inputs["A"])
    nt.links.new(mr.outputs[0], mul.inputs["B"])
    col = mul.outputs["Result"]
    if dust:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(coord, sep.inputs[0])
        dr = nt.nodes.new("ShaderNodeMapRange")
        dr.inputs["From Min"].default_value = 0.65
        dr.inputs["From Max"].default_value = 0.05
        dr.inputs["To Min"].default_value = 0.0
        dr.inputs["To Max"].default_value = 0.45
        nt.links.new(sep.outputs["Z"], dr.inputs[0])
        dm = nt.nodes.new("ShaderNodeMix")
        dm.data_type = "RGBA"
        nt.links.new(dr.outputs[0], dm.inputs["Factor"])
        nt.links.new(col, dm.inputs["A"])
        dm.inputs["B"].default_value = (0.27, 0.235, 0.18, 1)
        col = dm.outputs["Result"]
    return col


def mat_molle(name, color, scale=20.0):
    """Duz renk naylon + MOLLE dokuma seritleri (2.5 cm aralik) + kir."""
    m, nt, bsdf = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    coord = tc.outputs["Object"]
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = scale
    wv.inputs["Distortion"].default_value = 0.0
    nt.links.new(coord, wv.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.03, (0.62, 0.62, 0.62, 1)   # dokuma araligi (tek ince koyu cizgi)
    e[1].position, e[1].color = 0.09, (1.0, 1.0, 1.0, 1)
    nt.links.new(wv.outputs["Fac"], cr.inputs["Fac"])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    mul.inputs["A"].default_value = _rgb(color)
    nt.links.new(cr.outputs["Color"], mul.inputs["B"])
    wx = nt.nodes.new("ShaderNodeTexWave")
    wx.wave_type = "BANDS"
    wx.bands_direction = "X"
    wx.inputs["Scale"].default_value = scale * 1.3
    nt.links.new(coord, wx.inputs["Vector"])
    cx_ = nt.nodes.new("ShaderNodeValToRGB")
    cx_.color_ramp.elements[0].position = 0.93
    cx_.color_ramp.elements[1].position = 0.96
    cx_.color_ramp.elements[0].color = (1, 1, 1, 1)
    cx_.color_ramp.elements[1].color = (0.95, 0.95, 0.95, 1)
    nt.links.new(wx.outputs["Fac"], cx_.inputs["Fac"])
    mul2 = nt.nodes.new("ShaderNodeMix")
    mul2.data_type = "RGBA"
    mul2.blend_type = "MULTIPLY"
    mul2.inputs["Factor"].default_value = 1.0
    nt.links.new(mul.outputs["Result"], mul2.inputs["A"])
    nt.links.new(cx_.outputs["Color"], mul2.inputs["B"])
    col = grime(nt, mul2.outputs["Result"], coord, amount=0.3, dust=False)
    nt.links.new(col, bsdf.inputs["Base Color"])
    rt = _fabric_normal(nt, bsdf, "denim_fabric_05", 9.0, 0.7)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.75
    mr.inputs["To Max"].default_value = 0.95
    nt.links.new(rt.outputs["Color"], mr.inputs[0])
    nt.links.new(mr.outputs[0], bsdf.inputs["Roughness"])
    return m


def mat_flag(name):
    """Sonuk (subdued) bayrak armasi - genel desen: yatay seritler + koyu kose."""
    m, nt, bsdf = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 140.0
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.48
    cr.color_ramp.elements[1].position = 0.52
    cr.color_ramp.elements[0].color = (0.10, 0.10, 0.08, 1)
    cr.color_ramp.elements[1].color = (0.30, 0.29, 0.24, 1)
    nt.links.new(wv.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    return m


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

    col = mix((0.205, 0.17, 0.10), (0.26, 0.215, 0.135), layer(10.0, 3, 0.50, w=1.0))      # haki / kum zemin
    col = mix(col, (0.085, 0.10, 0.04), layer(9.0, 4, 0.56, soft=0.015, w=2.0))           # zeytin yesili (buyuk)
    col = mix(col, (0.13, 0.075, 0.04), layer(14.0, 4, 0.61, soft=0.012, w=3.0))          # kahve
    col = mix(col, (0.42, 0.38, 0.27), layer(22.0, 3, 0.67, soft=0.01, w=4.0))            # krem lekeler
    col = mix(col, (0.035, 0.022, 0.013), layer(34.0, 6, 0.70, soft=0.008, distort=1.8, w=5.0))  # koyu kahve dallar
    col = grime(nt, col, coord)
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


def mat_plain(name, color, rough=0.6, metal=0.0, tex=None, tex_scale=10.0, nstrength=0.5, tint_image=None, tint_range=(0.35, 1.6)):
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
        mr.inputs["To Min"].default_value = tint_range[0]
        mr.inputs["To Max"].default_value = tint_range[1]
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
    M["camo_plain"] = mat_multicam("HD_Multicam_Pouch", scale=1.45)
    M["helmet"] = mat_multicam("HD_Multicam_HelmetCover", scale=1.7)
    M["ranger"] = mat_molle("HD_RangerGreen_Molle", (0.062, 0.072, 0.045))
    M["coyote"] = mat_molle("HD_Coyote_Molle", (0.21, 0.165, 0.10))
    M["ranger_plain"] = mat_plain("HD_RangerGreen", (0.062, 0.072, 0.045), 0.85, tex="denim_fabric_05", tex_scale=9.0)
    M["coyote_plain"] = mat_plain("HD_Coyote_Nylon", (0.21, 0.165, 0.10), 0.85, tex="denim_fabric_05", tex_scale=9.0)
    M["polymer"] = mat_plain("HD_Polymer_Black", (0.025, 0.025, 0.027), 0.55)
    M["fde"] = mat_plain("HD_Polymer_FDE", (0.32, 0.26, 0.17), 0.6)
    M["gunmetal"] = mat_plain("HD_Gunmetal", (0.05, 0.05, 0.055), 0.38, metal=0.85, tex="metal_plate_02", tex_scale=8.0, nstrength=0.2)
    M["steel"] = mat_plain("HD_Steel", (0.45, 0.45, 0.47), 0.35, metal=1.0)
    M["rubber"] = mat_plain("HD_Rubber", (0.03, 0.031, 0.03), 0.7, tex="fabric_leather_02", tex_scale=20.0, nstrength=0.3)
    M["glove"] = mat_plain("HD_Gloves", (0.028, 0.027, 0.025), 0.7, tex="fabric_leather_02", tex_scale=12.0, nstrength=0.8)
    M["glove_tan"] = mat_plain("HD_Gloves_Knuckle", (0.20, 0.17, 0.12), 0.8, tex="fabric_leather_02", tex_scale=12.0, nstrength=0.8)
    M["kneepad"] = mat_plain("HD_KneePad", (0.19, 0.16, 0.115), 0.6, tex="fabric_leather_02", tex_scale=8.0, nstrength=0.4)
    M["glass"] = mat_plain("HD_LensGlass", (0.03, 0.06, 0.08), 0.05, metal=0.7)
    M["flag"] = mat_flag("HD_Patch_Flag")
    M["binding"] = mat_plain("HD_Binding", (0.03, 0.032, 0.026), 0.8, tex="denim_fabric_05", tex_scale=14.0)
    M["knit"] = mat_plain("HD_Balaclava_Knit", (0.016, 0.016, 0.016), 0.95, tex="cotton_jersey", tex_scale=40.0, nstrength=0.9)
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

    def done(self, rig, bone, solidify=0.0, bevel=0.0, subsurf=0, rim=None):
        rim_i = self._mi(rim) if rim is not None else 0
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
            if rim is not None:
                s.material_offset_rim = rim_i
        if bevel:
            b = ob.modifiers.new("Bevel", "BEVEL")
            b.width = bevel
            b.segments = 1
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
    "Rifleman": dict(accent="acc_green", nvg="quad_down", balaclava=False, vest="ranger", pouch_mat="coyote", n_mags=4, extra="radio"),
    "HeavyGunner": dict(accent="acc_red", nvg=None, balaclava=True, vest="coyote", pouch_mat="ranger", n_mags=3, extra="ammo"),
    "Engineer": dict(accent="acc_orange", nvg="dual_up", balaclava=False, vest="ranger", pouch_mat="ranger", n_mags=3, extra="tools"),
}


def seg_param(c, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (c - a).dot(ab) / ab.length_squared))
    return t, (c - (a + ab * t)).length


def recolor_clothes(rig, M, cfg):
    suit = next(c for c in rig.children if "casualsuit" in c.name)
    shoes = next(c for c in rig.children if "shoes" in c.name)
    body = next(c for c in rig.children if c.name.endswith("_Body"))
    W = rig.matrix_world
    bh = lambda n: W @ rig.data.bones[n].head_local
    bt = lambda n: W @ rig.data.bones[n].tail_local
    z_pel = bh("pelvis").z
    z_neck = bh("neck_01").z
    cx = W.translation.x
    ua = bh("upperarm_l")
    arm_x, arm_z = abs(ua.x - cx) * 0.92, ua.z - 0.11   # koltuk alti
    neck_w = 0.07

    def raglan_camo(c):
        """Raglan dikis: boyun dibinden koltuk altina capraz cizgi; disi kamuflaj (omuz + kol)."""
        dx = abs(c.x - cx)
        if c.z >= z_neck:
            return dx > neck_w
        if c.z <= arm_z:
            return False
        lim = neck_w + (arm_x - neck_w) * (z_neck - c.z) / (z_neck - arm_z)
        return dx > lim

    segs = {f"{b}_{s}": (bh(f"{b}_{s}"), bt(f"{b}_{s}")) for b in ("upperarm", "lowerarm") for s in ("l", "r")}

    def classify(c):
        best = None
        for k, (a, b) in segs.items():
            t, d = seg_param(c, a, b)
            if best is None or d < best[2]:
                best = (k, t, d)
        k, t, d = best
        if d < 0.085 and (k.startswith("lowerarm") or t > 0.08):
            return k.split("_")[0], t
        return ("torso" if c.z > z_pel + 0.12 else "legs"), 0.0

    detail = None
    for n in suit.material_slots[0].material.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image and "normal" not in n.image.name.lower():
            detail = n.image
            break
    camo_cloth = mat_multicam("HD_Multicam_Cloth_" + rig.name, scale=1.45, detail_image=detail)
    shirt = mat_plain("HD_CombatShirt_" + rig.name, (0.23, 0.205, 0.145), 0.9, tex="cotton_jersey", tex_scale=16.0,
                      nstrength=0.5, tint_image=detail, tint_range=(0.75, 1.15))

    # ---- kumas ayrimi: govde + ust kol yarisi gri, kollarin geri kalani + pantolon multicam
    SW = suit.matrix_world
    bm = bmesh.new()
    bm.from_mesh(suit.data)
    bm.faces.ensure_lookup_table()
    kill = []
    for f in bm.faces:
        c = SW @ f.calc_center_median()
        part, t = classify(c)
        f.material_index = 1 if (part == "torso" and not raglan_camo(c)) else 0
        if cfg.get("rolled") and part == "lowerarm" and t > 0.22:
            kill.append(f)
    if kill:  # sivali kollar: on kol kumasini kaldir, kol agzini kalinlastir
        bmesh.ops.delete(bm, geom=kill, context="FACES")
    # bol pantolon: uyluk/baldirda kumasi disa it
    k_z = bh("calf_l").z
    a_z = bh("foot_l").z
    bm.normal_update()
    for v in bm.verts:
        p = SW @ v.co
        if p.z < z_pel - 0.02 and p.z > a_z + 0.06:
            w = 0.016 if p.z > k_z + 0.05 else 0.010
            w *= min(1.0, (p.z - a_z - 0.06) / 0.12) * min(1.0, (z_pel - 0.02 - p.z) / 0.08)
            v.co += v.normal * w
        elif cfg.get("rolled") and v.is_boundary:
            part, t = classify(p)
            if part == "lowerarm":
                v.co += v.normal * 0.012
    suit.data.materials.clear()  # dikkat: clear() yuz indekslerini sifirlar -> to_mesh'ten once
    suit.data.materials.append(camo_cloth)
    suit.data.materials.append(shirt)
    bm.to_mesh(suit.data)
    bm.free()

    if cfg.get("rolled"):  # govdenin on kol derisini goster (MPFB silme maskesinden cikar)
        BW = body.matrix_world
        co = [v.co.copy() for v in body.data.vertices]
        sk = body.data.shape_keys
        if sk:  # MPFB govde sekli shape key'lerde: gercek pozisyonu hesapla
            basis = sk.reference_key
            for kb in sk.key_blocks:
                if kb != basis and kb.value:
                    for i, (a, b) in enumerate(zip(kb.data, basis.data)):
                        co[i] += (a.co - b.co) * kb.value
        idx = []
        for i, c in enumerate(co):
            part, t = classify(BW @ c)
            if part == "lowerarm" and t > 0.18:
                idx.append(i)
        for mod in body.modifiers:
            if mod.type == "MASK" and "casualsuit" in mod.name:
                vg = body.vertex_groups.get(mod.vertex_group)
                if vg:
                    if mod.invert_vertex_group:
                        vg.remove(idx)
                    else:
                        vg.add(idx, 1.0, "REPLACE")

    boot_img = next((n.image for n in shoes.material_slots[0].material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
    shoes.data.materials.clear()
    shoes.data.materials.append(mat_plain("HD_Boots_" + rig.name, (0.24, 0.19, 0.125), 0.8, tint_image=boot_img))

    # eldiven: koyu, parmak eklemleri ten rengi
    vgn = {g.index: g.name for g in body.vertex_groups}
    me = body.data
    for m in (M["glove"], M["glove_tan"]):
        if m.name not in [x.name for x in me.materials if x]:
            me.materials.append(m)
    names = [x.name for x in me.materials]
    gi, ki = names.index(M["glove"].name), names.index(M["glove_tan"].name)
    hand, knuck = [], []
    for v in me.vertices:
        h = k = 0.0
        for g in v.groups:
            n = vgn.get(g.group, "")
            if n.startswith(("hand_", "index_", "middle_", "ring_", "pinky_", "thumb_")):
                h += g.weight
            if n.startswith(("index_01", "middle_01", "ring_01", "pinky_01")):
                k += g.weight
        hand.append(h > 0.5)
        knuck.append(k > 0.45)
    for p in me.polygons:
        if all(hand[i] for i in p.vertices):
            p.material_index = ki if all(knuck[i] for i in p.vertices) else gi
    return suit, shoes, body, camo_cloth


def build_gear(rig, M):
    key = rig.get("hd_class", rig.name.replace("OP_", ""))
    cfg = CLASS_GEAR[key]
    coll = rig.users_collection[0]
    for ob in [o for o in coll.objects if o.name.startswith(rig.name + "_G_")]:
        bpy.data.objects.remove(ob, do_unlink=True)

    suit, shoes, body, camo_cloth = recolor_clothes(rig, M, cfg)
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
        try:
            hm.surface_render_method = "DITHERED"
        except AttributeError:
            hm.blend_method = "HASHED"
        hair.data.materials.clear()
        hair.data.materials.append(hm)
    bpy.context.view_layer.update()
    bvh_torso = world_bvh([body, suit])
    bvh_head = world_bvh([body] + ([hair] if hair else []))
    bvh_face = world_bvh([body])

    W = rig.matrix_world
    bh = lambda n: W @ rig.data.bones[n].head_local
    bt = lambda n: W @ rig.data.bones[n].tail_local
    base = W.translation
    cx, cy = base.x, bh("spine_02").y
    z_pel, z_s1, z_s2, z_s3, z_neck = bh("pelvis").z, bh("spine_01").z, bh("spine_02").z, bh("spine_03").z, bh("neck_01").z
    acc = M[cfg["accent"]]
    pm = M[cfg["pouch_mat"]]
    vm = M[cfg["vest"]]
    binding = M["binding"]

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

    # ---------------- plaka tasiyici: plaka kesimli on/arka panel, kenar biyesi, yuvarlatilmis kenarlar
    def plate_rows(center_a, zs, half_lo, half_hi, off):
        rows = []
        for i, z in enumerate(zs):
            u = i / (len(zs) - 1)
            half = half_lo - (half_lo - half_hi) * max(0.0, (u - 0.55) / 0.45) ** 1.4   # ust koseler kesik (omuz kesimi)
            rows.append(ring([z], lin(center_a - half, center_a + half, 15), off)[0])
        return rows

    vest = Mesh(rig.name + "_G_PlateCarrier", coll)
    top = z_neck - 0.075
    vest.grid(plate_rows(-90, lin(z_s1 - 0.02, top, 10), 47, 26, 0.022), vm, outward_hint=hint)
    vest.grid(plate_rows(90, lin(z_s1 - 0.02, top + 0.01, 10), 47, 28, 0.022), vm, outward_hint=hint)
    vest.done(rig, "spine_03", solidify=0.042, bevel=0.007, rim=binding)
    cumm = Mesh(rig.name + "_G_Cummerbund", coll)
    cumm.grid(ring(lin(z_s1 - 0.03, z_s1 + 0.13, 4), lin(-180, 180, 37)[:-1], 0.017), vm, closed=True, outward_hint=hint)
    cumm.done(rig, "spine_02", solidify=0.014, rim=binding)

    # dolgulu omuz askilari (ustte kablo kanali)
    straps = Mesh(rig.name + "_G_Straps", coll)
    for sx in (-1, 1):
        rows = []
        for t in lin(0.0, 1.0, 9):
            y = -0.12 + 0.26 * t
            row = []
            for dx in (-0.035, 0.0, 0.035):
                x = cx + sx * 0.11 + dx
                hit, n, i, dist = bvh_torso.ray_cast(Vector((x, cy + y, z_neck + 0.03)), Vector((0, 0, -1)), 0.5)
                row.append((hit or Vector((x, cy + y, top))) + Vector((0, 0, 0.014 + (0.008 if dx == 0 else 0))))
            rows.append(row)
        straps.grid(rows, vm, outward_hint=lambda p: p - Vector((0, 0, 0.1)))
    straps.done(rig, "spine_03", solidify=0.022, bevel=0.006, rim=binding)

    # tasima kulpu (arka ust)
    p, d = surf(top - 0.02, 90, 0.07)
    F = frame(p, d)
    handle = Mesh(rig.name + "_G_DragHandle", coll)
    handle.box(offset_frame(F, dy=0.012, dz=0.0), (0.12, 0.012, 0.03), M["ranger_plain"])
    for dx in (-0.05, 0.05):
        handle.box(offset_frame(F, dx=dx, dy=0.004), (0.02, 0.01, 0.04), binding)
    handle.done(rig, "spine_03", bevel=0.003)

    # ---------------- on panel: sarjor cepleri (sarjorler gorunur), idari cep, armalar
    pouch = Mesh(rig.name + "_G_Pouches", coll)
    n_m = cfg["n_mags"]
    p, d = surf(z_s1 + 0.115, -90, 0.065)
    F = frame(p, d)
    pouch.box(offset_frame(F, dy=0.008), (0.27, 0.02, 0.15), vm)                                # kanguru on panel
    pouch.box(offset_frame(F, dy=0.008, dz=-0.074), (0.272, 0.022, 0.006), binding)
    pz = z_s1 + 0.11
    for i in range(n_m):
        a = -90 + (i - (n_m - 1) / 2) * 12.5
        p, d = surf(pz, a, 0.02 + 0.065)
        F = frame(p, d)
        pouch.box(offset_frame(F, dy=0.026), (0.078, 0.054, 0.13), pm)
        pouch.box(offset_frame(F, dy=0.026, dz=0.08), (0.056, 0.026, 0.045), M["polymer"])      # sarjor ustu
        pouch.box(offset_frame(F, dy=0.026, dz=0.103), (0.05, 0.022, 0.006), M["polymer"])      # besleme dudagi
        pouch.box(offset_frame(F, dy=0.055, dz=0.03), (0.07, 0.004, 0.014), M["rubber"])        # lastik
        pouch.box(offset_frame(F, dy=0.054, dz=-0.03), (0.07, 0.004, 0.02), M["ranger_plain"])  # MOLLE kayisi
    for sgn in (-1, 1):  # yelek yanlarinda ilk yardim / el bombasi cepleri
        p, d = surf(z_s1 + 0.12, -90 + sgn * 52, 0.06)
        F = frame(p, d)
        pouch.box(offset_frame(F, dy=0.03), (0.07, 0.06, 0.10), M["ranger"] if pm is M["coyote"] else M["coyote"])
        pouch.box(offset_frame(F, dy=0.032, dz=0.055), (0.072, 0.062, 0.02), M["ranger_plain"])
    p, d = surf(z_s3 - 0.01, -90, 0.065)
    F = frame(p, d)
    pouch.box(offset_frame(F, dy=0.016), (0.17, 0.032, 0.075), pm)                               # idari cep
    pouch.box(offset_frame(F, dy=0.033, dz=0.031), (0.16, 0.004, 0.008), binding)                # fermuar
    p, d = surf(top - 0.04, -90, 0.065)
    F = frame(p, d)
    pouch.box(offset_frame(F, dy=0.002), (0.17, 0.006, 0.055), M["ranger_plain"])                # gogus cirt paneli
    pouch.box(offset_frame(F, dy=0.006, dx=0.04), (0.06, 0.004, 0.036), M["flag"])               # bayrak armasi
    pouch.box(offset_frame(F, dy=0.006, dx=-0.045), (0.05, 0.004, 0.03), acc)                    # sinif armasi
    # yan cepler
    if cfg["extra"] == "radio":
        p, d = surf(z_s2, 150, 0.05)
        F = frame(p, d)
        pouch.box(offset_frame(F, dy=0.03), (0.075, 0.055, 0.16), pm)
        pouch.box(offset_frame(F, dy=0.03, dz=0.09), (0.06, 0.045, 0.03), M["polymer"])
        pouch.cyl(F @ Vector((0.02, 0.03, 0.1)), F @ Vector((0.02, 0.03, 0.45)), 0.004, 0.003, M["rubber"], segs=6)
        p, d = surf(z_s3, -60, 0.06)
        pouch.box(offset_frame(frame(p, d), dy=0.015), (0.035, 0.03, 0.07), M["polymer"])        # PTT / telsiz tusu
    if cfg["extra"] == "ammo":
        for a in (-155, -25):
            p, d = surf(z_s1 + 0.03, a, 0.03)
            F = frame(p, d)
            pouch.box(offset_frame(F, dy=0.045), (0.14, 0.09, 0.14), M["ranger"])
            pouch.box(offset_frame(F, dy=0.05, dz=0.075), (0.145, 0.095, 0.02), M["ranger_plain"])
    if cfg["extra"] == "tools":
        for a in (-155, -25):
            p, d = surf(z_s1 + 0.05, a, 0.03)
            F = frame(p, d)
            pouch.box(offset_frame(F, dy=0.035), (0.10, 0.06, 0.12), M["coyote"])
        p, d = surf(z_s2, -62, 0.06)
        pouch.cyl(p + d * 0.03 + Vector((0, 0, -0.06)), p + d * 0.03 + Vector((0, 0, 0.08)), 0.008, 0.008, M["steel"], segs=6)
    p, d = surf(z_s2 + 0.04, 90, 0.06)
    F = frame(p, d)
    pouch.box(offset_frame(F, dy=0.035), (0.24, 0.06, 0.30), M["ranger"])                        # sirt paneli
    pouch.box(offset_frame(F, dy=0.07, dz=0.05), (0.18, 0.02, 0.14), pm)
    pouch.done(rig, "spine_03", bevel=0.006)

    # ---------------- palaska (koyu, MOLLE)
    belt = Mesh(rig.name + "_G_Belt", coll)
    zb = z_pel + 0.02
    belt.grid(ring(lin(zb - 0.03, zb + 0.03, 3), lin(-180, 180, 37)[:-1], 0.012), M["ranger"], closed=True, outward_hint=hint)
    belt.done(rig, "pelvis", solidify=0.016)
    bp = Mesh(rig.name + "_G_BeltPouches", coll)
    for a in (-55, -40, -140, -125):
        p, d = surf(zb, a, 0.05)
        F = frame(p, d)
        bp.box(offset_frame(F, dy=0.02, dz=-0.01), (0.04, 0.032, 0.09), pm)
        bp.box(offset_frame(F, dy=0.02, dz=0.045), (0.042, 0.034, 0.02), pm)
    p, d = surf(zb, 115, 0.05)
    bp.box(offset_frame(frame(p, d), dy=0.03, dz=-0.04), (0.13, 0.06, 0.12), M["ranger"])     # bosaltma cebi
    p, d = surf(zb, -90, 0.05)
    bp.box(offset_frame(frame(p, d), dy=0.012), (0.07, 0.02, 0.045), M["polymer"])           # toka
    bp.done(rig, "pelvis", bevel=0.005)

    # ---------------- bacaklar: kargo cepleri, sag uylukta kilif, sol uylukta sarjor cebi
    legs = Mesh(rig.name + "_G_LegGear", coll)
    for s, sgn in (("l", 1), ("r", -1)):
        th, kn = bh("thigh_" + s), bh("calf_" + s)
        zc = kn.z + (th.z - kn.z) * 0.45
        a_out = 0 if sgn > 0 else 180
        p, d = surf(zc, a_out - sgn * 30, 0.004, cxy=(th.x, kn.y + (th.y - kn.y) * 0.5))
        F = frame(p, d)
        legs.box(offset_frame(F, dy=0.012), (0.12, 0.025, 0.16), camo_cloth)                    # kargo cebi
        legs.box(offset_frame(F, dy=0.016, dz=0.07), (0.125, 0.03, 0.035), camo_cloth)          # kapak
    th = bh("thigh_r")
    p, d = surf(th.z - 0.15, 180 + 8, 0.03, cxy=(th.x, th.y))
    F = frame(p, d)
    legs.box(offset_frame(F, dy=0.03), (0.06, 0.05, 0.20), M["polymer"])                        # kilif
    legs.box(offset_frame(F, dy=0.034, dz=0.13) @ Matrix.Rotation(math.radians(-15), 4, "X"), (0.035, 0.03, 0.09), M["polymer"])
    for dz in (0.05, -0.05):
        legs.box(offset_frame(F, dy=0.002, dz=dz), (0.07, 0.012, 0.03), M["ranger_plain"])
    th = bh("thigh_l")
    p, d = surf(th.z - 0.17, -8, 0.03, cxy=(th.x, th.y))
    F = frame(p, d)
    legs.box(offset_frame(F, dy=0.03), (0.095, 0.05, 0.14), M["ranger"])                        # bacak sarjor cebi
    for dx in (-0.025, 0.025):
        legs.box(offset_frame(F, dy=0.03, dx=dx, dz=0.085), (0.04, 0.03, 0.03), M["polymer"])
    for dz in (0.03, -0.05):
        legs.box(offset_frame(F, dy=0.003, dz=dz), (0.10, 0.012, 0.03), M["ranger_plain"])
    legs.done(rig, "pelvis", bevel=0.004)

    for s in ("l", "r"):
        k = bh("calf_" + s)
        kp = Mesh(rig.name + f"_G_KneePad_{s}", coll)
        kp.grid(ring(lin(k.z - 0.06, k.z + 0.06, 5), lin(-90 - 55, -90 + 55, 9), 0.004, cxy=(k.x, k.y)), M["kneepad"],
                outward_hint=lambda p, k=k: Vector((k.x, k.y, p.z)))
        kp.done(rig, "calf_" + s, solidify=0.014)

    # ---------------- omuz armasi (sol kol)
    a0, a1 = bh("upperarm_l"), bt("upperarm_l")
    mid = a0.lerp(a1, 0.3)
    axis = (a1 - a0).normalized()
    out = Vector((1, 0, 0.6))
    out = (out - axis * out.dot(axis)).normalized()
    r = outer_hit(bvh_torso, mid, out) or 0.06
    patch = Mesh(rig.name + "_G_ShoulderPatch", coll)
    patch.box(frame(mid + out * (r + 0.004), out, up=axis), (0.07, 0.006, 0.05), acc)
    patch.done(rig, "upperarm_l", bevel=0.002)

    # combat shirt detaylari: kol ustu cepler (cirtli kapak), bilek cirtlari, dik yaka + fermuar
    for s_ in ("l", "r"):
        a0, a1 = bh("upperarm_" + s_), bt("upperarm_" + s_)
        axis = (a1 - a0).normalized()
        sx = 1 if s_ == "l" else -1
        out = Vector((sx, -0.35, 0.4))
        out = (out - axis * out.dot(axis)).normalized()
        mid = a0.lerp(a1, 0.42)
        r = outer_hit(bvh_torso, mid, out) or 0.06
        pk = Mesh(rig.name + f"_G_ArmPocket_{s_}", coll)
        F = frame(mid + out * (r + 0.006), out, up=axis)
        pk.box(F, (0.085, 0.012, 0.11), camo_cloth)
        pk.box(offset_frame(F, dy=0.006, dz=0.035), (0.075, 0.004, 0.045), M["ranger_plain"])   # cirt (arma yeri)
        pk.box(offset_frame(F, dy=0.003, dz=0.062), (0.09, 0.014, 0.012), camo_cloth)            # kapak
        l0, l1 = bh("lowerarm_" + s_), bt("lowerarm_" + s_)
        la = (l1 - l0).normalized()
        cuff = l0.lerp(l1, 0.86)
        o2 = Vector((0, -1, 0.3))
        o2 = (o2 - la * o2.dot(la)).normalized()
        r2 = outer_hit(bvh_torso, cuff, o2) or 0.035
        pk.box(frame(cuff + o2 * (r2 + 0.004), o2, up=la), (0.03, 0.006, 0.04), camo_cloth)       # manset cirti
        pk.done(rig, "upperarm_" + s_, bevel=0.003)
    nk = bh("neck_01")
    collar = Mesh(rig.name + "_G_Collar", coll)
    rows = []
    for z in lin(nk.z + 0.005, nk.z + 0.055, 3):
        row = []
        for a_ in lin(-180, 180, 25)[:-1]:
            dv = Vector((math.cos(math.radians(a_)), math.sin(math.radians(a_)), 0))
            c = Vector((nk.x, nk.y, z))
            rr = outer_hit(bvh_face, c, dv, maxd=0.2, gap=0.02) or 0.06
            row.append(c + dv * (rr + 0.012 + (z - nk.z) * 0.1))
        rows.append(row)
    collar.grid(rows, camo_cloth, closed=True, outward_hint=lambda p: Vector((nk.x, nk.y, p.z)))
    collar.done(rig, "neck_01", solidify=0.006)

    # ---------------- kask (kamuflaj kilifli high-cut) + kulaklik + NVG / maske
    hd = bh("head")
    hc = Vector((hd.x, hd.y + 0.012, hd.z + 0.072))
    eyes = next((c for c in rig.children if c.name.endswith(("high-poly", "low-poly"))), None)
    ebb = [eyes.matrix_world @ Vector(v) for v in eyes.bound_box]
    ec = sum(ebb, Vector()) / 8
    eye_front = min(v.y for v in ebb)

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
    for u in lin(0.0, 1.0, 12):
        rows.append([head_pt(max(u, 0.02) * theta_max(phi), phi, 0.018)[0] for phi in lin(-180, 180, 41)[:-1]])
    hel = Mesh(rig.name + "_G_Helmet", coll)
    hel.grid(rows, M["helmet"], closed=True, outward_hint=lambda p: hc)
    hel.done(rig, "head", solidify=0.014)

    hx = Mesh(rig.name + "_G_HelmetKit", coll)
    for phi in (0, 180):  # yan raylar
        p, d = head_pt(64, phi, 0.034)
        hx.box(frame(p, d), (0.11, 0.012, 0.022), M["polymer"])
    for th_, ph_, sz in ((10, 0, (0.055, 0.004, 0.04)), (40, 30, (0.05, 0.004, 0.035)), (40, 150, (0.05, 0.004, 0.035))):
        p, d = head_pt(th_, ph_, 0.031)
        hx.box(frame(p, d, up=Vector((0, -1, 0)) if th_ < 20 else Vector((0, 0, 1))), sz, M["coyote_plain"])  # cirt paneller
    p, d = head_pt(40, 30, 0.037)
    hx.box(frame(p, d), (0.035, 0.004, 0.022), acc)                    # sinif bandi
    p_m, d_m = head_pt(63, -90, 0.03)
    hx.box(frame(p_m, d_m), (0.055, 0.014, 0.045), M["polymer"])      # NVG yuvasi (shroud)
    p_cw, d_cw = head_pt(72, 90, 0.034)
    hx.box(frame(p_cw, d_cw), (0.11, 0.035, 0.06), M["ranger"])        # denge agirligi cebi
    p, d = head_pt(26, 110, 0.034)
    hx.box(frame(p, d), (0.03, 0.02, 0.025), M["polymer"])             # IR flasor
    if cfg["nvg"] == "quad_down":  # gozlerin onune indirilmis dortlu tup
        zc = ec.z + 0.004
        yb = eye_front - 0.03
        hx.box(Matrix.Translation((ec.x, yb, zc + 0.012)), (0.12, 0.03, 0.04), M["polymer"])       # govde
        hx.cyl(p_m + d_m * 0.01, Vector((ec.x, yb - 0.005, zc + 0.03)), 0.012, 0.012, M["polymer"], segs=8)  # kol
        for sx, yaw in ((-0.046, -10), (-0.016, 0), (0.016, 0), (0.046, 10)):
            dirv = Vector((math.sin(math.radians(yaw)), -1, 0)).normalized()
            a = Vector((ec.x + sx, yb - 0.012, zc))
            hx.cyl(a, a + dirv * 0.065, 0.0135, 0.0145, M["polymer"], segs=12)
            hx.cyl(a + dirv * 0.065, a + dirv * 0.068, 0.012, 0.012, M["glass"], segs=12)
    elif cfg["nvg"] == "dual_up":  # yukari kaldirilmis cift tup
        p, d = head_pt(52, -90, 0.06)
        fwd = Vector((0, -1, 0.5)).normalized()
        hx.box(frame(p, Vector((0, -1, 0))), (0.09, 0.03, 0.035), M["polymer"])
        for sx in (-0.03, 0.03):
            a = p + Vector((sx, -0.01, 0.0))
            hx.cyl(a, a + fwd * 0.085, 0.016, 0.017, M["polymer"], segs=12)
            hx.cyl(a + fwd * 0.085, a + fwd * 0.089, 0.0145, 0.0145, M["glass"], segs=12)
    # kulaklik kupalari + kafa bandi
    ez = hd.z + 0.065
    for sx in (-1, 1):
        d = Vector((sx, 0.05, 0)).normalized()
        c = Vector((hd.x, hd.y + 0.01, ez))
        r = outer_hit(bvh_head, c, d, maxd=0.3, gap=0.06) or 0.08
        pc = c + d * (r + 0.005)
        hx.cyl(pc, pc + d * 0.035, 0.046, 0.041, M["rubber"], segs=14)
        hx.cyl(pc + d * 0.035, pc + d * 0.04, 0.03, 0.028, M["ranger_plain"], segs=14)
        if sx < 0:  # mikrofon
            hx.cyl(pc + Vector((0, -0.02, -0.02)), Vector((ec.x - 0.03, eye_front - 0.01, ec.z - 0.085)), 0.003, 0.003, M["polymer"], segs=6)
    hx.done(rig, "head", bevel=0.003)

    if cfg["balaclava"]:  # kar maskesi: sadece goz yarigi acik, ust kisim kaskin altinda
        nk = bh("neck_01")
        zs = lin(nk.z + 0.03, hc.z + 0.05, 26)
        angs = lin(-180, 180, 37)[:-1]
        bal = Mesh(rig.name + "_G_Balaclava", coll)
        bm_ = bal.bm
        mi = bal._mi(M["knit"])
        grid = []
        for z in zs:
            row = []
            for a_ in angs:
                dv = Vector((math.cos(math.radians(a_)), math.sin(math.radians(a_)), 0))
                c = Vector((hd.x, hd.y + 0.015, z))
                hit, n_, i_, dist = bvh_face.ray_cast(c + dv * 0.3, -dv, 0.3)   # disaridan: yuzun en dis noktasi
                rr = (hit - c).length if hit is not None and (hit - c).length < 0.18 else None
                if rr is None:
                    rr = outer_hit(bvh_face, c, dv, maxd=0.2, gap=0.03) or 0.08
                row.append(bm_.verts.new(c + dv * (rr + 0.006)))
            grid.append(row)
        nc = len(angs)
        for i in range(len(zs) - 1):
            for j in range(nc):
                j2 = (j + 1) % nc
                zc = (zs[i] + zs[i + 1]) / 2
                ac = (angs[j] + angs[j] + 10) / 2
                if abs(zc - (ec.z + 0.003)) < 0.016 and -90 - 40 < ac < -90 + 40:
                    continue  # goz yarigi
                f = bm_.faces.new((grid[i][j], grid[i][j2], grid[i + 1][j2], grid[i + 1][j]))
                f.material_index = mi
                f.smooth = True
        bmesh.ops.recalc_face_normals(bm_, faces=bm_.faces)
        bal.done(rig, "head", solidify=0.004)
        if hair is not None:
            hair.hide_render = hair.hide_viewport = True

    if cfg["extra"] == "tools":  # sirtta kirici bar
        p, d = surf(z_s2 + 0.05, 90, 0.13)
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
