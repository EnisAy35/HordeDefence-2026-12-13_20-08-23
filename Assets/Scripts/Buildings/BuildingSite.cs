using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Buildings
{
    /// <summary>
    /// Yukseltilebilir bina. Hangi model olursa olsun kendi olculerini cikarir: sokak cephesi, pencereler, afis yeri, catidaki bos alanlar.
    /// Olcum editorde yapilir (Scan) ve saklanir; Upgrade parcalari bu olculere gore yerlestirir.
    /// </summary>
    public class BuildingSite : MonoBehaviour
    {
        public static readonly List<BuildingSite> All = new List<BuildingSite>();
        public static event Action Changed;

        [Serializable] public struct Window { public Vector3 center; public Vector2 size; }

        [Header("Olcum (Scan doldurur)")]
        public Vector3 front = Vector3.right;
        public Vector3 facadeCenter;        // cephenin alt orta noktasi
        public float width, height, roofY;
        public Rect roof;                   // cephe eksenlerinde: x = cephe boyunca, y = cepheden iceri
        public Window[] windows = new Window[0];
        public float bannerX, bannerTop, bannerLength, bannerWidth, bannerDepth;
        [SerializeField] int cols, rows;
        [SerializeField, HideInInspector] bool[] blocked = new bool[0];

        [Tooltip("Binanin ayrintili modeli (Scan doldurur)")] public Renderer model;
        [SerializeField] Bounds pick, solid;

        /// <summary>Tiklanabilir hacim: govde + tente, balkon, cati esyalari.</summary>
        public Bounds Pickable => pick;
        /// <summary>Yalniz govde (komsuyla cakismaz).</summary>
        public Bounds Solid => solid;
        Vector3[] verts; int[] tris;
        /// <summary>Isin ayrintili modelin yuzeyine degiyor mu (su deposu, baca, korkuluk). Yalniz belirsiz yerlerde cagrilir.</summary>
        public bool HitModel(Ray ray, out float dist)
        {
            dist = float.MaxValue; if (model == null) return false;
            if (verts == null)
            {
                var m = model.GetComponent<MeshFilter>().sharedMesh; verts = new Vector3[0]; tris = new int[0];
                if (m != null && m.isReadable) { verts = m.vertices; tris = m.triangles; var w = model.transform.localToWorldMatrix; for (int i = 0; i < verts.Length; i++) verts[i] = w.MultiplyPoint3x4(verts[i]); }
            }
            for (int i = 0; i < tris.Length; i += 3)
            {
                Vector3 a = verts[tris[i]], e1 = verts[tris[i + 1]] - a, e2 = verts[tris[i + 2]] - a, p = Vector3.Cross(ray.direction, e2); float det = Vector3.Dot(e1, p); if (det < 1e-7f) continue;   // arka yuz gorunmez
                Vector3 s = ray.origin - a; float u = Vector3.Dot(s, p) / det; if (u < 0f || u > 1f) continue;
                Vector3 q = Vector3.Cross(s, e1); float v = Vector3.Dot(ray.direction, q) / det; if (v < 0f || u + v > 1f) continue;
                float t = Vector3.Dot(e2, q) / det; if (t > 0f && t < dist) dist = t;
            }
            return dist < float.MaxValue;
        }

        /// <summary>Secilince parlayan parcalar: bina ve takili yukseltme.</summary>
        public Renderer[] Outline
        {
            get
            {
                var l = new List<Renderer>(); if (model != null) l.Add(model); if (TryGetComponent<MeshRenderer>(out var wall)) l.Add(wall);
                if (root != null) foreach (var r in root.GetComponentsInChildren<MeshRenderer>()) if (r.name != "WindowRoom" && !r.name.StartsWith("SM_Win_")) l.Add(r);
                return l.ToArray();
            }
        }

        public BuildingUpgradeData Current { get; private set; }
        public Vector3 Right => Vector3.Cross(front, Vector3.up);   // disaridan bakinca cephe boyunca
        const float Cell = 0.25f;
        Transform root;
        bool[] taken;

        void OnEnable() => All.Add(this);
        void OnDisable() { All.Remove(this); }

        public static int SoldierCapacity { get { int n = 0; foreach (var s in All) if (s.Current != null) n += s.Current.soldierCapacity; return n; } }
        public static int CivilianCapacity { get { int n = 0; foreach (var s in All) if (s.Current != null) n += s.Current.civilianCapacity; return n; } }
        public static bool HasTechnology { get { foreach (var s in All) if (s.Current != null && s.Current.unlocksTechnology) return true; return false; } }

        public Vector3 Point(float x, float y, float depth) => facadeCenter + Right * x + Vector3.up * y + front * depth;

        // ================= yukseltme =================
        /// <summary>Binayi verilen ture cevirir; null = eski haline doner.</summary>
        public void Upgrade(BuildingUpgradeData data, bool animate = true)
        {
            StopAllCoroutines();
            if (root != null) Destroy(root.gameObject);
            root = null; Current = data;
            if (data != null)
            {
                root = new GameObject("Upgrade_" + data.type).transform;
                root.SetParent(transform.parent, false);   // binanin olcegi parcalari bozmasin
                var rng = new System.Random(Mathf.RoundToInt(facadeCenter.x * 13 + facadeCenter.z * 7));
                Banner(data, animate); People(data, rng); Roof(data, animate);
            }
            Changed?.Invoke();
        }

        void Banner(BuildingUpgradeData d, bool animate)
        {
            if (d.banner == null || bannerLength < 2f) return;
            // binanin tepesinden asagi: korkulugun ustunden baslar, cepheden sarkar
            float w = bannerWidth, l = Mathf.Min(bannerLength, w * d.bannerSize.y / d.bannerSize.x * 1.15f);
            var b = Instantiate(d.banner, Point(bannerX, bannerTop, bannerDepth), Quaternion.LookRotation(-front), root).transform;
            var full = new Vector3(w / d.bannerSize.x, l / d.bannerSize.y, 1f);
            b.localScale = full;
            if (animate) StartCoroutine(Grow(b, new Vector3(full.x, 0.02f, 1f), full, 0f, 1.3f));
        }

        void People(BuildingUpgradeData d, System.Random rng)
        {
            bool anyone = d.windowPeople != null && d.windowPeople.Length > 0;
            if (!anyone && d.windowRoom == null) return;
            var free = new List<Window>();
            foreach (var w in windows)
            {
                float x = Vector3.Dot(w.center - facadeCenter, Right), top = w.center.y + w.size.y / 2;
                if (Mathf.Abs(x - bannerX) < bannerWidth / 2 + w.size.x * 0.1f && top > bannerTop - bannerLength) continue;   // afisin arkasinda
                free.Add(w);
            }
            int n = Mathf.Min(d.maxWindows, Mathf.CeilToInt(free.Count * d.windowShare)), kind = anyone ? rng.Next(d.windowPeople.Length) : 0;
            var block = new MaterialPropertyBlock();
            for (int i = 0; i < n; i++)
            {
                int k = rng.Next(free.Count); var w = free[k]; free.RemoveAt(k);
                block.SetVector("_WinCenter", w.center); block.SetVector("_WinNormal", front);
                block.SetVector("_WinRight", new Vector4(Right.x, Right.y, Right.z, w.size.x / 2)); block.SetFloat("_WinHalfH", w.size.y / 2);
                if (d.windowRoom != null)
                {
                    var room = GameObject.CreatePrimitive(PrimitiveType.Quad); Destroy(room.GetComponent<Collider>());
                    room.name = "WindowRoom"; room.transform.SetParent(root, false);
                    room.transform.SetPositionAndRotation(w.center + front * 0.012f, Quaternion.LookRotation(-front));
                    room.transform.localScale = new Vector3(w.size.x, w.size.y, 1);
                    var rr = room.GetComponent<Renderer>(); rr.sharedMaterial = d.windowRoom; rr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                }
                if (!anyone) continue;
                // pervaz hizasinda; pencere modeli -Z'ye bakar, +Z odanin ici
                float slack = Mathf.Max(0f, w.size.x / 2 - 0.48f);
                var at = w.center - Vector3.up * (w.size.y / 2) + Right * Mathf.Lerp(-slack, slack, (float)rng.NextDouble());
                var p = Instantiate(d.windowPeople[(kind + i) % d.windowPeople.Length], at, Quaternion.LookRotation(-front) * Quaternion.Euler(0, rng.Next(-18, 19), 0), root);
                foreach (var r in p.GetComponentsInChildren<Renderer>()) { r.SetPropertyBlock(block); r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; }
            }
        }

        void Roof(BuildingUpgradeData d, bool animate)
        {
            taken = (bool[])blocked.Clone(); int order = 0;
            foreach (var part in d.roof)
                for (int i = 0; i < part.count && part.prefab != null; i++)
                {
                    float s = 1f; Vector2 at = default; bool ok = false;
                    for (; s >= part.minScale - 0.001f && !ok; s -= 0.125f) ok = Spot(part.size * s, part.nearStreet, out at);
                    if (!ok) continue;
                    s += 0.125f;
                    var t = Instantiate(part.prefab, RoofPoint(at), Quaternion.LookRotation(-front), root).transform;
                    t.localScale = Vector3.one * s;
                    if (animate) StartCoroutine(Grow(t, new Vector3(s, s * 0.02f, s), Vector3.one * s, 0.35f + 0.18f * order, 0.55f));
                    order++;
                }
        }

        Vector3 RoofPoint(Vector2 p) { var q = Point(p.x, 0, -p.y); q.y = roofY; return q; }

        /// <summary>Catida bos dikdortgen arar ve doldurur. p: cephe eksenlerinde merkez.</summary>
        bool Spot(Vector2 size, bool nearStreet, out Vector2 p)
        {
            p = default; int w = Mathf.CeilToInt(size.x / Cell), h = Mathf.CeilToInt(size.y / Cell);
            float best = float.MaxValue; int bx = -1, by = -1;
            for (int y = 0; y + h <= rows; y++)
                for (int x = 0; x + w <= cols; x++)
                {
                    float cx = (x + w * 0.5f) - cols * 0.5f, cy = nearStreet ? y : Mathf.Abs(y + h * 0.5f - rows * 0.5f);
                    float score = cy * 1.5f + Mathf.Abs(cx) * 0.5f;
                    if (score >= best || !Free(x, y, w, h)) continue;
                    best = score; bx = x; by = y;
                }
            if (bx < 0) return false;
            for (int y = by; y < by + h; y++) for (int x = bx; x < bx + w; x++) taken[y * cols + x] = true;
            p = new Vector2(roof.xMin + (bx + w * 0.5f) * Cell, roof.yMin + (by + h * 0.5f) * Cell);
            return true;
        }

        bool Free(int x0, int y0, int w, int h)
        {
            for (int y = y0; y < y0 + h; y++) for (int x = x0; x < x0 + w; x++) if (taken[y * cols + x]) return false;
            return true;
        }

        static IEnumerator Grow(Transform t, Vector3 from, Vector3 to, float delay, float time)
        {
            t.localScale = from;
            if (delay > 0f) { t.gameObject.SetActive(false); yield return new WaitForSeconds(delay); t.gameObject.SetActive(true); }
            for (float k = 0f; k < 1f; k += Time.deltaTime / time)
            {
                float e = 1f - k, o = 1f - e * e * e + Mathf.Sin(k * Mathf.PI) * 0.06f;   // hafif tasip oturur
                t.localScale = Vector3.LerpUnclamped(from, to, o); yield return null;
            }
            t.localScale = to;
        }

        // ================= olcum =================
        /// <summary>Binanin govdesi (kutu) ve ayrintili modeli verilir; geri kalan her sey ucgenlerden cikarilir. Donus: ozet.</summary>
        public string Scan(Bounds body, Renderer detail, Func<Material, bool> isGlass)
        {
            model = detail; pick = solid = body; pick.Encapsulate(detail.bounds.min + new Vector3(0.3f, 0, 0)); pick.Encapsulate(detail.bounds.max - new Vector3(0.3f, 0, 0));
            var mesh = detail.GetComponent<MeshFilter>().sharedMesh; var m = detail.transform.localToWorldMatrix; var vs = mesh.vertices;
            for (int i = 0; i < vs.Length; i++) vs[i] = m.MultiplyPoint3x4(vs[i]);
            var tris = new List<int>(); var glass = new List<int>(); var mats = detail.sharedMaterials;
            for (int s = 0; s < mesh.subMeshCount; s++) { var t = mesh.GetTriangles(s); tris.AddRange(t); if (s < mats.Length && mats[s] != null && isGlass(mats[s])) glass.AddRange(t); }

            // 1) sokak cephesi: en cok cikintili ayrinti hangi yuzde
            float bestN = -1; foreach (var n in new[] { Vector3.right, Vector3.left, Vector3.forward, Vector3.back })
            {
                float plane = Vector3.Dot(body.center, n) + Mathf.Abs(Vector3.Dot(body.extents, n)); int c = 0;
                for (int i = 0; i < tris.Count; i += 3) { var g = (vs[tris[i]] + vs[tris[i + 1]] + vs[tris[i + 2]]) / 3; if (g.y < body.max.y && Vector3.Dot(g, n) > plane + 0.02f) c++; }
                if (c > bestN) { bestN = c; front = n; }
            }
            var ext = body.extents; float half = Mathf.Abs(Vector3.Dot(ext, front)), depth = half * 2;
            facadeCenter = body.center + front * half; facadeCenter.y = body.min.y;
            width = 2 * Mathf.Abs(Vector3.Dot(ext, Right)); height = body.size.y;
            Vector3 L(Vector3 p) { var q = p - facadeCenter; return new Vector3(Vector3.Dot(q, Right), q.y, Vector3.Dot(q, front)); }
            var lv = new Vector3[vs.Length]; for (int i = 0; i < vs.Length; i++) lv[i] = L(vs[i]);

            // 2) cephe derinlik haritasi (cikintilar: balkon, yangin merdiveni, klima)
            int fw = Mathf.CeilToInt(width / Cell), fh = Mathf.CeilToInt(height / Cell); var prot = new float[fw * fh];
            for (int i = 0; i < tris.Count; i += 3) Raster(lv[tris[i]], lv[tris[i + 1]], lv[tris[i + 2]], 0, 1, -width / 2, 0, fw, fh, (k, v) => { if (v.z > 0.02f && v.z < 3f) prot[k] = Mathf.Max(prot[k], v.z); });

            // 3) pencereler: cepheye paralel, dikdortgen cam parcalari
            var groups = new Dictionary<int, Bounds>(); var parent = new Dictionary<Vector3Int, int>(); int next = 0; var area = new Dictionary<int, float>();
            Vector3Int Key(Vector3 p) => Vector3Int.RoundToInt(p * 100f);
            for (int i = 0; i < glass.Count; i += 3)
            {
                Vector3 a = lv[glass[i]], b = lv[glass[i + 1]], c = lv[glass[i + 2]];
                if (Mathf.Abs(a.z - b.z) > 0.01f || Mathf.Abs(a.z - c.z) > 0.01f || a.z < 0f || a.z > 0.3f) continue;
                int id = -1; foreach (var p in new[] { a, b, c }) if (parent.TryGetValue(Key(p), out int g)) id = g;
                if (id < 0) { id = next++; groups[id] = new Bounds(a, Vector3.zero); area[id] = 0; }
                foreach (var p in new[] { a, b, c }) { parent[Key(p)] = id; var bb = groups[id]; bb.Encapsulate(p); groups[id] = bb; }
                area[id] += Vector3.Cross(b - a, c - a).magnitude / 2;
            }
            var list = new List<Window>();
            foreach (var g in groups)
            {
                var b = g.Value; if (b.size.x < 0.75f || b.size.x > 2.4f || b.size.y < 1.1f || b.size.y > 2.6f || b.center.y < 4.2f) continue;
                if (area[g.Key] < b.size.x * b.size.y * 0.95f) continue;
                int solid = 0, all = 0;   // onu klima ya da balkonla kapali pencere sayilmaz
                for (float y = b.min.y + 0.3f; y < b.max.y - 0.25f; y += Cell) for (float x = b.min.x + 0.2f; x < b.max.x - 0.15f; x += Cell)
                { int k = Cellk(x + width / 2, y, fw, fh); if (k < 0) continue; all++; if (prot[k] > 0.3f) solid++; }
                if (all > 0 && solid > all * 0.34f) continue;
                list.Add(new Window { center = facadeCenter + Right * b.center.x + Vector3.up * b.center.y + front * b.center.z, size = new Vector2(b.size.x, b.size.y) });
            }
            windows = list.ToArray();

            // 4) cati yuzeyi: tepeye yakin en genis yatay yukseklik, sonra ustundeki engeller
            var levels = new Dictionary<int, float>();
            for (int i = 0; i < tris.Count; i += 3)
            {
                Vector3 a = lv[tris[i]], b = lv[tris[i + 1]], c = lv[tris[i + 2]]; var n = Vector3.Cross(b - a, c - a);
                if (a.y < height - 1f || Mathf.Abs(n.y) < n.magnitude * 0.99f || Mathf.Abs(a.y - b.y) > 0.01f) continue;
                int k = Mathf.RoundToInt(a.y * 20); levels.TryGetValue(k, out float s); levels[k] = s + n.magnitude / 2;
            }
            float ry = height, bestA = 0; foreach (var l in levels) if (l.Value > bestA) { bestA = l.Value; ry = l.Key / 20f; }
            roofY = facadeCenter.y + ry; roof = new Rect(-width / 2, 0, width, depth);
            cols = Mathf.FloorToInt(width / Cell); rows = Mathf.FloorToInt(depth / Cell); blocked = new bool[cols * rows];
            for (int i = 0; i < tris.Count; i += 3) Raster(lv[tris[i]], lv[tris[i + 1]], lv[tris[i + 2]], 0, 2, -width / 2, -depth, cols, rows, (k, v) =>
            { if (v.y > ry + 0.14f && v.y < ry + 8f) blocked[(rows - 1 - k / cols) * cols + k % cols] = true; });   // satir 0 = sokak kenari
            int free = 0; foreach (var b in blocked) if (!b) free++;

            // 5) afis: en az cikinti ve en az pencere kapatan sutun
            bannerWidth = Mathf.Clamp(width * 0.34f, 2.2f, 4.4f); bannerTop = Mathf.Min(ry + 0.35f, height + 0.3f);
            float maxLen = Mathf.Min(bannerTop - 3.6f, height * 0.72f); bannerLength = Mathf.Min(maxLen, bannerWidth * 2.33f * 1.15f);
            float bestS = float.MaxValue;
            for (float x = -width / 2 + bannerWidth / 2 + 0.3f; x <= width / 2 - bannerWidth / 2 - 0.29f; x += Cell)
            {
                float cost = Mathf.Abs(x) * 0.6f, max = 0;
                for (float y = bannerTop - bannerLength; y < Mathf.Min(bannerTop, height - 0.05f); y += Cell) for (float q = x - bannerWidth / 2; q <= x + bannerWidth / 2; q += Cell)
                { int k = Cellk(q + width / 2, y, fw, fh); if (k < 0) continue; if (prot[k] > 0.5f) cost += 1f; else max = Mathf.Max(max, prot[k]); }
                foreach (var w in windows) if (Mathf.Abs(Vector3.Dot(w.center - facadeCenter, Right) - x) < bannerWidth / 2) cost += 0.8f;
                if (cost >= bestS) continue;
                bestS = cost; bannerX = x;
                bannerDepth = max + 0.12f;
            }
            return $"{name}: cephe={front} en={width:F1} boy={height:F1} pencere={windows.Length} cati={ry:F2} bos={free * Cell * Cell:F0}/{width * depth:F0} m2 afis x={bannerX:F1} {bannerWidth:F1}x{bannerLength:F1} d={bannerDepth:F2} engel={bestS:F1}";
        }

        static int Cellk(float x, float y, int w, int h) { int i = Mathf.FloorToInt(x / Cell), j = Mathf.FloorToInt(y / Cell); return i < 0 || j < 0 || i >= w || j >= h ? -1 : j * w + i; }

        /// <summary>Ucgeni hucrelere dokturur (ince ve dik ucgenler dahil): barisentrik ornekler hucre boyundan sik.</summary>
        static void Raster(Vector3 a, Vector3 b, Vector3 c, int ax, int ay, float ox, float oy, int w, int h, Action<int, Vector3> hit)
        {
            int n = Mathf.Clamp(Mathf.CeilToInt(Mathf.Max((b - a).magnitude, (c - a).magnitude, (c - b).magnitude) / (Cell * 0.6f)), 1, 160);
            for (int i = 0; i <= n; i++) for (int j = 0; j <= n - i; j++)
            {
                var p = a + (b - a) * ((float)i / n) + (c - a) * ((float)j / n); int k = Cellk(p[ax] - ox, p[ay] - oy, w, h);
                if (k >= 0) hit(k, p);
            }
        }

#if UNITY_EDITOR
        void OnDrawGizmosSelected()
        {
            Gizmos.color = Color.cyan; foreach (var w in windows) Gizmos.DrawWireCube(w.center, Vector3.up * w.size.y + Right * w.size.x + front * 0.1f);
            Gizmos.color = Color.yellow; var c = Point(bannerX, bannerTop - bannerLength / 2, bannerDepth); Gizmos.DrawWireCube(c, Vector3.up * bannerLength + Right * bannerWidth);
        }
#endif
    }
}
