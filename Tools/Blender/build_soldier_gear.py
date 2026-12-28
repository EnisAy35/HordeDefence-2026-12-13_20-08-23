"""HordeDefence - mevcut askere yeni plaka tasiyici + sarjor cepleri, kask ve kemer (build_soldier_real.py denemesinden).

  blender -b -P build_soldier_gear.py -- <Rifleman|HeavyGunner|Engineer> <cikti klasoru> [--res 2048] [--tex <CC0 tarama klasoru>]

Asker (uniforma, yuz, gozluk, kol, bacak, dizlik, bot, kulaklik, NVG, telsiz, sirt cantasi) upgrade_characters.py + operator_gear_v2.py ile
yeniden uretilir; eski yelek / kemer / kask parcalari atilir, yenileri giyili govdeye oturtulur.
Yeni parcalar yuksek ag -> dusuk ag, eski parcalar kendi malzemesiyle ayni atlasa bake edilir. Iskelet, adlar, FBX duzeni degismez.
Kaynaklar yalniz okunur; Assets'e yazilmaz.
"""
import math, os, sys
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import upgrade_characters as U

# Sinif rengi (mevcut askerle ayni): yalniz gogus, sirt ve kolda. Kask uc askerde de AYNI: notr yesil arma, tek kamuflaj tohumu.
ACC = {"Rifleman": (.10, .45, .12), "HeavyGunner": (.55, .06, .04), "Engineer": (.85, .35, .03)}
HELMET_SEED = sum(map(ord, "Rifleman")) % 97
KEEP = ("Vest", "Side", "Strap", "Front", "Back", "Belt", "Helmet", "Liner", "HKit", "Chin", "Mnt", "Gog", "GogL", "Cls")


def cut(s, a, b, new=""):
    """s icinde a'dan b'ye (b haric) olan parcayi new ile degistir; bulunamazsa dur."""
    i = s.index(a); j = s.index(b, i); return s[:i] + new + s[j:]


BELT = '''    TL = HD["TL"]
    def hang(a, dz, H, roll=0.):
        """Cep kemerden dikey sarkar; alt ucu kumasa / uyluk ekipmanina degiyorsa yalniz o kadar disari acilir."""
        p, n = BM2(arc[a], 0, .0135); n = V_((n.x, n.y, 0)).normalized(); push = 0.
        for k in (-.5, -.25, 0.):
            q = p + U3 * (dz + k * H); h, _, _, ds = TL.ray_cast(q + n * .10, -n, .13); lev = max(.02, -(dz + k * H)) / max(.02, H / 2 - dz)
            if h is not None: push = max(push, min(.030, (.10 - ds + .002) / lev))
        t = push / max(.03, H / 2 - dz); return flat(p + U3 * dz + n * (push * max(0, -dz) / max(.03, H / 2 - dz)), (n + U3 * t).normalized(), roll)
    for i, a in enumerate((38, 55)):
        Q = hang(a, -.022, .092, (-1.5, 1)[i]); p, n = Q(0, .034); g.mag("Belt", flat(p + n * .004, n, 0, Q.Z), "pelvis", W=.030, H=.080, d=.018); g.pad("Belt", Q, (.040, .092, .026), "nylon_c", "pelvis", r=.006, lo=(1, 1), puff=.002, wob=.002, wr=.0010)
    g.pouch("Belt", hang(127, -.036, .122, 1.5), (.098, .122, .044), "nylon_c", "pelvis", flap=.40, puff=.008, sag=.006); g.pouch("Belt", hang(212, -.030, .110, -2), (.112, .110, .044), "nylon_c", "pelvis", flap=.46, puff=.008)
    g.pouch("Belt", hang(322, -.030, .100, -2), (.066, .100, .034), "nylon_c", "pelvis")
    g.pad("Belt", hang(170, -.066, .150, 1), (.130, .150, .026), "nylon_g", "pelvis", r=.016, lo=(2, 2), puff=.005, sag=.016, wob=.006, wr=.0034)
'''


HEAD = '''    # ortak NVG yatagi (uc askerde ayni); kol yalniz NVG takanda; Muhendis: kaska itilmis seffaf koruyucu gozluk
    HD["dC"] = C - V_((0, -.033, 1.80)); shz = zF + .030; mount = on(0, shz); g.pad("HKit", mount, (.058, .060, .0080), "polymer", "head", r=.004, lo=(2, 2), st=False, wr=0, step=.0016, disp=lambda x, z: -.0032 * (abs(x) < .012 and -.020 < z < .022) - .0015 * (abs(abs(x) - .021) < .0025 and abs(abs(z) - .021) < .0025))
    if HD["key"] == "Rifleman": p, n = mount(0, .004); g.pad("Mnt", flat(p + n * .005, V_((0, -1, .12))), (.030, .050, .020), "polymer", "head", r=.004, lo=(1, 1), st=False, wr=0, step=.0016, disp=lambda x, z: -.0018 * (abs(z + .012) < .0025) - .0010 * (abs(abs(x) - .009) < .0012))
    if HD["key"] == "Engineer":
        gz = zF + .054; M0 = on(0, gz); up_ = lambda h: (lambda x, z: (lambda q: (q[0] + q[1] * h, q[1]))(M0(x, z)))
        g.pad("Gog", up_(.001), (.164, .068, .021), "fde", "head", r=.013, lo=(6, 2), st=False, wr=0, step=.0018, puff=.002, disp=lambda x, z: -.0022 * (abs(x) > .070) * (abs((z / .012) % 1 - .5) > .3))
        g.pad("GogL", up_(.0185), (.142, .047, .0075), "clear", "head", r=.006, lo=(6, 1), st=False, wr=0, step=.0018, puff=.002)
        A = [44 + i * 272 / 20 for i in range(21)]; zz = lambda a: gz + (C.z + .050 - gz) * math.sin(math.radians((a - 44) / 272 * 180)); Q = [(S(th_of(zz(a)), a), Sn(th_of(zz(a)), a)) for a in A]; g.strap("Gog", [q[0] + q[1] * .0045 for q in Q], [q[1] for q in Q], .021, "webbing_d", "head", th=.0024, lo=20)
'''


def real(key, HD):
    """build_soldier_real.py'yi bu askere gore uyarlanmis olarak yukle."""
    s = open(os.path.join(HERE, "build_soldier_real.py"), encoding="utf8").read()
    def r(a, b):
        nonlocal s
        assert a in s, a[:80]; s = s.replace(a, b)
    # --- yelek: turnike yok; armalar simdiki yerinde (ustte: sinif rengi + sevron); idari cep kalir
    s = cut(s, "    q = onto(Q, -.036", "    Q = onto(pf, .0, .124"); s = cut(s, "    Q = onto(pf, -.050, .121", "    Q = onto(TOR.sheet(64",
        '''    for x, k_ in ((-.037, "patch_acc"), (.037, "patch_unit")): g.pad("Front", onto(Q, x, 0, .0032), (.062, .035, .0026), k_, r=.001, lo=(0, 0), wr=.0005)\n''')
    # --- telsiz ve sirt cantasi simdiki askerin; yalniz kablo ve tasima kulpu yeniden
    s = cut(s, "    Q = onto(TOR.sheet(116", "    cS = SH[1]"); r("q0 = Q(.014, .088)[0] + n * .014", 'q0 = HD["radio"]')
    s = cut(s, "    # ------------------------------------------------ sirt:", "    p, n = pb(0, .150); g.strap(", ""); r('p, n = pb(0, .150); g.strap("Pack"', 'p, n = pb(0, .150); g.strap("Strap"')
    if key == "Engineer": s = cut(s, "    Q = onto(TOR.sheet(64", "    # telsiz (sol arka")                       # yan cepler yerine kendi alet cepleri
    if key == "HeavyGunner": s = cut(s, "    Q = onto(TOR.sheet(-62", "    # telsiz (sol arka")                   # sag yanda kendi buyuk muhimmat cebi
    r("cS = SH[1]", 'cS = SH[HD["rs"]]')
    # --- sinif rengi: iki omuz askisinin tepesinde, oyun kamerasina bakar
    a = 'g.buckle("Strap", q, "spine_03", 1.15)'; r(a, a + '''; g.pad("Cls", lambda x, z, c=c, o=-.008 * (s == HD["rs"]): (lambda q: (q[0] + q[1] * .0168, q[1]))(c.M(x, z + o)), (.115, .040, .0030), "patch_acc", r=.001, lo=(4, 0), wr=.0005)''')
    # --- kemer cepleri; bacak, kol, atki yok
    s = cut(s, "    for i, a in enumerate((40, 57)):", "    head_gear(g, rig, L, TB, b, body); return g", BELT)
    # --- kask: kabuk + dolgu + ray + kayis; NVG ve kulaklik simdiki askerin. Armalar uc askerde de notr yesil
    s = cut(s, "    # NVG: yatak", "    # ------------------------------------------------ 4 noktali", HEAD); r("ear.z + .046", 'HD["cup_top"]')
    i = s.index("def head_gear("); j = s.index("\nFAM = "); assert s[i:j].count('"patch_acc"') == 2; s = s[:i] + s[i:j].replace('"patch_acc"', '"nylon_g"') + s[j:]
    r('(.054, .044, .0024), "velcro", "head", r=.001, lo=(2, 1)', '(.054, .044, .0036), "velcro", "head", r=.001, lo=(3, 2)')
    r("ridge * .42 + sm(mid * low, .30, .5) * .16", "ridge * .05 + sm(mid * low, .30, .5) * .10"); r("+ sat(ridge) * .15)", "+ sat(ridge) * .02)")      # kaskta kumlu leke olmasin
    r('"lens": (.012, .016, .020)}', '"lens": (.012, .016, .020), "clear": (.30, .37, .39)}'); r('"rubber", "metal", "lens"):\n', '"rubber", "metal", "lens", "clear"):\n'); r('"lens": (.03, .034, .038)}', '"lens": (.03, .034, .038), "clear": (.36, .42, .44)}'); r('"lens": .07}', '"lens": .07, "clear": .09}')
    # kaskta kumlu golge: gunes yalarken normal haritasindaki ince purtukler; genlik dusuk tutulur
    r("+ .0012 * rdg(q, 19, 8) + .0006 * rdg(q, 45, 1)", "+ .0006 * rdg(q, 19, 8) + .0001 * rdg(q, 45, 1)"); r("H = H + fine * .00045", "H = H + fine * .00008"); r("H = H + d * .00016; rough = .90", "H = H + d * .00005; rough = .90"); r("H = H + rip * .00016", "H = H + rip * .00005"); r("(noise(P, 120, 2, seed=3) - .5) * .0002", "(noise(P, 120, 2, seed=3) - .5) * .00004")
    # egri yuzeydeki genis pad'de ilk yuz yaniltiyordu (gozluk cercevesi ters normalle simsiyah): yonu ust yuzlerin cogunlugu belirler
    r("            c = fs[0]; f_n =", "            vt = [(out[f[1]] - out[f[0]]).cross(out[f[2]] - out[f[0]]).dot(M(*(shape(*pts[f[0]][:2]) if shape else pts[f[0]][:2]))[1]) for f in fs if all(pts[i][2] > d * .98 for i in f)]\n            if vt: return out, ([f[::-1] for f in fs] if sum(1 if q > 0 else -1 for q in vt) < 0 else fs), A, S\n            c = fs[0]; f_n =")
    r('        if kind == "metal": metal =', '        if kind == "clear": col = mix(mul(U.camouflage(U.vm("SUBTRACT", P, HD["dC"]), HD["hseed"]), .12), (.012, .017, .021), .6)      # fume cam: acik renk oyunun isiginda bembeyaz parliyordu\n        if kind == "metal": metal =')
    r('"rubber", "lens", "metal")})', '"rubber", "lens", "metal", "clear")})'); r('(.35 if kind == "lens" else 1)', '(.35 if kind in ("lens", "clear") else 1)')
    # --- renk tonu: simdiki asker
    r('"nylon_g": (.092, .094, .064), "webbing_g": (.105, .105, .072), "nylon_c": (.215, .162, .100), "webbing_c": (.235, .180, .115), "webbing_d": (.060, .058, .050), "velcro": (.074, .076, .054)',
      '"nylon_g": (.050, .060, .033), "webbing_g": (.056, .066, .037), "nylon_c": (.160, .115, .063), "webbing_c": (.170, .124, .070), "webbing_d": (.040, .038, .030), "velcro": (.042, .050, .029)')
    r('"patch_acc": (.050, .130, .052), "patch_unit": (.190, .155, .105)', '"patch_acc": tuple(c * .46 for c in HD["acc"]), "patch_unit": (.150, .120, .078)'); r("dustc = (.235, .190, .130)", "dustc = (.185, .148, .100)")
    r('d, rg = scan("rough_linen", .42)', 'c = U.camouflage(U.vm("SUBTRACT", P, HD["dC"]), HD["hseed"]); d, rg = scan("rough_linen", .42)')      # desen kaska bagli: boy farki deseni kaydirmaz; r("sm(mid * hi, .36, .50) * .30", "sm(mid * hi, .36, .50) * .10"); r(".76 + low * .18", "1.12 + low * .20")
    ns = {"__name__": "hd_real", "__file__": os.path.join(HERE, "build_soldier_real.py"), "HD": HD}; exec(s, ns); return ns


def islands(me):
    par = list(range(len(me.vertices)))
    def f(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    for e in me.edges: par[f(e.vertices[0])] = f(e.vertices[1])
    I = {}
    for p in me.polygons: I.setdefault(f(p.vertices[0]), []).append(p)
    for ps in I.values():
        vs = sorted({i for p in ps for i in p.vertices}); co = [me.vertices[i].co for i in vs]; lo, hi = (Vector([fn(c[k] for c in co) for k in range(3)]) for fn in (min, max)); yield len(ps), vs, (lo + hi) / 2, lo, hi


def mat_of(me, i): return next(p.material_index for p in me.polygons if i in p.vertices)


def drop_verts(ob, dead):
    import bmesh
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.verts[i] for i in dead], context="VERTS"); bm.to_mesh(ob.data); bm.free()


def refit(rig, key, G, objs, HD):
    """operator_gear_v2.build'den hemen sonra: eski yelek/kemer/kask cikar, yeni ekipmani giyili govdeye kur, kalanlari yenisine degdir."""
    from mathutils.bvhtree import BVHTree
    body, s = objs; kid = lambda n: next((c for c in rig.children if c.name.endswith("_G_" + n)), None); W = G["world_bvh"]; R = HD["R"]; dg = bpy.context.evaluated_depsgraph_get()
    for n in ("PlateCarrier", "Cummerbund", "Straps", "DragHandle", "BeltLine", "BeltPouch", "Shell", "Liner", "Cap", "CapBill"):
        if n == "BeltPouch" and key == "HeavyGunner": continue                                  # sol kalcadaki muhimmat kutusu kalir
        if kid(n): bpy.data.objects.remove(kid(n), do_unlink=True)
    L = U.landmarks(rig, body); col = R["full_body"](rig, body); U.find_mouth(col, L); tv, tf = [v.co.copy() for v in col.data.vertices], [p.vertices[:] for p in col.data.polygons]; bl = kid("Balaclava")
    if bl: tf += [[i + len(tv) for i in p.vertices] for p in bl.data.polygons]; tv += [bl.matrix_world @ v.co for v in bl.data.vertices]      # kayis kar maskesinin ustunden gecer
    TB = BVHTree.FromPolygons(tv, tf); HD["L"], HD["col"] = L, col
    # Operators.blend'den kalan nesneler sahnedeki siraya gore kaymis durur: koseleri dunya konumuna al
    from mathutils import Matrix
    for n in ("ArmPocket_l", "ArmPocket_r", "HeadKit", "Pouches", "BeltPouch", "Halligan"):
        o = kid(n)
        if o: o.data.transform(o.matrix_world); o.matrix_world = Matrix()
    bpy.context.view_layer.update()
    # kol cebi nesnesindeki manset cirti pazuya bagliydi: dirsek bukulunce havada kaliyordu
    for sd in "lr":
        o = kid("ArmPocket_" + sd)
        if o:
            dead = [i for _, vs, c, _, _ in islands(o.data) for i in vs if (c - L["hand_" + sd]).length < .12]; print("HD manset cirti silindi", sd, len(dead), flush=True); drop_verts(o, dead)
    # gomlek: eski yelegin altindaki dumduz bolge artik gorunuyor, hafif sarkma
    zp = L["pelvis"].z; nr = [v.normal.copy() for v in s.data.vertices]; names = [g.name for g in s.vertex_groups]; sm, rdg = R["smooth"], R["rdg"]
    for v, n in zip(s.data.vertices, nr):
        if not zp + .03 < v.co.z < zp + .24 or sum(g.weight for g in v.groups if names[g.group].startswith(("upperarm", "lowerarm", "hand"))) > .3: continue
        p = v.co; a = math.atan2(p.x, -p.y); v.co += n * sm(p.z, zp + .045, zp + .075) * (1 - sm(p.z, zp + .15, zp + .22)) * (.005 + .014 * rdg((math.cos(a) * .16, math.sin(a) * .16, p.z * 1.9 + .035 * math.sin(a * 2.3 + 1)), 9.5, 3.3))
    s.data.update(); dg.update()
    # kalan bas ve govde takimi: neyin kalacagi konumdan
    ez, hz = L["eyes"].z, L["head"].z; hx, ch = kid("HeadKit"), kid("Pouches"); dead, nvg, cups = [], [], []
    for n, vs, c, lo, hi in islands(hx.data):
        if abs(c.x) < .06 and c.y < L["eyes"].y - .015 and c.z > ez + .04: (nvg.append((vs, c, lo, hi)) if key == "Rifleman" and not (n == 6 and hi.x - lo.x < .06) else dead.extend(vs))
        elif abs(c.x) > .082 and hz - .02 < c.z < hz + .075 and c.y > L["eyes"].y + .04: cups.append((vs, hi))
        elif key == "HeavyGunner" and (n == 14 or (n == 24 and hi.x - lo.x > .15)): pass                # maske suzgeci, gozluk lastigi
        elif (n == 8 and key == "Rifleman") or (c.z < ez - .04 and c.x > .02 and n in (7, 24) and c.y < L["eyes"].y + .05): pass   # gozluk sapi, mikrofon
        else: dead += vs
    HD["cup_top"] = max(h.z for _, h in cups) - .001 if cups else L["eyes"].z + .040
    radio, pack, dead2 = [], [], []; back = L["spine_02"].y + .092
    own = {"belt": [], "side": [], "coil": [], "box": []}                                          # sinifa ozel, yeni yelege oturtulacak
    for n, vs, c, lo, hi in islands(ch.data):
        if c.y >= back: (pack if abs(c.x) < .10 else radio).append(vs)
        elif key == "HeavyGunner" and (n == 12 or (n == 7 and "Brass" in ch.data.materials[mat_of(ch.data, vs[0])].name)): own["belt"].append((vs, c))
        elif (key == "HeavyGunner" and c.x < -.21) or (key == "Engineer" and c.x < -.17): own["side"].append(vs)
        elif key == "Engineer" and c.x > .2: own["coil"].append(vs)
        else: dead2.append(vs)
    vz = lambda I: [i for vs in I for i in vs]; HD["rs"] = rs = 1 if sum(ch.data.vertices[i].co.x for i in vz(radio)) > 0 else -1; dirr = Vector((rs * math.cos(math.radians(38)), math.sin(math.radians(38)), 0)); bp = kid("BeltPouch") if key == "HeavyGunner" else None
    if bp: drop_verts(bp, [i for _, vs, c, _, _ in islands(bp.data) for i in vs if c.x < .2])
    for i in vz(radio): ch.data.vertices[i].co -= dirr * .026
    top = max((ch.data.vertices[i].co for i in vz(radio) if ch.data.vertices[i].co.z < L["spine_03"].z + .075), key=lambda q: q.z); HD["radio"] = top.copy() - dirr * .010
    HD["TL"] = W([s] + [k for k in (kid("Thigh_l"), kid("Thigh_r"), bp) if k]); T = W([s])
    g = R["build_gear"](rig, L, T, TB, col, lambda p: {"spine_03": 1.}); HD["g"] = g
    for d in (g.lo, g.hi):
        for k in list(d):
            if k not in KEEP: del d[k]
    # yakalik: eski omuz askilari alt kenarini gizliyordu; alt kenar gomlege / boyna insin
    nb = kid("NeckBand")
    if nb:
        M = nb.matrix_world; Mi = M.inverted(); P = [M @ v.co for v in nb.data.vertices]; cx, cy = (sum(q[k] for q in P) / len(P) for k in (0, 1)); sec = lambda q: int((math.atan2(q.x - cx, q.y - cy) + math.pi) / (2 * math.pi) * 12) % 12; lo_, hi_, mv = [9.] * 12, [-9.] * 12, []
        for q in P: lo_[sec(q)] = min(lo_[sec(q)], q.z); hi_[sec(q)] = max(hi_[sec(q)], q.z)
        for v, q in zip(nb.data.vertices, P):
            i = sec(q); f = 1 - (q.z - lo_[i]) / max(.005, hi_[i] - lo_[i])
            if f < .55: continue
            hs = [h.z for h in (b.ray_cast(q + Vector((0, 0, .01)), Vector((0, 0, -1)), .09)[0] for b in (T, TB)) if h]
            if hs: d = min(.026, max(0., q.z - max(hs) + .003)); d += .012 * (q.y > cy); mv.append(d); v.co = Mi @ (q - Vector((0, 0, d * min(1, (f - .55) / .3))))
        print("HD yakalik alt kenar", len(mv), "en cok", round(max(mv or [0]), 4), flush=True)
    # sirt cantasi yeni arka plakaya, NVG yatagi yeni kabuga degene kadar kayar
    def hull(part):
        vs, fs = [], []
        for q in g.hi[part]: fs.extend([[i + len(vs) for i in f] for f in q[1]]); vs.extend(q[0])
        return BVHTree.FromPolygons(vs, fs)
    HV, HH = hull("Vest"), hull("Helmet"); pv = [ch.data.vertices[i] for i in vz(pack)]; ymin = min(v.co.y for v in pv); zc = sum(v.co.z for v in pv) / len(pv)
    hit = [HV.ray_cast(Vector((x, .6, zc + z)), Vector((0, -1, 0)), .6)[0] for x in (-.08, 0, .08) for z in (-.05, .03)]; hit = [h.y for h in hit if h]; dy = min(hit) - .002 - ymin
    for v in pv: v.co.y += dy
    if key == "HeavyGunner":                                                                     # canta kayislari cantanin 7-10 mm uzaginda asiliydi: yuzeye oturt
        big = set(max(pack, key=lambda q: max(ch.data.vertices[i].co.z for i in q) - min(ch.data.vertices[i].co.z for i in q))); PB = BVHTree.FromPolygons([v.co for v in ch.data.vertices], [p.vertices[:] for p in ch.data.polygons if p.vertices[0] in big])
        for vs in pack:
            co = [ch.data.vertices[i].co for i in vs]; z = sum(q.z for q in co) / len(co)
            if vs[0] in big or max(q.z for q in co) - min(q.z for q in co) > .03: continue
            h = PB.ray_cast(Vector((0, .6, z)), Vector((0, -1, 0)), .6)[0]; m = h.y - .001 - min(q.y for q in co); print("HD canta kayisi", round(m, 4), flush=True)
            for i in vs: ch.data.vertices[i].co.y += m
    if kid("Halligan"):
        for v in kid("Halligan").data.vertices: v.co.y += dy
        I = [(n, vs, c) for n, vs, c, _, _ in islands(kid("Halligan").data)]; bar = max(I, key=lambda q: q[0])[2]
        for n, vs, c in I:                                                                       # alt uc saptan 1 cm kopuktu: sapa gomulur
            if c.z < bar.z - .1:
                for i in vs: kid("Halligan").data.vertices[i].co += (bar - c).normalized() * .016
    def seat(me, idx, targets, what):
        """Grubu yatayda govdeye dogru, arka yuzu yeni yuzeye degene kadar kaydir."""
        co = [me.vertices[i].co for i in idx]; lo, hi = (Vector([fn(q[k] for q in co) for k in range(3)]) for fn in (min, max)); c = (lo + hi) / 2; d = Vector((c.x, c.y - L["spine_02"].y, 0)).normalized(); inn = min(q.dot(d) for q in co); best = []
        for z in (.25, .5, .75):
            q = Vector((c.x, c.y, lo.z + (hi.z - lo.z) * z)) + d * .3; h = [x[0].dot(d) for x in (t.ray_cast(q, -d, .6) for t in targets) if x[0]]; best += [max(h)] if h else []
        if best:
            m = max(best) - .004 - inn; print("HD oturt", what, round(m, 4), flush=True)
            for i in idx: me.vertices[i].co += d * m
    if own["side"]: seat(ch.data, vz(own["side"]), [hull("Side"), T], "yan cep")
    if own["coil"]: seat(ch.data, vz(own["coil"]), [hull("Side"), T], "kablo")
    if bp: seat(bp.data, range(len(bp.data.vertices)), [hull("Belt"), T], "muhimmat kutusu")
    if own["belt"]:                                                                              # muhimmat seridi: yeni ceplerin onunden yumusak gecer
        me = ch.data; up = .028; HF = [HV, hull("Front"), hull("Side"), T] + ([hull("Strap")]); idx = vz([q[0] for q in own["belt"]]); X_ = [-.19 + .01 * i for i in range(39)]
        near = lambda x, r: [me.vertices[i].co for i in idx if abs(me.vertices[i].co.x - x) < r]; f, gg = [], []
        for x in X_:
            q = near(x, .012); gg.append(max(v.y for v in q) if q else None); z = [v.z + up for v in q]
            h = [y for t in HF for zz in ((min(z) + .004, sum(z) / len(z), max(z) - .004) if z else ()) for y in [t.ray_cast(Vector((x, -.6, zz)), Vector((0, 1, 0)), .6)[0]] if y]; f.append(min(v.y for v in h) if h else None)
        ok = [i for i in range(len(X_)) if f[i] is not None]; F_ = [min(f[j] for j in ok if abs(j - i) <= 3) if i in ok else None for i in range(len(X_))]
        F_ = [sum(F_[j] for j in ok if abs(j - i) <= 2) / sum(1 for j in ok if abs(j - i) <= 2) if i in ok else None for i in range(len(X_))]
        def sh(x): i = min(ok, key=lambda j: abs(X_[j] - x)); k = min(ok, key=lambda j: (j == i, abs(X_[j] - x))); a_, b_ = F_[i] - gg[i], F_[k] - gg[k]; t = max(0, min(1, (x - X_[i]) / ((X_[k] - X_[i]) or 1))); return a_ + (b_ - a_) * t - .003
        for vs, c in own["belt"]:
            for i in vs: v = me.vertices[i]; v.co.y += sh(c.x if len(vs) < 40 and abs(c.x + .019) > .001 else v.co.x); v.co.z += up
        print("HD serit kaydi", [round(sh(x), 3) for x in (-.15, -.08, 0, .08, .13)], flush=True)
    dn = 0.
    if nvg:
        vs, c, lo, hi = max(nvg, key=lambda q: q[3].y); h = HH.ray_cast(Vector((0, -.6, c.z)), Vector((0, 1, 0)), .6)[0]; dn = h.y - .007 - hi.y
        for i in vz([q[0] for q in nvg]): hx.data.vertices[i].co.y += dn
    print("HD canta kaydi", round(dy, 4), "NVG kaydi", round(dn, 4), "telsiz", [round(q, 3) for q in HD["radio"]], flush=True)
    drop_verts(hx, dead); drop_verts(ch, vz(dead2)); bpy.context.view_layer.update()
    HD["reserve"] = sum(len(f) - 2 for q in g.lo.values() for x in q for f in x[1]); print("HD yeni ekipman ucgen", HD["reserve"], {k: sum(len(f) - 2 for x in q for f in x[1]) for k, q in g.lo.items()}, flush=True)


def build(key, out, tex, res):
    import bmesh, numpy as np, time
    t0 = time.time(); HD = {"key": key, "acc": ACC[key], "hseed": HELMET_SEED}; R = HD["R"] = real(key, HD); X = U.module("export_operators_unity.py", ('result = {"exported": main()}', "")); rig = U.load(key); name = "Operator_" + key
    om, ol = U.module, U.lowpoly
    def module(fn, drop, **k):
        ns = om(fn, drop, **k)
        if fn == "operator_gear_v2.py": b0 = ns["build"]; ns["build"] = lambda r, k_, G, obs: (b0(r, k_, G, obs), refit(r, k_, G, obs, HD))
        return ns
    U.module = module; U.lowpoly = lambda ob, n, pr=None: ol(ob, n - HD["reserve"] if "suit" in ob.name else n, pr)
    ob, L, seed = U.prepare(rig, key, X, bpy.context.evaluated_depsgraph_get()); g, col = HD["g"], HD["col"]; coll = bpy.context.scene.collection; old_m = list(ob.data.materials); FAM = R["FAM"]
    LOM = {k: bpy.data.materials.new("lo_" + k) for k in FAM}; HIM = {k: bpy.data.materials.new("hi_" + k) for k in FAM}
    for k, mt in LOM.items(): mt["k"] = FAM[k]
    HI = {p: R["join"]([R["mesh_ob"]("h", v, f, k, HIM, {"a_web": A, "a_st": S_, "a_tint": [t] * len(v)}) for v, f, A, S_, k, t in q], "HI_" + p) for p, q in g.hi.items()}
    ob.data.attributes.new("hd_part", "INT", "FACE").data.foreach_set("value", [0] * len(ob.data.polygons)); parts = [None] + list(g.lo); L_ = [ob]
    for i, p in enumerate(parts[1:], 1):
        for v, f, k, w in g.lo[p]:
            o = R["mesh_ob"]("l", v, f, k, LOM); G_ = {}
            for j, q in enumerate(v):
                for n, x in ({w: 1.} if isinstance(w, str) else w(q)).items(): (G_.get(n) or G_.setdefault(n, o.vertex_groups.new(name=n))).add([j], x, "REPLACE")
            o.data.uv_layers.new(name="UVMap"); U.apply(o, "TRIANGULATE"); F = len(o.data.polygons); o.data.attributes.new("hd_part", "INT", "FACE").data.foreach_set("value", [i] * F); o.data.attributes.new("hd_org", "FLOAT", "FACE").data.foreach_set("value", [0.] * F); L_.append(o)
    ob = R["join"](L_, "SK_" + name); U.finish_mesh(ob, rig, L, key); n = U.make_uv(ob, L); print("HD ucgen", U.tris(ob), "ada", n, round(time.time() - t0, 1), flush=True)
    keep = {ob, *HI.values()}
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o not in keep]: bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update(); U.gpu(); sc = bpy.context.scene; tgt = bpy.data.materials.new("tgt"); tgt.use_nodes = True; ti = tgt.node_tree.nodes.new("ShaderNodeTexImage"); tgt.node_tree.nodes.active = ti; pcs = {}
    pid = np.zeros(len(ob.data.polygons), "i"); ob.data.attributes["hd_part"].data.foreach_get("value", pid)
    for i, p in enumerate(parts):
        q = ob.copy(); q.data = ob.data.copy(); coll.objects.link(q); bm = bmesh.new(); bm.from_mesh(q.data); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[f for f, x in zip(bm.faces, pid) if x != i], context="FACES"); bm.to_mesh(q.data); bm.free(); q.data.uv_layers.active = q.data.uv_layers["BakeUV"]; pcs[p] = q
        if p:
            for j in range(len(q.data.materials)): q.data.materials[j] = tgt
            q.hide_render = True
    ob.hide_render = True; O = pcs[None]; So = [U.surface(mt, L, key, seed) for mt in O.data.materials if mt in old_m]; Sn = [R["surface"](U, HIM[k], k, L, tex) for k in HIM if any(mt == HIM[k] for o in HI.values() for mt in o.data.materials)]; print("HD yuzey", len(So), len(Sn), flush=True)
    img = {}
    for what, spp in (("col", 16), ("normal", 24), ("mask", 32), ("metal", 8)):
        im = bpy.data.images.new("bk_" + what, res, res, alpha=False, float_buffer=True, is_data=True); im.pixels.foreach_set(np.full(res * res * 4, -1., "f")); im.update(); ti.image = im; sc.cycles.samples = spp
        for s in So + Sn:
            U.nt = s["nt"]
            if what == "normal": U.nt.links.new(s["b"].outputs[0], s["out"].inputs[0])
            else:
                for l in list(s["e"].inputs[0].links): U.nt.links.remove(l)
                U.put(s[what], s["e"].inputs[0]); U.nt.links.new(s["e"].outputs[0], s["out"].inputs[0])
        for s in So: s["t"].image = im; s["nt"].nodes.active = s["t"]
        for p in parts:
            for o in bpy.context.view_layer.objects: o.select_set(False)
            q = pcs[p]; q.hide_render = False; q.select_set(True); bpy.context.view_layer.objects.active = q; kw = {}
            if p: HI[p].select_set(True); ce = {"Helmet": .016, "HKit": .010}.get(p, .007); kw = dict(use_selected_to_active=True, cage_extrusion=ce, max_ray_distance=ce + .011)
            bpy.ops.object.bake(type="NORMAL" if what == "normal" else "EMIT", margin=1, use_clear=False, normal_space="TANGENT", **kw); q.hide_render = bool(p)
        a = np.zeros(res * res * 4, "f"); im.pixels.foreach_get(a); img[what] = a.reshape(res, res, 4)[:, :, :3].copy(); print("HD bake", what, round(time.time() - t0, 1), flush=True)
    nn = img["normal"]; ln = np.linalg.norm(nn * 2 - 1, axis=2); ok = (nn.min(2) > -.5) & (ln > .5) & (ln < 1.5) & (img["mask"][:, :, 0] > .001); print("HD kaplama", round(float(ok.mean()), 3), flush=True)
    for k in img: img[k] = np.clip(img[k], 0, 1)
    for _ in range(24):
        if ok.all(): break
        w = np.zeros(ok.shape, "f"); acc = {k: np.zeros_like(a) for k, a in img.items()}
        for ax in ((0, 1), (0, -1), (1, 1), (1, -1)):
            r = np.roll(ok, ax[1], ax[0]); w += r
            for k in img: acc[k] += np.roll(img[k], ax[1], ax[0]) * r[:, :, None]
        new = (~ok) & (w > 0)
        for k in img: img[k][new] = (acc[k][new].T / w[new]).T
        ok |= new
    img["normal"][~ok] = (.5, .5, 1); img["col"][~ok] = (.10, .09, .07); c = img["col"]; img["col"] = np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-6) ** (1 / 2.4) - .055); os.makedirs(os.path.join(out, "Textures"), exist_ok=True)
    def save(rgb, alpha, s):
        im = bpy.data.images.new("o_" + s, res, res, alpha=alpha is not None); im.colorspace_settings.name = "sRGB" if s == "BaseColor" else "Non-Color"; a = np.ones((res, res, 4), "f"); a[:, :, :3] = rgb
        if alpha is not None: im.alpha_mode = "CHANNEL_PACKED"; a[:, :, 3] = alpha
        im.pixels.foreach_set(a.reshape(-1)); im.update(); U.save(im, os.path.join(out, "Textures", f"T_{name}_{s}.png"))
    save(img["col"], None, "BaseColor"); save(img["normal"], None, "Normal"); save(img["mask"], img["metal"][:, :, 0], "Mask")
    # ---- FBX: upgrade_characters.main ile ayni duzen
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o != ob]: bpy.data.objects.remove(o, do_unlink=True)
    ob.hide_render = False; me = ob.data; me.materials.clear(); me.materials.append(bpy.data.materials.new("M_" + name)); me.uv_layers.remove(me.uv_layers["UVMap"]); me.uv_layers[0].name = "UVMap"
    for q in ("hd_part", "hd_org", "hd_fc", "hd_fa", "hd_sl", "hd_hr"):
        if q in me.attributes: me.attributes.remove(me.attributes[q])
    me.polygons.foreach_set("material_index", [0] * len(me.polygons)); me.update(); ob.parent = rig; ob.matrix_parent_inverse = rig.matrix_world.inverted()
    if not any(m.type == "ARMATURE" for m in ob.modifiers): ob.modifiers.new("Armature", "ARMATURE").object = rig
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, f"Gear_{key}.blend"), copy=True); rig.rotation_euler.z += math.pi; bpy.context.view_layer.update(); U.only(rig); ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(out, f"SK_{name}.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"}, apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y", add_leaf_bones=False, use_armature_deform_only=True, bake_anim=False, mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP")
    print("HD BITTI", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:]; o = lambda k, d: a[a.index(k) + 1] if k in a else d
    build(a[0], os.path.abspath(a[1]), o("--tex", os.path.join(os.path.abspath(a[1]), "..", "textures")), int(o("--res", 2048)))
