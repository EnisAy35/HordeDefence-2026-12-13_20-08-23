// HordeDefence - Test sokagi + operator prefab'lari kurucu (Unity editor araclariyla, sadece primitive + URP Lit).
// Calistirma (proje kokunden):
//   unity command script run --file Tools/Unity/BuildTestArena.cs --entry BuildTestArena.All
// Tekrar calistirilabilir: sahneyi ve prefab'lari bastan uretir.
// Hareket: Animator controller (Quaternius UAL klipleri), NavMeshAgent, UnitController, NavMesh bake, RTS kontrol.
using System.Collections.Generic;
using HordeDefence.Combat;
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
    const string MixamoDir = "Assets/Art/Animations/Mixamo";   // git disi (lisans), yoksa ozellik kapali
    const string ScenePath = "Assets/Scenes/TestArena.unity";
    static readonly string[] Classes = { "Rifleman", "HeavyGunner", "Engineer" };
    const string AnimFbx = "Assets/Art/Animations/Quaternius_UAL/UAL_Standard.fbx";
    const string ControllerPath = "Assets/Art/Animations/AC_Operator.controller";
    // Blend tree: ajan hizi (m/s) -> klip, oynatma carpani. Klipler yerinde (in-place).
    // Olculen dogal zemin hizlari: Walk ~1.0-1.2, Jog ~2.9, Sprint ~3.8-4.8, Crouch_Fwd ~0.9 m/s.
    // esik = dogal hiz x carpan -> ayak kaymasi az.
    static readonly (string clip, float speed, float timeScale)[] Locomotion =
        { ("Idle_Loop", 0f, 1f), ("Walk_Loop", 1.9f, 1.55f), ("Jog_Fwd_Loop", 3.5f, 1.2f), ("Sprint_Loop", 4.9f, 1.25f) };
    static readonly (string clip, float speed, float timeScale)[] CrouchLocomotion =
        { ("Crouch_Idle_Loop", 0f, 1f), ("Crouch_Fwd_Loop", 1.3f, 1.4f) };
    // Mixamo (yerel kopya varsa) tufekli lokomotion: olculen dogal hizlar yurume 0.94, kosu 2.95 m/s
    static readonly (string clip, float speed, float timeScale)[] MxLocomotion =
        { ("Mx:RifleIdle_Loop", 0f, 1f), ("Mx:Walk_Loop", 1.3f, 1.38f), ("Mx:Run_Loop", 3.2f, 1.08f), ("Mx:Run_Loop", 4.9f, 1.55f) };
    // Mixamo comelme: siperde diz cokme (kneel), comelik yurume dogal 1.8 m/s
    static readonly (string clip, float speed, float timeScale)[] MxCrouchLocomotion =
        { ("Mx:KneelIdle_Loop", 0f, 1f), ("Mx:CrouchWalk_Loop", 1.8f, 1f) };
    const float WalkSpeed = 2.0f, RunSpeed = 4.2f;
    /// <summary>Tim halinde taktik (CQB) yuruyus hizi: govde gozetleme yonune bakarken.</summary>
    const float TacticalSpeed = 1.5f;
    const float NavAgentRadius = 0.3f;

    // Silahlar (Blender: Tools/Blender/build_weapons.py). Unity silah uzayi: namlu +Z, ust +Y, orijin kabza.
    const string WeaponDir = "Assets/Art/Weapons";
    const string WeaponMatDir = "Assets/Art/Materials/Weapons";
    const string WeaponPrefabDir = "Assets/Prefabs/Weapons";
    // HD_* materyal adi -> (dogrusal renk, puruzsuzluk, metallik)
    static readonly Dictionary<string, (Color c, float s, float m)> WeaponMats = new Dictionary<string, (Color, float, float)>
    {
        { "HD_Polymer_Black", (new Color(0.025f, 0.025f, 0.027f), 0.45f, 0f) },
        { "HD_Polymer_FDE", (new Color(0.32f, 0.26f, 0.17f), 0.35f, 0f) },
        { "HD_Gunmetal", (new Color(0.05f, 0.05f, 0.055f), 0.6f, 0.85f) },
        { "HD_Steel", (new Color(0.45f, 0.45f, 0.47f), 0.65f, 1f) },
        { "HD_Rubber", (new Color(0.03f, 0.031f, 0.03f), 0.25f, 0f) },
        { "HD_LensGlass", (new Color(0.03f, 0.06f, 0.08f), 0.95f, 0.7f) },
        { "HD_Multicam_Pouch", (new Color(0.21f, 0.165f, 0.10f), 0.2f, 0f) },
    };
    // sinif -> sag kabza, sol tutamak, namlu ucu (silah uzayinda) + hazir pozu
    static readonly Dictionary<string, (Vector3 gripR, Vector3 gripL, Vector3 muzzle, Vector3 hold, Vector3 holdEuler)> WeaponSetup =
        new Dictionary<string, (Vector3, Vector3, Vector3, Vector3, Vector3)>
    {
        { "Rifleman",    (new Vector3(0, -0.045f, -0.03f), new Vector3(0, -0.035f, 0.30f), new Vector3(0, 0.042f, 0.59f), new Vector3(0.14f, 0.21f, 0.23f), new Vector3(10f, -30f, 0f)) },
        { "Engineer",    (new Vector3(0, -0.045f, -0.03f), new Vector3(0, -0.035f, 0.30f), new Vector3(0, 0.042f, 0.59f), new Vector3(0.14f, 0.21f, 0.23f), new Vector3(10f, -30f, 0f)) },
        { "HeavyGunner", (new Vector3(0, -0.055f, -0.035f), new Vector3(0, 0.015f, 0.30f), new Vector3(0, 0.05f, 0.77f), new Vector3(0.17f, 0.17f, 0.18f), new Vector3(2f, -25f, 0f)) },
    };

    // Harita olculeri (m). Sokak X ekseninde genis, Z boyunca uzanir.
    const float RoadHalf = 10f, SidewalkW = 4f, BuildX = RoadHalf + SidewalkW;
    const float WallFront = -0.6f, WallBack = 2.4f, WallTop = 3.0f, ParapetH = 1.0f, ParapetT = 0.4f, StepH = 0.35f, StepD = 1.0f;
    const float GateHalf = 3f, GateH = 2.8f, RampX = BuildX - 2.4f;

    static readonly Dictionary<string, Material> Mats = new Dictionary<string, Material>();

    // ------------------------------------------------------------------ catisma ayarlari: WeaponDefs (silah verisi)
    // zombi turleri: (anahtar, can, hiz, hasar, saldiri bekleme, sendeleme olasiligi)
    static readonly (string key, float hp, float speed, float dmg, float cooldown, float flinch)[] ZombieTypes =
    {
        ("Walker", 180f, 0.6f, 15f, 0.8f, 0.35f),
        ("Brute",  450f, 0.5f, 30f, 1.2f, 0.12f),
        ("Female", 120f, 2.6f, 10f, 0.5f, 0.4f),
        ("Runner", 100f, 1.2f,  8f, 0.45f, 0.5f),   // hizli kosucu, zayif
        ("Fat",    320f, 0.45f, 22f, 1.0f, 0.15f),  // yavas, dayanikli, sert vurur
    };
    const string ZombieDir = "Assets/Art/Characters/Zombies";
    static float[] ZombieRunSpeeds = { 2.85f };   // ZombieController doldurur (kosu klip cesitlerinin dogal hizlari)
    const string ZombieControllerPath = "Assets/Art/Animations/AC_Zombie.controller";
    const string FxDir = "Assets/Art/Materials/Fx";
    static (Material flash, Material tracer, Material blood, Material smoke, Material fire) Fx;
    static System.Random rng;

    public static string All()
    {
        var report = new List<string>();
        report.AddRange(Operators());
        report.AddRange(Zombies());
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
        var ghostMat = GhostMaterial();
        var weapons = Weapons(log);
        Fx = FxMaterials();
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
            agent.radius = 0.38f; agent.height = 1.85f; agent.baseOffset = 0f;   // teçhizatli govde genisligi: iki asker 0.76 m yakina gelmez (ic ice gecmez)
            agent.speed = WalkSpeed; agent.angularSpeed = 720f; agent.acceleration = 14f;
            agent.stoppingDistance = 0.15f; agent.autoBraking = true;
            agent.obstacleAvoidanceType = ObstacleAvoidanceType.HighQualityObstacleAvoidance;
            Arm(go, c, weapons, null);
            var hp = go.AddComponent<Health>();
            hp.team = Team.Soldier; hp.maxHp = 100f; hp.aimHeight = 1.3f;
            var unit = go.AddComponent<UnitController>();   // UnitCombat'tan ONCE (RequireComponent ikinci kopya eklemesin)
            unit.unitType = c;
            var cb = go.AddComponent<UnitCombat>();
            var st = WeaponDefs[c];   // oyunda WeaponInstance'tan (ekler dahil) yeniden okunur
            cb.range = st.range; cb.damage = st.dmg; cb.shotInterval = st.interval;
            cb.burst = st.burst; cb.burstPause = st.pause; cb.accuracyNear = st.accN; cb.accuracyFar = st.accF; cb.recoil = st.recoil;
            cb.magazineSize = st.mag; cb.chamberRound = st.chamber; cb.reloadStyle = st.style; cb.reloadTime = st.reload;
            cb.emptyReloadExtra = st.emptyExtra; cb.tacticalReloadAt = st.tac;
            cb.flashMaterial = Fx.flash; cb.tracerMaterial = Fx.tracer; cb.bloodMaterial = Fx.blood;
            unit.walkSpeed = WalkSpeed; unit.runSpeed = RunSpeed; unit.tacticalSpeed = TacticalSpeed;
            unit.ghostPrefab = BuildGhost(model, avatar, controller, ghostMat, c, weapons);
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

    // ------------------------------------------------------------------ zombiler
    public static List<string> Zombies()
    {
        var log = new List<string>();
        Dir(UnitMatDir); Dir(PrefabDir);
        if (Fx.flash == null) Fx = FxMaterials();
        var goreMats = GoreMaterials();
        var ctrl = BuildZombieAnimator(log);
        if (ctrl == null) return log;
        var ringMat = RingMaterial();
        foreach (var z in ZombieTypes)
        {
            string fbx = $"{ZombieDir}/SK_Zombie_{z.key}.fbx";
            string tex = $"{ZombieDir}/Textures/T_Zombie_{z.key}_BaseColor.png";
            AssetDatabase.ImportAsset(tex, ImportAssetOptions.ForceUpdate);
            AssetDatabase.ImportAsset(fbx, ImportAssetOptions.ForceUpdate);
            var model = AssetDatabase.LoadAssetAtPath<GameObject>(fbx);
            var avatar = AssetDatabase.LoadAssetAtPath<Avatar>(fbx);
            if (model == null) { log.Add($"{z.key}: FBX yok"); continue; }
            var mat = LitMat($"{UnitMatDir}/M_Zombie_{z.key}.mat", Color.white, 0.12f);
            mat.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture2D>(tex));
            EditorUtility.SetDirty(mat);

            var go = (GameObject)PrefabUtility.InstantiatePrefab(model);
            go.name = $"Zombie_{z.key}";
            foreach (var smr in go.GetComponentsInChildren<SkinnedMeshRenderer>()) { smr.sharedMaterial = mat; smr.updateWhenOffscreen = false; }
            var anim = go.GetComponent<Animator>() ?? go.AddComponent<Animator>();
            anim.avatar = avatar; anim.runtimeAnimatorController = ctrl;
            anim.applyRootMotion = false;
            anim.cullingMode = AnimatorCullingMode.CullUpdateTransforms;
            var col = go.AddComponent<CapsuleCollider>();
            col.height = 1.8f; col.radius = 0.3f; col.center = new Vector3(0, 0.9f, 0);
            var agent = go.AddComponent<NavMeshAgent>();
            agent.radius = 0.32f; agent.height = 1.8f; agent.speed = z.speed;
            agent.angularSpeed = 300f; agent.acceleration = z.speed > 1.5f ? 10f : 4f;
            agent.stoppingDistance = 0.9f; agent.autoBraking = true;
            agent.obstacleAvoidanceType = ObstacleAvoidanceType.LowQualityObstacleAvoidance;
            agent.avoidancePriority = 60;
            var hp = go.AddComponent<Health>();
            hp.team = Team.Zombie; hp.maxHp = z.hp; hp.aimHeight = 1.2f;
            var ai = go.AddComponent<ZombieAI>();
            ai.moveSpeed = z.speed; ai.damage = z.dmg; ai.attackCooldown = z.cooldown; ai.flinchChance = z.flinch;
            ai.impactTime = ZombieImpact;
            var gore = go.AddComponent<ZombieGore>();
            gore.bloodMaterial = Fx.blood; gore.decalMaterial = goreMats.decal; gore.fleshMaterial = goreMats.flesh;
            var gait = go.AddComponent<ZombieGait>();     // kisiye ozel deli kosu (tempo, zikzak, beden, tokezleme)
            gait.runClipSpeeds = ZombieRunSpeeds;
            var rag = go.AddComponent<ZombieRagdoll>();   // olumde fizikli dusus (kemikler Humanoid avatardan)
            rag.girth = z.key == "Fat" ? 1.45f : z.key == "Brute" ? 1.2f : z.key == "Female" || z.key == "Runner" ? 0.9f : 1f;
            rag.totalMass = 70f * rag.girth;
            string pp = $"{PrefabDir}/Zombie_{z.key}.prefab";
            PrefabUtility.SaveAsPrefabAsset(go, pp);
            Object.DestroyImmediate(go);
            log.Add($"{z.key}: prefab={pp} avatarHuman={(avatar != null && avatar.isHuman)} hp={z.hp} speed={z.speed}");
        }
        AssetDatabase.SaveAssets();
        return log;
    }

    /// <summary>Saldiri klibinde (Zombie_Attack) darbenin indigi an: elin govdeden en uzaga uzandigi kare.</summary>
    static float ZombieImpact = 0.40f;   // olculdu: sol pence ~0.25, sag (asil) pence 0.40

    static AnimatorController BuildZombieAnimator(List<string> log)
    {
        var clips = new Dictionary<string, AnimationClip>();
        foreach (var g in AssetDatabase.FindAssets("t:AnimationClip", new[] { MixamoDir }))
            foreach (var o in AssetDatabase.LoadAllAssetsAtPath(AssetDatabase.GUIDToAssetPath(g)))
                if (o is AnimationClip mc && !mc.name.StartsWith("__") && mc.name.StartsWith("Zombie_")) clips[mc.name] = mc;
        string[] need = { "Zombie_Idle_Loop", "Zombie_Walk_Loop", "Zombie_Run_Loop", "Zombie_Attack", "Zombie_Hit", "Zombie_DeathBack", "Zombie_DeathFwd" };
        foreach (var n in need) if (!clips.ContainsKey(n)) { log.Add($"zombi klibi yok: {n} (Mixamo yerel kopya) - zombiler kurulmadi"); return null; }

        AssetDatabase.DeleteAsset(ZombieControllerPath);
        var ctrl = AnimatorController.CreateAnimatorControllerAtPath(ZombieControllerPath);
        ctrl.AddParameter("Speed", AnimatorControllerParameterType.Float);
        ctrl.AddParameter("Cycle", AnimatorControllerParameterType.Float);
        ctrl.AddParameter("Attack", AnimatorControllerParameterType.Trigger);
        ctrl.AddParameter("Hit", AnimatorControllerParameterType.Trigger);
        ctrl.AddParameter("Dead", AnimatorControllerParameterType.Bool);
        ctrl.AddParameter("DeathIdx", AnimatorControllerParameterType.Int);
        ctrl.AddParameter(new AnimatorControllerParameter { name = "Tempo", type = AnimatorControllerParameterType.Float, defaultFloat = 1f });
        ctrl.AddParameter("RunStyle", AnimatorControllerParameterType.Float);
        var sm = ctrl.layers[0].stateMachine;

        // yurume klibinin dogal hizi ~0.33 m/s: hizlandirilarak 0.6 m/s'ye
        float walkV = Mathf.Max(0.1f, clips["Zombie_Walk_Loop"].averageSpeed.magnitude);
        float runV = Mathf.Max(0.5f, clips["Zombie_Run_Loop"].averageSpeed.magnitude);
        // kosu cesitleri: Zombie_Run_Loop + Zombie_Run2_Loop, Zombie_Run3_Loop... (Mixamo yerel kopya); ZombieGait RunStyle secer
        var runs = new List<AnimationClip> { clips["Zombie_Run_Loop"] };
        for (int k = 2; k < 10; k++) if (clips.TryGetValue($"Zombie_Run{k}_Loop", out var rc)) runs.Add(rc);
        ZombieRunSpeeds = runs.ConvertAll(c => Mathf.Max(0.5f, c.averageSpeed.magnitude)).ToArray();
        Motion runMotion = runs[0];
        if (runs.Count > 1)
        {
            var rt = new BlendTree { name = "RunStyles", blendType = BlendTreeType.Simple1D, blendParameter = "RunStyle", useAutomaticThresholds = false, hideFlags = HideFlags.HideInHierarchy };
            AssetDatabase.AddObjectToAsset(rt, ctrl);
            var ch = new ChildMotion[runs.Count];
            // her cesit kendi dogal hizinda; ilk klibin esigine olceklenir (ZombieGait Tempo ile gercek hiza esitler)
            for (int k = 0; k < runs.Count; k++) ch[k] = new ChildMotion { motion = runs[k], threshold = k, timeScale = 1f };
            rt.children = ch;
            runMotion = rt;
        }
        var loco = ctrl.CreateBlendTreeInController("Locomotion", out var tree, 0);
        loco.speedParameterActive = true; loco.speedParameter = "Tempo";
        tree.blendType = BlendTreeType.Simple1D; tree.blendParameter = "Speed"; tree.useAutomaticThresholds = false;
        tree.children = new[]
        {
            new ChildMotion { motion = clips["Zombie_Idle_Loop"], threshold = 0f, timeScale = 1f },
            new ChildMotion { motion = clips["Zombie_Walk_Loop"], threshold = 0.6f, timeScale = 0.6f / walkV },
            new ChildMotion { motion = runMotion, threshold = runV, timeScale = 1f },
        };
        loco.cycleOffsetParameterActive = true; loco.cycleOffsetParameter = "Cycle";
        sm.defaultState = loco;

        var atk = sm.AddState("Attack"); atk.motion = clips["Zombie_Attack"]; atk.speed = 1.35f;
        var ta = loco.AddTransition(atk); ta.AddCondition(AnimatorConditionMode.If, 0, "Attack");
        ta.hasExitTime = false; ta.duration = 0.15f;
        var tb = atk.AddTransition(loco); tb.hasExitTime = true; tb.exitTime = 0.9f; tb.duration = 0.25f;

        var hit = sm.AddState("Hit"); hit.motion = clips["Zombie_Hit"]; hit.speed = 1.25f;
        var th = loco.AddTransition(hit); th.AddCondition(AnimatorConditionMode.If, 0, "Hit");
        th.hasExitTime = false; th.duration = 0.1f;
        var tbh = hit.AddTransition(loco); tbh.hasExitTime = true; tbh.exitTime = 0.55f; tbh.duration = 0.35f;

        for (int i = 0; i < 2; i++)
        {
            var d = sm.AddState(i == 0 ? "DeathBack" : "DeathFwd");
            d.motion = clips[i == 0 ? "Zombie_DeathBack" : "Zombie_DeathFwd"];
            var td = sm.AddAnyStateTransition(d);
            td.AddCondition(AnimatorConditionMode.If, 0, "Dead");
            td.AddCondition(AnimatorConditionMode.Equals, i, "DeathIdx");
            td.hasExitTime = false; td.duration = 0.15f; td.canTransitionToSelf = false;
        }
        EditorUtility.SetDirty(ctrl);
        log.Add($"zombi animator={ZombieControllerPath} walkV={walkV:F2} runV={runV:F2} kosuCesidi={runs.Count} darbe={ZombieImpact:F2}");
        return ctrl;
    }

    /// <summary>
    /// Gore: kan golu/sicrama (duzensiz kenarli, damlacikli prosedurel doku, alfa) ve kopuk eklem eti (koyu kirmizi, islak).
    /// </summary>
    static (Material decal, Material flesh) GoreMaterials()
    {
        Dir(FxDir);
        string texPath = $"{FxDir}/T_BloodSplat.png";
        if (!File.Exists(texPath))
        {
            const int N = 256;
            var t = new Texture2D(N, N, TextureFormat.RGBA32, false);
            var r = new System.Random(7);
            // ana leke + cevresinde damlaciklar
            var drops = new List<(float x, float y, float rad)>();
            for (int i = 0; i < 26; i++)
            {
                double ang = r.NextDouble() * Mathf.PI * 2, dist = 0.35 + r.NextDouble() * 0.55;
                drops.Add(((float)(System.Math.Cos(ang) * dist), (float)(System.Math.Sin(ang) * dist), (float)(0.02 + r.NextDouble() * 0.07)));
            }
            for (int y = 0; y < N; y++)
                for (int x = 0; x < N; x++)
                {
                    float u = (x + 0.5f) / N * 2f - 1f, v = (y + 0.5f) / N * 2f - 1f;
                    float ang = Mathf.Atan2(v, u), d = Mathf.Sqrt(u * u + v * v);
                    // duzensiz kenar: acida bagli gurultulu yaricap
                    float edge = 0.48f + 0.1f * Mathf.PerlinNoise(Mathf.Cos(ang) * 2.2f + 5f, Mathf.Sin(ang) * 2.2f + 5f)
                                       + 0.05f * Mathf.Sin(ang * 7f + 1.3f);
                    float a = Mathf.Clamp01((edge - d) * 18f);
                    foreach (var dr in drops)
                    {
                        float dd = Mathf.Sqrt((u - dr.x) * (u - dr.x) + (v - dr.y) * (v - dr.y));
                        a = Mathf.Max(a, Mathf.Clamp01((dr.rad - dd) * 60f));
                    }
                    // ic kisim koyu, kenar biraz acik (kuruyan kenar)
                    float shade = Mathf.Lerp(0.55f, 1f, Mathf.Clamp01(d / 0.55f)) * Mathf.Lerp(0.85f, 1f, Mathf.PerlinNoise(u * 6f, v * 6f));
                    t.SetPixel(x, y, new Color(shade, shade, shade, a));
                }
            File.WriteAllBytes(texPath, t.EncodeToPNG());
            Object.DestroyImmediate(t);
            AssetDatabase.ImportAsset(texPath);
            var ti = (TextureImporter)AssetImporter.GetAtPath(texPath);
            ti.alphaIsTransparency = true; ti.wrapMode = TextureWrapMode.Clamp;
            ti.SaveAndReimport();
        }
        string decalPath = $"{FxDir}/M_BloodPool.mat";
        var decal = AssetDatabase.LoadAssetAtPath<Material>(decalPath);
        if (decal == null) { decal = new Material(Shader.Find("Universal Render Pipeline/Unlit")); AssetDatabase.CreateAsset(decal, decalPath); }
        decal.SetFloat("_Surface", 1f); decal.SetFloat("_Blend", 0f);
        decal.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha); decal.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
        decal.SetFloat("_ZWrite", 0f);
        decal.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
        decal.renderQueue = (int)RenderQueue.Transparent - 50;   // parcaciklardan once
        decal.SetOverrideTag("RenderType", "Transparent");
        decal.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture2D>(texPath));
        decal.SetColor("_BaseColor", new Color(0.26f, 0.015f, 0.015f, 0.92f));
        EditorUtility.SetDirty(decal);
        var flesh = LitMat($"{FxDir}/M_GoreFlesh.mat", new Color(0.2f, 0.015f, 0.015f), 0.55f);
        return (decal, flesh);
    }

    /// <summary>Namlu alevi / iz mermisi (toplamali) ve kan (alfa) icin URP parcacik materyalleri + yumusak nokta dokusu.</summary>
    static (Material, Material, Material, Material, Material) FxMaterials()
    {
        Dir(FxDir);
        string texPath = $"{FxDir}/T_SoftDot.png";
        if (!File.Exists(texPath))
        {
            const int N = 64;
            var t = new Texture2D(N, N, TextureFormat.RGBA32, false);
            for (int y = 0; y < N; y++)
                for (int x = 0; x < N; x++)
                {
                    float dx = (x + 0.5f) / N * 2f - 1f, dy = (y + 0.5f) / N * 2f - 1f;
                    float a = Mathf.Clamp01(1f - Mathf.Sqrt(dx * dx + dy * dy));
                    a = a * a * (3f - 2f * a);
                    t.SetPixel(x, y, new Color(1f, 1f, 1f, a));
                }
            File.WriteAllBytes(texPath, t.EncodeToPNG());
            Object.DestroyImmediate(t);
            AssetDatabase.ImportAsset(texPath);
            var ti = (TextureImporter)AssetImporter.GetAtPath(texPath);
            ti.alphaIsTransparency = true; ti.wrapMode = TextureWrapMode.Clamp; ti.mipmapEnabled = false;
            ti.SaveAndReimport();
        }
        var dot = AssetDatabase.LoadAssetAtPath<Texture2D>(texPath);
        Material P(string name, Color c, bool additive)
        {
            string path = $"{FxDir}/{name}.mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (m == null) { m = new Material(Shader.Find("Universal Render Pipeline/Particles/Unlit")); AssetDatabase.CreateAsset(m, path); }
            m.SetFloat("_Surface", 1f);
            m.SetFloat("_Blend", additive ? 2f : 0f);
            m.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
            m.SetFloat("_DstBlend", (float)(additive ? BlendMode.One : BlendMode.OneMinusSrcAlpha));
            m.SetFloat("_ZWrite", 0f);
            m.SetFloat("_Cull", 0f);
            m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            m.renderQueue = (int)RenderQueue.Transparent;
            m.SetOverrideTag("RenderType", "Transparent");
            m.SetTexture("_BaseMap", dot);
            m.SetColor("_BaseColor", c);
            EditorUtility.SetDirty(m);
            return m;
        }
        return (P("M_MuzzleFlash", new Color(1f, 0.72f, 0.35f, 1f) * 2.2f, true),
                P("M_Tracer", new Color(1f, 0.85f, 0.55f, 1f) * 1.6f, true),
                P("M_Blood", new Color(0.45f, 0.03f, 0.02f, 1f), false),
                P("M_Smoke", new Color(0.35f, 0.35f, 0.35f, 1f), false),
                P("M_Fire", new Color(1f, 0.55f, 0.2f, 1f) * 1.8f, true));
    }

    // ------------------------------------------------------------------ sahne
    /// <summary>Elle duzenlenmis sahnede yalniz NavMesh'i yeniden pisirir (sahneyi yeniden KURMAZ, elle yapilan degisiklikler korunur).</summary>
    public static string BakeNavMesh()
    {
        var scene = EditorSceneManager.GetActiveScene();
        if (scene.path != ScenePath) scene = EditorSceneManager.OpenScene(ScenePath, OpenSceneMode.Single);
        var surfaces = Object.FindObjectsByType<NavMeshSurface>(FindObjectsInactive.Include);
        // veri sahneye gomulmesin (gomulurse Unity sahneyi binary yazar): ayri asset olarak kaydet
        string navDir = ScenePath.Replace(".unity", "");
        Dir(navDir);
        for (int i = 0; i < surfaces.Length; i++)
        {
            var srf = surfaces[i];
            srf.BuildNavMesh();
            string navPath = i == 0 ? $"{navDir}/NavMesh-Environment.asset" : $"{navDir}/NavMesh-{srf.name}-{i}.asset";
            AssetDatabase.DeleteAsset(navPath);
            AssetDatabase.CreateAsset(srf.navMeshData, navPath);
            EditorUtility.SetDirty(srf);
        }
        EditorSceneManager.MarkSceneDirty(scene);
        EditorSceneManager.SaveScene(scene);
        var tri = UnityEngine.AI.NavMesh.CalculateTriangulation();
        return $"baked surfaces={surfaces.Length} navmeshTris={tri.indices.Length / 3}";
    }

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

        // Yol (Z ekseni boyunca): z -60 (zombi tarafi) ... +55 (kontrol merkezi). 4 serit, genis kaldirimlar.
        Box("Road", street, new Vector3(0, -0.05f, -2.5f), new Vector3(RoadHalf * 2, 0.1f, 125), asphalt);
        foreach (int s in new[] { -1, 1 })
        {
            string side = s < 0 ? "L" : "R";
            Box($"Sidewalk_{side}", street, new Vector3(s * (RoadHalf + SidewalkW / 2), 0.075f, -2.5f), new Vector3(SidewalkW, 0.25f, 125), concrete);
            Box($"Curb_{side}", street, new Vector3(s * (RoadHalf + 0.05f), 0.08f, -2.5f), new Vector3(0.12f, 0.26f, 125), curb);
            Box($"EdgeLine_{side}", street, new Vector3(s * (RoadHalf - 0.4f), 0.005f, -2.5f), new Vector3(0.12f, 0.01f, 125), paint);
        }
        for (float z = -60; z < 55; z += 5f)
        {
            if (z > -4 && z < 10) continue;   // duvar + rampalar bolgesi
            Box("CenterDash", street, new Vector3(0, 0.005f, z), new Vector3(0.15f, 0.01f, 2.2f), paint);
            foreach (int s in new[] { -1, 1 })
                Box("LaneDash", street, new Vector3(s * RoadHalf * 0.5f, 0.005f, z), new Vector3(0.12f, 0.01f, 1.6f), paint);
        }

        // Binalar: iki taraf, pencere bantlari sokaga bakar
        foreach (int s in new[] { -1, 1 })
        {
            float z = -62;
            while (z < 46)
            {
                float w = R(8, 14), d = R(10, 16), h = R(9, 26);
                if (z + w > 46) w = 46 - z;
                var mat = facade[rng.Next(facade.Length)];
                float x = s * (BuildX + d / 2);
                var b = Box($"Building_{(s < 0 ? "L" : "R")}", blocks, new Vector3(x, h / 2, z + w / 2), new Vector3(d, h, w), mat).transform;
                float face = s * BuildX - s * 0.03f;
                for (float y = 3.4f; y < h - 1.5f; y += 3.2f)
                    Box("WindowBand", b.parent, new Vector3(face, y, z + w / 2), new Vector3(0.08f, 1.4f, w - 1.2f), glass);
                Box("Cornice", b.parent, new Vector3(x - s * 0.15f, h + 0.15f, z + w / 2), new Vector3(d + 0.3f, 0.3f, w + 0.1f), concrete);
                z += w + R(0.0f, 1.0f);
            }
        }

        // Kontrol merkezi: sokagin sonunda
        var hqT = Box("ControlCenter", baseG, new Vector3(0, 8, 54), new Vector3(BuildX * 2 + 8, 16, 14), hq).transform;
        Box("CC_Entrance", baseG, new Vector3(0, 2.2f, 46.9f), new Vector3(6, 4.4f, 0.3f), glass);
        for (float y = 6; y < 15; y += 3.5f)
            Box("CC_Windows", baseG, new Vector3(0, y, 46.95f), new Vector3(BuildX * 2 + 4, 1.6f, 0.1f), glass);
        Cyl("CC_AntennaMast", baseG, new Vector3(14, 20, 54), new Vector3(0.3f, 4, 0.3f), steel);
        var dish = Prim(PrimitiveType.Sphere, "CC_Dish", baseG, new Vector3(-12, 17.2f, 52), new Vector3(3.2f, 0.8f, 3.2f), steel);
        dish.transform.rotation = Quaternion.Euler(-35, 0, 0);

        // ---- Savunma duvari (z=0): ici dolu beton sur + ustte yuruyus yolu, parapet ve mazgallar, rampalar
        var covers = Group("CoverPoints", wall);
        float walkD = WallBack - WallFront;
        foreach (int s in new[] { -1, 1 })
        {
            float half = (GateHalf + BuildX) / 2;
            Box("Rampart", wall, new Vector3(s * half, WallTop / 2, (WallFront + WallBack) / 2), new Vector3(BuildX - GateHalf, WallTop, walkD), concrete);
            Ramp(wall, new Vector3(s * RampX, 0, WallBack), 2.6f, WallTop, 24f, concrete);
        }
        // kapi ustu kopru: yuruyus yolu kesintisiz
        Box("GateBridge", wall, new Vector3(0, GateH + (WallTop - GateH) / 2, (WallFront + WallBack) / 2), new Vector3(GateHalf * 2, WallTop - GateH, walkD), concrete);
        Box("Gate", wall, new Vector3(0, GateH / 2, 0), new Vector3(GateHalf * 2, GateH, 0.25f), steel);
        // parapet (gogus hizasi) + mazgal disleri; aralar ates mevzisi
        float pz = WallFront + ParapetT / 2;
        Box("Parapet", wall, new Vector3(0, WallTop + ParapetH / 2, pz), new Vector3(BuildX * 2, ParapetH, ParapetT), concrete);
        Box("ParapetCap", wall, new Vector3(0, WallTop + ParapetH + 0.04f, pz), new Vector3(BuildX * 2, 0.08f, ParapetT + 0.1f), curb);
        // atis basamagi: parapetin arkasinda yukselti; asker basamakta durunca parapet uyluk hizasinda, rahatca ustunden egilir
        Box("FiringStep", wall, new Vector3(0, WallTop + StepH / 2, WallFront + ParapetT + StepD / 2), new Vector3(BuildX * 2, StepH, StepD), concrete);
        float coverZ = WallFront + ParapetT + 0.55f;
        float coverY = WallTop + StepH;
        for (float x = -BuildX + 0.5f; x <= BuildX - 0.4f; x += 3f)
        {
            // Kapinin ustundeki (x=1.5) dis 2 m genis ve iki kisilik: soldaki asker soldan, sagdaki sagdan bakar.
            // Digerleri 1 m genis, tek kisilik: asker iki yandan da bakabilir. (Siper -Z'ye bakar: askerin solu dunya +X.)
            bool wide = Mathf.Abs(x - 1.5f) < 0.01f;
            var merlon = Box("Merlon", wall, new Vector3(x, WallTop + ParapetH + 0.38f, pz), new Vector3(wide ? 2.0f : 1.0f, 0.68f, ParapetT), concrete);
            if (wide)
            {
                merlon.name = "Merlon_Double";
                var hl = Cover(covers, new Vector3(x + 0.5f, coverY, coverZ), CoverHeight.High); hl.peekLeft = 0.75f;
                var hr = Cover(covers, new Vector3(x - 0.5f, coverY, coverZ), CoverHeight.High); hr.peekRight = 0.75f;
            }
            else
            {
                var hc = Cover(covers, new Vector3(x, coverY, coverZ), CoverHeight.High);
                hc.peekLeft = hc.peekRight = 0.6f;
            }
            if (x + 1.5f < BuildX - 0.5f) Cover(covers, new Vector3(x + 1.5f, coverY, coverZ), CoverHeight.Low);
        }
        // duvar ustu projektorler (koselerde)
        foreach (int s in new[] { -1, 1 })
        {
            Cyl("FloodPole", wall, new Vector3(s * (BuildX - 0.6f), WallTop + 2, WallBack - 0.4f), new Vector3(0.18f, 2, 0.18f), steel);
            var fl = Box("FloodLight", wall, new Vector3(s * (BuildX - 0.6f), WallTop + 4.1f, WallBack - 0.6f), new Vector3(0.8f, 0.5f, 0.4f), lamp);
            fl.transform.rotation = Quaternion.Euler(-25, 0, 0);
        }
        // zombi tarafi: jersey bariyerler (tel orgu 2026-12-14 kaldirildi - harita duzenlemesi)
        for (float x = -RoadHalf + 1; x <= RoadHalf - 1; x += 2.2f)
        {
            var j = Box("JerseyBarrier", wall, new Vector3(x + R(-0.3f, 0.3f), 0.45f, -3.5f + R(-0.4f, 0.4f)), new Vector3(1.9f, 0.9f, 0.6f), curb);
            j.transform.rotation = Quaternion.Euler(0, R(-12, 12), 0);
            // duvar onu ileri mevzi: bariyerin arkasi (kapi acilinca disari cikilir)
            var jc = Cover(covers, j.transform.position + j.transform.forward * 0.75f - Vector3.up * 0.45f, CoverHeight.Low, 180f + j.transform.eulerAngles.y);
            jc.name = "Cover_Forward"; jc.kneelFire = true;
        }
        // ussun icinde ikinci hat: kum torbasi mevzileri + kapi arkasi siper
        // Kose siperleri: kapi gecidinin ic koseleri; asker duvar koseninin arkasindan gecide dogru egilip bakar
        foreach (int s in new[] { -1, 1 })
        {
            var cc = Cover(covers, new Vector3(s * (GateHalf + 0.45f), 0, WallBack + 0.5f), CoverHeight.High);
            cc.name = "Cover_Corner";
            cc.crouch = true;
            // tehdit -Z: askerin sagi dunya -X. +x kosesindeki asker saga (gecide), -x kosesindeki sola bakar
            if (s > 0) cc.peekRight = 0.75f; else cc.peekLeft = 0.75f;
        }
        // Duvar dibi dizilme hatlari: kapi gecidinin iki yaninda, duvarin ic yuzunde; tim gecide donuk tek sira
        foreach (int s in new[] { -1, 1 })
        {
            var sl = new GameObject(s < 0 ? "StackLine_L" : "StackLine_R");
            sl.transform.SetParent(covers, false);
            sl.transform.SetPositionAndRotation(new Vector3(s * (GateHalf + 0.75f), 0f, WallBack + 0.42f), Quaternion.LookRotation(new Vector3(-s, 0f, 0f)));
            var stack = sl.AddComponent<StackLine>();
            stack.length = RampX - 1.6f - (GateHalf + 0.75f); stack.spacing = 0.8f;
        }
        SandbagNest(wall, covers, new Vector3(-7, 0, 13), 1.7f, sand);
        SandbagNest(wall, covers, new Vector3(7, 0, 13), 1.7f, sand);
        SandbagLine(wall, covers, new Vector3(0, 0, 6.5f), 5.5f, sand);

        // Us: kamyon, sandiklar, helipad
        Truck(baseG, new Vector3(-7f, 0, 23), olive, steel);
        for (int i = 0; i < 9; i++)
            Box("Crate", baseG, new Vector3(6 + (i % 3) * 1.1f, 0.5f + (i / 3) * 1.0f * (i % 2 == 0 ? 1 : 0), 19 + (i / 3) * 1.1f), Vector3.one * 1.0f, wood);
        var pad = Cyl("Helipad", baseG, new Vector3(0, 0.02f, 34), new Vector3(9, 0.02f, 9), M("HelipadDark", 0.12f, 0.12f, 0.12f, 0.2f));
        FlatCollider(pad);   // basik silindirin kapsul collider'i 4.5 m'lik gorunmez kure olur
        Box("H_L", baseG, new Vector3(-1.2f, 0.05f, 34), new Vector3(0.6f, 0.01f, 4), paint);
        Box("H_R", baseG, new Vector3(1.2f, 0.05f, 34), new Vector3(0.6f, 0.01f, 4), paint);
        Box("H_M", baseG, new Vector3(0, 0.05f, 34), new Vector3(1.8f, 0.01f, 0.6f), paint);

        // Sokak lambalari (iki kaldirim)
        foreach (int s in new[] { -1, 1 })
            for (float z = -56; z < 44; z += 14)
            {
                if (z > -2 && z < 10) continue;
                float lx = s * (RoadHalf + 0.6f);
                Cyl("LampPost", props, new Vector3(lx, 3, z), new Vector3(0.12f, 3, 0.12f), steel);
                Box("LampArm", props, new Vector3(lx - s * 0.7f, 5.9f, z), new Vector3(1.4f, 0.08f, 0.08f), steel);
                Box("LampHead", props, new Vector3(lx - s * 1.35f, 5.8f, z), new Vector3(0.5f, 0.12f, 0.25f), lamp);
            }

        // Zombi tarafi: terk edilmis arabalar ve enkaz
        for (int i = 0; i < 14; i++)
        {
            var p = new Vector3(R(-RoadHalf + 2, RoadHalf - 2), 0, R(-55, -11));
            Car(zombie, p, R(-60, 60), rng.Next(2) == 0 ? rust : facade[rng.Next(facade.Length)], glass);
        }
        for (int i = 0; i < 40; i++)
        {
            var d = Box("Debris", zombie, new Vector3(R(-BuildX + 1, BuildX - 1), 0.1f, R(-58, -8)), new Vector3(R(0.3f, 1.2f), R(0.1f, 0.4f), R(0.3f, 1.2f)), rng.Next(2) == 0 ? concrete : rust);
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
        var squad = new GameObject("Squad_Alfa").AddComponent<Squad>();
        squad.squadName = "Alfa";
        float[] xs = { -2.2f, 0, 2.2f };
        for (int i = 0; i < Classes.Length; i++)
        {
            var pf = AssetDatabase.LoadAssetAtPath<GameObject>($"{PrefabDir}/Operator_{Classes[i]}.prefab");
            if (pf == null) continue;
            var u = (GameObject)PrefabUtility.InstantiatePrefab(pf, units);
            u.transform.position = new Vector3(xs[i], 0, 9);
            u.transform.rotation = Quaternion.Euler(0, 180, 0);   // zombi tarafina (-Z) bakar
            var uc = u.GetComponent<UnitController>();
            squad.members.Add(uc);
            if (Classes[i] == "Rifleman") squad.leader = uc;       // tim lideri: tufekci
        }

        // Zombiler: sokakta bekler (idle); asker gorup ates edince ya da yaklasinca saldirir
        var zgroup = new GameObject("Zombies").transform;
        var zPrefabs = new List<GameObject>();
        foreach (var z in ZombieTypes)
        {
            var zp = AssetDatabase.LoadAssetAtPath<GameObject>($"{PrefabDir}/Zombie_{z.key}.prefab");
            if (zp != null) zPrefabs.Add(zp);
        }
        Vector3[] zPos = { new Vector3(-5f, 0, -24f), new Vector3(2.5f, 0, -30f), new Vector3(7f, 0, -21f) };
        float[] zYaw = { 20f, -10f, 160f };
        for (int i = 0; i < zPrefabs.Count && i < zPos.Length; i++)
        {
            var zi = (GameObject)PrefabUtility.InstantiatePrefab(zPrefabs[i], zgroup);
            zi.transform.SetPositionAndRotation(zPos[i], Quaternion.Euler(0, zYaw[i], 0));
        }

        // Kameralar: RTS (ana) + yakin plan (onizleme)
        var cam = new GameObject("RTS_Camera", typeof(Camera), typeof(AudioListener)).GetComponent<Camera>();
        cam.tag = "MainCamera";
        var rtsCam = cam.gameObject.AddComponent<RTSCameraController>();
        rtsCam.pivot = new Vector3(0, 0, 4); rtsCam.yaw = 180f; rtsCam.pitch = 52f; rtsCam.distance = 32f;
        rtsCam.boundsX = new Vector2(-BuildX, BuildX);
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
        var spawner = rts.gameObject.AddComponent<ZombieSpawner>();
        spawner.cam = cam; spawner.prefabs = zPrefabs.ToArray();

        // HUD: sol alt tim paneli + lider isareti (uGUI, Screen Space Overlay)
        var es = new GameObject("EventSystem", typeof(UnityEngine.EventSystems.EventSystem),
            typeof(UnityEngine.InputSystem.UI.InputSystemUIInputModule));
        var hud = new GameObject("HUD", typeof(RectTransform), typeof(Canvas), typeof(UnityEngine.UI.CanvasScaler), typeof(UnityEngine.UI.GraphicRaycaster));
        hud.layer = LayerMask.NameToLayer("UI");
        var canvas = hud.GetComponent<Canvas>(); canvas.renderMode = RenderMode.ScreenSpaceOverlay; canvas.sortingOrder = 10;
        var scaler = hud.GetComponent<UnityEngine.UI.CanvasScaler>();
        scaler.uiScaleMode = UnityEngine.UI.CanvasScaler.ScaleMode.ScaleWithScreenSize;
        scaler.referenceResolution = new Vector2(1920, 1080); scaler.matchWidthOrHeight = 0.5f;
        var squadHud = hud.AddComponent<HordeDefence.UI.SquadHUD>();
        squadHud.selection = rts; squadHud.rtsCamera = rtsCam; squadHud.worldCamera = cam; squadHud.squad = squad;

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

        // ---- Us yapilari: kapi (once kirilir), kontrol merkezi, ana us kamyonu (yikilirsa oyun biter)
        if (Fx.smoke == null) Fx = FxMaterials();
        gate.gameObject.isStatic = false;   // kirilinca devrilir
        Structure Build(Transform t, StructureKind kind, string label, float hp)
        {
            var st = t.gameObject.AddComponent<Structure>();
            st.kind = kind; st.displayName = label;
            st.smokeMaterial = Fx.smoke; st.fireMaterial = Fx.fire;
            var h = t.GetComponent<Health>();
            h.team = Team.Structure; h.maxHp = hp; h.aimHeight = 1.4f;
            return st;
        }
        var gs = Build(gate, StructureKind.Gate, "Kapı", 2500f);
        gs.outward = Vector3.back; gs.width = GateHalf * 2f; gs.obstacle = obs;
        Build(baseG.Find("ControlCenter"), StructureKind.Building, "Kontrol Merkezi", 6000f);
        Build(baseG.Find("MilitaryTruck"), StructureKind.HQ, "Ana Üs Kamyonu", 3000f);

        // ---- Zombi dalgalari: sokagin uzak ucundan (z -56) kapiya kosarlar
        var waves = new GameObject("WaveSpawner").AddComponent<WaveSpawner>();
        waves.prefabs = zPrefabs.ToArray();
        waves.spawnCenter = new Vector3(0f, 0f, -55f); waves.spawnWidth = 14f;
        var waveHud = hud.AddComponent<HordeDefence.UI.WaveHUD>();
        waveHud.spawner = waves;

        Dir(Path.GetDirectoryName(ScenePath));
        EditorSceneManager.SaveScene(scene, ScenePath);
        // NavMesh kenar payi: 0.3 m (askerler siper noktalarina - torbaya ~0.4 m - ulasabilsin)
        {
            var navSettings = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/NavMeshAreas.asset");
            if (navSettings.Length > 0)
            {
                var so = new SerializedObject(navSettings[0]);
                var rad = so.FindProperty("m_Settings.Array.data[0].agentRadius");
                if (rad != null && !Mathf.Approximately(rad.floatValue, NavAgentRadius)) { rad.floatValue = NavAgentRadius; so.ApplyModifiedPropertiesWithoutUndo(); }
            }
        }
        surface.BuildNavMesh();

        // Test zombi kapisi: kontrol merkezi onunde (bizim arka taraf) tiklaninca bir zombi cikarir.
        // env disinda: NavMesh'e girmez, yalniz tiklama icin collider.
        {
            var zGate = new GameObject("ZombieSpawnPad");
            zGate.transform.position = new Vector3(0f, 0f, 42.5f);
            zGate.transform.rotation = Quaternion.Euler(0f, 180f, 0f);
            var padMat = M("SpawnPad", 0.25f, 0.03f, 0.03f, 0.3f);
            padMat.EnableKeyword("_EMISSION"); padMat.SetColor("_EmissionColor", new Color(1f, 0.12f, 0.08f) * 1.6f);
            var ringMat = M("SpawnPadRing", 0.08f, 0.08f, 0.08f, 0.4f, 0.6f);
            // silindir primitifinin kapsul collider'i basik olcekte 1.5 m'lik gorunmez kureye donusur (gorusu ve mermiyi keser):
            // yerine ince kutu (yalniz tiklama icin), halkada collider yok
            var padGo = Prim(PrimitiveType.Cylinder, "Pad", zGate.transform, zGate.transform.position + Vector3.up * 0.03f, new Vector3(3f, 0.03f, 3f), padMat);
            Object.DestroyImmediate(padGo.GetComponent<Collider>());
            padGo.AddComponent<BoxCollider>().size = new Vector3(1f, 1f, 1f);
            var ringGo = Prim(PrimitiveType.Cylinder, "Ring", zGate.transform, zGate.transform.position + Vector3.up * 0.02f, new Vector3(3.5f, 0.02f, 3.5f), ringMat);
            Object.DestroyImmediate(ringGo.GetComponent<Collider>());
            var post = Prim(PrimitiveType.Cube, "Post", zGate.transform, zGate.transform.position + new Vector3(2.1f, 0.9f, 0f), new Vector3(0.15f, 1.8f, 0.15f), ringMat);
            Prim(PrimitiveType.Cube, "Sign", zGate.transform, zGate.transform.position + new Vector3(2.1f, 1.7f, 0f), new Vector3(0.6f, 0.35f, 0.05f), padMat);
            var lgo = new GameObject("Glow"); lgo.transform.SetParent(zGate.transform, false); lgo.transform.localPosition = Vector3.up * 0.8f;
            var glow = lgo.AddComponent<Light>(); glow.type = LightType.Point; glow.color = new Color(1f, 0.15f, 0.1f); glow.range = 5f; glow.intensity = 2f;
            var zPad = zGate.AddComponent<ZombieSpawnPad>();
            zPad.prefabs = zPrefabs.ToArray(); zPad.glow = glow; zPad.spawnOffset = Vector3.zero;
        }
        string navDir = ScenePath.Replace(".unity", "");
        Dir(navDir);
        string navPath = $"{navDir}/NavMesh-Environment.asset";
        AssetDatabase.DeleteAsset(navPath);
        AssetDatabase.CreateAsset(surface.navMeshData, navPath);
        EditorUtility.SetDirty(surface);
        EditorSceneManager.MarkSceneDirty(scene);
        EditorSceneManager.SaveScene(scene, ScenePath);
        var tri = NavMesh.CalculateTriangulation();
        // duvar ustune ulasilabilirlik testi: kapi arkasindan en uzak mazgala
        var path = new NavMeshPath();
        NavMesh.SamplePosition(new Vector3(0, 0, 9), out var from, 2f, NavMesh.AllAreas);
        int reach = 0;
        foreach (var c in covers.GetComponentsInChildren<CoverPoint>())
            if (NavMesh.SamplePosition(c.transform.position, out var to, 1f, NavMesh.AllAreas) &&
                NavMesh.CalculatePath(from.position, to.position, NavMesh.AllAreas, path) && path.status == NavMeshPathStatus.PathComplete) reach++;
        int n = env.GetComponentsInChildren<MeshRenderer>().Length;
        return $"scene={ScenePath} renderers={n} materials={Mats.Count} navmeshVerts={tri.vertices.Length} navmeshTris={tri.indices.Length / 3} cover={covers.childCount} reachable={reach}";
    }

    // ------------------------------------------------------------------ hareket yardimcilari
    static AnimatorController BuildAnimator(List<string> log)
    {
        AssetDatabase.ImportAsset(AnimFbx, ImportAssetOptions.ForceUpdate);
        var clips = new Dictionary<string, AnimationClip>();
        foreach (var o in AssetDatabase.LoadAllAssetsAtPath(AnimFbx))
            if (o is AnimationClip ac && !ac.name.StartsWith("__preview"))
                clips[ac.name.Contains("|") ? ac.name.Substring(ac.name.IndexOf('|') + 1) : ac.name] = ac;

        // Mixamo klipleri (git disi yerel kopya) "Mx:<dosya>" anahtariyla
        foreach (var g in AssetDatabase.FindAssets("t:AnimationClip", new[] { MixamoDir }))
            foreach (var o in AssetDatabase.LoadAllAssetsAtPath(AssetDatabase.GUIDToAssetPath(g)))
                if (o is AnimationClip mc && !mc.name.StartsWith("__")) clips["Mx:" + mc.name] = mc;
        bool mxLoco = clips.ContainsKey("Mx:Walk_Loop") && clips.ContainsKey("Mx:Run_Loop") && clips.ContainsKey("Mx:RifleIdle_Loop");
        if (!mxLoco) log.Add("Mixamo lokomotion yok: Quaternius UAL kullaniliyor");

        AssetDatabase.DeleteAsset(ControllerPath);
        var ctrl = AnimatorController.CreateAnimatorControllerAtPath(ControllerPath);
        ctrl.AddParameter("Speed", AnimatorControllerParameterType.Float);
        ctrl.AddParameter("Crouch", AnimatorControllerParameterType.Bool);
        var stand = Tree(ctrl, "Locomotion", mxLoco ? MxLocomotion : Locomotion, clips, log);
        bool mxCrouch = clips.ContainsKey("Mx:KneelIdle_Loop") && clips.ContainsKey("Mx:CrouchWalk_Loop");
        var crouch = Tree(ctrl, "Crouch", mxCrouch ? MxCrouchLocomotion : CrouchLocomotion, clips, log);
        ctrl.layers[0].stateMachine.defaultState = stand;
        var toCrouch = stand.AddTransition(crouch);
        toCrouch.AddCondition(AnimatorConditionMode.If, 0, "Crouch");
        toCrouch.hasExitTime = false; toCrouch.duration = 0.25f;
        var toStand = crouch.AddTransition(stand);
        toStand.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch");
        toStand.hasExitTime = false; toStand.duration = 0.25f;
        toCrouch.duration = toStand.duration = 0.4f;   // yumusak comel / kalk
        // Yerinde comelme / kalkma (Mixamo CrouchToStand ve ters cevrilmis kopyasi): dururken klip, yururken blend
        if (clips.TryGetValue("Mx:CrouchToStand", out var c2s))
        {
            var s2c = ReverseClip(c2s, MixamoDir + "/StandToCrouch_Rev.anim");
            toCrouch.AddCondition(AnimatorConditionMode.Greater, 0.3f, "Speed");
            toStand.AddCondition(AnimatorConditionMode.Greater, 0.3f, "Speed");
            var up = ctrl.layers[0].stateMachine.AddState("StandUp");
            up.motion = c2s; up.speed = 1.15f;
            var down = ctrl.layers[0].stateMachine.AddState("SitDown");
            down.motion = s2c; down.speed = 1.3f;
            var cu = crouch.AddTransition(up);
            cu.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch"); cu.AddCondition(AnimatorConditionMode.Less, 0.3f, "Speed");
            cu.hasExitTime = false; cu.duration = 0.2f;
            var ue = up.AddTransition(stand); ue.hasExitTime = true; ue.exitTime = 0.8f; ue.duration = 0.25f;
            var ub = up.AddTransition(down);   // kalkarken yeniden comel emri
            ub.AddCondition(AnimatorConditionMode.If, 0, "Crouch"); ub.hasExitTime = false; ub.duration = 0.2f;
            var sd = stand.AddTransition(down);
            sd.AddCondition(AnimatorConditionMode.If, 0, "Crouch"); sd.AddCondition(AnimatorConditionMode.Less, 0.3f, "Speed");
            sd.hasExitTime = false; sd.duration = 0.2f;
            var de = down.AddTransition(crouch); de.hasExitTime = true; de.exitTime = 0.8f; de.duration = 0.3f;
            var db = down.AddTransition(up);
            db.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch"); db.hasExitTime = false; db.duration = 0.2f;
        }
        // Yerinde donus (Mixamo Turn 90): TurnRate -1 sol .. +1 sag, Turning iken
        if (clips.TryGetValue("Mx:TurnL_Loop", out var tl) && clips.TryGetValue("Mx:TurnR_Loop", out var tr))
        {
            ctrl.AddParameter("Turning", AnimatorControllerParameterType.Bool);
            ctrl.AddParameter("TurnRate", AnimatorControllerParameterType.Float);
            AnimatorState TurnTree(string name, AnimationClip l, AnimationClip mid, AnimationClip rr)
            {
                var st = ctrl.CreateBlendTreeInController(name, out var t, 0);
                t.blendType = BlendTreeType.Simple1D; t.blendParameter = "TurnRate"; t.useAutomaticThresholds = false;
                t.children = new[]
                {
                    new ChildMotion { motion = l, threshold = -1f, timeScale = 1.6f },
                    new ChildMotion { motion = mid, threshold = 0f, timeScale = 1f },
                    new ChildMotion { motion = rr, threshold = 1f, timeScale = 1.6f },
                };
                return st;
            }
            var idleMx = clips.TryGetValue("Mx:RifleIdle_Loop", out var ri2) ? ri2 : clips["Idle_Loop"];
            var turn = TurnTree("Turn", tl, idleMx, tr);
            var tIn = ctrl.layers[0].stateMachine.AddAnyStateTransition(turn);
            tIn.AddCondition(AnimatorConditionMode.If, 0, "Turning"); tIn.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch");
            tIn.canTransitionToSelf = false; tIn.hasExitTime = false; tIn.duration = 0.25f;
            var tOut = turn.AddTransition(stand); tOut.AddCondition(AnimatorConditionMode.IfNot, 0, "Turning"); tOut.hasExitTime = false; tOut.duration = 0.3f;
            var tOutC = turn.AddTransition(crouch); tOutC.AddCondition(AnimatorConditionMode.If, 0, "Crouch"); tOutC.hasExitTime = false; tOutC.duration = 0.35f;
            if (clips.TryGetValue("Mx:CrouchTurnL_Loop", out var ctl) && clips.TryGetValue("Mx:CrouchTurnR_Loop", out var ctr))
            {
                var cturn = TurnTree("CrouchTurn", ctl, clips.TryGetValue("Mx:KneelIdle_Loop", out var kn) ? kn : ctl, ctr);
                var cIn = ctrl.layers[0].stateMachine.AddAnyStateTransition(cturn);
                cIn.AddCondition(AnimatorConditionMode.If, 0, "Turning"); cIn.AddCondition(AnimatorConditionMode.If, 0, "Crouch");
                cIn.canTransitionToSelf = false; cIn.hasExitTime = false; cIn.duration = 0.25f;
                var cOut = cturn.AddTransition(crouch); cOut.AddCondition(AnimatorConditionMode.IfNot, 0, "Turning"); cOut.hasExitTime = false; cOut.duration = 0.3f;
                var cOutS = cturn.AddTransition(stand); cOutS.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch"); cOutS.hasExitTime = false; cOutS.duration = 0.35f;
            }
        }
        // Yan adim (siperden yana kayarken): Side -1 sol .. +1 sag (Mixamo strafe, yerel kopya)
        if (clips.TryGetValue("Mx:Strafe", out var strafeR) && clips.TryGetValue("Mx:Strafe2", out var strafeL))
        {
            ctrl.AddParameter("Side", AnimatorControllerParameterType.Float);
            ctrl.AddParameter("Strafing", AnimatorControllerParameterType.Bool);
            var st = ctrl.CreateBlendTreeInController("Strafe", out var stTree, 0);
            stTree.blendType = BlendTreeType.Simple1D; stTree.blendParameter = "Side"; stTree.useAutomaticThresholds = false;
            var idleClip = clips.TryGetValue("Mx:RifleIdle_Loop", out var ri) ? ri : clips["Idle_Loop"];
            // kayma ~1 m/s, klipler ~3 m/s: yavaslatilmis oynatma
            stTree.children = new[]
            {
                new ChildMotion { motion = strafeL, threshold = -1f, timeScale = 0.4f },
                new ChildMotion { motion = idleClip, threshold = 0f, timeScale = 1f },
                new ChildMotion { motion = strafeR, threshold = 1f, timeScale = 0.4f },
            };
            var toSt = ctrl.layers[0].stateMachine.AddAnyStateTransition(st);
            toSt.AddCondition(AnimatorConditionMode.If, 0, "Strafing"); toSt.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch");
            toSt.canTransitionToSelf = false; toSt.hasExitTime = false; toSt.duration = 0.25f;
            var stOut = st.AddTransition(stand);
            stOut.AddCondition(AnimatorConditionMode.IfNot, 0, "Strafing");
            stOut.hasExitTime = false; stOut.duration = 0.3f;
            // comelik yan adim (kose siperinde yana kayarken)
            if (clips.TryGetValue("Mx:CrouchLeft_Loop", out var cl) && clips.TryGetValue("Mx:CrouchRight_Loop", out var cr))
            {
                var cst = ctrl.CreateBlendTreeInController("CrouchStrafe", out var cTree, 0);
                cTree.blendType = BlendTreeType.Simple1D; cTree.blendParameter = "Side"; cTree.useAutomaticThresholds = false;
                var mid = clips.TryGetValue("Mx:CrouchAim_Loop", out var ca) ? ca : clips["Mx:KneelIdle_Loop"];
                cTree.children = new[]
                {
                    new ChildMotion { motion = cl, threshold = -1f, timeScale = 0.55f },
                    new ChildMotion { motion = mid, threshold = 0f, timeScale = 1f },
                    new ChildMotion { motion = cr, threshold = 1f, timeScale = 0.55f },
                };
                var toCs = ctrl.layers[0].stateMachine.AddAnyStateTransition(cst);
                toCs.AddCondition(AnimatorConditionMode.If, 0, "Strafing"); toCs.AddCondition(AnimatorConditionMode.If, 0, "Crouch");
                toCs.canTransitionToSelf = false; toCs.hasExitTime = false; toCs.duration = 0.4f;
                var csOut = cst.AddTransition(crouch);
                csOut.AddCondition(AnimatorConditionMode.IfNot, 0, "Strafing");
                csOut.hasExitTime = false; csOut.duration = 0.3f;
                var csUp = cst.AddTransition(stand);
                csUp.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch");
                csUp.hasExitTime = false; csUp.duration = 0.3f;
            }
        }
        // Taktik yuruyus (tim CQB): govde gozetleme yonune bakar, bacaklar harekete gore ileri/geri/yana adim atar.
        // MoveX/MoveZ = govdeye gore hiz (m/s). Konumlar = klip dogal hizi x timeScale (TacticalSpeed'e esitlenir).
        if (clips.TryGetValue("Mx:Walk_Loop", out var tw) && clips.TryGetValue("Mx:WalkBack_Loop", out var twb) &&
            clips.TryGetValue("Mx:Strafe", out var tsr) && clips.TryGetValue("Mx:Strafe2", out var tsl) && clips.TryGetValue("Mx:RifleIdle_Loop", out var tidle))
        {
            ctrl.AddParameter("Tactical", AnimatorControllerParameterType.Bool);
            ctrl.AddParameter("MoveX", AnimatorControllerParameterType.Float);
            ctrl.AddParameter("MoveZ", AnimatorControllerParameterType.Float);
            var tac = ctrl.CreateBlendTreeInController("Tactical", out var tt, 0);
            tt.blendType = BlendTreeType.FreeformDirectional2D; tt.blendParameter = "MoveX"; tt.blendParameterY = "MoveZ";
            ChildMotion Dir(AnimationClip c)
            {
                Vector3 v = c.averageSpeed; v.y = 0f;
                float ts = TacticalSpeed / Mathf.Max(0.1f, v.magnitude);
                Vector3 pos = v.normalized * TacticalSpeed;
                return new ChildMotion { motion = c, position = new Vector2(pos.x, pos.z), timeScale = ts };
            }
            tt.children = new[] { new ChildMotion { motion = tidle, position = Vector2.zero, timeScale = 1f }, Dir(tw), Dir(twb), Dir(tsr), Dir(tsl) };
            var tIn2 = ctrl.layers[0].stateMachine.AddAnyStateTransition(tac);
            tIn2.AddCondition(AnimatorConditionMode.If, 0, "Tactical"); tIn2.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch");
            tIn2.canTransitionToSelf = false; tIn2.hasExitTime = false; tIn2.duration = 0.25f;
            var tOut2 = tac.AddTransition(stand); tOut2.AddCondition(AnimatorConditionMode.IfNot, 0, "Tactical"); tOut2.hasExitTime = false; tOut2.duration = 0.3f;
            var tOut3 = tac.AddTransition(crouch); tOut3.AddCondition(AnimatorConditionMode.If, 0, "Crouch"); tOut3.hasExitTime = false; tOut3.duration = 0.35f;
            log.Add("taktik yuruyus: " + string.Join(", ", System.Array.ConvertAll(tt.children, c => $"{c.motion.name}@{c.position}x{c.timeScale:F2}")));
        }
        // Duvara yaslanma (Mixamo "Taking Cover Idle", yerel kopya; yoksa atlanir)
        ctrl.AddParameter("WallCover", AnimatorControllerParameterType.Bool);
        AnimationClip wallClip = null;
        foreach (var o in AssetDatabase.LoadAllAssetsAtPath(MixamoDir + "/Cover_Idle.fbx"))
            if (o is AnimationClip wc && !wc.name.StartsWith("__")) wallClip = wc;
        if (wallClip != null)
        {
            var wall = ctrl.layers[0].stateMachine.AddState("WallCover");
            wall.motion = wallClip;
            ctrl.AddParameter("WallMirror", AnimatorControllerParameterType.Bool);
            wall.mirrorParameterActive = true; wall.mirrorParameter = "WallMirror";   // saga bakacaksa aynali
            var toWall = ctrl.layers[0].stateMachine.AddAnyStateTransition(wall);
            toWall.AddCondition(AnimatorConditionMode.If, 0, "WallCover");
            toWall.canTransitionToSelf = false; toWall.hasExitTime = false; toWall.duration = 0.4f;
            var outS = wall.AddTransition(stand);
            outS.AddCondition(AnimatorConditionMode.IfNot, 0, "WallCover"); outS.AddCondition(AnimatorConditionMode.IfNot, 0, "Crouch");
            outS.hasExitTime = false; outS.duration = 0.4f;
            // siperden cikis (Mixamo "Emerge From Cover", kok hareketli)
            AnimationClip exitClip = null;
            foreach (var o in AssetDatabase.LoadAllAssetsAtPath(MixamoDir + "/Cover_Emerge.fbx"))
                if (o is AnimationClip ec && !ec.name.StartsWith("__")) exitClip = ec;
            if (exitClip != null)
            {
                ctrl.AddParameter("CoverExit", AnimatorControllerParameterType.Trigger);
                var ex = ctrl.layers[0].stateMachine.AddState("CoverExit");
                ex.motion = exitClip;
                ex.mirrorParameterActive = true; ex.mirrorParameter = "WallMirror";
                var toEx = wall.AddTransition(ex);
                toEx.AddCondition(AnimatorConditionMode.If, 0, "CoverExit");
                toEx.hasExitTime = false; toEx.duration = 0.15f;
                var exOut = ex.AddTransition(stand);
                exOut.hasExitTime = true; exOut.exitTime = 0.55f; exOut.duration = 0.35f;
                // cikis tetigi, yaslanmayi birakma gecislerinden once degerlendirilsin
                var trs = new List<AnimatorStateTransition>(wall.transitions);
                trs.Remove(toEx); trs.Insert(0, toEx);
                wall.transitions = trs.ToArray();
            }
            var outC = wall.AddTransition(crouch);
            outC.AddCondition(AnimatorConditionMode.IfNot, 0, "WallCover"); outC.AddCondition(AnimatorConditionMode.If, 0, "Crouch");
            outC.hasExitTime = false; outC.duration = 0.3f;
        }
        else log.Add("WallCover klibi yok (Mixamo yerel kopya): duvara yaslanma devre disi");
        // Olum (Mixamo Death): her durumdan, donus vb. AnyState gecislerinden once
        if (clips.TryGetValue("Mx:Death", out var deathClip))
        {
            ctrl.AddParameter("Dead", AnimatorControllerParameterType.Bool);
            var sm = ctrl.layers[0].stateMachine;
            foreach (var t in sm.anyStateTransitions) t.AddCondition(AnimatorConditionMode.IfNot, 0, "Dead");
            var dead = sm.AddState("Death");
            dead.motion = deathClip;
            var dIn = sm.AddAnyStateTransition(dead);
            dIn.AddCondition(AnimatorConditionMode.If, 0, "Dead");
            dIn.hasExitTime = false; dIn.duration = 0.2f; dIn.canTransitionToSelf = false;
            var any = new List<AnimatorStateTransition>(sm.anyStateTransitions);
            any.Remove(dIn); any.Insert(0, dIn);
            sm.anyStateTransitions = any.ToArray();
        }
        else log.Add("Death klibi yok: asker olum animasyonu kapali");
        // IK (silah tutusu) + parmak kavrama katmani
        var layers = ctrl.layers;
        layers[0].iKPass = true;
        ctrl.layers = layers;
        string maskPath = "Assets/Art/Animations/AM_Fingers.mask";
        AssetDatabase.DeleteAsset(maskPath);
        var mask = new AvatarMask();
        for (int i = 0; i < (int)AvatarMaskBodyPart.LastBodyPart; i++) mask.SetHumanoidBodyPartActive((AvatarMaskBodyPart)i, false);
        mask.SetHumanoidBodyPartActive(AvatarMaskBodyPart.LeftFingers, true);
        mask.SetHumanoidBodyPartActive(AvatarMaskBodyPart.RightFingers, true);
        AssetDatabase.CreateAsset(mask, maskPath);
        ctrl.AddLayer("Fingers");
        layers = ctrl.layers;
        layers[1].avatarMask = mask;
        layers[1].defaultWeight = 1f;
        layers[1].blendingMode = AnimatorLayerBlendingMode.Override;
        ctrl.layers = layers;
        if (clips.TryGetValue("Pistol_Idle_Loop", out var gripClip))
            ctrl.layers[1].stateMachine.AddState("Grip").motion = gripClip;
        EditorUtility.SetDirty(ctrl);
        log.Add($"animator={ControllerPath} durumlar=Locomotion+Crouch, IK, Fingers katmani (kutuphanede {clips.Count} klip)");
        return ctrl;
    }

    /// <summary>Insansi klibi tersten oynatan kopya (.anim) uretir: ayrik comelme klibi olmadan CrouchToStand'in tersi.</summary>
    static AnimationClip ReverseClip(AnimationClip src, string path)
    {
        var dst = new AnimationClip { name = System.IO.Path.GetFileNameWithoutExtension(path) };
        float len = src.length;
        foreach (var b in AnimationUtility.GetCurveBindings(src))
        {
            var c = AnimationUtility.GetEditorCurve(src, b);
            var k = c.keys; var nk = new Keyframe[k.Length];
            for (int i = 0; i < k.Length; i++)
            {
                var o = k[k.Length - 1 - i];
                nk[i] = new Keyframe(len - o.time, o.value, -o.outTangent, -o.inTangent);
            }
            AnimationUtility.SetEditorCurve(dst, b, new AnimationCurve(nk));
        }
        var set = AnimationUtility.GetAnimationClipSettings(src);
        set.loopTime = false;
        AnimationUtility.SetAnimationClipSettings(dst, set);
        AssetDatabase.DeleteAsset(path);
        AssetDatabase.CreateAsset(dst, path);
        return dst;
    }

    static AnimatorState Tree(AnimatorController ctrl, string name, (string clip, float speed, float timeScale)[] list,
                              Dictionary<string, AnimationClip> clips, List<string> log)
    {
        var state = ctrl.CreateBlendTreeInController(name, out var tree, 0);
        tree.blendType = BlendTreeType.Simple1D;
        tree.blendParameter = "Speed";
        tree.useAutomaticThresholds = false;
        var children = new List<ChildMotion>();
        foreach (var (clip, speed, ts) in list)
        {
            if (!clips.TryGetValue(clip, out var ac)) { log.Add($"klip yok: {clip}"); continue; }
            children.Add(new ChildMotion { motion = ac, threshold = speed, timeScale = ts, directBlendParameter = "Speed" });
        }
        tree.children = children.ToArray();
        return state;
    }

    /// <summary>Silah FBX'lerini ice al, HD_* materyallerini URP Lit'e esle, kabza/tutamak/namlu noktali prefab uret.</summary>
    static Dictionary<string, GameObject> Weapons(List<string> log)
    {
        Dir(WeaponMatDir); Dir(WeaponPrefabDir);
        var mats = new Dictionary<string, Material>();
        foreach (var kv in WeaponMats)
            mats[kv.Key] = LitMat($"{WeaponMatDir}/M_Weapon_{kv.Key.Substring(3)}.mat", kv.Value.c.gamma, kv.Value.s, kv.Value.m);
        var result = new Dictionary<string, GameObject>();
        foreach (var c in Classes)
        {
            string fbx = $"{WeaponDir}/SM_Weapon_{c}.fbx";
            var mi = AssetImporter.GetAtPath(fbx) as ModelImporter;
            if (mi == null) { log.Add($"silah yok: {fbx}"); continue; }
            mi.animationType = ModelImporterAnimationType.None;
            mi.importAnimation = false; mi.importCameras = false; mi.importLights = false;
            mi.bakeAxisConversion = true;
            mi.materialImportMode = ModelImporterMaterialImportMode.ImportStandard;
            mi.meshCompression = ModelImporterMeshCompression.Medium;
            foreach (var kv in mats) mi.AddRemap(new AssetImporter.SourceAssetIdentifier(typeof(Material), kv.Key), kv.Value);
            mi.SaveAndReimport();
            var model = AssetDatabase.LoadAssetAtPath<GameObject>(fbx);
            var go = (GameObject)PrefabUtility.InstantiatePrefab(model);
            PrefabUtility.UnpackPrefabInstance(go, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
            // FBX kok dugumunde eksen donusu var (X 90): bos bir kok altina al ki noktalar silah uzayinda kalsin
            var rootGo = new GameObject($"Weapon_{c}");
            go.transform.SetParent(rootGo.transform, false);
            go.name = "Mesh";
            go = rootGo;
            foreach (var r in go.GetComponentsInChildren<MeshRenderer>()) r.shadowCastingMode = ShadowCastingMode.On;
            // Blender ayni adli parcalara .001 ekler: ozgun adlari geri ver
            foreach (var t in go.GetComponentsInChildren<Transform>())
            {
                int dot = t.name.LastIndexOf('.');
                if (dot > 0 && int.TryParse(t.name.Substring(dot + 1), out _)) t.name = t.name.Substring(0, dot);
            }
            var wp = WeaponPts(c);
            Point(go.transform, "Grip_R", wp["gripR"]);
            Point(go.transform, "Grip_L", wp["gripL"]);
            Point(go.transform, "Muzzle", wp["muzzle"]);
            Point(go.transform, "Grip_L_Aim", wp["gripLAim"]);   // nisanda sol el (kisa kol)
            Point(go.transform, "Butt", wp["butt"]);
            SetupInstance(go, c, wp);
            var b = go.GetComponentInChildren<Renderer>().bounds;
            string pp = $"{WeaponPrefabDir}/Weapon_{c}.prefab";
            result[c] = PrefabUtility.SaveAsPrefabAsset(go, pp);
            Object.DestroyImmediate(go);
            log.Add($"silah {c}: {pp} bounds min={b.min} max={b.max}");
        }
        return result;
    }

    // ---- silah verisi (gercek silahlara dayali; oyun dengesi icin hafif ayarli)
    // (model, kalibre, menzil, hasar, atis arasi, seri, ara, isabet yakin/uzak, tepme, sarjor, namluda fisek, bicim, sure, bos ek, taktik oran)
    static readonly Dictionary<string, (string model, string cal, float range, float dmg, float interval, Vector2Int burst, Vector2 pause,
        float accN, float accF, float recoil, int mag, bool chamber, ReloadStyle style, float reload, float emptyExtra, float tac)> WeaponDefs =
        new Dictionary<string, (string, string, float, float, float, Vector2Int, Vector2, float, float, float, int, bool, ReloadStyle, float, float, float)>
    {
        { "Rifleman",    ("M4A1",  "5.56x45 NATO", 35f, 20f, 0.085f, new Vector2Int(3, 4), new Vector2(0.45f, 0.8f), 0.70f, 0.30f, 1.0f,  30,  true,  ReloadStyle.Magazine, 2.1f, 0.35f, 0.5f) },
        { "HeavyGunner", ("M249",  "5.56x45 NATO", 40f, 16f, 0.08f,  new Vector2Int(6, 9), new Vector2(0.6f, 1.0f),  0.60f, 0.25f, 1.25f, 200, false, ReloadStyle.BeltBox,  4.2f, 0f,    0.25f) },
        { "Engineer",    ("UMP45", ".45 ACP",      30f, 22f, 0.1f,   new Vector2Int(2, 4), new Vector2(0.5f, 0.9f),  0.65f, 0.28f, 1.0f,  25,  true,  ReloadStyle.Magazine, 2.2f, 0.4f,  0.5f) },
    };
    const string WeaponDataDir = "Assets/Data/Weapons";

    /// <summary>Blender'in yazdigi nokta tablosu (Unity silah uzayi): tutuslar, namlu, yuvalar, el noktalari.</summary>
    static Dictionary<string, Vector3> WeaponPts(string cls)
    {
        string json = File.ReadAllText($"{WeaponDir}/WeaponPoints.json");
        var d = new Dictionary<string, Vector3>();
        // her silah blogu "cls": "<Sinif>" ile baslar; noktalar "name"/"p" ciftleri
        var blocks = json.Split(new[] { "\"cls\":" }, System.StringSplitOptions.None);
        var inv = System.Globalization.CultureInfo.InvariantCulture;
        foreach (var b in blocks)
        {
            if (!b.TrimStart().StartsWith($"\"{cls}\"")) continue;
            string pts = b.Substring(0, b.Contains("\"parts\"") ? b.IndexOf("\"parts\"") : b.Length);
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(pts,
                         "\"name\":\\s*\"(\\w+)\",\\s*\"p\":\\s*\\[\\s*([-0-9.eE]+),\\s*([-0-9.eE]+),\\s*([-0-9.eE]+)\\s*\\]"))
                d[m.Groups[1].Value] = new Vector3(float.Parse(m.Groups[2].Value, inv), float.Parse(m.Groups[3].Value, inv), float.Parse(m.Groups[4].Value, inv));
        }
        return d;
    }

    static Transform Deep(Transform t, string name)
    {
        foreach (var c in t.GetComponentsInChildren<Transform>(true)) if (c.name == name) return c;
        return null;
    }

    /// <summary>WeaponData varligi + WeaponInstance: ek yuvalari (varsayilan Att_* parcalari), sarjor/kapak, el noktalari.</summary>
    static void SetupInstance(GameObject go, string cls, Dictionary<string, Vector3> wp)
    {
        Dir("Assets/Data"); Dir(WeaponDataDir);
        var w = WeaponDefs[cls];
        string dp = $"{WeaponDataDir}/WD_{w.model}.asset";
        var data = AssetDatabase.LoadAssetAtPath<WeaponData>(dp);
        if (data == null) { data = ScriptableObject.CreateInstance<WeaponData>(); AssetDatabase.CreateAsset(data, dp); }
        data.displayName = w.model; data.caliber = w.cal;
        data.range = w.range; data.damage = w.dmg; data.shotInterval = w.interval; data.burst = w.burst; data.burstPause = w.pause;
        data.accuracyNear = w.accN; data.accuracyFar = w.accF; data.recoil = w.recoil;
        data.magazineSize = w.mag; data.chamberRound = w.chamber; data.spareMagazines = -1;
        data.reloadStyle = w.style; data.reloadTime = w.reload; data.emptyReloadExtra = w.emptyExtra; data.tacticalReloadAt = w.tac;
        var slots = new List<AttachmentSlot>();
        foreach (var kv in wp) if (kv.Key.StartsWith("Slot_") && System.Enum.TryParse(kv.Key.Substring(5), out AttachmentSlot sl)) slots.Add(sl);
        data.slots = slots.ToArray();
        EditorUtility.SetDirty(data);

        var wi = go.AddComponent<WeaponInstance>();
        wi.data = data;
        var cover = Deep(go.transform, "FeedCover");
        foreach (var sl in slots)
        {
            Point(go.transform, $"Slot_{sl}", wp[$"Slot_{sl}"]);
            var mount = go.transform.Find($"Slot_{sl}");
            if (cover != null && sl == AttachmentSlot.Optic) mount.SetParent(cover, true);   // M249 nisangahi kapak rayinda
            var def = Deep(go.transform, $"Att_{(sl == AttachmentSlot.Magazine ? "-" : sl.ToString())}");
            if (def != null) def.SetParent(mount, true);
            wi.slots.Add(new WeaponInstance.Slot { slot = sl, mount = mount, defaultPart = def != null ? def.gameObject : null });
        }
        wi.magazine = Deep(go.transform, "Magazine") ?? Deep(go.transform, "AmmoBox");
        wi.feedCover = cover;
        Vector3 P(string k) => wp.TryGetValue(k, out var v) ? v : Vector3.zero;
        wi.magGrip = wp.ContainsKey("magGrip") ? wp["magGrip"] : P("boxGrip");
        wi.boltCatch = P("boltCatch");
        // kurma kolu animasyonu yalniz UMP'de (M4 bossa surgu tutucuya basar)
        wi.charge = cls == "Engineer" ? P("charge") : Vector3.zero;
        wi.chargeBack = cls == "Engineer" ? P("chargeBack") : Vector3.zero;
        wi.coverLatch = P("coverLatch"); wi.coverFront = P("coverFront"); wi.feedTray = P("feedTray");
    }

    static void Point(Transform parent, string name, Vector3 local)
    {
        var t = new GameObject(name).transform;
        t.SetParent(parent, false);
        t.localPosition = local;
    }

    /// <summary>Silahi karaktere tak (kok altinda; konumunu WeaponHolder her karede ayarlar). ghostMat verilirse hayalet gorunumu.</summary>
    static void Arm(GameObject unit, string cls, Dictionary<string, GameObject> weapons, Material ghostMat)
    {
        if (!weapons.TryGetValue(cls, out var wpf)) return;
        var w = (GameObject)PrefabUtility.InstantiatePrefab(wpf, unit.transform);
        w.name = "Weapon";
        if (ghostMat != null)
        {
            PrefabUtility.UnpackPrefabInstance(w, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
            foreach (var r in w.GetComponentsInChildren<MeshRenderer>())
            {
                r.sharedMaterials = System.Array.ConvertAll(r.sharedMaterials, _ => ghostMat);
                r.shadowCastingMode = ShadowCastingMode.Off;
            }
        }
        var h = unit.GetComponent<WeaponHolder>() ?? unit.AddComponent<WeaponHolder>();
        h.weapon = w.transform;
        h.gripRight = w.transform.Find("Grip_R");
        h.gripLeft = w.transform.Find("Grip_L");
        h.muzzle = w.transform.Find("Muzzle");
        h.gripLeftAim = w.transform.Find("Grip_L_Aim");
        h.butt = w.transform.Find("Butt");
        // nisanda sol elin kayacagi el kundagi hatti (arka -> on uc)
        var wp = WeaponPts(cls);
        h.railRear = wp["railRear"]; h.railFront = wp["railFront"];
        h.unit = ghostMat == null ? unit.GetComponent<UnitController>() : null;
        var s = WeaponSetup[cls];
        h.holdOffset = s.hold; h.holdEuler = s.holdEuler;
        // comelme klibinde govde cok one egik, bas ~0.87 m: silah basin altinda, gogsun onunde, namlu asagi
        h.crouchOffset = new Vector3(0.17f, 0.0f, 0.36f); h.crouchEuler = new Vector3(28f, -25f, 0f);
        if (cls == "HeavyGunner")
        {   // hafif makineli kalcada: sol el namlu kundaginin altindan, avuc yukari
            h.crouchOffset = new Vector3(0.19f, -0.04f, 0.30f); h.crouchEuler = new Vector3(15f, -20f, 0f);
            h.leftFingers = new Vector3(0.8f, 0.1f, 0.5f);
            h.leftPalm = new Vector3(0f, 1f, 0f);
            h.rightElbowHint = new Vector3(0.45f, 0.0f, -0.25f);
            h.leftElbowHint = new Vector3(-0.3f, -0.15f, 0.1f);
        }
    }

    /// <summary>Siper hedefinde gorunen beyaz yari saydam "hayalet" asker (sadece gorsel + Animator).</summary>
    static GameObject BuildGhost(GameObject model, Avatar avatar, RuntimeAnimatorController ctrl, Material mat, string cls,
                                 Dictionary<string, GameObject> weapons)
    {
        var g = (GameObject)PrefabUtility.InstantiatePrefab(model);
        PrefabUtility.UnpackPrefabInstance(g, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
        g.name = $"Ghost_Operator_{cls}";
        foreach (var smr in g.GetComponentsInChildren<SkinnedMeshRenderer>())
        {
            smr.sharedMaterial = mat;
            smr.shadowCastingMode = ShadowCastingMode.Off;
            smr.receiveShadows = false;
        }
        var an = g.GetComponent<Animator>() ?? g.AddComponent<Animator>();
        an.avatar = avatar; an.runtimeAnimatorController = ctrl;
        an.applyRootMotion = false; an.cullingMode = AnimatorCullingMode.AlwaysAnimate;
        Arm(g, cls, weapons, mat);
        string gp = $"{PrefabDir}/Ghost_Operator_{cls}.prefab";
        var saved = PrefabUtility.SaveAsPrefabAsset(g, gp);
        Object.DestroyImmediate(g);
        return saved;
    }

    static Material GhostMaterial()
    {
        string path = $"{UnitMatDir}/M_CoverGhost.mat";
        var m = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (m == null) { m = new Material(Shader.Find("Universal Render Pipeline/Unlit")); AssetDatabase.CreateAsset(m, path); }
        m.SetFloat("_Surface", 1f);
        m.SetFloat("_Blend", 0f);
        m.SetOverrideTag("RenderType", "Transparent");
        m.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
        m.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
        m.SetFloat("_ZWrite", 1f);   // kendi icini ortsun: temiz siluet
        m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
        m.renderQueue = (int)RenderQueue.Transparent;
        m.SetColor("_BaseColor", new Color(0.92f, 0.96f, 1f, 0.38f));
        EditorUtility.SetDirty(m);
        return m;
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

    /// <summary>Yuruyus yoluna cikan rampa: ust kenari (top.z, height) noktasinda, +Z yonunde yere iner.</summary>
    static void Ramp(Transform p, Vector3 top, float width, float height, float slopeDeg, Material m)
    {
        float a = slopeDeg * Mathf.Deg2Rad, run = height / Mathf.Tan(a), t = 0.8f;
        var rot = Quaternion.Euler(slopeDeg, 0, 0);
        var topMid = new Vector3(top.x, height / 2, top.z + run / 2);
        var normal = rot * Vector3.up;
        var r = Box("Ramp", p, topMid - normal * (t / 2), new Vector3(width, t, height / Mathf.Sin(a)), m);
        r.transform.rotation = rot;
        // yan korkuluklar
        foreach (int s in new[] { -1, 1 })
        {
            var rail = Box("RampRail", p, topMid + rot * new Vector3(s * (width / 2 - 0.04f), 0.5f, 0), new Vector3(0.06f, 0.06f, height / Mathf.Sin(a)), M("Steel", 0.22f, 0.23f, 0.24f, 0.5f, 0.8f));
            rail.transform.rotation = rot;
        }
    }

    static CoverPoint Cover(Transform parent, Vector3 pos, CoverHeight h, float yaw = 180f)
    {
        var go = new GameObject(h == CoverHeight.Low ? "Cover_Low" : "Cover_High");
        go.transform.SetParent(parent, false);
        go.transform.SetPositionAndRotation(pos, Quaternion.Euler(0, yaw, 0));   // varsayilan tehdit -Z (zombi tarafi)
        var cp = go.AddComponent<CoverPoint>(); cp.height = h;
        return cp;
    }

    /// <summary>Tehdide (-Z) bakan yay seklinde kum torbasi mevzisi, arkasinda 3 siper noktasi.</summary>
    static void SandbagNest(Transform p, Transform covers, Vector3 c, float r, Material sand)
    {
        var nest = Group("SandbagNest", p);
        for (int row = 0; row < 3; row++)
            for (float deg = -75; deg <= 75.1f; deg += 19f)
            {
                float a = (deg + (row % 2) * 9.5f) * Mathf.Deg2Rad;
                var dir = new Vector3(Mathf.Sin(a), 0, -Mathf.Cos(a));
                var b = Box("Sandbag", nest, c + dir * r + Vector3.up * (0.14f + row * 0.26f), new Vector3(0.58f, 0.26f, 0.38f), sand);
                b.transform.rotation = Quaternion.LookRotation(dir);
            }
        for (int i = -1; i <= 1; i++)
            Cover(covers, c + new Vector3(i * 0.85f, 0, -(r - 0.6f) + Mathf.Abs(i) * 0.25f), CoverHeight.Low).kneelFire = true;
    }

    static void SandbagLine(Transform p, Transform covers, Vector3 c, float length, Material sand)
    {
        var line = Group("SandbagLine", p);
        for (int row = 0; row < 3; row++)
            for (float x = -length / 2; x <= length / 2; x += 0.62f)
                Box("Sandbag", line, c + new Vector3(x + (row % 2) * 0.31f, 0.14f + row * 0.26f, 0), new Vector3(0.58f, 0.26f, 0.38f), sand);
        for (float x = -length / 2 + 0.6f; x <= length / 2 - 0.5f; x += 1.2f)
            Cover(covers, c + new Vector3(x, 0, 0.6f), CoverHeight.Low).kneelFire = true;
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

    /// <summary>Yassi silindir (disk): kapsul collider yerine ince kutu.</summary>
    static void FlatCollider(GameObject go)
    {
        var c = go.GetComponent<Collider>();
        if (c != null) Object.DestroyImmediate(c);
        go.AddComponent<BoxCollider>().size = new Vector3(1f, 1f, 1f);
    }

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
