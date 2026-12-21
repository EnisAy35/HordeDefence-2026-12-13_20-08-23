using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Her zombiye kendine ozgu, "deli" bir kosu: dogumda rastgele bir kisilik secilir.
    ///  - Tempo: biraz daha hizli/yavas kosar; klip oynatma hizi gercek hiza esitlenir (ayak kaymaz).
    ///  - Kosu klibi cesidi: AC_Zombie'de birden fazla Zombie_Run*_Loop varsa biri secilir (RunStyle).
    ///  - Zikzak: hedefe giderken yolda saga sola yalpalar (agent.Move ile, NavMesh disina cikmaz).
    ///  - Beden: one egilme, adimla yana sallanma, kafa seyirmesi, bazilarinda one uzanan kollar
    ///    (animasyonun ustune, LateUpdate'te; Humanoid kemikleri, her modelde calisir).
    ///  - Tokezleme: arada (ve bacagindan vurulunca) one kapaklanir gibi olur, hizi kisa sure duser.
    /// Gorunmeyen zombide beden katmani calismaz (Animator da yazmaz); olunce tamamen durur.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent), typeof(Health))]
    public class ZombieGait : MonoBehaviour
    {
        static readonly int TempoHash = Animator.StringToHash("Tempo");
        static readonly int RunStyleHash = Animator.StringToHash("RunStyle");
        static readonly int SpeedHash = Animator.StringToHash("Speed");

        [Tooltip("Kosu klip(ler)inin dogal hizi (m/s), builder doldurur; RunStyle sirasiyla")]
        public float[] runClipSpeeds = { 2.85f };
        [Tooltip("Kisilik ne kadar abartili (0 sakin .. 1 cok deli)")]
        [Range(0, 1)] public float craziness = 0.75f;

        // kisilik
        float tempo, lean, sway, weaveAmp, weaveFreq, twitch, reachL, reachR, stumbleRate, hunch;
        int runStyle;
        float seed, weavePhase, stumbleT, nextTwitch, twitchYaw, twitchPitch, baseSpeed;

        NavMeshAgent agent;
        Animator animator;
        Health health;
        ZombieGore gore;
        Renderer body;
        Transform hips, spine, chest, head, uaL, uaR;
        float weight;   // kosu agirligi (durunca/saldirinca 0)

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            animator = GetComponentInChildren<Animator>();
            health = GetComponent<Health>();
            gore = GetComponent<ZombieGore>();
            body = GetComponentInChildren<SkinnedMeshRenderer>();
            health.Damaged += OnDamaged;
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
            runStyle = runClipSpeeds != null && runClipSpeeds.Length > 1 ? Random.Range(0, runClipSpeeds.Length) : 0;
        }

        /// <summary>Yeni hayat (dogum ya da havuzdan cikis): yeni kisilik, prefab hizi (SetSpeed sonradan degistirebilir).</summary>
        public void Begin()
        {
            Roll();
            weight = stumbleT = nextTwitch = twitchYaw = twitchPitch = 0f;
            OnSpeedChanged(GetComponent<ZombieAI>() is ZombieAI ai ? ai.moveSpeed : agent.speed);
            if (animator != null) animator.SetFloat(RunStyleHash, runStyle);
        }

        /// <summary>Hiz disaridan degisirse (SetSpeed) kisilik temposu yeniden uygulanir.</summary>
        public void OnSpeedChanged(float s) { baseSpeed = s * tempo; if (agent != null) agent.speed = baseSpeed; }

        void OnDamaged(float amount, GameObject src, Vector3 p)
        {
            if (health.IsDead) return;
            // bacagindan vurulan kosucu tokezler
            if (gore != null && (gore.LastZone == GoreZone.LegL || gore.LastZone == GoreZone.LegR) && Random.value < 0.6f) Stumble();
        }

        public void Stumble() { if (stumbleT <= 0f) stumbleT = Random.Range(0.55f, 0.85f); }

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
            float stumbleK = stumbleT > 0f ? Mathf.Sin(Mathf.Clamp01(1f - stumbleT / 0.7f) * Mathf.PI) : 0f;
            agent.speed = baseSpeed * (1f - 0.6f * stumbleK);

            // zikzak: hedefe yaklasinca (saldiri mesafesi) kesilir
            if (moving && weaveAmp > 0f && agent.remainingDistance > 3f)
            {
                float w = 2f * Mathf.PI * weaveFreq;
                float lateralVel = weaveAmp * w * Mathf.Cos(Time.time * w + weavePhase) * weight;
                agent.Move(transform.right * (lateralVel * dt));
            }

            // klip temposu = gercek hiz / klibin dogal hizi (kosarken), ayak kaymasin
            if (animator != null)
            {
                float clipV = runClipSpeeds != null && runClipSpeeds.Length > 0 ? runClipSpeeds[Mathf.Clamp(runStyle, 0, runClipSpeeds.Length - 1)] : 2.85f;
                float sp = animator.GetFloat(SpeedHash);
                float t = sp > clipV * 0.8f ? Mathf.Clamp(v / clipV, 0.75f, 1.6f) : 1f;
                animator.SetFloat(TempoHash, t, 0.25f, dt);
            }
        }

        void LateUpdate()
        {
            if (health.IsDead || hips == null || weight <= 0.01f) return;
            if (body != null && !body.isVisible) return;   // Animator yazmadiysa uste ekleme birikir
            float t = Time.time;
            Vector3 right = transform.right, fwd = transform.forward, up = Vector3.up;
            float w = weight;

            // adim fazi: kosu klibinin normalize zamani (cevrimde 2 adim)
            float phase = 0f;
            if (animator != null) phase = animator.GetCurrentAnimatorStateInfo(0).normalizedTime * Mathf.PI * 4f;
            float stumbleK = stumbleT > 0f ? Mathf.Sin(Mathf.Clamp01(1f - stumbleT / 0.7f) * Mathf.PI) : 0f;

            // kalca: zikzak yonune hafif donus + adimla yana yatma
            float weaveYaw = weaveAmp > 0f ? Mathf.Cos(t * 2f * Mathf.PI * weaveFreq + weavePhase) * 12f * Mathf.Clamp01(weaveAmp) : 0f;
            Rot(hips, up, weaveYaw * w);
            Rot(hips, fwd, Mathf.Sin(phase) * sway * 0.25f * w);

            // omurga/gogus: one egilme + kambur + yalpalama + tokezlemede one kapaklanma
            float noise = (Mathf.PerlinNoise(seed, t * 0.7f) - 0.5f) * 10f;
            Rot(spine != null ? spine : hips, right, (lean * 0.6f + stumbleK * 22f) * w);
            if (chest != null) Rot(chest, right, (lean * 0.4f + hunch + noise * 0.5f + stumbleK * 14f) * w);
            if (chest != null) Rot(chest, fwd, (-Mathf.Sin(phase) * sway + noise) * w);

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
                float jitter = (Mathf.PerlinNoise(seed + 3f, t * 9f) - 0.5f) * 14f * twitch;
                Rot(head, up, (twitchYaw + jitter) * w);
                Rot(head, right, (twitchPitch - lean * 0.5f) * w);   // one egilmis govdede kafa ileri bakar
            }

            // kollar: one uzanma (adimla sallanir), tokezlemede one atilir
            float flail = Mathf.Sin(phase * 0.5f + seed) * 12f;
            if (uaL != null && (reachL > 0f || stumbleK > 0f)) Rot(uaL, right, -(reachL + flail + stumbleK * 45f) * w);
            if (uaR != null && (reachR > 0f || stumbleK > 0f)) Rot(uaR, right, -(reachR - flail + stumbleK * 45f) * w);
        }

        static void Rot(Transform b, Vector3 axis, float deg)
        {
            if (b == null || Mathf.Abs(deg) < 0.01f) return;
            b.rotation = Quaternion.AngleAxis(deg, axis) * b.rotation;
        }
    }
}
