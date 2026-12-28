using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Her zombiye kendine ozgu, "deli" bir kosu: dogumda rastgele bir kisilik secilir.
    ///  - Tempo: biraz daha hizli/yavas kosar; klip oynatma hizi gercek hiza esitlenir (ayak kaymaz).
    ///  - Kosu klibi cesidi: AC_Zombie'deki Zombie_Run*_Loop kliplerinden hizina uyan biri secilir (RunStyle).
    ///    Seyrek olarak dort ayak kosan cikar: hedefe yaklasinca ayaga kalkar, oyle saldirir.
    ///  - Zikzak: hedefe giderken yolda saga sola yalpalar (agent.Move ile, NavMesh disina cikmaz);
    ///    bacaklar gercek gidis yonune doner, yana kaymaz.
    ///  - Beden: one egilme, adimla yana sallanma, kafa seyirmesi, bazilarinda one uzanan kollar
    ///    (animasyonun ustune, LateUpdate'te; Humanoid kemikleri, her modelde calisir). Klip zaten egikse azalir.
    ///  - Tokezleme: arada (ve bacagindan vurulunca) one kapaklanir gibi olur, hizi kisa sure duser.
    /// Gorunmeyen zombide beden katmani calismaz (Animator da yazmaz); olunce tamamen durur.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent), typeof(Health))]
    public class ZombieGait : MonoBehaviour
    {
        static readonly int TempoHash = Animator.StringToHash("Tempo");
        static readonly int RunStyleHash = Animator.StringToHash("RunStyle");
        static readonly int SpeedHash = Animator.StringToHash("Speed");

        /// <summary>Kosu klibinin olculeri (RunStyles.Apply doldurur; RunStyle sirasiyla, diklikten egiklige).</summary>
        [System.Serializable]
        public struct RunClip
        {
            public string name;
            [Tooltip("Bu modelde dogal hiz (m/s) ve dongu suresi (s)")] public float speed, time;
            [Tooltip("Dongudeki cift adim sayisi")] public int strides;
            [Tooltip("Klibin kendi one egikligi (derece)")] public float lean;
            [Tooltip("Dort ayak ustunde")] public bool crawl;
        }

        [Header("Klip olculeri (RunStyles.Apply doldurur)")]
        public RunClip[] runs = { new RunClip { name = "Zombie_Run_Loop", speed = 2.85f, time = 0.8f, strides = 1, lean = 36f } };
        [Tooltip("Animator agacinin yurume ve kosu esikleri (Speed)")]
        public float walkAt = 0.6f, runAt = 2.85f;
        [Tooltip("Bekleme suresi, yurume cevrimi (agactaki temposuyla) ve cevrimde alinan yol")]
        public float idleTime = 4.33f, walkTime = 2.15f, walkStep = 1.29f;
        [Tooltip("Sol ayagin yere bastigi an (0..1); butun yurume/kosu klipleri buna hizali")]
        [Range(0, 1)] public float stancePhase = 0.4f;
        [Tooltip("Dort ayak kosan zombi orani")]
        [Range(0, 1)] public float crawlChance = 0.05f;

        [Header("Kisilik")]
        [Tooltip("Kisilik ne kadar abartili (0 sakin .. 1 cok deli)")]
        [Range(0, 1)] public float craziness = 0.75f;

        // kisilik
        float tempo, lean, sway, weaveAmp, weaveFreq, twitch, reachL, reachR, stumbleRate, hunch;
        int runStyle;
        // dort ayak: kalkinca bir onceki (en egik) kosucuya karisir
        const float MinRate = 0.72f, MaxRate = 1.6f, GetUpDist = 5f, CrawlAim = 0.45f, CrawlHeight = 0.9f;
        bool crawling;
        float style, styleVel, crawlK, headingYaw, moveSpeed;
        float standAim, standHeight;
        Vector3 standCenter, lastPos, vel;
        CapsuleCollider capsule;
        RunClip Clip => runs[Mathf.Clamp(runStyle, 0, runs.Length - 1)];
        /// <summary>Dort ayak ustunde mi (0 ayakta .. 1 emekliyor).</summary>
        public float Crawling => crawlK;
        float seed, weavePhase, stumbleT, stumbleDur = 0.7f, nextTwitch, twitchYaw, twitchPitch, twitchYawNow, twitchPitchNow, baseSpeed;

        NavMeshAgent agent;
        Animator animator;
        Health health;
        ZombieGore gore;
        Renderer body;
        Transform hips, spine, chest, head, uaL, uaR;
        float weight;   // kosu agirligi (durunca/saldirinca 0)
        float crawlFrom = -1f;   // emeklemeye basladigi an (-1: daha kosmadi)
        int crawlAt = -1;        // dort ayak klibinin sirasi (-1: yok)

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            animator = GetComponentInChildren<Animator>();
            health = GetComponent<Health>();
            gore = GetComponent<ZombieGore>();
            body = GetComponentInChildren<SkinnedMeshRenderer>();
            health.Damaged += OnDamaged;
            standAim = health.aimHeight;
            capsule = GetComponent<CapsuleCollider>();
            if (capsule != null) { standHeight = capsule.height; standCenter = capsule.center; }
            if (runs == null || runs.Length == 0) runs = new[] { new RunClip { speed = 2.85f, time = 0.8f, strides = 1, lean = 36f } };
            if (animator != null && animator.isHuman)
            {
                hips = animator.GetBoneTransform(HumanBodyBones.Hips);
                spine = animator.GetBoneTransform(HumanBodyBones.Spine);
                chest = animator.GetBoneTransform(HumanBodyBones.Chest);
                head = animator.GetBoneTransform(HumanBodyBones.Head);
                uaL = animator.GetBoneTransform(HumanBodyBones.LeftUpperArm);
                uaR = animator.GetBoneTransform(HumanBodyBones.RightUpperArm);
            }
            Begin();
        }

        void OnDestroy() { if (health != null) health.Damaged -= OnDamaged; }

        /// <summary>Rastgele kisilik.</summary>
        void Roll()
        {
            float c = craziness;
            seed = Random.value * 100f;
            tempo = Random.Range(0.88f, 1.0f + 0.3f * c);
            lean = Random.Range(2f, 6f + 18f * c);                 // one egilme (derece)
            hunch = Random.Range(0f, 10f * c);                      // kambur gogus
            sway = Random.Range(3f, 4f + 12f * c);                  // adimla yana yalpalama
            weaveAmp = Random.value < 0.25f ? 0f : Random.Range(0.15f, 0.25f + 0.85f * c);   // zikzak genligi (m)
            weaveFreq = Random.Range(0.25f, 0.6f);                  // zikzak (Hz)
            weavePhase = Random.value * Mathf.PI * 2f;
            twitch = Random.Range(0.3f, 0.6f + 1.2f * c);           // kafa seyirmesi siddeti
            float r = Random.value;                                 // kollar: bazilari one uzanir
            reachL = r < 0.3f * c ? Random.Range(35f, 70f) : r < 0.5f ? Random.Range(10f, 30f) : 0f;
            reachR = Random.value < 0.35f * c ? Random.Range(35f, 70f) : (reachL > 0f && Random.value < 0.5f ? reachL * Random.Range(0.6f, 1f) : 0f);
            stumbleRate = Random.Range(0f, 0.04f + 0.08f * c);      // saniyede tokezleme olasiligi
        }

        /// <summary>
        /// Kosu klibi: hizi dogal hizina yakin olanlar daha olasi (cok agir ya da cok hizli oynatilan klip sirittigi icin).
        /// Dort ayak seyrek ve yalniz kosabilecek kadar hizli zombide.
        /// </summary>
        void PickStyle()
        {
            runStyle = 0; crawling = false;
            int crawl = System.Array.FindIndex(runs, r => r.crawl);
            if (crawl > 0 && Random.value < crawlChance && baseSpeed > runs[crawl].speed * 0.85f && baseSpeed < runs[crawl].speed * 1.25f) { runStyle = crawl; crawling = true; }
            else
            {
                float sum = 0f, best = 0f; int near = 0;
                for (int i = 0; i < runs.Length; i++) { float f = Fit(i); sum += f; if (f > best) { best = f; near = i; } }
                float r = Random.value * sum;
                runStyle = near;
                for (int i = 0; i < runs.Length && sum > 0f; i++) if ((r -= Fit(i)) <= 0f && Fit(i) > 0f) { runStyle = i; break; }
            }
            style = runStyle; styleVel = 0f; crawlFrom = -1f;
            crawlAt = crawl;
            crawlK = -1f; SetCrawl(0f);
            if (animator != null) animator.SetFloat(RunStyleHash, style);
        }

        float Fit(int i)
        {
            if (runs[i].crawl) return 0f;
            float rate = baseSpeed / Mathf.Max(0.1f, runs[i].speed);
            return Mathf.Clamp01(rate < 1f ? (rate - 0.45f) / 0.3f : (1.75f - rate) / 0.35f);
        }

        /// <summary>Emeklerken nisan noktasi ve carpisma kapsulu alcalir (mermi bosluga gitmesin).</summary>
        void SetCrawl(float k)
        {
            if (Mathf.Abs(k - crawlK) < 0.001f) return;
            crawlK = k;
            health.aimHeight = Mathf.Lerp(standAim, CrawlAim, k);
            if (capsule == null) return;
            capsule.height = Mathf.Lerp(standHeight, CrawlHeight, k);
            capsule.center = new Vector3(standCenter.x, Mathf.Lerp(standCenter.y, CrawlHeight * 0.5f, k), standCenter.z);
        }

        /// <summary>Bina yuzu (WallCrawler): dort ayak durusa gecer / ayaga kalkar; bu sirada kendi hareket mantigi durur.</summary>
        public void OnWall(bool on)
        {
            int c = System.Array.FindIndex(runs, r => r.crawl);
            if (on) { enabled = false; crawling = false; if (c > 0) { runStyle = c; SetCrawl(1f); } }
            else if (crawlK > 0f) { if (c > 0) runStyle = Mathf.Max(0, c - 1); SetCrawl(0f); }
        }

        /// <summary>Animator'u disaridan verilen hizla surer (ZombieAI ve Update calismazken).</summary>
        public void Drive(float v, float dt)
        {
            if (animator == null) return;
            animator.SetFloat(SpeedHash, BlendSpeed(v), 0.12f, dt);
            if (enabled) return;   // tempo ve kosu cesidi kendi Update'inde
            style = Mathf.SmoothDamp(style, runStyle, ref styleVel, 0.1f); animator.SetFloat(RunStyleHash, style);
            animator.SetFloat(TempoHash, v > 0.15f ? Mathf.Clamp(v / Mathf.Max(0.1f, Clip.speed), 0.3f, MaxRate) : 0.3f, 0.08f, dt);
        }

        /// <summary>
        /// Gercek hizin (m/s) animator "Speed" karsiligi: secilen klip kendi dogal hizinin %72'sinde tam kosuya gecer
        /// (yurume ile kosu arasinda takili kalmaz).
        /// </summary>
        public float BlendSpeed(float v)
        {
            if (v <= walkAt) return v;
            return Mathf.Lerp(walkAt, runAt, Mathf.InverseLerp(walkAt, Mathf.Max(walkAt + 0.3f, Clip.speed * MinRate), v));
        }

        /// <summary>Agacin o anki karisiminin, tempo 1 iken ayak kaydirmadan gidecegi hiz (sure ve adim boyu ayri karisir).</summary>
        float NaturalSpeed(float blend)
        {
            var c = Clip;
            if (blend <= walkAt) { float a = Mathf.Clamp01(blend / walkAt); return walkStep * a / Mathf.Lerp(idleTime, walkTime, a); }
            float k = Mathf.InverseLerp(walkAt, runAt, blend);
            return Mathf.Lerp(walkStep, c.speed * c.time, k) / Mathf.Lerp(walkTime, c.time, k);
        }

        /// <summary>Yeni hayat (dogum ya da havuzdan cikis): yeni kisilik, prefab hizi (SetSpeed sonradan degistirebilir).</summary>
        public void Begin()
        {
            enabled = true; SetCrawl(0f);   // bina yuzunde olmus olabilir
            Roll();
            weight = stumbleT = nextTwitch = twitchYaw = twitchPitch = twitchYawNow = twitchPitchNow = headingYaw = moveSpeed = 0f;
            lastPos = transform.position; vel = Vector3.zero;
            OnSpeedChanged(GetComponent<ZombieAI>() is ZombieAI ai ? ai.moveSpeed : agent.speed);
            if (animator != null) animator.SetFloat(TempoHash, 1f);
        }

        /// <summary>Hiz disaridan degisirse (SetSpeed) kisilik temposu yeniden uygulanir, hiza uyan kosu secilir.</summary>
        public void OnSpeedChanged(float s) { baseSpeed = s * tempo; if (agent != null) agent.speed = baseSpeed; PickStyle(); }

        void OnDamaged(float amount, GameObject src, Vector3 p)
        {
            if (health.IsDead) return;
            // bacagindan vurulan kosucu tokezler
            if (gore != null && (gore.LastZone == GoreZone.LegL || gore.LastZone == GoreZone.LegR) && Random.value < 0.6f) Stumble();
        }

        public void Stumble() { if (stumbleT <= 0f && crawlK < 0.5f) stumbleT = stumbleDur = Random.Range(0.6f, 0.9f); }

        /// <summary>Tokezleme egrisi 0..1..0; hizi iki ucta sifir (govde tek karede egilmesin).</summary>
        float StumbleK { get { if (stumbleT <= 0f) return 0f; float s = Mathf.Sin(Mathf.Clamp01(1f - stumbleT / stumbleDur) * Mathf.PI); return s * s; } }

        void Update()
        {
            if (health.IsDead || !agent.enabled || !agent.isOnNavMesh) return;
            float dt = Time.deltaTime;
            float v = agent.velocity.magnitude;
            bool moving = !agent.isStopped && agent.hasPath && v > 0.4f;
            weight = Mathf.MoveTowards(weight, moving ? Mathf.Clamp01((v - 0.4f) / 1.2f) : 0f, 3f * dt);

            // tokezleme: hiz kisa sure duser
            if (moving && v > 1.2f && stumbleT <= 0f && Random.value < stumbleRate * dt) Stumble();
            if (stumbleT > 0f) stumbleT -= dt;
            float stumbleK = StumbleK;
            agent.speed = baseSpeed * (1f - 0.6f * stumbleK);

            // zikzak: hedefe yaklasinca (saldiri mesafesi) kesilir
            if (moving && weaveAmp > 0f && agent.remainingDistance > 3f)
            {
                float w = 2f * Mathf.PI * weaveFreq;
                // yan hiz ileri hizin yarisini gecmez (~27 derece): bacaklar o yone donebilsin
                float lateralVel = Mathf.Min(weaveAmp * w, v * 0.5f) * Mathf.Cos(Time.time * w + weavePhase) * weight;
                agent.Move(transform.right * (lateralVel * dt));
            }

            // gercek yer degistirme (zikzak ve itilme dahil): hizi klip temposunu, yonu bacaklarin yonunu verir
            Vector3 step = transform.position - lastPos; lastPos = transform.position; step.y = 0f;
            if (dt > 1e-5f && step.magnitude < 1f) vel = Vector3.Lerp(vel, step / dt, 1f - Mathf.Exp(-10f * dt));
            moveSpeed = vel.magnitude;
            float yaw = moving && moveSpeed > 0.5f ? Mathf.Clamp(Vector3.SignedAngle(transform.forward, vel, Vector3.up), -40f, 40f) : 0f;
            headingYaw = Mathf.Lerp(headingYaw, yaw, 1f - Mathf.Exp(-8f * dt));

            // dort ayak: hedefe yaklasinca ya da durunca ayaga kalkar (saldiri klibi ayakta), bir daha emeklemez
            if (crawling && moving && crawlFrom < 0f && weight > 0.9f) crawlFrom = Time.time;
            if (crawling && crawlFrom >= 0f && ((moving && !agent.pathPending && agent.remainingDistance < GetUpDist) || (!moving && moveSpeed < 0.3f)))
            { crawling = false; runStyle = Mathf.Max(0, runStyle - 1); }
            if (style != runStyle)
            {
                style = Mathf.SmoothDamp(style, runStyle, ref styleVel, 0.16f);
                if (Mathf.Abs(style - runStyle) < 0.002f) style = runStyle;
            }

            if (animator != null)
            {
                animator.SetFloat(RunStyleHash, style);
                float blend = animator.GetFloat(SpeedHash), natural = NaturalSpeed(blend);
                if (crawlAt > 0) SetCrawl(Mathf.Clamp01(style - (crawlAt - 1)) * Mathf.InverseLerp(walkAt, runAt, blend));   // dururken ayakta bekler
                float t = moveSpeed > 0.15f && natural > 0.05f ? Mathf.Clamp(moveSpeed / natural, 0.55f, MaxRate) : 1f;
                animator.SetFloat(TempoHash, t, 0.08f, dt);
            }
        }

        void LateUpdate()
        {
            if (health.IsDead || hips == null || weight <= 0.01f) return;
            if (body != null && !body.isVisible) return;   // Animator yazmadiysa uste ekleme birikir
            float t = Time.time;
            Vector3 right = transform.right, fwd = transform.forward, up = Vector3.up;
            float w = weight;

            // adim fazi: sol ayagin basma ortasinda 0 (cift adimda bir tur); butun klipler ayni faza hizali
            float phase = 0f;
            if (animator != null) phase = (animator.GetCurrentAnimatorStateInfo(0).normalizedTime - stancePhase) * Mathf.PI * 2f * Mathf.Max(1, Clip.strides);
            float stumbleK = StumbleK;
            // klip zaten egikse uste egilme eklenmez (Mutant 50 derece, emekleme hic)
            float upright = 1f - crawlK, extra = Mathf.Clamp01((50f - Clip.lean) / 25f) * upright;
            float leanD = lean * extra, hunchD = hunch * extra, swayD = sway * 0.6f * upright;

            // kalca gercek gidis yonune doner (zikzakta ayak yana kaymaz), govde yarisini geri alir
            Rot(hips, up, headingYaw * w);

            // omurga/gogus: one egilme + kambur + basan ayaga yalpalama + tokezlemede one kapaklanma
            float noise = (Mathf.PerlinNoise(seed, t * 0.7f) - 0.5f) * 10f * upright;
            Rot(spine != null ? spine : hips, right, (leanD * 0.6f + stumbleK * 22f) * w);
            if (chest != null)
            {
                Rot(chest, up, -headingYaw * 0.5f * w);
                Rot(chest, right, (leanD * 0.4f + hunchD + noise * 0.5f + stumbleK * 14f) * w);
                Rot(chest, fwd, (Mathf.Cos(phase) * swayD + noise) * w);
            }

            // kafa: rastgele seyirme (ani savrulma, sonra yavas donus) + surekli titreme
            if (head != null)
            {
                if (t >= nextTwitch)
                {
                    nextTwitch = t + Random.Range(0.4f, 2.2f) / Mathf.Max(0.3f, twitch);
                    twitchYaw = Random.Range(-35f, 35f) * twitch;
                    twitchPitch = Random.Range(-20f, 25f) * twitch;
                }
                twitchYaw = Mathf.Lerp(twitchYaw, 0f, 2.5f * Time.deltaTime);
                twitchPitch = Mathf.Lerp(twitchPitch, 0f, 2.5f * Time.deltaTime);
                float snap = 1f - Mathf.Exp(-16f * Time.deltaTime);   // savrulma ~0,1 s surer: sert ama tek karede degil
                twitchYawNow = Mathf.Lerp(twitchYawNow, twitchYaw, snap); twitchPitchNow = Mathf.Lerp(twitchPitchNow, twitchPitch, snap);
                float jitter = (Mathf.PerlinNoise(seed + 3f, t * 9f) - 0.5f) * 14f * twitch;
                Rot(head, up, (twitchYawNow + jitter) * w);
                Rot(head, right, (twitchPitchNow * (1f - 0.6f * crawlK) - leanD * 0.5f - 28f * crawlK) * w);   // one egilmis govdede ve emeklerken kafa ileri bakar
            }

            // kollar: one uzanma (adimla sallanir), tokezlemede one atilir
            float flail = Mathf.Sin(phase + seed) * 12f, reach = upright * (0.5f + 0.5f * extra);
            if (uaL != null && (reachL > 0f || stumbleK > 0f)) Rot(uaL, right, -((reachL + flail) * reach + stumbleK * 45f) * w);
            if (uaR != null && (reachR > 0f || stumbleK > 0f)) Rot(uaR, right, -((reachR - flail) * reach + stumbleK * 45f) * w);
        }

        static void Rot(Transform b, Vector3 axis, float deg)
        {
            if (b == null || Mathf.Abs(deg) < 0.01f) return;
            b.rotation = Quaternion.AngleAxis(deg, axis) * b.rotation;
        }
    }
}
