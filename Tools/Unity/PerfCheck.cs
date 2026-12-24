// Gorsel katmanin maliyeti (Play modunda, ~12 s): gorseller acik / kapali ortalama kare suresi.
//   unity command script run --file Tools/Unity/PerfCheck.cs --entry PerfCheck.Run --timeout 60
using System.Linq;
using System.Threading.Tasks;
using HordeDefence.Visuals;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering.Universal;

public static class PerfCheck
{
    public static async Task<string> Run()
    {
        int vs = QualitySettings.vSyncCount, cap = Application.targetFrameRate;
        QualitySettings.vSyncCount = 0; Application.targetFrameRate = -1;
        var vis = GameObject.Find("Visuals");
        var rd = AssetDatabase.LoadAssetAtPath<UniversalRendererData>("Assets/Settings/PC_Renderer.asset");
        var vl = rd.rendererFeatures.OfType<VolumetricLightFeature>().First();
        string r = $"{Screen.width}x{Screen.height} {SystemInfo.graphicsDeviceName}\n";
        try
        {
            r += "hepsi acik      " + await Measure();
            vl.SetActive(false); r += "sis kapali      " + await Measure(); vl.SetActive(true);
            vis.GetComponentInChildren<InstancedFoliage>().enabled = false; r += "bitki kapali    " + await Measure();
            vis.SetActive(false); vl.SetActive(false); r += "Visuals+sis kapali " + await Measure();
        }
        finally
        {
            vis.SetActive(true); vis.GetComponentInChildren<InstancedFoliage>().enabled = true; vl.SetActive(true);
            QualitySettings.vSyncCount = vs; Application.targetFrameRate = cap;
        }
        return r;
    }

    static async Task<string> Measure()
    {
        for (int i = 0; i < 20; i++) await Awaitable.NextFrameAsync();
        var ft = new FrameTiming[1]; double cpu = 0, gpu = 0; int n = 0, f0 = Time.frameCount; float t0 = Time.realtimeSinceStartup;
        while (Time.realtimeSinceStartup - t0 < 2.5f)
        {
            FrameTimingManager.CaptureFrameTimings();
            if (FrameTimingManager.GetLatestTimings(1, ft) > 0) { cpu += ft[0].cpuMainThreadFrameTime; gpu += ft[0].gpuFrameTime; n++; }
            await Awaitable.NextFrameAsync();
        }
        float ms = (Time.realtimeSinceStartup - t0) * 1000f / (Time.frameCount - f0);
        return $"kare {ms:F1} ms ({1000f / ms:F0} fps), CPU {cpu / System.Math.Max(n, 1):F1}, GPU {gpu / System.Math.Max(n, 1):F1}\n";
    }
}
