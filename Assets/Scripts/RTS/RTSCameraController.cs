using UnityEngine;
using UnityEngine.InputSystem;

namespace HordeDefence.RTS
{
    /// <summary>
    /// RTS kamera: WASD/oklar veya ekran kenari ile kaydir, tekerlek ile yakinlas,
    /// Q/E veya orta tus surukleyerek don. Kamera bir "pivot" etrafinda yorunge yapar; gezinme siniri yoktur (oyuncu istegi).
    /// </summary>
    public class RTSCameraController : MonoBehaviour
    {
        public Vector3 pivot = new Vector3(0, 0, 2);
        public float yaw = 180f;
        public float pitch = 50f;
        public float distance = 26f;
        public float minDistance = 6f, maxDistance = 60f;
        public float panSpeed = 18f;
        public float edgePan = 12f;
        public bool useEdgePan = true;
        public float rotateSpeed = 90f;

        float targetDistance, shake;

        /// <summary>Patlama sarsintisi: uzaktaki daha az sallar.</summary>
        public void Shake(Vector3 at, float amount) => shake = Mathf.Min(1.2f, shake + amount * Mathf.Clamp01(1.4f - Vector3.Distance(transform.position, at) / 60f));

        void Start()
        {
            targetDistance = distance;
            Apply();
        }

        void Update()
        {
            var kb = Keyboard.current; var mouse = Mouse.current;
            float dt = Time.unscaledDeltaTime;
            Vector2 move = Vector2.zero;
            if (kb != null)
            {
                if (kb.wKey.isPressed || kb.upArrowKey.isPressed) move.y += 1;
                if (kb.sKey.isPressed || kb.downArrowKey.isPressed) move.y -= 1;
                if (kb.aKey.isPressed || kb.leftArrowKey.isPressed) move.x -= 1;
                if (kb.dKey.isPressed || kb.rightArrowKey.isPressed) move.x += 1;
                if (kb.qKey.isPressed) yaw += rotateSpeed * dt;
                if (kb.eKey.isPressed) yaw -= rotateSpeed * dt;
            }
            if (mouse != null)
            {
                Vector2 mp = mouse.position.ReadValue();
                if (useEdgePan && Application.isFocused && mp.x >= 0 && mp.y >= 0 && mp.x <= Screen.width && mp.y <= Screen.height)
                {
                    if (mp.x < edgePan) move.x -= 1; else if (mp.x > Screen.width - edgePan) move.x += 1;
                    if (mp.y < edgePan) move.y -= 1; else if (mp.y > Screen.height - edgePan) move.y += 1;
                }
                if (mouse.middleButton.isPressed)
                {
                    Vector2 d = mouse.delta.ReadValue();
                    yaw += d.x * 0.25f;
                    pitch = Mathf.Clamp(pitch - d.y * 0.2f, 25f, 85f);
                }
                float scroll = mouse.scroll.ReadValue().y;
                if (Mathf.Abs(scroll) > 0.01f)
                    targetDistance = Mathf.Clamp(targetDistance * (scroll > 0 ? 0.88f : 1.12f), minDistance, maxDistance);
            }

            var rot = Quaternion.Euler(0, yaw, 0);
            Vector3 fwd = rot * Vector3.forward, right = rot * Vector3.right;
            float speed = panSpeed * Mathf.Lerp(0.5f, 1.6f, Mathf.InverseLerp(minDistance, maxDistance, distance));
            pivot += (fwd * move.y + right * move.x) * speed * dt;
            distance = Mathf.Lerp(distance, targetDistance, 1f - Mathf.Exp(-10f * dt));
            shake = Mathf.MoveTowards(shake, 0f, dt * (0.6f + shake * 2.5f));
            Apply();
        }

        /// <summary>Kamerayi bir noktaya ortalar (yaw/zoom korunur).</summary>
        public void FocusOn(Vector3 point)
        {
            pivot.x = point.x;
            pivot.z = point.z;
            Apply();
        }

        void Apply()
        {
            var rot = Quaternion.Euler(pitch, yaw, 0);
            transform.position = pivot - rot * Vector3.forward * distance;
            transform.rotation = rot;
            if (shake <= 0f) return;
            float t = Time.unscaledTime * 24f, a = shake * shake; float N(float s) => Mathf.PerlinNoise(t, s) * 2f - 1f;
            transform.position += rot * new Vector3(N(1.3f), N(5.1f), 0f) * (a * 0.02f * distance);
            transform.rotation = rot * Quaternion.Euler(N(9.7f) * a * 1.2f, N(3.9f) * a * 1.2f, N(7.7f) * a * 1.6f);
        }
    }
}
