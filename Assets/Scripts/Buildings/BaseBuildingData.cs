using System;
using UnityEngine;

namespace HordeDefence.Buildings
{
    /// <summary>Us alanina dikilebilen bina ve urettikleri. Yeni bina = yeni asset.</summary>
    [CreateAssetMenu(menuName = "HordeDefence/Us Binasi")]
    public class BaseBuildingData : ScriptableObject
    {
        public string title;
        [TextArea] public string description;
        public Texture picture;
        public BaseBuilding prefab;
        [Tooltip("Kapladigi alan (m): en, derinlik")] public Vector2 size = new Vector2(7, 6);
        [Tooltip("Kapinin onunde bos kalmasi gereken derinlik (m)")] public float exitClear = 2.5f;
        public float buildTime = 12f;

        [Serializable]
        public class Product
        {
            public string title;
            [TextArea] public string description;
            public Texture picture;
            public GameObject prefab;
            public float time = 10f;
            [Tooltip("Asker yerinden kac kisi harcar (arac: 0)")] public int soldiers = 1;
        }
        public Product[] products = new Product[0];
        public int maxQueue = 5;
    }
}
