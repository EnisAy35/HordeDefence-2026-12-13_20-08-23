"""HordeDefence - cevre PBR dokulari: Blender shader dugumleri (Noise/Voronoi) + Cycles bake. Dis kaynak yok.
Calistirma (proje kokunden, arayuzsuz):
  blender -b --factory-startup -P Tools/Blender/build_env_textures.py [-- Asphalt Brick ...]
Cikti: Assets/Art/Textures/Env/T_<Ad>_{Albedo,Normal,Mask}.png  (dikissiz doseme)
  Albedo: renk carpani, dogrusal ortalama 0.5 (shader: _BaseColor * tex * 2) -> ana renk materyalde kalir
  Mask  : R = AO, G = puruzsuzluk, B = yukseklik (ortalama 0.5, +-2.75 sigma)
Dikissizlik: gurultu 4B torus uzerinde orneklenir (cos u, sin u, cos v, sin v); hucre desenleri mod ile sarilir.
"""
import bpy, os, sys, math
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "Assets", "Art", "Textures", "Env")
RES = 1024
nt = None


class V:
    """Skaler dugum cikisi: Python islecleri Math dugumune cevrilir."""
    def __init__(self, s): self.s = s
    def __add__(self, o): return m("ADD", self, o)
    __radd__ = __add__
    def __sub__(self, o): return m("SUBTRACT", self, o)
    def __rsub__(self, o): return m("SUBTRACT", o, self)
    def __mul__(self, o): return m("MULTIPLY", self, o)
    __rmul__ = __mul__
    def __truediv__(self, o): return m("DIVIDE", self, o)


def m(op, *a):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op
    for i, x in enumerate(a):
        if isinstance(x, V): nt.links.new(x.s, n.inputs[i])
        else: n.inputs[i].default_value = float(x)
    return V(n.outputs[0])


def mx(a, b): return m("MAXIMUM", a, b)
def mn(a, b): return m("MINIMUM", a, b)
def floor(a): return m("FLOOR", a)
def frac(a): return m("FRACT", a)
def mod(a, b): return m("FLOORED_MODULO", a, b)
def ab(a): return m("ABSOLUTE", a)
def sin(a): return m("SINE", a)
def lerp(a, b, t): return a * (1 - t) + b * t if isinstance(t, V) else a * (1 - t) + b * t


def sm(x, lo, hi):
    n = nt.nodes.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"
    nt.links.new(x.s, n.inputs["Value"])
    n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = lo, hi
    return V(n.outputs[0])


def xyz(x, y, z):
    n = nt.nodes.new("ShaderNodeCombineXYZ")
    for i, a in enumerate((x, y, z)):
        if isinstance(a, V): nt.links.new(a.s, n.inputs[i])
        else: n.inputs[i].default_value = float(a)
    return n.outputs[0]


def torus(fu, fv, seed, wu=0, wv=0):
    """Doku basina fu x fv hucrelik dikissiz 4B koordinat; wu/wv egrilik (doku birimi)."""
    a, b = (U + wu) * math.tau, (W + wv) * math.tau
    ru, rv, o = fu / math.tau, fv / math.tau, seed * 17.31
    return xyz(m("COSINE", a) * ru + o, sin(a) * ru + o * .7, m("COSINE", b) * rv - o), sin(b) * rv + o * 1.3


def noise(f, seed, detail=5, rough=.55, dist=0, fv=None, warp=(0, 0)):
    """0..1 arasi gurultu (ortalama 0.5, karsitlik artirilmis)."""
    vec, w = torus(f, fv or f, seed, *warp)
    n = nt.nodes.new("ShaderNodeTexNoise"); n.noise_dimensions = "4D"
    nt.links.new(vec, n.inputs["Vector"]); nt.links.new(w.s, n.inputs["W"])
    n.inputs["Scale"].default_value = 1; n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough; n.inputs["Distortion"].default_value = dist
    return m("ADD", (V(n.outputs[0]) - .5) * 1.7, .5)


def voronoi(f, seed, edge=False, warp=(0, 0)):
    """(uzaklik, hucre kimligi) ya da edge=True ise hucre kenarina uzaklik."""
    vec, w = torus(f, f, seed, *warp)
    n = nt.nodes.new("ShaderNodeTexVoronoi"); n.voronoi_dimensions = "4D"
    n.feature = "DISTANCE_TO_EDGE" if edge else "F1"
    nt.links.new(vec, n.inputs["Vector"]); nt.links.new(w.s, n.inputs["W"])
    n.inputs["Scale"].default_value = 1
    if edge: return V(n.outputs["Distance"])
    s = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(n.outputs["Color"], s.inputs[0])
    return V(n.outputs["Distance"]), V(s.outputs[0])


def rnd(a, b, seed):
    n = nt.nodes.new("ShaderNodeTexWhiteNoise"); n.noise_dimensions = "3D"
    nt.links.new(xyz(a, b, seed), n.inputs["Vector"])
    return V(n.outputs["Value"])


def cracks(f, seed, width, keep=.52, warp=.05):
    wu, wv = (noise(9, seed + 1, 6, .6) - .5) * warp, (noise(9, seed + 2, 6, .6) - .5) * warp
    line = 1 - sm(voronoi(f, seed, True, (wu, wv)), 0, width)
    return line * sm(noise(4, seed + 3, 2), keep, keep + .1)


def grey(c): return (c, c, c)
def tint(c, r, g, b): return (c * r, c * g, c * b)
def mix3(a, b, t): return tuple(lerp(x, y, t) for x, y in zip(a, b))


# ---- yuzeyler: (renk, yukseklik, puruzsuzluk, normal siddeti)
def Asphalt():
    d, cid = voronoi(95, 1); stone = 1 - sm(d, .28, .62)
    d2, cid2 = voronoi(210, 2); grit = 1 - sm(d2, .2, .6)
    big, mid, fine = noise(3, 3, 6), noise(18, 4, 8, .65), noise(240, 5, 3)
    cr = mx(cracks(5, 6, .035, .47, .09), cracks(16, 10, .06, .6) * .85)
    wear = sm(big, .5, .72)                                   # asinmis bolge: agrega ortaya cikar
    h = .45 + stone * (cid * .2 + .1) * (wear * .7 + .5) + grit * .08 + (mid - .5) * .16 + (big - .5) * .2 - cr * .6
    c = .62 + stone * (cid - .35) * (wear * .9 + .35) + (cid2 - .5) * grit * .3 + (big - .5) * .45 + (mid - .5) * .35 + (fine - .5) * .15
    c = c * (1 - cr * .78)
    oil = sm(noise(5, 14, 4, .5, .4), .68, .8)
    return tint(c * (1 - oil * .45), 1.03, 1, .95), h, .42 + oil * .35 + (.5 - mid) * .4 - stone * .08, 3.4


def Concrete():
    big, mid, fine = noise(3, 21, 6), noise(14, 22, 9, .68), noise(260, 23, 3)
    d, cid = voronoi(42, 24); pore = (1 - sm(d, .08, .24)) * sm(cid, .6, .62)
    cr = cracks(4, 25, .02, .53, .1)
    streak = noise(38, 29, 5, .6, 0, 3)                       # yagmur akintisi (dikey)
    chip = sm(noise(9, 30, 8, .62), .71, .75)
    h = .62 + (mid - .5) * .22 + (fine - .5) * .05 + (big - .5) * .12 - pore * .4 - cr * .5 - chip * (.22 + (mid - .5) * .4)
    c = (.78 + (big - .5) * .5 + (mid - .5) * .42 + (streak - .5) * .35 + (fine - .5) * .1) * (1 - pore * .4) * (1 - cr * .62) * (1 + chip * .16)
    rust = sm(noise(4, 31, 5) + (streak - .5) * .5, .74, .9)
    return mix3(tint(c, 1.03, 1, .94), tint(c, 1.0, .72, .5), rust * .55), h, .45 + (mid - .5) * .55 - chip * .2, 3.4


def Pavers():
    n = 4
    e0 = (noise(26, 41, 6, .6) - .5) * .035
    fu, fv = frac(U * n), frac(W * n)
    e = mn(mn(fu, 1 - fu), mn(fv, 1 - fv)) + e0
    cu, cv = mod(floor(U * n), n), mod(floor(W * n), n)
    cid, tilt = rnd(cu, cv, 1.5), rnd(cu, cv, 2.5)
    slab = sm(e, .012, .04)
    big, mid, fine = noise(3, 42, 6), noise(16, 43, 9, .66), noise(250, 44, 3)
    cr = cracks(5, 45, .028, .55, .08)
    d, k = voronoi(120, 49); ag = (1 - sm(d, .2, .5)) * k
    h = slab * (.6 + cid * .1 + (fu - .5) * (tilt - .5) * .12) + (mid - .5) * .14 + (fine - .5) * .05 - cr * .4
    c = (.66 + cid * .26 + (mid - .5) * .45 + (big - .5) * .5 + ag * .12) * (1 - cr * .6)
    moss = (1 - slab) * sm(noise(5, 46, 5), .42, .6)
    return mix3(tint(c * (slab * .7 + .3), 1.02, 1, .95), tint(mid * .5 + .1, .62, .9, .34), moss * .85), h, .42 + (big - .5) * .6, 4.2


def Brick():
    rows, cols = 18, 6
    wob = noise(30, 51, 7, .62) - .5
    r = floor(W * rows); u = U * cols + mod(r, 2) * .5
    cu, cv = mod(floor(u), cols), mod(r, rows)
    fu, fv = frac(u), frac(W * rows)
    ex, ey = mn(fu, 1 - fu) * (100 / cols), mn(fv, 1 - fv) * (100 / rows)
    face = sm(mn(ex, ey) + wob * .75, .28, .62)
    a, b, t = rnd(cu, cv, 3.5), rnd(cu, cv, 4.5), rnd(cu, cv, 5.5)
    big, mid, fine = noise(3, 52, 5), noise(24, 53, 9, .68), noise(260, 54, 3)
    spall = sm(noise(11, 55, 7, .6), .7, .75) * face
    burnt = sm(b, .84, .88)
    h = face * (.6 + a * .16 + (fv - .5) * (t - .5) * .2) + (mid - .5) * .2 + (fine - .5) * .06 - spall * .2
    bc = .5 + a * .42 + (mid - .5) * .6 + (big - .5) * .35 + spall * .22
    bc = bc * (1 - burnt * .5)
    brick = (bc * (1.08 + b * .1), bc * (.92 - b * .12), bc * (.86 - b * .14))
    mort = .8 + (mid - .5) * .5 + (big - .5) * .3
    soot = 1 - sm(noise(4, 56, 6, .6, 0, 2), .55, .85) * .4
    return tuple(x * soot for x in mix3(tint(mort, .9, 1.25, 1.5), brick, face)), h, .3 + face * .16 + (mid - .5) * .35, 4.4


def Plaster():
    big, mid, fine = noise(3, 61, 6), noise(16, 62, 9, .66), noise(300, 63, 2)
    trowel = noise(12, 64, 6, .55, 1.2)
    peel = sm(noise(6, 65, 9, .6) + (big - .5) * .25, .665, .685)
    rim = sm(noise(6, 65, 9, .6) + (big - .5) * .25, .62, .665) - peel
    cr = cracks(4, 66, .018, .5, .12)
    streak = noise(44, 67, 5, .6, 0, 2.5)
    h = .7 + (trowel - .5) * .1 + (fine - .5) * .06 + rim * .05 - peel * (.3 - (mid - .5) * .5) - cr * .35
    c = (.86 + (big - .5) * .4 + (streak - .5) * .5 + (trowel - .5) * .12) * (1 - cr * .55)
    under = .5 + (mid - .5) * .6
    return mix3(tint(c, 1.02, 1, .96), tint(under, .95, .95, .98), peel), h, .4 + (mid - .5) * .35 - peel * .2, 3.8


def Metal():
    big, mid, fine = noise(4, 71, 7, .6), noise(26, 72, 9, .7), noise(200, 73, 4, .7)
    scr = noise(4, 74, 4, .6, 0, 190)
    k = big + (mid - .5) * .35
    rust, deep = sm(k, .6, .68), sm(k, .7, .82)
    drip = sm(noise(50, 75, 5, .6, 0, 2.5) + (big - .5) * .4, .66, .82) * (1 - rust)
    h = .62 + (scr - .5) * .04 + rust * (.08 + (mid - .5) * .5) - deep * (.14 + (fine - .5) * .3)
    c = .78 + (scr - .5) * .25 + (big - .5) * .25 - drip * .22
    r = .5 + (mid - .5) * .9 + (fine - .5) * .3
    rc = mix3(tint(r, 1.5, .72, .3), tint(r, .75, .36, .2), deep)
    return mix3(mix3(grey(c), tint(c, 1.15, .8, .55), drip * .7), rc, rust), h, .82 - rust * .62 + (scr - .5) * .25, 3.0


def Burlap():
    n = 64
    wu, wv = (noise(10, 81, 4) - .5) * .012, (noise(10, 82, 4) - .5) * .012
    u, v = (U + wu) * n, (W + wv) * n
    par = mod(floor(u) + floor(v), 2)
    ru, rv = 1 - ab(frac(u) - .5) * 2, 1 - ab(frac(v) - .5) * 2
    th = lerp(m("POWER", ru, .5), m("POWER", rv, .5), par)
    yarn = lerp(rnd(mod(floor(u), n), 0, 1.5), rnd(0, mod(floor(v), n), 2.5), par)
    big, fine = noise(5, 83, 7, .6), noise(180, 84, 5, .7)
    h = .25 + th * .42 + (big - .5) * .3 + (fine - .5) * .18
    c = .35 + th * .42 + (yarn - .5) * .25 + (big - .5) * .6 + (fine - .5) * .3
    return tint(c, 1.04, 1, .92), h, .3 + (big - .5) * .2, 3.2


def Wood():
    n = 5
    k = mod(floor(U * n), n); o = rnd(k, 0, 7.5)
    fu = frac(U * n); e = mn(fu, 1 - fu) + (noise(3, 91, 4, .5, 0, 20) - .5) * .02
    gap = sm(e, .012, .04)
    warp = (noise(6, 92, 5, .55, 0, 2) - .5) * .06 + o
    grain = noise(110, 93, 6, .65, 0, 3)
    ring = sin((U * n * 5 + warp * 60) * math.tau) * .5 + .5
    big = noise(4, 94, 6)
    split = sm(noise(70, 95, 4, .6, 0, 2.2), .73, .78)
    h = gap * .6 + (grain - .5) * .26 + ring * .06 - split * .3
    c = (.55 + o * .35 + (grain - .5) * .6 - ring * .13 + (big - .5) * .45) * (gap * .82 + .18) * (1 - split * .6)
    return tint(c, 1.08, 1, .9), h, .35 + (grain - .5) * .35, 3.6


def Ground():
    big, mid, fine = noise(3, 101, 6), noise(20, 102, 9, .68), noise(220, 103, 4, .7)
    d, cid = voronoi(34, 104); peb = (1 - sm(d, .16, .4)) * sm(cid, .5, .55)
    blade = noise(150, 105, 4, .6, 1.5)
    g = sm(big + (mid - .5) * .5, .44, .58)
    h = .35 + (big - .5) * .3 + (mid - .5) * .35 + peb * .28 * (1 - g) + g * (blade * .3) + (fine - .5) * .1
    soil = .55 + (mid - .5) * .8 + (fine - .5) * .35 + peb * (cid - .4) * .9
    grass = .3 + blade * .6 + (mid - .5) * .5
    dry = sm(noise(7, 106, 5), .5, .75)
    gc = mix3(tint(grass, .7, .95, .36), tint(grass, 1.15, 1.0, .5), dry)
    return mix3(tint(soil, 1.12, .95, .74), gc, g), h, .22 + (big - .5) * .3, 3.6


def puff(seed, flame):
    """2x2 atlas (4 farkli obek): duman ya da alev parcacigi. (renk, alfa)"""
    fu, fv = frac(U * 2) - .5, frac(W * 2) - .5
    n, f = noise(9, seed, 8, .62, .6), noise(26, seed + 3, 6, .6)
    if flame:                                                 # alev: altta genis, uste sivrilen dil
        r = m("SQRT", fu * fu * (4.5 + (fv + .5) * 14) + fv * fv * 3.4)
        a = 1 - sm(r + (n - .5) * .75 + (f - .5) * .3, .3, .78)
        a = a * (1 - sm(m("SQRT", fu * fu + fv * fv), .36, .49))
        return (a * 1.0 + .1, a * a * .75 + .04, a * a * a * .4), a
    r = m("SQRT", fu * fu + fv * fv) * 2
    a = (1 - sm(r + (n - .5) * .8 + (f - .5) * .25, .35, .95)) * (1 - sm(r, .7, .97))
    c = .55 + (f - .5) * .5 + (n - .5) * .5 + fv * .35        # ustten hafif aydinlik
    return grey(c), a


def Smoke(): return puff(111, False)
def Flame(): return puff(121, True)


def build_sprite(fn, obj):
    global nt, U, W
    mat = bpy.data.materials.new(fn.__name__); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear(); obj.data.materials.clear(); obj.data.materials.append(mat)
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sp.inputs[0]); U, W = V(sp.outputs[0]), V(sp.outputs[1])
    rgb, a = fn()
    em, out = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    img = bpy.data.images.new("bake", 512, 512, float_buffer=True); img.colorspace_settings.name = "Non-Color"
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; nt.nodes.active = tex
    got = []
    for sock in (xyz(*rgb), xyz(a, a, a)):
        nt.links.new(sock, em.inputs["Color"]); bpy.ops.object.bake(type="EMIT", margin=0, use_clear=True)
        px = np.empty(512 * 512 * 4, np.float32); img.pixels.foreach_get(px); got.append(px.reshape(512, 512, 4)[..., :3])
    px = np.ones((512, 512, 4), np.float32)
    px[..., :3] = np.clip(got[0], 0, 1) ** (1 / 2.2); px[..., 3] = np.clip(got[1][..., 0], 0, 1)
    o = bpy.data.images.new("s", 512, 512, alpha=True); o.alpha_mode = "STRAIGHT"; o.colorspace_settings.name = "Non-Color"
    o.pixels.foreach_set(px.ravel()); o.file_format = "PNG"
    o.filepath_raw = os.path.join(ROOT, "Assets", "Art", "Materials", "Fx", f"T_{fn.__name__}.png"); o.save()
    print("SPRITE", fn.__name__, flush=True)


ALL = [Asphalt, Concrete, Pavers, Brick, Plaster, Metal, Burlap, Wood, Ground]


def blur(a, s):
    kx, ky = np.fft.rfftfreq(a.shape[1]), np.fft.fftfreq(a.shape[0])
    return np.fft.irfft2(np.fft.rfft2(a) * np.exp(-2 * (np.pi * s) ** 2 * (kx[None] ** 2 + ky[:, None] ** 2)), a.shape)


def save(name, rgb, gamma):
    if gamma:
        rgb = np.where(rgb <= .0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 1e-6) ** (1 / 2.4) - .055)
    img = bpy.data.images.new(name, RES, RES, alpha=False)
    img.colorspace_settings.name = "Non-Color"                # degerler hazir kodlu, donusum yapma
    px = np.ones((RES, RES, 4), np.float32); px[..., :3] = np.clip(rgb, 0, 1)
    img.pixels.foreach_set(px.ravel())
    img.file_format = "PNG"; img.filepath_raw = os.path.join(OUT, name + ".png"); img.save()
    bpy.data.images.remove(img)


def build(fn, obj):
    global nt, U, W
    name = fn.__name__
    mat = bpy.data.materials.new(name)
    try: mat.use_nodes = True
    except Exception: pass
    nt = mat.node_tree; nt.nodes.clear()
    obj.data.materials.clear(); obj.data.materials.append(mat)
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sp.inputs[0]); U, W = V(sp.outputs[0]), V(sp.outputs[1])
    rgb, h, s, depth = fn()
    em, out = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    img = bpy.data.images.new("bake", RES, RES, float_buffer=True); img.colorspace_settings.name = "Non-Color"
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; nt.nodes.active = tex
    got = []
    for sock in (xyz(*rgb), xyz(h, s, 0)):
        nt.links.new(sock, em.inputs["Color"])
        bpy.ops.object.bake(type="EMIT", margin=0, use_clear=True)
        px = np.empty(RES * RES * 4, np.float32); img.pixels.foreach_get(px)
        got.append(px.reshape(RES, RES, 4)[..., :3].astype(float))
    bpy.data.images.remove(img)
    col, hh, sm_ = np.maximum(got[0], .01), got[1][..., 0], got[1][..., 1]
    dx = (np.roll(hh, -1, 1) - np.roll(hh, 1, 1)) * depth
    dy = (np.roll(hh, -1, 0) - np.roll(hh, 1, 0)) * depth     # Blender goruntusu alttan baslar: V yukari
    n = np.stack([-dx, -dy, np.ones_like(dx)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    ao = 1 - np.maximum(blur(hh, 12) - hh, 0) * 2.2 - np.maximum(blur(hh, 3) - hh, 0) * 1.6
    save(f"T_{name}_Albedo", col * (.5 / col.mean()), True)
    save(f"T_{name}_Normal", n * .5 + .5, False)
    save(f"T_{name}_Mask", np.stack([np.clip(ao, .2, 1), sm_, np.clip(.5 + (hh - hh.mean()) / (5.5 * hh.std()), 0, 1)], -1), False)
    print("DOKU", name, "nodes", len(nt.nodes), "h", round(float(hh.std()), 3), flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    pick = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"
    sc.cycles.samples = 8; sc.cycles.use_denoising = False
    pr = bpy.context.preferences.addons["cycles"].preferences
    for dt in ("OPTIX", "CUDA"):
        try:
            pr.compute_device_type = dt; pr.get_devices()
            for d in pr.devices: d.use = d.type == dt
            if any(d.use for d in pr.devices): sc.cycles.device = "GPU"; break
        except Exception: pass
    bpy.ops.mesh.primitive_plane_add(size=1); obj = bpy.context.object
    for fn in ALL:
        if not pick or fn.__name__ in pick: build(fn, obj)
    for fn in (Smoke, Flame):
        if not pick or fn.__name__ in pick: build_sprite(fn, obj)


main()
