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
        static void ResetStatics() { All.Clear(); }

        public string squadName = "Alfa";
        public UnitController leader;
        public List<UnitController> members = new List<UnitController>();

        [Tooltip("Tim el isaretleri: dur, ilerle, dusman goruldu, hazir")]
        public SquadSignals signals = new SquadSignals();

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
