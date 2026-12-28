// Secili / uzerine gelinen bina: once maske (0.5 = uzerinde, 1 = secili; G = gorunen kisim), sonra acik mavi kenar, hale ve saydam dolgu.
Shader "Hidden/HordeDefence/Highlight"
{
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        ZWrite Off ZTest Always
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
        struct MV { float4 pos : SV_POSITION; };
        MV MaskVert(float3 p : POSITION) { MV o; o.pos = TransformObjectToHClip(p); return o; }
        half2 Mask(float4 pos, half level)
        {
            float scene = LinearEyeDepth(SampleSceneDepth(pos.xy / _ScaledScreenParams.xy), _ZBufferParams);
            float own = LinearEyeDepth(pos.z, _ZBufferParams);
            return half2(level, own < scene + 0.25 ? level : 0);
        }
        ENDHLSL
        Pass
        {
            Name "MaskHover" Cull Off Blend One One BlendOp Max
            HLSLPROGRAM
            #pragma vertex MaskVert
            #pragma fragment Frag
            half2 Frag(MV i) : SV_Target { return Mask(i.pos, 0.5); }
            ENDHLSL
        }
        Pass
        {
            Name "MaskSelected" Cull Off Blend One One BlendOp Max
            HLSLPROGRAM
            #pragma vertex MaskVert
            #pragma fragment Frag
            half2 Frag(MV i) : SV_Target { return Mask(i.pos, 1); }
            ENDHLSL
        }
        Pass
        {
            Name "Composite" Cull Off Blend One OneMinusSrcAlpha
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"
            half4 _HLColor;   // rgb: renk, a: dolgu
            half Ring(float2 uv, float r)
            {
                float2 px = _BlitTexture_TexelSize.xy * r; half m = 0;
                [unroll] for (int k = 0; k < 12; k++) { float a = k * 0.5236; m = max(m, SAMPLE_TEXTURE2D_X_LOD(_BlitTexture, sampler_LinearClamp, uv + float2(cos(a), sin(a)) * px, 0).g); }
                return m;
            }
            half4 Frag(Varyings i) : SV_Target
            {
                float s = _ScaledScreenParams.y / 1080.0; float2 uv = i.texcoord;
                half2 c = SAMPLE_TEXTURE2D_X_LOD(_BlitTexture, sampler_LinearClamp, uv, 0).rg;
                half pulse = 0.85 + 0.15 * sin(_Time.y * 3.2);
                half edge = saturate(Ring(uv, 2.2 * s) - c.g);
                half glow = saturate(Ring(uv, 5 * s) - c.g) * 0.35 + saturate(Ring(uv, 9 * s) - c.g) * 0.2;
                half fill = c.g * _HLColor.a * pulse;
                half a = saturate(max(edge, glow * pulse) + fill);
                return half4(_HLColor.rgb * a, a * 0.75);
            }
            ENDHLSL
        }
    }
}
