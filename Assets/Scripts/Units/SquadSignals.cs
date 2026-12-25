using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Tim el isaretleri: kimin, ne zaman isaret verecegi (hareketin kendisi WeaponHolder.Signals.cs).
    ///  Ilerle : duran tim yola cikarken lider kolunu one savurur; emir beklemez, isaret yolda verilir.
    ///           Omuz vurarak sirali cikis varsa verilmez (o zaten "git" isaretidir).
    ///  Dur    : tim yeterince yol alip varirken ilk varan (silahi uygun) asker yumrugunu kaldirir.
    ///  Hazir  : dur isaretinden sonra bazen uzaktaki asker bas parmagiyla onaylar; duvar dibi dizilmede arkadan one
    ///           omuz vurarak "hazir" iletilir.
    /// Ayni anda tek isaretci; tek basina gonderilen askere / yakininda arkadasi olmayana isaret yok.
    /// </summary>
    [System.Serializable]
    public class SquadSignals
    {
        [Tooltip("El isaretleri acik mi (tek anahtar: kapaliyken hicbir isaret verilmez)")]
        public bool enabled = true;
        [Tooltip("Herhangi iki isaret arasi en az sure (s)")]
        public float minGap = 4f;
        [Tooltip("Ayni isaretin tekrar verilmesi icin gecmesi gereken sure (s): ilerle, dur")]
        public float moveOutCooldown = 15f, haltCooldown = 12f;
        [Tooltip("Ilerle ve dur isareti icin en az yol (m); kisa yer degistirmelerde isaret yok")]
        public float minTravel = 5f;
        [Tooltip("Isareti gorecek arkadas bu mesafede olmali (m)")]
        public float audienceRange = 14f;
        [Tooltip("Dur isaretine 'hazir' cevabi verilme olasiligi")]
        [Range(0f, 1f)] public float replyChance = 0.5f;
        [Tooltip("Duvar dibine dizilince arkadan one omuz vurarak 'hazir' iletilsin")]
        public bool stackReadyTap = true;
        [Tooltip("Yakindaki arkadaslar isaret verene kisaca bakar")]
        public bool glances = true;

        readonly List<UnitController> group = new List<UnitController>();
        readonly Dictionary<UnitController, Vector3> startPos = new Dictionary<UnitController, Vector3>();
        readonly List<UnitController> stack = new List<UnitController>();
        Vector3 orderPoint;
        WeaponHolder active;
        UnitController replyTo;
        float orderTime, tick, nextAny, nextMove, nextHalt, lastMoving, arrivedFor, replyAt, stackAt;
        int stackNext;
        bool haltPending, stackPending;

        /// <summary>Yeni oturum (domain ve sahne durumu onceki Play'den kalmasin).</summary>
        public void Reset()
        {
            group.Clear(); startPos.Clear(); stack.Clear();
            active = null; replyTo = null;
            tick = nextAny = nextMove = nextHalt = arrivedFor = 0f;
            lastMoving = -100f;
            stackNext = -1;
            haltPending = stackPending = false;
        }

        static WeaponHolder Holder(UnitController u) => u != null && u.TryGetComponent(out WeaponHolder w) ? w : null;
        static UnitCombat Combat(UnitController u) => u != null && u.TryGetComponent(out UnitCombat c) ? c : null;
        static bool InContact(UnitController u) { var c = Combat(u); return c != null && (c.Engaged || c.InContact); }

        /// <summary>Oyuncu emri verildi; emirler uygulanmadan hemen once cagrilir. tapExit: siperden omuz vurarak cikilacak.</summary>
        public void OnOrder(Squad squad, List<UnitController> units, Vector3 point, bool tapExit)
        {
            foreach (var u in units) stack.Remove(u);
            if (units.Count < 2)
            {
                // tek asker timden ayrildi: kalanlarin varisi hala takip edilir
                foreach (var u in units) group.Remove(u);
                if (group.Count < 2) haltPending = false;
                return;
            }
            if (active != null && (active.Signal == HandSignal.Halt || active.Signal == HandSignal.Ready)) active.CancelSignal();
            group.Clear(); group.AddRange(units);
            startPos.Clear(); foreach (var u in units) startPos[u] = u.transform.position;
            orderPoint = point; orderTime = Time.time; arrivedFor = 0f;
            haltPending = stackPending = true; stackNext = -1; replyTo = null;
            if (!enabled || tapExit) return;

            float t = Time.time;
            if (t < nextMove || t < nextAny || t - lastMoving < 1.5f) return;   // zaten yoldaki tim yon degistirdi: isaret yok
            UnitController who = null; float best = float.MaxValue;
            foreach (var u in units)
            {
                if (InContact(u)) return;
                float d = Vector3.Distance(u.transform.position, point);
                if (d < minTravel || !Ready(u, units)) continue;
                if (u == squad.leader) d = -1f;   // once lider, yoksa hedefe en yakin
                if (d < best) { best = d; who = u; }
            }
            if (who != null && Give(squad, who, HandSignal.MoveOut, point)) nextMove = t + moveOutCooldown;
        }

        /// <summary>Isaret verebilir ve onu gorecek bir arkadasi var.</summary>
        bool Ready(UnitController u, List<UnitController> mates)
        {
            var w = Holder(u);
            if (w == null || !w.CanSignal) return false;
            foreach (var m in mates)
                if (m != null && m != u && !m.IsDead && (m.transform.position - u.transform.position).sqrMagnitude < audienceRange * audienceRange) return true;
            return false;
        }

        bool Give(Squad squad, UnitController who, HandSignal s, Vector3 point)
        {
            if (active != null && active.Signalling) return false;
            var w = Holder(who);
            if (w == null || !w.StartSignal(s, point)) return false;
            active = w;
            nextAny = Time.time + minGap;
            if (s == HandSignal.Ready && replyTo != null) w.GlanceAt(replyTo.transform.position, 0f, w.readyDuration * 0.7f);
            if (!glances) return true;
            foreach (var m in squad.Alive())
            {
                if (m == who || (m.transform.position - who.transform.position).sqrMagnitude > audienceRange * audienceRange) continue;
                if (s == HandSignal.Ready && m != replyTo) continue;
                var mw = Holder(m);
                // herkes ayni anda donmesin
                if (mw != null && !InContact(m)) mw.GlanceAt(who.transform.position, Random.Range(0.25f, 0.5f), Random.Range(0.6f, 0.9f));
            }
            return true;
        }

        public void Tick(Squad squad)
        {
            tick -= Time.deltaTime;
            if (tick > 0f) return;
            tick = 0.1f;
            float t = Time.time;
            foreach (var u in squad.Alive()) if (u.Speed > 0.3f) { lastMoving = t; break; }
            if (!enabled) { haltPending = stackPending = false; replyTo = null; return; }
            group.RemoveAll(u => u == null || u.IsDead);
            if (haltPending) Halt(squad, t);
            if (stackPending || stackNext >= 0) StackReady(t);
            if (replyTo != null && t >= replyAt) Reply(squad, t);
        }

        // ---------------- dur
        static bool Arriving(UnitController u)
        {
            if (u.Exiting || !u.TryGetComponent(out NavMeshAgent ag) || !ag.isActiveAndEnabled || !ag.isOnNavMesh || ag.pathPending) return false;
            return !ag.hasPath || ag.remainingDistance < Mathf.Max(0.35f, u.Speed * 0.3f);   // el, ayaklar dururken kalkmis olsun
        }

        bool Travelled(UnitController u) => startPos.TryGetValue(u, out var p) && (u.transform.position - p).sqrMagnitude > minTravel * minTravel;

        void Halt(Squad squad, float t)
        {
            if (t - orderTime < 1f) return;
            if (group.Count < 2 || t - orderTime > 120f) { haltPending = false; return; }
            UnitController who = null; float best = float.MaxValue; int arrived = 0;
            foreach (var u in group)
            {
                if (InContact(u)) { haltPending = false; return; }   // catisarak durdu
                if (!Arriving(u)) continue;
                arrived++;
                // yuksek siperde duvara yaslanir / yana kayar, dizilmede sessiz bekler: yumruk yok
                if (!Travelled(u) || u.Stacked || (u.Cover != null && !u.Cover.IsLow) || !Ready(u, group)) continue;
                float d = (u.transform.position - orderPoint).sqrMagnitude;
                if (d < best) { best = d; who = u; }
            }
            if (who != null)
            {
                haltPending = false;
                if (t < nextHalt || t < nextAny || !Give(squad, who, HandSignal.Halt, orderPoint)) return;
                nextHalt = t + haltCooldown;
                if (Random.value < replyChance) { replyTo = who; replyAt = t + Holder(who).haltDuration + 0.1f; }
                return;
            }
            arrivedFor = arrived == group.Count ? arrivedFor + 0.1f : 0f;
            if (arrivedFor > 1f) haltPending = false;
        }

        // ---------------- hazir
        void Reply(Squad squad, float t)
        {
            foreach (var u in group) if (InContact(u)) { replyTo = null; return; }   // catisma basladi
            UnitController who = null; float far = 0f;
            if (!replyTo.IsDead && t < replyAt + 2.5f)
                foreach (var u in group)
                {
                    if (u == replyTo || u.Speed > 0.2f || u.Stacked || !Ready(u, group)) continue;
                    Vector3 to = replyTo.transform.position - u.transform.position; to.y = 0f;
                    // sirti donuk asker (arka emniyet) onaylamaz: isaret kimseye gitmez
                    if (to.magnitude > audienceRange || Vector3.Angle(u.transform.forward, to) > 100f) continue;
                    if (to.magnitude > far) { far = to.magnitude; who = u; }
                }
            else { replyTo = null; return; }
            if (who != null && Give(squad, who, HandSignal.Ready, replyTo.transform.position)) replyTo = null;
        }

        /// <summary>Dizilme tamamlaninca en arkadaki ondekinin omzuna vurur, sira one kadar gider.</summary>
        void StackReady(float t)
        {
            if (stackPending)
            {
                if (group.Count < 2 || t - orderTime > 120f) { stackPending = false; return; }
                if (t - orderTime < 1f) return;
                stack.Clear(); UnitController lead = null;
                foreach (var u in group)
                {
                    if (InContact(u)) { stackPending = false; return; }
                    if (!Arriving(u)) return;
                    if (!u.Stacked) continue;
                    if (u.Speed > 0.1f) return;
                    stack.Add(u); if (u.StackLead) lead = u;
                }
                stackPending = false;
                if (!stackReadyTap || lead == null || stack.Count < 2) { stack.Clear(); return; }
                stack.Sort((a, b) => (b.transform.position - lead.transform.position).sqrMagnitude.CompareTo((a.transform.position - lead.transform.position).sqrMagnitude));
                stackNext = 0; stackAt = t + 1.1f;   // once duvara donus bitsin
                return;
            }
            if (t < stackAt) return;
            if (stackNext + 1 >= stack.Count) { stackNext = -1; stack.Clear(); return; }
            var me = stack[stackNext]; var next = stack[stackNext + 1];
            stackNext++;
            var w = Holder(me);
            if (w == null || next == null || me.IsDead || next.IsDead || !me.Stacked || !next.Stacked) return;
            if (InContact(me) || w.Reloading || w.Jabbing || w.Tapping || Vector3.Distance(me.transform.position, next.transform.position) > 1.4f) return;
            w.TapShoulder(next);
            stackAt = t + w.tapDuration + 0.1f;
        }
    }
}
