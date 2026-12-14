using UnityEngine;
using UnityEngine.AI;
using UnityEngine.InputSystem;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Test yardimcisi: Z tusu imlecin altindaki zemine rastgele bir zombi koyar (dalga sistemi gelene kadar).
    /// </summary>
    public class ZombieSpawner : MonoBehaviour
    {
        public Camera cam;
        public GameObject[] prefabs;
        public Key key = Key.Z;

        void Update()
        {
            var kb = Keyboard.current; var mouse = Mouse.current;
            if (kb == null || mouse == null || prefabs == null || prefabs.Length == 0 || cam == null) return;
            if (!kb[key].wasPressedThisFrame) return;
            var ray = cam.ScreenPointToRay(mouse.position.ReadValue());
            if (!Physics.Raycast(ray, out var hit, 1000f, ~0, QueryTriggerInteraction.Ignore)) return;
            if (!NavMesh.SamplePosition(hit.point, out var nh, 2f, NavMesh.AllAreas)) return;
            Spawn(prefabs[Random.Range(0, prefabs.Length)], nh.position, Random.Range(0f, 360f));
        }

        public static GameObject Spawn(GameObject prefab, Vector3 at, float yaw)
        {
            var z = Instantiate(prefab, at, Quaternion.Euler(0f, yaw, 0f));
            z.name = prefab.name;
            return z;
        }
    }
}
