# Samsung TechAXis — High-Level Architecture

| Design baseline | Details |
|---|---|
| Version | 2.0 — engineering review |
| Date | 7 December 2026 |
| Architecture | Hybrid distributed, microservice-oriented service domains |
| Deployment scope | Two machines: Linux application server and Traxon intelligence PC |
| Capacity objective | 2,000 concurrent employee sessions |
| Status | Linux feasibility demonstrated; cross-host integration, production cutover and load acceptance pending |

## 1. Executive summary

TechAXis separates the latency-sensitive employee experience from the scheduled intelligence pipeline and enterprise integrations. The Linux application plane serves cached and persisted intelligence, personalized feeds, employee interactions and local workflows. Traxon remains the intelligence execution plane, retaining the existing scheduler, local generation pipeline and approved enterprise API access.

The two planes run on independent hosts. Functional domains have explicit responsibilities, data ownership and integration boundaries. The present implementation packages multiple domains in a shared FastAPI application (a modular monolith); the proposed cross-host contracts are service-oriented and provide a path to independent worker/service deployment where justified. Logical service boundaries in the diagram do not imply independently deployed containers or processes.

## 2. System architecture

![Samsung TechAXis two-plane architecture and capacity envelope](TECHAXIS_ARCHITECTURE.svg)

[Open the standalone architecture diagram](TECHAXIS_ARCHITECTURE.svg)

```mermaid
flowchart LR
    subgraph L["LINUX PC — Application plane"]
        direction TB
        EDGE["Corporate user access / target 2,000 sessions<br/>React UI + FastAPI serving"]
        APP["Content · Search · Personalization · Translation"]
        WORK["Analytics · VOC · Review · Report editing · Export"]
        DB[("Local SQLite + runtime state<br/>Intelligence · Analytics · VOC · Directory")]
        SYNC["Planned integration boundary<br/>Delta poller · Job relay · Durable outbox"]
        EDGE --> APP
        EDGE --> WORK
        APP --> DB
        WORK --> DB
        SYNC --> DB
    end
    subgraph T["TRAXON PC — Intelligence plane"]
        direction TB
        SCHED["Existing scheduler · Source discovery"]
        PIPE["Web Search → Gatekeeper → MiniLM fusion<br/>→ Gatekeeper → Image metadata → Samsung Chat"]
        PUB[("Completed briefings · Production runtime")]
        API["Approved enterprise integration adapters<br/>Samsung Chat · Web Search · Research · Jira"]
        TRAIN["Gatekeeper feedback / model training"]
        SCHED --> PIPE --> PUB
        API -. "Approved job execution" .-> PIPE
        TRAIN --> PIPE
    end
    SYNC -. "Linux-initiated metadata / delta pull" .-> PUB
    PUB -. "Versioned intelligence response" .-> SYNC
    SYNC -. "Authorized jobs / status" .-> API
    SYNC -. "Eligible feedback with acknowledgement" .-> TRAIN
```

Dashed inter-host links are target contracts, not currently implemented services. The live Traxon application remains unchanged during Linux feasibility testing. The corporate-facing ingress and authentication arrangement must be approved before broad access.

## 3. Service domains and ownership

| Service domain | Linux application plane | Traxon intelligence plane |
|---|---|---|
| Frontend delivery and API serving | Primary employee-facing application | Existing reference application retained during transition |
| Intelligence content and search | Local serving copy, local search, article/share identity | Scheduler produces canonical completed editions |
| Personalization and following | Local ranking, preferences, reactions, follows, hidden items | Eligible explicitly authorized training signals only |
| Analytics and VOC | Primary local write ownership after cutover | Historical production data source at initial migration |
| Review, reports and exports | Local workflow, editing, drafts, document generation | AI-dependent report analysis / Ask AI via approved job contract |
| Local inference | Interactive translation and other validated local features | Existing Gatekeeper, fusion, enrichment and generation pipeline |
| Research | Local cached results and browsing | Approved refresh / acquisition execution |
| Jira | User-facing selection, draft preview and job status | Existing authenticated JiraOps execution and issue mapping |
| Scheduler and training | Disabled on Linux application plane | Single scheduler and training owner |
| Synchronization | Poller, durable checkpoints, outbox and local publication | Completed data source and authorized job/feedback receiver |

SQLite remains on local storage; the application uses the existing runtime JSON and files for domains not yet migrated. No shared network-mounted database or concurrent cross-machine SQLite writer is introduced.

## 4. Data flow and integration contracts

### 4.1 Intelligence publication — Linux pull

Traxon runs the existing scheduled pipeline: discovery → Samsung Web Search → initial Gatekeeper → MiniLM fusion → final Gatekeeper → image metadata → Samsung Chat → validated unified briefing. Local fallback behavior remains intact. The observed scheduler cadence is approximately 4–5 hours; completion time varies with the article backlog and external API quotas.

Linux is the initiating party. A proposed lightweight metadata poll every 5 minutes detects completed editions; transfer occurs only when a new or changed edition is available. The preferred contract carries edition ID, schema version, stable article IDs, timestamps, content hashes and versioned deltas. The Linux importer validates the payload and applies it transactionally, then advances its durable checkpoint. Repeated delivery must not duplicate articles or overwrite unrelated local user state. Keep the last known good edition available during failures. Retain the intended 30-day intelligence window, subject to the configured production retention policy.

The existing metadata endpoint is useful for detection, but does not establish a complete authoritative delta interface. Verify a supported export contract; where unavailable, use a separately approved read-only snapshot/publication mechanism. Do not scrape personalized feeds as if they were a complete corpus.

### 4.2 Delegated enterprise operations

For Research refresh, Samsung Chat report analysis and Jira, Linux submits an authenticated, authorized request with a correlation ID to an approved Traxon-side execution boundary. Responses or asynchronous job status return to Linux; the UI displays queued, completed or failed states. Bound timeouts, concurrency, payload sizes and retries. Keep credentials on the approved execution host. Jira publish operations require explicit user approval and idempotency safeguards; do not blindly retry ambiguous writes.

Existing Traxon endpoints and permissions must be verified before enabling these contracts. An authenticated relay or additional integration component requires separate approval if not already supported. Do not modify the running Traxon application during feasibility testing.

### 4.3 Local interactions and feedback

Linux accepts and persists ordinary user actions locally: likes/dislikes, follows, preference changes, analytics, VOC and workflow updates. Only explicitly authorized, eligible training operations enter the proposed durable feedback outbox. Acknowledgements, idempotency keys, bounded retries and audit records prevent duplicate application. Do not treat every like as a model-training vote. Do not relay DEV/test activity to production.

Production intelligence and user-state snapshots will replace temporary DEV test state before cutover. Verify profile identity secrets, stable article IDs, access permissions, and host-scoped browser identity mapping. If both URLs remain active for employee writes, state will diverge unless explicit reconciliation is engineered; do not claim active-active consistency. Linux is the intended primary user-state writer after cutover.

## 5. Back-of-the-envelope sizing — 2,000 concurrent users

### 5.1 Observed Linux infrastructure

| Resource | Capacity basis |
|---|---|
| CPU | Dual Intel Xeon Gold 5420+; 56 physical cores / 112 logical threads |
| RAM | Approximately 251 GiB installed; about 225 GiB available at inspection |
| Storage | Local ext4; approximately 5.2 TiB physical free at inspection, with a 60 GiB user quota |
| Acceleration | CPU-only inference; no dedicated GPU observed |
| Initial runtime | One Uvicorn worker; local SQLite and offline CPU models |

Resource figures are inspection snapshots, not guaranteed reserved capacity. The user quota, not total filesystem free space, is the effective storage planning constraint until changed by the infrastructure owner.

### 5.2 Workload model (assumptions, not measurements)

| Input | Planning assumption |
|---|---:|
| Simultaneously active employee sessions | 2,000 |
| Mean action interval per session | 20 seconds |
| Mean backend requests per action | 2 |
| Burst multiplier | 2.5× |
| Read / write request mix | 90% / 10% |
| Mean CPU service time per ordinary request | 20 ms base case; 60 ms sensitivity case |
| Mean response payload | 50 KiB base case; 100 KiB sensitivity case |

Normal request rate = 2,000 / 20 × 2 = **200 requests/s**.

Burst design rate = 200 × 2.5 = **500 requests/s**.

| Derived load | Normal | Burst |
|---|---:|---:|
| API requests/s | 200 | 500 |
| Reads/s | 180 | 450 |
| Write requests/s | 20 | 50 |
| CPU demand at 20 ms/request | 4 core-equivalents | 10 core-equivalents |
| CPU demand at 60 ms/request | 12 core-equivalents | 30 core-equivalents |
| Response bandwidth at 50 KiB/request | ~82 Mbit/s | ~205 Mbit/s |
| Response bandwidth at 100 KiB/request | ~164 Mbit/s | ~410 Mbit/s |

CPU demand = requests/s × CPU seconds/request. The base burst consumes ~18% of 56 physical cores; the 60 ms sensitivity case consumes ~54%. This is a host-level budget, not a claim that the current single Python process can parallelize across all cores. The model excludes static assets, large file transfers, inference, exports, protocol overhead and other host workloads; measure them separately.

Illustrative memory envelope: reserve 16 GiB for OS/services, budget 32 GiB for application/model working sets, 32 GiB for filesystem and database cache, and 16 GiB for bounded export/inference work: **96 GiB planned**, below 251 GiB installed. These are provisional budgets, not observed process RSS or a commitment to a worker count. Avoid unbounded model replication.

Illustrative write contention check: 50 write requests/s at burst × 5 ms average lock-hold time = 0.25 serialized writer-seconds/s (25% utilization), assuming one transaction per request. Multiple transactions, fsync latency and JSON store rewrites can increase this sharply. Measure actual lock hold time, WAL checkpoints, queue depth and p95 write latency; preserve single-writer semantics and introduce batching only after correctness testing.

Storage example: 30 days × 200 MiB/day net retained intelligence growth = ~5.9 GiB. This is a sizing scenario, not measured growth. Monitor model footprint, retained editions, WAL, exports and backup generations against the 60 GiB quota; set an operational alert at 70% quota usage and preserve backup/restore space. Establish actual daily growth before rollout.

### 5.3 AI and external-service envelope

Samsung Chat and Samsung Web Search currently have a configured pacing limit of approximately 3 requests/minute **per service** (180/hour each before retries and scheduler use). The two-plane design protects the interactive path from this bottleneck, but it does not increase these quotas. User-requested AI generation competes with the existing scheduled workload and needs explicit admission control, priority rules and truthful queue status. Research and Jira capacity depends on their own approved interfaces.

### 5.4 Interpretation

The hardware envelope and read-dominant design make 2,000 concurrent sessions a credible **engineering target**, not a capacity guarantee. Cache effectiveness, Python process concurrency, serialized writes, inference contention, network capacity and the existing quota must be validated. Keep the current single-process configuration until process-local JSON locks, caches and model loading are assessed. Introduce bounded workers, cache tuning and persistence changes only as measurements justify them.

## 6. Availability, security and performance acceptance

| Objective | Proposed acceptance gate |
|---|---|
| Target load | 2,000 independent authenticated sessions; 200 RPS steady, 500 RPS burst under the stated mix |
| Ordinary API latency | p95 ≤ 1 s under steady target load |
| Search / personalization latency | p95 ≤ 2 s under steady target load |
| Valid request reliability | ≥ 99.9% success during the agreed test window |
| Integrity | No lost accepted writes, duplicate publications or cross-user leakage |
| Traxon outage | Local feed, search, personalization, analytics, VOC and review workflows remain available; external jobs explicitly queued or unavailable |
| Recovery | Verify restart, retry, restore and replay without duplication; agree RPO/RTO before go-live |

These are acceptance targets, not measured SLAs. Validate realistic journeys with independent identities, a staged ramp (250 → 500 → 1,000 → 1,500 → 2,000 users), steady-state soak, 500 RPS bursts, scheduler overlap, Traxon outage/recovery and export/inference concurrency. Record latency percentiles, throughput, errors, CPU, memory, disk, database lock metrics, event loss, queue lag and per-service quota use.

Security gates: approved corporate ingress and TLS, signed viewer identity and least-privilege capability checks, service-to-service authentication, allowed network paths, schema validation, no secrets in release artifacts, auditable operations, and consistent backup/restore. Linux must not become an unrestricted proxy. Neither production access nor network exceptions are authorized by this document.

## 7. Delivery status and next steps

| Milestone | Status |
|---|---|
| Linux dependencies, copied application and runtime | Feasibility instance running with temporary DEV data |
| Local core features | Owner-reported passes for feeds, search, personalization, reactions, following, translation, sharing, analytics, VOC, Word and Excel exports |
| Review identity | Code correction committed to Phoenix; owner reported fixed |
| PPT template / offline export | Missing template identified; transfer and retest pending |
| Report AI, Research refresh, Jira | Missing external integration configuration; planned delegation and validation |
| Internal document processing | Untested in feasibility instance |
| Inter-host delta, job relay and feedback outbox | Design only; implementation and approval pending |
| Production migration / identity reconciliation | Pending Traxon availability and verified snapshots |
| 2,000-user capacity | Sizing model only; load test and acceptance pending |

**Architecture review conclusion:** Linux provides the responsive, locally persisted application plane; Traxon retains the existing intelligence generation and enterprise execution plane. The design isolates the interactive workload, preserves a single scheduler owner, and supports a staged path toward 2,000 concurrent employee sessions without requiring independently deployed microservices from day one.

