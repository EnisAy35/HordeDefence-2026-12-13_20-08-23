using System;
using System.Collections.Generic;
using HordeDefence.Combat;
using HordeDefence.Units;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Buildings
{
    /// <summary>Oyuncunun diktigi us binasi: once santiye (bina iskelenin icinden yukselir), sonra siraya alinan asker / araclari uretir.
    /// Kok yerde, on yuzu -Z. Can ve yikilma: ayni nesnedeki Structure.</summary>
    [RequireComponent(typeof(Structure))]
    public class BaseBuilding : MonoBehaviour
    {
        public static readonly List<BaseBuilding> All = new List<BaseBuilding>();
        public static event Action Changed;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { All.Clear(); Changed = null; }

        /// <summary>Usun kendi asker yeri; Baraka yukseltmeleri ustune ekler.</summary>
        public const int BaseSoldiers = 10;
        public static int SoldierLimit => BaseSoldiers + BuildingSite.SoldierCapacity;
        /// <summary>Hayattaki askerler ve siradakiler.</summary>
        public static int SoldiersUsed
        {
            get { int n = 0; foreach (var u in UnitController.All) if (u != null && !u.IsDead) n++; foreach (var b in All) if (b.Alive) foreach (var p in b.queue) n += p.soldiers; return n; }
        }

        public BaseBuildingData data;
        public Transform model, site;
        [Tooltip("Uretilen buradan cikar (forward = cikis yonu)")] public Transform spawn;
        [Tooltip("Kapinin onu")] public Transform exit;
        [Tooltip("Arac cikarken tamburuna sarilan kepenk (istege bagli)")] public Transform door;
        [Tooltip("Kepengin ust kenari (m): buraya dogru toplanir")] public float doorTop = 3.4f; public float height = 5f;
        public Light[] lights = new Light[0];

        public Structure Structure { get; private set; }
        public bool Alive => Structure != null && Structure.Alive;
        public bool Ready { get; private set; }
        public float Progress { get; private set; }
        public IReadOnlyList<BaseBuildingData.Product> Queue => queue;
        public float QueueProgress => queue.Count == 0 ? 0f : Mathf.Clamp01(work / queue[0].time);
        /// <summary>Siradaki bitti ama cikis dolu.</summary>
        public bool Blocked { get; private set; }

        readonly List<BaseBuildingData.Product> queue = new List<BaseBuildingData.Product>();
        float work, doorNow, doorUntil; Vector3 doorHome; int rally;

        void Awake()
        {
            Structure = GetComponent<Structure>(); if (door != null) doorHome = door.localPosition;
            foreach (var l in lights) l.enabled = false;
            Rise(0f);
        }
        void OnEnable() { All.Add(this); Structure.Destroyed += Lost; }
        void OnDisable() { All.Remove(this); Structure.Destroyed -= Lost; }
        void Lost(Structure s) { if (s != Structure) return; queue.Clear(); foreach (var l in lights) l.enabled = false; Changed?.Invoke(); }

        void Rise(float k)
        {
            Progress = k; bool done = k >= 1f; model.gameObject.SetActive(k > 0.12f);
            float e = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.12f, 0.92f, k)); model.localPosition = Vector3.down * ((1f - e) * (height + 0.2f));
            if (site != null) site.gameObject.SetActive(!done);
        }

        public bool Enqueue(BaseBuildingData.Product p)
        {
            if (!Ready || !Alive || queue.Count >= data.maxQueue || p.soldiers > 0 && SoldiersUsed + p.soldiers > SoldierLimit) return false;
            queue.Add(p); Changed?.Invoke(); return true;
        }
        public void CancelLast() { if (queue.Count == 0) return; queue.RemoveAt(queue.Count - 1); if (queue.Count == 0) work = 0f; Changed?.Invoke(); }
        public void Demolish() { queue.Clear(); Destroy(gameObject); All.Remove(this); Changed?.Invoke(); }

        void Update()
        {
            if (!Alive) return;
            if (!Ready)
            {
                Rise(Mathf.Min(1f, Progress + Time.deltaTime / data.buildTime));
                if (Progress >= 1f) { Ready = true; foreach (var l in lights) l.enabled = true; Changed?.Invoke(); }
                return;
            }
            if (door != null)
            {
                doorNow = Mathf.MoveTowards(doorNow, Time.time < doorUntil ? 1f : 0f, Time.deltaTime / 1.4f);
                float s = Mathf.Lerp(1f, 0.03f, Mathf.SmoothStep(0f, 1f, doorNow)); door.localScale = new Vector3(1f, s, 1f); door.localPosition = doorHome + Vector3.up * (doorTop * (1f - s));
            }
            if (queue.Count == 0) { Blocked = false; return; }
            work += Time.deltaTime; var p = queue[0];
            if (door != null && work > p.time - 1.4f) doorUntil = Time.time + 0.5f;   // urun bitmeden kapi kalkmaya baslar
            if (work < p.time) return;
            if (Blocked = !Release(p)) return;
            queue.RemoveAt(0); work = 0f; Changed?.Invoke();
        }

        bool Release(BaseBuildingData.Product p)
        {
            bool car = p.prefab.TryGetComponent<Vehicle>(out _);
            foreach (var c in Physics.OverlapSphere(exit.position + Vector3.up, car ? 2.2f : 0.45f, ~0, QueryTriggerInteraction.Ignore))
                if (c.GetComponentInParent<UnitController>() != null || c.GetComponentInParent<Vehicle>() != null) return false;
            if (!NavMesh.SamplePosition(exit.position, out var hit, 2f, NavMesh.AllAreas)) return false;
            Vector3 fwd = Flat(exit.forward), side = Vector3.Cross(Vector3.up, fwd);
            if (car)
            {
                var v = Instantiate(p.prefab, spawn.position, Quaternion.LookRotation(fwd)).GetComponent<Vehicle>();
                doorUntil = Time.time + 4.5f; v.DriveOut(hit.position, hit.position + fwd * 3.5f + side * ((rally++ % 3 - 1) * 3.4f));
                return true;
            }
            var u = Instantiate(p.prefab, hit.position, Quaternion.LookRotation(fwd)).GetComponent<UnitController>();
            Squad.Enlist(u); int i = rally++ % 9;
            var to = hit.position + fwd * (2.2f + i / 3 * 1.4f) + side * ((i % 3 - 1) * 1.5f);
            u.MoveTo(NavMesh.SamplePosition(to, out var r, 2f, NavMesh.AllAreas) ? r.position : to, false);
            return true;
        }

        public Bounds Volume
        {
            get { bool turned = Mathf.Abs(transform.forward.x) > 0.5f; var s = data.size; return new Bounds(transform.position + Vector3.up * (height / 2), new Vector3(turned ? s.y : s.x, height, turned ? s.x : s.y)); }
        }
        static Vector3 Flat(Vector3 v) { v.y = 0f; return v.normalized; }
    }

    /// <summary>Isinin altindaki bina: duvar, cati, tente, balkon, catidaki esya... binanin her yeri sayilir.</summary>
    public static class BuildingPicker
    {
        static readonly RaycastHit[] hits = new RaycastHit[64];
        public static void Pick(Ray ray, out BuildingSite site, out BaseBuilding built)
        {
            site = null; built = null; float stop = 1000f;
            // ince ve kucuk seyler (lamba, tente, agac) tiklamayi kesmez; zemin ve buyuk engeller keser
            int n = Physics.RaycastNonAlloc(ray, hits, 1000f, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var c = hits[i].collider; if (hits[i].distance >= stop) continue;
                if (c.GetComponentInParent<BuildingSite>() != null || c.GetComponentInParent<BaseBuilding>() != null) continue;
                var s = c.bounds.size; if (hits[i].point.y > 0.35f && (Mathf.Min(s.x, s.z) < 1.5f || PartOfBuilding(hits[i].point))) continue;
                stop = hits[i].distance;
            }
            float best = stop;
            // once govdeler; hicbiri degilse tasan parcalar (tente, balkon, cati esyasi)
            foreach (var s in BuildingSite.All) if (s.Solid.IntersectRay(ray, out float d) && d < best) { best = d; site = s; }
            if (site != null)   // onde baska binanin cati esyasi var mi
                foreach (var s in BuildingSite.All) if (s != site && s.Pickable.IntersectRay(ray, out float e) && e < best && s.HitModel(ray, out float d) && d < best) { best = d; site = s; }
            if (site == null) foreach (var s in BuildingSite.All) if (s.Pickable.IntersectRay(ray, out float d) && d < best) { best = d; site = s; }
            foreach (var b in BaseBuilding.All) if (b.Volume.IntersectRay(ray, out float d) && d < best) { best = d; built = b; site = null; }
        }
        /// <summary>Kornis gibi ayri nesneler binanin hacmindeyse binadan sayilir.</summary>
        static bool PartOfBuilding(Vector3 p) { foreach (var s in BuildingSite.All) if (s.Pickable.SqrDistance(p) < 0.04f) return true; return false; }
        public static Renderer[] Outline(BuildingSite site, BaseBuilding built) => site != null ? site.Outline : built != null ? Solid(built.gameObject) : null;
        public static Renderer[] Solid(GameObject g) => Array.FindAll(g.GetComponentsInChildren<Renderer>(), r => r is MeshRenderer);
    }
}
