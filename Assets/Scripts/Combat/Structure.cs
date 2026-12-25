using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Combat
{
    public enum StructureKind { Gate, Building, HQ }

    /// <summary>
    /// Hasar alabilen us yapisi: kapi, bina, ana us kamyonu (HQ). Health (takim Structure) ile can tasir.
    ///  - Kapi kirilinca NavMesh engeli kalkar (zombiler iceri girer), kanat iceri devrilir.
    ///  - Bina/HQ hasar aldikca duman, yikilinca kararir ve yanar. HQ yikilirsa oyun biter (WaveSpawner dinler).
    /// Zombiler yapinin collider'larina en yakin noktaya yurur (kapida kanat boyunca dagilirlar).
    /// </summary>
    [RequireComponent(typeof(Health))]
    public class Structure : MonoBehaviour
    {
        public static readonly List<Structure> All = new List<Structure>();
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { All.Clear(); Destroyed = null; }

        /// <summary>Bir yapi yikildi (HQ ise oyun biter).</summary>
        public static event System.Action<Structure> Destroyed;

        public StructureKind kind = StructureKind.Building;
        public string displayName = "Bina";
        [Tooltip("Kapi: zombilerin geldigi dis taraf (dunya yonu)")]
        public Vector3 outward = Vector3.back;
        [Tooltip("Kapi: kanat genisligi (zombiler boyunca dagilir)")]
        public float width = 6f;
        public NavMeshObstacle obstacle;
        [Tooltip("Kapi: 0 = yana kayar; > 0 = bu kadar yukari kalkar (iki kanat ust uste)")] public float liftHeight;
        public Transform lowerLeaf, upperLeaf;
        public Material smokeMaterial, fireMaterial;

        public Health Health { get; private set; }
        public bool Alive => Health != null && !Health.IsDead;
        Collider[] cols;
        ParticleSystem smoke, fire;

        /// <summary>Kapi acik mi (askerler disari cikabilir, zombiler iceri girebilir).</summary>
        public bool IsOpen => openAmount > 0.02f || wantOpen;
        /// <summary>Kapanma istendi ama gecitte biri var: bekliyor.</summary>
        public bool ClosingBlocked { get; private set; }
        bool wantOpen;
        float openAmount;   // 0 kapali, 1 tam acik
        Vector3 closedLocal;
        Bounds closedBounds;   // kapali kanat (dunya)

        /// <summary>Kapali ve ayakta kapi: zombilerin once kirmasi gereken engel (acik/kirik ise null).</summary>
        public static Structure Barrier
        {
            get
            {
                var g = LiveGate;
                return g != null && !g.IsOpen ? g : null;
            }
        }

        /// <summary>Kapiyi ac/kapat (kirik kapida etkisiz).</summary>
        public void SetOpen(bool open)
        {
            if (kind != StructureKind.Gate || !Alive) return;
            wantOpen = open;
        }
        public void ToggleOpen() => SetOpen(!wantOpen);

        /// <summary>Ayakta olan kapi (yoksa null).</summary>
        public static Structure LiveGate
        {
            get
            {
                foreach (var s in All) if (s.kind == StructureKind.Gate && s.Alive) return s;
                return null;
            }
        }

        void Awake()
        {
            Health = GetComponent<Health>();
            Health.team = Team.Structure;
            Health.Damaged += OnDamaged;
            Health.Died += OnDied;
            cols = GetComponentsInChildren<Collider>();
            outward.y = 0f; outward = outward.sqrMagnitude > 0.01f ? outward.normalized : Vector3.back;
            closedLocal = transform.localPosition;
            if (kind != StructureKind.Gate) return;
            if (cols.Length > 0) closedBounds = cols[0].bounds;
            if (obstacle != null) obstacle.carveOnlyStationary = false;   // NavMesh kanatla birlikte acilip kapansin
        }

        /// <summary>Kapi kanadi: yana, duvarin icine kayar. Kapanirken gecit bos olmali (kimse sikismasin).</summary>
        void Update()
        {
            if (kind != StructureKind.Gate || !Alive) return;
            float goal = wantOpen ? 1f : 0f;
            // tam acikken gecidin tamami, yari yolda yalniz kanadin hatti bos olmali; hatta biri varsa geri acilir
            ClosingBlocked = goal < openAmount && DoorwayOccupied(openAmount >= 0.999f ? 2.2f : LeafClearance);
            if (ClosingBlocked) goal = 1f;
            if (goal < openAmount)
            {
                if (obstacle != null && !obstacle.enabled) obstacle.enabled = true;   // kapanmaya basladi: gecit kapanir
            }
            if (Mathf.Approximately(goal, openAmount)) return;
            openAmount = Mathf.MoveTowards(openAmount, goal, Time.deltaTime / 2.2f);
            float e = openAmount * openAmount * (3f - 2f * openAmount);
            if (liftHeight > 0f) Lift(e);
            else
            {
                Vector3 right = Vector3.Cross(Vector3.up, outward);
                transform.localPosition = closedLocal;
                transform.position += right * (width + 0.1f) * e;
            }
            if (obstacle != null && openAmount >= 0.999f && obstacle.enabled) obstacle.enabled = false;   // kanat duvarin icinde
        }

        /// <summary>Dikey kapi: alt kanat once ust kanadin onune cikar, sonra ikisi birlikte kalkar. Kok yerinde kalir; collider kanatlari izler.</summary>
        void Lift(float e)
        {
            float lo = e * liftHeight, hi = liftHeight * 0.5f + Mathf.Max(0f, e - 0.5f) * liftHeight, foot = -liftHeight * 0.5f;
            if (lowerLeaf != null) { var p = lowerLeaf.localPosition; p.y = foot + lo; lowerLeaf.localPosition = p; }
            if (upperLeaf != null) { var p = upperLeaf.localPosition; p.y = foot + hi; upperLeaf.localPosition = p; }
            if (cols.Length > 0 && cols[0] is BoxCollider b)
            {
                float top = Mathf.Max(liftHeight, lo + liftHeight * 0.5f);
                if (e > 0.5f) top = hi + liftHeight * 0.5f;
                var s = b.size; s.y = top - lo; b.size = s; var c = b.center; c.y = foot + (top + lo) * 0.5f; b.center = c;
            }
        }

        /// <summary>Kanat hattinda duran birim: kanat yarisi (0,125) + NavMesh yaricapi (0,3). Kapaliyken onunde duranlar sayilmaz.</summary>
        const float LeafClearance = 0.42f;

        /// <summary>Isin kapi acikligindan (kapali kanadin yerinden) maxDist'ten once geciyor mu: acik kapiya tiklama.</summary>
        public bool DoorwayHit(Ray ray, float maxDist) => closedBounds.IntersectRay(ray, out float d) && d < maxDist;

        /// <summary>Gecitte (kanattan depth m icinde) asker ya da zombi var mi.</summary>
        bool DoorwayOccupied(float depth)
        {
            Vector3 c = transform.parent != null ? transform.parent.TransformPoint(closedLocal) : closedLocal;
            Vector3 right = Vector3.Cross(Vector3.up, outward);
            foreach (var list in new[] { Health.Soldiers, Health.Zombies })
                foreach (var h in list)
                {
                    if (!Health.Alive(h) || h.transform.position.y > closedBounds.center.y) continue;   // kapi ustundeki koprude duran sayilmaz
                    Vector3 d = h.transform.position - c; d.y = 0f;
                    if (Mathf.Abs(Vector3.Dot(d, right)) < width * 0.5f + 0.4f && Mathf.Abs(Vector3.Dot(d, outward)) < depth) return true;
                }
            return false;
        }

        void OnEnable() { if (!All.Contains(this)) All.Add(this); }
        void OnDisable() => All.Remove(this);

        /// <summary>p noktasi kapinin dis tarafinda mi (kapi yoksa false).</summary>
        public bool IsOutside(Vector3 p) => Vector3.Dot(p - transform.position, outward) > 0.3f;

        /// <summary>Yapinin p'ye en yakin yuzey noktasi.</summary>
        public Vector3 ClosestPoint(Vector3 p)
        {
            Vector3 best = transform.position; float bd = float.MaxValue;
            foreach (var c in cols)
            {
                if (c == null || !c.enabled) continue;
                Vector3 q = c.ClosestPoint(p);
                float d = (q - p).sqrMagnitude;
                if (d < bd) { bd = d; best = q; }
            }
            return best;
        }

        /// <summary>Yatay mesafe (yuzeye).</summary>
        public float Distance(Vector3 p)
        {
            Vector3 d = ClosestPoint(p) - p; d.y = 0f;
            return d.magnitude;
        }

        /// <summary>Saldiri noktasi: kapida kanat boyunca (spread -1..1), digerlerinde gelis yonundeki yuzeyin onu.</summary>
        public Vector3 AttackSpot(Vector3 from, float spread)
        {
            Vector3 p;
            if (kind == StructureKind.Gate)
            {
                Vector3 right = Vector3.Cross(Vector3.up, outward);
                p = transform.position + outward * 0.75f + right * (spread * (width * 0.5f - 0.5f));
            }
            else
            {
                Vector3 q = ClosestPoint(from);
                Vector3 away = from - q; away.y = 0f;
                p = q + (away.sqrMagnitude > 1e-4f ? away.normalized : Vector3.back) * 0.7f;
                p.y = from.y;
            }
            return NavMesh.SamplePosition(p, out var h, 2.5f, NavMesh.AllAreas) ? h.position : p;
        }

        void OnDamaged(float amount, GameObject src, Vector3 at)
        {
            if (kind != StructureKind.Gate && Health.Fraction < 0.5f && smoke == null) smoke = Fx("Smoke", smokeMaterial, false);
            if (kind == StructureKind.Gate && !IsOpen) StartCoroutine(Shake());
        }

        bool shaking;
        IEnumerator Shake()
        {
            if (shaking) yield break;
            shaking = true;
            Vector3 p0 = transform.localPosition;
            for (float t = 0f; t < 0.12f; t += Time.deltaTime)
            {
                transform.localPosition = p0 + (Vector3)(Random.insideUnitCircle * 0.02f);
                yield return null;
                if (Health.IsDead) break;
            }
            transform.localPosition = p0;   // devrilme bu konumdan baslar
            shaking = false;
        }

        void OnDied(GameObject src)
        {
            if (kind == StructureKind.Gate)
            {
                StopAllCoroutines(); shaking = false;
                if (obstacle != null) obstacle.enabled = false;   // NavMesh acilir: zombiler iceri
                foreach (var c in cols) if (c != null) c.enabled = false;
                StartCoroutine(FallGate());
            }
            else
            {
                foreach (var r in GetComponentsInChildren<Renderer>())
                {
                    if (r is ParticleSystemRenderer) continue;
                    var ms = r.materials;
                    foreach (var m in ms)
                    {
                        if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", m.GetColor("_BaseColor") * 0.18f);
                        else if (m.HasProperty("_Color")) m.color *= 0.18f;
                    }
                    r.materials = ms;
                }
                if (smoke == null) smoke = Fx("Smoke", smokeMaterial, false);
                fire = Fx("Fire", fireMaterial, true);
            }
            Destroyed?.Invoke(this);
        }

        /// <summary>Kapi kanadi alt kenari etrafinda iceri devrilir.</summary>
        IEnumerator FallGate()
        {
            // collider burada kapali: bounds'u bos doner, alt kenar kapali kanattan okunur
            Vector3 pivot = new Vector3(transform.position.x, closedBounds.min.y, transform.position.z) - outward * 0.12f;
            Vector3 axis = Vector3.Cross(Vector3.up, -outward);   // ust kenar iceri (-outward) gider
            float ang = 0f, vel = 0f;
            while (ang < 86f)
            {
                vel += 260f * Time.deltaTime;
                float step = Mathf.Min(vel * Time.deltaTime, 86f - ang);
                transform.RotateAround(pivot, axis, step);
                ang += step;
                yield return null;
            }
        }

        ParticleSystem Fx(string name, Material mat, bool additive)
        {
            var go = new GameObject(name);
            var b = new Bounds(transform.position, Vector3.zero);
            foreach (var c in cols) if (c != null) b.Encapsulate(c.bounds);
            go.transform.SetParent(transform, true);
            go.transform.position = new Vector3(b.center.x, b.max.y, b.center.z);
            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            main.loop = true; main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.startLifetime = additive ? 0.9f : 4f;
            main.startSpeed = additive ? 1.6f : 1.2f;
            main.startSize = additive ? new ParticleSystem.MinMaxCurve(0.8f, 1.6f) : new ParticleSystem.MinMaxCurve(1.5f, 3f);
            main.startColor = additive ? new Color(1f, 0.55f, 0.2f, 0.9f) : new Color(0.12f, 0.12f, 0.12f, 0.55f);
            main.maxParticles = 200;
            var em = ps.emission; em.rateOverTime = additive ? 24f : 9f;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Box;
            sh.scale = new Vector3(Mathf.Max(1f, b.size.x * 0.6f), 0.2f, Mathf.Max(1f, b.size.z * 0.6f));
            sh.rotation = new Vector3(-90f, 0f, 0f);
            var col = ps.colorOverLifetime; col.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) },
                      new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(1f, 0.15f), new GradientAlphaKey(0f, 1f) });
            col.color = g;
            var sz = ps.sizeOverLifetime; sz.enabled = true; sz.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.Linear(0f, 0.6f, 1f, additive ? 0.2f : 1.6f));
            var r = go.GetComponent<ParticleSystemRenderer>();
            if (mat != null) r.sharedMaterial = mat;
            ps.Play();
            return ps;
        }
    }
}
