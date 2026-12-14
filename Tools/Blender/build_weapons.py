"""HordeDefence - Gercek silahlara dayali sinif silahlari: model + Unity FBX + nokta tablosu.

  Rifleman    -> M4A1   (RIS el kundagi, kirmizi nokta, dikey tutamak, PEQ, kavisli STANAG sarjor)
  HeavyGunner -> M249   (sabit dipcik, acilir besleme kapagi, 200'luk cephane kutusu, katli iki ayak)
  Engineer    -> UMP45  (kutu govde, katlanir iskelet dipcik, duz .45 sarjor, sol ondeki kurma kolu)

Ozellestirme icin hareketli/takilabilir parcalar AYRI cocuk nesnelerdir:
  Magazine / AmmoBox / FeedCover   -> sarjor degistirme animasyonu bunlari oynatir
  Att_Optic / Att_Muzzle / Att_Underbarrel / Att_Side -> varsayilan ekler (ileride WeaponInstance ile degistirilir)
Yerel eksen: +X namlu, +Y sol, +Z ust, orijin kabza ustu. Blender'da namlu +Y, ust +Z
(FBX + bakeAxisConversion ile Unity'de namlu +Z, ust +Y, sol -X).
Cikti: Assets/Art/Weapons/SM_Weapon_<Sinif>.fbx + Assets/Art/Weapons/WeaponPoints.json (Unity uzayinda noktalar)
Blender'da bos sahnede de calisir (HD_* materyal adlari Unity'de URP materyallerine eslenir).
"""
import json
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix

ROOT = r"C:\Users\enisa\HordeDefence"
OUT = os.path.join(ROOT, "Assets", "Art", "Weapons")
MAT_NAMES = {"polymer": "HD_Polymer_Black", "fde": "HD_Polymer_FDE", "gunmetal": "HD_Gunmetal", "steel": "HD_Steel",
             "rubber": "HD_Rubber", "glass": "HD_LensGlass", "pouch": "HD_Multicam_Pouch"}
L = 1.0   # yerel +Y = sol


def mats():
    M = {}
    for k, n in MAT_NAMES.items():
        M[k] = bpy.data.materials.get(n) or bpy.data.materials.new(n)
    return M


def to_b(p):
    """yerel (x ileri, y sol, z ust) -> Blender (namlu +Y)."""
    x, y, z = p
    return Vector((-y, x, z))


class Part:
    """Tek nesnenin geometrisi (yerel koordinatlar, orijine gore)."""

    def __init__(self, name, origin=(0, 0, 0)):
        self.name, self.origin = name, Vector(origin)
        self.bm = bmesh.new()
        self.mats = []

    def _mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def _tag(self, verts, m, smooth=False):
        mi = self._mi(m)
        vs = set(verts)
        for f in {f for v in verts for f in v.link_faces}:
            if all(v in vs for v in f.verts):
                f.material_index, f.smooth = mi, smooth

    def P(self, p):
        return to_b(Vector(p) - self.origin)

    def box(self, c, s, m, ry=0.0, rx=0.0):
        """c merkez, s (x,y,z) boyut; ry: yan eksende egim (derece, + = ust one)."""
        R = Matrix.Rotation(math.radians(-ry), 4, "Y") @ Matrix.Rotation(math.radians(rx), 4, "X")
        S = Matrix.Diagonal((s[0], s[1], s[2], 1))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=Matrix.Identity(4))
        for v in r["verts"]:
            lp = (R @ S @ v.co.to_4d()).to_3d() + Vector(c)
            v.co = self.P(lp)
        self._tag(r["verts"], m)

    def cyl(self, a, b, r0, r1, m, segs=12, smooth=True):
        p0, p1 = self.P(a), self.P(b)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        M = Matrix.Translation((p0 + p1) / 2) @ rot
        r = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=segs, radius1=r0, radius2=r1, depth=d.length, matrix=M)
        self._tag(r["verts"], m, smooth)

    def prism(self, pts, y0, y1, m):
        """Yan profil (x,z) cokgeni, y0..y1 arasinda kalinlik."""
        a = [self.bm.verts.new(self.P((x, y0, z))) for x, z in pts]
        b = [self.bm.verts.new(self.P((x, y1, z))) for x, z in pts]
        n = len(pts)
        self.bm.faces.new(a[::-1])
        self.bm.faces.new(b)
        for i in range(n):
            j = (i + 1) % n
            self.bm.faces.new((a[i], a[j], b[j], b[i]))
        self._tag(a + b, m)

    def slab(self, pts, w, m, yc=0.0):
        self.prism(pts, yc - w / 2, yc + w / 2, m)

    def rail(self, x0, x1, z, w, m, up=True):
        """Picatinny: taban + sirtlar."""
        s = 1 if up else -1
        self.box(((x0 + x1) / 2, 0, z + s * 0.003), (x1 - x0, w, 0.006), m)
        n = int((x1 - x0) / 0.0105)
        for i in range(n):
            self.box((x0 + 0.005 + i * 0.0105, 0, z + s * 0.0075), (0.006, w, 0.004), m)

    def build(self, coll, parent=None):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        bmesh.ops.triangulate(self.bm, faces=[f for f in self.bm.faces if len(f.verts) > 4])
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        coll.objects.link(ob)
        if parent is not None:
            ob.parent = parent
            ob.location = to_b(self.origin - Vector(tuple(parent["_origin"])))
        else:
            ob.location = to_b(self.origin)
        ob["_origin"] = tuple(self.origin)
        return ob


# ---------------------------------------------------------------- ortak ekler
def red_dot(M, x, z):
    p = Part("Att_Optic", (x, 0, z))
    p.box((x + 0.035, 0, z + 0.008), (0.034, 0.026, 0.016), M["gunmetal"])            # QD baglanti
    p.cyl((x + 0.005, 0, z + 0.03), (x + 0.075, 0, z + 0.03), 0.017, 0.017, M["gunmetal"], 16)
    p.cyl((x + 0.074, 0, z + 0.03), (x + 0.078, 0, z + 0.03), 0.0185, 0.0185, M["rubber"], 16)
    p.cyl((x + 0.003, 0, z + 0.03), (x + 0.007, 0, z + 0.03), 0.0185, 0.0185, M["rubber"], 16)
    p.cyl((x + 0.0765, 0, z + 0.03), (x + 0.0775, 0, z + 0.03), 0.014, 0.014, M["glass"], 16)
    p.box((x + 0.04, 0, z + 0.05), (0.014, 0.014, 0.01), M["gunmetal"])                 # ayar dugmeleri
    p.box((x + 0.04, -L * 0.019, z + 0.03), (0.014, 0.008, 0.014), M["gunmetal"])
    return p


def vgrip(M, x, z, h=0.085):
    p = Part("Att_Underbarrel", (x, 0, z))
    p.box((x, 0, z - 0.004), (0.04, 0.026, 0.008), M["polymer"])
    p.cyl((x, 0, z - 0.006), (x - 0.006, 0, z - h), 0.0135, 0.0125, M["polymer"], 12)
    p.cyl((x - 0.006, 0, z - h), (x - 0.0065, 0, z - h - 0.004), 0.0125, 0.0115, M["rubber"], 12)
    return p


# ---------------------------------------------------------------- M4A1
def m4a1(M):
    zb = 0.042
    B = Part("SM_Weapon_Rifleman")
    pm, gm = M["polymer"], M["gunmetal"]
    # ust govde + ray + kurma kolu + sag yan ayrintilar
    B.box((0.025, 0, 0.042), (0.22, 0.032, 0.04), gm)
    B.rail(-0.085, 0.135, 0.062, 0.022, gm)
    B.box((-0.089, 0, 0.058), (0.012, 0.046, 0.008), gm)
    B.box((0.035, -L * 0.0165, 0.042), (0.07, 0.002, 0.018), M["steel"])            # fisek atma kapagi (sag)
    B.cyl((-0.035, -L * 0.012, 0.05), (-0.055, -L * 0.024, 0.054), 0.0075, 0.0075, gm, 10)  # forward assist
    # alt govde (sarjor yuvasi asagi genisler)
    B.slab([(-0.078, 0.022), (0.135, 0.022), (0.135, 0.008), (0.13, -0.006), (0.128, -0.032), (0.056, -0.032),
            (0.054, -0.006), (0.02, -0.006), (-0.012, 0.0), (-0.078, 0.0), (-0.084, 0.012)], 0.028, gm)
    B.box((0.092, L * 0.0145, 0.006), (0.016, 0.003, 0.012), gm)                     # surgu tutucu (sol)
    B.box((-0.04, L * 0.0145, 0.012), (0.01, 0.006, 0.01), gm)                       # emniyet mandali
    # tetik korkulugu + tetik
    B.box((0.028, 0, -0.033), (0.058, 0.012, 0.005), gm)
    B.box((0.054, 0, -0.019), (0.006, 0.012, 0.026), gm)
    B.box((0.03, 0, -0.016), (0.004, 0.004, 0.022), M["steel"], ry=-12)
    # tabanca kabza (geriye egik)
    B.slab([(0.02, -0.003), (0.005, -0.05), (-0.012, -0.098), (-0.03, -0.104), (-0.046, -0.095), (-0.033, -0.05),
            (-0.023, -0.003)], 0.03, pm)
    # RIS el kundagi: sekizgen govde + 4 ray, delta halka
    B.cyl((0.135, 0, zb), (0.145, 0, zb), 0.029, 0.029, gm, 16)
    B.cyl((0.145, 0, zb), (0.385, 0, zb), 0.024, 0.024, pm, 8, smooth=False)
    B.rail(0.15, 0.38, zb + 0.024, 0.016, pm)
    B.rail(0.15, 0.38, zb - 0.024, 0.016, pm, up=False)
    for s in (1, -1):
        B.box((0.265, s * 0.026, zb), (0.23, 0.006, 0.014), pm)
    # gaz blogu + on nisangah (A cercevesi) + namlu
    B.box((0.402, 0, 0.046), (0.026, 0.024, 0.026), gm)
    B.slab([(0.392, 0.056), (0.418, 0.056), (0.41, 0.1), (0.4, 0.1)], 0.018, gm)
    B.box((0.405, 0, 0.106), (0.003, 0.003, 0.012), M["steel"])
    B.cyl((0.385, 0, zb), (0.556, 0, zb), 0.0078, 0.0078, gm, 12)
    B.cyl((0.432, 0, zb), (0.462, 0, zb), 0.0088, 0.0088, gm, 12)
    # tampon tupu + M4 dipcik + lastik + arka katli gez
    B.cyl((-0.08, 0, 0.035), (-0.27, 0, 0.035), 0.0145, 0.0145, gm, 14)
    B.slab([(-0.175, 0.058), (-0.33, 0.062), (-0.334, -0.058), (-0.318, -0.062), (-0.255, 0.004), (-0.19, 0.013),
            (-0.175, 0.03)], 0.042, pm)
    B.box((-0.338, 0, 0.0), (0.012, 0.044, 0.124), M["rubber"])
    B.box((-0.06, 0, 0.074), (0.022, 0.024, 0.01), gm)
    B.box((-0.205, -L * 0.022, 0.0), (0.04, 0.004, 0.01), M["steel"])               # dipcik ayar kolu
    # sarjor: kavisli 30'luk (orijin: ust orta, yuvanin icinde)
    mag = Part("Magazine", (0.093, 0, 0.018))
    mag.slab([(0.062, 0.018), (0.123, 0.018), (0.125, -0.03), (0.131, -0.08), (0.141, -0.13), (0.152, -0.172),
              (0.158, -0.19), (0.098, -0.198), (0.091, -0.182), (0.08, -0.13), (0.071, -0.08), (0.065, -0.03)],
             0.023, M["fde"])
    mag.slab([(0.093, -0.186), (0.161, -0.178), (0.163, -0.192), (0.096, -0.204)], 0.027, M["fde"])
    for i in range(3):   # kaymaz sirtlar
        mag.box((0.1 + i * 0.002, L * 0.0122, -0.06 - i * 0.03), (0.04, 0.002, 0.004), M["fde"], ry=-8)
    muzzle = Part("Att_Muzzle", (0.556, 0, zb))
    muzzle.cyl((0.554, 0, zb), (0.599, 0, zb), 0.0105, 0.0105, gm, 10)
    muzzle.cyl((0.598, 0, zb), (0.6, 0, zb), 0.0095, 0.0095, gm, 10)
    side = Part("Att_Side", (0.34, 0, zb + 0.03))
    side.box((0.34, 0, zb + 0.042), (0.07, 0.034, 0.024), M["fde"])
    side.box((0.375, L * 0.008, zb + 0.046), (0.002, 0.008, 0.008), M["glass"])
    side.box((0.375, -L * 0.008, zb + 0.046), (0.002, 0.008, 0.008), M["glass"])
    parts = {"Magazine": mag, "Att_Optic": red_dot(M, 0.03, 0.068), "Att_Muzzle": muzzle,
             "Att_Underbarrel": vgrip(M, 0.3, zb - 0.026), "Att_Side": side}
    pts = {
        "gripR": (-0.03, 0, -0.045), "gripL": (0.294, 0, -0.06), "gripLAim": (0.13, 0, -0.03),
        "muzzle": (0.6, 0, zb), "butt": (-0.325, 0, 0.012),
        "railRear": (0.12, 0, -0.032), "railFront": (0.4, 0, -0.032),
        "magGrip": (0.115, L * 0.012, -0.09), "magPull": (0.0, 0, -0.06),
        "boltCatch": (0.092, L * 0.017, 0.006), "charge": (-0.092, 0, 0.06),
        "Slot_Optic": (0.03, 0, 0.068), "Slot_Muzzle": (0.556, 0, zb), "Slot_Underbarrel": (0.3, 0, zb - 0.026),
        "Slot_Side": (0.34, 0, zb + 0.03), "Slot_Magazine": (0.093, 0, 0.018),
    }
    return B, parts, pts


# ---------------------------------------------------------------- UMP45
def ump45(M):
    zb = 0.042
    B = Part("SM_Weapon_Engineer")
    pm, gm = M["polymer"], M["gunmetal"]
    # kutu govde: polimer alt + celik ust
    B.slab([(-0.1, 0.05), (0.245, 0.05), (0.245, 0.02), (0.2, 0.004), (0.1, 0.004), (0.098, -0.006),
            (0.042, -0.006), (0.036, 0.0), (-0.02, 0.0), (-0.1, 0.012)], 0.046, pm)
    B.box((0.07, 0, 0.061), (0.34, 0.044, 0.022), gm)
    B.rail(-0.08, 0.22, 0.072, 0.02, gm)
    B.box((0.02, -L * 0.0225, 0.058), (0.06, 0.002, 0.014), M["steel"])             # fisek atma (sag)
    # alt el kundagi + havalandirma yuvalari
    B.box((0.175, 0, -0.008), (0.13, 0.044, 0.024), pm)
    for i in range(4):
        for s in (1, -1):
            B.box((0.135 + i * 0.026, s * 0.0222, -0.006), (0.016, 0.002, 0.008), M["rubber"])
    B.rail(0.13, 0.225, -0.02, 0.018, pm, up=False)
    # namlu + kurma kolu (sol on ust) + kurma yarigi
    B.cyl((0.245, 0, zb), (0.302, 0, zb), 0.0115, 0.0115, gm, 12)
    B.box((0.16, L * 0.0225, 0.06), (0.09, 0.002, 0.008), M["rubber"])
    B.cyl((0.2, L * 0.02, 0.06), (0.2, L * 0.048, 0.06), 0.006, 0.006, gm, 8)
    B.cyl((0.2, L * 0.046, 0.06), (0.2, L * 0.052, 0.06), 0.009, 0.009, pm, 10)
    # sarjor yuvasi + tetik korkulugu ve kabza (govdeyle tek parca)
    B.box((0.072, 0, -0.02), (0.058, 0.038, 0.03), pm)
    B.slab([(0.0, 0.0), (0.06, 0.0), (0.062, -0.012), (0.058, -0.04), (0.0, -0.044), (0.0, -0.036), (0.05, -0.033),
            (0.052, -0.008), (0.0, -0.008)], 0.016, pm)
    B.slab([(0.02, -0.003), (0.004, -0.05), (-0.012, -0.1), (-0.03, -0.106), (-0.048, -0.098), (-0.034, -0.05),
            (-0.026, -0.003)], 0.032, pm)
    B.box((0.028, 0, -0.018), (0.004, 0.004, 0.02), M["steel"], ry=-12)
    B.box((-0.02, L * 0.0235, 0.018), (0.012, 0.004, 0.012), gm)                     # secici
    # katlanir iskelet dipcik
    B.box((-0.106, 0, 0.03), (0.016, 0.05, 0.04), gm)
    B.slab([(-0.1, 0.066), (-0.33, 0.066), (-0.33, 0.046), (-0.1, 0.046)], 0.022, pm)
    B.slab([(-0.112, 0.012), (-0.122, -0.004), (-0.33, -0.062), (-0.33, -0.04)], 0.022, pm)
    B.slab([(-0.322, 0.07), (-0.346, 0.07), (-0.346, -0.076), (-0.322, -0.076)], 0.04, M["rubber"])
    mag = Part("Magazine", (0.072, 0, -0.008))
    mag.slab([(0.047, -0.008), (0.097, -0.008), (0.104, -0.168), (0.108, -0.18), (0.05, -0.184), (0.05, -0.17)],
             0.029, pm)
    mag.slab([(0.047, -0.176), (0.11, -0.174), (0.111, -0.188), (0.047, -0.19)], 0.032, pm)
    muzzle = Part("Att_Muzzle", (0.302, 0, zb))
    muzzle.cyl((0.3, 0, zb), (0.327, 0, zb), 0.0135, 0.0135, gm, 12)
    side = Part("Att_Side", (0.19, -L * 0.022, -0.008))
    side.box((0.19, -L * 0.034, -0.008), (0.05, 0.02, 0.022), pm)
    side.cyl((0.214, -L * 0.034, -0.008), (0.218, -L * 0.034, -0.008), 0.009, 0.009, M["glass"], 10)
    parts = {"Magazine": mag, "Att_Optic": red_dot(M, 0.0, 0.08), "Att_Muzzle": muzzle,
             "Att_Underbarrel": vgrip(M, 0.185, -0.026, 0.075), "Att_Side": side}
    pts = {
        "gripR": (-0.03, 0, -0.045), "gripL": (0.18, 0, -0.07), "gripLAim": (0.13, 0, -0.04),
        "muzzle": (0.328, 0, zb), "butt": (-0.34, 0, 0.0),
        "railRear": (0.13, 0, -0.04), "railFront": (0.21, 0, -0.04),
        "magGrip": (0.077, L * 0.015, -0.1), "magPull": (0.0, 0, -0.06),
        "charge": (0.2, L * 0.05, 0.06), "chargeBack": (0.13, L * 0.05, 0.06),
        "Slot_Optic": (0.0, 0, 0.08), "Slot_Muzzle": (0.302, 0, zb), "Slot_Underbarrel": (0.185, 0, -0.026),
        "Slot_Side": (0.19, -L * 0.022, -0.008), "Slot_Magazine": (0.072, 0, -0.008),
    }
    return B, parts, pts


# ---------------------------------------------------------------- M249
def m249(M):
    zb = 0.05
    B = Part("SM_Weapon_HeavyGunner")
    pm, gm = M["polymer"], M["gunmetal"]
    # sac govde + perçinler + besleme tablasi (sol)
    B.box((0.068, 0, 0.03), (0.336, 0.07, 0.09), gm)
    for i in range(5):
        for s in (1, -1):
            B.cyl((0.0 + i * 0.05, s * 0.035, 0.0), (0.0 + i * 0.05, s * 0.0365, 0.0), 0.003, 0.003, M["steel"], 6)
    B.box((0.05, L * 0.04, 0.06), (0.06, 0.012, 0.03), gm)
    B.box((0.11, -L * 0.04, 0.02), (0.028, 0.012, 0.016), M["steel"])                # kurma kolu (sag)
    B.box((0.07, -L * 0.0355, 0.05), (0.07, 0.002, 0.02), M["steel"])                # fisek cikisi (sag)
    # tetik grubu + kabza
    B.slab([(-0.065, -0.015), (0.06, -0.015), (0.055, -0.032), (-0.06, -0.032)], 0.04, pm)
    B.box((0.005, 0, -0.06), (0.05, 0.014, 0.005), pm)
    B.box((0.03, 0, -0.046), (0.005, 0.014, 0.028), pm)
    B.box((0.005, 0, -0.042), (0.004, 0.004, 0.02), M["steel"], ry=-12)
    B.slab([(0.0, -0.03), (-0.016, -0.075), (-0.032, -0.124), (-0.05, -0.13), (-0.066, -0.12), (-0.052, -0.075),
            (-0.044, -0.03)], 0.032, pm)
    # sabit dipcik + lastik
    B.slab([(-0.1, 0.072), (-0.15, 0.072), (-0.392, 0.06), (-0.398, -0.072), (-0.37, -0.08), (-0.25, -0.03),
            (-0.15, -0.018), (-0.1, -0.012)], 0.046, pm)
    B.box((-0.403, 0, -0.006), (0.012, 0.048, 0.136), M["rubber"])
    # el kundagi + isi kalkani + namlu + gaz tupu + gaz blogu
    B.slab([(0.236, -0.015), (0.4, -0.012), (0.4, 0.04), (0.236, 0.04)], 0.05, pm)
    for i in range(5):
        B.box((0.26 + i * 0.03, 0, -0.016), (0.012, 0.04, 0.004), M["rubber"])
    B.box((0.33, 0, 0.068), (0.19, 0.034, 0.006), gm)
    for s in (1, -1):
        B.box((0.33, s * 0.016, 0.06), (0.19, 0.004, 0.016), gm)
    B.cyl((0.236, 0, zb), (0.728, 0, zb), 0.0105, 0.0105, gm, 12)
    B.cyl((0.4, 0, 0.022), (0.6, 0, 0.022), 0.009, 0.009, gm, 10)
    B.box((0.605, 0, 0.034), (0.03, 0.028, 0.05), gm)
    B.slab([(0.684, 0.058), (0.706, 0.058), (0.7, 0.098), (0.69, 0.098)], 0.016, gm)
    # tasima kolu
    B.box((0.43, 0, 0.11), (0.1, 0.012, 0.012), pm)
    B.box((0.39, 0, 0.083), (0.012, 0.012, 0.045), gm)
    B.box((0.47, 0, 0.083), (0.012, 0.012, 0.045), gm)
    # katli iki ayak
    B.box((0.6, 0, 0.004), (0.026, 0.03, 0.016), gm)
    for s in (1, -1):
        B.box((0.51, s * 0.016, 0.004), (0.19, 0.008, 0.01), gm)
        B.box((0.416, s * 0.016, 0.004), (0.012, 0.012, 0.014), M["rubber"])
    # besleme kapagi (mentese arkada; ust ray + arka gez + mandal)
    cov = Part("FeedCover", (-0.072, 0, 0.075))
    cov.box((0.04, 0, 0.0865), (0.224, 0.068, 0.023), gm)
    cov.rail(-0.03, 0.13, 0.098, 0.02, gm)
    cov.box((-0.05, 0, 0.11), (0.024, 0.032, 0.022), gm)
    cov.box((-0.08, 0, 0.088), (0.012, 0.05, 0.016), M["steel"])
    # 200'luk cephane kutusu (sol alt) + govdeye cikan fisek seridi
    box = Part("AmmoBox", (0.07, L * 0.045, -0.015))
    box.box((0.07, L * 0.046, -0.078), (0.13, 0.08, 0.126), M["pouch"])
    box.box((0.07, L * 0.046, -0.017), (0.134, 0.084, 0.006), M["pouch"])
    for bx in (0.035, 0.105):   # kutu kayislari
        box.box((bx, L * 0.087, -0.078), (0.012, 0.004, 0.124), M["rubber"])
    box.box((0.07, L * 0.087, -0.05), (0.03, 0.004, 0.02), M["steel"])              # toka
    box.box((0.06, L * 0.04, 0.012), (0.032, 0.012, 0.05), M["steel"])
    muzzle = Part("Att_Muzzle", (0.728, 0, zb))
    muzzle.cyl((0.726, 0, zb), (0.776, 0, zb), 0.0135, 0.0125, gm, 10)
    parts = {"FeedCover": cov, "AmmoBox": box, "Att_Muzzle": muzzle}
    pts = {
        "gripR": (-0.04, 0, -0.06), "gripL": (0.31, 0, -0.03), "gripLAim": (0.25, 0, -0.03),
        "muzzle": (0.778, 0, zb), "butt": (-0.4, 0, 0.015),
        "railRear": (0.25, 0, -0.03), "railFront": (0.39, 0, -0.03),
        "boxGrip": (0.075, L * 0.09, -0.08), "coverLatch": (-0.08, 0, 0.1), "coverFront": (0.12, 0, 0.1),
        "feedTray": (0.05, L * 0.03, 0.075), "charge": (0.11, -L * 0.048, 0.02),
        "Slot_Optic": (0.04, 0, 0.098), "Slot_Muzzle": (0.728, 0, zb), "Slot_Magazine": (0.07, L * 0.045, -0.015),
    }
    return B, parts, pts


def export(ob, kids):
    os.makedirs(OUT, exist_ok=True)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in [ob] + kids:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ob
    path = os.path.join(OUT, ob.name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH", "EMPTY"},
                             apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                             mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP", bake_anim=False)
    tris = sum(len(p.vertices) - 2 for o in [ob] + kids for p in o.data.polygons)
    return path, tris


def unity(p):
    """yerel (x ileri, y sol, z ust) -> Unity silah uzayi (sag +X, ust +Y, namlu +Z)."""
    x, y, z = p
    return [round(-y, 4), round(z, 4), round(x, 4)]


coll = bpy.data.collections.get("Weapons") or bpy.data.collections.new("Weapons")
if coll.name not in bpy.context.scene.collection.children:
    bpy.context.scene.collection.children.link(coll)
for o in list(coll.objects):
    bpy.data.objects.remove(o, do_unlink=True)
M = mats()
table, result = {"weapons": []}, {"weapons": []}
for i, (cls, fn, model) in enumerate((("Rifleman", m4a1, "M4A1"), ("HeavyGunner", m249, "M249"), ("Engineer", ump45, "UMP45"))):
    body, parts, pts = fn(M)
    ob = body.build(coll)
    kids = [p.build(coll, ob) for p in parts.values()]
    path, tris = export(ob, kids)
    ob.location = (0.6 * i, 0, 1.0)
    table["weapons"].append({"cls": cls, "model": model,
                             "points": [{"name": k, "p": unity(v)} for k, v in pts.items()],
                             "parts": [{"name": k, "p": unity(p.origin)} for k, p in parts.items()]})
    result["weapons"].append({"class": cls, "model": model, "tris": tris, "parts": list(parts)})
with open(os.path.join(OUT, "WeaponPoints.json"), "w", encoding="utf-8") as f:
    json.dump(table, f, indent=1)
