using HordeDefence.Combat;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>
    /// Sarjor degistirme animasyonu (prosedurel IK): silah gogus onune cekilip yana yatirilir, sol el
    /// anahtar noktalar arasinda gezer, sarjor/kutu ele baglanir, yere duser, yenisi takilir.
    ///  M4A1  : sarjoru cek -> (bossa yere) -> yelek cebi -> tak -> avucla oturt -> (bossa surgu tutucuya bas)
    ///  UMP45 : ayni; bossa sol ondeki kurma kolunu geri cek-birak
    ///  M249  : kapak mandali -> kapagi ac -> kutuyu cek, yere birak -> kalcadaki yeni kutu -> tak -> seridi
    ///          tablaya yerlestir -> kapagi kapat
    /// Sureler WeaponData.reloadTime'a gore olceklenir.
    /// </summary>
    public partial class WeaponHolder
    {
        enum K { Grip, MagSeat, MagPulled, MagBelow, MagSlap, Pouch, PouchUp, Hip, HipUp, Bolt, BoltPress, Charge, ChargeBack, ChargeOff,
                 Latch, CoverFront, CoverPress, Tray, TraySweep }

        struct Key { public float t; public K k; public Key(float t, K k) { this.t = t; this.k = k; } }

        // anahtar zamanlar saniye cinsinden (taslak sure); calisirken toplam sureye olceklenir
        static readonly Key[] MagTac =
        {
            new Key(0f, K.Grip), new Key(0.28f, K.MagSeat), new Key(0.45f, K.MagPulled), new Key(0.9f, K.Pouch), new Key(1.05f, K.PouchUp),
            new Key(1.42f, K.MagBelow), new Key(1.62f, K.MagSeat), new Key(1.7f, K.MagSlap), new Key(1.78f, K.MagSeat), new Key(2.1f, K.Grip),
        };
        static readonly Key[] MagEmptyBolt =
        {
            new Key(0f, K.Grip), new Key(0.28f, K.MagSeat), new Key(0.45f, K.MagPulled), new Key(0.9f, K.Pouch), new Key(1.05f, K.PouchUp),
            new Key(1.42f, K.MagBelow), new Key(1.62f, K.MagSeat), new Key(1.7f, K.MagSlap), new Key(1.78f, K.MagSeat),
            new Key(1.95f, K.Bolt), new Key(2.02f, K.BoltPress), new Key(2.1f, K.Bolt), new Key(2.45f, K.Grip),
        };
        static readonly Key[] MagEmptyCharge =
        {
            new Key(0f, K.Grip), new Key(0.28f, K.MagSeat), new Key(0.45f, K.MagPulled), new Key(0.9f, K.Pouch), new Key(1.05f, K.PouchUp),
            new Key(1.42f, K.MagBelow), new Key(1.62f, K.MagSeat), new Key(1.7f, K.MagSlap), new Key(1.78f, K.MagSeat),
            new Key(1.98f, K.Charge), new Key(2.12f, K.ChargeBack), new Key(2.2f, K.ChargeOff), new Key(2.6f, K.Grip),
        };
        static readonly Key[] Belt =
        {
            new Key(0f, K.Grip), new Key(0.3f, K.Latch), new Key(0.55f, K.Latch), new Key(0.8f, K.MagSeat), new Key(1.2f, K.MagPulled),
            new Key(1.75f, K.Hip), new Key(1.95f, K.HipUp), new Key(2.45f, K.MagBelow), new Key(2.65f, K.MagSeat),
            new Key(2.95f, K.Tray), new Key(3.15f, K.TraySweep), new Key(3.4f, K.CoverFront), new Key(3.65f, K.CoverFront),
            new Key(3.75f, K.CoverPress), new Key(4.2f, K.Grip),
        };
        // olaylar (taslak saniye): elle kavrama, birakma/dusurme, yeni sarjoru gosterme, oturma baslangici/sonu
        struct Events { public float grab, drop, show, seatStart, seat; public float coverOpen0, coverOpen1, coverClose0, coverClose1; }
        static readonly Events MagEv = new Events { grab = 0.28f, drop = 0.32f, show = 0.97f, seatStart = 1.45f, seat = 1.62f, coverOpen0 = -1f };
        static readonly Events BeltEv = new Events { grab = 0.8f, drop = 1.22f, show = 1.85f, seatStart = 2.48f, seat = 2.65f,
                                                     coverOpen0 = 0.3f, coverOpen1 = 0.55f, coverClose0 = 3.4f, coverClose1 = 3.65f };
        const float CoverAngle = 70f;

        WeaponInstance wi;
        Key[] rKeys;
        Events rEv;
        float rT = -1f, rDur, rScale, rBlend, coverAng;
        bool rEmpty, rRecorded, rDropped, rShown, rSeated;
        ReloadStyle rStyle;
        Vector3 magBasePos, inHandPos; Quaternion magBaseRot, inHandRot;
        Quaternion coverBaseRot;
        Transform chest;

        /// <summary>Sarjor degistirme suruyor mu (UnitCombat atesi keser).</summary>
        public bool Reloading => rT >= 0f;
        /// <summary>Animasyon ilerlemesi 0..1.</summary>
        public float ReloadProgress => rT >= 0f ? Mathf.Clamp01(rT / Mathf.Max(0.01f, rDur)) : 0f;

        WeaponInstance Inst
        {
            get
            {
                if (wi == null && weapon != null) wi = weapon.GetComponentInChildren<WeaponInstance>();
                return wi;
            }
        }

        /// <summary>Degistirmeyi baslatir; 'empty' bos sarjor (dusurulur, surgu/kurma eklenir).</summary>
        public void BeginReload(ReloadStyle style, float duration, bool empty)
        {
            if (weapon == null || Inst == null || wi.magazine == null) { rT = -1f; return; }
            if (Reloading) EndReload();
            rStyle = style; rEmpty = empty;
            rKeys = style == ReloadStyle.BeltBox ? Belt : !empty ? MagTac : wi.charge != Vector3.zero && wi.chargeBack != Vector3.zero ? MagEmptyCharge : MagEmptyBolt;
            rEv = style == ReloadStyle.BeltBox ? BeltEv : MagEv;
            rDur = Mathf.Max(0.5f, duration);
            rScale = rKeys[rKeys.Length - 1].t / rDur;   // taslak saniye / gercek saniye
            rT = 0f;
            rRecorded = rDropped = rShown = rSeated = false;
            magBasePos = wi.magazine.localPosition; magBaseRot = wi.magazine.localRotation;
            if (wi.feedCover != null) coverBaseRot = Quaternion.Inverse(weapon.rotation) * wi.feedCover.rotation;
            if (chest == null && animator != null && animator.isHuman)
                chest = animator.GetBoneTransform(HumanBodyBones.UpperChest) ?? animator.GetBoneTransform(HumanBodyBones.Chest);
        }

        /// <summary>Animasyonu aninda bitirir: sarjor yuvasinda, kapak kapali.</summary>
        public void EndReload()
        {
            if (wi != null && wi.magazine != null)
            {
                SetRenderers(wi.magazine, true);
                wi.magazine.localPosition = magBasePos; wi.magazine.localRotation = magBaseRot;
            }
            if (wi != null && wi.feedCover != null && weapon != null) wi.feedCover.rotation = weapon.rotation * coverBaseRot;
            if (wi != null && wi.motion != null) { wi.motion.Pull(0f); wi.motion.Release(); }
            rT = -1f; coverAng = 0f;
        }

        void Update()
        {
            if (rT < 0f) { rBlend = 0f; return; }
            rT += Time.deltaTime;
            if (rT >= rDur) { EndReload(); return; }
            if (wi == null || wi.motion == null || rKeys == null) return;
            float t = RTime;   // kurma kolu eli izler, birakinca yayla doner; M4'te surgu tutucuya basinca surgu one gider
            if (rKeys == MagEmptyCharge) { wi.motion.Pull(t < 2.12f ? Mathf.InverseLerp(1.98f, 2.12f, t) : 1f - Mathf.InverseLerp(2.14f, 2.19f, t)); if (t > 2.12f) wi.motion.Release(); }
            else if (rKeys == MagEmptyBolt && t > 2.02f) wi.motion.Release();
        }

        /// <summary>Taslak saniye cinsinden simdiki an.</summary>
        float RTime => rT * rScale;

        /// <summary>Silah pozu: gogus onu, namlu hafif yukari-sola, yana yatik (sarjor yuvasi sol ele doner).</summary>
        void ReloadWeaponPose(Vector3 body, Quaternion root, ref Vector3 pos, ref Quaternion rot)
        {
            if (rT < 0f) return;
            float inT = 0.22f, outT = 0.3f;
            rBlend = Mathf.Min(Mathf.SmoothStep(0f, 1f, rT / inT), Mathf.SmoothStep(0f, 1f, (rDur - rT) / outT));
            bool belt = rStyle == ReloadStyle.BeltBox;
            Vector3 off = belt ? new Vector3(0.1f, 0.17f, 0.25f) : new Vector3(0.07f, 0.22f, 0.29f);
            Vector3 eul = belt ? new Vector3(-8f, -14f, -14f) : new Vector3(-16f, -18f, -34f);
            off.y = Mathf.Lerp(off.y, off.y - 0.06f, crouchBlend);
            Vector3 rp = body + root * off;
            Quaternion rr = root * Quaternion.Euler(eul);
            pos = Vector3.Lerp(pos, rp, rBlend);
            rot = Quaternion.Slerp(rot, rr, rBlend);
        }

        /// <summary>Kapak acisi (anahtarlardan) ve kapagin donusu.</summary>
        void UpdateCover()
        {
            if (wi == null || wi.feedCover == null || rEv.coverOpen0 < 0f) return;
            float t = RTime;
            float open = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(rEv.coverOpen0, rEv.coverOpen1, t));
            float close = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(rEv.coverClose0, rEv.coverClose1, t));
            coverAng = CoverAngle * open * (1f - close);
            wi.feedCover.rotation = Quaternion.AngleAxis(-coverAng, weapon.right) * (weapon.rotation * coverBaseRot);
        }

        /// <summary>Anahtar noktanin dunya pozu: tutus noktasi, parmak (F) ve avuc (P) yonleri.</summary>
        void KeyPose(K k, Quaternion root, out Vector3 g, out Vector3 F, out Vector3 P)
        {
            Quaternion wr = weapon.rotation;
            Vector3 W(Vector3 p) => weapon.TransformPoint(p);
            Vector3 magF = new Vector3(0.15f, -0.3f, 1f), magP = Vector3.right;
            Vector3 up = Vector3.up;
            switch (k)
            {
                case K.MagSeat: g = W(wi.magGrip); F = wr * magF; P = wr * magP; return;
                case K.MagPulled:
                    g = W(wi.magGrip + (rStyle == ReloadStyle.BeltBox ? new Vector3(-0.05f, -0.12f, 0f) : new Vector3(0f, -0.11f, -0.02f)));
                    F = wr * magF; P = wr * magP; return;
                case K.MagBelow: g = W(wi.magGrip + new Vector3(-0.01f, -0.075f, -0.01f)); F = wr * magF; P = wr * magP; return;
                case K.MagSlap: g = W(wi.magGrip + new Vector3(0f, 0.012f, 0f)); F = wr * magF; P = wr * magP; return;
                case K.Bolt: g = W(wi.boltCatch + new Vector3(-0.012f, 0f, 0f)); F = wr * new Vector3(0f, 0.25f, 1f); P = wr * Vector3.right; return;
                case K.BoltPress: g = W(wi.boltCatch); F = wr * new Vector3(0f, 0.25f, 1f); P = wr * Vector3.right; return;
                case K.Charge: g = W(wi.charge); F = wr * new Vector3(0.25f, 0.9f, 0.3f); P = wr * Vector3.right; return;
                case K.ChargeBack: g = W(wi.chargeBack); F = wr * new Vector3(0.25f, 0.9f, 0.3f); P = wr * Vector3.right; return;
                case K.ChargeOff: g = W(wi.chargeBack + new Vector3(-0.07f, 0.03f, 0f)); F = wr * new Vector3(0f, 0.6f, 1f); P = wr * Vector3.right; return;
                case K.Latch: case K.CoverFront: case K.CoverPress:
                {
                    Quaternion c = Quaternion.AngleAxis(-coverAng, weapon.right);
                    Vector3 hinge = wi.feedCover.position;
                    Vector3 p = W(k == K.Latch ? wi.coverLatch : wi.coverFront + (k == K.CoverPress ? new Vector3(0f, -0.012f, 0f) : Vector3.zero));
                    g = hinge + c * (p - hinge);
                    F = c * (wr * new Vector3(1f, 0f, 0.25f)); P = c * (wr * Vector3.down); return;
                }
                case K.Tray: case K.TraySweep:
                    g = W(wi.feedTray + (k == K.TraySweep ? new Vector3(0f, 0f, 0.05f) : Vector3.zero));
                    F = wr * new Vector3(1f, 0f, 0.35f); P = wr * Vector3.down; return;
                case K.Pouch: case K.PouchUp:
                {
                    Vector3 fwd = root * Vector3.forward, right = root * Vector3.right;
                    Vector3 c = chest != null ? chest.position : animator.bodyPosition + up * 0.3f;
                    g = c + fwd * 0.2f - right * 0.08f - up * (k == K.PouchUp ? 0.05f : 0.13f);
                    F = -up + fwd * 0.2f; P = -fwd; return;
                }
                case K.Hip: case K.HipUp:
                {
                    Vector3 fwd = root * Vector3.forward, right = root * Vector3.right;
                    g = animator.bodyPosition - right * 0.21f - fwd * 0.03f + up * (k == K.HipUp ? 0.02f : -0.05f);
                    F = -up + fwd * 0.3f; P = right; return;
                }
                default:   // Grip: tasima tutusu
                    g = gripLeft.position; F = wr * leftFingers; P = wr * leftPalm; return;
            }
        }

        /// <summary>Sol el anahtarlar arasinda yumusak gecis; dirsek disari, bas sarjor yuvasina bakar.</summary>
        void ReloadHands(Vector3 body, Quaternion root)
        {
            if (rT < 0f || left.bone == null || wi == null) return;
            UpdateCover();
            float t = RTime;
            int i = 0;
            while (i < rKeys.Length - 2 && t >= rKeys[i + 1].t) i++;
            var a = rKeys[i]; var b = rKeys[i + 1];
            float s = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(a.t, b.t, t));
            KeyPose(a.k, root, out var ga, out var fa, out var pa);
            KeyPose(b.k, root, out var gb, out var fb, out var pb);
            Goal(left, ga, fa, pa, out var wa, out var qa);
            Goal(left, gb, fb, pb, out var wb, out var qb);
            Vector3 wrist = Vector3.Lerp(wa, wb, s);
            Quaternion rot = Quaternion.Slerp(qa, qb, s);
            // kol boyunu asma
            if (hasShoulders)
            {
                Vector3 sh = transform.TransformPoint(shLLocal);
                float reach = armReach * 1.04f;
                if ((wrist - sh).magnitude > reach) wrist = sh + (wrist - sh).normalized * reach;
            }
            animator.SetIKPositionWeight(left.goal, ikWeight);
            animator.SetIKRotationWeight(left.goal, ikWeight);
            animator.SetIKPosition(left.goal, wrist);
            animator.SetIKRotation(left.goal, rot);
            left.lastGoal = rot; left.hasGoal = true;
            Vector3 elbow = body + root * new Vector3(-0.36f, 0.08f, 0.05f);
            animator.SetIKHintPositionWeight(AvatarIKHint.LeftElbow, ikWeight * 0.8f);
            animator.SetIKHintPosition(AvatarIKHint.LeftElbow, Vector3.Lerp(animator.GetIKHintPosition(AvatarIKHint.LeftElbow), elbow, rBlend));
            // bas: sarjor yuvasina / ele
            Vector3 look = Vector3.Lerp(weapon.TransformPoint(wi.magGrip), left.bone.position, 0.4f);
            animator.SetLookAtWeight(Mathf.Max(0.6f * rBlend, aimBlend), 0.25f, 0.9f, 1f, 0.5f);
            animator.SetLookAtPosition(look);
        }

        /// <summary>Kemikler son haldeyken sarjor/kutu: elde, dusen kopya, yuvaya oturma.</summary>
        void ReloadLate()
        {
            if (rT < 0f || wi == null || wi.magazine == null || left.bone == null) return;
            float t = RTime;
            var mag = wi.magazine;
            var bone = left.bone;
            bool dropAlways = rStyle == ReloadStyle.BeltBox;
            if (!rRecorded && t >= rEv.grab)
            {   // el sarjordayken goreli poz kaydi (el tam yetismese de sarjor yerinden ziplamaz)
                inHandPos = bone.InverseTransformPoint(mag.position);
                inHandRot = Quaternion.Inverse(bone.rotation) * mag.rotation;
                rRecorded = true;
            }
            if (!rRecorded) return;
            bool drops = rEmpty || dropAlways;
            Vector3 hp = bone.TransformPoint(inHandPos); Quaternion hr = bone.rotation * inHandRot;
            if (drops && !rDropped && t >= rEv.drop)
            {
                DropCopy(mag);
                SetRenderers(mag, false);
                rDropped = true;
            }
            if (drops && rDropped && !rShown && t >= rEv.show) { SetRenderers(mag, true); rShown = true; }
            if (t >= rEv.seat)
            {
                if (!rSeated) { mag.localPosition = magBasePos; mag.localRotation = magBaseRot; rSeated = true; }
                return;
            }
            // yuvadaki poz (ust nesneye gore kayitli)
            Transform par = mag.parent;
            Vector3 sp = par != null ? par.TransformPoint(magBasePos) : magBasePos;
            Quaternion sr = par != null ? par.rotation * magBaseRot : magBaseRot;
            float toHand = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(rEv.grab, rEv.grab + 0.08f, t));
            float toSeat = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(rEv.seatStart, rEv.seat, t));
            float w = toHand * (1f - toSeat);
            mag.SetPositionAndRotation(Vector3.Lerp(sp, hp, w), Quaternion.Slerp(sr, hr, w));
        }

        void DropCopy(Transform mag)
        {
            var c = Instantiate(mag.gameObject, mag.position, mag.rotation);
            c.name = mag.name + "_Empty";
            c.layer = 2;   // Ignore Raycast: gorus hattini kesmez
            foreach (Transform ch in c.GetComponentsInChildren<Transform>()) ch.gameObject.layer = 2;
            var mf = c.GetComponentInChildren<MeshFilter>();
            var bc = c.AddComponent<BoxCollider>();
            if (mf != null && mf.sharedMesh != null)
            {
                var b = mf.sharedMesh.bounds;
                Matrix4x4 m = c.transform.worldToLocalMatrix * mf.transform.localToWorldMatrix;
                bc.center = m.MultiplyPoint3x4(b.center);
                bc.size = Abs(m.MultiplyVector(b.size));
            }
            var rb = c.AddComponent<Rigidbody>();
            rb.mass = rStyle == ReloadStyle.BeltBox ? 1.2f : 0.3f;
            rb.linearVelocity = (transform.forward * 0.2f - transform.right * 0.25f) + Vector3.down * 0.5f;
            rb.angularVelocity = Random.insideUnitSphere * 3f;
            Destroy(c, 25f);
        }

        static Vector3 Abs(Vector3 v) => new Vector3(Mathf.Max(0.01f, Mathf.Abs(v.x)), Mathf.Max(0.01f, Mathf.Abs(v.y)), Mathf.Max(0.01f, Mathf.Abs(v.z)));

        static void SetRenderers(Transform t, bool on)
        {
            foreach (var r in t.GetComponentsInChildren<Renderer>(true)) r.enabled = on;
        }

        /// <summary>Tutus noktasi + yonlerden IK bilek hedefi ve donusu.</summary>
        void Goal(Hand h, Vector3 grip, Vector3 F, Vector3 P, out Vector3 wrist, out Quaternion rot)
        {
            F = F.normalized;
            P = (P - F * Vector3.Dot(P, F)).normalized;
            wrist = grip - P * palmOut - F * wristBack;
            if (h.calibrated)
                rot = Quaternion.LookRotation(F, P) * Quaternion.Inverse(Quaternion.LookRotation(h.fingersLocal, h.palmLocal)) * h.goalToBone;
            else rot = animator.GetIKRotation(h.goal);
        }
    }
}
