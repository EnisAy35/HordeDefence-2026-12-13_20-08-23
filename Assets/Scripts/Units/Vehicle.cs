using System.Collections;
using System.Collections.Generic;
using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Zirhli devriye araci. Yolu kendi NavMesh turunden (genis) alir ama araba gibi surer: yerinde donmez, arkadaki hedefe geri geri gider, donemeyecegi yerde geri manevra yapar,
    /// virajda yatar. Taret kendi hedefini bulur; hizliyken carptigi zombiyi ezer.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent), typeof(Health))]
    public class Vehicle : MonoBehaviour
    {
        public static readonly List<Vehicle> All = new List<Vehicle>();
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { All.Clear(); }

        [Header("Surus")]
        public float maxSpeed = 8f, reverseSpeed = 4.5f, accel = 4.5f, brake = 8f, turnRadius = 4.5f, wheelRadius = 0.42f;
        [Tooltip("Arkadaki hedef bundan yakinsa (yol, m) donmeden geri geri gider")] public float reverseRange = 22f;
        [Tooltip("Govde (yaylanir), tekerlekler: once iki on")] public Transform body;
        public Transform[] wheels;
        [Tooltip("Tum gorunen parcalar (zemine oturtulur)")] public Transform visual;
        public LineRenderer ring;
        [Header("Taret")]
        public Transform turret;
        public Transform gun, muzzle;
        public float range = 38f, damage = 24f, interval = 0.11f, turnSpeed = 85f, reloadTime = 5.5f;
        [Tooltip("Sandiktaki mermi: bitince nisanci seridi degistirir")] public int magazine = 100;
        public Vector2Int burst = new Vector2Int(6, 11);
        public Material tracerMaterial, flashMaterial, smokeMaterial, fireMaterial, wreckMaterial;

        public Health Health { get; private set; }
        public bool IsDead => Health == null || Health.IsDead;
        public float Speed => speed;
        public bool Busy { get; private set; }
        public bool Arrived => !Busy && !hasGoal;
        public Health Target { get; private set; }

        // nisanci (TurretGunner) bunlari okur
        public float Kick => kick; public Vector2 Lean => lean;
        public bool Firing => shots > 0 && fx > -0.12f;
        public float ReloadPhase => reload > 0f ? 1f - reload / reloadTime : 0f;
        public Vector3 LookDirection => Health.Alive(Target) ? Target.AimPoint - gun.position : Quaternion.Euler(0f, scan * 1.5f, 0f) * transform.forward;

        NavMeshAgent agent; Collider hull;
        float speed, yaw, steer, wheelTurn, stall, jam, backed, noBack, blockedFor, think, shotTimer, fx, ramTimer; int shots; bool hasGoal, fresh, reverse, swing, forced;
        Quaternion[] wheelRest; float roll; Vector2 lean, leanVel; Vector3 pendingGoal; bool hasPending;
        LineRenderer tracer; Transform flash; Vector3 gunHome; float kick, reload, scan, turretRate, seed; int ammo;
        static readonly Collider[] near = new Collider[32];

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>(); Health = GetComponent<Health>(); Health.team = Team.Soldier; hull = GetComponent<Collider>(); Health.hull = hull;
            agent.updateRotation = false; agent.speed = 0.01f; agent.acceleration = 0.01f; agent.autoBraking = false;
            wheelRest = System.Array.ConvertAll(wheels, w => w.localRotation); gunHome = gun.localPosition; ammo = magazine; seed = Random.value * 50f; Health.Died += Die; BuildFx(); SetSelected(false);
        }
        void OnEnable() => All.Add(this);
        void OnDisable() => All.Remove(this);

        public void SetSelected(bool on) { if (ring != null) ring.enabled = on; }
        public void ForceTarget(Health h) { Target = h; forced = h != null; }

        public void MoveTo(Vector3 p)
        {
            if (IsDead) return;
            if (Busy) { pendingGoal = p; hasPending = true; return; }
            var f = new NavMeshQueryFilter { agentTypeID = agent.agentTypeID, areaMask = agent.areaMask };
            if (!agent.isOnNavMesh || !NavMesh.SamplePosition(p, out var hit, 6f, f)) return;
            hasGoal = agent.SetDestination(hit.position); blockedFor = stall = jam = noBack = 0f; reverse = swing = false; fresh = true;
        }
        public void Stop() { hasGoal = false; hasPending = false; if (agent.isOnNavMesh) agent.ResetPath(); }

        /// <summary>Garajdan duz cikar, sonra yol bulmaya gecer.</summary>
        public void DriveOut(Vector3 exit, Vector3 rally) { agent.enabled = false; Busy = true; pendingGoal = rally; hasPending = true; StartCoroutine(Out(exit)); }
        IEnumerator Out(Vector3 exit)
        {
            for (float t = 0; t < 0.9f; t += Time.deltaTime) yield return null;   // kapi kalksin
            while (!IsDead)
            {
                Vector3 d = Flat(exit - transform.position); float left = Vector3.Dot(d, transform.forward); if (left < 0.05f) break;
                speed = Mathf.MoveTowards(speed, Mathf.Min(3f, 0.8f + left), accel * Time.deltaTime); transform.position += transform.forward * (speed * Time.deltaTime); yield return null;
            }
            if (IsDead) yield break;
            agent.enabled = true; Busy = false; if (!agent.isOnNavMesh) agent.Warp(exit);
            if (hasPending) { hasPending = false; MoveTo(pendingGoal); }
        }

        void Update()
        {
            float dt = Time.deltaTime; if (IsDead || dt <= 0f) return;
            float before = speed; if (!Busy) Drive(dt); else yaw = 0f;
            Body(dt, (speed - before) / dt); Gun(dt);
        }

        void Drive(float dt)
        {
            if (!agent.isOnNavMesh) return;
            float want = 0f, turn = 0f;
            if (hasGoal && !agent.pathPending)
            {
                float left = agent.remainingDistance; if (float.IsInfinity(left)) left = 20f;
                Vector3 to = Flat(agent.steeringTarget - transform.position); if (to.sqrMagnitude < 0.01f) to = transform.forward;
                float a = Vector3.SignedAngle(transform.forward, to, Vector3.up);
                float side = Mathf.Abs(a), dist = to.magnitude; noBack -= dt;
                // arkada: donmeden geri geri git. Cok uzakta ya da donus cemberinin icinde: geri giderken burnu cevir, sonra ileri
                if (fresh) { fresh = false; reverse = side > 100f && left < reverseRange; }
                else if (reverse && side < 60f && left > 3f) reverse = false;
                else if (!reverse && !swing && side > 125f && left < 9f) reverse = true;
                if (swing) { if (side < 25f || backed > 9f) { swing = false; noBack = 2.5f; } }
                else if (!reverse && noBack <= 0f && left > 2.5f && (side > 100f || side > 35f && dist < 2f * turnRadius * Mathf.Sin(side * Mathf.Deg2Rad))) { swing = true; backed = 0f; }
                if (reverse) a = Mathf.DeltaAngle(0f, a + 180f);
                turn = Mathf.Clamp(a * 0.06f, -1f, 1f);
                want = Mathf.Min(maxSpeed * Mathf.Lerp(1f, 0.28f, Mathf.InverseLerp(12f, 70f, Mathf.Abs(a))), Mathf.Sqrt(2f * 2.6f * Mathf.Max(0f, left - 0.3f)) + 0.25f);
                if (reverse) want = -Mathf.Min(want, reverseSpeed); else if (swing) want = -3f;
                // hedef donus cemberinin icinde kaldi: etrafinda donup durma
                stall = left < 2.5f && Mathf.Abs(speed) < 0.9f ? stall + dt : 0f;
                if (left < 0.7f || left < 2.5f && Mathf.Abs(a) > 45f || stall > 0.6f) { Stop(); want = 0f; }
                if (want != 0f && Ahead(want > 0f)) { want = 0f; if ((blockedFor += dt) > 5f) Stop(); } else blockedFor = 0f;
            }
            speed = Mathf.MoveTowards(speed, want, (Mathf.Abs(want) < Mathf.Abs(speed) || want * speed < 0f ? brake : accel) * dt);
            steer = Mathf.MoveTowards(steer, turn, 3.2f * dt);
            // ackermann yaklasimi: donme hizi hiza bagli; dar yerde manevra icin kucuk bir taban
            yaw = steer * Mathf.Rad2Deg * Mathf.Max(Mathf.Abs(speed), hasGoal && blockedFor <= 0f ? 0.8f : 0f) / turnRadius;
            transform.Rotate(0f, yaw * dt, 0f); Vector3 was = transform.position; agent.Move(transform.forward * (speed * dt)); agent.velocity = Vector3.zero;
            float moved = Flat(transform.position - was).magnitude; if (swing) backed += moved;
            // duvara dayandi: diger yone gec
            jam = Mathf.Abs(speed) > 0.5f && moved < 0.35f * Mathf.Abs(speed) * dt ? jam + dt : 0f;
            if (jam > 0.35f) { jam = 0f; speed = 0f; if (swing || reverse) { swing = reverse = false; noBack = 2.5f; } else if (noBack <= 0f) { swing = true; backed = 4f; } }
            Ram(dt);
        }

        /// <summary>Onunde asker ya da arac var mi. Bosta duran asker kenara cekilir, siperdeki kimildamaz.</summary>
        bool Ahead(bool fwd)
        {
            Vector3 dir = fwd ? transform.forward : -transform.forward; float reach = 1f + speed * speed / (2f * brake); bool blocked = false;
            int n = Physics.OverlapBoxNonAlloc(transform.position + Vector3.up + dir * (2.4f + reach / 2), new Vector3(1.15f, 0.8f, reach / 2), near, transform.rotation, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                if (near[i].GetComponentInParent<Vehicle>() is Vehicle v && v != this && !v.IsDead) blocked = true;
                var u = near[i].GetComponentInParent<UnitController>(); if (u == null || u.IsDead) continue;
                blocked = true;
                if (blockedFor > 0.6f && !u.InCover && !u.Stacked && u.Speed < 0.2f)
                {
                    Vector3 side = Vector3.Project(Flat(u.transform.position - transform.position), transform.right); side = side.sqrMagnitude < 0.01f ? transform.right : side.normalized;
                    if (NavMesh.SamplePosition(u.transform.position + side * 2f, out var h, 1.5f, NavMesh.AllAreas)) u.MoveTo(h.position, false);
                }
            }
            return blocked;
        }

        void Ram(float dt)
        {
            if ((ramTimer -= dt) > 0f || Mathf.Abs(speed) < 2.5f) return; ramTimer = 0.1f;
            Vector3 dir = speed > 0 ? transform.forward : -transform.forward;
            int n = Physics.OverlapBoxNonAlloc(transform.position + Vector3.up + dir * 2.3f, new Vector3(1f, 0.9f, 0.5f), near, transform.rotation, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var h = near[i].GetComponentInParent<Health>(); if (!Health.Alive(h) || h.team != Team.Zombie) continue;
                h.Damage(38f * Mathf.Abs(speed), gameObject, h.AimPoint); speed *= 0.86f; lean.x -= 1.5f;
                if (Health.Alive(h)) h.GetComponent<ZombieAI>()?.Shove(dir + transform.right * Random.Range(-0.6f, 0.6f));
            }
        }

        void Body(float dt, float acc)
        {
            roll += speed / wheelRadius * Mathf.Rad2Deg * dt; if (roll > 36000f || roll < -36000f) roll %= 360f;
            wheelTurn = Mathf.MoveTowards(wheelTurn, steer * (speed < -0.05f || reverse || swing ? -28f : 28f), 110f * dt);
            for (int i = 0; i < wheels.Length; i++) wheels[i].localRotation = Quaternion.Euler(0f, i < 2 ? wheelTurn : 0f, 0f) * Quaternion.Euler(roll, 0f, 0f) * wheelRest[i];
            // yay: gazda one kalkar, frende dalar, virajda disa yatar
            Vector2 goal = new Vector2(-acc * 0.42f, yaw * speed * 0.012f); goal = Vector2.ClampMagnitude(goal, 4f);
            leanVel += ((goal - lean) * 70f - leanVel * 9f) * dt; lean += leanVel * dt;
            body.localRotation = Quaternion.Euler(lean.x, 0f, lean.y);
            if (Physics.Raycast(transform.position + Vector3.up * 0.6f, Vector3.down, out var g, 1.5f, ~0, QueryTriggerInteraction.Ignore) && !g.collider.transform.IsChildOf(transform))
                visual.localPosition = new Vector3(0, Mathf.Lerp(visual.localPosition.y, g.point.y - transform.position.y, 1f - Mathf.Exp(-12f * dt)), 0);
        }

        // ================= taret =================
        void Gun(float dt)
        {
            if ((fx -= dt) <= 0f && flash.gameObject.activeSelf) { flash.gameObject.SetActive(false); tracer.enabled = false; }
            kick = Mathf.MoveTowards(kick, 0f, dt * 0.9f); gun.localPosition = gunHome - gun.localRotation * Vector3.forward * kick;
            if ((think -= dt) <= 0f) { think = 0.25f; Choose(); }
            // hedef yokken nisanci etrafi kolacan eder
            scan = (Mathf.PerlinNoise(Time.time * 0.13f, seed) - 0.5f) * 90f;
            Vector3 aim = Health.Alive(Target) ? Target.AimPoint - turret.position : Quaternion.Euler(0f, scan, 0f) * transform.forward * 10f;
            Vector3 local = turret.parent.InverseTransformDirection(aim); float y = Mathf.Atan2(local.x, local.z) * Mathf.Rad2Deg;
            // elle cevrilen halka: hizlanir, hedefe yaklasinca yavaslar
            float err = Mathf.DeltaAngle(turret.localEulerAngles.y, y); turretRate = Mathf.MoveTowards(turretRate, Mathf.Clamp(err * 7f, -turnSpeed, turnSpeed), turnSpeed * 5f * dt); turret.localRotation *= Quaternion.Euler(0f, turretRate * dt, 0f);
            Vector3 g = turret.InverseTransformDirection(Health.Alive(Target) ? Target.AimPoint - gun.position : aim); float p = Mathf.Clamp(-Mathf.Atan2(g.y, new Vector2(g.x, g.z).magnitude) * Mathf.Rad2Deg, -35f, Mathf.Abs(Mathf.DeltaAngle(0f, turret.localEulerAngles.y)) > 145f ? 0f : 20f);   // arkada tavandaki yuke carpmasin
            gun.localRotation = Quaternion.RotateTowards(gun.localRotation, Quaternion.Euler(p, 0f, 0f), 70f * dt);
            if (reload > 0f) { if ((reload -= dt) <= 0f) ammo = magazine; return; }
            shotTimer -= dt; if (Busy || !Health.Alive(Target) || shotTimer > 0f || Vector3.Angle(muzzle.forward, Target.AimPoint - muzzle.position) > 4f) return;
            int point = Target.ClearPoint(muzzle.position, transform); if (point < 0) { shotTimer = 0.15f; return; }
            if (shots <= 0) shots = Random.Range(burst.x, burst.y + 1);
            Shoot(point); shotTimer = --shots > 0 ? interval * Random.Range(0.92f, 1.08f) : Random.Range(0.5f, 1f);
            if (--ammo <= 0) { shots = 0; reload = reloadTime; }
        }

        void Choose()
        {
            if (forced && Health.Alive(Target)) return; forced = false; Target = null; float best = range;
            foreach (var z in Health.Zombies)
            {
                float d = Vector3.Distance(z.transform.position, transform.position); if (d >= best || !Health.Alive(z) || z.ClearPoint(gun.position + Vector3.up * 0.1f, transform) < 0) continue;
                best = d; Target = z;
            }
        }

        void Shoot(int point)
        {
            float d = Vector3.Distance(Target.transform.position, transform.position); bool hit = Random.value < Mathf.Lerp(0.8f, 0.4f, d / range) * (Mathf.Abs(speed) > 1f ? 0.75f : 1f);
            var gore = Target.GetComponent<ZombieGore>(); var zone = GoreZone.Torso; Vector3 from = muzzle.position, end = gore != null ? gore.PickHitPoint(from, transform, point, out zone) : Target.BodyPoint(point);
            if (hit) { float dmg = damage * Random.Range(0.85f, 1.15f); if (gore != null) { dmg *= gore.Multiplier(zone); gore.PreHit(zone, dmg, end - from); } Target.Damage(dmg, gameObject, end); }
            else { Vector3 dir = (end + Random.onUnitSphere * 0.9f - from).normalized; end = Physics.Raycast(from, dir, out var h, range, ~0, QueryTriggerInteraction.Ignore) ? h.point : from + dir * range; }
            Vector3 v = end - from, a = from + v * Random.Range(0.1f, 0.4f); tracer.SetPosition(0, a); tracer.SetPosition(1, a + v.normalized * Mathf.Min(7f, (end - a).magnitude)); tracer.enabled = true;
            flash.gameObject.SetActive(true); flash.localRotation = Quaternion.Euler(0, 0, Random.Range(0f, 360f)); flash.localScale = Vector3.one * Random.Range(1.5f, 2.2f); fx = 0.05f; kick = 0.05f;
        }

        void BuildFx()
        {
            tracer = new GameObject("Tracer").AddComponent<LineRenderer>(); tracer.transform.SetParent(transform, false); tracer.useWorldSpace = true; tracer.positionCount = 2; tracer.widthMultiplier = 0.04f; tracer.sharedMaterial = tracerMaterial;
            tracer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; tracer.startColor = new Color(1f, 0.85f, 0.5f, 0f); tracer.endColor = new Color(1f, 0.9f, 0.6f, 0.95f); tracer.enabled = false;
            flash = new GameObject("Flash").transform; flash.SetParent(muzzle, false);
            for (int i = 0; i < 3; i++)
            {
                var q = GameObject.CreatePrimitive(PrimitiveType.Quad); DestroyImmediate(q.GetComponent<Collider>()); q.transform.SetParent(flash, false); q.transform.localRotation = i == 2 ? Quaternion.identity : Quaternion.Euler(0f, 90f, i * 90f);
                q.transform.localPosition = new Vector3(0, 0, i == 2 ? 0.02f : 0.09f); q.transform.localScale = i == 2 ? new Vector3(0.16f, 0.16f, 1f) : new Vector3(0.26f, 0.11f, 1f); var r = q.GetComponent<MeshRenderer>(); r.sharedMaterial = flashMaterial; r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            var l = flash.gameObject.AddComponent<Light>(); l.type = LightType.Point; l.range = 5f; l.intensity = 3f; l.color = new Color(1f, 0.75f, 0.4f); l.shadows = LightShadows.None; flash.gameObject.SetActive(false);
        }

        void Die(GameObject by)
        {
            StopAllCoroutines(); hasGoal = false; agent.enabled = false; tracer.enabled = false; flash.gameObject.SetActive(false); SetSelected(false);
            foreach (var l in GetComponentsInChildren<Light>()) l.enabled = false;
            foreach (var r in GetComponentsInChildren<MeshRenderer>()) { var m = new Material[r.sharedMaterials.Length]; System.Array.Fill(m, wreckMaterial); r.sharedMaterials = m; }
            Fx(smokeMaterial, 4f, 1.3f, new Vector2(1.2f, 2.4f), 8f, new Color(0.12f, 0.12f, 0.12f, 0.6f)); Fx(fireMaterial, 0.8f, 1.5f, new Vector2(0.6f, 1.2f), 20f, new Color(1f, 0.55f, 0.2f, 0.9f));
            Destroy(gameObject, 30f);
        }
        void Fx(Material m, float life, float v, Vector2 size, float rate, Color c)
        {
            var g = new GameObject("Fx"); g.transform.SetParent(transform, false); g.transform.localPosition = Vector3.up * 1.3f; g.transform.localRotation = Quaternion.Euler(-90, 0, 0); var ps = g.AddComponent<ParticleSystem>(); var a = ps.main;
            a.simulationSpace = ParticleSystemSimulationSpace.World; a.startLifetime = life; a.startSpeed = v; a.startSize = new ParticleSystem.MinMaxCurve(size.x, size.y); a.startColor = c; a.maxParticles = 80; var e = ps.emission; e.rateOverTime = rate;
            var s = ps.shape; s.shapeType = ParticleSystemShapeType.Box; s.scale = new Vector3(1.2f, 2.4f, 0.1f); var o = ps.colorOverLifetime; o.enabled = true; var gr = new Gradient();
            gr.SetKeys(new[] { new GradientColorKey(Color.white, 0) }, new[] { new GradientAlphaKey(0, 0), new GradientAlphaKey(1, 0.15f), new GradientAlphaKey(0, 1) }); o.color = gr; g.GetComponent<ParticleSystemRenderer>().sharedMaterial = m; ps.Play();
        }
        static Vector3 Flat(Vector3 v) { v.y = 0f; return v; }
    }
}
