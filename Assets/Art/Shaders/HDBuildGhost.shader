// Dikilecek binanin saydam onizlemesi: kenarlari parlak, ince tarama cizgili.
Shader "HordeDefence/BuildGhost"
{
    Properties { [HDR] _Color ("Renk", Color) = (0.35,0.85,1.3,0.3) }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "Queue" = "Transparent" "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            ZWrite On ColorMask 0
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            CBUFFER_START(UnityPerMaterial) half4 _Color; CBUFFER_END
            float4 vert(float3 p : POSITION) : SV_POSITION { return TransformObjectToHClip(p); }
            half4 frag() : SV_Target { return 0; }
            ENDHLSL
        }
        Pass
        {
            Tags { "LightMode" = "UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha ZWrite Off ZTest LEqual
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            CBUFFER_START(UnityPerMaterial) half4 _Color; CBUFFER_END
            struct A { float3 p : POSITION; float3 n : NORMAL; };
            struct V { float4 pos : SV_POSITION; float3 w : TEXCOORD0; float3 n : TEXCOORD1; };
            V vert(A i) { V o; o.w = TransformObjectToWorld(i.p); o.pos = TransformWorldToHClip(o.w); o.n = TransformObjectToWorldNormal(i.n); return o; }
            half4 frag(V i) : SV_Target
            {
                half3 n = normalize(i.n), v = normalize(GetWorldSpaceViewDir(i.w)); half rim = pow(1 - saturate(abs(dot(n, v))), 2);
                half lit = 0.55 + 0.45 * saturate(dot(n, normalize(half3(0.4, 0.8, -0.3)))); half scan = 0.85 + 0.15 * sin(i.w.y * 14 - _Time.y * 4);
                return half4(_Color.rgb * (lit * scan + rim), saturate(_Color.a + rim * 0.5));
            }
            ENDHLSL
        }
    }
}
