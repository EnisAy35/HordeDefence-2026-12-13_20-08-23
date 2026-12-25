"""HordeDefence - cevre modeli betiklerinin ortak yardimcilari (Blender, arayuzsuz).
Olculer Unity uzayinda yazilir (X sag, Y yukari, Z ileri, metre); U() Blender'a cevirir, export() ters cevirir.
"""
import bpy, bmesh, os, math, random
from mathutils import Vector, Matrix, noise

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "Assets", "Art", "Models", "Env")
LAYOUT = os.path.join(ROOT, "ArtSource", "Blender", "Environment", "layout.json")

# Materyal yuvasi adlari; Unity (Tools/Unity/VisualUpgrade.cs) ada gore gercek materyali atar.
SLOTS = {"Paint": (.35, .1, .06), "Glass": (.03, .05, .07), "Rubber": (.02, .02, .02), "Steel": (.25, .26, .27), "Rust": (.28, .13, .06),
         "Dark": (.015, .015, .015), "Concrete": (.42, .41, .39), "Trim": (.55, .54, .52), "Wall": (.4, .3, .25), "WindowLit": (1, .7, .35),
         "WindowCool": (.4, .65, 1), "Wood": (.36, .25, .14), "Canvas": (.2, .21, .13), "Olive": (.16, .18, .11), "Roof": (.1, .1, .1),
         "Awning": (.4, .06, .05), "Lamp": (1, .8, .5), "LightRed": (1, .05, .03), "Sand": (.42, .36, .25), "Foliage": (.2, .3, .1),
         "Hazard": (.6, .42, .05), "WallSteel": (.075, .08, .088), "WallTrim": (.13, .135, .14), "Plastic": (.02, .02, .025)}


def U(x, y, z):
    """Unity (x, y, z) -> Blender noktasi."""
    return Vector((-x, -z, y))


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for n, c in SLOTS.items():
        m = bpy.data.materials.new(n); m.diffuse_color = (*c, 1)


def obj(name, bm, slots, smooth=35):
    """bmesh -> obje. slots: yuva adlari, yuz.material_index sirasiyla. smooth: derece (None = duz)."""
    me = bpy.data.meshes.new(name); bm.normal_update(); bm.to_mesh(me); bm.free()
    for s in slots: me.materials.append(bpy.data.materials[s])
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if smooth is not None:
        me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(smooth))
    return o


def box(bm, c, s, mat=0, rot=None):
    """Unity uzayinda merkez c, boyut s; rot: Unity uzayinda (x, y, z) derece (once z, sonra x, sonra y)."""
    M = Matrix.Identity(3)
    if rot:
        rx, ry, rz = (math.radians(a) for a in rot)
        cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
        M = Matrix(((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))) @ Matrix(((1, 0, 0), (0, cx, -sx), (0, sx, cx))) @ Matrix(((cz, -sz, 0), (sz, cz, 0), (0, 0, 1)))
    vs = []
    for sx_, sy_, sz_ in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)):
        p = M @ Vector((sx_ * s[0] / 2, sy_ * s[1] / 2, sz_ * s[2] / 2))
        vs.append(bm.verts.new(U(c[0] + p.x, c[1] + p.y, c[2] + p.z)))
    fs = []
    for q in ((0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7), (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)):
        f = bm.faces.new([vs[i] for i in q]); f.material_index = mat; fs.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    return fs


def cyl(bm, a, b, ra, rb=None, n=10, mat=0, caps=True):
    """Unity uzayinda a -> b arasi (kesik) koni."""
    A, B = U(*a), U(*b); d = (B - A).normalized()
    t = d.orthogonal().normalized(); w = d.cross(t); rb = ra if rb is None else rb
    r1 = [bm.verts.new(A + (t * math.cos(k * math.tau / n) + w * math.sin(k * math.tau / n)) * ra) for k in range(n)]
    r2 = [bm.verts.new(B + (t * math.cos(k * math.tau / n) + w * math.sin(k * math.tau / n)) * rb) for k in range(n)]
    fs = [bm.faces.new((r1[k], r1[(k + 1) % n], r2[(k + 1) % n], r2[k])) for k in range(n)]
    if caps: fs += [bm.faces.new(r1[::-1]), bm.faces.new(r2)]
    for f in fs: f.material_index = mat
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    return fs


def fbm(p, scale, seed=0, octaves=5):
    """-1..1 arasi fraktal gurultu."""
    return noise.fractal(Vector(p) * scale + Vector((seed * 13.7, seed * 7.3, seed * 3.1)), 0.9, 2.1, octaves)


def displace(bm, amount, scale, seed=0, octaves=5, verts=None):
    """Noise displacement: koseler normal yonunde fraktal gurultuyle oynatilir."""
    bm.normal_update()
    for v, d in [(v, v.normal * fbm(v.co, scale, seed, octaves) * amount) for v in (verts or bm.verts)]: v.co += d


def export(o, folder=""):
    """Tek objeyi FBX yazar; Unity'de mesh koordinatlari U()'ya verilen degerlerle ayni cikar."""
    d = os.path.join(OUT, folder); os.makedirs(d, exist_ok=True)
    for x in bpy.context.scene.objects: x.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(filepath=os.path.join(d, o.name + ".fbx"), use_selection=True, object_types={"MESH"},
                             apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y", bake_space_transform=True,
                             mesh_smooth_type="OFF", colors_type="LINEAR", use_mesh_modifiers=True, path_mode="STRIP", bake_anim=False)
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    print("MODEL", o.name, "tris", tris, "boyut(Unity)", [round(o.dimensions[i], 3) for i in (0, 2, 1)], flush=True)
    return tris


def preview(objs, path, cols=4, gap=1.25, az=35, el=28):
    """Objeleri izgaraya dizip tek PNG render eder (Workbench, hizli kontrol icin)."""
    sc = bpy.context.scene; cell = max(max(o.dimensions) for o in objs) * gap
    for i, o in enumerate(objs): o.location = ((i % cols) * cell, -(i // cols) * cell, 0)
    rows = (len(objs) + cols - 1) // cols; c = Vector(((min(cols, len(objs)) - 1) * cell / 2, -(rows - 1) * cell / 2, cell * .15))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"; cam.data.ortho_scale = max(min(cols, len(objs)), rows * 1.2) * cell * 1.05; cam.data.clip_end = 5000
    a, e = math.radians(az), math.radians(el); d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.location = c + d * cell * 20; cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_cavity = True; sc.display.shading.show_shadows = True
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1000; sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    for o in objs: o.location = (0, 0, 0)
