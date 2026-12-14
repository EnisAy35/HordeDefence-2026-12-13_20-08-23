using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>Sarjor degistirme bicimi: sarjorlu tufek/HMG ya da kapakli serit kutusu (hafif makineli).</summary>
    public enum ReloadStyle { Magazine, BeltBox }

    /// <summary>Takilabilir ek yuvalari (ileride ozellestirme ekrani bunlari doldurur).</summary>
    public enum AttachmentSlot { Optic, Muzzle, Underbarrel, Side, Magazine }

    /// <summary>
    /// Bir silah modelinin temel degerleri (gercek silaha dayali). Ekler bu degerleri
    /// WeaponInstance.Recalc icinde carpanlarla degistirir; UnitCombat hesaplanmis degerleri kullanir.
    /// </summary>
    [CreateAssetMenu(menuName = "HordeDefence/Silah", fileName = "WD_Weapon")]
    public class WeaponData : ScriptableObject
    {
        public string displayName = "M4A1";
        public string caliber = "5.56x45";

        [Header("Ates")]
        public float range = 35f;
        public float damage = 20f;
        [Tooltip("Seri icindeki iki atis arasi (s) = 60 / dakikadaki atis")]
        public float shotInterval = 0.09f;
        public Vector2Int burst = new Vector2Int(3, 4);
        public Vector2 burstPause = new Vector2(0.45f, 0.8f);
        public float accuracyNear = 0.7f, accuracyFar = 0.3f;
        public float recoil = 1f;

        [Header("Cephane")]
        public int magazineSize = 30;
        [Tooltip("Yedek sarjor/kutu sayisi; -1 = sinirsiz")]
        public int spareMagazines = -1;
        [Tooltip("Sarjor varken namluda bir fisek kalir (+1)")]
        public bool chamberRound = true;
        public ReloadStyle reloadStyle = ReloadStyle.Magazine;
        [Tooltip("Dolu/taktik degistirme suresi (s)")]
        public float reloadTime = 2.1f;
        [Tooltip("Bos sarjorde ek sure: surgu birakma / kurma kolu (s)")]
        public float emptyReloadExtra = 0.35f;
        [Tooltip("Hedef yokken bu oranin altinda sarjor degistirir")]
        [Range(0f, 1f)] public float tacticalReloadAt = 0.5f;

        [Header("Ekler")]
        public AttachmentSlot[] slots = { AttachmentSlot.Optic, AttachmentSlot.Muzzle, AttachmentSlot.Underbarrel, AttachmentSlot.Side, AttachmentSlot.Magazine };
    }

    /// <summary>Eklerle hesaplanmis son silah degerleri.</summary>
    [System.Serializable]
    public struct WeaponStats
    {
        public float range, damage, shotInterval, accuracyNear, accuracyFar, recoil, reloadTime, emptyReloadExtra;
        public Vector2Int burst;
        public Vector2 burstPause;
        public int magazineSize;

        public static WeaponStats From(WeaponData d) => new WeaponStats
        {
            range = d.range, damage = d.damage, shotInterval = d.shotInterval, burst = d.burst, burstPause = d.burstPause,
            accuracyNear = d.accuracyNear, accuracyFar = d.accuracyFar, recoil = d.recoil,
            magazineSize = d.magazineSize, reloadTime = d.reloadTime, emptyReloadExtra = d.emptyReloadExtra,
        };
    }
}
