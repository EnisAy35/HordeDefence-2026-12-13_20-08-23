using UnityEngine;
using UnityEngine.InputSystem;

namespace HordeDefence.RTS
{
    /// <summary>
    /// RTS kamera: WASD/oklar veya ekran kenari ile kaydir, tekerlek ile yakinlas,
    /// Q/E veya orta tus surukleyerek don. Kamera bir "pivot" etrafinda yorunge yapar.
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
        public Vector2 boundsX = new Vector2(-12, 12), boundsZ = new Vector2(-60, 50);

        float targetDistance;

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
            pivot.x = Mathf.Clamp(pivot.x, boundsX.x, boundsX.y);
            pivot.z = Mathf.Clamp(pivot.z, boundsZ.x, boundsZ.y);
            distance = Mathf.Lerp(distance, targetDistance, 1f - Mathf.Exp(-10f * dt));
            Apply();
        }

        /// <summary>Kamerayi bir noktaya ortalar (yaw/zoom korunur).</summary>
        public void FocusOn(Vector3 point)
        {
            pivot.x = Mathf.Clamp(point.x, boundsX.x, boundsX.y);
            pivot.z = Mathf.Clamp(point.z, boundsZ.x, boundsZ.y);
            Apply();
        }

        void Apply()
        {
            var rot = Quaternion.Euler(pitch, yaw, 0);
            transform.position = pivot - rot * Vector3.forward * distance;
            transform.rotation = rot;
        }
    }
}
