// Alacakaranlik gokyuzu: yon bagimli ufuk rengi + iki katman procedural noise bulut. Su birikintilerinin yansimasini da bu besler.
Shader "HordeDefence/Sky"
{
    Properties
    {
        [NoScaleOffset] _NoiseTex("Noise (R fBm, G sirt, B hucre, A ince)", 2D) = "gray" {}
        [HDR] _Zenith("Tepe", Color) = (.10,.15,.30,1)
        [HDR] _Mid("Orta", Color) = (.34,.33,.50,1)
        [HDR] _HorizonCool("Ufuk (gunese ters)", Color) = (.40,.34,.40,1)
        [HDR] _HorizonWarm("Ufuk (gunes yani)", Color) = (1.5,.72,.34,1)
        [HDR] _CloudDark("Bulut golge", Color) = (.17,.16,.24,1)
        [HDR] _CloudLit("Bulut isikli", Color) = (1.25,.62,.42,1)
        _Coverage("Bulut miktari", Range(0,1)) = .52
        _Wind("Ruzgar", Vector) = (.004,.0015,0,0)
    }
    SubShader
    {
        Tags { "Queue" = "Background" "RenderType" = "Background" "PreviewType" = "Skybox" "RenderPipeline" = "UniversalPipeline" }
        Cull Off ZWrite Off
        Pass
        {
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            CBUFFER_START(UnityPerMaterial)
            half4 _Zenith, _Mid, _HorizonCool, _HorizonWarm, _CloudDark, _CloudLit;
            float4 _Wind; float _Coverage;
            CBUFFER_END
            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);
            struct A { float4 p : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct V { float4 cs : SV_POSITION; float3 d : TEXCOORD0; UNITY_VERTEX_OUTPUT_STEREO };
            V Vert(A v) { V o; UNITY_SETUP_INSTANCE_ID(v); UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o); o.cs = TransformObjectToHClip(v.p.xyz); o.d = v.p.xyz; return o; }
            float Cloud(float2 uv)
            {
                float2 t = _Time.y * _Wind.xy;
                return SAMPLE_TEXTURE2D_LOD(_NoiseTex, sampler_NoiseTex, uv * .11 + t, 0).r * .68 + SAMPLE_TEXTURE2D_LOD(_NoiseTex, sampler_NoiseTex, uv * .37 + t * 2.3 + .4, 0).a * .32;
            }
            half4 Frag(V i) : SV_Target
            {
                float3 d = normalize(i.d), s = normalize(_MainLightPosition.xyz); float y = saturate(d.y);
                float az = saturate(dot(normalize(d.xz + 1e-4), normalize(s.xz + 1e-4)) * .5 + .5), sd = saturate(dot(d, s));
                half3 hor = lerp(_HorizonCool.rgb, _HorizonWarm.rgb, pow(az, 2.5));
                half3 c = lerp(hor, _Mid.rgb, smoothstep(0, .26, y)); c = lerp(c, _Zenith.rgb, smoothstep(.12, .75, y));
                c += _HorizonWarm.rgb * (pow(sd, 6) * .35 + pow(sd, 60) * .8);
                float2 uv = d.xz / (y + .14); float n = Cloud(uv), n2 = Cloud(uv + s.xz * .35);
                float th = lerp(.72, .34, _Coverage), a = smoothstep(th, th + .20, n) * smoothstep(.015, .16, d.y);
                float lit = saturate((n - n2) * 5 + .28 + pow(az, 3) * .3);        // gunese bakan kenar aydinlik
                c = lerp(c, lerp(_CloudDark.rgb, _CloudLit.rgb, lit * lit) + _HorizonWarm.rgb * pow(sd, 10) * .4, a * .85);
                c = lerp(c, _HorizonCool.rgb * .55, smoothstep(0, -.12, d.y));
                return half4(c, 1);
            }
            ENDHLSL
        }
    }
}
