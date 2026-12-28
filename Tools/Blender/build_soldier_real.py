"""HordeDefence - gercekci uniforma denemesi (yalniz Rifleman).

  blender -b -P build_soldier_real.py -- build <cikti> [--res 2048]
  blender -b -P build_soldier_real.py -- shots <cikti png oneki> <fbx> <doku klasoru> [gorunum,...] [--pose stand|raise|aim|kneel|run] [--res 700]

Kaynak dosyalar yalniz okunur; Assets altina yazilmaz.
"""
import math, os, sys
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


# ================================================================ poz (dunya eksenlerinde, FBX rig'i -Y'ye bakar hale getirilir)
def rot(rig, bone, axis, deg):
    """Kemigi basi etrafinda armatur uzayinda dondur; cocuklar izler."""
    pb = rig.pose.bones[bone]; R = Matrix.Rotation(math.radians(deg), 4, Vector(axis)); h = pb.matrix.translation.copy()
    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb.matrix; bpy.context.view_layer.update()


def aim(rig, bone, child, d):
    """Kemigi (basindan cocugunun basina) verilen yone cevir."""
    pb = rig.pose.bones[bone]; v = (rig.pose.bones[child].matrix.translation - pb.matrix.translation).normalized(); q = v.rotation_difference(Vector(d).normalized())
    h = pb.matrix.translation.copy(); pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix; bpy.context.view_layer.update()


def pose(rig, name):
    """Yonler armatur uzayinda verilir: F = on, S = sol, U = yukari."""
    S, F, U = rig["S"], rig["F"], Vector((0, 0, 1)); D = lambda s, f, u, sg=1: S * s * sg + F * f + U * u
    P = lambda b, c, d: aim(rig, b, c, d)
    if name == "stand":
        for s, g in (("l", 1), ("r", -1)):
            P("upperarm_" + s, "lowerarm_" + s, D(.26, .02 + .05 * g, -1, g)); P("lowerarm_" + s, "hand_" + s, D(.10, .38 + .06 * g, -1, g)); P("hand_" + s, "middle_01_" + s, D(.02, .30, -1, g))
        P("thigh_l", "calf_l", D(.10, .10, -1)); P("calf_l", "foot_l", D(.05, -.06, -1)); P("thigh_r", "calf_r", D(-.13, -.02, -1)); P("calf_r", "foot_r", D(-.05, -.10, -1))
        rot(rig, "head", U, 12)
    elif name == "raise":
        for s, g in (("l", 1), ("r", -1)): P("clavicle_" + s, "upperarm_" + s, D(1, 0, .55, g)); P("upperarm_" + s, "lowerarm_" + s, D(.45, .05, 1, g)); P("lowerarm_" + s, "hand_" + s, D(.05, .15, 1, g))
    elif name == "aim":
        P("upperarm_r", "lowerarm_r", D(-.55, .45, -.75)); P("lowerarm_r", "hand_r", D(.50, .90, .55)); P("upperarm_l", "lowerarm_l", D(.10, .95, -.45)); P("lowerarm_l", "hand_l", D(-.45, .95, .25))
        P("thigh_l", "calf_l", D(.12, .28, -1)); P("calf_l", "foot_l", D(.02, -.12, -1)); P("thigh_r", "calf_r", D(-.16, -.15, -1)); P("calf_r", "foot_r", D(-.06, -.30, -1)); rot(rig, "head", F, -8)
    elif name == "kneel":
        rig.location.z -= .46 / 1; P("thigh_l", "calf_l", D(.15, 1, -.05)); P("calf_l", "foot_l", D(.0, -.05, -1)); P("thigh_r", "calf_r", D(-.18, .10, -1)); P("calf_r", "foot_r", D(0, -1, -.12)); P("foot_r", "ball_r", D(0, .1, -1))
        P("upperarm_r", "lowerarm_r", D(-.4, .4, -.8)); P("lowerarm_r", "hand_r", D(.5, .9, .3)); P("upperarm_l", "lowerarm_l", D(.1, .8, -.6)); P("lowerarm_l", "hand_l", D(-.4, .95, .25))
    elif name == "run":
        rot(rig, "spine_01", S, 12 * rig["bend"])
        P("thigh_l", "calf_l", D(.05, .85, -.7)); P("calf_l", "foot_l", D(0, -.45, -1)); P("thigh_r", "calf_r", D(-.05, -.45, -1)); P("calf_r", "foot_r", D(0, -1, -.25))
        P("upperarm_l", "lowerarm_l", D(.25, -.75, -.7)); P("lowerarm_l", "hand_l", D(.05, .9, -.35)); P("upperarm_r", "lowerarm_r", D(-.25, .45, -.9)); P("lowerarm_r", "hand_r", D(.25, .95, .45))


VIEWS = {  # hedef (yukseklik orani degil, m), kamera yonu (on = 0 derece, saat yonu tersine), yukseklik acisi, mesafe, mercek, en/boy
    "front": ((0, 0, .93), 0, 4, 5.2, 85, (.50, 1)), "back34": ((0, 0, .93), 145, 6, 5.2, 85, (.50, 1)), "front34": ((0, 0, .93), 35, 5, 5.2, 85, (.50, 1)), "side": ((0, 0, .93), 90, 4, 5.2, 85, (.62, 1)),
    "game": ((0, 0, .9), 30, 52, 32, 256, (1, 1)), "chest": ((.10, 0, 1.30), 28, 4, 2.3, 85, (.9, 1)), "legs": ((0, 0, .42), 25, 6, 2.6, 80, (.8, 1)), "face": ((0, 0, 0), 22, 1, 1.25, 85, (.8, 1)), "faceside": ((0, 0, 0), 90, 1, 1.35, 85, (.8, 1)), "faceback": ((0, 0, 0), 150, 4, 1.35, 85, (.8, 1)), "rts": ((0, 0, .9), 30, 48, 14, 85, (.8, 1)),
}


def shots(prefix, fbx, tex, views, pose_name="stand", res=700, samples=64):
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    bpy.ops.import_scene.fbx(filepath=fbx); rig = next(o for o in bpy.data.objects if o.type == "ARMATURE"); ob = next(o for o in bpy.data.objects if o.type == "MESH")
    name = ob.name.replace("SK_", "").split(".")[0]; mt = bpy.data.materials.new("m"); mt.use_nodes = True; nt = mt.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    def im(s, data):
        n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(os.path.join(tex, f"T_{name}_{s}.png"))
        if data: n.image.colorspace_settings.name = "Non-Color"
        if s == "Mask": n.image.alpha_mode = "CHANNEL_PACKED"
        return n
    c, n, k = im("BaseColor", 0), im("Normal", 1), im("Mask", 1); sp = nt.nodes.new("ShaderNodeSeparateColor"); inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1
    ss = nt.nodes.new("ShaderNodeMath"); ss.operation = "MULTIPLY"; ss.inputs[1].default_value = .12; nm = nt.nodes.new("ShaderNodeNormalMap"); L = nt.links.new
    ao = nt.nodes.new("ShaderNodeMix"); ao.data_type = "RGBA"; ao.blend_type = "MULTIPLY"; ao.inputs[0].default_value = .5; L(c.outputs[0], ao.inputs[6]); L(k.outputs[0], sp.inputs[0]); L(sp.outputs[0], ao.inputs[7]); L(ao.outputs[2], b.inputs["Base Color"])
    L(sp.outputs[1], inv.inputs[1]); L(inv.outputs[0], b.inputs["Roughness"]); L(sp.outputs[2], ss.inputs[0]); L(ss.outputs[0], b.inputs["Subsurface Weight"]); b.inputs["Subsurface Radius"].default_value = (.012, .004, .002); b.inputs["Subsurface Scale"].default_value = 1
    L(k.outputs[1], b.inputs["Metallic"]); L(n.outputs[0], nm.inputs["Color"]); L(nm.outputs[0], b.inputs["Normal"]); ob.data.materials.clear(); ob.data.materials.append(mt)
    # yonler: sol kol +S; on yon ayak parmagindan
    M = rig.matrix_world; h = lambda q: M @ rig.data.bones[q].head_local; Fw = h("ball_l") - h("foot_l"); Fw.z = 0; Fw.normalize(); Sw = h("upperarm_l") - h("upperarm_r"); Sw.z = 0; Sw.normalize()
    R3 = M.to_3x3().normalized().inverted(); up = R3 @ Vector((0, 0, 1)); rig["S"] = tuple(R3 @ Sw); rig["F"] = tuple(R3 @ Fw)
    print("HD rig", [round(x, 3) for x in M.to_scale()], "up", [round(v, 2) for v in up], "tris", sum(len(p.vertices) - 2 for p in ob.data.polygons), "size", [round(d, 3) for d in ob.dimensions], flush=True)
    bpy.context.view_layer.objects.active = rig
    class RP:  # armatur uzayi yonleri hazir sarmalayici
        def __init__(s): s.pose, s.data, s.location = rig.pose, rig.data, rig.location
        def __getitem__(s, q): return {"S": Vector(rig["S"]), "F": Vector(rig["F"]), "bend": 1}[q]
    if pose_name != "rest": pose(RP(), pose_name)
    bpy.context.view_layer.update(); ang0 = math.atan2(Fw.y, Fw.x)
    if pose_name != "rest":      # ayak zemine
        dg = bpy.context.evaluated_depsgraph_get(); e = ob.evaluated_get(dg); me = e.to_mesh(); rig.location.z -= min((e.matrix_world @ v.co).z for v in me.vertices); e.to_mesh_clear(); bpy.context.view_layer.update()
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (.52, .62, .78, 1); bg.inputs[1].default_value = .55
    def sun(e, az, el, col, a):
        l = bpy.data.lights.new("s", "SUN"); l.energy = e; l.color = col; l.angle = math.radians(a); o = bpy.data.objects.new("s", l); sc.collection.objects.link(o); t = ang0 + math.radians(az); d = Vector((math.cos(t) * math.cos(el), math.sin(t) * math.cos(el), math.sin(el))); o.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    sun(3.6, 48, .72, (1, .93, .82), 1.5); sun(.9, -130, .5, (.75, .85, 1), 12)
    gm = bpy.data.materials.new("g"); gm.use_nodes = True; g = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); g.inputs["Base Color"].default_value = (.17, .165, .155, 1); g.inputs["Roughness"].default_value = .95
    me = bpy.data.meshes.new("g"); q = 30; me.from_pydata([(-q, -q, 0), (q, -q, 0), (q, q, 0), (-q, q, 0)], [], [(0, 1, 2, 3)]); me.materials.append(gm); sc.collection.objects.link(bpy.data.objects.new("g", me))
    sc.render.engine = "CYCLES"; p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "OPTIX"; p.get_devices()
    for d in p.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"; sc.cycles.samples = samples; sc.cycles.use_denoising = True; sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = .35
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam
    hd = rig.matrix_world @ rig.pose.bones["head"].matrix.translation
    for v in views:
        t, az, el, dist, lens, asp = VIEWS[v]; t = Vector(t); off = Sw * t.x + Vector((0, 0, t.z)); c0 = Vector((hd.x * .5, hd.y * .5, 0)) if pose_name in ("run", "kneel") else Vector()
        if v.startswith("face"): off = hd + Vector((0, 0, .075)) + Fw * .03; c0 = Vector()
        a = ang0 + math.radians(az); e = math.radians(el); d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))); cam.location = c0 + off + d * dist; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens
        sc.render.resolution_x, sc.render.resolution_y = int(res * asp[0]), int(res * asp[1]); sc.render.filepath = f"{prefix}_{v}.png"; bpy.ops.render.render(write_still=True)


# ================================================================ 1) kumas benzetimi: uniforma MPFB govdesi uzerinde
def up_module():
    """upgrade_characters.py'yi yardimci kutuphane olarak yukle (main calismaz)."""
    sys.path.insert(0, HERE); import upgrade_characters as U; return U


def smooth(x, a, b): t = min(1, max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


def full_body(rig, body):
    """Kiyafet maskesi kapali tam govde (carpisma yuzeyi)."""
    off = [md for md in body.modifiers if md.name.startswith("Delete.") or md.type == "DECIMATE"]
    for md in off: md.show_viewport = md.show_render = False
    dg = bpy.context.evaluated_depsgraph_get(); dg.update(); arm = [md for md in body.modifiers if md.type == "ARMATURE"]
    for md in arm: md.show_viewport = False
    dg.update(); me = bpy.data.meshes.new_from_object(body.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    for md in off + arm: md.show_viewport = md.show_render = True
    ob = bpy.data.objects.new("COL", me); bpy.context.scene.collection.objects.link(ob); return ob


BOOT_TOP, HEM = .205, .140


def simulate(out):
    from mathutils.bvhtree import BVHTree
    from mathutils import noise
    U = up_module(); X = U.module("export_operators_unity.py", ('result = {"exported": main()}', "")); rig = U.load("Rifleman"); dg = bpy.context.evaluated_depsgraph_get()
    kids = [c for c in rig.children if c.type == "MESH"]; body = next(c for c in kids if c.name.endswith("_Body")); suit = next(c for c in kids if "suit" in c.name)
    col = full_body(rig, body); s = X["baked_copy"](suit, bpy.context.scene.collection, dg); s.name = "SUIT"
    import bmesh
    bm = bmesh.new(); bm.from_mesh(s.data); bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, HEM), plane_no=(0, 0, 1), clear_inner=True); bm.to_mesh(s.data); bm.free()
    U.apply(s, "SUBSURF", levels=1)                                                              # kaba ag: yalniz 4+ cm kivrim olusur, folyo gibi burusmaz
    B = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in rig.data.bones}; H = lambda n: B[n][0]
    bv = BVHTree.FromPolygons([v.co for v in col.data.vertices], [p.vertices[:] for p in col.data.polygons]); me = s.data; nr = [v.normal.copy() for v in me.vertices]; W = U.vweights(s)
    pin = s.vertex_groups.new(name="PIN"); slack = s.vertex_groups.new(name="SLACK")
    zp = H("pelvis").z; arm = lambda ws: sum(w for n, w in ws if n.startswith(("lowerarm", "upperarm", "hand"))); leg = lambda ws: sum(w for n, w in ws if n.startswith(("thigh", "calf", "foot")))
    ring = {"l": (.40, .47), "r": (.40, .47)}                                                   # diz ustu/alti kayislari (kalca basindan asagi oran disi, m)
    npin = 0
    for v, n, ws in zip(me.vertices, nr, W):
        p = v.co; a, l = arm(ws), leg(ws); sd = "l" if p.x > 0 else "r"; ease, k, sl = .006, 0., .45
        if l > .5:
            kn = H("calf_" + sd).z; t = p.z; ease = .029 + .006 * smooth(p.z, kn, kn + .25) + .006 * noise.noise(p * 7); sl = 1.
            hem = 1 - smooth(t, HEM + .010, HEM + .022); st = [math.exp(-((t - z) / .013) ** 4) for z in (kn - .080,)]
            if sd == "r": st.append(math.exp(-((t - (H("thigh_r").z - .150)) / .018) ** 4))     # yalniz kilif bacaginda uyluk kayisi
            k = max([hem] + st); ease = ease * (1 - max(st)) + .009 * max(st)
            if hem > .3: ease = .013
        elif a > .5:
            e = H("hand_" + sd); d = B["lowerarm_" + sd]; ax = (d[1] - d[0]).normalized(); t = (d[1] - p).dot(ax); ease = .013 + .004 * noise.noise(p * 8); sl = .9
            k = 1 - smooth(t, .016, .026)
            if k > .3: ease = .008
        else:
            k = max(math.exp(-((p.z - zp - .028) / .030) ** 4), smooth(p.z, 1.555, 1.575)); c = smooth(abs(n.y), .55, .85) * smooth(p.z, 1.17, 1.21) * (1 - smooth(p.z, 1.46, 1.50)); k = max(k, c * .9)
            ease = .007 - .004 * k + .012 * smooth(p.z, zp + .05, zp + .09) * (1 - smooth(p.z, zp + .13, zp + .20))
        q, qn, _, dist = bv.find_nearest(p)
        if q is not None:
            sg = (p - q).dot(qn); want = q + qn * max(sg, ease) if k < .5 else q + qn * ease
            if (want - p).length < .08: p = v.co = p.lerp(want, 1.)
        if k > .02: pin.add([v.index], min(1, k), "REPLACE"); npin += 1
        slack.add([v.index], sl * (.75 + .5 * noise.noise(p * 6 + Vector((3, 1, 7)))) if k < .3 else .1, "REPLACE")
    U.apply(s, "SMOOTH", factor=.5, iterations=4)
    # dinlenme bicimi: uzuv boyunca %12-15 fazla kumas -> dirsek, diz, bot ustu ve kasikta gercek enine toplanma
    s.shape_key_add(name="Basis"); rk = s.shape_key_add(name="Rest"); rk.value = 0.
    for v, ws in zip(me.vertices, W):
        p = v.co.copy(); a, l = arm(ws), leg(ws); sd = "l" if p.x > 0 else "r"; dv = Vector()
        if l > .02:                                                                             # fazla boy yalniz kasik, diz ve bot ustunde
            kn = H("calf_" + sd).z; dv += Vector((0, 0, -1)) * min(1, l * 1.5) * (.026 * smooth(p.z, zp - .02, zp - .15) + .040 * smooth(p.z, kn + .10, kn - .08) + .066 * smooth(p.z, .34, .18))
        if a + l < .5: dv += Vector((0, 0, .050 * smooth(p.z, zp + .05, zp + .17)))               # gomlek kemer ustune bol dusuyor
        if a > .02:                                                                             # dirsek ve manset ustu
            h0, h1, t1 = H("upperarm_" + sd), H("lowerarm_" + sd), H("hand_" + sd); ax0, ax1 = (h1 - h0), (t1 - h1); L0, L1 = ax0.length, ax1.length; ax0.normalize(); ax1.normalize(); u0, u1 = (p - h0).dot(ax0), (p - h1).dot(ax1)
            dv += (ax0 * .018 * smooth(u0, L0 - .10, L0) + ax1 * (.020 * smooth(u1, -.02, .09) + .024 * smooth(u1, L1 - .13, L1 - .03))) * min(1, a * 1.5)
        rk.data[v.index].co = p + dv
    for o in kids: o.hide_render = True; o.hide_viewport = True
    # hareket: hafif comelmis + kollar acik -> dinlenme pozu; kivrimlar asimetrik toplanir
    for o in (s, col): o.modifiers.new("Armature", "ARMATURE").object = rig
    sc = bpy.context.scene; sc.frame_set(1); bpy.context.view_layer.objects.active = rig
    for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
    def key(f):
        for pb in rig.pose.bones: pb.keyframe_insert("rotation_quaternion", frame=f); pb.keyframe_insert("location", frame=f)
    key(28); key(70)
    X_, Y_ = Vector((1, 0, 0)), Vector((0, 1, 0))
    rot(rig, "thigh_l", X_, -32); rot(rig, "calf_l", X_, 48); rot(rig, "thigh_r", X_, -12); rot(rig, "calf_r", X_, 38); rot(rig, "upperarm_l", Y_, 14); rot(rig, "lowerarm_l", X_, -22); rot(rig, "upperarm_r", X_, 20); rot(rig, "lowerarm_r", X_, 24); rot(rig, "spine_02", (0, 0, 1), 7)
    key(1)
    cm = col.modifiers.new("Collision", "COLLISION"); col.collision.thickness_outer = .003; col.collision.cloth_friction = 12
    md = s.modifiers.new("Cloth", "CLOTH"); c = md.settings; c.quality = 6; c.mass = .28; c.tension_stiffness = c.compression_stiffness = 22; c.shear_stiffness = 9; c.bending_stiffness = 5.; c.rest_shape_key = rk; c.air_damping = 2.5; c.tension_damping = c.compression_damping = 8
    c.vertex_group_mass = "PIN"; c.pin_stiffness = 4; c.vertex_group_shrink = "SLACK"; c.shrink_min = 0.; c.shrink_max = -.012
    k = md.collision_settings; k.use_collision = True; k.distance_min = .003; k.collision_quality = 2; k.use_self_collision = True; k.self_distance_min = .006; k.self_friction = 8
    md.point_cache.frame_start = 1; md.point_cache.frame_end = 70
    import time; t0 = time.time()
    for f in range(1, 71):
        sc.frame_set(f)
        if f % 5 == 0: print("HD kare", f, round(time.time() - t0, 1), flush=True)
    dg = bpy.context.evaluated_depsgraph_get(); e = s.evaluated_get(dg); res = bpy.data.meshes.new_from_object(e, preserve_all_data_layers=True, depsgraph=dg)
    d = max((a.co - b.co).length for a, b in zip(res.vertices, s.data.vertices)); print("HD sim", round(time.time() - t0, 1), "s verts", len(res.vertices), "pin", npin, "max kayma", round(d, 3), flush=True)
    ob = bpy.data.objects.new("SUIT_SIM", res); sc.collection.objects.link(ob)
    for g in ("PIN", "SLACK"):
        if g in [x.name for x in ob.vertex_groups]: ob.vertex_groups.remove(ob.vertex_groups[g])
    for md_ in list(ob.modifiers): ob.modifiers.remove(md_)
    U.apply(ob, "SMOOTH", factor=.4, iterations=2); U.apply(ob, "SUBSURF", levels=1)
    bpy.data.libraries.write(os.path.join(out, "work", "sim.blend"), {ob, col}, fake_user=True)
    clay(os.path.join(out, "work", "sim"), [ob, col])


def clay(prefix, obs, views=("front34", "back34", "legs", "chest"), res=700):
    """Hizli gri onizleme."""
    sc = bpy.context.scene
    for o in bpy.data.objects: o.hide_render = o not in obs
    sc.render.engine = "BLENDER_WORKBENCH"; sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.show_cavity = True; sh.cavity_type = "BOTH"; sh.show_shadows = True
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; ims = []
    for v in views:
        t, az, el, dist, lens, asp = VIEWS[v]; a = math.radians(-90 + az); e = math.radians(el); d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))); t = Vector(t) if not v.startswith("face") else Vector((0, -.07, 1.755))
        cam.location = t + d * dist; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; sc.render.resolution_x, sc.render.resolution_y = int(res * asp[0]), res; sc.render.filepath = f"{prefix}_{v}.png"; bpy.ops.render.render(write_still=True)


# ================================================================ 2) ekipman araclari: her parca ayni fonksiyondan iki cozunurlukte uretilir (dusuk = oyun, yuksek = bake)
def nz(p, f, s=0.):
    from mathutils import noise
    return noise.noise(Vector(p) * f + Vector((s, s * .7, -s * 1.3)))


def rdg(p, f, s=0.): return max(0., 1 - abs(nz(p, f, s)) * 2.8) ** 1.5
def span(a, b, step): n = max(1, int(math.ceil((b - a) / step))); return [a + (b - a) * i / n for i in range(n + 1)]
def az(a): a = math.radians(a); return Vector((math.sin(a), -math.cos(a), 0))                    # 0 = on (-Y), +90 = sol (+X)


class Curve:
    """Yumusak yol: P(s) konum, N(s) disari yon; s metre."""
    def __init__(c, pts, nrm, sub=14):
        from mathutils.geometry import interpolate_bezier
        P, Q = [], []; n = len(pts); tg = [(pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]) * (.5 if 0 < i < n - 1 else 1) for i in range(n)]
        for i in range(n - 1):
            seg = interpolate_bezier(pts[i], pts[i] + tg[i] / 3, pts[i + 1] - tg[i + 1] / 3, pts[i + 1], sub + 1)
            for j in range(sub + (i == n - 2)): P.append(seg[j]); Q.append(nrm[i].lerp(nrm[i + 1], j / sub).normalized())
        c.P, c.N, c.S = P, Q, [0.]
        for a, b in zip(P, P[1:]): c.S.append(c.S[-1] + (b - a).length)
        c.L = c.S[-1]
    def at(c, s):
        import bisect
        s = min(c.L, max(0, s)); i = min(len(c.P) - 2, max(0, bisect.bisect_right(c.S, s) - 1)); t = (s - c.S[i]) / max(c.S[i + 1] - c.S[i], 1e-9)
        T = (c.P[min(i + 2, len(c.P) - 1)] - c.P[max(i - 1, 0)]).normalized(); N = c.N[i].lerp(c.N[i + 1], t); N = (N - T * N.dot(T)).normalized(); return c.P[i].lerp(c.P[i + 1], t), T, N
    def M(c, x, z): p, T, N = c.at(x + c.L / 2); return p + N.cross(T) * z, N


class Polar:
    """Bir eksen etrafinda giyili yuzeyin yumusatilmis yaricap alani."""
    def __init__(c, T, o, ax, front, t0, t1, maxd, order=5, deg=2, lift=.75):
        import numpy as np
        c.o, c.ax, c.e1 = o, ax.normalized(), None; c.e1 = (front - c.ax * front.dot(c.ax)).normalized(); c.e2 = c.e1.cross(c.ax); c.t0, c.t1, c.order, c.deg = t0, t1, order, deg
        if c.e2.x < 0: c.e2 = -c.e2
        A, R = [], []
        for t in span(t0, t1, max(.012, (t1 - t0) / 14)):
            for a in range(0, 360, 9):
                d = c.dir(a); p = c.o + c.ax * t; h, _, _, ds = T.ray_cast(p + d * maxd, -d, maxd)
                if h is not None: A.append(c.basis(a, t)); R.append(maxd - ds)
        A, R = np.array(A), np.array(R); c.k = np.linalg.lstsq(A, R, rcond=None)[0]; res = R - A @ c.k; c.add = max(0., float(np.quantile(res, .97)) * lift)
    def dir(c, a): a = math.radians(a); return c.e1 * math.cos(a) + c.e2 * math.sin(a)
    def basis(c, a, t):
        u = (t - c.t0) / (c.t1 - c.t0) * 2 - 1; a = math.radians(a); f = [1.] + [g(a * k) for k in range(1, c.order + 1) for g in (math.cos, math.sin)]; return [x * u ** d for x in f for d in range(c.deg + 1)]
    def r(c, a, t): t = min(c.t1, max(c.t0, t)); return float(sum(x * y for x, y in zip(c.basis(a, t), c.k))) + c.add
    def p(c, a, t, off=0.): return c.o + c.ax * t + c.dir(a) * (c.r(a, t) + off)
    def n(c, a, t):
        u = c.p(a + 3, t) - c.p(a - 3, t); v = c.p(a, t + .008) - c.p(a, t - .008); n = u.cross(v).normalized(); return n if n.dot(c.dir(a)) > 0 else -n
    def sheet(c, a0, t0, off=0., tilt=0.):
        R = c.r(a0, t0) + off
        def M(x, z): a = a0 + math.degrees(x / R); t = t0 + z + tilt * math.cos(math.radians(a)); return c.p(a, t, off), c.n(a, t)
        return M


def flat(p, n, roll=0., up=Vector((0, 0, 1))):
    n = n.normalized(); X = up.cross(n).normalized(); Z = n.cross(X); c, s = math.cos(math.radians(roll)), math.sin(math.radians(roll)); X, Z = X * c + Z * s, Z * c - X * s
    M = lambda x, z: (p + X * x + Z * z, n); M.p, M.X, M.Z, M.n = p, X, Z, n; return M


def onto(M, x, z, h=0., roll=0.):
    """M yuzeyinin (x, z) noktasinda, h kadar disarida duz cerceve."""
    p, n = M(x, z); q = M(x, z + .004)[0] - M(x, z - .004)[0]; return flat(p + n * h, n, roll, q.normalized())


class Gear:
    def __init__(g): g.lo, g.hi, g.n = {}, {}, 0

    def put(g, part, kind, weight, lo, hi):
        g.n += 1; tint = .5 + .5 * math.sin(g.n * 12.9898) * .9
        if lo: g.lo.setdefault(part, []).append((*lo, kind, weight))
        if hi: g.hi.setdefault(part, []).append((*hi, kind, tint))

    @staticmethod
    def box(X, Z, Y, back):
        ids, pts, fs = {}, [], []; a, b, c = len(X) - 1, len(Z) - 1, len(Y) - 1
        def v(i, j, k):
            if (i, j, k) not in ids: ids[i, j, k] = len(pts); pts.append((X[i], Z[j], Y[k]))
            return ids[i, j, k]
        for i in range(a):
            for j in range(b):
                fs.append((v(i, j, c), v(i + 1, j, c), v(i + 1, j + 1, c), v(i, j + 1, c)))
                if back: fs.append((v(i, j + 1, 0), v(i + 1, j + 1, 0), v(i + 1, j, 0), v(i, j, 0)))
        for k in range(c):
            for j in range(b): fs.append((v(a, j, k), v(a, j + 1, k), v(a, j + 1, k + 1), v(a, j, k + 1))); fs.append((v(0, j, k + 1), v(0, j + 1, k + 1), v(0, j + 1, k), v(0, j, k)))
            for i in range(a): fs.append((v(i, b, k), v(i, b, k + 1), v(i + 1, b, k + 1), v(i + 1, b, k))); fs.append((v(i + 1, 0, k), v(i + 1, 0, k + 1), v(i, 0, k + 1), v(i, 0, k)))
        return pts, fs

    def pad(g, part, M, size, kind, w="spine_03", r=.006, lo=(1, 1), step=.0024, puff=0., sag=0., wr=.0008, st=True, web=(), wob=0., back=False, shape=None, disp=None, only_hi=False):
        """Kenarlari yuvarlak, dikisli, istege bagli dolgulu/sarkik kutu; M yuzeye yatirir."""
        W, Hh, d = size; hx, hz = W / 2, Hh / 2; r = min(r, hx * .95, hz * .95, d * .98); sd = g.n * 3.1
        def make(X, Z, Y, hi, rr):
            pts, fs = g.box(X, Z, Y, back); out, A, S = [], [], []
            for x, z, y in pts:
                cx, cz, cy = max(-(hx - rr), min(hx - rr, x)), max(-(hz - rr), min(hz - rr, z)), min(y, d - rr); v = Vector((x - cx, z - cz, y - cy)); L = v.length
                n = v / L if L > 1e-9 else Vector((0, 0, 1)); q = Vector((cx, cz, cy)) + n * (rr if L > 1e-9 else 0); fx, fz, k = 1 - (x / hx) ** 2, 1 - (z / hz) ** 2, y / d
                q.z += k * (puff * fx * fz + sag * fx * max(0, 1 - (z / hz + .45) ** 2 / 1.1))
                if wob: q.x += wob * nz((z * 1.0, k * .02, 0), 11, sd); q.y += wob * nz((x, k * .02, 5), 11, sd + 2) - wob * .5 * fx * k
                a = s = 0.
                if hi:
                    top = k > .98; e = min(hx - abs(x), hz - abs(z)); h = 0.
                    if st and top:
                        s = math.exp(-((e - .0062) / .0011) ** 2) * (.35 + .65 * (math.sin((x + z) * 1500) > -.3)); h += .0007 * smooth(e, .0050, .0036) - .0008 * math.exp(-((e - .0062) / .0013) ** 2)
                    if top:
                        for zc, hh in web:
                            b = smooth(abs(z - zc), hh / 2 + .0008, hh / 2 - .0012) * smooth(hx - abs(x), .008, .010); ph = x / .038 + .5
                            if b > 0: a = b; tk = abs(ph - round(ph)) * .038; s = max(s, b * math.exp(-(tk / .0012) ** 2)); h += b * (.0026 + .0022 * abs(math.sin(math.pi * ph)) ** .6 * (1 + .5 * nz((x, z, 0), 25, sd)))
                    if wr: P = (x, z, y); h += wr * (.75 * nz((x, z * 1.3, y), 14, sd) + .55 * rdg((x, z * 1.7, y), 11, sd) + .16 * rdg((x * 1.5, z, y), 34, sd) - .25) * (.35 if a else 1)
                    if disp: h += disp(x, z) if top else 0
                    q += n * h
                x2, z2 = shape(q.x, q.y) if shape else (q.x, q.y); p, nn = M(x2, z2); out.append(p + nn * q.z); A.append(a); S.append(s)
            c = fs[0]; f_n = (out[c[1]] - out[c[0]]).cross(out[c[2]] - out[c[0]])
            if f_n.dot(M(*(shape(*pts[c[0]][:2]) if shape else pts[c[0]][:2]))[1]) < 0: fs = [f[::-1] for f in fs]
            return out, fs, A, S
        nod = lambda h, n: [-h, h] if n == 0 else [-h, -h + r] + [(-h + r) + (2 * h - 2 * r) * i / n for i in range(1, n)] + [h - r, h]
        X = nod(hx, lo[0]); Z = nod(hz, lo[1]); L_ = None if only_hi else make(X, Z, [0, d], False, r if lo[0] or lo[1] else r * .3)[:2]
        ys = span(0, d, max(step, d / 6)); g.put(part, kind, w, L_, make(span(-hx, hx, step), span(-hz, hz, step), ys, True, r))

    def strap(g, part, pts, nrm, width, kind, w="spine_03", th=.0032, lo=6, **k):
        c = Curve(pts, nrm); g.pad(part, c.M, (c.L, width, th), kind, w, r=.0014, lo=(lo, 0), step=.0026, **{"wr": .0005, **k}); return c

    def lathe(g, part, p0, ax, prof, kind, w, lo=8, hi=36):
        ax = ax.normalized(); e1 = ax.orthogonal().normalized(); e2 = ax.cross(e1)
        def make(n):
            v, f = [], []
            for t, r in prof: v += [p0 + ax * t + (e1 * math.cos(6.28319 * i / n) + e2 * math.sin(6.28319 * i / n)) * max(r, 1e-5) for i in range(n)]
            for j in range(len(prof) - 1): f += [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for i in range(n)]
            f.append(tuple(range(n))[::-1]); f.append(tuple((len(prof) - 1) * n + i for i in range(n))); return v, f
        h = make(hi); g.put(part, kind, w, make(lo) if lo else None, (*h, [0.] * len(h[0]), [0.] * len(h[0])))

    def tube(g, part, pts, r, kind, w, lo=4, segs=None, hi=10):
        c = Curve(pts, [Vector((.3, .9, .2)).normalized()] * len(pts))
        def make(n, m):
            v, f = [], []
            for i in range(m + 1):
                p, T, N = c.at(c.L * i / m); B = T.cross(N); v += [p + (N * math.cos(6.28319 * j / n) + B * math.sin(6.28319 * j / n)) * r for j in range(n)]
            for i in range(m): f += [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for j in range(n)]
            return v, f
        h = make(hi, max(8, int(c.L / .004))); g.put(part, kind, w, make(lo, segs or (len(pts) - 1) * 2) if lo else None, (*h, [0.] * len(h[0]), [0.] * len(h[0])))

    def grid(g, part, fn, lo, hi, kind, w, closed=True, center=None):
        def make(nu, nv, H):
            m = nv if closed else nv + 1; v = [fn(i / nu, j / nv, H) for i in range(nu + 1) for j in range(m)]; f = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(nu) for j in range(nv)]
            q = f[len(f) // 2]; c = v[q[0]]
            if (v[q[1]] - c).cross(v[q[2]] - c).dot(c - (center or Vector((0, 0, c.z)))) < 0: f = [x[::-1] for x in f]
            return v, f
        h = make(*hi, True); g.put(part, kind, w, make(*lo, False) if lo else None, (*h, [0.] * len(h[0]), [0.] * len(h[0])))

    # ---------------------------------------------------------------- hazir parcalar
    def buckle(g, part, M, w_, s=1.):
        g.pad(part, M, (.026 * s, .032 * s, .0085), "polymer", w_, r=.003, lo=(0, 0), st=False, wr=0, step=.0016, disp=lambda x, z: -.0018 * (abs(abs(z) - .006 * s) < .0016 * s) - .0012 * (abs(x) < .004 * s and z > .008 * s))

    def pouch(g, part, M, size, kind, w_, flap=.42, puff=.008, sag=.006, strap="webbing_d"):
        W, H, d = size; g.pad(part, M, size, kind, w_, r=.013, lo=(1, 1), puff=puff, sag=sag, wob=.0035, wr=.0015); p, n = M(0, H * (.5 - flap / 2) + .003)
        F = flat(p + n * .0035, n, 0, M.Z); g.pad(part, F, (W * 1.05, H * flap, d + .0045), kind, w_, r=.010, lo=(1, 1), puff=puff * .9, wob=.004, wr=.0016)
        p, n = M(0, H * .08); F = flat(p + n * (d + puff * .9 + .004), n, 2, M.Z); g.pad(part, F, (.022, H * .72, .0024), strap, w_, r=.001, lo=(0, 0), wr=.0004); g.buckle(part, flat(p + n * (d + puff * .9 + .005) - M.Z * H * .10, n, 2, M.Z), w_, .85)

    def mag(g, part, M, w_, kind="polymer", W=.064, H=.090, d=.022):
        ribs = lambda x, z: .0013 * smooth(abs(((z / .0135) % 1) - .5), .30, .36) * (abs(x) < W * .40) - .0010 * (abs(abs(x) - W * .43) < .0014)
        g.pad(part, M, (W, H, d), kind, w_, r=.0035, lo=(0, 0), st=False, wr=0, step=.0018, disp=ribs, back=True)


def build_gear(rig, L, T, TB, body, weights_of):
    """T = giyili yuzey (kumas + bot), TB = ciplak bas/govde."""
    import numpy as np
    g = Gear(); b = {x.name: x.head_local.copy() for x in rig.data.bones}; U3 = Vector((0, 0, 1)); cy = b["spine_02"].y; zp = b["pelvis"].z; V_ = Vector
    # ------------------------------------------------ tasiyici plakalari: duz, hafif kavisli sert plaka govdeye oturtulur
    def fit(sg, c, zs):
        R, Zs = [], []
        for z in zs:
            q = []
            for x in span(-.125, .125, .025):
                h, _, _, _ = T.ray_cast(V_((x, sg * .6, z)), V_((0, -sg, 0)), .7)
                if h: q.append(sg * h.y + c * x * x)
            R.append(max(q)); Zs.append(z)
        k1, k0 = np.polyfit(Zs, R, 1); k0 += max(r - k1 * z - k0 for r, z in zip(R, Zs)) - .003; return k0, k1
    TOP = b["clavicle_l"].z - .042; BOT = TOP - .318; zc = (TOP + BOT) / 2; plates = {}
    for nm, sg, c in (("F", -1, 1.15), ("B", 1, .75)):
        k0, k1 = fit(sg, c, span(BOT + .02, TOP - .01, .03))
        def M(x, z, sg=sg, c=c, k0=k0, k1=k1): return V_((x, sg * (k0 + k1 * (zc + z) - c * x * x), zc + z)), V_((2 * c * x, sg, -k1)).normalized()
        plates[nm] = M
    def outline(x, z): t = smooth(z, .075, .159); return x * (1 - .36 * t), z                      # ust koseler kesik (SAPI)
    rows = lambda zs: [(z, .025) for z in zs]
    g.pad("Vest", plates["F"], (.278, .318, .030), "nylon_g", r=.011, lo=(6, 6), step=.0018, puff=.003, sag=.004, wob=.002, web=rows((-.128, -.090, -.052, -.014)), shape=outline, wr=.0011)
    g.pad("Vest", plates["B"], (.278, .322, .028), "nylon_g", r=.011, lo=(6, 6), step=.0020, puff=.003, wob=.002, web=rows((-.128, -.090, -.052, -.014, .024)), shape=outline, wr=.0011)
    TOR = Polar(T, V_((0, cy, 0)), U3, V_((0, -1, 0)), BOT - .01, TOP - .07, .285, 5, 2, .6)
    for s in (1, -1):                                                                           # kemer kanadi: plakalarin altina girer, uc sira sutunlu
        g.pad("Side", TOR.sheet(s * 91, BOT + .078, .003), (.285, .142, .011), "nylon_g", r=.005, lo=(8, 1), step=.0020, puff=.002, wob=.003, web=rows((-.046, 0, .046)), wr=.0012)
    # omuz askilari
    pf, pb = plates["F"], plates["B"]; SH = {}
    for s in (1, -1):
        pts, nr = [], []; p, n = pf(s * .068, .135); pts.append(p + n * .030); nr.append(n); p, n = pf(s * .073, .158); pts.append(p + n * .024 + U3 * .012); nr.append(n)
        for a in (-52, -24, 4, 32, 56):
            x = s * (.088 + .012 * math.cos(math.radians(a))); d = V_((0, math.sin(math.radians(a)), math.cos(math.radians(a)))); C = V_((x, cy - .012, TOP - .075)); h, hn, _, _ = T.ray_cast(C + d * .32, -d, .32); pts.append(h + d * .009); nr.append((d + V_((hn.x * .55, 0, 0))).normalized())
        p, n = pb(s * .073, .160); pts.append(p + n * .022 + U3 * .010); nr.append(n); p, n = pb(s * .068, .130); pts.append(p + n * .028); nr.append(n)
        for _ in range(2): pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 + nr[i] * .0016 for i in range(1, len(pts) - 1)] + [pts[-1]]
        c = Curve(pts, nr); SH[s] = c; g.pad("Strap", c.M, (c.L, .058, .012), "nylon_g", r=.005, lo=(13, 1), step=.0024, puff=.003, wob=.002, wr=.0012)
        g.pad("Strap", lambda x, z, c=c: (lambda q: (q[0] + q[1] * .0135, q[1]))(c.M(x - .006, z)), (c.L * .86, .026, .0028), "webbing_g", r=.0012, lo=(12, 0), step=.0026, wr=.0006)
        q = onto(c.M, -c.L / 2 + .050, 0, .016, 3 * s); g.buckle("Strap", q, "spine_03", 1.15)
    # ------------------------------------------------ on: 3 sarjor cebi, idari cep, arma, turnike
    for i, (x, dz, k) in enumerate(((-.086, 0., "polymer"), (.0, .004, "fde"), (.086, -.003, "polymer"))):
        Q = onto(pf, x, -.083 + dz, .033, (1.6, -1.0, 2.4)[i]); p, n = Q(0, .052); g.mag("Front", flat(p + n * .003, n, (2, -2, 1)[i], Q.Z), "spine_03", k, H=.108 + .006 * (i == 1))
        g.pad("Front", Q, (.079, .118, .031), "nylon_g", r=.008, lo=(1, 1), step=.0019, puff=.003, sag=.003, wob=.003, web=rows((-.038, .0)), wr=.0011)
        o = lambda z, y: Q(0, z)[0] + Q.n * y; k_ = [o(.030, .035), o(.075, .032), o(.108, .026), o(.113, .013)]; g.strap("Front", k_, [Q.n, Q.n, (Q.n + Q.Z).normalized(), Q.Z], .013, "webbing_d", lo=4)
        g.pad("Front", flat(o(.020, .034), Q.n, 0, Q.Z), (.017, .036, .0045), "rubber", r=.002, lo=(0, 0), st=False, wr=0)
    Q = onto(pf, .008, .052, .031, -1.2); g.pad("Front", Q, (.158, .082, .017), "nylon_g", r=.008, lo=(1, 1), step=.0019, puff=.004, sag=.004, wob=.003, wr=.0014, disp=lambda x, z: -.0016 * math.exp(-((z - .026) / .0016) ** 2) + .0008 * math.exp(-((z - .026) / .005) ** 2))
    q = onto(Q, -.036, -.010, .0238, 2.); g.pad("Front", q, (.052, .036, .0025), "patch_unit", r=.001, lo=(0, 0), wr=.0005); q = onto(Q, .034, -.010, .0238, -1.5); g.pad("Front", q, (.060, .036, .0025), "patch_acc", r=.001, lo=(0, 0), wr=.0005)
    Q = onto(pf, .0, .124, .031); g.pad("Front", Q, (.150, .040, .003), "velcro", r=.0015, lo=(2, 0), wr=.0004)
    Q = onto(pf, -.050, .121, .035, -8); g.pad("Front", Q, (.080, .034, .014), "webbing_c", r=.005, lo=(1, 1), wob=.003, wr=.0015, step=.0018, disp=lambda x, z: -.0014 * (abs((z / .009) % 1 - .5) > .42)); g.pad("Front", onto(Q, .010, 0, .0125), (.056, .011, .007), "polymer", r=.003, lo=(0, 0), st=False, wr=0)
    Q = onto(TOR.sheet(64, BOT + .072, .014), 0, 0, 0, -3); g.pouch("Front", Q, (.082, .132, .040), "nylon_c", "spine_03")
    Q = onto(TOR.sheet(-62, BOT + .070, .014), 0, 0, 0, 3); g.pouch("Front", Q, (.074, .118, .034), "nylon_c", "spine_03", flap=.36)
    # telsiz (sol arka yan) + anten + kablo
    Q = onto(TOR.sheet(116, BOT + .098, .014), 0, 0, 0, 2); g.pad("Back", Q, (.066, .128, .036), "nylon_g", r=.009, lo=(1, 1), puff=.002, wob=.003, wr=.0012); p, n = Q(0, .062); g.pad("Back", flat(p + n * .004, n, 0, Q.Z), (.055, .050, .029), "polymer", r=.004, lo=(0, 0), st=False, wr=0, disp=lambda x, z: -.001 * (abs((z / .007) % 1 - .5) > .36) * (abs(x) < .018))
    a = Q(-.016, .084)[0] + n * .016; g.lathe("Back", a, Q.Z, ((0, .0075), (.012, .0075), (.014, .0055), (.022, .005)), "polymer", "spine_03", 6); g.tube("Back", [a + Q.Z * .02, a + Q.Z * .11 + n * .004, a + Q.Z * .21 + n * .022], .0030, "rubber", "spine_03", 4, 5)
    cS = SH[1]; pt = lambda f, h: (lambda q: q[0] + q[1] * h)(cS.M(cS.L * (f - .5), .018)); q0 = Q(.014, .088)[0] + n * .014
    g.tube("Back", [q0, q0 + V_((0, .01, .07)), pt(.90, .020), pt(.70, .020), pt(.45, .021), pt(.25, .020), pt(.13, .022)], .0032, "rubber", "spine_03", 3, 13); q = onto(cS.M, cS.L * (.13 - .5), .020, .016); g.pad("Front", q, (.052, .026, .018), "polymer", r=.005, lo=(1, 0), st=False, wr=0)
    # ------------------------------------------------ sirt: su matarasi cantasi, siki kayislar, tasima kulpu
    Q = onto(pb, 0, -.012, .030); zip_ = lambda x, z: -.0018 * math.exp(-(((x / .098) ** 4 + ((z + .02) / .150) ** 4) ** .25 - 1) ** 2 / .00022) + .0024 * rdg((x * .8, z * 1.3, 2), 13, 4)
    BM = lambda x, z: (lambda q: (q[0] + q[1] * .029, q[1]))(pb(x, z - .012))
    g.pad("Pack", BM, (.222, .292, .044), "nylon_g", r=.024, lo=(4, 5), step=.0021, puff=.016, sag=.014, wob=.005, wr=.0022, disp=zip_)
    g.pad("Pack", lambda x, z: (lambda q: (q[0] + q[1] * (.044 + .013 * (1 - (x / .10) ** 2)), q[1]))(BM(x, z - .072)), (.172, .112, .024), "nylon_g", r=.013, lo=(3, 2), step=.0021, puff=.008, sag=.006, wob=.004, wr=.0018, web=rows((.012,)))
    for x in (-.074, .074):
        c = [(lambda q, h: q[0] + q[1] * h)(BM(x * (1 + .04 * math.sin(z * 40)), z), h) for z, h in ((.140, .020), (.126, .047), (.06, .055), (-.01, .061))]; g.strap("Pack", c, [BM(x, 0)[1]] * 4, .020, "webbing_d", lo=5); g.buckle("Pack", onto(lambda u, v, x=x: (BM(x + u, .045 + v)[0] + BM(x, 0)[1] * .056, BM(x, 0)[1]), 0, 0), "spine_03", .9)
    q = onto(BM, 0, .078, .062, -1); g.pad("Pack", q, (.096, .042, .0028), "patch_acc", r=.001, lo=(0, 0), wr=.0008)
    p, n = pb(0, .150); g.strap("Pack", [p + V_((x, 0, z)) + n * y for x, z, y in ((-.045, -.018, .029), (-.036, .010, .036), (0, .024, .043), (.036, .010, .036), (.045, -.018, .029))], [n, (n + U3).normalized(), (n + U3).normalized(), (n + U3).normalized(), n], .024, "webbing_g", lo=6, th=.005)
    # ------------------------------------------------ kemer (coyote), hafif one egik
    zb = zp + .030; BEL = Polar(T, V_((0, cy, 0)), U3, V_((0, -1, 0)), zb - .05, zb + .045, .26, 6, 2, .8); R0 = BEL.r(0, zb) + .004; tilt = -.006
    per = sum((BEL.p(a + 5, zb, .004) - BEL.p(a, zb, .004)).length for a in range(0, 360, 5)); arc = [0.]
    for a in range(0, 361): arc.append(arc[-1] + (BEL.p(a + 1, zb, .004) - BEL.p(a, zb, .004)).length)
    def BM2(x, z, off=.004):
        import bisect
        x = x % per; i = max(0, min(359, bisect.bisect_right(arc, x) - 1)); a = i + (x - arc[i]) / max(1e-9, arc[i + 1] - arc[i]); t = zb + z + tilt * math.cos(math.radians(a)); return BEL.p(a, t, off), BEL.n(a, t)
    g.pad("Belt", BM2, (per * .999, .046, .009), "nylon_c", "pelvis", r=.0035, lo=(34, 0), step=.0026, wob=.0015, web=((0, .032),), wr=.0008)
    at = lambda a, z=0., h=.013, roll=0.: onto(lambda x, y: BM2(arc[int(a) % 360] + x, y + z), 0, 0, h, roll)
    Q = at(0); g.pad("Belt", Q, (.056, .040, .010), "metal", "pelvis", r=.004, lo=(1, 0), st=False, wr=0, disp=lambda x, z: -.0022 * (abs(abs(x) - .013) < .0018) - .002 * (abs(z) > .013 and abs(x) > .017))
    g.strap("Belt", [BM2(x, -.002, .0155)[0] for x in (.028, .06, .09, .115)], [BM2(x, 0)[1] for x in (.028, .06, .09, .115)], .030, "webbing_c", "pelvis", lo=3)
    for i, a in enumerate((40, 57)):                                                            # iki tabanca sarjoru
        Q = at(a, -.022, .012, (-2, 1)[i]); p, n = Q(0, .034); g.mag("Belt", flat(p + n * .004, n, 0, Q.Z), "pelvis", W=.030, H=.080, d=.018); g.pad("Belt", Q, (.040, .092, .026), "nylon_c", "pelvis", r=.006, lo=(1, 1), puff=.002, wob=.002, wr=.0010)
    g.pouch("Belt", at(96, -.040, .012, 2), (.105, .128, .050), "nylon_c", "pelvis", flap=.40, puff=.010, sag=.010); g.pouch("Belt", at(206, -.030, .012, -2), (.120, .110, .048), "nylon_c", "pelvis", flap=.46, puff=.008)
    Q = at(322, -.030, .012, -3); g.pouch("Belt", Q, (.066, .100, .036), "nylon_c", "pelvis")
    Q = at(152, -.070, .010, 1); g.pad("Belt", Q, (.150, .170, .030), "nylon_g", "pelvis", r=.018, lo=(2, 2), puff=.006, sag=.024, wob=.008, wr=.0040)          # bos atik sarjor torbasi (sarkik)
    # ------------------------------------------------ bacaklar
    for s, sg in (("l", 1), ("r", -1)):
        h0, h1 = b["thigh_" + s], b["calf_" + s]; f1 = b["foot_" + s]; ax = (h1 - h0).normalized(); ln = (h1 - h0).length; out = V_((sg, 0, 0)); wS = weights_of
        TH = Polar(T, h0, ax, V_((0, -1, 0)), .11, ln - .03, .125, 4, 3, .5); sgn = 1 if TH.dir(90).x * sg > 0 else -1; A = lambda a: a * sgn                     # A(90) = disa
        cg = TH.sheet(A(98), .275, .0); dz = -1                                                    # t asagi artar
        cp = lambda x, z: cg(x, -z); g.pad("Leg", cp, (.150, .178, .014), "camo", wS, r=.007, lo=(3, 3), step=.0022, puff=.007, sag=.011, wob=.006, wr=.0030); g.pad("Leg", lambda x, z: (lambda q: (q[0] + q[1] * .004, q[1]))(cp(x, z + .066)), (.158, .056, .0155), "camo", wS, r=.005, lo=(3, 1), puff=.004, wob=.005, wr=.0022)
        if s == "r":                                                                            # kilif: kemerden iner, uylukta tek kayis
            Q = onto(lambda x, z: TH.sheet(A(92), .150, .006)(x, -z), 0, 0, 0, 0); g.pad("Holster", Q, (.074, .150, .008), "polymer", "thigh_r", r=.004, lo=(1, 1), st=False, wr=0)
            g.pad("Holster", flat(Q(0, -.018)[0] + Q.n * .008, Q.n, 4, Q.Z), (.050, .150, .030), "polymer", "thigh_r", r=.007, lo=(1, 1), st=False, wr=0, step=.0018, disp=lambda x, z: -.0015 * (abs(z - .045) < .0018) - .0012 * (abs(abs(x) - .015) < .0013 and z < .03))
            p = Q(0, .066)[0] + Q.n * .012; g.pad("Holster", flat(p, Q.n, -17, Q.Z), (.036, .100, .022), "rubber", "thigh_r", r=.006, lo=(1, 0), st=False, wr=0, step=.0018, back=True, disp=lambda x, z: .0007 * (math.sin(x * 2200) * math.sin(z * 2200) > 0) * (abs(z) < .032)); g.pad("Holster", flat(p + Q.Z * .042 - Q.X * .020 + Q.n * .003, Q.n, 0, Q.Z), (.070, .024, .016), "metal", "thigh_r", r=.004, lo=(0, 0), st=False, wr=0, back=True)
            q1 = BM2(arc[270], -.01, .016)[0]; g.strap("Holster", [q1, q1.lerp(Q(0, .07)[0], .5) + Q.n * .010, Q(0, .060)[0] + Q.n * .009], [Q.n] * 3, .046, "webbing_d", "pelvis", lo=3)
            t = .150; per_ = sum((TH.p(a + 10, t, .003) - TH.p(a, t, .003)).length for a in range(0, 360, 10)); cv = [TH.p(a, t + .006 * math.sin(a * .035), .004) for a in range(0, 361, 20)]; g.strap("Holster", cv, [TH.dir(a) for a in range(0, 361, 20)], .036, "webbing_d", wS, lo=18, wob=.002); g.buckle("Holster", flat(TH.p(A(28), t, .007), TH.n(A(28), t), 90, U3), wS, 1.1)
        # dizlik: ceket gibi oturan yumusak kenar + sert kabuk, iki kayis
        CA = Polar(T, V_((h1.x, h1.y, 0)), U3, V_((0, -1, 0)), h1.z - .125, h1.z + .125, .125, 4, 3, .15); sh = CA.sheet(0, h1.z + .002, .000); w_k = lambda p, z=h1.z, s=s: {"calf_" + s: 1 - .42 * smooth(p.z, z, z + .10), "thigh_" + s: .42 * smooth(p.z, z, z + .10)}
        ko = lambda x, z: (x * (1 - .16 * abs(z / .095) ** 2.5), z)
        g.pad("Knee", sh, (.150, .188, .010), "nylon_c", w_k, r=.006, lo=(4, 4), step=.0022, puff=.004, wob=.002, shape=ko, wr=.0012)
        g.pad("Knee", lambda x, z: (lambda q: (q[0] + q[1] * .009, q[1]))(sh(x, z)), (.112, .142, .011), "kneecap", w_k, r=.009, lo=(4, 4), step=.0019, puff=.010, st=False, wr=0, shape=ko, disp=lambda x, z: -.0024 * smooth(abs(((abs(z) - .030) / .017) % 1 - .5), .38, .44) * (abs(z) > .030) * (abs(x) < .043) - .0016 * math.exp(-((abs(x) - .046) / .0016) ** 2))
        for dz, wd in ((.105, .026), (-.105, .028)):
            z = h1.z + dz * .74; cv = [CA.p(a, z + (.004 if dz > 0 else -.003) * math.cos(math.radians(a)), .0025) for a in range(28, 337, 19)]; g.strap("Knee", cv, [CA.dir(a) for a in range(28, 337, 19)], wd, "webbing_d", wS, lo=14, wob=.002)
        # bot koncu: govde bacagindan; on tarafta baglar
        o = V_((f1.x, f1.y + .004, 0)); SF = Polar(TB, o, U3, V_((0, -1, 0)), .085, .22, .12, 4, 3, .6); w_b = lambda p, s=s: {"calf_" + s: smooth(p.z, .075, .135), "foot_" + s: 1 - smooth(p.z, .075, .135)}
        def shaft(u, v, H, SF=SF, sg=sg):
            a = v * 360 - 180; z = .078 + (BOOT_TOP - .078 + .006 * math.cos(math.radians(a))) * min(1, u * 1.08); r = SF.r(a, max(.088, z)) + .0095 + .003 * math.exp(-((z - BOOT_TOP + .010) / .008) ** 2) - .006 * max(0, u * 1.08 - 1) / .08
            if H: P = SF.o + U3 * z + SF.dir(a) * r; r += .0026 * rdg((P.x, P.y, P.z * 2.6), 17, 3 + sg) * smooth(z, .20, .12) - .0010 * math.exp(-((abs(abs(a) - 48)) / 1.6) ** 2)
            return SF.o + U3 * z + SF.dir(a) * r
        g.grid("Shaft", shaft, (6, 16), (70, 170), "boots", w_b, center=o + U3 * .14)
        for i in range(7):
            z = .092 + i * .0155; q = lambda a, z_: SF.p(a, z_, .0118); g.tube("Shaft", [q(-15, z), q(0, z + .006), q(15, z + .0125)], .0021, "lace", w_b, 0, hi=8); g.tube("Shaft", [q(15, z), q(0, z + .0065) + SF.dir(0) * .0015, q(-15, z + .0125)], .0021, "lace", w_b, 0, hi=8)
    # ------------------------------------------------ kollar: kol cebi (camo) + arma, eldiven manseti, saat
    for s, sg in (("l", 1), ("r", -1)):
        a0, a1 = b["upperarm_" + s], b["lowerarm_" + s]; ax = (a1 - a0).normalized(); ln = (a1 - a0).length; UA = Polar(T, a0, ax, V_((sg, 0, .7)), .07, ln - .03, .115, 3, 2, .5); sh = UA.sheet(4, .125, 0.); ps = lambda x, z: sh(x, -z)
        g.pad("Arm", ps, (.098, .122, .009), "camo", weights_of, r=.005, lo=(3, 2), step=.0021, puff=.003, sag=.004, wob=.004, wr=.0018)
        g.pad("Arm", lambda x, z: (lambda q: (q[0] + q[1] * .0125, q[1]))(ps(x, z + .012)), (.070, .048, .0022), "patch_acc" if s == "l" else "patch_unit", weights_of, r=.001, lo=(2, 0), wr=.0005)
        h, l0 = b["hand_" + s], b["lowerarm_" + s]; ax = (h - l0).normalized(); ln = (h - l0).length; WR = Polar(TB, l0, ax, V_((0, -.3, 1)), ln - .055, ln + .004, .06, 3, 2, .9)
        def cuff(u, v, H, WR=WR, ln=ln): a = v * 360; t = ln + .004 - .050 * u; r = WR.r(a, t) + .0042 + .0012 * math.sin(u * 3.14); r += (.0012 * rdg((v * .3, u * .02, 1), 30, 2) - .0010 * math.exp(-((u - .12) / .03) ** 2) - .0010 * math.exp(-((u - .88) / .03) ** 2)) if H else 0; return WR.o + WR.ax * t + WR.dir(a) * r
        g.grid("Cuff", cuff, (2, 12), (36, 90), "glove", "lowerarm_" + s, center=h - ax * .025)
        cv = [WR.p(a, ln - .014, .0058) for a in range(-70, 141, 21)]; g.strap("Cuff", cv, [WR.dir(a) for a in range(-70, 141, 21)], .020, "webbing_d", "lowerarm_" + s, lo=8)
    # ------------------------------------------------ boyun atkisi: gevsek sarilmis, kivrimli
    nk = b["neck_01"]; sp = b["spine_03"]; jaw = L["mouth"].z - .055
    def scarf(u, v, H):
        a = v * 360 - 180; d = az(a); ca = math.cos(math.radians(a)); front = max(0, ca); t = u * u * (3 - 2 * u); ztop = nk.z + .030 - .022 * front + .006 * math.sin(a * .05 + 1); zlow = nk.z - .040 - .050 * front ** 1.6
        z = ztop + (zlow - ztop) * t; c = V_((0, nk.y - .012 * t + (.004 if ca > 0 else 0), z)); h, _, _, ds = TB.ray_cast(c + d * .22, -d, .22); r = (.22 - ds) if h else .07; r = min(r, .066 + .062 * t + .012 * front * t)
        P = c + d * r; sw = math.sin(u * 3.14159); q = (d.x * .050, d.y * .050, z * 1.35 + d.x * .030 + .012 * d.y); f = rdg(q, 13, 6.3) * .0130 + rdg(q, 24, 2.1) * .0034
        return P + d * (.004 + .017 * sw ** .6 + f * sw ** .4) + V_((0, 0, .004 * nz((d.x, d.y, u), 2.2, 3)))
    wn = lambda p: {"neck_01": .75 * smooth(p.z, nk.z - .035, nk.z + .025), "spine_03": 1 - .75 * smooth(p.z, nk.z - .035, nk.z + .025)}
    g.grid("Scarf", scarf, (9, 26), (130, 380), "scarf", wn, center=V_((0, nk.y, nk.z)))
    head_gear(g, rig, L, TB, b, body); return g


def head_gear(g, rig, L, TB, b, body):
    """Tam yuksek kesim kask: on kenar kaslarin ~1.8 cm ustunde, yanlar kulakligin ustune, arka artkafa kemigine iner; 4 noktali cene kayisi tende."""
    V_, U3 = Vector, Vector((0, 0, 1)); ez = L["eyes"].z; brow = ez + .0235; hv = [v.co for v in body.data.vertices if v.co.z > ez - .02]; ear = max((v.co for v in body.data.vertices if ez - .06 < v.co.z < ez + .03), key=lambda c: c.x); ear = V_((ear.x, ear.y, ez - .018))
    yf, yb = min(c.y for c in hv if c.z > brow), max(c.y for c in hv); zt = max(c.z for c in hv); C = V_((0, (yf + yb) / 2 + .002, brow + .012)); Ex, Ey, Ez = max(c.x for c in hv if c.z > brow + .01) + .021, (yb - yf) / 2 + .023, zt - C.z + .024
    zF, zS, zB = brow + .018, ear.z + .046, ez - .040
    def rimz(a):
        a = abs((a + 180) % 360 - 180); f = smooth(a, 38, 62); k = smooth(a, 104, 132); return zF + (zS - zF) * f + (zB - zS) * k
    def th_of(z, e=1.): return math.acos(max(-1, min(1, (z - C.z) / (Ez * e))))
    def S(th, a, o=0.):
        """Kabuk yuzeyi: ustte dolgun kubbe, ekvatordan asagi hemen hemen duz iner."""
        s = math.sin(th) ** .90 if th < math.pi / 2 else 1 - .20 * math.cos(th) ** 2; d = az(a); e = Vector((d.x * (Ex + o), d.y * (Ey + o), 0)) * s; return C + e + U3 * (Ez + o) * math.cos(th)
    def Sn(th, a): u = S(th + .03, a) - S(max(.001, th - .03), a); v = S(th, a + 2) - S(th, a - 2); n = u.cross(v).normalized(); return n if n.dot(S(th, a) - C) > 0 else -n
    bad = max(((c.x / Ex) ** 2 + ((c.y - C.y) / Ey) ** 2) ** 1.1 + (max(0, c.z - C.z) / Ez) ** 2 for c in hv if c.z > max(brow + .02, zS)); print("HD kask Ex,Ey,Ez", round(Ex, 3), round(Ey, 3), round(Ez, 3), "doluluk", round(bad, 2), "kulak", [round(q, 3) for q in ear], flush=True)
    def shell(u, v, H):
        a = v * 360 - 180; tm = th_of(rimz(a)); k = min(1, u / .86); th = max(.012, k * tm); o = 0.; P = S(th, a); n = Sn(th, a)
        if u > .86:                                                                             # kenar kalinligi + ic yuz
            w = (u - .86) / .14; o = -.0125 * min(1, w * 2.2); th = tm - .16 * max(0, w - .45) / .55; P = S(th, a); return P + n * o + U3 * (-.002 * math.sin(min(1, w * 2.2) * 3.14))
        h = .0016 * math.exp(-((k - 1) / .03) ** 2)
        if H:                                                                                   # kilif: dikisler, kenarda gerginlik kivrimlari
            q = (P.x, P.y, P.z); ed = smooth(k, .55, .98); h += .0014 * ed * rdg((math.sin(math.radians(a)) * .5, math.cos(math.radians(a)) * .5, k * .06), 15, 5) + .0012 * rdg(q, 19, 8) + .0006 * rdg(q, 45, 1)
            sm_ = math.exp(-((abs(P.x) - .046) / .0013) ** 2) * (k > .12); h += -.0012 * sm_ + .0007 * math.exp(-((abs(P.x) - .046) / .005) ** 2) - .0010 * math.exp(-((k - .945) / .006) ** 2)
        return P + n * h
    g.grid("Helmet", shell, (15, 32), (200, 420), "helmet", "head", center=C)
    def trim(u, v, H): a = v * 360 - 180; t = u * 5.5 - .9; P = S(th_of(rimz(a)), a); n = Sn(th_of(rimz(a)), a); return P + n * (.0045 * math.cos(t) - .0045) + U3 * (-.0050 * math.sin(t) + .001)
    g.grid("Helmet", trim, (3, 32), (12, 420), "rubber", "head", center=C)
    # ic dolgu: alinda, sakaklarda ve ensede tene degen yastik halkasi (kask bosta durmaz)
    def pads(u, v, H):
        a = v * 360 - 180; z = rimz(a); d = az(a); zz = z - .0055 + .034 * u; c = V_((0, C.y, zz)); h, _, _, ds = TB.ray_cast(c + d * .2, -d, .2); r = .2 - ds if h else .07; Pi = c + d * (r + .001); Po = S(th_of(zz), a, -.012); seg = .75 + .25 * abs(math.sin(math.radians(a * 4.5))) ** .3
        if (Po - Pi).dot(d) < .001: Po = Pi + d * .001
        q = Pi.lerp(Po, min(1, u * 2.4) if u < .42 else 1); q.z = z - .0055 * seg * math.sin(min(1, u * 2.4) * 3.14159) + .003 * u if u < .42 else zz; return q
    g.grid("Liner", pads, (4, 32), (24, 300), "liner", "head", center=V_((0, C.y, C.z - .2)))
    # yuzeye yatan aksesuarlar: hepsi kabuk fonksiyonundan
    def on(a, z, h=0.):
        th0 = th_of(z); R = Ex * .5 + Ey * .5
        def M(x, zz): th = th0 - zz / Ez; aa = a + math.degrees(x / (R * max(.35, math.sin(th)))); return S(th, aa) + Sn(th, aa) * h, Sn(th, aa)
        return M
    for s in (1, -1):                                                                           # yan ray, kabuga oturur
        g.pad("HKit", on(s * 84, zS + .021), (.128, .022, .0085), "polymer", "head", r=.003, lo=(5, 0), st=False, wr=0, step=.0016, disp=lambda x, z: -.0030 * (abs((x / .0105) % 1 - .5) > .30) * (abs(z) < .0065) - .001 * (abs(z) > .0085))
        g.pad("HKit", on(s * 128, C.z + .052), (.054, .044, .0024), "velcro", "head", r=.001, lo=(2, 1), wr=.0004)
        for x, z in ((-.056, zS + .021), (.056, zS + .021)): P, n = on(s * 84, z)(x, 0); g.lathe("HKit", P + n * .007, n, ((0, .0050), (.003, .0050), (.0036, .004)), "metal", "head", 0)
    g.pad("HKit", lambda x, z: (S(max(.02, abs(.10 + z / Ez)) , 0 if .10 + z / Ez > 0 else 180) + V_((x, 0, -x * x * 4.2)), V_((x * 8, -(.10 + z / Ez) * .9, 1)).normalized()), (.056, .092, .0026), "patch_acc", "head", r=.001, lo=(2, 3), wr=.0006)
    g.pad("HKit", on(180, C.z + .010), (.092, .052, .017), "nylon_c", "head", r=.009, lo=(3, 1), puff=.004, sag=.003, wob=.003, wr=.0014, disp=lambda x, z: -.0014 * math.exp(-((z - .014) / .0015) ** 2)); g.pad("HKit", on(180, C.z + .056), (.050, .026, .0026), "patch_acc", "head", r=.001, lo=(2, 0), wr=.0005)
    # NVG: yatak -> kol -> kopru -> iki tup, yukari katlanmis; her parca bir oncekine gomulu
    shz = zF + .034; g.pad("HKit", on(0, shz), (.052, .056, .0075), "polymer", "head", r=.003, lo=(2, 1), st=False, wr=0, step=.0016, disp=lambda x, z: -.0032 * (abs(x) < .011 and -.018 < z < .020) - .0015 * (abs(abs(x) - .019) < .0025 and abs(abs(z) - .019) < .0025))
    p, n = on(0, shz)(0, 0); f = flat(p + n * .004, V_((0, -1, .12)), 0); g.pad("NVG", f, (.026, .034, .020), "polymer", "head", r=.004, lo=(0, 0), st=False, wr=0, step=.0016, disp=lambda x, z: -.0015 * (abs(z) < .002)); pv = p + V_((0, -.022, .012)); up = V_((0, -.30, .95)).normalized(); fw = V_((0, -.95, -.30)).normalized()
    g.tube("NVG", [pv - up * .008, pv + up * .014, pv + up * .032], .0075, "polymer", "head", 6, 2, 16); cb = pv + up * .040; g.pad("NVG", flat(cb - fw * .010, fw, 0, up), (.066, .026, .022), "polymer", "head", r=.006, lo=(1, 0), st=False, wr=0, step=.0016, back=True, disp=lambda x, z: -.0012 * (abs(abs(x) - .012) < .0015))
    for x in (-.0335, .0335):
        q = cb + V_((x, 0, 0)) - up * .034; g.lathe("NVG", q, up, ((0, .0135), (.003, .0168), (.014, .0172), (.017, .0150), (.030, .0148), (.032, .0170), (.048, .0172), (.050, .0160), (.064, .0168), (.070, .0190), (.083, .0192), (.085, .0165), (.080, .0150)), "polymer", "head", 10); g.lathe("NVG", q + up * .0795, up, ((0, .0152), (.0015, .010), (.002, .001)), "lens", "head", 8); g.lathe("NVG", q - up * .002, up, ((0, .0125), (.003, .0128)), "lens", "head", 0)
    # kulaklik: kulagin tam ustunde, raya kolla bagli
    for s in (1, -1):
        d = V_((s, .10, 0)).normalized(); e = V_((ear.x * s, ear.y, ear.z)); h, _, _, ds = TB.ray_cast(V_((0, ear.y, ear.z)) + d * .3, -d, .3); base = V_((0, ear.y, ear.z)) + d * (.3 - ds - .012); F = flat(base, d, -6 * s)
        g.pad("Ears", F, (.066, .086, .020), "rubber", "head", r=.017, lo=(1, 1), st=False, wr=0, puff=.002, disp=lambda x, z: .0014 * rdg((x, z, 0), 40, 2)); F2 = flat(base + d * .018, d, -6 * s); g.pad("Ears", F2, (.056, .076, .024), "earcup", "head", r=.015, lo=(1, 1), st=False, wr=0, puff=.003, step=.0016, disp=lambda x, z: -.0016 * (abs(((x / .021) ** 4 + (z / .030) ** 4) ** .25 - 1) < .045) + .0010 * (abs(x) < .012 and abs(z + .004) < .015))
        q0 = F2(0, .028)[0] + d * .018; q1 = on(s * 84, zS + .021)(0, 0)[0] + d * .006; g.strap("Ears", [q0, q0.lerp(q1, .5) + d * .006, q1], [d] * 3, .013, "polymer", "head", th=.006, lo=3, st=False)
        if s > 0:
            m0 = F2(-.016, -.020)[0] + d * .012; mt = L["mouth"]; g.tube("Ears", [m0, m0 + V_((-.004, -.030, -.012)), V_((mt.x + .046, mt.y + .012, mt.z - .004)), V_((mt.x + .026, mt.y - .012, mt.z - .008))], .0024, "polymer", "head", 4, 8); mm = V_((mt.x + .022, mt.y - .014, mt.z - .008)); g.pad("Ears", flat(mm + V_((0, .006, 0)), V_((.3, -1, 0))), (.020, .013, .012), "rubber", "head", r=.0055, lo=(1, 0), st=False, wr=0, back=True)
    # ------------------------------------------------ 4 noktali cene kayisi, ten uzerinde
    mt = L["mouth"]; ch = V_((0, mt.y + .014, mt.z - .036)); ax_y = ear.y - .025
    def skin(p, off=.0022):
        """Bas ekseninden disari isinla ten yuzeyine izdusum."""
        c = V_((0, ax_y, min(p.z, ez))); c.z = p.z if p.z > ch.z - .004 else ch.z + .012; d = (p - c).normalized(); h, n, _, _ = TB.ray_cast(c + d * .25, -d, .25); return (h + n * off, n) if h else (p, d)
    for s in (1, -1):
        J = V_((s * .075, ear.y - .030, mt.z - .012)); aF, aR = s * 58, s * 140; F0 = S(th_of(rimz(aF) + .006), aF, -.010); R0 = S(th_of(rimz(aR) + .006), aR, -.010); Jp, Jn = skin(J, .0036); cup = V_((s * .020, ch.y, ch.z - .002))
        def run(a, z, n, first=None):
            pts = [skin(a.lerp(z, i / n)) for i in range(n + 1)]; P = [q[0] for q in pts]; N = [q[1] for q in pts]
            if first is not None: P[0] = first
            for _ in range(2): P = [P[0]] + [(P[i - 1] + P[i] * 2 + P[i + 1]) / 4 + N[i] * .0005 for i in range(1, n)] + [P[-1]]; N = [N[0]] + [(N[i - 1] + N[i] * 2 + N[i + 1]).normalized() for i in range(1, n)] + [N[-1]]
            return P, N
        for A0, n in ((F0, 6), (R0, 6)): P, N = run(A0, J, n, A0); g.strap("Chin", P, N, .0150, "webbing_d", "head", th=.0022, lo=7)
        P, N = run(J, cup, 6); g.strap("Chin", P, N, .0150, "webbing_d", "head", th=.0024, lo=8); g.pad("Chin", flat(Jp + Jn * .001, Jn, 20 * s), (.021, .021, .0045), "polymer", "head", r=.002, lo=(0, 0), st=False, wr=0, step=.0016)
        if s > 0: q, n = P[3], N[3]; g.pad("Chin", flat(q + n * .002, n, 62), (.018, .026, .006), "polymer", "head", r=.0025, lo=(0, 0), st=False, wr=0, step=.0016, disp=lambda x, z: -.001 * (abs(z) < .0015))
    def cupM(x, z):
        c = V_((0, ch.y + .045, ch.z)); a = math.radians(x / .046 * 57.3); e = z / .046; d = V_((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))); h, n, _, _ = TB.ray_cast(c + d * .15, -d, .15); return (h if h else c + d * .045) + d * .0012, d
    g.pad("Chin", cupM, (.038, .017, .0042), "rubber", "head", r=.0035, lo=(4, 1), st=False, wr=0, step=.0018, disp=lambda x, z: -.0012 * (abs((x / .009) % 1 - .5) > .38))


# ================================================================ 3) yuzeyler: gercek kumas/deri taramalari (Poly Haven, CC0) + kivrima, kenara ve kullanima bagli yipranma
FAM = {"camo": "camo", "scarf": "camo", "helmet": "helmet", "nylon_g": "nylon", "nylon_c": "nylon", "webbing_g": "nylon", "webbing_c": "nylon", "webbing_d": "nylon", "velcro": "nylon", "liner": "nylon", "patch_acc": "patch", "patch_unit": "patch", "lace": "nylon"}
FAM.update({k: "polymer" for k in ("polymer", "fde", "kneecap", "earcup", "rubber", "lens", "metal")}); FAM.update(glove="skin", boots="boots", skin="skin", eye="eye")


def surface(U, mt, kind, L, tex, seed=11):
    """Yuksek ag uzerinde calisan malzeme; bake icin soketleri dondurur."""
    import numpy as np
    mt.use_nodes = True; nt = mt.node_tree
    for n in [n for n in nt.nodes if n.type != "TEX_IMAGE" or not n.image]:
        if kind not in ("skin", "eye"): nt.nodes.remove(n)
    U.nt = nt; N_ = nt.nodes.new; noise, sm, mix, mul, V, mx, mn, ab, fr, sat, ball, total, st, m = U.noise, U.sm, U.mix, U.mul, U.V, U.mx, U.mn, U.ab, U.fr, U.sat, U.ball, U.total, U.st, U.m
    dif = None
    if kind in ("skin", "eye"): dif = U.base_source(mt)[1]
    P = N_("ShaderNodeTexCoord").outputs["Object"]; G = N_("ShaderNodeNewGeometry"); x, y, z = U.sep(P); nx, ny, nz_ = U.sep(G.outputs["Normal"]); pt = V(G.outputs["Pointiness"]); at = lambda n: U.attr(n, True)
    low, mid, hi = noise(P, 3.2, 5, seed=seed), noise(P, 14, 5, seed=seed + 1), noise(P, 75, 4, seed=seed + 2)
    an = N_("ShaderNodeAmbientOcclusion"); an.samples = 16; an.inputs["Distance"].default_value = .10; ao = V(an.outputs["AO"]); cav = sm(ao, .72, .20); tint, web, stc = at("a_tint"), at("a_web"), at("a_st")
    ridge, crease = sm(pt, .515, .58), sm(pt, .487, .43); H = low * 0; metal = low * 0; skin = low * 0; nb = None; rough = low * 0 + .88

    def scan(name, size, rot=0.):
        r = []
        for suf in ("Diffuse", "Rough"):
            im = bpy.data.images.load(os.path.join(tex, f"{name}_{suf}.jpg"), check_existing=True); im.colorspace_settings.name = "Non-Color"
            if "mean" not in im: a = np.zeros(len(im.pixels), "f"); im.pixels.foreach_get(a); a = a.reshape(-1, 4)[::97, :3] @ np.array((.3, .59, .11)); im["mean"] = float(a.mean()); im["dev"] = float(a.std())
            n = N_("ShaderNodeTexImage"); n.image = im; n.projection = "BOX"; n.projection_blend = .25; mp = N_("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / size,) * 3; mp.inputs["Rotation"].default_value = (rot, rot * .7, rot); nt.links.new(P if not isinstance(P, V) else P.s, mp.inputs[0]); nt.links.new(mp.outputs[0], n.inputs[0]); r.append((U.lum(n.outputs[0]) - im["mean"]) / max(im["dev"], .01))
        return r                                                                                # ~ -2..2 sapma

    def bevel(r): n = N_("ShaderNodeBevel"); n.samples = 10; n.inputs["Radius"].default_value = r; return n.outputs[0]
    ground = sm(z + (low - .5) * .20, .40, .02); knee = total([ball(P, L["calf_" + s] + Vector((0, -.07, 0)), .13, (1, .8, .8), (mid - .5) * .5) for s in "lr"]); elbow = total([ball(P, L["lowerarm_" + s] + Vector((0, .03, -.03)), .085, warp=(mid - .5) * .6, soft=.8) for s in "lr"]); seat = ball(P, L["pelvis"] + Vector((0, .15, -.06)), .17, (1, .8, 1), (mid - .5) * .6, .8)
    dust = sat(ground * .85 + knee * .45 + elbow * .35 + seat * .28 + sm(nz_, .60, .98) * .14) * (mid * .8 + .35); dustc = (.235, .190, .130)

    if kind in ("camo", "helmet"):
        ks = 1.5 if kind == "helmet" else 1.; q = U.vm("ADD", st(P, .80 * ks, .80 * ks, 1.25 * ks), U.vm("SCALE", U.nvec(P, 26), scale=.016)); n = lambda f, s, d=3, r=.5, v=q: noise(v, f, d, r, seed + s)
        c = mix((.250, .205, .138), (.150, .142, .085), sm(n(4.2, 1), .36, .64)); c = mix(c, (.092, .100, .058), sm(n(7.5, 2), .575, .595)); c = mix(c, (.132, .092, .058), sm(n(8.6, 3), .612, .630))
        c = mix(c, (.052, .040, .027), sm(noise(st(q, .7, .7, 1.7), 14, 4, .55, seed + 4, .8), .705, .718)); c = mix(c, (.330, .285, .205), sm(noise(st(q, .75, .75, 1.6), 17, 3, .5, seed + 5, .5), .728, .742))
        d, rg = scan("rough_linen", .42); col = mul(mul(c, 1 + d * .075), .76 + low * .18); H = H + d * .00016; rough = .90 + rg * .02 - ridge * .05
        rip = total([sm(ab(fr(a_ / .0085) - .5) * 2, .84, .93) * sm(ab(n_), .85, .65) for a_, n_ in ((x, nx), (y, ny), (z, nz_))]); H = H + rip * .00016; col = mul(col, 1 + rip * .045)
        w5 = U.vm("ADD", P, U.vm("SCALE", U.nvec(P, 30), scale=.006)); fine = m("POWER", sat(1 - ab(noise(w5, 62, 2, .5, seed + 9) - .5) * 5), 2); H = H + fine * .00045 * sm(low * .5 + mid * .5, .40, .62)
        col = mix(col, mul(U.hsv(col, .78, 1.0), 1.32), ridge * .42 + sm(mid * low, .30, .5) * .16); col = mul(col, 1 - crease * .30)                             # sirtlar agarir, cukurlar koyu
        seam = at("a_seam"); H = H - sm(seam, .0022, .0004) * .0007 + sm(ab(seam - .0045), .0032, .001) * .00045; col = mul(col, 1 - sm(ab(seam - .0065), .0011, .0003) * .28 - sm(seam, .0016, .0003) * .30)
        if kind == "camo":
            sw = total([ball(P, L["upperarm_" + s] + Vector((0, 0, -.11)), .13, (1, 1, .8), (low - .5) * .8, .7) for s in "lr"] + [ball(P, L["neck_01"] + Vector((0, 0, -.09)), .17, warp=(low - .5) * .7, soft=.7), ball(P, L["spine_01"] + Vector((0, .13, -.03)), .17, (.8, 1, 1.1), (low - .5) * .8, .7), ball(P, L["pelvis"] + Vector((0, -.10, .02)), .10, (.8, 1, 1.4), (low - .5) * .8, .7)])
            col = mul(col, 1 - sw * .30); rough = rough - sw * .14; ed = sm(sw, .02, .10) * sm(sw, .30, .14); col = mix(col, (.34, .31, .26), ed * .20 * mid)                # ter + tuz izi
            col = mix(col, (.095, .078, .055), sm(low * .5 + mid * .5, .60, .76) * .42)
        else: H = H + (noise(P, 120, 2, seed=3) - .5) * .0002; col = mix(col, (.30, .255, .185), sm(mid * hi, .36, .50) * .30 + sat(ridge) * .15)
        dz = sat(dust * .85)
    elif kind == "scarf":
        d, rg = scan("hessian_380", .30); chk = sm(ab(fr((x + y * .4 + (low - .5) * .03) / .030) - .5), .36, .42) * .5 + sm(ab(fr((z * 1.1 + y * .5 + (mid - .5) * .02) / .030) - .5), .36, .42) * .5
        col = mul(mix((.265, .215, .140), (.120, .105, .070), chk * .75), 1 + d * .09); H = H + d * .00016 + (noise(P, 60, 3, seed=2) - .5) * .0010; col = mix(mul(col, 1 - crease * .4), (.33, .28, .20), ridge * .35); col = mul(col, .80 + mid * .35); rough = .95 + rg * .01; dz = sat(dust * .5)
    elif FAM.get(kind) in ("nylon", "patch"):
        d, rg = scan("rough_linen", .30 if "web" not in kind else .20, .02); base = {"nylon_g": (.092, .094, .064), "webbing_g": (.105, .105, .072), "nylon_c": (.215, .162, .100), "webbing_c": (.235, .180, .115), "webbing_d": (.060, .058, .050), "velcro": (.074, .076, .054), "liner": (.030, .030, .028), "patch_acc": (.050, .130, .052), "patch_unit": (.190, .155, .105), "lace": (.150, .115, .075)}[kind]
        col = mul(base, .82 + tint * .34); col = mul(col, 1 + d * .045); H = H + d * .00007; rough = .86 + rg * .03
        if kind in ("nylon_g", "nylon_c"): col = mix(col, mul(U.hsv(col, .85), 1.22), web * .55); col = mul(col, 1 - (1 - web) * sm(cav, .15, .6) * .25); rough = rough - web * .10; H = H + web * m("SINE", z * 2600) * .00012
        if "webbing" in kind: H = H + m("SINE", (x + y + z) * 2300) * .00012; rough = rough - .10
        if kind == "velcro": H = H + (noise(P, 700, 2, seed=5) - .5) * .0009; rough = low * 0 + .97; col = mul(col, .8 + hi * .4)
        if kind == "patch_unit": ch = sm(ab(fr((z - ab(ab(x) - .036) * .8) / .012) - .5), .20, .15); col = mix(col, (.055, .052, .040), ch * .85); H = H + ch * .0004
        if kind == "patch_acc": col = mul(col, .85 + (noise(st(P, 1, 1, 6), 60, 2, seed=1)) * .3); H = H + m("SINE", z * 2800) * .00015
        nb = bevel(.0022); edge = sat(sm(U.dot(nb, G.outputs["True Normal"]), .97, .72) * .6 + sm(pt, .535, .62)); wear = edge * sm(mid, .42, .66); fade = sm(low * .55 + mid * .45, .44, .64)
        col = mix(col, mul(U.hsv(col, .62), 1.75), sat(wear * .60 + stc * .30)); col = mix(col, mul(U.hsv(col, .75), 1.22), fade * .55); col = mul(col, 1 - sm(noise(P, 9, 5, .6, seed + 5), .58, .74) * .32); dz = sat(dust * .75 + sm(noise(st(P, 1, 1, .5), 22, 4, seed=seed + 6), .60, .80) * .16 + cav * .14)
    elif kind in ("polymer", "fde", "kneecap", "earcup", "rubber", "metal", "lens"):
        base = {"polymer": (.036, .036, .034), "fde": (.190, .148, .095), "kneecap": (.165, .126, .078), "earcup": (.070, .074, .050), "rubber": (.026, .026, .025), "metal": (.11, .10, .085), "lens": (.012, .016, .020)}[kind]
        nb = bevel(.0016); edge = sm(U.dot(nb, G.outputs["True Normal"]), .985, .82); scr = sm(noise(st(P, 1, 1, .06), 160, 2, seed=2), .72, .78) + sm(noise(st(P, .07, 1, 1), 180, 2, seed=3), .74, .80); wear = sat(edge * sm(mid, .30, .60) * .9 + scr * sm(low * .5 + mid * .5, .45, .62) * (.9 if kind == "kneecap" else .5))
        col = mul(mul(base, .85 + tint * .3), .80 + mid * .4); wc = {"polymer": (.13, .128, .12), "fde": (.33, .27, .19), "kneecap": (.31, .255, .175), "earcup": (.17, .165, .135), "rubber": (.075, .073, .068), "metal": (.42, .40, .36), "lens": (.03, .034, .038)}[kind]
        col = mix(col, wc, wear * .70); H = H + (noise(P, 900, 2, seed=1) - .5) * .00016 - scr * .00025; grease = sm(noise(P, 24, 4, .6, seed + 4), .45, .70); rough = {"polymer": .56, "fde": .60, "kneecap": .66, "earcup": .58, "rubber": .74, "metal": .42, "lens": .07}[kind] + (hi - .5) * .16 - grease * (.14 if kind != "lens" else -.12) - wear * .06
        if kind == "metal": metal = low * 0 + .85 - wear * .1
        dz = sat(dust * .55 + cav * .16 + sm(noise(P, 13, 5, .62, seed + 8), .60, .78) * .22) * (.35 if kind == "lens" else 1); metal = metal * (1 - dz)
    elif kind == "glove":
        d, rg = scan("brown_leather", .22); col = mul((.150, .118, .078), .86 + tint * .2); kn = total([ball(P, L[f"{f}_01_{s}"] + Vector((0, 0, .012)), .030, warp=(mid - .5) * .3, soft=.6) for f in ("index", "middle", "ring", "pinky") for s in "lr"]); palm = sm(nz_, -.05, -.45)
        col = mix(col, (.062, .056, .046), sat(palm + kn * .85)); col = mul(col, 1 + d * .16); H = H + d * .00040 + (noise(st(P, 1, 1, 1), 85, 4, .6, seed=3) - .5) * .0016 + kn * .0008; rough = .72 + rg * .05 - palm * .12; col = mul(mix(col, mul(col, 1.7), ridge * .35), 1 - crease * .40); dz = sat(dust * .4 + sm(mid, .52, .78) * .38)
    elif kind == "boots":
        d, rg = scan("brown_leather", .24); d2, _ = scan("rough_linen", .30); toe = total([ball(P, L["ball_" + s] + Vector((0, -.03, .03)), .075, warp=(mid - .5) * .5, soft=.6) for s in "lr"]); sole = sm(z, .030, .025); up = sm(z, .10, .108)
        col = mul(mix((.205, .150, .092), (.180, .140, .092), up), 1 + d * .15 * (1 - up) + d2 * .08 * up); fx = m("SINE", y * 430 + (mid - .5) * 6) * total([ball(P, L["ball_" + s] + Vector((0, .035, .055)), .050, (.6, 1, 1), None, .8) for s in "lr"]); H = H + d * .00035 * (1 - up) + d2 * .00022 * up + fx * .0010 - sm(ab(z - .104), .0016, .0004) * .0007 - sm(ab(ball(P, L['ball_l'] + Vector((0, -.045, .02)), .075, soft=.9) + ball(P, L['ball_r'] + Vector((0, -.045, .02)), .075, soft=.9) - .30), .045, .012) * .0008 * sm(z, .034, .042)
        col = mix(col, (.34, .285, .20), sat(toe * sm(hi * .5 + mid * .5, .42, .62) * .65 + ridge * .30)); col = mul(col, 1 - crease * .35); col = mix(col, (.075, .062, .046), sole); H = H + sm(ab(fr(y / .015) - .5), .22, .12) * sole * .0018; rough = .80 + rg * .05 - toe * .06; dz = sat(ground * (mid * .9 + .30) * .85)
    elif kind == "skin":
        img = U.image(dif); li = U.lum(img); col = U.hsv(img, 1.02, .66); mt_ = L["mouth"]; nose = ball(P, mt_ + Vector((0, -.012, .042)), .030, warp=(mid - .5) * .2, soft=.9); chk_ = total([ball(P, mt_ + Vector((s * .047, .030, .038)), .036, warp=(mid - .5) * .4, soft=.95) for s in (1, -1)]); ears = total([ball(P, Vector((s * .082, L["eyes"].y + .10, L["eyes"].z - .02)), .038, soft=.7) for s in (1, -1)])
        eyes = total([ball(P, L["eye_" + s] + Vector((0, -.006, -.004)), .025, (.80, .8, 1.1), (mid - .5) * .3, .9) for s in "lr"]); col = U.shade(col, (1.06, .74, .66), sat(nose * .20 + chk_ * .34 + ears * .35)); col = U.shade(col, (.70, .60, .60), eyes * .55); fore = sm(z, L["eyes"].z + .012, L["eyes"].z + .045); col = U.shade(col, (1.05, .98, .84), fore * .35)
        mot = noise(P, 34, 5, .62, seed + 3); col = U.shade(col, (.86, .72, .68), sm(mot, .44, .72) * .45); col = U.shade(col, (.62, .46, .36), sm(U.voro(P, 210), .16, .06) * sm(noise(P, 40, 2, seed=9), .60, .72) * .55)                       # leke, cil
        bmask = ball(P, mt_ + Vector((0, .034, -.022)), .080, (.98, .72, 1.02), (mid - .5) * .35, .55) * sm(ball(P, mt_ + Vector((0, -.004, .001)), .021, (.72, .5, 2.2), None, .5), .75, .2); hair = sm(noise(st(P, 1, 1, .45), 900, 2, .6, seed=4), .44, .70)
        col = U.shade(col, (.66, .66, .70), bmask * .80); col = mix(col, (.055, .042, .034), bmask * hair * .80); br = []
        for s, e in ((1, L["eye_l"]), (-1, L["eye_r"])): d_ = U.sep(U.vm("SUBTRACT", P, e + Vector((s * .004, 0, .0190)))); arc = d_[2] + d_[0] * d_[0] * 8.0 - ab(d_[0]) * .02; br.append(sm(ab(arc + (hi - .5) * .003), .0058, .0012) * sm(ab(d_[0]), .025, .015) * sm(d_[1], .03, .015))
        strands = sm(noise(st(P, .55, 1, 1.0), 520, 2, seed=8), .30, .58); brow = mx(*br); col = U.shade(col, (.72, .66, .62), brow * .6); col = mix(col, (.050, .035, .025), brow * (.35 + strands * .50))
        hl = sm(z + (mid - .5) * .02, L["eyes"].z - .012, L["eyes"].z + .020) * sm(y, L["skull"].y - .050, L["skull"].y - .032); col = mix(col, (.050, .037, .028), hl * (.55 + strands * .35))
        dirt = sm(noise(P, 15, 5, .62, seed + 4), .52, .76); col = U.shade(col, (.60, .52, .44), dirt * .42); lips = ball(P, mt_ + Vector((0, -.006, 0)), .024, (.95, .5, 2.6), (hi - .5) * .2, .5); col = U.shade(col, (.92, .66, .64), lips * .6)
        H = H - sm(U.voro(P, 700), .22, .05) * .00016 + (noise(P, 330, 3, seed=5) - .5) * .00030 + (noise(st(P, 1, 1, 2.2), 95, 4, .6, seed) - .5) * .0006 + bmask * hair * .00018 + brow * strands * .0006; oil = sat(nose * .7 + fore * .55 + chk_ * .25); rough = .54 - oil * .15 * (.5 + mid) + dirt * .16 + bmask * .06 - lips * .12 + eyes * .02; skin = 1 - hl * .7; dz = low * 0; crease = crease * .4; col = mul(col, 1 - cav * .10)
    elif kind == "eye":
        img = U.image(dif); col = mul(U.hsv(img, .80, .62), .75 + ao * .25); rough = low * 0 + .045; dz = low * 0
    col = mix(col, dustc, sat(dz) * .72); rough = mx(rough, sat(dz) * .93) if kind != "eye" else rough
    if kind not in ("skin", "eye"): col = mul(col, 1 - cav * .30)
    b = N_("ShaderNodeBsdfPrincipled"); bp = N_("ShaderNodeBump"); bp.inputs["Strength"].default_value = 1; bp.inputs["Distance"].default_value = 1; U.put(H, bp.inputs["Height"])
    if nb is not None: U.put(nb, bp.inputs["Normal"])
    nt.links.new(bp.outputs[0], b.inputs["Normal"]); cc = N_("ShaderNodeCombineColor"); U.put(ao * .85 + .15, cc.inputs[0]); U.put(sat(1 - rough), cc.inputs[1]); U.put(sat(skin), cc.inputs[2]); out = N_("ShaderNodeOutputMaterial"); out.is_active_output = True; nt.nodes.active = out
    return dict(nt=nt, col=col, mask=cc.outputs[0], metal=sat(metal), e=N_("ShaderNodeEmission"), b=b, out=out)


# ================================================================ 4) birlestirme, bake, FBX
def mesh_ob(name, v, f, kind, mats, attrs=None):
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.materials.append(mats[kind]); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if attrs and kind in ("polymer", "metal", "lens"): me.set_sharp_from_angle(angle=.55)
    for k, a in (attrs or {}).items(): me.attributes.new(k, "FLOAT", "POINT").data.foreach_set("value", a)
    return ob


def join(obs, name):
    with bpy.context.temp_override(active_object=obs[0], object=obs[0], selected_editable_objects=obs, selected_objects=obs): bpy.ops.object.join()
    obs[0].name = obs[0].data.name = name; return obs[0]


def build(out, res, preview=False):
    import bmesh, numpy as np, time
    from mathutils.bvhtree import BVHTree
    from mathutils.kdtree import KDTree
    t0 = time.time(); U = up_module(); X = U.module("export_operators_unity.py", ('result = {"exported": main()}', "")); rig = U.load("Rifleman"); coll = bpy.context.scene.collection; dg = bpy.context.evaluated_depsgraph_get(); name = "Operator_Rifleman"; tex = os.path.join(out, "textures")
    kids = [c for c in rig.children if c.type == "MESH"]; body = next(c for c in kids if c.name.endswith("_Body")); eye = next(c for c in kids if "low-poly" in c.name); shoe = next(c for c in kids if "shoes" in c.name); suit0 = next(c for c in kids if "suit" in c.name); L = U.landmarks(rig, body)
    with bpy.data.libraries.load(os.path.join(out, "work", "sim.blend")) as (a, b_): b_.objects = ["SUIT_SIM", "COL"]
    sim, col = b_.objects
    for o in (sim, col): coll.objects.link(o)
    U.find_mouth(col, L)
    for c in (body, shoe):
        for md in c.modifiers:
            if md.type == "DECIMATE": md.show_viewport = False
    bd, ey, sh = (X["baked_copy"](c, coll, dg) for c in (body, eye, shoe))
    for c in kids: bpy.data.objects.remove(c, do_unlink=True)
    bpy.context.view_layer.update()
    vg = [g.name for g in sim.vertex_groups]
    # benzetimde duz kalan iki yer: yelek-kemer arasi sarkan gomlek ve kasiktan yayilan cekme kivrimlari
    nr_ = [v.normal.copy() for v in sim.data.vertices]; zp = L["pelvis"].z; cr = Vector((0, L["pelvis"].y, zp - .115))
    for v, n in zip(sim.data.vertices, nr_):
        p = v.co; aw = sum(q.weight for q in v.groups if vg[q.group].startswith(("upperarm", "lowerarm", "hand")))
        if p.z < .62: v.co += Vector((n.x, n.y, 0)) * (.013 * smooth(p.z, .148, .185) * (1 - smooth(p.z, .27, .42)) + .006 * smooth(p.z, .20, .30))    # paca bot agzina dokulur
        if aw > .3 or p.z < zp - .34: continue
        wst = smooth(p.z, zp + .045, zp + .075) * (1 - smooth(p.z, zp + .15, zp + .22)); an_ = math.atan2(p.x, -p.y); q = (math.cos(an_) * .16, math.sin(an_) * .16, p.z * 1.9 + .035 * math.sin(an_ * 2.3 + 1)); h = wst * (.007 + .017 * rdg(q, 9.5, 3.3) + .006 * rdg(q, 19, 1.7))
        d = p - cr; rr_ = d.length; k = smooth(rr_, .015, .06) * (1 - smooth(rr_, .15, .30)) * (1 - smooth(p.z, zp - .02, zp + .02)); th = math.atan2(d.z, abs(d.x) + .02); h += k * .0085 * (rdg((th * .30, rr_ * .30, (1 if p.x > 0 else 3) + (p.y > cr.y)), 11, 2.2) - .15)
        v.co += n * h
    sim.data.update()
    # dikis cizgisi uzakligi: MPFB kalibinin UV ada sinirlari = gercek yan / ic / kol dikisleri
    bm = bmesh.new(); bm.from_mesh(sim.data); uv = bm.loops.layers.uv.active; seams = [e for e in bm.edges if len(e.link_loops) == 2 and (e.link_loops[0][uv].uv - e.link_loops[1].link_loop_next[uv].uv).length > 1e-4]; pts = [e.verts[0].co.lerp(e.verts[1].co, k / 3) for e in seams for k in range(3)] + [e.verts[0].co.copy() for e in bm.edges if e.is_boundary]; bm.free(); kd = KDTree(max(1, len(pts)))
    for i, p in enumerate(pts): kd.insert(p, i)
    kd.balance(); print("HD dikis kenari", len(seams), flush=True)
    bvh = lambda *obs: BVHTree.FromPolygons([v.co for o in obs for v in o.data.vertices], [[i + sum(len(q.data.vertices) for q in obs[:k]) for i in p.vertices] for k, o in enumerate(obs) for p in o.data.polygons])
    T, TB = bvh(sim, sh), bvh(col); ks = KDTree(len(sim.data.vertices)); SW = [[(vg[q.group], q.weight) for q in v.groups if vg[q.group] in rig.data.bones and q.weight > .01] for v in sim.data.vertices]
    for v in sim.data.vertices: ks.insert(v.co, v.index)
    ks.balance()
    def cloth_w(p):
        w = {}
        for _, i, d in ks.find_n(p, 4):
            for n, k in SW[i]: w[n] = w.get(n, 0) + k / (d + .004)
        s = sum(w.values()); return {n: k / s for n, k in w.items()}
    g = build_gear(rig, L, T, TB, col, cloth_w); print("HD ekipman", round(time.time() - t0, 1), flush=True)
    LOM = {k: bpy.data.materials.new("lo_" + k) for k in FAM}
    for k, mt in LOM.items(): mt["k"] = FAM[k]; mt["kind"] = k
    HIM = {k: bpy.data.materials.new("hi_" + k) for k in FAM if k not in ("skin", "eye")}; skin_i = next(i for i, mt in enumerate(bd.data.materials) if mt and "Gloves" not in mt.name); HIM["skin"] = bd.data.materials[skin_i].copy(); HIM["eye"] = ey.data.materials[0].copy()
    # ---- organik parcalar: yuksek
    def hi_copy(o, lv, mats):
        q = o.copy(); q.data = o.data.copy(); coll.objects.link(q); 
        for i, k in enumerate(mats): q.data.materials[i] = HIM[k]
        if lv: U.apply(q, "SUBSURF", levels=lv)
        q.data.polygons.foreach_set("use_smooth", [True] * len(q.data.polygons)); q.data.attributes.new("a_tint", "FLOAT", "POINT").data.foreach_set("value", [.5] * len(q.data.vertices)); return q
    bk = ["skin" if i == skin_i else "glove" for i in range(len(bd.data.materials))]; gl = {i for p in bd.data.polygons if bk[p.material_index] == "glove" for i in p.vertices}; nr = [v.normal.copy() for v in bd.data.vertices]
    for i in gl: bd.data.vertices[i].co += nr[i] * .0014
    hB = hi_copy(bd, 2, bk); hE = hi_copy(ey, 1, ["eye"]); hS = hi_copy(sh, 2, ["boots"] * len(sh.data.materials)); hC = hi_copy(sim, 1, ["camo"] * max(1, len(sim.data.materials)))
    hC.data.attributes.new("a_seam", "FLOAT", "POINT").data.foreach_set("value", [min(.05, kd.find(v.co)[2]) for v in hC.data.vertices])
    HI = {"Body": [hB, hE], "Boot": [hS], "Suit": [hC]}
    for part, L_ in g.hi.items(): HI[part] = [join([mesh_ob("h", v, f, k, HIM, {"a_web": A, "a_st": S_, "a_tint": [t] * len(v)}) for v, f, A, S_, k, t in L_], "HI_" + part)]
    # ---- dusuk
    def setm(o, ks_):
        for i, k in enumerate(ks_): o.data.materials[i] = LOM[k]
    setm(bd, bk); setm(ey, ["eye"]); setm(sh, ["boots"] * len(sh.data.materials)); setm(sim, ["camo"] * max(1, len(sim.data.materials)))
    pr = [min(1., (.9 if v.co.y < L["skull"].y and L["mouth"].z - .05 < v.co.z < L["eyes"].z + .05 else .25) if v.co.z > L["neck_01"].z else .28) for v in bd.data.vertices]
    pf = [v for v in bd.data.vertices if v.co.z > L["eyes"].z + .075 or (v.co.z < L["neck_01"].z and abs(v.co.x) < .3)]; dead = {v.index for v in pf}     # kask / atki altinda gorunmeyen deri
    bm = bmesh.new(); bm.from_mesh(bd.data); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(v.index in dead for v in f.verts)], context="FACES"); keep = [v.index for v in bm.verts]; bm.to_mesh(bd.data); bm.free(); pr = [pr[i] for i in keep]
    fz = g_front = None; bm = bmesh.new(); bm.from_mesh(sim.data); zc = L["spine_03"].z; bmesh.ops.delete(bm, geom=[f for f in bm.faces if abs(f.calc_center_median().x) < .095 and zc - .03 < f.calc_center_median().z < zc + .19 and abs(f.normal.y) > .55 and abs(f.calc_center_median().y - L["spine_02"].y) > .05], context="FACES"); bm.to_mesh(sim.data); bm.free()
    LO, tr = {}, lambda o: U.tris(o)
    for part, L_ in g.lo.items():
        obs = []
        for v, f, k, w in L_:
            o = mesh_ob("l", v, f, k, LOM); G_ = {}
            for i, p in enumerate(v):
                for n, q in ({w: 1.} if isinstance(w, str) else w(p)).items():
                    if q > .004: (G_.get(n) or G_.setdefault(n, o.vertex_groups.new(name=n))).add([i], q, "REPLACE")
            o.data.uv_layers.new(name="UVMap"); obs.append(o)
        LO[part] = join(obs, "LO_" + part); U.apply(LO[part], "TRIANGULATE")
    U.lowpoly(bd, 5600, pr); U.lowpoly(sh, 1900); U.apply(ey, "TRIANGULATE"); LO.update(Body=join([bd, ey], "LO_Body"), Boot=sh); used = sum(tr(o) for o in LO.values()); print("HD dusuk", {k: tr(o) for k, o in LO.items()}, "kumasa kalan", 29800 - used, flush=True)
    dn = [min(1, .55 * math.exp(-(min((v.co - L[n + s]).length for n in ("lowerarm_", "calf_") for s in "lr") / .10) ** 2) + .25) for v in sim.data.vertices]; U.lowpoly(sim, 29800 - used, dn); LO["Suit"] = sim
    names = list(LO)
    for i, k in enumerate(names):
        o = LO[k]; o.data.uv_layers[0].name = "UVMap"
        for u in [u.name for u in o.data.uv_layers][1:]: o.data.uv_layers.remove(o.data.uv_layers[u])
        F = len(o.data.polygons); o.data.attributes.new("hd_part", "INT", "FACE").data.foreach_set("value", [i] * F); o.data.attributes.new("hd_org", "FLOAT", "FACE").data.foreach_set("value", [1. if k in ("Body", "Boot", "Suit") else 0.] * F)
        for a in ("a_tint", "a_seam"):
            if a in o.data.attributes: o.data.attributes.remove(o.data.attributes[a])
    if preview:
        clay(os.path.join(out, "work", "geo"), [o for q in HI.values() for o in q], ("front", "back34", "chest", "face", "faceside", "faceback", "legs"), 900); return
    ob = join([LO["Body"]] + [LO[k] for k in names if k != "Body"], "SK_" + name); U.only(ob)
    for v in [v for v in ob.vertex_groups if v.name not in rig.data.bones]: ob.vertex_groups.remove(v)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4); bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    n = U.make_uv(ob, L); print("HD ucgen", tr(ob), "ada", n, round(time.time() - t0, 1), flush=True)
    # ---- parca parca yuksek -> dusuk bake (bir parcanin isini komsusuna carpmaz)
    U.gpu(); sc = bpy.context.scene; tgt = bpy.data.materials.new("tgt"); tgt.use_nodes = True; ti = tgt.node_tree.nodes.new("ShaderNodeTexImage"); tgt.node_tree.nodes.active = ti; pcs = {}
    pid = np.zeros(len(ob.data.polygons), "i"); ob.data.attributes["hd_part"].data.foreach_get("value", pid)
    for i, k in enumerate(names):
        q = ob.copy(); q.data = ob.data.copy(); coll.objects.link(q); bm = bmesh.new(); bm.from_mesh(q.data); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[f for f, p in zip(bm.faces, pid) if p != i], context="FACES"); bm.to_mesh(q.data); bm.free(); q.data.materials.clear(); q.data.materials.append(tgt); q.data.polygons.foreach_set("material_index", [0] * len(q.data.polygons)); q.data.uv_layers.active = q.data.uv_layers["BakeUV"]; q.hide_render = True; pcs[k] = q
    ob.hide_render = True; col.hide_render = True; S = [surface(U, HIM[k], k, L, tex) for k in HIM if any(mt == HIM[k] for q in HI.values() for o in q for mt in o.data.materials)]; print("HD yuzey", len(S), flush=True)
    img = {}
    for what, spp in (("col", 12), ("normal", 16), ("mask", 32), ("metal", 4)):
        im = bpy.data.images.new("bk_" + what, res, res, alpha=False, float_buffer=True, is_data=True); im.pixels.foreach_set(np.full(res * res * 4, -1., "f")); im.update(); ti.image = im; sc.cycles.samples = spp
        for s in S:
            U.nt = s["nt"]
            if what == "normal": U.nt.links.new(s["b"].outputs[0], s["out"].inputs[0])
            else:
                for l in list(s["e"].inputs[0].links): U.nt.links.remove(l)
                U.put(s[what], s["e"].inputs[0]); U.nt.links.new(s["e"].outputs[0], s["out"].inputs[0])
        for k in names:
            for o in bpy.context.view_layer.objects: o.select_set(False)
            for o in HI[k]: o.select_set(True)
            pcs[k].hide_render = False; pcs[k].select_set(True); bpy.context.view_layer.objects.active = pcs[k]; e = {"Suit": .010, "Body": .004, "Boot": .006}.get(k, .007)
            bpy.ops.object.bake(type="NORMAL" if what == "normal" else "EMIT", use_selected_to_active=True, cage_extrusion=e, max_ray_distance=e * 2.6, margin=1, use_clear=False, normal_space="TANGENT"); pcs[k].hide_render = True
        a = np.zeros(res * res * 4, "f"); im.pixels.foreach_get(a); img[what] = a.reshape(res, res, 4)[:, :, :3].copy(); print("HD bake", what, round(time.time() - t0, 1), flush=True)
    nn = img["normal"]; ln = np.linalg.norm(nn * 2 - 1, axis=2); ok = (nn.min(2) > -.5) & (ln > .5) & (ln < 1.5) & (img["mask"][:, :, 0] > .001); print("HD kaplama", round(float(ok.mean()), 3), flush=True)
    for k in img: img[k] = np.clip(img[k], 0, 1)
    for _ in range(24):                                                                         # bosluklari komsudan doldur
        if ok.all(): break
        w = np.zeros(ok.shape, "f"); acc = {k: np.zeros_like(a) for k, a in img.items()}
        for ax in ((0, 1), (0, -1), (1, 1), (1, -1)):
            r = np.roll(ok, ax[1], ax[0]); w += r
            for k in img: acc[k] += np.roll(img[k], ax[1], ax[0]) * r[:, :, None]
        new = (~ok) & (w > 0)
        for k in img: img[k][new] = (acc[k][new].T / w[new]).T
        ok |= new
    img["normal"][~ok] = (.5, .5, 1); img["col"][~ok] = (.12, .11, .09); c = img["col"]; img["col"] = np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-6) ** (1 / 2.4) - .055)
    os.makedirs(os.path.join(out, "Textures_out"), exist_ok=True)
    def save(rgb, alpha, s):
        im = bpy.data.images.new("o_" + s, res, res, alpha=alpha is not None); im.colorspace_settings.name = "sRGB" if s == "BaseColor" else "Non-Color"; im.alpha_mode = "CHANNEL_PACKED" if alpha is not None else "STRAIGHT"; a = np.ones((res, res, 4), "f"); a[:, :, :3] = rgb
        if alpha is not None: a[:, :, 3] = alpha
        im.pixels.foreach_set(a.reshape(-1)); im.update(); im.filepath_raw = os.path.join(out, "Textures_out", f"T_{name}_{s}.png"); im.file_format = "PNG"; im.save()
    save(img["col"], None, "BaseColor"); save(img["normal"], None, "Normal"); save(img["mask"], img["metal"][:, :, 0], "Mask")
    # ---- FBX: upgrade_characters.main ile ayni duzen
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o != ob]: bpy.data.objects.remove(o, do_unlink=True)
    ob.hide_render = False; me = ob.data; me.materials.clear(); me.materials.append(bpy.data.materials.new("M_" + name)); me.uv_layers.remove(me.uv_layers["UVMap"]); me.uv_layers[0].name = "UVMap"
    for q in ("hd_part", "hd_org"): me.attributes.remove(me.attributes[q])
    me.polygons.foreach_set("material_index", [0] * len(me.polygons)); me.update(); ob.parent = rig; ob.matrix_parent_inverse = rig.matrix_world.inverted(); ob.modifiers.new("Armature", "ARMATURE").object = rig
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "Real_Rifleman.blend"), copy=True); rig.rotation_euler.z += math.pi; bpy.context.view_layer.update(); U.only(rig); ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(out, f"SK_{name}.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"}, apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y", add_leaf_bones=False, use_armature_deform_only=True, bake_anim=False, mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP")
    print("HD BITTI", round(time.time() - t0, 1), flush=True)


def opt(a, k, d): return a[a.index(k) + 1] if k in a else d


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:]
    if a[0] == "shots": shots(a[1], a[2], a[3], a[4].split(","), opt(a, "--pose", "stand"), int(opt(a, "--res", 700)), int(opt(a, "--spp", 64)))
    elif a[0] == "sim": simulate(a[1])
    elif a[0] == "geo": build(a[1], 512, preview=True)
    elif a[0] == "build": build(a[1], int(opt(a, "--res", 2048)))
