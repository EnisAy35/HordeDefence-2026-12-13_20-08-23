using HordeDefence.Combat;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>
    /// Askerin hedef secimi ve atesi.
    ///  - Otomatik: menzildeki, gorulen EN YAKIN zombiye kilitlenir; kilit o zombi olene, menzilden cikana
    ///    ya da oyuncu yeni bir emir verene kadar surer (bu sirada daha yakin zombi gelse de hedef degismez).
    ///  - Zorunlu hedef: oyuncu sag tikla bir zombi secerse yalnizca ona nisan alir (olene ya da yeni emre kadar).
    ///  - Nisan: WeaponHolder silahi/govdeyi hedefe cevirir; durgunken UnitController govdeyi hedefe dondurur.
    ///  - Ates: namlu hedefe donukken seri atis (burst), namlu alevi, iz mermisi, isabet olasiligi mesafeyle duser.
    /// </summary>
    [RequireComponent(typeof(UnitController))]
    public class UnitCombat : MonoBehaviour
    {
        [Header("Silah")]
        public float range = 35f;
        public float damage = 25f;
        [Tooltip("Seri icindeki iki atis arasi (s)")]
        public float shotInterval = 0.11f;
        public Vector2Int burst = new Vector2Int(3, 4);
        public Vector2 burstPause = new Vector2(0.35f, 0.7f);
        [Tooltip("Yakin / azami menzilde isabet olasiligi")]
        public float accuracyNear = 0.85f, accuracyFar = 0.4f;
        public float recoil = 1f;

        [Header("Efektler")]
        public Material flashMaterial;
        public Material tracerMaterial;
        public Material bloodMaterial;

        public Health Target { get; private set; }
        /// <summary>Oyuncunun sag tikla sectigi hedef mi.</summary>
        public bool Forced { get; private set; }
        /// <summary>Silah su an hedefe nisanli (WeaponHolder okur).</summary>
        public bool Engaged => Health.Alive(Target) && canAim;
        public Vector3 TargetPoint { get; private set; }

        UnitController unit;
        WeaponHolder holder;
        Health health;
        float scanTimer, shotTimer, noSightTime;
        int shotsLeft;
        bool canAim;
        LineRenderer tracer;
        Transform flash;
        Light flashLight;
        float fxTimer;
        ParticleSystem blood;

        void Awake()
        {
            unit = GetComponent<UnitController>();
            holder = GetComponent<WeaponHolder>();
            health = GetComponent<Health>();
            if (health != null) health.team = Team.Soldier;
            scanTimer = Random.Range(0f, 0.2f);
            BuildFx();
        }

        /// <summary>Oyuncu bu zombiyi hedef gosterdi.</summary>
        public void ForceTarget(Health h)
        {
            if (!Health.Alive(h)) return;
            Target = h; Forced = true; noSightTime = 0f;
            shotsLeft = 0; shotTimer = Mathf.Max(shotTimer, 0.15f);
        }

        /// <summary>Yeni emir (yuru, siper, dur): kilit birakilir, sonra en yakin hedef yeniden aranir.</summary>
        public void ClearTarget()
        {
            Target = null; Forced = false; shotsLeft = 0;
        }

        Vector3 Eye => transform.position + Vector3.up * (unit.InCover && unit.Cover != null && unit.Cover.height == CoverHeight.Low ? 1.45f : 1.55f);

        void Update()
        {
            if (health != null && health.IsDead) return;
            float dt = Time.deltaTime;

            // kilit dusme kosullari: oldu / menzilden cikti (zorunlu hedefte menzil sarti yok, sadece olum)
            if (Target != null && (!Health.Alive(Target) || (!Forced && Dist(Target) > range * 1.05f))) ClearTarget();

            scanTimer -= dt;
            if (scanTimer <= 0f)
            {
                scanTimer = 0.2f;
                bool sees = Target != null && Health.LineOfSight(Eye, Target.AimPoint, transform, Target.transform);
                noSightTime = sees ? 0f : noSightTime + 0.2f;
                // otomatik kilit: uzun sure gorulmeyen hedef (araba arkasinda vb.) gorulen bir zombiye devredilir
                if (Target == null || (!Forced && noSightTime > 4f)) Acquire();
            }

            bool running = unit.IsRunning && unit.Speed > 0.5f;   // IsRunning varista sifirlanmaz: hizla birlikte bak
            canAim = Target != null && !running && !unit.Exiting;   // yururken de ates eder, kosarken etmez
            if (Target != null) TargetPoint = Vector3.Lerp(TargetPoint == Vector3.zero ? Target.AimPoint : TargetPoint, Target.AimPoint, 1f - Mathf.Exp(-12f * dt));
            unit.FaceTarget = Target != null && !running ? Target.transform : null;

            Fire(dt);
            UpdateFx(dt);
        }

        void Acquire()
        {
            Health best = null;
            float bd = range;
            Vector3 eye = Eye;
            foreach (var z in Health.Zombies)
            {
                if (!Health.Alive(z)) continue;
                float d = Dist(z);
                if (d >= bd) continue;
                if (!Health.LineOfSight(eye, z.AimPoint, transform, z.transform)) continue;
                best = z; bd = d;
            }
            if (best != null) { Target = best; Forced = false; noSightTime = 0f; TargetPoint = best.AimPoint; }
        }

        void Fire(float dt)
        {
            shotTimer -= dt;
            if (!Engaged || holder == null || holder.muzzle == null) { shotsLeft = 0; return; }
            if (shotTimer > 0f) return;
            if (Dist(Target) > range) return;
            // namlu hedefe donuk ve nisan pozu tam degilse ates etmez
            if (!holder.AimedAt(TargetPoint, 4.5f)) return;
            Vector3 from = holder.muzzle.position;
            if (!Health.LineOfSight(from, Target.AimPoint, transform, Target.transform)) return;
            if (shotsLeft <= 0) shotsLeft = Random.Range(burst.x, burst.y + 1);
            Shoot(from);
            shotsLeft--;
            shotTimer = shotsLeft > 0 ? shotInterval : Random.Range(burstPause.x, burstPause.y);
        }

        void Shoot(Vector3 from)
        {
            float d = Dist(Target);
            float acc = Mathf.Lerp(accuracyNear, accuracyFar, Mathf.InverseLerp(5f, range, d));
            if (unit.Speed > 0.3f) acc *= 0.7f;     // yururken ates daha az isabetli
            bool hit = Random.value < acc;
            Vector3 aim = Target.AimPoint + new Vector3(Random.Range(-0.15f, 0.15f), Random.Range(-0.35f, 0.3f), Random.Range(-0.15f, 0.15f));
            Vector3 end;
            if (hit)
            {
                end = aim;
                Target.Damage(damage * Random.Range(0.85f, 1.15f), gameObject, end);
                Bleed(end, (end - from).normalized);
            }
            else
            {
                // iska: hedefin yanindan gecer, yere ya da engele kadar
                Vector3 dir = (aim + Random.onUnitSphere * Mathf.Lerp(0.6f, 1.4f, Random.value) - from).normalized;
                end = Physics.Raycast(from, dir, out var rh, range * 1.2f, ~0, QueryTriggerInteraction.Ignore) ? rh.point : from + dir * range;
            }
            ShowShot(from, end);
            holder.Kick(recoil);
        }

        float Dist(Health h) { Vector3 v = h.transform.position - transform.position; v.y = 0f; return v.magnitude; }

        // ------------------------------------------------------------ efektler
        void BuildFx()
        {
            if (holder == null || holder.muzzle == null) return;
            var go = new GameObject("Tracer");
            go.transform.SetParent(transform, false);
            tracer = go.AddComponent<LineRenderer>();
            tracer.useWorldSpace = true; tracer.positionCount = 2;
            tracer.widthMultiplier = 0.025f;
            tracer.numCapVertices = 0;
            tracer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            tracer.receiveShadows = false;
            tracer.sharedMaterial = tracerMaterial;
            tracer.colorGradient = Gradient2(new Color(1f, 0.85f, 0.5f, 0f), new Color(1f, 0.9f, 0.6f, 0.9f));
            tracer.enabled = false;

            flash = new GameObject("MuzzleFlash").transform;
            flash.SetParent(holder.muzzle, false);
            for (int i = 0; i < 3; i++)
            {
                var q = GameObject.CreatePrimitive(PrimitiveType.Quad);
                Destroy(q.GetComponent<Collider>());
                q.transform.SetParent(flash, false);
                // ikisi namlu boyunca capraz (yandan gorunur), biri namluya dik (onden gorunur)
                q.transform.localRotation = i == 2 ? Quaternion.identity : Quaternion.Euler(0f, 90f, i * 90f);
                q.transform.localPosition = new Vector3(0, 0, i == 2 ? 0.02f : 0.09f);
                q.transform.localScale = i == 2 ? new Vector3(0.14f, 0.14f, 1f) : new Vector3(0.22f, 0.1f, 1f);
                var r = q.GetComponent<MeshRenderer>();
                r.sharedMaterial = flashMaterial;
                r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            flashLight = flash.gameObject.AddComponent<Light>();
            flashLight.type = LightType.Point; flashLight.range = 4f; flashLight.intensity = 3f;
            flashLight.color = new Color(1f, 0.75f, 0.4f);
            flashLight.shadows = LightShadows.None;
            flash.gameObject.SetActive(false);
        }

        static Gradient Gradient2(Color a, Color b)
        {
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(a, 0f), new GradientColorKey(b, 1f) },
                      new[] { new GradientAlphaKey(a.a, 0f), new GradientAlphaKey(b.a, 1f) });
            return g;
        }

        void ShowShot(Vector3 from, Vector3 to)
        {
            fxTimer = 0.05f;
            if (tracer != null)
            {
                // iz mermisi: namludan hedefe dogru kisa bir parca (tum hat degil)
                Vector3 d = to - from;
                float len = d.magnitude;
                Vector3 a = from + d * Mathf.Clamp01(Random.Range(0.15f, 0.45f));
                Vector3 b = a + d.normalized * Mathf.Min(len * 0.5f, 6f);
                if ((b - from).magnitude > len) b = to;
                tracer.SetPosition(0, a); tracer.SetPosition(1, b);
                tracer.enabled = true;
            }
            if (flash != null)
            {
                flash.gameObject.SetActive(true);
                flash.localRotation = Quaternion.Euler(0f, 0f, Random.Range(0f, 360f));
                float s = Random.Range(0.8f, 1.25f);
                flash.localScale = new Vector3(s, s, s);
            }
        }

        void UpdateFx(float dt)
        {
            if (fxTimer <= 0f) return;
            fxTimer -= dt;
            if (fxTimer > 0f) return;
            if (tracer != null) tracer.enabled = false;
            if (flash != null) flash.gameObject.SetActive(false);
        }

        void Bleed(Vector3 at, Vector3 dir)
        {
            if (bloodMaterial == null) return;
            if (blood == null)
            {
                var go = new GameObject("BloodFx");
                blood = go.AddComponent<ParticleSystem>();
                blood.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
                var main = blood.main;
                main.playOnAwake = false; main.loop = false;
                main.startLifetime = new ParticleSystem.MinMaxCurve(0.25f, 0.5f);
                main.startSpeed = new ParticleSystem.MinMaxCurve(0.8f, 2.6f);
                main.startSize = new ParticleSystem.MinMaxCurve(0.04f, 0.12f);
                main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.35f, 0.02f, 0.02f, 1f), new Color(0.18f, 0.01f, 0.01f, 1f));
                main.gravityModifier = 1.2f;
                main.simulationSpace = ParticleSystemSimulationSpace.World;
                main.maxParticles = 200;
                var em = blood.emission; em.enabled = false;
                var sh = blood.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 28f; sh.radius = 0.02f;
                var r = go.GetComponent<ParticleSystemRenderer>();
                r.sharedMaterial = bloodMaterial;
                r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            blood.transform.SetPositionAndRotation(at, Quaternion.LookRotation(dir));
            blood.Emit(Random.Range(6, 11));
        }

        void OnDestroy()
        {
            if (blood != null) Destroy(blood.gameObject);
        }
    }
}
