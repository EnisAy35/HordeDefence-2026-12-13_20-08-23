using System.Collections.Generic;
using HordeDefence.Buildings;
using HordeDefence.Combat;
using HordeDefence.Units;
using TMPro;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.InputSystem;

namespace HordeDefence.UI
{
    /// <summary>Sag alttaki insa paneli ve bina yerlestirme: karta tikla, yer sec, sol tik diker. R: dondur, Shift: ust uste dik, sag tik / Esc: vazgec.</summary>
    [RequireComponent(typeof(Canvas))]
    public class BuildPanel : MonoBehaviour
    {
        public static BuildPanel Instance { get; private set; }
        /// <summary>Yerlestirme sirasinda (ve bittigi karede) oyun dunyasi tiklamalari bekler.</summary>
        public static bool Placing => Instance != null && (Instance.data != null || Time.frameCount == Instance.endedAt);

        public BaseBuildingData[] buildings;
        public Material gridMaterial, ghostMaterial;
        [Tooltip("Bina dikilebilen yol alani: x, z, en, boy (m). Kaldirimlar gecis icin bos kalir")] public Rect area = new Rect(-10, 9, 20, 36);
        const float Cell = 0.5f;

        Camera cam; BaseBuildingData data; int endedAt = -1, turn; bool[] busy; int cols, rows;
        GameObject ghost, grid; Material ghostMat, gridMat; Texture2D mask; Vector3 at; bool valid; string why;
        TextMeshProUGUI hint; RectTransform hintBox; readonly List<UiHover> cards = new List<UiHover>();

        void Awake() { Instance = this; cam = Camera.main; cols = Mathf.RoundToInt(area.width / Cell); rows = Mathf.RoundToInt(area.height / Cell); Build(); }
        void OnDestroy() { End(); if (Instance == this) Instance = null; }

        public BaseBuildingData Current => data;
        public bool Valid => valid;

        // ================= yerlestirme =================
        public void Begin(BaseBuildingData d)
        {
            bool same = data == d; End(); if (same || d == null) return;
            data = d; turn = 0; BuildingMenu.Instance?.Close(); MarkBusy();
            ghostMat = new Material(ghostMaterial); ghost = new GameObject("BuildGhost");
            foreach (var mf in d.prefab.model.GetComponentsInChildren<MeshFilter>())
            {
                var g = new GameObject(mf.name).transform; g.SetParent(ghost.transform, false);
                g.SetPositionAndRotation(d.prefab.model.InverseTransformPoint(mf.transform.position), Quaternion.Inverse(d.prefab.model.rotation) * mf.transform.rotation); g.localScale = mf.transform.lossyScale;
                g.gameObject.AddComponent<MeshFilter>().sharedMesh = mf.sharedMesh; var r = g.gameObject.AddComponent<MeshRenderer>(); var m = new Material[mf.sharedMesh.subMeshCount]; System.Array.Fill(m, ghostMat); r.sharedMaterials = m; r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            grid = GameObject.CreatePrimitive(PrimitiveType.Quad); DestroyImmediate(grid.GetComponent<Collider>()); grid.name = "BuildGrid"; grid.transform.SetPositionAndRotation(new Vector3(area.center.x, 0.09f, area.center.y), Quaternion.Euler(90, 0, 0)); grid.transform.localScale = new Vector3(area.width, area.height, 1);
            gridMat = new Material(gridMaterial); gridMat.SetTexture("_Mask", mask); gridMat.SetVector("_Area", new Vector4(area.x, area.y, area.width, area.height)); var gr = grid.GetComponent<MeshRenderer>(); gr.sharedMaterial = gridMat; gr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            hintBox.gameObject.SetActive(true); Refresh(); Move(new Vector3(area.center.x, 0, area.center.y));
        }

        public void End()
        {
            if (data == null) return; data = null; valid = false; endedAt = Time.frameCount;
            Destroy(ghost); Destroy(grid); Destroy(ghostMat); Destroy(gridMat); if (hintBox != null) hintBox.gameObject.SetActive(false); Refresh();
        }

        /// <summary>Dolu hucreler: 0.35 m'den yuksek her engel, siper noktalarinin cevresi ve binalarin cikis yollari.</summary>
        void MarkBusy()
        {
            Physics.SyncTransforms(); busy = new bool[cols * rows]; var found = new Collider[32]; var half = new Vector3(Cell / 2 - 0.02f, 1.2f, Cell / 2 - 0.02f);
            for (int y = 0; y < rows; y++) for (int x = 0; x < cols; x++)
            {
                int n = Physics.OverlapBoxNonAlloc(new Vector3(area.x + (x + 0.5f) * Cell, 1.55f, area.y + (y + 0.5f) * Cell), half, found, Quaternion.identity, ~0, QueryTriggerInteraction.Ignore);
                for (int i = 0; i < n && !busy[y * cols + x]; i++) { var h = found[i].GetComponentInParent<Health>(); busy[y * cols + x] = h == null || h.team == Team.Structure || h.GetComponent<Vehicle>() != null; }
            }
            foreach (var c in CoverPoint.All) Fill(new Rect(c.transform.position.x - 0.9f, c.transform.position.z - 0.9f, 1.8f, 1.8f));
            foreach (var b in BaseBuilding.All) if (b.Alive) Fill(Exit(b.data, b.transform.position, b.transform.rotation));
            if (mask == null) mask = new Texture2D(cols, rows, TextureFormat.R8, false) { filterMode = FilterMode.Point, wrapMode = TextureWrapMode.Clamp };
            var px = new Color32[busy.Length]; for (int i = 0; i < px.Length; i++) px[i] = busy[i] ? new Color32(255, 0, 0, 255) : default; mask.SetPixels32(px); mask.Apply();
        }
        void Fill(Rect r) { Cells(r, out int x0, out int y0, out int x1, out int y1); for (int y = Mathf.Max(0, y0); y < Mathf.Min(rows, y1); y++) for (int x = Mathf.Max(0, x0); x < Mathf.Min(cols, x1); x++) busy[y * cols + x] = true; }
        void Cells(Rect r, out int x0, out int y0, out int x1, out int y1) { x0 = Mathf.FloorToInt((r.xMin - area.x) / Cell + 0.01f); y0 = Mathf.FloorToInt((r.yMin - area.y) / Cell + 0.01f); x1 = Mathf.CeilToInt((r.xMax - area.x) / Cell - 0.01f); y1 = Mathf.CeilToInt((r.yMax - area.y) / Cell - 0.01f); }
        bool Free(Rect r)
        {
            Cells(r, out int x0, out int y0, out int x1, out int y1); if (x0 < 0 || y0 < 0 || x1 > cols || y1 > rows) return false;
            for (int y = Mathf.Max(0, y0); y < Mathf.Min(rows, y1); y++) for (int x = Mathf.Max(0, x0); x < Mathf.Min(cols, x1); x++) if (busy[y * cols + x]) return false; return true;
        }
        static Rect Foot(BaseBuildingData d, Vector3 p, Quaternion q) { bool t = Mathf.Abs((q * Vector3.forward).x) > 0.5f; float w = t ? d.size.y : d.size.x, h = t ? d.size.x : d.size.y; return new Rect(p.x - w / 2, p.z - h / 2, w, h); }
        static Rect Exit(BaseBuildingData d, Vector3 p, Quaternion q)
        { Vector3 f = q * Vector3.back, r = q * Vector3.right; float w = Mathf.Min(d.size.x, 5f) / 2; Vector3 a = p + f * (d.size.y / 2 + 0.05f) - r * w, b = p + f * (d.size.y / 2 + d.exitClear) + r * w; return Rect.MinMaxRect(Mathf.Min(a.x, b.x), Mathf.Min(a.z, b.z), Mathf.Max(a.x, b.x), Mathf.Max(a.z, b.z)); }

        /// <summary>Hayaleti noktaya tasir (izgaraya oturur) ve yeri sinar.</summary>
        public void Move(Vector3 p)
        {
            var q = Quaternion.Euler(0, turn * 90, 0); var f = Foot(data, Vector3.zero, q);
            at = new Vector3(area.x + Mathf.Round((p.x - f.width / 2 - area.x) / Cell) * Cell + f.width / 2, 0, area.y + Mathf.Round((p.z - f.height / 2 - area.y) / Cell) * Cell + f.height / 2);
            at.x = Mathf.Clamp(at.x, area.xMin + f.width / 2, area.xMax - f.width / 2); at.z = Mathf.Clamp(at.z, area.yMin + f.height / 2, area.yMax - f.height / 2);
            valid = Free(Foot(data, at, q)); why = valid ? "" : "Burası dolu";
            if (valid && !Free(Exit(data, at, q))) { valid = false; why = "Kapının önü kapalı, R ile döndür"; }
            ghost.transform.SetPositionAndRotation(at, q); ghostMat.SetColor("_Color", valid ? new Color(0.3f, 0.85f, 1.35f, 0.3f) : new Color(1.5f, 0.22f, 0.12f, 0.32f)); gridMat.SetVector("_Focus", new Vector4(at.x, at.z, 9, 0));
            hint.text = valid ? "<b>Sol tık</b> dik    <b>R</b> döndür    <b>Sağ tık</b> vazgeç" : $"<color=#ff9a6a>{why}</color>    <b>Sağ tık</b> vazgeç";
        }
        public void Turn() { turn = (turn + 1) % 4; Move(at); }

        public BaseBuilding Place()
        {
            if (data == null || !valid) return null;
            var b = Instantiate(data.prefab, at, ghost.transform.rotation); b.name = data.name; var foot = Foot(data, at, ghost.transform.rotation);
            // icinde kalan askerler ve araclar kenara cekilir
            foreach (var u in UnitController.All) if (!u.IsDead && Near(foot, u.transform.position, 0.5f)) u.MoveTo(Outside(foot, u.transform.position, 1.1f), false);
            foreach (var v in Vehicle.All) if (!v.IsDead && Near(foot, v.transform.position, 1.5f)) v.MoveTo(Outside(foot, v.transform.position, 3f));
            return b;
        }
        static bool Near(Rect r, Vector3 p, float m) => p.x > r.xMin - m && p.x < r.xMax + m && p.z > r.yMin - m && p.z < r.yMax + m;
        static Vector3 Outside(Rect r, Vector3 p, float m)
        {
            float l = p.x - r.xMin, ri = r.xMax - p.x, d = p.z - r.yMin, u = r.yMax - p.z, k = Mathf.Min(Mathf.Min(l, ri), Mathf.Min(d, u));
            if (k == l) p.x = r.xMin - m; else if (k == ri) p.x = r.xMax + m; else if (k == d) p.z = r.yMin - m; else p.z = r.yMax + m;
            return NavMesh.SamplePosition(p, out var h, 3f, NavMesh.AllAreas) ? h.position : p;
        }

        void Update()
        {
            if (data == null) return; var mouse = Mouse.current; var kb = Keyboard.current; if (mouse == null) return; Vector2 mp = mouse.position.ReadValue();
            if (mouse.rightButton.wasPressedThisFrame || kb != null && kb.escapeKey.wasPressedThisFrame) { End(); return; }
            if (kb != null && kb.rKey.wasPressedThisFrame) Turn();
            if (RTS.SelectionManager.IsPointerOverUI != null && RTS.SelectionManager.IsPointerOverUI(mp)) return;
            var ray = cam.ScreenPointToRay(mp); if (new Plane(Vector3.up, Vector3.zero).Raycast(ray, out float d)) Move(ray.GetPoint(d));
            if (!mouse.leftButton.wasPressedThisFrame || Place() == null) return;
            if (kb != null && kb.shiftKey.isPressed) { var again = data; int t = turn; End(); Begin(again); turn = t; } else End();
        }

        // ================= panel =================
        void Refresh() { for (int i = 0; i < cards.Count; i++) cards[i].rest = data == buildings[i] ? UiKit.Accent : UiKit.Line; }

        void Build()
        {
            const float w = 138, h = 150, gap = 8; var p = UiKit.Rect("BuildPanel", transform); p.anchorMin = p.anchorMax = p.pivot = new Vector2(1, 0); p.anchoredPosition = new Vector2(-16, 16); p.sizeDelta = new Vector2(20 + buildings.Length * w + (buildings.Length - 1) * gap, h + 48);
            UiKit.Img(p, UiKit.Panel, true); UiKit.Top(UiKit.Label(p, "BİNA DİK", 15, UiKit.Accent, true).rectTransform, 9, 22, 12, 12);
            for (int i = 0; i < buildings.Length; i++)
            {
                var d = buildings[i]; var c = UiKit.Rect(d.name, p); c.anchorMin = c.anchorMax = c.pivot = Vector2.zero; c.sizeDelta = new Vector2(w, h); c.anchoredPosition = new Vector2(10 + i * (w + gap), 10); UiKit.Button(c, UiKit.Card, () => Begin(d)); cards.Add(c.GetComponent<UiHover>());
                var pic = UiKit.Rect("Pic", c); UiKit.Top(pic, 5, 98, 5, 5); UiKit.Picture(pic, d.picture, new Color(0.16f, 0.2f, 0.22f));
                UiKit.Top(UiKit.Label(c, d.title, 16, UiKit.Text, true, TextAlignmentOptions.Center).rectTransform, 105, 21, 4, 4);
                UiKit.Top(UiKit.Label(c, $"{Mathf.RoundToInt(d.buildTime)} sn", 12, UiKit.Dim, false, TextAlignmentOptions.Center).rectTransform, 126, 17, 4, 4);
            }
            hintBox = UiKit.Rect("BuildHint", transform); hintBox.anchorMin = hintBox.anchorMax = hintBox.pivot = new Vector2(0.5f, 0); hintBox.anchoredPosition = new Vector2(0, 28); hintBox.sizeDelta = new Vector2(470, 40); UiKit.Img(hintBox, UiKit.Panel);
            hint = UiKit.Label(hintBox, "", 16, UiKit.Text, false, TextAlignmentOptions.Center); UiKit.Stretch(hint.rectTransform, 10, 0, 10, 0); hintBox.gameObject.SetActive(false);
        }
    }
}
