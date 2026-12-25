// Asker/zombi: URP PBR + cilt alti sacilma (subsurface). _UseMaps=1: normal + maske dokusu (R=AO, G=puruzsuzluk, B=cilt, A=metal); 0: hepsi BaseColor'dan cikarilir.
Shader "HordeDefence/Character"
{
    Properties
    {
        [MainTexture] _BaseMap("Albedo", 2D) = "white" {}
        [MainColor] _BaseColor("Renk", Color) = (1,1,1,1)
        [Normal] _BumpMap("Normal", 2D) = "bump" {}
        _MaskMap("Maske (AO, puruzsuzluk, cilt, metal)", 2D) = "white" {}
        [Toggle] _UseMaps("Normal ve maske dokusu var", Float) = 0
        _Smoothness("Puruzsuzluk", Range(0,1)) = .2
        _Metallic("Metallik", Range(0,1)) = 0
        _Bump("Kumas kabartisi", Range(0,3)) = 1
        _SSSColor("Sacilma rengi", Color) = (.9,.22,.12,1)
        _SSS("Sacilma siddeti", Range(0,2)) = 1
        _Rim("Kenar isigi", Range(0,1)) = .25
        [Enum(UnityEngine.Rendering.CullMode)] _Cull("Cull", Float) = 2
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
        float4 _BaseMap_ST, _BaseMap_TexelSize;
        half4 _BaseColor, _SSSColor;
        half _Smoothness, _Metallic, _Bump, _SSS, _Rim, _UseMaps;
        float _Cull;
        CBUFFER_END
        TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap); TEXTURE2D(_BumpMap); TEXTURE2D(_MaskMap);
        #include "HDCommon.hlsl"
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
            half Lum(float2 uv) { return dot(SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, uv).rgb, half3(.3, .59, .11)); }

            // Sarmal aydinlatma (isik golge sinirindan icerir) + ince yerlerden arkadan gecen isik
            half3 Scatter(Light l, float3 n, float3 v)
            {
                half nl = dot(n, l.direction);
                half wrap = saturate((nl + .45) / 1.45) - saturate(nl);
                half through = pow(saturate(dot(v, -normalize(l.direction + n * .35))), 4) * .55;
                return l.color * (l.distanceAttenuation * lerp(.35, 1, l.shadowAttenuation)) * (max(wrap, 0) + through);
            }

            half4 Frag(HDVaryings i, bool front : SV_IsFrontFace) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                float2 uv = i.uvFog.xy * _BaseMap_ST.xy + _BaseMap_ST.zw;
                half3 a = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, uv).rgb;
                float3 n = normalize(i.normalWS) * (front ? 1 : -1);

                // kabarti: parlaklik turevi + ekran turevinden teget cercevesi (mesh'te teget gerekmez)
                float3 dpx = ddx(i.positionWS), dpy = ddy(i.positionWS);
                float2 dux = ddx(uv), duy = ddy(uv);
                float3 px = cross(dpy, n), py = cross(n, dpx);
                float3 T = px * dux.x + py * duy.x, B = px * dux.y + py * duy.y;
                float inv = rsqrt(max(max(dot(T, T), dot(B, B)), 1e-20)) * (dot(cross(dpx, dpy), n) < 0 ? -1 : 1);   // ddy yonu platforma gore degisir
                float2 e = _BaseMap_TexelSize.xy * 1.5;
                half h = Lum(uv);
                half2 g = clamp(half2(Lum(uv + float2(e.x, 0)) - h, Lum(uv + float2(0, e.y)) - h), -.12, .12) * _Bump * 5;
                float3 nl = n - (T * g.x + B * g.y) * inv;
                half3 nt = UnpackNormalScale(SAMPLE_TEXTURE2D(_BumpMap, sampler_BaseMap, uv), _Bump);
                float3 nm = n * nt.z + (T * nt.x + B * nt.y) * inv;
                n = normalize(lerp(nl, nm, _UseMaps));
                half4 mk = SAMPLE_TEXTURE2D(_MaskMap, sampler_BaseMap, uv);

                half mx = max(a.r, max(a.g, a.b)) + 1e-3;
                half lum = dot(a, half3(.3, .59, .11));
                half skin = smoothstep(.06, .16, (min(a.r, a.g) - a.b) / mx) * smoothstep(.17, .3, lum);
                half blood = smoothstep(2.0, 3.5, a.r / (a.g + .02)) * smoothstep(.35, .1, a.g);

                skin = lerp(skin, mk.b, _UseMaps);
                InputData d = HDInput(i, n);
                SurfaceData s = (SurfaceData)0;
                s.albedo = a * _BaseColor.rgb; s.metallic = lerp(_Metallic, mk.a, _UseMaps);
                s.smoothness = lerp(saturate(_Smoothness + skin * .22 + blood * .45), mk.g, _UseMaps); s.occlusion = lerp(1, mk.r, _UseMaps); s.alpha = 1; s.normalTS = half3(0, 0, 1);
                half4 c = UniversalFragmentPBR(d, s);

                Light m = GetMainLight(d.shadowCoord, d.positionWS, d.shadowMask);
                half3 sc = Scatter(m, n, d.viewDirectionWS);
                #if defined(_ADDITIONAL_LIGHTS)
                InputData inputData = d;
                uint count = GetAdditionalLightsCount();
                LIGHT_LOOP_BEGIN(count)
                    sc += Scatter(GetAdditionalLight(lightIndex, d.positionWS, d.shadowMask), n, d.viewDirectionWS);
                LIGHT_LOOP_END
                #endif
                c.rgb += sc * s.albedo * _SSSColor.rgb * (_SSS * skin);
                // kenar isigi: RTS mesafesinde birim silueti zeminden ayrilsin
                half rim = pow(1 - saturate(dot(n, d.viewDirectionWS)), 3) * _Rim * saturate(n.y * .5 + .6);
                c.rgb += rim * (d.bakedGI + m.color * m.shadowAttenuation * .25) * (s.albedo + .08);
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
