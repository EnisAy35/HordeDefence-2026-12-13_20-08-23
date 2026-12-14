using System.Collections;
using System.Collections.Generic;
using HordeDefence.Units;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.InputSystem;

namespace HordeDefence.Combat
{
    /// <summary>
    /// Zombi dalgalari: sokagin uzak ucundan (karsidan) gruplar halinde cikar, us kapisina kosarlar.
    ///  Geri sayim -> dogum -> catisma (dalga zombileri olene kadar) -> ara -> sonraki dalga.
    ///  Her dalga daha kalabalik ve dayanikli; 3. dalgadan sonra iri (Brute) zombiler katilir.
    ///  N: sonraki dalgayi hemen baslat. Ana us kamyonu (HQ) yikilirsa oyun biter (R: yeniden).
    /// </summary>
    public class WaveSpawner : MonoBehaviour
    {
        public enum Phase { Countdown, Spawning, Fighting, GameOver }

        [Tooltip("Walker, Brute, Female (ada gore ayrilir)")]
        public GameObject[] prefabs;
        [Tooltip("Dogum hatti merkezi (sokagin uzak ucu)")]
        public Vector3 spawnCenter = new Vector3(0f, 0f, -56f);
        public float spawnWidth = 16f;
        public float firstDelay = 20f;
        public float breakTime = 25f;
        [Tooltip("Ilk dalga zombi sayisi ve her dalgada artis")]
        public int baseCount = 8, perWave = 4;
        [Tooltip("Dalga basina can artisi (oran)")]
        public float hpPerWave = 0.08f;
        public Key nextWaveKey = Key.N;
        public Key restartKey = Key.R;

        [Header("Kosu hizlari (m/s)")]
        public float walkerRun = 2.2f, bruteRun = 1.6f, femaleRun = 3.0f;

        public Phase State { get; private set; } = Phase.Countdown;
        public int Wave { get; private set; }
        public float Countdown { get; private set; }
        /// <summary>Bu dalgada henuz dogmamis + hayattaki dalga zombisi.</summary>
        public int Remaining => toSpawn + alive.Count;
        public int Kills { get; private set; }
        public string LostReason { get; private set; }

        readonly List<Health> alive = new List<Health>();
        int toSpawn;
        GameObject walker, brute, female;

        void Awake()
        {
            foreach (var p in prefabs)
            {
                if (p == null) continue;
                if (p.name.Contains("Brute")) brute = p;
                else if (p.name.Contains("Female")) female = p;
                else walker = p;
            }
            Countdown = firstDelay;
        }

        void OnEnable() => Structure.Destroyed += OnStructureDestroyed;
        void OnDisable() => Structure.Destroyed -= OnStructureDestroyed;

        void OnStructureDestroyed(Structure s)
        {
            if (s.kind != StructureKind.HQ || State == Phase.GameOver) return;
            State = Phase.GameOver;
            LostReason = $"{s.displayName} yikildi";
            StopAllCoroutines();
        }

        void Update()
        {
            var kb = Keyboard.current;
            if (State == Phase.GameOver)
            {
                if (kb != null && kb[restartKey].wasPressedThisFrame) Restart();
                return;
            }
            alive.RemoveAll(h => !Health.Alive(h));
            switch (State)
            {
                case Phase.Countdown:
                    Countdown -= Time.deltaTime;
                    if (Countdown <= 0f || (kb != null && kb[nextWaveKey].wasPressedThisFrame)) StartWave();
                    break;
                case Phase.Spawning:
                    if (toSpawn <= 0) State = Phase.Fighting;
                    break;
                case Phase.Fighting:
                    if (alive.Count == 0) { State = Phase.Countdown; Countdown = breakTime; }
                    else if (kb != null && kb[nextWaveKey].wasPressedThisFrame) StartWave();   // erken cagir: ust uste binir
                    break;
            }
        }

        /// <summary>Sahneyi bastan yukler.</summary>
        public static void Restart()
        {
            var sc = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
#if UNITY_EDITOR
            UnityEditor.SceneManagement.EditorSceneManager.LoadSceneInPlayMode(sc.path,
                new UnityEngine.SceneManagement.LoadSceneParameters(UnityEngine.SceneManagement.LoadSceneMode.Single));
#else
            UnityEngine.SceneManagement.SceneManager.LoadScene(sc.buildIndex);
#endif
        }

        /// <summary>Sonraki dalgayi hemen baslatir.</summary>
        public void StartWave()
        {
            if (State == Phase.GameOver) return;
            Wave++;
            int n = baseCount + perWave * (Wave - 1);
            toSpawn += n;
            State = Phase.Spawning;
            StartCoroutine(SpawnRoutine(n, Wave));
        }

        IEnumerator SpawnRoutine(int n, int wave)
        {
            int spawned = 0;
            while (spawned < n && State != Phase.GameOver)
            {
                // 2-4'lu gruplar, sokak boyunca farkli seritlerden
                int group = Mathf.Min(n - spawned, Random.Range(2, 5));
                float laneX = Random.Range(-spawnWidth * 0.5f, spawnWidth * 0.5f);
                for (int i = 0; i < group; i++)
                {
                    SpawnOne(wave, laneX);   // NavMesh bulunamazsa o zombi atlanir
                    spawned++; toSpawn--;
                    yield return new WaitForSeconds(Random.Range(0.15f, 0.4f));
                }
                yield return new WaitForSeconds(Random.Range(1.0f, 2.2f));
            }
        }

        GameObject Pick(int wave)
        {
            float r = Random.value;
            float bruteP = wave >= 3 ? Mathf.Min(0.08f + 0.02f * (wave - 3), 0.2f) : 0f;
            float femaleP = 0.25f;
            if (brute != null && r < bruteP) return brute;
            if (female != null && r < bruteP + femaleP) return female;
            return walker != null ? walker : (female != null ? female : brute);
        }

        bool SpawnOne(int wave, float laneX)
        {
            var pf = Pick(wave);
            if (pf == null) return false;
            Vector3 p = spawnCenter + new Vector3(laneX + Random.Range(-1.2f, 1.2f), 0f, Random.Range(-2f, 2f));
            if (!NavMesh.SamplePosition(p, out var nh, 4f, NavMesh.AllAreas)) return false;
            var z = ZombieSpawner.Spawn(pf, nh.position, 0f);   // yuz: +Z (usse dogru)
            var ai = z.GetComponent<ZombieAI>();
            var h = z.GetComponent<Health>();
            if (h != null)
            {
                h.SetMax(h.maxHp * (1f + hpPerWave * (wave - 1)));
                h.Died += _ => Kills++;
                alive.Add(h);
            }
            if (ai != null)
            {
                ai.SetSpeed(pf == brute ? bruteRun : pf == female ? femaleRun : walkerRun);
                ai.Alert();
            }
            return true;
        }
    }
}
