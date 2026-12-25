using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>
    /// Kosu stilleri: her asker kosarken silahini farkli tasir, bacak klibi de stile gore secilir (AC_Operator "RunStyle").
    /// Agir silah (sarjor 100+) hep belde iki elle; digerleri sirayla dagitilir ki yan yana ayni kosan olmasin.
    /// </summary>
    public partial class WeaponHolder
    {
        /// <summary>LowAcross: iki elle, namlu asagi. HighPort: gogus onunde capraz, namlu yukari.
        /// OneHandHigh: sag elde namlu havada, sol kol serbest. HeavyLow: belde agir silah.</summary>
        public enum RunCarry { Auto = -1, LowAcross = 0, HighPort = 1, OneHandHigh = 2, HeavyLow = 3 }

        [Header("Kosu stili")]
        public RunCarry runCarry = RunCarry.Auto;

        struct RunPoseDef { public Vector3 offset, euler, elbow; public float freeLeft, bob, sway; }
        // yer: govde merkezine gore kabza; aci: namlu (x eksi = yukari); bob: adimla dikey (m); sway: namlu sallanmasi (derece)
        static readonly RunPoseDef[] RunPoses =
        {
            new RunPoseDef { offset = new Vector3(0.14f, 0.18f, 0.40f), euler = new Vector3(10f, -30f, 0f), elbow = new Vector3(0.45f, 0.1f, -0.2f), bob = 0.012f, sway = 2f },
            new RunPoseDef { offset = new Vector3(0.17f, 0.13f, 0.25f), euler = new Vector3(-44f, -40f, 0f), elbow = new Vector3(0.5f, 0.0f, -0.15f), bob = 0.02f, sway = 3f },
            new RunPoseDef { offset = new Vector3(0.28f, 0.31f, 0.42f), euler = new Vector3(-74f, 6f, 0f), elbow = new Vector3(0.5f, 0.02f, -0.05f), freeLeft = 1f, bob = 0.03f, sway = 6f },
            new RunPoseDef { offset = new Vector3(0.20f, 0.01f, 0.37f), euler = new Vector3(6f, -24f, 0f), elbow = new Vector3(0.5f, 0.02f, -0.3f), bob = 0.025f, sway = 3f },
        };
        static readonly int RunStyleHash = Animator.StringToHash("RunStyle");
        static readonly int CycleHash = Animator.StringToHash("Cycle");
        static readonly RunCarry[] Deal = { RunCarry.OneHandHigh, RunCarry.HighPort, RunCarry.LowAcross };
        static int dealt;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetDeal() => dealt = 0;

        float runBlend, runVel;
        bool runPicked;
        /// <summary>Sol el silahtan ne kadar ayri (tek elle kosu).</summary>
        float FreeLeft => runBlend * RunPoses[(int)runCarry].freeLeft;

        void PickRunCarry()
        {
            runPicked = true;
            if (unit == null) runCarry = RunCarry.LowAcross;   // hayalet
            if (runCarry == RunCarry.Auto) runCarry = combat != null && combat.magazineSize >= 100 ? RunCarry.HeavyLow : Deal[dealt++ % Deal.Length];
            foreach (var p in animator.parameters)
            {
                if (p.nameHash == RunStyleHash) animator.SetFloat(RunStyleHash, (int)runCarry);
                if (p.nameHash == CycleHash) animator.SetFloat(CycleHash, Random.value);   // tim ayni anda ayni adimi atmasin
            }
        }

        /// <summary>Tasima pozunu kosu stiline cevirir (kosu bitince geri doner).</summary>
        void RunPose(Quaternion carry, Vector3 body, ref Vector3 cPos, ref Quaternion cRot)
        {
            if (!runPicked) PickRunCarry();
            bool on = unit != null && unit.IsRunning && unit.Speed > 2f && !unit.InCover && !unit.Exiting && !WallPose
                      && !Reloading && jabT < 0f && tapT < 0f && aimBlend < 0.5f;
            runBlend = Mathf.SmoothDamp(runBlend, on ? 1f : 0f, ref runVel, on ? 0.18f : 0.1f);
            if (runBlend < 0.001f) return;
            var s = RunPoses[(int)runCarry];
            float step = animator.GetCurrentAnimatorStateInfo(0).normalizedTime * Mathf.PI * 2f;   // cevrimde iki adim
            Vector3 off = s.offset + new Vector3(Mathf.Sin(step) * s.bob * 0.6f, Mathf.Sin(step * 2f) * s.bob, 0f);
            Quaternion rot = Quaternion.Euler(s.euler.x + Mathf.Sin(step * 2f + 0.8f) * s.sway, s.euler.y + Mathf.Sin(step) * s.sway, 0f);
            cPos = Vector3.Lerp(cPos, body + carry * off, runBlend);
            cRot = Quaternion.Slerp(cRot, carry * rot, runBlend);
        }

        /// <summary>Tek elle kosuda sol el silahi birakir, kosu klibindeki gibi sallanir.</summary>
        void ReleaseLeft()
        {
            float f = FreeLeft;
            if (f < 0.001f) return;
            animator.SetIKPositionWeight(left.goal, ikWeight * (1f - f));
            animator.SetIKRotationWeight(left.goal, ikWeight * (1f - f));
            animator.SetIKHintPositionWeight(AvatarIKHint.LeftElbow, ikWeight * 0.8f * (1f - f));
            left.hasGoal = false;   // el hedefe tam gitmedi: bilek ayari bu kareden olculmesin
        }
    }
}
