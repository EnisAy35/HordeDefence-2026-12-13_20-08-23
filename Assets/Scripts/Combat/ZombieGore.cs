using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Combat
{
    public enum GoreZone { Torso, Head, ArmL, ArmR, LegL, LegR }

    /// <summary>
    /// Zombi parcalanmasi (gore), hazir asset gerektirmeden tek SkinnedMesh uzerinde:
    ///  - Mermi bir bolgeye (kafa, kollar, bacaklar, govde) isabet eder; kafa daha cok hasar alir.
    ///  - Kol yeterli hasarda kopar (zombi kolsuz yurumeye devam eder); olumcul isabette kol/bacak kopar,
    ///    kafaya olumcul isabette kafa patlar.
    ///  - Kopma: o kemik alt agacina agirlikli ucgenlerden fizikli bir parca uretilir (BakeMesh),
    ///    govdede kemik sifira olceklenir (agirligi paylasilan eklem kopuk ucu olarak kalir),
    ///    eklemde et kapagi + fiskiran kan, yerde buyuyen kan golu.
    /// Mesh'in Read/Write acik olmali (CharacterImportSettings: Zombies klasoru).
    /// </summary>
    [RequireComponent(typeof(Health))]
    public class ZombieGore : MonoBehaviour
    {
        [Header("Materyaller")]
        public Material bloodMaterial;   // parcacik (alfa)
        public Material decalMaterial;   // kan golu / sicrama (alfa, duz quad)
        public Material fleshMaterial;   // et/kemik kapagi

        [Header("Isabet")]
        [Tooltip("Bolge secme agirliklari: govde, kafa, sol kol, sag kol, sol bacak, sag bacak")]
        public float[] zoneWeights = { 0.36f, 0.16f, 0.13f, 0.13f, 0.11f, 0.11f };
        public float headMultiplier = 2f, limbMultiplier = 0.75f;
        [Tooltip("Kolun kopmasi icin o kola gelen toplam hasar")]
        public float armSeverDamage = 40f;
        [Range(0, 1)] public float limbOnDeathChance = 0.92f;
        [Tooltip("Govdeye olumcul isabette rastgele bir uzvun da kopma olasiligi")]
        [Range(0, 1)] public float torsoDeathLimbChance = 0.2f;

        [Header("Sureler")]
        public float pieceLife = 25f;
        public float spurtTime = 3.5f;

        Health health;
        Animator animator;
        SkinnedMeshRenderer smr;
        readonly float[] zoneDamage = new float[6];
        readonly bool[] zoneGone = new bool[6];
        GoreZone lastZone; Vector3 lastDir = Vector3.forward; float lastDamage;
        readonly List<Transform> collapsed = new List<Transform>();
        readonly List<GameObject> stumps = new List<GameObject>();   // kemiklere takilan et kapagi + kan fiskirmasi

        // aktif parca/gol siniri (performans)
        static readonly Queue<GameObject> Pieces = new Queue<GameObject>();
        static readonly Queue<GameObject> Pools = new Queue<GameObject>();
        const int MaxPieces = 40, MaxPools = 50;
        static readonly Dictionary<Mesh, MeshData> Cache = new Dictionary<Mesh, MeshData>();
        static Material cullOffCache; static Material cullOffSource;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { Pieces.Clear(); Pools.Clear(); Cache.Clear(); cullOffCache = null; cullOffSource = null; }

        class MeshData { public BoneWeight[] weights; public int[] tris; public Vector2[] uv; }

        void Awake()
        {
            health = GetComponent<Health>();
            animator = GetComponentInChildren<Animator>();
            smr = GetComponentInChildren<SkinnedMeshRenderer>();
            health.Damaged += OnDamaged;
            health.Died += OnDied;
        }

        /// <summary>Havuza donus: butun uzuvlar yerinde (kemik olceklerini ZombieAI dogus pozuyla geri yazar).</summary>
        public void ResetBody()
        {
            System.Array.Clear(zoneDamage, 0, zoneDamage.Length);
            System.Array.Clear(zoneGone, 0, zoneGone.Length);
            lastZone = GoreZone.Torso; lastDir = Vector3.forward; lastDamage = 0f;
            collapsed.Clear();
            foreach (var s in stumps) if (s != null) Destroy(s);
            stumps.Clear();
        }

        Transform B(HumanBodyBones b) => animator != null && animator.isHuman ? animator.GetBoneTransform(b) : null;

        public bool Severed(GoreZone z) => zoneGone[(int)z];
        /// <summary>Son isabetin bolgesi ve yonu (ragdoll olumde itkiyi buna gore verir).</summary>
        public GoreZone LastZone => lastZone;
        public Vector3 LastDir => lastDir;
        /// <summary>Bu olumde uzuv kopmaz (kalabalik patlamada yalniz merkezdekiler parcalanir).</summary>
        public bool KeepLimbs { get; set; }

        public float Multiplier(GoreZone z) => z == GoreZone.Head ? headMultiplier : z == GoreZone.Torso ? 1f : limbMultiplier;

        /// <summary>Mermi icin isabet bolgesi ve govde uzerinde bir nokta (kopmus bolgeler secilmez).</summary>
        public Vector3 PickHitPoint(out GoreZone zone)
        {
            float sum = 0f;
            for (int i = 0; i < 6; i++) if (!zoneGone[i]) sum += zoneWeights[i];
            float r = Random.value * sum;
            zone = GoreZone.Torso;
            for (int i = 0; i < 6; i++)
            {
                if (zoneGone[i]) continue;
                if ((r -= zoneWeights[i]) <= 0f) { zone = (GoreZone)i; break; }
            }
            Vector3 p = ZonePoint(zone, Random.value);
            return p == Vector3.zero ? health.AimPoint : p;
        }

        /// <summary>
        /// Siper arkasindaki zombi: isabet yalniz 'from' noktasindan gorunen bir yere duser. Rastgele bolge birkac kez denenir;
        /// hepsi engelin arkasindaysa atisi mumkun kilan acik nokta (Health.BodyPoint sirasi) vurulur.
        /// </summary>
        public Vector3 PickHitPoint(Vector3 from, Transform shooter, int clearPoint, out GoreZone zone)
        {
            for (int k = 0; k < 3; k++)
            {
                Vector3 p = PickHitPoint(out zone) + Random.insideUnitSphere * 0.04f;
                if (Health.LineOfSight(from, p, shooter, transform)) return p;
            }
            zone = clearPoint == 3 ? GoreZone.Head : clearPoint == 1 ? GoreZone.ArmL : clearPoint == 2 ? GoreZone.ArmR : GoreZone.Torso;
            // omuz: kol zaten kopuksa (ya da yariya yari) govde sayilir
            if (zone != GoreZone.Torso && zoneGone[(int)zone] || clearPoint is 1 or 2 && Random.value < 0.5f) zone = GoreZone.Torso;
            return health.BodyPoint(clearPoint);
        }

        Vector3 ZonePoint(GoreZone z, float t)
        {
            Transform a = null, b = null;
            switch (z)
            {
                case GoreZone.Head: a = B(HumanBodyBones.Head); return a != null ? a.position + Vector3.up * 0.09f : Vector3.zero;
                case GoreZone.ArmL: a = B(HumanBodyBones.LeftUpperArm); b = B(HumanBodyBones.LeftHand); break;
                case GoreZone.ArmR: a = B(HumanBodyBones.RightUpperArm); b = B(HumanBodyBones.RightHand); break;
                case GoreZone.LegL: a = B(HumanBodyBones.LeftUpperLeg); b = B(HumanBodyBones.LeftFoot); break;
                case GoreZone.LegR: a = B(HumanBodyBones.RightUpperLeg); b = B(HumanBodyBones.RightFoot); break;
                default: a = B(HumanBodyBones.Hips); b = B(HumanBodyBones.Neck); t = Mathf.Lerp(0.25f, 0.9f, t); break;
            }
            return a != null && b != null ? Vector3.Lerp(a.position, b.position, t) : Vector3.zero;
        }

        /// <summary>Hasardan hemen once: hangi bolgeye, hangi yonden (Damaged/Died bunu kullanir).</summary>
        public void PreHit(GoreZone z, float damage, Vector3 dir)
        {
            lastZone = z; lastDamage = damage;
            lastDir = dir.sqrMagnitude > 1e-4f ? dir.normalized : transform.forward;
        }

        void OnDamaged(float amount, GameObject source, Vector3 point)
        {
            int zi = (int)lastZone;
            zoneDamage[zi] += amount;
            if (health.IsDead || health.Hp <= 0f) return;   // olumcul isabet OnDied'da islenir (Damaged, olumden once cagrilir)
            if ((lastZone == GoreZone.ArmL || lastZone == GoreZone.ArmR) && !zoneGone[zi] && zoneDamage[zi] >= armSeverDamage)
                Sever(lastZone, Random.value < 0.55f);
            lastZone = GoreZone.Torso;
        }

        void OnDied(GameObject source)
        {
            Vector3 c = transform.position + Vector3.up * 0.05f;
            switch (lastZone)
            {
                case GoreZone.Head: ExplodeHead(); break;
                case GoreZone.ArmL: case GoreZone.ArmR:
                    if (!zoneGone[(int)lastZone] && Random.value < limbOnDeathChance) Sever(lastZone, Random.value < 0.5f); break;
                case GoreZone.LegL: case GoreZone.LegR:
                    if (Random.value < limbOnDeathChance) Sever(lastZone, Random.value < 0.6f); break;
                default:
                    if (!KeepLimbs && Random.value < torsoDeathLimbChance)
                    {
                        var z = (GoreZone)Random.Range(2, 6);
                        if (!zoneGone[(int)z]) Sever(z, Random.value < 0.6f);
                    }
                    break;
            }
            StartCoroutine(DeathPool());
        }

        System.Collections.IEnumerator DeathPool()
        {
            yield return new WaitForSeconds(0.9f);   // beden yere yigildiktan sonra altindan kan yayilir
            var hips = B(HumanBodyBones.Hips);
            SpawnPool((hips != null ? hips.position : transform.position), Random.Range(1.1f, 1.7f), 6f);
        }

        // ------------------------------------------------------------ kopma
        void Sever(GoreZone z, bool lower)
        {
            Transform root;
            switch (z)
            {
                case GoreZone.ArmL: root = B(lower ? HumanBodyBones.LeftLowerArm : HumanBodyBones.LeftUpperArm); break;
                case GoreZone.ArmR: root = B(lower ? HumanBodyBones.RightLowerArm : HumanBodyBones.RightUpperArm); break;
                case GoreZone.LegL: root = B(lower ? HumanBodyBones.LeftLowerLeg : HumanBodyBones.LeftUpperLeg); break;
                case GoreZone.LegR: root = B(lower ? HumanBodyBones.RightLowerLeg : HumanBodyBones.RightUpperLeg); break;
                default: return;
            }
            if (root == null || smr == null) return;
            zoneGone[(int)z] = true;
            Vector3 fling = lastDir * Random.Range(2.5f, 4.5f) + Vector3.up * Random.Range(1.5f, 3f);
            var snap = Snap(root);
            float cut = CutRadius(snap, root);
            var piece = BuildPiece(snap, root, null, -1, fling, cut);
            Collapse(root);
            Stump(root, 3f, cut);
            Burst(root.position, lastDir, 25, 3.5f);
            if (piece != null) Trail(piece.transform, 2.5f);
        }

        void ExplodeHead()
        {
            var head = B(HumanBodyBones.Head);
            if (head == null || smr == null) return;
            zoneGone[(int)GoreZone.Head] = true;
            // kafa ucgenleri ~7 parcaya bolunur, sicrama yonunde disari savrulur
            Vector3 center = head.position + Vector3.up * 0.08f;
            var snap = Snap(head);
            for (int k = 0; k < 7; k++)
            {
                Vector3 outward = (Random.onUnitSphere + lastDir * 0.9f + Vector3.up * 0.4f).normalized;
                BuildPiece(snap, head, center, k, outward * Random.Range(3f, 7f) + Vector3.up * Random.Range(1f, 3f), 0f);
            }
            Collapse(head);
            Stump(head, spurtTime, CutRadius(snap, head));
            Burst(center, lastDir, 70, 5.5f);
            Burst(center, Vector3.up, 35, 3f);
            // arkadaki duvar/zemine sicrama
            if (SurfaceRay(center, lastDir, 4f, out var h))
                Stick(SpawnSplat(h.point + h.normal * 0.01f, h.normal, Random.Range(0.6f, 1.1f)), h.collider);
        }

        /// <summary>Kemik (ya da bir atasi) koparildi mi? Ragdoll o kemige govde koymaz.</summary>
        public bool IsCollapsed(Transform bone)
        {
            foreach (var c in collapsed) if (c != null && (bone == c || bone.IsChildOf(c))) return true;
            return false;
        }

        /// <summary>Kopan kemik alt agacini her karede sifira olcekle (Animator olcek yazmaz ama emin olmak icin LateUpdate).</summary>
        void Collapse(Transform root) { if (!collapsed.Contains(root)) collapsed.Add(root); root.localScale = Vector3.zero; }

        void LateUpdate()
        {
            for (int i = 0; i < collapsed.Count; i++) if (collapsed[i] != null) collapsed[i].localScale = Vector3.zero;
        }

        MeshData Data()
        {
            var m = smr.sharedMesh;
            if (Cache.TryGetValue(m, out var d)) return d;
            if (!m.isReadable) { Debug.LogWarning($"ZombieGore: {m.name} Read/Write kapali, parcalanma yok"); return null; }
            d = new MeshData { weights = m.boneWeights, tris = m.triangles, uv = m.uv };
            Cache[m] = d;
            return d;
        }

        /// <summary>
        /// Kemik alt agacina (agirlik toplami >= 0.5) ait ucgenlerden dunya pozunda fizikli parca.
        /// cluster >= 0 ise yalniz center'dan o kume yonundeki ucgenler (kafa patlamasi).
        /// </summary>
        /// <summary>Kopma anindaki poz: pisirilmis koseler ve alt agaca uyelik (bir kez olculur, parcalar paylasir).</summary>
        class Snapshot { public Vector3[] bv, bn; public bool[] member; public Matrix4x4 toWorld; public MeshData d; }

        Snapshot Snap(Transform root)
        {
            var d = Data();
            if (d == null) return null;
            var bones = smr.bones;
            var inSet = new bool[bones.Length];
            for (int i = 0; i < bones.Length; i++) inSet[i] = bones[i] != null && bones[i].IsChildOf(root);
            var baked = new Mesh();
            smr.BakeMesh(baked, true);
            var s = new Snapshot { bv = baked.vertices, bn = baked.normals, d = d };
            Destroy(baked);
            var tf = smr.transform;
            s.toWorld = Matrix4x4.TRS(tf.position, tf.rotation, Vector3.one);
            s.member = new bool[s.bv.Length];
            for (int i = 0; i < s.bv.Length; i++)
            {
                var w = d.weights[i];
                float sum = (inSet[w.boneIndex0] ? w.weight0 : 0f) + (inSet[w.boneIndex1] ? w.weight1 : 0f)
                          + (inSet[w.boneIndex2] ? w.weight2 : 0f) + (inSet[w.boneIndex3] ? w.weight3 : 0f);
                s.member[i] = sum >= 0.5f;
            }
            return s;
        }

        GameObject BuildPiece(Snapshot snap, Transform root, Vector3? center, int cluster, Vector3 velocity, float cut)
        {
            if (snap == null) return null;
            var d = snap.d; var bv = snap.bv; var bn = snap.bn; var member = snap.member; var toWorld = snap.toWorld;
            // kume yonleri (kafa): sabit tohumla 7 yon, ucgen merkezi en yakin yone atanir
            Vector3[] dirs = null; Vector3 cLocal = Vector3.zero;
            if (cluster >= 0)
            {
                var st = Random.state; Random.InitState(1234);
                dirs = new Vector3[7]; for (int k = 0; k < 7; k++) dirs[k] = Random.onUnitSphere;
                Random.state = st;
                cLocal = toWorld.inverse.MultiplyPoint3x4(center.Value);
            }

            var map = new Dictionary<int, int>();
            var verts = new List<Vector3>(); var norms = new List<Vector3>(); var uvs = new List<Vector2>(); var tris = new List<int>();
            var t = d.tris;
            for (int i = 0; i < t.Length; i += 3)
            {
                int a = t[i], b = t[i + 1], c = t[i + 2];
                if (!member[a] || !member[b] || !member[c]) continue;
                if (cluster >= 0)
                {
                    Vector3 mid = (bv[a] + bv[b] + bv[c]) / 3f - cLocal;
                    int best = 0; float bd = -2f;
                    for (int k = 0; k < 7; k++) { float dt = Vector3.Dot(mid.normalized, dirs[k]); if (dt > bd) { bd = dt; best = k; } }
                    if (best != cluster) continue;
                }
                tris.Add(Map(a)); tris.Add(Map(b)); tris.Add(Map(c));
            }
            int Map(int v)
            {
                if (map.TryGetValue(v, out int r)) return r;
                r = verts.Count; map[v] = r;
                verts.Add(toWorld.MultiplyPoint3x4(bv[v]));
                norms.Add(toWorld.MultiplyVector(bn[v]));
                uvs.Add(d.uv != null && d.uv.Length > v ? d.uv[v] : Vector2.zero);
                return r;
            }
            if (tris.Count < 3) return null;

            var bounds = new Bounds(verts[0], Vector3.zero);
            foreach (var v in verts) bounds.Encapsulate(v);
            Vector3 pivot = bounds.center;
            for (int i = 0; i < verts.Count; i++) verts[i] -= pivot;

            var mesh = new Mesh { name = $"{root.name}_gib" };
            if (verts.Count > 65000) mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            mesh.SetVertices(verts); mesh.SetNormals(norms); mesh.SetUVs(0, uvs); mesh.SetTriangles(tris, 0);
            mesh.RecalculateBounds();

            var go = new GameObject(mesh.name);
            go.transform.position = pivot;
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterial = CullOff(smr.sharedMaterial);   // ic yuzu de gorunsun (acik kesik)
            var col = go.AddComponent<BoxCollider>();
            col.size = Vector3.Max(mesh.bounds.size, Vector3.one * 0.06f);
            var rb = go.AddComponent<Rigidbody>();
            rb.mass = cluster >= 0 ? 0.4f : 3f;
            rb.linearDamping = 0.2f; rb.angularDamping = 0.4f;
            rb.interpolation = RigidbodyInterpolation.Interpolate;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
            rb.linearVelocity = velocity;
            rb.angularVelocity = Random.insideUnitSphere * (cluster >= 0 ? 18f : 8f);
            // kopuk ucta et kapagi (parca tarafi)
            if (cut > 0f && fleshMaterial != null)
            {
                Vector3 back = root.parent != null ? root.parent.position - root.position : -root.up;
                var capGo = MakeCap(cut, root.position, back);
                capGo.transform.SetParent(go.transform, true);
            }
            go.AddComponent<GibLife>().Init(pieceLife, mesh);
            Track(Pieces, go, MaxPieces);
            return go;
        }

        static Material CullOff(Material src)
        {
            if (src == null) return null;
            if (cullOffCache != null && cullOffSource == src) return cullOffCache;
            cullOffSource = src;
            cullOffCache = new Material(src) { name = src.name + "_Gib" };
            if (cullOffCache.HasProperty("_Cull")) cullOffCache.SetFloat("_Cull", 0f);
            cullOffCache.doubleSidedGI = true;
            return cullOffCache;
        }

        /// <summary>Kesik halkanin yaricapi: uyelik siniri olan ucgenlerin eksene ortalama uzakligi.</summary>
        static float CutRadius(Snapshot s, Transform root)
        {
            const float fallback = 0.055f;
            if (s == null || root.parent == null) return fallback;
            var inv = s.toWorld.inverse;
            Vector3 c = inv.MultiplyPoint3x4(root.position), axis = (c - inv.MultiplyPoint3x4(root.parent.position)).normalized;
            float sum = 0f; int n = 0; var t = s.d.tris;
            for (int i = 0; i < t.Length; i += 3)
            {
                bool a = s.member[t[i]], b = s.member[t[i + 1]], e = s.member[t[i + 2]];
                if (a == b && b == e) continue;
                Vector3 m = (s.bv[t[i]] + s.bv[t[i + 1]] + s.bv[t[i + 2]]) / 3f - c;
                sum += Vector3.ProjectOnPlane(m, axis).magnitude; n++;
            }
            return n == 0 ? fallback : Mathf.Clamp(sum / n, 0.035f, 0.12f);
        }

        static Mesh tornMesh;
        /// <summary>Yirtik et yuzeyi: kenari duzensiz, ortasi hafif cukur, z+ disari bakan kapali disk (yaricap 1).</summary>
        static Mesh TornMesh()
        {
            if (tornMesh != null) return tornMesh;
            const int seg = 18; float[] ring = { 0.35f, 0.7f, 1f, 0.8f }, up = { 0.05f, 0.24f, 0.02f, -0.5f };
            var v = new List<Vector3> { new Vector3(0f, 0f, 0.22f) }; var t = new List<int>();   // ortada kemik ucu cikintisi
            for (int k = 0; k < ring.Length; k++)
                for (int i = 0; i < seg; i++)
                {
                    float a = i * Mathf.PI * 2f / seg, n = Mathf.PerlinNoise(k * 3.7f + Mathf.Cos(a) * 2.3f + 9f, Mathf.Sin(a) * 2.3f + 5f) - 0.5f;
                    float rr = ring[k] * (1f + n * 0.35f);
                    v.Add(new Vector3(Mathf.Cos(a) * rr, Mathf.Sin(a) * rr, up[k] + n * (k < 3 ? 0.5f : 0f)));
                }
            for (int i = 0; i < seg; i++)
            {
                int j = (i + 1) % seg;
                t.Add(0); t.Add(1 + i); t.Add(1 + j);
                for (int k = 0; k + 1 < ring.Length; k++)
                {
                    int a = 1 + k * seg + i, b = 1 + k * seg + j, c = a + seg, d = b + seg;
                    t.Add(a); t.Add(c); t.Add(d); t.Add(a); t.Add(d); t.Add(b);
                }
            }
            tornMesh = new Mesh { name = "GoreTorn", hideFlags = HideFlags.DontSave };
            tornMesh.SetVertices(v); tornMesh.SetTriangles(t, 0); tornMesh.RecalculateNormals(); tornMesh.RecalculateBounds();
            return tornMesh;
        }

        GameObject MakeCap(float radius, Vector3 at, Vector3 outward)
        {
            var g = new GameObject("GoreCap");
            g.AddComponent<MeshFilter>().sharedMesh = TornMesh();
            var r = g.AddComponent<MeshRenderer>();
            r.sharedMaterial = fleshMaterial;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            g.transform.localScale = Vector3.one * radius;
            g.transform.SetPositionAndRotation(at, Quaternion.LookRotation(outward.sqrMagnitude > 1e-6f ? outward : Vector3.up) * Quaternion.Euler(0f, 0f, Random.Range(0f, 360f)));
            return g;
        }

        /// <summary>Govdedeki kopuk eklem: et kapagi + eklemden fiskiran kan (nabiz gibi, giderek azalir).</summary>
        void Stump(Transform root, float time, float cut)
        {
            var parent = root.parent;
            if (parent == null) return;
            if (fleshMaterial != null)
            {
                var cap = MakeCap(cut, root.position, root.position - parent.position);
                stumps.Add(cap);
                cap.transform.SetParent(parent, true);
            }
            if (bloodMaterial == null) return;
            var go = new GameObject("BloodSpurt");
            stumps.Add(go);
            go.transform.SetParent(parent, false);
            go.transform.position = root.position;
            Vector3 outDir = root.position - parent.position;
            go.transform.rotation = Quaternion.LookRotation(outDir.sqrMagnitude > 1e-6f ? outDir : Vector3.up);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.duration = time; main.loop = false; main.playOnAwake = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.5f, 0.9f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(1.2f, 3.2f);
            main.startSize = new ParticleSystem.MinMaxCurve(0.025f, 0.07f);
            main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.42f, 0.02f, 0.02f, 1f), new Color(0.2f, 0.0f, 0.0f, 1f));
            main.gravityModifier = 1.4f;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.maxParticles = 600;
            var em = ps.emission;
            // nabiz: saniyede ~2 atim, sure boyunca azalir
            var curve = new AnimationCurve();
            for (float t = 0f; t <= 1.001f; t += 0.025f)
            {
                float beat = Mathf.Pow(Mathf.Abs(Mathf.Sin(t * time * Mathf.PI * 2f)), 3f);
                curve.AddKey(t, beat * (1f - t) * (1f - t));
            }
            em.rateOverTime = new ParticleSystem.MinMaxCurve(260f, curve);
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 14f; sh.radius = 0.02f;
            var col = ps.collision;
            col.enabled = true; col.type = ParticleSystemCollisionType.World; col.bounce = 0.05f; col.dampen = 0.9f;
            col.lifetimeLoss = 0.6f; col.quality = ParticleSystemCollisionQuality.Low;
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = bloodMaterial;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            ps.Play();
            // fiskiran kan yere damlar: eklemin altinda kucuk gol
            StartCoroutine(StumpPool(root.position, time));
        }

        System.Collections.IEnumerator StumpPool(Vector3 at, float time)
        {
            yield return new WaitForSeconds(0.5f);
            SpawnPool(at, Random.Range(0.5f, 0.8f), time + 1f);
        }

        /// <summary>Kopan parcadan damlayan kan izi.</summary>
        void Trail(Transform piece, float time)
        {
            if (bloodMaterial == null) return;
            var go = new GameObject("BloodTrail");
            go.transform.SetParent(piece, false);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.duration = time; main.loop = false; main.playOnAwake = false;
            main.startLifetime = 0.6f; main.startSpeed = 0.3f;
            main.startSize = new ParticleSystem.MinMaxCurve(0.02f, 0.05f);
            main.startColor = new Color(0.32f, 0.01f, 0.01f, 1f);
            main.gravityModifier = 1.2f; main.simulationSpace = ParticleSystemSimulationSpace.World;
            var em = ps.emission; em.rateOverTime = 40f;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Sphere; sh.radius = 0.05f;
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = bloodMaterial; r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            ps.Play();
        }

        /// <summary>Tek seferlik kan patlamasi (isabet yonunde koni).</summary>
        void Burst(Vector3 at, Vector3 dir, int count, float speed)
        {
            if (bloodMaterial == null) return;
            var go = new GameObject("BloodBurst");
            go.transform.SetPositionAndRotation(at, Quaternion.LookRotation(dir.sqrMagnitude > 1e-4f ? dir : Vector3.up));
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.duration = 0.1f; main.loop = false; main.playOnAwake = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.4f, 1.1f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(speed * 0.3f, speed);
            main.startSize = new ParticleSystem.MinMaxCurve(0.03f, 0.13f);
            main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.45f, 0.02f, 0.02f, 1f), new Color(0.18f, 0f, 0f, 1f));
            main.gravityModifier = 1.3f; main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.maxParticles = count;
            var em = ps.emission; em.enabled = false;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 40f; sh.radius = 0.05f;
            var col = ps.collision;
            col.enabled = true; col.type = ParticleSystemCollisionType.World; col.bounce = 0.05f; col.dampen = 0.9f;
            col.lifetimeLoss = 0.7f; col.quality = ParticleSystemCollisionQuality.Low;
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = bloodMaterial; r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            ps.Emit(count);
            Destroy(go, 2f);
        }

        // ------------------------------------------------------------ kan golu / sicrama izi
        /// <summary>Noktanin altindaki zemine buyuyen kan golu.</summary>
        public void SpawnPool(Vector3 at, float size, float grow)
        {
            if (decalMaterial == null) return;
            if (!SurfaceRay(at + Vector3.up * 0.5f, Vector3.down, 3.5f, out var h)) return;
            if (h.normal.y < 0.6f) return;   // golu yalniz yatay zemin tasir
            var q = Splat(h.point + h.normal * (0.004f + Random.value * 0.004f), h.normal, size);
            q.AddComponent<PoolGrow>().Init(size, grow);
            Stick(q, h.collider);
        }

        static readonly RaycastHit[] RayBuf = new RaycastHit[16];

        /// <summary>
        /// Kan izi tasiyabilecek ilk yuzey: sabit ve gorunur olmali. Zombi/asker, kopuk parca, ragdoll,
        /// dusen silah (Rigidbody'li her sey) ve gorunmez carpisma kutulari atlanir; yoksa leke, o sey
        /// gidince havada kalir.
        /// </summary>
        static bool SurfaceRay(Vector3 from, Vector3 dir, float dist, out RaycastHit hit)
        {
            int n = Physics.RaycastNonAlloc(from, dir, RayBuf, dist, ~0, QueryTriggerInteraction.Ignore);
            System.Array.Sort(RayBuf, 0, n, HitCmp);
            for (int i = 0; i < n; i++)
            {
                var c = RayBuf[i].collider;
                if (c == null || c.attachedRigidbody != null) continue;
                var hh = c.GetComponentInParent<Health>();
                if (hh != null && hh.team != Team.Structure) continue;
                if (c.GetComponentInParent<UnityEngine.AI.NavMeshAgent>() != null) continue;
                var r = c.GetComponent<Renderer>();
                if (r == null) r = c.GetComponentInParent<Renderer>();
                if (r == null || !r.enabled) continue;   // gorunmez carpisma (tetik disi yardimci kutular)
                hit = RayBuf[i];
                return true;
            }
            hit = default;
            return false;
        }

        static readonly System.Comparison<RaycastHit> HitCmpFn = (a, b) => a.distance.CompareTo(b.distance);
        static readonly System.Collections.Generic.IComparer<RaycastHit> HitCmp = Comparer<RaycastHit>.Create(HitCmpFn);

        /// <summary>Leke, tasiyan yuzeyle birlikte kaybolur (kirilan kapi, yikilan yapi).</summary>
        static void Stick(GameObject decal, Collider surface)
        {
            if (decal != null && surface != null) decal.AddComponent<DecalAnchor>().anchor = surface;
        }

        GameObject SpawnSplat(Vector3 at, Vector3 normal, float size) => Splat(at, normal, size);

        GameObject Splat(Vector3 at, Vector3 normal, float size)
        {
            var q = GameObject.CreatePrimitive(PrimitiveType.Quad);
            Destroy(q.GetComponent<Collider>());
            q.name = "BloodPool";
            q.transform.SetPositionAndRotation(at, Quaternion.LookRotation(-normal) * Quaternion.Euler(0f, 0f, Random.Range(0f, 360f)));
            q.transform.localScale = Vector3.one * size;
            var r = q.GetComponent<MeshRenderer>();
            r.sharedMaterial = decalMaterial;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            Track(Pools, q, MaxPools);
            return q;
        }

        static void Track(Queue<GameObject> q, GameObject go, int max)
        {
            q.Enqueue(go);
            while (q.Count > max) { var old = q.Dequeue(); if (old != null) Destroy(old); }
        }

        void OnDestroy()
        {
            if (health != null) { health.Damaged -= OnDamaged; health.Died -= OnDied; }
        }
    }

    /// <summary>Kopan parca: omru bitince kuculup kaybolur, mesh'i serbest birakir.</summary>
    public class GibLife : MonoBehaviour
    {
        float life, t; Mesh mesh; Vector3 scale;
        public void Init(float seconds, Mesh m) { life = seconds; mesh = m; scale = transform.localScale; }
        void Update()
        {
            t += Time.deltaTime;
            if (t > life - 1f) transform.localScale = scale * Mathf.Clamp01(life - t);
            if (t >= life) Destroy(gameObject);
        }
        void OnDestroy() { if (mesh != null) Destroy(mesh); }
    }

    /// <summary>Kan izi, uzerinde durdugu yuzey yok olur ya da kapanirsa silinir (havada asili kalmaz).</summary>
    public class DecalAnchor : MonoBehaviour
    {
        public Collider anchor;
        float next;
        void Update()
        {
            if (Time.time < next) return;
            next = Time.time + 0.5f;
            if (anchor == null || !anchor.enabled || !anchor.gameObject.activeInHierarchy) Destroy(gameObject);
        }
    }

    /// <summary>Kan golu: hizla yayilip yavaslar; uzun sure sonra soner.</summary>
    public class PoolGrow : MonoBehaviour
    {
        float target, dur, t;
        public void Init(float size, float seconds)
        {
            target = size; dur = Mathf.Max(0.1f, seconds);
            transform.localScale = Vector3.one * size * 0.15f;
            Destroy(gameObject, 60f);   // eski goller kaybolur (ayrica ZombieGore en fazla 50 tutar)
        }
        void Update()
        {
            t += Time.deltaTime;
            float k = 1f - Mathf.Pow(1f - Mathf.Clamp01(t / dur), 3f);
            transform.localScale = Vector3.one * Mathf.Lerp(target * 0.15f, target, k);
            if (t >= dur) enabled = false;   // buyume bitti
        }
    }
}
