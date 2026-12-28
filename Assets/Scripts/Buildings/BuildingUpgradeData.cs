using System;
using UnityEngine;

namespace HordeDefence.Buildings
{
    public enum BuildingType { None, Barracks, Civilian, Technology }

    /// <summary>Bir bina yukseltmesinin tanimi: ne ise yarar ve binaya hangi parcalar takilir. Yeni tur = yeni asset, kod gerekmez.</summary>
    [CreateAssetMenu(menuName = "HordeDefence/Bina Yukseltmesi")]
    public class BuildingUpgradeData : ScriptableObject
    {
        public BuildingType type;
        public string title;
        [TextArea] public string description;
        public Color color = Color.white;
        [Tooltip("Menudeki kart resmi")] public Texture picture;
        [Header("Etki")]
        public int soldierCapacity;
        public int civilianCapacity;
        public bool unlocksTechnology;

        [Header("Cepheden sarkan afis")]
        public GameObject banner;
        [Tooltip("Afis modelinin boyu ve eni (m)")] public Vector2 bannerSize = new Vector2(3, 7);
        [Header("Pencereler")]
        public GameObject[] windowPeople;
        [Tooltip("Pencerenin arkasina konan isikli oda")] public Material windowRoom;
        [Range(0, 1)] public float windowShare = 0.7f;
        public int maxWindows = 9;

        [Serializable]
        public class RoofPart
        {
            public GameObject prefab;
            [Tooltip("Catida kapladigi alan (m): cephe boyunca, iceri dogru")] public Vector2 size = new Vector2(2, 2);
            public int count = 1;
            [Tooltip("Sokaga bakan kenara yakin dursun (yoksa ortaya)")] public bool nearStreet = true;
            [Tooltip("Yer yoksa bu olcege kadar kucultulur")] public float minScale = 0.75f;
        }
        [Header("Cati (onem sirasiyla)")]
        public RoofPart[] roof;
    }
}
