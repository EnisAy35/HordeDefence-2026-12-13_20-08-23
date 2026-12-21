using HordeDefence.Combat;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>Siper "hayaleti" yardimcilari: bir hayalet nesnesini siper noktasinin pozuna oturtur.</summary>
    public static class CoverGhost
    {
        static readonly int CrouchHash = Animator.StringToHash("Crouch");
        static readonly int WallHash = Animator.StringToHash("WallCover"), MirrorHash = Animator.StringToHash("WallMirror");

        static bool HasParam(Animator an, int hash)
        {
            if (an == null) return false;
            foreach (var p in an.parameters) if (p.nameHash == hash) return true;
            return false;
        }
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
        /// <summary>Hayaleti serbest bir yere (duvar dibi dizilme) ayakta koyar.</summary>
        public static void PlaceAt(GameObject ghost, Vector3 pos, Quaternion rot, float alpha)
        {
            if (ghost == null) return;
            ghost.transform.SetPositionAndRotation(pos, rot);
            var an = ghost.GetComponent<Animator>();
            bool wall = HasParam(an, WallHash);
            if (!ghost.activeSelf || (an != null && (an.GetBool(CrouchHash) || (wall && an.GetBool(WallHash)))))
            {
                ghost.SetActive(true);
                if (an != null)
                {
                    an.SetBool(CrouchHash, false);
                    if (wall) an.SetBool(WallHash, false);
                    an.Play("Locomotion", 0, Random.value);
                    an.Update(0f);
                }
            }
            SetShift(ghost, 0f);
            Tint(ghost, alpha);
        }

        /// <summary>Hayalet de askerin siper boyuna gore dikelmesini / alcalmasini gosterir.</summary>
        static void SetShift(GameObject ghost, float shift)
        {
            if (ghost.TryGetComponent<WeaponHolder>(out var wh)) wh.ghostShift = shift;
        }

        public static void Place(GameObject ghost, CoverPoint cover, float alpha)
        {
            if (ghost == null || cover == null) return;
            ghost.transform.SetPositionAndRotation(cover.transform.position, Quaternion.LookRotation(cover.Facing, Vector3.up));
            var an = ghost.GetComponent<Animator>();
            // hayalet askerin siperdeki bekleme durusunu gosterir: alcak siperde comelik, yuksek siper/kosede duvara yaslanmis
            bool low = cover.IsLow;
            bool kneel = cover.KneelFire;   // diz boyu torba: diz cokmus nisan; korkuluk: ayakta nisan
            bool wall = !low && HasParam(an, WallHash);
            bool mirror = cover.PeekRight > 0f && cover.PeekLeft <= 0f;
            if (!ghost.activeSelf || (an != null && (an.GetBool(CrouchHash) != kneel || (wall && an.GetBool(MirrorHash) != mirror))))
            {
                ghost.SetActive(true);
                if (an != null)
                {
                    an.SetBool(CrouchHash, kneel);
                    if (wall) { an.SetBool(WallHash, true); an.SetBool(MirrorHash, mirror); }
                    an.Play(wall ? "WallCover" : kneel ? "Crouch" : "Locomotion", 0, Random.value);
                    an.Update(0f);
                }
            }
            SetShift(ghost, cover.AimShift);
            Tint(ghost, alpha);
        }

        static void Tint(GameObject ghost, float alpha)
        {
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
