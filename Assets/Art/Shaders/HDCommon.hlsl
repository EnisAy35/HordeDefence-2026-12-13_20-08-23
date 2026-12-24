#ifndef HD_COMMON_INCLUDED
#define HD_COMMON_INCLUDED
// HordeDefence shader'larinin ortak govdesi: tepe noktasi, golge, derinlik ve derinlik+normal gecisleri.
// Shader, bu dosyadan ONCE UnityPerMaterial blogunu tanimlar. HD_WIND: bitki salinimi (HDWind fonksiyonu shader'da).
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

struct HDAttributes
{
    float4 positionOS : POSITION;
    float3 normalOS   : NORMAL;
    float2 uv         : TEXCOORD0;
    half4  color      : COLOR;
    UNITY_VERTEX_INPUT_INSTANCE_ID
};

struct HDVaryings
{
    float4 positionCS : SV_POSITION;
    float3 positionWS : TEXCOORD0;
    float3 normalWS   : TEXCOORD1;
    float3 uvFog      : TEXCOORD2;
    half3  vertexSH   : TEXCOORD3;
    half4  color      : COLOR;
    UNITY_VERTEX_INPUT_INSTANCE_ID
};

float HDHash(float3 p) { p = frac(p * 0.3183099 + .1); p *= 17.0; return frac(p.x * p.y * p.z * (p.x + p.y + p.z)); }

#ifdef HD_WIND
void HDWind(inout float3 positionWS, float3 originWS, half4 color);
#endif

void HDTransform(HDAttributes v, out float3 positionWS, out float3 normalWS)
{
    positionWS = TransformObjectToWorld(v.positionOS.xyz);
    normalWS = TransformObjectToWorldNormal(v.normalOS);
#ifdef HD_WIND
    HDWind(positionWS, UNITY_MATRIX_M._m03_m13_m23, v.color);
#endif
}

HDVaryings HDVert(HDAttributes v)
{
    HDVaryings o = (HDVaryings)0;
    UNITY_SETUP_INSTANCE_ID(v);
    UNITY_TRANSFER_INSTANCE_ID(v, o);
    HDTransform(v, o.positionWS, o.normalWS);
    o.positionCS = TransformWorldToHClip(o.positionWS);
    o.uvFog = float3(v.uv, ComputeFogFactor(o.positionCS.z));
    o.vertexSH = SampleSHVertex(o.normalWS);
    o.color = v.color;
    return o;
}

InputData HDInput(HDVaryings i, float3 normalWS)
{
    InputData d = (InputData)0;
    d.positionWS = i.positionWS;
    d.positionCS = i.positionCS;
    d.normalWS = normalWS;
    d.viewDirectionWS = GetWorldSpaceNormalizeViewDir(i.positionWS);
    d.shadowCoord = TransformWorldToShadowCoord(i.positionWS);
    d.fogCoord = InitializeInputDataFog(float4(i.positionWS, 1), i.uvFog.z);
    d.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(i.positionCS);
    d.bakedGI = SampleSHPixel(i.vertexSH, normalWS);
    d.shadowMask = half4(1, 1, 1, 1);
    return d;
}

float3 _LightDirection;
float3 _LightPosition;

float4 HDShadowVert(HDAttributes v) : SV_POSITION
{
    UNITY_SETUP_INSTANCE_ID(v);
    float3 positionWS, normalWS;
    HDTransform(v, positionWS, normalWS);
#if _CASTING_PUNCTUAL_LIGHT_SHADOW
    float3 l = normalize(_LightPosition - positionWS);
#else
    float3 l = _LightDirection;
#endif
    return ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(positionWS, normalWS, l)));
}

half4 HDNullFrag() : SV_Target { return 0; }

half4 HDDepthNormalsFrag(HDVaryings i, bool front : SV_IsFrontFace) : SV_Target
{
    float3 n = normalize(i.normalWS) * (front ? 1 : -1);
#if defined(_GBUFFER_NORMALS_OCT)
    float2 oct = saturate(PackNormalOctQuadEncode(n) * 0.5 + 0.5);
    return half4(PackFloat2To888(oct), 0);
#else
    return half4(n, 0);
#endif
}
#endif
