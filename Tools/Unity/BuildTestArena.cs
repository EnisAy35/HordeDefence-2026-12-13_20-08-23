// HordeDefence - Test sokagi + operator prefab'lari kurucu (Unity editor araclariyla, sadece primitive + URP Lit).
// Calistirma (proje kokunden):
//   unity command script run --file Tools/Unity/BuildTestArena.cs --entry BuildTestArena.All
// Tekrar calistirilabilir: sahneyi ve prefab'lari bastan uretir.
// Hareket: Animator controller (Quaternius UAL klipleri), NavMeshAgent, UnitController, NavMesh bake, RTS kontrol.
using System.Collections.Generic;
using HordeDefence.RTS;
using HordeDefence.Units;
using Unity.AI.Navigation;
using UnityEditor.Animations;
using UnityEngine.AI;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

public static class BuildTestArena
{
    const string CharDir = "Assets/Art/Characters/Operators";
    const string MatDir = "Assets/Art/Materials/Environment";
    const string UnitMatDir = "Assets/Art/Materials/Units";
    const string PrefabDir = "Assets/Prefabs/Units";
    const string ScenePath = "Assets/Scenes/TestArena.unity";
    static readonly string[] Classes = { "Rifleman", "HeavyGunner", "Engineer" };
    const string AnimFbx = "Assets/Art/Animations/Quaternius_UAL/UAL_Standard.fbx";
    const string ControllerPath = "Assets/Art/Animations/AC_Operator.controller";
    // Blend tree: ajan hizi (m/s) -> klip. Klipler yerinde (in-place).
    static readonly (string clip, float speed)[] Locomotion =
        { ("Idle_Loop", 0f), ("Walk_Loop", 1.6f), ("Jog_Fwd_Loop", 3.6f), ("Sprint_Loop", 6.0f) };

    static readonly Dictionary<string, Material> Mats = new Dictionary<string, Material>();
    static System.Random rng;

    public static string All()
    {
        var report = new List<string>();
        report.AddRange(Operators());
        report.Add(Scene());
        return string.Join("\n", report);
    }

    // ------------------------------------------------------------------ operatorler
    public static List<string> Operators()
    {
        var log = new List<string>();
        Dir(UnitMatDir); Dir(PrefabDir);
        var controller = BuildAnimator(log);
        var ringMat = RingMaterial();
        foreach (var c in Classes)
        {
            string fbx = $"{CharDir}/SK_Operator_{c}.fbx";
            string tex = $"{CharDir}/Textures/T_Operator_{c}_BaseColor.png";
            AssetDatabase.ImportAsset(tex, ImportAssetOptions.ForceUpdate);
            AssetDatabase.ImportAsset(fbx, ImportAssetOptions.ForceUpdate);
            var model = AssetDatabase.LoadAssetAtPath<GameObject>(fbx);
            var avatar = AssetDatabase.LoadAssetAtPath<Avatar>(fbx);
            if (model == null) { log.Add($"{c}: FBX yok"); continue; }

            var mat = LitMat($"{UnitMatDir}/M_Operator_{c}.mat", Color.white, 0.18f);
            mat.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture2D>(tex));
            EditorUtility.SetDirty(mat);

            var go = (GameObject)PrefabUtility.InstantiatePrefab(model);
            go.name = $"Operator_{c}";
            foreach (var smr in go.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                smr.sharedMaterial = mat;
                smr.updateWhenOffscreen = false;
            }
            var anim = go.GetComponent<Animator>() ?? go.AddComponent<Animator>();
            anim.avatar = avatar;
            anim.runtimeAnimatorController = controller;
            anim.applyRootMotion = false;
            anim.cullingMode = AnimatorCullingMode.CullUpdateTransforms;
            var col = go.AddComponent<CapsuleCollider>();
            col.height = 1.85f; col.radius = 0.32f; col.center = new Vector3(0, 0.925f, 0);
            var agent = go.AddComponent<NavMeshAgent>();
            agent.radius = 0.35f; agent.height = 1.85f; agent.baseOffset = 0f;
            agent.speed = 1.6f; agent.angularSpeed = 540f; agent.acceleration = 10f;
            agent.stoppingDistance = 0.15f; agent.autoBraking = true;
            agent.obstacleAvoidanceType = ObstacleAvoidanceType.MedQualityObstacleAvoidance;
            var unit = go.AddComponent<UnitController>();
            unit.unitType = c;
            var ring = new GameObject("SelectionRing");
            ring.transform.SetParent(go.transform, false);
            ring.transform.localPosition = new Vector3(0, 0.04f, 0);
            unit.selectionRing = Ring(ring.AddComponent<LineRenderer>(), 0.55f, 0.06f, new Color(0.45f, 1f, 0.4f, 0.9f), ringMat);
            string pp = $"{PrefabDir}/Operator_{c}.prefab";
            PrefabUtility.SaveAsPrefabAsset(go, pp);
            Object.DestroyImmediate(go);
            var b = model.GetComponentInChildren<SkinnedMeshRenderer>().sharedMesh.bounds;
            log.Add($"{c}: prefab={pp} avatarHuman={(avatar != null && avatar.isHuman)} avatarValid={(avatar != null && avatar.isValid)} " +
                    $"tris={model.GetComponentInChildren<SkinnedMeshRenderer>().sharedMesh.triangles.Length / 3} boundsSize={b.size}");
        }
        AssetDatabase.SaveAssets();
        return log;
    }

    // ------------------------------------------------------------------ sahne
    public static string Scene()
    {
        rng = new System.Random(7);
        Dir(MatDir);
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

        var env = new GameObject("Environment").transform;
        var street = Group("Street", env);
        var blocks = Group("Buildings", env);
        var props = Group("StreetProps", env);
        var wall = Group("DefenceWall", env);
        var baseG = Group("Base", env);
        var zombie = Group("ZombieSide", env);

        Material asphalt = M("Asphalt", 0.13f, 0.13f, 0.135f, 0.12f);
        Material concrete = M("Concrete", 0.42f, 0.41f, 0.39f, 0.1f);
        Material curb = M("Curb", 0.55f, 0.54f, 0.52f, 0.1f);
        Material paint = M("RoadPaint", 0.85f, 0.83f, 0.75f, 0.2f);
        Material glass = M("WindowGlass", 0.05f, 0.07f, 0.09f, 0.85f);
        Material steel = M("Steel", 0.22f, 0.23f, 0.24f, 0.5f, 0.8f);
        Material rust = M("Rust", 0.28f, 0.13f, 0.06f, 0.15f, 0.3f);
        Material olive = M("MilitaryOlive", 0.16f, 0.18f, 0.11f, 0.25f);
        Material sand = M("Sandbag", 0.42f, 0.36f, 0.25f, 0.05f);
        Material wood = M("CrateWood", 0.36f, 0.25f, 0.14f, 0.1f);
        Material lamp = M("LampEmissive", 1f, 0.85f, 0.6f, 0.5f);
        lamp.EnableKeyword("_EMISSION");
        lamp.SetColor("_EmissionColor", new Color(1f, 0.8f, 0.55f) * 2.5f);
        lamp.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
        var facade = new[] { M("Facade_Brick", 0.33f, 0.17f, 0.11f, 0.05f), M("Facade_Beige", 0.52f, 0.47f, 0.39f, 0.05f),
                             M("Facade_Gray", 0.36f, 0.36f, 0.37f, 0.08f), M("Facade_Dark", 0.2f, 0.2f, 0.21f, 0.1f) };
        Material hq = M("ControlCenter", 0.24f, 0.27f, 0.3f, 0.35f, 0.3f);

        // Yol (Z ekseni boyunca): z -60 (zombi tarafi) ... +55 (kontrol merkezi)
        Box("Road", street, new Vector3(0, -0.05f, -2.5f), new Vector3(12, 0.1f, 125), asphalt);
        foreach (int s in new[] { -1, 1 })
        {
            Box($"Sidewalk_{(s < 0 ? "L" : "R")}", street, new Vector3(s * 7.5f, 0.075f, -2.5f), new Vector3(3, 0.25f, 125), concrete);
            Box($"Curb_{(s < 0 ? "L" : "R")}", street, new Vector3(s * 6.05f, 0.08f, -2.5f), new Vector3(0.12f, 0.26f, 125), curb);
            Box($"EdgeLine_{(s < 0 ? "L" : "R")}", street, new Vector3(s * 5.6f, 0.005f, -2.5f), new Vector3(0.12f, 0.01f, 125), paint);
        }
        for (float z = -60; z < 55; z += 5f)
            if (Mathf.Abs(z) > 3) Box("CenterDash", street, new Vector3(0, 0.005f, z), new Vector3(0.15f, 0.01f, 2.2f), paint);

        // Binalar: iki taraf, pencere bantlari sokaga bakar
        foreach (int s in new[] { -1, 1 })
        {
            float z = -62;
            while (z < 46)
            {
                float w = R(8, 14), d = R(10, 16), h = R(9, 26);
                if (z + w > 46) w = 46 - z;
                var mat = facade[rng.Next(facade.Length)];
                float x = s * (9 + d / 2);
                var b = Box($"Building_{(s < 0 ? "L" : "R")}", blocks, new Vector3(x, h / 2, z + w / 2), new Vector3(d, h, w), mat).transform;
                float face = s * 9 - s * 0.03f;
                for (float y = 3.4f; y < h - 1.5f; y += 3.2f)
                    Box("WindowBand", b.parent, new Vector3(face, y, z + w / 2), new Vector3(0.08f, 1.4f, w - 1.2f), glass);
                Box("Cornice", b.parent, new Vector3(x - s * 0.15f, h + 0.15f, z + w / 2), new Vector3(d + 0.3f, 0.3f, w + 0.1f), concrete);
                z += w + R(0.0f, 1.0f);
            }
        }

        // Kontrol merkezi: sokagin sonunda
        var hqT = Box("ControlCenter", baseG, new Vector3(0, 8, 54), new Vector3(36, 16, 14), hq).transform;
        Box("CC_Entrance", baseG, new Vector3(0, 2.2f, 46.9f), new Vector3(6, 4.4f, 0.3f), glass);
        for (float y = 6; y < 15; y += 3.5f)
            Box("CC_Windows", baseG, new Vector3(0, y, 46.95f), new Vector3(32, 1.6f, 0.1f), glass);
        Cyl("CC_AntennaMast", baseG, new Vector3(12, 20, 54), new Vector3(0.3f, 4, 0.3f), steel);
        var dish = Prim(PrimitiveType.Sphere, "CC_Dish", baseG, new Vector3(-10, 17.2f, 52), new Vector3(3.2f, 0.8f, 3.2f), steel);
        dish.transform.rotation = Quaternion.Euler(-35, 0, 0);

        // Savunma duvari (z=0): iki beton blok + celik kapi, ustte tel, onunde jersey bariyerler
        foreach (int s in new[] { -1, 1 })
        {
            Box("Wall", wall, new Vector3(s * 6.25f, 1.75f, 0), new Vector3(7.5f, 3.5f, 1.0f), concrete);
            Box("WallCap", wall, new Vector3(s * 6.25f, 3.6f, 0), new Vector3(7.7f, 0.2f, 1.2f), curb);
            Cyl("RazorWire", wall, new Vector3(s * 6.25f, 3.95f, 0), new Vector3(0.35f, 3.75f, 0.35f), steel).transform.rotation = Quaternion.Euler(0, 0, 90);
            Box("Wall_Sidewalk", wall, new Vector3(s * 9.5f, 1.75f, 0), new Vector3(1.0f, 3.5f, 1.0f), concrete);
        }
        Box("Gate", wall, new Vector3(0, 1.6f, 0.25f), new Vector3(5.0f, 3.2f, 0.25f), steel);
        for (float x = -7; x <= 7; x += 2.2f)
        {
            var j = Box("JerseyBarrier", wall, new Vector3(x + R(-0.3f, 0.3f), 0.45f, -3.5f + R(-0.4f, 0.4f)), new Vector3(1.9f, 0.9f, 0.6f), curb);
            j.transform.rotation = Quaternion.Euler(0, R(-12, 12), 0);
        }
        // kum torbalari (ussun icinden siper)
        for (int row = 0; row < 3; row++)
            for (float x = -8.5f; x <= 8.5f; x += 0.62f)
                if (Mathf.Abs(x) > 2.8f)
                    Box("Sandbag", wall, new Vector3(x + (row % 2) * 0.31f, 0.14f + row * 0.26f, 2.2f), new Vector3(0.58f, 0.26f, 0.38f), sand);

        // Us: kamyon, sandiklar, helipad, projektorler
        Truck(baseG, new Vector3(-3.5f, 0, 20), olive, steel);
        for (int i = 0; i < 9; i++)
            Box("Crate", baseG, new Vector3(4 + (i % 3) * 1.1f, 0.5f + (i / 3) * 1.0f * (i % 2 == 0 ? 1 : 0), 14 + (i / 3) * 1.1f), Vector3.one * 1.0f, wood);
        var pad = Cyl("Helipad", baseG, new Vector3(0, 0.02f, 34), new Vector3(9, 0.02f, 9), M("HelipadDark", 0.12f, 0.12f, 0.12f, 0.2f));
        Box("H_L", baseG, new Vector3(-1.2f, 0.05f, 34), new Vector3(0.6f, 0.01f, 4), paint);
        Box("H_R", baseG, new Vector3(1.2f, 0.05f, 34), new Vector3(0.6f, 0.01f, 4), paint);
        Box("H_M", baseG, new Vector3(0, 0.05f, 34), new Vector3(1.8f, 0.01f, 0.6f), paint);
        foreach (int s in new[] { -1, 1 })
        {
            Cyl("FloodPole", baseG, new Vector3(s * 5.2f, 3, 4), new Vector3(0.18f, 3, 0.18f), steel);
            var fl = Box("FloodLight", baseG, new Vector3(s * 5.2f, 6.1f, 3.8f), new Vector3(0.8f, 0.5f, 0.4f), lamp);
            fl.transform.rotation = Quaternion.Euler(25, 0, 0);
        }

        // Sokak lambalari (iki kaldirim)
        foreach (int s in new[] { -1, 1 })
            for (float z = -56; z < 44; z += 14)
            {
                Cyl("LampPost", props, new Vector3(s * 6.6f, 3, z), new Vector3(0.12f, 3, 0.12f), steel);
                Box("LampArm", props, new Vector3(s * 5.9f, 5.9f, z), new Vector3(1.4f, 0.08f, 0.08f), steel);
                Box("LampHead", props, new Vector3(s * 5.25f, 5.8f, z), new Vector3(0.5f, 0.12f, 0.25f), lamp);
            }

        // Zombi tarafi: terk edilmis arabalar ve enkaz
        for (int i = 0; i < 9; i++)
        {
            var p = new Vector3(R(-4.5f, 4.5f), 0, R(-55, -10));
            Car(zombie, p, R(-60, 60), rng.Next(2) == 0 ? rust : facade[rng.Next(facade.Length)], glass);
        }
        for (int i = 0; i < 25; i++)
        {
            var d = Box("Debris", zombie, new Vector3(R(-6, 6), 0.1f, R(-58, -6)), new Vector3(R(0.3f, 1.2f), R(0.1f, 0.4f), R(0.3f, 1.2f)), rng.Next(2) == 0 ? concrete : rust);
            d.transform.rotation = Quaternion.Euler(R(-10, 10), R(0, 180), R(-10, 10));
        }

        // Isik, ortam, sis
        var sun = new GameObject("Sun").AddComponent<Light>();
        sun.type = LightType.Directional;
        sun.intensity = 2.4f;
        sun.color = new Color(1f, 0.93f, 0.82f);
        sun.shadows = LightShadows.Soft;
        sun.transform.rotation = Quaternion.Euler(48, 155, 0);   // sokak boyunca, ussun arkasindan
        var sky = AssetDatabase.LoadAssetAtPath<Material>($"{MatDir}/M_Sky.mat");
        if (sky == null) { sky = new Material(Shader.Find("Skybox/Procedural")); AssetDatabase.CreateAsset(sky, $"{MatDir}/M_Sky.mat"); }
        sky.SetFloat("_SunSize", 0.03f); sky.SetFloat("_AtmosphereThickness", 1.1f); sky.SetFloat("_Exposure", 1.2f);
        RenderSettings.skybox = sky;
        RenderSettings.sun = sun;
        RenderSettings.ambientMode = AmbientMode.Trilight;
        RenderSettings.ambientSkyColor = new Color(0.62f, 0.68f, 0.78f);
        RenderSettings.ambientEquatorColor = new Color(0.5f, 0.48f, 0.45f);
        RenderSettings.ambientGroundColor = new Color(0.26f, 0.24f, 0.22f);

        // Post-process: ACES tonemapping, hafif bloom, kontrast
        var profPath = "Assets/Settings/TestArena_Volume.asset";
        var prof = AssetDatabase.LoadAssetAtPath<VolumeProfile>(profPath);
        if (prof == null) { prof = ScriptableObject.CreateInstance<VolumeProfile>(); AssetDatabase.CreateAsset(prof, profPath); }
        if (!prof.TryGet<Tonemapping>(out var tm)) tm = prof.Add<Tonemapping>(true);
        tm.mode.Override(TonemappingMode.ACES);
        if (!prof.TryGet<Bloom>(out var bl)) bl = prof.Add<Bloom>(true);
        bl.intensity.Override(0.35f); bl.threshold.Override(1.1f);
        if (!prof.TryGet<ColorAdjustments>(out var ca)) ca = prof.Add<ColorAdjustments>(true);
        ca.postExposure.Override(0.35f); ca.contrast.Override(12f); ca.saturation.Override(-8f);
        EditorUtility.SetDirty(prof);
        var vol = new GameObject("GlobalVolume").AddComponent<Volume>();
        vol.isGlobal = true; vol.sharedProfile = prof;
        DynamicGI.UpdateEnvironment();   // Unity 6: ortam isigi (ambient probe) elle guncellenmeli
        RenderSettings.fog = true;
        RenderSettings.fogMode = FogMode.Linear;
        RenderSettings.fogColor = new Color(0.55f, 0.56f, 0.58f);
        RenderSettings.fogStartDistance = 45; RenderSettings.fogEndDistance = 160;

        // Birimler: duvarin arkasinda, zombi tarafina (-Z) bakar
        var units = new GameObject("Units").transform;
        float[] xs = { -2.2f, 0, 2.2f };
        for (int i = 0; i < Classes.Length; i++)
        {
            var pf = AssetDatabase.LoadAssetAtPath<GameObject>($"{PrefabDir}/Operator_{Classes[i]}.prefab");
            if (pf == null) continue;
            var u = (GameObject)PrefabUtility.InstantiatePrefab(pf, units);
            u.transform.position = new Vector3(xs[i], 0, 6);
            u.transform.rotation = Quaternion.Euler(0, 180, 0);   // zombi tarafina (-Z) bakar
        }

        // Kameralar: RTS (ana) + yakin plan (onizleme)
        var cam = new GameObject("RTS_Camera", typeof(Camera), typeof(AudioListener)).GetComponent<Camera>();
        cam.tag = "MainCamera";
        var rtsCam = cam.gameObject.AddComponent<RTSCameraController>();
        rtsCam.pivot = new Vector3(0, 0, 5); rtsCam.yaw = 180f; rtsCam.pitch = 52f; rtsCam.distance = 24f;
        var camRot = Quaternion.Euler(rtsCam.pitch, rtsCam.yaw, 0);
        cam.transform.SetPositionAndRotation(rtsCam.pivot - camRot * Vector3.forward * rtsCam.distance, camRot);
        cam.GetUniversalAdditionalCameraData().renderPostProcessing = true;
        cam.fieldOfView = 45; cam.farClipPlane = 400;
        var pcam = new GameObject("Preview_Camera").AddComponent<Camera>();
        pcam.transform.position = new Vector3(1.2f, 1.7f, 1.6f);
        pcam.transform.LookAt(new Vector3(0, 1.05f, 6));
        pcam.fieldOfView = 40; pcam.enabled = false;
        pcam.GetUniversalAdditionalCameraData().renderPostProcessing = true;

        foreach (var t in env.GetComponentsInChildren<Transform>()) t.gameObject.isStatic = true;

        // RTS kontrol (Men of War tarzi secim + komut)
        var rts = new GameObject("RTS_Controls").AddComponent<SelectionManager>();
        rts.cam = cam;

        // NavMesh: binalar ve kontrol merkezi yurunemez (catilar), kapi carving engel (acilabilir)
        var surface = env.gameObject.AddComponent<NavMeshSurface>();
        surface.collectObjects = CollectObjects.Children;
        surface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
        foreach (var name in new[] { "Buildings" })
            NotWalkable(env.Find(name));
        NotWalkable(baseG.Find("ControlCenter"));
        var gate = wall.Find("Gate");
        gate.gameObject.AddComponent<NavMeshModifier>().ignoreFromBuild = true;
        var obs = gate.gameObject.AddComponent<NavMeshObstacle>();
        obs.carving = true; obs.shape = NavMeshObstacleShape.Box; obs.size = Vector3.one; obs.center = Vector3.zero;

        Dir(Path.GetDirectoryName(ScenePath));
        EditorSceneManager.SaveScene(scene, ScenePath);
        surface.BuildNavMesh();
        string navDir = ScenePath.Replace(".unity", "");
        Dir(navDir);
        string navPath = $"{navDir}/NavMesh-Environment.asset";
        AssetDatabase.DeleteAsset(navPath);
        AssetDatabase.CreateAsset(surface.navMeshData, navPath);
        EditorUtility.SetDirty(surface);
        EditorSceneManager.MarkSceneDirty(scene);
        EditorSceneManager.SaveScene(scene, ScenePath);
        var tri = NavMesh.CalculateTriangulation();
        int n = env.GetComponentsInChildren<MeshRenderer>().Length;
        return $"scene={ScenePath} renderers={n} materials={Mats.Count} navmeshVerts={tri.vertices.Length} navmeshTris={tri.indices.Length / 3}";
    }

    // ------------------------------------------------------------------ hareket yardimcilari
    static AnimatorController BuildAnimator(List<string> log)
    {
        AssetDatabase.ImportAsset(AnimFbx, ImportAssetOptions.ForceUpdate);
        var clips = new Dictionary<string, AnimationClip>();
        foreach (var o in AssetDatabase.LoadAllAssetsAtPath(AnimFbx))
            if (o is AnimationClip ac && !ac.name.StartsWith("__preview"))
                clips[ac.name.Contains("|") ? ac.name.Substring(ac.name.IndexOf('|') + 1) : ac.name] = ac;

        AssetDatabase.DeleteAsset(ControllerPath);
        var ctrl = AnimatorController.CreateAnimatorControllerAtPath(ControllerPath);
        ctrl.AddParameter("Speed", AnimatorControllerParameterType.Float);
        var state = ctrl.CreateBlendTreeInController("Locomotion", out var tree, 0);
        tree.blendType = BlendTreeType.Simple1D;
        tree.blendParameter = "Speed";
        tree.useAutomaticThresholds = false;
        foreach (var (clip, speed) in Locomotion)
        {
            if (!clips.TryGetValue(clip, out var ac)) { log.Add($"klip yok: {clip}"); continue; }
            tree.AddChild(ac, speed);
        }
        ctrl.layers[0].stateMachine.defaultState = state;
        EditorUtility.SetDirty(ctrl);
        log.Add($"animator={ControllerPath} clips={tree.children.Length} (kutuphanede {clips.Count})");
        return ctrl;
    }

    static Material RingMaterial()
    {
        string path = $"{UnitMatDir}/M_SelectionRing.mat";
        var m = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (m == null) { m = new Material(Shader.Find("Universal Render Pipeline/Unlit")); AssetDatabase.CreateAsset(m, path); }
        m.SetFloat("_Surface", 1f);
        m.SetFloat("_Blend", 0f);
        m.SetOverrideTag("RenderType", "Transparent");
        m.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
        m.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
        m.SetFloat("_ZWrite", 0f);
        m.SetFloat("_Cull", 0f);
        m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
        m.renderQueue = (int)RenderQueue.Transparent;
        m.SetColor("_BaseColor", new Color(0.45f, 1f, 0.4f, 0.9f));   // URP Unlit vertex rengini kullanmaz
        EditorUtility.SetDirty(m);
        return m;
    }

    static LineRenderer Ring(LineRenderer lr, float radius, float width, Color color, Material mat, int segments = 40)
    {
        lr.sharedMaterial = mat;
        lr.useWorldSpace = false;
        lr.loop = true;
        lr.widthMultiplier = width;
        lr.startColor = lr.endColor = color;
        lr.shadowCastingMode = ShadowCastingMode.Off;
        lr.receiveShadows = false;
        lr.alignment = LineAlignment.TransformZ;
        lr.transform.localRotation = Quaternion.Euler(-90, 0, 0);   // halka yatay, yuz yukari
        lr.positionCount = segments;
        for (int i = 0; i < segments; i++)
        {
            float a = i * Mathf.PI * 2f / segments;
            lr.SetPosition(i, new Vector3(Mathf.Cos(a) * radius, Mathf.Sin(a) * radius, 0));
        }
        lr.enabled = false;
        return lr;
    }

    static void NotWalkable(Transform t)
    {
        if (t == null) return;
        var mod = t.gameObject.AddComponent<NavMeshModifier>();
        mod.overrideArea = true;
        mod.area = 1; // Not Walkable
    }

    // ------------------------------------------------------------------ yardimcilar
    static void Truck(Transform p, Vector3 at, Material body, Material metal)
    {
        var t = new GameObject("MilitaryTruck").transform;
        t.SetParent(p); t.position = at; t.rotation = Quaternion.Euler(0, 15, 0);
        LocalBox("Chassis", t, new Vector3(0, 0.9f, 0), new Vector3(2.4f, 0.5f, 7.5f), metal);
        LocalBox("Cab", t, new Vector3(0, 1.9f, 2.6f), new Vector3(2.4f, 1.6f, 2.0f), body);
        LocalBox("Bed", t, new Vector3(0, 1.7f, -1.2f), new Vector3(2.5f, 1.2f, 4.8f), body);
        LocalBox("Canvas", t, new Vector3(0, 2.8f, -1.2f), new Vector3(2.5f, 1.0f, 4.8f), body);
        foreach (float z in new[] { 2.6f, -0.4f, -2.6f })
            foreach (int s in new[] { -1, 1 })
            {
                var w = Prim(PrimitiveType.Cylinder, "Wheel", t, Vector3.zero, new Vector3(1.1f, 0.22f, 1.1f), M("Tire", 0.03f, 0.03f, 0.03f, 0.1f));
                w.transform.localPosition = new Vector3(s * 1.15f, 0.55f, z);
                w.transform.localRotation = Quaternion.Euler(0, 0, 90);
            }
    }

    static void Car(Transform p, Vector3 at, float yaw, Material body, Material glass)
    {
        var t = new GameObject("WreckedCar").transform;
        t.SetParent(p); t.position = at; t.rotation = Quaternion.Euler(R(-3, 3), yaw, R(-4, 4));
        LocalBox("Body", t, new Vector3(0, 0.6f, 0), new Vector3(1.8f, 0.7f, 4.3f), body);
        LocalBox("Cabin", t, new Vector3(0, 1.2f, -0.2f), new Vector3(1.6f, 0.55f, 2.1f), glass);
        foreach (float z in new[] { 1.4f, -1.4f })
            foreach (int s in new[] { -1, 1 })
            {
                var w = Prim(PrimitiveType.Cylinder, "Wheel", t, Vector3.zero, new Vector3(0.65f, 0.12f, 0.65f), M("Tire", 0.03f, 0.03f, 0.03f, 0.1f));
                w.transform.localPosition = new Vector3(s * 0.85f, 0.3f, z);
                w.transform.localRotation = Quaternion.Euler(0, 0, 90);
            }
    }

    static float R(float a, float b) => a + (float)rng.NextDouble() * (b - a);

    static Transform Group(string name, Transform parent)
    {
        var g = new GameObject(name).transform;
        g.SetParent(parent);
        return g;
    }

    static GameObject Prim(PrimitiveType t, string name, Transform parent, Vector3 pos, Vector3 scale, Material m)
    {
        var go = GameObject.CreatePrimitive(t);
        go.name = name;
        go.transform.SetParent(parent, false);
        go.transform.position = pos;
        go.transform.localScale = scale;
        go.GetComponent<MeshRenderer>().sharedMaterial = m;
        return go;
    }

    static GameObject Box(string name, Transform parent, Vector3 pos, Vector3 size, Material m) => Prim(PrimitiveType.Cube, name, parent, pos, size, m);

    static GameObject Cyl(string name, Transform parent, Vector3 pos, Vector3 scale, Material m) => Prim(PrimitiveType.Cylinder, name, parent, pos, scale, m);

    static GameObject LocalBox(string name, Transform parent, Vector3 lpos, Vector3 size, Material m)
    {
        var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
        go.name = name;
        go.transform.SetParent(parent, false);
        go.transform.localPosition = lpos;
        go.transform.localScale = size;
        go.GetComponent<MeshRenderer>().sharedMaterial = m;
        return go;
    }

    static Material M(string name, float r, float g, float b, float smooth, float metal = 0f)
    {
        if (Mats.TryGetValue(name, out var cached) && cached != null) return cached;
        var m = LitMat($"{MatDir}/M_{name}.mat", new Color(r, g, b), smooth, metal);
        Mats[name] = m;
        return m;
    }

    static Material LitMat(string path, Color c, float smooth, float metal = 0f)
    {
        var m = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (m == null)
        {
            m = new Material(Shader.Find("Universal Render Pipeline/Lit"));
            AssetDatabase.CreateAsset(m, path);
        }
        m.SetColor("_BaseColor", c);
        m.SetFloat("_Smoothness", smooth);
        m.SetFloat("_Metallic", metal);
        m.enableInstancing = true;
        EditorUtility.SetDirty(m);
        return m;
    }

    static void Dir(string path)
    {
        if (AssetDatabase.IsValidFolder(path)) return;
        var parent = Path.GetDirectoryName(path).Replace('\\', '/');
        Dir(parent);
        AssetDatabase.CreateFolder(parent, Path.GetFileName(path));
    }
}
