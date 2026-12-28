using System.Collections.Generic;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>
    /// Aracin taretindeki nisanci: oyunun askeri, silahi iki eliyle tutar ve atesi o yapiyor gibi gorunur.
    /// Klip yok, tamami kodla: bas hedefe once doner, govde silaha uzanir, kollar iki kemikli IK ile kabzalarda, tetik parmakla cekilir, omuz geri teper, sandik bitince sol el seridi degistirir.
    /// Arac vurulunca oldugu yere yigilir. Kok nesne taretin cocugudur (GunnerFeet), on yuz +Z.
    /// </summary>
    [DefaultExecutionOrder(50)]
    public class TurretGunner : MonoBehaviour
    {
        public Vehicle vehicle;
        public Transform gripL, gripR, beltFeed, trigger, charger;
        [Tooltip("Kurma kolunun yolu (m) ve tetigin acisi")] public float chargerTravel = 0.14f, triggerAngle = 8f;

        class Arm { public Transform up, low, hand; public Quaternion toBone; public float a, b; public Vector3 fingers, palm; public List<(Transform t, Quaternion open, Quaternion fist)> curl = new List<(Transform, Quaternion, Quaternion)>(); }
        readonly Dictionary<Transform, Quaternion> rest = new Dictionary<Transform, Quaternion>();
        Transform s1, s2, s3, neck, head, pelvis; Arm L, R; Vector3 pelvisRest, chargerHome; Quaternion triggerHome;
        float lean = 6f, leanVel, headYaw, headPitch, recoil, push, seed, dead, twist; Vector2 sway, swayVel; float lastYaw;

        void Awake()
        {
            var an = GetComponentInChildren<Animator>(); if (an != null) an.enabled = false;
            var map = new Dictionary<string, Transform>(); foreach (var t in GetComponentsInChildren<Transform>()) map[t.name] = t;
            pelvis = map["pelvis"]; s1 = map["spine_01"]; s2 = map["spine_02"]; s3 = map["spine_03"]; neck = map["neck_01"]; head = map["head"]; pelvisRest = pelvis.localPosition;
            foreach (var t in pelvis.GetComponentsInChildren<Transform>()) rest[t] = t.localRotation;
            L = MakeArm(map, "_l", 1f); R = MakeArm(map, "_r", -1f); seed = Random.value * 50f;
            if (charger != null) chargerHome = charger.localPosition; if (trigger != null) triggerHome = trigger.localRotation;
            lastYaw = vehicle.turret.eulerAngles.y;
        }

        /// <summary>Elin parmak ve avuc yonunu kemiklerden olcer; parmaklari avuca dogru kapatan donusleri hazirlar.</summary>
        Arm MakeArm(Dictionary<string, Transform> m, string s, float inward)
        {
            var r = new Arm { up = m["upperarm" + s], low = m["lowerarm" + s], hand = m["hand" + s] };
            r.a = Vector3.Distance(r.up.position, r.low.position); r.b = Vector3.Distance(r.low.position, r.hand.position);
            Vector3 f = (m["middle_01" + s].position - r.hand.position).normalized, across = (m["index_01" + s].position - m["pinky_01" + s].position).normalized;
            Vector3 palm = Vector3.Cross(f, across).normalized; if (s == "_r") palm = -palm;   // sol el: parmak x (serce->isaret) avuc disi/ici; asagida basparmakla dogrulanir
            Vector3 thumb = (m["thumb_03" + s].position - m["thumb_01" + s].position).normalized; if (Vector3.Dot(palm, thumb) < 0f && Mathf.Abs(Vector3.Dot(palm, thumb)) > 0.15f) palm = -palm;
            // kavrama: parmaklar ileri, avuc iceri, basparmak ustte
            r.fingers = new Vector3(inward * 0.25f, -0.1f, 1f).normalized; r.palm = new Vector3(inward, 0f, -0.1f).normalized;
            r.toBone = Quaternion.Inverse(Quaternion.LookRotation(f, palm)) * r.hand.rotation;
            foreach (var n in new[] { "index", "middle", "ring", "pinky" })
            {
                float[] deg = n == "index" ? new[] { 45f, 60f, 35f } : new[] { 62f, 78f, 48f };
                var chain = new[] { m[n + "_01" + s], m[n + "_02" + s], m[n + "_03" + s] }; var open = System.Array.ConvertAll(chain, t => t.localRotation); Vector3 axis = Vector3.Cross(f, palm).normalized;
                for (int i = 0; i < 3; i++) chain[i].rotation = Quaternion.AngleAxis(deg[i], axis) * chain[i].rotation;   // ust kemik alttakini de tasir: acilar toplanir
                for (int i = 0; i < 3; i++) { r.curl.Add((chain[i], open[i], chain[i].localRotation)); }
                for (int i = 0; i < 3; i++) chain[i].localRotation = open[i];
            }
            return r;
        }

        void LateUpdate()
        {
            float dt = Time.deltaTime; if (dt <= 0f) return;
            foreach (var p in rest) p.Key.localRotation = p.Value;
            Transform root = transform; Vector3 right = root.right, up = root.up;
            if (vehicle.IsDead) { Slump(dt, right, root.forward); return; }

            // silkinme: aracin hareketi ve taretin donusu govdeyi geciktirir
            float y = vehicle.turret.eulerAngles.y, rate = Mathf.DeltaAngle(lastYaw, y) / dt; lastYaw = y;
            Vector2 goal = new Vector2(Mathf.Clamp(vehicle.Lean.x * 1.2f, -5f, 5f), Mathf.Clamp(-rate * 0.05f, -7f, 7f)); swayVel += ((goal - sway) * 60f - swayVel * 11f) * dt; sway += swayVel * dt;
            recoil = Mathf.MoveTowards(recoil, 0f, dt * 14f); recoil = Mathf.Max(recoil, vehicle.Kick / 0.05f);
            push = Mathf.Lerp(push, vehicle.Firing ? 1f : 0f, 1f - Mathf.Exp(-9f * dt));
            float breath = Mathf.Sin((Time.time + seed) * 1.7f) * (1f - push), rel = vehicle.ReloadPhase;

            // bas hedefe silahtan once bakar
            Vector3 look = root.InverseTransformDirection(vehicle.LookDirection); float wy = Mathf.Clamp(Mathf.Atan2(look.x, look.z) * Mathf.Rad2Deg, -70f, 70f), wp = Mathf.Clamp(-Mathf.Asin(Mathf.Clamp(look.normalized.y, -1f, 1f)) * Mathf.Rad2Deg, -30f, 35f);
            if (rel > 0f) { wy = Mathf.Lerp(wy, -12f, 0.9f); wp = Mathf.Lerp(wp, 30f, 0.9f); }
            float k = 1f - Mathf.Exp(-7f * dt); headYaw = Mathf.Lerp(headYaw, wy, k); headPitch = Mathf.Lerp(headPitch, wp, k); twist = Mathf.Lerp(twist, wy * 0.18f, 1f - Mathf.Exp(-4f * dt));

            float bend = lean + breath * 0.7f + push * 3f - recoil * 1.6f + sway.x;
            pelvis.localPosition = pelvisRest;
            Turn(s1, right, bend * 0.35f); Turn(s2, right, bend * 0.35f); Turn(s3, right, bend * 0.3f - recoil * 0.8f);
            Turn(s1, root.forward, sway.y * 0.5f); Turn(s3, root.forward, sway.y * 0.5f); Turn(s2, up, twist * 0.5f); Turn(s3, up, twist * 0.5f);
            Turn(neck, right, -bend * 0.5f + headPitch * 0.4f + push * 4f); Turn(head, right, -bend * 0.5f + headPitch * 0.6f + push * 4f + recoil * 1.2f);
            Turn(neck, up, (headYaw - twist) * 0.4f); Turn(head, up, (headYaw - twist) * 0.6f);

            // eller: kabzalar; sandik degisirken sol el besleme agzina, sonra sag el kurma koluna
            Vector3 lp = gripL.position, rp = gripR.position; float lOpen = 0f, rOpen = 0f, pull = 0f; Transform gun = vehicle.gun;
            if (rel > 0f)
            {
                Vector3 feed = beltFeed.position + gun.up * 0.05f - gun.right * 0.03f, box = beltFeed.position - gun.right * 0.16f - gun.up * 0.12f - gun.forward * 0.02f;
                lp = Path(rel, lp, feed, box, feed); lOpen = Bump(rel, 0.03f, 0.10f, 0.66f, 0.74f) * 0.55f;
                if (charger != null)
                {
                    float go = Bump(rel, 0.70f, 0.78f, 0.90f, 0.98f); pull = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.79f, 0.85f, rel)) * (rel < 0.88f ? 1f : Mathf.Clamp01(1f - (rel - 0.88f) / 0.015f));
                    Vector3 knob = charger.parent.TransformPoint(chargerHome) + gun.right * 0.07f - gun.forward * (0.03f + pull * chargerTravel) ; rp = Vector3.Lerp(rp, knob, go) + gun.right * (Mathf.Sin(go * Mathf.PI) * 0.05f); rOpen = Mathf.Sin(go * Mathf.PI) * 0.5f;
                }
            }
            // sandik acilirken silah duraksar; atista mekanizma geri gelir
            if (charger != null) charger.localPosition = chargerHome - charger.parent.InverseTransformDirection(gun.forward) * (pull * chargerTravel);
            if (trigger != null) trigger.localRotation = Quaternion.AngleAxis(vehicle.Firing ? triggerAngle : 0f, Vector3.right) * triggerHome;

            float need = Mathf.Max(Reach(L, lp, gun, lOpen), Reach(R, rp, gun, rOpen));   // kol yetmiyorsa govde uzanir, fazla yakinsa dogrulur
            lean = Mathf.SmoothDamp(lean, Mathf.Clamp(lean + need * 130f, 2f, 34f), ref leanVel, 0.12f);
        }

        static void Turn(Transform t, Vector3 axis, float deg) => t.rotation = Quaternion.AngleAxis(deg, axis) * t.rotation;
        static float Bump(float t, float a, float b, float c, float d) => Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(a, b, t)) * (1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(c, d, t)));
        static Vector3 Path(float t, Vector3 grip, Vector3 feed, Vector3 box, Vector3 feed2)
        {
            float S(float a, float b) => Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(a, b, t));
            Vector3 p = Vector3.Lerp(grip, feed, S(0.03f, 0.14f)); p = Vector3.Lerp(p, box, S(0.20f, 0.34f)); p = Vector3.Lerp(p, feed2, S(0.42f, 0.56f)); return Vector3.Lerp(p, grip, S(0.64f, 0.76f));
        }

        /// <summary>Kolu hedefe kurar; donen deger: kolun yetmedigi (+) ya da fazla bukuldugu (-) mesafe.</summary>
        float Reach(Arm m, Vector3 grip, Transform gun, float open)
        {
            Quaternion look = Quaternion.LookRotation(gun.TransformDirection(m.fingers), gun.TransformDirection(m.palm));
            Vector3 wrist = grip - look * Vector3.forward * 0.088f - look * Vector3.up * 0.032f, sh = m.up.position, d = wrist - sh; float len = d.magnitude, max = (m.a + m.b) * 0.985f, c = Mathf.Min(len, max); d /= len;
            float side = m == L ? -1f : 1f; Vector3 pole = -transform.up * 0.85f + transform.right * side * 0.6f - transform.forward * 0.15f; pole = Vector3.ProjectOnPlane(pole, d).normalized;
            float cos = Mathf.Clamp((m.a * m.a + c * c - m.b * m.b) / (2f * m.a * c), -1f, 1f); Vector3 elbow = sh + d * (cos * m.a) + pole * (Mathf.Sqrt(1f - cos * cos) * m.a), end = sh + d * c;
            m.up.rotation = Quaternion.FromToRotation(m.low.position - sh, elbow - sh) * m.up.rotation; m.low.rotation = Quaternion.FromToRotation(m.hand.position - m.low.position, end - m.low.position) * m.low.rotation;
            m.hand.rotation = look * m.toBone; foreach (var f in m.curl) f.t.localRotation = Quaternion.Slerp(f.fist, f.open, open);
            float want = (m.a + m.b) * 0.93f; return len > max ? len - max + 0.01f : len < want * 0.82f ? len - want * 0.82f : 0f;
        }

        void Slump(float dt, Vector3 right, Vector3 fwd)
        {
            dead = Mathf.Min(1f, dead + dt / 0.7f); float e = dead * dead * (3f - 2f * dead); pelvis.localPosition = pelvisRest; transform.localPosition += Vector3.down * (dt * 0.25f * (dead < 1f ? 1f : 0f));
            Turn(s1, right, 24f * e); Turn(s2, right, 22f * e); Turn(s3, right, 14f * e); Turn(s2, fwd, 14f * e); Turn(neck, right, 25f * e); Turn(head, right, 22f * e); Turn(head, fwd, 16f * e);
            foreach (var m in new[] { L, R }) { Vector3 down = -transform.up + fwd * 0.35f; m.up.rotation = Quaternion.Slerp(m.up.rotation, Quaternion.FromToRotation(m.low.position - m.up.position, down) * m.up.rotation, e); m.low.rotation = Quaternion.Slerp(m.low.rotation, Quaternion.FromToRotation(m.hand.position - m.low.position, down + fwd * 0.3f) * m.low.rotation, e); }
        }
    }
}
