using System.Collections;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Askerin merdivene tirmanisi / inisi. Klip yok: eller ve ayaklar capraz ciftler halinde (sol el + sag ayak, sonra sag el + sol ayak)
    /// gercek basamaklara oturur, kollar ve bacaklar iki kemikli IK ile Animator'dan sonra kurulur. Silah sirtta tasinir.
    /// </summary>
    [DefaultExecutionOrder(1000)]
    public class LadderClimber : MonoBehaviour
    {
        public float upSpeed = 0.95f, downSpeed = 1.15f;
        public bool Active { get; private set; }
        /// <summary>Merdivene girerken / cikarken bacaklar icin yuruyus hizi.</summary>
        public float StepSpeed { get; private set; }
        /// <summary>Merdivenden cikilacak nokta.</summary>
        public Vector3 Exit { get; private set; }

        class Limb { public Transform a, b, c, tip, index, little; public int pair; public float side; public bool arm; public Quaternion footLocal; }
        Limb[] limbs;
        Transform hips, chest;
        Ladder ladder; NavMeshAgent agent; UnitController unit; WeaponHolder holder; Animator animator; UnitCombat combat;
        float y, grip, sling;   // yerden yukseklik; el-ayak agirligi; silahin sirtta olma orani

        void Awake()
        {
            unit = GetComponent<UnitController>(); holder = GetComponent<WeaponHolder>(); combat = GetComponent<UnitCombat>(); animator = GetComponentInChildren<Animator>();
            if (animator == null || !animator.isHuman) return;
            Transform B(HumanBodyBones x) => animator.GetBoneTransform(x);
            hips = B(HumanBodyBones.Hips); chest = B(HumanBodyBones.UpperChest); if (chest == null) chest = B(HumanBodyBones.Chest);
            Limb L(HumanBodyBones a, HumanBodyBones b, HumanBodyBones c, HumanBodyBones tip, int pair, float side, bool arm)
            { var l = new Limb { a = B(a), b = B(b), c = B(c), tip = B(tip), pair = pair, side = side, arm = arm }; if (arm) { l.index = B(side < 0f ? HumanBodyBones.LeftIndexProximal : HumanBodyBones.RightIndexProximal); l.little = B(side < 0f ? HumanBodyBones.LeftLittleProximal : HumanBodyBones.RightLittleProximal); } l.footLocal = Quaternion.Inverse(transform.rotation) * l.c.rotation; return l; }
            limbs = new[]
            {
                L(HumanBodyBones.LeftUpperArm, HumanBodyBones.LeftLowerArm, HumanBodyBones.LeftHand, HumanBodyBones.LeftMiddleProximal, 0, -1f, true),
                L(HumanBodyBones.RightUpperArm, HumanBodyBones.RightLowerArm, HumanBodyBones.RightHand, HumanBodyBones.RightMiddleProximal, 1, 1f, true),
                L(HumanBodyBones.LeftUpperLeg, HumanBodyBones.LeftLowerLeg, HumanBodyBones.LeftFoot, HumanBodyBones.LeftToes, 1, -1f, false),
                L(HumanBodyBones.RightUpperLeg, HumanBodyBones.RightLowerLeg, HumanBodyBones.RightFoot, HumanBodyBones.RightToes, 0, 1f, false),
            };
        }

        /// <summary>Asker merdivenin ucunda: bossa tirmanmaya baslar, doluysa sirasini bekler.</summary>
        public void TryBegin(NavMeshAgent ag)
        {
            agent = ag;
            var data = ag.currentOffMeshLinkData;
            var owner = data.owner as Component;
            var l = owner != null ? owner.GetComponent<Ladder>() : null;
            if (l == null) { ag.CompleteOffMeshLink(); return; }
            if (l.user != null && l.user != this) return;
            if (combat != null && combat.Reloading) return;   // once sarjoru taksin
            ladder = l; l.user = this; Active = true;
            StartCoroutine(Climb(data.startPos.y < data.endPos.y));
        }

        /// <summary>Oldu: merdiveni birak, yerdeyse kal, yukaridaysa dus.</summary>
        public void Cancel()
        {
            if (!Active) return;
            StopAllCoroutines(); float ground = ladder.transform.position.y; ladder.user = null; Active = false; grip = sling = 0f; StepSpeed = 0f;
            StartCoroutine(Fall(transform.position.y > ground + ladder.height - 0.3f ? transform.position.y : ground));
        }

        IEnumerator Fall(float ground)
        {
            for (float v = 0f; transform.position.y > ground;)
            {
                v += 9.81f * Time.deltaTime; var p = transform.position; p.y = Mathf.Max(ground, p.y - v * Time.deltaTime); transform.position = p; yield return null;
            }
        }

        IEnumerator Climb(bool up)
        {
            agent.updateRotation = false;
            var face = Quaternion.LookRotation(ladder.transform.forward, Vector3.up);
            Exit = up ? ladder.Top : ladder.Bottom;
            float h = ladder.height;
            y = up ? 0f : h;
            // yaklas ve merdivene don, silahi sirta al
            yield return Move(ladder.BodyAt(y), face, up ? 0.7f : 1.15f, 0f, 1f, up ? 0.7f : 0.9f);
            float v = 0f;
            for (float goal = up ? h : 0f; !Mathf.Approximately(y, goal);)
            {
                float left = Mathf.Abs(goal - y);
                v = Mathf.MoveTowards(v, Mathf.Min(up ? upSpeed : downSpeed, 0.25f + left * 2.5f), 2.5f * Time.deltaTime);   // yumusak kalkis ve durus
                y = Mathf.MoveTowards(y, goal, v * Time.deltaTime);
                transform.position = ladder.BodyAt(y);
                yield return null;
            }
            yield return Move(Exit, face, up ? 0.95f : 0.6f, 1f, 0f, 0.9f);
            transform.position = Exit;
            agent.CompleteOffMeshLink();
            ladder.user = null; Active = false; StepSpeed = 0f; grip = 0f;
            unit.ClimbDone();
        }

        IEnumerator Move(Vector3 to, Quaternion face, float time, float w0, float w1, float step)
        {
            Vector3 from = transform.position; Quaternion r0 = transform.rotation;
            for (float t = 0f; t < time; t += Time.deltaTime)
            {
                float k = Mathf.SmoothStep(0f, 1f, t / time);
                transform.SetPositionAndRotation(Vector3.Lerp(from, to, k), Quaternion.Slerp(r0, face, Mathf.Min(1f, k * 1.6f)));
                // elleri merdivene son yarida goturur / ilk yarida birakir
                grip = w1 > w0 ? Mathf.SmoothStep(0f, 1f, t / time * 2f - 1f) : 1f - Mathf.SmoothStep(0f, 1f, t / time * 2f);
                StepSpeed = step * Mathf.Sin(Mathf.PI * Mathf.Clamp01(t / time));
                yield return null;
            }
            transform.SetPositionAndRotation(to, face); grip = w1; StepSpeed = 0f;
        }

        void LateUpdate()
        {
            sling = Mathf.MoveTowards(sling, Active && grip > 0.02f ? 1f : 0f, Time.deltaTime * 2.6f);
            if (limbs == null || (!Active && sling <= 0f)) return;
            Vector3 f = transform.forward, r = transform.right;
            if (grip > 0f && ladder != null)
            {
                hips.position += (Vector3.down * 0.06f - f * 0.05f) * grip;   // kalca biraz geride, dizler kirik
                float u = y / (2f * ladder.spacing), stride = 2f * ladder.spacing;
                foreach (var l in limbs)
                {
                    // her cift dongunun yarisinda iki basamak atlar, kalan yarisinda tutunur
                    float q = u + l.pair * 0.5f, n = Mathf.Floor(q), fr = Mathf.Clamp01((q - n) * 2f), e = Mathf.SmoothStep(0f, 1f, fr);
                    float rung = ladder.firstRung + ladder.spacing * (l.arm ? 4 : -1) + (n + e - l.pair * 0.5f) * stride;
                    float lift = Mathf.Sin(Mathf.PI * fr);   // basamaktan basamaga giderken geri cekilir
                    if (l.arm) rung = Mathf.Min(rung, ladder.height + 1f);   // ustte yan borulara tutunur
                    else rung = Mathf.Clamp(rung, 0f, ladder.height);
                    Vector3 at = ladder.transform.position + Vector3.up * rung + r * (l.side * (l.arm ? 0.21f : 0.13f));
                    if (l.arm)
                    {
                        Vector3 palm = (Vector3.up * 0.42f + f * 0.9f).normalized;
                        Solve(l, at + Vector3.up * 0.02f - palm * 0.085f - f * lift * 0.08f, r * (l.side * 0.55f) + Vector3.down * 0.8f - f * 0.25f);
                        Aim(l, palm, grip);
                        // avuc asagi: isaret parmagi iceri bakar, parmaklar basamagin ustunden kavrar
                        if (l.index != null && l.little != null)
                        {
                            Vector3 across = Vector3.ProjectOnPlane(l.index.position - l.little.position, palm);
                            l.c.rotation = Quaternion.AngleAxis(Vector3.SignedAngle(across, -r * l.side, palm) * grip, palm) * l.c.rotation;
                        }
                    }
                    else
                    {
                        Solve(l, at + Vector3.up * 0.1f - f * (0.12f + lift * 0.09f), f + r * (l.side * 0.45f) + Vector3.up * 0.2f);
                        l.c.rotation = Quaternion.Slerp(l.c.rotation, Quaternion.AngleAxis(-8f, r) * transform.rotation * l.footLocal, grip);
                    }
                }
            }
            if (sling > 0f && holder != null && holder.weapon != null && chest != null)
            {
                float k = Mathf.SmoothStep(0f, 1f, sling); var w = holder.weapon;
                Vector3 back = chest.position - f * 0.27f - Vector3.up * 0.08f; Quaternion rot = Quaternion.LookRotation(Vector3.up * 0.9f + r * 0.42f, -f);
                // sag omzun ustunden sirta: arada yana acilir, govdenin icinden gecmez
                Vector3 mid = r * (Mathf.Sin(Mathf.PI * k) * 0.35f);
                w.SetPositionAndRotation(Vector3.Lerp(w.position, back, k) + mid, Quaternion.Slerp(w.rotation, rot, k));
            }
        }

        /// <summary>Iki kemikli IK: uc noktayi hedefe goturur, dirsek/diz pole yonune bakar.</summary>
        void Solve(Limb l, Vector3 target, Vector3 pole)
        {
            target = Vector3.Lerp(l.c.position, target, grip);
            Vector3 a = l.a.position; float ab = Vector3.Distance(a, l.b.position), bc = Vector3.Distance(l.b.position, l.c.position);
            Vector3 d = target - a; float len = Mathf.Clamp(d.magnitude, 0.05f, (ab + bc) * 0.995f); d.Normalize();
            float cos = Mathf.Clamp((ab * ab + len * len - bc * bc) / (2f * ab * len), -1f, 1f);
            Vector3 cur = Vector3.ProjectOnPlane(l.b.position - a, d).normalized, side = Vector3.Slerp(cur, Vector3.ProjectOnPlane(pole, d).normalized, grip);
            Vector3 mid = a + d * (ab * cos) + side.normalized * (ab * Mathf.Sqrt(1f - cos * cos));
            l.a.rotation = Quaternion.FromToRotation(l.b.position - a, mid - a) * l.a.rotation;
            l.b.rotation = Quaternion.FromToRotation(l.c.position - l.b.position, a + d * len - l.b.position) * l.b.rotation;
        }

        static void Aim(Limb l, Vector3 dir, float w)
        {
            if (l.tip == null) return;
            l.c.rotation = Quaternion.Slerp(Quaternion.identity, Quaternion.FromToRotation(l.tip.position - l.c.position, dir), w) * l.c.rotation;
        }
    }
}
