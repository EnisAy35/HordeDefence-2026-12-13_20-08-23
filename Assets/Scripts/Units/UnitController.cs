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
        static readonly int SpeedHash = Animator.StringToHash("Speed");
        static readonly int CrouchHash = Animator.StringToHash("Crouch");

        [Tooltip("Sinif adi (cift tikla ayni tipi secmek icin)")]
        public string unitType = "Rifleman";
        public float walkSpeed = 2.0f;
        public float runSpeed = 4.2f;
        [Tooltip("Secim halkasi (LineRenderer)")]
        public LineRenderer selectionRing;
        [Tooltip("Siper hedefinde gosterilen hayalet (gorsel + Animator)")]
        public GameObject ghostPrefab;

        NavMeshAgent agent;
        Animator animator;
        float animSpeed;
        CoverPoint cover;
        GameObject ghost;

        public bool IsSelected { get; private set; }
        public bool IsRunning { get; private set; }
        public CoverPoint Cover => cover;
        public bool InCover { get; private set; }

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            animator = GetComponentInChildren<Animator>();
            SetSelected(false);
        }

        void OnEnable() => All.Add(this);
        void OnDisable() { All.Remove(this); LeaveCover(); }

        public void SetSelected(bool on)
        {
            IsSelected = on;
            if (selectionRing != null) selectionRing.enabled = on;
            if (ghost != null) ghost.SetActive(on);
        }

        /// <summary>Serbest hareket: varsa siperi birakir.</summary>
        public void MoveTo(Vector3 destination, bool run)
        {
            LeaveCover();
            Go(destination, run);
        }

        /// <summary>Siper noktasina git; varinca tehdide don ve siper yuksekligine gore comel.</summary>
        public void TakeCover(CoverPoint point, bool run)
        {
            if (point == null) return;
            LeaveCover();
            cover = point;
            cover.occupant = this;
            Go(point.transform.position, run);
            ShowGhost();
        }

        public void Stop()
        {
            if (agent.isOnNavMesh) agent.ResetPath();
            if (cover != null && !InCover) LeaveCover();
        }

        void Go(Vector3 destination, bool run)
        {
            if (!agent.isOnNavMesh) return;
            IsRunning = run;
            agent.speed = run ? runSpeed : walkSpeed;
            agent.updateRotation = true;
            agent.SetDestination(destination);
        }

        void LeaveCover()
        {
            if (cover != null && cover.occupant == this) cover.occupant = null;
            cover = null;
            InCover = false;
            if (animator != null) animator.SetBool(CrouchHash, false);
            DestroyGhost();
        }

        void ShowGhost()
        {
            DestroyGhost();
            if (ghostPrefab == null || cover == null) return;
            ghost = Instantiate(ghostPrefab, cover.transform.position, Quaternion.LookRotation(cover.Facing, Vector3.up));
            ghost.name = $"{name}_CoverGhost";
            var ga = ghost.GetComponent<Animator>();
            if (ga != null)
            {
                bool low = cover.height == CoverHeight.Low;
                ga.SetBool(CrouchHash, low);
                ga.Play(low ? "Crouch" : "Locomotion", 0, Random.value);
                ga.Update(0f);
            }
            ghost.SetActive(IsSelected);
        }

        void DestroyGhost()
        {
            if (ghost != null) Destroy(ghost);
            ghost = null;
        }

        void Update()
        {
            if (cover != null && !InCover && agent.isOnNavMesh && !agent.pathPending &&
                agent.remainingDistance <= agent.stoppingDistance + 0.1f)
            {
                InCover = true;
                agent.updateRotation = false;
                DestroyGhost();
                if (animator != null) animator.SetBool(CrouchHash, cover.height == CoverHeight.Low);
            }
            if (InCover && cover != null)
            {
                var face = Quaternion.LookRotation(cover.Facing, Vector3.up);
                transform.rotation = Quaternion.RotateTowards(transform.rotation, face, 540f * Time.deltaTime);
            }

            if (animator == null) return;
            float target = agent.velocity.magnitude;
            animSpeed = Mathf.MoveTowards(animSpeed, target, 14f * Time.deltaTime);
            animator.SetFloat(SpeedHash, animSpeed);
        }
    }
}
