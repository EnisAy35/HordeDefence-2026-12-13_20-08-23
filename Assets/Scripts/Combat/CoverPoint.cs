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

        public CoverHeight height = CoverHeight.Low;
        [Tooltip("Su an bu noktayi tutan asker (bos ise null)")]
        public UnitController occupant;

        [Tooltip("Yandan bakma: askerin sola / saga kayacagi mesafe (m). 0 = o taraftan bakamaz")]
        public float peekLeft, peekRight;
        [Tooltip("Kose siperi: asker comelerek bekler ve comelmis halde yandan egilip bakar")]
        public bool crouch;
        [Tooltip("Alcak siper diz boyu (kum torbasi ~0.8 m): asker diz cokup ustunden ates eder. Kapali ise ayakta ates eder (korkuluk ~1.1 m)")]
        public bool kneelFire;
        /// <summary>Askerin bu siperde nisan alirken diz cokup cokmeyecegi.</summary>
        public bool KneelFire => height == CoverHeight.Low && kneelFire;
        /// <summary>Askerin bu siperde saklanirken comelip comelmeyecegi.</summary>
        public bool HidesCrouched => height == CoverHeight.Low || crouch;

        public bool IsFree => occupant == null;
        public bool CanPeek => peekLeft > 0f || peekRight > 0f;
        public Vector3 Facing => transform.forward;

        void OnEnable() => All.Add(this);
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
