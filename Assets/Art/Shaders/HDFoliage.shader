// Instanced bitki: kose rengi = albedo, alfa = ruzgar agirligi. Yaprak alti gecirgenligi ve ornek basina renk farki.
Shader "HordeDefence/Foliage"
{
    Properties
    {
        [MainColor] _BaseColor("Renk", Color) = (1,1,1,1)
        _DryColor("Kuru ornek rengi", Color) = (1.5,1.15,.6,1)
        _Variation("Ornek renk farki", Range(0,1)) = .6
        _Smoothness("Puruzsuzluk", Range(0,1)) = .2
        _Translucency("Gecirgenlik", Range(0,2)) = .8
        _Wind("Ruzgar genligi (m)", Float) = .12
        [Enum(UnityEngine.Rendering.CullMode)] _Cull("Cull", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
        half4 _BaseColor, _DryColor;
        half _Variation, _Smoothness, _Translucency;
        float _Wind, _Cull;
        CBUFFER_END
        #define HD_WIND
        #include "HDCommon.hlsl"
        void HDWind(inout float3 p, float3 o, half4 color)
        {
            float t = _Time.y, gust = sin(dot(o.xz, float2(.11, .17)) - t * .9) * .5 + .5;
            float2 sway = float2(sin(t * 1.7 + o.x * 1.3 + o.z), cos(t * 1.3 + o.z * 1.1)) * .35 + float2(.9, .35) * gust;
            sway += sin(t * 7 + p.xz * 9) * .12;
            float k = color.a * color.a * _Wind;
            p.xz += sway * k; p.y -= dot(sway, sway) * k * .25;
        }
        ENDHLSL
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull [_Cull]
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex HDVert
            #pragma fragment Frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BLENDING
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BOX_PROJECTION
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_ATLAS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile_fragment _ _LIGHT_COOKIES
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Fog.hlsl"
            #pragma multi_compile_instancing
            half4 Frag(HDVaryings i) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                float3 o = UNITY_MATRIX_M._m03_m13_m23;
                half r = HDHash(o), r2 = HDHash(o.zxy + 3.1);
                float3 n = normalize(i.normalWS);   // normaller Blender'da yukari/disari bukuldu: arka yuzde cevirme
                InputData d = HDInput(i, n);
                SurfaceData s = (SurfaceData)0;
                half3 tint = lerp(half3(1, 1, 1), _DryColor.rgb, smoothstep(.35, 1, r) * _Variation) * lerp(1, .6 + r2 * .8, _Variation);
                s.albedo = saturate(i.color.rgb * _BaseColor.rgb * tint);
                s.smoothness = _Smoothness; s.occlusion = lerp(.45, 1, saturate(i.color.a * 1.5 + .2)); s.alpha = 1; s.normalTS = half3(0, 0, 1);
                half4 c = UniversalFragmentPBR(d, s);
                Light m = GetMainLight(d.shadowCoord, d.positionWS, d.shadowMask);
                half back = saturate(dot(-n, m.direction)) * .6 + pow(saturate(dot(d.viewDirectionWS, -m.direction)), 5);
                c.rgb += m.color * m.shadowAttenuation * back * s.albedo * half3(1, .95, .45) * _Translucency;
                c.rgb = MixFog(c.rgb, d.fogCoord);
                return half4(c.rgb, 1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On ZTest LEqual ColorMask 0 Cull [_Cull]
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex HDShadowVert
            #pragma fragment HDNullFrag
            #pragma multi_compile_instancing
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On ColorMask R Cull [_Cull]
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex HDVert
            #pragma fragment HDNullFrag
            #pragma multi_compile_instancing
            ENDHLSL
        }
        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On Cull [_Cull]
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex HDVert
            #pragma fragment HDDepthNormalsFrag
            #pragma multi_compile_instancing
            #pragma multi_compile_fragment _ _GBUFFER_NORMALS_OCT
            ENDHLSL
        }
    }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}
