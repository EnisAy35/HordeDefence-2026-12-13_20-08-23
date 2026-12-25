// Sahnedeki kutu yapilarin olculerini Blender'a aktarir: ArtSource/Blender/Environment/layout.json
//   unity command script run --file Tools/Unity/ExportEnvLayout.cs --entry ExportEnvLayout.Run
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using UnityEngine;

public static class ExportEnvLayout
{
    static readonly string[] Names = { "Building_L", "Building_R", "ControlCenter", "Gate", "Merlon", "Merlon_Double", "Parapet", "ParapetCap", "Rampart", "GateBridge" };

    public static string Run()
    {
        string F(Vector3 v) => string.Format(CultureInfo.InvariantCulture, "[{0:0.####},{1:0.####},{2:0.####}]", v.x, v.y, v.z);
        var sb = new StringBuilder("[\n");
        var rs = GameObject.Find("Environment").GetComponentsInChildren<MeshRenderer>(true).Where(r => Names.Contains(r.name)).ToArray();
        for (int i = 0; i < rs.Length; i++)
            sb.Append($"{{\"name\":\"{rs[i].name}\",\"i\":{rs[i].transform.GetSiblingIndex()},\"mat\":\"{rs[i].sharedMaterial.name}\",\"pos\":{F(rs[i].transform.position)},\"size\":{F(rs[i].transform.lossyScale)}}}{(i < rs.Length - 1 ? "," : "")}\n");
        sb.Append("]");
        Directory.CreateDirectory("ArtSource/Blender/Environment");
        File.WriteAllText("ArtSource/Blender/Environment/layout.json", sb.ToString());
        return rs.Length + " obje";
    }
}
