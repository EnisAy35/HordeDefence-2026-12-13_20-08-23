// Penceredeki insan. Binalarin ici dolu: kisi camin ARKASINDA durur ama yalniz pencere dikdortgeninden gorunur (bakis isini cam duzlemiyle kesistirilir),
// derinligi camin hemen onune yazilir. Boylece gercek oda olmadan her pencereye konabilir; pencere citalari yine onunde kalir.
Shader "HordeDefence/WindowPerson"
{
    Properties
    {
        [MainTexture] _BaseMap("Albedo", 2D) = "white" {}
        [NoScaleOffset] [Normal] _BumpMap("Normal", 2D) = "bump" {}
        [NoScaleOffset] _MaskMap("Maske (G: ortam golgesi, A: puruzsuzluk)", 2D) = "white" {}
        [HDR] _RoomLight("Oda isigi", Color) = (.9,.6,.34,1)
        [PerRendererData] _WinCenter("Merkez", Vector) = (0,0,0,0)
        [PerRendererData] _WinNormal("Disari", Vector) = (0,0,0,0)
        [PerRendererData] _WinRight("Sag (w: yari en)", Vector) = (1,0,0,0)
        [PerRendererData] _WinHalfH("Yari boy", Float) = 1
    }
    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull Off ZWrite On ZTest LEqual
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex HDVert
            #pragma fragment Frag
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Fog.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST, _WinCenter, _WinNormal, _WinRight; half4 _RoomLight; float _WinHalfH;
            CBUFFER_END
            TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap); TEXTURE2D(_BumpMap); TEXTURE2D(_MaskMap);
            #include "HDCommon.hlsl"
            half4 Frag(HDVaryings i, bool front : SV_IsFrontFace, out float depth : SV_Depth) : SV_Target
            {
                float3 N = _WinNormal.xyz, p = i.positionWS; float behind = dot(p - _WinCenter.xyz, N);
                float3 at = p;
                if (dot(N, N) > .5 && behind < 0)
                {
                    float3 ray = p - _WorldSpaceCameraPos; float k = dot(ray, N);
                    clip(-k - 1e-4);
                    float3 h = _WorldSpaceCameraPos + ray * (dot(_WinCenter.xyz - _WorldSpaceCameraPos, N) / k);
                    float3 q = h - _WinCenter.xyz;
                    clip(float2(_WinRight.w - abs(dot(q, _WinRight.xyz)), _WinHalfH - abs(q.y)));
                    at = h + N * (.045 + max(behind, -1.2) * .02);
                }
                float4 cs = TransformWorldToHClip(at); depth = cs.z / cs.w;
                float3 n = normalize(i.normalWS) * (front ? 1 : -1);
                float2 uv = i.uvFog.xy; half3 a = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, uv).rgb; half4 m = SAMPLE_TEXTURE2D(_MaskMap, sampler_BaseMap, uv);
                // teget ekran turevlerinden: modelin teget verisi gerekmez
                float3 dp1 = ddx(p), dp2 = ddy(p); float2 d1 = ddx(uv), d2 = ddy(uv); float3 c1 = cross(dp2, n), c2 = cross(n, dp1);
                float3 T = c1 * d1.x + c2 * d2.x, B = c1 * d1.y + c2 * d2.y; float k2 = rsqrt(max(1e-20, max(dot(T, T), dot(B, B))));
                half3 t = UnpackNormal(SAMPLE_TEXTURE2D(_BumpMap, sampler_BaseMap, uv)); float sgn = dot(cross(dp1, dp2), n) < 0 ? -1 : 1;
                n = normalize(T * (k2 * sgn * t.x) + B * (k2 * sgn * t.y) + n * t.z);
                Light l = GetMainLight();
                half3 c = SampleSH(n) * m.g + l.color * saturate(dot(n, l.direction)) * .5;
                // odanin sicak isigi: arkadan ve ustten, kenarlari aydinlatir
                c += _RoomLight.rgb * lerp(.45, 1, m.g) * (.35 + .65 * saturate(dot(n, normalize(float3(0, .9, 0) - N * .35))));
                half3 V = normalize(_WorldSpaceCameraPos - p), H = normalize(V + normalize(float3(0, .9, 0) - N * .35)); half3 spec = _RoomLight.rgb * (pow(saturate(dot(n, H)), exp2(2 + 7 * m.a)) * m.a * m.g * .35);
                InputData inputData = HDInput(i, n);
            #if defined(_ADDITIONAL_LIGHTS)
                uint count = GetAdditionalLightsCount();
                LIGHT_LOOP_BEGIN(count)
                    Light e = GetAdditionalLight(lightIndex, i.positionWS);
                    c += e.color * (e.distanceAttenuation * saturate(dot(n, e.direction)));
                LIGHT_LOOP_END
            #endif
                return half4(MixFog(a * c + spec, inputData.fogCoord), 1);
            }
            ENDHLSL
        }
    }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}
