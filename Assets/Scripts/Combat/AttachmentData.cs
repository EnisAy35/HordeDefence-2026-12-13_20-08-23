using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Takilabilir silah eki (nisangah, namlu ucu, tutamak, lazer, genis sarjor...).
    /// Henuz oyunda ekler secilmiyor: bu tanim ve WeaponInstance.Equip ileride ozellestirme ekrani icin hazir.
    /// </summary>
    [CreateAssetMenu(menuName = "HordeDefence/Silah Eki", fileName = "AT_Attachment")]
    public class AttachmentData : ScriptableObject
    {
        public string displayName;
        public AttachmentSlot slot;
        [Tooltip("Yuvanin baglanti noktasina (Slot_*) takilan model; orijini baglanti noktasi")]
        public GameObject prefab;
        [Tooltip("Bos = her silaha uyar; yoksa WeaponData.displayName listesi")]
        public string[] compatibleWeapons;

        [Header("Etkiler (carpan / ek)")]
        public float rangeMul = 1f;
        public float damageMul = 1f;
        public float accuracyMul = 1f;
        public float recoilMul = 1f;
        public float reloadTimeMul = 1f;
        public int magazineBonus;

        public bool FitsWeapon(WeaponData w)
        {
            if (compatibleWeapons == null || compatibleWeapons.Length == 0 || w == null) return true;
            foreach (var n in compatibleWeapons) if (n == w.displayName) return true;
            return false;
        }

        public void Apply(ref WeaponStats s)
        {
            s.range *= rangeMul;
            s.damage *= damageMul;
            s.accuracyNear = Mathf.Clamp01(s.accuracyNear * accuracyMul);
            s.accuracyFar = Mathf.Clamp01(s.accuracyFar * accuracyMul);
            s.recoil *= recoilMul;
            s.reloadTime *= reloadTimeMul;
            s.magazineSize = Mathf.Max(1, s.magazineSize + magazineBonus);
        }
    }
}
