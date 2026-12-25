// Hacimsel isik: yarim cozunurlukte isin yurutme (gunes golge haritasi + kumeli nokta/spot isiklar), derinlige duyarli bulaniklik, birlestirme.
Shader "Hidden/HordeDefence/VolumetricLight"
{
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        ZWrite Off ZTest Always Cull Off
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
        float4 _VLParams;    // yogunluk, yukseklik dususu (m), tavan (m), azami uzaklik
        float4 _VLScatter;   // gunes, ek isiklar, HG g, gurultu
        float4 _VLAmbient;   // ortam sis rengi
        float _VLSteps;

        half4 BlurDir(float2 uv, float2 dir)
        {
            float2 px = dir * _BlitTexture_TexelSize.xy;
            float d0 = LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams);
            half4 sum = 0; float ws = 0;
            for (int k = -4; k <= 4; k++)
            {
                float2 q = uv + px * k;
                float d = LinearEyeDepth(SampleSceneDepth(q), _ZBufferParams);
                float w = exp(-k * k * .11) * exp(-abs(d - d0) / (d0 * .02 + .05));
                sum += SAMPLE_TEXTURE2D_X_LOD(_BlitTexture, sampler_LinearClamp, q, 0) * w; ws += w;
            }
            return sum / ws;
        }
        ENDHLSL
        Pass
        {
            Name "March"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            float Hash(float3 p) { p = frac(p * .3183099 + .1); p *= 17; return frac(p.x * p.y * p.z * (p.x + p.y + p.z)); }
            float Noise(float3 x)
            {
                float3 i = floor(x), f = frac(x); f = f * f * (3 - 2 * f);
                return lerp(lerp(lerp(Hash(i), Hash(i + float3(1,0,0)), f.x), lerp(Hash(i + float3(0,1,0)), Hash(i + float3(1,1,0)), f.x), f.y),
                            lerp(lerp(Hash(i + float3(0,0,1)), Hash(i + float3(1,0,1)), f.x), lerp(Hash(i + float3(0,1,1)), Hash(i + 1), f.x), f.y), f.z);
            }
            float Phase(float c, float g) { float g2 = g * g; return (1 - g2) / pow(max(1 + g2 - 2 * g * c, 1e-3), 1.5); }

            half4 Frag(Varyings i) : SV_Target
            {
                float2 uv = i.texcoord;
                float depth = SampleSceneDepth(uv);
                float3 cam = GetCameraPositionWS();
                float3 end = ComputeWorldSpacePosition(uv, depth, UNITY_MATRIX_I_VP);
                float3 dir = end - cam; float len = length(dir); dir /= len;
                // yalniz sis katmani (y < tavan) icinde yuru: ustten bakan RTS kamerasinda orneklerin hepsi ise yarar
                float t0 = 0, t1 = min(len, _VLParams.w), top = _VLParams.z;
                if (abs(dir.y) > 1e-4)
                {
                    float th = (top - cam.y) / dir.y;
                    if (cam.y > top) { if (dir.y >= 0) return half4(0, 0, 0, 1); t0 = max(t0, th); }
                    else if (dir.y > 0) t1 = min(t1, th);
                }
                else if (cam.y > top) return half4(0, 0, 0, 1);
                if (t1 <= t0) return half4(0, 0, 0, 1);

                int steps = (int)_VLSteps; float dt = (t1 - t0) / steps;
                float jit = InterleavedGradientNoise(i.positionCS.xy, 0);
                Light sun = GetMainLight();
                float ph = Phase(dot(dir, sun.direction), _VLScatter.z);
                float3 L = 0; float T = 1;
                InputData inputData = (InputData)0; inputData.normalizedScreenSpaceUV = uv;
                for (int s = 0; s < steps; s++)
                {
                    float3 p = cam + dir * (t0 + (s + jit) * dt);
                    float n = Noise(p * .22 + float3(_Time.y * .25, _Time.y * .03, _Time.y * .1)) * .65 + Noise(p * .7 - _Time.y * .15) * .35;
                    float rho = _VLParams.x * exp(-max(p.y, 0) / _VLParams.y) * lerp(1, n * 2, _VLScatter.w);
                    float3 inl = _VLAmbient.rgb;
                    float sh = 1;
                    #if defined(MAIN_LIGHT_CALCULATE_SHADOWS)
                    sh = MainLightRealtimeShadow(TransformWorldToShadowCoord(p));
                    sh = lerp(sh, 1, GetMainLightShadowFade(p));
                    #endif
                    inl += sun.color * (sh * ph * _VLScatter.x);
                    #if defined(_ADDITIONAL_LIGHTS)
                    inputData.positionWS = p;
                    uint count = GetAdditionalLightsCount();
                    LIGHT_LOOP_BEGIN(count)
                        Light l = GetAdditionalLight(lightIndex, p, half4(1, 1, 1, 1));
                        inl += l.color * (min(l.distanceAttenuation, 2.0) * l.shadowAttenuation * _VLScatter.y);
                    LIGHT_LOOP_END
                    #endif
                    float a = exp(-rho * dt);
                    L += T * inl * (1 - a); T *= a;
                }
                return half4(min(L, 60), T);
            }
            ENDHLSL
        }
        Pass { Name "BlurH" HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            half4 Frag(Varyings i) : SV_Target { return BlurDir(i.texcoord, float2(1, 0)); }
            ENDHLSL }
        Pass { Name "BlurV" HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            half4 Frag(Varyings i) : SV_Target { return BlurDir(i.texcoord, float2(0, 1)); }
            ENDHLSL }
        Pass
        {
            Name "Composite"
            Blend One SrcAlpha, Zero One
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            // derinlige duyarli buyutme: yarim cozunurluklu sis, one cikan nesnelerin kenarinda tirtik yapmasin
            half4 Frag(Varyings i) : SV_Target
            {
                float d0 = LinearEyeDepth(SampleSceneDepth(i.texcoord), _ZBufferParams);
                float2 g = i.texcoord * _BlitTexture_TexelSize.zw - .5, b = floor(g), f = g - b;
                half4 sum = 0; float ws = 0;
                for (int k = 0; k < 4; k++)
                {
                    float2 o = float2(k & 1, k >> 1), uv = (b + o + .5) * _BlitTexture_TexelSize.xy;
                    float d = LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams);
                    float2 l = lerp(1 - f, f, o);
                    float w = (l.x * l.y + .01) / (1e-3 + abs(d - d0) / d0);
                    sum += SAMPLE_TEXTURE2D_X_LOD(_BlitTexture, sampler_PointClamp, uv, 0) * w; ws += w;
                }
                return sum / ws;
            }
            ENDHLSL
        }
    }
}
