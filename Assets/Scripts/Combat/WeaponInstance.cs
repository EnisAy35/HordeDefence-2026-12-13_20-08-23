using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Sahnedeki silah: veri (WeaponData), ek yuvalari ve sarjor degistirmede oynayan parcalar.
    /// Yuva baglanti noktalari (Slot_*) ve varsayilan ekler (Att_*) Blender'dan ayri parca olarak gelir;
    /// Equip bir ek takar (varsayilani gizler), Unequip varsayilana doner, Recalc degerleri yeniden hesaplar.
    /// Tum noktalar silah uzayinda: sag +X, ust +Y, namlu +Z.
    /// </summary>
    public class WeaponInstance : MonoBehaviour
    {
        [System.Serializable]
        public class Slot
        {
            public AttachmentSlot slot;
            [Tooltip("Ekin takildigi nokta")] public Transform mount;
            [Tooltip("Modelle gelen varsayilan ek (yoksa bos)")] public GameObject defaultPart;
            public AttachmentData equipped;
            [System.NonSerialized] public GameObject spawned;
        }

        public WeaponData data;
        public List<Slot> slots = new List<Slot>();

        [Header("Sarjor degistirme parcalari")]
        [Tooltip("Sarjor (ya da M249'da cephane kutusu); orijini yuvaya oturma noktasi")]
        public Transform magazine;
        [Tooltip("Besleme kapagi (M249); orijini mentese")]
        public Transform feedCover;

        [Tooltip("Atista oynayan parcalar (surgu, tetik, serit...); bos olabilir")] public WeaponMotion motion;

        [Header("El noktalari (silah uzayi)")]
        public Vector3 magGrip;
        public Vector3 boltCatch, charge, chargeBack;
        public Vector3 coverLatch, coverFront, feedTray;

        public WeaponStats Stats { get; private set; }
        public event System.Action StatsChanged;

        void Awake() => Recalc();

        public Slot Find(AttachmentSlot s)
        {
            foreach (var sl in slots) if (sl.slot == s) return sl;
            return null;
        }

        /// <summary>Eki takar; uyumsuzsa ya da yuva yoksa false.</summary>
        public bool Equip(AttachmentData a)
        {
            if (a == null || !a.FitsWeapon(data)) return false;
            var sl = Find(a.slot);
            if (sl == null || sl.mount == null) return false;
            if (sl.spawned != null) Destroy(sl.spawned);
            if (sl.defaultPart != null) sl.defaultPart.SetActive(false);
            if (a.prefab != null) sl.spawned = Instantiate(a.prefab, sl.mount, false);
            sl.equipped = a;
            Recalc();
            return true;
        }

        public void Unequip(AttachmentSlot s)
        {
            var sl = Find(s);
            if (sl == null) return;
            if (sl.spawned != null) Destroy(sl.spawned);
            sl.spawned = null; sl.equipped = null;
            if (sl.defaultPart != null) sl.defaultPart.SetActive(true);
            Recalc();
        }

        public void Recalc()
        {
            if (data == null) return;
            var s = WeaponStats.From(data);
            foreach (var sl in slots) if (sl.equipped != null) sl.equipped.Apply(ref s);
            Stats = s;
            StatsChanged?.Invoke();
        }
    }
}
