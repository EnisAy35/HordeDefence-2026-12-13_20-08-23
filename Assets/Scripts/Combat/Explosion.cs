using System.Collections;
using System.Collections.Generic;
using HordeDefence.RTS;
using HordeDefence.Units;
using UnityEngine;

namespace HordeDefence.Combat
{
    /// <summary>El bombasi (kucuk), havan topu (toprak sutunu), zirhli aracin patlayici mermisi (alevli).</summary>
    public enum ExplosiveKind { Grenade, Mortar, Shell }

    /// <summary>
    /// Patlama: alan hasari degil, once savurma. Sok dalgasi merkezden disari yayilir; olen zombi parcalanip ragdoll olarak ucar,
    /// sag kalan yere serilir ve sonra kalkar (ZombieKnockdown), en distakiler sendeler. Duvarin arkasindakine dokunmaz.
    /// Kendi askerlerimize zarar vermez. Kullanim: Explosion.At(tur, nokta, atan). Degerler ve gorsel: Resources/Fx/Explosion_<tur> (Tools/Unity/Explosions.cs kurar), havuzdan.
    /// </summary>
    public class Explosion : MonoBehaviour
    {
        public ExplosiveKind kind;
        [Header("Etki")]
        [Tooltip("En cok bu kadar zombi olur (merkeze en yakinlar); fazlasi agir yarali yere serilir")] public int maxKills = 4;
        [Tooltip("Merkezdeki hasar; hasar yaricapinda sifira iner")] public float damage = 220f;
        public float damageRadius = 5f;
        [Tooltip("Bu yaricapta olmeyen zombi yere serilir")] public float knockRadius = 6f;
        [Tooltip("Bu yaricapta sendeler")] public float shoveRadius = 8f;
        [Tooltip("Savurma: kenarda ve merkezde yatay hiz (m/s)")] public Vector2 throwSpeed = new Vector2(2.4f, 6.8f);
        [Tooltip("Savurma: kenarda ve merkezde yukari hiz (m/s)")] public Vector2 throwUp = new Vector2(2.4f, 5.2f);
        [Tooltip("Sok dalgasinin yayilma hizi (m/s): zombiler ayni karede degil, dalga gibi ucar")] public float waveSpeed = 55f;
        [Tooltip("Uzvu kopabilecek en cok zombi (merkezdekiler)")] public int maxGore = 6;

        [Header("Gorsel")]
        public Light flash; public float flashTime = 0.35f;
        public Renderer scorch; public float scorchLife = 40f, scorchSize = 5f;
        public float shake = 0.55f, life = 9f;

        static readonly Stack<Explosion>[] pools = { new Stack<Explosion>(), new Stack<Explosion>(), new Stack<Explosion>() };
        static readonly Explosion[] prefabs = new Explosion[3];
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)] static void ResetStatics() { foreach (var p in pools) p.Clear(); System.Array.Clear(prefabs, 0, prefabs.Length); }

        ParticleSystem[] parts; float flashPower; MaterialPropertyBlock mpb;
        static readonly int BaseColor = Shader.PropertyToID("_BaseColor");
        static readonly Collider[] near = new Collider[256];

        /// <summary>Turun prefabi (degerleri okumak icin).</summary>
        public static Explosion Prefab(ExplosiveKind kind) { ref var p = ref prefabs[(int)kind]; if (p == null) p = Resources.Load<Explosion>("Fx/Explosion_" + kind); return p; }
        /// <summary>Suru zombisini (~60 can) olduren uzaklik (m).</summary>
        public float LethalRadius => damageRadius * (1f - Mathf.Pow(Mathf.Clamp01(60f / damage), 1f / 1.5f));

        public static Explosion At(ExplosiveKind kind, Vector3 at, GameObject source = null)
        {
            Explosion e = null; var pool = pools[(int)kind]; var prefab = Prefab(kind);
            while (pool.Count > 0 && e == null) e = pool.Pop();
            if (e == null)
            {
                if (prefab == null) { Debug.LogWarning("Resources/Fx/Explosion_" + kind + " yok: Tools/Unity/Explosions.cs calistir"); return null; }
                e = Instantiate(prefab);
            }
            e.transform.position = at; e.gameObject.SetActive(true); e.Go(source);
            return e;
        }

        /// <summary>Her turden birini onceden hazirlar: ilk bombada takilma olmaz.</summary>
        public static void Warm()
        {
            foreach (ExplosiveKind k in System.Enum.GetValues(typeof(ExplosiveKind)))
                if (pools[(int)k].Count == 0 && Prefab(k) != null) { var e = Instantiate(Prefab(k), Vector3.down * 200f, Quaternion.identity); e.gameObject.SetActive(false); pools[(int)k].Push(e); }
        }

        void Awake() { parts = GetComponentsInChildren<ParticleSystem>(true); if (flash != null) flashPower = flash.intensity; mpb = new MaterialPropertyBlock(); }

        void Go(GameObject source)
        {
            foreach (var p in parts) { p.Clear(true); p.Play(false); }
            if (Camera.main != null && Camera.main.TryGetComponent<RTSCameraController>(out var cam)) cam.Shake(transform.position, shake);
            StartCoroutine(Wave(source)); StartCoroutine(Look());
        }

        IEnumerator Wave(GameObject source)
        {
            Vector3 c = transform.position, eye = c + Vector3.up * 0.6f; var hit = new List<(float d, Health h)>();
            foreach (var h in Health.Zombies) if (Health.Alive(h)) { float d = Gap(h, c); if (d < shoveRadius) hit.Add((d, h)); }
            hit.Sort((a, b) => a.d.CompareTo(b.d));
            foreach (var r in ZombieRagdoll.Loose) r.Push(c, knockRadius, this);   // zaten havada ya da yerde yuvarlananlar
            PushProps(c);
            float t = 0f; int gore = 0, kills = 0;
            foreach (var (d, h) in hit)
            {
                while (t * waveSpeed < d) { yield return null; t += Time.deltaTime; }
                if (Health.Alive(h) && Health.LineOfSight(eye, h.AimPoint, null, h.transform)) Hit(h, d, c, source, ref gore, ref kills);
            }
        }

        static float Gap(Health h, Vector3 c) { Vector3 p = h.AimPoint; p.y = Mathf.MoveTowards(p.y, c.y, 1.25f); return Vector3.Distance(p, c); }

        void Hit(Health h, float d, Vector3 c, GameObject source, ref int gore, ref int kills)
        {
            Vector3 dir = h.AimPoint - c; dir.y = 0f; dir = dir.sqrMagnitude > 0.01f ? dir.normalized : Quaternion.Euler(0f, Random.value * 360f, 0f) * Vector3.forward;
            float hurt = damage * Mathf.Pow(Mathf.Clamp01(1f - d / damageRadius), 1.5f); bool dies = hurt >= h.Hp;
            if (dies && ++kills > maxKills) { dies = false; hurt = Mathf.Max(0f, h.Hp - 1f); }   // olum siniri: kalani savrulur
            var rag = h.GetComponent<ZombieRagdoll>();
            if (h.TryGetComponent<ZombieGore>(out var g))
            {
                bool limb = dies && gore < maxGore; if (limb) gore++;
                g.PreHit(limb ? (GoreZone)Random.Range(1, 6) : GoreZone.Torso, hurt, dir); g.KeepLimbs = !limb;
            }
            if (rag != null && dies) rag.Blast(Throw(dir, d));
            if (hurt > 0f) h.Damage(hurt, source, h.AimPoint);
            if (g != null) g.KeepLimbs = false;
            if (dies || !h.TryGetComponent<ZombieAI>(out var ai)) return;
            if (d < knockRadius && rag != null) ZombieKnockdown.Begin(ai, rag, Throw(dir, d));
            else if (!ai.Driven) ai.Shove(dir);
        }

        /// <summary>Uzakliga gore savurma hizi; her zombide biraz baska yon ve siddet.</summary>
        public Vector3 Throw(Vector3 dir, float d)
        {
            float k = Mathf.Clamp01(1f - d / knockRadius), r = Random.Range(0.75f, 1.25f);
            return Quaternion.Euler(0f, Random.Range(-20f, 20f), 0f) * dir * (Mathf.Lerp(throwSpeed.x, throwSpeed.y, k) * r) + Vector3.up * (Mathf.Lerp(throwUp.x, throwUp.y, k) * Random.Range(0.8f, 1.2f));
        }

        void PushProps(Vector3 c)
        {   // kopmus parcalar, bos sarjorler, dusmus silahlar
            int n = Physics.OverlapSphereNonAlloc(c, knockRadius, near, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var rb = near[i].attachedRigidbody; if (rb == null || rb.isKinematic || rb.GetComponentInParent<Health>() != null) continue;
                Vector3 to = rb.position - c; float d = to.magnitude; to.y = 0f; rb.linearVelocity += Throw(to.normalized, d) * 0.8f; rb.angularVelocity += Random.insideUnitSphere * 10f;
            }
        }

        /// <summary>Altindaki sabit zemin (ustunde duran zombiler ve parcalar atlanir).</summary>
        static bool Ground(Vector3 at, out RaycastHit best)
        {
            best = default; bool any = false;
            foreach (var h in Physics.RaycastAll(at + Vector3.up * 0.4f, Vector3.down, 1.5f, Health.SightMask, QueryTriggerInteraction.Ignore))
                if (h.collider.attachedRigidbody == null && h.normal.y > 0.8f && h.collider.GetComponentInParent<Health>() == null && (!any || h.distance < best.distance)) { best = h; any = true; }
            return any;
        }

        IEnumerator Look()
        {
            if (scorch != null)
            {   // yanik izi yalniz duz zeminde
                bool ground = Ground(transform.position, out var h);
                scorch.enabled = ground;
                if (ground) scorch.transform.SetPositionAndRotation(h.point + h.normal * 0.012f, Quaternion.LookRotation(-h.normal) * Quaternion.Euler(0f, 0f, Random.value * 360f));
                scorch.transform.localScale = Vector3.one * (scorchSize * Random.Range(0.85f, 1.15f)); Tint(1f);
            }
            for (float t = 0f; t < flashTime; t += Time.deltaTime) { if (flash != null) { flash.enabled = true; float k = 1f - t / flashTime; flash.intensity = flashPower * k * k; } yield return null; }
            if (flash != null) flash.enabled = false;
            yield return new WaitForSeconds(life);
            float wait = Mathf.Max(0f, scorchLife - life - 4f); if (scorch != null && scorch.enabled) { yield return new WaitForSeconds(wait); for (float t = 0f; t < 4f; t += Time.deltaTime) { Tint(1f - t / 4f); yield return null; } }
            gameObject.SetActive(false); pools[(int)kind].Push(this);
        }

        void Tint(float a) { if (scorch == null) return; mpb.SetColor(BaseColor, new Color(1f, 1f, 1f, a)); scorch.SetPropertyBlock(mpb); }
    }
}
