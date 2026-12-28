using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Silahin oynayan parcalari: her atista surgu gidip gelir, tetik cekilir, kapak acilir, serit bir fisek ilerler; sarjor bitince surgu geride kalir.
    /// Kurma kolunu sarjor degistirme animasyonu surer (Pull). Hareketsizken hicbir is yapmaz.
    /// </summary>
    public class WeaponMotion : MonoBehaviour
    {
        public enum Kind { Bolt, Trigger, DustCover, Belt, Charge }
        [System.Serializable]
        public class Part
        {
            public Kind kind; public Transform part;
            [Tooltip("Gidis yolu (silah uzayi, m)")] public Vector3 travel;
            [Tooltip("Donus (silah uzayi, derece)")] public Vector3 turn;
            [System.NonSerialized] public Vector3 pos, step; [System.NonSerialized] public Quaternion rot, axes; [System.NonSerialized] public float now;
        }
        public Part[] parts = System.Array.Empty<Part>();
        [Tooltip("Surgunun bir gidis gelisi (sn)")] public float cycle = 0.075f;

        float shot = 1f, trigger, pull; bool locked, opened;

        void Awake() { foreach (var p in parts) { p.pos = p.part.localPosition; p.rot = p.part.localRotation; p.axes = Quaternion.Inverse(p.part.parent.rotation) * transform.rotation; p.step = p.part.parent.InverseTransformVector(transform.TransformVector(p.travel)); } enabled = false; }

        /// <summary>Bir atis. last: sarjordeki son fisek (surgu geride kalir).</summary>
        public void Shot(bool last) { shot = 0f; trigger = 0.12f; locked = last; opened = true; enabled = true; }
        /// <summary>Yeni sarjor takildi, surgu serbest.</summary>
        public void Release() { if (!locked) return; locked = false; enabled = true; }
        /// <summary>Kurma kolu: 0 yerinde, 1 tam geride.</summary>
        public void Pull(float k) { if (Mathf.Approximately(k, pull)) return; pull = k; enabled = true; }

        void Update()
        {
            float dt = Time.deltaTime; bool busy = false;
            shot = Mathf.Min(1f, shot + dt / cycle); trigger -= dt;
            // hizli geri, yayla biraz yavas ileri
            float back = shot < 0.4f ? shot / 0.4f : locked ? 1f : 1f - (shot - 0.4f) / 0.6f;
            foreach (var p in parts)
            {
                float goal = p.kind switch { Kind.Bolt => Mathf.Max(back, pull), Kind.Trigger => trigger > 0f ? 1f : 0f, Kind.DustCover => opened ? 1f : 0f, Kind.Belt => shot < 1f ? shot : 0f, _ => pull };
                p.now = p.kind is Kind.Bolt or Kind.Belt or Kind.Charge ? goal : Mathf.MoveTowards(p.now, goal, dt * 14f);
                p.part.localPosition = p.pos + p.step * p.now; p.part.localRotation = p.axes * Quaternion.Euler(p.turn * p.now) * Quaternion.Inverse(p.axes) * p.rot;
                busy |= p.now != goal;
            }
            if (!busy && shot >= 1f && trigger <= 0f) enabled = false;
        }
    }
}
