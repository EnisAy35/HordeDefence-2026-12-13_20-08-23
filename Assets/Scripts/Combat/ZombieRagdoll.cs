using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Olumde ragdoll: kemikler Humanoid avatardan bulunur (her zombi modelinde ayarsiz calisir).
    ///  Govdeler canliyken yoktur (300 zombi icin maliyet sifir); olum karesinde, animasyonun o anki
    ///  pozundan kurulur. Zombi hareket hizini korur (kosarken yuzustu kapaklanir), isabet alan bolum
    ///  mermi yonunde hafifce itilir. Kopan uzuvlara (ZombieGore) govde konmaz.
    ///  Beden durulunca govdeler donar ve carpisma kapanir (gorus/atislari engellemez).
    /// </summary>
    [RequireComponent(typeof(Health))]
    public class ZombieRagdoll : MonoBehaviour
    {
        [Tooltip("Toplam beden kutlesi (kg)")]
        public float totalMass = 70f;
        [Tooltip("Isabet alan bolume verilen hiz (m/s); abartisiz dusus icin kucuk")]
        public float hitImpulse = 1.4f;
        [Tooltip("Olum anindaki yurume/kosu hizindan korunan oran")]
        [Range(0, 1.5f)] public float carryMomentum = 0.9f;
        [Tooltip("Bu sureden sonra beden zorla dondurulur")]
        public float settleTime = 7f;
        [Tooltip("Govde kalinligi carpani (iri/sisman modeller icin)")]
        public float girth = 1f;

        Health health;
        Animator animator;
        ZombieGore gore;
        SkinnedMeshRenderer smr;
        bool pending, active, alive, hasBlast;
        Vector3 blast;
        /// <summary>Su an fizikle hareket eden bedenler (donmamis).</summary>
        public static readonly List<ZombieRagdoll> Loose = new List<ZombieRagdoll>();
        // kalabalik patlamada butun bedenler ayni karede kurulmasin
        const int BuildsPerFrame = 6; static int builtFrame, built;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)] static void ResetStatics() { Loose.Clear(); builtFrame = -1; built = 0; }

        /// <summary>Olmeden hemen once: beden bu hizla savrulur.</summary>
        public void Blast(Vector3 velocity) { blast = velocity; hasBlast = true; if (active) Kick(velocity); }
        /// <summary>Canliyken yere serer; Release ile biter.</summary>
        public void Knock(Vector3 velocity) { if (active) { Kick(velocity); return; } blast = velocity; hasBlast = pending = alive = true; }
        /// <summary>En hizli bolumun hizi.</summary>
        public float Speed { get { float v = 0f; foreach (var rb in bodies) if (rb != null) v = Mathf.Max(v, rb.linearVelocity.magnitude); return v; } }
        /// <summary>Kurulu bedeni savurur; bolumler biraz farkli hiz alir (takla atar).</summary>
        public void Kick(Vector3 velocity)
        {
            foreach (var rb in bodies) if (rb != null && !rb.isKinematic) rb.linearVelocity = velocity * Random.Range(0.85f, 1.15f) + Random.insideUnitSphere * (velocity.magnitude * 0.18f);
            if (byBone.TryGetValue(HumanBodyBones.Hips, out var h) && h != null && !h.isKinematic) h.angularVelocity = Random.insideUnitSphere * 9f + Vector3.Cross(Vector3.up, velocity) * 0.8f;
        }
        /// <summary>Yakindaki yeni patlama (zaten savrulmus beden).</summary>
        public void Push(Vector3 center, float radius, Explosion e)
        {
            if (!active || !byBone.TryGetValue(HumanBodyBones.Hips, out var h) || h == null || h.isKinematic) return;
            Vector3 to = h.position - center; float d = to.magnitude; if (d > radius || alive && !health.IsDead) return;   // canlilari patlama kendisi savurur
            to.y = 0f; Kick(e.Throw(to.normalized, d));
        }
        /// <summary>Canli zombi kalkiyor: fizik kalkar, Animator geri gelir.</summary>
        public void Release() { foreach (var rb in bodies) if (rb != null) rb.isKinematic = true; ResetBody(); }
        Vector3 lastPos, moveVel;
        readonly List<Rigidbody> bodies = new List<Rigidbody>();
        readonly Dictionary<HumanBodyBones, Rigidbody> byBone = new Dictionary<HumanBodyBones, Rigidbody>();

        public bool Active => active;

        void Awake()
        {
            health = GetComponent<Health>();
            animator = GetComponentInChildren<Animator>();
            gore = GetComponent<ZombieGore>();
            smr = GetComponentInChildren<SkinnedMeshRenderer>();
            health.Died += OnDied;
        }

        void OnEnable() { lastPos = transform.position; moveVel = Vector3.zero; }

        /// <summary>Havuza donus: olumde eklenen govde, eklem ve collider'lar kalkar, Animator geri acilir.</summary>
        public void ResetBody()
        {
            foreach (var rb in bodies)
            {
                if (rb == null) continue;
                foreach (var j in rb.GetComponents<CharacterJoint>()) Destroy(j);   // Rigidbody'den once
                foreach (var c in rb.GetComponents<Collider>()) Destroy(c);
                Destroy(rb);
            }
            bodies.Clear(); byBone.Clear();
            pending = active = alive = hasBlast = false; Loose.Remove(this);
            if (animator != null) animator.enabled = true;
            if (smr != null) smr.updateWhenOffscreen = false;
        }

        void OnDestroy() { Loose.Remove(this); if (health != null) health.Died -= OnDied; }

        void OnDied(GameObject source) => pending = true;   // govdeler LateUpdate'te: gore kopmalari ve son poz hazir

        void LateUpdate()
        {
            if (!active && !pending)
            {
                float dt = Time.deltaTime;
                if (dt > 1e-5f) moveVel = Vector3.Lerp(moveVel, (transform.position - lastPos) / dt, 0.5f);
                lastPos = transform.position;
                return;
            }
            if (!pending) return;
            if (active)
            {   // yerde yatarken oldu: ZombieAI butun carpismalari kapatti, bedenin ki geri acilir
                pending = alive = false;
                foreach (var rb in bodies) if (rb != null) foreach (var c in rb.GetComponents<Collider>()) c.enabled = true;
                StartCoroutine(Settle()); return;
            }
            if (builtFrame != Time.frameCount) { builtFrame = Time.frameCount; built = 0; }
            if (hasBlast && built >= BuildsPerFrame) return;   // sirasi gelecek karede
            built++; pending = false; alive &= !health.IsDead; Activate();
        }

        Transform B(HumanBodyBones b) => animator.GetBoneTransform(b);

        void Activate()
        {
            if (animator == null || !animator.isHuman) return;
            var hips = B(HumanBodyBones.Hips);
            var chest = B(HumanBodyBones.Chest);
            if (chest == null) chest = B(HumanBodyBones.Spine);
            var head = B(HumanBodyBones.Head);
            var uaL = B(HumanBodyBones.LeftUpperArm); var uaR = B(HumanBodyBones.RightUpperArm);
            var ulL = B(HumanBodyBones.LeftUpperLeg); var ulR = B(HumanBodyBones.RightUpperLeg);
            if (hips == null || chest == null || ulL == null || ulR == null) return;
            animator.enabled = false;
            active = true;
            if (smr != null) smr.updateWhenOffscreen = true;   // beden kok kemikten uzaklasabilir

            Vector3 fwd = transform.forward;
            Vector3 lateral = (ulR.position - ulL.position).normalized;   // sol -> sag

            // --- govde: kalca (yatay kapsul) + gogus (omuz kapsulu + omurga kapsulu)
            var rbH = Body(HumanBodyBones.Hips, hips, 0.16f);
            {
                Vector3 mid = (ulL.position + ulR.position) * 0.5f;
                Vector3 c = Vector3.Lerp(hips.position, mid, 0.5f);
                float r = 0.12f * girth;
                Capsule(hips, c, ulR.position - ulL.position, Vector3.Distance(ulL.position, ulR.position) + r * 2f, r);
            }
            var rbC = Body(HumanBodyBones.Chest, chest, 0.30f);
            {
                float r = 0.12f * girth;
                if (uaL != null && uaR != null)
                {
                    Vector3 sh = (uaL.position + uaR.position) * 0.5f;
                    Capsule(chest, Vector3.Lerp(chest.position, sh, 0.6f), uaR.position - uaL.position,
                            Vector3.Distance(uaL.position, uaR.position) + r, r);
                }
                Vector3 down = hips.position - chest.position;
                Capsule(chest, chest.position + down * 0.45f, down, down.magnitude * 0.9f + r * 2f, r * 1.05f);
            }
            Joint(rbC, rbH, chest, chest.position - hips.position, lateral, -15f, 15f, 25f, 15f);

            // --- kafa
            Rigidbody rbHead = null;
            if (head != null && !Gone(head))
            {
                rbHead = Body(HumanBodyBones.Head, head, 0.08f);
                var sc = head.gameObject.AddComponent<SphereCollider>();
                sc.radius = 0.11f;
                sc.center = head.InverseTransformPoint(head.position + Vector3.up * 0.08f);
                Joint(rbHead, rbC, head, head.position - chest.position, lateral, -35f, 35f, 35f, 25f);
            }

            // --- kollar ve bacaklar
            Limb(HumanBodyBones.LeftUpperArm, HumanBodyBones.LeftLowerArm, HumanBodyBones.LeftHand, rbC, 0.035f, 0.025f, 0.055f, 0.045f, false, fwd, lateral);
            Limb(HumanBodyBones.RightUpperArm, HumanBodyBones.RightLowerArm, HumanBodyBones.RightHand, rbC, 0.035f, 0.025f, 0.055f, 0.045f, false, fwd, lateral);
            Limb(HumanBodyBones.LeftUpperLeg, HumanBodyBones.LeftLowerLeg, HumanBodyBones.LeftFoot, rbH, 0.11f, 0.05f, 0.075f, 0.06f, true, fwd, lateral);
            Limb(HumanBodyBones.RightUpperLeg, HumanBodyBones.RightLowerLeg, HumanBodyBones.RightFoot, rbH, 0.11f, 0.05f, 0.075f, 0.06f, true, fwd, lateral);

            Loose.Add(this);
            if (hasBlast) { hasBlast = false; Kick(blast); if (!alive) StartCoroutine(Settle()); return; }
            // --- ilk hizlar: hareket momentumu + isabet itkisi
            Vector3 carry = moveVel; carry.y = Mathf.Min(carry.y, 0f);
            carry *= carryMomentum;
            foreach (var rb in bodies) rb.linearVelocity = carry;
            Vector3 dir = gore != null ? gore.LastDir : -transform.forward;
            var hit = HitBody(gore != null ? gore.LastZone : GoreZone.Torso) ?? rbC;
            hit.linearVelocity += dir * hitImpulse;
            rbC.linearVelocity += dir * hitImpulse * 0.35f;
            rbH.linearVelocity += dir * hitImpulse * 0.2f;
            StartCoroutine(Settle());
        }

        bool Gone(Transform t) => gore != null && gore.IsCollapsed(t);

        Rigidbody HitBody(GoreZone z)
        {
            Rigidbody r;
            switch (z)
            {
                case GoreZone.Head: return byBone.TryGetValue(HumanBodyBones.Head, out r) ? r : null;
                case GoreZone.ArmL: return byBone.TryGetValue(HumanBodyBones.LeftLowerArm, out r) || byBone.TryGetValue(HumanBodyBones.LeftUpperArm, out r) ? r : null;
                case GoreZone.ArmR: return byBone.TryGetValue(HumanBodyBones.RightLowerArm, out r) || byBone.TryGetValue(HumanBodyBones.RightUpperArm, out r) ? r : null;
                case GoreZone.LegL: return byBone.TryGetValue(HumanBodyBones.LeftUpperLeg, out r) ? r : null;
                case GoreZone.LegR: return byBone.TryGetValue(HumanBodyBones.RightUpperLeg, out r) ? r : null;
                default: return byBone.TryGetValue(HumanBodyBones.Chest, out r) ? r : null;
            }
        }

        void Limb(HumanBodyBones upper, HumanBodyBones lower, HumanBodyBones end, Rigidbody parent,
                  float massU, float massL, float radU, float radL, bool leg, Vector3 fwd, Vector3 lateral)
        {
            var u = B(upper); var l = B(lower); var e = B(end);
            if (u == null || l == null || Gone(u)) return;
            var rbU = Body(upper, u, massU);
            Capsule(u, (u.position + l.position) * 0.5f, l.position - u.position, Vector3.Distance(u.position, l.position) + radU, radU * girth);
            Vector3 dU = (l.position - u.position).normalized;
            if (leg) Joint(rbU, parent, u, dU, lateral, -20f, 20f, 60f, 30f);        // kalca: one/arkaya salinir, yana az
            else Joint(rbU, parent, u, dU, fwd, -40f, 40f, 75f, 60f);                 // omuz: genis
            if (Gone(l) || e == null) return;
            var rbL = Body(lower, l, massL);
            float len = Vector3.Distance(l.position, e.position);
            Vector3 dL = (e.position - l.position).normalized;
            // el/ayak bilegini de kapsasin
            Capsule(l, l.position + dL * len * (leg ? 0.5f : 0.6f), dL, len * (leg ? 1.05f : 1.25f) + radL, radL * girth);
            // dirsek/diz: mentese gibi tek yone buk; buku ekseninin isaretini pozdan sec
            Vector3 axis = leg ? lateral : Vector3.Cross(dU, fwd).normalized;
            if (axis.sqrMagnitude < 1e-4f) axis = lateral;
            Vector3 movesTo = Vector3.Cross(axis, dL);              // +aci: uc bu yone gider
            bool wantBack = leg;                                    // diz geriye, dirsek one bukulur
            // zaten bukuk diz (dort ayak kosarken olen): bukulmenin suregiden yonu; govde yatayken 'geri' yaniltir
            if (leg && Vector3.Angle(dU, dL) > 15f && Mathf.Abs(Vector3.Dot(movesTo, dU)) > 0.1f) { if (Vector3.Dot(movesTo, dU) > 0f) axis = -axis; }
            else if ((Vector3.Dot(movesTo, fwd) < 0f) != wantBack) axis = -axis;
            Hinge(rbL, rbU, l, axis, dL, leg ? 120f : 130f);
        }

        Rigidbody Body(HumanBodyBones id, Transform t, float massFrac)
        {
            var rb = t.gameObject.AddComponent<Rigidbody>();
            rb.mass = Mathf.Max(0.5f, totalMass * massFrac);
            rb.linearDamping = 0.05f;
            rb.angularDamping = 0.8f;   // gevsek ama "spagetti" degil
            rb.interpolation = RigidbodyInterpolation.Interpolate;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
            rb.solverIterations = 12;
            rb.maxLinearVelocity = 11f; rb.maxDepenetrationVelocity = 3f;   // ic ice duran kalabalik birbirini firlatmasin
            bodies.Add(rb);
            byBone[id] = rb;
            return rb;
        }

        static void Capsule(Transform t, Vector3 worldCenter, Vector3 worldAxis, float height, float radius)
        {
            var c = t.gameObject.AddComponent<CapsuleCollider>();
            c.center = t.InverseTransformPoint(worldCenter);
            Vector3 a = t.InverseTransformDirection(worldAxis);
            float ax = Mathf.Abs(a.x), ay = Mathf.Abs(a.y), az = Mathf.Abs(a.z);
            c.direction = ax >= ay && ax >= az ? 0 : ay >= az ? 1 : 2;
            c.radius = radius;
            c.height = Mathf.Max(height, radius * 2f);
        }

        /// <summary>Burulma ekseni kemik yonu; salinim ekseni verilen yon.</summary>
        static void Joint(Rigidbody rb, Rigidbody parent, Transform t, Vector3 twistWorld, Vector3 swingWorld,
                          float lowTwist, float highTwist, float swing1, float swing2)
        {
            var j = t.gameObject.AddComponent<CharacterJoint>();
            j.connectedBody = parent;
            j.axis = t.InverseTransformDirection(twistWorld.normalized);
            Vector3 sw = Vector3.ProjectOnPlane(swingWorld, twistWorld).normalized;
            j.swingAxis = t.InverseTransformDirection(sw.sqrMagnitude > 1e-4f ? sw : Vector3.Cross(twistWorld, Vector3.up).normalized);
            j.lowTwistLimit = new SoftJointLimit { limit = lowTwist };
            j.highTwistLimit = new SoftJointLimit { limit = highTwist };
            j.swing1Limit = new SoftJointLimit { limit = swing1 };
            j.swing2Limit = new SoftJointLimit { limit = swing2 };
            j.enableProjection = true;
        }

        /// <summary>Mentese benzeri eklem: buku ekseni etrafinda 0..max, yanlara cok az.</summary>
        static void Hinge(Rigidbody rb, Rigidbody parent, Transform t, Vector3 bendWorld, Vector3 boneDir, float max)
        {
            var j = t.gameObject.AddComponent<CharacterJoint>();
            j.connectedBody = parent;
            j.axis = t.InverseTransformDirection(bendWorld.normalized);
            j.swingAxis = t.InverseTransformDirection(boneDir.normalized);
            j.lowTwistLimit = new SoftJointLimit { limit = -5f };
            j.highTwistLimit = new SoftJointLimit { limit = max };
            j.swing1Limit = new SoftJointLimit { limit = 8f };
            j.swing2Limit = new SoftJointLimit { limit = 8f };
            j.enableProjection = true;
        }

        System.Collections.IEnumerator Settle()
        {
            float t = 0f, still = 0f;
            while (t < settleTime)
            {
                yield return new WaitForSeconds(0.25f);
                t += 0.25f;
                float maxV = 0f;
                foreach (var rb in bodies) if (rb != null) maxV = Mathf.Max(maxV, rb.linearVelocity.magnitude);
                still = maxV < 0.08f ? still + 0.25f : 0f;
                if (t > 1.5f && still >= 1f) break;
            }
            Loose.Remove(this);
            // dondur: eklemler ve govdeler kalkar, carpisma kapanir (gorus hattini/atislari engellemez)
            foreach (var j in GetComponentsInChildren<CharacterJoint>()) Destroy(j);
            foreach (var rb in bodies)
            {
                if (rb == null) continue;
                foreach (var c in rb.GetComponents<Collider>()) c.enabled = false;
                rb.isKinematic = true;
            }
        }
    }
}
