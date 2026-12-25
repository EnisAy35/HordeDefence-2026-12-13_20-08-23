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
    public partial class WeaponHolder : MonoBehaviour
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
        [Tooltip("Sur dibine sarkma: govde egilme (derece); silah parapet dis kenarinin ustunden (m) asagi tutulur")]
        public float leanPitch = 38f;
        [Tooltip("Sarkarken namlunun en dik asagi acisi (derece); dik altindaki hedefe bu acidan atis")]
        public float leanMaxDown = 52f;
        /// <summary>Sarkma pozu oturdu: namlu parapetin disinda, ates edilebilir.</summary>
        public bool LeanReady => leanBlend > 0.85f && edgeOk;
        float leanBlend, leanVel;
        // parapet: dis kenar (dunya), arka yuze mesafe; siper degisince yeniden olculur
        Vector3 edgePoint, edgeFrom; float edgeBack; bool edgeOk; HordeDefence.Combat.CoverPoint edgeCover;

        /// <summary>Onumdeki parapetin arka yuzunu, ust yuzunu ve dis kenarini olcer (siper basina bir kez).</summary>
        public Vector3 LeanEdge => edgePoint;
        public bool LeanEdgeOk => edgeOk;
        /// <summary>Bu siperde sarkma denendi ve parapet bulunamadi (ornek: mazgal disi onu).</summary>
        /// Asker yana, mazgal araligina kayinca olcum gecersizdir: yeniden denenir.
        public bool LeanBlocked => unit != null && unit.InCover && edgeCover == unit.Cover && !edgeOk
            && (transform.position - edgeFrom).sqrMagnitude < 0.25f * 0.25f;

        /// <summary>Onumdeki parapetin arka yuzunu, ust yuzunu ve dis kenarini olcer (siper basina bir kez).
        /// Tam onu mazgal disiyse siperin bakma tarafindaki bosluk denenir.</summary>
        bool FindEdge(Vector3 f)
        {
            var cov = unit.Cover;
            if (!unit.InCover) return false;   // siperine varmadan olcme
            // ayni siper ve asker yerinden kaymadiysa (yana bakma) eski olcum gecerli
            if (cov == edgeCover && (transform.position - edgeFrom).sqrMagnitude < 0.25f * 0.25f) return edgeOk;
            edgeCover = cov; edgeOk = false; edgeFrom = transform.position;
            f.y = 0f; f.Normalize();
            Vector3 right = Vector3.Cross(Vector3.up, f);
            var sides = new System.Collections.Generic.List<float> { 0f };
            sides.Add(0.4f); sides.Add(-0.4f);   // mazgal disinin kenarindaysa kisa kayma
            foreach (float sd in sides)
                if (MeasureEdge(f, right * sd)) { edgeOk = true; return true; }
            return false;
        }

        bool MeasureEdge(Vector3 f, Vector3 side)
        {
            Vector3 o = transform.position + side + Vector3.up * 0.4f;   // askerin su anki yerinden (yana bakmissa mazgal araligi)
            if (!SolidRay(o, f, 1.4f, out var back)) return false;
            Vector3 bp = o + f * back.distance;
            if (!SolidRay(bp + f * 0.03f + Vector3.up * 1.5f, Vector3.down, 2.5f, out var top)) return false;
            float topY = top.point.y;
            if (topY - transform.position.y > 1.1f || topY - transform.position.y < 0.45f) return false;   // mazgal disi / alcak engel
            Vector3 last = bp;
            for (float d = 0.03f; d < 1.2f; d += 0.04f)
            {
                Vector3 q = bp + f * d; q.y = topY + 0.5f;
                if (!SolidRay(q, Vector3.down, 0.8f, out var h) || h.point.y < topY - 0.25f) break;
                last = bp + f * d;
            }
            // namlu yonunde (dis kenarin ustu) mazgal disi olmamali
            if (SolidRay(new Vector3(last.x, topY + 0.15f, last.z) - f * 0.3f, f, 0.6f, out _)) return false;
            edgePoint = new Vector3(last.x, topY, last.z);
            edgeBack = back.distance;
            return true;
        }

        bool SolidRay(Vector3 o, Vector3 d, float len, out RaycastHit best)
        {
            best = default; float bd = float.MaxValue;
            foreach (var h in Physics.RaycastAll(o, d, len, ~0, QueryTriggerInteraction.Ignore))
            {
                if (h.collider.transform.IsChildOf(transform) || h.collider.GetComponentInParent<HordeDefence.Combat.Health>() is HordeDefence.Combat.Health hh && hh.team != HordeDefence.Combat.Team.Structure) continue;
                if (h.distance < bd) { bd = h.distance; best = h; }
            }
            return bd < float.MaxValue;
        }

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

        /// <summary>Burun buruna hedef: namlu ucu hedefin icinde/otesinde kalabilir; silah kalkik ve govdesi hedefe donuk yeter.</summary>
        public bool CloseAimed(Vector3 point)
        {
            if (weapon == null || !targeting || aimBlend < 0.8f) return false;
            Vector3 f = weapon.forward; f.y = 0f;
            Vector3 to = point - transform.position; to.y = 0f;
            return f.sqrMagnitude > 1e-4f && to.sqrMagnitude > 1e-4f && Vector3.Angle(f, to) <= 28f;
        }

        /// <summary>Geri tepme: silah omuza dogru itilir, namlu kalkar; hizla toparlanir.</summary>
        public void Kick(float k) => recoilAmt = Mathf.Min(recoilAmt + k, 1.6f);

        // ---- dipcik darbesi: silah geri cekilir, sonra dipcik/namlu one sert itilir
        float jabT = -1f;
        public const float JabDuration = 0.42f;
        /// <summary>Dipcik darbesi oynuyor mu.</summary>
        public bool Jabbing => jabT >= 0f;
        public void Jab() { if (jabT < 0f) jabT = 0f; }
        /// <summary>Darbe ani (itis en ileride): 0..1 zamaninda ~0.45.</summary>
        public bool JabImpact(float prevT) => prevT < 0.45f && jabT / JabDuration >= 0.45f;
        public float JabPhase => jabT < 0f ? -1f : jabT / JabDuration;

        /// <summary>Darbe ofseti: geri cekilme (0-0.3) -> sert itis (0.3-0.5) -> toparlanma.</summary>
        void JabPose(Quaternion look, ref Vector3 wPos, ref Quaternion wRot)
        {
            if (jabT < 0f) return;
            float u = jabT / JabDuration;
            float fwd = u < 0.3f ? -0.16f * Mathf.SmoothStep(0, 1, u / 0.3f)
                      : u < 0.5f ? Mathf.Lerp(-0.16f, 0.34f, Mathf.SmoothStep(0, 1, (u - 0.3f) / 0.2f))
                      : Mathf.Lerp(0.34f, 0f, Mathf.SmoothStep(0, 1, (u - 0.5f) / 0.5f));
            float tilt = u < 0.5f ? Mathf.Lerp(0f, -18f, u / 0.5f) : Mathf.Lerp(-18f, 0f, (u - 0.5f) / 0.5f);   // namlu hafif kalkar (dipcik one-asagi)
            wPos += look * Vector3.forward * fwd + Vector3.up * (fwd * 0.15f);
            wRot = Quaternion.AngleAxis(tilt, look * Vector3.right) * wRot;
        }

        /// <summary>Olumde silah elden birakilir, fizikle yere duser.</summary>
        public void Drop()
        {
            if (Reloading) EndReload();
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
            SignalSetup();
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
            if (unit.InCover && unit.Cover != null && !unit.Cover.IsLow && Mathf.Abs(unit.PeekLean) < 0.5f)
            { tPitch = 35f; amp = 15f; speed = scanSpeedIdle; }        // mazgal disi arkasi: bekleme, namlu asagi
            else if (unit.InCover && unit.Cover != null && !unit.Cover.IsLow)
            { tPitch = pitchCover; amp = 20f; speed = scanSpeedCover; } // yandan bakiyor: nisanli kolacan
            else if (unit.InCover && !unit.PoppedUp) { aim = 0f; }      // alcak siperin arkasinda comelmis saklaniyor
            else if (unit.InCover) { tPitch = pitchCover; amp = scanCover; speed = scanSpeedCover; }
            else if (moving && unit.IsRunning) { aim = 0f; }
            else if (moving) { tPitch = pitchWalk; amp = scanWalk; speed = scanSpeedWalk; }
            else { tPitch = pitchIdle; amp = scanIdle; speed = scanSpeedIdle; }
            if (unit.Exiting) aim = 0f;   // duvara yaslanmis: silah gogus onunde
            if (Reloading) aim = 0f;      // sarjor degistiriyor: silah gogus onune
            // duvar dibi dizilme: ondeki gecide nisanda, digerleri namlu asagi (low ready) bekler
            if (unit.Stacked && !unit.StackLead && !moving && (combat == null || !combat.Engaged)) aim = 0f;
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
                    // sur dibine sarkarken dik asagi (75 derece) nisan alabilir
                    tPitch = Mathf.Clamp(-Mathf.Atan2(d.y, flat.magnitude) * Mathf.Rad2Deg, -25f, combat.LeanOver ? leanMaxDown : 55f);
                    amp = 0f;
                }
            }
        }

        void OnAnimatorIK(int layerIndex)
        {
            if (layerIndex != 0 || weapon == null || right == null) return;   // right == null: Awake calismadi (oyun disi onizleme)
            float dt = Time.deltaTime;
            Targets(out float aimT, out float pitchT, out float amp, out float speed);
            if (!targeting && unit != null && !unit.InCover) pitchT += signalPitch * sigW;   // el isareti: silah tek elde
            // yumusak gecisler (SmoothDamp: hizlanip yavaslayarak)
            aimBlend = Mathf.Clamp01(Mathf.SmoothDamp(aimBlend, aimT, ref aimVel, 0.2f));
            pitch = Mathf.SmoothDamp(pitch, pitchT, ref pitchVel, targeting ? 0.1f : 0.25f);
            float t = Time.time * speed + seed;
            float yawT = amp * (Mathf.PerlinNoise(t, seed) * 2f - 1f) * 1.4f;
            yawT = Mathf.Clamp(yawT, -amp, amp);
            if (targeting) scanYaw = Mathf.SmoothDamp(scanYaw, targetYaw, ref yawVel, 0.16f, 240f);
            else scanYaw = Mathf.SmoothDamp(scanYaw, aimT > 0.5f ? yawT : 0f, ref yawVel, 0.5f, 110f);
            recoilAmt = Mathf.MoveTowards(recoilAmt, 0f, dt * 9f);
            if (jabT >= 0f) { jabT += dt; if (jabT > JabDuration) jabT = -1f; }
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
            // sur dibine sarkma: gogus parapete yaslanir, govde one-asagi egilir (ayaklar yerinde)
            bool leanOn = combat != null && combat.LeanOver && unit != null && unit.Cover != null && FindEdge(unit.Cover.Facing);
            leanBlend = Mathf.SmoothDamp(leanBlend, leanOn ? 1f : 0f, ref leanVel, 0.3f);
            if (leanBlend > 0.001f && unit != null && unit.Cover != null && edgeOk)
            {
                Vector3 f = unit.Cover.Facing;
                float leanReach = Mathf.Clamp(Vector3.Dot(edgePoint - transform.position, f) - 0.5f, 0f, 0.55f);   // kalca parapete dayanir, gogus ustune yatar
                var lp = animator.GetIKPosition(AvatarIKGoal.LeftFoot); var lr = animator.GetIKRotation(AvatarIKGoal.LeftFoot);
                var rp = animator.GetIKPosition(AvatarIKGoal.RightFoot); var rr = animator.GetIKRotation(AvatarIKGoal.RightFoot);
                // mazgal disinin yanindaki bosluga dogru govde yana da kayar (bakma kaymasi zaten yaklastirmis olabilir)
                Vector3 side = Vector3.Project(edgePoint - transform.position, Vector3.Cross(Vector3.up, f));
                side = Vector3.ClampMagnitude(side, 0.35f);
                animator.bodyPosition += (f * leanReach + side * 0.8f + Vector3.down * 0.1f) * leanBlend;
                Vector3 axis = Vector3.Cross(Vector3.up, f);
                animator.bodyRotation = Quaternion.AngleAxis(leanPitch * leanBlend, axis) * animator.bodyRotation;
                animator.SetIKPositionWeight(AvatarIKGoal.LeftFoot, 1f); animator.SetIKRotationWeight(AvatarIKGoal.LeftFoot, 1f);
                animator.SetIKPositionWeight(AvatarIKGoal.RightFoot, 1f); animator.SetIKRotationWeight(AvatarIKGoal.RightFoot, 1f);
                // ayaklar govdeyle birlikte biraz one/yana kayar (sabit kalirsa bacaklar geriye gerilir)
                Vector3 feetShift = (f * leanReach * leanFeetFollow + side * 0.8f) * leanBlend;
                animator.SetIKPosition(AvatarIKGoal.LeftFoot, lp + feetShift); animator.SetIKRotation(AvatarIKGoal.LeftFoot, lr);
                animator.SetIKPosition(AvatarIKGoal.RightFoot, rp + feetShift); animator.SetIKRotation(AvatarIKGoal.RightFoot, rr);
            }
            ApplyCoverShift();
            GroundProbe();
            Vector3 body = animator.bodyPosition;

            // tasima pozu
            Vector3 cOff = Vector3.Lerp(holdOffset, crouchOffset, crouchBlend);
            // duvara yaslanma klibinde govde koke gore donuk: tasima pozu govdenin gercek yonune gore
            wallBlend = Mathf.SmoothDamp(wallBlend, WallPose || (unit != null && unit.ExitingCover) ? 1f : 0f, ref wallVel, 0.22f);
            Vector3 bodyFwd = Vector3.ProjectOnPlane(animator.bodyRotation * Vector3.forward, Vector3.up);
            if (bodyFwd.sqrMagnitude > 1e-4f)
            {
                float a = Vector3.SignedAngle(transform.forward, bodyFwd, Vector3.up);
                if (wallBlend < 0.001f) carryYawU = a; else Unwrap(ref carryYawU, a);
            }
            Quaternion carry = root * Quaternion.Euler(0f, carryYawU * wallBlend, 0f);
            Quaternion cRot = carry * Quaternion.Slerp(Quaternion.Euler(holdEuler), Quaternion.Euler(crouchEuler), crouchBlend);
            Vector3 cPos = body + carry * cOff;
            RunPose(carry, body, ref cPos, ref cRot);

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
            GroundFeet();
            // dipcik sag omuz cebinde (bir onceki karedeki gercek omuz eklemi, govde uzayinda saklanir)
            Vector3 shoulder = hasShoulders
                ? transform.TransformPoint(shRLocal) + look * pocketOffset
                : body + look * (aimPivot + aimShoulder);
            Vector3 buttLocal = butt != null ? butt.localPosition : new Vector3(0, 0.012f, -0.325f);
            Vector3 aPos = shoulder - aRot * buttLocal - aRot * Vector3.forward * (0.03f * recoilAmt);

            Vector3 wPos = Vector3.Lerp(cPos, aPos, aimBlend); Quaternion wRot = Quaternion.Slerp(cRot, aRot, aimBlend);
            ReloadWeaponPose(body, root, ref wPos, ref wRot);
            JabPose(look, ref wPos, ref wRot);
            weapon.SetPositionAndRotation(wPos, wRot);
            MeasureGunLift();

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
            Hint(AvatarIKHint.RightElbow, body + hintBasis * Vector3.Lerp(Vector3.Lerp(rightElbowHint, RunPoses[(int)runCarry].elbow, runBlend), rightElbowAim, aimBlend));
            Hint(AvatarIKHint.LeftElbow, body + hintBasis * Vector3.Lerp(leftElbowHint, leftElbowAim, aimBlend));
            ReleaseLeft();
            ReloadHands(body, root);
            ApplyTap(root);
            ApplySignal(root);
        }

        // ---- siper boyuna gore dikelme / alcalma: ayaklar yerinde, kalca iner kalkar (dizler IK ile bukulur)
        float coverShift, coverShiftVel, gunLift;
        /// <summary>Hayalet icin sabit kayma (asker kendi siperinden okur).</summary>
        [System.NonSerialized] public float ghostShift;

        bool AimsOverCover => unit != null && unit.InCover && unit.Cover != null && unit.Cover.IsLow && unit.PoppedUp && !unit.Exiting && !unit.CoverTurned;

        /// <summary>
        /// Silah boyu ve tutusu silahtan silaha degisir (M249 daha alcak ve uzun): namlu hatti siperin ustune degiyorsa
        /// asker gerektigi kadar daha dikelir; bol pay varsa geri alcalir.
        /// </summary>
        void MeasureGunLift()
        {
            if (!AimsOverCover || leanBlend > 0.05f || muzzle == null || butt == null || aimBlend < 0.9f) return;
            var c = unit.Cover;
            float need = c.transform.position.y + c.Top + 0.06f;
            Vector3 a = Vector3.Lerp(butt.position, muzzle.position, 0.35f);   // sarjorun onu: siperin ustune gelen kisim
            float gap = Mathf.Min(a.y, muzzle.position.y) - need;
            if (gap < 0f || gap > 0.03f) gunLift = Mathf.Clamp(gunLift - (gap < 0f ? gap : gap - 0.03f) * Mathf.Min(1f, Time.deltaTime * 4f), 0f, 0.15f);
        }

        void ApplyCoverShift()
        {
            bool over = AimsOverCover;
            if (!over) gunLift = 0f;
            float want = unit == null ? ghostShift : over ? unit.Cover.AimShift + gunLift : 0f;
            coverShift = unit == null ? want : Mathf.SmoothDamp(coverShift, want, ref coverShiftVel, 0.2f);
            if (Mathf.Abs(coverShift) < 0.001f) return;
            float w = Mathf.Clamp01(Mathf.Abs(coverShift) / 0.05f);
            foreach (var g in new[] { AvatarIKGoal.LeftFoot, AvatarIKGoal.RightFoot })
            {
                var p = animator.GetIKPosition(g); var r = animator.GetIKRotation(g);
                animator.SetIKPositionWeight(g, w); animator.SetIKRotationWeight(g, w);
                animator.SetIKPosition(g, p); animator.SetIKRotation(g, r);
            }
            animator.bodyPosition += Vector3.up * coverShift;
        }

        // ---- omuz vurma (tap): sol el kisa bir an ondeki arkadasin omzuna
        Transform tapTarget;
        float tapT = -1f;
        [Tooltip("Omuz vurma suresi (s): uzan + vur + geri don")]
        public float tapDuration = 0.4f;
        /// <summary>Omuz vurma suruyor mu.</summary>
        public bool Tapping => tapT >= 0f;

        /// <summary>Sol eliyle 'other' askerin yakin omzuna hizlica vurur (cikis isareti).</summary>
        public void TapShoulder(UnitController other)
        {
            if (other == null || animator == null || !animator.isHuman) return;
            var oa = other.GetComponent<Animator>();
            if (oa == null || !oa.isHuman) return;
            var l = oa.GetBoneTransform(HumanBodyBones.LeftUpperArm);
            var r = oa.GetBoneTransform(HumanBodyBones.RightUpperArm);
            if (l == null || r == null) return;
            Vector3 me = transform.position;
            tapTarget = (l.position - me).sqrMagnitude < (r.position - me).sqrMagnitude ? l : r;
            tapT = 0f;
            CancelSignal();
        }

        /// <summary>0..1 agirlik: hizla uzanir, kisa vurur, geri doner.</summary>
        static float TapWeight(float k)
        {
            const float reach = 0.38f;
            if (k < reach) return Mathf.SmoothStep(0f, 1f, k / reach);
            if (k > 1f - reach) return Mathf.SmoothStep(0f, 1f, (1f - k) / reach);
            return 1f;
        }

        /// <summary>Hedef omuza dogru govde hafifce doner (sol el yetissin), sol el omza konar.</summary>
        void ApplyTap(Quaternion root)
        {
            if (tapT < 0f) return;
            tapT += Time.deltaTime;
            float k = tapT / Mathf.Max(0.05f, tapDuration);
            if (k >= 1f || tapTarget == null || left.bone == null) { tapT = -1f; tapTarget = null; return; }
            float w = TapWeight(k);
            // vurus ani: el omuzda kisa asagi-yukari
            float pat = (k > 0.38f && k < 0.62f) ? Mathf.Sin((k - 0.38f) / 0.24f * Mathf.PI) * 0.035f : 0f;
            Vector3 target = tapTarget.position + Vector3.up * (0.07f - pat);

            // govde: hedef sol-onde kalsin diye donus (kol capraz gitmesin)
            Vector3 flat = Vector3.ProjectOnPlane(target - transform.position, Vector3.up);
            if (flat.sqrMagnitude > 1e-4f)
            {
                float a = Vector3.SignedAngle(transform.forward, flat, Vector3.up);
                float twist = Mathf.Clamp(a + 15f, -45f, 60f) * w;
                animator.bodyRotation = root * Quaternion.Euler(0f, twist, 0f) * Quaternion.Inverse(root) * animator.bodyRotation;
            }

            // el: avuc asagi, parmaklar hedefe; omzun biraz ustu (bilek avucun gerisinde)
            Vector3 shPos = hasShoulders ? transform.TransformPoint(shLLocal) : transform.position + Vector3.up * 1.4f;
            Vector3 F = Vector3.ProjectOnPlane(target - shPos, Vector3.up);
            F = F.sqrMagnitude > 1e-4f ? F.normalized : transform.forward;
            Vector3 P = Vector3.down;
            Vector3 wrist = target - P * palmOut - F * wristBack;
            float reachMax = armReach * 1.05f;
            // uzaktaysa govde hedefe dogru egilir (ayaklar yerinde): diz cokmus siperde arkadas 1 m otede
            float excess = (wrist - shPos).magnitude - reachMax * 0.92f;
            if (excess > 0f)
            {
                Vector3 shift = F * (Mathf.Min(excess, 0.5f) * w);
                var lf = (animator.GetIKPosition(AvatarIKGoal.LeftFoot), animator.GetIKRotation(AvatarIKGoal.LeftFoot));
                var rf = (animator.GetIKPosition(AvatarIKGoal.RightFoot), animator.GetIKRotation(AvatarIKGoal.RightFoot));
                animator.bodyPosition += shift;
                shPos += shift;
                float fw = Mathf.Max(w, animator.GetIKPositionWeight(AvatarIKGoal.LeftFoot));
                animator.SetIKPositionWeight(AvatarIKGoal.LeftFoot, fw); animator.SetIKRotationWeight(AvatarIKGoal.LeftFoot, fw);
                animator.SetIKPositionWeight(AvatarIKGoal.RightFoot, fw); animator.SetIKRotationWeight(AvatarIKGoal.RightFoot, fw);
                animator.SetIKPosition(AvatarIKGoal.LeftFoot, lf.Item1); animator.SetIKRotation(AvatarIKGoal.LeftFoot, lf.Item2);
                animator.SetIKPosition(AvatarIKGoal.RightFoot, rf.Item1); animator.SetIKRotation(AvatarIKGoal.RightFoot, rf.Item2);
            }
            // kol boyunu asma (uzaktaysa yetisebildigi yere kadar)
            if ((wrist - shPos).magnitude > reachMax) wrist = shPos + (wrist - shPos).normalized * reachMax;

            Quaternion tapRot = left.calibrated
                ? Quaternion.LookRotation(F, P) * Quaternion.Inverse(Quaternion.LookRotation(left.fingersLocal, left.palmLocal)) * left.goalToBone
                : animator.GetIKRotation(left.goal);
            Vector3 gripPos = animator.GetIKPosition(left.goal);
            Quaternion gripRot = left.lastGoal;
            Quaternion rot = Quaternion.Slerp(gripRot, tapRot, w);
            animator.SetIKPositionWeight(left.goal, ikWeight);
            animator.SetIKRotationWeight(left.goal, ikWeight);
            animator.SetIKPosition(left.goal, Vector3.Lerp(gripPos, wrist, w));
            animator.SetIKRotation(left.goal, rot);
            left.lastGoal = rot;
            // dirsek: disari-asagi
            Vector3 elbow = Vector3.Lerp(shPos, wrist, 0.5f) + Vector3.down * 0.25f + Vector3.Cross(Vector3.up, F) * -0.15f;
            animator.SetIKHintPositionWeight(AvatarIKHint.LeftElbow, ikWeight * 0.8f);
            animator.SetIKHintPosition(AvatarIKHint.LeftElbow, Vector3.Lerp(animator.GetIKHintPosition(AvatarIKHint.LeftElbow), elbow, w));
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

        // ---- ayak zemin IK'si: her ayak altindaki zemine (basamak, kaldirim, merdiven) basar,
        // kalca alcakta kalan ayaga yetisecek kadar iner; ayak tabani zemin egimine doner.
        [Header("Ayak zemin IK")]
        [Tooltip("Ayaklari zemine oturt (basamak/merdiven)")]
        public bool footGrounding = true;
        [Tooltip("Ayak-zemin farkinin en fazla duzeltilecegi yukseklik (m)")]
        public float footMaxStep = 0.45f;
        [Tooltip("Sur dibine sarkarken ayaklarin govdeyle birlikte one kayma orani (0 = sabit, 1 = tamamen)")]
        [Range(0f, 1f)] public float leanFeetFollow = 0.6f;
        float footOffL, footOffR, bodyDrop, bodyDropVel;
        Vector3 footNL = Vector3.up, footNR = Vector3.up;
        bool footHitL, footHitR;

        /// <summary>Ayaklarin altindaki zemini olcer ve kalcayi alcaktaki ayaga gore indirir (govde konumu okunmadan once).</summary>
        void GroundProbe()
        {
            if (!footGrounding) { footHitL = footHitR = false; return; }
            float rootY = transform.position.y;
            footHitL = ProbeFoot(animator.GetIKPosition(AvatarIKGoal.LeftFoot), rootY, ref footOffL, ref footNL);
            footHitR = ProbeFoot(animator.GetIKPosition(AvatarIKGoal.RightFoot), rootY, ref footOffR, ref footNR);
            float want = 0f;
            if (footHitL && footHitR) want = Mathf.Min(footOffL, footOffR);
            else if (footHitL) want = Mathf.Min(footOffL, 0f);
            else if (footHitR) want = Mathf.Min(footOffR, 0f);
            bodyDrop = Mathf.SmoothDamp(bodyDrop, Mathf.Clamp(want, -footMaxStep, footMaxStep), ref bodyDropVel, 0.08f);
            animator.bodyPosition += Vector3.up * bodyDrop;
        }

        bool ProbeFoot(Vector3 foot, float rootY, ref float off, ref Vector3 n)
        {
            Vector3 o = new Vector3(foot.x, rootY + footMaxStep + 0.1f, foot.z);
            if (!SolidRay(o, Vector3.down, footMaxStep * 2f + 0.2f, out var h)) return false;
            off = Mathf.Clamp(h.point.y - rootY, -footMaxStep, footMaxStep);
            n = h.normal;
            return true;
        }

        /// <summary>Ayak hedeflerini zemin farki kadar kaydirir (animasyondaki ayak kalkisi korunur).</summary>
        void GroundFeet()
        {
            if (!footGrounding) return;
            GroundFoot(AvatarIKGoal.LeftFoot, footHitL, footOffL, footNL);
            GroundFoot(AvatarIKGoal.RightFoot, footHitR, footOffR, footNR);
        }

        void GroundFoot(AvatarIKGoal g, bool hit, float off, Vector3 n)
        {
            if (!hit) return;
            Vector3 p = animator.GetIKPosition(g);
            Quaternion r = animator.GetIKRotation(g);
            float lift = p.y - transform.position.y;                     // animasyondaki ayak yuksekligi (adim)
            p.y += off;
            float flat = 1f - Mathf.InverseLerp(0.12f, 0.3f, lift);      // yerdeki ayak egime doner, havadaki donmez
            r = Quaternion.Slerp(r, Quaternion.FromToRotation(Vector3.up, n) * r, flat);
            animator.SetIKPositionWeight(g, 1f); animator.SetIKRotationWeight(g, 1f);
            animator.SetIKPosition(g, p); animator.SetIKRotation(g, r);
        }

        void Foot(AvatarIKGoal g, Vector3 p, Quaternion r)
        {
            float w = Mathf.Max(Mathf.Max(aimBlend, leanBlend), unit != null ? Mathf.Abs(unit.PeekLean) : 0f);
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
            ReloadLate();
            SignalLate();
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
