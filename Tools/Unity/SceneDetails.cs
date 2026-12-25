// Sahne ayrintisi: buhar izgaralari, dagitilmis moloz kirintisi, tente alti lambalar. Yalniz gorsel; collider ve NavMesh etkisi yok.
// Kendi gruplarini silip yeniden kurar, baska nesneye dokunmaz.  unity command script run --file Tools/Unity/SceneDetails.cs --entry SceneDetails.Apply
using System.Linq; using UnityEditor; using UnityEditor.SceneManagement; using UnityEngine; using UnityEngine.Rendering; using HordeDefence.Visuals;
public static class SceneDetails
{
    const string EnvMat = "Assets/Art/Materials/Environment/M_", Props = "Assets/Art/Models/Env/Props/";
    static Transform root;

    public static string Apply()
    {
        if (Application.isPlaying) return "HATA: once Play'den cik";
        root = GameObject.Find("Visuals").transform; var s = Steam() + Debris() + Practicals();
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene()); EditorSceneManager.SaveOpenScenes(); AssetDatabase.SaveAssets(); return "TAMAM " + s;
    }
    static Transform Group(string n) { var o = root.Find(n); if (o) Object.DestroyImmediate(o.gameObject); var g = new GameObject(n).transform; g.SetParent(root, false); return g; }
    static Material Mat(string n) => AssetDatabase.LoadAssetAtPath<Material>(EnvMat + n + ".mat");
    static MeshRenderer Shape(PrimitiveType t, string n, Transform g, Vector3 p, Vector3 s, string mat)
    {
        var o = GameObject.CreatePrimitive(t); Object.DestroyImmediate(o.GetComponent<Collider>()); o.name = n; o.transform.SetParent(g, false); o.transform.position = p; o.transform.localScale = s;
        var r = o.GetComponent<MeshRenderer>(); r.sharedMaterial = Mat(mat); r.shadowCastingMode = ShadowCastingMode.Off; return r;
    }

    // bordur dibindeki izgaralardan alcak, seyrek buhar: birimleri ortmesin diye dusuk alfa
    static string Steam()
    {
        const string fx = "Assets/Art/Materials/Fx/"; var mat = AssetDatabase.LoadAssetAtPath<Material>(fx + "M_Steam.mat");
        if (mat == null) { mat = new Material(AssetDatabase.LoadAssetAtPath<Material>(fx + "M_SmokePuff.mat")); AssetDatabase.CreateAsset(mat, fx + "M_Steam.mat"); }   // duman koyu gri: buhar acik renkli kopya
        mat.SetColor("_BaseColor", new Color(.95f, .97f, 1f, 1)); mat.SetColor("_Color", new Color(.95f, .97f, 1f, 1)); EditorUtility.SetDirty(mat);
        var g = Group("Steam"); var at = new[] { new Vector3(-9, 0, -49), new Vector3(9, 0, -32), new Vector3(-9, 0, -21), new Vector3(9, 0, 31), new Vector3(-9, 0, 25) };
        foreach (var p in at)
        {
            Shape(PrimitiveType.Cube, "Vent", g, p + Vector3.up * .012f, new Vector3(.45f, .03f, .8f), "Dark");
            for (int i = 0; i < 6; i++) Shape(PrimitiveType.Cube, "Bar", g, p + new Vector3(0, .03f, -.33f + i * .132f), new Vector3(.45f, .025f, .045f), "Steel");
            var go = new GameObject("SteamPuff"); go.transform.SetParent(g, false); go.transform.SetPositionAndRotation(p + Vector3.up * .05f, Quaternion.Euler(-90, 0, 0));
            var ps = go.AddComponent<ParticleSystem>(); ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var m = ps.main; m.loop = m.prewarm = true; m.simulationSpace = ParticleSystemSimulationSpace.World; m.maxParticles = 40; m.startLifetime = new ParticleSystem.MinMaxCurve(2.2f, 4f); m.startSpeed = new ParticleSystem.MinMaxCurve(.45f, .9f);
            m.startSize = new ParticleSystem.MinMaxCurve(.7f, 1.3f); m.startRotation = new ParticleSystem.MinMaxCurve(0, Mathf.PI * 2); m.startColor = new ParticleSystem.MinMaxGradient(new Color(1f, 1f, 1f, .42f), new Color(.92f, .95f, 1f, .26f));
            var e = ps.emission; e.rateOverTime = 9; var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Box; sh.scale = new Vector3(.35f, .7f, .02f);
            var v = ps.velocityOverLifetime; v.enabled = true; v.space = ParticleSystemSimulationSpace.World; v.x = new ParticleSystem.MinMaxCurve(-Mathf.Sign(p.x) * -.05f, Mathf.Sign(p.x) * .3f); v.y = new ParticleSystem.MinMaxCurve(0, 0); v.z = new ParticleSystem.MinMaxCurve(-.2f, .1f);
            var ro = ps.rotationOverLifetime; ro.enabled = true; ro.z = new ParticleSystem.MinMaxCurve(-.3f, .3f);
            var t = ps.textureSheetAnimation; t.enabled = true; t.numTilesX = t.numTilesY = 2; t.animation = ParticleSystemAnimationType.WholeSheet; t.frameOverTime = new ParticleSystem.MinMaxCurve(0f); t.startFrame = new ParticleSystem.MinMaxCurve(0f, 3.99f / 4f);
            var c = ps.colorOverLifetime; c.enabled = true; var gr = new Gradient(); gr.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) }, new[] { new GradientAlphaKey(0, 0), new GradientAlphaKey(1, .2f), new GradientAlphaKey(.5f, .6f), new GradientAlphaKey(0, 1) }); c.color = gr;
            var z = ps.sizeOverLifetime; z.enabled = true; z.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.EaseInOut(0, .45f, 1, 1.7f));
            var r = go.GetComponent<ParticleSystemRenderer>(); r.sharedMaterial = mat; r.shadowCastingMode = ShadowCastingMode.Off;
        }
        return $"buhar={at.Length} ";
    }

    // kirintilar biriktigi yerde: bordur, bina dibi, enkaz arabalarin cevresi
    static string Debris()
    {
        var f = Group("Debris").gameObject.AddComponent<InstancedFoliage>(); f.seed = 37;
        var ms = Enumerable.Range(1, 6).Select(i => AssetDatabase.LoadAssetAtPath<GameObject>($"{Props}SM_Rubble_0{i}.fbx").GetComponentInChildren<MeshFilter>().sharedMesh).ToArray();
        float unit = 1f / ms.Average(m => Mathf.Max(m.bounds.size.x, m.bounds.size.z));                   // olcek = metre
        void Z(string n, string mat, float x0, float x1, float y, float z0, float z1, int count, float a, float b, float clump)
        {
            var box = new Bounds(); box.SetMinMax(new Vector3(x0, y, z0), new Vector3(x1, y, z1));
            f.zones.Add(new InstancedFoliage.Zone { name = n, meshes = ms, material = Mat(mat), area = box, count = count, scale = new Vector2(a, b) * unit, clump = clump, maxTilt = 25 });
        }
        var cars = root.Find("Foliage").GetComponent<InstancedFoliage>().blockers; f.blockers.AddRange(cars);
        f.blockers.Add(new Bounds(new Vector3(0, 0, 2), new Vector3(28.4f, 20, 12)));                    // savunma duvari alani bos kalir
        foreach (int s in new[] { -1, 1 })
        {
            void S(string n, string mat, float a, float b, float y, int c, float lo, float hi, float cl) => Z(n, mat, Mathf.Min(s * a, s * b), Mathf.Max(s * a, s * b), y, -62, 46, c, lo, hi, cl);
            S("KerbStone", "Concrete", 9.2f, 9.95f, 0, 420, .05f, .16f, .9f); S("WallStone", "Concrete", 13.1f, 13.9f, .2f, 420, .06f, .24f, .85f); S("WallBrick", "Facade_Brick", 12.8f, 13.9f, .2f, 260, .08f, .2f, 1f);
        }
        foreach (var c in cars) { Z("Wreck", "Concrete", c.min.x - .9f, c.max.x + .9f, 0, c.min.z - .9f, c.max.z + .9f, 40, .04f, .13f, .5f); Z("WreckBits", "Rust", c.min.x - .6f, c.max.x + .6f, 0, c.min.z - .6f, c.max.z + .6f, 22, .04f, .11f, .5f); }
        f.Rebuild(); return $"moloz={f.InstanceCount} ";
    }

    // tente altinda gercek ampul + isik; zemin kattaki isikli pencerenin onunde ayni renkte dolgu
    static string Practicals()
    {
        var g = Group("Practicals"); var warm = new Color(1f, .62f, .30f); int n = 0;
        void L(Vector3 p, float power, bool bulb)
        {
            if (bulb) Shape(PrimitiveType.Sphere, "Bulb", g, p, Vector3.one * .13f, "WindowLit");
            var l = new GameObject("PracticalLight").AddComponent<Light>(); l.transform.SetParent(g, false); l.transform.position = p + Vector3.down * .12f; l.type = LightType.Point; l.color = warm; l.intensity = power; l.range = 5.5f; l.shadows = LightShadows.None; n++;
        }
        L(new Vector3(12.7f, 1.9f, -41.6f), 6, false);
        foreach (var p in new[] { new Vector3(-13.3f, 2.5f, -31), new Vector3(-13.3f, 2.5f, -9.3f), new Vector3(13.3f, 2.5f, -20), new Vector3(13.3f, 2.5f, 9), new Vector3(-13.3f, 2.5f, 35.6f), new Vector3(13.3f, 2.5f, 41.7f) }) L(p, 9, true);
        return $"lamba={n}";
    }
}
