using System.Collections.Generic;
using HordeDefence.Combat;
using TMPro;
using UnityEngine;

namespace HordeDefence.UI
{
    /// <summary>
    /// Ust orta dalga paneli (dalga no, kalan zombi / sonraki dalga geri sayimi, N ipucu),
    /// sag ust us yapilari can cubuklari (kapi, kontrol merkezi, ana us kamyonu) ve oyun sonu ekrani.
    /// UI calisma aninda kurulur (SquadHUD ile ayni Canvas).
    /// </summary>
    [RequireComponent(typeof(Canvas))]
    public class WaveHUD : MonoBehaviour
    {
        public WaveSpawner spawner;
        public Color panelColor = new Color(0.05f, 0.07f, 0.06f, 0.82f);
        public Color textColor = new Color(0.9f, 0.93f, 0.88f, 1f);
        public Color accent = new Color(0.95f, 0.72f, 0.22f, 1f);

        TextMeshProUGUI title, sub;
        RectTransform barsRoot, overlay;
        TextMeshProUGUI overText;
        class Bar { public Structure s; public RectTransform fill; public UnityEngine.UI.Image img; public TextMeshProUGUI label; }
        readonly List<Bar> bars = new List<Bar>();
        float tick;

        void Start()
        {
            // dalga paneli
            var wp = Rect("WavePanel", transform);
            wp.anchorMin = wp.anchorMax = wp.pivot = new Vector2(0.5f, 1f);
            wp.sizeDelta = new Vector2(360, 62); wp.anchoredPosition = new Vector2(0, -12);
            Img(wp, panelColor);
            title = Text(wp, "", 24, FontStyles.Bold, TextAlignmentOptions.Center);
            title.color = accent;
            Place(title.rectTransform, 0, -4, 30);
            sub = Text(wp, "", 15, FontStyles.Normal, TextAlignmentOptions.Center);
            Place(sub.rectTransform, 0, -33, 22);

            // saldiri dugmeleri
            AttackButton("Normal saldırı  [N]", -91f, () => spawner.StartWave(), Accent2);
            AttackButton("Sürü saldırısı  [H]", 91f, () => spawner.StartHorde(), new Color(0.95f, 0.36f, 0.25f, 1f));

            if (GetComponent<BombPanel>() == null) gameObject.AddComponent<BombPanel>();

            // yapi cubuklari
            barsRoot = Rect("Structures", transform);
            barsRoot.anchorMin = barsRoot.anchorMax = barsRoot.pivot = new Vector2(1f, 1f);
            barsRoot.anchoredPosition = new Vector2(-12, -12);
            var order = new List<Structure>(Structure.All);
            order.Sort((a, b) => a.kind.CompareTo(b.kind));
            barsRoot.sizeDelta = new Vector2(270, 12 + order.Count * 34);
            Img(barsRoot, panelColor);
            for (int i = 0; i < order.Count; i++)
            {
                var b = new Bar { s = order[i] };
                var row = Rect("Row", barsRoot);
                row.anchorMin = new Vector2(0, 1); row.anchorMax = new Vector2(1, 1); row.pivot = new Vector2(0.5f, 1);
                row.sizeDelta = new Vector2(-16, 30); row.anchoredPosition = new Vector2(0, -6 - i * 34);
                b.label = Text(row, "", 13, FontStyles.Bold, TextAlignmentOptions.Left);
                Place(b.label.rectTransform, 0, 0, 15);
                var bg = Rect("Bg", row);
                bg.anchorMin = new Vector2(0, 0); bg.anchorMax = new Vector2(1, 0); bg.pivot = new Vector2(0, 0);
                bg.sizeDelta = new Vector2(0, 10); bg.anchoredPosition = new Vector2(0, 2);
                Img(bg, new Color(0.18f, 0.2f, 0.18f, 1f));
                b.fill = Rect("Fill", bg);
                b.fill.anchorMin = Vector2.zero; b.fill.anchorMax = Vector2.one; b.fill.offsetMin = b.fill.offsetMax = Vector2.zero;
                b.fill.pivot = new Vector2(0, 0.5f);
                b.img = Img(b.fill, Color.green);
                bars.Add(b);
            }

            // oyun sonu
            overlay = Rect("GameOver", transform);
            overlay.anchorMin = Vector2.zero; overlay.anchorMax = Vector2.one; overlay.offsetMin = overlay.offsetMax = Vector2.zero;
            Img(overlay, new Color(0.15f, 0f, 0f, 0.55f));
            overText = Text(overlay, "", 46, FontStyles.Bold, TextAlignmentOptions.Center);
            overText.textWrappingMode = TextWrappingModes.Normal;
            overText.rectTransform.anchorMin = Vector2.zero; overText.rectTransform.anchorMax = Vector2.one;
            overText.rectTransform.offsetMin = overText.rectTransform.offsetMax = Vector2.zero;
            overlay.gameObject.SetActive(false);
        }

        static readonly Color Accent2 = new Color(0.45f, 0.75f, 0.95f, 1f);
        void AttackButton(string s, float x, UnityEngine.Events.UnityAction a, Color c)
        {
            var b = UiKit.TextButton((RectTransform)transform, s, 178, 34, () => { if (spawner != null) a(); }); var r = (RectTransform)b.transform;
            r.anchorMin = r.anchorMax = r.pivot = new Vector2(0.5f, 1f); r.anchoredPosition = new Vector2(x, -80f); b.GetComponent<UiHover>().rest = c;
        }

        void LateUpdate()
        {
            tick -= Time.unscaledDeltaTime;
            if (tick > 0f || spawner == null || title == null) return;
            tick = 0.1f;
            switch (spawner.State)
            {
                case WaveSpawner.Phase.Countdown:
                    title.text = spawner.LastWasHorde ? "SÜRÜ TEMİZLENDİ" : spawner.Wave == 0 ? "HAZIRLAN" : $"DALGA {spawner.Wave} TEMİZLENDİ";
                    if (!spawner.autoWaves) { sub.text = $"Saldırıyı sen başlat   Öldürülen: {spawner.Kills}"; break; }
                    sub.text = $"Dalga {spawner.Wave + 1}: {Mathf.CeilToInt(spawner.Countdown)} s   <color=#9a9>[N] hemen başlat</color>";
                    break;
                case WaveSpawner.Phase.Spawning:
                case WaveSpawner.Phase.Fighting:
                    title.text = spawner.LastWasHorde ? "SÜRÜ SALDIRISI" : $"DALGA {spawner.Wave}";
                    sub.text = $"Kalan zombi: {spawner.Remaining}   Öldürülen: {spawner.Kills}";
                    break;
                case WaveSpawner.Phase.GameOver:
                    title.text = $"DALGA {spawner.Wave}";
                    sub.text = "";
                    if (!overlay.gameObject.activeSelf)
                    {
                        overlay.gameObject.SetActive(true);
                        overText.text = $"ÜS DÜŞTÜ\n<size=24>{spawner.LostReason} - dayanılan dalga: {spawner.Wave}, öldürülen: {spawner.Kills}\n[R] yeniden başla</size>";
                    }
                    break;
            }
            foreach (var b in bars)
            {
                if (b.s == null) continue;
                float f = b.s.Health != null ? b.s.Health.Fraction : 0f;
                b.fill.anchorMax = new Vector2(f, 1f);
                b.img.color = f > 0.5f ? new Color(0.45f, 0.8f, 0.35f) : f > 0.25f ? new Color(0.95f, 0.72f, 0.22f) : new Color(0.9f, 0.3f, 0.25f);
                string gst = b.s.kind != StructureKind.Gate || !b.s.Alive ? "" :
                    b.s.ClosingBlocked ? "  <color=#fc4>geçit dolu</color>" : b.s.IsOpen ? "  <color=#fc4>AÇIK</color>" : "  <color=#8a8>[G]</color>";
                b.label.text = b.s.Alive ? $"{b.s.displayName}  {Mathf.CeilToInt(f * 100f)}%{gst}" : $"{b.s.displayName}  <color=#e55>{(b.s.kind == StructureKind.Gate ? "KIRILDI" : "YIKILDI")}</color>";
            }
        }

        static void Place(RectTransform r, float x, float y, float h)
        {
            r.anchorMin = new Vector2(0, 1); r.anchorMax = new Vector2(1, 1); r.pivot = new Vector2(0.5f, 1);
            r.sizeDelta = new Vector2(-12, h); r.anchoredPosition = new Vector2(x, y);
        }

        static RectTransform Rect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.layer = parent.gameObject.layer;
            var r = (RectTransform)go.transform;
            r.SetParent(parent, false);
            return r;
        }

        static UnityEngine.UI.Image Img(RectTransform r, Color c)
        {
            var i = r.gameObject.AddComponent<UnityEngine.UI.Image>();
            i.color = c; i.raycastTarget = false;
            return i;
        }

        TextMeshProUGUI Text(RectTransform parent, string s, float size, FontStyles style, TextAlignmentOptions align)
        {
            var r = Rect("Text", parent);
            var t = r.gameObject.AddComponent<TextMeshProUGUI>();
            t.text = s; t.fontSize = size; t.fontStyle = style; t.alignment = align;
            t.color = textColor; t.raycastTarget = false;
            t.textWrappingMode = TextWrappingModes.NoWrap; t.overflowMode = TextOverflowModes.Truncate;
            return t;
        }
    }
}
