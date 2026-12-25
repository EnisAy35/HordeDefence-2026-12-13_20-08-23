using HordeDefence.Buildings;
using TMPro;
using UnityEngine;
using Ugui = UnityEngine.UI;

namespace HordeDefence.UI
{
    /// <summary>Binaya tiklaninca acilan secim menusu: uc yukseltme, eski haline dondurme ve toplam kapasite. Kendini calisma aninda kurar.</summary>
    [RequireComponent(typeof(Canvas))]
    public class BuildingMenu : MonoBehaviour
    {
        public static BuildingMenu Instance { get; private set; }
        public BuildingUpgradeData[] upgrades;
        public Color panelColor = new Color(0.05f, 0.07f, 0.06f, 0.94f), cardColor = new Color(0.14f, 0.17f, 0.15f, 1f), textColor = new Color(0.9f, 0.93f, 0.88f, 1f);

        RectTransform panel;
        TextMeshProUGUI title, totals;
        Ugui.Image[] cards;
        BuildingSite site;
        Camera cam;
        const float W = 330f;

        public BuildingSite Site => site;

        void Awake() { Instance = this; cam = Camera.main; Build(); panel.gameObject.SetActive(false); BuildingSite.Changed += Refresh; }
        void OnDestroy() { BuildingSite.Changed -= Refresh; if (Instance == this) Instance = null; }

        public void Open(BuildingSite s) { site = s; panel.gameObject.SetActive(true); Refresh(); Place(); }
        public void Close() { site = null; panel.gameObject.SetActive(false); }

        void Choose(BuildingUpgradeData d) { if (site == null) return; if (site.Current != d) site.Upgrade(d); Close(); }

        void LateUpdate() { if (site != null) Place(); }

        void Place()
        {
            // binanin cephesinin yaninda durur, ekrandan tasmaz
            var sp = cam.WorldToScreenPoint(site.Point(0, site.height * 0.6f, 1f)); float k = GetComponent<Canvas>().scaleFactor;
            if (sp.z < 0f) { Close(); return; }
            Vector2 size = panel.rect.size * k;
            float x = Mathf.Clamp(sp.x - size.x / 2, 8, Mathf.Max(8, Screen.width - size.x - 8)), y = Mathf.Clamp(sp.y - size.y / 2, 8, Mathf.Max(8, Screen.height - size.y - 8));
            panel.position = new Vector3(x, y, 0);
        }

        void Refresh()
        {
            if (site == null || panel == null) return;
            title.text = site.Current != null ? site.Current.title : "Boş bina";
            totals.text = $"Asker yeri +{BuildingSite.SoldierCapacity}   Sivil yeri {BuildingSite.CivilianCapacity}   Teknoloji {(BuildingSite.HasTechnology ? "açık" : "kapalı")}";
            for (int i = 0; i < cards.Length; i++) cards[i].color = site.Current == upgrades[i] ? Color.Lerp(cardColor, upgrades[i].color, 0.45f) : cardColor;
        }

        void Build()
        {
            panel = Rect("BuildingMenu", (RectTransform)transform); panel.anchorMin = panel.anchorMax = panel.pivot = Vector2.zero;
            Img(panel, panelColor);
            var v = panel.gameObject.AddComponent<Ugui.VerticalLayoutGroup>(); v.padding = new RectOffset(10, 10, 10, 10); v.spacing = 6;
            v.childControlWidth = v.childControlHeight = true; v.childForceExpandHeight = false;
            var fit = panel.gameObject.AddComponent<Ugui.ContentSizeFitter>(); fit.horizontalFit = fit.verticalFit = Ugui.ContentSizeFitter.FitMode.PreferredSize;
            title = Text(panel, "", 20, FontStyles.Bold); Size(title.gameObject, 28);
            cards = new Ugui.Image[upgrades.Length];
            for (int i = 0; i < upgrades.Length; i++)
            {
                var d = upgrades[i]; var r = Rect(d.type.ToString(), panel); cards[i] = Img(r, cardColor); Size(r.gameObject, 66);
                Click(r, cards[i], () => Choose(d));
                var bar = Rect("Color", r); bar.anchorMin = Vector2.zero; bar.anchorMax = new Vector2(0, 1); bar.pivot = new Vector2(0, 0.5f); bar.sizeDelta = new Vector2(7, 0); Img(bar, d.color).raycastTarget = false;
                var a = Text(r, d.title, 17, FontStyles.Bold); Stretch(a.rectTransform, 18, 34, 8, 6);
                var b = Text(r, d.description, 13, FontStyles.Normal); b.textWrappingMode = TextWrappingModes.Normal; Stretch(b.rectTransform, 18, 4, 8, 30);
            }
            var row = Rect("Row", panel); Size(row.gameObject, 34); var h = row.gameObject.AddComponent<Ugui.HorizontalLayoutGroup>(); h.spacing = 6; h.childControlWidth = h.childControlHeight = h.childForceExpandWidth = h.childForceExpandHeight = true;
            Button(row, "Eski haline döndür", () => Choose(null)); Button(row, "Kapat", Close);
            totals = Text(panel, "", 12, FontStyles.Normal); Size(totals.gameObject, 18);
        }

        void Button(RectTransform p, string s, UnityEngine.Events.UnityAction a)
        { var r = Rect(s, p); Click(r, Img(r, cardColor), a); var t = Text(r, s, 14, FontStyles.Bold); t.alignment = TextAlignmentOptions.Center; Stretch(t.rectTransform, 4, 0, 4, 0); }

        static void Click(RectTransform r, Ugui.Image img, UnityEngine.Events.UnityAction a) { var b = r.gameObject.AddComponent<Ugui.Button>(); b.targetGraphic = img; b.onClick.AddListener(a); }
        static void Size(GameObject g, float h) { var e = g.AddComponent<Ugui.LayoutElement>(); e.preferredWidth = W; e.minHeight = e.preferredHeight = h; }
        static RectTransform Rect(string n, Transform p) { var g = new GameObject(n, typeof(RectTransform)) { layer = p.gameObject.layer }; g.transform.SetParent(p, false); return (RectTransform)g.transform; }
        static Ugui.Image Img(RectTransform r, Color c) { var i = r.gameObject.AddComponent<Ugui.Image>(); i.color = c; return i; }
        static void Stretch(RectTransform r, float l, float b, float ri, float t) { r.anchorMin = Vector2.zero; r.anchorMax = Vector2.one; r.offsetMin = new Vector2(l, b); r.offsetMax = new Vector2(-ri, -t); }
        TextMeshProUGUI Text(RectTransform p, string s, float size, FontStyles st)
        {
            var t = Rect("Text", p).gameObject.AddComponent<TextMeshProUGUI>(); t.text = s; t.fontSize = size; t.fontStyle = st; t.color = textColor; t.raycastTarget = false;
            t.alignment = TextAlignmentOptions.TopLeft; t.textWrappingMode = TextWrappingModes.NoWrap; t.overflowMode = TextOverflowModes.Truncate; return t;
        }
    }
}
