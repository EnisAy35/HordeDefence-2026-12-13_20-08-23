// Beton duvarin yerine iki katli demir duvar + iki gozetleme kulesi. Tekrar calistirilabilir. Modeller: Tools/Blender/build_steel_wall.py --export
// Eski beton parcalarin collider'lari kullanilir (govde yerinde, ust kat 3 m yukarida), gorunusleri kapatilir.
//   unity command script run --file Tools/Unity/SteelWall.cs --entry SteelWall.Apply
using System.Collections.Generic; using System.Linq; using UnityEditor; using UnityEditor.SceneManagement; using UnityEngine; using UnityEngine.AI; using HordeDefence.Combat; using HordeDefence.Units; using HordeDefence.Visuals;
public static class SteelWall
{
    const string Props = "Assets/Art/Models/Env/Props/", Mat = "Assets/Art/Materials/Environment/"; const float D1 = 1.9f, D2 = 4.3f, TX = 8.95f, TZ = 3.75f, TD = 6.4f, GH = 3.7f, X0 = 3.55f, MW = 2.09f;
    static Transform col, vis, covers; const float Foot = 2.25f + D1 / .4478f; static Dictionary<string, Material> slot;

    public static string Apply()
    {
        if (Application.isPlaying) return "HATA: once Play'den cik";
        Materials(); var wall = Object.FindObjectsByType<Transform>(FindObjectsInactive.Include).First(t => t.name == "DefenceWall"); covers = wall.Find("CoverPoints"); var visuals = GameObject.Find("Visuals").transform;
        foreach (var o in new[] { wall.Find("SteelWall"), visuals.Find("SteelWall"), covers.Find("SteelWall") }) if (o) Object.DestroyImmediate(o.gameObject);
        col = New("SteelWall", wall); vis = New("SteelWall", visuals); var cv = New("SteelWall", covers);
        shift = D2 + .35f - covers.Cast<Transform>().Where(t => t.name == "Cover_Low" && Mathf.Abs(t.position.z - .35f) < .02f).Min(t => t.position.y);   // ust katin su anki yuksekligine gore
        foreach (Transform t in wall)
        {
            if (t.name == "Rampart") { Hide(t); t.localScale = new Vector3(t.localScale.x, D1, t.localScale.z); t.position = new Vector3(t.position.x, D1 / 2, t.position.z); }
            else if (t.name == "GateBridge") t.gameObject.SetActive(false);
            else if (t.name is "Parapet" or "ParapetCap" or "FiringStep" || t.name.StartsWith("Merlon")) { Hide(t); Raise(t); }
            else if (t.name == "Ramp") { t.GetComponent<Renderer>().sharedMaterial = slot["WallSteel"]; Physics.SyncTransforms(); t.position += Vector3.up * (D1 - t.GetComponent<Collider>().bounds.max.y); }
            else if (t.name == "RampRail") { SeeThrough(t); Vector3 a = new(t.position.x, .62f, Foot), b = new(t.position.x, D1 + .62f, 2.25f); t.position = (a + b) / 2; t.localScale = new Vector3(t.localScale.x, t.localScale.y, (b - a).magnitude); }
            else if (t.name is "FloodPole" or "FloodLight") Raise(t);
        }
        foreach (Transform t in covers) if (t.GetComponent<CoverPoint>() && Mathf.Abs(t.position.z - .35f) < .02f) Raise(t);
        foreach (Transform t in covers) if (t.GetComponent<CoverPoint>() && Mathf.Abs(Mathf.Abs(t.position.x) - 3f) < .05f && t.position.y > D2) t.position = new Vector3(Mathf.Sign(t.position.x) * 2.65f, t.position.y, t.position.z);   // kilavuz kolon onunu kapatiyordu
        foreach (var t in visuals.Find("Lamps").Cast<Transform>()) if (t.name == "SM_FloodLight" || (t.TryGetComponent<Light>(out var l) && l.range > 40)) Raise(t);
        foreach (var sl in covers.GetComponentsInChildren<StackLine>()) sl.length = Mathf.Min(sl.length, 3.9f);      // kule ayaklarina kadar

        var cut = vis.gameObject.AddComponent<WallCutaway>();
        foreach (var n in new[] { "Wall_Top", "Wall_Gatehouse" }) Model(n, vis);
        for (int s = -1; s <= 1; s += 2)
        {
            string k = s < 0 ? "_L" : "_R"; Model("Wall" + k, vis); Model("Tower" + k, vis);
            cut.items.Add(new WallCutaway.Item { renderer = Model("Deck" + k, vis), zone = Zone(s * 3f, s * 14f, D1, D2 - .4f, -.6f, 2.6f) });
            cut.items.Add(new WallCutaway.Item { renderer = Model("Roof" + k, vis), zone = Zone(s * 7.8f, s * 10.1f, TD, TD + 2f, 2.6f, 4.9f) });
            Side(s, cv);
        }
        // orta: ust kopru, kapi ustu sac, kilavuz kolonlar
        Box("Kopru", -X0, X0, D2 - .2f, D2, -.48f, 2.4f); Box("KapiUstu", -3.1f, 3.1f, GH, D2, -.48f, -.38f); Box("Korkuluk", -5.4f, 5.4f, D2, D2 + 1.02f, 2.31f, 2.37f);
        Gate(wall.Find("Gate"));
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene()); EditorSceneManager.SaveOpenScenes(); AssetDatabase.SaveAssets();
        return $"TAMAM collider={col.childCount} siper={cv.childCount}";
    }

    static void Side(int s, Transform cv)
    {
        void B(string n, float a, float b, float y0, float y1, float z0, float z1) => Box(n, s * a, s * b, y0, y1, z0, z1);
        // orta kat on yuzu: alt zirh, ust zirh, pencere aralari
        B("OrtaAlt", 3f, 14f, D1, D1 + 1.02f, -.6f, -.42f); B("OrtaUst", 3f, 14f, D1 + 1.86f, D2, -.6f, -.42f);
        float e = 3f; for (int i = 0; i < 5; i++) { float c = X0 + (i + .5f) * MW; B("Ara", e, c - .68f, D1 + 1.02f, D1 + 1.86f, -.6f, -.42f); e = c + .68f; Cover(cv, "Cover_Mid", new Vector3(s * c, D1, .15f)); } B("Ara", e, 14f, D1 + 1.02f, D1 + 1.86f, -.6f, -.42f);
        B("KapiYani", 2.97f, 3.05f, D1, D2, -.5f, 2.4f); B("Uc", 13.97f, 14.03f, D1, D2, -.6f, 2.4f); B("Kolon", 3.02f, 3.55f, 0, D2 + 1.6f, -1.05f, -.45f);
        // ust doseme (merdiven boslugu acik) ve korkuluklar
        B("Doseme", X0, 14f, D2 - .2f, D2, -.48f, 1.38f); B("Doseme", X0, 5.4f, D2 - .2f, D2, 1.38f, 2.4f); B("Doseme", 9.9f, 14f, D2 - .2f, D2, 1.38f, 2.4f);
        B("Korkuluk", 5.8f, 9.05f, D2, D2 + 1.02f, 1.37f, 1.43f); B("Korkuluk", 9.9f, 14f, D2, D2 + 1.02f, 2.31f, 2.37f); B("Korkuluk", 4.2f, 10.15f, D1, D1 + 1.02f, 2.31f, 2.37f);
        Slope("Merdiven", new Vector3(s * 9.7f, D1, 1.875f), new Vector3(s * 5.4f, D2, 1.875f), .85f);
        // rampa yanlari: asker yandan (0,75 m basamakla) degil onden girsin; tekme saci ve korkuluk dikmeleri
        foreach (float rx in new[] { 10.25f, 12.95f })
        {
            Vector3 f = new(s * rx, 0, Foot), t0 = new(s * rx, D1, 2.25f), up = Vector3.up; Slope("RampaKenar", f + up * .45f, t0 + up * .45f, .06f, .9f);
            var q = Quaternion.LookRotation(t0 - f); Plate(f + up * .1f + (t0 - f) / 2, q, new Vector3(.05f, .24f, (t0 - f).magnitude));
            for (int i = 0; i < 6; i++) Plate(Vector3.Lerp(f, t0, .06f + i * .17f) + up * .31f, Quaternion.identity, new Vector3(.05f, .66f, .05f));
        }
        // kule
        float x = s * TX, h = 1.05f;
        // merdiven yanlari da kapali: asker basamaga yandan degil bastan basar
        Slope("MerdivenKenar", new Vector3(s * 9.5f, D1 + .4f, 1.41f), new Vector3(s * 5.4f, D2 + .4f, 1.41f), .05f, .8f);
        Box("KuleDoseme", x - 1.17f, x + 1.17f, TD - .15f, TD, TZ - 1.17f, TZ + 1.17f); Box("KuleOn", x - 1.13f, x + 1.13f, TD, TD + 1.06f, TZ - 1.15f, TZ - 1.04f);
        Box("KuleYan", x - 1.13f, x - 1.07f, TD, TD + 1.06f, TZ - h, TZ + h); Box("KuleYan", x + 1.07f, x + 1.13f, TD, TD + 1.06f, TZ - h, TZ + h); B("KuleArka", TX - h, TX + .18f, TD, TD + 1.02f, TZ + 1.07f, TZ + 1.13f);
        for (int a = -1; a <= 1; a += 2) for (int b = -1; b <= 1; b += 2) Box("KuleAyak", x + a * .95f - .08f, x + a * .95f + .08f, 0, TD - .15f, TZ + b * .95f - .08f, TZ + b * .95f + .08f);
        Cover(cv, "Cover_Tower", new Vector3(x, TD, TZ - .47f));
        // tek cikis: arkadaki tirmanma merdiveni (yalniz askerler)
        var lt = New("Ladder", col); lt.SetPositionAndRotation(new Vector3(s * (TX + .56f), 0, TZ + h + .2f), Quaternion.Euler(0, 180, 0)); var ld = lt.gameObject.AddComponent<Ladder>(); ld.height = TD;
        var lk = lt.gameObject.AddComponent<Unity.AI.Navigation.NavMeshLink>(); lk.startPoint = lt.InverseTransformPoint(ld.Bottom); lk.endPoint = lt.InverseTransformPoint(ld.Top); lk.width = 0; lk.bidirectional = true; lk.area = Ladder.Area; lk.UpdateLink();
    }

    static void Gate(Transform g)
    {
        foreach (Transform t in g.Cast<Transform>().ToArray()) if (t.name.StartsWith("SM_SteelGate")) Object.DestroyImmediate(t.gameObject);
        Hide(g); g.localScale = Vector3.one; g.position = new Vector3(0, GH / 2, -.66f);
        var b = g.GetComponent<BoxCollider>(); b.size = new Vector3(6, GH, .25f); b.center = Vector3.zero; var o = g.GetComponent<NavMeshObstacle>(); o.size = new Vector3(6, GH, .25f); o.center = Vector3.zero;
        var st = g.GetComponent<Structure>(); st.liftHeight = GH; st.lowerLeaf = Model("Gate_Alt", g, "SM_Steel").transform; st.upperLeaf = Model("Gate_Ust", g, "SM_Steel").transform;
        st.lowerLeaf.localPosition = new Vector3(0, -GH / 2, -.08f); st.upperLeaf.localPosition = new Vector3(0, 0, .04f); foreach (var l in new[] { st.lowerLeaf, st.upperLeaf }) l.gameObject.isStatic = false; EditorUtility.SetDirty(st);
    }

    // ---- yardimcilar
    static Transform New(string n, Transform p) { var t = new GameObject(n).transform; t.SetParent(p, false); return t; }
    static void Hide(Transform t) { if (t.TryGetComponent<Renderer>(out var r)) r.enabled = false; }
    static float shift; static void Raise(Transform t) => t.position += Vector3.up * shift;                   // ikinci calistirmada shift = 0
    static Bounds Zone(float a, float b, float y0, float y1, float z0, float z1) { var q = new Bounds(); q.SetMinMax(new Vector3(Mathf.Min(a, b), y0, z0), new Vector3(Mathf.Max(a, b), y1, z1)); return q; }
    static void Box(string n, float a, float b, float y0, float y1, float z0, float z1) { var q = Zone(a, b, y0, y1, z0, z1); var t = New(n, col); t.position = q.center; t.gameObject.AddComponent<BoxCollider>().size = q.size; t.gameObject.isStatic = true; SeeThrough(t); }
    /// <summary>Parmaklik korkuluklar gorusu ve mermiyi kesmez: duvardaki asker iceriye de ates eder.</summary>
    public static bool SeeThrough(Transform t) { if (t.name is not ("Korkuluk" or "KuleArka" or "RampRail" or "RampaKenar" or "MerdivenKenar")) return false; t.gameObject.layer = Health.SeeThroughLayer; return true; }
    static void Plate(Vector3 p, Quaternion q, Vector3 z) { var o = GameObject.CreatePrimitive(PrimitiveType.Cube); Object.DestroyImmediate(o.GetComponent<Collider>()); o.name = "RampaSac"; o.transform.SetParent(vis, false); o.transform.SetPositionAndRotation(p, q); o.transform.localScale = z; o.GetComponent<Renderer>().sharedMaterial = slot["WallTrim"]; o.isStatic = true; }
    static void Slope(string n, Vector3 a, Vector3 b, float w, float h = .12f) { var t = New(n, col); SeeThrough(t); var r = Quaternion.LookRotation(b - a); t.SetPositionAndRotation((a + b) / 2 - r * Vector3.up * (h > .2f ? 0 : .06f), r); if (h > .2f) { var m = t.gameObject.AddComponent<Unity.AI.Navigation.NavMeshModifier>(); m.overrideArea = true; m.area = 1; } t.gameObject.AddComponent<BoxCollider>().size = new Vector3(w, h, (b - a).magnitude + .1f); t.gameObject.isStatic = true; }
    static void Cover(Transform p, string n, Vector3 at) { var t = New(n, p); t.SetPositionAndRotation(at, Quaternion.Euler(0, 180, 0)); t.gameObject.AddComponent<CoverPoint>().height = CoverHeight.Low; }
    static MeshRenderer Model(string n, Transform p, string pre = "SM_Steel")
    {
        string path = Props + pre + n + ".fbx"; var mi = (ModelImporter)AssetImporter.GetAtPath(path);
        if (mi.importAnimation || !mi.isReadable) { mi.isReadable = true; mi.importAnimation = false; mi.animationType = ModelImporterAnimationType.None; mi.importTangents = ModelImporterTangents.None; mi.materialImportMode = ModelImporterMaterialImportMode.ImportViaMaterialDescription; mi.SaveAndReimport(); }
        var src = AssetDatabase.LoadAssetAtPath<GameObject>(path).GetComponentInChildren<MeshRenderer>(); var t = New(pre + n, p); t.gameObject.AddComponent<MeshFilter>().sharedMesh = src.GetComponent<MeshFilter>().sharedMesh;
        var r = t.gameObject.AddComponent<MeshRenderer>(); r.sharedMaterials = src.sharedMaterials.Select(m => slot[m.name]).ToArray(); return r;
    }
    static void Materials()
    {
        // boyali celik: pasli metal dokusunun pasi buyuk olcude boyanir, yalniz iz kalir
        const string src = "Assets/Art/Textures/Env/T_Metal_Albedo.png", dst = "Assets/Art/Textures/Env/T_SteelPaint_Albedo.png";
        if (!System.IO.File.Exists(dst))
        {
            var t = new Texture2D(2, 2); t.LoadImage(System.IO.File.ReadAllBytes(src)); var px = t.GetPixels(); float mean = px.Average(q => q.grayscale);
            for (int i = 0; i < px.Length; i++) { float g = Mathf.Lerp(mean, px[i].grayscale, .55f); px[i] = Color.Lerp(new Color(g, g, g), px[i], .14f); }
            t.SetPixels(px); System.IO.File.WriteAllBytes(dst, t.EncodeToPNG()); Object.DestroyImmediate(t); AssetDatabase.ImportAsset(dst); var from = (TextureImporter)AssetImporter.GetAtPath(src); var to = (TextureImporter)AssetImporter.GetAtPath(dst); EditorUtility.CopySerialized(from, to); to.SaveAndReimport();
        }
        var paint = AssetDatabase.LoadAssetAtPath<Texture2D>(dst);
        Material M(string n, Color c, float smooth, float metal)
        {
            var m = AssetDatabase.LoadAssetAtPath<Material>(Mat + n + ".mat"); if (m == null) { m = new Material(AssetDatabase.LoadAssetAtPath<Material>(Mat + "M_Steel.mat")); AssetDatabase.CreateAsset(m, Mat + n + ".mat"); }
            m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", smooth); m.SetFloat("_Metallic", metal); m.SetTexture("_AlbedoTex", paint); m.SetFloat("_Macro", .2f); m.SetFloat("_Grime", .08f); m.SetFloat("_Vary", .2f); EditorUtility.SetDirty(m); return m;
        }
        Material L(string n) => AssetDatabase.LoadAssetAtPath<Material>(Mat + n + ".mat");
        slot = new() { ["WallSteel"] = M("M_WallSteel", new Color(.115f, .121f, .132f), .40f, .55f), ["WallTrim"] = M("M_WallTrim", new Color(.185f, .192f, .205f), .48f, .65f), ["Hazard"] = L("M_Hazard"), ["Rust"] = L("M_Rust"), ["Dark"] = L("M_Dark"), ["LightRed"] = L("M_LightRed") };
    }
}
