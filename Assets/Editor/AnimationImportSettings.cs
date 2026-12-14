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
            bool mixamo = assetPath.Contains("/Mixamo/");
            string file = System.IO.Path.GetFileNameWithoutExtension(assetPath);
            foreach (var c in clips)
            {
                // Mixamo: klip adi "mixamo.com" gelir -> dosya adi; Idle/Strafe donguludur
                if (mixamo) c.name = file;
                bool loop = c.name.EndsWith("_Loop") || (mixamo && (file.Contains("Idle") || file.Contains("Strafe")));
                c.loopTime = loop;
                c.loopPose = false;
                c.lockRootRotation = true;      // kok donusu poza
                c.keepOriginalOrientation = true;
                c.lockRootHeightY = true;       // dikey kok poza
                c.keepOriginalPositionY = true;
                c.lockRootPositionXZ = true;    // yatay kok poza: yerinde animasyon
                c.keepOriginalPositionXZ = true;
                if (mixamo && (file.EndsWith("_Loop") || file.StartsWith("Strafe")))
                {
                    // Mixamo yurume/kosma kok hareketi poza bake edilmez (karakter yerinde kalir, konumu agent yonetir);
                    // clip.averageSpeed boylece dogal hizi verir
                    c.lockRootPositionXZ = false;
                }
                // Mixamo (X Bot, FBX for Unity) klipleri kok yonune gore 180 derece ters gelir: cover klipleri haric
                // (onlar kendi olculmus yonleriyle kullaniliyor) govdeyi koke hizala
                if (mixamo && !file.StartsWith("Cover_")) c.rotationOffset = 180f;
                // yerinde donus: kok donusu poza bake edilmez (govde one bakar), donusu UnitController verir
                if (mixamo && file.Contains("Turn")) c.lockRootRotation = false;
                // olum: govde koke gore kaymasin (duvara/siperin icine dusmesin); dusus yonunu kod bos tarafa cevirir
                if (mixamo && file.Contains("Death")) c.lockRootPositionXZ = false;
                if (mixamo && file.Contains("Emerge"))
                {
                    // siperden cikis: kok hareketi gercek (root motion), UnitController agent'a uygular
                    c.lockRootPositionXZ = false;
                    c.lockRootRotation = false;
                }
            }
            mi.clipAnimations = clips;
        }
    }
}
