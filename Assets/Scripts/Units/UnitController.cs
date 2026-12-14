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
        /// <summary>Anlik yer hizi (m/s).</summary>
        public float Speed => agent != null ? agent.velocity.magnitude : 0f;
        /// <summary>Yandan bakma: -1 tam sola, +1 tam saga egilmis, 0 siperin arkasinda.</summary>
        public float PeekLean { get; private set; }
        /// <summary>Alcak siperde siperin ustunden nisan almak icin dogrulmus.</summary>
        public bool PoppedUp { get; private set; }

        float peekOffset, peekVel, peekTimer; int peekSide;
        float stepDrive;   // yerinde donus / yana kayma sirasinda bacaklara adim attirmak icin sahte hiz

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
            peekSide = 0; peekOffset = 0f; peekVel = 0f; PeekLean = 0f; PoppedUp = false;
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

        void Update()
        {
            if (cover != null && !InCover && agent.isOnNavMesh && !agent.pathPending &&
                agent.remainingDistance <= agent.stoppingDistance + 0.1f)
            {
                InCover = true;
                agent.updateRotation = false;
                agent.ResetPath();   // hedefte kalip geri cekmesin: yandan bakma kaymasi agent.Move ile
                peekSide = 0; peekOffset = 0f; peekVel = 0f; peekTimer = Random.Range(1.2f, 2.5f);
                DestroyGhost();
                // alcak siper / kose: comelip saklanir; yuksek siper: ayakta
                PoppedUp = false;
                if (animator != null) animator.SetBool(CrouchHash, cover.HidesCrouched);
            }
            if (InCover && cover != null)
            {
                // yumusak donus: hizli baslar, sona dogru yavaslar
                var face = Quaternion.LookRotation(cover.Facing, Vector3.up);
                var before = transform.rotation;
                transform.rotation = Quaternion.Slerp(before, face, 1f - Mathf.Exp(-5f * Time.deltaTime));
                float turnRate = Quaternion.Angle(before, transform.rotation) / Mathf.Max(Time.deltaTime, 1e-4f);
                stepDrive = Mathf.Max(stepDrive, Mathf.Min(turnRate * 0.008f, 1.1f));
                UpdatePeek();
            }

            if (animator == null) return;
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
        void UpdatePeek()
        {
            if (cover.height == CoverHeight.Low)
            {
                // alcak siper: comelmis saklan, ara ara dogrulup ustunden nisan al
                PeekLean = 0f;
                peekTimer -= Time.deltaTime;
                if (peekTimer <= 0f)
                {
                    PoppedUp = !PoppedUp;
                    peekTimer = PoppedUp ? Random.Range(3.5f, 7f) : Random.Range(2.5f, 5f);
                    if (animator != null) animator.SetBool(CrouchHash, !PoppedUp);
                }
                return;
            }
            if (!cover.CanPeek) { PeekLean = 0f; return; }
            peekTimer -= Time.deltaTime;
            if (peekTimer <= 0f)
            {
                if (peekSide == 0)
                {
                    bool l = cover.peekLeft > 0f, r = cover.peekRight > 0f;
                    peekSide = l && r ? (Random.value < 0.5f ? -1 : 1) : (r ? 1 : -1);
                    peekTimer = Random.Range(3.5f, 7f);
                }
                else { peekSide = 0; peekTimer = Random.Range(2f, 4.5f); }
            }
            float goal = peekSide > 0 ? cover.peekRight : peekSide < 0 ? -cover.peekLeft : 0f;
            float prev = peekOffset;
            peekOffset = Mathf.SmoothDamp(peekOffset, goal, ref peekVel, 0.6f, 1.1f);
            stepDrive = Mathf.Max(stepDrive, Mathf.Min(Mathf.Abs(peekVel) * 1.8f, 1.1f));
            if (agent.isOnNavMesh) agent.Move(cover.transform.right * (peekOffset - prev));
            float max = Mathf.Max(cover.peekLeft, cover.peekRight, 0.01f);
            PeekLean = Mathf.Clamp(peekOffset / max, -1f, 1f);
        }
    }
}
