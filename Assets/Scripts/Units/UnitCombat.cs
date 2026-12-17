using HordeDefence.Combat;
using UnityEngine;

namespace HordeDefence.Units
{
    /// <summary>
    /// Askerin hedef secimi ve atesi.
    ///  - Otomatik: menzildeki, gorulen EN YAKIN zombiye kilitlenir; kilit o zombi olene, menzilden cikana
    ///    ya da oyuncu yeni bir emir verene kadar surer (bu sirada daha yakin zombi gelse de hedef degismez).
    ///  - Zorunlu hedef: oyuncu sag tikla bir zombi secerse yalnizca ona nisan alir (olene ya da yeni emre kadar).
    ///  - Nisan: WeaponHolder silahi/govdeyi hedefe cevirir; durgunken UnitController govdeyi hedefe dondurur.
    ///  - Ates: namlu hedefe donukken seri atis (burst), namlu alevi, iz mermisi, isabet olasiligi mesafeyle duser.
    /// </summary>
    [RequireComponent(typeof(UnitController))]
    public class UnitCombat : MonoBehaviour
    {
        [Header("Silah")]
        public float range = 35f;
        public float damage = 25f;
        [Tooltip("Seri icindeki iki atis arasi (s)")]
        public float shotInterval = 0.11f;
        public Vector2Int burst = new Vector2Int(3, 4);
        public Vector2 burstPause = new Vector2(0.35f, 0.7f);
        [Tooltip("Yakin / azami menzilde isabet olasiligi")]
        public float accuracyNear = 0.85f, accuracyFar = 0.4f;
        public float recoil = 1f;

        [Header("Cephane (silahta WeaponInstance varsa ondan gelir)")]
        public int magazineSize = 30;
        [Tooltip("Yedek sarjor; -1 = sinirsiz")]
        public int spareMagazines = -1;
        public bool chamberRound = true;
        public ReloadStyle reloadStyle = ReloadStyle.Magazine;
        public float reloadTime = 2.1f, emptyReloadExtra = 0.35f;
        [Range(0f, 1f)] public float tacticalReloadAt = 0.5f;

        [Header("Efektler")]
        public Material flashMaterial;
        public Material tracerMaterial;
        public Material bloodMaterial;

        public Health Target { get; private set; }
        /// <summary>Sarjordeki fisek.</summary>
        public int Ammo { get; private set; }
        public int SpareMagazines => spare;
        public bool Reloading => reloadT >= 0f;
        public float ReloadProgress => reloadT >= 0f ? Mathf.Clamp01(reloadT / Mathf.Max(0.01f, reloadDur)) : 0f;
        public string WeaponName => inst != null && inst.data != null ? inst.data.displayName : "";
        WeaponInstance inst;
        float reloadT = -1f, reloadDur, idleTime;
        bool reloadEmpty;
        int spare;
        /// <summary>Oyuncunun sag tikla sectigi hedef mi.</summary>
        public bool Forced { get; private set; }
        /// <summary>Silah su an hedefe nisanli (WeaponHolder okur).</summary>
        public bool Engaged => Health.Alive(Target) && canAim;
        public Vector3 TargetPoint { get; private set; }
        /// <summary>Bir arkadasin atis hattinda: diz cokup ates et (arkadakiler ustunden atar).</summary>
        public bool WantKneel { get; private set; }
        /// <summary>Diz cokmesi tamamlandi: ustunden ates edilebilir.</summary>
        public bool KneelReady => WantKneel && kneelTime > 0.6f;

        static readonly System.Collections.Generic.List<UnitCombat> Active = new System.Collections.Generic.List<UnitCombat>();
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => Active.Clear();
        void OnEnable() { if (!Active.Contains(this)) Active.Add(this); }
        void OnDisable() { Active.Remove(this); WantKneel = false; }
        float kneelHold, kneelTime;
        /// <summary>Catisma hafizasi: son nisandan sonra 3 s (hedef degisimi, olum, sarjor degisimi arasinda duruş bozulmaz).</summary>
        float contact;
        Vector3 threatPos;
        public bool InContact => contact > 0f;
        /// <summary>Son tehdit noktasi (hedef yoksa en son hedefin yeri).</summary>
        public Vector3 ThreatPos => threatPos;

        UnitController unit;
        WeaponHolder holder;
        Health health;
        float scanTimer, shotTimer, noSightTime;
        int shotsLeft;
        bool canAim;
        LineRenderer tracer;
        Transform flash;
        Light flashLight;
        float fxTimer;
        ParticleSystem blood;

        void Awake()
        {
            unit = GetComponent<UnitController>();
            holder = GetComponent<WeaponHolder>();
            health = GetComponent<Health>();
            if (health != null) health.team = Team.Soldier;
            scanTimer = Random.Range(0f, 0.2f);
            BuildFx();
        }

        void Start()
        {
            if (holder != null && holder.weapon != null) inst = holder.weapon.GetComponentInChildren<WeaponInstance>();
            if (inst != null && inst.data != null) { ApplyStats(); inst.StatsChanged += ApplyStats; }
            Ammo = magazineSize;
            spare = spareMagazines;
        }

        /// <summary>Silah verisi + eklerden hesaplanmis degerleri al.</summary>
        void ApplyStats()
        {
            var d = inst.data; inst.Recalc();
            var st = inst.Stats;
            range = st.range; damage = st.damage; shotInterval = st.shotInterval; burst = st.burst; burstPause = st.burstPause;
            accuracyNear = st.accuracyNear; accuracyFar = st.accuracyFar; recoil = st.recoil;
            magazineSize = st.magazineSize; reloadTime = st.reloadTime; emptyReloadExtra = st.emptyReloadExtra;
            spareMagazines = d.spareMagazines; chamberRound = d.chamberRound; reloadStyle = d.reloadStyle; tacticalReloadAt = d.tacticalReloadAt;
        }

        /// <summary>Sarjor degistir: bos (atisla bitti) ya da taktik (hedef yokken yarinin altinda).</summary>
        public void StartReload(bool empty)
        {
            if (Reloading || spare == 0 || (health != null && health.IsDead)) return;
            if (!empty && Ammo >= magazineSize) return;
            reloadEmpty = empty;
            reloadDur = reloadTime + (empty ? emptyReloadExtra : 0f);
            reloadT = 0f;
            shotsLeft = 0;
            if (holder != null) holder.BeginReload(reloadStyle, reloadDur, empty);
        }

        void FinishReload()
        {
            Ammo = magazineSize + (!reloadEmpty && chamberRound ? 1 : 0);
            if (spare > 0) spare--;
            reloadT = -1f;
        }

        /// <summary>Yakinda (10 m) sarjor degistiren arkadas var mi: taktik degistirmeyi sirayla yaparlar.</summary>
        bool MateReloading()
        {
            foreach (var f in Active)
                if (f != this && f.Reloading && (f.transform.position - transform.position).sqrMagnitude < 100f) return true;
            return false;
        }

        /// <summary>Oyuncu bu zombiyi hedef gosterdi.</summary>
        public void ForceTarget(Health h)
        {
            if (!Health.Alive(h)) return;
            Target = h; Forced = true; noSightTime = 0f;
            shotsLeft = 0; shotTimer = Mathf.Max(shotTimer, 0.15f);
        }

        /// <summary>Yeni emir (yuru, siper, dur): kilit birakilir, sonra en yakin hedef yeniden aranir.</summary>
        public void ClearTarget()
        {
            Target = null; Forced = false; shotsLeft = 0;
        }

        /// <summary>Sur ustunde: duvar dibindeki hedefe parapetin ustunden sarkarak ates ediyor (WeaponHolder govdeyi one eger).</summary>
        public bool LeanOver { get; private set; }
        float leanHold;

        /// <summary>Parapetin dis kenarinin ustunden bakis noktasi (gogus parapette, bas ve namlu disarida).</summary>
        Vector3 LeanEye => transform.position + unit.Cover.Facing * 1.05f + Vector3.up * 1.3f;

        /// <summary>Hedef siperin onunde ve dik asagida mi (sur dibi): sarkarak gorulebilir.</summary>
        bool CanLeanAt(Vector3 p)
        {
            if (!unit.InCover || unit.Cover == null || p.y > transform.position.y - 1.5f) return false;
            if (holder != null && holder.LeanBlocked) return false;   // bu siperden sarkilamiyor (mazgal disi)
            Vector3 to = p - transform.position; to.y = 0f;
            return to.sqrMagnitude > 0.01f && Vector3.Dot(unit.Cover.Facing, to.normalized) > 0.25f;
        }

        /// <summary>Gorus: gozden ya da (sur dibindeyse) sarkma noktasindan.</summary>
        bool Sees(Health h, Vector3 eye) =>
            Health.LineOfSight(eye, h.AimPoint, transform, h.transform) ||
            (CanLeanAt(h.AimPoint) && Health.LineOfSight(LeanEye, h.AimPoint, transform, h.transform));

        /// <summary>Kilitli hedef 3 s'dir gorulmuyor (ornek: sur dibinde, yandan bakilamayan acida).</summary>
        public bool TargetUnseen => Health.Alive(Target) && noSightTime >= 3f;

        /// <summary>
        /// Gorulemeyen tehdit: kilitli hedef 3 s'dir gorulmuyorsa o; hedef yoksa menzildeki gorulmeyen en yakin zombi
        /// (3 s boyunca). Siperdeki asker onu gorebilecegi sipere kayar.
        /// </summary>
        public Health HiddenThreat => TargetUnseen ? Target : (Target == null && hiddenTime >= 3f && Health.Alive(hidden) ? hidden : null);
        Health hidden; float hiddenTime;

        /// <summary>Verilen siper noktasina gecsem hedefi (ayakta ya da sur dibine sarkarak) gorur muyum.</summary>
        public bool CouldSeeFrom(CoverPoint c, Health h)
        {
            if (!Health.Alive(h)) return false;
            Vector3 p = c.transform.position, aim = h.AimPoint;
            if (Health.LineOfSight(p + Vector3.up * (c.height == CoverHeight.Low ? 1.45f : 1.55f), aim, transform, h.transform)) return true;
            Vector3 to = aim - p; to.y = 0f;
            if (aim.y > p.y - 1.5f || to.sqrMagnitude < 0.01f || Vector3.Dot(c.Facing, to.normalized) <= 0.25f) return false;
            return Health.LineOfSight(p + c.Facing * 1.05f + Vector3.up * 1.3f, aim, transform, h.transform);
        }

        Vector3 Eye => transform.position + Vector3.up * (unit.InCover && unit.Cover != null && unit.Cover.height == CoverHeight.Low ? 1.45f : 1.55f);

        void Update()
        {
            if (health != null && health.IsDead) return;
            float dt = Time.deltaTime;

            // kilit dusme kosullari: oldu / menzilden cikti (zorunlu hedefte menzil sarti yok, sadece olum)
            if (Target != null && (!Health.Alive(Target) || (!Forced && Dist(Target) > range * 1.05f))) ClearTarget();

            scanTimer -= dt;
            if (scanTimer <= 0f)
            {
                scanTimer = 0.2f;
                bool sees = Target != null && Sees(Target, Eye);
                // sarkma: hedef sur dibinde, gozden gorunmuyor ama parapetin ustunden gorunuyor (1 s tutulur)
                bool lean = Health.Alive(Target) && CanLeanAt(Target.AimPoint) && !Health.LineOfSight(Eye, Target.AimPoint, transform, Target.transform);
                leanHold = lean ? 1f : leanHold - 0.2f;
                LeanOver = leanHold > 0f && Health.Alive(Target) && unit.InCover;
                noSightTime = sees ? 0f : noSightTime + 0.2f;
                // otomatik kilit: uzun sure gorulmeyen hedef (araba arkasinda vb.) gorulen bir zombiye devredilir
                if (Target == null || (!Forced && noSightTime > 4f)) Acquire();
                UpdateKneel();
                // taktik degistirme: hedef yok, sarjor yarinin altinda, kosmuyor, yakindaki arkadas degistirmiyor
                idleTime = Target == null ? idleTime + 0.2f : 0f;
                if (!Reloading && idleTime > 1.2f && Ammo < magazineSize * tacticalReloadAt && !(unit.IsRunning && unit.Speed > 0.5f) && !MateReloading())
                    StartReload(false);
            }
            kneelTime = WantKneel ? kneelTime + dt : 0f;
            if (reloadT >= 0f) { reloadT += dt; if (reloadT >= reloadDur) FinishReload(); }

            bool running = unit.IsRunning && unit.Speed > 0.5f;   // IsRunning varista sifirlanmaz: hizla birlikte bak
            canAim = Target != null && !running && !unit.Exiting && !Reloading;   // yururken de ates eder, kosarken etmez
            if (Target != null) TargetPoint = Vector3.Lerp(TargetPoint == Vector3.zero ? Target.AimPoint : TargetPoint, Target.AimPoint, 1f - Mathf.Exp(-12f * dt));
            // temas: kendi hedefim yoksa ve duruyorsam, catisan yakin arkadasin tehdidine donerim (menzile girince ates);
            // arkadan gelen olursa Acquire en yakin gorulene kilitler
            Transform face = Target != null ? Target.transform : null;
            if (face == null && !running && unit.Speed < 0.3f && !unit.InCover && !unit.Exiting) face = SupportThreat();
            unit.FaceTarget = !running ? face : null;

            Fire(dt);
            UpdateFx(dt);
        }

        /// <summary>
        /// Siper disinda, dururken ve ates ederken: arkadaki bir arkadasin hedef hattinin onunde kaldiysam diz cokerim.
        /// Kisa bir sure tutulur (hat bir an bosalinca kalkip inmesin).
        /// </summary>
        void UpdateKneel()
        {
            // catisma hafizasi: anlik nisan kaybi (hedef oldu, yenisi araniyor, sarjor degisiyor) diz cokmeyi bozmaz
            if (Engaged || (Health.Alive(Target) && Reloading)) { contact = 3f; threatPos = Target.transform.position; }
            else contact -= 0.2f;
            bool moving = unit.Speed > 0.5f || unit.Cover != null;
            bool inLane = false;
            if (InContact && !moving)
            {
                foreach (var f in Active)
                    if (f != this && f.InContact && f.unit.Speed < 0.5f && f.unit.Cover == null && InLane(f, transform.position)) { inLane = true; break; }
                // ates hatti: yakinda ayni yone ates eden arkadaslar varsa en ondeki diz coker, digerleri ustunden atar
                if (!inLane) inLane = FrontOfLine();
            }
            kneelHold = inLane ? 3f : kneelHold - 0.2f;
            WantKneel = !moving && InContact && kneelHold > 0f;   // yurume emri ya da siper: hemen kalkar
        }

        /// <summary>
        /// 2.5 m icinde ayni yone (35 derece) ates eden, siper disinda duran arkadaslarla bir hat olusur:
        /// hedef yonunde en onde olan (esitlikte ada gore) diz coker.
        /// </summary>
        bool FrontOfLine()
        {
            Vector3 dir = threatPos - transform.position; dir.y = 0f;
            if (dir.sqrMagnitude < 0.01f) return false;
            dir.Normalize();
            bool others = false;
            foreach (var f in Active)
            {
                if (f == this || !f.InContact || f.unit.Speed > 0.5f || f.unit.Cover != null) continue;
                Vector3 rel = f.transform.position - transform.position;
                if (Mathf.Abs(rel.y) > 1.5f) continue;
                rel.y = 0f;
                if (rel.magnitude > 2.5f) continue;
                Vector3 fd = f.threatPos - f.transform.position; fd.y = 0f;
                if (Vector3.Angle(dir, fd) > 35f) continue;
                others = true;
                float ahead = Vector3.Dot(rel, dir);   // >0: arkadas benden onde
                if (ahead > 0.15f) return false;
                if (Mathf.Abs(ahead) <= 0.15f && string.CompareOrdinal(f.name, name) < 0) return false;
            }
            return others;
        }

        /// <summary>p noktasi f askerinin atis hattinda mi (yatayda 0.8 m koridor, aradaki mesafede).</summary>
        /// <summary>Atis koridorunun yari genisligi: govde + silah + guvenlik payi.</summary>
        const float LaneHalfWidth = 1.1f;

        static bool InLane(UnitCombat f, Vector3 p)
        {
            if (!f.InContact && !Health.Alive(f.Target)) return false;
            Vector3 from = f.transform.position;
            if (Mathf.Abs(p.y - from.y) > 1.5f) return false;   // farkli katlarda (sur ustu / zemin)
            Vector3 d = (Health.Alive(f.Target) ? f.Target.transform.position : f.threatPos) - from; d.y = 0f;
            float len = d.magnitude;
            if (len < 1f) return false;
            d /= len;
            Vector3 rel = p - from; rel.y = 0f;
            float t = Vector3.Dot(rel, d);
            if (t < 0.4f || t > len - 0.6f) return false;
            return (rel - d * t).magnitude < LaneHalfWidth;
        }

        /// <summary>Atis hattimda ayakta (diz cokmemis) bir arkadas var mi: varsa ates tutulur.</summary>
        bool FriendBlocking()
        {
            foreach (var f in Active)
                if (f != this && !f.KneelReady && InLane(this, f.transform.position)) return true;
            return false;
        }

        /// <summary>12 m icinde catisan (siperde olmayan, duran) en yakin arkadasin hedefi.</summary>
        Transform SupportThreat()
        {
            UnitCombat best = null; float bd = 12f * 12f;
            foreach (var f in Active)
            {
                if (f == this || !f.Engaged || f.unit == null || f.unit.IsDead) continue;
                float d = (f.transform.position - transform.position).sqrMagnitude;
                if (d < bd) { bd = d; best = f; }
            }
            return best != null ? best.Target.transform : null;
        }

        void Acquire()
        {
            Health best = null, unseen = null;
            float bd = range, ud = range;
            Vector3 eye = Eye;
            foreach (var z in Health.Zombies)
            {
                if (!Health.Alive(z)) continue;
                float d = Dist(z);
                if (d >= bd) continue;
                if (d < ud && !Sees(z, eye)) { unseen = z; ud = d; continue; }
                // tim yuruyusunde herkes kendi bolgesini kollar: arka emniyet arkayi birakmaz
                if (unit.TacticalMoving && unit.HasSector)
                {
                    Vector3 to = z.transform.position - transform.position; to.y = 0f;
                    if (Vector3.Angle(transform.forward, to) > 100f) continue;
                }
                if (!Sees(z, eye)) continue;
                best = z; bd = d;
            }
            if (best != null) { Target = best; Forced = false; noSightTime = 0f; TargetPoint = best.AimPoint; }
            // gorulmeyen tehdit hafizasi (Acquire 0.2 s'de bir cagrilir)
            if (best == null && unseen != null) { hiddenTime = unseen == hidden ? hiddenTime + 0.2f : 0f; hidden = unseen; }
            else { hidden = null; hiddenTime = 0f; }
        }

        [Header("Yakin dovus (dipcik)")]
        public float meleeRange = 1.1f, meleeDamage = 30f, meleeCooldown = 1.3f;
        float meleeCd; bool meleeHit;

        /// <summary>Dibe giren zombiye dipcik darbesi: geri iter, saldirisini keser; sonra ates surer.</summary>
        void UpdateMelee(float dt)
        {
            meleeCd -= dt;
            if (holder == null) return;
            float ph = holder.JabPhase;
            if (ph >= 0f)
            {
                if (!meleeHit && ph >= 0.45f)
                {
                    meleeHit = true;
                    if (Health.Alive(Target) && Dist(Target) < meleeRange + 0.5f)
                    {
                        Vector3 dir = Target.transform.position - transform.position; dir.y = 0f;
                        Target.Damage(meleeDamage, gameObject, Target.AimPoint);
                        Target.GetComponent<ZombieAI>()?.Shove(dir);
                        Bleed(Target.AimPoint, dir.normalized);
                    }
                }
                return;
            }
            if (meleeCd > 0f || Reloading || !Health.Alive(Target) || Dist(Target) > meleeRange || unit.Speed > 1.5f || LeanOver) return;
            Vector3 to = Target.transform.position - transform.position; to.y = 0f;
            if (Vector3.Angle(transform.forward, to) > 50f) return;
            holder.Jab(); meleeHit = false; meleeCd = meleeCooldown;
        }

        void Fire(float dt)
        {
            shotTimer -= dt;
            UpdateMelee(dt);
            if (holder != null && holder.Jabbing) return;
            if (!Engaged || holder == null || holder.muzzle == null) { shotsLeft = 0; return; }
            if (Ammo <= 0) { StartReload(true); return; }
            if (shotTimer > 0f) return;
            if (Dist(Target) > range) return;
            // namlu hedefe donuk ve nisan pozu tam degilse ates etmez
            bool aimed = LeanOver ? holder.LeanReady                                   // sarkarken: poz oturunca
                       : Dist(Target) < 2.2f ? holder.CloseAimed(TargetPoint)            // burun buruna: namlu ucu hedefin icinde olabilir
                       : holder.AimedAt(TargetPoint, 4.5f);
            if (!aimed) return;
            if (FriendBlocking()) return;   // dost atesi yok: onumdeki arkadas diz cokene kadar bekle
            Vector3 from = holder.muzzle.position;
            if (!Health.LineOfSight(from, Target.AimPoint, transform, Target.transform) &&
                !(LeanOver && Health.LineOfSight(LeanEye, Target.AimPoint, transform, Target.transform))) return;
            if (shotsLeft <= 0) shotsLeft = Random.Range(burst.x, burst.y + 1);
            Shoot(from);
            shotsLeft--;
            if (--Ammo <= 0) { shotsLeft = 0; StartReload(true); return; }
            shotTimer = shotsLeft > 0 ? shotInterval : Random.Range(burstPause.x, burstPause.y);
        }

        void Shoot(Vector3 from)
        {
            float d = Dist(Target);
            float acc = Mathf.Lerp(accuracyNear, accuracyFar, Mathf.InverseLerp(5f, range, d));
            if (unit.Speed > 0.3f) acc *= 0.7f;     // yururken ates daha az isabetli
            bool hit = Random.value < acc;
            // parcalanabilir zombi: isabet bir govde bolgesine (kafa, kol, bacak, govde) duser
            var gore = Target.GetComponent<ZombieGore>();
            GoreZone zone = GoreZone.Torso;
            Vector3 aim = gore != null
                ? gore.PickHitPoint(out zone) + Random.insideUnitSphere * 0.04f
                : Target.AimPoint + new Vector3(Random.Range(-0.15f, 0.15f), Random.Range(-0.35f, 0.3f), Random.Range(-0.15f, 0.15f));
            Vector3 end;
            if (hit)
            {
                end = aim;
                float dmg = damage * Random.Range(0.85f, 1.15f);
                if (gore != null) { dmg *= gore.Multiplier(zone); gore.PreHit(zone, dmg, end - from); }
                Target.Damage(dmg, gameObject, end);
                Bleed(end, (end - from).normalized);
            }
            else
            {
                // iska: hedefin yanindan gecer, yere ya da engele kadar
                Vector3 dir = (aim + Random.onUnitSphere * Mathf.Lerp(0.6f, 1.4f, Random.value) - from).normalized;
                end = Physics.Raycast(from, dir, out var rh, range * 1.2f, ~0, QueryTriggerInteraction.Ignore) ? rh.point : from + dir * range;
            }
            ShowShot(from, end);
            holder.Kick(recoil);
        }

        float Dist(Health h) { Vector3 v = h.transform.position - transform.position; v.y = 0f; return v.magnitude; }

        // ------------------------------------------------------------ efektler
        void BuildFx()
        {
            if (holder == null || holder.muzzle == null) return;
            var go = new GameObject("Tracer");
            go.transform.SetParent(transform, false);
            tracer = go.AddComponent<LineRenderer>();
            tracer.useWorldSpace = true; tracer.positionCount = 2;
            tracer.widthMultiplier = 0.025f;
            tracer.numCapVertices = 0;
            tracer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            tracer.receiveShadows = false;
            tracer.sharedMaterial = tracerMaterial;
            tracer.colorGradient = Gradient2(new Color(1f, 0.85f, 0.5f, 0f), new Color(1f, 0.9f, 0.6f, 0.9f));
            tracer.enabled = false;

            flash = new GameObject("MuzzleFlash").transform;
            flash.SetParent(holder.muzzle, false);
            for (int i = 0; i < 3; i++)
            {
                var q = GameObject.CreatePrimitive(PrimitiveType.Quad);
                Destroy(q.GetComponent<Collider>());
                q.transform.SetParent(flash, false);
                // ikisi namlu boyunca capraz (yandan gorunur), biri namluya dik (onden gorunur)
                q.transform.localRotation = i == 2 ? Quaternion.identity : Quaternion.Euler(0f, 90f, i * 90f);
                q.transform.localPosition = new Vector3(0, 0, i == 2 ? 0.02f : 0.09f);
                q.transform.localScale = i == 2 ? new Vector3(0.14f, 0.14f, 1f) : new Vector3(0.22f, 0.1f, 1f);
                var r = q.GetComponent<MeshRenderer>();
                r.sharedMaterial = flashMaterial;
                r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            flashLight = flash.gameObject.AddComponent<Light>();
            flashLight.type = LightType.Point; flashLight.range = 4f; flashLight.intensity = 3f;
            flashLight.color = new Color(1f, 0.75f, 0.4f);
            flashLight.shadows = LightShadows.None;
            flash.gameObject.SetActive(false);
        }

        static Gradient Gradient2(Color a, Color b)
        {
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(a, 0f), new GradientColorKey(b, 1f) },
                      new[] { new GradientAlphaKey(a.a, 0f), new GradientAlphaKey(b.a, 1f) });
            return g;
        }

        void ShowShot(Vector3 from, Vector3 to)
        {
            fxTimer = 0.05f;
            if (tracer != null)
            {
                // iz mermisi: namludan hedefe dogru kisa bir parca (tum hat degil)
                Vector3 d = to - from;
                float len = d.magnitude;
                Vector3 a = from + d * Mathf.Clamp01(Random.Range(0.15f, 0.45f));
                Vector3 b = a + d.normalized * Mathf.Min(len * 0.5f, 6f);
                if ((b - from).magnitude > len) b = to;
                tracer.SetPosition(0, a); tracer.SetPosition(1, b);
                tracer.enabled = true;
            }
            if (flash != null)
            {
                flash.gameObject.SetActive(true);
                flash.localRotation = Quaternion.Euler(0f, 0f, Random.Range(0f, 360f));
                float s = Random.Range(0.8f, 1.25f);
                flash.localScale = new Vector3(s, s, s);
            }
        }

        void UpdateFx(float dt)
        {
            if (fxTimer <= 0f) return;
            fxTimer -= dt;
            if (fxTimer > 0f) return;
            if (tracer != null) tracer.enabled = false;
            if (flash != null) flash.gameObject.SetActive(false);
        }

        void Bleed(Vector3 at, Vector3 dir)
        {
            if (bloodMaterial == null) return;
            if (blood == null)
            {
                var go = new GameObject("BloodFx");
                blood = go.AddComponent<ParticleSystem>();
                blood.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
                var main = blood.main;
                main.playOnAwake = false; main.loop = false;
                main.startLifetime = new ParticleSystem.MinMaxCurve(0.25f, 0.5f);
                main.startSpeed = new ParticleSystem.MinMaxCurve(0.8f, 2.6f);
                main.startSize = new ParticleSystem.MinMaxCurve(0.04f, 0.12f);
                main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.35f, 0.02f, 0.02f, 1f), new Color(0.18f, 0.01f, 0.01f, 1f));
                main.gravityModifier = 1.2f;
                main.simulationSpace = ParticleSystemSimulationSpace.World;
                main.maxParticles = 200;
                var em = blood.emission; em.enabled = false;
                var sh = blood.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 28f; sh.radius = 0.02f;
                var r = go.GetComponent<ParticleSystemRenderer>();
                r.sharedMaterial = bloodMaterial;
                r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            blood.transform.SetPositionAndRotation(at, Quaternion.LookRotation(dir));
            blood.Emit(Random.Range(6, 11));
        }

        void OnDestroy()
        {
            if (blood != null) Destroy(blood.gameObject);
            if (inst != null) inst.StatsChanged -= ApplyStats;
        }
    }
}
