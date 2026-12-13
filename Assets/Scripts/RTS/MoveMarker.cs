using UnityEngine;

namespace HordeDefence.RTS
{
    /// <summary>Sag tikla verilen hedefte kisa sure buyuyup kaybolan halka.</summary>
    public class MoveMarker : MonoBehaviour
    {
        public float life = 0.6f;
        LineRenderer line;
        Material mat;
        float t;
        Color baseColor;

        public static void Spawn(Vector3 at, Color color)
        {
            var go = new GameObject("MoveMarker");
            go.transform.position = at + Vector3.up * 0.05f;
            var lr = go.AddComponent<LineRenderer>();
            RingUtil.Build(lr, 0.45f, 0.05f, color);
            go.AddComponent<MoveMarker>().baseColor = color;
        }

        void Awake()
        {
            line = GetComponent<LineRenderer>();
            mat = line.material;   // ornek basina kopya: renk/solma icin
        }

        void Update()
        {
            t += Time.deltaTime / life;
            float s = Mathf.Lerp(1.4f, 0.4f, t);
            transform.localScale = new Vector3(s, s, 1);
            var c = baseColor; c.a = 1f - t;
            mat.SetColor("_BaseColor", c);
            if (t >= 1f) { Destroy(mat); Destroy(gameObject); }
        }
    }

    public static class RingUtil
    {
        static Material shared;

        public static void Build(LineRenderer lr, float radius, float width, Color color, int segments = 40)
        {
            if (shared == null)
            {
                shared = new Material(Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Sprites/Default"));
                shared.SetFloat("_Surface", 1f); // transparent
                shared.SetFloat("_Blend", 0f);
                shared.SetOverrideTag("RenderType", "Transparent");
                shared.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
                shared.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
                shared.SetInt("_ZWrite", 0);
                shared.SetFloat("_Cull", 0f);
                shared.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                shared.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent;
            }
            lr.sharedMaterial = shared;
            lr.useWorldSpace = false;
            lr.loop = true;
            lr.widthMultiplier = width;
            lr.startColor = lr.endColor = color;
            lr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            lr.receiveShadows = false;
            lr.alignment = LineAlignment.TransformZ;
            lr.positionCount = segments;
            for (int i = 0; i < segments; i++)
            {
                float a = i * Mathf.PI * 2f / segments;
                lr.SetPosition(i, new Vector3(Mathf.Cos(a) * radius, Mathf.Sin(a) * radius, 0));
            }
            lr.transform.localRotation = Quaternion.Euler(-90, 0, 0);   // yatay, yuz yukari
        }
    }
}
