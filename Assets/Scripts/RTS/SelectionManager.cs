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
    /// </summary>
    public class SelectionManager : MonoBehaviour
    {
        public Camera cam;
        public float dragThreshold = 6f;
        public float doubleClickTime = 0.3f;
        public float formationSpacing = 1.3f;
        [Tooltip("Tiklanan noktaya bu mesafedeki siper noktasi varsa siper emri olur")]
        public float coverSnapRadius = 2.0f;
        [Tooltip("Birlik, ilk siperin etrafinda bu yaricap icindeki bos siperlere dagilir")]
        public float coverSpreadRadius = 7f;
        public Color boxColor = new Color(0.55f, 0.85f, 0.45f, 1f);

        readonly List<UnitController> selected = new List<UnitController>();
        readonly Dictionary<int, List<UnitController>> groups = new Dictionary<int, List<UnitController>>();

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

            // ---- sol tik / kutu secimi
            if (mouse.leftButton.wasPressedThisFrame) { pressing = true; dragging = false; dragStart = mp; }
            if (pressing && !dragging && (mp - dragStart).sqrMagnitude > dragThreshold * dragThreshold) dragging = true;
            if (mouse.leftButton.wasReleasedThisFrame && pressing)
            {
                pressing = false;
                if (dragging) BoxSelect(dragStart, mp, shift);
                else ClickSelect(mp, shift);
                dragging = false;
            }

            // ---- sag tik: yuru, cift sag tik: kos
            if (mouse.rightButton.wasPressedThisFrame && selected.Count > 0)
            {
                bool run = Time.unscaledTime - lastRightClick < doubleClickTime;
                lastRightClick = Time.unscaledTime;
                if (GroundPoint(mp, out var point)) IssueMove(point, run);
            }

            if (kb == null) return;
            if (kb.xKey.wasPressedThisFrame) foreach (var u in selected) u.Stop();

            // ---- kontrol gruplari
            for (int i = 1; i <= 9; i++)
            {
                var key = kb[(Key)((int)Key.Digit1 + i - 1)];
                if (!key.wasPressedThisFrame) continue;
                if (kb.ctrlKey.isPressed) groups[i] = new List<UnitController>(selected);
                else if (groups.TryGetValue(i, out var g)) { g.RemoveAll(u => u == null); SetSelection(g, shift); }
            }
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
            if (additive)
            {
                if (selected.Contains(unit)) { unit.SetSelected(false); selected.Remove(unit); }
                else { unit.SetSelected(true); selected.Add(unit); }
            }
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
        }

        void SetSelection(List<UnitController> units, bool additive)
        {
            if (!additive)
            {
                foreach (var u in selected) if (u != null) u.SetSelected(false);
                selected.Clear();
            }
            if (units == null) return;
            foreach (var u in units)
                if (u != null && !selected.Contains(u)) { u.SetSelected(true); selected.Add(u); }
        }

        /// <summary>Disaridan (test/AI/UI) secim.</summary>
        public void Select(IEnumerable<UnitController> units, bool additive = false) => SetSelection(new List<UnitController>(units), additive);

        /// <summary>Disaridan (test/AI/UI) hareket veya siper emri: sag tikla ayni.</summary>
        public void CommandMove(Vector3 point, bool run) => IssueMove(point, run);

        void IssueMove(Vector3 point, bool run)
        {
            selected.RemoveAll(u => u == null);
            if (selected.Count == 0) return;
            var rest = AssignCover(point, run);
            if (rest.Count > 0) Formation(rest, point, run);
        }

        /// <summary>
        /// Tiklanan yerin yakininda siper varsa: en yakin bos siperden baslayip cevredeki bos siperleri
        /// tiklanan noktaya yakinlik sirasiyla alir, her birine kalan askerlerden en yakinini atar.
        /// Siper bulamayan askerleri dondurur (onlar dizilisle gider).
        /// </summary>
        List<UnitController> AssignCover(Vector3 point, bool run)
        {
            var rest = new List<UnitController>(selected);
            bool Usable(CoverPoint c) => c.IsFree || selected.Contains(c.occupant);
            CoverPoint anchor = null; float best = coverSnapRadius * coverSnapRadius;
            foreach (var c in CoverPoint.All)
            {
                if (!Usable(c)) continue;
                float d = (c.transform.position - point).sqrMagnitude;
                if (d < best) { best = d; anchor = c; }
            }
            if (anchor == null) return rest;

            var candidates = new List<CoverPoint>();
            foreach (var c in CoverPoint.All)
                if (Usable(c) && (c.transform.position - anchor.transform.position).sqrMagnitude <= coverSpreadRadius * coverSpreadRadius)
                    candidates.Add(c);
            candidates.Sort((a, b) => (a.transform.position - point).sqrMagnitude.CompareTo((b.transform.position - point).sqrMagnitude));
            if (candidates.Count > rest.Count) candidates.RemoveRange(rest.Count, candidates.Count - rest.Count);

            // soldan saga: adaylari ve askerleri ayni eksende siralayip eslestir -> yollar kesismez
            Vector3 right = Vector3.Cross(Vector3.up, anchor.Facing).normalized;
            candidates.Sort((a, b) => Vector3.Dot(a.transform.position, right).CompareTo(Vector3.Dot(b.transform.position, right)));
            var units = new List<UnitController>(rest);
            units.Sort((a, b) => (a.transform.position - point).sqrMagnitude.CompareTo((b.transform.position - point).sqrMagnitude));
            var chosen = units.GetRange(0, candidates.Count);
            chosen.Sort((a, b) => Vector3.Dot(a.transform.position, right).CompareTo(Vector3.Dot(b.transform.position, right)));
            for (int i = 0; i < candidates.Count; i++)
            {
                chosen[i].TakeCover(candidates[i], run);
                rest.Remove(chosen[i]);
            }
            return rest;
        }

        /// <summary>Hedef etrafinda sirali (kare) dizilis; birlik merkezine gore yonlenir.</summary>
        void Formation(List<UnitController> group, Vector3 point, bool run)
        {
            int n = group.Count;
            Vector3 centre = Vector3.zero;
            foreach (var u in group) centre += u.transform.position;
            centre /= n;
            Vector3 fwd = point - centre; fwd.y = 0;
            if (fwd.sqrMagnitude < 0.01f) fwd = Vector3.forward;
            fwd.Normalize();
            Vector3 right = Vector3.Cross(Vector3.up, fwd);
            int cols = Mathf.CeilToInt(Mathf.Sqrt(n));

            // en yakin askeri en yakin slota: basit sirali atama (sagdan sola projeksiyona gore)
            var order = new List<UnitController>(group);
            order.Sort((x, y) => Vector3.Dot(x.transform.position, right).CompareTo(Vector3.Dot(y.transform.position, right)));
            for (int i = 0; i < n; i++)
            {
                int row = i / cols, col = i % cols;
                int inRow = Mathf.Min(cols, n - row * cols);
                Vector3 slot = point + right * ((col - (inRow - 1) * 0.5f) * formationSpacing) - fwd * (row * formationSpacing);
                if (NavMesh.SamplePosition(slot, out var hit, 2f, NavMesh.AllAreas)) slot = hit.position;
                order[i].MoveTo(slot, run);
            }
            MoveMarker.Spawn(point, run ? new Color(1f, 0.75f, 0.25f, 1f) : new Color(0.5f, 0.95f, 0.45f, 1f));
        }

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
