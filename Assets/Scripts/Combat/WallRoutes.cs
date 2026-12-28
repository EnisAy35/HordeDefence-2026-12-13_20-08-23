using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Sokagin iki yanindaki bina yuzlerinin girinti haritasi (Tools/Unity/HordeWalls.cs cikarir) ve ustunde celik duvara giden yollar.
    /// Izgara: z boyunca kolon, yukari satir; deger = yuzun sokaga dogru cikintisi (m). Tente, yangin merdiveni gibi buyuk cikintilar gecilmez.
    /// Yollar bastan hesaplanir (her yukseklik seridi icin bir kez); duvardaki zombi her adimda yalniz uc komsu hucreye bakar.
    /// </summary>
    public class WallRoutes : ScriptableObject
    {
        public float zMin = -62f, step = 0.25f, wallX = 14f;
        public int nz, ny;
        [HideInInspector] public float[] left, right;
        [Tooltip("Bundan buyuk cikintidan gecilmez (m)")] public float maxBump = 0.6f;
        [Tooltip("Serit yukseklikleri (m)")] public float[] lanes = { 4f, 6f, 8f, 10f };
        [Tooltip("Celik duvara atlama noktasinin yuksekligi (m)")] public float jumpLow = 5.6f, jumpHigh = 8f;

        [Header("Celik duvarin on yuzu (x boyunca kolon, yukari satir; deger = yuzun -z'si)")]
        public float steelX = -14f; public int sx, sy;
        [HideInInspector] public float[] steel;
        /// <summary>Ustte bu satirdan sonra yuz yok (deger -1).</summary>
        public float SteelFace(float x, float y)
        {
            int a = Mathf.Clamp(Mathf.RoundToInt((x - steelX) / step), 0, sx - 1), b = Mathf.Clamp(Mathf.RoundToInt(y / step), 0, sy - 1);
            return steel[a * sy + b];
        }
        /// <summary>Govde genisliginde en cikintili yuz: zombi buranin ustunden akar.</summary>
        public float SteelNear(float x, float y)
        {
            float f = -1f; for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) f = Mathf.Max(f, SteelFace(x + i * 0.3f, y + j * 0.3f)); return f;
        }
        /// <summary>Duvarin bu kolondaki ust kenari (m).</summary>
        public float SteelTop(float x) { float h = 0f; for (int b = 0; b < sy; b++) if (SteelFace(x, b * step) > 0f) h = b * step; return h; }

        const float Blocked = 1e6f;
        float[][] cost;   // [yan * serit sayisi + serit]
        public float ZEnd => zMin + (nz - 1) * step;

        float[] Side(int side) => side < 0 ? left : right;
        int Iz(float z) => Mathf.Clamp(Mathf.RoundToInt((z - zMin) / step), 0, nz - 1);
        int Iy(float y) => Mathf.Clamp(Mathf.RoundToInt(y / step), 0, ny - 1);

        void OnEnable() => cost = null;
        public void Rebuild() => cost = null;

        /// <summary>Yuzun cikintisi; hucreler arasi yumusak.</summary>
        public float Bump(int side, float z, float y)
        {
            var g = Side(side); float fz = Mathf.Clamp((z - zMin) / step, 0, nz - 1.001f), fy = Mathf.Clamp(y / step, 0, ny - 1.001f); int a = (int)fz, b = (int)fy;
            return Mathf.Lerp(Mathf.Lerp(g[a * ny + b], g[a * ny + b + 1], fy - b), Mathf.Lerp(g[(a + 1) * ny + b], g[(a + 1) * ny + b + 1], fy - b), fz - a);
        }

        /// <summary>Sondan basa: her hucreden atlama noktasina en ucuz yol (kolon basina bir adim ileri, en cok bir satir yukari/asagi).</summary>
        void Build()
        {
            cost = new float[lanes.Length * 2][];
            for (int s = 0; s < 2; s++)
                for (int l = 0; l < lanes.Length; l++)
                {
                    var g = s == 0 ? left : right; var c = cost[s * lanes.Length + l] = new float[nz * ny];
                    for (int z = nz - 1; z >= 0; z--)
                        for (int y = 0; y < ny; y++)
                        {
                            float h = y * step, bump = 0f;
                            for (int a = -1; a <= 1; a++) for (int b = -1; b <= 1; b++) bump = Mathf.Max(bump, g[Mathf.Clamp(z + a, 0, nz - 1) * ny + Mathf.Clamp(y + b, 0, ny - 1)]);
                            if (bump > maxBump) { c[z * ny + y] = Blocked; continue; }
                            float best = z == nz - 1 ? Mathf.Max(0f, jumpLow - h, h - jumpHigh) * 40f : Blocked;
                            if (z < nz - 1)
                                for (int d = -1; d <= 1; d++) if (y + d >= 0 && y + d < ny) best = Mathf.Min(best, c[(z + 1) * ny + y + d] + (d == 0 ? 0f : 0.4f));
                            c[z * ny + y] = Mathf.Min(Blocked, best + 1f + bump * 5f + Mathf.Abs(h - lanes[l]) * 0.25f);
                        }
                }
        }

        /// <summary>Bu hucreden atlama noktasina yol var mi.</summary>
        public bool Open(int side, int lane, float z, float y) { if (cost == null) Build(); return cost[(side < 0 ? 0 : lanes.Length) + lane][Iz(z) * ny + Iy(y)] < Blocked * 0.5f; }

        /// <summary>Bir sonraki egim (-1..1): birkac kolon ilerisine bakar, hareket kirik olmasin.</summary>
        public float Slope(int side, int lane, float z, float y, int look = 6)
        {
            if (cost == null) Build();
            var c = cost[(side < 0 ? 0 : lanes.Length) + lane]; int iz = Iz(z), iy = Iy(y), from = iy, n = 0;
            for (; n < look && iz < nz - 1; n++, iz++)
            {
                int bd = 0; float best = c[(iz + 1) * ny + iy];
                for (int d = -1; d <= 1; d += 2) if (iy + d >= 0 && iy + d < ny && c[(iz + 1) * ny + iy + d] + 0.4f < best) { best = c[(iz + 1) * ny + iy + d] + 0.4f; bd = d; }
                iy += bd;
            }
            return n == 0 ? 0f : (iy - from) / (float)n;
        }

        /// <summary>Binaya tirmanmaya baslanacak yer: istenen z'ye en yakin acik ayak noktasi.</summary>
        public bool Foot(int side, int lane, float z, out float at)
        {
            for (int i = 0; i < 48; i++)
            {
                at = z + (i % 2 == 0 ? 1 : -1) * (i / 2) * step;
                if (at > zMin + 1f && at < ZEnd - 14f && Open(side, lane, at, 0.75f)) return true;
            }
            at = z; return false;
        }
    }
}
