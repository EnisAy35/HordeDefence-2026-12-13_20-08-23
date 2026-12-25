using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>Tirmanma merdiveni. Kok alt basamagin hizasinda, yerde; forward = tirmananin baktigi yon. NavMeshLink ayni nesnede (alan: Ladder).</summary>
    public class Ladder : MonoBehaviour
    {
        /// <summary>NavMesh alani: yalniz askerler kullanir.</summary>
        public const int Area = 3;
        [Tooltip("Ust platformun yerden yuksekligi (m)")] public float height = 5.2f;
        [Tooltip("Ilk basamak ve basamak araligi (m)")] public float firstRung = 0.32f, spacing = 0.3f;
        [Tooltip("Tirmanirken govdenin basamaklara uzakligi (m)")] public float bodyGap = 0.42f;
        [Tooltip("Ustte inilen yerin basamaklardan iceri uzakligi (m)")] public float topIn = 0.6f;
        [System.NonSerialized] public LadderClimber user;

        /// <summary>Govdenin merdivendeki yeri (y: yerden yukseklik).</summary>
        public Vector3 BodyAt(float y) => transform.position - transform.forward * bodyGap + Vector3.up * y;
        public Vector3 Top => transform.position + transform.forward * topIn + Vector3.up * height;
        public Vector3 Bottom => transform.position - transform.forward * (bodyGap + 0.35f);
    }
}
