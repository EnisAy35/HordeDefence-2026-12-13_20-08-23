using System.Linq; using HordeDefence.Combat; using UnityEditor; using UnityEngine; using UnityEngine.Rendering;
/// Uc patlama prefabini kurar: Assets/Resources/Fx/Explosion_<tur>.prefab (Explosion.At bunlari yukler). Tekrar calistirilabilir.
public static class Explosions
{
    const string Fx = "Assets/Art/Materials/Fx/";
    static Transform root;
    static Material Mat(string n, string from, System.Action<Material> set) { var p = Fx + n + ".mat"; var m = AssetDatabase.LoadAssetAtPath<Material>(p); if (m == null) { m = new Material(AssetDatabase.LoadAssetAtPath<Material>(Fx + from + ".mat")); AssetDatabase.CreateAsset(m, p); } set(m); EditorUtility.SetDirty(m); return m; }
    /// Yumusak kenar: yere ve duvara degen parcacik duz cizgiyle kesilmez.
    static void Soft(Material m, float far) { m.SetFloat("_SoftParticlesEnabled", 1); m.SetFloat("_SoftParticlesNearFadeDistance", 0); m.SetFloat("_SoftParticlesFarFadeDistance", far); m.SetVector("_SoftParticleFadeParams", new Vector4(0, 1f / far, 0, 0)); m.EnableKeyword("_SOFTPARTICLES_ON"); }
    static ParticleSystem Ps(string n, Material mat, int count, Vector2 life, Vector2 speed, Vector2 size, Color a, Color b, float gravity = 0, float delay = 0)
    {
        var go = new GameObject(n); go.transform.SetParent(root, false); go.transform.localRotation = Quaternion.Euler(-90, 0, 0); var ps = go.AddComponent<ParticleSystem>(); ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        var m = ps.main; m.loop = false; m.playOnAwake = false; m.duration = 1; m.startDelay = delay; m.simulationSpace = ParticleSystemSimulationSpace.World; m.maxParticles = count + 4; m.startLifetime = new(life.x, life.y); m.startSpeed = new(speed.x, speed.y); m.startSize = new(size.x, size.y);
        m.startColor = new ParticleSystem.MinMaxGradient(a, b); m.startRotation = new(0, Mathf.PI * 2); m.gravityModifier = gravity;
        var e = ps.emission; e.rateOverTime = 0; e.SetBursts(new[] { new ParticleSystem.Burst(0, (short)count) }); var r = go.GetComponent<ParticleSystemRenderer>(); r.sharedMaterial = mat; r.shadowCastingMode = ShadowCastingMode.Off; return ps;
    }
    static void Shape(ParticleSystem p, ParticleSystemShapeType t, float radius, float angle = 0) { var s = p.shape; s.shapeType = t; s.radius = radius; s.angle = angle; s.radiusThickness = 1; }
    static void Drag(ParticleSystem p, float d) { var l = p.limitVelocityOverLifetime; l.enabled = true; l.limit = 100; l.dampen = 0; l.drag = d; l.multiplyDragByParticleSize = false; l.multiplyDragByParticleVelocity = false; }
    static void Over(ParticleSystem p, float s0, float s1, float peak, params (Color c, float t)[] col)
    {
        var s = p.sizeOverLifetime; s.enabled = true; s.size = new(1, new AnimationCurve(new Keyframe(0, s0, 0, (s1 - s0) * 3), new Keyframe(1, s1, 0, 0)));
        var c = p.colorOverLifetime; c.enabled = true; var g = new Gradient(); if (col.Length == 0) col = new[] { (Color.white, 0f), (Color.white, 1f) };
        g.SetKeys(col.Select(k => new GradientColorKey(k.c, k.t)).ToArray(), new[] { new GradientAlphaKey(peak > 0 ? 0 : 1, 0), new GradientAlphaKey(1, Mathf.Max(peak, .01f)), new GradientAlphaKey(.75f, .5f), new GradientAlphaKey(0, 1) }); c.color = g;
    }
    static void Sheet(ParticleSystem p) { var t = p.textureSheetAnimation; t.enabled = true; t.numTilesX = t.numTilesY = 2; t.frameOverTime = new(0); t.startFrame = new(0, .99f); }
    static void Spin(ParticleSystem p, float v) { var r = p.rotationOverLifetime; r.enabled = true; r.z = new(-v, v); }

    public static string Apply()
    {
        foreach (var n in new[] { "Grenade", "Shell", "Mortar" }) { var ip = $"Assets/Resources/Fx/Icon_{n}.png"; AssetDatabase.ImportAsset(ip); var t2 = (TextureImporter)AssetImporter.GetAtPath(ip); t2.alphaIsTransparency = true; t2.mipmapEnabled = true; t2.wrapMode = TextureWrapMode.Clamp; t2.SaveAndReimport(); }
        AssetDatabase.ImportAsset(Fx + "T_Scorch.png"); var ti = (TextureImporter)AssetImporter.GetAtPath(Fx + "T_Scorch.png"); ti.alphaIsTransparency = true; ti.wrapMode = TextureWrapMode.Clamp; ti.SaveAndReimport();
        flame = Mat("M_BlastFire", "M_Flame", m => Soft(m, .7f)); ember = AssetDatabase.LoadAssetAtPath<Material>(Fx + "M_Ember.mat");
        dust = Mat("M_BlastDust", "M_SmokePuff", m => { m.SetColor("_BaseColor", new Color(.42f, .36f, .29f, 1)); Soft(m, .8f); });
        earth = Mat("M_BlastEarth", "M_SmokePuff", m => { m.SetColor("_BaseColor", new Color(.17f, .125f, .085f, 1.7f)); Soft(m, .5f); });
        dark = Mat("M_BlastSmoke", "M_SmokePuff", m => { m.SetColor("_BaseColor", new Color(.15f, .138f, .13f, 1.4f)); Soft(m, 1.2f); });
        burn = Mat("M_Scorch", "M_BloodPool", m => { m.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture2D>(Fx + "T_Scorch.png")); m.SetColor("_BaseColor", Color.white); m.SetFloat("_Smoothness", 0); m.SetFloat("_SpecularHighlights", 0); m.SetFloat("_EnvironmentReflections", 0); m.EnableKeyword("_SPECULARHIGHLIGHTS_OFF"); m.EnableKeyword("_ENVIRONMENTREFLECTIONS_OFF"); });
        chunk = AssetDatabase.LoadAssetAtPath<Material>("Assets/Art/Materials/Fx/M_Rubble.mat"); if (chunk == null) { chunk = new Material(Shader.Find("Universal Render Pipeline/Lit")); chunk.SetColor("_BaseColor", new Color(.13f, .12f, .11f)); chunk.SetFloat("_Smoothness", .1f); AssetDatabase.CreateAsset(chunk, "Assets/Art/Materials/Fx/M_Rubble.mat"); }
        foreach (var d in new[] { "Assets/Resources", "Assets/Resources/Fx" }) if (!AssetDatabase.IsValidFolder(d)) AssetDatabase.CreateFolder(System.IO.Path.GetDirectoryName(d).Replace('\\', '/'), System.IO.Path.GetFileName(d));
        //                           olum hasar  yaricap serme sendeleme  savurma            yukari              boy  alev duman toprak kivilcim sarsinti
        Make(ExplosiveKind.Grenade, 4, 170, 2.8f, 2.9f, 4.5f, new(2f, 4.6f),    new(2f, 3.6f),     .5f,  12, 14, 10, 40, .25f);
        Make(ExplosiveKind.Shell,   5, 240, 3.8f, 4.5f, 6.5f, new(2.6f, 6.6f),  new(2.2f, 4.4f),   .8f,  34, 24, 10, 60, .45f);
        Make(ExplosiveKind.Mortar,  6, 280, 4.8f, 6.2f, 8.5f, new(2.6f, 7f),    new(3f, 6.2f),     1.15f, 16, 34, 60, 24, .75f);
        AssetDatabase.SaveAssets(); return "3 patlama hazir";
    }
    static Material flame, earth, dark, dust, ember, burn, chunk;
    static void Make(ExplosiveKind kind, int kills, float dmg, float dr, float kr, float sr, Vector2 thr, Vector2 up, float k, int nFire, int nSmoke, int nDirt, int nSpark, float shake)
    {
        var go = new GameObject("Explosion_" + kind); root = go.transform; var ex = go.AddComponent<Explosion>(); float v = Mathf.Sqrt(k);
        ex.kind = kind; ex.maxKills = kills; ex.maxGore = Mathf.Min(kills, 4); ex.damage = dmg; ex.damageRadius = dr; ex.knockRadius = kr; ex.shoveRadius = sr; ex.throwSpeed = thr; ex.throwUp = up; ex.shake = shake; ex.scorchSize = 5.5f * k;

        var core = Ps("Core", ember, 3, new(.06f, .11f), new(0, 0), new(1.8f, 2.4f), Color.white, Color.white); core.transform.localPosition = Vector3.up * .7f; Over(core, .5f, 1f, 0);
        var fire = Ps("Fireball", flame, nFire, new(.35f, .8f), new(3.5f, 11f), new(1.6f, 3.2f), Color.white, new Color(1, .72f, .5f)); Shape(fire, ParticleSystemShapeType.Hemisphere, .4f); fire.transform.localPosition = Vector3.up * .7f; Drag(fire, 5f); Sheet(fire); Spin(fire, 1.5f); Over(fire, .45f, 1.25f, 0, (Color.white, 0), (new Color(1, .55f, .28f), .45f), (new Color(.35f, .12f, .06f), 1));
        var boil = Ps("Smoke", kind == ExplosiveKind.Mortar ? dust : dark, nSmoke, new(1.8f, 3.8f), new(3f, 9f), new(1.8f, 3.4f), new Color(1, .95f, .9f, 1f), new Color(.6f, .58f, .56f, .9f), -.05f, .05f); Shape(boil, ParticleSystemShapeType.Hemisphere, .5f); boil.transform.localPosition = Vector3.up * .6f; Drag(boil, 3.2f); Sheet(boil); Spin(boil, .5f); Over(boil, .5f, 2f, .08f);
        var col = Ps("Column", dark, kind == ExplosiveKind.Grenade ? 4 : 12, new(3f, 5.5f), new(3f, 8.5f), new(1.4f, 2.4f), new Color(1, .95f, .9f, .6f), new Color(.7f, .68f, .66f, .4f), -.03f, .1f); Shape(col, ParticleSystemShapeType.Cone, .35f, 9); Drag(col, 1.5f); Sheet(col); Spin(col, .3f); Over(col, .6f, 2.3f, .12f);
        var ring = Ps("DustRing", dust, 34, new(.9f, 1.9f), new(9f, 15f), new(1f, 2f), new Color(1, 1, 1, .6f), new Color(.8f, .8f, .8f, .35f)); Shape(ring, ParticleSystemShapeType.Circle, .6f); { var s = ring.shape; s.radiusThickness = 0; } ring.transform.localPosition = Vector3.up * .35f; Drag(ring, 4.2f); Sheet(ring); Spin(ring, .6f); Over(ring, .4f, 1.9f, .05f);
        var dirt = Ps("Dirt", earth, nDirt, new(.6f, 1.4f), kind == ExplosiveKind.Mortar ? new(8f, 21f) : new(7f, 15f), new(.5f, 1.1f), new Color(.6f, .55f, .5f, .9f), new Color(.35f, .32f, .3f, .8f), 1.4f); Shape(dirt, ParticleSystemShapeType.Cone, .3f, kind == ExplosiveKind.Mortar ? 17 : 32); Sheet(dirt); Over(dirt, .5f, 1.8f, 0);
        var spark = Ps("Sparks", ember, nSpark, new(.35f, 1.1f), new(9f, 24f), new(.035f, .08f), Color.white, Color.white, 1.2f); Shape(spark, ParticleSystemShapeType.Hemisphere, .2f); Drag(spark, 1.4f); Over(spark, 1f, .3f, 0); { var r = spark.GetComponent<ParticleSystemRenderer>(); r.renderMode = ParticleSystemRenderMode.Stretch; r.velocityScale = .035f; r.lengthScale = 1.5f; }
        var rub = Ps("Rubble", chunk, 26, new(1.6f, 3f), new(5f, 14f), new(.05f, .17f), Color.white, Color.white, 2f); Shape(rub, ParticleSystemShapeType.Cone, .4f, 52); { var r = rub.GetComponent<ParticleSystemRenderer>(); r.renderMode = ParticleSystemRenderMode.Mesh; r.mesh = Resources.GetBuiltinResource<Mesh>("Cube.fbx"); r.shadowCastingMode = ShadowCastingMode.On; var m = rub.main; m.startRotation3D = true; m.startRotationX = m.startRotationY = m.startRotationZ = new(0, 6.28f); var ro = rub.rotationOverLifetime; ro.enabled = true; ro.separateAxes = true; ro.x = ro.y = ro.z = new(-9, 9); var c = rub.collision; c.enabled = true; c.type = ParticleSystemCollisionType.Planes; var pl = new GameObject("Ground").transform; pl.SetParent(root, false); pl.localPosition = Vector3.up * .04f; c.AddPlane(pl); c.bounce = .3f; c.dampen = .45f; var s = rub.sizeOverLifetime; s.enabled = true; s.size = new(1, new AnimationCurve(new Keyframe(0, 1), new Keyframe(.85f, 1), new Keyframe(1, 0))); }

        var l = new GameObject("Flash").AddComponent<Light>(); l.transform.SetParent(root, false); l.transform.localPosition = Vector3.up * 1.6f; l.type = LightType.Point; l.color = new Color(1, .62f, .3f); l.intensity = 170; l.range = 18; l.enabled = false; ex.flash = l;
        var q = GameObject.CreatePrimitive(PrimitiveType.Quad); Object.DestroyImmediate(q.GetComponent<Collider>()); q.name = "Scorch"; q.transform.SetParent(root, false); q.transform.localRotation = Quaternion.Euler(90, 0, 0); var qr = q.GetComponent<MeshRenderer>(); qr.sharedMaterial = burn; qr.shadowCastingMode = ShadowCastingMode.Off; ex.scorch = qr;
        foreach (var p in go.GetComponentsInChildren<ParticleSystem>())
        {   // boy: parcacik buyuklugu k, hizi kok(k) ile kuculur
            if (p.name == "Sparks" || p.name == "Rubble") continue; var m = p.main; var z = m.startSize; m.startSize = new(z.constantMin * k, z.constantMax * k); var sp = m.startSpeed; m.startSpeed = new(sp.constantMin * v, sp.constantMax * v);
        }
        l.intensity *= k; l.range *= v;
        PrefabUtility.SaveAsPrefabAsset(go, $"Assets/Resources/Fx/Explosion_{kind}.prefab"); Object.DestroyImmediate(go);
    }
}
