"""HordeDefence - Operatorleri Unity'ye aktar (build_operators -> build_operator_gear -> optimize_operators'tan sonra).

Her asker icin:
  1. Govde + kiyafet + ekipman, modifier'lar uygulanmis halde (shape key, maske, decimate, solidify, bevel) kopyalanir.
     Kemige bagli ekipman, o kemige %100 agirlikla skin'lenir.
  2. Hepsi tek SkinnedMesh'e birlestirilir (sac kartlari / kas / kirpik haric: alfa gerektirir, kask altinda).
  3. Yeni UV (BakeUV) acilir, tum prosedurel materyaller tek 2048^2 BaseColor dokusuna bake edilir (Cycles, sadece renk).
  4. Tek materyal, tek UV ile FBX: Assets/Art/Characters/Operators/SK_Operator_<Sinif>.fbx  (+ Textures/T_Operator_<Sinif>_BaseColor.png)
Kaynak .blend'e dokunmaz (gecici objeler silinir).
"""
import os
import bpy
from mathutils import Matrix

# Zombiler icin: exec oncesi HD_PREFIX="ZB_", HD_NAME="Zombie", HD_OUT=...Characters\Zombies tanimla
OUT = globals().get("HD_OUT", r"C:\Users\enisa\HordeDefence\Assets\Art\Characters\Operators")
PREFIX = globals().get("HD_PREFIX", "OP_")
NAME = globals().get("HD_NAME", "Operator")
TEX_RES = 2048
SKIP = ("eyebrow", "eyelashes", "short", "afro", "long", "bob", "braid", "ponytail")


def baked_copy(ob, coll, dg):
    """Armature haric tum modifier'lari uygulanmis kopya (dunya koordinatlarinda)."""
    arm = [m for m in ob.modifiers if m.type == "ARMATURE"]
    for m in arm:
        m.show_viewport = m.show_render = False
    dg.update()
    eo = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(eo, preserve_all_data_layers=True, depsgraph=dg)
    for m in arm:
        m.show_viewport = m.show_render = True
    me.transform(ob.matrix_world)
    nob = bpy.data.objects.new(ob.name + "_bake", me)
    coll.objects.link(nob)
    if ob.parent_type == "BONE" and ob.parent_bone:
        vg = nob.vertex_groups.new(name=ob.parent_bone)
        vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    # yardimci (helper) gruplari ve silme gruplari Unity'ye gitmesin
    for g in list(nob.vertex_groups):
        if g.name.startswith(("helper", "joint", "Delete.", "HD_Decimate", "body", "HelperGeometry", "JointCubes", "Left", "Mid", "Right")):
            nob.vertex_groups.remove(g)
    return nob


def bake_basecolor(ob, img):
    """Tum materyallerin taban rengini (isiksiz) BakeUV'deki tek dokuya yaz."""
    added = []
    for slot in ob.material_slots:
        m = slot.material
        if not m or not m.use_nodes:
            continue
        n = m.node_tree.nodes.new("ShaderNodeTexImage")
        n.image = img
        m.node_tree.nodes.active = n
        added.append((m, n))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception:
        sc.cycles.device = "CPU"
    sc.cycles.samples = 4
    sc.render.bake.margin = 6
    sc.render.bake.use_pass_direct = False
    sc.render.bake.use_pass_indirect = False
    sc.render.bake.use_pass_color = True
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=6, use_clear=True)
    for m, n in added:
        m.node_tree.nodes.remove(n)


def export_one(rig, coll, dg):
    key = rig.get("hd_class", rig.name.replace(PREFIX, ""))
    srcs = [c for c in rig.children if c.type == "MESH" and not c.hide_render
            and not any(k in c.name.split(".")[-1] for k in SKIP)]
    parts = [baked_copy(o, coll, dg) for o in srcs]

    base = next(p for p in parts if p.name.endswith("_Body_bake"))
    with bpy.context.temp_override(active_object=base, selected_editable_objects=parts, selected_objects=parts):
        bpy.ops.object.join()
    ob = base
    ob.name = f"SK_{NAME}_{key}"
    ob.data.name = ob.name
    # rig uzayina al (rig orijini = ayak arasi zemin)
    ob.data.transform(rig.matrix_world.inverted())
    ob.matrix_world = rig.matrix_world.copy()
    ob.parent = rig
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    am = ob.modifiers.new("Armature", "ARMATURE")
    am.object = rig
    ob.data.shape_keys and None

    # UV: orijinal UVMap render icin kalir (MPFB dokulari), BakeUV hedef
    uvs = ob.data.uv_layers
    if "UVMap" not in uvs:
        uvs.new(name="UVMap")
    bake_uv = uvs.new(name="BakeUV")
    uvs["UVMap"].active_render = True
    uvs.active = bake_uv
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004, area_weight=0.0, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")

    img = bpy.data.images.get(f"T_{NAME}_{key}_BaseColor")
    if img:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(f"T_{NAME}_{key}_BaseColor", TEX_RES, TEX_RES, alpha=False)
    bake_basecolor(ob, img)
    tex_path = os.path.join(OUT, "Textures", f"T_{NAME}_{key}_BaseColor.png")
    img.filepath_raw = tex_path
    img.file_format = "PNG"
    img.save()

    # tek materyal, tek UV
    mat = bpy.data.materials.get(f"M_{NAME}_{key}") or bpy.data.materials.new(f"M_{NAME}_{key}")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tn = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None) or nt.nodes.new("ShaderNodeTexImage")
    tn.image = img
    nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.8
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    uvs.remove(uvs["UVMap"])
    for u in [u for u in uvs if u.name != "BakeUV"]:
        uvs.remove(u)
    uvs["BakeUV"].name = "UVMap"
    for p in ob.data.polygons:
        p.material_index = 0

    # FBX: rig orijinde, sadece rig + mesh
    old_loc, old_rot = rig.location.copy(), rig.rotation_euler.copy()
    rig.location = (0, 0, 0)
    rig.rotation_euler.z += 3.14159265  # Unity'de ileri yon +Z olsun (MPFB -Y'ye bakar)
    bpy.context.view_layer.update()
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    rig.select_set(True)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = rig
    path = os.path.join(OUT, f"SK_{NAME}_{key}.fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                             add_leaf_bones=False, use_armature_deform_only=True, bake_anim=False,
                             mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP")
    rig.location, rig.rotation_euler = old_loc, old_rot
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    nverts = len(ob.data.vertices)
    bpy.data.objects.remove(ob, do_unlink=True)
    return {"key": key, "fbx": path, "tex": tex_path, "tris": tris, "verts": nverts, "parts": len(parts)}


def main():
    if getattr(bpy.context, "object", None) and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    os.makedirs(os.path.join(OUT, "Textures"), exist_ok=True)
    coll = bpy.data.collections.get("HD_Export") or bpy.data.collections.new("HD_Export")
    if coll.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(coll)
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    engine = bpy.context.scene.render.engine
    for rig in [o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith(PREFIX)]:
        out.append(export_one(rig, coll, dg))
    for o in list(coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(coll)
    bpy.context.scene.render.engine = engine
    return out


result = {"exported": main()}
