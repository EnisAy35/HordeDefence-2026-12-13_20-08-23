using HordeDefence.Combat;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Zombi: bekler (idle) -> askeri fark eder ya da vurulursa en yakin askere yurur/kosar -> yakin dovus.
    /// Askere ulasamazsa (duvar, kapi) yolun ucunda engeli dover. Olunce yere yigilir, bir sure sonra silinir.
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
        public bool Aggro { get; private set; }

        NavMeshAgent agent;
        Animator animator;
        Health health;
        float repathTimer, thinkTimer, cooldown, flinchTimer, animSpeed;
        bool attacking, struck;
        float attackStart;
        Vector3 lastDest;

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            animator = GetComponentInChildren<Animator>();
            health = GetComponent<Health>();
            health.team = Team.Zombie;
            health.Damaged += OnDamaged;
            health.Died += OnDied;
            agent.speed = moveSpeed;
            thinkTimer = Random.Range(0f, 0.3f);
            if (animator != null) animator.SetFloat("Cycle", Random.value);   // ayni anda ayni pozda durmasinlar
        }

        /// <summary>Hemen saldiriya gecer: en yakin askere (uzakta olsa da) yonelir.</summary>
        public void Alert() { Aggro = true; thinkTimer = 0f; }

        void OnDamaged(float amount, GameObject source, Vector3 point)
        {
            // vurulan zombi saldirana yonelir
            var h = source != null ? source.GetComponentInParent<Health>() : null;
            if (Health.Alive(h) && h.team == Team.Soldier && (!Aggro || !Health.Alive(Target))) Target = h;
            Aggro = true;
            if (animator != null && !attacking && flinchTimer <= 0f && Random.value < flinchChance)
            {
                animator.SetTrigger(HitHash);
                flinchTimer = 2.5f;
            }
        }

        void OnDied(GameObject source)
        {
            attacking = false;
            if (agent.isOnNavMesh) agent.ResetPath();
            agent.enabled = false;
            foreach (var c in GetComponentsInChildren<Collider>()) c.enabled = false;
            if (animator != null)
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
            Destroy(gameObject, corpseTime);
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
            if (health.IsDead || !agent.isOnNavMesh) return;
            float dt = Time.deltaTime;
            cooldown -= dt; flinchTimer -= dt;
            thinkTimer -= dt;
            if (thinkTimer <= 0f) { thinkTimer = 0.25f; Think(); }

            var info = animator != null ? animator.GetCurrentAnimatorStateInfo(0) : default;
            bool inHit = animator != null && info.shortNameHash == HitStateHash;
            if (attacking) UpdateAttack(info);
            else if (Health.Alive(Target)) Chase(inHit);
            else if (agent.hasPath && !Aggro) agent.ResetPath();

            // sendelerken yerinde durur
            agent.isStopped = attacking || inHit;
            if (animator != null)
            {
                float v = agent.isStopped ? 0f : agent.velocity.magnitude;
                animSpeed = Mathf.MoveTowards(animSpeed, v, 6f * dt);
                animator.SetFloat(SpeedHash, animSpeed, 0.12f, dt);
            }
        }

        void Think()
        {
            if (Health.Alive(Target) && Flat(Target.transform.position - transform.position).magnitude < loseRange) return;
            Target = null;
            float best = Aggro ? loseRange : detectRange;
            foreach (var s in Health.Soldiers)
            {
                if (!Health.Alive(s)) continue;
                float d = Flat(s.transform.position - transform.position).magnitude;
                if (d < best) { best = d; Target = s; }
            }
            if (Target != null) Aggro = true;
        }

        void Chase(bool inHit)
        {
            Vector3 tp = Target.transform.position;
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
            if (Health.Alive(Target)) Face(Flat(Target.transform.position - transform.position));
            bool inAttack = info.shortNameHash == AttackStateHash;
            if (inAttack && !struck && info.normalizedTime >= impactTime)
            {
                struck = true;
                if (Health.Alive(Target))
                {
                    Vector3 d = Target.transform.position - transform.position;
                    if (Mathf.Abs(d.y) < 1.2f && Flat(d).magnitude <= attackRange + 0.35f)
                        Target.Damage(damage, gameObject, Target.AimPoint);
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
