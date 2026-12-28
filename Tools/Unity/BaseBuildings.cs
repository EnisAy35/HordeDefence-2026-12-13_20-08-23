// Us binalari (Kisla, Garaj), devriye araci, insa paneli, secim parlamasi. Tekrar calistirilabilir; elle yerlestirilen nesnelere dokunmaz.
// Modeller: Tools/Blender/build_base_buildings.py; devriye araci (Humvee) Tools/Blender/build_humvee.py
//   unity command script run --file Tools/Unity/BaseBuildings.cs --entry BaseBuildings.Core     (parlama + aracin NavMesh turu + yol agi)
//   unity command script run --file Tools/Unity/BaseBuildings.cs --entry BaseBuildings.Apply    (malzeme, prefab, tanim, panel)
using System.Collections.Generic; using System.Linq; using UnityEditor; using UnityEditor.SceneManagement; using UnityEngine; using UnityEngine.AI; using Unity.AI.Navigation; using HordeDefence.Visuals; using HordeDefence.Buildings; using HordeDefence.Combat; using HordeDefence.Units; using HordeDefence.UI;
public static class BaseBuildings
{
    public const string CarAgent = "Vehicle";
    public static string Core() { if (Application.isPlaying) return "HATA: once Play'den cik"; return Glow() + " | " + Nav(); }

    const string Mod = "Assets/Art/Models/Env/Base/", Env = "Assets/Art/Materials/Environment/", Up = "Assets/Art/Materials/Upgrades/", Mat = "Assets/Art/Materials/Base/", Pre = "Assets/Prefabs/Base/", Data = "Assets/Data/Buildings/", Pic = "Assets/Art/Textures/UI/";
    static readonly Dictionary<string, string> Alias = new() { ["Olive"] = "MilitaryOlive", ["Canvas"] = "TruckCanvas", ["Sand"] = "Sandbag", ["Wood"] = "CrateWood", ["Glass"] = "WindowGlass", ["Rubber"] = "Tire", ["Lamp"] = "LampEmissive" };

    public static string Apply()
    {
        if (Application.isPlaying) return "HATA: once Play'den cik";
        foreach (var d in new[] { Mat, Pre, Data, Pic }) System.IO.Directory.CreateDirectory(d); AssetDatabase.Refresh(); Import();
        var car = Car(); GameObject Op(string c) => AssetDatabase.LoadAssetAtPath<GameObject>($"Assets/Prefabs/Units/Operator_{c}.prefab");
        var bar = Def("Base_Barracks", "Kışla", "Asker yetiştirir.", new Vector2(7, 6), 2.5f, 12, Barracks(),
            P("Tüfekçi", "Dengeli atıcı, tim lideri olur.", "Rifleman", Op("Rifleman"), 8, 1), P("Ağır Makineli", "Kalabalığı durdurur, yavaştır.", "HeavyGunner", Op("HeavyGunner"), 14, 1), P("İstihkamcı", "Yakın mesafede hızlı ateş eder.", "Engineer", Op("Engineer"), 10, 1));
        var gar = Def("Base_Garage", "Garaj", "Araç üretir.", new Vector2(9, 8), 5f, 18, Garage(), P("Devriye Aracı", "Zırhlı, taretli. Zombileri ezip geçer.", "Patrol", car, 20, 0));
        var hud = Object.FindAnyObjectByType<SquadHUD>(); if (!hud.TryGetComponent<BuildPanel>(out var bp)) bp = hud.gameObject.AddComponent<BuildPanel>(); bp.buildings = new[] { bar, gar }; bp.gridMaterial = Raw("M_BuildGrid", "HordeDefence/BuildGrid"); bp.ghostMaterial = Raw("M_BuildGhost", "HordeDefence/BuildGhost"); EditorUtility.SetDirty(bp);
        foreach (var t in new[] { "Barracks", "Civilian", "Technology" }) { var u = AssetDatabase.LoadAssetAtPath<BuildingUpgradeData>($"{Data}Upgrade_{t}.asset"); u.picture = Picture("Up_" + t); EditorUtility.SetDirty(u); }
        AssetDatabase.SaveAssets(); EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene()); EditorSceneManager.SaveOpenScenes(); return "kisla, garaj, arac, panel tamam";
    }

    static Texture Picture(string n) => AssetDatabase.LoadAssetAtPath<Texture>($"{Pic}Card_{n}.png");
    static BaseBuildingData.Product P(string title, string desc, string pic, GameObject prefab, float time, int soldiers) => new() { title = title, description = desc, picture = Picture(pic), prefab = prefab, time = time, soldiers = soldiers };
    static BaseBuildingData Def(string n, string title, string desc, Vector2 size, float exit, float time, GameObject prefab, params BaseBuildingData.Product[] products)
    {
        string p = $"{Data}{n}.asset"; var d = AssetDatabase.LoadAssetAtPath<BaseBuildingData>(p); if (d == null) { d = ScriptableObject.CreateInstance<BaseBuildingData>(); AssetDatabase.CreateAsset(d, p); }
        d.title = title; d.description = desc; d.size = size; d.exitClear = exit; d.buildTime = time; d.prefab = prefab.GetComponent<BaseBuilding>(); d.products = products; d.picture = Picture(n); EditorUtility.SetDirty(d);
        using (var s = new PrefabUtility.EditPrefabContentsScope(AssetDatabase.GetAssetPath(prefab))) s.prefabContentsRoot.GetComponent<BaseBuilding>().data = d; return d;
    }

    // ---------- binalar (kok yerde, on yuz -Z)
    static GameObject Barracks() => Building("Base_Barracks", new Vector2(7, 6), 4.9f, 900, "Kışla", new Vector3(0, .15f, -1.4f), new Vector3(0, 0, -3.45f), r =>
    {
        Box(r, new Vector3(0, 1.85f, 0), new Vector3(7, 3.7f, 6));
    }, null, new[] { new Vector3(0, 2.1f, -1.4f), new Vector3(-1.14f, 1.95f, -2.6f), new Vector3(1.14f, 1.95f, -2.6f) }, 5.5f, 5f);
    static GameObject Garage() => Building("Base_Garage", new Vector2(9, 8), 5.8f, 1200, "Garaj", new Vector3(0, .08f, -1f), new Vector3(0, 0, -7f), r =>
    {
        Box(r, new Vector3(-3.3f, 2.2f, 0), new Vector3(2.4f, 4.4f, 8)); Box(r, new Vector3(3.3f, 2.2f, 0), new Vector3(2.4f, 4.4f, 8)); Box(r, new Vector3(0, 2.2f, 3.6f), new Vector3(4.2f, 4.4f, .8f)); Box(r, new Vector3(0, 4.4f, 0), new Vector3(9, 1.4f, 8));
    }, "SM_Base_Garage_Door", new[] { new Vector3(-2.83f, 2.6f, -4.3f), new Vector3(2.83f, 2.6f, -4.3f), new Vector3(0, 3f, -1f) }, 6f, 5f);

    static void Box(GameObject g, Vector3 c, Vector3 s) { var b = g.AddComponent<BoxCollider>(); b.center = c; b.size = s; }
    static GameObject Building(string n, Vector2 size, float h, float hp, string title, Vector3 spawn, Vector3 exit, System.Action<GameObject> cols, string door, Vector3[] lamps, float power, float range)
    {
        var root = new GameObject(n); cols(root); var model = Empty("Model", root.transform, Vector3.zero); Mesh("SM_" + n, model); var b = root.AddComponent<BaseBuilding>(); b.model = model; b.height = h;
        var site = Empty("Site", root.transform, Vector3.zero); Mesh("SM_Base_Site", site); site.localScale = new Vector3(size.x / 7f, 1, size.y / 6f); b.site = site;
        b.spawn = Empty("Spawn", root.transform, spawn); b.exit = Empty("Exit", root.transform, exit); b.spawn.localRotation = b.exit.localRotation = Quaternion.Euler(0, 180, 0);
        if (door != null) { b.door = Empty("Door", model, Vector3.zero); Mesh(door, b.door); }
        b.lights = lamps.Select(p => { var l = Empty("Lamp", model, p).gameObject.AddComponent<Light>(); l.type = LightType.Point; l.color = new Color(1f, .7f, .4f); l.intensity = power; l.range = range; l.shadows = LightShadows.None; return l; }).ToArray();
        var o = root.AddComponent<NavMeshObstacle>(); o.shape = NavMeshObstacleShape.Box; o.center = Vector3.up * 1.5f; o.size = new Vector3(size.x, 3, size.y); o.carving = true; o.carveOnlyStationary = false;
        var he = root.GetComponent<Health>(); he.team = Team.Structure; he.maxHp = hp; var s = root.GetComponent<Structure>(); s.kind = StructureKind.Building; s.displayName = title; s.width = size.x;
        s.smokeMaterial = Fx("M_Smoke"); s.fireMaterial = Fx("M_Fire"); return Save(root, n);
    }

    // ---------- arac (kok yerde, on yuz +Z; modeller -Z'ye bakar)
    static GameObject Car()
    {
        var root = new GameObject("Vehicle_Patrol"); var v0 = Quaternion.Euler(0, 180, 0); var a = root.AddComponent<NavMeshAgent>(); a.agentTypeID = CarType(); a.radius = 1.25f; a.height = 2.4f; a.areaMask = ~(1 << Ladder.Area); a.obstacleAvoidanceType = ObstacleAvoidanceType.NoObstacleAvoidance; a.avoidancePriority = 10;
        var h = root.AddComponent<Health>(); h.team = Team.Soldier; h.maxHp = 700; h.aimHeight = 1.2f; var c = root.AddComponent<BoxCollider>(); c.center = new Vector3(0, 1.15f, 0); c.size = new Vector3(2.2f, 1.7f, 4.95f);
        var v = root.AddComponent<Vehicle>(); v.wheelRadius = .46f; v.visual = Empty("Visual", root.transform, Vector3.zero); v.body = Empty("Body", v.visual, Vector3.zero); Mesh("SM_Veh_Patrol_Body", Turned("Shell", v.body, v0));
        v.wheels = new[] { new Vector3(-.86f, .46f, 1.62f), new Vector3(.86f, .46f, 1.62f), new Vector3(-.86f, .46f, -1.62f), new Vector3(.86f, .46f, -1.62f) }.Select(p => { var w = Empty("Wheel", v.visual, p); Mesh("SM_Veh_Patrol_Wheel", Turned("Rim", w, p.x < 0 ? v0 : Quaternion.identity)); return w; }).ToArray();
        v.turret = Empty("Turret", v.body, new Vector3(0, 1.98f, -.28f)); Mesh("SM_Veh_Patrol_Turret", Turned("Ring", v.turret, v0)); v.gun = Empty("Gun", v.turret, new Vector3(0, .42f, .70f)); Mesh("SM_Veh_Patrol_Gun", Turned("Barrel", v.gun, v0)); v.muzzle = Empty("Muzzle", v.gun, new Vector3(0, 0, 1.22f)); Gunner(v);
        foreach (float x in new[] { -.64f, .64f }) { var l = Empty("Headlight", v.body, new Vector3(x, 1f, 2.3f)).gameObject.AddComponent<Light>(); l.transform.localRotation = Quaternion.Euler(12, 0, 0); l.type = LightType.Spot; l.spotAngle = 58; l.innerSpotAngle = 25; l.range = 14; l.intensity = 14; l.color = new Color(1f, .9f, .72f); l.shadows = LightShadows.None; }
        var src = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Prefabs/Units/Operator_Rifleman.prefab"); var uc = new SerializedObject(src.GetComponent<UnitCombat>()); v.tracerMaterial = (Material)uc.FindProperty("tracerMaterial").objectReferenceValue; v.flashMaterial = (Material)uc.FindProperty("flashMaterial").objectReferenceValue;
        v.smokeMaterial = Fx("M_Smoke"); v.fireMaterial = Fx("M_Fire"); v.wreckMaterial = Slot("Wreck");
        var g = Empty("Ring", root.transform, Vector3.up * .08f); g.localRotation = Quaternion.Euler(90, 0, 0); var r = g.gameObject.AddComponent<LineRenderer>(); r.sharedMaterial = src.GetComponent<UnitController>().selectionRing.sharedMaterial; r.useWorldSpace = false; r.loop = true; r.alignment = LineAlignment.TransformZ; r.widthMultiplier = .1f; r.numCornerVertices = 2; r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        r.startColor = r.endColor = new Color(.45f, 1f, .4f, .9f); var pts = Enumerable.Range(0, 40).Select(i => { float t = i / 40f * Mathf.PI * 2, x = Mathf.Cos(t), y = Mathf.Sin(t); return new Vector3(Mathf.Sign(x) * Mathf.Pow(Mathf.Abs(x), .5f) * 1.45f, Mathf.Sign(y) * Mathf.Pow(Mathf.Abs(y), .5f) * 2.8f, 0); }).ToArray(); r.positionCount = 40; r.SetPositions(pts); v.ring = r;
        return Save(root, "Vehicle_Patrol");
    }

    /// <summary>Taretteki asker: oyunun tufekcisi (model ve malzeme ayni), iki eli kabzalarda. Noktalar: Tools/Blender/build_humvee.py</summary>
    static void Gunner(Vehicle v)
    {
        var src = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Art/Characters/Operators/SK_Operator_Rifleman.fbx"); var unit = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Prefabs/Units/Operator_Rifleman.prefab").GetComponentInChildren<SkinnedMeshRenderer>();
        var root = Empty("Gunner", v.turret, new Vector3(0, -.96f, -.10f)); var go = (GameObject)PrefabUtility.InstantiatePrefab(src, root); go.transform.localPosition = Vector3.zero; go.transform.localRotation = Quaternion.identity;
        foreach (var s in go.GetComponentsInChildren<SkinnedMeshRenderer>()) { s.sharedMaterials = unit.sharedMaterials; s.updateWhenOffscreen = false; } if (go.TryGetComponent<Animator>(out var an)) an.enabled = false;
        var g = root.gameObject.AddComponent<TurretGunner>(); g.vehicle = v; g.gripL = Empty("GripL", v.gun, new Vector3(-.072f, 0, -.325f)); g.gripR = Empty("GripR", v.gun, new Vector3(.072f, 0, -.325f)); g.beltFeed = Empty("BeltFeed", v.gun, new Vector3(-.055f, .045f, .10f));
        g.trigger = v.gun.GetComponentsInChildren<Transform>().First(t => t.name == "Gun_Trigger"); g.charger = v.gun.GetComponentsInChildren<Transform>().First(t => t.name == "Gun_ChargingHandle");
    }

    static Transform Empty(string n, Transform p, Vector3 at) { var t = new GameObject(n).transform; t.SetParent(p, false); t.localPosition = at; return t; }
    static Transform Turned(string n, Transform p, Quaternion q) { var t = Empty(n, p, Vector3.zero); t.localRotation = q; return t; }
    static GameObject Save(GameObject g, string n) { var p = PrefabUtility.SaveAsPrefabAsset(g, $"{Pre}{n}.prefab"); Object.DestroyImmediate(g); return p; }
    static void Mesh(string fbx, Transform parent)
    {
        var src = AssetDatabase.LoadAssetAtPath<GameObject>($"{Mod}{fbx}.fbx"); if (src == null) throw new System.Exception("model yok: " + fbx);
        foreach (var mf in src.GetComponentsInChildren<MeshFilter>())
        {
            var t = Empty(mf.name, parent, mf.transform.position); t.localRotation = mf.transform.rotation; t.localScale = mf.transform.lossyScale; t.gameObject.AddComponent<MeshFilter>().sharedMesh = mf.sharedMesh;
            t.gameObject.AddComponent<MeshRenderer>().sharedMaterials = mf.GetComponent<MeshRenderer>().sharedMaterials.Select(m => Slot(m == null ? "Steel" : m.name.Split('.')[0])).ToArray();
        }
    }
    /// <summary>Kendi kopyasi: dokusu nesneye bagli (yukselen bina ve giden arac ustunde doku kaymasin).</summary>
    static Material Slot(string n)
    {
        if (n == "HD_Humvee")
        {
            var h = Raw("M_Humvee", "Universal Render Pipeline/Lit"); Texture2D T(string s, bool nor, bool lin)
            {
                string q = $"Assets/Art/Textures/Vehicles/T_Humvee_{s}.png"; var ti = (TextureImporter)AssetImporter.GetAtPath(q); var want = nor ? TextureImporterType.NormalMap : TextureImporterType.Default;
                if (ti.textureType != want || ti.sRGBTexture == (nor || lin)) { ti.textureType = want; ti.sRGBTexture = !(nor || lin); ti.SaveAndReimport(); } return AssetDatabase.LoadAssetAtPath<Texture2D>(q);
            }
            h.SetTexture("_BaseMap", T("BaseColor", false, false)); h.SetTexture("_BumpMap", T("Normal", true, true)); h.SetTexture("_MetallicGlossMap", T("Mask", false, true)); h.SetTexture("_OcclusionMap", T("Mask", false, true)); h.SetFloat("_Smoothness", 1);
            h.EnableKeyword("_NORMALMAP"); h.EnableKeyword("_METALLICSPECGLOSSMAP"); h.EnableKeyword("_OCCLUSIONMAP"); EditorUtility.SetDirty(h); return h;
        }
        string p = $"{Mat}M_Base_{n}.mat"; var m = AssetDatabase.LoadAssetAtPath<Material>(p);
        if (m == null)
        {
            var s = AssetDatabase.LoadAssetAtPath<Material>(n is "PaintPale" or "ClothBlue" ? $"{Up}M_{n}.mat" : $"{Env}M_{(n is "SheetMetal" or "Wreck" ? "Steel" : Alias.TryGetValue(n, out var a) ? a : n)}.mat"); if (s == null) throw new System.Exception("malzeme yok: " + n);
            m = new Material(s); AssetDatabase.CreateAsset(m, p);
        }
        if (n == "SheetMetal") { m.SetColor("_BaseColor", new Color(.30f, .32f, .32f)); m.SetFloat("_Smoothness", .4f); m.SetFloat("_Metallic", .35f); m.SetFloat("_TileSize", 2.6f); }
        if (n == "Wreck") { m.SetColor("_BaseColor", new Color(.035f, .032f, .03f)); m.SetFloat("_Smoothness", .12f); m.SetFloat("_Metallic", 0); }
        if (m.HasProperty("_ObjectSpace")) m.SetFloat("_ObjectSpace", 1); EditorUtility.SetDirty(m); return m;
    }
    static Material Fx(string n) { var st = Object.FindObjectsByType<Structure>().First(s => s.kind == StructureKind.HQ); return n == "M_Fire" ? st.fireMaterial : st.smokeMaterial; }
    static Material Raw(string n, string shader) { string p = $"{Mat}{n}.mat"; var m = AssetDatabase.LoadAssetAtPath<Material>(p); if (m == null) { m = new Material(Shader.Find(shader)); AssetDatabase.CreateAsset(m, p); } return m; }
    static void Import()
    {
        foreach (var g in AssetDatabase.FindAssets("t:Model", new[] { Mod.TrimEnd('/') })) { var mi = (ModelImporter)AssetImporter.GetAtPath(AssetDatabase.GUIDToAssetPath(g)); if (!mi.importAnimation && mi.animationType == ModelImporterAnimationType.None) continue; mi.importAnimation = false; mi.animationType = ModelImporterAnimationType.None; mi.importCameras = mi.importLights = false; mi.SaveAndReimport(); }
        foreach (var g in AssetDatabase.FindAssets("t:Texture2D", new[] { Pic.TrimEnd('/') })) { var ti = (TextureImporter)AssetImporter.GetAtPath(AssetDatabase.GUIDToAssetPath(g)); if (ti.wrapMode == TextureWrapMode.Clamp) continue; ti.wrapMode = TextureWrapMode.Clamp; ti.npotScale = TextureImporterNPOTScale.None; ti.SaveAndReimport(); }
    }

    static string Glow()
    {
        var rd = AssetDatabase.LoadAssetAtPath<UnityEngine.Rendering.Universal.UniversalRendererData>("Assets/Settings/PC_Renderer.asset"); var f = rd.rendererFeatures.OfType<HighlightFeature>().FirstOrDefault();
        if (f == null) { f = ScriptableObject.CreateInstance<HighlightFeature>(); f.name = "Highlight"; AssetDatabase.AddObjectToAsset(f, rd); rd.rendererFeatures.Add(f); }
        AssetDatabase.TryGetGUIDAndLocalFileIdentifier(f, out _, out long id); var rs = new SerializedObject(rd); var map = rs.FindProperty("m_RendererFeatureMap"); map.arraySize = rd.rendererFeatures.Count; map.GetArrayElementAtIndex(rd.rendererFeatures.IndexOf(f)).longValue = id; rs.ApplyModifiedPropertiesWithoutUndo();
        f.shader = AssetDatabase.LoadAssetAtPath<Shader>("Assets/Art/Shaders/HDHighlight.shader"); f.fill = .12f; f.SetActive(true); EditorUtility.SetDirty(f); rd.SetDirty(); EditorUtility.SetDirty(rd); AssetDatabase.SaveAssets(); return "parlama tamam";
    }

    /// <summary>Arac icin genis yaricapli ikinci NavMesh turu.</summary>
    public static int CarType()
    {
        for (int i = 0; i < NavMesh.GetSettingsCount(); i++) { int id = NavMesh.GetSettingsByIndex(i).agentTypeID; if (NavMesh.GetSettingsNameFromID(id) == CarAgent) return id; }
        var s = NavMesh.CreateSettings(); var so = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/NavMeshAreas.asset")[0]); so.Update();
        var list = so.FindProperty("m_Settings"); var names = so.FindProperty("m_SettingNames"); int k = -1; for (int i = 0; i < list.arraySize; i++) if (list.GetArrayElementAtIndex(i).FindPropertyRelative("agentTypeID").intValue == s.agentTypeID) k = i;
        while (names.arraySize <= k) names.InsertArrayElementAtIndex(names.arraySize); names.GetArrayElementAtIndex(k).stringValue = CarAgent; var e = list.GetArrayElementAtIndex(k);
        e.FindPropertyRelative("agentRadius").floatValue = 1.25f; e.FindPropertyRelative("agentHeight").floatValue = 2.4f; e.FindPropertyRelative("agentSlope").floatValue = 20f; e.FindPropertyRelative("agentClimb").floatValue = 0.3f; e.FindPropertyRelative("minRegionArea").floatValue = 20f;
        so.ApplyModifiedProperties(); AssetDatabase.SaveAssets(); return s.agentTypeID;
    }

    static string Nav()
    {
        int type = CarType(); var scene = EditorSceneManager.GetActiveScene(); var main = Object.FindObjectsByType<NavMeshSurface>().First(q => q.agentTypeID == 0); var car = Object.FindObjectsByType<NavMeshSurface>().FirstOrDefault(q => q.agentTypeID == type);
        if (car == null) { car = main.gameObject.AddComponent<NavMeshSurface>(); car.agentTypeID = type; }
        car.collectObjects = main.collectObjects; car.useGeometry = main.useGeometry; car.layerMask = main.layerMask; car.defaultArea = main.defaultArea; car.ignoreNavMeshAgent = car.ignoreNavMeshObstacle = true;
        car.BuildNavMesh(); string p = "Assets/Scenes/TestArena/NavMesh-Vehicle.asset"; AssetDatabase.DeleteAsset(p); AssetDatabase.CreateAsset(car.navMeshData, p); EditorUtility.SetDirty(car); EditorSceneManager.MarkSceneDirty(scene); EditorSceneManager.SaveScene(scene);
        var f = new NavMeshQueryFilter { agentTypeID = type, areaMask = -1 }; bool ok = NavMesh.SamplePosition(new Vector3(0, 0, 12), out var h, 2, f); return $"arac turu={type} yol agi={ok} {h.position}";
    }
}
