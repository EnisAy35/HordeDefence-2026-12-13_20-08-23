using HordeDefence.Combat;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using Ugui = UnityEngine.UI;

namespace HordeDefence.UI
{
    /// <summary>
    /// Deneme paneli (sag altta, insa panelinin ustunde): bombayi fareyle tut, zombilerin ustune surukle, birak. Halkalar olum ve savurma alanini gosterir;
    /// panelin ya da baska bir arayuzun ustune birakilirsa vazgecilir. WaveHUD ekler.
    /// </summary>
    public class BombPanel : MonoBehaviour
    {
        static BombPanel instance; bool dragging; int endedAt = -1;
        /// <summary>Surukleme sirasinda (ve bittigi karede) secim ve emir tiklamalari bekler.</summary>
        public static bool Dragging => instance != null && (instance.dragging || Time.frameCount == instance.endedAt);
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)] static void ResetStatics() => instance = null;

        static readonly string[] Titles = { "El bombası", "Tank mermisi", "Havan topu" }, Sizes = { "küçük  [B]", "orta  [C]", "büyük  [V]" };
        static readonly ExplosiveKind[] Kinds = { ExplosiveKind.Grenade, ExplosiveKind.Shell, ExplosiveKind.Mortar };
        Camera cam; RectTransform icon; LineRenderer kill, knock; ExplosiveKind kind; bool valid; Vector3 at;

        void Awake()
        {
            instance = this; cam = Camera.main; Explosion.Warm(); const float w = 94, h = 112, gap = 8;
            var p = UiKit.Rect("BombPanel", transform); p.anchorMin = p.anchorMax = p.pivot = new Vector2(1, 0); p.anchoredPosition = new Vector2(-16, 224); p.sizeDelta = new Vector2(20 + 3 * w + 2 * gap, h + 48); UiKit.Img(p, UiKit.Panel, true);
            UiKit.Top(UiKit.Label(p, "BOMBA DENE  <size=12><color=#9eb2ba>sürükle, bırak</color></size>", 15, UiKit.Accent, true).rectTransform, 9, 22, 12, 12);
            for (int i = 0; i < 3; i++)
            {
                var c = UiKit.Rect(Titles[i], p); c.anchorMin = c.anchorMax = c.pivot = Vector2.zero; c.sizeDelta = new Vector2(w, h); c.anchoredPosition = new Vector2(10 + i * (w + gap), 10); UiKit.Button(c, UiKit.Card, () => { });
                var pic = UiKit.Rect("Pic", c); pic.anchorMin = pic.anchorMax = pic.pivot = new Vector2(0.5f, 1); pic.anchoredPosition = new Vector2(0, -6); pic.sizeDelta = Vector2.one * 60; Icon(pic, Kinds[i]);
                UiKit.Top(UiKit.Label(c, Titles[i], 13, UiKit.Text, true, TextAlignmentOptions.Center).rectTransform, 70, 18, 2, 2); UiKit.Top(UiKit.Label(c, Sizes[i], 12, UiKit.Dim, false, TextAlignmentOptions.Center).rectTransform, 88, 17, 2, 2);
                var d = c.gameObject.AddComponent<BombCard>(); d.panel = this; d.kind = Kinds[i];
            }
            kill = Ring("KillRing", new Color(1f, 0.32f, 0.16f, 0.95f), 0.09f); knock = Ring("KnockRing", new Color(1f, 0.72f, 0.25f, 0.7f), 0.05f);
        }
        void OnDestroy() { if (kill != null) Destroy(kill.gameObject); if (knock != null) Destroy(knock.gameObject); if (instance == this) instance = null; }

        static void Icon(RectTransform r, ExplosiveKind k) { var i = r.gameObject.AddComponent<Ugui.RawImage>(); i.texture = Resources.Load<Texture2D>("Fx/Icon_" + k); i.raycastTarget = false; }
        static LineRenderer Ring(string n, Color c, float w)
        {
            var l = new GameObject(n).AddComponent<LineRenderer>(); l.material = new Material(Shader.Find("Sprites/Default")); l.startColor = l.endColor = c; l.widthMultiplier = w; l.loop = true; l.positionCount = 64; l.alignment = LineAlignment.TransformZ; l.transform.rotation = Quaternion.Euler(90, 0, 0);
            l.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; l.enabled = false; return l;
        }
        static void Circle(LineRenderer l, Vector3 c, float r) { for (int i = 0; i < 64; i++) { float a = i * Mathf.PI / 32f; l.SetPosition(i, c + new Vector3(Mathf.Cos(a) * r, 0.12f, Mathf.Sin(a) * r)); } }

        public void Begin(ExplosiveKind k, Vector2 mouse)
        {
            dragging = true; kind = k; icon = UiKit.Rect("DragBomb", transform); icon.sizeDelta = Vector2.one * 52; Icon(icon, k); Move(mouse);
        }
        public void Move(Vector2 mouse)
        {
            if (!dragging) return; icon.position = mouse; icon.SetAsLastSibling();
            bool ui = RTS.SelectionManager.IsPointerOverUI != null && RTS.SelectionManager.IsPointerOverUI(mouse); valid = !ui && ZombieSpawner.BombPoint(cam.ScreenPointToRay(mouse), out at); kill.enabled = knock.enabled = valid;
            var e = Explosion.Prefab(kind); if (valid && e != null) { Circle(kill, at, e.LethalRadius); Circle(knock, at, e.knockRadius); }
        }
        public void Drop(Vector2 mouse)
        {
            if (!dragging) return; Move(mouse); dragging = false; endedAt = Time.frameCount; Destroy(icon.gameObject); kill.enabled = knock.enabled = false;
            if (valid) Explosion.At(kind, at);
        }
    }

    public class BombCard : MonoBehaviour, IBeginDragHandler, IDragHandler, IEndDragHandler, IInitializePotentialDragHandler
    {
        public BombPanel panel; public ExplosiveKind kind;
        public void OnInitializePotentialDrag(PointerEventData e) => e.useDragThreshold = false;
        public void OnBeginDrag(PointerEventData e) { if (e.button == PointerEventData.InputButton.Left) panel.Begin(kind, e.position); }
        public void OnDrag(PointerEventData e) => panel.Move(e.position);
        public void OnEndDrag(PointerEventData e) => panel.Drop(e.position);
    }
}
