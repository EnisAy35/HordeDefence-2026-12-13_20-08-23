using System.Collections.Generic;
using HordeDefence.Units;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.InputSystem;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Test yardimcisi: Z tusu imlecin altindaki zemine rastgele bir zombi koyar.
    /// Spawn: butun dogumlarin (dalga, Z, test kapisi) ortak yolu; cesedi silinen zombiler havuzdan yeniden cikar.
    /// </summary>
    public class ZombieSpawner : MonoBehaviour
    {
        public Camera cam;
        public GameObject[] prefabs;
        public Key key = Key.Z;
        [Tooltip("Test: imlecin altinda el bombasi / havan topu / patlayici mermi")] public Key grenadeKey = Key.B, mortarKey = Key.V, shellKey = Key.C;

        void Update()
        {
            var kb = Keyboard.current; var mouse = Mouse.current;
            if (kb == null || mouse == null || prefabs == null || prefabs.Length == 0 || cam == null) return;
            int bomb = kb[grenadeKey].wasPressedThisFrame ? 0 : kb[mortarKey].wasPressedThisFrame ? 1 : kb[shellKey].wasPressedThisFrame ? 2 : -1; if (bomb < 0 && !kb[key].wasPressedThisFrame) return;
            var ray = cam.ScreenPointToRay(mouse.position.ReadValue());
            if (bomb >= 0) { if (BombPoint(ray, out var p)) Explosion.At((ExplosiveKind)bomb, p); return; }
            if (!Physics.Raycast(ray, out var hit, 1000f, ~0, QueryTriggerInteraction.Ignore)) return;
            if (!NavMesh.SamplePosition(hit.point, out var nh, 2f, NavMesh.AllAreas)) return;
            Spawn(prefabs[Random.Range(0, prefabs.Length)], nh.position, Random.Range(0f, 360f));
        }

        /// <summary>Imlecin gosterdigi patlama noktasi; bir birimin ustundeyse ayaginin dibi.</summary>
        public static bool BombPoint(Ray ray, out Vector3 at)
        {
            at = default; if (!Physics.Raycast(ray, out var hit, 1000f, Health.SightMask, QueryTriggerInteraction.Ignore)) return false;
            var h = hit.collider.GetComponentInParent<Health>(); at = h != null && h.team != Team.Structure ? h.transform.position : hit.point; return true;
        }

        public static GameObject Spawn(GameObject prefab, Vector3 at, float yaw)
        {
            var rot = Quaternion.Euler(0f, yaw, 0f);
            if (Pool.TryGetValue(prefab, out var free))
                while (free.Count > 0)
                {
                    var old = free.Pop();
                    if (old == null) continue;   // sahne yeniden yuklendi
                    old.Respawn(at, rot);
                    return old.gameObject;
                }
            var z = Instantiate(prefab, at, rot);
            z.name = prefab.name;
            if (z.TryGetComponent<ZombieAI>(out var ai)) ai.Prefab = prefab;
            return z;
        }

        static readonly Dictionary<GameObject, Stack<ZombieAI>> Pool = new Dictionary<GameObject, Stack<ZombieAI>>();
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => Pool.Clear();

        /// <summary>Cesedi kalkan, sifirlanmis zombi (ZombieAI.Release cagirir).</summary>
        public static void Return(ZombieAI z)
        {
            if (!Pool.TryGetValue(z.Prefab, out var free)) Pool[z.Prefab] = free = new Stack<ZombieAI>();
            free.Push(z);
        }
    }
}
