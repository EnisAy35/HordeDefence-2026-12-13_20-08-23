"""HordeDefence - Gercekci operator askerler (Blender 5.x + MPFB 2.0.18 + MakeHuman CC0 asset paketi).

Asama 1: MPFB ile gercek oranli 3 erkek govdesi (game_engine rig), ten, goz, kas, sac, kiyafet.
Asama 2 (gear): ekipman ve kamuflaj materyalleri  -> build_operator_gear.py

Calistirma: Blender'da  exec(open(r"<bu dosya>", encoding="utf-8").read())
"""
import os
import bpy

from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
from bl_ext.user_default.mpfb.services.targetservice import TargetService

UD = LocationService.get_user_data()


def asset(*parts):
    p = os.path.join(UD, *parts)
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    return p


OPERATORS = {
    # anahtar: (x konumu, makro ayarlar, ten, goz, kas, sac)
    "Rifleman": dict(x=-1.3, macro=dict(gender=1.0, age=0.6, muscle=0.75, weight=0.55, height=0.59, proportions=0.6,
                                         race=dict(caucasian=0.9, african=0.05, asian=0.05)),
                     skin="middleage_caucasian_male", eyes="brownlight", brow="eyebrow001", hair="short02"),
    "HeavyGunner": dict(x=0.0, macro=dict(gender=1.0, age=0.5, muscle=0.92, weight=0.7, height=0.59, proportions=0.6,
                                          race=dict(caucasian=0.92, african=0.04, asian=0.04)),
                        skin="young_caucasian_male2", eyes="grey", brow="eyebrow006", hair="short02"),
    "Engineer": dict(x=1.3, macro=dict(gender=1.0, age=0.7, muscle=0.72, weight=0.55, height=0.585, proportions=0.6,
                                        race=dict(caucasian=0.9, african=0.05, asian=0.05)),
                     skin="young_caucasian_male", eyes="bluegreen", brow="eyebrow010", hair="short04"),
}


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


def build_operator(key, cfg, parent_coll):
    name = "OP_" + key
    clear_prefix(name)
    coll = bpy.data.collections.new(name)
    parent_coll.children.link(coll)

    basemesh = HumanService.create_human(scale=0.1, macro_detail_dict=cfg["macro"], feet_on_ground=True)
    basemesh.name = name + "_Body"
    rig = HumanService.add_builtin_rig(basemesh, "game_engine")
    rig.name = name
    rig.data.name = name + "_Rig"

    HumanService.set_character_skin(asset("skins", cfg["skin"], cfg["skin"] + ".mhmat"), basemesh,
                                    skin_type="ENHANCED_SSS", material_instances=False)
    eyes = HumanService.add_mhclo_asset(asset("eyes", "low-poly", "low-poly.mhclo"), basemesh, asset_type="Eyes",
                                        subdiv_levels=0, material_type="MAKESKIN")
    eye_img = bpy.data.images.load(asset("eyes", "materials", cfg["eyes"] + "_eye.png"), check_existing=True)
    for slot in eyes.material_slots:
        for n in slot.material.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image and "eye" in n.image.name.lower() and "normal" not in n.image.name.lower():
                n.image = eye_img
    for kind, fname in (("Eyebrows", os.path.join("eyebrows", cfg["brow"], cfg["brow"] + ".mhclo")),
                        ("Eyelashes", os.path.join("eyelashes", "eyelashes02", "eyelashes02.mhclo")),
                        ("Hair", os.path.join("hair", cfg["hair"], cfg["hair"] + ".mhclo"))):  # dis yok: agiz kapali, ~7k ucgen tasarruf
        HumanService.add_mhclo_asset(asset(fname), basemesh, asset_type=kind, subdiv_levels=0)
    for cl in ("male_casualsuit02", "shoes03"):
        HumanService.add_mhclo_asset(asset("clothes", cl, cl + ".mhclo"), basemesh, asset_type="Clothes", subdiv_levels=0)

    rig.location.x = cfg["x"]
    move_tree_to_collection(rig, coll)
    rig["hd_class"] = key
    return {"name": name, "children": [c.name for c in rig.children]}


def main():
    root = bpy.data.collections.get("HD_Operators") or bpy.data.collections.new("HD_Operators")
    if root.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(root)
    if getattr(bpy.context, "object", None) and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    return [build_operator(k, c, root) for k, c in OPERATORS.items()]


result = {"operators": main()}
