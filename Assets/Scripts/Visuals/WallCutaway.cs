using System.Collections.Generic;
using HordeDefence.Combat;
using UnityEngine;

namespace HordeDefence.Visuals
{
    /// <summary>Kat dosemesi / kule catisi: altindaki bolgede asker varken ve kamera ustteyken noktali saydamlasir (golgesi kalir).</summary>
    public class WallCutaway : MonoBehaviour
    {
        [System.Serializable]
        public class Item { public Renderer renderer; [Tooltip("Bu kutuda (dunya) asker varsa saydamlasir")] public Bounds zone; [System.NonSerialized] public float now, goal; }

        public List<Item> items = new List<Item>();
        [Range(0f, 1f)] public float fade = 0.72f;
        static readonly int Fade = Shader.PropertyToID("_Fade");
        MaterialPropertyBlock mpb;
        float next;

        void Update()
        {
            if (Time.unscaledTime >= next)
            {
                next = Time.unscaledTime + 0.12f; var cam = Camera.main;
                foreach (var it in items)
                {
                    it.goal = 0f;
                    if (cam == null || cam.transform.position.y < it.zone.max.y) continue;
                    foreach (var h in Health.Soldiers) if (Health.Alive(h) && it.zone.Contains(h.transform.position + Vector3.up * 0.5f)) { it.goal = fade; break; }
                }
            }
            foreach (var it in items)
            {
                if (it.renderer == null || Mathf.Approximately(it.now, it.goal)) continue;
                it.now = Mathf.MoveTowards(it.now, it.goal, Time.unscaledDeltaTime * 3f);
                if (it.now <= 0f) { it.renderer.SetPropertyBlock(null); continue; }   // SRP Batcher'a geri don
                mpb ??= new MaterialPropertyBlock(); mpb.SetFloat(Fade, it.now); it.renderer.SetPropertyBlock(mpb);
            }
        }
    }
}
