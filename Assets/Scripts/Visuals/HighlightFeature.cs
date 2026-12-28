using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.Universal;

namespace HordeDefence.Visuals
{
    /// <summary>Hangi nesneler parliyor: secili (guclu) ve fare altinda (hafif).</summary>
    public static class Highlight
    {
        public static Renderer[] Selected, Hover;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { Selected = Hover = null; }
        public static bool Any => Has(Selected) || Has(Hover);
        static bool Has(Renderer[] a) => a != null && a.Length > 0;
    }

    /// <summary>Highlight listesindeki nesnelere acik mavi kenar, hale ve saydam dolgu cizer. Parlayan yoksa hic calismaz. PC_Renderer'a eklenir.</summary>
    public class HighlightFeature : ScriptableRendererFeature
    {
        [ColorUsage(false, true)] public Color color = new Color(0.45f, 0.95f, 1.6f);
        [Range(0f, 0.6f)] public float fill = 0.12f;
        public Shader shader;
        Material material;
        Pass pass;

        public override void Create() => pass = new Pass { renderPassEvent = RenderPassEvent.BeforeRenderingPostProcessing };

        public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData data)
        {
            if (shader == null || !Highlight.Any || data.cameraData.cameraType != CameraType.Game || data.cameraData.renderType == CameraRenderType.Overlay) return;
            if (material == null) material = CoreUtils.CreateEngineMaterial(shader);
            material.SetVector("_HLColor", new Vector4(color.r, color.g, color.b, fill));
            pass.mat = material; pass.ConfigureInput(ScriptableRenderPassInput.Depth);
            renderer.EnqueuePass(pass);
        }

        protected override void Dispose(bool disposing) => CoreUtils.Destroy(material);

        class Pass : ScriptableRenderPass
        {
            public Material mat;
            class Data { public Material mat; public TextureHandle src; }

            public override void RecordRenderGraph(RenderGraph graph, ContextContainer frame)
            {
                var res = frame.Get<UniversalResourceData>();
                if (!res.cameraDepthTexture.IsValid() || !res.activeColorTexture.IsValid()) return;
                var desc = graph.GetTextureDesc(res.activeColorTexture);
                desc.format = UnityEngine.Experimental.Rendering.GraphicsFormat.R8G8_UNorm; desc.msaaSamples = MSAASamples.None; desc.depthBufferBits = 0;
                desc.clearBuffer = true; desc.clearColor = Color.clear; desc.filterMode = FilterMode.Bilinear; desc.name = "_HighlightMask";
                var mask = graph.CreateTexture(desc);
                using (var b = graph.AddRasterRenderPass<Data>("Highlight Mask", out var d))
                {
                    d.mat = mat; b.UseTexture(res.cameraDepthTexture); b.SetRenderAttachment(mask, 0); b.AllowPassCulling(false);
                    b.SetRenderFunc(static (Data p, RasterGraphContext ctx) => { Draw(ctx.cmd, p.mat, Highlight.Hover, 0); Draw(ctx.cmd, p.mat, Highlight.Selected, 1); });
                }
                using (var b = graph.AddRasterRenderPass<Data>("Highlight Composite", out var d))
                {
                    d.mat = mat; d.src = mask; b.UseTexture(mask); b.SetRenderAttachment(res.activeColorTexture, 0, AccessFlags.ReadWrite);
                    b.SetRenderFunc(static (Data p, RasterGraphContext ctx) => Blitter.BlitTexture(ctx.cmd, p.src, new Vector4(1, 1, 0, 0), p.mat, 2));
                }
            }

            static readonly List<Material> mats = new List<Material>();
            static void Draw(RasterCommandBuffer cmd, Material m, Renderer[] list, int shaderPass)
            {
                if (list == null) return;
                foreach (var r in list)
                {
                    if (r == null || !r.enabled || !r.gameObject.activeInHierarchy) continue;
                    r.GetSharedMaterials(mats);
                    for (int i = 0; i < mats.Count; i++) cmd.DrawRenderer(r, m, i, shaderPass);
                }
            }
        }
    }
}
