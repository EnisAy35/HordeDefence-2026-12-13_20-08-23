// Sabit acilardan ekran goruntusu (karsilastirma icin): Temp/Shots/<ad>.png
//   unity command script run --file Tools/Unity/Shots.cs --entry Shots.Rts   (ya da Shots.All)
using System.IO;
using HordeDefence.Visuals;
using UnityEngine;
using UnityEngine.Rendering.Universal;

public static class Shots
{
    static readonly (string n, Vector3 pivot, float yaw, float pitch, float dist)[] Views =
    {
        ("rts", new Vector3(0, 0, 4), 180, 52, 32), ("street", new Vector3(0, 0, -22), 180, 28, 30), ("low", new Vector3(3, 1.2f, -12), 196, 9, 12),
        ("base", new Vector3(0, 0, 30), 8, 38, 34), ("side", new Vector3(-11, 3, -20), 250, 14, 18), ("units", new Vector3(0, 1f, 9), 20, 14, 5),
        ("flood", new Vector3(-11.4f, 7.6f, .6f), 215, 24, 5.5f), ("flood2", new Vector3(-12.9f, 7.6f, 1.9f), 20, 12, 4.5f), ("gate", new Vector3(-2.2f, .4f, -1.8f), 335, 38, 8), ("far", new Vector3(0, 0, -20), 180, 45, 60), ("zombie", new Vector3(-5, 1.1f, -24), 25, 8, 4),
    };

    public static string All() { foreach (var v in Views) Take(v.n); return Path.GetFullPath("Temp/Shots"); }
    public static string Rts() => Take("rts");
    public static string Main() { Take("rts"); Take("street"); return Take("low"); }

    public static string Gate() => Take("gate");
    public static string Flood() { Take("flood"); Take("flood2"); Take("rts"); return Take("side"); }

    static string Take(string name)
    {
        foreach (var v in Views)
        {
            if (v.n != name) continue;
            var src = Camera.main; var go = new GameObject("~shot") { hideFlags = HideFlags.HideAndDontSave };
            var cam = go.AddComponent<Camera>(); cam.CopyFrom(src); cam.enabled = false;
            var a = src.GetUniversalAdditionalCameraData(); var b = cam.GetUniversalAdditionalCameraData();
            b.renderPostProcessing = true; b.antialiasing = a.antialiasing; b.antialiasingQuality = a.antialiasingQuality;
            var rot = Quaternion.Euler(v.pitch, v.yaw, 0); cam.transform.SetPositionAndRotation(v.pivot - rot * Vector3.forward * v.dist, rot);
            var rt = new RenderTexture(1600, 900, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB); cam.targetTexture = rt;
            foreach (var f in Object.FindObjectsByType<InstancedFoliage>()) f.Submit();
            foreach (var p in Object.FindObjectsByType<ParticleSystem>()) if (!Application.isPlaying) p.Simulate(6f, false, true);
            cam.Render();
            var old = RenderTexture.active; RenderTexture.active = rt;
            var t = new Texture2D(1600, 900, TextureFormat.RGB24, false); t.ReadPixels(new Rect(0, 0, 1600, 900), 0, 0); t.Apply();
            RenderTexture.active = old; cam.targetTexture = null;
            Directory.CreateDirectory("Temp/Shots"); File.WriteAllBytes($"Temp/Shots/{name}.png", t.EncodeToPNG());
            Object.DestroyImmediate(t); Object.DestroyImmediate(rt); Object.DestroyImmediate(go);
        }
        return Path.GetFullPath($"Temp/Shots/{name}.png");
    }
}
