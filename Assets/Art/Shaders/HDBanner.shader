// Cepheden sarkan kumas afis: asagi indikce artan ruzgar salinimi, iki yuzlu, isik arkadan biraz gecer.
Shader "HordeDefence/Banner"
{
    Properties
    {
        [MainTexture] _BaseMap("Afis", 2D) = "white" {}
        [Normal] _BumpMap("Kumas kabartisi", 2D) = "bump" {}
        [MainColor] _BaseColor("Renk", Color) = (1,1,1,1)
        _Sway("Salinim (m, en altta)", Float) = .16
        _Glow("Projektor (okunur kalsin)", Range(0,1)) = .12
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        HLSLINCLUDE
        #define HD_WIND
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
        half4 _BaseColor; float4 _BaseMap_ST; float _Sway; half _Glow;
        CBUFFER_END
        TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap); TEXTURE2D(_BumpMap);
        #include "HDCommon.hlsl"
        void HDWind(inout float3 p, float3 o, half4 c)
        {
            float drop = saturate((o.y - p.y) / 7); float3 outDir = -normalize(UNITY_MATRIX_M._m02_m12_m22), side = normalize(UNITY_MATRIX_M._m00_m10_m20);
            float t = _Time.y + o.z * .7, x = dot(p - o, side);
            float w = sin(t * 1.3 + drop * 4 + x * .8) * .6 + sin(t * 2.7 - drop * 9 + x * 2.1) * .3 + .5;   // duvarin icine girmez: hep disari
            p += outDir * (w * _Sway * drop) + side * (sin(t * .9 + drop * 3) * _Sway * .25 * drop);
        }
        ENDHLSL
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex HDVert
            #pragma fragment Frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Fog.hlsl"
            #pragma multi_compile_instancing
            half4 Frag(HDVaryings i, bool front : SV_IsFrontFace) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                float3 n = normalize(i.normalWS) * (front ? 1 : -1);
                // teget: afisin yerel X ve Y ekseni
                float3 b = UnpackNormal(SAMPLE_TEXTURE2D(_BumpMap, sampler_BaseMap, i.uvFog.xy)), tx = normalize(UNITY_MATRIX_M._m00_m10_m20), ty = normalize(UNITY_MATRIX_M._m01_m11_m21);
                n = normalize(n * b.z + tx * b.x + ty * b.y);
                InputData d = HDInput(i, n);
                SurfaceData s = (SurfaceData)0;
                s.albedo = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uvFog.xy).rgb * _BaseColor.rgb;
                s.smoothness = .12; s.occlusion = 1; s.alpha = 1; s.normalTS = half3(0, 0, 1); s.emission = s.albedo * _Glow;
                half4 c = UniversalFragmentPBR(d, s);
                return half4(MixFog(c.rgb, d.fogCoord), 1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On ColorMask 0 Cull Off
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
            ZWrite On ColorMask R Cull Off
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
            ZWrite On Cull Off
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
