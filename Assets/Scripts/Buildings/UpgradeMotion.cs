using UnityEngine;

namespace HordeDefence.Buildings
{
    /// <summary>Donen radar canagi ve yanip sonen lamba.</summary>
    public class UpgradeMotion : MonoBehaviour
    {
        [Tooltip("Derece / saniye")] public float spin = 40f;
        public Light blink;
        public float blinkPeriod = 1.6f;
        float intensity;

        void Awake() { if (blink != null) intensity = blink.intensity; }

        void Update()
        {
            if (spin != 0f) transform.Rotate(0f, spin * Time.deltaTime, 0f, Space.Self);
            if (blink != null) blink.intensity = intensity * Mathf.SmoothStep(0f, 1f, Mathf.PingPong(Time.time * 2f / blinkPeriod, 1f) * 3f - 1.5f);
        }
    }
}
