"""HordeDefence - 3 orijinal zombi (Blender 5.x + MPFB 2.0.18 + MakeHuman CC0 asset paketi).

MPFB ile gercek oranli govde (game_engine rig, askerlerle ayni iskelet -> Unity Humanoid + Mixamo animasyonlari),
sivil kiyafet; sonra "zombify": solgun gri-yesil ten, morluk, kan lekesi, kirli ve yirtik kiyafet (prosedurel).
Unity'ye aktarma: export_operators_unity.py, HD_PREFIX="ZB_" ile (bkz. dosya sonu).

Calistirma: Blender'da  exec(open(r"<bu dosya>", encoding="utf-8").read())
"""
import os
import random
import bmesh
import bpy

from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.locationservice import LocationService

UD = LocationService.get_user_data()


def asset(*parts):
    p = os.path.join(UD, *parts)
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    return p


ZOMBIES = {
    # zayif, kambur yurur tip
    "Walker": dict(x=-1.3, macro=dict(gender=1.0, age=0.75, muscle=0.35, weight=0.3, height=0.55, proportions=0.5,
                                      race=dict(caucasian=0.8, african=0.1, asian=0.1)),
                   skin="old_caucasian_male", eyes="grey", clothes=("male_casualsuit03", "shoes02"), seed=11),
    # iri, kasli is tulumlu
    "Brute": dict(x=0.0, macro=dict(gender=1.0, age=0.55, muscle=0.95, weight=0.85, height=0.68, proportions=0.6,
                                    race=dict(caucasian=0.5, african=0.4, asian=0.1)),
                  skin="middleage_african_male", eyes="brown", clothes=("male_worksuit01", "shoes05"), seed=23),
    # kadin, gunluk kiyafet
    "Female": dict(x=1.3, macro=dict(gender=0.0, age=0.5, muscle=0.45, weight=0.45, height=0.5, proportions=0.6,
                                     race=dict(caucasian=0.6, african=0.1, asian=0.3)),
                   skin="young_asian_female", eyes="lightblue", clothes=("female_sportsuit01", "shoes01"), seed=37),
    # genc, ince, atletik: hizli kosucu (zayif)
    "Runner": dict(x=2.6, macro=dict(gender=1.0, age=0.4, muscle=0.6, weight=0.25, height=0.6, proportions=0.6,
                                     race=dict(caucasian=0.2, african=0.7, asian=0.1)),
                   skin="young_african_male", eyes="brown", clothes=("male_casualsuit05", "shoes03"), seed=51),
    # sisman, orta yasli: yavas, dayanikli
    "Fat": dict(x=3.9, macro=dict(gender=1.0, age=0.62, muscle=0.3, weight=1.0, height=0.5, proportions=0.4,
                                  race=dict(caucasian=0.7, african=0.1, asian=0.2)),
                skin="middleage_caucasian_male", eyes="grey", clothes=("male_casualsuit06", "shoes06"), seed=67),
}
# Yalniz bazi turleri kurmak icin exec oncesi HD_ONLY = ["Runner", "Fat"] tanimla (bos sahnede export yalniz onlari yazar)
ONLY = globals().get("HD_ONLY")


def clear_prefix(prefix):
    for ob in [o for o in bpy.data.objects if o.name.startswith(prefix)]:
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in [c for c in bpy.data.collections if c.name.startswith(prefix)]:
        bpy.data.collections.remove(coll)


def move_tree_to_collection(root, coll):
    stack = [root]
    while stack:
        ob = stack.pop()
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        coll.objects.link(ob)
        stack.extend(ob.children)


def principled(mat):
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def zombify_material(mat, skin, seed):
    """Taban rengine: (ten) solgunlastir + morluk + kan; (kiyafet) kir + kan. Bake bu rengi dokuya yazar."""
    if not mat or not mat.use_nodes or mat.get("hd_zombified"):
        return
    nt = mat.node_tree
    bsdf = principled(mat)
    if bsdf is None:
        return
    inp = bsdf.inputs["Base Color"]
    if inp.is_linked:
        src = inp.links[0].from_socket
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = inp.default_value
        src = rgb.outputs[0]
    tc = nt.nodes.new("ShaderNodeTexCoord")

    def noise(scale, detail, ofs):
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.noise_dimensions = "4D"
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        w = next((i for i in n.inputs if i.name == "W"), None)
        if w is not None:
            w.default_value = seed + ofs
        nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
        return n

    def ramp(src_sock, a, b):
        r = nt.nodes.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position = a
        r.color_ramp.elements[1].position = b
        nt.links.new(src_sock, r.inputs["Fac"])
        return r.outputs["Color"]

    def mix(a, b_color, fac_sock, blend="MIX", fac_mul=1.0):
        m = nt.nodes.new("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = blend
        nt.links.new(a, m.inputs[6])
        m.inputs[7].default_value = b_color
        if fac_sock is None:
            m.inputs[0].default_value = fac_mul
        else:
            if fac_mul != 1.0:
                mm = nt.nodes.new("ShaderNodeMath")
                mm.operation = "MULTIPLY"
                mm.inputs[1].default_value = fac_mul
                nt.links.new(fac_sock, mm.inputs[0])
                fac_sock = mm.outputs[0]
            nt.links.new(fac_sock, m.inputs[0])
        return m.outputs[2]

    c = src
    if skin:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 0.2
        hsv.inputs["Value"].default_value = 0.85
        nt.links.new(c, hsv.inputs["Color"])
        c = hsv.outputs["Color"]
        c = mix(c, (0.52, 0.62, 0.46, 1), None, "MULTIPLY", 0.95)           # gri-yesil solgunluk
        mot = noise(7.0, 8.0, 1.0)                                           # benekli curume
        c = mix(c, (0.26, 0.30, 0.18, 1), ramp(mot.outputs["Fac"], 0.42, 0.68), "MULTIPLY", 0.85)
        vein = noise(22.0, 12.0, 7.0)                                        # damar / catlak
        c = mix(c, (0.20, 0.22, 0.28, 1), ramp(vein.outputs["Fac"], 0.6, 0.63), "MIX", 0.55)
        bru = noise(3.0, 4.0, 2.0)                                           # morluk
        c = mix(c, (0.25, 0.13, 0.24, 1), ramp(bru.outputs["Fac"], 0.58, 0.7), "MIX", 0.8)
        bld = noise(4.0, 10.0, 3.0)                                          # kurumus kan
        c = mix(c, (0.09, 0.006, 0.004, 1), ramp(bld.outputs["Fac"], 0.6, 0.65), "MIX", 0.95)
        bsdf.inputs["Roughness"].default_value = 0.55
    else:
        drt = noise(4.0, 8.0, 4.0)                                           # kir
        c = mix(c, (0.34, 0.28, 0.2, 1), ramp(drt.outputs["Fac"], 0.3, 0.7), "MULTIPLY", 0.95)
        c = mix(c, (0.45, 0.42, 0.38, 1), None, "MIX", 0.25)                 # solmus kumas
        bld = noise(2.5, 10.0, 5.0)                                          # kan lekeleri
        c = mix(c, (0.08, 0.005, 0.003, 1), ramp(bld.outputs["Fac"], 0.55, 0.6), "MIX", 0.95)
        bld2 = noise(14.0, 4.0, 6.0)                                         # sicrama
        c = mix(c, (0.1, 0.008, 0.004, 1), ramp(bld2.outputs["Fac"], 0.7, 0.72), "MIX", 0.8)
    nt.links.new(c, inp)
    mat["hd_zombified"] = True


def tear_clothes(ob, seed, amount=0.07):
    """Kiyafette rastgele yirtik delikler (kucuk yuzey yamalarini sil)."""
    rnd = random.Random(seed)
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    if len(bm.faces) < 50:
        bm.free()
        return 0
    kill = set()
    seeds = rnd.sample(list(bm.faces), max(3, int(len(bm.faces) * amount / 25)))
    for f in seeds:
        ring = {f}
        for _ in range(rnd.randint(1, 3)):
            ring |= {g for x in ring for e in x.edges for g in e.link_faces}
        kill |= ring
    bmesh.ops.delete(bm, geom=list(kill), context="FACES")
    bm.to_mesh(me)
    bm.free()
    return len(kill)


def build_zombie(key, cfg, parent_coll):
    name = "ZB_" + key
    clear_prefix(name)
    coll = bpy.data.collections.new(name)
    parent_coll.children.link(coll)

    basemesh = HumanService.create_human(scale=0.1, macro_detail_dict=cfg["macro"], feet_on_ground=True)
    basemesh.name = name + "_Body"
    rig = HumanService.add_builtin_rig(basemesh, "game_engine")
    rig.name = name
    rig.data.name = name + "_Rig"
    HumanService.set_character_skin(asset("skins", cfg["skin"], cfg["skin"] + ".mhmat"), basemesh,
                                    skin_type="MAKESKIN", material_instances=False)
    eyes = HumanService.add_mhclo_asset(asset("eyes", "low-poly", "low-poly.mhclo"), basemesh, asset_type="Eyes",
                                        subdiv_levels=0, material_type="MAKESKIN")
    eye_img = bpy.data.images.load(asset("eyes", "materials", cfg["eyes"] + "_eye.png"), check_existing=True)
    for slot in eyes.material_slots:
        for n in slot.material.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image and "eye" in n.image.name.lower() and "normal" not in n.image.name.lower():
                n.image = eye_img
    torn = 0
    for cl in cfg["clothes"]:
        ob = HumanService.add_mhclo_asset(asset("clothes", cl, cl + ".mhclo"), basemesh, asset_type="Clothes",
                                          subdiv_levels=0)
        # yirtik delikler kumasin ic yuzunu gosterdigi icin kullanilmiyor; yipranma kir/kan ile verilir
    rig.location.x = cfg["x"]
    move_tree_to_collection(rig, coll)
    rig["hd_class"] = key
    # zombify: govde (ten) ve kiyafet materyalleri, gozler de soluk
    for ob in rig.children:
        if ob.type != "MESH":
            continue
        is_skin = ob == basemesh
        is_eye = "eye" in ob.name.lower() and "brow" not in ob.name.lower()
        for slot in ob.material_slots:
            if slot.material is None:
                continue
            slot.material = slot.material.copy()
            slot.material.name = f"{name}_{slot.material.name.split('.')[0]}"
            zombify_material(slot.material, is_skin or is_eye, cfg["seed"])
    return {"name": name, "torn_faces": torn, "children": [c.name for c in rig.children]}


def main():
    root = bpy.data.collections.get("HD_Zombies") or bpy.data.collections.new("HD_Zombies")
    if root.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(root)
    if getattr(bpy.context, "object", None) and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    return [build_zombie(k, c, root) for k, c in ZOMBIES.items() if not ONLY or k in ONLY]


result = {"zombies": main()}
