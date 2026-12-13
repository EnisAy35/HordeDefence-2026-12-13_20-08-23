"""HordeDefence - Operator optimizasyonu (build_operator_gear.py'den sonra calistir).

Yikici degil: modifier ekler, Unity'ye FBX export sirasinda uygulanir.
- Govde: kafa/boyun/eller korunarak %45'e decimate (kiyafet altindaki yuzler zaten MPFB maskesiyle silinik).
- Botlar: pantolon altinda kalan kisim cok -> %35 decimate.
- Uc gen sayimi raporu (asker basina, modifier'lar dahil).
"""
import bpy

KEEP = ("head", "neck_01", "hand_", "index_", "middle_", "ring_", "pinky_", "thumb_")


def add_decimate(ob, ratio, protect=False):
    for m in [m for m in ob.modifiers if m.name == "HD_Decimate"]:
        ob.modifiers.remove(m)
    d = ob.modifiers.new("HD_Decimate", "DECIMATE")
    d.ratio = ratio
    d.use_collapse_triangulate = False
    if protect:
        vg = ob.vertex_groups.get("HD_DecimateMask") or ob.vertex_groups.new(name="HD_DecimateMask")
        names = {g.index: g.name for g in ob.vertex_groups}
        idx = []
        for v in ob.data.vertices:
            keep = sum(g.weight for g in v.groups if names.get(g.group, "").startswith(KEEP))
            if keep < 0.3:
                idx.append(v.index)
        vg.add(idx, 1.0, "REPLACE")
        d.vertex_group = vg.name
        d.vertex_group_factor = 1.0
        d.invert_vertex_group = True  # Blender: grup agirligi korumadir -> tersle, sadece bas/eller korunur
    return d


def tri_report():
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for rig in [o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith("OP_")]:
        tot, objs, mats = 0, 0, set()
        for ob in bpy.data.objects:
            if ob.type == "MESH" and ob.parent == rig:
                eo = ob.evaluated_get(dg)
                me = eo.to_mesh()
                tot += sum(len(p.vertices) - 2 for p in me.polygons)
                objs += 1
                mats |= {s.material.name for s in ob.material_slots if s.material}
                eo.to_mesh_clear()
        out[rig.name] = {"tris": tot, "objects": objs, "materials": len(mats)}
    return out


def main():
    for rig in [o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith("OP_")]:
        for c in rig.children:
            if c.name.endswith("_Body"):
                add_decimate(c, 0.45, protect=True)
            elif "shoes" in c.name:
                add_decimate(c, 0.35)
    bpy.context.view_layer.update()
    return tri_report()


result = {"tris": main()}
