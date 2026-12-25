// Isik gecisi: noise dokulari, alacakaranlik gokyuzu, gokyuzu isigi, yansima probe'lari, bulut golgesi, golgeli ates.
// Hicbir nesnenin yerini degistirmez; tekrar calistirilabilir.  unity command script run --file Tools/Unity/SceneLighting.cs --entry SceneLighting.Apply
using System.IO; using System.Linq; using UnityEditor; using UnityEditor.SceneManagement; using UnityEngine; using UnityEngine.Rendering; using UnityEngine.Rendering.Universal; using HordeDefence.Visuals;
public static class SceneLighting
{
    const string Tex = "Assets/Art/Textures/Noise/", Env = "Assets/Art/Materials/Environment/";

    public static string Apply()
    {
        if (Application.isPlaying) return "HATA: once Play'den cik";
        Textures(); Sky(); Ground(); Sun(); Fires(); Pipeline(); var s = Probes();
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene()); EditorSceneManager.SaveOpenScenes(); AssetDatabase.SaveAssets();
        return "TAMAM " + s;
    }

    // ---- procedural noise: dikissiz (periyodik) Perlin fBm, sirt, Voronoi
    static float Grad(int x, int y, int per, int seed, float dx, float dy)
    {
        x = (x % per + per) % per; y = (y % per + per) % per; uint h = (uint)(x * 374761393 + y * 668265263 + seed * 1274126177); h = (h ^ (h >> 13)) * 1274126177u; h ^= h >> 16;
        float a = h / 4294967295f * Mathf.PI * 2; return Mathf.Cos(a) * dx + Mathf.Sin(a) * dy;
    }
    static float Perlin(float x, float y, int per, int seed)
    {
        int i = Mathf.FloorToInt(x), j = Mathf.FloorToInt(y); float u = x - i, v = y - j, a = u * u * u * (u * (u * 6 - 15) + 10), b = v * v * v * (v * (v * 6 - 15) + 10);
        return Mathf.Lerp(Mathf.Lerp(Grad(i, j, per, seed, u, v), Grad(i + 1, j, per, seed, u - 1, v), a), Mathf.Lerp(Grad(i, j + 1, per, seed, u, v - 1), Grad(i + 1, j + 1, per, seed, u - 1, v - 1), a), b);
    }
    static float Fbm(float x, float y, int per, int oct, int seed, bool ridge = false)
    {
        float s = 0, w = .5f, t = 0; for (int o = 0; o < oct; o++) { float n = Perlin(x * per, y * per, per, seed + o); s += (ridge ? 1 - Mathf.Abs(n) * 2.6f : n * 1.5f + .5f) * w; t += w; w *= .5f; per *= 2; }
        return Mathf.Clamp01(s / t);
    }
    static float Cell(float x, float y, int per, int seed)
    {
        x *= per; y *= per; int i = Mathf.FloorToInt(x), j = Mathf.FloorToInt(y); float best = 9;
        for (int a = -1; a <= 1; a++) for (int b = -1; b <= 1; b++) { float px = i + a + .5f + Grad(i + a, j + b, per, seed, .45f, 0), py = j + b + .5f + Grad(i + a, j + b, per, seed + 7, .45f, 0); best = Mathf.Min(best, (px - x) * (px - x) + (py - y) * (py - y)); }
        return Mathf.Clamp01(Mathf.Sqrt(best));
    }
    static void Textures()
    {
        Directory.CreateDirectory(Tex);
        Save("T_HDNoise.png", 512, (x, y) => new Color(Fbm(x, y, 4, 5, 11), Fbm(x, y, 5, 4, 31, true), Cell(x, y, 12, 51), Fbm(x, y, 16, 4, 71)));
        Save("T_CloudCookie.png", 256, (x, y) => { float n = Fbm(x, y, 2, 4, 91) * .75f + Fbm(x, y, 5, 3, 97) * .25f, k = Mathf.Lerp(.52f, 1, Mathf.SmoothStep(0, 1, Mathf.InverseLerp(.40f, .56f, n))); return new Color(k, k, k, k); });
    }
    static void Save(string name, int n, System.Func<float, float, Color> f)
    {
        if (File.Exists(Tex + name)) return;      // yeniden uretmek icin dosyayi sil
        var t = new Texture2D(n, n, TextureFormat.RGBA32, false, true); var px = new Color[n * n]; for (int y = 0; y < n; y++) for (int x = 0; x < n; x++) px[y * n + x] = f((x + .5f) / n, (y + .5f) / n);
        t.SetPixels(px); File.WriteAllBytes(Tex + name, t.EncodeToPNG()); Object.DestroyImmediate(t); AssetDatabase.ImportAsset(Tex + name);
        var i = (TextureImporter)AssetImporter.GetAtPath(Tex + name); i.sRGBTexture = false; i.alphaIsTransparency = false; i.wrapMode = TextureWrapMode.Repeat; i.mipmapEnabled = true; i.anisoLevel = 4; i.textureCompression = TextureImporterCompression.CompressedHQ; i.SaveAndReimport();
    }
    static Texture2D T(string n) => AssetDatabase.LoadAssetAtPath<Texture2D>(Tex + n);

    static void Sky()
    {
        var m = AssetDatabase.LoadAssetAtPath<Material>(Env + "M_SkyDusk.mat");
        if (m == null) { m = new Material(Shader.Find("HordeDefence/Sky")); AssetDatabase.CreateAsset(m, Env + "M_SkyDusk.mat"); }
        m.SetTexture("_NoiseTex", T("T_HDNoise.png")); EditorUtility.SetDirty(m); RenderSettings.skybox = m;
        // gokyuzu isigi: golgede kalan cepheler siyaha gomulmesin; sicak gunese karsi soguk dolgu
        RenderSettings.ambientMode = AmbientMode.Trilight;
        RenderSettings.ambientSkyColor = new Color(.74f, .84f, 1.14f); RenderSettings.ambientEquatorColor = new Color(.86f, .84f, 1.02f); RenderSettings.ambientGroundColor = new Color(.46f, .37f, .31f);
        RenderSettings.fogColor = new Color(.35f, .305f, .35f); RenderSettings.reflectionIntensity = .9f; DynamicGI.UpdateEnvironment();
    }

    static void Ground()
    {
        foreach (var g in AssetDatabase.FindAssets("t:Material", new[] { Env.TrimEnd('/') }))
        {
            var m = AssetDatabase.LoadAssetAtPath<Material>(AssetDatabase.GUIDToAssetPath(g)); if (m.shader.name != "HordeDefence/Environment") continue;
            float v = m.name switch { "M_Asphalt" => .75f, "M_Sidewalk" => .55f, "M_Concrete" => .5f, "M_Curb" => .4f, "M_Ground" => .7f, "M_Roof" => .6f, _ => m.name.StartsWith("M_Facade") ? .45f : m.name == "M_ControlCenter" ? .4f : 0 };
            m.SetTexture("_NoiseTex", T("T_HDNoise.png")); m.SetFloat("_Vary", v); m.SetFloat("_Ripple", m.GetFloat("_Wet") > 0 ? .3f : 0); EditorUtility.SetDirty(m);
        }
    }

    static void Sun()
    {
        var sun = RenderSettings.sun; sun.cookie = T("T_CloudCookie.png");
        var d = sun.GetComponent<UniversalAdditionalLightData>() ?? sun.gameObject.AddComponent<UniversalAdditionalLightData>(); d.lightCookieSize = new Vector2(70, 70);
        if (!sun.GetComponent<CloudShadows>()) sun.gameObject.AddComponent<CloudShadows>(); EditorUtility.SetDirty(sun); EditorUtility.SetDirty(d);
    }

    static void Fires()
    {
        // yalniz iki yanan araba golge dusurur (nokta isik = 6 golge yuzu); varil atesleri ucuz kalir
        foreach (var l in GameObject.Find("Visuals").GetComponentsInChildren<Light>().Where(l => l.name == "FireLight" && l.range > 10))
        {
            l.shadows = LightShadows.Soft; l.shadowStrength = .8f; l.shadowNearPlane = .3f; l.shadowBias = .08f; l.shadowNormalBias = .5f; l.GetComponent<LightFlicker>().sway = .07f;
            var d = l.GetComponent<UniversalAdditionalLightData>() ?? l.gameObject.AddComponent<UniversalAdditionalLightData>(); var s = new SerializedObject(d); s.FindProperty("m_AdditionalLightsShadowResolutionTier").intValue = 0; s.ApplyModifiedPropertiesWithoutUndo(); EditorUtility.SetDirty(l);
        }
    }

    static void Pipeline()
    {
        // strateji kamerasi yere 25-35 m uzak: ilk dilimler oraya kadar uzanmali, yoksa en keskin harita bosa gider
        var a = (UniversalRenderPipelineAsset)GraphicsSettings.currentRenderPipeline; var s = new SerializedObject(a);
        s.FindProperty("m_Cascade4Split").vector3Value = new Vector3(.30f, .48f, .70f); s.ApplyModifiedPropertiesWithoutUndo(); EditorUtility.SetDirty(a);
    }

    // ---- yansima: birikinti ve camlar gercek sokagi yansitsin (duvarin iki yani icin birer kutu)
    static string Probes()
    {
        var root = GameObject.Find("Visuals").transform; var g = root.Find("Probes"); if (g) Object.DestroyImmediate(g.gameObject);
        g = new GameObject("Probes").transform; g.SetParent(root, false); Directory.CreateDirectory("Assets/Scenes/TestArena");
        var hide = EditorSceneManager.GetActiveScene().GetRootGameObjects().Where(o => o.activeSelf && (o.name.StartsWith("Squad") || o.name == "Units" || o.name == "Zombies" || o.name == "HUD")).ToArray(); foreach (var o in hide) o.SetActive(false);
        string r = "";
        try
        {
            foreach (var (n, z0, z1) in new[] { ("Sokak", -66f, 0f), ("Us", 0f, 50f) })
            {
                var p = new GameObject("Probe_" + n).AddComponent<ReflectionProbe>(); p.transform.SetParent(g, false); p.transform.position = new Vector3(0, 3.5f, (z0 + z1) / 2);
                p.mode = ReflectionProbeMode.Custom; p.resolution = 256; p.hdr = true; p.boxProjection = true; p.blendDistance = 3; p.size = new Vector3(32, 30, z1 - z0 + 3); p.center = new Vector3(0, 9, 0); p.nearClipPlane = .3f; p.farClipPlane = 220; p.shadowDistance = 95; p.intensity = 1;
                var s = new SerializedObject(p); s.FindProperty("m_RenderDynamicObjects").boolValue = true; s.ApplyModifiedPropertiesWithoutUndo();
                var path = $"Assets/Scenes/TestArena/Probe_{n}.exr"; bool ok = Lightmapping.BakeReflectionProbe(p, path); p.customBakedTexture = AssetDatabase.LoadAssetAtPath<Cubemap>(path); r += $"{n}:{ok}/{p.customBakedTexture != null} ";
            }
        }
        finally { foreach (var o in hide) o.SetActive(true); }
        return r;
    }
}
