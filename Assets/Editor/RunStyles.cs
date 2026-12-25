using System.Collections.Generic;
using System.Linq;
using HordeDefence.Units;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;
using UnityEngine.SceneManagement;

namespace HordeDefence.EditorTools
{
    /// <summary>
    /// Yurume/kosu agaclarini hazir animator'larda YERINDE kurar (controller silinmez, prefab baglari bozulmaz, sahneye dokunulmaz).
    ///  Asker: AC_Operator "Locomotion" kosu esikleri "RunStyle" alt agacina doner (WeaponHolder.RunCarry sirasi).
    ///  Zombi: AC_Zombie kosusu Zombie_Run*_Loop cesitlerine doner; klip olculeri prefablardaki ZombieGait'e yazilir.
    /// Hizlar clip.averageSpeed'den ALINMAZ (one egik govdede egimin kosinusu kadar eksik cikar): Probe klibi bizim
    /// iskelette kok hareketiyle oynatip olcer; ayni ayagin ayni anda basmasi icin adim fazini da bulur.
    /// Eksik klip hata vermez, eldeki bir sonrakine duser. BuildTestArena sonunda cagirir; menuden de calisir.
    /// </summary>
    public static class RunStyles
    {
        const string Dir = "Assets/Art/Animations/", Ual = "Quaternius_UAL/UAL_Standard.fbx";
        const string OperatorRig = "Assets/Art/Characters/Operators/SK_Operator_Rifleman.fbx", ZombieRig = "Assets/Art/Characters/Zombies/SK_Zombie_Walker.fbx";
        /// <summary>Zombi agacinda tam kosunun esigi (ZombieGait.BlendSpeed gercek hizi buna esler).</summary>
        const float ZombieRunAt = 2.85f, ZombieWalkAt = 0.6f;

        [MenuItem("HordeDefence/Kosu stillerini uygula")]
        public static void Menu() => Debug.Log(Apply());

        public static string Apply() => EditorApplication.isPlayingOrWillChangePlaymode ? "Play modunda uygulanmaz" : Operators() + "\n" + Zombies();

        // Kosu klipleri bu PC'de yoksa ya da kimligi degistiyse (Mixamo klasoru git disi) agac eldekilerle yeniden kurulur
        [InitializeOnLoadMethod]
        static void HealOnLoad() => EditorApplication.delayCall += () =>
        {
            if (EditorApplication.isPlayingOrWillChangePlaymode || EditorApplication.isCompiling || EditorApplication.isUpdating) return;
            if (Broken("AC_Operator") && Clip("Mixamo/Run_Loop.fbx") != null) Debug.Log("Kosu agaci onarildi: " + Operators());
            if (Broken("AC_Zombie") && Clip("Mixamo/Zombie_Run_Loop.fbx") != null) Debug.Log("Kosu agaci onarildi: " + Zombies());
        };

        static bool Broken(string ctrl)
        {
            var c = AssetDatabase.LoadAssetAtPath<AnimatorController>(Dir + ctrl + ".controller");
            return c != null && Loco(c) is AnimatorState s && s.motion is BlendTree t && HasNull(t);
        }
        static bool HasNull(BlendTree t) => t.children.Any(c => c.motion == null || (c.motion is BlendTree b && HasNull(b)));

        static AnimationClip Clip(string file, string name = null)
        {
            name ??= System.IO.Path.GetFileNameWithoutExtension(file);
            return AssetDatabase.LoadAllAssetsAtPath(Dir + file).OfType<AnimationClip>().FirstOrDefault(c => !c.name.StartsWith("__") && (c.name == name || c.name.EndsWith("|" + name)));
        }
        static AnimationClip First(params AnimationClip[] c) => c.FirstOrDefault(x => x != null);

        static void Param(AnimatorController c, string n)
        {
            if (c.parameters.All(p => p.name != n)) c.AddParameter(n, AnimatorControllerParameterType.Float);
        }

        /// <summary>Alt agac: ayni adla varsa icerigi yenilenir.</summary>
        static BlendTree Styles(AnimatorController ctrl, string name, IEnumerable<ChildMotion> list)
        {
            var t = AssetDatabase.LoadAllAssetsAtPath(AssetDatabase.GetAssetPath(ctrl)).OfType<BlendTree>().FirstOrDefault(b => b.name == name);
            if (t == null) { t = new BlendTree { name = name, hideFlags = HideFlags.HideInHierarchy }; AssetDatabase.AddObjectToAsset(t, ctrl); }
            t.blendType = BlendTreeType.Simple1D; t.blendParameter = "RunStyle"; t.useAutomaticThresholds = false;
            t.children = list.Select((x, i) => { x.threshold = i; return x; }).ToArray();
            EditorUtility.SetDirty(t);
            return t;
        }

        static AnimatorState State(AnimatorController c, string n) => c.layers[0].stateMachine.states.FirstOrDefault(s => s.state.name == n).state;
        static AnimatorState Loco(AnimatorController c) => State(c, "Locomotion");

        /// <summary>Ayak IK: ayaklar klibin gercek basma noktasina oturur (bacak boyu farki kaydirmaz, yere gomulmez).</summary>
        static void FootIK(AnimatorController c, params string[] states)
        {
            foreach (var n in states) { var s = State(c, n); if (s != null) { s.iKOnFeet = true; EditorUtility.SetDirty(s); } }
        }

        // ------------------------------------------------------------------ olcum
        /// <summary>Klibin bizim iskeletteki olculeri.</summary>
        public struct Gauge
        {
            /// <summary>dogal hiz (m/s) ve yerel yonu; one egiklik (kalca-kafa, derece); kafa yuksekligi (m); sol ayagin basma ortasi (0..1)</summary>
            public float speed, lean, head, phase; public Vector3 dir;
            /// <summary>dongudeki cift adim sayisi</summary>
            public int strides;
        }

        /// <summary>Klibi gecici bir onizleme sahnesinde oynatip olcer (acik sahneye dokunmaz).</summary>
        public static Gauge Probe(AnimationClip clip, string rig)
        {
            var g = new Gauge { strides = 1, dir = Vector3.forward };
            var model = AssetDatabase.LoadAssetAtPath<GameObject>(rig);
            if (clip == null || model == null) return g;
            var scene = EditorSceneManager.NewPreviewScene();
            var go = Object.Instantiate(model);
            SceneManager.MoveGameObjectToScene(go, scene);
            var graph = PlayableGraph.Create("RunStyles");
            try
            {
                var an = go.GetComponentInChildren<Animator>();
                if (an == null || !an.isHuman) return g;
                an.runtimeAnimatorController = null; an.applyRootMotion = true; an.cullingMode = AnimatorCullingMode.AlwaysAnimate;
                graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
                var play = AnimationClipPlayable.Create(graph, clip); play.SetApplyFootIK(true);
                AnimationPlayableOutput.Create(graph, "o", an).SetSourcePlayable(play);
                Transform hips = an.GetBoneTransform(HumanBodyBones.Hips), head = an.GetBoneTransform(HumanBodyBones.Head),
                          tl = an.GetBoneTransform(HumanBodyBones.LeftToes) ?? an.GetBoneTransform(HumanBodyBones.LeftFoot),
                          tr = an.GetBoneTransform(HumanBodyBones.RightToes) ?? an.GetBoneTransform(HumanBodyBones.RightFoot);
                const int N = 96;
                var l = new float[N]; var r = new float[N];
                graph.Evaluate(0f);
                Vector3 from = an.transform.position;
                for (int i = 0; i < N; i++)
                {
                    l[i] = tl.position.y; r[i] = tr.position.y;
                    Vector3 up = Quaternion.Inverse(an.transform.rotation) * (head.position - hips.position);
                    g.lean += Mathf.Atan2(up.z, up.y) * Mathf.Rad2Deg / N;
                    g.head += head.position.y / N;
                    graph.Evaluate(clip.length / N);
                }
                Vector3 d = an.transform.position - from; d.y = 0f;
                g.speed = d.magnitude / clip.length;
                if (d.sqrMagnitude > 1e-4f) g.dir = d.normalized;
                // basma deseni (yere yakinlik, sol - sag): en guclu harmonik = adim sayisi, fazi = sol ayagin basma ortasi
                float ml = l.Min(), mr = r.Min(), best = 0f;
                for (int k = 1; k <= 3; k++)
                {
                    float c = 0f, s = 0f;
                    for (int i = 0; i < N; i++)
                    {
                        float w = Mathf.Clamp01(1f - (l[i] - ml) / 0.05f) - Mathf.Clamp01(1f - (r[i] - mr) / 0.05f), a = 2f * Mathf.PI * k * i / N;
                        c += w * Mathf.Cos(a); s += w * Mathf.Sin(a);
                    }
                    float amp = c * c + s * s;
                    if (amp > best * 1.2f) { best = amp; g.strides = k; g.phase = Mathf.Repeat(Mathf.Atan2(s, c) / (2f * Mathf.PI * k), 1f / k); }
                }
            }
            finally { graph.Destroy(); Object.DestroyImmediate(go); EditorSceneManager.ClosePreviewScene(scene); }
            return g;
        }

        /// <summary>Klip, verilen hizda ayak kaymayacak tempoda; adimi 'phase' ile ayni anda.</summary>
        static ChildMotion At(AnimationClip c, Gauge g, float speed, float phase) => new ChildMotion
        {
            motion = c, threshold = speed, directBlendParameter = "Speed",
            timeScale = g.speed > 0.05f ? speed / g.speed : 1f,
            cycleOffset = Mathf.Repeat((g.phase - phase) * 1f, 1f / g.strides),
        };

        // ------------------------------------------------------------------ asker
        public static string Operators()
        {
            var ctrl = AssetDatabase.LoadAssetAtPath<AnimatorController>(Dir + "AC_Operator.controller");
            AnimationClip old = Clip("Mixamo/Run_Loop.fbx"), idle = Clip("Mixamo/RifleIdle_Loop.fbx"), walk = Clip("Mixamo/Walk_Loop.fbx");
            if (ctrl == null || Loco(ctrl) == null) return "asker: animator yok";
            if (old == null || idle == null || walk == null) return "asker: Mixamo Run_Loop/Walk_Loop/RifleIdle_Loop yok, varsayilan kosu kaldi";
            // egik tufekli kosu (4,2 m/s dogal) | dik, tufek yuksekte | silahsiz hizli kosu (sol kol serbest)
            AnimationClip rifle = First(Clip("Mixamo/RifleRun_Loop.fbx"), old), high = First(Clip("Mixamo/RifleRun2_Loop.fbx"), old), free = First(Clip("Mixamo/FastRun_Loop.fbx"), rifle);
            // sira = RunCarry: LowAcross, HighPort, OneHandHigh, HeavyLow
            var runs = new[] { rifle, high, free, rifle }.Select(c => (c, g: Probe(c, OperatorRig))).ToArray();
            var w = Probe(walk, OperatorRig);
            Param(ctrl, "RunStyle"); Param(ctrl, "Cycle");
            var st = Loco(ctrl); st.cycleOffsetParameterActive = true; st.cycleOffsetParameter = "Cycle";
            BlendTree Run(string n, float v) => Styles(ctrl, n, runs.Select(x => At(x.c, x.g, v, w.phase)));
            ChildMotion Sub(BlendTree t, float v) => new ChildMotion { motion = t, threshold = v, timeScale = 1f, directBlendParameter = "Speed" };
            // Agacta sure ve adim boyu ayri ayri karisir: komsu esiklerin cevrim suresi yakin tutulur ki ara hizlarda da ayak kaymasin
            // (yurume 1,4'te ~0,95 s, kosu 3,0'da ~0,75-0,98 s). En ust esik = oyundaki kosu hizi.
            var tree = (BlendTree)st.motion;
            tree.children = new[]
            {
                new ChildMotion { motion = idle, threshold = 0f, timeScale = 1f, directBlendParameter = "Speed" },
                At(walk, w, 0.5f, w.phase), At(walk, w, 0.8f, w.phase), At(walk, w, 1.4f, w.phase),
                Sub(Run("RunSlow", 3.0f), 3.0f), Sub(Run("RunFast", 4.2f), 4.2f),
            };
            // taktik yuruyus ve comelik yurume: ayni kliplerin tempolari gercek dogal hiza gore
            foreach (var n in new[] { "Tactical", "Crouch" })
                if (State(ctrl, n)?.motion is BlendTree t)
                {
                    var ch = t.children;
                    for (int i = 0; i < ch.Length; i++)
                    {
                        float v = n == "Crouch" ? ch[i].threshold : ch[i].position.magnitude;
                        if (v < 0.1f || !(ch[i].motion is AnimationClip c)) continue;
                        var g = Probe(c, OperatorRig);
                        if (g.speed > 0.1f) { ch[i].timeScale = v / g.speed; if (n == "Tactical") ch[i].cycleOffset = Mathf.Repeat(g.phase - w.phase, 1f / g.strides); }
                    }
                    t.children = ch; EditorUtility.SetDirty(t);
                }
            FootIK(ctrl, "Locomotion", "Crouch", "Tactical", "Strafe", "CrouchStrafe", "Turn", "CrouchTurn");
            RefreshReverse();
            EditorUtility.SetDirty(tree); EditorUtility.SetDirty(st); EditorUtility.SetDirty(ctrl); AssetDatabase.SaveAssets();
            return $"asker: yurume={w.speed:F2}m/s faz={w.phase:F2} | " + string.Join(" ", runs.Select((x, i) => $"{(WeaponHolder.RunCarry)i}:{x.c.name}={x.g.speed:F2}m/s x{4.2f / Mathf.Max(0.1f, x.g.speed):F2} faz={x.g.phase:F2}"));
        }

        // Pozu tutan ama hizi tutmayan dongulerde (ayak/el dikis karesinde 5 cm sicriyor) dikis cevresi yumusatilir
        static readonly string[] RoughSeams = { "Zombie_Run2_Loop", "Zombie_Run3_Loop" };

        /// <summary>
        /// Dongunun dikisini yumusatir: klibin kopyasi (.anim, Mixamo klasorunde, git disi) dikise yakin karelerde dairesel
        /// suzgecten gecer; diger kareler aynen kalir. Dogrusal ilerleme (kok yolu) korunur. Kaynak FBX'e dokunmaz.
        /// </summary>
        static AnimationClip Smooth(AnimationClip src)
        {
            if (src == null || !RoughSeams.Contains(src.name)) return src;
            string path = Dir + "Mixamo/" + src.name + "_Smooth.anim";
            var dst = AssetDatabase.LoadAssetAtPath<AnimationClip>(path);
            bool fresh = dst == null;
            if (fresh) dst = new AnimationClip { name = src.name + "_Smooth" }; else dst.ClearCurves();
            dst.frameRate = src.frameRate;
            const int Sub = 2, Reach = 4 * Sub;                       // 60 ornek/s, dikisin iki yaninda 4'er kare
            int n = Mathf.RoundToInt(src.length * src.frameRate) * Sub;
            foreach (var b in AnimationUtility.GetCurveBindings(src))
            {
                var c = AnimationUtility.GetEditorCurve(src, b);
                float first = c.Evaluate(0f), drift = c.Evaluate(src.length) - first;
                var v = new float[n];
                for (int i = 0; i < n; i++) v[i] = c.Evaluate(src.length * i / n) - drift * i / n;
                var o = (float[])v.Clone();
                for (int i = -Reach; i <= Reach; i++)
                {
                    float sum = 0f, total = 0f;
                    for (int j = -Reach; j <= Reach; j++) { float g = Mathf.Exp(-j * j / (2f * 3f * 3f)); sum += v[(i + j + 2 * n) % n] * g; total += g; }
                    int at = (i + n) % n;
                    o[at] = Mathf.Lerp(v[at], sum / total, Mathf.SmoothStep(1f, 0f, Mathf.Abs(i) / (float)Reach));
                }
                var keys = new Keyframe[n + 1];
                for (int i = 0; i <= n; i++)
                {
                    float slope = ((o[(i + 1) % n] - o[(i - 1 + n) % n]) * 0.5f * n + drift) / src.length;
                    keys[i] = new Keyframe(src.length * i / n, o[i % n] + drift * i / n, slope, slope);
                }
                AnimationUtility.SetEditorCurve(dst, b, new AnimationCurve(keys));
            }
            AnimationUtility.SetAnimationClipSettings(dst, AnimationUtility.GetAnimationClipSettings(src));
            if (fresh) AssetDatabase.CreateAsset(dst, path); else EditorUtility.SetDirty(dst);
            return dst;
        }

        /// <summary>StandToCrouch_Rev.anim, CrouchToStand'in ters kopyasidir: kaynak yeniden iceri alininca icerigi yerinde yenilenir (kimlik degismez).</summary>
        static void RefreshReverse()
        {
            var src = Clip("Mixamo/CrouchToStand.fbx");
            var dst = AssetDatabase.LoadAssetAtPath<AnimationClip>(Dir + "Mixamo/StandToCrouch_Rev.anim");
            if (src == null || dst == null) return;
            dst.ClearCurves();
            foreach (var b in AnimationUtility.GetCurveBindings(src))
            {
                var k = AnimationUtility.GetEditorCurve(src, b).keys;
                AnimationUtility.SetEditorCurve(dst, b, new AnimationCurve(k.Reverse().Select(o => new Keyframe(src.length - o.time, o.value, -o.outTangent, -o.inTangent)).ToArray()));
            }
            var set = AnimationUtility.GetAnimationClipSettings(src); set.loopTime = false;
            AnimationUtility.SetAnimationClipSettings(dst, set);
            EditorUtility.SetDirty(dst);
        }

        // ------------------------------------------------------------------ zombi
        public static string Zombies()
        {
            var ctrl = AssetDatabase.LoadAssetAtPath<AnimatorController>(Dir + "AC_Zombie.controller");
            AnimationClip idle = Clip("Mixamo/Zombie_Idle_Loop.fbx"), walk = Clip("Mixamo/Zombie_Walk_Loop.fbx");
            var runs = new List<(AnimationClip c, Gauge g)>();
            for (int k = 1; k < 10; k++) { var c = Smooth(Clip(k == 1 ? "Mixamo/Zombie_Run_Loop.fbx" : $"Mixamo/Zombie_Run{k}_Loop.fbx")); if (c != null) runs.Add((c, Probe(c, ZombieRig))); }
            if (ctrl == null || Loco(ctrl) == null || idle == null || walk == null || runs.Count == 0) return "zombi: Mixamo klipleri yok, agac degismedi";
            // diklikten egiklige sirali: emekleyen (en sonda) en egik kosucunun yanindadir, ayaga kalkarken ona karisir
            runs = runs.OrderBy(r => r.g.lean).ToList();
            Param(ctrl, "RunStyle");
            var w = Probe(walk, ZombieRig);
            var tree = (BlendTree)Loco(ctrl).motion;
            tree.children = new[]
            {
                new ChildMotion { motion = idle, threshold = 0f, timeScale = 1f },
                At(walk, w, ZombieWalkAt, w.phase),
                new ChildMotion { motion = Styles(ctrl, "RunStyles", runs.Select(r => new ChildMotion { motion = r.c, timeScale = 1f, cycleOffset = At(r.c, r.g, 1f, w.phase).cycleOffset })), threshold = ZombieRunAt, timeScale = 1f },
            };
            FootIK(ctrl, "Locomotion", "Attack", "Hit");
            foreach (var t in Loco(ctrl).transitions) { t.duration = t.destinationState != null && t.destinationState.name == "Attack" ? 0.2f : 0.12f; EditorUtility.SetDirty(t); }
            EditorUtility.SetDirty(tree); EditorUtility.SetDirty(ctrl);
            foreach (var g in AssetDatabase.FindAssets("Zombie_ t:Prefab", new[] { "Assets/Prefabs/Units" }))
            {
                string p = AssetDatabase.GUIDToAssetPath(g); var root = PrefabUtility.LoadPrefabContents(p);
                var an = root.GetComponentInChildren<Animator>();
                // hizlar olcum modelinden bu modelin boyuna (humanScale) cevrilir
                float scale = an != null && an.isHuman ? an.humanScale / RigScale() : 1f;
                foreach (var z in root.GetComponentsInChildren<ZombieGait>(true))
                {
                    z.idleTime = idle.length;
                    z.walkTime = walk.length * w.speed / ZombieWalkAt; z.walkStep = walk.length * w.speed * scale;
                    z.walkAt = ZombieWalkAt; z.runAt = ZombieRunAt;
                    z.stancePhase = w.phase;
                    z.runs = runs.Select(r => new ZombieGait.RunClip
                    { name = r.c.name, speed = r.g.speed * scale, time = r.c.length, strides = r.g.strides, lean = r.g.lean, crawl = r.g.head < 0.8f }).ToArray();
                }
                PrefabUtility.SaveAsPrefabAsset(root, p); PrefabUtility.UnloadPrefabContents(root);
            }
            AssetDatabase.SaveAssets();
            return $"zombi: yurume={w.speed:F2}m/s faz={w.phase:F2} | " + string.Join(" ", runs.Select(r => $"{r.c.name}={r.g.speed:F2}m/s egim={r.g.lean:F0} adim={r.g.strides} faz={r.g.phase:F2}{(r.g.head < 0.8f ? " EMEKLER" : "")}"));
        }

        static float RigScale()
        {
            var a = AssetDatabase.LoadAssetAtPath<GameObject>(ZombieRig).GetComponentInChildren<Animator>();
            return a != null && a.isHuman ? a.humanScale : 1f;
        }
    }
}
