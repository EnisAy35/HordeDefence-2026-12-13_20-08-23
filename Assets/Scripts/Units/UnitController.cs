using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace HordeDefence.Units
{
    /// <summary>
    /// Tek bir askerin hareketi: NavMeshAgent yolu bulur, Animator "Speed" ile idle/yuru/kos arasinda karisir.
    /// Animasyonlar yerinde (in-place); konumu ajan surer, kok hareketi kullanilmaz.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent))]
    public class UnitController : MonoBehaviour
    {
        public static readonly List<UnitController> All = new List<UnitController>();
        static readonly int SpeedHash = Animator.StringToHash("Speed");

        [Tooltip("Sinif adi (cift tikla ayni tipi secmek icin)")]
        public string unitType = "Rifleman";
        public float walkSpeed = 1.6f;
        public float runSpeed = 3.6f;
        [Tooltip("Secim halkasi (LineRenderer)")]
        public LineRenderer selectionRing;

        NavMeshAgent agent;
        Animator animator;
        float animSpeed;

        public bool IsSelected { get; private set; }
        public bool IsRunning { get; private set; }

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            animator = GetComponentInChildren<Animator>();
            SetSelected(false);
        }

        void OnEnable() => All.Add(this);
        void OnDisable() => All.Remove(this);

        public void SetSelected(bool on)
        {
            IsSelected = on;
            if (selectionRing != null) selectionRing.enabled = on;
        }

        public void MoveTo(Vector3 destination, bool run)
        {
            if (!agent.isOnNavMesh) return;
            IsRunning = run;
            agent.speed = run ? runSpeed : walkSpeed;
            agent.SetDestination(destination);
        }

        public void Stop()
        {
            if (agent.isOnNavMesh) agent.ResetPath();
        }

        void Update()
        {
            if (animator == null) return;
            float target = agent.velocity.magnitude;
            animSpeed = Mathf.MoveTowards(animSpeed, target, 12f * Time.deltaTime);
            animator.SetFloat(SpeedHash, animSpeed);
        }
    }
}
