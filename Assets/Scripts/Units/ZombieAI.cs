using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Zombi: bekler (idle) -> askeri fark eder ya da vurulursa en yakin askere yurur/kosar -> yakin dovus.
    /// Saldirgan (dalga) zombi hedef onceligi:
    ///   1) kapinin disindaysa ve kapi kapaliysa: disaridaki yakin asker, yoksa KAPI (kanat boyunca dagilip dover)
    ///   2) kapi kirildiysa / aciksa / icerideyse: en yakin asker
    ///   3) asker yoksa: en yakin us yapisi (kontrol merkezi, ana us kamyonu)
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
        float spread, spotTimer;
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
            spread = Random.Range(-1f, 1f);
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

        /// <summary>Yurume/kosma hizi (dalga zombileri kosar).</summary>
        public void SetSpeed(float s)
        {
            moveSpeed = s;
            if (agent != null) agent.speed = s;
            if (gait != null) gait.OnSpeedChanged(s);   // kisilik temposu ve hiza uyan kosu
        }

        void SetTarget(Health h)
        {
            if (h == Target) return;
            Target = h;
            TargetStructure = h != null ? h.GetComponent<Structure>() : null;
            spotTimer = 0f;
        }

        /// <summary>Asker bana ulasilabilir tarafta mi: kapi ayaktaysa ve ben disaridaysam yalniz disaridakiler.</summary>
        static bool SameSide(Structure gate, Vector3 me, Vector3 other) =>
            gate == null || gate.IsOutside(me) == gate.IsOutside(other);

        void OnDamaged(float amount, GameObject source, Vector3 point)
        {
            // vurulan zombi saldirana yonelir
            var h = source != null ? source.GetComponentInParent<Health>() : null;
            if (Health.Alive(h) && h.team == Team.Soldier && (!Aggro || !Health.Alive(Target))) SetTarget(h);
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
            if (OnRampart && !attacking && !WallCrawler.Manned()) { if (transform.position.y > 4f && WallCrawler.DropIn(this)) return; OnRampart = false; }   // duvarda asker kalmadi: usse atla
            var gate = Structure.Barrier;   // acik ya da kirik kapi engel degil
            Vector3 me = transform.position;
            // mevcut asker hedefi gecerliyse birakma (kilit)
            if (Health.Alive(Target) && TargetStructure == null && Flat(Target.transform.position - me).magnitude < loseRange
                && SameSide(gate, me, Target.transform.position)) return;
            // 1) ulasilabilir en yakin asker
            Health soldier = null;
            float best = Aggro ? loseRange : detectRange;
            foreach (var s in Health.Soldiers)
            {
                if (!Health.Alive(s) || !SameSide(gate, me, s.transform.position)) continue;
                float dy = s.transform.position.y - me.y, d = Flat(s.transform.position - me).magnitude;
                if (OnRampart) { if (dy > 1.4f) continue; if (dy < -1.4f) d += 15f; }   // kuleye cikamaz; duvarin ustundeki once
                if (d < best) { best = d; soldier = s; }
            }
            if (soldier != null) { SetTarget(soldier); Aggro = true; return; }
            if (!Aggro) { SetTarget(null); return; }
            // 2) disaridayken kapi
            if (gate != null && gate.IsOutside(me)) { SetTarget(gate.Health); return; }
            // 3) en yakin us yapisi
            Structure near = null; float bd = float.MaxValue;
            foreach (var st in Structure.All)
            {
                if (!st.Alive || st.kind == StructureKind.Gate) continue;
                float d = st.Distance(me);
                if (d < bd) { bd = d; near = st; }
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
            if (st.Distance(me) <= attackRange)
            {
                Face(Flat(st.ClosestPoint(me) - me));
                if (cooldown <= 0f && !inHit) StartAttack();
                return;
            }
            spotTimer -= Time.deltaTime;
            if (spotTimer <= 0f)
            {
                spotTimer = 2f;
                spot = st.AttackSpot(me, spread);
                agent.SetDestination(spot);
            }
            // kalabalikta noktaya ulasamadi ama yapinin dibinde: yine de vur
            if (!agent.pathPending && agent.remainingDistance <= agent.stoppingDistance + 0.3f && st.Distance(me) <= attackRange + 0.6f)
            {
                Face(Flat(st.ClosestPoint(me) - me));
                if (cooldown <= 0f && !inHit) StartAttack();
            }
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
