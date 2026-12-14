using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>
    /// CQB (yakin mesafe / meskun mahal) silah tutusu ve kolacan, ozel klip gerektirmeden:
    ///  - Nisan (Aim): dipcik sag omuz cebinde, namlu bakis yonunde; siperde ve taktik yuruyuste.
    ///  - Tasima (Carry): kosarken silah gogsun onunde capraz.
    ///  - Kolacan: bakis yonu Perlin gurultusuyle saga sola gezer; govde/bas LookAt IK ile, silah ve kollar onunla doner.
    /// Iki el Humanoid IK ile kabza ve tutamaga kilitlenir; el yonleri elin kemiklerinden olculur.
    /// Parmak kavrayisi Animator'daki "Fingers" katmanindan gelir.
    /// </summary>
    [RequireComponent(typeof(Animator))]
    public class WeaponHolder : MonoBehaviour
    {
        static readonly int CrouchHash = Animator.StringToHash("Crouch");
        static readonly int WallHash = Animator.StringToHash("WallCover");
        bool hasWallParam;
        bool WallPose => hasWallParam && animator.GetBool(WallHash);

        public Transform weapon;
        public Transform gripRight, gripLeft, gripLeftAim, butt, muzzle;
        [Tooltip("Nisanda sol elin kayabilecegi el kundagi hatti (silah uzayi): arka ve on uc. Kolun yetistigi en on nokta secilir.")]
        public Vector3 railRear = new Vector3(0, -0.032f, 0.12f), railFront = new Vector3(0, -0.032f, 0.40f);
        [Tooltip("Omuz-bilek erisimi (m). MPFB kolu ~0.57")]
        public float armReach = 0.54f;
        [Tooltip("Bos ise hayalet: sabit nisan pozu, kolacan yok")]
        public UnitController unit;

        [Header("Tasima pozu (govde merkezine gore, karakter uzayinda)")]
        public Vector3 holdOffset = new Vector3(0.14f, 0.21f, 0.23f);
        public Vector3 holdEuler = new Vector3(10f, -30f, 0f);
        public Vector3 crouchOffset = new Vector3(0.17f, 0.0f, 0.36f);
        public Vector3 crouchEuler = new Vector3(28f, -25f, 0f);

        [Header("Nisan pozu")]
        [Tooltip("Donus merkezi (govde merkezine gore): ust gogus")]
        public Vector3 aimPivot = new Vector3(0f, 0.42f, -0.08f);
        [Tooltip("Dipcigin omuz cebi (pivot'a gore, bakis yonu uzayinda)")]
        public Vector3 aimShoulder = new Vector3(0.09f, 0.06f, 0.18f);
        [Tooltip("Dipcik ucunun sag omuz eklemine gore yeri (bakis uzayi): iceri, asagi, ileri = omuz cebi")]
        public Vector3 pocketOffset = new Vector3(-0.05f, 0.03f, 0.07f);
        [Tooltip("Nisanda govdenin one egimi, saga donuk (bladed) durus ve basin nisangaha egilmesi (derece)")]
        public float aimLean = 10f, blade = 22f, cheekDrop = 18f;
        [Tooltip("Siperde / yuruyuste / beklerken namlunun asagi egimi (derece)")]
        public float pitchCover = 3f, pitchWalk = 10f, pitchIdle = 16f;

        [Header("Kolacan (derece, hiz)")]
        public float scanCover = 32f, scanWalk = 45f, scanIdle = 22f;
        public float scanSpeedCover = 0.22f, scanSpeedWalk = 0.35f, scanSpeedIdle = 0.15f;

        [Header("El yonleri (silah uzayi: +Z namlu, +Y ust, +X sag)")]
        public Vector3 rightFingers = new Vector3(0f, -0.35f, 1f);
        public Vector3 rightPalm = new Vector3(-1f, 0f, 0f);
        public Vector3 leftFingers = new Vector3(0.3f, -0.2f, 1f);
        public Vector3 leftPalm = new Vector3(1f, 0f, 0f);
        public float wristBack = 0.075f, palmOut = 0.025f;

        [Header("Dirsek ipuclari (govde merkezine gore): tasima / nisan")]
        public Vector3 rightElbowHint = new Vector3(0.45f, 0.1f, -0.2f);
        public Vector3 leftElbowHint = new Vector3(-0.35f, 0.0f, 0.2f);
        public Vector3 rightElbowAim = new Vector3(0.48f, 0.36f, 0.0f);
        public Vector3 leftElbowAim = new Vector3(-0.2f, 0.2f, 0.45f);
        [Tooltip("Nisanda sol el (C-kavrama): parmaklar ust-ileri, avuc yukari-saga")]
        public Vector3 leftFingersAim = new Vector3(0.45f, 0.45f, 0.75f);
        public Vector3 leftPalmAim = new Vector3(0.6f, 0.8f, 0f);
        [Range(0, 1)] public float ikWeight = 1f;

        class Hand
        {
            public AvatarIKGoal goal;
            public Transform bone;
            public Vector3 fingersLocal, palmLocal;
            public Quaternion goalToBone = Quaternion.identity;
            public Quaternion lastGoal;
            public bool hasGoal, calibrated;
        }

        Animator animator;
        Hand right, left;
        float crouchBlend, aimBlend, scanYaw, pitch, seed;
        float aimVel, yawVel, pitchVel, wallBlend, wallVel;
        // govde/kok acisi surekli (unwrap): +-180 sinirinda ters tarafa atlamasin
        float carryYawU, clipYawU, yawGoalS, yawGoalVel;
        static float Unwrap(ref float prev, float a) { prev += Mathf.DeltaAngle(prev, a); return prev; }
        [Tooltip("Duvara yaslanirken siperin dibine gorsel kayma (m)")]
        public float wallBack = 0.32f;
        [Tooltip("Yandan bakarken govdenin o tarafa yatmasi (derece)")]
        public float peekRoll = 13f;
        [Tooltip("Comelmis nisanda govdenin one egimi (negatif = geriye dikelir; comelme klibi cok one egik)")]
        public float crouchAimLean = -14f;
        UnitCombat combat;
        bool targeting;          // bu kare kilitli hedefe nisan aliyor
        float targetYaw, recoilAmt;

        /// <summary>Namlu verilen noktaya (derece toleransla) donuk ve nisan pozu tam mi.</summary>
        public bool AimedAt(Vector3 point, float tolerance)
        {
            if (weapon == null || !targeting || aimBlend < 0.9f) return false;
            Vector3 from = muzzle != null ? muzzle.position : weapon.position;
            Vector3 to = point - from;
            // yakinda hedefin govdesi daha genis aci kaplar
            float tol = Mathf.Max(tolerance, Mathf.Atan2(0.35f, Mathf.Max(0.3f, to.magnitude)) * Mathf.Rad2Deg);
            return Vector3.Angle(weapon.forward, to) <= tol;
        }

        /// <summary>Geri tepme: silah omuza dogru itilir, namlu kalkar; hizla toparlanir.</summary>
        public void Kick(float k) => recoilAmt = Mathf.Min(recoilAmt + k, 1.6f);

        /// <summary>Olumde silah elden birakilir, fizikle yere duser.</summary>
        public void Drop()
        {
            enabled = false;
            ikWeight = 0f;
            if (weapon == null) return;
            weapon.SetParent(null, true);
            if (weapon.GetComponent<Collider>() == null)
            {
                var bc = weapon.gameObject.AddComponent<BoxCollider>();
                bc.size = new Vector3(0.06f, 0.18f, 0.8f); bc.center = new Vector3(0, 0, 0.15f);
            }
            var rb = weapon.gameObject.AddComponent<Rigidbody>();
            rb.mass = 4f;
            rb.AddForce(transform.forward * 0.6f + Vector3.up * 0.4f, ForceMode.VelocityChange);
            Destroy(weapon.gameObject, 30f);
            weapon = null;
        }

        Transform shR, shL;
        Vector3 shRLocal, shLLocal; bool hasShoulders;

        void Awake()
        {
            animator = GetComponent<Animator>();
            if (unit == null) unit = GetComponent<UnitController>();
            combat = GetComponent<UnitCombat>();
            right = MakeHand(AvatarIKGoal.RightHand, false);
            left = MakeHand(AvatarIKGoal.LeftHand, true);
            seed = Random.value * 100f;
            if (animator != null) foreach (var p in animator.parameters) if (p.nameHash == WallHash) hasWallParam = true;
            if (animator != null && animator.isHuman)
            {
                shR = animator.GetBoneTransform(HumanBodyBones.RightUpperArm);
                shL = animator.GetBoneTransform(HumanBodyBones.LeftUpperArm);
            }
            aimBlend = 1f; pitch = pitchCover;
        }

        Hand MakeHand(AvatarIKGoal goal, bool isLeft)
        {
            var h = new Hand { goal = goal };
            if (animator == null || !animator.isHuman) return h;
            h.bone = animator.GetBoneTransform(isLeft ? HumanBodyBones.LeftHand : HumanBodyBones.RightHand);
            var mid = animator.GetBoneTransform(isLeft ? HumanBodyBones.LeftMiddleProximal : HumanBodyBones.RightMiddleProximal);
            var idx = animator.GetBoneTransform(isLeft ? HumanBodyBones.LeftIndexProximal : HumanBodyBones.RightIndexProximal);
            var lit = animator.GetBoneTransform(isLeft ? HumanBodyBones.LeftLittleProximal : HumanBodyBones.RightLittleProximal);
            if (h.bone == null || mid == null || idx == null || lit == null) return h;
            Vector3 f = (mid.position - h.bone.position).normalized;
            Vector3 across = (idx.position - lit.position).normalized;
            Vector3 palm = isLeft ? Vector3.Cross(across, f) : Vector3.Cross(f, across);
            h.fingersLocal = h.bone.InverseTransformDirection(f);
            h.palmLocal = h.bone.InverseTransformDirection(palm.normalized);
            return h;
        }

        /// <summary>Duruma gore hedef: nisan mi (1) tasima mi (0), namlu egimi, kolacan genligi ve hizi.</summary>
        void Targets(out float aim, out float tPitch, out float amp, out float speed)
        {
            aim = 1f; tPitch = pitchCover; amp = 0f; speed = 0f;
            if (WallPose) { aim = 0f; return; }   // duvara yaslanmis (asker ya da hayalet): silah gogus onunde
            if (unit == null) return;                                   // hayalet: sabit nisan
            bool moving = unit.Speed > 0.3f;
            if (unit.InCover && unit.Cover != null && unit.Cover.height == Combat.CoverHeight.High && Mathf.Abs(unit.PeekLean) < 0.5f)
            { tPitch = 35f; amp = 15f; speed = scanSpeedIdle; }        // mazgal disi arkasi: bekleme, namlu asagi
            else if (unit.InCover && unit.Cover != null && unit.Cover.height == Combat.CoverHeight.High)
            { tPitch = pitchCover; amp = 20f; speed = scanSpeedCover; } // yandan bakiyor: nisanli kolacan
            else if (unit.InCover && !unit.PoppedUp) { aim = 0f; }      // alcak siperin arkasinda comelmis saklaniyor
            else if (unit.InCover) { tPitch = pitchCover; amp = scanCover; speed = scanSpeedCover; }
            else if (moving && unit.IsRunning) { aim = 0f; }
            else if (moving) { tPitch = pitchWalk; amp = scanWalk; speed = scanSpeedWalk; }
            else { tPitch = pitchIdle; amp = scanIdle; speed = scanSpeedIdle; }
            if (unit.Exiting) aim = 0f;   // duvara yaslanmis: silah gogus onunde
            // comelmisken sadece koseden bakarken nisan alir
            if (unit.InCover && animator.GetBool(CrouchHash) && Mathf.Abs(unit.PeekLean) < 0.5f
                && !(unit.PoppedUp && unit.Cover != null && unit.Cover.KneelFire)) aim = 0f;   // diz boyu torbada diz cokmus nisan
            // kilitli hedef: kolacan yok, namlu hedefe (yatay ve dikey)
            targeting = false;
            if (aim > 0.5f && combat != null && combat.Engaged)
            {
                // namlu ekseni sag omuzdaki dipcikten gecer: aci omuzdan olculur (yakinda govde merkezinden olcmek iskalatir)
                Vector3 from = hasShoulders ? transform.TransformPoint(shRLocal)
                                            : transform.position + Vector3.up * (animator.GetBool(CrouchHash) ? 1.05f : 1.45f);
                Vector3 d = combat.TargetPoint - from;
                Vector3 flat = Vector3.ProjectOnPlane(d, Vector3.up);
                if (flat.sqrMagnitude > 0.04f)
                {
                    targeting = true;
                    targetYaw = Mathf.Clamp(Vector3.SignedAngle(transform.forward, flat, Vector3.up), -75f, 75f);
                    tPitch = Mathf.Clamp(-Mathf.Atan2(d.y, flat.magnitude) * Mathf.Rad2Deg, -25f, 55f);
                    amp = 0f;
                }
            }
        }

        void OnAnimatorIK(int layerIndex)
        {
            if (layerIndex != 0 || weapon == null) return;
            float dt = Time.deltaTime;
            Targets(out float aimT, out float pitchT, out float amp, out float speed);
            // yumusak gecisler (SmoothDamp: hizlanip yavaslayarak)
            aimBlend = Mathf.Clamp01(Mathf.SmoothDamp(aimBlend, aimT, ref aimVel, 0.2f));
            pitch = Mathf.SmoothDamp(pitch, pitchT, ref pitchVel, targeting ? 0.1f : 0.25f);
            float t = Time.time * speed + seed;
            float yawT = amp * (Mathf.PerlinNoise(t, seed) * 2f - 1f) * 1.4f;
            yawT = Mathf.Clamp(yawT, -amp, amp);
            if (targeting) scanYaw = Mathf.SmoothDamp(scanYaw, targetYaw, ref yawVel, 0.16f, 240f);
            else scanYaw = Mathf.SmoothDamp(scanYaw, aimT > 0.5f ? yawT : 0f, ref yawVel, 0.5f, 110f);
            recoilAmt = Mathf.MoveTowards(recoilAmt, 0f, dt * 9f);
            crouchBlend = Mathf.MoveTowards(crouchBlend, animator.GetBool(CrouchHash) ? 1f : 0f, dt * 4f);

            Quaternion root = transform.rotation;
            // duvara yaslanma: NavMesh kenari siperden uzak; gorsel olarak govde + ayaklar siperin dibine kayar
            if (wallBlend > 0.001f && unit != null && unit.Cover != null && !unit.Exiting)
            {
                Vector3 d = unit.Cover.Facing * (wallBack * wallBlend);
                var lp = animator.GetIKPosition(AvatarIKGoal.LeftFoot); var lr = animator.GetIKRotation(AvatarIKGoal.LeftFoot);
                var rp = animator.GetIKPosition(AvatarIKGoal.RightFoot); var rr = animator.GetIKRotation(AvatarIKGoal.RightFoot);
                animator.bodyPosition += d;
                animator.SetIKPositionWeight(AvatarIKGoal.LeftFoot, 1f); animator.SetIKRotationWeight(AvatarIKGoal.LeftFoot, 1f);
                animator.SetIKPositionWeight(AvatarIKGoal.RightFoot, 1f); animator.SetIKRotationWeight(AvatarIKGoal.RightFoot, 1f);
                animator.SetIKPosition(AvatarIKGoal.LeftFoot, lp + d); animator.SetIKRotation(AvatarIKGoal.LeftFoot, lr);
                animator.SetIKPosition(AvatarIKGoal.RightFoot, rp + d); animator.SetIKRotation(AvatarIKGoal.RightFoot, rr);
            }
            Vector3 body = animator.bodyPosition;

            // tasima pozu
            Vector3 cOff = Vector3.Lerp(holdOffset, crouchOffset, crouchBlend);
            // duvara yaslanma klibinde govde koke gore donuk: tasima pozu govdenin gercek yonune gore
            wallBlend = Mathf.SmoothDamp(wallBlend, WallPose || (unit != null && unit.Exiting) ? 1f : 0f, ref wallVel, 0.22f);
            Vector3 bodyFwd = Vector3.ProjectOnPlane(animator.bodyRotation * Vector3.forward, Vector3.up);
            if (bodyFwd.sqrMagnitude > 1e-4f)
            {
                float a = Vector3.SignedAngle(transform.forward, bodyFwd, Vector3.up);
                if (wallBlend < 0.001f) carryYawU = a; else Unwrap(ref carryYawU, a);
            }
            Quaternion carry = root * Quaternion.Euler(0f, carryYawU * wallBlend, 0f);
            Quaternion cRot = carry * Quaternion.Slerp(Quaternion.Euler(holdEuler), Quaternion.Euler(crouchEuler), crouchBlend);
            Vector3 cPos = body + carry * cOff;

            // nisan pozu: kalca saga donuk (bladed) ve one egik, ayaklar animasyondaki yerinde kalir
            Quaternion look = root * Quaternion.Euler(0f, scanYaw, 0f);
            Quaternion aRot = look * Quaternion.Euler(pitch - recoilAmt * 2.2f, 0f, 0f);
            float lean = unit != null ? unit.PeekLean : 0f;
            float footW = Mathf.Max(aimBlend, Mathf.Abs(lean));
            if (footW > 0.001f)
            {
                var lf = (animator.GetIKPosition(AvatarIKGoal.LeftFoot), animator.GetIKRotation(AvatarIKGoal.LeftFoot));
                var rf = (animator.GetIKPosition(AvatarIKGoal.RightFoot), animator.GetIKRotation(AvatarIKGoal.RightFoot));
                float leanFwd = Mathf.Lerp(aimLean, crouchAimLean, crouchBlend);   // comelik nisanda govde dikelir
                // hedef govde yonu = kok + bladed + kolacan; klibin kendi govde donusu (Mixamo nisan klipleri zaten yan durur) cikarilir
                Vector3 bF = Vector3.ProjectOnPlane(animator.bodyRotation * Vector3.forward, Vector3.up);
                float clipRaw = bF.sqrMagnitude > 1e-4f ? Vector3.SignedAngle(transform.forward, bF, Vector3.up) : 0f;
                float clipYaw = Unwrap(ref clipYawU, clipRaw);
                // kalca az dondurulur (ayaklar sabit: fazlasi bacaklari caprazlar); kalan donus LookAt ile govdede
                float yawGoalRaw = Mathf.Clamp(Mathf.Lerp(blade, 8f, crouchBlend) - clipYaw, -12f, 22f) + scanYaw * 0.4f;
                yawGoalS = Mathf.SmoothDamp(yawGoalS, yawGoalRaw, ref yawGoalVel, 0.12f);
                float yawGoal = yawGoalS;
                Quaternion twist = root * Quaternion.Euler(leanFwd * aimBlend, yawGoal * aimBlend, -lean * Mathf.Lerp(peekRoll, 5f, crouchBlend)) * Quaternion.Inverse(root);
                animator.bodyRotation = twist * animator.bodyRotation;
                Foot(AvatarIKGoal.LeftFoot, lf.Item1, lf.Item2);
                Foot(AvatarIKGoal.RightFoot, rf.Item1, rf.Item2);
            }
            // dipcik sag omuz cebinde (bir onceki karedeki gercek omuz eklemi, govde uzayinda saklanir)
            Vector3 shoulder = hasShoulders
                ? transform.TransformPoint(shRLocal) + look * pocketOffset
                : body + look * (aimPivot + aimShoulder);
            Vector3 buttLocal = butt != null ? butt.localPosition : new Vector3(0, 0.012f, -0.325f);
            Vector3 aPos = shoulder - aRot * buttLocal - aRot * Vector3.forward * (0.03f * recoilAmt);

            weapon.SetPositionAndRotation(Vector3.Lerp(cPos, aPos, aimBlend), Quaternion.Slerp(cRot, aRot, aimBlend));

            // govde one egilir, bas nisangaha (yanak dipcige) egilir
            Vector3 head = body + root * new Vector3(0f, 0.62f, 0f);
            animator.SetLookAtWeight(aimBlend, 0.45f, 1f, 1f, 0.4f);
            // nisanda yanak dipcige (bas egik); low ready'de (namlu asagi) bas ileri bakar
            float lookPitch = Mathf.Lerp(pitch + cheekDrop, 4f, Mathf.InverseLerp(12f, 30f, pitch));
            animator.SetLookAtPosition(head + look * Quaternion.Euler(lookPitch, 0, 0) * Vector3.forward * 10f);

            Vector3 leftGrip = Vector3.Lerp(gripLeft.position, ReachRail(), aimBlend);
            Solve(right, gripRight.position, rightFingers, rightPalm);
            Solve(left, leftGrip, Vector3.Lerp(leftFingers, leftFingersAim, aimBlend), Vector3.Lerp(leftPalm, leftPalmAim, aimBlend));
            Quaternion hintBasis = Quaternion.Slerp(carry, look, aimBlend);
            Hint(AvatarIKHint.RightElbow, body + hintBasis * Vector3.Lerp(rightElbowHint, rightElbowAim, aimBlend));
            Hint(AvatarIKHint.LeftElbow, body + hintBasis * Vector3.Lerp(leftElbowHint, leftElbowAim, aimBlend));
        }

        /// <summary>El kundagi hattinda sol kolun yetisebildigi en on nokta (gercek atislardaki gibi uca yakin tutus).</summary>
        Vector3 ReachRail()
        {
            Vector3 rear = weapon.TransformPoint(railRear), front = weapon.TransformPoint(railFront);
            if (!hasShoulders) return rear;
            Vector3 shPos = transform.TransformPoint(shLLocal);
            float reach = armReach + wristBack;   // tutus noktasi bilegin onunde
            for (int i = 0; i <= 10; i++)
            {
                Vector3 p = Vector3.Lerp(front, rear, i / 10f);
                if ((p - shPos).sqrMagnitude <= reach * reach) return p;
            }
            return rear;
        }

        void Solve(Hand h, Vector3 grip, Vector3 fingersW, Vector3 palmW)
        {
            if (h.bone == null) return;
            Vector3 F = (weapon.rotation * fingersW).normalized;
            Vector3 P = weapon.rotation * palmW;
            P = (P - F * Vector3.Dot(P, F)).normalized;
            Vector3 wrist = grip - P * palmOut - F * wristBack;

            Quaternion goalRot;
            if (h.calibrated)
            {
                Quaternion boneTarget = Quaternion.LookRotation(F, P) * Quaternion.Inverse(Quaternion.LookRotation(h.fingersLocal, h.palmLocal));
                goalRot = boneTarget * h.goalToBone;
            }
            else goalRot = animator.GetIKRotation(h.goal);

            animator.SetIKPositionWeight(h.goal, ikWeight);
            animator.SetIKRotationWeight(h.goal, ikWeight);
            animator.SetIKPosition(h.goal, wrist);
            animator.SetIKRotation(h.goal, goalRot);
            h.lastGoal = goalRot;
            h.hasGoal = true;
        }

        void Foot(AvatarIKGoal g, Vector3 p, Quaternion r)
        {
            float w = Mathf.Max(aimBlend, unit != null ? Mathf.Abs(unit.PeekLean) : 0f);
            animator.SetIKPositionWeight(g, w);
            animator.SetIKRotationWeight(g, w);
            animator.SetIKPosition(g, p);
            animator.SetIKRotation(g, r);
        }

        void LateUpdate()
        {
            if (shR != null && shL != null)
            {
                shRLocal = transform.InverseTransformPoint(shR.position);
                shLLocal = transform.InverseTransformPoint(shL.position);
                hasShoulders = true;
            }
            Calibrate(right);
            Calibrate(left);
        }

        void Calibrate(Hand h)
        {
            if (h == null || !h.hasGoal || h.bone == null || ikWeight < 0.999f) return;
            h.goalToBone = Quaternion.Inverse(h.bone.rotation) * h.lastGoal;
            h.calibrated = true;
            h.hasGoal = false;
        }

        void Hint(AvatarIKHint hint, Vector3 pos)
        {
            animator.SetIKHintPositionWeight(hint, ikWeight * 0.8f);
            animator.SetIKHintPosition(hint, pos);
        }
    }
}
