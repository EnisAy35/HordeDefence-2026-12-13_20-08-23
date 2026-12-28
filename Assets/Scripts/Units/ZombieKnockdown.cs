using System.Collections.Generic;
using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Patlamadan sag cikan zombi: canliyken ragdoll olur, savrulur, durulunca bir sure yatar, sonra dort ayak ustune dogrulup ayaga kalkar
    /// ve saldiriya devam eder. Kalkista ragdoll pozu animasyona karisir (ani gecis yok). Yerdeyken vurulup oldurulebilir.
    /// Ustune dustugu yer yurunemezse (cati, arac ici) olur. ZombieAI bu sirada Driven'dir.
    /// </summary>
    public class ZombieKnockdown : MonoBehaviour
    {
        enum Phase { Down, Rise }
        const float KneeTime = 0.75f, StandTime = 0.95f, MaxDown = 5f;
        static int count;
        /// <summary>Ayni anda bundan cok canli ragdoll olmaz (fizik yuku); fazlasi yalniz sendeler.</summary>
        const int MaxKnocked = 45;
        public static int Count => count;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)] static void ResetStatics() => count = 0;

        ZombieAI ai; ZombieGait gait; ZombieRagdoll rag; NavMeshAgent agent; Health health; Animator animator; Transform hips;
        Phase phase; float t, still, lie; Vector3 hipsPos; Quaternion hipsRot;
        readonly List<Transform> bones = new List<Transform>(); readonly List<Quaternion> pose = new List<Quaternion>();

        void Awake()
        {
            ai = GetComponent<ZombieAI>(); gait = GetComponent<ZombieGait>(); agent = GetComponent<NavMeshAgent>(); health = GetComponent<Health>(); animator = GetComponentInChildren<Animator>();
            hips = animator.GetBoneTransform(HumanBodyBones.Hips);
            for (int i = 1; i < (int)HumanBodyBones.LastBone; i++) { var b = animator.GetBoneTransform((HumanBodyBones)i); if (b != null) bones.Add(b); }
            health.Died += OnDied;
        }
        void OnDestroy() { if (health != null) health.Died -= OnDied; }
        void OnEnable() => count++;
        void OnDisable() => count--;
        void OnDied(GameObject _) { health.aimBone = null; enabled = false; }   // ragdoll oldugu gibi kalir

        /// <summary>Zombiyi verilen hizla savurur. Cok kalabaliksa yalniz sendeletir.</summary>
        public static void Begin(ZombieAI z, ZombieRagdoll rag, Vector3 velocity)
        {
            if (z.TryGetComponent<ZombieKnockdown>(out var k) && k.enabled)
            {
                if (k.phase == Phase.Down) { rag.Kick(velocity); k.t = k.still = 0f; return; }
                k.enabled = false;   // kalkarken yeniden yikildi
            }
            var an = z.GetComponentInChildren<Animator>();
            if (count >= MaxKnocked || an == null || !an.isHuman) { if (!z.Driven) z.Shove(velocity); return; }
            if (k == null) k = z.gameObject.AddComponent<ZombieKnockdown>();
            k.rag = rag; k.enabled = true; k.phase = Phase.Down; k.t = k.still = 0f; k.lie = Random.Range(0.2f, 1.3f);
            if (z.TryGetComponent<WallCrawler>(out var w) && w.enabled) w.Cancel();
            z.KnockDown(true); k.gait.OnWall(false); k.gait.enabled = false; k.agent.enabled = false; k.health.aimUp = Vector3.up; k.health.aimBone = k.hips;
            rag.Knock(velocity);
        }

        void Update()
        {
            float dt = Time.deltaTime; if (dt <= 0f) return;
            t += dt;
            if (phase == Phase.Down)
            {
                if (!rag.Active) return;
                still = rag.Speed < 0.5f ? still + dt : 0f;
                if (t > MaxDown || t > 0.9f && still > lie) StandUp();
                return;
            }
            // once dort ayak (kosan klip yavas), sonra ayaga
            float k = t < KneeTime ? 1f : 1f - (t - KneeTime) / StandTime;
            if (t >= KneeTime + StandTime * 0.35f && gait.Crawling > 0f) gait.OnWall(false);
            gait.Drive(2.4f * Mathf.Clamp01(k), dt);
            if (t >= KneeTime + StandTime) Finish();
        }

        void StandUp()
        {
            Vector3 at = hips.position, up = animator.GetBoneTransform(HumanBodyBones.Head).position - at; up.y = 0f;
            if (!NavMesh.SamplePosition(at, out var h, 1.2f, agent.areaMask) && !NavMesh.SamplePosition(at, out h, 2.5f, agent.areaMask)) { health.Damage(1e6f, null, at); return; }
            hipsPos = at; hipsRot = hips.rotation; pose.Clear(); foreach (var b in bones) pose.Add(b.localRotation);
            rag.Release();
            transform.SetPositionAndRotation(h.position, up.sqrMagnitude > 0.01f ? Quaternion.LookRotation(up) : transform.rotation);
            hips.SetPositionAndRotation(hipsPos, hipsRot);
            gait.OnWall(true); phase = Phase.Rise; t = 0f;
        }

        void Finish()
        {
            health.aimBone = null; agent.enabled = true; agent.Warp(transform.position); gait.enabled = true; enabled = false;
            ai.KnockDown(false); ai.Alert();
        }

        void LateUpdate()
        {   // ragdoll pozundan animasyona
            if (phase != Phase.Rise || health.IsDead) return;
            float w = 1f - Mathf.SmoothStep(0f, 1f, t / (KneeTime * 1.15f)); if (w <= 0f) return;
            hips.SetPositionAndRotation(Vector3.Lerp(hips.position, hipsPos, w), Quaternion.Slerp(hips.rotation, hipsRot, w));
            for (int i = 0; i < bones.Count; i++) bones[i].localRotation = Quaternion.Slerp(bones[i].localRotation, pose[i], w);
        }
    }
}
