using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.Universal;

namespace HordeDefence.Visuals
{
    /// <summary>
    /// Hacimsel isik (URP'de hazir yok): sis katmaninda isin yurutur; gunes golge haritasindan huzmeler,
    /// sokak lambasi / projektor / namlu alevi icin isik konileri. PC_Renderer'a eklenir.
    /// </summary>
    public class VolumetricLightFeature : ScriptableRendererFeature
    {
        [System.Serializable]
        public class Settings
        {
            [Range(0f, 0.2f)] public float density = 0.02f;
            [Tooltip("Sisin 1/e'ye dustugu yukseklik (m)")] public float heightFalloff = 7f;
            [Tooltip("Bu yuksekligin ustunde sis yok (m)")] public float ceiling = 26f;
            public float maxDistance = 140f;
            [Range(0f, 4f)] public float sun = 0.6f;
            [Range(0f, 8f)] public float lights = 1.5f;
            [Range(0f, 0.95f)] public float anisotropy = 0.55f;
            [Range(0f, 1f)] public float noise = 0.6f;
            [ColorUsage(false, true)] public Color ambient = new Color(0.05f, 0.06f, 0.08f);
            [Range(8, 64)] public int steps = 28;
            [Range(1, 4)] public int downsample = 2;
        }

        public Settings settings = new Settings();
        public Shader shader;
        Material material;
        Pass pass;

        public override void Create()
        {
            pass = new Pass { renderPassEvent = RenderPassEvent.BeforeRenderingPostProcessing };
        }

        public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData data)
        {
            var type = data.cameraData.cameraType;
            if (shader == null || (type != CameraType.Game && type != CameraType.SceneView)) return;
            if (data.cameraData.renderType == CameraRenderType.Overlay) return;
            if (material == null) material = CoreUtils.CreateEngineMaterial(shader);
            pass.Setup(material, settings);
            pass.ConfigureInput(ScriptableRenderPassInput.Depth);
            renderer.EnqueuePass(pass);
        }

        protected override void Dispose(bool disposing) => CoreUtils.Destroy(material);

        class Pass : ScriptableRenderPass
        {
            static readonly int ParamsId = Shader.PropertyToID("_VLParams"), ScatterId = Shader.PropertyToID("_VLScatter"),
                AmbientId = Shader.PropertyToID("_VLAmbient"), StepsId = Shader.PropertyToID("_VLSteps");
            Material mat;
            Settings s;

            class PassData { public Material mat; public TextureHandle src; public int pass; }

            public void Setup(Material m, Settings settings)
            {
                mat = m; s = settings;
                mat.SetVector(ParamsId, new Vector4(s.density, Mathf.Max(0.1f, s.heightFalloff), s.ceiling, s.maxDistance));
                mat.SetVector(ScatterId, new Vector4(s.sun, s.lights, s.anisotropy, s.noise));
                mat.SetVector(AmbientId, s.ambient);
                mat.SetFloat(StepsId, s.steps);
            }

            public override void RecordRenderGraph(RenderGraph graph, ContextContainer frame)
            {
                var res = frame.Get<UniversalResourceData>();
                if (!res.cameraDepthTexture.IsValid() || !res.activeColorTexture.IsValid()) return;
                var desc = graph.GetTextureDesc(res.activeColorTexture);
                desc.width = Mathf.Max(1, desc.width / s.downsample); desc.height = Mathf.Max(1, desc.height / s.downsample);
                desc.format = UnityEngine.Experimental.Rendering.GraphicsFormat.R16G16B16A16_SFloat;
                desc.msaaSamples = MSAASamples.None; desc.depthBufferBits = 0; desc.clearBuffer = false;
                desc.filterMode = FilterMode.Bilinear;
                desc.name = "_VolumetricA"; var a = graph.CreateTexture(desc);
                desc.name = "_VolumetricB"; var b = graph.CreateTexture(desc);
                Draw(graph, res, "Volumetric March", TextureHandle.nullHandle, a, 0);
                Draw(graph, res, "Volumetric BlurH", a, b, 1);
                Draw(graph, res, "Volumetric BlurV", b, a, 2);
                Draw(graph, res, "Volumetric Composite", a, res.activeColorTexture, 3);
            }

            void Draw(RenderGraph graph, UniversalResourceData res, string name, TextureHandle src, TextureHandle dst, int passIndex)
            {
                using var builder = graph.AddRasterRenderPass<PassData>(name, out var d);
                d.mat = mat; d.src = src; d.pass = passIndex;
                if (src.IsValid()) builder.UseTexture(src);
                builder.UseTexture(res.cameraDepthTexture);
                if (passIndex == 0) builder.UseAllGlobalTextures(true);   // golge haritalari
                builder.SetRenderAttachment(dst, 0, passIndex == 3 ? AccessFlags.ReadWrite : AccessFlags.WriteAll);
                builder.SetRenderFunc(static (PassData p, RasterGraphContext ctx) =>
                {
                    if (p.src.IsValid()) Blitter.BlitTexture(ctx.cmd, p.src, new Vector4(1, 1, 0, 0), p.mat, p.pass);
                    else Blitter.BlitTexture(ctx.cmd, new Vector4(1, 1, 0, 0), p.mat, p.pass);
                });
            }
        }
    }
}
