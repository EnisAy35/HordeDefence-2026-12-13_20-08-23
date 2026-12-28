// Bina dikerken yerdeki izgara: bos hucre acik mavi, dolu hucre kirmizi; imlecin cevresinde belirgin.
Shader "HordeDefence/BuildGrid"
{
    Properties { _Mask ("Dolu hucreler", 2D) = "black" {} _Area ("x, z, en, boy (m)", Vector) = (-10,9,20,36) _Focus ("imlec (x, z), yaricap", Vector) = (0,0,9,0) _Alpha ("Alpha", Float) = 1 }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "Queue" = "Transparent-10" "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Blend SrcAlpha OneMinusSrcAlpha ZWrite Off Cull Off Offset -2, -2
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(_Mask); SAMPLER(sampler_Mask);
            CBUFFER_START(UnityPerMaterial) float4 _Area, _Focus; float _Alpha; CBUFFER_END
            struct V { float4 pos : SV_POSITION; float3 w : TEXCOORD0; };
            V vert(float3 p : POSITION) { V o; o.w = TransformObjectToWorld(p); o.pos = TransformWorldToHClip(o.w); return o; }
            half4 frag(V i) : SV_Target
            {
                float2 m = i.w.xz - _Area.xy, uv = m / _Area.zw; if (any(uv < 0) || any(uv > 1)) discard;
                half busy = SAMPLE_TEXTURE2D(_Mask, sampler_Mask, uv).r;
                float2 g = abs(frac(m - 0.5) - 0.5), fw = fwidth(m); half ln = saturate(1 - min(g.x / (fw.x * 1.2 + 0.012), g.y / (fw.y * 1.2 + 0.012)));
                float2 e = min(m, _Area.zw - m); half border = step(min(e.x, e.y), 0.07);
                half near = saturate(1 - distance(i.w.xz, _Focus.xy) / _Focus.z);
                half3 c = lerp(half3(0.35, 0.8, 1.15), half3(1.1, 0.2, 0.12), busy);
                half a = lerp(0.05, 0.16, busy) + ln * lerp(0.1, 0.45, near) + border * 0.6;
                return half4(c, saturate(a * (0.55 + 0.6 * near) * _Alpha));
            }
            ENDHLSL
        }
    }
}
