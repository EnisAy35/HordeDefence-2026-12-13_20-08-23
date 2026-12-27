// Bina yukseltmeleri (Baraka, Sivil Merkezi, Teknoloji Merkezi): malzemeler, parca prefab'lari, tanim asset'leri ve sahnedeki HER binaya olcum.
// Tekrar calistirilabilir; elle yerlestirilen hicbir nesneye dokunmaz. Modeller: Tools/Blender/build_upgrade_props.py, build_upgrade_people.py
//   unity command script run --file Tools/Unity/BuildingUpgrades.cs --entry BuildingUpgrades.Apply
using System.Collections.Generic; using System.Linq; using System.Text; using UnityEditor; using UnityEditor.SceneManagement; using UnityEngine; using UnityEngine.Rendering; using HordeDefence.Buildings; using HordeDefence.UI;
public static class BuildingUpgrades
{
    const string Mod = "Assets/Art/Models/Env/Upgrades/", Env = "Assets/Art/Materials/Environment/", Mat = "Assets/Art/Materials/Upgrades/", Tex = "Assets/Art/Textures/Upgrades/", Pre = "Assets/Prefabs/Buildings/", Data = "Assets/Data/Buildings/";
    static readonly Dictionary<string, string> Alias = new() { ["Olive"] = "MilitaryOlive", ["Canvas"] = "TruckCanvas", ["Sand"] = "Sandbag", ["Wood"] = "CrateWood", ["Glass"] = "WindowGlass", ["Rubber"] = "Tire", ["Lamp"] = "LampEmissive", ["Wall"] = "Facade_Brick" };

    public static string Apply()
    {
        if (Application.isPlaying) return "HATA: once Play'den cik";
        foreach (var d in new[] { Mat, Pre, Data }) System.IO.Directory.CreateDirectory(d);
        AssetDatabase.Refresh(); Import();
        EnvMat("PaintPale", "M_Steel", new Color(.52f, .52f, .48f), .35f, .1f); EnvMat("ClothBlue", "M_Awning", new Color(.20f, .26f, .33f), .1f, 0); EnvMat("ClothCream", "M_Awning", new Color(.60f, .54f, .42f), .1f, 0); EnvMat("DishTrim", "M_WallTrim", null, 0, 0);
        var fol = Shader("M_Foliage", "Universal Render Pipeline/Lit"); fol.SetColor("_BaseColor", new Color(.16f, .26f, .08f)); fol.SetFloat("_Smoothness", .2f);
        var room = Room("M_RoomWarm", new Color(1f, .56f, .24f) * .62f); var cool = Room("M_RoomCool", new Color(.25f, .75f, 1f) * .55f);
        var people = Shader("M_WindowPerson", "HordeDefence/WindowPerson"); people.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture>(Tex + "T_UpPeople_Albedo.png")); var pn = AssetDatabase.LoadAssetAtPath<Texture>(Tex + "T_UpPeople_Normal.png"); var pm = AssetDatabase.LoadAssetAtPath<Texture>(Tex + "T_UpPeople_Mask.png"); people.SetTexture("_BumpMap", pn); people.SetTexture("_MaskMap", pm);
        var body = Shader("M_RoofPerson", "Universal Render Pipeline/Lit"); body.SetTexture("_BaseMap", people.GetTexture("_BaseMap")); body.SetFloat("_Smoothness", 1f);
        body.SetTexture("_BumpMap", pn); body.SetTexture("_MetallicGlossMap", pm); body.SetTexture("_OcclusionMap", pm); body.EnableKeyword("_NORMALMAP"); body.EnableKeyword("_METALLICSPECGLOSSMAP"); body.EnableKeyword("_OCCLUSIONMAP");
        GameObject Win(string n) => Prefab(n, n, people);

        Def(BuildingType.Barracks, "Baraka", "20 asker daha yerleştirilebilir.", new Color(.45f, .62f, .28f), 20, 0, false, Banner("Barracks"), new[] { Win("SM_Win_Soldier_A"), Win("SM_Win_Soldier_B") }, room,
            R(Post(), 2.8f, 2.2f), R(P("SM_Up_AmmoCrates"), 1.5f, 1.1f, 2), R(P("SM_Up_Antennas"), 1.6f, 1.4f, 1, false), R(Flood(), 1f, .9f, 2));
        Def(BuildingType.Civilian, "Sivil Merkezi", "Kurtarılan 30 sivil burada barınır.", new Color(.93f, .72f, .36f), 0, 30, false, Banner("Civilian"), new[] { Win("SM_Win_Civ_A"), Win("SM_Win_Civ_B"), Win("SM_Win_Civ_C"), Win("SM_Win_Civ_D") }, room,
            R(CivRoof(), 3.7f, 2.7f), R(Chimney(), 1.1f, 1.1f, 1, false), R(P("SM_Up_Laundry"), 3.2f, .8f), R(P("SM_Up_Planters"), 2.1f, 1.1f, 2));
        Def(BuildingType.Technology, "Teknoloji Merkezi", "Teknoloji araştırmalarını açar.", new Color(.25f, .72f, .78f), 0, 0, true, Banner("Tech"), new GameObject[0], cool,
            R(Radar(), 2.4f, 2.4f, 1, true, .6f), R(P("SM_Up_TechRack"), 2.4f, 1.4f), R(P("SM_Up_SatDish"), 1.4f, 1.4f, 2), R(P("SM_Up_Antennas"), 1.6f, 1.4f, 1, false));
        AssetDatabase.SaveAssets();
        return Sites() + Menu();
    }

    // ---------- sahne: her bina kendini olcer
    static string Sites()
    {
        var sb = new StringBuilder(); var details = Object.FindObjectsByType<MeshRenderer>().Where(r => r.name.StartsWith("SM_Bld_")).ToArray(); int n = 0;
        foreach (var box in Object.FindObjectsByType<BoxCollider>().Where(c => c.name is "Building_L" or "Building_R").OrderBy(c => c.transform.position.z))
        {
            var b = box.bounds; var d = details.OrderBy(r => Vector2.Distance(new Vector2(r.transform.position.x, r.transform.position.z), new Vector2(b.center.x, b.center.z))).FirstOrDefault();
            if (d == null || Vector2.Distance(new Vector2(d.transform.position.x, d.transform.position.z), new Vector2(b.center.x, b.center.z)) > 1f) { sb.AppendLine("model yok: " + box.name + b.center); continue; }
            if (!box.TryGetComponent<BuildingSite>(out var s)) s = box.gameObject.AddComponent<BuildingSite>();
            sb.AppendLine($"[{b.center.z:F0}] " + s.Scan(b, d, m => m.name is "M_WindowGlass" or "M_Dark" or "M_WindowLit" or "M_WindowCool")); EditorUtility.SetDirty(s); n++;
        }
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene()); EditorSceneManager.SaveOpenScenes();
        return $"bina={n}\n{sb}";
    }

    static string Menu()
    {
        var hud = Object.FindAnyObjectByType<SquadHUD>(); if (!hud.TryGetComponent<BuildingMenu>(out var m)) m = hud.gameObject.AddComponent<BuildingMenu>();
        m.upgrades = new[] { BuildingType.Barracks, BuildingType.Civilian, BuildingType.Technology }.Select(t => AssetDatabase.LoadAssetAtPath<BuildingUpgradeData>($"{Data}Upgrade_{t}.asset")).ToArray();
        EditorUtility.SetDirty(m); EditorSceneManager.SaveOpenScenes(); return "menu tamam";
    }

    // ---------- tanimlar
    static BuildingUpgradeData.RoofPart R(GameObject p, float w, float d, int n = 1, bool street = true, float min = .75f) => new() { prefab = p, size = new Vector2(w, d), count = n, nearStreet = street, minScale = min };
    static void Def(BuildingType t, string title, string desc, Color c, int sol, int civ, bool tech, GameObject banner, GameObject[] win, Material room, params BuildingUpgradeData.RoofPart[] roof)
    {
        string p = $"{Data}Upgrade_{t}.asset"; var d = AssetDatabase.LoadAssetAtPath<BuildingUpgradeData>(p);
        if (d == null) { d = ScriptableObject.CreateInstance<BuildingUpgradeData>(); AssetDatabase.CreateAsset(d, p); }
        d.type = t; d.title = title; d.description = desc; d.color = c; d.soldierCapacity = sol; d.civilianCapacity = civ; d.unlocksTechnology = tech; d.banner = banner; d.windowPeople = win; d.windowRoom = room; d.roof = roof; d.windowShare = .7f; d.maxWindows = 9; EditorUtility.SetDirty(d);
    }

    // ---------- parcalar
    static GameObject P(string n) => Prefab(n, n, null);
    static GameObject Banner(string k)
    {
        var m = Shader("M_Banner_" + k, "HordeDefence/Banner"); m.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture>($"{Tex}T_Banner_{k}.png")); m.SetTexture("_BumpMap", AssetDatabase.LoadAssetAtPath<Texture>(Tex + "T_Banner_Normal.png"));
        return Prefab("Up_Banner_" + k, "SM_Up_Banner", null, new Dictionary<string, Material> { ["Banner"] = m });
    }
    static GameObject Compose(string name, System.Action<Transform> build)
    {
        var go = new GameObject(name); build(go.transform); var p = PrefabUtility.SaveAsPrefabAsset(go, $"{Pre}{name}.prefab"); Object.DestroyImmediate(go); return p;
    }
    static Transform Add(Transform root, GameObject prefab, Vector3 at, float yaw = 0) { var t = ((GameObject)PrefabUtility.InstantiatePrefab(prefab, root)).transform; t.localPosition = at; t.localRotation = Quaternion.Euler(0, yaw, 0); return t; }
    static Material Body => Keep(Mat + "M_RoofPerson.mat");
    static GameObject Post() => Compose("Up_Barracks_Post", r => { Add(r, P("SM_Up_RoofPost"), Vector3.zero); Add(r, Prefab("SM_Roof_Soldier", "SM_Roof_Soldier", Body), Stand); });
    static GameObject Flood() => Compose("Up_Barracks_Light", r =>
    {
        Add(r, P("SM_Up_Lights"), Vector3.zero); var l = new GameObject("Spot").AddComponent<Light>(); l.transform.SetParent(r, false); l.transform.localPosition = new Vector3(0, .8f, -.2f); l.transform.localRotation = Quaternion.Euler(32, 180, 0);
        l.type = LightType.Spot; l.color = new Color(1f, .78f, .48f); l.spotAngle = 70; l.innerSpotAngle = 30; l.range = 20; l.intensity = 22; l.shadows = LightShadows.None;
    });
    static GameObject CivRoof() => Compose("Up_Civilian_Roof", r =>
    {
        Add(r, P("SM_Up_CivRoof"), Vector3.zero); string[] who = { "SM_Roof_Civ_Sit_A", "SM_Roof_Civ_Sit_B", "SM_Roof_Civ_Sit_C" };
        for (int i = 0; i < Seats.Length; i++) Add(r, Prefab(who[i % who.Length], who[i % who.Length], Body), new Vector3(Seats[i].x, 0, Seats[i].y), Seats[i].z);
        Add(r, Prefab("SM_Roof_Civ_Stand", "SM_Roof_Civ_Stand", Body), CivStand, 20);
        var l = new GameObject("Lantern").AddComponent<Light>(); l.transform.SetParent(r, false); l.transform.localPosition = Lantern; l.type = LightType.Point; l.color = new Color(1f, .66f, .34f); l.intensity = 1.3f; l.range = 6; l.shadows = LightShadows.None;
    });
    static GameObject Radar() => Compose("Up_Tech_Radar", r =>
    {
        Add(r, P("SM_Up_RadarTower"), Vector3.zero); var d = Add(r, Prefab("SM_Up_RadarDish", "SM_Up_RadarDish", null, new Dictionary<string, Material> { ["WallTrim"] = Keep(Mat + "M_DishTrim.mat") }), Mount); d.gameObject.AddComponent<UpgradeMotion>().spin = 40;
        var l = new GameObject("Blink").AddComponent<Light>(); l.transform.SetParent(r, false); l.transform.localPosition = RedLamp; l.type = LightType.Point; l.color = new Color(1f, .15f, .1f); l.intensity = 8; l.range = 5; l.shadows = LightShadows.None;
        var u = r.gameObject.AddComponent<UpgradeMotion>(); u.spin = 0; u.blink = l;
    });
    static GameObject Chimney() => Compose("Up_Civilian_Chimney", r =>
    {
        Add(r, P("SM_Up_Chimney"), Vector3.zero); var go = new GameObject("Smoke"); go.transform.SetParent(r, false); go.transform.localPosition = SmokeAt; go.transform.localRotation = Quaternion.Euler(-90, 0, 0);
        var ps = go.AddComponent<ParticleSystem>(); ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        var m = ps.main; m.loop = true; m.simulationSpace = ParticleSystemSimulationSpace.World; m.maxParticles = 60; m.startLifetime = new ParticleSystem.MinMaxCurve(4.5f, 6.5f); m.startSpeed = new ParticleSystem.MinMaxCurve(.8f, 1.2f);
        m.startSize = new ParticleSystem.MinMaxCurve(.55f, .85f); m.startRotation = new ParticleSystem.MinMaxCurve(0, Mathf.PI * 2); m.startColor = new ParticleSystem.MinMaxGradient(new Color(.62f, .6f, .6f, .9f), new Color(.45f, .44f, .45f, .7f));
        var e = ps.emission; e.rateOverTime = 9; var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Circle; sh.radius = .12f;
        var v = ps.velocityOverLifetime; v.enabled = true; v.space = ParticleSystemSimulationSpace.World; v.x = new ParticleSystem.MinMaxCurve(.1f, .45f); v.y = new ParticleSystem.MinMaxCurve(0, 0); v.z = new ParticleSystem.MinMaxCurve(-.35f, -.1f);
        var ro = ps.rotationOverLifetime; ro.enabled = true; ro.z = new ParticleSystem.MinMaxCurve(-.25f, .25f);
        var t = ps.textureSheetAnimation; t.enabled = true; t.numTilesX = t.numTilesY = 2; t.frameOverTime = new ParticleSystem.MinMaxCurve(0f); t.startFrame = new ParticleSystem.MinMaxCurve(0f, 3.99f / 4f);
        var c = ps.colorOverLifetime; c.enabled = true; var g = new Gradient(); g.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) }, new[] { new GradientAlphaKey(0, 0), new GradientAlphaKey(1, .12f), new GradientAlphaKey(.5f, .6f), new GradientAlphaKey(0, 1) }); c.color = g;
        var z = ps.sizeOverLifetime; z.enabled = true; z.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.EaseInOut(0, .45f, 1, 2.6f));
        var r2 = go.GetComponent<ParticleSystemRenderer>(); r2.sharedMaterial = Keep("Assets/Art/Materials/Fx/M_Steam.mat"); r2.shadowCastingMode = ShadowCastingMode.Off;
    });
    // Blender betiginin bildirdigi noktalar (parca uzayi; -Z sokak)
    static readonly Vector3 Stand = new(0, 0, -.08f), CivStand = new(1.45f, 0, -.95f), Lantern = new(-.2f, 1.45f, -.02f), Mount = new(0, 4.6f, 0), RedLamp = new(-.66f, 4.97f, -.66f), SmokeAt = new(0, 2.4f, 0);
    static readonly Vector3[] Seats = { new(-.95f, .72f, 0), new(-.15f, .72f, 0), new(.05f, -.82f, 180) };   // x, z, yon

    static GameObject Prefab(string name, string fbx, Material all, Dictionary<string, Material> over = null)
    {
        var src = AssetDatabase.LoadAssetAtPath<GameObject>($"{Mod}{fbx}.fbx"); if (src == null) throw new System.Exception("model yok: " + fbx);
        var go = new GameObject(name);
        foreach (var mf in src.GetComponentsInChildren<MeshFilter>())
        {
            var t = new GameObject(mf.name).transform; t.SetParent(go.transform, false); t.localPosition = mf.transform.position; t.localRotation = mf.transform.rotation; t.localScale = mf.transform.lossyScale;
            t.gameObject.AddComponent<MeshFilter>().sharedMesh = mf.sharedMesh;
            t.gameObject.AddComponent<MeshRenderer>().sharedMaterials = mf.GetComponent<MeshRenderer>().sharedMaterials.Select(m => all != null ? all : Slot(m == null ? "Steel" : m.name.Split('.')[0], over)).ToArray();
        }
        var p = PrefabUtility.SaveAsPrefabAsset(go, $"{Pre}{name}.prefab"); Object.DestroyImmediate(go); return p;
    }
    static Material Slot(string n, Dictionary<string, Material> over)
    {
        if (over != null && over.TryGetValue(n, out var o)) return o;
        var own = AssetDatabase.LoadAssetAtPath<Material>($"{Mat}M_{n}.mat"); return own != null ? own : Keep($"{Env}M_{(Alias.TryGetValue(n, out var a) ? a : n)}.mat");
    }
    static Material Keep(string p) { var m = AssetDatabase.LoadAssetAtPath<Material>(p); if (m == null) throw new System.Exception("malzeme yok: " + p); return m; }
    static Material Shader(string n, string shader)
    {
        string p = $"{Mat}{n}.mat"; var m = AssetDatabase.LoadAssetAtPath<Material>(p); var s = UnityEngine.Shader.Find(shader);
        if (m == null) { m = new Material(s); AssetDatabase.CreateAsset(m, p); } else m.shader = s; EditorUtility.SetDirty(m); return m;
    }
    static Material Room(string n, Color glow)
    {
        var m = Shader(n, "Universal Render Pipeline/Lit"); m.SetColor("_BaseColor", glow * .3f); m.SetFloat("_Smoothness", .1f); m.EnableKeyword("_EMISSION"); m.SetColor("_EmissionColor", glow); m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive; return m;
    }
    static Material EnvMat(string n, string from, Color? c, float smooth, float metal)   // donen parca: dokusu dunyaya degil nesneye bagli
    {
        string p = $"{Mat}M_{n}.mat"; var m = AssetDatabase.LoadAssetAtPath<Material>(p); if (m == null) { m = new Material(Keep(Env + from + ".mat")); AssetDatabase.CreateAsset(m, p); }
        m.SetFloat("_ObjectSpace", 1); if (c.HasValue) { m.SetColor("_BaseColor", c.Value); m.SetFloat("_Smoothness", smooth); m.SetFloat("_Metallic", metal); } EditorUtility.SetDirty(m); return m;
    }
    static void Import()
    {
        foreach (var g in AssetDatabase.FindAssets("t:Texture2D", new[] { Tex.TrimEnd('/') })) { var ti = (TextureImporter)AssetImporter.GetAtPath(AssetDatabase.GUIDToAssetPath(g)); bool nor = ti.assetPath.EndsWith("_Normal.png"), lin = ti.assetPath.EndsWith("_Mask.png"); if (ti.wrapMode == TextureWrapMode.Clamp && ti.maxTextureSize == 4096 && nor == (ti.textureType == TextureImporterType.NormalMap) && ti.sRGBTexture == !(nor || lin)) continue; ti.maxTextureSize = 4096; if (nor) ti.textureType = TextureImporterType.NormalMap; ti.sRGBTexture = !(nor || lin); ti.wrapMode = TextureWrapMode.Clamp; ti.npotScale = TextureImporterNPOTScale.None; ti.SaveAndReimport(); }
        foreach (var g in AssetDatabase.FindAssets("t:Model", new[] { Mod.TrimEnd('/') }))
        {
            var mi = (ModelImporter)AssetImporter.GetAtPath(AssetDatabase.GUIDToAssetPath(g)); if (!mi.importAnimation && mi.animationType == ModelImporterAnimationType.None) continue;
            mi.importAnimation = false; mi.animationType = ModelImporterAnimationType.None; mi.importCameras = mi.importLights = false; mi.SaveAndReimport();
        }
    }
}
