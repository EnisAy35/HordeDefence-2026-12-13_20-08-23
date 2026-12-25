using System.Collections;
using System.Collections.Generic;
using HordeDefence.RTS;
using HordeDefence.Units;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;

namespace HordeDefence.UI
{
    /// <summary>
    /// Sol alt tim paneli: tim butonu + asker kartlari (portre, sinif, durum).
    /// Karta tik = o askeri sec (Shift: ekle/cikar), cift tik = kamerayi askere ortala.
    /// Tim butonu ve liderin basindaki isaret = tum timi sec. Dunyadaki secim panele yansir.
    /// UI kendini calisma aninda kurar; bu bilesen Screen Space Overlay bir Canvas'ta durur.
    /// </summary>
    [RequireComponent(typeof(Canvas))]
    public class SquadHUD : MonoBehaviour
    {
        public SelectionManager selection;
        public RTSCameraController rtsCamera;
        public Camera worldCamera;
        public Squad squad;

        [Header("Gorunum")]
        public Vector2 cardSize = new Vector2(112, 140);
        public float markerHeight = 0.55f;
        public Color panelColor = new Color(0.05f, 0.07f, 0.06f, 0.82f);
        public Color cardColor = new Color(0.12f, 0.15f, 0.13f, 0.95f);
        public Color selectedColor = new Color(0.42f, 0.82f, 0.36f, 1f);
        public Color leaderColor = new Color(0.95f, 0.72f, 0.22f, 1f);
        public Color textColor = new Color(0.9f, 0.93f, 0.88f, 1f);

        static readonly Dictionary<string, string> ClassNames = new Dictionary<string, string>
        {
            { "Rifleman", "Tüfekçi" }, { "HeavyGunner", "Ağır Makineli" }, { "Engineer", "İstihkamcı" },
        };

        class Card
        {
            public UnitController unit;
            public UnityEngine.UI.Image bg;
            public UnityEngine.UI.RawImage portrait;
            public TextMeshProUGUI status;
            public TextMeshProUGUI ammo;
            public UnitCombat combat;
        }

        readonly List<Card> cards = new List<Card>();
        readonly List<RaycastResult> hits = new List<RaycastResult>();
        RectTransform canvasRect, marker;
        UnityEngine.UI.Image teamBg, markerBg, markerTip;
        Card lastClicked; float lastClickTime;
        float statusTimer;

        void Awake()
        {
            canvasRect = (RectTransform)transform;
            if (worldCamera == null) worldCamera = Camera.main;
            if (selection == null) selection = FindAnyObjectByType<SelectionManager>();
            if (rtsCamera == null && worldCamera != null) rtsCamera = worldCamera.GetComponent<RTSCameraController>();
            SelectionManager.IsPointerOverUI = PointerOverUI;
        }

        void OnDestroy()
        {
            if (SelectionManager.IsPointerOverUI == (System.Func<Vector2, bool>)PointerOverUI) SelectionManager.IsPointerOverUI = null;
            Squad.RosterChanged -= Rebuild;
            if (selection != null) selection.SelectionChanged -= Refresh;
        }

        IEnumerator Start()
        {
            if (squad == null && Squad.All.Count > 0) squad = Squad.All[0];
            if (squad == null) yield break;
            Build(); Squad.RosterChanged += Rebuild;
            if (selection != null) selection.SelectionChanged += Refresh;
            Refresh();
            // animasyon pozu otursun diye birkac kare bekle, sonra portreleri cek
            for (int i = 0; i < 4; i++) yield return null;
            yield return new WaitForEndOfFrame();
            CapturePortraits();
        }

        bool PointerOverUI(Vector2 screen)
        {
            var es = EventSystem.current;
            if (es == null) return false;
            hits.Clear();
            es.RaycastAll(new PointerEventData(es) { position = screen }, hits);
            return hits.Count > 0;
        }

        // ------------------------------------------------------------------ kurulum
        RectTransform panelRoot;
        /// <summary>Paneli bastan kurar: yeni asker geldi, tim degisti.</summary>
        void Rebuild()
        {
            if (panelRoot != null) Destroy(panelRoot.gameObject); if (marker != null) Destroy(marker.gameObject);
            cards.Clear(); lastClicked = null; Build(); Refresh(); StopCoroutine(nameof(Shoot)); StartCoroutine(nameof(Shoot));
        }
        IEnumerator Shoot() { for (int i = 0; i < 4; i++) yield return null; yield return new WaitForEndOfFrame(); CapturePortraits(); }

        /// <summary>Tim sekmesi: o timi gosterir ve secer.</summary>
        public void ShowSquad(Squad s) { if (s != squad) { squad = s; Rebuild(); } SelectSquad(); }

        void Tabs(RectTransform panel)
        {
            if (Squad.All.Count < 2) return;
            var row = Rect("Squads", panel); var h = row.gameObject.AddComponent<UnityEngine.UI.HorizontalLayoutGroup>(); h.spacing = 4; h.childControlWidth = h.childControlHeight = true; h.childForceExpandWidth = h.childForceExpandHeight = false;
            foreach (var s in Squad.All)
            {
                var q = s; var r = Rect("Tab_" + s.squadName, row); Layout(r, 34, 28); var bg = Img(r, s == squad ? leaderColor : cardColor, true); var b = r.gameObject.AddComponent<UnityEngine.UI.Button>(); b.targetGraphic = bg; b.onClick.AddListener(() => ShowSquad(q));
                var t = Text(r, s.squadName.Substring(0, 1), 16, FontStyles.Bold, TextAlignmentOptions.Center); if (s == squad) t.color = Color.black; Stretch(t.rectTransform, 0, 0, 0, 0);
            }
        }

        void Build()
        {
            // Panel (sol alt)
            var panel = panelRoot = Rect("SquadPanel", canvasRect);
            panel.anchorMin = panel.anchorMax = panel.pivot = Vector2.zero;
            panel.anchoredPosition = new Vector2(16, 16);
            Img(panel, panelColor, false);
            var v = panel.gameObject.AddComponent<UnityEngine.UI.VerticalLayoutGroup>();
            v.padding = new RectOffset(8, 8, 8, 8); v.spacing = 6;
            v.childControlWidth = v.childControlHeight = true;
            v.childForceExpandWidth = true; v.childForceExpandHeight = false;
            var fit = panel.gameObject.AddComponent<UnityEngine.UI.ContentSizeFitter>();
            fit.horizontalFit = fit.verticalFit = UnityEngine.UI.ContentSizeFitter.FitMode.PreferredSize;

            Tabs(panel);
            // Tim butonu
            var team = Rect("TeamButton", panel);
            teamBg = Img(team, cardColor, true);
            Layout(team, -1, 34);
            var tb = team.gameObject.AddComponent<UnityEngine.UI.Button>();
            tb.targetGraphic = teamBg;
            tb.onClick.AddListener(SelectSquad);
            var tl = Text(team, $"TİM {squad.squadName.ToUpperInvariant()}", 18, FontStyles.Bold, TextAlignmentOptions.Left);
            Stretch(tl.rectTransform, 10, 0, 40, 0);
            var badge = Text(team, squad.squadName.Substring(0, 1).ToUpperInvariant(), 16, FontStyles.Bold, TextAlignmentOptions.Center);
            badge.color = Color.black;
            var bRect = badge.rectTransform;
            bRect.anchorMin = bRect.anchorMax = bRect.pivot = new Vector2(1, 0.5f);
            bRect.sizeDelta = new Vector2(26, 26); bRect.anchoredPosition = new Vector2(-6, 0);
            var bBg = Rect("Badge", team); bBg.SetSiblingIndex(0);
            bBg.anchorMin = bBg.anchorMax = bBg.pivot = new Vector2(1, 0.5f);
            bBg.sizeDelta = new Vector2(26, 26); bBg.anchoredPosition = new Vector2(-6, 0);
            Img(bBg, leaderColor, false);
            bBg.SetSiblingIndex(1);

            // Kartlar
            var row = Rect("Cards", panel);
            var h = row.gameObject.AddComponent<UnityEngine.UI.HorizontalLayoutGroup>();
            h.spacing = 6; h.childControlWidth = h.childControlHeight = true;
            h.childForceExpandWidth = h.childForceExpandHeight = false;
            // lider ilk sirada
            var order = new List<UnitController>(squad.Alive());
            order.Sort((a, b) => (b == squad.leader).CompareTo(a == squad.leader));
            foreach (var u in order) cards.Add(MakeCard(row, u));

            // Liderin basindaki tim isareti
            marker = Rect("LeaderMarker", canvasRect);
            marker.sizeDelta = new Vector2(30, 30);
            marker.pivot = new Vector2(0.5f, 0f);
            markerTip = Img(Rect("Tip", marker), leaderColor, false);
            var tip = markerTip.rectTransform;
            tip.anchorMin = tip.anchorMax = new Vector2(0.5f, 0f); tip.pivot = new Vector2(0.5f, 0.5f);
            tip.sizeDelta = new Vector2(12, 12); tip.anchoredPosition = new Vector2(0, 2); tip.localRotation = Quaternion.Euler(0, 0, 45);
            markerBg = Img(marker, leaderColor, true);
            var ml = Text(marker, squad.squadName.Substring(0, 1).ToUpperInvariant(), 18, FontStyles.Bold, TextAlignmentOptions.Center);
            ml.color = Color.black; Stretch(ml.rectTransform, 0, 0, 0, 0);
            var mb = marker.gameObject.AddComponent<UnityEngine.UI.Button>();
            mb.targetGraphic = markerBg;
            mb.onClick.AddListener(SelectSquad);
        }

        Card MakeCard(RectTransform parent, UnitController u)
        {
            var c = new Card { unit = u };
            var root = Rect("Card_" + u.unitType, parent);
            Layout(root, cardSize.x, cardSize.y);
            c.bg = Img(root, cardColor, true);
            var btn = root.gameObject.AddComponent<UnityEngine.UI.Button>();
            btn.targetGraphic = c.bg;
            btn.onClick.AddListener(() => OnCardClick(c));

            var pr = Rect("Portrait", root);
            Stretch(pr, 4, 44, 4, 4);
            c.portrait = pr.gameObject.AddComponent<UnityEngine.UI.RawImage>();
            c.portrait.color = new Color(0.2f, 0.24f, 0.2f, 1f);
            c.portrait.raycastTarget = false;

            string cls = ClassNames.TryGetValue(u.unitType, out var n) ? n : u.unitType;
            var name = Text(root, cls, 14, FontStyles.Bold, TextAlignmentOptions.Center);
            name.rectTransform.anchorMin = new Vector2(0, 0); name.rectTransform.anchorMax = new Vector2(1, 0);
            name.rectTransform.pivot = new Vector2(0.5f, 0); name.rectTransform.sizeDelta = new Vector2(-6, 20);
            name.rectTransform.anchoredPosition = new Vector2(0, 21);
            // portrede silah + cephane (degistirirken ilerleme)
            c.combat = u.GetComponent<UnitCombat>();
            // portrenin altinda koyu serit (lider etiketi ustte kalir)
            var strip = Rect("AmmoStrip", root);
            strip.anchorMin = new Vector2(0, 0); strip.anchorMax = new Vector2(1, 0); strip.pivot = new Vector2(0.5f, 0);
            strip.sizeDelta = new Vector2(-8, 15); strip.anchoredPosition = new Vector2(0, 44);
            Img(strip, new Color(0f, 0f, 0f, 0.55f), false);
            c.ammo = Text(strip, "", 11, FontStyles.Bold, TextAlignmentOptions.Center);
            c.ammo.enableAutoSizing = true; c.ammo.fontSizeMin = 7f; c.ammo.fontSizeMax = 11f;
            Stretch(c.ammo.rectTransform, 2, 0, 2, 0);
            c.status = Text(root, "", 12, FontStyles.Normal, TextAlignmentOptions.Center);
            c.status.color = new Color(0.7f, 0.76f, 0.68f, 1f);
            c.status.enableAutoSizing = true; c.status.fontSizeMin = 8f; c.status.fontSizeMax = 12f;   // "Hedefe ateş" sigsin
            c.status.rectTransform.anchorMin = new Vector2(0, 0); c.status.rectTransform.anchorMax = new Vector2(1, 0);
            c.status.rectTransform.pivot = new Vector2(0.5f, 0); c.status.rectTransform.sizeDelta = new Vector2(-6, 18);
            c.status.rectTransform.anchoredPosition = new Vector2(0, 4);

            if (u == squad.leader)
            {
                var tag = Rect("LeaderTag", root);
                tag.anchorMin = tag.anchorMax = tag.pivot = new Vector2(0, 1);
                tag.sizeDelta = new Vector2(48, 18); tag.anchoredPosition = new Vector2(6, -6);
                Img(tag, leaderColor, false);
                var t = Text(tag, "LİDER", 11, FontStyles.Bold, TextAlignmentOptions.Center);
                t.color = Color.black; Stretch(t.rectTransform, 0, 0, 0, 0);
            }
            return c;
        }

        // ------------------------------------------------------------------ davranis
        void OnCardClick(Card c)
        {
            if (selection == null || c.unit == null || c.unit.IsDead) return;
            var kb = Keyboard.current;
            bool shift = kb != null && kb.shiftKey.isPressed;
            bool dbl = lastClicked == c && Time.unscaledTime - lastClickTime < selection.doubleClickTime;
            lastClicked = c; lastClickTime = Time.unscaledTime;
            if (shift) selection.Toggle(c.unit);
            else selection.Select(new[] { c.unit });
            if (dbl && rtsCamera != null) rtsCamera.FocusOn(c.unit.transform.position);
        }

        void SelectSquad()
        {
            if (selection == null || squad == null) return;
            selection.Select(squad.Alive());
        }

        void Refresh()
        {
            if (selection == null) return;
            bool all = cards.Count > 0;
            foreach (var c in cards)
            {
                bool on = c.unit != null && selection.IsSelected(c.unit);
                all &= on;
                c.bg.color = on ? selectedColor : cardColor;
            }
            if (teamBg != null) teamBg.color = all ? new Color(0.25f, 0.45f, 0.22f, 0.95f) : cardColor;
            if (markerBg != null) markerBg.color = markerTip.color = all ? selectedColor : leaderColor;
        }

        void LateUpdate()
        {
            if (squad == null) return;
            statusTimer -= Time.unscaledDeltaTime;
            if (statusTimer <= 0f)
            {
                statusTimer = 0.2f;
                foreach (var c in cards) if (c.unit != null) { c.status.text = Status(c.unit); Ammo(c); }
            }
            PlaceMarker();
        }

        static string Status(UnitController u)
        {
            if (u.IsDead) return "Öldü";
            var c = u.GetComponent<UnitCombat>();
            if (c != null && c.Reloading) return c.reloadStyle == HordeDefence.Combat.ReloadStyle.BeltBox ? "Kutu değiştiriyor" : "Şarjör değiştiriyor";
            if (c != null && c.Engaged) return c.Forced ? "Hedefe ateş" : "Çatışmada";
            if (u.InCover) return "Siperde";
            if (u.Speed > 0.3f) return u.IsRunning ? "Koşuyor" : "İlerliyor";
            return "Hazır";
        }

        /// <summary>"M4A1 27/30" (az kalinca kirmizi; degistirirken yuzde).</summary>
        static void Ammo(Card c)
        {
            if (c.ammo == null || c.combat == null || c.unit.IsDead) { if (c.ammo != null) c.ammo.text = ""; return; }
            var cb = c.combat;
            string spare = cb.SpareMagazines < 0 ? "" : $" +{cb.SpareMagazines}";
            if (cb.Reloading) { c.ammo.text = $"{cb.WeaponName}  {Mathf.RoundToInt(cb.ReloadProgress * 100f)}%"; c.ammo.color = new Color(1f, 0.82f, 0.3f); return; }
            c.ammo.text = $"{cb.WeaponName}  {cb.Ammo}/{cb.magazineSize}{spare}";
            c.ammo.color = cb.Ammo <= cb.magazineSize * 0.25f ? new Color(1f, 0.42f, 0.35f) : new Color(0.92f, 0.95f, 0.88f);
        }

        void PlaceMarker()
        {
            if (marker == null) return;
            var leader = squad.leader;
            bool show = leader != null && worldCamera != null;
            Vector3 sp = Vector3.zero;
            if (show)
            {
                var an = leader.GetComponent<Animator>();
                var head = an != null && an.isHuman ? an.GetBoneTransform(HumanBodyBones.Head) : null;
                Vector3 top = (head != null ? head.position : leader.transform.position + Vector3.up * 1.7f) + Vector3.up * markerHeight;
                sp = worldCamera.WorldToScreenPoint(top);
                show = sp.z > 0f;
            }
            if (marker.gameObject.activeSelf != show) marker.gameObject.SetActive(show);
            if (!show) return;
            RectTransformUtility.ScreenPointToLocalPointInRectangle(canvasRect, sp, null, out var local);
            marker.localPosition = local;
        }

        // ------------------------------------------------------------------ portreler
        void CapturePortraits()
        {
            const int size = 192;
            var rt = new RenderTexture(size, size, 24, RenderTextureFormat.ARGB32);
            var go = new GameObject("PortraitCamera");
            var cam = go.AddComponent<Camera>();
            cam.enabled = false;
            cam.fieldOfView = 24f; cam.nearClipPlane = 0.05f; cam.farClipPlane = 6f;
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.16f, 0.2f, 0.17f, 1f);
            cam.targetTexture = rt;
            var prev = RenderTexture.active;
            foreach (var c in cards)
            {
                if (c.unit == null) continue;
                var an = c.unit.GetComponent<Animator>();
                var head = an != null && an.isHuman ? an.GetBoneTransform(HumanBodyBones.Head) : null;
                Vector3 focus = head != null ? head.position + Vector3.up * 0.02f : c.unit.transform.position + Vector3.up * 1.6f;
                Vector3 fwd = c.unit.transform.forward;
                Vector3 right = c.unit.transform.right;
                go.transform.position = focus + fwd * 1.05f + right * 0.35f + Vector3.up * 0.05f;
                go.transform.LookAt(focus - Vector3.up * 0.08f);
                cam.Render();
                RenderTexture.active = rt;
                var tex = new Texture2D(size, size, TextureFormat.RGB24, false) { name = "Portrait_" + c.unit.unitType };
                tex.ReadPixels(new Rect(0, 0, size, size), 0, 0);
                tex.Apply();
                c.portrait.texture = tex;
                c.portrait.color = Color.white;
            }
            RenderTexture.active = prev;
            cam.targetTexture = null;
            Destroy(go);
            rt.Release(); Destroy(rt);
        }

        // ------------------------------------------------------------------ yardimcilar
        static RectTransform Rect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.layer = parent.gameObject.layer;
            var r = (RectTransform)go.transform;
            r.SetParent(parent, false);
            return r;
        }

        static UnityEngine.UI.Image Img(RectTransform r, Color c, bool raycast)
        {
            var i = r.gameObject.AddComponent<UnityEngine.UI.Image>();
            i.color = c; i.raycastTarget = raycast;
            return i;
        }

        static void Layout(RectTransform r, float w, float h)
        {
            var le = r.gameObject.AddComponent<UnityEngine.UI.LayoutElement>();
            if (w > 0) { le.preferredWidth = w; le.minWidth = w; }
            if (h > 0) { le.preferredHeight = h; le.minHeight = h; }
        }

        static void Stretch(RectTransform r, float left, float bottom, float right, float top)
        {
            r.anchorMin = Vector2.zero; r.anchorMax = Vector2.one;
            r.offsetMin = new Vector2(left, bottom); r.offsetMax = new Vector2(-right, -top);
        }

        TextMeshProUGUI Text(RectTransform parent, string s, float size, FontStyles style, TextAlignmentOptions align)
        {
            var r = Rect("Text", parent);
            var t = r.gameObject.AddComponent<TextMeshProUGUI>();
            t.text = s; t.fontSize = size; t.fontStyle = style; t.alignment = align;
            t.color = textColor; t.raycastTarget = false;
            t.textWrappingMode = TextWrappingModes.NoWrap; t.overflowMode = TextOverflowModes.Truncate;   // fontta "…" yok: Ellipsis her degisimde uyari basiyordu
            return t;
        }
    }
}
