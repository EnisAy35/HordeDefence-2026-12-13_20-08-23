using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>Tim: uyeler ve tim lideri. Tim butonu / lider isareti tum uyeleri secer.</summary>
    public class Squad : MonoBehaviour
    {
        public static readonly List<Squad> All = new List<Squad>();
        // Domain reload kapali (hizli Play): statik liste onceki oturumdan kalmasin
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { All.Clear(); RosterChanged = null; }

        public string squadName = "Alfa";
        public UnitController leader;
        public List<UnitController> members = new List<UnitController>();

        [Tooltip("Tim el isaretleri: dur, ilerle, dusman goruldu, hazir")]
        public SquadSignals signals = new SquadSignals();

        public const int Size = 3;
        static readonly string[] Names = { "Alfa", "Bravo", "Charlie", "Delta", "Eko", "Foxtrot", "Golf", "Hotel", "India", "Juliet", "Kilo", "Lima" };
        /// <summary>Tim kuruldu ya da uyeleri degisti (panel yenilenir).</summary>
        public static event System.Action RosterChanged;

        /// <summary>Yeni asker: eksigi olan ilk time katilir, yoksa yeni tim kurar. Olenin yeri dolar; lider olduyse ilk hayattaki uye lider olur.</summary>
        public static Squad Enlist(UnitController u)
        {
            Squad s = null; int Living(Squad q) { int n = 0; foreach (var _ in q.Alive()) n++; return n; }
            foreach (var q in All) if (s == null && Living(q) < Size) s = q;
            if (s == null)
            {
                string name = System.Array.Find(Names, n => !All.Exists(q => q.squadName == n)) ?? "Tim " + (All.Count + 1);
                s = new GameObject("Squad_" + name).AddComponent<Squad>(); s.squadName = name;
            }
            s.members.RemoveAll(m => m == null || m.IsDead); s.members.Add(u);
            if (s.leader == null || s.leader.IsDead) s.leader = s.members[0];
            RosterChanged?.Invoke(); return s;
        }

        void OnEnable() { if (!All.Contains(this)) All.Add(this); signals.Reset(); }
        void Update() => signals.Tick(this);

        /// <summary>Oyuncu bir gruba yuruyus/siper emri verdi (emirler uygulanmadan hemen once). tapExit: omuz vurarak sirali cikis.</summary>
        public static void OrderGiven(List<UnitController> units, Vector3 point, bool tapExit)
        {
            foreach (var s in All)
            {
                var mine = units.FindAll(s.members.Contains);
                if (mine.Count > 0) s.signals.OnOrder(s, mine, point, tapExit);
            }
        }

        void OnDisable() { All.Remove(this); }

        /// <summary>Hayattaki uyeler (yok edilmis olanlar atlanir).</summary>
        public IEnumerable<UnitController> Alive()
        {
            foreach (var m in members) if (m != null && !m.IsDead) yield return m;
        }
    }
}
