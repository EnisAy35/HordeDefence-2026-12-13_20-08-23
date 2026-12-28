using System.Collections.Generic;
using HordeDefence.Combat;
using HordeDefence.Units;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.InputSystem;

namespace HordeDefence.RTS
{
    /// <summary>
    /// Men of War tarzi kontrol:
    ///  Sol tik: asker sec | Sol surukle: kutu secimi | Shift: secime ekle/cikar | Cift sol tik: ekrandaki ayni siniftan herkesi sec
    ///  Sag tik: yuru | Cift sag tik: kos | X: dur | Ctrl+1..9: grup ata, 1..9: grubu sec
    ///  Siper yakinina sag tik: secililer en yakin bos siper noktalarina dagilir (hedefte beyaz hayalet gorunur)
    ///  Secili askerler varken fare siperin uzerinde gezinirse: nereye gececekleri soluk hayaletlerle onizlenir
    /// </summary>
    public class SelectionManager : MonoBehaviour
    {
        public Camera cam;
        public float dragThreshold = 12f;
        public float doubleClickTime = 0.3f;
        public float formationSpacing = 1.3f;
        [Tooltip("Tiklanan noktaya bu mesafedeki siper noktasi varsa siper emri olur")]
        public float coverSnapRadius = 2.0f;
        [Tooltip("Birlik, ilk siperin etrafinda bu yaricap icindeki bos siperlere dagilir")]
        public float coverSpreadRadius = 7f;
        [Tooltip("Siperler birbirine bu kadar yakinsa tim yolda CQB duzeninde gider (m)")]
        public float coverGroupSpread = 8f;
        public Color boxColor = new Color(0.55f, 0.85f, 0.45f, 1f);
        [Range(0f, 1f)] public float previewAlpha = 0.2f;

        /// <summary>UI katmani atar: fare bir UI ogesinin uzerindeyse oyun dunyasi tiklamalari yok sayilir.</summary>
        public static System.Func<Vector2, bool> IsPointerOverUI;
        /// <summary>Secim degisince (UI paneli icin).</summary>
        public event System.Action SelectionChanged;

        readonly List<UnitController> selected = new List<UnitController>();
        readonly Dictionary<int, List<UnitController>> groups = new Dictionary<int, List<UnitController>>();
        readonly Dictionary<UnitController, GameObject> previewGhosts = new Dictionary<UnitController, GameObject>();

        Vector2 dragStart;
        bool dragging, pressing;
        float lastLeftClick = -1, lastRightClick = -1;
        Texture2D white;

        public IReadOnlyList<UnitController> Selected => selected;

        void Awake()
        {
            if (cam == null) cam = Camera.main;
            white = Texture2D.whiteTexture;
        }

        void Update()
        {
            var mouse = Mouse.current;
            var kb = Keyboard.current;
            if (mouse == null) return;
            Vector2 mp = mouse.position.ReadValue();
            bool shift = kb != null && kb.shiftKey.isPressed;
            bool overUI = IsPointerOverUI != null && IsPointerOverUI(mp);
            if (UI.BuildPanel.Placing || UI.BombPanel.Dragging) { pressing = dragging = false; Visuals.Highlight.Hover = null; HidePreview(); return; }   // bina dikiliyor: tiklamalar onun
            UpdatePreview(mp, overUI); HoverBuilding(mp, overUI);
            // G: ana kapiyi ac/kapat (askerler disari cikar; acikken zombiler de iceri girer)
            if (kb != null && kb.gKey.wasPressedThisFrame && Combat.Structure.LiveGate is Combat.Structure gt) gt.ToggleOpen();
            if (overUI && !pressing) return;

            // ---- sol tik / kutu secimi
            if (mouse.leftButton.wasPressedThisFrame) { pressing = true; dragging = false; dragStart = mp; }
            if (pressing && !dragging && (mp - dragStart).sqrMagnitude > dragThreshold * dragThreshold) dragging = true;
            if (mouse.leftButton.wasReleasedThisFrame && pressing)
            {
                pressing = false;
                if (dragging) BoxSelect(dragStart, mp, shift);
                else if (!ClickSpawnPad(mp) && !ClickGate(mp) && !ClickVehicle(mp, shift) && !ClickBuilding(mp)) ClickSelect(mp, shift);
                dragging = false;
            }

            // ---- sag tik: yuru, cift sag tik: kos
            // olen askerler secimden duser
            if (selected.RemoveAll(u => u == null || u.IsDead) > 0) SelectionChanged?.Invoke();

            bool any = selected.Count > 0 || cars.Count > 0;
            if (mouse.rightButton.wasPressedThisFrame && any && ZombieUnderCursor(mp) is Combat.Health zt)
            {
                foreach (var v in cars) if (v != null) v.ForceTarget(zt);
                // sag tik zombiye: secili askerler yalnizca ona nisan alir (olene ya da yeni emre kadar)
                CancelWaiting();
                foreach (var u in selected)
                {
                    var c = u.GetComponent<UnitCombat>();
                    if (c != null) c.ForceTarget(zt);
                }
                MoveMarker.Spawn(zt.transform.position, new Color(1f, 0.25f, 0.2f, 1f));
            }
            else if (mouse.rightButton.wasPressedThisFrame && any)
            {
                bool run = Time.unscaledTime - lastRightClick < doubleClickTime;
                lastRightClick = Time.unscaledTime;
                if (GroundPoint(mp, out var point)) { if (cars.Count > 0) MoveMarker.Spawn(point, new Color(0.5f, 0.85f, 1f, 1f)); MoveCars(point); IssueMove(point, run); }
            }

            if (kb == null) return;
            if (kb.xKey.wasPressedThisFrame) { CancelWaiting(); foreach (var u in selected) u.Stop(); foreach (var v in cars) if (v != null) v.Stop(); }

            // ---- kontrol gruplari
            for (int i = 1; i <= 9; i++)
            {
                var key = kb[(Key)((int)Key.Digit1 + i - 1)];
                if (!key.wasPressedThisFrame) continue;
                if (kb.ctrlKey.isPressed) groups[i] = new List<UnitController>(selected);
                else if (groups.TryGetValue(i, out var g)) { g.RemoveAll(u => u == null || u.IsDead); if (g.Count > 0) SetSelection(g, shift); }
            }
        }

        // ================= emir dagitimi: siperden sirali cikis (omuz vurarak) =================
        [Tooltip("Sirali cikista bir askerin cikisindan sonraki askerin omuz vurusuna kadar bekleme (s)")]
        public float staggerGap = 0.12f;
        [Tooltip("Omuz vurulabilecek en uzak arkadas (m, merkezden merkeze)")]
        public float tapRange = 1.4f;
        [Tooltip("Tiklanan nokta duvar dibi dizilme hattina bu kadar yakinsa tim duvara dizilir (m)")]
        public float stackSnapRadius = 1.0f;

        Dictionary<UnitController, System.Action> pending;
        /// <summary>Sirali cikista sirasini bekleyen askerler ve emirleri; siper emriyse gidecekleri siper (baskasina verilmez).</summary>
        readonly Dictionary<UnitController, System.Action> waiting = new Dictionary<UnitController, System.Action>();
        readonly Dictionary<UnitController, CoverPoint> waitingCover = new Dictionary<UnitController, CoverPoint>();
        readonly Dictionary<UnitController, CoverPoint> planned = new Dictionary<UnitController, CoverPoint>();   // son emirde dagitilan siperler

        /// <summary>Emir toplanirken birikir (asker basina sirali), toplama yoksa hemen uygulanir.</summary>
        void Order(UnitController u, System.Action a)
        {
            if (pending == null) { a(); return; }
            pending[u] = pending.TryGetValue(u, out var prev) ? prev + a : a;
        }

        /// <summary>Yalnizca secililerin bekleyen emrini siler; siradaki diger askerler kendi emrine devam eder.</summary>
        void CancelWaiting()
        {
            foreach (var u in selected) { waiting.Remove(u); waitingCover.Remove(u); }
        }

        bool ReservedByOther(CoverPoint c)
        {
            foreach (var kv in waitingCover)
                if (kv.Value == c && kv.Key != null && !kv.Key.IsDead && !selected.Contains(kv.Key)) return true;
            return false;
        }

        /// <summary>
        /// Yuruyerek (tek tik) siperden/dizilmeden cikan askerler sirayla cikar: hedefe en uzak olan once,
        /// her biri cikmadan once siradaki (hedefe daha yakin) arkadasin omzuna vurur. Kosuda (cift tik) hepsi hemen.
        /// </summary>
        void Dispatch(Dictionary<UnitController, System.Action> orders, Vector3 point, bool run)
        {
            // kacinma sirasi: hedefe en yakin en onemli (40), arkadakiler sirayla ona yol verir
            var ranked = new List<UnitController>();
            foreach (var kv in orders) if (kv.Key != null) ranked.Add(kv.Key);
            ranked.Sort((a, b) => (a.transform.position - point).sqrMagnitude.CompareTo((b.transform.position - point).sqrMagnitude));
            for (int i = 0; i < ranked.Count; i++) ranked[i].SetMovePriority(40 + i);

            Squad.OrderGiven(ranked, point, !run && TapExit(ranked));   // el isaretleri (ilerle, varista dur)

            var queue = new List<UnitController>();
            foreach (var kv in orders)
            {
                var u = kv.Key;
                if (!run && u != null && (u.InCover || u.Stacked)) queue.Add(u);
                else kv.Value();
            }
            if (queue.Count == 0) return;
            if (queue.Count == 1) { orders[queue[0]](); return; }
            queue.Sort((a, b) => (b.transform.position - point).sqrMagnitude.CompareTo((a.transform.position - point).sqrMagnitude));
            foreach (var u in queue)
            {
                waiting[u] = orders[u];
                if (planned.TryGetValue(u, out var c)) waitingCover[u] = c;
            }
            StartCoroutine(Staggered(queue, orders));
        }

        /// <summary>Siperden/dizilmeden cikacaklardan en az ikisi omuz vuracak kadar yakin mi.</summary>
        bool TapExit(List<UnitController> units)
        {
            for (int i = 0; i < units.Count; i++)
                for (int j = i + 1; j < units.Count; j++)
                    if ((units[i].InCover || units[i].Stacked) && (units[j].InCover || units[j].Stacked) &&
                        Vector3.Distance(units[i].transform.position, units[j].transform.position) <= tapRange) return true;
            return false;
        }

        System.Collections.IEnumerator Staggered(List<UnitController> queue, Dictionary<UnitController, System.Action> orders)
        {
            // bu siradaki emri hala bekliyor mu (yeni emir ya da X almadiysa)
            bool Waits(UnitController u) => u != null && !u.IsDead && waiting.TryGetValue(u, out var a) && a == orders[u];
            for (int i = 0; i < queue.Count; i++)
            {
                var u = queue[i];
                if (!Waits(u)) continue;
                UnitController next = null;
                for (int j = i + 1; j < queue.Count && next == null; j++)
                    if (Waits(queue[j])) next = queue[j];
                var wh = u.GetComponent<WeaponHolder>();
                if (next != null && wh != null && wh.enabled &&
                    Vector3.Distance(u.transform.position, next.transform.position) <= tapRange)
                {
                    wh.TapShoulder(next);
                    // el omza degdigi an cikis baslar (vurus ayni zamanda 'git' isareti)
                    yield return new WaitForSeconds(wh.tapDuration * 0.6f);
                }
                if (Waits(u)) { waiting.Remove(u); waitingCover.Remove(u); orders[u](); }
                if (i < queue.Count - 1) yield return new WaitForSeconds(staggerGap);
            }
        }

        // ================= duvar dibi dizilme (stack) =================
        /// <summary>Tiklama bir dizilme hattina yakinsa secililer duvara dizilir; sigmayanlar geri doner.</summary>
        List<UnitController> AssignStack(Vector3 point, List<UnitController> units, bool run)
        {
            var plan = PlanStack(point, units, out var line);
            if (plan.Count == 0) return units;
            var rest = new List<UnitController>(units);
            for (int i = 0; i < plan.Count; i++)
            {
                var (u, slot) = plan[i]; bool lead = i == 0;
                rest.Remove(u);
                Order(u, () => u.StackAt(line.Slot(slot), line.Facing, lead, run));
            }
            return rest;
        }

        /// <summary>Dizilme plani: gecide en yakin adam onde; askerler duvar boyunca kendi siralarina gore eslenir.</summary>
        List<(UnitController unit, int slot)> PlanStack(Vector3 point, List<UnitController> units, out StackLine line)
        {
            var plan = new List<(UnitController, int)>();
            line = StackLine.Near(point, stackSnapRadius);
            if (line == null || units.Count == 0) return plan;
            int n = Mathf.Min(units.Count, line.Capacity);
            var ln = line;
            // gecide (hattin onune) en yakin olan one: yollari kesismesin
            var sorted = new List<UnitController>(units);
            sorted.Sort((a, b) => (a.transform.position - ln.Slot(0)).sqrMagnitude.CompareTo((b.transform.position - ln.Slot(0)).sqrMagnitude));
            for (int i = 0; i < n; i++) plan.Add((sorted[i], i));
            return plan;
        }

        /// <summary>Test zombi kapisina tiklandi mi: tiklandiysa bir zombi cikarir (secim degismez).</summary>
        bool ClickSpawnPad(Vector2 mp)
        {
            if (!Physics.Raycast(cam.ScreenPointToRay(mp), out var hit, 1000f)) return false;
            var pad = hit.collider.GetComponentInParent<Combat.ZombieSpawnPad>();
            if (pad == null) return false;
            pad.Spawn();
            return true;
        }

        /// <summary>Kapiya tik: ac/kapat. Acik kapinin kanadi duvarin icinde: kapi acikligina tik (birim secmiyorsa) sayilir.</summary>
        bool ClickGate(Vector2 mp)
        {
            var gate = Combat.Structure.LiveGate;
            var ray = cam.ScreenPointToRay(mp);
            if (gate == null || !Physics.Raycast(ray, out var hit, 1000f, ~0, QueryTriggerInteraction.Ignore)) return false;
            if (hit.collider.GetComponentInParent<Combat.Structure>() != gate &&
                !(gate.IsOpen && gate.DoorwayHit(ray, hit.distance) && UnitUnderCursor(mp) == null)) return false;
            gate.ToggleOpen();
            return true;
        }

        /// <summary>Binaya tik: yukseltme menusu (o noktada asker yoksa). Bos yere tik menuyu kapatir.</summary>
        bool ClickBuilding(Vector2 mp)
        {
            var menu = UI.BuildingMenu.Instance;
            if (menu == null) return false;
            Buildings.BuildingSite site = null; Buildings.BaseBuilding built = null;
            if (UnitUnderCursor(mp) == null) Buildings.BuildingPicker.Pick(cam.ScreenPointToRay(mp), out site, out built);
            if (site != null) menu.Open(site); else if (built != null) menu.Open(built); else menu.Close();
            return site != null || built != null;
        }

        Buildings.BuildingSite hoverSite; Buildings.BaseBuilding hoverBuilt;
        /// <summary>Fare altindaki bina hafifce parlar: tiklanabilir oldugu gorunur. Asker seciliyken kapali (emir verilirken goz yormasin).</summary>
        void HoverBuilding(Vector2 mp, bool overUI)
        {
            Buildings.BuildingSite site = null; Buildings.BaseBuilding built = null; var menu = UI.BuildingMenu.Instance;
            if (!overUI && !dragging && selected.Count == 0 && cars.Count == 0 && Application.isFocused && UnitUnderCursor(mp) == null) Buildings.BuildingPicker.Pick(cam.ScreenPointToRay(mp), out site, out built);
            if (menu != null && (site != null && menu.Site == site || built != null && menu.Built == built)) { site = null; built = null; }   // secili olan zaten parliyor
            if (site == hoverSite && built == hoverBuilt && (site != null || built != null) == (Visuals.Highlight.Hover != null)) return;
            hoverSite = site; hoverBuilt = built; Visuals.Highlight.Hover = Buildings.BuildingPicker.Outline(site, built);
        }

        Combat.Health ZombieUnderCursor(Vector2 mp)
        {
            var ray = cam.ScreenPointToRay(mp);
            var hits = Physics.SphereCastAll(ray, 0.35f, 500f, ~0, QueryTriggerInteraction.Ignore);
            Combat.Health best = null; float bd = float.MaxValue;
            foreach (var h in hits)
            {
                var hp = h.collider.GetComponentInParent<Combat.Health>();
                if (!Combat.Health.Alive(hp) || hp.team != Combat.Team.Zombie) continue;
                if (h.distance < bd) { bd = h.distance; best = hp; }
            }
            return best;
        }

        void ClickSelect(Vector2 mp, bool additive)
        {
            var unit = UnitUnderCursor(mp);
            bool dbl = Time.unscaledTime - lastLeftClick < doubleClickTime;
            lastLeftClick = Time.unscaledTime;

            if (unit != null && dbl)
            {
                var same = new List<UnitController>();
                foreach (var u in UnitController.All)
                    if (u.unitType == unit.unitType && OnScreen(u.transform.position)) same.Add(u);
                SetSelection(same, additive);
                return;
            }
            if (unit == null) { if (!additive) SetSelection(null, false); return; }
            if (additive) Toggle(unit);
            else SetSelection(new List<UnitController> { unit }, false);
        }

        void BoxSelect(Vector2 a, Vector2 b, bool additive)
        {
            var rect = Rect.MinMaxRect(Mathf.Min(a.x, b.x), Mathf.Min(a.y, b.y), Mathf.Max(a.x, b.x), Mathf.Max(a.y, b.y));
            var inBox = new List<UnitController>();
            foreach (var u in UnitController.All)
            {
                var sp = cam.WorldToScreenPoint(u.transform.position + Vector3.up * 0.9f);
                if (sp.z > 0 && rect.Contains(sp)) inBox.Add(u);
            }
            SetSelection(inBox, additive);
            foreach (var v in Vehicle.All)
            {
                var sp = cam.WorldToScreenPoint(v.transform.position + Vector3.up);
                if (sp.z > 0 && rect.Contains(sp) && !v.IsDead && !cars.Contains(v)) SelectVehicle(v, true);
            }
        }

        void SetSelection(List<UnitController> units, bool additive)
        {
            // olu asker secilemez; yalniz olu istendiyse mevcut secim bozulmaz
            if (units != null && units.Count > 0)
            {
                units = units.FindAll(u => u != null && !u.IsDead);
                if (units.Count == 0) return;
            }
            if (!additive)
            {
                foreach (var u in selected) if (u != null) u.SetSelected(false);
                selected.Clear(); ClearCars();
            }
            if (units != null)
                foreach (var u in units)
                    if (u != null && !selected.Contains(u)) { u.SetSelected(true); selected.Add(u); }
            SelectionChanged?.Invoke();
        }

        // ================= araclar (askerlerle birlikte secilebilir) =================
        readonly List<Vehicle> cars = new List<Vehicle>();
        public IReadOnlyList<Vehicle> Cars => cars;

        public void SelectVehicle(Vehicle v, bool additive)
        {
            if (v == null || v.IsDead) return;
            if (!additive) SetSelection(null, false);
            if (cars.Remove(v)) v.SetSelected(false); else { cars.Add(v); v.SetSelected(true); }
            SelectionChanged?.Invoke();
        }
        void ClearCars() { foreach (var v in cars) if (v != null) v.SetSelected(false); cars.Clear(); }

        bool ClickVehicle(Vector2 mp, bool additive)
        {
            if (!Physics.Raycast(cam.ScreenPointToRay(mp), out var hit, 1000f, ~0, QueryTriggerInteraction.Ignore)) return false;
            var v = hit.collider.GetComponentInParent<Vehicle>(); if (v == null || v.IsDead) return false;
            SelectVehicle(v, additive); return true;
        }

        /// <summary>Araclar noktanin cevresine yan yana dagilir; askerler de seciliyse arkalarinda kalir.</summary>
        void MoveCars(Vector3 point)
        {
            cars.RemoveAll(v => v == null || v.IsDead); if (cars.Count == 0) return;
            Vector3 dir = point - cars[0].transform.position; dir.y = 0f; Vector3 right = Vector3.Cross(Vector3.up, dir.sqrMagnitude > 0.1f ? dir.normalized : Vector3.forward);
            for (int i = 0; i < cars.Count; i++) cars[i].MoveTo(point + right * ((i - (cars.Count - 1) * 0.5f) * 3.6f) + (selected.Count > 0 ? dir.normalized * 3.5f : Vector3.zero));
        }

        /// <summary>Tek askeri secime ekler/cikarir (UI kartina Shift+tik).</summary>
        public void Toggle(UnitController u)
        {
            if (u == null || u.IsDead) return;
            if (selected.Remove(u)) u.SetSelected(false);
            else { selected.Add(u); u.SetSelected(true); }
            SelectionChanged?.Invoke();
        }

        public bool IsSelected(UnitController u) => selected.Contains(u);

        /// <summary>Disaridan (test/AI/UI) secim.</summary>
        public void Select(IEnumerable<UnitController> units, bool additive = false) => SetSelection(new List<UnitController>(units), additive);

        /// <summary>Disaridan (test/AI/UI) hareket veya siper emri: sag tikla ayni.</summary>
        public void CommandMove(Vector3 point, bool run) => IssueMove(point, run);

        void IssueMove(Vector3 point, bool run)
        {
            selected.RemoveAll(u => u == null || u.IsDead);
            if (selected.Count == 0) return;
            CancelWaiting();
            planned.Clear();
            pending = new Dictionary<UnitController, System.Action>();
            // duvar dibine tik: dizilme (kose siperinden once gelir); degilse siper
            var rest = StackLine.Near(point, stackSnapRadius) != null
                ? AssignStack(point, new List<UnitController>(selected), run)
                : AssignCover(point, run);
            if (rest.Count > 0) Formation(rest, point, run);
            var orders = pending; pending = null;
            Dispatch(orders, point, run);
        }

        /// <summary>
        /// Siper plani: tiklanan yerin yakininda siper varsa en yakin bos siperden baslayip cevredeki bos siperleri
        /// tiklanan noktaya yakinlik sirasiyla alir; askerlerle soldan saga eslestirir (yollar kesismez).
        /// Siper bulamayan askerler 'rest' listesinde doner.
        /// </summary>
        List<(UnitController unit, CoverPoint cover)> PlanCover(Vector3 point, out List<UnitController> rest)
        {
            var plan = new List<(UnitController, CoverPoint)>();
            rest = new List<UnitController>(selected);
            bool Usable(CoverPoint c) => (c.IsFree || selected.Contains(c.occupant)) && !ReservedByOther(c);
            CoverPoint anchor = null; float best = coverSnapRadius * coverSnapRadius;
            foreach (var c in CoverPoint.All)
            {
                if (!Usable(c)) continue;
                float d = (c.transform.position - point).sqrMagnitude;
                if (d < best) { best = d; anchor = c; }
            }
            if (anchor == null || rest.Count == 0) return plan;

            var candidates = new List<CoverPoint>();
            foreach (var c in CoverPoint.All)
                if (Usable(c) && (c.transform.position - anchor.transform.position).sqrMagnitude <= coverSpreadRadius * coverSpreadRadius)
                    candidates.Add(c);
            candidates.Sort((a, b) => (a.transform.position - point).sqrMagnitude.CompareTo((b.transform.position - point).sqrMagnitude));
            if (candidates.Count > rest.Count) candidates.RemoveRange(rest.Count, candidates.Count - rest.Count);

            Vector3 right = Vector3.Cross(Vector3.up, anchor.Facing).normalized;
            candidates.Sort((a, b) => Vector3.Dot(a.transform.position, right).CompareTo(Vector3.Dot(b.transform.position, right)));
            var units = new List<UnitController>(rest);
            units.Sort((a, b) => (a.transform.position - point).sqrMagnitude.CompareTo((b.transform.position - point).sqrMagnitude));
            var chosen = units.GetRange(0, candidates.Count);
            chosen.Sort((a, b) => Vector3.Dot(a.transform.position, right).CompareTo(Vector3.Dot(b.transform.position, right)));
            for (int i = 0; i < candidates.Count; i++)
            {
                plan.Add((chosen[i], candidates[i]));
                rest.Remove(chosen[i]);
            }
            return plan;
        }

        List<UnitController> AssignCover(Vector3 point, bool run)
        {
            var plan = PlanCover(point, out var rest);
            foreach (var (u, c) in plan) { var uu = u; var cc = c; planned[uu] = cc; Order(uu, () => uu.TakeCover(cc, run)); }
            CoverSectors(plan, run);
            HidePreview();
            return rest;
        }

        /// <summary>
        /// Tim yakin siperlere (birbirine en fazla coverGroupSpread m) yuruyerek gidiyorsa yolda CQB gozetleme yonleri:
        /// ondekiler onu, yanlar yanlari, en arkadaki arkayi kollar (Formation ile ayni dagilim). Varinca siper yonune doner.
        /// </summary>
        void CoverSectors(List<(UnitController unit, CoverPoint cover)> plan, bool run)
        {
            int n = plan.Count;
            if (n < 2 || run) return;
            Vector3 uc = Vector3.zero, cc = Vector3.zero;
            foreach (var (u, c) in plan) { uc += u.transform.position; cc += c.transform.position; }
            uc /= n; cc /= n;
            for (int i = 0; i < n; i++)
                for (int j = i + 1; j < n; j++)
                    if (Vector3.Distance(plan[i].cover.transform.position, plan[j].cover.transform.position) > coverGroupSpread) return;
            Vector3 fwd = cc - uc; fwd.y = 0f;
            if (fwd.magnitude < 4f) return;   // zaten yakindalar: dogrudan siperlere
            fwd.Normalize();
            Vector3 right = Vector3.Cross(Vector3.up, fwd);

            var secs = new List<float>(Sectors(n));
            // once on, sonra yan, en son arka; ayni grupta soldan saga
            float Rank(float a) { float m = Mathf.Abs(a); return m <= 60f ? 0 : m < 135f ? 1 : 2; }
            secs.Sort((a, b) => Rank(a) != Rank(b) ? Rank(a).CompareTo(Rank(b)) : Norm(a).CompareTo(Norm(b)));
            var units = new List<UnitController>();
            foreach (var (u, _) in plan) units.Add(u);
            units.Sort((a, b) => Vector3.Dot(b.transform.position, fwd).CompareTo(Vector3.Dot(a.transform.position, fwd)));
            int k = 0;
            while (k < n)
            {
                int j = k; while (j < n && Rank(secs[j]) == Rank(secs[k])) j++;
                var grp = units.GetRange(k, j - k);
                grp.Sort((a, b) => Vector3.Dot(a.transform.position, right).CompareTo(Vector3.Dot(b.transform.position, right)));
                for (int i = 0; i < grp.Count; i++) { var uu = grp[i]; float sec = secs[k + i]; Order(uu, () => uu.SetSector(sec, fwd, true)); }
                k = j;
            }
        }

        /// <summary>Fare siper yakinindayken secili askerlerin gececegi yerleri soluk hayaletlerle gosterir.</summary>
        void UpdatePreview(Vector2 mp, bool overUI)
        {
            selected.RemoveAll(u => u == null);
            if (selected.Count == 0 || dragging || overUI || !Application.isFocused || !GroundPoint(mp, out var point)) { HidePreview(); return; }
            bool stackHover = StackLine.Near(point, stackSnapRadius) != null;
            List<UnitController> restP;
            List<(UnitController unit, CoverPoint cover)> plan;
            if (stackHover) { plan = new List<(UnitController unit, CoverPoint cover)>(); restP = new List<UnitController>(selected); }
            else plan = PlanCover(point, out restP);
            var shown = new HashSet<UnitController>();
            if (stackHover)
            {
                var sp = PlanStack(point, restP, out var line);
                foreach (var (u, slot) in sp)
                {
                    if (u.Stacked && (u.transform.position - line.Slot(slot)).sqrMagnitude < 0.04f) continue;
                    if (!previewGhosts.TryGetValue(u, out var g) || g == null)
                        previewGhosts[u] = g = CoverGhost.Create(u.ghostPrefab, $"{u.name}_PreviewGhost");
                    CoverGhost.PlaceAt(g, line.Slot(slot), Quaternion.LookRotation(line.Facing, Vector3.up), previewAlpha);
                    shown.Add(u);
                }
            }
            foreach (var (u, c) in plan)
            {
                if (u.Cover == c) continue;   // zaten oraya gidiyor/orada
                if (!previewGhosts.TryGetValue(u, out var g) || g == null)
                    previewGhosts[u] = g = CoverGhost.Create(u.ghostPrefab, $"{u.name}_PreviewGhost");
                CoverGhost.Place(g, c, previewAlpha);
                shown.Add(u);
            }
            foreach (var kv in previewGhosts)
                if (kv.Value != null && !shown.Contains(kv.Key)) kv.Value.SetActive(false);
        }

        void HidePreview()
        {
            foreach (var g in previewGhosts.Values) if (g != null && g.activeSelf) g.SetActive(false);
        }

        /// <summary>
        /// CQB gozetleme yonleri (emir yonune gore derece): once on capraz ikili, sonra arka, sonra yanlar,
        /// tim buyudukce tam on, arka caprazlar... 1 kisi: on. 2: on + arka. 3: iki on capraz + arka. 4: + sol. 5: + sag.
        /// </summary>
        static readonly float[] SectorOrder = { -30f, 30f, 180f, -90f, 90f, 0f, -150f, 150f, -60f, 60f, -120f, 120f };

        public static float[] Sectors(int n)
        {
            if (n <= 1) return new[] { 0f };
            if (n == 2) return new[] { 0f, 180f };
            var r = new float[n];
            for (int i = 0; i < n; i++) r[i] = SectorOrder[i % SectorOrder.Length];
            return r;
        }

        /// <summary>
        /// Tim (CQB) dizilisi: onu kollayanlar onde, yanlari kollayanlar ortada (sol/sag kolda), arka emniyet en arkada;
        /// iki kol halinde, sira araligi formationSpacing*1.35. Asker sayisi buyudukce sira eklenir.
        /// Yururken herkes kendi yonunu kollar (taktik yuruyus); varinca o yone doner.
        /// </summary>
        void Formation(List<UnitController> group, Vector3 point, bool run)
        {
            int n = group.Count;
            Vector3 centre = Vector3.zero;
            foreach (var u in group) centre += u.transform.position;
            centre /= n;
            Vector3 fwd = point - centre; fwd.y = 0;
            if (fwd.sqrMagnitude < 0.01f) fwd = group[0].transform.forward;
            fwd.y = 0; fwd.Normalize();
            Vector3 right = Vector3.Cross(Vector3.up, fwd);

            // yuvalar: (yanal x, ileri z, sektor)
            var sectors = Sectors(n);
            var front = new List<float>(); var flank = new List<float>(); var rear = new List<float>();
            foreach (var a in sectors)
            {
                float m = Mathf.Abs(a);
                if (m <= 60f) front.Add(a); else if (m < 135f) flank.Add(a); else rear.Add(a);
            }
            float row = formationSpacing * 1.35f, file = formationSpacing * 0.7f;
            var slots = new List<(float x, float z, float sector)>();
            float z = 0f;
            void Row(List<float> secs)
            {
                secs.Sort((a, b) => Norm(a).CompareTo(Norm(b)));   // soldan saga
                for (int i = 0; i < secs.Count; i++)
                    slots.Add(((i - (secs.Count - 1) * 0.5f) * file * 2f / Mathf.Max(1, secs.Count - 1) * (secs.Count > 1 ? 1f : 0f), z, secs[i]));
                z -= row;
            }
            // sol ve sag kollar ayni sirada (biri solda biri sagda)
            for (int i = 0; i < front.Count; i += 2) Row(front.GetRange(i, Mathf.Min(2, front.Count - i)));
            var left = flank.FindAll(a => a < 0); var rightF = flank.FindAll(a => a > 0);
            for (int i = 0; i < Mathf.Max(left.Count, rightF.Count); i++)
            {
                var pair = new List<float>();
                if (i < left.Count) pair.Add(left[i]);
                if (i < rightF.Count) pair.Add(rightF[i]);
                Row(pair);
            }
            for (int i = 0; i < rear.Count; i += 2) Row(rear.GetRange(i, Mathf.Min(2, rear.Count - i)));
            // tek kisilik siralar kolda kalsin: yanlar kendi tarafina
            for (int i = 0; i < slots.Count; i++)
            {
                var sl = slots[i];
                if (Mathf.Abs(sl.x) < 0.01f && Mathf.Abs(sl.sector) > 60f && Mathf.Abs(sl.sector) < 135f)
                    slots[i] = (Mathf.Sign(sl.sector) * file, sl.z, sl.sector);
            }
            // dizilisin ortasi tiklanan noktaya
            float zMid = 0f; foreach (var sl in slots) zMid += sl.z; zMid /= slots.Count;

            // en ondeki asker en on yuvaya; ayni sirada soldan saga (yollar kesismesin)
            var units = new List<UnitController>(group);
            units.Sort((a, b) => Vector3.Dot(b.transform.position, fwd).CompareTo(Vector3.Dot(a.transform.position, fwd)));
            int k = 0;
            while (k < slots.Count)
            {
                int j = k; while (j < slots.Count && Mathf.Approximately(slots[j].z, slots[k].z)) j++;
                var rowSlots = slots.GetRange(k, j - k); rowSlots.Sort((a, b) => a.x.CompareTo(b.x));
                var rowUnits = units.GetRange(k, j - k);
                rowUnits.Sort((a, b) => Vector3.Dot(a.transform.position, right).CompareTo(Vector3.Dot(b.transform.position, right)));
                for (int i = 0; i < rowSlots.Count; i++)
                {
                    var sl = rowSlots[i];
                    Vector3 pos = point + right * sl.x + fwd * (sl.z - zMid);
                    if (NavMesh.SamplePosition(pos, out var hit, 2f, NavMesh.AllAreas)) pos = hit.position;
                    var uu = rowUnits[i]; float sec = sl.sector; bool tac = n >= 2 && !run; var pp = pos;
                    Order(uu, () => { uu.SetSector(sec, fwd, tac); uu.MoveTo(pp, run); });
                }
                k = j;
            }
            MoveMarker.Spawn(point, run ? new Color(1f, 0.75f, 0.25f, 1f) : new Color(0.5f, 0.95f, 0.45f, 1f));
        }

        static float Norm(float a) { a = Mathf.Repeat(a + 180f, 360f) - 180f; return a; }

        UnitController UnitUnderCursor(Vector2 mp)
        {
            var ray = cam.ScreenPointToRay(mp);
            if (Physics.Raycast(ray, out var hit, 500f))
            {
                var u = hit.collider.GetComponentInParent<UnitController>();
                if (u != null) return u;
            }
            // ust kameradan kucuk gorunen askerler icin ekranda yakinlik toleransi
            UnitController best = null; float bestD = 22f * 22f;
            foreach (var u in UnitController.All)
            {
                var sp = cam.WorldToScreenPoint(u.transform.position + Vector3.up * 0.9f);
                if (sp.z <= 0) continue;
                float d = ((Vector2)sp - mp).sqrMagnitude;
                if (d < bestD) { bestD = d; best = u; }
            }
            return best;
        }

        bool GroundPoint(Vector2 mp, out Vector3 point)
        {
            var ray = cam.ScreenPointToRay(mp);
            point = default;
            if (!Physics.Raycast(ray, out var hit, 1000f)) return false;
            if (NavMesh.SamplePosition(hit.point, out var nh, 3f, NavMesh.AllAreas)) { point = nh.position; return true; }
            return false;
        }

        bool OnScreen(Vector3 p)
        {
            var v = cam.WorldToViewportPoint(p);
            return v.z > 0 && v.x >= 0 && v.x <= 1 && v.y >= 0 && v.y <= 1;
        }

        void OnGUI()
        {
            if (!dragging || Mouse.current == null) return;
            Vector2 a = dragStart, b = Mouse.current.position.ReadValue();
            // GUI koordinatlari: y asagi
            var r = Rect.MinMaxRect(Mathf.Min(a.x, b.x), Screen.height - Mathf.Max(a.y, b.y), Mathf.Max(a.x, b.x), Screen.height - Mathf.Min(a.y, b.y));
            var fill = boxColor; fill.a = 0.12f;
            GUI.color = fill; GUI.DrawTexture(r, white);
            GUI.color = boxColor;
            GUI.DrawTexture(new Rect(r.xMin, r.yMin, r.width, 1), white);
            GUI.DrawTexture(new Rect(r.xMin, r.yMax - 1, r.width, 1), white);
            GUI.DrawTexture(new Rect(r.xMin, r.yMin, 1, r.height), white);
            GUI.DrawTexture(new Rect(r.xMax - 1, r.yMin, 1, r.height), white);
            GUI.color = Color.white;
        }
    }
}
