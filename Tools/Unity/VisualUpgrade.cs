// HordeDefence - gorsel katman: PBR materyaller, Blender modelleri, isik/sis/bloom/renk, parcacik, instanced bitki.
//   unity command script run --file Tools/Unity/VisualUpgrade.cs --entry VisualUpgrade.All --timeout 300
// BuildTestArena.All / Scene'den SONRA calistirilir; tekrar calistirilabilir ("Visuals" kokunu silip yeniden kurar).
// Oynanisa dokunmaz: collider, NavMesh ve siper noktalari ayni kalir; kutularin yalniz mesh'i degisir ya da gorseli gizlenir.
using System.Collections.Generic;
using System.IO;
using System.Linq;
using HordeDefence.Visuals;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

public static class VisualUpgrade
{
    const string Tex = "Assets/Art/Textures/Env", Models = "Assets/Art/Models/Env", Fitted = Models + "/Fitted";
    const string EnvMat = "Assets/Art/Materials/Environment", FxMat = "Assets/Art/Materials/Fx", UnitMat = "Assets/Art/Materials/Units";
    static System.Random rng;
    static Transform root;
    static float R(float a, float b) => a + (float)rng.NextDouble() * (b - a);

    public static string All()
    {
        var log = new List<string>();
        Import(); log.Add(Materials()); log.Add(Pipeline());
        Begin();
        log.Add(Swap()); log.Add(Detail()); log.Add(Lighting()); log.Add(Lamps()); log.Add(Particles()); log.Add(Foliage());
        End();
        return string.Join("\n", log);
    }

    /// <summary>Yalniz isik/sis/renk ayari (hizli deneme).</summary>
    public static string Look() { Materials(); var s = Pipeline(); Begin(false); s += "\n" + Lighting(); End(); return s; }

    static void Begin(bool wipe = true)
    {
        rng = new System.Random(23);
        var old = GameObject.Find("Visuals");
        if (old != null && wipe) { Object.DestroyImmediate(old); old = null; }
        root = (old != null ? old : new GameObject("Visuals")).transform;
    }

    static void End()
    {
        AssetDatabase.SaveAssets();
        var sc = EditorSceneManager.GetActiveScene();
        EditorSceneManager.MarkSceneDirty(sc); EditorSceneManager.SaveScene(sc);
    }

    // ------------------------------------------------------------------ dokular ve materyaller
    static void Import()
    {
        foreach (var guid in AssetDatabase.FindAssets("t:Texture2D", new[] { Tex }))
        {
            var path = AssetDatabase.GUIDToAssetPath(guid);
            var ti = (TextureImporter)AssetImporter.GetAtPath(path);
            bool n = path.EndsWith("_Normal.png"), mask = path.EndsWith("_Mask.png");
            var type = n ? TextureImporterType.NormalMap : TextureImporterType.Default;
            if (ti.textureType == type && ti.anisoLevel == 8 && ti.sRGBTexture == !(n || mask)) continue;
            ti.textureType = type; ti.sRGBTexture = !(n || mask); ti.anisoLevel = 8; ti.filterMode = FilterMode.Trilinear;
            ti.wrapMode = TextureWrapMode.Repeat; ti.streamingMipmaps = true;
            ti.SaveAndReimport();
        }
        foreach (var guid in AssetDatabase.FindAssets("t:Model", new[] { Models }))
        {
            var mi = (ModelImporter)AssetImporter.GetAtPath(AssetDatabase.GUIDToAssetPath(guid));
            if (mi.isReadable && mi.materialImportMode == ModelImporterMaterialImportMode.ImportViaMaterialDescription && !mi.importAnimation) continue;
            mi.isReadable = true; mi.importAnimation = false; mi.animationType = ModelImporterAnimationType.None;
            mi.importCameras = mi.importLights = false; mi.importTangents = ModelImporterTangents.None;
            mi.materialImportMode = ModelImporterMaterialImportMode.ImportViaMaterialDescription;   // yalniz yuva adlari icin
            mi.SaveAndReimport();
        }
        foreach (var n in new[] { "T_Smoke", "T_Flame" })
        {
            var ti = AssetImporter.GetAtPath($"{FxMat}/{n}.png") as TextureImporter;
            if (ti == null || ti.alphaIsTransparency) continue;
            ti.alphaIsTransparency = true; ti.wrapMode = TextureWrapMode.Clamp; ti.SaveAndReimport();
        }
    }

    static readonly Dictionary<string, Material> Slot = new Dictionary<string, Material>();

    static Material Get(string path, string shader)
    {
        var m = AssetDatabase.LoadAssetAtPath<Material>(path);
        var sh = Shader.Find(shader);
        if (m == null) { m = new Material(sh); AssetDatabase.CreateAsset(m, path); }
        else if (m.shader != sh) { var c = m.HasProperty("_BaseColor") ? m.GetColor("_BaseColor") : Color.white; m.shader = sh; m.SetColor("_BaseColor", c); }
        m.enableInstancing = true; EditorUtility.SetDirty(m);
        return m;
    }

    /// <summary>Cevre materyali: Blender dokusu + triplanar shader.</summary>
    static Material Env(string name, string tex, float tile, Color c, float smooth, float metal = 0f, float macro = .4f, float grime = 0f,
                        float moss = 0f, float wet = 0f, bool local = false, float normal = 1f)
    {
        var m = Get($"{EnvMat}/M_{name}.mat", "HordeDefence/Environment");
        foreach (var s in new[] { "Albedo", "Normal", "Mask" }) m.SetTexture($"_{s}Tex", AssetDatabase.LoadAssetAtPath<Texture2D>($"{Tex}/T_{tex}_{s}.png"));
        m.SetColor("_BaseColor", c); m.SetFloat("_TileSize", tile); m.SetFloat("_Smoothness", smooth); m.SetFloat("_Metallic", metal);
        m.SetFloat("_Macro", macro); m.SetFloat("_Grime", grime); m.SetFloat("_Moss", moss); m.SetFloat("_Wet", wet);
        m.SetFloat("_ObjectSpace", local ? 1f : 0f); m.SetFloat("_NormalStrength", normal);
        return m;
    }

    static Material Lit(string name, Color c, float smooth, float metal = 0f, Color? emission = null)
    {
        var m = Get($"{EnvMat}/M_{name}.mat", "Universal Render Pipeline/Lit");
        m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", smooth); m.SetFloat("_Metallic", metal);
        if (emission.HasValue)
        {
            m.EnableKeyword("_EMISSION"); m.SetColor("_EmissionColor", emission.Value);
            m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
        }
        return m;
    }

    static string Materials()
    {
        Color C(float r, float g, float b) => new Color(r, g, b);
        Slot.Clear();
        Env("Asphalt", "Asphalt", 3.6f, C(.15f, .15f, .155f), .32f, macro: .55f, wet: 1f, normal: 1.2f);
        Env("RoadPaint", "Asphalt", 3.6f, C(.62f, .6f, .52f), .3f, macro: .6f, wet: .8f);
        Env("Concrete", "Concrete", 3.2f, C(.4f, .39f, .37f), .22f, grime: .55f, moss: .3f, wet: .35f);
        Env("Sidewalk", "Pavers", 3f, C(.4f, .39f, .37f), .24f, macro: .5f, moss: .3f, wet: .6f, normal: 1.1f);
        Env("Curb", "Concrete", 2.2f, C(.5f, .49f, .46f), .2f, grime: .5f, moss: .35f);
        Slot["Steel"] = Env("Steel", "Metal", 1.8f, C(.24f, .25f, .26f), .42f, .75f);
        Slot["Rust"] = Env("Rust", "Metal", 1.1f, C(.32f, .17f, .1f), .22f, .3f, local: true);
        Slot["Olive"] = Env("MilitaryOlive", "Metal", 2.6f, C(.2f, .22f, .13f), .3f, .1f, local: true);
        Slot["Canvas"] = Env("TruckCanvas", "Burlap", .9f, C(.19f, .2f, .12f), .12f, local: true);
        Slot["Sand"] = Env("Sandbag", "Burlap", .55f, C(.42f, .35f, .23f), .1f, macro: .5f, local: true, normal: 1.3f);
        Slot["Wood"] = Env("CrateWood", "Wood", 1f, C(.36f, .25f, .14f), .2f, local: true, normal: 1.2f);
        Env("Facade_Brick", "Brick", 1.6f, C(.36f, .17f, .115f), .2f, macro: .5f, grime: .8f, moss: .1f, normal: 1.2f);
        Env("Facade_Dark", "Brick", 1.6f, C(.2f, .185f, .18f), .2f, macro: .5f, grime: .7f, moss: .1f, normal: 1.2f);
        Env("Facade_Beige", "Plaster", 4.2f, C(.5f, .44f, .34f), .16f, macro: .5f, grime: .9f, normal: 1.2f);
        Env("Facade_Gray", "Plaster", 4.2f, C(.35f, .37f, .38f), .18f, macro: .5f, grime: .8f, normal: 1.2f);
        Env("ControlCenter", "Concrete", 4f, C(.3f, .32f, .33f), .25f, macro: .5f, grime: .5f);
        Env("HelipadDark", "Asphalt", 3.6f, C(.1f, .1f, .105f), .3f, wet: .7f);
        Slot["Trim"] = Env("Trim", "Concrete", 2.4f, C(.46f, .44f, .4f), .18f, macro: .6f, grime: .5f, moss: .2f);
        Slot["Roof"] = Env("Roof", "Asphalt", 3f, C(.17f, .165f, .16f), .25f, macro: .7f, moss: .35f, wet: .9f);
        Slot["Awning"] = Env("Awning", "Burlap", 1f, C(.36f, .07f, .05f), .1f, macro: .6f);
        Slot["Hazard"] = Env("Hazard", "Metal", 1.6f, C(.55f, .38f, .05f), .35f, .1f, local: true);
        Env("Ground", "Ground", 5f, C(.23f, .21f, .15f), .15f, macro: .6f, wet: .2f);
        foreach (var (n, c) in new[] { ("Red", C(.3f, .07f, .045f)), ("Cream", C(.45f, .4f, .3f)), ("Blue", C(.08f, .14f, .2f)), ("Dark", C(.07f, .07f, .075f)), ("Burnt", C(.06f, .045f, .04f)) })
            Env("CarPaint_" + n, "Metal", 2.4f, c, n == "Burnt" ? .12f : .5f, n == "Burnt" ? .1f : .35f, macro: .5f, local: true);
        Slot["Concrete"] = AssetDatabase.LoadAssetAtPath<Material>($"{EnvMat}/M_Concrete.mat");
        Slot["Glass"] = Lit("WindowGlass", C(.025f, .035f, .045f), .9f, .1f);
        Slot["Rubber"] = Lit("Tire", C(.025f, .025f, .025f), .25f);
        Slot["Dark"] = Lit("Dark", C(.012f, .012f, .013f), .3f);
        Slot["Plastic"] = Lit("Plastic", C(.018f, .018f, .022f), .62f);
        Slot["Lamp"] = Lit("LampEmissive", C(1f, .85f, .6f), .5f, 0f, C(1f, .66f, .32f) * 9f);
        Slot["FloodLens"] = Lit("FloodLens", C(.8f, .9f, 1f), .8f, 0f, C(.72f, .86f, 1f) * 7f);
        Slot["WindowLit"] = Lit("WindowLit", C(.2f, .12f, .06f), .8f, 0f, C(1f, .5f, .17f) * 1.5f);
        Slot["WindowCool"] = Lit("WindowCool", C(.06f, .1f, .16f), .8f, 0f, C(.3f, .58f, 1f) * 1.1f);
        Slot["LightRed"] = Lit("LightRed", C(.3f, .02f, .02f), .6f, 0f, C(1f, .06f, .03f) * 5f);
        Lit("SpawnPad", C(.25f, .03f, .03f), .3f, 0f, C(1f, .12f, .08f) * 1.6f);

        Material Leaf(string n, Color c, Color dry, float var, float trans, float wind, float smooth)
        {
            var m = Get($"{EnvMat}/M_{n}.mat", "HordeDefence/Foliage");
            m.SetColor("_BaseColor", c); m.SetColor("_DryColor", dry); m.SetFloat("_Variation", var); m.SetFloat("_Translucency", trans);
            m.SetFloat("_Wind", wind); m.SetFloat("_Smoothness", smooth);
            return m;
        }
        Leaf("Grass", C(.62f, .7f, .55f), C(.95f, .8f, .5f), .6f, .6f, .1f, .15f);
        Leaf("Ivy", C(.65f, .75f, .6f), C(1.1f, .6f, .35f), .5f, .5f, .03f, .3f);
        Leaf("Pine", C(.9f, .95f, .9f), C(1.5f, 1.1f, .7f), .45f, .35f, .35f, .15f);

        // birimler: cilt alti sacilma
        int units = 0;
        foreach (var guid in AssetDatabase.FindAssets("t:Material", new[] { UnitMat }))
        {
            var path = AssetDatabase.GUIDToAssetPath(guid); var n = Path.GetFileNameWithoutExtension(path);
            bool z = n.StartsWith("M_Zombie_");
            if (!z && !n.StartsWith("M_Operator_")) continue;
            var old = AssetDatabase.LoadAssetAtPath<Material>(path); var map = old.GetTexture("_BaseMap");
            var m = Get(path, "HordeDefence/Character");
            m.SetTexture("_BaseMap", map); m.SetFloat("_Smoothness", z ? .2f : .24f); m.SetFloat("_Bump", z ? 1.2f : .9f);
            m.SetColor("_SSSColor", z ? C(.75f, .3f, .16f) : C(1f, .24f, .12f)); m.SetFloat("_SSS", z ? .8f : .45f); m.SetFloat("_Rim", z ? .3f : .5f);
            if (z) m.SetColor("_BaseColor", C(.66f, .65f, .62f));   // acik renk giysiler projektorde patlamasin
            units++;
        }

        // kan golu: isiksiz materyal alacakaranlikta parlar -> isik alan, islak
        var pool = AssetDatabase.LoadAssetAtPath<Material>($"{FxMat}/M_BloodPool.mat");
        if (pool != null)
        {
            var map = pool.GetTexture("_BaseMap"); pool = Get($"{FxMat}/M_BloodPool.mat", "Universal Render Pipeline/Lit");
            pool.SetTexture("_BaseMap", map); pool.SetFloat("_Surface", 1f); pool.SetFloat("_Smoothness", .82f); pool.SetFloat("_ZWrite", 0f);
            pool.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha); pool.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
            // parlama alfa ile solsun: yoksa dokunun saydam koseleri kare olarak parlar
            pool.SetFloat("_BlendModePreserveSpecular", 0f); pool.DisableKeyword("_ALPHAPREMULTIPLY_ON");
            pool.EnableKeyword("_SURFACE_TYPE_TRANSPARENT"); pool.SetOverrideTag("RenderType", "Transparent"); pool.renderQueue = 2950;
        }
        Material Sprite(string n, string tex, Color c, bool add)
        {
            var m = Get($"{FxMat}/{n}.mat", "Universal Render Pipeline/Particles/Unlit");
            m.SetFloat("_Surface", 1f); m.SetFloat("_Blend", add ? 2f : 0f); m.SetFloat("_ZWrite", 0f); m.SetFloat("_Cull", 0f);
            m.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha); m.SetFloat("_DstBlend", (float)(add ? BlendMode.One : BlendMode.OneMinusSrcAlpha));
            m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT"); m.SetOverrideTag("RenderType", "Transparent"); m.renderQueue = 3000;
            m.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture2D>($"{FxMat}/{tex}.png")); m.SetColor("_BaseColor", c);
            return m;
        }
        Sprite("M_SmokePuff", "T_Smoke", C(.2f, .19f, .19f), false);
        Sprite("M_Flame", "T_Flame", C(1f, .62f, .3f) * 5f, true);
        Sprite("M_Ember", "T_SoftDot", C(1f, .42f, .12f) * 7f, true);
        Sprite("M_Dust", "T_SoftDot", C(1f, .78f, .52f) * .9f, true);
        return $"materyal: {Slot.Count} yuva, {units} birim";
    }

    // ------------------------------------------------------------------ boru hatti: golge, SSAO, hacimsel isik
    static string Pipeline()
    {
        var rp = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>("Assets/Settings/PC_RPAsset.asset");
        var so = new SerializedObject(rp);
        so.FindProperty("m_ShadowDistance").floatValue = 95f;
        so.FindProperty("m_MainLightShadowmapResolution").intValue = 4096;
        so.ApplyModifiedPropertiesWithoutUndo();
        rp.cascade4Split = new Vector3(.18f, .38f, .66f);
        EditorUtility.SetDirty(rp);

        var rd = AssetDatabase.LoadAssetAtPath<UniversalRendererData>("Assets/Settings/PC_Renderer.asset");
        var vl = rd.rendererFeatures.OfType<VolumetricLightFeature>().FirstOrDefault();
        if (vl == null)
        {
            vl = ScriptableObject.CreateInstance<VolumetricLightFeature>(); vl.name = "VolumetricLight";
            AssetDatabase.AddObjectToAsset(vl, rd); rd.rendererFeatures.Add(vl);
            AssetDatabase.TryGetGUIDAndLocalFileIdentifier(vl, out _, out long id);
            var rs = new SerializedObject(rd); var map = rs.FindProperty("m_RendererFeatureMap");
            map.arraySize++; map.GetArrayElementAtIndex(map.arraySize - 1).longValue = id;
            rs.ApplyModifiedPropertiesWithoutUndo();
        }
        vl.shader = AssetDatabase.LoadAssetAtPath<Shader>("Assets/Art/Shaders/HDVolumetricLight.shader");
        vl.settings = new VolumetricLightFeature.Settings
        {
            density = .014f, heightFalloff = 8f, ceiling = 28f, maxDistance = 150f, sun = .32f, lights = .75f, anisotropy = .55f, noise = .6f,
            ambient = new Color(.1f, .12f, .17f), steps = 28, downsample = 2
        };
        foreach (var f in rd.rendererFeatures.Where(f => f != null && f.name == "ScreenSpaceAmbientOcclusion"))
        {
            var fs = new SerializedObject(f);
            fs.FindProperty("m_Settings.Intensity").floatValue = 1.4f; fs.FindProperty("m_Settings.Radius").floatValue = .55f;
            fs.ApplyModifiedPropertiesWithoutUndo();
        }
        EditorUtility.SetDirty(vl); EditorUtility.SetDirty(rd); rd.SetDirty();
        return "pipeline: golge 95 m, SSAO, hacimsel isik";
    }

    // ------------------------------------------------------------------ isik, gokyuzu, renk
    static string Lighting()
    {
        // alacakaranlik: alcak sicak gunes + soguk ortam; sokak lambalari ve pencereler one cikar
        var sun = RenderSettings.sun;
        sun.color = new Color(1f, .7f, .44f); sun.intensity = 3.4f; sun.transform.rotation = Quaternion.Euler(33f, 160f, 0f);
        sun.shadowStrength = 1f; sun.shadowBias = .6f; sun.shadowNormalBias = .6f;
        var sky = RenderSettings.skybox;
        sky.SetFloat("_SunSize", .045f); sky.SetFloat("_AtmosphereThickness", 1.55f); sky.SetFloat("_Exposure", .75f);
        sky.SetColor("_SkyTint", new Color(.5f, .47f, .52f)); sky.SetColor("_GroundColor", new Color(.2f, .19f, .2f)); EditorUtility.SetDirty(sky);
        RenderSettings.ambientMode = AmbientMode.Trilight;
        RenderSettings.ambientSkyColor = new Color(.66f, .76f, 1f);
        RenderSettings.ambientEquatorColor = new Color(.62f, .57f, .58f);
        RenderSettings.ambientGroundColor = new Color(.3f, .26f, .23f);
        RenderSettings.reflectionIntensity = .8f;
        RenderSettings.fog = true; RenderSettings.fogMode = FogMode.Linear;
        RenderSettings.fogColor = new Color(.34f, .3f, .32f); RenderSettings.fogStartDistance = 55; RenderSettings.fogEndDistance = 210;

        var p = AssetDatabase.LoadAssetAtPath<VolumeProfile>("Assets/Settings/TestArena_Volume.asset");
        T Fx<T>() where T : VolumeComponent
        {
            if (p.TryGet<T>(out var c)) return c;
            c = p.Add<T>(false); c.name = typeof(T).Name; AssetDatabase.AddObjectToAsset(c, p); return c;
        }
        foreach (var c in p.components) if (c != null && !AssetDatabase.Contains(c)) AssetDatabase.AddObjectToAsset(c, p);
        Fx<Tonemapping>().mode.Override(TonemappingMode.ACES);
        var bl = Fx<Bloom>(); bl.threshold.Override(1.05f); bl.intensity.Override(.75f); bl.scatter.Override(.68f); bl.tint.Override(new Color(1f, .93f, .86f)); bl.highQualityFiltering.Override(true);
        var ca = Fx<ColorAdjustments>(); ca.postExposure.Override(.8f); ca.contrast.Override(8f); ca.saturation.Override(4f);
        var st = Fx<SplitToning>(); st.shadows.Override(new Color(.36f, .47f, .58f)); st.highlights.Override(new Color(.62f, .52f, .42f)); st.balance.Override(8f);
        var smh = Fx<ShadowsMidtonesHighlights>(); smh.shadows.Override(new Vector4(.94f, .99f, 1.08f, .015f)); smh.highlights.Override(new Vector4(1.05f, 1f, .93f, 0f));
        var vg = Fx<Vignette>(); vg.intensity.Override(.24f); vg.smoothness.Override(.55f);
        var fg = Fx<FilmGrain>(); fg.type.Override(FilmGrainLookup.Thin1); fg.intensity.Override(.12f); fg.response.Override(.8f);
        EditorUtility.SetDirty(p);

        foreach (var cam in Object.FindObjectsByType<Camera>(FindObjectsInactive.Include))
        {
            var d = cam.GetUniversalAdditionalCameraData(); d.renderPostProcessing = true;
            d.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing; d.antialiasingQuality = AntialiasingQuality.High; d.dithering = true;
            EditorUtility.SetDirty(d);
        }
        DynamicGI.UpdateEnvironment();
        return "isik: alacakaranlik, bloom, renk";
    }

    // ------------------------------------------------------------------ mesh degisimi (collider ayni kalir)
    static Mesh Src(string rel)
    {
        var go = AssetDatabase.LoadAssetAtPath<GameObject>($"{Models}/{rel}.fbx");
        return go == null ? null : go.GetComponentInChildren<MeshFilter>().sharedMesh;
    }

    static Material[] SlotMats(string rel, Dictionary<string, Material> over = null)
    {
        var mr = AssetDatabase.LoadAssetAtPath<GameObject>($"{Models}/{rel}.fbx").GetComponentInChildren<MeshRenderer>();
        return mr.sharedMaterials.Select(m =>
        {
            var n = m.name.Split('.')[0];
            if (over != null && over.TryGetValue(n, out var o)) return o;
            if (Slot.TryGetValue(n, out var s)) return s;
            Debug.LogWarning($"VisualUpgrade: bilinmeyen yuva {n} ({rel})"); return Slot["Concrete"];
        }).ToArray();
    }

    /// <summary>Metre olculu modeli birim kutu uzayina cevirir: olcekli kutunun MeshFilter'ina takilinca gercek boyutunda gorunur.</summary>
    static Mesh Fit(string rel, Vector3 size, Vector3 offset = default)
    {
        var src = Src(rel); if (src == null) return null;
        if (!AssetDatabase.IsValidFolder(Fitted)) AssetDatabase.CreateFolder(Models, "Fitted");
        string path = $"{Fitted}/{Path.GetFileName(rel)}_{Mathf.RoundToInt(size.x * 100)}x{Mathf.RoundToInt(size.y * 100)}x{Mathf.RoundToInt(size.z * 100)}.asset";
        var m = AssetDatabase.LoadAssetAtPath<Mesh>(path);
        bool make = m == null; if (make) m = new Mesh(); else m.Clear();
        m.indexFormat = src.indexFormat;
        m.vertices = src.vertices.Select(v => new Vector3((v.x - offset.x) / size.x, (v.y - offset.y) / size.y, (v.z - offset.z) / size.z)).ToArray();
        m.normals = src.normals.Select(n => Vector3.Scale(n, size).normalized).ToArray();
        m.subMeshCount = src.subMeshCount;
        for (int i = 0; i < src.subMeshCount; i++) m.SetTriangles(src.GetTriangles(i), i);
        m.RecalculateBounds();
        if (make) AssetDatabase.CreateAsset(m, path); else EditorUtility.SetDirty(m);
        return m;
    }

    static IEnumerable<MeshRenderer> Named(params string[] names) =>
        GameObject.Find("Environment").GetComponentsInChildren<MeshRenderer>(true).Where(r => names.Contains(r.name));

    static void Put(MeshRenderer r, Mesh m, params Material[] mats)
    {
        if (m == null) return;
        r.GetComponent<MeshFilter>().sharedMesh = m;
        if (mats.Length > 0) r.sharedMaterials = mats;
        r.enabled = true; EditorUtility.SetDirty(r);
    }

    static string Swap()
    {
        int n = 0;
        foreach (var r in Named("Sidewalk_L", "Sidewalk_R")) r.sharedMaterial = AssetDatabase.LoadAssetAtPath<Material>($"{EnvMat}/M_Sidewalk.mat");
        foreach (var r in Named("Debris")) { Put(r, Src($"Props/SM_Rubble_0{1 + rng.Next(6)}")); n++; }
        foreach (var r in Named("Sandbag")) { Put(r, Fit($"Props/SM_Sandbag_0{1 + rng.Next(3)}", r.transform.localScale)); n++; }
        foreach (var r in Named("Crate")) { Put(r, Src($"Props/SM_Crate_0{1 + rng.Next(2)}"), SlotMats("Props/SM_Crate_01")); n++; }
        foreach (var r in Named("JerseyBarrier")) { var k = $"Props/SM_Jersey_0{1 + rng.Next(3)}"; Put(r, Fit(k, r.transform.localScale), SlotMats(k)); n++; }
        foreach (var r in Named("Merlon")) { Put(r, Fit("Props/SM_Merlon", r.transform.localScale)); n++; }
        foreach (var r in Named("Merlon_Double")) { Put(r, Fit("Props/SM_MerlonDouble", r.transform.localScale)); n++; }
        foreach (var r in Named("ParapetCap")) { Put(r, Fit("Props/SM_ParapetCap", r.transform.localScale)); n++; }
        foreach (var r in Named("Gate")) { Put(r, Fit("Props/SM_Gate", r.transform.localScale), SlotMats("Props/SM_Gate")); n++; }

        var paints = new[] { "Red", "Cream", "Blue", "Dark", "Burnt", "Red" }.Select(p => AssetDatabase.LoadAssetAtPath<Material>($"{EnvMat}/M_CarPaint_{p}.mat")).ToArray();
        var cars = new[] { "Sedan", "Hatch", "Pickup" }; int ci = 0;
        foreach (var r in Named("Body").Where(b => b.transform.parent.name == "WreckedCar"))
        {
            var k = $"Props/SM_Car_{cars[ci % 3]}"; var paint = paints[(ci * 5 + ci / 3) % paints.Length]; ci++;
            Put(r, Fit(k, r.transform.localScale), SlotMats(k, new Dictionary<string, Material> { ["Paint"] = paint, ["Lamp"] = Slot["Glass"] })); n++;
            foreach (var o in r.transform.parent.GetComponentsInChildren<MeshRenderer>(true)) if (o != r) o.enabled = false;
        }
        var chassis = Named("Chassis").FirstOrDefault(c => c.transform.parent.name == "MilitaryTruck");
        if (chassis != null && Src("Props/SM_MilitaryTruck") != null)
        {
            Put(chassis, Fit("Props/SM_MilitaryTruck", chassis.transform.localScale, chassis.transform.localPosition), SlotMats("Props/SM_MilitaryTruck")); n++;
            foreach (var o in chassis.transform.parent.GetComponentsInChildren<MeshRenderer>(true)) if (o != chassis) o.enabled = false;
        }
        return $"mesh degisimi: {n}";
    }

    static MeshRenderer Place(string rel, Transform parent, Vector3 pos, float yaw = 0f, Dictionary<string, Material> over = null, bool shadows = true, float scale = 1f)
    {
        var mesh = Src(rel); if (mesh == null) return null;
        var go = new GameObject(Path.GetFileName(rel), typeof(MeshFilter), typeof(MeshRenderer));
        go.transform.SetParent(parent, false); go.transform.SetPositionAndRotation(pos, Quaternion.Euler(0, yaw, 0)); go.transform.localScale = Vector3.one * scale;
        go.GetComponent<MeshFilter>().sharedMesh = mesh;
        var r = go.GetComponent<MeshRenderer>(); r.sharedMaterials = SlotMats(rel, over);
        r.shadowCastingMode = shadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
        go.isStatic = true; return r;
    }

    static Transform Group(string n) { var t = new GameObject(n).transform; t.SetParent(root, false); return t; }

    static string Detail()
    {
        int n = 0; var g = Group("Buildings");
        foreach (var r in Named("Building_L", "Building_R"))
        {
            var t = r.transform;
            if (Place($"Buildings/SM_Bld_{t.GetSiblingIndex()}", g, new Vector3(t.position.x, 0, t.position.z), 0, new Dictionary<string, Material> { ["Wall"] = r.sharedMaterial }) != null) n++;
        }
        if (n > 0) foreach (var r in Named("WindowBand")) r.enabled = false;
        var cc = Named("ControlCenter").First();
        var old = cc.transform.Find("SM_ControlCenter"); if (old != null) Object.DestroyImmediate(old.gameObject);
        var cr = Place("Buildings/SM_ControlCenter", g, new Vector3(cc.transform.position.x, 0, cc.transform.position.z), 0, new Dictionary<string, Material> { ["Wall"] = cc.sharedMaterial });
        if (cr != null)
        {
            cr.transform.SetParent(cc.transform, true);   // yikilinca kontrol merkeziyle birlikte kararir
            foreach (var r in Named("CC_Entrance", "CC_Windows")) r.enabled = false;
        }
        // arka plan: sokagin disinda ikinci sira binalar + toprak zemin
        var walls = new[] { "Facade_Brick", "Facade_Dark", "Facade_Beige", "Facade_Gray" }.Select(w => AssetDatabase.LoadAssetAtPath<Material>($"{EnvMat}/M_{w}.mat")).ToArray();
        var back = Group("Backdrop");
        foreach (int s in new[] { -1, 1 })
            for (float z = -70f; z < 70f; z += R(21f, 30f))
                Place($"Buildings/SM_BackBuilding_0{1 + rng.Next(5)}", back, new Vector3(s * R(44f, 54f), -.1f, z), 90 * rng.Next(4), new Dictionary<string, Material> { ["Wall"] = walls[rng.Next(4)] });
        for (float x = -34f; x <= 34f; x += R(22f, 28f))
            Place($"Buildings/SM_BackBuilding_0{1 + rng.Next(5)}", back, new Vector3(x, -.1f, -98f + R(-6f, 6f)), 90 * rng.Next(4), new Dictionary<string, Material> { ["Wall"] = walls[rng.Next(4)] });
        var ground = GameObject.CreatePrimitive(PrimitiveType.Plane); Object.DestroyImmediate(ground.GetComponent<Collider>());
        ground.name = "Ground"; ground.transform.SetParent(back, false); ground.transform.position = new Vector3(0, -.12f, -10f); ground.transform.localScale = new Vector3(50, 1, 50);
        var gr = ground.GetComponent<MeshRenderer>(); gr.sharedMaterial = AssetDatabase.LoadAssetAtPath<Material>($"{EnvMat}/M_Ground.mat"); gr.shadowCastingMode = ShadowCastingMode.Off; ground.isStatic = true;
        var lines = Group("PowerLines");
        foreach (float z in new[] { -47f, -33.5f, -18f }) Place("Buildings/SM_PowerLine", lines, new Vector3(0, 0, z), 0);
        return $"bina ayrintisi: {n}";
    }

    // ------------------------------------------------------------------ sokak lambalari, projektorler
    static Light Spot(Transform parent, Vector3 pos, Vector3 dir, Color c, float intensity, float range, float angle, bool shadows)
    {
        var l = new GameObject("SpotLight").AddComponent<Light>();
        l.transform.SetParent(parent, false); l.transform.SetPositionAndRotation(pos, Quaternion.LookRotation(dir));
        l.type = LightType.Spot; l.color = c; l.intensity = intensity; l.range = range; l.spotAngle = angle; l.innerSpotAngle = angle * .45f;
        l.shadows = shadows ? LightShadows.Soft : LightShadows.None;
        return l;
    }

    static string Lamps()
    {
        var g = Group("Lamps"); int i = 0, lit = 0;
        bool model = Src("Props/SM_StreetLamp") != null;
        foreach (var post in Named("LampPost").OrderBy(p => p.transform.position.z).ToArray())
        {
            float s = Mathf.Sign(post.transform.position.x); var b = new Vector3(post.transform.position.x, 0, post.transform.position.z); i++;
            bool dead = i % 5 == 0;
            Renderer bulb = null;
            if (model) bulb = Place("Props/SM_StreetLamp", g, b, s > 0 ? 180f : 0f, dead ? new Dictionary<string, Material> { ["Lamp"] = Slot["Glass"] } : null);
            if (dead) continue;
            var l = Spot(g, b + new Vector3(-s * 1.33f, 5.85f, 0), new Vector3(-s * .06f, -1f, 0), new Color(1f, .66f, .33f), 95f, 13f, 104f, false);
            if (i % 5 == 2) { var f = l.gameObject.AddComponent<LightFlicker>(); f.mode = LightFlicker.Mode.BrokenLamp; f.amount = .95f; }
            lit++;
        }
        if (model) foreach (var r in Named("LampPost", "LampArm", "LampHead")) r.enabled = false;
        // duvar projektorleri: zombi tarafini tarar, golgeli (hacimsel isikta huzme verir)
        var floods = Named("FloodLight").ToArray();
        foreach (var pole in Named("FloodPole"))
        {
            float s = Mathf.Sign(pole.transform.position.x); var dir = new Vector3(-s * .42f, -.34f, -1f).normalized;
            var top = new Vector3(pole.transform.position.x, pole.bounds.max.y, pole.transform.position.z);
            var head = Place("Props/SM_FloodLight", g, top, Quaternion.LookRotation(new Vector3(dir.x, 0, dir.z)).eulerAngles.y, new Dictionary<string, Material> { ["Lamp"] = Slot["FloodLens"] }, false);
            // isik camin arkasindan cikar: huzme camda zaten cam genisliginde baslar (govde golge atmaz)
            Spot(g, top + new Vector3(0, .5f, 0) - dir * .1f, dir, new Color(.82f, .9f, 1f), 260f, 48f, 42f, true).shadowNearPlane = .6f;
            if (head != null) foreach (var fl in floods) fl.enabled = false;
        }
        return $"lamba: {lit}/{i} yanik";
    }

    // ------------------------------------------------------------------ parcaciklar
    static ParticleSystem Ps(string name, Transform parent, Vector3 pos, string mat, float rate, Vector2 life, Vector2 speed, Vector2 size, Color a, Color b, int max)
    {
        var go = new GameObject(name); go.transform.SetParent(parent, false); go.transform.position = pos;
        var ps = go.AddComponent<ParticleSystem>(); ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        var m = ps.main; m.loop = true; m.prewarm = true; m.simulationSpace = ParticleSystemSimulationSpace.World; m.maxParticles = max;
        m.startLifetime = new ParticleSystem.MinMaxCurve(life.x, life.y); m.startSpeed = new ParticleSystem.MinMaxCurve(speed.x, speed.y);
        m.startSize = new ParticleSystem.MinMaxCurve(size.x, size.y); m.startColor = new ParticleSystem.MinMaxGradient(a, b);
        m.startRotation = new ParticleSystem.MinMaxCurve(0, Mathf.PI * 2);
        var e = ps.emission; e.rateOverTime = rate;
        var r = go.GetComponent<ParticleSystemRenderer>(); r.sharedMaterial = AssetDatabase.LoadAssetAtPath<Material>($"{FxMat}/{mat}.mat");
        r.shadowCastingMode = ShadowCastingMode.Off;
        return ps;
    }

    static void Fade(ParticleSystem ps, float peak, params float[] size)
    {
        var c = ps.colorOverLifetime; c.enabled = true; var g = new Gradient();
        g.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) },
                  new[] { new GradientAlphaKey(0, 0), new GradientAlphaKey(1, peak), new GradientAlphaKey(.6f, .55f), new GradientAlphaKey(0, 1) });
        c.color = g;
        if (size.Length == 2) { var s = ps.sizeOverLifetime; s.enabled = true; s.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.EaseInOut(0, size[0], 1, size[1])); }
    }

    static void Sheet(ParticleSystem ps)
    {
        var t = ps.textureSheetAnimation; t.enabled = true; t.numTilesX = t.numTilesY = 2; t.animation = ParticleSystemAnimationType.WholeSheet;
        t.frameOverTime = new ParticleSystem.MinMaxCurve(0f); t.startFrame = new ParticleSystem.MinMaxCurve(0f, 3.99f / 4f);
    }

    static void Fire(Transform g, Vector3 p, float k, bool column)
    {
        var f = Ps("Flames", g, p, "M_Flame", 26, new Vector2(.45f, .95f), new Vector2(.7f, 1.6f) * k, new Vector2(.45f, .95f) * k, Color.white, new Color(1f, .8f, .6f), 60);
        var fm = f.main; fm.startRotation = new ParticleSystem.MinMaxCurve(-.25f, .25f);
        var sh = f.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 7; sh.radius = .22f * k; f.transform.rotation = Quaternion.Euler(-90, 0, 0);
        Sheet(f); Fade(f, .15f, 1f, .35f);
        var e = Ps("Embers", g, p + Vector3.up * .3f, "M_Ember", 9 * k, new Vector2(1.2f, 3.2f), new Vector2(.8f, 2.4f), new Vector2(.02f, .05f), Color.white, Color.white, 60);
        e.transform.rotation = Quaternion.Euler(-90, 0, 0); var es = e.shape; es.shapeType = ParticleSystemShapeType.Cone; es.angle = 18; es.radius = .2f * k;
        var n = e.noise; n.enabled = true; n.strength = .9f; n.frequency = .7f; Fade(e, .1f, 1f, .3f);
        var s = Ps("Smoke", g, p + Vector3.up * .7f * k, "M_SmokePuff", column ? 9 : 5, column ? new Vector2(6, 10) : new Vector2(2, 4), new Vector2(1.1f, 1.9f),
                   (column ? new Vector2(1.4f, 2.6f) : new Vector2(.5f, .9f)) * k, new Color(1, 1, 1, column ? .5f : .22f), new Color(.7f, .7f, .7f, column ? .35f : .15f), 120);
        s.transform.rotation = Quaternion.Euler(-90, 0, 0); var ss = s.shape; ss.shapeType = ParticleSystemShapeType.Cone; ss.angle = 9; ss.radius = .25f * k;
        var v = s.velocityOverLifetime; v.enabled = true; v.space = ParticleSystemSimulationSpace.World;
        v.x = new ParticleSystem.MinMaxCurve(.35f, .7f); v.y = new ParticleSystem.MinMaxCurve(0f, 0f); v.z = new ParticleSystem.MinMaxCurve(-.25f, .1f);
        var ro = s.rotationOverLifetime; ro.enabled = true; ro.z = new ParticleSystem.MinMaxCurve(-.25f, .25f);
        Sheet(s); Fade(s, .15f, .5f, 1.8f);
        var l = new GameObject("FireLight").AddComponent<Light>(); l.transform.SetParent(g, false); l.transform.position = p + Vector3.up * (.9f * k);
        l.type = LightType.Point; l.color = new Color(1f, .45f, .13f); l.intensity = 26f * k; l.range = 9f * k;
        l.gameObject.AddComponent<LightFlicker>();
    }

    static string Particles()
    {
        var g = Group("Particles"); int fires = 0;
        // yanan arabalar: motor kaputu (Unity +Z = on)
        var cars = Named("Body").Where(b => b.transform.parent.name == "WreckedCar").Select(b => b.transform.parent).OrderBy(t => t.position.z).ToArray();
        foreach (int i in new[] { 2, cars.Length - 3 })
            if (i >= 0 && i < cars.Length) { Fire(g, cars[i].TransformPoint(new Vector3(0, 1.0f, 1.45f)), 1.35f, true); fires++; }
        // varil atesleri: us tarafinda, binalara yaslanmis (birim yolu disinda)
        foreach (var p in new[] { new Vector3(-13.3f, .2f, 17f), new Vector3(13.3f, .2f, 27f), new Vector3(-13.3f, .2f, 38f), new Vector3(13.3f, .2f, -14f) })
        {
            Place("Props/SM_FireBarrel", g, p, R(0, 360)); Fire(g, p + Vector3.up * .82f, .62f, false); fires++;
        }
        foreach (var p in new[] { new Vector3(-13.4f, .2f, 21.5f), new Vector3(-13.1f, .2f, 22.2f), new Vector3(13.4f, .2f, 16f), new Vector3(13.3f, .2f, -27f), new Vector3(13.0f, .2f, -27.8f), new Vector3(-13.4f, .2f, -36f), new Vector3(13.4f, .2f, 36.4f) })
            Place($"Props/SM_TrashBag_0{1 + rng.Next(2)}", g, p, R(0, 360), null, true, R(.8f, 1.15f));
        // havada toz / kul: butun sokak
        var d = Ps("Dust", g, new Vector3(0, 6, -4), "M_Dust", 55, new Vector2(8, 14), new Vector2(0, .1f), new Vector2(.018f, .045f), new Color(1, 1, 1, .55f), new Color(1, 1, 1, .2f), 800);
        var ds = d.shape; ds.shapeType = ParticleSystemShapeType.Box; ds.scale = new Vector3(30, 12, 104);
        var dn = d.noise; dn.enabled = true; dn.strength = .35f; dn.frequency = .18f; dn.scrollSpeed = .15f; Fade(d, .2f);
        var a = Ps("Ash", g, new Vector3(0, 13, -8), "M_SmokePuff", 22, new Vector2(9, 13), new Vector2(0, .05f), new Vector2(.03f, .07f), new Color(2.4f, 2.4f, 2.4f, .8f), new Color(1.5f, 1.5f, 1.5f, .6f), 400);
        var am = a.main; am.gravityModifier = .012f; var ash = a.shape; ash.shapeType = ParticleSystemShapeType.Box; ash.scale = new Vector3(30, 2, 100);
        var an = a.noise; an.enabled = true; an.strength = .45f; an.frequency = .25f;
        // rogar buhari
        foreach (var p in new[] { new Vector3(-3.4f, .05f, -14f), new Vector3(6.2f, .05f, 24f), new Vector3(3f, .05f, -40f) })
        {
            var st = Ps("Steam", g, p, "M_SmokePuff", 5, new Vector2(2.5f, 4.5f), new Vector2(.5f, 1f), new Vector2(.6f, 1.1f), new Color(3f, 3f, 3.2f, .14f), new Color(2.4f, 2.4f, 2.6f, .08f), 40);
            st.transform.rotation = Quaternion.Euler(-90, 0, 0); var sh = st.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 10; sh.radius = .25f;
            Sheet(st); Fade(st, .25f, .5f, 1.9f);
        }
        return $"parcacik: {fires} ates";
    }

    // ------------------------------------------------------------------ instanced bitki
    static string Foliage()
    {
        var f = Group("Foliage").gameObject.AddComponent<InstancedFoliage>();
        Mesh[] Ms(params string[] n) => n.Select(x => Src("Foliage/SM_" + x)).Where(m => m != null).ToArray();
        Material Mt(string n) => AssetDatabase.LoadAssetAtPath<Material>($"{EnvMat}/M_{n}.mat");
        var grass = Ms("Grass_01", "Grass_02", "Grass_03"); var weed = Ms("Weed_01", "Weed_02", "Fern_01"); var bush = Ms("Bush_01", "Bush_02", "DeadShrub_01");
        var ivy = Ms("Ivy_01", "Ivy_02"); var pine = Ms("Pine_01", "Pine_02", "Pine_03", "Pine_04"); var far = Ms("PineFar_01", "PineFar_02");
        void Z(string n, Mesh[] m, string mat, Vector3 lo, Vector3 hi, int count, Vector2 scale, float clump, float tilt = 8f, bool shadows = false)
        {
            if (m.Length == 0) return;
            var b = new Bounds(); b.SetMinMax(lo, hi);
            f.zones.Add(new InstancedFoliage.Zone { name = n, meshes = m, material = Mt(mat), area = b, count = count, scale = scale, clump = clump, maxTilt = tilt, shadows = shadows });
        }
        foreach (int s in new[] { -1, 1 })
        {
            float a = s < 0 ? -14.05f : 13.2f, b = s < 0 ? -13.2f : 14.05f;            // duvar dibi
            Z("WallBase", grass, "Grass", new Vector3(a, .2f, -62), new Vector3(b, .2f, 46), 1500, new Vector2(.5f, 1.25f), .85f);
            Z("WallWeeds", weed, "Grass", new Vector3(a, .2f, -62), new Vector3(b, .2f, 46), 260, new Vector2(.6f, 1.2f), .8f);
            float c = s < 0 ? -9.98f : 9.62f, d = s < 0 ? -9.62f : 9.98f;               // bordur dibi
            Z("Gutter", grass, "Grass", new Vector3(c, 0, -62), new Vector3(d, 0, 46), 1100, new Vector2(.35f, .85f), .9f);
            Z("Joints", grass, "Grass", new Vector3(s < 0 ? -13.2f : 10.3f, .2f, -62), new Vector3(s < 0 ? -10.3f : 13.2f, .2f, 46), 700, new Vector2(.25f, .6f), 1f);
            float p0 = s < 0 ? -150f : 31f, p1 = s < 0 ? -31f : 150f;                   // sehrin disi: cam ormani
            Z("Outskirts", pine, "Pine", new Vector3(p0, -.1f, -120), new Vector3(s < 0 ? -62f : 62f, -.1f, 110), 10, new Vector2(.8f, 1.5f), .3f, 4, true);
            Z("Forest", far, "Pine", new Vector3(p0, -.1f, -190), new Vector3(p1, -.1f, 150), 2600, new Vector2(.8f, 1.7f), .35f, 4);
            Z("ForestNear", pine, "Pine", new Vector3(s < 0 ? -44f : 30f, -.1f, -88), new Vector3(s < 0 ? -30f : 44f, -.1f, 70), 170, new Vector2(.7f, 1.3f), .3f, 5, true);
            Z("OuterGrass", grass, "Grass", new Vector3(s < 0 ? -46f : 28f, -.1f, -80), new Vector3(s < 0 ? -28f : 46f, -.1f, 60), 1500, new Vector2(.9f, 2f), .6f);
            Z("OuterBush", bush, "Grass", new Vector3(s < 0 ? -46f : 28f, -.1f, -80), new Vector3(s < 0 ? -28f : 46f, -.1f, 60), 160, new Vector2(.7f, 1.5f), .4f, 6, true);
        }
        Z("EndGrass", grass, "Grass", new Vector3(-32, -.1f, -90), new Vector3(32, -.1f, -65.5f), 2200, new Vector2(.9f, 2f), .5f);
        Z("EndBush", bush, "Grass", new Vector3(-32, -.1f, -90), new Vector3(32, -.1f, -66), 160, new Vector2(.8f, 1.6f), .4f, 6, true);
        Z("EndPines", pine, "Pine", new Vector3(-34, -.1f, -128), new Vector3(34, -.1f, -69), 260, new Vector2(.7f, 1.4f), .3f, 5, true);
        Z("EndForest", far, "Pine", new Vector3(-60, -.1f, -220), new Vector3(60, -.1f, -128), 1200, new Vector2(.8f, 1.7f), .3f, 4);
        // catlak asfaltta tek tuk ot: zombi tarafi
        Z("RoadCracks", grass, "Grass", new Vector3(-9.5f, 0, -61), new Vector3(9.5f, 0, -6), 420, new Vector2(.2f, .5f), 1f);
        foreach (var t in Named("Body").Where(b => b.transform.parent.name == "WreckedCar")) { var b = t.bounds; b.Expand(-.3f); f.blockers.Add(b); }

        // sarmasik: sokaga bakan birkac cephe
        if (ivy.Length > 0)
        {
            int k = 0;
            foreach (var r in Named("Building_L", "Building_R"))
            {
                if (k++ % 3 != 1) continue;
                var b = r.bounds; float s = Mathf.Sign(b.center.x), x = s > 0 ? b.min.x : b.max.x, w = Mathf.Min(b.size.z * .55f, 6f), z0 = b.min.z + R(0, b.size.z - w);
                var area = new Bounds(); area.SetMinMax(new Vector3(x - s * .06f - .02f, .2f, z0), new Vector3(x - s * .06f + .02f, Mathf.Min(b.max.y - 1f, R(6, 12)), z0 + w));
                f.zones.Add(new InstancedFoliage.Zone { name = "Ivy", meshes = ivy, material = Mt("Ivy"), area = area, count = Mathf.RoundToInt(w * area.size.y * 6f), scale = new Vector2(.7f, 1.35f), clump = .45f, climb = true, climbYaw = s > 0 ? -90 : 90, shadows = false });
            }
        }
        f.Rebuild();
        return $"bitki: {f.InstanceCount} ornek, {f.zones.Count} bolge";
    }
}
