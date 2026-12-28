using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using Ugui = UnityEngine.UI;

namespace HordeDefence.UI
{
    /// <summary>Oyun ici panellerin ortak gorunusu: yuvarlak koseli yuzeyler, yazi, kart, ilerleme cubugu.</summary>
    public static class UiKit
    {
        public static readonly Color Panel = new Color(0.045f, 0.065f, 0.075f, 0.95f), Card = new Color(0.10f, 0.135f, 0.15f, 1f), Line = new Color(0.45f, 0.75f, 0.95f, 0.35f),
            Accent = new Color(0.49f, 0.83f, 1f, 1f), Text = new Color(0.92f, 0.95f, 0.96f, 1f), Dim = new Color(0.62f, 0.70f, 0.73f, 1f), Warn = new Color(1f, 0.62f, 0.32f, 1f);
        static Sprite round, ring;

        /// <summary>Dolu ya da yalniz kenar: 9 dilimli yuvarlak kose.</summary>
        static Sprite Make(bool outline)
        {
            const int n = 48; const float rad = 12f; var t = new Texture2D(n, n, TextureFormat.RGBA32, false) { hideFlags = HideFlags.HideAndDontSave, filterMode = FilterMode.Bilinear };
            for (int y = 0; y < n; y++) for (int x = 0; x < n; x++)
            {
                float c = n / 2f - 0.5f; var q = new Vector2(Mathf.Max(0, Mathf.Abs(x - c) - (n / 2f - rad)), Mathf.Max(0, Mathf.Abs(y - c) - (n / 2f - rad)));
                float d = q.magnitude - rad + 0.5f;   // disari +
                if (q.x == 0 || q.y == 0) d = Mathf.Max(Mathf.Abs(x - c), Mathf.Abs(y - c)) - (n / 2f - 0.5f);
                float a = Mathf.Clamp01(0.5f - d); if (outline) a = Mathf.Min(a, Mathf.Clamp01(d + 2.6f));
                t.SetPixel(x, y, new Color(1, 1, 1, a));
            }
            t.Apply(); var s = Sprite.Create(t, new Rect(0, 0, n, n), Vector2.one / 2, 100, 0, SpriteMeshType.FullRect, Vector4.one * 16); s.hideFlags = HideFlags.HideAndDontSave; return s;
        }
        public static Sprite Round => round != null ? round : round = Make(false);
        public static Sprite Ring => ring != null ? ring : ring = Make(true);

        public static RectTransform Rect(string n, Transform p) { var g = new GameObject(n, typeof(RectTransform)) { layer = p.gameObject.layer }; g.transform.SetParent(p, false); return (RectTransform)g.transform; }
        public static Ugui.Image Img(RectTransform r, Color c, bool click = false, bool outline = false)
        { var i = r.gameObject.AddComponent<Ugui.Image>(); i.sprite = outline ? Ring : Round; i.type = Ugui.Image.Type.Sliced; i.pixelsPerUnitMultiplier = 1.6f; i.color = c; i.raycastTarget = click; return i; }
        public static void Stretch(RectTransform r, float l = 0, float b = 0, float ri = 0, float t = 0) { r.anchorMin = Vector2.zero; r.anchorMax = Vector2.one; r.offsetMin = new Vector2(l, b); r.offsetMax = new Vector2(-ri, -t); }
        /// <summary>Ust kenara dayali serit: ustten y, yukseklik h.</summary>
        public static void Top(RectTransform r, float y, float h, float l = 0, float ri = 0) { r.anchorMin = new Vector2(0, 1); r.anchorMax = Vector2.one; r.pivot = new Vector2(0.5f, 1); r.offsetMin = new Vector2(l, -y - h); r.offsetMax = new Vector2(-ri, -y); }
        public static TextMeshProUGUI Label(RectTransform p, string s, float size, Color c, bool bold = false, TextAlignmentOptions align = TextAlignmentOptions.Left, bool wrap = false)
        {
            var t = Rect("Text", p).gameObject.AddComponent<TextMeshProUGUI>(); t.text = s; t.fontSize = size; t.fontStyle = bold ? FontStyles.Bold : FontStyles.Normal; t.color = c; t.raycastTarget = false; t.alignment = align;
            t.textWrappingMode = wrap ? TextWrappingModes.Normal : TextWrappingModes.NoWrap; t.overflowMode = TextOverflowModes.Truncate; return t;
        }
        public static Ugui.Button Button(RectTransform r, Color c, UnityEngine.Events.UnityAction a)
        {
            var img = Img(r, c, true); var b = r.gameObject.AddComponent<Ugui.Button>(); b.targetGraphic = img; b.onClick.AddListener(a); b.navigation = new Ugui.Navigation { mode = Ugui.Navigation.Mode.None };
            var line = Rect("Line", r); Stretch(line); var h = r.gameObject.AddComponent<UiHover>(); h.line = Img(line, Line, false, true); return b;
        }
        public static Ugui.Button TextButton(RectTransform p, string s, float w, float h, UnityEngine.Events.UnityAction a)
        { var r = Rect(s, p); r.sizeDelta = new Vector2(w, h); var b = Button(r, Card, a); Stretch(Label(r, s, 14, Text, true, TextAlignmentOptions.Center).rectTransform, 6, 0, 6, 0); return b; }
        /// <summary>Kart resmi: kenarlari yuvarlatilmis cerceve icinde, tasan kismi kirpilir.</summary>
        public static void Picture(RectTransform r, Texture tex, Color back)
        {
            Img(r, back); if (tex == null) return; r.gameObject.AddComponent<Ugui.Mask>();
            var p = Rect("Picture", r); Stretch(p); var i = p.gameObject.AddComponent<Ugui.RawImage>(); i.texture = tex; i.raycastTarget = false;
            var f = p.gameObject.AddComponent<Ugui.AspectRatioFitter>(); f.aspectMode = Ugui.AspectRatioFitter.AspectMode.EnvelopeParent; f.aspectRatio = (float)tex.width / tex.height;
        }
        /// <summary>Donus: dolgunun RectTransform'u; anchorMax.x = oran.</summary>
        public static RectTransform Bar(RectTransform r, Color c) { Img(r, new Color(0, 0, 0, 0.55f)); var f = Rect("Fill", r); Stretch(f); f.anchorMax = new Vector2(0, 1); f.gameObject.AddComponent<Ugui.Image>().color = c; f.GetComponent<Ugui.Image>().raycastTarget = false; return f; }
        public static void Fill(RectTransform bar, float k) => bar.anchorMax = new Vector2(Mathf.Clamp01(k), 1);
        public static void Clear(Transform t) { for (int i = t.childCount - 1; i >= 0; i--) { var c = t.GetChild(i).gameObject; c.SetActive(false); Object.Destroy(c); } }
    }

    /// <summary>Fare ustundeyken cerceve parlar ve kart hafifce buyur.</summary>
    public class UiHover : MonoBehaviour, IPointerEnterHandler, IPointerExitHandler
    {
        public Ugui.Image line; public bool on; public Color rest = UiKit.Line; public System.Action<bool> changed;
        public void OnPointerEnter(PointerEventData e) { on = true; changed?.Invoke(true); }
        public void OnPointerExit(PointerEventData e) { on = false; changed?.Invoke(false); }
        void OnDisable() { if (on) { on = false; changed?.Invoke(false); } transform.localScale = Vector3.one; }
        void Update()
        {
            float k = 1f - Mathf.Exp(-14f * Time.unscaledDeltaTime); transform.localScale = Vector3.Lerp(transform.localScale, Vector3.one * (on ? 1.025f : 1f), k);
            if (line != null) line.color = Color.Lerp(line.color, on ? UiKit.Accent : rest, k);
        }
    }
}
