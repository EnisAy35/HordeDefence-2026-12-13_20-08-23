// Cevre PBR: triplanar albedo/normal/maske (olcekli kutularda esnemez), makro leke, yosun, kir, su birikintisi.
Shader "HordeDefence/Environment"
{
    Properties
    {
        [MainColor] _BaseColor("Renk", Color) = (.5,.5,.5,1)
        [NoScaleOffset] _AlbedoTex("Albedo carpani", 2D) = "gray" {}
        [NoScaleOffset][Normal] _NormalTex("Normal", 2D) = "bump" {}
        [NoScaleOffset] _MaskTex("AO / Puruzsuzluk / Yukseklik", 2D) = "gray" {}
        _TileSize("Doku boyu (m)", Float) = 2
        _NormalStrength("Normal siddeti", Range(0,3)) = 1
        _Smoothness("Puruzsuzluk", Range(0,1)) = .3
        _Metallic("Metallik", Range(0,1)) = 0
        _Macro("Makro leke", Range(0,1)) = .35
        _Grime("Zemine yakin kir", Range(0,1)) = 0
        _Moss("Yosun", Range(0,1)) = 0
        _Wet("Su birikintisi", Range(0,1)) = 0
        [NoScaleOffset] _NoiseTex("Procedural noise (R fBm, G sirt, B hucre, A ince)", 2D) = "gray" {}
        _Vary("Genis noise degisimi", Range(0,1)) = 0
        _Ripple("Birikinti dalgasi", Range(0,1)) = 0
        [Toggle] _ObjectSpace("Nesne uzayi (hareketli / donuk)", Float) = 0
        _Fade("Saydamlik (noktali; altinda asker varken)", Range(0,1)) = 0
        [HDR] _EmissionColor("Isima", Color) = (0,0,0,0)
        [Enum(UnityEngine.Rendering.CullMode)] _Cull("Cull", Float) = 2
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
        half4 _BaseColor, _EmissionColor;
        float _TileSize, _ObjectSpace, _Cull;
        half _NormalStrength, _Smoothness, _Metallic, _Macro, _Grime, _Moss, _Wet, _Vary, _Ripple, _Fade;
        CBUFFER_END
        TEXTURE2D(_AlbedoTex); TEXTURE2D(_NormalTex); TEXTURE2D(_MaskTex); TEXTURE2D(_NoiseTex);
        SAMPLER(sampler_AlbedoTex);
        #include "HDCommon.hlsl"
        #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Random.hlsl"
        void HDFade(float4 cs) { if (_Fade > 0) clip(InterleavedGradientNoise(cs.xy, 0) - _Fade); }
        half4 HDFadeDepth(HDVaryings i) : SV_Target { HDFade(i.positionCS); return 0; }
        half4 HDFadeNormals(HDVaryings i, bool front : SV_IsFrontFace) : SV_Target { HDFade(i.positionCS); return HDDepthNormalsFrag(i, front); }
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
            #define TRI(tex, p, w) (SAMPLE_TEXTURE2D(tex, sampler_AlbedoTex, (p).zy) * (w).x + SAMPLE_TEXTURE2D(tex, sampler_AlbedoTex, (p).xz) * (w).y + SAMPLE_TEXTURE2D(tex, sampler_AlbedoTex, (p).xy) * (w).z)

            // bulanik mip: catlak ve tas ayrintisi degil, yalniz genis lekeler
            half MACRO(float3 p, float3 w)
            {
                half3 a = half3(SAMPLE_TEXTURE2D_LOD(_MaskTex, sampler_AlbedoTex, p.zy, 4.5).b, SAMPLE_TEXTURE2D_LOD(_MaskTex, sampler_AlbedoTex, p.xz, 4.5).b, SAMPLE_TEXTURE2D_LOD(_MaskTex, sampler_AlbedoTex, p.xy, 4.5).b);
                return saturate((dot(a, w) - .5) * 1.7 + .5);
            }

            float Wave(float2 q) { return SAMPLE_TEXTURE2D_LOD(_NoiseTex, sampler_AlbedoTex, q * .23 + _Time.y * float2(.016, .010), 3).r + SAMPLE_TEXTURE2D_LOD(_NoiseTex, sampler_AlbedoTex, q * .41 - _Time.y * float2(.013, .020), 3).r; }

            half4 Frag(HDVaryings i, bool front : SV_IsFrontFace) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i); HDFade(i.positionCS);
                float3 nWS = normalize(i.normalWS) * (front ? 1 : -1);
                float3x3 R = float3x3(1, 0, 0, 0, 1, 0, 0, 0, 1);   // satirlar: doku uzayi eksenleri (dunya)
                float3 p = i.positionWS;
                if (_ObjectSpace > .5)
                {
                    float4x4 o2w = GetObjectToWorldMatrix();
                    R = float3x3(normalize(o2w._m00_m10_m20), normalize(o2w._m01_m11_m21), normalize(o2w._m02_m12_m22));
                    p = mul(R, i.positionWS - o2w._m03_m13_m23) + 3.7;
                }
                float3 n = mul(R, nWS);
                p /= _TileSize;
                float3 w = pow(abs(n), 6); w /= w.x + w.y + w.z;

                half3 tex = TRI(_AlbedoTex, p, w).rgb * 2;
                half3 mask = TRI(_MaskTex, p, w).rgb;
                // makro katman: ayni maskenin iki buyuk olcegi, doku tekrarini kirar
                half m1 = MACRO(p * .137 + .31, w), m2 = MACRO(p * .031 + .73, w);
                half macro = m1 * .5 + m2 * .5;
                half3 albedo = _BaseColor.rgb * tex * lerp(1, .45 + macro * 1.1, _Macro);

                // genis noise: 26 m ve 6 m olcekte acik-koyu, sicak-soguk ve yag lekesi; ustten bakinca tekduzeligi kirar
                half stain = 0;
                if (_Vary > 0)
                {
                    float3 g = _ObjectSpace > .5 ? p * _TileSize : i.positionWS;
                    half4 A = TRI(_NoiseTex, g * .038, w), B = TRI(_NoiseTex, g * .17 + .37, w);
                    half v = A.r * .55 + B.r * .45;
                    albedo *= lerp(1, .5 + v, _Vary);
                    albedo *= lerp(half3(1, 1, 1), lerp(half3(.90, .97, 1.10), half3(1.13, 1.0, .84), saturate(A.a * 1.6 - .3)), _Vary);
                    stain = smoothstep(.60, .78, B.g * .6 + A.g * .4) * saturate(nWS.y * 4 - 3) * _Vary;
                    albedo *= 1 - stain * .42;
                }

                half3 tx = UnpackNormalScale(SAMPLE_TEXTURE2D(_NormalTex, sampler_AlbedoTex, p.zy), _NormalStrength);
                half3 ty = UnpackNormalScale(SAMPLE_TEXTURE2D(_NormalTex, sampler_AlbedoTex, p.xz), _NormalStrength);
                half3 tz = UnpackNormalScale(SAMPLE_TEXTURE2D(_NormalTex, sampler_AlbedoTex, p.xy), _NormalStrength);
                float3 bumped = float3(n.x, tx.y + n.y, tx.x + n.z) * w.x + float3(ty.x + n.x, n.y, ty.y + n.z) * w.y + float3(tz.xy + n.xy, n.z) * w.z;
                half smooth = saturate(_Smoothness * mask.g * 2);

                // duvar dibi kiri: ilk 2,5 m, yukseklik gurultusuyle kirik sinir
                half wall = 1 - saturate(nWS.y);
                half dirt = saturate(1.15 - i.positionWS.y / (1.2 + macro * 2.6)) * wall * _Grime;
                albedo = lerp(albedo, albedo * half3(.42, .36, .29), dirt);
                // yosun: yukari bakan, oyuk ve nemli yerler
                half moss = smoothstep(.45, .62, macro + (.5 - mask.b) * .35 + nWS.y * .12) * saturate(nWS.y * 1.6 + .25) * _Moss;
                albedo = lerp(albedo, half3(.075, .1, .03) * (.5 + mask.b), moss);
                smooth *= 1 - moss * .8;
                // birikinti: yatay yuzeyin alcak yerleri; su yuzeyi duz ve parlak
                half wetA = saturate(nWS.y * 8 - 7) * _Wet;
                half low = m2 * .65 + m1 * .25 + mask.b * .1;
                half damp = (1 - smoothstep(.36, .47, low)) * wetA;
                half pool = (1 - smoothstep(.3, .35, low)) * wetA;
                albedo *= 1 - damp * .45;
                smooth = lerp(max(smooth, damp * .55), .95, pool);
                smooth = max(smooth, stain * .5);
                // puruzluluk cesitliligi: ayni yuzeyde asinmis-parlak ve tozlu-mat yerler (plastik gorunumu bozar)
                if (_Vary > 0) smooth = saturate(smooth * lerp(1, .45 + SAMPLE_TEXTURE2D(_NoiseTex, sampler_AlbedoTex, (w.y > .5 ? i.positionWS.xz : i.positionWS.xy + i.positionWS.zz) * .29).a * 1.15, _Vary * (1 - pool)));
                bumped = lerp(bumped, n, pool * .97);
                if (pool * _Ripple > .01)
                {
                    float2 q = i.positionWS.xz; float h = Wave(q);
                    bumped += mul(R, float3(h - Wave(q + float2(.06, 0)), 0, h - Wave(q + float2(0, .06)))) * (pool * _Ripple);
                }

                float3 normalWS = normalize(mul(normalize(bumped), R));
                InputData d = HDInput(i, normalWS);
                SurfaceData s = (SurfaceData)0;
                s.albedo = saturate(albedo); s.metallic = _Metallic * saturate(mask.g * 1.6) * (1 - pool);
                s.smoothness = smooth; s.occlusion = lerp(mask.r, 1, pool); s.alpha = 1;
                s.normalTS = half3(0, 0, 1); s.emission = _EmissionColor.rgb;
                half4 c = UniversalFragmentPBR(d, s);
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
            #pragma fragment HDFadeDepth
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
            #pragma fragment HDFadeNormals
            #pragma multi_compile_instancing
            #pragma multi_compile_fragment _ _GBUFFER_NORMALS_OCT
            ENDHLSL
        }
    }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}
