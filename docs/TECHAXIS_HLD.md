# Samsung TechAXis — Architecture

```mermaid
flowchart TB
    U["Employees (2,000 concurrent sessions)"]

    subgraph S2["Server 2 — Linux Application Server"]
        direction TB
        UI["React / Sampark UI"]
        API["FastAPI / Application API"]
        CONTENT["News / Search / Personalization"]
        USER["Analytics / VOC / Review Queue"]
        LOCAL["Reports / Exports / Translation"]
        DB[("Intelligence DB / Analytics DB / VOC DB<br/>Employee Directory / User State / Cache")]
        SYNC["Sync Client / Integration Relay / Feedback Outbox"]
        UI --> API
        API --> CONTENT & USER & LOCAL
        CONTENT & USER & LOCAL --> DB
        API --> SYNC
        SYNC --> DB
    end

    subgraph S1["Server 1 — Traxon Intelligence Server"]
        direction TB
        SCH["Scheduler / Source Discovery"]
        WEB["Samsung Web Search"]
        GK["Gatekeeper / MiniLM Fusion / Gatekeeper"]
        META["Image Metadata"]
        CHAT["Samsung Chat"]
        PUB[("Unified Briefings / Intelligence Store")]
        EXT["Research Refresh / Jira / Report AI"]
        TRAIN["Gatekeeper Training"]
        SCH --> WEB --> GK --> META --> CHAT --> PUB
        TRAIN --> GK
    end

    U --> UI
    SYNC -. "Poll / pull new briefings" .-> PUB
    PUB -. "Incremental intelligence" .-> SYNC
    SYNC -. "AI / Research / Jira requests" .-> EXT
    EXT -. "Results / job status" .-> SYNC
    SYNC -. "Authorized training feedback" .-> TRAIN
```

Logical service domains within two application deployments. Dashed links are planned integrations. Server 2 serves local content and user workflows even when Server 1 is unavailable.

## Back-of-the-envelope (BOE) — Server 2

Hardware: 56 physical cores, 112 logical threads, 251 GiB RAM, 60 GiB storage quota.

### 1. Request rate

Assumptions: 2,000 concurrent sessions, 1 action/user/20 seconds, 2 API requests/action, 2.5x burst factor.

- Steady = (2,000 / 20) × 2 = **200 RPS**
- Peak = 200 × 2.5 = **500 RPS**

Read/write ratio = 90:10.

| | Steady | Peak |
|---|---:|---:|
| Reads/s | 180 | 450 |
| Writes/s | 20 | 50 |

### 2. CPU

CPU cores required = RPS × CPU time/request (seconds).

| Assumed CPU time/request | 200 RPS | 500 RPS | Peak / 56 cores |
|---|---:|---:|---:|
| 20 ms | 4 | 10 | 17.9% |
| 60 ms | 12 | 30 | 53.6% |

Peak CPU headroom = 56 − 30 = **26 physical core-equivalents** (higher-cost case).

### 3. Memory

Assumed working budget (GiB):

- OS + background services = 16
- Application + runtime = 16–32
- DB / filesystem cache = 32
- Models / exports / working memory = 16–32

Total = 16 + (16–32) + 32 + (16–32) = **80–112 GiB**

Headroom = 251 − 112 = **139 GiB** (upper-budget case).

### 4. Network

Assume 50 KiB average API response.

- Steady = 200 × 50 × 1,024 × 8 = **81.92 Mbit/s**
- Peak = 500 × 50 × 1,024 × 8 = **204.8 Mbit/s**

At 100 KiB/response: **409.6 Mbit/s peak**. Excludes protocol overhead and large file transfers.

### 5. Storage

Assume 200 MiB/day retained intelligence, 30-day retention.

- Intelligence = 200 × 30 / 1,024 = **5.86 GiB**
- Remaining quota = 60 − 5.86 = **54.14 GiB** before models, other databases, logs, exports and backups.

### 6. DB writes

Assume one serialized transaction per write request and 5 ms write-lock hold time.

- Peak writer utilization = 50 × 0.005 = **25%**
- At 20 ms lock hold time = 50 × 0.020 = **100%**

### 7. External API quota (Server 1)

Samsung Chat / Web Search: 3 requests/min per service.

- Per-service maximum = 3 × 60 = **180 requests/hour**, shared with scheduler and retries.

**Sizing target: 2,000 concurrent sessions / 200 steady RPS / 500 peak RPS.** BOE assumptions only; actual process concurrency, DB contention, network capacity and load-test results must be validated.
