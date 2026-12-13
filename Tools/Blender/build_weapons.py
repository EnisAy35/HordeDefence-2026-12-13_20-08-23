"""HordeDefence - Sinif silahlari: model + Unity FBX (Operators.blend acikken calistir).

weapon_parts() (build_operator_gear.py) parcalarini kullanir; ozgun, genel tasarim (gercek bir modeli kopyalamaz).
  Rifleman    -> "carbine"  (holografik nisangah, on tutamak, fener)
  HeavyGunner -> "lmg"      (hafif makineli, cephane kesesi, katli iki ayak)
  Engineer    -> "sbr"      (kisa namlu, susturucu)
Eksen: Blender'da namlu +Y, ust +Z, orijin kabza -> Unity'de namlu +Z, ust +Y (bakeAxisConversion).
Cikti: Assets/Art/Weapons/SM_Weapon_<Sinif>.fbx  (materyal adlari HD_* : Unity tarafinda URP materyallerine eslenir)
"""
import os
import bpy
import bmesh
from mathutils import Vector, Matrix

ROOT = r"C:\Users\enisa\HordeDefence"
OUT = os.path.join(ROOT, "Assets", "Art", "Weapons")
KINDS = {"Rifleman": "carbine", "HeavyGunner": "lmg", "Engineer": "sbr"}

# gear script'inin yardimcilarini (weapon_parts, Mesh, weapon_matrix) yukle; ana kurulumu calistirma
src = open(os.path.join(ROOT, "Tools", "Blender", "build_operator_gear.py"), encoding="utf-8").read()
src = src.replace('result = {"geared": main()}', "")
G = {"__name__": "hd_gear"}
exec(compile(src, "build_operator_gear.py", "exec"), G)

MAT_NAMES = {"polymer": "HD_Polymer_Black", "fde": "HD_Polymer_FDE", "gunmetal": "HD_Gunmetal", "steel": "HD_Steel",
             "rubber": "HD_Rubber", "glass": "HD_LensGlass", "camo_plain": "HD_Multicam_Pouch"}


def mats():
    M = {}
    for k, n in MAT_NAMES.items():
        m = bpy.data.materials.get(n)
        if m is None:   # Operators.blend disinda: basit yer tutucu
            m = bpy.data.materials.new(n)
        M[k] = m
    return M


def build(cls, kind, M, coll):
    name = f"SM_Weapon_{cls}"
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    mesh = G["Mesh"](name, coll)
    W = G["weapon_matrix"](Vector((0, 0, 0)), Vector((0, 1, 0)), Vector((-1, 0, 0)))
    G["add_weapon"](mesh, kind, W, M)
    me = bpy.data.meshes.new(name)
    mesh.bm.normal_update()
    mesh.bm.to_mesh(me)
    mesh.bm.free()
    for m in mesh.mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    b = ob.modifiers.new("Bevel", "BEVEL")
    b.width, b.segments, b.limit_method = 0.0025, 1, "ANGLE"
    ob.location = (0, 0, 0)
    return ob


def export(ob):
    os.makedirs(OUT, exist_ok=True)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    path = os.path.join(OUT, ob.name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH"},
                             apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                             mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP", bake_anim=False)
    dg = bpy.context.evaluated_depsgraph_get()
    tris = sum(len(p.vertices) - 2 for p in ob.evaluated_get(dg).data.polygons)
    return path, tris


coll = bpy.data.collections.get("Weapons") or bpy.data.collections.new("Weapons")
if coll.name not in bpy.context.scene.collection.children:
    bpy.context.scene.collection.children.link(coll)
M = mats()
result = {"weapons": []}
for i, (cls, kind) in enumerate(KINDS.items()):
    ob = build(cls, kind, M, coll)
    path, tris = export(ob)
    ob.location = (2.6 + i * 0.6, 0, 1.0)   # sahnede yan yana sergile
    result["weapons"].append({"class": cls, "kind": kind, "fbx": path, "tris": tris,
                              "mats": [m.name for m in ob.data.materials], "dims": tuple(round(d, 3) for d in ob.dimensions)})
