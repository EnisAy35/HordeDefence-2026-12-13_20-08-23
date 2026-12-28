using System.Collections.Generic;
using HordeDefence.Buildings;
using HordeDefence.Units;
using HordeDefence.Visuals;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;

namespace HordeDefence.UI
{
    /// <summary>Tiklanan binanin paneli (alt orta): sokak binasinda yukseltme kartlari, us binasinda uretim kartlari ve sira. Secili bina acik mavi parlar.</summary>
    [RequireComponent(typeof(Canvas))]
    public class BuildingMenu : MonoBehaviour
    {
        public static BuildingMenu Instance { get; private set; }
        public BuildingUpgradeData[] upgrades;

        RectTransform panel, bar; CanvasGroup group; TextMeshProUGUI status, count, soldiers;
        BuildingSite site; BaseBuilding built; float shown;
        const float CardW = 224, CardH = 236, Gap = 12, Pad = 16;

        public BuildingSite Site => site;
        public BaseBuilding Built => built;
        public bool IsOpen => site != null || built != null;

        void Awake()
        {
            Instance = this; panel = UiKit.Rect("BuildingMenu", transform); panel.anchorMin = panel.anchorMax = panel.pivot = new Vector2(0.5f, 0); panel.anchoredPosition = new Vector2(0, 16);
            UiKit.Img(panel, UiKit.Panel, true); group = panel.gameObject.AddComponent<CanvasGroup>(); panel.gameObject.SetActive(false); BuildingSite.Changed += Rebuild; BaseBuilding.Changed += Rebuild;
        }
        void OnDestroy() { BuildingSite.Changed -= Rebuild; BaseBuilding.Changed -= Rebuild; Highlight.Selected = null; if (Instance == this) Instance = null; }

        public void Open(BuildingSite s) => Show(s, null);
        public void Open(BaseBuilding b) => Show(null, b);
        void Show(BuildingSite s, BaseBuilding b)
        {
            if (site == s && built == b && IsOpen) return; bool fresh = !IsOpen; site = s; built = b; if (fresh) shown = 0f; panel.gameObject.SetActive(true); Highlight.Hover = null; Rebuild();
        }
        public void Close() { site = null; built = null; panel.gameObject.SetActive(false); Highlight.Selected = null; }

        void Rebuild()
        {
            if (panel == null || !IsOpen) return; UiKit.Clear(panel); bar = null; status = count = soldiers = null;
            Highlight.Selected = BuildingPicker.Outline(site, built);
            if (site != null) Upgrades(); else Production();
        }

        void Frame(int cards, float foot, string title, string sub)
        {
            float w = Mathf.Max(520, Pad * 2 + cards * CardW + (cards - 1) * Gap); panel.sizeDelta = new Vector2(w, 62 + CardH + foot + Pad);
            UiKit.Top(UiKit.Label(panel, title, 24, UiKit.Text, true).rectTransform, 10, 28, Pad + 2, 60); UiKit.Top(UiKit.Label(panel, sub, 14, UiKit.Dim).rectTransform, 37, 18, Pad + 2, 60);
            var x = UiKit.Rect("Close", panel); x.anchorMin = x.anchorMax = x.pivot = Vector2.one; x.anchoredPosition = new Vector2(-12, -12); x.sizeDelta = new Vector2(34, 34); UiKit.Button(x, UiKit.Card, Close); UiKit.Stretch(UiKit.Label(x, "X", 17, UiKit.Text, true, TextAlignmentOptions.Center).rectTransform);
        }

        RectTransform MakeCard(int i, Texture pic, string title, string desc, string effect, Color color, bool active, bool enabled, UnityEngine.Events.UnityAction click)
        {
            var c = UiKit.Rect(title, panel); c.anchorMin = c.anchorMax = c.pivot = new Vector2(0, 1); c.sizeDelta = new Vector2(CardW, CardH); c.anchoredPosition = new Vector2(Pad + i * (CardW + Gap), -62);
            var b = UiKit.Button(c, UiKit.Card, click); b.interactable = enabled; var hover = c.GetComponent<UiHover>(); if (active) hover.rest = color;
            var p = UiKit.Rect("Pic", c); UiKit.Top(p, 6, 122, 6, 6); UiKit.Picture(p, pic, Color.Lerp(UiKit.Card, color, 0.25f));
            UiKit.Top(UiKit.Label(c, title, 18, UiKit.Text, true).rectTransform, 132, 24, 12, 10);
            var d = UiKit.Label(c, desc, 13, UiKit.Dim, false, TextAlignmentOptions.TopLeft, true); UiKit.Top(d.rectTransform, 157, 36, 12, 10);
            var chip = UiKit.Rect("Effect", c); chip.anchorMin = Vector2.zero; chip.anchorMax = new Vector2(1, 0); chip.pivot = new Vector2(0.5f, 0); chip.offsetMin = new Vector2(10, 9); chip.offsetMax = new Vector2(-10, 35);
            UiKit.Img(chip, active ? color : Color.Lerp(UiKit.Card, color, 0.28f)); UiKit.Stretch(UiKit.Label(chip, effect, 13, active ? new Color(0.05f, 0.07f, 0.08f) : UiKit.Text, true, TextAlignmentOptions.Center).rectTransform, 4, 0, 4, 0);
            hover.line.transform.SetAsLastSibling(); if (!enabled) c.gameObject.AddComponent<CanvasGroup>().alpha = 0.5f; return c;
        }

        static string Effect(BuildingUpgradeData d) => d.soldierCapacity > 0 ? $"+{d.soldierCapacity} asker yeri" : d.civilianCapacity > 0 ? $"{d.civilianCapacity} sivil yeri" : "Teknolojiyi açar";

        void Upgrades()
        {
            bool has = site.Current != null; Frame(upgrades.Length, has ? 44 : 0, has ? site.Current.title : "Boş bina", has ? "Türünü değiştirebilir ya da eski haline döndürebilirsin" : "Bu binayı neye dönüştürelim?");
            for (int i = 0; i < upgrades.Length; i++)
            { var d = upgrades[i]; bool on = site.Current == d; MakeCard(i, d.picture, d.title, d.description, on ? "Kurulu" : Effect(d), d.color, on, true, () => { if (site != null && site.Current != d) site.Upgrade(d); }); }
            if (has) Foot("Eski haline döndür", () => site.Upgrade(null));
        }
        void Foot(string s, UnityEngine.Events.UnityAction a) { var r = (RectTransform)UiKit.TextButton(panel, s, 180, 32, a).transform; r.anchorMin = r.anchorMax = r.pivot = new Vector2(1, 0); r.anchoredPosition = new Vector2(-Pad, 12); }

        void Production()
        {
            var data = built.data; bool ok = built.Ready && built.Alive; Frame(data.products.Length, 76, data.title, "");
            soldiers = UiKit.Label(panel, "", 14, UiKit.Dim); UiKit.Top(soldiers.rectTransform, 37, 18, Pad + 2, 60);
            for (int i = 0; i < data.products.Length; i++)
            { var p = data.products[i]; MakeCard(i, p.picture, p.title, p.description, $"Üret  ({Mathf.RoundToInt(p.time)} sn)", UiKit.Accent, false, ok, () => { if (built != null) built.Enqueue(p); }); }
            status = UiKit.Label(panel, "", 14, UiKit.Text, true); var s = status.rectTransform; s.anchorMin = s.anchorMax = s.pivot = Vector2.zero; s.anchoredPosition = new Vector2(Pad + 2, 58); s.sizeDelta = new Vector2(panel.sizeDelta.x - 40, 20);
            var b = UiKit.Rect("Bar", panel); b.anchorMin = b.anchorMax = b.pivot = Vector2.zero; b.anchoredPosition = new Vector2(Pad, 46); b.sizeDelta = new Vector2(panel.sizeDelta.x - Pad * 2, 8); bar = UiKit.Bar(b, UiKit.Accent);
            Foot(built.Alive ? "Binayı yık" : "Enkazı kaldır", () => { var x = built; Close(); x.Demolish(); });
            if (built.Queue.Count > 0) { var r = (RectTransform)UiKit.TextButton(panel, "Sonuncuyu iptal et", 160, 32, () => built.CancelLast()).transform; r.anchorMin = r.anchorMax = r.pivot = Vector2.zero; r.anchoredPosition = new Vector2(Pad, 10); }
        }

        void LateUpdate()
        {
            if (!IsOpen) { if (panel.gameObject.activeSelf) Close(); return; }
            if (Keyboard.current != null && Keyboard.current.escapeKey.wasPressedThisFrame && !BuildPanel.Placing) { Close(); return; }
            shown = Mathf.MoveTowards(shown, 1f, Time.unscaledDeltaTime * 6f); float e = Mathf.SmoothStep(0, 1, shown); group.alpha = e; panel.anchoredPosition = new Vector2(0, 16 - (1 - e) * 26);
            if (built == null || status == null) return;
            soldiers.text = built.data.products.Length > 0 && built.data.products[0].soldiers > 0 ? $"Asker {BaseBuilding.SoldiersUsed} / {BaseBuilding.SoldierLimit}   Sağlamlık {Mathf.CeilToInt(built.Structure.Health.Fraction * 100)}%" : $"Sağlamlık {Mathf.CeilToInt(built.Structure.Health.Fraction * 100)}%";
            if (!built.Alive) { status.text = "Yıkıldı"; UiKit.Fill(bar, 0); }
            else if (!built.Ready) { status.text = $"İnşa ediliyor  {Mathf.FloorToInt(built.Progress * 100)}%"; UiKit.Fill(bar, built.Progress); }
            else if (built.Queue.Count > 0) { status.text = built.Blocked ? "<color=#ff9e52>Çıkış dolu, yer açılmasını bekliyor</color>" : $"{built.Queue[0].title} hazırlanıyor" + (built.Queue.Count > 1 ? $"   (sırada {built.Queue.Count - 1})" : ""); UiKit.Fill(bar, built.QueueProgress); }
            else { status.text = built.data.products[0].soldiers > 0 && BaseBuilding.SoldiersUsed >= BaseBuilding.SoldierLimit ? "<color=#ff9e52>Asker yeri doldu, bir binayı Baraka yap</color>" : "Hazır"; UiKit.Fill(bar, 0); }
        }
    }
}
