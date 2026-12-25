using UnityEngine;

namespace HordeDefence.Visuals
{
    /// <summary>Ates titremesi ya da bozuk sokak lambasi (kesik kesik). Istege bagli olarak ampulun isimasini da degistirir.</summary>
    [RequireComponent(typeof(Light))]
    public class LightFlicker : MonoBehaviour
    {
        public enum Mode { Fire, BrokenLamp }
        public Mode mode = Mode.Fire;
        [Range(0f, 1f)] public float amount = 0.45f;
        public float speed = 7f;
        [Tooltip("Alev isigi bu kadar metre oynar: golgeler dans eder (0 = sabit)")] public float sway;
        [Tooltip("Birlikte sonen ampul govdesi")] public Renderer bulb;

        static readonly int Emission = Shader.PropertyToID("_EmissionColor");
        Light lamp;
        float baseIntensity, offset;
        Vector3 basePos;
        Color bulbColor;
        MaterialPropertyBlock mpb;

        void Awake()
        {
            lamp = GetComponent<Light>(); baseIntensity = lamp.intensity; offset = Random.value * 100f; basePos = transform.localPosition;
            if (bulb != null && bulb.sharedMaterial != null && bulb.sharedMaterial.HasProperty(Emission))
            {
                bulbColor = bulb.sharedMaterial.GetColor(Emission); mpb = new MaterialPropertyBlock();
            }
        }

        void Update()
        {
            float t = Time.time * speed + offset, k;
            if (mode == Mode.Fire) k = 1f - amount * Mathf.PerlinNoise(t, 0.3f) - amount * 0.4f * Mathf.PerlinNoise(t * 2.7f, 7.1f);
            else k = Mathf.PerlinNoise(t * 0.12f, 1.7f) > 0.42f ? 1f - amount * 0.15f * Mathf.PerlinNoise(t * 4f, 2f)
                                                               : (Mathf.PerlinNoise(t * 2.2f, 9f) > 0.5f ? 0.75f : 1f - amount);
            lamp.intensity = baseIntensity * k;
            if (sway > 0f) transform.localPosition = basePos + new Vector3(Mathf.PerlinNoise(t * 0.7f, 3f) - 0.5f, Mathf.PerlinNoise(t * 0.5f, 5f) - 0.5f, Mathf.PerlinNoise(t * 0.6f, 11f) - 0.5f) * (2f * sway);
            if (mpb != null) { mpb.SetColor(Emission, bulbColor * k); bulb.SetPropertyBlock(mpb); }
        }
    }
}
