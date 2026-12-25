// Penceredeki insan. Binalarin ici dolu: kisi camin ARKASINDA durur ama yalniz pencere dikdortgeninden gorunur (bakis isini cam duzlemiyle kesistirilir),
// derinligi camin hemen onune yazilir. Boylece gercek oda olmadan her pencereye konabilir; pencere citalari yine onunde kalir.
Shader "HordeDefence/WindowPerson"
{
    Properties
    {
        [MainTexture] _BaseMap("Albedo", 2D) = "white" {}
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
            TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap);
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
                half3 a = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uvFog.xy).rgb;
                Light l = GetMainLight();
                half3 c = SampleSH(n) + l.color * saturate(dot(n, l.direction)) * .5;
                // odanin sicak isigi: arkadan ve ustten, kenarlari aydinlatir
                c += _RoomLight.rgb * (.35 + .65 * saturate(dot(n, normalize(float3(0, .9, 0) - N * .35))));
                InputData inputData = HDInput(i, n);
            #if defined(_ADDITIONAL_LIGHTS)
                uint count = GetAdditionalLightsCount();
                LIGHT_LOOP_BEGIN(count)
                    Light e = GetAdditionalLight(lightIndex, i.positionWS);
                    c += e.color * (e.distanceAttenuation * saturate(dot(n, e.direction)));
                LIGHT_LOOP_END
            #endif
                return half4(MixFog(a * c, inputData.fogCoord), 1);
            }
            ENDHLSL
        }
    }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}
