using UnityEditor;

namespace HordeDefence.EditorTools
{
    /// <summary>
    /// Assets/Art/Characters altindaki FBX'ler: Humanoid rig, eksen donusumu bake, materyal import yok
    /// (materyaller ayri .mat olarak yonetilir), kamera/isik/animasyon yok.
    /// </summary>
    public class CharacterImportSettings : AssetPostprocessor
    {
        const string Root = "Assets/Art/Characters/";

        void OnPreprocessModel()
        {
            if (!assetPath.StartsWith(Root) || !assetPath.EndsWith(".fbx")) return;
            var mi = (ModelImporter)assetImporter;
            mi.animationType = ModelImporterAnimationType.Human;
            mi.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            mi.bakeAxisConversion = true;
            mi.materialImportMode = ModelImporterMaterialImportMode.None;
            mi.importAnimation = false;
            mi.importBlendShapes = false;
            mi.importCameras = false;
            mi.importLights = false;
            mi.importVisibility = false;
            mi.isReadable = assetPath.Contains("/Zombies/");   // ZombieGore kopan parcayi kemik agirliklarindan uretir
            mi.meshCompression = ModelImporterMeshCompression.Low;
        }

        void OnPreprocessTexture()
        {
            if (!assetPath.StartsWith(Root)) return;
            var ti = (TextureImporter)assetImporter;
            ti.maxTextureSize = 2048;
            ti.textureCompression = TextureImporterCompression.CompressedHQ;
            if (assetPath.Contains("_Normal")) ti.textureType = TextureImporterType.NormalMap;
            ti.sRGBTexture = !assetPath.Contains("_Normal") && !assetPath.Contains("_Mask");
        }
    }
}
