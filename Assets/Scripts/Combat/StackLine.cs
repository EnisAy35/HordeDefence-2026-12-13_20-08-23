using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Duvar dibi dizilme hatti (CQB "stack"): kapi/gecit kenarindan duvar boyunca uzanir.
    /// transform.position = ondeki adamin yeri (gecide en yakin), transform.forward = gecide bakis yonu.
    /// Tim duvara yaslanip tek sira dizilir: ondeki nisanda, digerleri namlu asagi bekler.
    /// </summary>
    public class StackLine : MonoBehaviour
    {
        public static readonly List<StackLine> All = new List<StackLine>();
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { All.Clear(); }

        [Tooltip("Hattin duvar boyunca uzunlugu (m)")]
        public float length = 6f;
        [Tooltip("Iki asker arasi (omuz-sirt) mesafe (m)")]
        public float spacing = 0.8f;

        public Vector3 Facing => transform.forward;
        public int Capacity => Mathf.FloorToInt(length / spacing) + 1;
        public Vector3 Slot(int i) => transform.position - transform.forward * (spacing * i);

        void OnEnable() => All.Add(this);
        void OnDisable() => All.Remove(this);

        /// <summary>Noktanin hatta yatay uzakligi (yukseklik farki fazlaysa sonsuz).</summary>
        public float Distance(Vector3 p)
        {
            if (Mathf.Abs(p.y - transform.position.y) > 1.2f) return float.MaxValue;
            Vector3 a = transform.position, b = Slot(0) - transform.forward * length;
            Vector3 ab = b - a; ab.y = 0f;
            Vector3 ap = p - a; ap.y = 0f;
            float t = Mathf.Clamp01(Vector3.Dot(ap, ab) / Mathf.Max(ab.sqrMagnitude, 1e-4f));
            return (ap - ab * t).magnitude;
        }

        /// <summary>Tiklanan noktaya en yakin hat (maxDistance icinde), yoksa null.</summary>
        public static StackLine Near(Vector3 p, float maxDistance)
        {
            StackLine best = null; float bd = maxDistance;
            foreach (var s in All)
            {
                float d = s.Distance(p);
                if (d < bd) { bd = d; best = s; }
            }
            return best;
        }

        void OnDrawGizmos()
        {
            Gizmos.color = new Color(0.3f, 0.9f, 1f, 0.8f);
            for (int i = 0; i < Capacity; i++) Gizmos.DrawWireSphere(Slot(i) + Vector3.up * 0.1f, 0.2f);
            Gizmos.DrawLine(transform.position + Vector3.up * 0.1f, transform.position + Vector3.up * 0.1f + transform.forward * 0.8f);
        }
    }
}
