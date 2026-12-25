// Zombi havuzu denetimi (Play modunda, TestArena acikken; ~25 s). Ayni zombiyi 3 tur dogurur/oldurur, her turda taze prefab kopyasiyla karsilastirir:
//   unity command script run --file Tools/Unity/ZombiePoolCheck.cs --entry ZombiePoolCheck.Run --timeout 60
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using HordeDefence.Combat;
using HordeDefence.Units;
using UnityEngine;
using UnityEngine.AI;

public static class ZombiePoolCheck
{
    static StringBuilder log; static int fails;
    static void Is(bool ok, string what) { if (!ok) { fails++; log.AppendLine("HATA: " + what); } }
    static async Task Wait(float s) { float t = Time.time; while (Time.time - t < s) await Awaitable.NextFrameAsync(); }
    static T Priv<T>(object o, string f) => (T)o.GetType().GetField(f, BindingFlags.NonPublic | BindingFlags.Instance).GetValue(o);

    public static async Task<string> Run()
    {
        log = new StringBuilder(); fails = 0; Application.runInBackground = true;
        var waves = Object.FindAnyObjectByType<WaveSpawner>();
        waves.enabled = false;   // dalga baslamasin; SpawnOne dogrudan cagrilir
        var soldiers = Object.FindObjectsByType<UnitCombat>();
        foreach (var s in soldiers) s.enabled = false;
        var spawnOne = typeof(WaveSpawner).GetMethod("SpawnOne", BindingFlags.NonPublic | BindingFlags.Instance);
        var zones = new[] { GoreZone.Head, GoreZone.ArmL, GoreZone.LegR };
        foreach (var prefab in waves.prefabs)
        {
            // ayri havuz anahtari yok: once havuzda bu turden kalan varsa o cikar, sonraki turlarda ayni nesne beklenir
            NavMesh.SamplePosition(new Vector3(0f, 0f, -20f), out var nh, 4f, NavMesh.AllAreas);
            var fresh = Object.Instantiate(prefab, nh.position + Vector3.right * 4f, Quaternion.identity);
            var fh = fresh.GetComponent<Health>(); var fa = fresh.GetComponent<ZombieAI>();
            GameObject first = null;
            for (int round = 0; round < 3; round++)
            {
                string at = $"{prefab.name} tur {round}";
                var z = ZombieSpawner.Spawn(prefab, nh.position, 90f);
                if (first == null) first = z;
                Is(z == first, at + ": havuzdan ayni nesne cikmadi");
                var h = z.GetComponent<Health>(); var ai = z.GetComponent<ZombieAI>(); var gore = z.GetComponent<ZombieGore>();
                var an = z.GetComponentInChildren<Animator>(); var ag = z.GetComponent<NavMeshAgent>();
                await Awaitable.NextFrameAsync(); await Awaitable.NextFrameAsync();
                Is(Health.Alive(h) && h.Hp == fh.Hp && h.maxHp == fh.maxHp, $"{at}: can {h.Hp}/{h.maxHp}");
                Is(Health.Zombies.Count(x => x == h) == 1, at + ": takim listesi");
                Is(ai.enabled && ai.Target == null && !ai.Aggro && ai.moveSpeed == fa.moveSpeed, $"{at}: AI hedef/hiz {ai.moveSpeed}");
                Is(ag.enabled && ag.isOnNavMesh && ag.speed > 0.5f * ai.moveSpeed && ag.speed < 1.5f * ai.moveSpeed, $"{at}: agent {ag.speed}");
                Is((z.transform.position - nh.position).magnitude < 0.5f, at + ": konum");
                Is(an.enabled && !an.GetBool("Dead") && an.GetCurrentAnimatorStateInfo(0).shortNameHash == fresh.GetComponentInChildren<Animator>().GetCurrentAnimatorStateInfo(0).shortNameHash, at + ": animator durumu");
                Is(z.GetComponentsInChildren<Rigidbody>(true).Length == 0 && z.GetComponentsInChildren<CharacterJoint>(true).Length == 0, at + ": ragdoll artigi");
                Is(!z.GetComponent<ZombieRagdoll>().Active, at + ": ragdoll etkin");
                Is(z.GetComponentsInChildren<Collider>(true).Length == fresh.GetComponentsInChildren<Collider>(true).Length && z.GetComponentsInChildren<Collider>().All(c => c.enabled), at + ": collider");
                Is(!System.Enum.GetValues(typeof(GoreZone)).Cast<GoreZone>().Any(gore.Severed) && Priv<float[]>(gore, "zoneDamage").All(d => d == 0f), at + ": gore");
                var bz = z.GetComponentsInChildren<Transform>(true); var bf = fresh.GetComponentsInChildren<Transform>(true);
                Is(bz.Length == bf.Length, $"{at}: cocuk sayisi {bz.Length}/{bf.Length}");
                for (int i = 1; i < Mathf.Min(bz.Length, bf.Length); i++)
                {
                    Is((bz[i].localScale - bf[i].localScale).magnitude < 1e-3f, $"{at}: olcek {bz[i].name}");
                    if (!bz[i].name.Contains("pelvis") && !bz[i].name.Contains("Root")) Is((bz[i].localPosition - bf[i].localPosition).magnitude < 0.01f, $"{at}: kemik konumu {bz[i].name}");
                }
                // kirlet: dalga cani, hiz, hedef, sonra uzuv kopararak oldur (kopma olasiligi 1)
                h.SetMax(h.maxHp * 2f); ai.SetSpeed(3f); ai.Alert();
                await Wait(0.4f);
                Is(ai.Aggro && ag.velocity.magnitude > 0.1f, at + ": saldiriya gecmedi");
                float chance = gore.limbOnDeathChance; gore.limbOnDeathChance = 1f;
                ai.corpseTime = 0.8f + 0.2f * round;   // ragdoll durulmadan havuza donus: en zor durum
                int died = 0; System.Action<GameObject> count = _ => died++; h.Died += count;
                gore.PreHit(zones[round], 9999f, Vector3.forward);
                h.Damage(9999f, null, h.AimPoint); h.Damage(9999f, null, h.AimPoint);
                h.Died -= count; gore.limbOnDeathChance = chance;
                Is(died == 1 && !Health.Zombies.Contains(h), at + ": olum olayi " + died);
                await Wait(0.3f);
                Is(gore.Severed(zones[round]) && z.GetComponent<ZombieRagdoll>().Active && z.GetComponentsInChildren<Rigidbody>().Length > 3, at + ": kopma/ragdoll olmadi");
                await Wait(1.1f);
                Is(!z.activeSelf, at + ": havuza donmedi");
            }
            first.GetComponent<ZombieAI>().corpseTime = fa.corpseTime;
            Object.Destroy(fresh);
        }
        // oldurme sayaci: ayni dalga zombileri 2 tur, her olum bir kez; sonra havuzdan test dogumu sayilmaz
        var kind = waves.kinds.ToArray(); waves.kinds.RemoveAll(k => k.prefab != waves.prefabs[0]);
        int k0 = waves.Kills;
        for (int round = 0; round < 2; round++)
        {
            for (int i = 0; i < 5; i++) spawnOne.Invoke(waves, new object[] { 3, 0f });
            var alive = Priv<System.Collections.Generic.List<Health>>(waves, "alive"); 
            Is(waves.Remaining == 5, $"kalan {waves.Remaining} (5 beklenir)");
            foreach (var h in alive.ToArray()) { h.GetComponent<ZombieAI>().corpseTime = 0.2f; h.Damage(1e5f, null, h.AimPoint); }
            alive.RemoveAll(h => !Health.Alive(h));
            Is(waves.Kills - k0 == 5 * (round + 1) && waves.Remaining == 0, $"tur {round}: oldurme {waves.Kills - k0}, kalan {waves.Remaining}");
            await Wait(0.5f);
        }
        waves.kinds.Clear(); waves.kinds.AddRange(kind);
        var pad = ZombieSpawner.Spawn(waves.prefabs[0], new Vector3(0f, 0f, -20f), 0f);
        pad.GetComponent<ZombieAI>().corpseTime = 0.2f;
        pad.GetComponent<Health>().Damage(1e5f, null, pad.transform.position);
        Is(waves.Kills - k0 == 10, $"havuzdan cikan test zombisi dalga oldurmesi sayildi ({waves.Kills - k0})");
        foreach (var s in soldiers) if (s != null) s.enabled = true;
        return $"{(fails == 0 ? "TAMAM" : fails + " HATA")}, {waves.prefabs.Length} tur zombi x 3 tur\n{log}";
    }
}
