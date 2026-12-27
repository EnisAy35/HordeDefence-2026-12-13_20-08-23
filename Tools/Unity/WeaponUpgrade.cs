// Yeni silah modellerini (Tools/Blender/build_weapons.py) var olan silah prefablarina yerlestirir; prefab kimlikleri ve
// askerlerdeki baglantilar korunur. Yeniden calistirilabilir:  unity command script run --file Tools/Unity/WeaponUpgrade.cs --entry WeaponUpgrade.Apply
using UnityEngine; using UnityEditor; using System.Linq; using System.IO; using System.Collections.Generic; using System.Globalization; using System.Text.RegularExpressions; using HordeDefence.Combat;
public static class WeaponUpgrade
{
    const string Dir = "Assets/Art/Weapons/", Mat = "Assets/Art/Materials/Weapons/", Pre = "Assets/Prefabs/Weapons/", Units = "Assets/Prefabs/Units/";
    static readonly string[] Classes = { "Rifleman", "HeavyGunner", "Engineer" };

    public static string Apply()
    {
        string log = "";
        foreach (var p in Directory.GetFiles(Dir + "Textures", "*.png").Select(p => p.Replace('\\', '/')))
        {
            var ti = (TextureImporter)AssetImporter.GetAtPath(p); if (ti == null) { AssetDatabase.ImportAsset(p); ti = (TextureImporter)AssetImporter.GetAtPath(p); }
            bool n = p.EndsWith("_Normal.png"), m = p.EndsWith("_Mask.png");
            ti.textureType = n ? TextureImporterType.NormalMap : TextureImporterType.Default; ti.sRGBTexture = !n && !m; ti.alphaIsTransparency = false;
            ti.maxTextureSize = 2048; ti.mipmapEnabled = true; ti.anisoLevel = 4; ti.textureCompression = TextureImporterCompression.CompressedHQ; ti.SaveAndReimport();
        }
        foreach (var c in Classes)
        {
            var mat = Atlas(c); var glass = AssetDatabase.LoadAssetAtPath<Material>(Mat + "M_Weapon_LensGlass.mat");
            string fbx = $"{Dir}SM_Weapon_{c}.fbx"; var mi = (ModelImporter)AssetImporter.GetAtPath(fbx);
            mi.animationType = ModelImporterAnimationType.None; mi.importAnimation = mi.importCameras = mi.importLights = false; mi.bakeAxisConversion = true;
            mi.materialImportMode = ModelImporterMaterialImportMode.ImportStandard; mi.meshCompression = ModelImporterMeshCompression.Off; mi.importTangents = ModelImporterTangents.CalculateMikk;
            mi.AddRemap(new AssetImporter.SourceAssetIdentifier(typeof(Material), "HD_Weapon_" + c), mat); mi.AddRemap(new AssetImporter.SourceAssetIdentifier(typeof(Material), "HD_LensGlass"), glass);
            mi.SaveAndReimport();
            var pts = Points(c);
            string pp = $"{Pre}Weapon_{c}.prefab"; var root = PrefabUtility.LoadPrefabContents(pp);
            Fill(root.transform, c, fbx, pts, null); PrefabUtility.SaveAsPrefabAsset(root, pp); PrefabUtility.UnloadPrefabContents(root);
            string gp = $"{Units}Ghost_Operator_{c}.prefab"; var g = PrefabUtility.LoadPrefabContents(gp); var w = g.transform.Find("Weapon");
            var gm = w.GetComponentsInChildren<MeshRenderer>(true).First().sharedMaterial; Fill(w, c, fbx, pts, gm); PrefabUtility.SaveAsPrefabAsset(g, gp); PrefabUtility.UnloadPrefabContents(g);
            var wi = AssetDatabase.LoadAssetAtPath<GameObject>(pp).GetComponent<WeaponInstance>();
            log += $"{c}: yuva {string.Join(",", wi.slots.Select(s => s.slot + (s.defaultPart ? "+" : "-")))} sarjor {(wi.magazine ? wi.magazine.name : "YOK")} hareket {string.Join(",", wi.motion.parts.Select(p => p.part.name))} tri {wi.GetComponentsInChildren<MeshFilter>().Sum(f => (int)f.sharedMesh.GetIndexCount(0) / 3)}\n";
        }
        AssetDatabase.SaveAssets(); return log;
    }

    static Material Atlas(string c)
    {
        string p = $"{Mat}M_Weapon_{c}.mat"; var m = AssetDatabase.LoadAssetAtPath<Material>(p);
        if (m == null) { m = new Material(Shader.Find("Universal Render Pipeline/Lit")); AssetDatabase.CreateAsset(m, p); }
        Texture2D T(string s) => AssetDatabase.LoadAssetAtPath<Texture2D>($"{Dir}Textures/T_Weapon_{c}_{s}.png");
        m.SetTexture("_BaseMap", T("BaseColor")); m.SetTexture("_BumpMap", T("Normal")); m.SetTexture("_MetallicGlossMap", T("Mask")); m.SetTexture("_OcclusionMap", T("Mask"));
        m.SetColor("_BaseColor", Color.white); m.SetFloat("_Smoothness", 1f); m.SetFloat("_OcclusionStrength", 1f); m.SetFloat("_BumpScale", 1f);
        m.EnableKeyword("_NORMALMAP"); m.EnableKeyword("_METALLICSPECGLOSSMAP"); m.EnableKeyword("_OCCLUSIONMAP"); m.enableInstancing = true; EditorUtility.SetDirty(m); return m;
    }

    static readonly string[] Fixed = { "Grip_R", "Grip_L", "Grip_L_Aim", "Muzzle", "Butt" };
    /// <summary>Eski govdeyi ve yuvalari cikarip yenisini koyar; el/namlu noktalarinin nesneleri kalir, yalniz yerleri guncellenir.</summary>
    static void Fill(Transform root, string cls, string fbx, Dictionary<string, Vector3> wp, Material ghost)
    {
        foreach (var t in root.Cast<Transform>().ToArray()) if (!Fixed.Contains(t.name)) Object.DestroyImmediate(t.gameObject);
        void Move(string n, string k) { var t = root.Find(n); if (t) t.localPosition = wp[k]; }
        Move("Grip_R", "gripR"); Move("Grip_L", "gripL"); Move("Grip_L_Aim", "gripLAim"); Move("Muzzle", "muzzle"); Move("Butt", "butt");
        var go = (GameObject)Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(fbx), root, false); go.name = "Mesh";
        foreach (var t in go.GetComponentsInChildren<Transform>()) t.name = Regex.Replace(t.name, @"\.\d+$", "");
        foreach (var r in go.GetComponentsInChildren<MeshRenderer>()) { r.shadowCastingMode = ghost ? UnityEngine.Rendering.ShadowCastingMode.Off : UnityEngine.Rendering.ShadowCastingMode.On; if (ghost) r.sharedMaterials = r.sharedMaterials.Select(_ => ghost).ToArray(); }
        Transform Deep(string n) => root.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == n);
        Vector3 P(string k) => wp.TryGetValue(k, out var v) ? v : Vector3.zero;
        var wi = root.GetComponent<WeaponInstance>(); if (wi == null) return;
        var old = wi.slots.ToDictionary(s => s.slot, s => s.equipped); wi.slots.Clear(); var cover = Deep("FeedCover");
        foreach (var kv in wp.Where(k => k.Key.StartsWith("Slot_")))
        {
            if (!System.Enum.TryParse(kv.Key.Substring(5), out AttachmentSlot sl)) continue;
            var mount = new GameObject(kv.Key).transform; mount.SetParent(root, false); mount.localPosition = kv.Value; if (cover && sl == AttachmentSlot.Optic) mount.SetParent(cover, true);
            var def = sl == AttachmentSlot.Magazine ? null : Deep("Att_" + sl); if (def) def.SetParent(mount, true);
            wi.slots.Add(new WeaponInstance.Slot { slot = sl, mount = mount, defaultPart = def ? def.gameObject : null, equipped = old.TryGetValue(sl, out var e) ? e : null });
        }
        wi.magazine = Deep("Magazine") ?? Deep("AmmoBox"); wi.feedCover = cover;
        wi.magGrip = wp.ContainsKey("magGrip") ? wp["magGrip"] : P("boxGrip"); wi.boltCatch = P("boltCatch");
        wi.charge = cls == "Engineer" ? P("charge") : Vector3.zero; wi.chargeBack = cls == "Engineer" ? P("chargeBack") : Vector3.zero;
        wi.coverLatch = P("coverLatch"); wi.coverFront = P("coverFront"); wi.feedTray = P("feedTray");
        // oynayan parcalar (yollar WeaponPoints.json "motion" blogundan)
        var wm = root.GetComponent<WeaponMotion>(); if (ghost) return; if (!wm) wm = root.gameObject.AddComponent<WeaponMotion>(); wi.motion = wm;
        var parts = new List<WeaponMotion.Part>();
        void Add(WeaponMotion.Kind k, string n, Vector3 travel, Vector3 turn = default) { var t = Deep(n); if (t) parts.Add(new WeaponMotion.Part { kind = k, part = t, travel = travel, turn = turn }); }
        float bolt = cls == "Rifleman" ? .066f : cls == "HeavyGunner" ? .072f : .056f;
        Add(WeaponMotion.Kind.Bolt, "Bolt", Vector3.back * bolt); Add(WeaponMotion.Kind.Trigger, "Trigger", Vector3.zero, new Vector3(14, 0, 0)); Add(WeaponMotion.Kind.DustCover, "DustCover", Vector3.zero, new Vector3(0, 0, -165));
        Add(WeaponMotion.Kind.Belt, "Belt", Vector3.right * .0116f); Add(WeaponMotion.Kind.Belt, "BeltDrop", Vector3.up * .0116f); if (cls == "Engineer") Add(WeaponMotion.Kind.Charge, "ChargingHandle", Vector3.back * .07f);
        wm.parts = parts.ToArray(); wm.cycle = .075f;
    }

    static Dictionary<string, Vector3> Points(string cls)
    {
        var d = new Dictionary<string, Vector3>(); var inv = CultureInfo.InvariantCulture;
        foreach (var b in File.ReadAllText(Dir + "WeaponPoints.json").Split(new[] { "\"cls\":" }, System.StringSplitOptions.None))
        {
            if (!b.TrimStart().StartsWith($"\"{cls}\"")) continue; int e = b.IndexOf("\"parts\"");
            foreach (Match m in Regex.Matches(e < 0 ? b : b.Substring(0, e), "\"name\":\\s*\"(\\w+)\",\\s*\"p\":\\s*\\[\\s*([-0-9.eE]+),\\s*([-0-9.eE]+),\\s*([-0-9.eE]+)\\s*\\]"))
                d[m.Groups[1].Value] = new Vector3(float.Parse(m.Groups[2].Value, inv), float.Parse(m.Groups[3].Value, inv), float.Parse(m.Groups[4].Value, inv));
        }
        return d;
    }
}
