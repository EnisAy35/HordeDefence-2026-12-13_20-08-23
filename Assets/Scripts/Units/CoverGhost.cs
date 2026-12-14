using HordeDefence.Combat;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>Siper "hayaleti" yardimcilari: bir hayalet nesnesini siper noktasinin pozuna oturtur.</summary>
    public static class CoverGhost
    {
        static readonly int CrouchHash = Animator.StringToHash("Crouch");
        static readonly int ColorId = Shader.PropertyToID("_BaseColor");
        static MaterialPropertyBlock mpb;

        public static GameObject Create(GameObject prefab, string name)
        {
            if (prefab == null) return null;
            var g = Object.Instantiate(prefab);
            g.name = name;
            return g;
        }

        /// <summary>Hayaleti siper noktasina koyar; alcak siperde comelmis, yuksekte ayakta. alpha: saydamlik.</summary>
        public static void Place(GameObject ghost, CoverPoint cover, float alpha)
        {
            if (ghost == null || cover == null) return;
            ghost.transform.SetPositionAndRotation(cover.transform.position, Quaternion.LookRotation(cover.Facing, Vector3.up));
            var an = ghost.GetComponent<Animator>();
            bool low = cover.HidesCrouched;   // hayalet askerin siperdeki bekleme durusunu gosterir
            if (!ghost.activeSelf || (an != null && an.GetBool(CrouchHash) != low))
            {
                ghost.SetActive(true);
                if (an != null)
                {
                    an.SetBool(CrouchHash, low);
                    an.Play(low ? "Crouch" : "Locomotion", 0, Random.value);
                    an.Update(0f);
                }
            }
            mpb ??= new MaterialPropertyBlock();
            foreach (var r in ghost.GetComponentsInChildren<Renderer>())
            {
                r.GetPropertyBlock(mpb);
                mpb.SetColor(ColorId, new Color(0.92f, 0.96f, 1f, alpha));
                r.SetPropertyBlock(mpb);
            }
        }
    }
}
