using HordeDefence.Units;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Test icin zombi kapisi: sol tikla (SelectionManager) bir zombi cikarir; zombi hemen en yakin askere yonelir.
    /// Kapi her tiklamada kisa bir an parlar.
    /// </summary>
    public class ZombieSpawnPad : MonoBehaviour
    {
        public GameObject[] prefabs;
        [Tooltip("Zombinin cikacagi yer: kapinin onunde bu yaricapta rastgele")]
        public float spawnRadius = 1.2f;
        public Vector3 spawnOffset = new Vector3(0f, 0f, -2f);
        public Light glow;
        float flash;
        float baseIntensity;

        void Awake() { if (glow != null) baseIntensity = glow.intensity; }

        public GameObject Spawn()
        {
            if (prefabs == null || prefabs.Length == 0) return null;
            Vector2 r = Random.insideUnitCircle * spawnRadius;
            Vector3 p = transform.TransformPoint(spawnOffset) + new Vector3(r.x, 0f, r.y);
            if (!NavMesh.SamplePosition(p, out var nh, 3f, NavMesh.AllAreas)) return null;
            float yaw = transform.eulerAngles.y + 180f + Random.Range(-30f, 30f);
            var z = ZombieSpawner.Spawn(prefabs[Random.Range(0, prefabs.Length)], nh.position, yaw);
            var ai = z.GetComponent<ZombieAI>();
            if (ai != null) ai.Alert();
            flash = 0.35f;
            return z;
        }

        void Update()
        {
            if (glow == null) return;
            flash = Mathf.Max(0f, flash - Time.deltaTime);
            glow.intensity = baseIntensity * (1f + 4f * flash / 0.35f) * (0.85f + 0.15f * Mathf.Sin(Time.time * 3f));
        }
    }
}
