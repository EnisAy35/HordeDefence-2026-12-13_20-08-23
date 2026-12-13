"""Onizleme sahnesi + render (zemin, 3 nokta isik, kamera). Blender'da exec ile calistir.
render_shots(prefix, shots) -> PNG yollarini dondurur.
"""
import math
import bpy
import bmesh
from mathutils import Vector

PREVIEW_DIR = r"C:\Users\enisa\HordeDefence\ArtSource\Previews"


def ensure_stage():
    sc = bpy.context.scene
    coll = bpy.data.collections.get("PRV_Stage") or bpy.data.collections.new("PRV_Stage")
    if coll.name not in sc.collection.children:
        sc.collection.children.link(coll)

    if "PRV_Ground" not in bpy.data.objects:
        me = bpy.data.meshes.new("PRV_Ground")
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=12)
        bm.to_mesh(me)
        bm.free()
        g = bpy.data.objects.new("PRV_Ground", me)
        coll.objects.link(g)
        m = bpy.data.materials.new("PRV_Ground")
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.20, 0.20, 0.21, 1)
        b.inputs["Roughness"].default_value = 0.9
        me.materials.append(m)

    def light(name, kind, energy, loc, rot, size=1.0, color=(1, 1, 1)):
        ob = bpy.data.objects.get(name)
        if ob is None:
            ld = bpy.data.lights.new(name, kind)
            ob = bpy.data.objects.new(name, ld)
            coll.objects.link(ob)
        ob.data.energy = energy
        ob.data.color = color
        if kind == "AREA":
            ob.data.size = size
        ob.location = loc
        ob.rotation_euler = [math.radians(a) for a in rot]
        return ob

    light("PRV_Key", "AREA", 420, (3.0, -3.5, 3.8), (50, 0, 40), size=2.5, color=(1.0, 0.96, 0.9))
    light("PRV_Fill", "AREA", 160, (-4.0, -2.5, 2.2), (70, 0, -60), size=3.0, color=(0.85, 0.9, 1.0))
    light("PRV_Rim", "AREA", 450, (0.5, 4.0, 3.0), (-55, 0, 180), size=2.0)

    cam = bpy.data.objects.get("PRV_Camera")
    if cam is None:
        cam = bpy.data.objects.new("PRV_Camera", bpy.data.cameras.new("PRV_Camera"))
        coll.objects.link(cam)
    sc.camera = cam

    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.16, 0.17, 0.18, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.25

    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1000
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    try:
        sc.eevee.use_shadows = True
        sc.eevee.use_raytracing = True
    except AttributeError:
        pass
    return cam


def aim(cam, loc, target, lens):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens


DEFAULT_SHOTS = {
    "front": ((0, -6.0, 1.15), (0, 0, 0.95), 42),
    "threequarter": ((3.6, -4.6, 1.9), (0, 0, 0.92), 42),
    "rts": ((0, -6.5, 7.5), (0, 0, 0.6), 45),
}


def render_shots(prefix, shots=None):
    cam = ensure_stage()
    sc = bpy.context.scene
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE":
            ob.hide_render = True
    out = []
    for k, (l, t, f) in (shots or DEFAULT_SHOTS).items():
        aim(cam, l, t, f)
        sc.render.filepath = f"{PREVIEW_DIR}\\{prefix}_{k}.png"
        bpy.ops.render.render(write_still=True)
        out.append(sc.render.filepath)
    return out
