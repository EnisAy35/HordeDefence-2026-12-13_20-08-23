// Suru saldirisi: sokaga bakan bina yuzlerinin cikinti haritasini cikarir (Assets/Data/WallRoutes.asset) ve WaveSpawner'a baglar.
// Tekrar calistirilabilir; bina, tente ya da cephe ayrintisi degisirse yeniden calistir. Sahne nesnelerine dokunmaz.
//   unity command script run --file Tools/Unity/HordeWalls.cs --entry HordeWalls.Apply
using System.Collections.Generic; using System.Linq; using UnityEditor; using UnityEditor.SceneManagement; using UnityEngine; using HordeDefence.Combat;
public static class HordeWalls
{
    public static string Apply()
    {
        if (Application.isPlaying) return "HATA: once Play'den cik";
        const string path = "Assets/Data/WallRoutes.asset"; var a = AssetDatabase.LoadAssetAtPath<WallRoutes>(path); if (a == null) { a = ScriptableObject.CreateInstance<WallRoutes>(); AssetDatabase.CreateAsset(a, path); }
        const float zMin = -61f, zEnd = -2.25f, top = 12f; a.zMin = zMin; a.nz = Mathf.RoundToInt((zEnd - zMin) / a.step) + 1; a.ny = Mathf.RoundToInt(top / a.step) + 1; a.left = new float[a.nz * a.ny]; a.right = new float[a.nz * a.ny];
        var tmp = new List<GameObject>(); const int layer = 31; int mask = 1 << layer;
        try
        {
            foreach (var r in Object.FindObjectsByType<MeshRenderer>())
            {
                var b = r.bounds; float far = Mathf.Max(Mathf.Abs(b.min.x), Mathf.Abs(b.max.x)); if (!r.enabled || far < 13.2f || Mathf.Abs(b.center.x) < 11.5f || b.min.z > 0 || b.max.z < zMin || b.min.y > top) continue;
                var mf = r.GetComponent<MeshFilter>(); if (mf == null || mf.sharedMesh == null || r.name.Contains("Lamp")) continue;
                var g = new GameObject(r.name) { layer = layer, hideFlags = HideFlags.HideAndDontSave }; g.transform.SetPositionAndRotation(r.transform.position, r.transform.rotation); g.transform.localScale = r.transform.lossyScale; g.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh; tmp.Add(g);
            }
            Physics.SyncTransforms(); int hit = 0, big = 0; var what = new Dictionary<string, int>();
            for (int s = -1; s <= 1; s += 2) for (int z = 0; z < a.nz; z++) for (int y = 0; y < a.ny; y++)
            {
                float bump = 0f; if (Physics.Raycast(new Vector3(s * 11f, Mathf.Max(.05f, y * a.step), zMin + z * a.step), Vector3.right * s, out var h, 4.5f, mask)) { bump = a.wallX - Mathf.Abs(h.point.x); hit++; if (bump > a.maxBump) { big++; what[h.collider.name] = what.GetValueOrDefault(h.collider.name) + 1; } }
                (s < 0 ? a.left : a.right)[z * a.ny + y] = Mathf.Clamp(bump, -.4f, 3f);
            }
            // celik duvarin sokaga bakan yuzu
            foreach (var g in tmp) Object.DestroyImmediate(g); tmp.Clear(); int faces = 0;
            foreach (var r in Object.FindObjectsByType<MeshRenderer>())
            {
                if (!r.enabled || !r.name.StartsWith("SM_Steel") || r.name.Contains("Gate_")) continue;
                var g = new GameObject(r.name) { layer = layer, hideFlags = HideFlags.HideAndDontSave }; g.transform.SetPositionAndRotation(r.transform.position, r.transform.rotation); g.transform.localScale = r.transform.lossyScale; g.AddComponent<MeshCollider>().sharedMesh = r.GetComponent<MeshFilter>().sharedMesh; tmp.Add(g);
            }
            Physics.SyncTransforms(); a.sx = Mathf.RoundToInt(-2 * a.steelX / a.step) + 1; a.sy = Mathf.RoundToInt(7f / a.step) + 1; a.steel = new float[a.sx * a.sy];
            for (int x = 0; x < a.sx; x++) for (int y = 0; y < a.sy; y++) { float f = -1f; if (Physics.Raycast(new Vector3(a.steelX + x * a.step, Mathf.Max(.05f, y * a.step), -4f), Vector3.forward, out var h, 4.3f, mask)) { f = -h.point.z; faces++; } a.steel[x * a.sy + y] = f; }
            string prof = ""; foreach (float x in new[] { -12f, -9f, -6f, -4.5f, 4.5f, 6f, 9f, 12f }) prof += $"\n x{x} ust {a.SteelTop(x)} yuz " + string.Join(" ", Enumerable.Range(0, 7).Select(y => a.SteelFace(x, y).ToString("F2")));
            a.Rebuild(); EditorUtility.SetDirty(a);
            var ws = Object.FindAnyObjectByType<WaveSpawner>(); ws.wallRoutes = a; EditorUtility.SetDirty(ws); EditorSceneManager.MarkSceneDirty(ws.gameObject.scene); EditorSceneManager.SaveOpenScenes(); AssetDatabase.SaveAssets();
            string open = ""; for (int s = -1; s <= 1; s += 2) for (int l = 0; l < a.lanes.Length; l++) { int n = 0; for (float z = -44; z <= -26; z += .25f) if (a.Open(s, l, z, .75f)) n++; open += $"{s}/{a.lanes[l]}m:{n} "; }
            return $"nesne={tmp.Count} isabet={hit}/{2 * a.nz * a.ny} engel={big} [{string.Join(", ", what.OrderByDescending(q => q.Value).Take(8).Select(q => q.Key + ":" + q.Value))}] acik tirmanma yeri (73'te) {open} celik={faces}{prof}";
        }
        finally { foreach (var g in tmp) Object.DestroyImmediate(g); }
    }
}
