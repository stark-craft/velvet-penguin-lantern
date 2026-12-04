# Samsung TechAXis — High-Level Design

| Document | Details |
|---|---|
| Version | 1.0 — architecture review draft |
| Date | 4 December 2026 |
| Application | Samsung TechAXis (Sampark / Sense intelligence platform) |
| Code baseline | Phoenix branch, `45cc9ce` |
| Status | Proposed hybrid target; not yet deployed or capacity-certified |
| Design load | 600–800 concurrent employees; validate 1,000 as a stretch target |

## 1. Purpose and scope

TechAXis is an internal technology intelligence platform that discovers and consolidates news, generates Samsung-oriented strategic insights, and delivers personalized intelligence to employees. It includes For You, All News, Samsung News, Research, archive search, reports, contributions, notifications, access management, Analytics and VOC feedback.

This HLD describes the existing application, the immediate Windows upgrade, and the proposed Linux-first hybrid architecture. It is intended for infrastructure, security and application architecture review. It does not authorize a deployment, firewall change or transfer of credentials.

## 2. Architecture decision

**Proposed design: Linux owns application serving, persistent business data and eligible compute workloads; the Traxon Windows host owns scheduler orchestration and corporate API execution.**

The design combines Linux-primary serving with Windows-based intelligence orchestration. The known corporate access constraint is that Samsung Web Search and Samsung Chat are available through the Windows environment, not the Linux environment (owner-reported; confirm with infrastructure/security owners). Neither direct Linux access to those services nor an unapproved proxy to circumvent corporate controls is assumed.

Initially the scheduler may retain all its processing on Windows and publish completed briefings to Linux. Subsequently, eligible local compute stages can be delegated to Linux after contract, resource and security validation. A single canonical codebase (Phoenix) is maintained throughout.

## 3. Current deployment (as-is)

The Windows development machine builds and validates the application. The Traxon host serves the compiled React/Vite frontend and FastAPI/Uvicorn backend on one origin, runs the scheduler and local AI models, and owns production runtime data. The current deployed baseline precedes the recent SQLite and application enhancements; the actual deployed revision must be confirmed. The Linux experiment from August used separate proxy, personalization and JSON replication services; those are not the current application and are not reused as production components by default.

```mermaid
flowchart LR
    DEV["Windows DEV<br/>Phoenix source + build"] -->|Controlled release| HOST
    EMP["Employee browsers<br/>Corporate LAN"] --> HOST
    subgraph HOST["Traxon Windows host — existing deployment"]
        UI["Compiled React frontend"]
        API["FastAPI / Uvicorn"]
        SCHED["Scheduler + local models"]
        STATE[("Production runtime state<br/>Legacy JSON; SQLite upgrade pending")]
        UI --> API
        API --> STATE
        API --> SCHED
        SCHED --> STATE
    end
    SCHED --> WS["Samsung Web Search"]
    SCHED --> CHAT["Samsung Chat"]
    SCHED --> WEB["Approved news sources"]
```

## 4. Proposed target architecture

```mermaid
flowchart TB
    USERS["Employees / authorized administrators<br/>Corporate network"]
    DEV["Windows development environment<br/>Phoenix source + release artifacts"]
    USERS --> EDGE

    subgraph LINUX["LINUX — PRIMARY APPLICATION AND COMPUTE"]
        direction TB
        EDGE["Approved HTTPS entry point / reverse proxy<br/>Stable application origin"]
        UI["Compiled React / Vite UI<br/>Sampark + Sense"]
        API["FastAPI application<br/>Identity, access controls, API routing"]
        EDGE --> UI
        EDGE --> API
        UI -. "Same-origin API requests" .-> EDGE
        API --> FEED["News, archive, recommendations<br/>Samsung News, Research"]
        API --> USER["Analytics, VOC, contributions<br/>Notifications, reports, saved items"]
        API --> JOB["Authenticated integration boundary<br/>Job submission / status / publication"]
        FEED --> DATA
        USER --> DATA
        JOB --> DATA
        DATA[("Authoritative local runtime<br/>Intelligence / Analytics / VOC SQLite<br/>Employee directory + remaining state")]
        JOB --> COMPUTE["Optional isolated compute workers<br/>MiniLM, Gatekeeper, training, local inference"]
        COMPUTE --> MODEL[("Versioned models and training state")]
    end

    subgraph WINDOWS["TRAXON WINDOWS — INTELLIGENCE ORCHESTRATION"]
        direction TB
        WIN["Scheduler owner<br/>Pipeline state, retries, quota enforcement"]
        CRAWL["Scrapy / extraction / image metadata"]
        ADAPTER["Samsung API adapters<br/>Approved Windows execution"]
        STAGE[("Working files and durable caches<br/>Not authoritative user data")]
        WIN --> CRAWL
        WIN --> ADAPTER
        WIN --> STAGE
    end

    subgraph EXT["APPROVED SERVICE BOUNDARIES"]
        WEB["News websites"]
        SEARCH["Samsung Web Search API"]
        CHAT["Samsung Chat API"]
        RESEARCH["Research providers"]
        JIRA["Jira / authenticated SSO"]
    end

    DEV -. "Versioned release" .-> EDGE
    DEV -. "Versioned release" .-> WIN
    CRAWL --> WEB
    ADAPTER --> SEARCH
    ADAPTER --> CHAT
    WIN -->|"Completed briefing / job status"| JOB
    JOB -->|"Authorized user-triggered jobs / controls"| WIN
    WIN -. "Optional compute delegation" .-> COMPUTE
    COMPUTE -. "Versioned results" .-> WIN
    FEED -->|"Subject to reachability"| RESEARCH
    USER -. "Approved integration location TBD" .-> JIRA
```

**Diagram legend:** solid lines represent intended primary request or data flows; dotted lines represent release paths, optional compute delegation or integration paths subject to approval. The inter-host integration boundary, reverse proxy and isolated worker contracts are proposed components, not existing deployed services.

### 4.1 Responsibility allocation

| Component | Target owner | Notes |
|---|---|---|
| User interface and API entry point | Linux | One stable origin; compiled frontend and current canonical backend |
| News browsing, search, For You, personalization | Linux | Local reads and ranking, independent of Windows availability |
| Analytics, VOC, contributions, notifications, access control | Linux | Preserve current behavior and authorization |
| Intelligence, analytics and VOC databases | Linux | One authoritative writer domain; local WAL-capable storage |
| Employee directory and remaining user state | Linux | Preserve directory, identity associations, existing JSON-backed stores |
| Scheduler orchestration | Windows | Single production owner; completion-based scheduling |
| Samsung Web Search and Samsung Chat | Windows | Existing credentials, verified TLS and centrally enforced per-service quota |
| Discovery and metadata extraction | Windows initially | Reassess only with approved connectivity |
| MiniLM, Gatekeeper scoring/training, BART, FLAN-T5 | Windows initially; Linux compute target | Delegation requires tested interfaces; fallback semantics retained |
| Korean translation and other user-facing local inference | Linux | Model/device compatibility and resource budgets must be measured |
| Research providers, Jira, future Knox SSO | To verify | Place each integration where approved connectivity and authentication work |
| Windows recovery serving | Standby only | Controlled recovery, never an independent active writer |

## 5. Intelligence-generation data flow

```mermaid
flowchart LR
    A["Discover news<br/>Scrapy"] --> B["Samsung Web Search<br/>Windows"]
    B --> C["Gatekeeper<br/>Initial filtering"]
    C --> D["MiniLM<br/>Semantic fusion"]
    D --> E["Gatekeeper<br/>Final filtering"]
    E --> F["Image metadata"]
    F --> G["Samsung Chat<br/>Windows"]
    G -->|"Successful summary"| I["Validate final briefing"]
    G -->|"Unavailable / failed / budget fallback"| H["Local summary fallback<br/>BART / extractive"]
    H --> I
    I --> J["Durable publication handoff<br/>Windows to Linux"]
    J --> K[("Linux authoritative<br/>intelligence.db")]
    K --> L["News / For You / Search"]
```

The current pipeline enriches and clusters articles before Samsung Chat generates structured summaries, key points, strategic implications and article metadata in a single request per uncached fused article. The Samsung-wide insight prompt targets 60–90 words; the dossier displays the stored insight and requests local fallback only if missing. Scheduler publication must retain atomicity, article identity, retention rules and existing per-stage fallback behavior.

The configured Samsung API pacing is capped at three requests per minute per service in the current adapters. Faster Linux hardware does not increase those external quotas. Any user-initiated operation requiring these services must share the authorized Windows execution and quota boundary.

### 5.1 Proposed cross-host contract

- Windows sends completed, validated briefing batches to the Linux publication receiver using a restricted authenticated internal interface. The contract carries an edition identifier, schema version, checksum, articles and job metadata.
- Linux validates and commits a batch transactionally; repeated delivery is idempotent. A durable acknowledgement is issued only after commit. Windows retains unacknowledged output for controlled retry.
- Linux is the final publication authority; the Windows working store is not a second production intelligence or user database. Existing stable article/share identities must survive cutover and retry.
- Optional compute delegation uses bounded, versioned jobs and results with timeouts, cancellation, failure reporting and resource limits. Gatekeeper review/training changes require a coordinated training-state owner and model version. Do not silently train separate production models.
- Keep existing browsing available during Windows downtime; mark scheduler/integration status honestly. Any user-initiated external acquisition or AI job is queued or reported unavailable, according to the agreed feature contract.

These contracts are design requirements; the current local scheduler and SQLite publication code must be adapted and validated before enabling cross-host operation.

## 6. Data architecture and migration boundary

| Store | Content / ownership |
|---|---|
| `intelligence_store/intelligence.db` | Briefings, article versions, stable share IDs; authoritative after audited activation |
| `analytics.db` | Viewer activity, events, sessions and engagement intervals |
| `voc.db` | Feedback tickets and resolution history |
| `employee_directory.db` | Employee lookup directory |
| Remaining runtime JSON and files | Recommendations, reactions, saved/hidden articles, preferences, access state, contributions, caches, training and other runtime assets as applicable |

SQLite files reside on local WAL-capable storage. Do not share a live WAL database between machines or copy live database files without a consistent backup mechanism. Separate caches and transient job artifacts from durable state. Preserve identity secrets, authorization grants and article/user identities without transferring development user records into production.

The immediate upgrade imports Traxon's own existing JSON briefings into SQLite, audits parity, and activates the intelligence store; Analytics and VOC migrate Traxon's own legacy JSON through their existing initialization mechanisms. Preserve the original production runtime backup. Transfer the employee directory only if the intended dataset is verified. After Windows validation, migrate the complete authoritative production state to Linux using a consistent snapshot and a controlled writer handoff.

Related current implementation documents: [Intelligence migration](INTELLIGENCE_STORAGE_2_MIGRATION.md), [Analytics acceptance](ANALYTICS_2_ACCEPTANCE.md), [VOC acceptance](VOC_2_ACCEPTANCE.md), [For You acceptance](FOR_YOU_2_ACCEPTANCE.md), [Intelligence sharing](INTELLIGENCE_SHARING_ACCEPTANCE.md).

## 7. Security and operations

- Restrict employee access to the approved corporate network and use an approved HTTPS ingress, stable hostname/origin and trusted CA configuration.
- Retain signed browser identity and existing capability/role checks; future Knox SSO requires its own integration review. Never trust arbitrary client-supplied identity or forwarded IP headers; accept them only from authorized proxies.
- Keep corporate API credentials on the approved Windows host. Use least-privilege machine authentication and restrict integration endpoints, firewall rules and payload schemas. No unauthorized network bridging.
- Separate the employee-serving process from CPU/memory-intensive workers where justified. Avoid multi-process assumptions: current caches, JSON stores, model locks and scheduler ownership are process-local or local-host scoped and need review before scaling.
- Supervise services, configure restart and health checks, and monitor application latency/error rates, CPU/RAM, disk/DB contention, scheduler state, API quota usage, queue age and publication lag.
- Maintain consistent backups, restore drills and a rollback plan. Keep the Windows reference deployment intact; rollback requires a deliberate ownership handoff and reconciliation of any newer Linux writes.

## 8. Availability and capacity objectives

| Objective | Proposed acceptance |
|---|---|
| Concurrent usage | 800 realistic independent employee sessions; 1,000 stretch target |
| Request reliability | At least 99.9% successful valid requests under target workload |
| Normal API p95 latency | Under 1 second |
| Search / personalized ranking p95 | Under 2 seconds |
| Data integrity | No lost accepted writes, duplicate publication or cross-user data leakage |
| Degraded mode | Existing intelligence and local user workflows available when Windows acquisition is down |
| Recovery | Measured recovery after overload and service restart; RPO/RTO to be agreed |

These are design targets, not measured production capacity or availability guarantees. Validate using Locust-based realistic journeys, selected Playwright browser checks, server/database metrics, burst and endurance tests, and a complete scheduler-overlap test. Determine the actual sustainable capacity and breaking point in an isolated production-equivalent environment before broad rollout.

## 9. Release gates and open review items

1. Upgrade and validate the Windows reference deployment, including all three production data migrations and one successful scheduler publication.
2. Inspect Linux resources, supported runtime, local storage, service permissions, corporate reachability and residual historical processes. Confirm approved inter-host network and identity design.
3. Establish Linux as primary serving and authoritative data owner, with Windows scheduler integration. Validate all feature, permission, identity and failure-mode contracts before switching users.
4. Delegate eligible compute only after profiling and security review; validate against the canonical local implementation.
5. Complete load/stress testing, security review, rollback rehearsal and operational sign-off.

**Open decisions:** Linux resource allocation and GPU availability; corporate ingress hostname/TLS; authorized cross-host job/publication transport; Jira, Research and Knox integration placement; training/model-state ownership; multi-process safety; backup retention and recovery objectives. No existing Windows service is assumed permanently replaceable until these are validated.

---

**Review conclusion:** The hybrid design retains Windows for the mandatory Samsung API execution and scheduler orchestration while making Linux the primary user-facing and authoritative application platform. It deliberately avoids duplicating the historical lightweight personalization backend or maintaining independently writable production data on both hosts.
