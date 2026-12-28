using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Combat
{
    public enum Team { Soldier, Zombie, Structure }

    /// <summary>
    /// Can: asker ve zombilerin ortak hasar/olum noktasi. Takimina gore statik listede tutulur
    /// (hedef arama bu listeler uzerinden, sahne taramasi yok).
    /// </summary>
    public class Health : MonoBehaviour
    {
        public static readonly List<Health> Soldiers = new List<Health>();
        public static readonly List<Health> Zombies = new List<Health>();
        /// <summary>Us yapilari (kapi, binalar, ana us kamyonu).</summary>
        public static readonly List<Health> Structures = new List<Health>();
        // Domain reload kapali (hizli Play): statik liste onceki oturumdan kalmasin
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { Soldiers.Clear(); Zombies.Clear(); Structures.Clear(); }

        public Team team = Team.Zombie;
        public float maxHp = 100f;
        [Tooltip("Nisan noktasi yuksekligi (gogus)")]
        public float aimHeight = 1.25f;

        public float Hp { get; private set; }
        public bool IsDead { get; private set; }
        /// <summary>Buyuk govde (arac): saldiran merkeze degil yuzeye yaklasir.</summary>
        [System.NonSerialized] public Collider hull;
        public Vector3 Surface(Vector3 from) => hull != null && hull.enabled ? hull.ClosestPoint(from) : transform.position;
        /// <summary>Govdenin yukarisi: bina yuzunde ilerleyen zombide duvardan disari.</summary>
        [System.NonSerialized] public Vector3 aimUp = Vector3.up;
        /// <summary>Yerde yatan zombi: nisan kemige (kalca) alinir, kok nesne savruldugu yerde kalir.</summary>
        [System.NonSerialized] public Transform aimBone;
        public Vector3 AimPoint => aimBone != null ? aimBone.position : transform.position + aimUp * aimHeight;

        // ---- gorus ve nisan noktalari: zombi yalniz gogsunden degil, gorunen herhangi bir yerinden gorulur ve vurulur
        /// <summary>0 gogus, 1 sol omuz, 2 sag omuz, 3 bas, 4 kalca (deneme sirasi).</summary>
        public const int BodyPoints = 5;
        Transform[] pointBones;

        /// <summary>Govde noktasi (dunya). Kemik yoksa boya gore tahmin.</summary>
        public Vector3 BodyPoint(int i)
        {
            if (i <= 0) return AimPoint;
            if (pointBones == null)
            {
                pointBones = new Transform[BodyPoints];
                var an = GetComponentInChildren<Animator>();
                if (an != null && an.isHuman)
                {
                    pointBones[1] = an.GetBoneTransform(HumanBodyBones.LeftUpperArm);
                    pointBones[2] = an.GetBoneTransform(HumanBodyBones.RightUpperArm);
                    pointBones[3] = an.GetBoneTransform(HumanBodyBones.Head);
                    pointBones[4] = an.GetBoneTransform(HumanBodyBones.Hips);
                }
            }
            var b = pointBones[i];
            if (b != null) return i == 3 ? b.position + Vector3.up * 0.09f : b.position;
            switch (i)
            {
                case 1: return AimPoint + Vector3.up * 0.15f - transform.right * 0.17f;
                case 2: return AimPoint + Vector3.up * 0.15f + transform.right * 0.17f;
                case 3: return AimPoint + Vector3.up * 0.4f;
                default: return AimPoint - Vector3.up * 0.3f;
            }
        }

        /// <summary>
        /// 'from' noktasindan engelsiz ilk govde noktasi; hicbiri acik degilse -1. Once 'prefer' denenir
        /// (acikta duran hedefte tek isin yeter).
        /// </summary>
        public int ClearPoint(Vector3 from, Transform self, int prefer = 0)
        {
            if (LineOfSight(from, BodyPoint(prefer), self, transform)) return prefer;
            for (int i = 0; i < BodyPoints; i++)
                if (i != prefer && LineOfSight(from, BodyPoint(i), self, transform)) return i;
            return -1;
        }

        public float Fraction => maxHp > 0f ? Hp / maxHp : 0f;

        /// <summary>(hasar, saldiran, vurus noktasi)</summary>
        public event System.Action<float, GameObject, Vector3> Damaged;
        public event System.Action<GameObject> Died;

        public static List<Health> Of(Team t) => t == Team.Soldier ? Soldiers : t == Team.Zombie ? Zombies : Structures;

        float prefabMax;
        void Awake() => Hp = prefabMax = maxHp;

        /// <summary>Havuza donen birim: prefab canina ve canli duruma doner (listeye OnEnable ekler; nesne kapaliyken cagir).</summary>
        public void Revive() { IsDead = false; aimUp = Vector3.up; aimBone = null; Hp = maxHp = prefabMax; }

        /// <summary>Azami cani degistirir ve doldurur (dalga zorlugu).</summary>
        public void SetMax(float hp) { maxHp = hp; if (!IsDead) Hp = hp; }
        void OnEnable() { if (!IsDead && !Of(team).Contains(this)) Of(team).Add(this); }
        void OnDisable() => Of(team).Remove(this);

        public void Damage(float amount, GameObject source, Vector3 point)
        {
            if (IsDead || amount <= 0f) return;
            Hp = Mathf.Max(0f, Hp - amount);
            Damaged?.Invoke(amount, source, point);
            if (Hp > 0f) return;
            IsDead = true;
            Of(team).Remove(this);
            Died?.Invoke(source);
        }

        public static bool Alive(Health h) => h != null && !h.IsDead && h.isActiveAndEnabled;

        /// <summary>
        /// Olen bedenin yere uzanabilecegi bos yon: engel yok ve altinda zemin var (sur ustunden bosluga dusmesin).
        /// Once tercih edilen yon, sonra ona en yakin yonler denenir. Bulunamazsa tercih edilen yon doner.
        /// </summary>
        public static Vector3 FreeFallDir(Transform self, Vector3 preferred, float length = 1.9f)
        {
            preferred.y = 0f; preferred.Normalize();
            float[] tries = { 0f, 40f, -40f, 80f, -80f, 125f, -125f, 180f };
            Vector3 o = self.position + Vector3.up * 0.45f;
            foreach (float a in tries)
            {
                Vector3 d = Quaternion.Euler(0f, a, 0f) * preferred;
                if (Blocked(o, d, length, self)) continue;
                // bedenin ortasi ve ucu altinda zemin
                bool ground = true;
                foreach (float f in new[] { 0.6f, 1f })
                {
                    Vector3 p = o + d * (length * f);
                    if (!Physics.Raycast(p, Vector3.down, out var gh, 1.2f, ~0, QueryTriggerInteraction.Ignore) || gh.point.y < self.position.y - 0.4f) { ground = false; break; }
                }
                if (ground) return d;
            }
            return preferred;
        }

        static bool Blocked(Vector3 o, Vector3 d, float len, Transform self)
        {
            int n = Physics.SphereCastNonAlloc(o, 0.18f, d, hits, len, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var t = hits[i].collider.transform;
                if (t.IsChildOf(self) || IsUnit(hits[i].collider)) continue;
                if (hits[i].distance <= 0f) continue;   // baslangicta icinde (zemin vb.)
                return true;
            }
            return false;
        }

        /// <summary>Asker ya da zombi collider'i mi (yapilar - kapi, bina - degil).</summary>
        static bool IsUnit(Collider c)
        {
            var h = c.GetComponentInParent<Health>();
            return h != null && h.team != Team.Structure;
        }

        /// <summary>Parmaklik korkuluk katmani (TransparentFX): yurumeyi keser, gorusu ve mermiyi kesmez.</summary>
        public const int SeeThroughLayer = 1;
        public const int SightMask = ~(1 << SeeThroughLayer);

        // kalabalikta isin cok zombiden gecer: tampon dolarsa arkadaki duvar kacar
        static readonly RaycastHit[] hits = new RaycastHit[64];
        static readonly Collider[] overlaps = new Collider[32];
        /// <summary>Toplam gorus isini (tarama butcesi icin sayac).</summary>
        public static int Rays { get; private set; }

        /// <summary>Nokta sabit bir engelin (duvar, arac, siper) icinde mi. Ornek: namlu ucu duvara girmis.</summary>
        public static bool InsideSolid(Vector3 p, Transform self)
        {
            int n = Physics.OverlapSphereNonAlloc(p, 0.015f, overlaps, SightMask, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++) if (Blocks(overlaps[i], self, null)) return true;
            return false;
        }

        /// <summary>Bu collider gorusu ve mermiyi keser mi (birimler ve ucan/yerdeki parcalar kesmez, yapilar keser).</summary>
        static bool Blocks(Collider c, Transform self, Transform target)
        {
            var t = c.transform;
            if (self != null && t.IsChildOf(self)) return false;
            if (target != null && t.IsChildOf(target)) return false;
            if (IsUnit(c)) return false;
            var rb = c.attachedRigidbody;
            return rb == null || rb.isKinematic;
        }

        /// <summary>Iki nokta arasinda gorus: arada birim disi bir engel (duvar, siper, arac) var mi.</summary>
        public static bool LineOfSight(Vector3 from, Vector3 to, Transform self, Transform target)
        {
            Vector3 d = to - from;
            float len = d.magnitude;
            if (len < 0.01f) return true;
            Rays++;
            int n = Physics.RaycastNonAlloc(from, d / len, hits, len, SightMask, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++) if (Blocks(hits[i].collider, self, target)) return false;
            return true;
        }
    }
}
