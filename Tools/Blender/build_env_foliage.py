"""HordeDefence - instanced bitki modelleri (Blender, arayuzsuz). Dokusuz: renk kose renginde, alfa = ruzgar agirligi.
Calistirma (proje kokunden):
  blender -b --factory-startup -P Tools/Blender/build_env_foliage.py [-- --preview <klasor>]
Cikti: Assets/Art/Models/Env/Foliage/SM_*.fbx  (HordeDefence/Foliage shader'i, tek yuva)
"""
import bpy, os, sys, math, random
from mathutils import Vector as Vec
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hd_env as hd

UP = Vec((0, 1, 0))
R = random.Random(1)


def rr(a, b): return R.uniform(a, b)
def polar(a, y=0.0): return Vec((math.cos(a), y, math.sin(a)))
def mixc(a, b, t): return tuple(x + (y - x) * t for x, y in zip(a, b))
def shade(c, k): return tuple(x * k for x in c)


class Mesh:
    """Unity uzayinda kose listesi; her kosenin konumu, normali, rengi (RGB dogrusal) ve ruzgar agirligi var."""
    def __init__(self): self.p, self.n, self.c, self.f = [], [], [], []

    def v(self, p, n, c, w):
        self.p.append(Vec(p)); self.n.append(Vec(n).normalized()); self.c.append((*c, max(0, min(1, w))))
        return len(self.p) - 1

    def face(self, *ids):
        """Sarim yonu kose normallerine uydurulur: on yuz, isik normaliyle ayni tarafa bakar."""
        a, b, c = (self.p[i] for i in ids[:3])
        if (b - a).cross(c - a).dot(sum((self.n[i] for i in ids), Vec())) < 0: ids = ids[::-1]
        self.f.append(ids)

    def build(self, name):
        me = bpy.data.meshes.new(name)
        # U() sol elden sag ele gecer (det -1): sarim ters cevrilir
        me.from_pydata([hd.U(*p) for p in self.p], [], [f[::-1] for f in self.f])
        me.materials.append(bpy.data.materials["Foliage"])
        at = me.color_attributes.new("Color", "FLOAT_COLOR", "CORNER")
        for lp in me.loops: at.data[lp.index].color = self.c[lp.vertex_index]
        me.color_attributes.active_color = at; me.color_attributes.render_color_index = 0
        me.shade_smooth()
        me.normals_split_custom_set_from_vertices([hd.U(*n) for n in self.n])
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        return o

    # ---- parcalar
    def blade(self, base, az, length, width, lean, c0, c1, segs=2, w0=0.0, w1=1.0, twist=0.0, nup=.75):
        """Egilen, ucu sivri ot yapragi. lean: ucun yatay kaymasi / boy."""
        out = polar(az); side = polar(az + math.pi / 2 + twist)
        prev = None
        for i in range(segs + 1):
            t = i / segs
            q = Vec(base) + out * (lean * length * t ** 1.8) + UP * (length * t * (1 - .35 * lean * t))
            n = (UP * nup + out * (1 - nup)).normalized(); c = mixc(c0, c1, t); w = w0 + (w1 - w0) * t
            if i == segs:
                self.face(prev[0], prev[1], self.v(q, n, c, w))
            else:
                hw = side * width * .5 * (1 - .45 * t)
                cur = (self.v(q - hw, n - side * .25, c, w), self.v(q + hw, n + side * .25, c, w))
                if prev: self.face(prev[0], prev[1], cur[1], cur[0])
                prev = cur

    def leaf(self, base, d, nrm, length, width, c0, c1, droop=.2, fold=.15, w0=.3, w1=.8, mid=.42, sn=None):
        """4 ucgenlik yaprak: orta damar kivrik, uc sarkik. nrm: yaprak ust yonu; sn: isik normali (kure normali)."""
        d = Vec(d).normalized(); side = d.cross(Vec(nrm)).normalized(); up = side.cross(d).normalized()
        sn = Vec(sn) if sn else up
        b = Vec(base); m = b + d * length * mid
        cm, wm = mixc(c0, c1, .5), (w0 + w1) / 2
        i0 = self.v(b, sn, c0, w0); im = self.v(m, sn, shade(cm, .85), wm)
        il = self.v(m - side * width / 2 + up * fold * width, sn - side * .3, cm, wm)
        ir = self.v(m + side * width / 2 + up * fold * width, sn + side * .3, cm, wm)
        it = self.v(b + d * length - up * droop * length, sn, c1, w1)
        self.face(i0, im, il); self.face(i0, ir, im); self.face(il, im, it); self.face(im, ir, it)

    def leaf2(self, base, d, nrm, length, width, c0, c1, droop=.2, w0=.3, w1=.8, mid=.45, sn=None):
        """2 ucgenlik ucuz yaprak."""
        d = Vec(d).normalized(); side = d.cross(Vec(nrm)).normalized(); up = side.cross(d).normalized()
        sn = Vec(sn) if sn else up; b = Vec(base); m = b + d * length * mid; cm, wm = mixc(c0, c1, .6), (w0 + w1) / 2
        i0 = self.v(b, sn, c0, w0); it = self.v(b + d * length - up * droop * length, sn, c1, w1)
        il = self.v(m - side * width / 2, sn - side * .25, cm, wm); ir = self.v(m + side * width / 2, sn + side * .25, cm, wm)
        self.face(i0, ir, il); self.face(il, ir, it)

    def stick(self, a, b, ra, rb, c, wa, wb, sides=3):
        """Dal: ra -> rb; rb = 0 ise sivri uc."""
        a, b = Vec(a), Vec(b); d = (b - a).normalized(); t = d.orthogonal().normalized(); u = d.cross(t)
        dirs = [t * math.cos(k * math.tau / sides) + u * math.sin(k * math.tau / sides) for k in range(sides)]
        r1 = [self.v(a + q * ra, q, shade(c, .8), wa) for q in dirs]
        if rb <= 0:
            tip = self.v(b, d, c, wb)
            for k in range(sides): self.face(r1[k], r1[(k + 1) % sides], tip)
        else:
            r2 = [self.v(b + q * rb, q, c, wb) for q in dirs]
            for k in range(sides): self.face(r1[k], r1[(k + 1) % sides], r2[(k + 1) % sides], r2[k])


# ---- otlar
GREEN0, GREEN1 = (.018, .035, .008), (.13, .21, .045)
DRY1 = (.34, .27, .10)


def grass(n, hmin, hmax, dry, spread, lean):
    m = Mesh()
    for i in range(n):
        a = i * 2.399 + rr(-.4, .4); r = spread * math.sqrt(rr(0, 1)); k = 1 - .35 * r / spread
        tip = mixc(shade(GREEN1, rr(.75, 1.25)), DRY1, 1 if rr(0, 1) < dry else rr(0, .25))
        m.blade(polar(a) * r, a + rr(-.6, .6), rr(hmin, hmax) * k * 1.1, rr(.016, .028), rr(*lean), mixc(GREEN0, DRY1, dry * .2), tip,
                segs=2, twist=rr(-.8, .8))
    return m


def weed_broad():
    """Rozet: genis yaprakli dulavrat otu + tohum sapi."""
    m = Mesh()
    for i in range(15):
        a = i * 2.399; ring = i / 15
        m.leaf(polar(a) * .02 + UP * (.02 + ring * .12), polar(a, rr(.35, .6) + ring * .9), UP, rr(.24, .34) * (1 - ring * .3), rr(.09, .13),
               (.02, .045, .012), shade((.10, .19, .05), rr(.8, 1.25)), droop=rr(.25, .5), fold=.18, w0=.05, w1=.75, sn=UP + polar(a) * .5)
    for h, a in ((.56, .4), (.44, 2.6)):
        top = polar(a) * .06 + UP * h
        m.stick((0, .03, 0), top, .008, .005, (.09, .12, .04), 0, .9)
        for k in range(9):
            b = k * 2.399; m.leaf2(top - UP * (.018 * k), polar(b, .8), UP, .05, .025, (.16, .09, .04), (.3, .2, .09), 0, .85, 1)
    return m


def weed_thistle():
    """Devedikeni: dik govde, disli dar yapraklar, mor bas."""
    m = Mesh()
    for a0, h, s in ((0, .6, 1), (2.2, .42, .75), (4.3, .34, .65)):
        base = polar(a0) * .04; top = base + polar(a0) * .07 + UP * h
        m.stick(base, top, .010, .006, (.08, .12, .05), 0, .9)
        n = 9 if s == 1 else 5
        for i in range(n):
            t = .08 + .78 * i / n; a = i * 2.399 + a0
            m.leaf2(base.lerp(top, t), polar(a, .55), UP, .2 * s * (1.1 - t * .6), .05 * s, (.03, .055, .025), shade((.12, .19, .085), rr(.8, 1.2)),
                    rr(.15, .4), t * .7, t * .5 + .45, sn=UP + polar(a) * .6)
        for k in range(8):
            a = k * math.tau / 8
            m.leaf2(top, polar(a, 1.6 + (k % 2)), polar(a), .065 * s, .028 * s, (.10, .13, .06), (.32, .06, .30), 0, .9, 1, sn=UP + polar(a))
    return m


def fern():
    m = Mesh()
    for i in range(11):
        a = i * 2.399 + rr(-.2, .2); L = rr(.42, .6); el = rr(.9, 1.5); out = polar(a); side = polar(a + math.pi / 2)
        def at(t): return out * (L * t * .85) + UP * (L * (el * t - 1.05 * t * t) + .02)
        c = shade((.085, .17, .04), rr(.8, 1.2)); N = 4
        for k in range(N):                                    # tuyler: her adimda iki yana
            t = .1 + .78 * k / N; p, d = at(t), (at(t + .1) - at(t)).normalized(); ln = .19 * math.sin(math.pi * min(1, .25 + t * .72)) * L / .5
            for s in (-1, 1):
                dd = side * s + d * .55; nn = d.cross(dd) * s * -1; nn = nn if nn.y > 0 else -nn
                m.leaf2(p, dd, nn, ln, .085 * L / .5, shade(c, .45), c, .18, t * .7, t * .6 + .35, sn=UP + out * .4)
        p = at(.86); m.leaf2(p, at(1.05) - p, UP, .13, .05, c, shade(c, 1.35), .1, .7, 1, sn=UP + out * .4)
    return m


def bush(h, w, n, col, tipc, sticks, leafl):
    """Kume kume yaprak; normaller kureseldir, boylece hacim gibi aydinlanir."""
    m = Mesh(); ctr = Vec((0, h * .5, 0))
    blobs = [(polar(i * math.tau / 5 + rr(-.25, .25)) * w * rr(.2, .3) + UP * h * rr(.3, .52), rr(.24, .3) * w) for i in range(5)]
    blobs.append((Vec((rr(-.06, .06), h * .68, rr(-.06, .06))), .29 * w))
    for i in range(sticks):
        b = blobs[i % len(blobs)][0]; m.stick(polar(i * 2.4) * .04, b, .018, 0, (.07, .05, .035), 0, .5)
    for i in range(n):
        b, r = blobs[i % len(blobs)]; y = 1 - 2 * ((i * .618) % 1); y = max(y, -.55); a = i * 2.399
        q = Vec((math.cos(a) * math.sqrt(1 - y * y), y, math.sin(a) * math.sqrt(1 - y * y)))
        p = b + q * r * (rr(.75, 1.0) if i % 4 else rr(.2, .7)); p.y = max(p.y, .03)
        sn = ((p - ctr).normalized() * .7 + q * .3 + UP * .35).normalized()
        lit = .35 + .75 * max(0, min(1, p.y / h)) * rr(.75, 1.25)
        d = (q + Vec((rr(-.8, .8), rr(-.3, .6), rr(-.8, .8)))).normalized()
        m.leaf2(p - d * leafl * .4, d, sn, leafl * rr(.75, 1.25), leafl * rr(.42, .6), shade(col, lit * .6), shade(tipc, lit), rr(.05, .35),
                .15 + .45 * p.y / h, .35 + .6 * p.y / h, sn=sn)
    for q in m.p: q.y = max(0, q.y)
    return m


def dead_shrub():
    m = Mesh(); c = (.13, .095, .065)
    def grow(p, d, L, r, depth, w):
        q = p + d * L
        m.stick(p, q, r, 0 if depth == 0 else r * .55, shade(c, rr(.75, 1.25)), w, min(1, w + .3))
        if depth:
            for k in range(2 if depth == 2 else 3 if depth == 1 else 2):
                e = (d + Vec((rr(-.8, .8), rr(-.15, .55), rr(-.8, .8)))).normalized()
                grow(p.lerp(q, rr(.7, 1)) if k else q, e, L * rr(.6, .85), r * .5, depth - 1, min(1, w + .3))
    for i in range(5): grow(Vec((0, 0, 0)), polar(i * 1.257 + rr(-.3, .3), rr(1, 2)).normalized(), rr(.24, .36), .012, 2, 0)
    return m


def ivy(n, rad, autumn):
    """XY duzleminde, +Z'ye bakan yaprak kumesi (duvar z = 0)."""
    m = Mesh()
    for i in range(n):
        t = (i + .5) / n; a = i * 2.399; r = rad * (math.sqrt(t) * rr(.85, 1.08) - .09)
        p = Vec((math.cos(a) * r, math.sin(a) * r, .015 + (1 - t) * .07 * rr(.5, 1.2)))
        d = Vec((math.cos(a) * .6 + rr(-.6, .6), math.sin(a) * .5 - .45 + rr(-.5, .5), rr(.1, .3)))
        c = (.055, .115, .028) if rr(0, 1) > autumn else (.20, .075, .025)
        k = rr(.7, 1.3) * (.7 + .4 * t); L = rr(.12, .19)
        m.leaf(p, d, Vec((rr(-.3, .3), rr(.1, .5), 1)), L, L * rr(.8, 1.0), shade(c, k * .45), shade(c, k * 1.15), droop=rr(.05, .22), fold=.1,
               w0=.12, w1=.38, mid=.36, sn=Vec((p.x * .9, p.y * .9 + .25, 1)))
    for q in m.p: q.z = max(.004, min(.12, q.z))
    return m


# ---- camlar
BARK = (.075, .055, .042)


def pine(H, r0, crown, whorls, per, L0, sprays, droop, lean=0.0, needles=((.010, .028, .014), (.036, .085, .040)), drop=0.0, shape=1.0,
         bare_below=0, dead=0.0, trunk=(6, 6), width=.6, seed=1, tuft=0.0):
    """tuft: ibreler dalin dis yarisinda, her yone kabarik kumeler (yasli cam). crown: tacin basladigi oran; whorls x per dal; her dalda 'sprays' ibre ucgeni cifti + uc. drop: eksik dal orani."""
    m = Mesh()
    def axis(y): t = y / H; return Vec((lean * H * t ** 1.6 + .05 * math.sin(t * 7 + seed), y, .04 * math.cos(t * 5 + seed)))
    sides, rings = trunk; prev = None
    for i in range(rings + 1):                                # govde: noise displacement'li kabuk
        t = i / rings; y = H * .97 * t; rad = r0 * (1 - t) ** .85 * (1.55 if i == 0 else 1) + .012; cur = []
        for k in range(sides):
            q = polar(k * math.tau / sides + i * .3); g = hd.fbm((q.x * 2, y * 1.3, q.z * 2), 1.1, seed)
            cur.append(m.v(axis(y) + q * rad * (1 + .32 * g), q, shade(BARK, .75 + .6 * (g * .5 + .5)), t * .35))
        if prev:
            for k in range(sides): m.face(prev[k], prev[(k + 1) % sides], cur[(k + 1) % sides], cur[k])
        prev = cur
    for i in range(whorls):
        t = (i + .5) / whorls; y = H * (crown + (1 - crown) * t ** .92)
        L = L0 * ((1 - t) ** shape * .93 + .07) * rr(.8, 1.15)
        for k in range(per if t < .8 else max(3, per - 2)):
            if rr(0, 1) < drop: continue
            a = k * math.tau / per + i * 2.399 + rr(-.3, .3); out = polar(a); side = polar(a + math.pi / 2)
            ln = L * rr(.72, 1.15); y1 = y + rr(-.5, .5) * H / whorls * .8; b0 = axis(y1); up0 = .30 * t + .02
            def at(s): return b0 + out * ln * s + UP * ln * (up0 * s - droop * (1 - t * .5) * s * s)
            if y < H * bare_below or rr(0, 1) < dead:         # kuru dal
                m.stick(b0, at(rr(.5, .85)), .028, 0, shade((.13, .11, .09), rr(.7, 1.1)), t * .35, .6); continue
            warm = rr(.75, 1.3); w = width * (.55 + .45 * ln / L0)
            for s in range(sprays):
                f = (s + rr(.1, .7)) / sprays; f = tuft * .5 + f * (1 - tuft * .5); p = at(f * .86); wt = .25 + .35 * t + .35 * f
                sn = (out * (.55 + f * .35) + UP * .62)
                for sg in (-1, 1):                            # yana ve asagi sarkan ibre demeti: genis tabanli ucgen
                    q0, q1 = at(max(0, f - rr(.5, .75) / sprays)), at(min(1, f + rr(.5, .8) / sprays))
                    tip = p + (side * sg * rr(.75, 1.2) + out * .55) * w * (1.2 - f * .5) * rr(.95, 1.6) + UP * w * (rr(-.8, -.15) * (1 - tuft) + rr(-.35, .8) * tuft)
                    c0 = shade(needles[0], warm * (.6 + f * .6)); c1 = shade(needles[1], warm * (.75 + f * .45))
                    m.face(m.v(q0, sn, c0, wt * .7), m.v(q1, sn, mixc(c0, c1, .4), wt), m.v(tip, sn + side * sg * .5, c1, min(1, wt + .2)))
            q = at(.78); e = at(1.08)                         # uc
            c1 = shade(needles[1], warm * 1.25); ww = side * w * .42
            m.face(m.v(q - ww, out + UP * .6, shade(c1, .6), .7), m.v(q + ww, out + UP * .6, shade(c1, .6), .7), m.v(e, out + UP * .5, c1, 1))
    top = axis(H * .93)                                       # tepe surgunu
    for k in range(4):
        o_ = polar(k * math.pi / 2); c = needles[1]
        m.face(m.v(top + o_ * .13 - UP * .25, o_ + UP * .5, shade(c, .7), .8), m.v(top + polar(k * math.pi / 2 + 1.57) * .13 - UP * .25, o_ + UP * .5, shade(c, .7), .8),
               m.v(axis(H), o_ + UP, shade(c, 1.2), 1))
    return m


def pine_far(H, L0, layers, spikes, droop, seed):
    """Uzak cam: her kat, dis kenari disli bir etek (yildiz koni)."""
    m = Mesh(); m.stick((0, 0, 0), (0, H * .4, 0), .16, .09, BARK, 0, .2)
    for i in range(layers):
        t = i / layers; y = H * (.13 + .8 * t); r = L0 * ((1 - t) * .92 + .1); a0 = i * 1.7
        c = shade((.026, .064, .031), .7 + .55 * t)
        for k in range(spikes):
            a = a0 + k * math.tau / spikes; q = polar(a); h = math.tau / spikes * .62; rk = r * rr(.72, 1.2)
            apex = Vec((0, y + H / layers * 1.15, 0)); low = -UP * r * droop
            m.face(m.v(apex, q + UP * .9, shade(c, .5), .3 + .3 * t), m.v(polar(a - h) * r * .62 + UP * (y + r * .02), q + UP * .6, shade(c, .75), .4 + .3 * t),
                   m.v(q * rk + UP * y + low, q + UP * .5, shade(c, 1.35), .6 + .4 * t))
            m.face(m.v(apex, q + UP * .9, shade(c, .5), .3 + .3 * t), m.v(q * rk + UP * y + low, q + UP * .5, shade(c, 1.35), .6 + .4 * t),
                   m.v(polar(a + h) * r * .62 + UP * (y + r * .02), q + UP * .6, shade(c, .75), .4 + .3 * t))
    return m


def build_all():
    old, dark = ((.013, .030, .012), (.055, .095, .034)), ((.008, .024, .014), (.028, .072, .040))
    items = [
        ("SM_Grass_01", lambda: grass(22, .20, .36, .12, .07, (.15, .6))),
        ("SM_Grass_02", lambda: grass(28, .26, .45, .35, .10, (.1, .75))),
        ("SM_Grass_03", lambda: grass(20, .24, .36, .7, .09, (.3, .85))),
        ("SM_Weed_01", weed_broad), ("SM_Weed_02", weed_thistle), ("SM_Fern_01", fern),
        ("SM_Bush_01", lambda: bush(1.1, 1.25, 206, (.035, .075, .020), (.095, .175, .045), 7, .27)),
        ("SM_Bush_02", lambda: bush(.8, 1.1, 206, (.050, .066, .020), (.18, .185, .055), 6, .22)),
        ("SM_DeadShrub_01", dead_shrub),
        ("SM_Ivy_01", lambda: ivy(38, .29, .06)), ("SM_Ivy_02", lambda: ivy(30, .31, .35)),
        ("SM_Pine_01", lambda: pine(10.5, .19, .10, 14, 8, 2.3, 4, .30, needles=dark, width=.72, seed=3)),
        ("SM_Pine_02", lambda: pine(12.0, .21, .45, 9, 7, 2.4, 6, .05, needles=old, drop=.12, shape=.4, width=.85, seed=5, tuft=.75)),
        ("SM_Pine_03", lambda: pine(8.2, .16, .13, 13, 8, 1.85, 4, .42, lean=.11, needles=dark, drop=.06, width=.62, seed=8)),
        ("SM_Pine_04", lambda: pine(9.4, .18, .10, 15, 7, 1.8, 4, .30, needles=((.020, .026, .010), (.090, .082, .032)), drop=.12, bare_below=.36, dead=.2, width=.6, seed=11)),
        ("SM_PineFar_01", lambda: pine_far(10.0, 2.1, 8, 8, .32, 1)),
        ("SM_PineFar_02", lambda: pine_far(8.0, 1.5, 8, 7, .38, 2)),
    ]
    out = []
    for i, (n, fn) in enumerate(items):
        R.seed(100 + i); out.append(fn().build(n))
    return out


def preview(objs, folder):
    """Kose rengi + ozel normallerle EEVEE onizlemesi (kontrol icin)."""
    sc = bpy.context.scene; sc.view_settings.view_transform = "Standard"
    mat = bpy.data.materials["Foliage"]; mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    vc, bs, ou = (nt.nodes.new("ShaderNode" + k) for k in ("VertexColor", "BsdfDiffuse", "OutputMaterial"))
    vc.layer_name = "Color"; nt.links.new(vc.outputs[0], bs.inputs[0]); nt.links.new(bs.outputs[0], ou.inputs[0])
    s = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(s); s.data.energy = 7; s.rotation_euler = (.85, 0, .5)
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.45, .5, .56, 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"; cam.data.clip_end = 900
    sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = 1800, 700
    for tag, g, el in (("small", [o for o in objs if "Pine" not in o.name], 30), ("pine", [o for o in objs if "Pine" in o.name], 25)):
        for o in objs: o.hide_render = o not in g
        x = 0
        for o in g:
            o.location.x = x + o.dimensions.x / 2; x += o.dimensions.x * 1.08
            if "Ivy" in o.name: o.location.z = .45
        cam.data.ortho_scale = x * 1.02; e = math.radians(el); d = Vec((0, -math.cos(e), math.sin(e)))
        cam.location = Vec((x / 2, 0, max(o.dimensions.z for o in g) * .47)) + d * 100; cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        sc.render.filepath = os.path.join(folder, f"fol_{tag}.png"); bpy.ops.render.render(write_still=True)


hd.reset()
objs = build_all()
for o in objs:
    hd.export(o, "Foliage")
    print("   h", round(max(v.co.z for v in o.data.vertices), 2), "min", round(min(v.co.z for v in o.data.vertices), 2))
if "--preview" in sys.argv: preview(objs, sys.argv[sys.argv.index("--preview") + 1])
