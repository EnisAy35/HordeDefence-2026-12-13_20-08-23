using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Zombi: bekler (idle) -> askeri fark eder ya da vurulursa en yakin askere yurur/kosar -> yakin dovus.
    /// Saldirgan (dalga) zombi hedef onceligi:
    ///   1) kapinin disindaysa ve kapi kapaliysa: disaridaki yakin asker, yoksa KAPI (kanat boyunca dagilip dover)
    ///   2) kapi kirildiysa / aciksa / icerideyse: cogu (raider) us yapilarina dagilir, askere ancak yaninda rastlarsa saldirir; kalani en yakin askere
    ///   3) asker yoksa: rastgele bir us yapisi, cevresine yayilarak
    /// Yerdeki zombi celik duvarin ustundeki askerin pesine dusmez (onlar WallCrawler ile gelenlerin isi).
    /// Olunce yere yigilir, bir sure sonra havuza doner (ZombieSpawner; sahneye elle konan zombi silinir).
    /// Animator: Speed (float), Attack/Hit (trigger), Dead (bool), DeathIdx (int).
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent), typeof(Health))]
    public class ZombieAI : MonoBehaviour
    {
        static readonly int SpeedHash = Animator.StringToHash("Speed");
        static readonly int AttackHash = Animator.StringToHash("Attack");
        static readonly int HitHash = Animator.StringToHash("Hit");
        static readonly int DeadHash = Animator.StringToHash("Dead");
        static readonly int DeathIdxHash = Animator.StringToHash("DeathIdx");
        static readonly int AttackStateHash = Animator.StringToHash("Attack");
        static readonly int HitStateHash = Animator.StringToHash("Hit");

        [Header("Hareket")]
        public float moveSpeed = 0.55f;
        [Tooltip("Bu mesafedeki askeri gorusten bagimsiz fark eder (m)")]
        public float detectRange = 18f;
        [Tooltip("Hedefi birakma mesafesi (m)")]
        public float loseRange = 60f;

        [Header("Saldiri")]
        public float damage = 15f;
        public float attackRange = 1.35f;
        [Tooltip("Saldiri klibinde darbenin indigi an (normalize)")]
        [Range(0, 1)] public float impactTime = 0.45f;
        public float attackCooldown = 0.6f;
        [Tooltip("Vurulunca sendeleme olasiligi")]
        [Range(0, 1)] public float flinchChance = 0.3f;
        public float corpseTime = 25f;

        public Health Target { get; private set; }
        /// <summary>Hedef bir us yapisiysa (kapi, bina, kamyon).</summary>
        public Structure TargetStructure { get; private set; }
        float spread, spotTimer, side, nearT; bool raider;
        [Tooltip("Iceri girince askeri degil binalari hedefleyen oran")] [Range(0, 1)] public float raiderShare = 0.7f;
        const float RaiderNotice = 6f;
        Vector3 spot;
        public bool Aggro { get; private set; }
        /// <summary>Hareketi baska bilesen yonetiyor (WallCrawler): dusunme ve kovalama durur.</summary>
        public bool Driven { get; set; }
        /// <summary>Celik duvarin ustune atladi: once oradaki askerler, sonra merdivenden asagi.</summary>
        public bool OnRampart { get; set; }

        NavMeshAgent agent;
        Animator animator;
        Health health;
        ZombieGait gait;
        float repathTimer, thinkTimer, cooldown, flinchTimer, animSpeed;
        bool attacking, struck;
        float attackStart;
        Vector3 lastDest;

        /// <summary>Havuz anahtari (ZombieSpawner doldurur); bossa ceset silinir.</summary>
        public GameObject Prefab { get; set; }
        float prefabSpeed, prefabRadius;
        Collider[] cols;
        // dogustaki kemik pozu: ragdoll konumlari, gore olcekleri bozar; Animator bunlarin hepsini yazmaz
        Transform[] bones; Vector3[] bonePos, boneScale; Quaternion[] boneRot;

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            agent.areaMask &= ~(1 << Ladder.Area);   // zombiler merdivene tirmanamaz
            animator = GetComponentInChildren<Animator>();
            health = GetComponent<Health>();
            gait = GetComponent<ZombieGait>();
            health.team = Team.Zombie;
            health.Damaged += OnDamaged;
            health.Died += OnDied;
            prefabSpeed = moveSpeed; prefabRadius = agent.radius;
            cols = GetComponentsInChildren<Collider>();
            bones = System.Array.FindAll(GetComponentsInChildren<Transform>(), t => t != transform);
            bonePos = System.Array.ConvertAll(bones, t => t.localPosition);
            boneRot = System.Array.ConvertAll(bones, t => t.localRotation);
            boneScale = System.Array.ConvertAll(bones, t => t.localScale);
            Begin();
        }

        /// <summary>Yeni hayat (dogum ya da havuzdan cikis).</summary>
        void Begin()
        {
            agent.speed = moveSpeed = prefabSpeed;
            Target = null; TargetStructure = null; Aggro = Driven = OnRampart = false;
            agent.radius = prefabRadius; agent.avoidancePriority = 50;
            attacking = struck = false;
            repathTimer = cooldown = flinchTimer = animSpeed = spotTimer = shoveT = 0f;
            lastDest = Vector3.zero;
            thinkTimer = Random.Range(0f, 0.3f);
            climbRoutes = null; climbAt = idleT = 0f; patience = Random.Range(0.8f, 2.5f); GateRusher = false; spread = Random.Range(-1f, 1f); side = Random.Range(0f, 360f); nearT = 0f; raider = Random.value < raiderShare;
            if (animator != null) animator.SetFloat("Cycle", Random.value);   // ayni anda ayni pozda durmasinlar
        }

        /// <summary>Ceset suresi doldu: kapanir, her sey dogus haline doner, havuza girer.</summary>
        void Release()
        {
            gameObject.SetActive(false);   // coroutine'ler durur, Animator sifirlanir
            health.Revive();
            if (TryGetComponent<ZombieGore>(out var gore)) gore.ResetBody();
            if (TryGetComponent<ZombieRagdoll>(out var ragdoll)) ragdoll.ResetBody();
            for (int i = 0; i < bones.Length; i++)
            {
                bones[i].SetLocalPositionAndRotation(bonePos[i], boneRot[i]);
                bones[i].localScale = boneScale[i];
            }
            foreach (var c in cols) c.enabled = true;
            agent.enabled = true;
            enabled = true;
            ZombieSpawner.Return(this);
        }

        /// <summary>Havuzdan cikis: yeni dogmus gibi.</summary>
        public void Respawn(Vector3 at, Quaternion rot)
        {
            transform.SetPositionAndRotation(at, rot);
            gameObject.SetActive(true);
            Begin();
            if (gait != null) gait.Begin();
        }

        /// <summary>Hemen saldiriya gecer: en yakin askere (uzakta olsa da) yonelir.</summary>
        public void Alert() { Aggro = true; thinkTimer = 0f; }

        /// <summary>Suru: omuz omuza kosar (dar yaricap), birbirine yol vermez.</summary>
        public void Pack(float radius) { agent.radius = radius; agent.avoidancePriority = Random.Range(30, 70); }

        // ---- celik duvara tirmanma istegi: kapi kapaliyken, duvara yaklasinca
        const int MaxScaling = 24; const float ClimbNear = 16f, SoldierNear = 14f;
        WallRoutes climbRoutes; bool climbPast; float climbAt;

        /// <summary>Bu zombi celik duvara tirmanir. past: kapi onundeki askerleri es gecer; degilse once onlara saldirir, onlar olunce tirmanir.</summary>
        public void WillClimb(WallRoutes routes, bool past) { climbRoutes = routes; climbPast = past; climbAt = 0f; }

        // ---- duvarin ustunde bosta kalan: butun askerlerin basi doluysa ya da yerinde sayiyorsa usse atlar
        float idleT, patience;
        bool LeaveRampart(Vector3 me)
        {
            if (!OnRampart || attacking || me.y < 1.5f) { idleT = 0f; return false; }
            bool full = true;
            foreach (var s in Health.Soldiers)
            {
                if (!Health.Alive(s)) continue;
                var p = s.transform.position; if (p.y < 1.4f || p.y - me.y > 1.4f || Mathf.Abs(p.z) > 3f) continue;   // yerdeki ya da kuledeki
                if (Mathf.Abs(p.y - me.y) < 1.2f && Flat(p - me).magnitude < attackRange + 0.4f) { idleT = 0f; return false; }   // dibinde: savasir
                if (Around(s) < MaxAround) full = false;
            }
            idleT = full || agent.velocity.sqrMagnitude < 0.1f ? idleT + 0.25f : 0f;
            if (idleT < patience) return false;
            idleT = patience - 0.75f;   // atlayacak yer yoksa biraz sonra yeniden
            if (!WallCrawler.DropIn(this)) return false;
            SetTarget(null); idleT = 0f; return true;
        }

        /// <summary>Kapi onundeki askerlere bakmadan dogruca kapiya yuklenir (yolunu kesen, dibindeki askere saldirir).</summary>
        public bool GateRusher { get; set; }
        const float InTheWay = 1.3f;

        bool TryClimb(Structure gate, Vector3 me)
        {
            if (climbRoutes == null || OnRampart || attacking || gate == null || !gate.IsOutside(me) || me.y > 1f || me.z < -ClimbNear || Time.time < climbAt) return false;
            climbAt = Time.time + Random.Range(0.5f, 2f);
            if (WallCrawler.Scaling >= MaxScaling) return false;
            if (!climbPast)
                foreach (var s in Health.Soldiers)
                    if (Health.Alive(s) && !TooHigh(s) && SameSide(gate, me, s.transform.position) && Flat(s.transform.position - me).magnitude < SoldierNear) return false;
            float x = me.x + Random.Range(-4f, 4f); x = (x < 0f ? -1f : 1f) * Mathf.Clamp(Mathf.Abs(x), 4.2f, 12.5f);
            if (!WallCrawler.BeginSteel(this, climbRoutes, x, Random.Range(2.7f, 3.3f))) return false;
            SetTarget(null); climbAt = Time.time + 6f;   // yolda vazgecerse biraz sonra yeniden dener
            return true;
        }

        /// <summary>Yurume/kosma hizi (dalga zombileri kosar).</summary>
        public void SetSpeed(float s)
        {
            moveSpeed = s;
            if (agent != null) agent.speed = s;
            if (gait != null) gait.OnSpeedChanged(s);   // kisilik temposu ve hiza uyan kosu
        }

        // ---- askeri paylasma: bir askerin basinda yeterince zombi varsa sonrakiler digerlerine kosar
        const int MaxAround = 5; const float CrowdStep = 4f, CrowdMax = 40f;
        static readonly System.Collections.Generic.Dictionary<Health, int> crowd = new System.Collections.Generic.Dictionary<Health, int>();
        static float crowdAt = -1f;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)] static void ResetStatics() { crowd.Clear(); crowdAt = -1f; }

        /// <summary>Bu hedefin pesindeki baska zombi sayisi (saniyede iki kez bastan sayilir, arada hedef degistikce guncellenir).</summary>
        int Around(Health h)
        {
            if (Time.time - crowdAt > 0.5f || Time.time < crowdAt)
            {
                crowdAt = Time.time; crowd.Clear();
                foreach (var z in Health.Zombies)
                    if (z != null && z.TryGetComponent<ZombieAI>(out var a) && a.Target != null) { crowd.TryGetValue(a.Target, out int n); crowd[a.Target] = n + 1; }
            }
            crowd.TryGetValue(h, out int c); return h == Target ? c - 1 : c;
        }

        /// <summary>Kalabalik askerin uzaklik cezasi (m).</summary>
        float CrowdCost(Health h) => Mathf.Clamp((Around(h) - MaxAround + 1) * CrowdStep, 0f, CrowdMax);

        void SetTarget(Health h)
        {
            if (h == Target) return;
            if (Target != null && crowd.TryGetValue(Target, out int was)) crowd[Target] = was - 1;
            if (h != null) { crowd.TryGetValue(h, out int now); crowd[h] = now + 1; }
            Target = h;
            TargetStructure = h != null ? h.GetComponent<Structure>() : null;
            spotTimer = nearT = 0f;
        }

        /// <summary>Yerdeki zombi icin duvarin / kulenin ustundeki asker hedef degil.</summary>
        bool TooHigh(Health s) => !OnRampart && transform.position.y < 1.4f && s.transform.position.y > 1.4f && s.transform.position.y - transform.position.y > 1.4f;

        /// <summary>Asker bana ulasilabilir tarafta mi: kapi ayaktaysa ve ben disaridaysam yalniz disaridakiler.</summary>
        static bool SameSide(Structure gate, Vector3 me, Vector3 other) =>
            gate == null || gate.IsOutside(me) == gate.IsOutside(other);

        void OnDamaged(float amount, GameObject source, Vector3 point)
        {
            // vurulan zombi saldirana yonelir
            var h = source != null ? source.GetComponentInParent<Health>() : null;
            if (Health.Alive(h) && h.team == Team.Soldier && !TooHigh(h) && (!Aggro || !Health.Alive(Target))) SetTarget(h);
            Aggro = true;
            // dort ayak kosan sendelemez: sendeleme klibi ayakta, ortada dikilip geri egilirdi
            if (animator != null && !Driven && !attacking && flinchTimer <= 0f && (gait == null || gait.Crawling < 0.2f) && Random.value < flinchChance)
            {
                animator.SetTrigger(HitHash);
                flinchTimer = 2.5f;
            }
        }

        float shoveT; Vector3 shoveDir;

        /// <summary>Askerin dipcik darbesi: zombi ~1 m geri sendeler, saldirisi kesilir, kisa sure tekrar saldiramaz.</summary>
        public void Shove(Vector3 dir)
        {
            if (health.IsDead) return;
            dir.y = 0f;
            shoveDir = dir.sqrMagnitude > 1e-4f ? dir.normalized : -transform.forward;
            shoveT = 0.35f;
            attacking = false;
            cooldown = Mathf.Max(cooldown, attackCooldown + 0.6f);
            if (animator != null) { animator.SetTrigger(HitHash); flinchTimer = 1.5f; }
        }

        /// <summary>Patlama yere serdi / ayaga kalkti (ZombieKnockdown).</summary>
        public void KnockDown(bool down)
        {
            Driven = down; attacking = struck = false; shoveT = 0f; animSpeed = 0f; climbAt = Time.time + 1f;
            if (down) { OnRampart = false; SetTarget(null); if (animator != null) { animator.ResetTrigger(AttackHash); animator.ResetTrigger(HitHash); } }
            foreach (var c in cols) if (c != null) c.enabled = !down;
        }

        void OnDied(GameObject source)
        {
            attacking = false;
            if (agent.isOnNavMesh) agent.ResetPath();
            agent.enabled = false;
            foreach (var c in GetComponentsInChildren<Collider>()) c.enabled = false;
            var ragdoll = GetComponent<ZombieRagdoll>();
            if (ragdoll != null && ragdoll.enabled) { }   // ragdoll bedeni fizikle dusurur (olum klibi yok)
            else if (animator != null)
            {
                // DeathBack (0) arkaya, DeathFwd (1) one duser: bos tarafi sec, ikisi de doluysa bedeni cevir
                int idx = Random.Range(0, 2);
                Vector3 want = idx == 1 ? transform.forward : -transform.forward;
                Vector3 free = Health.FreeFallDir(transform, want);
                if (Vector3.Dot(free, want) < 0.5f)
                {
                    if (Vector3.Dot(free, -want) > 0.7f) idx = 1 - idx;   // ters klip bos tarafa duser
                    else StartCoroutine(TurnTo(Quaternion.LookRotation(idx == 1 ? free : -free, Vector3.up), 0.3f));
                }
                animator.SetInteger(DeathIdxHash, idx);
                animator.SetBool(DeadHash, true);
            }
            if (Prefab != null) Invoke(nameof(Release), corpseTime);
            else Destroy(gameObject, corpseTime);
            enabled = false;   // Update durur; TurnTo coroutine MonoBehaviour kapaliyken de surer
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

        void Update()
        {
            if (health.IsDead || Driven || !agent.isOnNavMesh) return;
            float dt = Time.deltaTime;
            cooldown -= dt; flinchTimer -= dt;
            thinkTimer -= dt;
            if (shoveT > 0f)
            {   // dipcikle itildi: geri sendeler (saldiri kesilir)
                shoveT -= dt;
                agent.isStopped = true;
                agent.Move(shoveDir * (Mathf.Lerp(0.6f, 4.2f, shoveT / 0.35f) * dt));
                if (animator != null) { animSpeed = 0f; animator.SetFloat(SpeedHash, 0f); }
                return;
            }
            if (thinkTimer <= 0f) { thinkTimer = 0.25f; Think(); if (Driven) return; }

            var info = animator != null ? animator.GetCurrentAnimatorStateInfo(0) : default;
            bool inHit = animator != null && info.shortNameHash == HitStateHash;
            if (attacking) UpdateAttack(info);
            else if (Health.Alive(Target) && TargetStructure != null) ChaseStructure(inHit);
            else if (Health.Alive(Target)) Chase(inHit);
            else if (agent.hasPath && !Aggro) agent.ResetPath();

            // sendelerken yerinde durur
            agent.isStopped = attacking || inHit;
            if (animator != null)
            {
                float v = agent.isStopped ? 0f : agent.velocity.magnitude;
                animSpeed = Mathf.MoveTowards(animSpeed, v, 6f * dt);
                animator.SetFloat(SpeedHash, gait != null ? gait.BlendSpeed(animSpeed) : animSpeed, 0.12f, dt);
            }
        }

        void Think()
        {
            if (!OnRampart && transform.position.y > 4f && transform.position.y < 5.5f && Mathf.Abs(transform.position.z) < 2f) OnRampart = true;   // duvarin ustunde yikilip kalkti
            if (OnRampart && !attacking && !WallCrawler.Manned()) { if (transform.position.y > 4f && WallCrawler.DropIn(this)) return; OnRampart = false; }   // duvarda asker kalmadi: usse atla
            var gate = Structure.Barrier;   // acik ya da kirik kapi engel degil
            Vector3 me = transform.position;
            if (TryClimb(gate, me) || LeaveRampart(me)) return;
            if (GateRusher && Aggro && gate != null && gate.IsOutside(me))
            {
                bool blocked = false;
                foreach (var s in Health.Soldiers) if (Health.Alive(s) && !TooHigh(s) && Flat(s.transform.position - me).magnitude < InTheWay) { blocked = true; break; }
                if (!blocked) { if (!attacking) SetTarget(gate.Health); return; }
            }
            // mevcut asker hedefi gecerliyse birakma (kilit)
            if (Health.Alive(Target) && TargetStructure == null && !TooHigh(Target) && Flat(Target.transform.position - me).magnitude < loseRange
                && SameSide(gate, me, Target.transform.position)
                && (Around(Target) < MaxAround || Flat(Target.transform.position - me).magnitude < attackRange + 0.4f)) return;   // basi kalabaliksa ve sirada bekliyorsam baskasina bakarim
            // 1) ulasilabilir en yakin asker
            Health soldier = null;
            bool toBase = raider && Aggro && !OnRampart && gate == null;   // iceri giren akinci: askere yalniz yanindaysa bakar
            float best = toBase ? RaiderNotice : Aggro ? loseRange : detectRange;
            foreach (var s in Health.Soldiers)
            {
                if (!Health.Alive(s) || TooHigh(s) || !SameSide(gate, me, s.transform.position)) continue;
                float dy = s.transform.position.y - me.y, d = Flat(s.transform.position - me).magnitude;
                if (OnRampart) { if (dy > 1.4f || s.transform.position.y < 1.4f) continue; if (dy < -1.4f) d += 15f; }   // kuleye cikamaz; once ust kat, sonra orta kat
                d += CrowdCost(s);
                if (d < best) { best = d; soldier = s; }
            }
            if (soldier != null) { SetTarget(soldier); Aggro = true; return; }
            if (!Aggro) { SetTarget(null); return; }
            // 2) disaridayken kapi
            if (gate != null && gate.IsOutside(me)) { SetTarget(gate.Health); return; }
            // 3) us yapilari: her zombi birini secer ve yikilana kadar ona saldirir
            if (TargetStructure != null && TargetStructure.Alive && TargetStructure.kind != StructureKind.Gate) return;
            Structure near = null; float bd = -1f;
            foreach (var st in Structure.All)
            {
                if (!st.Alive || st.kind == StructureKind.Gate) continue;
                float d = Random.value * (st.kind == StructureKind.HQ ? 0.7f : 1f);   // kamyon oyunu bitirir: biraz daha az
                if (d > bd) { bd = d; near = st; }
            }
            SetTarget(near != null ? near.Health : null);
        }

        /// <summary>Hedefe yatay mesafe (yapida yuzeye).</summary>
        float DistTo(Health h) => TargetStructure != null && h == Target ? TargetStructure.Distance(transform.position)
                                                                         : Flat(h.Surface(transform.position) - transform.position).magnitude;

        void ChaseStructure(bool inHit)
        {
            var st = TargetStructure;
            Vector3 me = transform.position;
            bool gateHit = st.kind == StructureKind.Gate;
            float gap = st.Distance(me);
            nearT = gap <= attackRange ? nearT + Time.deltaTime : 0f;
            // yapinin cevresinde kendi yerine kadar gider; kalabalik birakmazsa bir sure sonra oldugu yerden vurur
            if (gap <= attackRange && (gateHit || attacking || nearT > 3f || Flat(spot - me).magnitude < 1.2f))
            {
                if (!gateHit && agent.hasPath) agent.ResetPath();
                Face(Flat(st.ClosestPoint(me) - me));
                if (cooldown <= 0f && !inHit) StartAttack();
                return;
            }
            spotTimer -= Time.deltaTime;
            if (spotTimer <= 0f)
            {
                spotTimer = 2f;
                spot = gateHit ? st.AttackSpot(me, spread) : AroundSpot(st, me);
                agent.SetDestination(spot);
            }
            // kalabalikta noktaya ulasamadi ama yapinin dibinde: yine de vur
            if (!agent.pathPending && agent.remainingDistance <= agent.stoppingDistance + 0.3f && st.Distance(me) <= attackRange + 0.6f)
            {
                Face(Flat(st.ClosestPoint(me) - me));
                if (cooldown <= 0f && !inHit) StartAttack();
            }
        }

        static NavMeshPath probe;

        /// <summary>
        /// Yapinin cevresinde bu zombinin saldiracagi yer. Arkasi kapali yapida (kontrol merkezi) her yon yurunebilir degildir:
        /// yolu acik bir yon bulunana kadar baska yon denenir, bulunamazsa geldigi yondeki yuz.
        /// </summary>
        Vector3 AroundSpot(Structure st, Vector3 me)
        {
            probe ??= new NavMeshPath();
            Vector3 mid = st.transform.position; mid.y = me.y;
            for (int i = 0; i < 5; i++)
            {
                Vector3 p = st.AttackSpot(mid + Quaternion.Euler(0f, side, 0f) * Vector3.forward * 25f, spread);
                if (NavMesh.SamplePosition(p, out var h, 0.4f, agent.areaMask) && st.Distance(h.position) <= attackRange
                    && agent.CalculatePath(h.position, probe) && probe.status == NavMeshPathStatus.PathComplete) return h.position;
                side = Random.Range(0f, 360f);
            }
            return st.AttackSpot(new Vector3(mid.x + spread * 6f, me.y, me.z), spread);
        }

        void Chase(bool inHit)
        {
            Vector3 tp = Target.Surface(transform.position);
            Vector3 to = Flat(tp - transform.position);
            bool reach = Mathf.Abs(tp.y - transform.position.y) < 1.2f && to.magnitude <= attackRange;
            if (reach)
            {
                Face(to);
                if (cooldown <= 0f && !inHit && Vector3.Angle(transform.forward, to) < 25f) StartAttack();
                return;
            }
            repathTimer -= Time.deltaTime;
            if (repathTimer <= 0f || (tp - lastDest).sqrMagnitude > 1f)
            {
                repathTimer = 0.4f;
                lastDest = tp;
                agent.SetDestination(tp);
            }
            // askere yol yok (duvarin ustunde): yolun sonunda engeli dover
            if (!agent.pathPending && agent.pathStatus == NavMeshPathStatus.PathPartial &&
                agent.remainingDistance <= agent.stoppingDistance + 0.4f)
            {
                Face(to);
                if (cooldown <= 0f && !inHit) StartAttack();
            }
        }

        void StartAttack()
        {
            attacking = true; struck = false;
            attackStart = Time.time;
            animator.SetTrigger(AttackHash);
        }

        void UpdateAttack(AnimatorStateInfo info)
        {
            if (Health.Alive(Target))
                Face(Flat((TargetStructure != null ? TargetStructure.ClosestPoint(transform.position) : Target.Surface(transform.position)) - transform.position));
            bool inAttack = info.shortNameHash == AttackStateHash;
            if (inAttack && !struck && info.normalizedTime >= impactTime)
            {
                struck = true;
                if (Health.Alive(Target))
                {
                    if (TargetStructure != null)
                    {
                        if (DistTo(Target) <= attackRange + 0.95f)
                            Target.Damage(damage, gameObject, TargetStructure.ClosestPoint(transform.position));
                    }
                    else
                    {
                        Vector3 d = Target.Surface(transform.position) - transform.position;
                        if (Mathf.Abs(d.y) < 1.2f && Flat(d).magnitude <= attackRange + 0.35f)
                            Target.Damage(damage, gameObject, Target.AimPoint);
                    }
                }
            }
            // klip bitti (ya da hic girmedi): normale don
            bool done = (inAttack && info.normalizedTime >= 0.95f) || (!inAttack && Time.time - attackStart > 0.6f && !animator.IsInTransition(0));
            if (done) { attacking = false; cooldown = attackCooldown * Random.Range(0.8f, 1.3f); }
        }

        void Face(Vector3 dir)
        {
            if (dir.sqrMagnitude < 1e-4f) return;
            var want = Quaternion.LookRotation(dir.normalized, Vector3.up);
            transform.rotation = Quaternion.RotateTowards(transform.rotation, want, 240f * Time.deltaTime);
        }

        static Vector3 Flat(Vector3 v) { v.y = 0f; return v; }
    }
}
