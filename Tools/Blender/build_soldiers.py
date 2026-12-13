"""HordeDefence - Asker uretici (Blender 5.x).

Low-poly, segmentli (rigid skinning) 3 asker uretir: Piyade, Agir Silahci, Muhendis.
Hepsi ayni Unity-Humanoid uyumlu iskeleti paylasir. Silahlar ayri obje olarak
RightHand kemigine baglidir (Unity'de soket olarak kullanilacak).

Calistirma: Blender icinde  exec(open(r"<bu dosya>").read())  ya da Text Editor > Run Script.
Ayni isimli eski objeleri silip bastan kurar (idempotent).
"""
import math
import bpy
import bmesh
from mathutils import Matrix, Vector

# ---------------------------------------------------------------- palet
PALETTE = {
    "Skin_A":   (0.93, 0.72, 0.58),
    "Skin_B":   (0.70, 0.48, 0.32),
    "Skin_C":   (0.42, 0.27, 0.18),
    "Uniform":  (0.19, 0.24, 0.11),
    "UniformDk": (0.12, 0.15, 0.08),
    "Pants":    (0.16, 0.19, 0.10),
    "Vest":     (0.40, 0.35, 0.22),
    "VestDk":   (0.10, 0.11, 0.09),
    "HiVis":    (0.98, 0.45, 0.05),
    "Reflect":  (0.95, 0.90, 0.35),
    "Boot":     (0.13, 0.09, 0.06),
    "Belt":     (0.10, 0.10, 0.08),
    "Glove":    (0.12, 0.12, 0.11),
    "Gun":      (0.07, 0.07, 0.08),
    "Metal":    (0.32, 0.33, 0.35),
    "GunWood":  (0.35, 0.30, 0.20),
    "Eye":      (0.05, 0.05, 0.05),
    "Glass":    (0.15, 0.35, 0.45),
    "Acc_Green": (0.25, 0.75, 0.25),
    "Acc_Red":   (0.85, 0.15, 0.10),
    "Acc_Yellow": (1.00, 0.78, 0.05),
    "Ammo":     (0.25, 0.30, 0.18),
}


def get_mat(name):
    m = bpy.data.materials.get("HD_" + name)
    if m is None:
        m = bpy.data.materials.new("HD_" + name)
        m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    c = PALETTE[name]
    bsdf.inputs["Base Color"].default_value = (*c, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    if name in ("Metal", "Gun"):
        bsdf.inputs["Metallic"].default_value = 0.4
        bsdf.inputs["Roughness"].default_value = 0.5
    m.diffuse_color = (*c, 1.0)
    return m


# ---------------------------------------------------------------- iskelet
SHOULDER_Z = 1.42
ARM_ANGLE = math.radians(45)  # A-pose


def skeleton(bulk=1.0):
    """Kemik -> (head, tail, parent). Karakter -Y yonune bakar, sol = +X."""
    sx = 0.19 * bulk
    d = Vector((math.cos(ARM_ANGLE), 0, -math.sin(ARM_ANGLE)))
    sh = Vector((sx, 0, SHOULDER_Z))
    el = sh + d * 0.29
    wr = el + d * 0.26
    ha = wr + d * 0.12
    bones = {
        "Hips": ((0, 0, 0.95), (0, 0, 1.05), None),
        "Spine": ((0, 0, 1.05), (0, 0, 1.22), "Hips"),
        "Chest": ((0, 0, 1.22), (0, 0, 1.46), "Spine"),
        "Neck": ((0, 0, 1.46), (0, 0, 1.56), "Chest"),
        "Head": ((0, 0, 1.56), (0, 0, 1.84), "Neck"),
    }
    for side, s in (("Left", 1), ("Right", -1)):
        m = Vector((s, 1, 1))
        mul = lambda v: Vector((v.x * m.x, v.y, v.z))
        bones[side + "Shoulder"] = ((0.04 * s, 0, SHOULDER_Z), tuple(mul(sh)), "Chest")
        bones[side + "UpperArm"] = (tuple(mul(sh)), tuple(mul(el)), side + "Shoulder")
        bones[side + "LowerArm"] = (tuple(mul(el)), tuple(mul(wr)), side + "UpperArm")
        bones[side + "Hand"] = (tuple(mul(wr)), tuple(mul(ha)), side + "LowerArm")
        bones[side + "UpperLeg"] = ((0.10 * s, 0, 0.92), (0.10 * s, -0.01, 0.52), "Hips")
        bones[side + "LowerLeg"] = ((0.10 * s, -0.01, 0.52), (0.10 * s, 0, 0.10), side + "UpperLeg")
        bones[side + "Foot"] = ((0.10 * s, 0, 0.10), (0.10 * s, -0.13, 0.03), side + "LowerLeg")
        bones[side + "Toes"] = ((0.10 * s, -0.13, 0.03), (0.10 * s, -0.20, 0.03), side + "Foot")
    return bones


# ---------------------------------------------------------------- geometri yardimcilari
class Builder:
    def __init__(self, bone_names):
        self.bm = bmesh.new()
        self.deform = self.bm.verts.layers.deform.verify()
        self.bone_index = {n: i for i, n in enumerate(bone_names)}
        self.mats = []

    def _mat_index(self, name):
        if name not in self.mats:
            self.mats.append(name)
        return self.mats.index(name)

    def _finish(self, verts, bone, mat):
        bi = self.bone_index[bone]
        mi = self._mat_index(mat)
        vs = set(verts)
        for v in verts:
            v[self.deform][bi] = 1.0
        for f in {f for v in verts for f in v.link_faces}:
            if all(v in vs for v in f.verts):
                f.material_index = mi
                f.smooth = False

    @staticmethod
    def _align(p0, p1):
        """Z eksenini p0->p1 yonune hizalayan matris, merkez ortada."""
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        return Matrix.Translation((p0 + p1) / 2) @ rot, d.length

    def box(self, center, size, bone, mat, rot=(0, 0, 0), taper=1.0):
        M = Matrix.Translation(center) @ Matrix.LocRotScale(None, _euler(rot), None) @ Matrix.Diagonal((*size, 1))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        verts = r["verts"]
        if taper != 1.0:
            top = [v for v in verts if (M.inverted() @ v.co).z > 0]
            c = sum((v.co for v in top), Vector()) / len(top)
            for v in top:
                v.co = c + (v.co - c) * taper
        self._finish(verts, bone, mat)
        return verts

    def box_between(self, p0, p1, w, d, bone, mat, taper=1.0):
        M, L = self._align(p0, p1)
        M = M @ Matrix.Diagonal((w, d, L, 1))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        verts = r["verts"]
        if taper != 1.0:
            Mi = M.inverted()
            top = [v for v in verts if (Mi @ v.co).z > 0]
            c = sum((v.co for v in top), Vector()) / len(top)
            for v in top:
                v.co = c + (v.co - c) * taper
        self._finish(verts, bone, mat)
        return verts

    def cyl(self, p0, p1, r0, r1, bone, mat, segs=8):
        M, L = self._align(p0, p1)
        r = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs,
                                  radius1=r0, radius2=r1, depth=L, matrix=M)
        self._finish(r["verts"], bone, mat)

    def ball(self, center, scale, bone, mat, subdiv=1):
        M = Matrix.Translation(center) @ Matrix.Diagonal((*scale, 1))
        r = bmesh.ops.create_icosphere(self.bm, subdivisions=subdiv, radius=1.0, matrix=M)
        self._finish(r["verts"], bone, mat)

    def to_object(self, name, collection):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(get_mat(m))
        ob = bpy.data.objects.new(name, me)
        collection.objects.link(ob)
        return ob


def _euler(rot):
    from mathutils import Euler
    return Euler([math.radians(a) for a in rot])


def lerp(a, b, t):
    return Vector(a).lerp(Vector(b), t)


# ---------------------------------------------------------------- karakter
CLASSES = {
    "Rifleman": dict(label="Piyade", skin="Skin_A", accent="Acc_Green", vest="Vest", bulk=1.0,
                     weapon="rifle", pack="Vest"),
    "HeavyGunner": dict(label="AgirSilahci", skin="Skin_C", accent="Acc_Red", vest="VestDk", bulk=1.12,
                        weapon="hmg", pack="Ammo"),
    "Engineer": dict(label="Muhendis", skin="Skin_B", accent="Acc_Yellow", vest="HiVis", bulk=1.0,
                     weapon="smg", pack="HiVis"),
}


def build_body(b, bones, cfg):
    k = cfg["bulk"]
    skin, acc, vest = cfg["skin"], cfg["accent"], cfg["vest"]
    H = lambda n: Vector(bones[n][0])
    T = lambda n: Vector(bones[n][1])

    # govde
    b.box((0, 0, 0.96), (0.34 * k, 0.21 * k, 0.17), "Hips", "Pants")
    b.box((0, 0, 1.04), (0.36 * k, 0.23 * k, 0.05), "Hips", "Belt")
    b.box((0, 0, 1.13), (0.32 * k, 0.20 * k, 0.16), "Spine", "Uniform")
    b.box((0, 0, 1.33), (0.40 * k, 0.23 * k, 0.26), "Chest", "Uniform", taper=1.05)
    b.box((0, -0.005, 1.28), (0.43 * k, 0.28 * k, 0.30), "Chest", vest)
    # yelek cepleri
    for x in (-0.12, 0.0, 0.12):
        b.box((x * k, -0.15 * k, 1.20), (0.09, 0.05, 0.10), "Chest", "VestDk" if vest != "VestDk" else "Belt")
    if cfg["vest"] == "HiVis":  # reflektor seritler
        b.box((0, -0.006, 1.22), (0.44, 0.285, 0.035), "Chest", "Reflect")
        b.box((0, -0.006, 1.36), (0.44, 0.285, 0.035), "Chest", "Reflect")
    # sirt cantasi
    if cfg["pack"] == "Ammo":
        b.box((0, 0.20 * k, 1.27), (0.32, 0.16, 0.28), "Chest", "Ammo")
        b.box((0, 0.20 * k, 1.42), (0.34, 0.17, 0.03), "Chest", "Metal")
    elif cfg["pack"] == "HiVis":  # alet cantasi + anahtar
        b.box((0, 0.19, 1.28), (0.30, 0.14, 0.30), "Chest", "Uniform")
        b.box((0, 0.27, 1.22), (0.26, 0.06, 0.12), "Chest", "HiVis")
        b.box_between((0.10, 0.27, 1.32), (-0.08, 0.27, 1.58), 0.03, 0.02, "Chest", "Metal")
        b.box((-0.09, 0.27, 1.59), (0.09, 0.025, 0.05), "Chest", "Metal", rot=(0, 35, 0))
    else:
        b.box((0, 0.18, 1.30), (0.28, 0.13, 0.30), "Chest", "UniformDk")
        b.box((0, 0.18, 1.48), (0.29, 0.14, 0.06), "Chest", "Pants")  # yatak rulosu

    # boyun + kafa
    b.cyl(H("Neck"), T("Neck"), 0.06, 0.055, "Neck", skin)
    b.box((0, -0.01, 1.67), (0.22, 0.23, 0.23), "Head", skin, taper=0.92)
    b.box((0, -0.135, 1.655), (0.045, 0.04, 0.06), "Head", skin)          # burun
    for x in (-0.055, 0.055):
        b.box((x, -0.125, 1.70), (0.035, 0.02, 0.03), "Head", "Eye")        # gozler
    b.box((0, -0.115, 1.60), (0.12, 0.02, 0.015), "Head", "Eye")              # agiz
    for x in (-0.115, 0.115):
        b.box((x, 0.0, 1.67), (0.03, 0.06, 0.07), "Head", skin)              # kulak

    # kask
    b.ball((0, 0, 1.765), (0.155, 0.165, 0.115), "Head", "UniformDk", subdiv=1)
    b.cyl((0, 0, 1.735), (0, 0, 1.765), 0.165, 0.16, "Head", "UniformDk", segs=10)
    b.cyl((0, 0, 1.765), (0, 0, 1.795), 0.158, 0.150, "Head", acc, segs=10)    # sinif bandi
    if cfg["label"] == "Muhendis":  # gozluk
        b.box((0, -0.12, 1.80), (0.20, 0.06, 0.05), "Head", "Glass", rot=(-25, 0, 0))
        b.box((0, -0.10, 1.80), (0.24, 0.03, 0.02), "Head", "Belt")
    if cfg["label"] == "AgirSilahci":  # kulaklik / boyun korumasi
        b.box((0, 0.10, 1.66), (0.26, 0.06, 0.12), "Head", "UniformDk")

    for side in ("Left", "Right"):
        s = 1 if side == "Left" else -1
        # omuz + kollar
        b.ball(H(side + "UpperArm") + Vector((-0.01 * s, 0, 0.0)), (0.085 * k, 0.085 * k, 0.08 * k), side + "UpperArm", "Uniform")
        b.cyl(H(side + "UpperArm"), T(side + "UpperArm"), 0.068 * k, 0.058 * k, side + "UpperArm", "Uniform")
        if cfg["label"] == "AgirSilahci":
            b.box_between(H(side + "UpperArm") + Vector((0, 0, 0.03)), lerp(H(side + "UpperArm"), T(side + "UpperArm"), 0.45) + Vector((0, 0, 0.03)),
                          0.16, 0.17, side + "UpperArm", "VestDk")
        b.box_between(lerp(H(side + "LowerArm"), T(side + "LowerArm"), -0.1), lerp(H(side + "LowerArm"), T(side + "LowerArm"), 0.35),
                      0.13 * k, 0.13 * k, side + "LowerArm", "UniformDk")                        # kivrik kol
        b.cyl(H(side + "LowerArm"), T(side + "LowerArm"), 0.055 * k, 0.046, side + "LowerArm", skin)
        glove = "Glove" if cfg["label"] != "Piyade" else skin
        b.box_between(H(side + "Hand"), T(side + "Hand"), 0.06, 0.09, side + "Hand", glove)
        # bacaklar
        b.cyl(H(side + "UpperLeg"), T(side + "UpperLeg"), 0.09 * k, 0.072 * k, side + "UpperLeg", "Pants")
        b.box((0.10 * s, -0.035, 0.80), (0.10, 0.06, 0.10), side + "UpperLeg", "UniformDk")   # yan cep
        b.cyl(H(side + "LowerLeg"), lerp(H(side + "LowerLeg"), T(side + "LowerLeg"), 0.7), 0.07 * k, 0.06, side + "LowerLeg", "Pants")
        b.box((0.10 * s, -0.07, 0.50), (0.10, 0.04, 0.11), side + "LowerLeg", "VestDk")       # dizlik
        b.cyl(lerp(H(side + "LowerLeg"), T(side + "LowerLeg"), 0.6), T(side + "LowerLeg") + Vector((0, 0, 0.02)), 0.068, 0.066, side + "LowerLeg", "Boot")
        b.box((0.10 * s, -0.04, 0.055), (0.11, 0.24, 0.11), side + "Foot", "Boot", taper=0.9)
        b.box((0.10 * s, -0.04, 0.008), (0.115, 0.25, 0.018), side + "Foot", "Belt")          # taban
    # kemerdeki cepler
    for x in (-0.15, 0.15):
        b.box((x * k, -0.06, 1.02), (0.07, 0.08, 0.08), "Hips", "VestDk" if cfg["label"] != "Muhendis" else "HiVis")


# ---------------------------------------------------------------- silahlar (yerel: kabza orijinde, namlu -Y)
def build_weapon(kind, b):
    bone = "RightHand"
    if kind == "rifle":
        b.box((0, -0.10, 0.05), (0.05, 0.36, 0.08), bone, "Gun")
        b.cyl((0, -0.28, 0.06), (0, -0.58, 0.06), 0.013, 0.013, bone, "Metal", segs=6)
        b.box((0, -0.33, 0.055), (0.045, 0.14, 0.05), bone, "GunWood")        # el kundagi
        b.box((0, 0.19, 0.03), (0.04, 0.20, 0.08), bone, "GunWood", taper=1.2)  # dipcik
        b.box((0, -0.15, -0.045), (0.035, 0.06, 0.13), bone, "Gun", rot=(15, 0, 0))  # sarjor
        b.box((0, 0.0, -0.03), (0.035, 0.045, 0.09), bone, "Gun", rot=(-15, 0, 0))   # kabza
        b.cyl((0, -0.02, 0.115), (0, -0.20, 0.115), 0.02, 0.02, bone, "Gun", segs=6)  # durbun
    elif kind == "hmg":
        b.box((0, -0.10, 0.06), (0.09, 0.50, 0.12), bone, "Gun")
        b.cyl((0, -0.35, 0.07), (0, -0.62, 0.07), 0.035, 0.035, bone, "Metal", segs=8)  # namlu ceketi
        b.cyl((0, -0.62, 0.07), (0, -0.85, 0.07), 0.018, 0.018, bone, "Gun", segs=6)
        b.box((0, 0.23, 0.04), (0.06, 0.18, 0.10), bone, "Gun")
        b.box((0.08, -0.12, 0.03), (0.10, 0.14, 0.12), bone, "Ammo")                    # cephane kutusu
        b.box_between((0, -0.08, 0.13), (0, -0.22, 0.13), 0.02, 0.06, bone, "Metal")    # tasima sapi
        b.box((0, 0.0, -0.04), (0.04, 0.05, 0.10), bone, "Gun", rot=(-15, 0, 0))
        b.box_between((0.03, -0.55, 0.04), (0.08, -0.60, -0.14), 0.015, 0.015, bone, "Metal")  # iki ayak
        b.box_between((-0.03, -0.55, 0.04), (-0.08, -0.60, -0.14), 0.015, 0.015, bone, "Metal")
    elif kind == "smg":
        b.box((0, -0.06, 0.04), (0.045, 0.26, 0.07), bone, "Gun")
        b.cyl((0, -0.19, 0.05), (0, -0.30, 0.05), 0.014, 0.014, bone, "Metal", segs=6)
        b.box((0, -0.06, -0.07), (0.03, 0.045, 0.16), bone, "Gun")                     # uzun sarjor
        b.box((0, 0.03, -0.02), (0.035, 0.04, 0.08), bone, "Gun", rot=(-15, 0, 0))
        b.box_between((0, 0.07, 0.05), (0, 0.24, 0.02), 0.015, 0.05, bone, "Metal")     # tel dipcik


# ---------------------------------------------------------------- montaj
def clear_old(prefix):
    for ob in [o for o in bpy.data.objects if o.name.startswith(prefix)]:
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Armature):
                bpy.data.armatures.remove(data)


def build_soldier(key, x_offset, root_coll):
    cfg = CLASSES[key]
    name = "SOL_" + key
    clear_old(name)
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if coll.name not in root_coll.children:
        root_coll.children.link(coll)

    bones = skeleton(cfg["bulk"])
    order = list(bones.keys())

    # iskelet
    arm = bpy.data.armatures.new(name + "_Rig")
    arm_ob = bpy.data.objects.new(name, arm)
    coll.objects.link(arm_ob)
    bpy.context.view_layer.objects.active = arm_ob
    bpy.ops.object.mode_set(mode="EDIT")
    for n in order:
        h, t, p = bones[n]
        eb = arm.edit_bones.new(n)
        eb.head, eb.tail = h, t
        eb.roll = 0.0
        if p:
            eb.parent = arm.edit_bones[p]
            eb.use_connect = (Vector(arm.edit_bones[p].tail) - Vector(h)).length < 1e-4
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.display_type = "STICK"
    arm_ob.show_in_front = True

    # govde mesh
    b = Builder(order)
    build_body(b, bones, cfg)
    body = b.to_object(name + "_Body", coll)
    for n in order:
        body.vertex_groups.new(name=n)
    body.parent = arm_ob
    mod = body.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_ob

    # silah: RightHand kemigine bagli ayri obje
    wb = Builder(order)
    build_weapon(cfg["weapon"], wb)
    weapon = wb.to_object(name + "_Weapon_" + cfg["weapon"], coll)
    for n in order:
        weapon.vertex_groups.new(name=n)
    # silahi elin icine yerlestir: kabza el kemiginin ortasinda, namlu ileri (-Y)
    hand_mid = lerp(bones["RightHand"][0], bones["RightHand"][1], 0.45)
    weapon.parent = arm_ob
    weapon.parent_type = "BONE"
    weapon.parent_bone = "RightHand"
    pb = arm_ob.pose.bones["RightHand"]
    bone_mat = arm_ob.matrix_world @ pb.bone.matrix_local
    # kemik parent'i kuyruga gore calisir
    tail_mat = bone_mat.copy()
    tail_mat.translation = arm_ob.matrix_world @ Vector(bones["RightHand"][1])
    weapon.matrix_parent_inverse = tail_mat.inverted()
    weapon.location = hand_mid
    weapon.rotation_euler = (0, 0, 0)

    arm_ob.location.x = x_offset
    arm_ob["hd_class"] = cfg["label"]
    tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
    wtris = sum(len(p.vertices) - 2 for p in weapon.data.polygons)
    return {"name": name, "body_tris": tris, "weapon_tris": wtris, "bones": len(order)}


def main():
    scene = bpy.context.scene
    root = bpy.data.collections.get("HD_Soldiers") or bpy.data.collections.new("HD_Soldiers")
    if root.name not in scene.collection.children:
        scene.collection.children.link(root)
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    out = []
    for key, x in (("Rifleman", -1.5), ("HeavyGunner", 0.0), ("Engineer", 1.5)):
        out.append(build_soldier(key, x, root))
    return out


result = {"soldiers": main()}
