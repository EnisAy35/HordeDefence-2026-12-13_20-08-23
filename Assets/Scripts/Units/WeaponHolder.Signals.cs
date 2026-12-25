using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>Bos sol elle verilen piyade isaretleri.</summary>
    public enum HandSignal { None = -1, Halt = 0, MoveOut = 1, Ready = 2 }

    /// <summary>
    /// El isaretleri (sol el, prosedurel IK; omuz vurma ile ayni yontem):
    ///  Halt    : yumruk bas hizasinda ("dur / kipirdama")
    ///  MoveOut : acik el omuz arkasindan one savrulur ("ilerle")
    ///  Ready   : bas parmak yukari ("hazir")
    /// Isaret yalniz sol eli kullanir, silah sag elde kalir; ates, sarjor, dipcik ya da omuz vurma baslarsa el
    /// yumusakca tutamaga doner. Zamanlama, bilegin koldan geride kalmasi ve elin yay cizmesi Mixamo "Military Signaling"
    /// kliplerinden olculdu (klip gerekmez; dosya olmasa da calisir). Kimin ne zaman isaret verecegine tim karar verir (SquadSignals).
    /// </summary>
    public partial class WeaponHolder
    {
        [Header("El isaretleri (sol el)")]
        [Tooltip("Isaret sureleri (s): kalkis + tutma + donus")]
        public float haltDuration = 1.9f;
        public float moveOutDuration = 1.55f, readyDuration = 1.6f;
        [Tooltip("Elin tutamaktan isarete kalkis ve geri donus suresi (s)")]
        public float signalRaiseTime = 0.44f, signalReturnTime = 0.55f;
        [Tooltip("Isaret kesilince (ates, sarjor...) elin tutamaga donus suresi (s)")]
        public float signalCancelTime = 0.2f;
        [Tooltip("Isaret verirken tek elde kalan silahin namlusu bu kadar iner (derece)")]
        public float signalPitch = 8f;
        [Tooltip("Sarjor kapasitesi bu sayi ve ustundeki (agir) silahla isaret verilmez: tek elle tutulamaz")]
        public int signalMaxMagazine = 100;

        HandSignal sig = HandSignal.None;
        float sigT, sigFade, sigW, sigYaw, sigYawVel;
        const float WristLag = 0.06f;   // bilek ve parmaklar koldan bu kadar (s) sonra doner
        bool sigCancelled;
        Vector3 sigPoint;
        int ikFrame = -1;

        /// <summary>Isaret suruyor mu (geri donus dahil).</summary>
        public bool Signalling => sig != HandSignal.None;
        public HandSignal Signal => sig;
        /// <summary>Elin isaret pozuna gecis agirligi 0..1.</summary>
        public float SignalWeight => sigW;

        float SignalTime(HandSignal s) => s == HandSignal.Halt ? haltDuration : s == HandSignal.MoveOut ? moveOutDuration : readyDuration;

        /// <summary>Sol el su an baska bir iste ya da silah iki el istiyor.</summary>
        bool SignalBlocked =>
            unit == null || unit.IsDead || unit.Exiting || Reloading || Jabbing || Tapping || WallPose || leanBlend > 0.05f
            || Mathf.Abs(unit.PeekLean) > 0.15f || (combat != null && (combat.Engaged || combat.Reloading || combat.LeanOver));

        /// <summary>Bu asker simdi el isareti verebilir mi.</summary>
        public bool CanSignal => isActiveAndEnabled && weapon != null && !Signalling && left != null && left.calibrated && ikWeight > 0.99f
            && (combat == null || combat.magazineSize < signalMaxMagazine) && !SignalBlocked;

        /// <summary>Isareti baslatir; 'point' ilerleme yonu (MoveOut).</summary>
        public bool StartSignal(HandSignal s, Vector3 point)
        {
            if (s == HandSignal.None || !CanSignal) return false;
            sig = s; sigT = 0f; sigFade = 1f; sigW = 0f; sigCancelled = false;
            sigPoint = point;
            sigYaw = SignalYaw(); sigYawVel = 0f;
            return true;
        }

        /// <summary>Isareti keser: el signalCancelTime surede tutamaga doner.</summary>
        public void CancelSignal() { if (Signalling) sigCancelled = true; }

        void EndSignal() { sig = HandSignal.None; sigW = 0f; sigCancelled = false; }

        // hizlanma ve yavaslamasi sifirdan baslayan gecis (SmoothStep'ten yumusak)
        static float Smoother(float k) { k = Mathf.Clamp01(k); return k * k * k * (k * (k * 6f - 15f) + 10f); }

        /// <summary>Kolun yatay yonu (govdeye gore derece). Sol kol silahin onune gecmesin diye saga az, sola cok acilir.</summary>
        float SignalYaw()
        {
            if (sig != HandSignal.MoveOut) return 0f;
            Vector3 d = Vector3.ProjectOnPlane(sigPoint - transform.position, Vector3.up);
            if (d.sqrMagnitude < 0.04f) return 0f;
            float a = Vector3.SignedAngle(transform.forward, d, Vector3.up);
            return Mathf.Clamp(a, -40f, 20f);
        }

        /// <summary>Isaret pozu: bilek, parmak (F) ve avuc (P) yonu, dirsek ipucu; sol omuza gore, x sag / y yukari / z ileri.</summary>
        void SignalPose(out Vector3 wrist, out Vector3 F, out Vector3 P, out Vector3 elbow, out float yaw)
        {
            yaw = sigYaw;
            switch (sig)
            {
                case HandSignal.MoveOut:
                {
                    // kol omuz ustunde geriye kurulur, yay cizerek one iner; bilek kolun biraz arkasindan gelir
                    float s = Smoother(Mathf.InverseLerp(signalRaiseTime * 0.75f, signalRaiseTime * 0.75f + 0.42f, sigT));
                    float sHand = Smoother(Mathf.InverseLerp(signalRaiseTime * 0.75f + 0.05f, signalRaiseTime * 0.75f + 0.5f, sigT));
                    float th = Mathf.Lerp(108f, 6f, s) * Mathf.Deg2Rad, ph = Mathf.Lerp(100f, 4f, sHand) * Mathf.Deg2Rad;
                    float r = Mathf.Lerp(0.34f, 0.5f, s * s);   // basin ustunden gecerken dirsek bukuk kalir
                    wrist = new Vector3(Mathf.Lerp(-0.2f, -0.05f, s), r * Mathf.Sin(th), r * Mathf.Cos(th));
                    F = new Vector3(0f, Mathf.Sin(ph), Mathf.Cos(ph));
                    P = new Vector3(0f, -Mathf.Cos(ph), Mathf.Sin(ph));
                    elbow = Vector3.Lerp(new Vector3(-0.5f, 0.02f, 0f), new Vector3(-0.35f, -0.35f, 0.2f), s);
                    return;
                }
                case HandSignal.Ready:
                    wrist = new Vector3(-0.15f, 0.04f, 0.33f);
                    F = new Vector3(0.12f, 0.35f, 1f);
                    P = new Vector3(1f, 0f, 0f);
                    elbow = new Vector3(-0.4f, -0.4f, 0f);
                    return;
                default:   // Halt: dirsek 90 derece, yumruk bas hizasinda, avuc ileri
                    wrist = new Vector3(-0.23f, 0.21f, 0.16f);
                    F = new Vector3(0.06f, 1f, 0.03f);
                    P = new Vector3(0.1f, 0f, 1f);
                    elbow = new Vector3(-0.5f, -0.1f, 0.2f);
                    return;
            }
        }

        /// <summary>Sol eli o ana kadarki hedefinden (tutamak, sarjor, omuz ya da serbest kosu kolu) isaret pozuna karistirir.</summary>
        void ApplySignal(Quaternion root)
        {
            ikFrame = Time.frameCount;
            if (!Signalling) return;
            float dt = Time.deltaTime;
            if (SignalBlocked) sigCancelled = true;
            sigT += dt;
            if (sigCancelled) sigFade -= dt / Mathf.Max(0.02f, signalCancelTime);
            float dur = Mathf.Max(SignalTime(sig), signalRaiseTime + signalReturnTime);
            if (sigT >= dur || sigFade <= 0f || left.bone == null || !hasShoulders) { EndSignal(); return; }
            float back = Smoother((dur - sigT) / Mathf.Max(0.05f, signalReturnTime)), fade = Smoother(sigFade);
            sigW = Mathf.Min(Smoother(sigT / Mathf.Max(0.05f, signalRaiseTime)), back) * fade;
            float wRot = Mathf.Min(Smoother((sigT - WristLag) / Mathf.Max(0.05f, signalRaiseTime)), back) * fade;
            sigYaw = Mathf.SmoothDamp(sigYaw, SignalYaw(), ref sigYawVel, 0.12f);
            if (sigW < 0.0005f) return;

            SignalPose(out var wristL, out var fL, out var pL, out var elbowL, out float yaw);
            Quaternion basis = root * Quaternion.Euler(0f, yaw, 0f);
            Vector3 sh = transform.TransformPoint(shLLocal);
            Vector3 wrist = sh + Vector3.ClampMagnitude(basis * wristL, armReach);   // kol tam gerilip kilitlenmesin
            Vector3 F = (basis * fL).normalized, P = basis * pL;
            P = (P - F * Vector3.Dot(P, F)).normalized;
            Quaternion rot = Quaternion.LookRotation(F, P) * Quaternion.Inverse(Quaternion.LookRotation(left.fingersLocal, left.palmLocal)) * left.goalToBone;

            // onceki hedef kismi agirlikta olabilir (tek elle kosuda kol serbest): iki karisim tek IK hedefinde birlesir
            float q = animator.GetIKPositionWeight(left.goal);
            float all = 1f - (1f - sigW) * (1f - q), a = sigW / Mathf.Max(1e-4f, all);
            rot = Quaternion.Slerp(left.lastGoal, rot, wRot / Mathf.Max(1e-4f, all));
            animator.SetIKPositionWeight(left.goal, all);
            animator.SetIKRotationWeight(left.goal, all);
            animator.SetIKPosition(left.goal, Vector3.Lerp(animator.GetIKPosition(left.goal), wrist, a) + root * Vector3.forward * (0.2f * sigW * (1f - sigW)));   // yolda one dogru yay: govdeye surtmez
            animator.SetIKRotation(left.goal, rot);
            left.lastGoal = rot;
            left.hasGoal = all > 0.999f;
            float hq = animator.GetIKHintPositionWeight(AvatarIKHint.LeftElbow);
            float hAll = 1f - (1f - sigW) * (1f - hq), ha = sigW / Mathf.Max(1e-4f, hAll);
            animator.SetIKHintPositionWeight(AvatarIKHint.LeftElbow, hAll);
            animator.SetIKHintPosition(AvatarIKHint.LeftElbow, Vector3.Lerp(animator.GetIKHintPosition(AvatarIKHint.LeftElbow), sh + basis * elbowL, ha));
        }

        // ================= parmaklar: yumruk / acik el / bas parmak =================
        // Pozlar avatar basina bir kez insansi kas degerlerinden cikarilir (kemik eksenleri rige gore degisir).
        // Animator parmaklari her kare yeniden yazdigi icin isaret bitince kavrama kendiliginden geri gelir.
        static readonly Dictionary<Avatar, Quaternion[][]> fingerPoses = new Dictionary<Avatar, Quaternion[][]>();
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetFingerPoses() => fingerPoses.Clear();

        static readonly string[] FingerNames = { "Thumb", "Index", "Middle", "Ring", "Little" };
        // isaret basina parmaklar (bas, isaret, orta, yuzuk, serce): 1 duz, -1 kapali
        static readonly float[][] FingerCurl =
        {
            new[] { -0.8f, -1.35f, -1.35f, -1.35f, -1.35f },   // Halt: yumruk
            new[] {  0.4f,  0.75f,  0.75f,  0.75f,  0.75f },   // MoveOut: acik el
            new[] {  1.0f, -1.35f, -1.35f, -1.35f, -1.35f },   // Ready: bas parmak yukari
        };
        readonly Transform[] fingers = new Transform[15];
        Quaternion[][] fingerPose;
        Transform headBone, neckBone;
        Vector3 headFwdLocal;

        void SignalSetup()
        {
            if (unit == null || animator == null || !animator.isHuman) return;   // hayalet isaret vermez
            for (int i = 0; i < 15; i++) fingers[i] = animator.GetBoneTransform(HumanBodyBones.LeftThumbProximal + i);
            headBone = animator.GetBoneTransform(HumanBodyBones.Head);
            neckBone = animator.GetBoneTransform(HumanBodyBones.Neck);
            if (headBone != null) headFwdLocal = headBone.InverseTransformDirection(transform.forward);   // baglama pozunda bas ileri bakar
            if (!fingerPoses.TryGetValue(animator.avatar, out fingerPose)) fingerPoses[animator.avatar] = fingerPose = MeasureFingers();
        }

        Quaternion[][] MeasureFingers()
        {
            var bones = new List<(Transform t, Vector3 p, Quaternion r)>();
            for (int i = 0; i < (int)HumanBodyBones.LastBone; i++)
            {
                var b = animator.GetBoneTransform((HumanBodyBones)i);
                if (b != null) bones.Add((b, b.localPosition, b.localRotation));
            }
            var result = new Quaternion[FingerCurl.Length][];
            using (var handler = new HumanPoseHandler(animator.avatar, transform))
            {
                var pose = new HumanPose();
                handler.GetHumanPose(ref pose);
                for (int g = 0; g < FingerCurl.Length; g++)
                {
                    for (int f = 0; f < 5; f++)
                    {
                        for (int j = 1; j <= 3; j++) SetMuscle(ref pose, $"Left {FingerNames[f]} {j} Stretched", FingerCurl[g][f]);
                        SetMuscle(ref pose, $"Left {FingerNames[f]} Spread", f == 0 ? (g == (int)HandSignal.Ready ? 0.3f : -0.4f) : -0.3f);
                    }
                    handler.SetHumanPose(ref pose);
                    result[g] = new Quaternion[15];
                    for (int i = 0; i < 15; i++) result[g][i] = fingers[i] != null ? fingers[i].localRotation : Quaternion.identity;
                }
            }
            foreach (var (t, p, r) in bones) { t.localPosition = p; t.localRotation = r; }
            return result;
        }

        static void SetMuscle(ref HumanPose pose, string name, float v)
        {
            int i = System.Array.IndexOf(HumanTrait.MuscleName, name);
            if (i >= 0) pose.muscles[i] = v;
        }

        // ================= isaret verene kisa bakis (yalniz boyun ve bas) =================
        float glT = -1f, glDelay, glHold, glYaw, glVel;
        Vector3 glPoint;

        /// <summary>'delay' s sonra 'hold' s boyunca basini noktaya cevirir; ates ya da sarjor degisimi keser.</summary>
        public void GlanceAt(Vector3 point, float delay, float hold) { glPoint = point; glDelay = delay; glHold = hold; glT = 0f; }

        void SignalLate()
        {
            // kemikleri bu kare Animator yazmadiysa (ekran disi) ustune eklenmez
            if (ikFrame != Time.frameCount) return;
            if (Signalling && fingerPose != null && sigW > 0.001f)
            {
                float fw = Smoother(Mathf.InverseLerp(0.1f, 0.85f, sigW));   // el silahtan ayrilirken acilir/kapanir
                var pose = fingerPose[(int)sig];
                for (int i = 0; i < 15; i++)
                    if (fingers[i] != null) fingers[i].localRotation = Quaternion.Slerp(fingers[i].localRotation, pose[i], fw);
            }
            Glance();
        }

        void Glance()
        {
            if (headBone == null) return;
            float goal = 0f;
            if (glT >= 0f)
            {
                glT += Time.deltaTime;
                if (glT > glDelay + glHold || Reloading || Jabbing || (combat != null && combat.Engaged)) glT = -1f;
                else if (glT > glDelay)
                {
                    Vector3 to = Vector3.ProjectOnPlane(glPoint - transform.position, Vector3.up);
                    Vector3 now = Vector3.ProjectOnPlane(headBone.TransformDirection(headFwdLocal), Vector3.up);
                    if (to.sqrMagnitude > 0.04f && now.sqrMagnitude > 0.01f)
                    {
                        float a = Vector3.SignedAngle(transform.forward, to, Vector3.up);
                        // arkasindakine bakmaya calismaz (boyun donmez)
                        if (Mathf.Abs(a) < 115f) goal = Mathf.Clamp(Mathf.DeltaAngle(Vector3.SignedAngle(transform.forward, now, Vector3.up), Mathf.Clamp(a, -65f, 65f)), -65f, 65f);
                    }
                }
            }
            glYaw = Mathf.SmoothDamp(glYaw, goal, ref glVel, 0.14f);
            if (Mathf.Abs(glYaw) < 0.05f) return;
            if (neckBone != null) neckBone.rotation = Quaternion.AngleAxis(glYaw * 0.4f, Vector3.up) * neckBone.rotation;
            headBone.rotation = Quaternion.AngleAxis(glYaw * (neckBone != null ? 0.6f : 1f), Vector3.up) * headBone.rotation;
        }
    }
}
