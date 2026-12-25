using System.Collections.Generic;
using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Tek bir askerin hareketi ve siper davranisi.
    /// NavMeshAgent yolu bulur, Animator "Speed" ile idle/yuru/kos karisir, "Crouch" ile comelir.
    /// Sipere gonderilen askerin hedefinde, asker secili oldugu ve yerine varmadigi surece
    /// beyaz yari saydam bir "hayalet" siper pozunda durur.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent))]
    public class UnitController : MonoBehaviour
    {
        public static readonly List<UnitController> All = new List<UnitController>();
        // Domain reload kapali (hizli Play): statik liste onceki oturumdan kalmasin
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { All.Clear(); }
        static readonly int SpeedHash = Animator.StringToHash("Speed");
        static readonly int CrouchHash = Animator.StringToHash("Crouch");

        [Tooltip("Sinif adi (cift tikla ayni tipi secmek icin)")]
        public string unitType = "Rifleman";
        public float walkSpeed = 2.0f;
        public float runSpeed = 4.2f;
        [Tooltip("Tim halinde taktik yuruyus hizi (govde gozetleme yonune bakarken)")]
        public float tacticalSpeed = 1.5f;
        [Tooltip("Secim halkasi (LineRenderer)")]
        public LineRenderer selectionRing;
        [Tooltip("Siper hedefinde gosterilen hayalet (gorsel + Animator)")]
        public GameObject ghostPrefab;

        NavMeshAgent agent;
        ObstacleAvoidanceType avoidType; int avoidPrio;
        Animator animator;
        float animSpeed;
        CoverPoint cover;
        GameObject ghost;

        public bool IsSelected { get; private set; }
        public bool IsRunning { get; private set; }
        public CoverPoint Cover => cover;
        public bool InCover { get; private set; }
        float coverStuck;
        /// <summary>Anlik yer hizi (m/s).</summary>
        public float Speed => agent != null ? agent.velocity.magnitude : 0f;
        /// <summary>Yandan bakma: -1 tam sola, +1 tam saga egilmis, 0 siperin arkasinda.</summary>
        public float PeekLean { get; private set; }
        /// <summary>Alcak siperde siperin ustunden nisan almak icin dogrulmus.</summary>
        public bool PoppedUp { get; private set; }

        float peekOffset, peekVel, peekTimer; int peekSide;
        static readonly int WallHash = Animator.StringToHash("WallCover");
        bool hasWall;   // Animator'da duvara yaslanma durumu var mi (Mixamo klibi yerel kopyada)
        float stepDrive;
        static readonly int MirrorHash = Animator.StringToHash("WallMirror");
        static readonly int ExitHash = Animator.StringToHash("CoverExit");
        static readonly int SideHash = Animator.StringToHash("Side"), StrafingHash = Animator.StringToHash("Strafing");
        bool hasStrafe, hasTurn;
        float peekHold;
        /// <summary>Yandan bakarken gidecegi nokta (komsu askerler bu noktaya girmez).</summary>
        public Vector3 PeekTarget { get; private set; }
        /// <summary>Kilitli hedef (UnitCombat yazar): durgunken govde ona doner.</summary>
        public Transform FaceTarget { get; set; }
        public bool IsDead { get; private set; }

        // ---- CQB gozetleme yonu (tim emri): hareket/emir yonune gore derece (0 on, 180 arka, -90 sol)
        bool hasSector, tactical;
        float sector;
        Vector3 orderDir = Vector3.forward;
        static readonly int TacticalHash = Animator.StringToHash("Tactical");
        static readonly int MoveXHash = Animator.StringToHash("MoveX");
        static readonly int MoveZHash = Animator.StringToHash("MoveZ");
        bool hasTactical;
        public bool HasSector => hasSector;
        public float Sector => sector;

        /// <summary>
        /// Tim emri: bu askerin gozetledigi yon (emir yonune gore derece). tacticalMove: yururken govde bu yone bakar,
        /// bacaklar ileri/geri/yana adim atar (taktik hiz). Kosuda sektor yuruyuste uygulanmaz, varista uygulanir.
        /// </summary>
        public void SetSector(float degrees, Vector3 direction, bool tacticalMove)
        {
            direction.y = 0f;
            hasSector = true; sector = degrees; tactical = tacticalMove;
            if (direction.sqrMagnitude > 1e-4f) orderDir = direction.normalized;
            // emir zaten verildiyse (siper emri once gelir) hizi taktik yuruyuse cek
            if (tacticalMove && !IsRunning && agent != null && agent.isOnNavMesh) agent.speed = tacticalSpeed;
        }

        public void ClearSector() { hasSector = false; tactical = false; }

        /// <summary>Kosmuyor ve tim yuruyusunde: gozetleme yonu bacaklardan bagimsiz.</summary>
        public bool TacticalMoving { get; private set; }
        const float BodyGap = 0.75f;   // iki asker govdesi arasi en az mesafe

        /// <summary>Siperin bir yaninda (side -1/+1) diger askerlere carpmadan ne kadar kayilabilir.</summary>
        float Room(int side)
        {
            float want = side > 0 ? cover.PeekRight : cover.PeekLeft;
            if (want <= 0f) return 0f;
            Vector3 o = cover.transform.position, right = cover.transform.right;
            foreach (var u in All)
            {
                if (u == this || !u.isActiveAndEnabled) continue;
                foreach (var p in new[] { u.transform.position, u.InCover ? u.PeekTarget : u.transform.position })
                {
                    Vector3 d = p - o;
                    if (Mathf.Abs(Vector3.Dot(d, cover.Facing)) > 1.2f) continue;   // ayni hizada degil
                    float lat = Vector3.Dot(d, right) * side;
                    if (lat <= 0.05f) continue;                                   // diger tarafta
                    want = Mathf.Min(want, lat - BodyGap);
                }
            }
            return Mathf.Max(0f, want);
        }

        /// <summary>O taraftan siperin kenarini gecip bakacak kadar bos yer var mi.</summary>
        bool Usable(int side)
        {
            float want = side > 0 ? cover.PeekRight : cover.PeekLeft;
            return want > 0f && Room(side) >= Mathf.Max(0.25f, want * 0.7f);
        }

        int PickSide()
        {
            bool l = Usable(-1), rr = Usable(1);
            if (l && rr) return Random.value < 0.5f ? -1 : 1;
            return rr ? 1 : l ? -1 : 0;
        }   // yaslanmadan cikarken once poz acilir, sonra kayma baslar
        static readonly int TurningHash = Animator.StringToHash("Turning"), TurnRateHash = Animator.StringToHash("TurnRate");
        float lastYaw, turnRateS; bool turning;
        bool hasExit, exiting, exitRun; Vector3 exitDest; float exitTime; Quaternion exitFace;
        [Tooltip("Siperden cikis klibinin oynatilan kismi (sn); sonra yola devam")]
        public float exitDuration = 1.15f;
        int nextSide;   // yerinde donus / yana kayma sirasinda bacaklara adim attirmak icin sahte hiz

        void Awake()
        {
            var an0 = GetComponent<Animator>();
            if (an0 != null) foreach (var p in an0.parameters)
            {
                if (p.nameHash == WallHash) hasWall = true;
                if (p.nameHash == ExitHash) hasExit = true;
                if (p.nameHash == StrafingHash) hasStrafe = true;
                if (p.nameHash == TurningHash) hasTurn = true;
                if (p.nameHash == TacticalHash) hasTactical = true;
            }
            agent = GetComponent<NavMeshAgent>();
            agent.autoTraverseOffMeshLink = false;   // merdiven: LadderClimber tirmandirir
            climber = gameObject.AddComponent<LadderClimber>();
            avoidType = agent.obstacleAvoidanceType; avoidPrio = agent.avoidancePriority;
            animator = GetComponentInChildren<Animator>();
            // nisan OnAnimatorIK'da kurulur: kamera disinda IK durursa asker hedefe donemez, ates edemez
            if (animator != null) animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            combat = GetComponent<UnitCombat>();
            var hp = GetComponent<Combat.Health>();
            if (hp != null) hp.Died += OnDied;
            SetSelected(false);
        }

        UnitCombat combat;
        LadderClimber climber;
        bool hasPending, pendingRun; Vector3 pendingDest;

        /// <summary>Asker oldu: olum animasyonu, silah yere duser, secimden ve komutlardan cikar.</summary>
        void OnDied(GameObject source)
        {
            IsDead = true;
            SetSelected(false);
            LeaveCover();
            exiting = false;
            climber.Cancel();   // merdivende vurulduysa yere duser
            if (agent.isOnNavMesh) agent.ResetPath();
            agent.enabled = false;
            foreach (var c in GetComponents<Collider>()) c.enabled = false;
            if (animator != null)
            {
                foreach (var p in animator.parameters) if (p.name == "Dead") animator.SetBool("Dead", true);
                animator.SetFloat(SpeedHash, 0f);
            }
            var wh = GetComponent<WeaponHolder>();
            if (wh != null) wh.Drop();
            // olum klibi one duser: one bos yer yoksa (siper duvari) bedeni bos tarafa cevir
            Vector3 fall = Combat.Health.FreeFallDir(transform, transform.forward);
            StartCoroutine(TurnTo(Quaternion.LookRotation(fall, Vector3.up), 0.3f));
            if (combat != null) combat.enabled = false;
            enabled = false;   // All listesinden cikar
        }

        void OnEnable() { if (!All.Contains(this)) All.Add(this); }
        void OnDisable() { All.Remove(this); LeaveCover(); }

        public void SetSelected(bool on)
        {
            IsSelected = on;
            if (selectionRing != null) selectionRing.enabled = on;
            if (ghost != null) ghost.SetActive(on);
        }

        System.Collections.IEnumerator TurnTo(Quaternion goal, float time)
        {
            var from = transform.rotation;
            for (float t = 0f; t < time; t += Time.deltaTime)
            {
                transform.rotation = Quaternion.Slerp(from, goal, Mathf.SmoothStep(0f, 1f, t / time));
                yield return null;
            }
            transform.rotation = goal;
        }

        /// <summary>
        /// Siper disinda: kilitli hedef ya da tim gozetleme yonu. Yururken (kosmuyorsa) govde o yone doner,
        /// bacaklar harekete gore yonlu adim atar; dururken yerinde doner (donus klibi).
        /// </summary>
        void UpdateWatch()
        {
            bool moving = agent.velocity.magnitude > 0.25f || (agent.hasPath && agent.remainingDistance > 0.35f);
            bool running = IsRunning && moving;
            Vector3 moveDir = agent.desiredVelocity.sqrMagnitude > 0.04f ? agent.desiredVelocity : agent.velocity;
            moveDir.y = 0f;
            if (moveDir.sqrMagnitude < 0.04f) moveDir = orderDir;
            moveDir.Normalize();

            Vector3 watch = Vector3.zero;
            if (FaceTarget != null && !running) { watch = FaceTarget.position - transform.position; watch.y = 0f; }
            else if (hasSector && !running) watch = Quaternion.Euler(0f, sector, 0f) * (moving ? moveDir : orderDir);
            else if (hasSector && !moving) watch = Quaternion.Euler(0f, sector, 0f) * orderDir;
            bool want = watch.sqrMagnitude > 0.01f;

            if (moving)
            {
                // tim yuruyusu ya da hedefe donuk yuruyus: govde gozetleme yonune, bacaklar yonlu
                bool tac = hasTactical && want && !running && (tactical || Vector3.Angle(watch, moveDir) > 25f);
                if (!tac) { StopTactical(); agent.updateRotation = true; return; }
                agent.updateRotation = false;
                var face = Quaternion.LookRotation(watch.normalized, Vector3.up);
                transform.rotation = Quaternion.RotateTowards(transform.rotation, face, 260f * Time.deltaTime);
                Vector3 local = transform.InverseTransformDirection(agent.velocity);
                if (!TacticalMoving) { animator.SetFloat(MoveXHash, local.x); animator.SetFloat(MoveZHash, local.z); }
                TacticalMoving = true;
                animator.SetBool(TacticalHash, true);
                animator.SetFloat(MoveXHash, local.x, 0.12f, Time.deltaTime);
                animator.SetFloat(MoveZHash, local.z, 0.12f, Time.deltaTime);
                return;
            }
            StopTactical();
            if (!want) return;
            // dururken: gozetleme / hedef yonune yerinde don (donus klibi TurnRate ile otomatik oynar)
            agent.updateRotation = false;
            var goal = Quaternion.LookRotation(watch.normalized, Vector3.up);
            float err = Quaternion.Angle(transform.rotation, goal);
            float rate = Mathf.Lerp(40f, 190f, Mathf.InverseLerp(5f, 60f, err));
            transform.rotation = Quaternion.RotateTowards(transform.rotation, goal, rate * Time.deltaTime);
        }

        void StopTactical()
        {
            if (!TacticalMoving) return;
            TacticalMoving = false;
            if (animator != null && hasTactical) animator.SetBool(TacticalHash, false);
        }

        /// <summary>Serbest hareket: varsa siperi birakir.</summary>
        /// <summary>
        /// Yuruyus kacinma onceligi (dusuk = onemli): tim emrinde hedefe en yakin en onemli olur, arkadakiler ona yol verir.
        /// Esit oncelikte iki asker birbirine yol vermeye calisip itisir; farkli oncelikte yalniz arkadaki kacar.
        /// </summary>
        public void SetMovePriority(int priority)
        {
            avoidPrio = Mathf.Clamp(priority, 11, 99);
            if (agent != null && !InCover) agent.avoidancePriority = avoidPrio;
        }

        /// <summary>Duvar dibi dizilmede (stack): duvara yaslanmis, gecide donuk bekliyor.</summary>
        public bool Stacked { get; private set; }
        /// <summary>Dizilmenin ondeki adami: gecide nisanda.</summary>
        public bool StackLead { get; private set; }

        /// <summary>Duvar dibi dizilme yerine git; varinca 'facing' yonune (gecide) don.</summary>
        public void StackAt(Vector3 slot, Vector3 facing, bool lead, bool run)
        {
            if (IsDead) return;
            MoveTo(slot, run);
            SetSector(0f, facing, false);
            Stacked = true; StackLead = lead;
        }

        public void MoveTo(Vector3 destination, bool run)
        {
            if (IsDead) return;
            Stacked = false; StackLead = false;
            if (combat != null) combat.ClearTarget();   // yeni emir: kilit birakilir
            bool fromWall = WallCovered && hasExit;
            LeaveCover();
            if (fromWall || exiting) StartExit(destination, run);
            else Go(destination, run);
        }

        /// <summary>Siper noktasina git; varinca tehdide don ve siper yuksekligine gore comel.</summary>
        public void TakeCover(CoverPoint point, bool run)
        {
            if (point == null || IsDead) return;
            if (combat != null) combat.ClearTarget();
            ClearSector();
            Stacked = false; StackLead = false;
            bool fromWall = WallCovered && hasExit;
            LeaveCover();
            cover = point;
            cover.Measure();   // boyu/sekli simdiki haliyle: durus buna gore secilir
            cover.occupant = this;
            if (fromWall || exiting) StartExit(point.transform.position, run);
            else Go(point.transform.position, run);
            ShowGhost();
        }

        public void Stop()
        {
            if (IsDead) return;
            if (combat != null) combat.ClearTarget();
            ClearSector();
            Stacked = false; StackLead = false;
            if (exiting)
            {
                // siperden cikis animasyonu: bekleyen yuruyus de iptal, ayakta durusa doner
                exiting = false;
                animator.ResetTrigger(ExitHash);
                animator.CrossFadeInFixedTime("Locomotion", 0.25f, 0);
            }
            if (Climbing) { hasPending = true; pendingDest = climber.Exit; pendingRun = false; }
            else if (agent.isOnNavMesh) agent.ResetPath();
            if (cover != null && !InCover) LeaveCover();
        }

        void Go(Vector3 destination, bool run)
        {
            if (Climbing) { hasPending = true; pendingDest = destination; pendingRun = run; IsRunning = run; return; }   // merdiven bitince gider
            if (!agent.isOnNavMesh) return;
            IsRunning = run;
            agent.speed = run ? runSpeed : (tactical && hasSector ? tacticalSpeed : walkSpeed);
            agent.updateRotation = true;
            agent.SetDestination(destination);
        }

        /// <summary>Merdiven bitti: tirmanirken verilen emir varsa simdi uygulanir.</summary>
        internal void ClimbDone()
        {
            agent.updateRotation = true;
            if (hasPending) { hasPending = false; Go(pendingDest, pendingRun); }
        }

        void LeaveCover()
        {
            if (cover != null && cover.occupant == this) cover.occupant = null;
            cover = null;
            InCover = false;
            peekSide = 0; peekOffset = 0f; peekVel = 0f; PeekLean = 0f; PoppedUp = false;
            coverTurn = coverReturn = false; turnedBlend = turnedVel = 0f;
            SetWall(false);
            if (hasStrafe && animator != null) animator.SetBool(StrafingHash, false);
            // siperden cikinca normal kacinma geri gelir
            if (agent != null) { agent.obstacleAvoidanceType = avoidType; agent.avoidancePriority = avoidPrio; }
            if (animator != null) animator.SetBool(CrouchHash, false);
            DestroyGhost();
        }

        void ShowGhost()
        {
            DestroyGhost();
            if (cover == null) return;
            ghost = CoverGhost.Create(ghostPrefab, $"{name}_CoverGhost");
            CoverGhost.Place(ghost, cover, 0.38f);
            if (ghost != null) ghost.SetActive(IsSelected);
        }

        void DestroyGhost()
        {
            if (ghost != null) Destroy(ghost);
            ghost = null;
        }

        /// <summary>
        /// Sirada bekleme: yolumdaki daha oncelikli (ondeki) arkadasa yaklasinca etrafindan dolanmak yerine yavaslarim;
        /// boylece tim icinde savrulma/itisme olmaz. Tamamen durmam: duran birini yavasca kacinarak gecerim.
        /// </summary>
        void UpdateQueue()
        {
            if (agent == null || !agent.isOnNavMesh || InCover || exiting || !agent.hasPath) return;
            if (!QueueFollow) { queueFactor = 1f; return; }
            float baseSpeed = IsRunning ? runSpeed : (tactical && hasSector ? tacticalSpeed : walkSpeed);
            Vector3 dir = agent.desiredVelocity; dir.y = 0f;
            float factor = 1f;
            if (dir.sqrMagnitude > 0.04f && agent.remainingDistance > 0.4f)
            {
                dir.Normalize();
                foreach (var o in All)
                {
                    if (o == this || o.IsDead || o.agent == null || o.agent.avoidancePriority >= agent.avoidancePriority) continue;
                    Vector3 rel = o.transform.position - transform.position; rel.y = 0f;
                    float d = rel.magnitude;
                    if (d > 1.4f || d < 1e-3f || Mathf.Abs(o.transform.position.y - transform.position.y) > 1f) continue;
                    if (Vector3.Angle(dir, rel) > 45f) continue;
                    // ondeki ayni yone gidiyorsa ~0.9 m arayla onun hizinda, yakinsa geri kalir; duruyorsa yavas kacinma
                    float match = Mathf.Min(1f, Mathf.Max(0f, Vector3.Dot(o.agent.velocity, dir)) / Mathf.Max(baseSpeed, 0.1f));
                    float gap = Mathf.Clamp01((d - 0.9f) / 0.45f);
                    float f = d < 0.9f ? match * 0.75f : Mathf.Lerp(match, 1f, gap);
                    factor = Mathf.Min(factor, Mathf.Max(f, 0.25f));
                }
            }
            queueFactor = Mathf.MoveTowards(queueFactor, factor, Time.deltaTime * 3f);
            agent.speed = baseSpeed * queueFactor;
        }
        float queueFactor = 1f;
        /// <summary>Sirada bekleme acik mi (test/karsilastirma icin kapatilabilir).</summary>
        public static bool QueueFollow = true;

        float jamTime; bool ghosting;

        /// <summary>
        /// Dar yolda (sur ustu) duran bir arkadasa takilip ilerleyemeyen asker yerinde yuruyup kalmasin:
        /// 1 s takilirsa kacinmayi kapatip yanindan suzulerek gecer; yol bitince kacinma geri gelir.
        /// </summary>
        void UpdateJam()
        {
            if (agent == null || !agent.isOnNavMesh) return;
            bool moving = agent.hasPath && !agent.pathPending && !InCover && !exiting && agent.remainingDistance > 0.6f;
            if (ghosting && !moving)
            {
                ghosting = false; jamTime = 0f;
                if (!InCover) agent.obstacleAvoidanceType = avoidType;
                return;
            }
            if (!moving || ghosting) { jamTime = 0f; return; }
            jamTime = agent.velocity.magnitude < 0.35f * agent.speed ? jamTime + Time.deltaTime : 0f;
            if (jamTime > 1f) { ghosting = true; agent.obstacleAvoidanceType = ObstacleAvoidanceType.NoObstacleAvoidance; }
        }

        void Update()
        {
            if (!Climbing && !exiting && !InCover && agent.isOnOffMeshLink) climber.TryBegin(agent);
            if (Climbing)
            {
                if (TacticalMoving) StopTactical();
                if (animator == null) return;
                if (hasTurn) animator.SetBool(TurningHash, false);
                animator.SetBool(CrouchHash, false);
                animSpeed = climber.StepSpeed; lastYaw = transform.eulerAngles.y; turnRateS = 0f;
                animator.SetFloat(SpeedHash, animSpeed, 0.1f, Time.deltaTime);
                return;
            }
            UpdateQueue();
            UpdateJam();
            // siper yakininda takildiysa (komsu ya da kenar) bekleyip yerlesir; sonra tam noktaya kayar
            if (cover != null && !InCover && !exiting && agent.isOnNavMesh)
            {
                Vector3 off = cover.transform.position - transform.position; off.y = 0f;
                coverStuck = off.magnitude < 1.0f && agent.velocity.magnitude < 0.15f ? coverStuck + Time.deltaTime : 0f;
            }
            else coverStuck = 0f;
            if (cover != null && !InCover && !exiting && agent.isOnNavMesh && !agent.pathPending &&
                (agent.remainingDistance <= agent.stoppingDistance + 0.1f || coverStuck > 0.6f))
            {
                InCover = true;
                PeekTarget = cover.transform.position;
                agent.updateRotation = false;
                agent.ResetPath();   // hedefte kalip geri cekmesin: yandan bakma kaymasi agent.Move ile
                peekSide = 0; peekOffset = 0f; peekVel = 0f;
                // kisa bir yerlesmeden sonra hemen ileri nisana gecer (cogu zaman nisanda bekler)
                peekTimer = Random.Range(0.3f, 0.7f);
                // siperdeki asker baskalarinin kacinmasiyla itilmez, kendisi de komsusunu itmez
                agent.obstacleAvoidanceType = ObstacleAvoidanceType.NoObstacleAvoidance;
                agent.avoidancePriority = 10;
                nextSide = cover.PeekLeft > 0f && cover.PeekRight > 0f ? (Random.value < 0.5f ? -1 : 1) : (cover.PeekRight > 0f ? 1 : -1);
                if (hasWall) animator.SetBool(MirrorHash, nextSide > 0);
                DestroyGhost();
                // alcak siper / kose: comelip saklanir; yuksek siper: ayakta
                // alcak siper: dogrudan ayakta, siperin ustunden ileri nisanda baslar (ara ara kisa saklanir)
                // kose: comelik; yuksek siper: ayakta
                bool low = cover.IsLow;
                PoppedUp = low;
                if (low) peekTimer = Random.Range(8f, 14f);
                // diz boyu: diz cokup ustunden nisan; daha yuksekse ayakta (CoverPoint olcer)
                if (animator != null) animator.SetBool(CrouchHash, (cover.HidesCrouched && !low) || cover.KneelFire);
            }
            if (exiting)
            {
                exitTime += Time.deltaTime;
                if (exitTime >= exitDuration)
                {
                    exiting = false;
                    Go(exitDest, exitRun);
                }
            }
            if (InCover && cover != null)
            {
                // tam siper noktasina otur (kacinma ya da varis payi yuzunden kalan farki kapatir)
                Vector3 seat = cover.transform.position + cover.transform.right * peekOffset;
                Vector3 seatErr = seat - transform.position; seatErr.y = 0f;
                if (seatErr.sqrMagnitude > 0.0004f && agent.isOnNavMesh)
                    agent.Move(Vector3.ClampMagnitude(seatErr, 1.2f * Time.deltaTime));
                UpdateCoverTurn();
                if (coverTurn)
                {
                    // siperinin onunde degil arkasinda/yaninda tehdit: oldugu yerde ona doner (yer degistirmez)
                    if (turnOpen > 0f) turnOpen -= Time.deltaTime;   // once duvardan ayrilir / ayaga kalkar
                    else TurnInPlace(Quaternion.LookRotation(turnDir, Vector3.up));
                }
                else
                {
                    TurnInPlace(Quaternion.LookRotation(cover.Facing, Vector3.up));
                    if (coverReturn && Vector3.Angle(transform.forward, cover.Facing) < 25f) coverReturn = false;
                    UpdatePeek();
                }
                // yandan bakma egilmesi siper yonune goredir: arkaya donukken sifira iner, donunce geri gelir
                turnedBlend = Mathf.SmoothDamp(turnedBlend, CoverTurned ? 1f : 0f, ref turnedVel, 0.2f);
                PeekLean = cover.IsLow || !cover.CanPeek ? 0f
                    : Mathf.Clamp(peekOffset / Mathf.Max(cover.PeekLeft, cover.PeekRight, 0.01f), -1f, 1f) * (1f - turnedBlend);
            }

            else if (!exiting) UpdateWatch();
            if ((InCover || exiting) && TacticalMoving) StopTactical();
            // siper disinda atis hattinda: one dusen asker diz cokup ates eder, arkadakiler ustunden
            if (cover == null && !exiting && combat != null && animator != null)
            {
                // histerezis: diz cokmusken kucuk itilmeler (kacinma) kaldirmaz, ancak gercekten yururse kalkar
                bool crouched = animator.GetBool(CrouchHash);
                bool kneel = combat.WantKneel && !TacticalMoving && agent.velocity.magnitude < (crouched ? 0.7f : 0.3f);
                if (animator.GetBool(CrouchHash) != kneel) animator.SetBool(CrouchHash, kneel);
            }

            if (animator == null) return;
            if (hasTurn)
            {
                // yerinde donus: durgunken govde donuyorsa Mixamo donus klibi (ayaklar adim atar)
                float yaw = transform.eulerAngles.y;
                float dt = Mathf.Max(Time.deltaTime, 1e-4f);
                float rateNow = Mathf.DeltaAngle(lastYaw, yaw) / dt;
                lastYaw = yaw;
                turnRateS = Mathf.Lerp(turnRateS, rateNow, 1f - Mathf.Exp(-10f * dt));
                bool still = agent.velocity.magnitude < 0.3f && (!agent.hasPath || agent.remainingDistance < 0.3f) && !exiting && !animator.GetBool(StrafingHash) && !WallCovered;
                turning = still && Mathf.Abs(turnRateS) > (turning ? 10f : 25f);
                animator.SetBool(TurningHash, turning);
                float natural = animator.GetBool(CrouchHash) ? 112f : 145f;   // klip dogal hizi x 1.6 (timeScale)
                animator.SetFloat(TurnRateHash, Mathf.Clamp(turnRateS / natural, -1f, 1f), 0.08f, dt);
            }
            // yerde kaymasin: donerken ve yana kayarken yuruyus adimi oynat
            float target = Mathf.Max(agent.velocity.magnitude, stepDrive);
            stepDrive = 0f;
            animSpeed = Mathf.MoveTowards(animSpeed, target, 9f * Time.deltaTime);
            animator.SetFloat(SpeedHash, animSpeed, 0.1f, Time.deltaTime);
        }

        /// <summary>
        /// Yuksek siperde/koside: belli araliklarla yana kayip (sol/sag) egilerek disari bakar, sonra geri cekilir.
        /// Kayma NavMeshAgent.Move ile (NavMesh disina cikmaz); egilme ve nisan WeaponHolder'da.
        /// </summary>
        /// <summary>
        /// Duvara yaslanmis askerin siperden cikisi (Mixamo "Emerge From Cover", kok hareketli).
        /// Klibin hareket yonu hedefe cevrilir; kok hareketi agent.Move ile NavMesh uzerinde uygulanir.
        /// </summary>
        void StartExit(Vector3 dest, bool run)
        {
            exitDest = dest; exitRun = run;
            if (exiting) return;
            exiting = true; exitTime = 0f;
            if (agent.isOnNavMesh) agent.ResetPath();
            agent.updateRotation = false;
            // klipte govde yerel (+-0.37, 0, 0.93) yonune ilerler (aynali ise x ters)
            bool mirror = animator.GetBool(MirrorHash);
            Vector3 clipDir = new Vector3(mirror ? -0.37f : 0.37f, 0f, 0.93f);
            Vector3 want = Vector3.ProjectOnPlane(dest - transform.position, Vector3.up);
            if (want.sqrMagnitude < 0.01f) want = transform.forward;
            exitFace = Quaternion.LookRotation(want.normalized) * Quaternion.Inverse(Quaternion.LookRotation(clipDir));
            animator.SetTrigger(ExitHash);
        }

        void OnAnimatorMove()
        {
            if (animator == null) return;
            if (!exiting) return;   // normalde konumu NavMeshAgent yonetir
            // klibin adim buyuklugunu kullan, yonunu hedefe cevir; gorunen govdeyi de hedefe dondur
            Vector3 want = Vector3.ProjectOnPlane(exitDest - transform.position, Vector3.up);
            if (want.sqrMagnitude < 0.01f) return;
            want.Normalize();
            float step = Vector3.ProjectOnPlane(animator.deltaPosition, Vector3.up).magnitude;
            if (agent.isOnNavMesh) agent.Move(want * step);
            Vector3 bodyF = Vector3.ProjectOnPlane(animator.bodyRotation * Vector3.forward, Vector3.up);
            if (bodyF.sqrMagnitude > 1e-4f)
            {
                float err = Vector3.SignedAngle(bodyF, want, Vector3.up);
                transform.rotation = Quaternion.Euler(0f, err * (1f - Mathf.Exp(-9f * Time.deltaTime)), 0f) * transform.rotation;
            }
        }

        // ---- siperde arkadan / yandan gelen tehdit
        const float FrontArc = 70f, FrontArcBack = 50f;   // silah siper yonunden en cok 75 derece doner (WeaponHolder)
        bool coverTurn, coverReturn;
        float turnHold, turnOpen, turnedBlend, turnedVel;
        Vector3 turnDir = Vector3.forward;

        /// <summary>Siperinde ama govdesi siper yonunde degil: tehdide donmus ya da geri donuyor.</summary>
        public bool CoverTurned => coverTurn || coverReturn;
        /// <summary>Yuksek siperin arkasinda saklaniyor (onunu gormez).</summary>
        public bool Hiding => InCover && cover != null && !cover.IsLow && !CoverTurned && Mathf.Abs(PeekLean) < 0.5f;

        /// <summary>Nokta, siper yonunden nisan alinabilen yayin disinda mi (histerezisli). Siperde degilse hep false.</summary>
        public bool OutOfArc(Vector3 p)
        {
            if (!InCover || cover == null) return false;
            Vector3 to = p - transform.position; to.y = 0f;
            return to.sqrMagnitude > 0.01f && Vector3.Angle(cover.Facing, to) > (coverTurn ? FrontArcBack : FrontArc);
        }

        /// <summary>
        /// Siperdeki asker yayin disindaki tehdide oldugu yerde doner; tehdit bitince kisa sure bekleyip siper yonune doner.
        /// Yerinden ayrilmaz: yana bakma kaymasi oldugu yerde durur, yalniz donus ve durus degisir.
        /// </summary>
        void UpdateCoverTurn()
        {
            float dt = Time.deltaTime;
            bool seen = FaceTarget != null && combat != null && combat.TurnToThreat;
            if (seen && OutOfArc(FaceTarget.position))
            {
                turnDir = FaceTarget.position - transform.position; turnDir.y = 0f;
                turnHold = 1.6f;
                if (!coverTurn) BeginCoverTurn();
            }
            else if (coverTurn && (turnHold -= seen || combat.WantsLean ? dt * 5f : dt) <= 0f) EndCoverTurn();   // onde hedef varsa beklemeden doner
            if (!coverTurn) return;

            // suren yana kayma yumusakca durur
            if (peekVel != 0f)
            {
                peekVel = Mathf.MoveTowards(peekVel, 0f, 10f * dt);
                float prev = peekOffset;
                peekOffset = Mathf.Clamp(peekOffset + peekVel * dt, -cover.PeekLeft, cover.PeekRight);
                if (agent.isOnNavMesh) agent.Move(cover.transform.right * (peekOffset - prev));
            }
            PeekTarget = cover.transform.position + cover.transform.right * peekOffset;
            // diz boyu siperde diz cokuk doner; namlu oradan gormuyorsa ayaga kalkar. Diger hepsi ayakta
            bool kneel = cover.KneelFire && !combat.StandUp;
            if (animator != null && animator.GetBool(CrouchHash) != kneel) animator.SetBool(CrouchHash, kneel);
        }

        void BeginCoverTurn()
        {
            coverTurn = true; coverReturn = false;
            turnOpen = WallCovered ? 0.28f : animator != null && animator.GetBool(CrouchHash) && !cover.KneelFire ? 0.2f : 0f;
            SetWall(false);
            if (cover.IsLow) PoppedUp = true;
            if (hasStrafe && animator != null) animator.SetBool(StrafingHash, false);
            peekHold = 0f;
        }

        void EndCoverTurn()
        {
            coverTurn = false; coverReturn = true;
            if (animator != null) animator.SetBool(CrouchHash, cover.IsLow ? cover.KneelFire : cover.HidesCrouched);
            if (cover.IsLow || peekSide != 0) peekTimer = Mathf.Max(peekTimer, 3f);   // donunce once onunu kollar, hemen saklanmaz
        }

        /// <summary>Yerinde yumusak donus: hizli baslar, sona dogru yavaslar; donus klibi TurnRate ile oynar.</summary>
        void TurnInPlace(Quaternion face)
        {
            var before = transform.rotation;
            if (hasTurn)
            {
                // donus klibinin dogal hizina yakin, sonda yavaslayan donus (ayak kaymasin)
                float err = Quaternion.Angle(before, face);
                float rate = Mathf.Lerp(40f, animator.GetBool(CrouchHash) ? 150f : 190f, Mathf.InverseLerp(5f, 60f, err));
                transform.rotation = Quaternion.RotateTowards(before, face, rate * Time.deltaTime);
            }
            else
            {
                transform.rotation = Quaternion.Slerp(before, face, 1f - Mathf.Exp(-5f * Time.deltaTime));
                float turnRate = Quaternion.Angle(before, transform.rotation) / Mathf.Max(Time.deltaTime, 1e-4f);
                stepDrive = Mathf.Max(stepDrive, Mathf.Min(turnRate * 0.008f, 1.1f));
            }
        }

        void SetWall(bool on)
        {
            if (hasWall && animator != null && animator.GetBool(WallHash) != on) animator.SetBool(WallHash, on);
        }

        /// <summary>Duvara yaslanmis bekliyor (Mixamo siper klibi).</summary>
        /// <summary>Siperden cikis animasyonu oynuyor.</summary>
        /// <summary>Siperden cikis klibi ya da merdiven: ates etmez, nisan almaz.</summary>
        public bool Exiting => exiting || Climbing;
        public bool ExitingCover => exiting;
        public bool Climbing => climber != null && climber.Active;

        public bool WallCovered => hasWall && animator != null && animator.GetBool(WallHash);

        void UpdatePeek()
        {
            // once siper yonune donmeyi bitir, sonra bakma/saklanma zamanlayicisi isler
            if (Vector3.Angle(transform.forward, cover.Facing) > 8f) return;
            if (cover.IsLow)
            {
                // alcak siper: comelmis saklan, ara ara dogrulup ustunden nisan al
                peekTimer -= Time.deltaTime;
                if (!PoppedUp && combat != null && combat.LeanOver) peekTimer = 0f;   // sur dibine sarkarken saklanmaz
                if (PoppedUp && combat != null && combat.LeanOver) peekTimer = Mathf.Max(peekTimer, 1f);
                if (peekTimer <= 0f)
                {
                    PoppedUp = !PoppedUp;
                    // cogunlukla dogrulmus, ileri nisanda; kisa sureli saklanma
                    peekTimer = PoppedUp ? Random.Range(8f, 14f) : Random.Range(1.5f, 3f);
                    // diz boyu torbada saklanma da nisan da diz cokuk (saklanirken namlu asagi)
                    if (animator != null) animator.SetBool(CrouchHash, !PoppedUp || cover.KneelFire);
                }
                return;
            }
            if (!cover.CanPeek)
            {
                // ne ustunden ne yanindan ates edilebiliyor: oyuncunun koydugu yerde bekler (kendiliginden siper degistirmez)
                SetWall(true);
                return;
            }
            peekTimer -= Time.deltaTime;
            if (peekSide != 0 && combat != null && combat.LeanOver) peekTimer = Mathf.Max(peekTimer, 1f);   // sur dibine sarkarken saklanmaz
            if (peekTimer <= 0f)
            {
                if (peekSide == 0)
                {
                    // bos olan tarafa bak; yanda baska asker varsa o tarafi kullanma
                    int free = PickSide();
                    peekSide = nextSide != 0 && Usable(nextSide) ? nextSide : free;
                    if (peekSide == 0) { peekTimer = Random.Range(0.8f, 1.5f); return; }
                    if (WallCovered) peekHold = 0.28f;
                    else if (cover.HidesCrouched) peekHold = 0.22f;   // diz cokmeden once govde kalkar, sonra yana kayar
                    peekTimer = Random.Range(8f, 14f);   // cogunlukla siperin yanindan ileri nisanda
                }
                else { peekSide = 0; peekTimer = Random.Range(1.5f, 3f); }
                // bir sonraki bakis tarafini simdiden sec: yaslanma pozu o tarafa donuk (sag icin aynalanir)
                if (peekSide == 0)
                {
                    bool l = cover.PeekLeft > 0f, r = cover.PeekRight > 0f;
                    nextSide = l && r ? (Random.value < 0.5f ? -1 : 1) : (r ? 1 : -1);
                    int f2 = PickSide(); if (f2 != 0) nextSide = f2;
                    if (hasWall) animator.SetBool(MirrorHash, nextSide > 0);
                }
            }
            // komsuya girmeden: her karede kalan bosluga gore sinirla
            float goal = peekSide != 0 ? peekSide * Mathf.Min(Room(peekSide), peekSide > 0 ? cover.PeekRight : cover.PeekLeft) : 0f;
            PeekTarget = cover.transform.position + cover.transform.right * (peekSide != 0 ? goal : peekOffset);
            if (peekHold > 0f) { peekHold -= Time.deltaTime; goal = 0f; }
            float prev = peekOffset;
            peekOffset = Mathf.SmoothDamp(peekOffset, goal, ref peekVel, 0.36f, 1.9f);   // hizli ama yumusak (hizlanip yavaslar)
            stepDrive = Mathf.Max(stepDrive, Mathf.Min(Mathf.Abs(peekVel) * 1.8f, 1.1f));
            if (agent.isOnNavMesh) agent.Move(cover.transform.right * (peekOffset - prev));
            // yana kayarken yan adim (Mixamo strafe); comelikken (kose) normal adim
            if (hasStrafe)
            {
                // histerezis: baslangic/bitiste durum titremesin
                bool was = animator.GetBool(StrafingHash);
                bool strafing = (peekHold > 0f && !WallCovered) || Mathf.Abs(peekVel) > (was ? 0.05f : 0.15f);   // ayakta: strafe, comelik (kose): comelik yan adim
                animator.SetBool(StrafingHash, strafing);
                // adim hizi kayma hizina esit (klip hizi x timeScale): ayak kaymaz
                float clipV = animator.GetBool(CrouchHash) ? 1.1f : 1.26f;
                animator.SetFloat(SideHash, Mathf.Clamp(peekVel / clipV, -1f, 1f), 0.05f, Time.deltaTime);
                if (strafing) stepDrive = 0f;
            }
            // saklanirken duvara yaslanir; bakmaya karar verince yaslanmayi birakip yana cikar
            // yan adim tamamen bitince yaslan (iki hareket ust uste binmesin); bakmaya karar verince hemen birak
            bool settled = Mathf.Abs(peekOffset) < 0.03f && Mathf.Abs(peekVel) < 0.06f;
            SetWall(peekSide == 0 && settled && !cover.HidesCrouched);   // kosede comelik bekler
        }
    }
}
