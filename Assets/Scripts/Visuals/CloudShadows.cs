using UnityEngine;
using UnityEngine.Rendering.Universal;

namespace HordeDefence.Visuals
{
    /// <summary>Gunesin bulut golgesi dokusunu (light cookie) ruzgarla yavasca kaydirir.</summary>
    [RequireComponent(typeof(UniversalAdditionalLightData))]
    public class CloudShadows : MonoBehaviour
    {
        [Tooltip("Ruzgar (m/s, isik duzleminde)")] public Vector2 wind = new(0.9f, 0.35f);
        UniversalAdditionalLightData data;
        Vector2 at;

        void Awake() { data = GetComponent<UniversalAdditionalLightData>(); at = data.lightCookieOffset; }

        void Update()
        {
            at += wind * Time.deltaTime;
            var size = data.lightCookieSize;
            at.x = Mathf.Repeat(at.x, size.x); at.y = Mathf.Repeat(at.y, size.y);
            data.lightCookieOffset = at;
        }
    }
}
