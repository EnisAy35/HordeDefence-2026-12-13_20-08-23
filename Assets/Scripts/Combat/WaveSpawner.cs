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
    ///  Her dalga daha kalabalik ve dayanikli; turler (ZombieKind) dalgaya gore katilir: Runner/Fat 2., Brute 3. dalgadan.
    ///  N: sonraki dalgayi hemen baslat. Ana us kamyonu (HQ) yikilirsa oyun biter (R: yeniden).
    /// </summary>
    public class WaveSpawner : MonoBehaviour
    {
        public enum Phase { Countdown, Spawning, Fighting, GameOver }

        /// <summary>Dalgada cikabilecek zombi turu: hangi dalgadan itibaren, ne siklikla, hangi kosu hiziyla.</summary>
        [System.Serializable]
        public class ZombieKind
        {
            public GameObject prefab;
            [Tooltip("Dalgada kosu hizi (m/s)")] public float runSpeed = 2.2f;
            [Tooltip("Bu dalgadan itibaren cikar")] public int fromWave = 1;
            [Tooltip("Secilme agirligi; her dalgada artis ve ust sinir")] public float weight = 1f, weightPerWave = 0f, maxWeight = 1f;
            public float WeightAt(int wave) => wave < fromWave ? 0f : Mathf.Min(weight + weightPerWave * (wave - fromWave), Mathf.Max(weight, maxWeight));
        }

        [Tooltip("Zombi prefablari. 'kinds' bossa her biri adina gore varsayilan ayarla eklenir (yeni tur = prefab ekle)")]
        public GameObject[] prefabs;
        [Tooltip("Istege bagli: tur basina ayar (bossa prefablardan uretilir)")]
        public List<ZombieKind> kinds = new List<ZombieKind>();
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

        public Phase State { get; private set; } = Phase.Countdown;
        public int Wave { get; private set; }
        public float Countdown { get; private set; }
        /// <summary>Bu dalgada henuz dogmamis + hayattaki dalga zombisi.</summary>
        public int Remaining => toSpawn + alive.Count;
        public int Kills { get; private set; }
        public string LostReason { get; private set; }

        readonly List<Health> alive = new List<Health>();
        int toSpawn;

        void Awake()
        {
            if (kinds.Count == 0 && prefabs != null)
                foreach (var p in prefabs) if (p != null) kinds.Add(DefaultKind(p));
            Countdown = firstDelay;
        }

        /// <summary>Bilinen turlerin varsayilan dalga ayarlari (GDD 4.7); bilinmeyen tur Walker gibi davranir.</summary>
        public static ZombieKind DefaultKind(GameObject p)
        {
            string n = p.name;
            if (n.Contains("Brute"))  return new ZombieKind { prefab = p, runSpeed = 1.6f, fromWave = 3, weight = 0.1f, weightPerWave = 0.03f, maxWeight = 0.3f };
            if (n.Contains("Female")) return new ZombieKind { prefab = p, runSpeed = 3.0f, fromWave = 1, weight = 0.33f };
            if (n.Contains("Runner")) return new ZombieKind { prefab = p, runSpeed = 3.6f, fromWave = 2, weight = 0.15f, weightPerWave = 0.03f, maxWeight = 0.35f };
            if (n.Contains("Fat"))    return new ZombieKind { prefab = p, runSpeed = 1.3f, fromWave = 2, weight = 0.12f, weightPerWave = 0.02f, maxWeight = 0.25f };
            return new ZombieKind { prefab = p, runSpeed = 2.2f, fromWave = 1, weight = 1f };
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

        ZombieKind Pick(int wave)
        {
            float sum = 0f;
            foreach (var k in kinds) if (k.prefab != null) sum += k.WeightAt(wave);
            if (sum <= 0f) return null;
            float r = Random.value * sum;
            foreach (var k in kinds)
            {
                if (k.prefab == null) continue;
                if ((r -= k.WeightAt(wave)) <= 0f) return k;
            }
            return null;
        }

        /// <summary>Dogum yeri: zemin yuksekliginde NavMesh; tepedeyse baska yer dener.</summary>
        bool GroundPoint(Vector3 p, float laneX, out NavMeshHit hit)
        {
            for (int i = 0; i < 12; i++)
            {
                if (NavMesh.SamplePosition(p, out hit, 4f, NavMesh.AllAreas) && hit.position.y < spawnCenter.y + 0.45f) return true;
                p = spawnCenter + new Vector3(Mathf.Clamp(laneX + Random.Range(-1.5f, 1.5f) * (1 + i * 0.5f), -spawnWidth * 0.5f, spawnWidth * 0.5f), 0f, Random.Range(-2.5f, 2.5f));
            }
            hit = default;
            return false;
        }

        bool SpawnOne(int wave, float laneX)
        {
            var kind = Pick(wave);
            if (kind == null) return false;
            var pf = kind.prefab;
            Vector3 p = spawnCenter + new Vector3(laneX + Random.Range(-1.2f, 1.2f), 0f, Random.Range(-2f, 2f));
            // araba kaputlari da yurunebilir ada sayilir: orada dogan zombi inemez ve dalga bitmez
            if (!GroundPoint(p, laneX, out var nh)) return false;
            var z = ZombieSpawner.Spawn(pf, nh.position, 0f);   // yuz: +Z (usse dogru)
            var ai = z.GetComponent<ZombieAI>();
            var h = z.GetComponent<Health>();
            if (h != null)
            {
                h.SetMax(h.maxHp * (1f + hpPerWave * (wave - 1)));
                // olumde aboneligi birakir: havuzdan tekrar cikan zombi iki kez sayilmaz
                void OnKill(GameObject _) { h.Died -= OnKill; Kills++; }
                h.Died += OnKill;
                alive.Add(h);
            }
            if (ai != null)
            {
                ai.SetSpeed(kind.runSpeed);
                ai.Alert();
            }
            return true;
        }
    }
}
