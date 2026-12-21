using System.Collections.Generic;
using HordeDefence.Units;
using UnityEngine;

namespace HordeDefence.Combat
{
    public enum CoverHeight
    {
        /// <summary>Alcak siper (parapet, kum torbasi): comelince korunur, ayaga kalkip uzerinden ates eder.</summary>
        Low,
        /// <summary>Yuksek siper (mazgal disi, beton): ayakta korunur, yandan egilip ates eder.</summary>
        High
    }

    /// <summary>
    /// Askerin siper alabilecegi nokta. Ileri yonu (transform.forward) tehdit yonudur.
    /// Siper sistemi (Men of War tarzi) bu noktalari kullanacak: sag tikla siperin yanina gonderilen asker
    /// en yakin bos noktaya oturur, yonunu tehdide cevirir ve siper yuksekligine gore durus secer.
    /// </summary>
    public class CoverPoint : MonoBehaviour
    {
        public static readonly List<CoverPoint> All = new List<CoverPoint>();
        // Domain reload kapali (hizli Play): statik liste onceki oturumdan kalmasin
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { All.Clear(); }

        [Tooltip("Yalnizca onunde olculebilir bir engel yoksa kullanilir; normalde boy oyunda olculur")]
        public CoverHeight height = CoverHeight.Low;
        [Tooltip("Su an bu noktayi tutan asker (bos ise null)")]
        public UnitController occupant;

        [Tooltip("Yandan bakma: askerin sola / saga kayacagi mesafe (m). 0 = o taraftan bakamaz. Ikisi de 0 ise yuksek siperde kenarlar olculur")]
        public float peekLeft, peekRight;
        [Tooltip("Kose siperi: asker comelerek bekler ve comelmis halde yandan egilip bakar")]
        public bool crouch;

        // ---- siperin sekline gore durus: engel olculur, silahin ustunden cikabildigi en alcak durus secilir:
        // diz cok -> dizde biraz dikel -> ayakta dizleri kir -> tam ayakta -> (hicbiri yetmezse) yandan bak
        const float KneelLine = 0.80f, StandLine = 1.42f;      // nisanda silah hattinin yerden yuksekligi (olculdu)
        const float Clearance = 0.10f;                         // silah hatti ile siper ustu arasi pay (el kundagi, iki ayak)
        const float KneelRaiseMax = 0.16f, StandDropMax = 0.30f;
        const float StandTopMax = 1.30f;                       // bundan yuksegin ustunden rahat ates edilemez: yandan bakilir
        const float ScanStep = 0.03f;

        bool measured, low, overlook;
        float top, autoLeft, autoRight;

        void Ensure() { if (!measured) Measure(); }
        /// <summary>Olculen siper yuksekligi (m, askerin bastigi yerden).</summary>
        public float Top { get { Ensure(); return top; } }
        /// <summary>Ustunden ates edilebilen siper (yoksa yandan bakilir).</summary>
        public bool IsLow { get { Ensure(); return low; } }
        /// <summary>Askerin bu siperde nisan alirken diz cokup cokmeyecegi. Onu ucurumsa (sur ustu) asagiyi gormek icin ayakta durur.</summary>
        public bool KneelFire => IsLow && !overlook && top + Clearance <= KneelLine + KneelRaiseMax;
        /// <summary>Nisanda govdenin dikey kaymasi (m): dizde + dikelme, ayakta - alcalma. Silah siperin hemen ustunde kalir.</summary>
        public float AimShift => !IsLow || overlook ? 0f
            : KneelFire ? Mathf.Max(0f, top + Clearance - KneelLine)
            : -Mathf.Clamp(StandLine - (top + Clearance), 0f, StandDropMax);
        /// <summary>Askerin bu siperde saklanirken comelip comelmeyecegi.</summary>
        public bool HidesCrouched => IsLow || crouch;

        public bool IsFree => occupant == null;
        public float PeekLeft { get { Ensure(); return Side(peekLeft, autoLeft); } }
        public float PeekRight { get { Ensure(); return Side(peekRight, autoRight); } }
        /// <summary>Elle verilen taraflar secilidir, mesafe olculenden kisa kalmaz; hic verilmemisse olculen kullanilir.</summary>
        float Side(float authored, float auto) => peekLeft <= 0f && peekRight <= 0f ? auto : authored > 0f ? Mathf.Max(authored, auto) : 0f;
        public bool CanPeek => PeekLeft > 0f || PeekRight > 0f;
        public Vector3 Facing => transform.forward;

        /// <summary>Onundeki engelin boyunu, arkasindaki zemini ve (yuksekse) bakilabilecek kenarlarini olcer. Siper emrinde yenilenir.</summary>
        public void Measure()
        {
            measured = true;
            top = 0f;
            foreach (float side in new[] { -0.2f, 0f, 0.15f, 0.3f }) top = Mathf.Max(top, TopAt(side));
            low = top > 0f ? top <= StandTopMax : height == CoverHeight.Low;
            Vector3 beyond = transform.position + Facing * 2.2f + Vector3.up * 1.5f;
            overlook = !Blocked(beyond, Vector3.down, 2.5f);   // 1 m'den derin dusus
            autoLeft = autoRight = 0f;
            if (low) return;
            autoLeft = SideOpening(-1); autoRight = SideOpening(1);
        }

        /// <summary>Yandaki bir hatta engelin ust yuzu: ilk engelden sonra 30 cm bosluk varsa orada biter (ustu acik).</summary>
        float TopAt(float side)
        {
            Vector3 o = transform.position + transform.right * side;
            float t = 0f;
            for (float h = 0.2f; h < 2.2f; h += ScanStep)
            {
                if (Blocked(o + Vector3.up * h, Facing, 1.3f)) t = h + ScanStep;
                else if (t > 0f && h - t > 0.3f) break;
            }
            return t;
        }

        /// <summary>O yana en az ne kadar kayinca ayakta atis hatti aciliyor (m); 0.95 m icinde acilmiyorsa 0.</summary>
        float SideOpening(int side)
        {
            Vector3 right = transform.right * side, up = Vector3.up * Mathf.Min(StandLine, Mathf.Max(0.5f, top - 0.1f));
            for (float d = 0.3f; d <= 0.95f; d += 0.05f)
            {
                Vector3 p = transform.position + right * d;
                if (Blocked(transform.position + up, right, d + 0.25f)) return 0f;   // yan taraf kapali
                if (Blocked(p + up - right * 0.2f, Facing, 1.3f) || Blocked(p + up + right * 0.2f, Facing, 1.3f)) continue;
                return UnityEngine.AI.NavMesh.SamplePosition(p, out var hit, 0.3f, UnityEngine.AI.NavMesh.AllAreas) &&
                       Vector3.ProjectOnPlane(hit.position - p, Vector3.up).magnitude < 0.1f ? d : 0f;
            }
            return 0f;
        }

        static readonly RaycastHit[] hits = new RaycastHit[16];
        /// <summary>Sabit bir engel var mi (birimler, cesetler ve ucan parcalar sayilmaz).</summary>
        static bool Blocked(Vector3 o, Vector3 dir, float len)
        {
            int n = Physics.RaycastNonAlloc(o, dir, hits, len, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var c = hits[i].collider;
                if (c.attachedRigidbody != null && !c.attachedRigidbody.isKinematic) continue;
                var h = c.GetComponentInParent<Health>();
                if (h != null && h.team != Team.Structure) continue;
                return true;
            }
            return false;
        }

        void OnEnable() { All.Add(this); measured = false; }
        void OnDisable() => All.Remove(this);

        /// <summary>Konuma en yakin bos siper noktasi (maxDistance icinde), yoksa null.</summary>
        public static CoverPoint FindNearestFree(Vector3 position, float maxDistance)
        {
            CoverPoint best = null;
            float bestD = maxDistance * maxDistance;
            foreach (var c in All)
            {
                if (!c.IsFree) continue;
                float d = (c.transform.position - position).sqrMagnitude;
                if (d < bestD) { bestD = d; best = c; }
            }
            return best;
        }

        void OnDrawGizmos()
        {
            Gizmos.color = height == CoverHeight.Low ? new Color(0.3f, 0.8f, 1f) : new Color(1f, 0.6f, 0.2f);
            if (!IsFree) Gizmos.color = Color.red;
            var p = transform.position + Vector3.up * 0.05f;
            Gizmos.DrawWireSphere(p, 0.3f);
            Gizmos.DrawLine(p, p + Facing * 0.7f);
            Gizmos.DrawLine(p + Vector3.up * (height == CoverHeight.Low ? 0.9f : 1.7f), p);
            Gizmos.color = Color.yellow;
            if (peekLeft > 0f) Gizmos.DrawLine(p, p - transform.right * peekLeft);
            if (peekRight > 0f) Gizmos.DrawLine(p, p + transform.right * peekRight);
        }
    }
}
