using UnityEditor;

namespace HordeDefence.EditorTools
{
    /// <summary>
    /// Assets/Art/Animations altindaki FBX animasyon kutuphaneleri (Quaternius UAL vb.):
    /// Humanoid, eksen bake, "_Loop" ile biten klipler dongulu; kok hareketi poza bake (yerinde),
    /// konumu NavMeshAgent yonetir.
    /// </summary>
    public class AnimationImportSettings : AssetPostprocessor
    {
        const string Root = "Assets/Art/Animations/";

        void OnPreprocessModel()
        {
            if (!assetPath.StartsWith(Root) || !assetPath.EndsWith(".fbx")) return;
            var mi = (ModelImporter)assetImporter;
            mi.animationType = ModelImporterAnimationType.Human;
            mi.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            mi.bakeAxisConversion = true;
            mi.materialImportMode = ModelImporterMaterialImportMode.None;
            mi.importAnimation = true;
            mi.importCameras = false;
            mi.importLights = false;
        }

        void OnPreprocessAnimation()
        {
            if (!assetPath.StartsWith(Root) || !assetPath.EndsWith(".fbx")) return;
            var mi = (ModelImporter)assetImporter;
            var clips = mi.defaultClipAnimations;
            foreach (var c in clips)
            {
                bool loop = c.name.EndsWith("_Loop");
                c.loopTime = loop;
                c.loopPose = false;
                c.lockRootRotation = true;      // kok donusu poza
                c.keepOriginalOrientation = true;
                c.lockRootHeightY = true;       // dikey kok poza
                c.keepOriginalPositionY = true;
                c.lockRootPositionXZ = true;    // yatay kok poza: yerinde animasyon
                c.keepOriginalPositionXZ = true;
            }
            mi.clipAnimations = clips;
        }
    }
}
