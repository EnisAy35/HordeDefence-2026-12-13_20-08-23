using System.Collections.Generic;
using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Suru saldirisinda bina yuzunden gelen zombi: kaldirimdan binaya kosar, dort ayak tirmanir, yuz boyunca celik duvara ilerler,
    /// duvarin ustune atlar ve oradaki askerlere saldirir. Sonrasi ZombieAI'nin isi (duvarda asker kalmayinca merdivenden usse iner).
    /// Cesitler: kaldirimdan tirmanan (Begin), bina yuzunde dogan (BeginOnWall), sokaktan dogrudan celik duvara tirmanan (BeginSteel).
    /// Celik duvarda asker yoksa ya da kalmadiysa arkadan usse atlar (DropIn).
    /// Duvardayken NavMeshAgent, ZombieAI ve ZombieGait durur; yolu WallRoutes verir. Vurulursa ragdoll oldugu yerden asagi duser.
    /// </summary>
    public class WallCrawler : MonoBehaviour
    {
        enum Phase { Run, Mount, Crawl, Leap }
        static readonly List<WallCrawler> active = new List<WallCrawler>();
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)] static void ResetStatics() => active.Clear();
        public static int Count => active.Count;
        /// <summary>Su anda celik duvara kosan ya da tirmananlar.</summary>
        public static int Scaling { get { int n = 0; foreach (var o in active) if (o.steel) n++; return n; } }

        const float MountTime = 0.5f, LeapTime = 0.8f, DropHigh = 2.8f;   // DropHigh: arkadaki korkulugun ustunden gecer
        bool steel, toDeck; float leapTime, leapHigh, topY;
        WallRoutes routes; int side, lane, tries; Phase phase; float t, z, y, vz, slope, speed, bump, now, stuck; Vector3 foot, from, to; Quaternion fromRot, toRot;
        NavMeshAgent agent; Animator animator; Health health; ZombieAI ai; ZombieGait gait; Transform head;
        Vector3 Normal => steel ? Vector3.back : Vector3.right * -side;

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>(); animator = GetComponentInChildren<Animator>(); health = GetComponent<Health>(); ai = GetComponent<ZombieAI>(); gait = GetComponent<ZombieGait>();
            if (animator != null && animator.isHuman) head = animator.GetBoneTransform(HumanBodyBones.Head);
            health.Died += OnDied;
        }
        void OnDestroy() { if (health != null) health.Died -= OnDied; }
        void OnDisable() => active.Remove(this);
        void OnDied(GameObject _) { if (enabled) End(); }

        /// <summary>Zombiyi bina yoluna sokar; uygun ayak noktasi yoksa false (sokaktan kosar).</summary>
        public static bool Begin(ZombieAI z, WallRoutes routes, int side, float footZ, float speed)
        {
            if (routes == null || routes.nz == 0) return false;
            int lane = Random.Range(0, routes.lanes.Length);
            if (!routes.Foot(side, lane, footZ, out float at)) return false;
            if (!NavMesh.SamplePosition(new Vector3(side * (routes.wallX - 0.9f), 0.2f, at), out var hit, 1f, NavMesh.AllAreas)) return false;
            var c = Take(z, routes, speed); c.side = side; c.lane = lane; c.foot = hit.position; c.z = at; c.y = 0.75f;
            c.phase = Phase.Run; c.agent.SetDestination(c.foot);
            return true;
        }

        static WallCrawler Take(ZombieAI z, WallRoutes routes, float speed)
        {
            if (!z.TryGetComponent<WallCrawler>(out var c)) c = z.gameObject.AddComponent<WallCrawler>();
            c.routes = routes; c.speed = c.now = speed; c.t = c.slope = c.stuck = 0f; c.tries = 0; c.steel = false;
            c.enabled = true; if (!active.Contains(c)) active.Add(c);
            z.Driven = true; return c;
        }

        /// <summary>Dogrudan bina yuzunde baslar (sokagin uzak ucu). Yer kapaliysa false.</summary>
        public static bool BeginOnWall(ZombieAI z, WallRoutes routes, int side, float atZ, float atY, float speed)
        {
            if (routes == null || routes.nz == 0) return false;
            int lane = Random.Range(0, routes.lanes.Length);
            if (!routes.Open(side, lane, atZ, atY)) return false;
            foreach (var o in active) if (o.side == side && !o.steel && o.phase == Phase.Crawl && Mathf.Abs(o.z - atZ) < 1.4f && Mathf.Abs(o.y - atY) < 0.9f) return false;
            var c = Take(z, routes, speed); c.side = side; c.lane = lane; c.z = atZ; c.y = atY; c.bump = routes.Bump(side, atZ, atY); c.phase = Phase.Crawl;
            c.agent.enabled = false; c.gait.OnWall(true); c.health.aimUp = c.Normal; c.transform.SetPositionAndRotation(c.OnWall(atZ, atY, c.bump), c.WallRot());
            return true;
        }

        /// <summary>Kapiya degil, celik duvarin on yuzune kosar ve ustune tirmanir.</summary>
        public static bool BeginSteel(ZombieAI z, WallRoutes routes, float x, float speed)
        {
            if (routes == null || routes.sx == 0) return false;
            if (!NavMesh.SamplePosition(new Vector3(x, 0.1f, -1.5f), out var hit, 1f, NavMesh.AllAreas) || hit.position.y > 0.6f) return false;
            var c = Take(z, routes, speed); c.steel = true; c.side = x < 0f ? -1 : 1; c.z = hit.position.x; c.y = 0.75f; c.foot = hit.position; c.topY = routes.SteelTop(c.z);
            c.phase = Phase.Run; c.agent.SetDestination(c.foot);
            return true;
        }

        /// <summary>Celik duvarin iki katinda yasayan asker var mi.</summary>
        public static bool Manned()
        {
            foreach (var s in Health.Soldiers) if (Health.Alive(s)) { var p = s.transform.position; if (p.y > 1.4f && p.y < 5.6f && Mathf.Abs(p.z) < 3f) return true; }
            return false;
        }

        /// <summary>Duvarin ustunden usse atlar; yolu acik bir yer bulamazsa false (merdivenden iner).</summary>
        public static bool DropIn(ZombieAI z)
        {
            Vector3 from = z.transform.position;
            for (int i = 0; i < 24; i++)
            {
                float x = Mathf.Clamp(from.x + Random.Range(-3f, 3f) * (0.3f + i * 0.12f), -12.8f, 12.8f);
                if (!NavMesh.SamplePosition(new Vector3(x, 0.1f, Random.Range(4.2f, 7f)), out var h, 0.8f, NavMesh.AllAreas) || h.position.y > 0.5f) continue;
                bool clear = true; Vector3 prev = from + Vector3.up;
                for (int k = 1; k <= 7 && clear; k++) { var p = Arc(from, h.position, DropHigh, k / 8f) + Vector3.up; clear = Health.LineOfSight(prev, p, z.transform, null) && Health.LineOfSight(prev - Vector3.up * 0.7f, p - Vector3.up * 0.7f, z.transform, null); prev = p; }
                if (!clear) continue;
                var c = Take(z, null, 3f); z.OnRampart = false; c.agent.enabled = false; c.Leap(h.position, 1.35f, DropHigh, false);
                return true;
            }
            return false;
        }

        static Vector3 Arc(Vector3 a, Vector3 b, float high, float t) { var p = Vector3.Lerp(a, b, t); p.y += 4f * high * t * (1f - t); return p; }

        /// <summary>Yarida keser (patlama savurdu).</summary>
        public void Cancel() => End();
        void End() { active.Remove(this); health.aimUp = Vector3.up; ai.Driven = false; enabled = false; }

        // celik duvarda z = x yeri, b = yuzun -z'si
        Vector3 OnWall(float atZ, float atY, float b) => steel ? new Vector3(atZ, atY, -b) : new Vector3(side * (routes.wallX - b), atY, atZ);

        /// <summary>Duvardaki durus: karin yuzde, bas gidis yonunde.</summary>
        Quaternion WallRot() => steel ? Quaternion.LookRotation(Vector3.up, Vector3.back) : Quaternion.LookRotation(new Vector3(0f, slope, 1f).normalized, Normal);

        void Update()
        {
            float dt = Time.deltaTime; if (dt <= 0f || health.IsDead) return;
            switch (phase)
            {
                case Phase.Run: Run(dt); break;
                case Phase.Mount:
                    t += dt / MountTime; { float k = Mathf.SmoothStep(0f, 1f, t); transform.SetPositionAndRotation(Vector3.Lerp(from, to, k), Quaternion.Slerp(fromRot, toRot, k)); }
                    if (t >= 1f) phase = Phase.Crawl; break;
                case Phase.Crawl: if (steel) CrawlSteel(dt); else Crawl(dt); break;
                case Phase.Leap: Leap(dt); break;
            }
        }

        void Run(float dt)
        {
            if (!agent.isOnNavMesh) { End(); return; }
            agent.isStopped = false; gait.Drive(agent.velocity.magnitude, dt);
            Vector3 d = foot - transform.position; d.y = 0f; stuck = agent.velocity.sqrMagnitude < 0.2f ? stuck + dt : Mathf.Max(0f, stuck - dt);
            if (steel && stuck > 2f && tries < 4)
            {   // kalabalik yolu kesti: duvarin baska yerinden dener
                tries++; stuck = 0f; float x = side * Random.Range(4.2f, 12.5f);
                if (NavMesh.SamplePosition(new Vector3(x, 0.1f, -1.5f), out var hit, 1f, NavMesh.AllAreas) && hit.position.y < 0.6f) { foot = hit.position; z = foot.x; topY = routes.SteelTop(z); agent.SetDestination(foot); }
                return;
            }
            if (stuck > 6f) { End(); return; }   // kalabalikta sikisti: sokaktan saldirir
            if (d.magnitude > 0.7f) return;
            // yuze ilk tutunma
            agent.enabled = false; gait.OnWall(true); bump = steel ? routes.SteelNear(z, y) : routes.Bump(side, z, y); slope = 1f;
            from = transform.position; fromRot = transform.rotation; to = OnWall(z, y, bump); toRot = WallRot(); t = 0f; phase = Phase.Mount; health.aimUp = Normal;
        }

        void Crawl(float dt)
        {
            // ondekine binmesin
            float want = speed;
            foreach (var o in active)
            {
                if (o == this || o.steel || o.side != side || o.phase != Phase.Crawl) continue;
                float dz = o.z - z; if (dz > 0f && dz < 1.5f && Mathf.Abs(o.y - y) < 0.75f) want = Mathf.Min(want, o.now * Mathf.Clamp01((dz - 0.7f) / 0.8f));
            }
            now = Mathf.MoveTowards(now, want, 5f * dt);
            slope = Mathf.Lerp(slope, routes.Slope(side, lane, z, y), 1f - Mathf.Exp(-5f * dt));
            float inv = 1f / Mathf.Sqrt(1f + slope * slope); z += now * inv * dt; y = Mathf.Max(0.5f, y + now * inv * slope * dt);
            // govde pencere pervazlarinin ustunden akar: ondeki ve arkadaki cikintinin buyugu, yumusatilmis
            float b = Mathf.Max(routes.Bump(side, z, y), routes.Bump(side, z + 0.4f * inv, y + 0.4f * inv * slope), routes.Bump(side, z - 0.3f * inv, y - 0.3f * inv * slope));
            bump = Mathf.Lerp(bump, Mathf.Min(b, routes.maxBump), 1f - Mathf.Exp(-9f * dt));
            transform.SetPositionAndRotation(OnWall(z, y, bump), Quaternion.Slerp(transform.rotation, WallRot(), 1f - Mathf.Exp(-9f * dt)));
            gait.Drive(now, dt);
            if (z >= routes.ZEnd - 0.05f) StartLeap();
        }

        void CrawlSteel(float dt)
        {
            float want = speed * 0.8f;
            foreach (var o in active) if (o != this && o.steel && o.phase == Phase.Crawl && Mathf.Abs(o.z - z) < 0.6f && o.y > y && o.y - y < 1.6f) want = Mathf.Min(want, o.now * 0.7f);
            now = Mathf.MoveTowards(now, want, 5f * dt); y += now * dt;
            float b = routes.SteelNear(z, y); if (b > 0f) bump = Mathf.Lerp(bump, b, 1f - Mathf.Exp(-9f * dt));
            transform.SetPositionAndRotation(OnWall(z, y, bump), Quaternion.Slerp(transform.rotation, WallRot(), 1f - Mathf.Exp(-9f * dt)));
            gait.Drive(now, dt);
            if (y < topY - 0.35f) return;
            for (int i = 0; i < 12; i++)
                if (NavMesh.SamplePosition(new Vector3(z + Random.Range(-0.2f, 0.2f) * i, 4.5f, Random.Range(0.3f, 0.9f)), out var h, 0.6f, NavMesh.AllAreas) && h.position.y > 4f && h.position.y < 5f) { Leap(h.position, 0.6f, 0.7f, true); return; }
            Leap(new Vector3(side * 6f, 4.65f, 0.4f), 0.7f, 0.8f, true);
        }

        void Leap(Vector3 at, float time, float high, bool deck)
        {
            from = transform.position; fromRot = transform.rotation; to = at; t = 0f; leapTime = time; leapHigh = high; toDeck = deck; phase = Phase.Leap;
            var d = to - from; d.y = 0f; toRot = d.sqrMagnitude > 0.01f ? Quaternion.LookRotation(d.normalized, Vector3.up) : Quaternion.identity;
        }

        void StartLeap()
        {
            for (int i = 0; i < 12; i++)
            {
                var p = new Vector3(side * Random.Range(9.4f, 13.1f), 4.5f, Random.Range(0.15f, 0.95f));
                if (!NavMesh.SamplePosition(p, out var h, 0.6f, NavMesh.AllAreas) || h.position.y < 4f || h.position.y > 5f) continue;
                Leap(h.position, LeapTime, 0.75f, true); return;
            }
            Leap(new Vector3(side * 12f, 4.65f, 0.4f), LeapTime, 0.75f, true);
        }

        void Leap(float dt)
        {
            t = Mathf.Min(1f, t + dt / leapTime);
            transform.SetPositionAndRotation(Arc(from, to, leapHigh, t), Quaternion.Slerp(fromRot, toRot, Mathf.SmoothStep(0f, 1f, t * 1.15f)));
            health.aimUp = transform.up; gait.Drive(speed * 0.5f, dt); if (t > 0.45f) gait.OnWall(false);
            if (t < 1f) return;
            agent.enabled = true; agent.Warp(to); gait.enabled = true; gait.Stumble(); End(); ai.Alert();
            ai.OnRampart = toDeck; if (toDeck && !Manned()) DropIn(ai);   // duvar bos: durmadan iceri
        }

        void LateUpdate()
        {   // yuzde ilerlerken bas gidis yonune kalkar
            if (head != null && !health.IsDead && phase == Phase.Crawl && !steel) head.rotation = Quaternion.AngleAxis(-28f, transform.right) * head.rotation;
        }
    }
}
