using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace HordeDefence.Visuals
{
    /// <summary>
    /// GPU instancing ile bitki ortusu: binlerce ornek, GameObject yok, sahneye matris yazilmaz.
    /// Konumlar tohumdan uretilir (her acilista ayni); her ornek farkli boy, donus, egim ve renkte. Hucre hucre culling.
    /// Yalniz gorsel: collider ve NavMesh etkisi yok.
    /// </summary>
    [ExecuteAlways]
    public class InstancedFoliage : MonoBehaviour
    {
        [System.Serializable]
        public class Zone
        {
            public string name;
            public Mesh[] meshes;
            public Material material;
            [Tooltip("Yerlestirme kutusu (dunya); ornekler kutunun altina (min.y) oturur")] public Bounds area;
            public int count = 200;
            public Vector2 scale = new Vector2(0.7f, 1.3f);
            [Range(0f, 1f)] public float clump = 0.6f;
            public float maxTilt = 8f;
            [Tooltip("Dikey yuzeye tutunur (sarmasik): kutunun yuksekligine de dagitilir")] public bool climb;
            public float climbYaw;
            public bool shadows;
        }

        public int seed = 11;
        public List<Zone> zones = new List<Zone>();
        [Tooltip("Zemin isgal edilen yerler (araba, moloz): ornek konmaz")] public List<Bounds> blockers = new List<Bounds>();

        struct Batch { public Mesh mesh; public Material mat; public Matrix4x4[] m; public Bounds bounds; public bool shadows; }
        readonly List<Batch> batches = new List<Batch>();
        const int MaxPerBatch = 511;
        const float Cell = 12f;

        public int InstanceCount { get; private set; }

        void OnEnable() => Rebuild();
        void OnDisable() => batches.Clear();

        public void Rebuild()
        {
            batches.Clear(); InstanceCount = 0;
            var rng = new System.Random(seed);
            float R(float a, float b) => a + (float)rng.NextDouble() * (b - a);
            var cells = new Dictionary<(int, int, int), List<Matrix4x4>>();
            foreach (var z in zones)
            {
                if (z.material == null || z.meshes == null || z.meshes.Length == 0) continue;
                cells.Clear();
                Vector3 lo = z.area.min, hi = z.area.max;
                float ox = R(0, 500), oz = R(0, 500);
                for (int i = 0; i < z.count; i++)
                {
                    Vector3 p = lo; bool ok = false;
                    for (int tries = 0; tries < 6 && !ok; tries++)
                    {
                        p = new Vector3(R(lo.x, hi.x), z.climb ? Mathf.Lerp(lo.y, hi.y, Mathf.Pow(R(0, 1), 1.6f)) : lo.y, R(lo.z, hi.z));
                        float n = z.climb ? Mathf.PerlinNoise(p.x * .35f + p.z * .35f + ox, oz) - (p.y - lo.y) / Mathf.Max(hi.y - lo.y, .1f) * .45f
                                          : Mathf.PerlinNoise(p.x * .23f + ox, p.z * .23f + oz);
                        ok = n > z.clump * R(.45f, 1f) * .75f && !Blocked(p);
                    }
                    if (!ok) continue;
                    float s = R(z.scale.x, z.scale.y);
                    var rot = z.climb ? Quaternion.Euler(R(-20, 20), z.climbYaw + R(-25, 25), R(0, 360))
                                      : Quaternion.Euler(R(-z.maxTilt, z.maxTilt), R(0, 360), R(-z.maxTilt, z.maxTilt));
                    var key = (Mathf.FloorToInt(p.x / Cell), Mathf.FloorToInt(p.z / Cell), rng.Next(z.meshes.Length));
                    if (!cells.TryGetValue(key, out var list)) cells[key] = list = new List<Matrix4x4>();
                    list.Add(Matrix4x4.TRS(p, rot, new Vector3(s * R(.85f, 1.15f), s * R(.8f, 1.25f), s * R(.85f, 1.15f))));
                }
                foreach (var kv in cells)
                {
                    var mesh = z.meshes[kv.Key.Item3];
                    if (mesh == null) continue;
                    for (int at = 0; at < kv.Value.Count; at += MaxPerBatch)
                    {
                        var arr = kv.Value.GetRange(at, Mathf.Min(MaxPerBatch, kv.Value.Count - at)).ToArray();
                        var b = new Bounds(arr[0].GetColumn(3), Vector3.zero);
                        foreach (var m in arr) b.Encapsulate((Vector3)m.GetColumn(3));
                        b.Expand(mesh.bounds.size.magnitude * z.scale.y * 2.6f);
                        batches.Add(new Batch { mesh = mesh, mat = z.material, m = arr, bounds = b, shadows = z.shadows });
                        InstanceCount += arr.Length;
                    }
                }
            }
        }

        bool Blocked(Vector3 p)
        {
            foreach (var b in blockers)
                if (p.x > b.min.x && p.x < b.max.x && p.z > b.min.z && p.z < b.max.z) return true;
            return false;
        }

        void Update() => Submit();

        /// <summary>Bu karenin cizim isteklerini yollar.</summary>
        public void Submit()
        {
            foreach (var b in batches)
            {
                var rp = new RenderParams(b.mat)
                {
                    worldBounds = b.bounds, layer = gameObject.layer, receiveShadows = true,
                    shadowCastingMode = b.shadows ? ShadowCastingMode.On : ShadowCastingMode.Off
                };
                Graphics.RenderMeshInstanced(rp, b.mesh, 0, b.m);
            }
        }
    }
}
