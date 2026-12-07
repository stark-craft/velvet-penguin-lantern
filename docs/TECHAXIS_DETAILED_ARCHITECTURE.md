# Samsung TechAXis — Detailed System Architecture and Call Flow

Code reference: Phoenix `ba00209`. Companion to [HLD / BOE](TECHAXIS_HLD.md). The two server boundaries below are deployment boundaries; the service blocks inside them are logical modules, subprocesses and proposed integration components, not a claim that each is independently deployed. Solid arrows describe existing code paths; dashed integration arrows describe target contracts, including Sampark SSO and frontend integration, not live integrations. Linux feasibility uses DEV snapshots; production data cutover is pending. Exact installed model revisions and production runtime flags require host verification.

## 1. Overall topology and service dependencies

```mermaid
flowchart LR
    EMP["Employee / reviewer / admin browser"]
    subgraph PORTAL["Sampark — Enterprise Entry Point (target)"]
        direction TB
        SP["Sampark Portal"]
        SSO["Enterprise SSO / Knox identity integration<br/>Authenticate employee / establish session"]
        SPUI["TechAXis React UI inside Sampark<br/>Target frontend integration"]
        SP --> SSO --> SPUI
    end
    subgraph S2["Server 2 — Linux Application Server"]
        direction TB
        UI["React / Vite production dist<br/>Current standalone / feasibility UI"]
        ENTRY["main.py / FastAPI + Uvicorn<br/>SPA routes / same-origin APIs"]
        GUARD["Request limits / signed viewer identity<br/>IP / capability checks / target SSO principal mapping"]
        FY["For You / recommendation API"]
        ALL["All News / latest briefing"]
        SN["Samsung Global / Local / SRI-D / World Explorer"]
        SEARCH["Archive search / share ID lookup"]
        PERS["Viewer profile / preferences / follow / reactions / hide"]
        TRACK["Activity + engagement tracking"]
        ANALYTICS["Analytics overview / users / detail"]
        VOC["VOC submission / review / resolution"]
        WORK["Review Queue / approval / archived import"]
        REPORT["Report editor / draft history / export"]
        EXP["Draft PPT / Word / Excel"]
        INT["Internal stories / documents / announcements / notification"]
        TRANS["Korean translation / local insight fallback"]
        RESEARCH["Research / GitHub / paper / model / dataset / patent dossier"]
        ACCESS["Access management / employee directory"]
        IDB[("intelligence.db")]
        ADB[("analytics.db")]
        VDB[("voc.db")]
        EDB[("employee_directory.db")]
        RSTATE[("Viewer JSON / recommendation / workflow / access / reports")]
        ISTATE[("internal_content / originals / covers / notifications")]
        VCACHE[("venture_lens runtime / provider caches")]
        MODELS[("model_weights / local model files / translation tokenizer cache")]
        SYNC["Proposed delta poller / transactional import / checkpoint"]
        RELAY["Proposed authorized remote job relay"]
        OUTBOX[("Proposed durable training feedback outbox")]
        UI --> ENTRY --> GUARD
        GUARD --> ALL & FY & SN & SEARCH & PERS & TRACK & ANALYTICS & VOC & WORK & REPORT & EXP & INT & TRANS & RESEARCH & ACCESS
        ALL & FY & SN & SEARCH --> IDB
        FY & PERS --> RSTATE
        FY --> MODELS
        FY --> ADB
        PERS --> TRACK --> ADB
        ANALYTICS --> ADB
        ACCESS --> EDB & RSTATE
        VOC --> VDB
        WORK & REPORT --> RSTATE
        SN --> ISTATE
        INT --> ISTATE
        EXP & TRANS --> MODELS
        RESEARCH --> VCACHE
        SYNC --> IDB & VCACHE
        REPORT & RESEARCH --> RELAY
        WORK -. "Explicit eligible feedback only" .-> OUTBOX
    end
    subgraph S1["Server 1 — Traxon Intelligence Server / current production"]
        direction TB
        LEGACY["Existing React UI / FastAPI application"]
        SCHED["Scheduler owner / pipeline gate / managed child processes"]
        CFG[("sites.json / sites_broadcast.json / keywords")]
        DISC["Scrapy news_spider / RSS / listings / URL discovery"]
        RAW[("ui_results_JOB.json")]
        WE["Web Search enrichment / local extraction fallback"]
        G1["Gatekeeper before fusion"]
        FUSE["Semantic clustering / event fusion"]
        CLUSTER[("clustered_results_JOB.json")]
        G2["Gatekeeper after fusion"]
        META["Image / metadata retrieval"]
        CHAT["Samsung Chat structured summary + Samsung impact"]
        FALL["Local BART / extractive fallback"]
        PUB["Atomic publication / retention"]
        PROD[("Production intelligence.db / prior JSON history")]
        PCACHE[("samsung_pipeline_cache / local summary cache")]
        SEEN[("seen_registry.json / first-seen tracking")]
        DROP[("dropped_articles.json / gatekeeper_restore_queue.json")]
        TRAIN["Feedback admission / trainer / model reload"]
        TRAINSTORE[("trainingData.json / training_dataset.csv / applied ledger")]
        TMODEL[("model_weights / bouncer_model.pkl / legacy broadcast model")]
        TSTATE[("Production analytics / VOC / directory / viewer state")]
        RPROV["Venture Lens provider refresh"]
        RCACHE[("Research provider cache")]
        REPORTAI["Report AI / Ask AI / impact"]
        JIRA["Jira draft / publish / JiraOps browser session"]
        JDB[("jira_news_issues.sqlite3")]
        TAPI["Existing metadata / status / authorized application APIs"]
        SCHED --> DISC
        CFG --> DISC
        DISC --> RAW --> WE --> G1 --> FUSE --> CLUSTER --> G2 --> META --> CHAT --> PUB --> PROD
        WE & CHAT <--> PCACHE
        G1 & G2 --> DROP
        FUSE <--> SEEN
        TMODEL --> G1 & FUSE & G2 & FALL
        CHAT --> FALL --> PUB
        PUB --> TRAINSTORE
        TRAINSTORE --> TRAIN --> TMODEL
        LEGACY --> TAPI & TSTATE
        TAPI --> PROD & RPROV & REPORTAI & JIRA & TRAIN
        RPROV --> RCACHE
        JIRA --> JDB
    end
    subgraph EXT["External services / data sources (not additional application servers)"]
        NEWS["Configured publishers / RSS / Samsung newsroom"]
        WAPI["Samsung Web Search API"]
        CAPI["Samsung Chat API"]
        GH["GitHub REST API"]
        ARX["arXiv Atom API"]
        OA["OpenAlex Works API"]
        HF["Hugging Face models / datasets API"]
        EPO["EPO OPS (conditional credentials)"]
        XAPI["X recent search (conditional token)"]
        JEXT["Enterprise Jira via existing SSO session"]
    end
    EMP -. "Target employee entry" .-> SP
    SPUI -. "Authenticated TechAXis API requests / responses" .-> ENTRY
    SSO -. "Validated identity / session integration (contract TBD)" .-> GUARD
    EMP -->|Current Linux feasibility entry| UI
    EMP -. "Existing URL retained during testing" .-> LEGACY
    DISC & WE & META --> NEWS
    WE --> WAPI
    CHAT & REPORTAI & JIRA --> CAPI
    REPORTAI & JIRA --> WAPI
    RPROV --> GH & ARX & OA & HF & EPO & XAPI
    JIRA --> JEXT
    SYNC -. "GET /briefing/meta / status; approved corpus export TBD" .-> TAPI
    PROD -. "Versioned delta through approved transfer boundary" .-> SYNC
    RCACHE -. "Provider cache transfer contract TBD" .-> SYNC
    RELAY -. "Authenticated requests / correlation IDs" .-> TAPI
    OUTBOX -. "Authorized training delivery / acknowledgement" .-> TAPI
```

Sampark is the target employee-facing portal, not a third TechAXis processing server. Sampark handles enterprise SSO and hosts the integrated TechAXis frontend; authenticated application requests continue to the Linux backend. Linux retains its existing API, business logic, models, caches and persistence; Traxon retains the scheduler and enterprise execution plane. SSO assertion/session validation, employee-principal mapping, authorization, and the approved browser/API routing contract must be finalized before cutover. The standalone Linux UI is retained for feasibility testing.

## 2. Server 1 — URL discovery, extraction, filtering and intelligence publication

```mermaid
flowchart TB
    DUE["Scheduler loop / due time / POST /scheduler/run"]
    OWNER{"Scheduler owner acquired?"}
    BUSY{"Manual crawl or training gate busy?"}
    WAIT["Defer / persist next due time"]
    STATE[("scheduler_state.json<br/>run ID / stage / timing / completion / retry")]
    PREF["Capability preflight: Web Search / Chat / local fallback"]
    CATALOG["source_catalog.py + core/profile.py<br/>unified source and keyword selection"]
    CFG[("news_scrapper/config/sites.json<br/>sites_broadcast.json")]
    CMD["Managed subprocess: python -m scrapy crawl news_spider<br/>keyword / date range / sites_file / discovery_only / -O"]
    SPIDER["universal_spider.py: build_initial_requests"]
    SITE["Configured website / newsroom / RSS"]
    FEED{"Feed detected?"}
    RSS["parse_feed / discover_feed_url / common feed candidates"]
    LIST["parse_listing_page / JSON-LD / scored story links"]
    URL["Normalize URL / canonical identity / date / source / keyword screening"]
    MODE{"Discovery-only mode?"}
    EXTRACT["Article request / clean body / title / date / image / snippet"]
    ITEMS["Scrapy items / pipeline output"]
    RAW[("ui_results_SCHEDULER_JOB.json<br/>per-run discovered URL/article list")]
    CAP{"Web Search available?"}
    WKEY["pipeline_cache_key"]
    WC[("samsung_pipeline_cache/web_search_success.json")]
    WHIT{"Valid cached extraction?"}
    WREQ["adapters/samsung_web_search.py<br/>enrich_article_with_web_search / call_samsung_web_search_api"]
    WAPI["Samsung Web Search API<br/>configured endpoint / authentication / 3 requests per minute"]
    WRES{"Usable response / keyword match?"}
    WFAIL["API failure / overflow / degraded mode"]
    LOCAL["targeted_local_extract_article<br/>bounded fallback workers"]
    PRE["Retained enriched items / rejection accounting"]
    GRAW["Gatekeeper on raw items in local mode"]
    G1["Gatekeeper on enriched items in Web Search mode"]
    SCORE["MiniLM embeddings + classifier probability<br/>keep / low priority / drop"]
    DROP[("dropped_articles.json")]
    FUSIN[("Rewrite ui_results_JOB.json")]
    FUSCMD["Managed subprocess: python -m news_scrapper.semantic_clustering --job-id"]
    FAST{"Samsung Chat available?"}
    FASTMODE["--fast-mode: extractive summary"]
    DEEP["--cache-local-summaries: BART fallback"]
    EMB["Semantic embeddings / clustering distance / source diversity"]
    EVENT["Merge related sources into event<br/>representative URL / content / source list / keywords"]
    SEEN[("seen_registry.json<br/>first-seen time for representative URL")]
    CLUSTER[("clustered_results_JOB.json")]
    G2["Final Gatekeeper scoring"]
    CAT["Assign category / vertical / audiences / learned regions"]
    REG[("region_learning.json")]
    META["Ordered image metadata prefetch<br/>bounded workers overlap subsequent Chat calls"]
    IMG["article_metadata.py / secure publisher image retrieval"]
    CHATKEY["samsung-impact-v2 + source-aware cache key"]
    CC[("samsung_pipeline_cache/chat_summary_success.json")]
    CHIT{"Chat cache hit?"}
    CHAT["adapters/samsung_chat.py<br/>summarize_article_with_chat"]
    CAPI["Samsung Chat API<br/>configured endpoint / 3 requests per minute"]
    VALID{"Structured output usable?"}
    FALL["Local BART / extractive fallback<br/>retain usable article if service unavailable"]
    FINAL["Unified briefing articles<br/>summary / PPT summary / source links / Samsung impact"]
    LOG["learner.log_search_data"]
    CSV[("training_dataset.csv")]
    PUB{"Authoritative SQLite enabled?"}
    STAGE[("intelligence_store/pending/RANDOM/briefing_TIMESTAMP.json")]
    SQL["IntelligenceStore.publish_file<br/>BEGIN IMMEDIATE / stable share IDs / retention cutoff"]
    DB[("intelligence_store/intelligence.db")]
    CLEAN["Delete committed staging JSON / cleanup job files"]
    JSONH[("intelligence_store/unified/history/briefing_TIMESTAMP.json<br/>legacy mode / retained historical files")]
    SHADOW["Optional SQLite shadow mirror"]
    END["Release gate / persist completion or retry / next deadline"]
    CONS["Mature reaction consensus at scheduler boundary"]
    DUE --> OWNER
    OWNER -->|yes| BUSY
    OWNER -->|no| WAIT
    BUSY -->|yes| WAIT --> STATE
    BUSY -->|no| PREF --> CATALOG --> CMD --> SPIDER
    CFG --> CATALOG
    PREF --> STATE
    SPIDER --> SITE --> FEED
    FEED -->|yes| RSS --> URL
    FEED -->|no| LIST --> URL
    URL --> MODE
    MODE -->|yes| ITEMS
    MODE -->|no| EXTRACT --> ITEMS
    ITEMS --> RAW --> CAP
    CAP -->|yes| WKEY --> WHIT
    WC --> WHIT
    WHIT -->|yes| PRE
    WHIT -->|no| WREQ --> WAPI --> WRES
    WRES -->|success| WC
    WRES -->|retain| PRE
    WRES -->|error| WFAIL --> LOCAL --> PRE
    WRES -->|keyword rejection| DROP
    PRE --> G1 --> SCORE
    CAP -->|no| GRAW --> SCORE
    SCORE -->|drop| DROP
    SCORE -->|keep / low priority| FUSIN --> FUSCMD --> FAST
    FAST -->|yes| FASTMODE --> EMB
    FAST -->|no| DEEP --> EMB
    EMB --> EVENT
    EVENT <--> SEEN
    EVENT --> CLUSTER --> G2
    G2 -->|drop| DROP
    G2 -->|keep| CAT --> META --> IMG --> CHATKEY --> CHIT
    REG --> CAT
    CC --> CHIT
    CHIT -->|yes| FINAL
    CHIT -->|no / Chat enabled| CHAT --> CAPI --> VALID
    VALID -->|yes| CC
    VALID -->|yes| FINAL
    VALID -->|failed| FALL --> FINAL
    CHIT -->|disabled / budget exhausted| FALL
    FINAL --> LOG --> CSV
    LOG --> PUB
    PUB -->|yes| STAGE --> SQL --> DB --> CLEAN
    PUB -->|no| JSONH --> SHADOW
    SHADOW --> CLEAN
    CLEAN --> CONS --> END --> STATE
```

URL storage is not one permanent URL queue: the crawler writes per-job article/URL JSON; the seen registry tracks representative links and first-seen time; dropped articles and restore jobs are separate runtime records. The two successful API caches are not equivalent to a canonical article database. In authoritative mode, JSON is a staging artifact deleted after SQLite commit; old history JSON can still exist. Normal browsing does not re-run the scheduler or call Samsung Chat to regenerate every article. The scheduler uses managed child timeouts, bounded metadata prefetch and stage accounting; next deadlines are calculated after completion, with retry on failure.

## 3. Local AI model dependency map — both hosts

```mermaid
flowchart LR
    subgraph M["Model files / runtime assets"]
        MINI["model_weights/all-MiniLM-L6-v2<br/>legacy local_miniLM_model"]
        SEM["model_weights/semantic_model<br/>preferred fusion folder if present"]
        BART["model_weights/distilbart-cnn-12-6<br/>legacy local_bart_model"]
        SENT["model_weights/distilbert-sst-2<br/>optional sentiment"]
        FLAN["model_weights/flan-t5-local"]
        MARIAN["model_weights/opus-mt-tc-big-en-ko"]
        TOK["translation_tokenizer_cache"]
        BOUNCER["runtime/bouncer_model.pkl<br/>legacy broadcast checkpoint"]
        TDATA["trainingData.json / training_dataset.csv"]
    end
    subgraph S1["Server 1 — Traxon"]
        EMB["SentenceTransformer encoder"]
        LR["Gatekeeper logistic regression classifier"]
        FUS["Semantic fusion / cluster diversity"]
        SUM["Local BART fallback"]
        SNT["Sentiment enrichment / neutral fallback"]
        TRAIN["train_bouncer.py<br/>balanced LogisticRegression / model reload"]
        EXP["Local opinion / export helpers"]
        TK["Korean translation"]
        EMB --> LR & TRAIN
        TRAIN --> LR
    end
    subgraph S2["Server 2 — Linux"]
        RANK["Recommendation semantic affinity"]
        INS["Dossier insight fallback / export opinion"]
        TR["Korean translation / chunked inference"]
        CACHE["Local translator memory cache"]
        IDLE["Copied scheduler models<br/>training / scheduler disabled in app-only mode"]
    end
    MINI --> EMB & RANK & FUS
    SEM --> FUS
    BART --> SUM & IDLE
    SENT --> SNT
    FLAN --> EXP & INS
    MARIAN --> TK & TR
    TOK --> TK & TR
    BOUNCER --> LR
    TDATA --> TRAIN
    TRAIN --> BOUNCER
    TR <--> CACHE
    MINI --> IDLE
    BOUNCER --> IDLE
```

Model paths derive from `SENSE_MODEL_ROOT`; these are code-recognized model directories, not a verified manifest of every downloaded weight. Fusion prefers the optional semantic_model folder and falls back to MiniLM. BART loads lazily; absent sentiment weights may yield neutral sentiment. The Gatekeeper classifier is trained on embeddings, not a separate hosted LLM. Linux received copied model assets and Korean translation passed feasibility testing; verify exact files, revisions, checksums, memory and optional dependencies before production. No new model download or GPU requirement is assumed.

## 4. Gatekeeper feedback, recovery and retraining

```mermaid
flowchart TB
    STAFF["Authorized reviewer"]
    API["POST /train<br/>model.train capability / rate limit"]
    VOTE["save_training_vote / normalize labels / deduplicate"]
    T[("trainingData.json")]
    A[("gatekeeper_training_applied.json")]
    QUEUE["enqueue_bouncer_retrain / queued profile"]
    GATE{"Scheduler / manual scan holds model gate?"}
    WAIT["Defer training"]
    CHILD["train_bouncer.py subprocess<br/>MiniLM embedding / logistic regression"]
    PKL[("bouncer_model.pkl")]
    RELOAD["reload_bouncer_model_for_profile"]
    G1["Initial / final Gatekeeper"]
    DROP[("dropped_articles.json")]
    VIEW["GET /gatekeeper/dropped + /gatekeeper/queue"]
    REST["POST /gatekeeper/restore or /gatekeeper/retry"]
    JOB[("gatekeeper_restore_queue.json")]
    REC["Restore / re-enrich / publish selected article"]
    CONS["Scheduler-boundary mature reaction consensus"]
    LREACT["Linux ordinary likes / dislikes"]
    LSTATE[("Linux recommendation/reactions.json")]
    LQ[("Planned eligible training outbox")]
    STAFF --> API --> VOTE --> T
    VOTE --> A
    VOTE --> QUEUE --> GATE
    GATE -->|busy| WAIT --> GATE
    GATE -->|free| CHILD --> PKL --> RELOAD --> G1
    T --> CHILD
    G1 --> DROP --> VIEW --> REST --> JOB --> REC
    CONS --> VOTE
    LREACT --> LSTATE
    LQ -. "Only approved training contract" .-> API
```

Ordinary reactions are local user state, not direct training commands. Any future cross-host consensus or training relay must preserve eligibility, authorization, model ownership, idempotency and auditability; Linux app-only mode currently blocks engine operations.

## 5. Server 2 — detailed employee request and persistence flow

```mermaid
flowchart LR
    EMP["Employee browser"]
    SP["Sampark portal / enterprise SSO (target)"]
    UI["TechAXis React workspaces inside Sampark (target)<br/>Standalone Linux UI during feasibility"]
    API["Linux FastAPI<br/>main.py / application.py"]
    ID["Viewer principal / signed techscout_viewer cookie<br/>Target validated SSO identity mapping / legacy claim guard"]
    ACL["access_control/service.py<br/>capabilities / session / trusted proxy"]
    P[("viewer_profiles.json<br/>viewer_identity_claims.json")]
    AC[("access_control.json / access_control_audit.json")]
    DIR[("employee_directory.db")]
    LATEST["GET /briefing/meta<br/>GET /latest-briefing"]
    REP["briefing_repository / read scope<br/>intelligence_store"]
    DB[("intelligence.db")]
    ARCH["GET /archive/search<br/>GET /archive/article<br/>GET /archive/shared/SHARE_ID"]
    SH["article_sharing.py / stable share ID"]
    NEWS["Samsung news projection / newsroom visibility<br/>Global / Local / region drilldown"]
    FY["GET /for-you / viewer/for-you"]
    CAND["Candidates / visibility / saved and hidden filters"]
    RANK["Interest model / scoring / semantic affinity / diversity"]
    PREF["GET/PUT /viewer/preferences<br/>POST /viewer/recommendation-events"]
    RV[("recommendation/viewers/PRINCIPAL.json")]
    REACT["POST /viewer/reactions/query<br/>PUT /viewer/reactions"]
    RS[("recommendation/reactions.json")]
    SAVE["GET/POST /viewer/saved<br/>POST /viewer/saved/remove<br/>GET /viewer/following"]
    SV[("viewer_saved_store.json")]
    HID["POST /viewer/hidden<br/>POST /viewer/hidden/restore"]
    HS[("viewer_hidden_store.json")]
    LP[("viewer_personalization.json")]
    TRACK["POST /track / browser activity hooks<br/>session intervals / dossier dwell / workspace visits"]
    ADB[("analytics.db")]
    ANAL["GET /analytics/v2/overview<br/>GET /analytics/v2/users / users/ID"]
    VOC["VOC create / mine / review / status"]
    VDB[("voc.db")]
    WORK["GET /workflow<br/>POST /workflow/select / import / approve / remove"]
    WS[("workflow_store.json")]
    INS["POST /insight<br/>stored Samsung impact or local fallback"]
    TRANS["POST /translation/korean<br/>translation warmup / status"]
    MODELS[("Local FLAN-T5 / Marian / MiniLM")]
    EMP -. "Target portal access" .-> SP
    SP -. "Authenticated session / integrated UI" .-> UI
    EMP -->|Current feasibility access| UI
    UI --> API --> ID --> ACL
    ID <--> P
    ACL <--> AC
    ACL --> DIR
    ACL --> LATEST & ARCH & NEWS & FY & PREF & REACT & SAVE & HID & TRACK & ANAL & VOC & WORK & INS & TRANS
    LATEST --> REP --> DB
    ARCH --> REP
    ARCH --> SH --> DB
    NEWS --> REP
    FY --> CAND --> REP
    CAND --> RANK --> RV
    RANK --> MODELS & ADB & LP
    PREF --> RV
    REACT --> RS & RV & TRACK
    SAVE --> SV & TRACK
    HID --> HS & TRACK
    CAND --> SV & HS
    TRACK --> ADB
    ANAL --> ADB
    VOC --> VDB
    WORK --> WS & TRACK
    INS --> DB & MODELS
    TRANS --> MODELS
```

Following is the UI name for the saved-item mechanism; it builds related-story threads, not a second independent saved-for-later database. Analytics individual-user access has separate authorization. Review submission uses signed viewer attribution in the Phoenix correction. Deep links use persistent share IDs, not a newly generated ID on each synchronization.

## 6. Research / Venture Lens — external requests and cache paths

```mermaid
flowchart LR
    UI["Linux Research tab / Refresh / dossier / compare / watchlist"]
    API["/venture-lens/status / categories / discovery / intelligence<br/>/github / research / overview / dossier / watchlist / notifications"]
    READ["Cached discovery and dossier reads"]
    LOCAL[("Linux Venture Lens runtime<br/>provider JSON / metric snapshots / viewer state")]
    REF["POST /venture-lens/refresh<br/>GET discovery?refresh=true"]
    RELAY["Planned Linux remote refresh relay"]
    subgraph T["Server 1 — Traxon provider execution"]
        V["VentureDiscoveryService.refresh_all / refresh_provider"]
        SVC["VentureLensService / technology catalog queries"]
        GH["providers/github.py"]
        AR["providers/research.py"]
        OA["providers/openalex.py"]
        HF["providers/huggingface.py"]
        EPO["providers/patents.py<br/>credential check"]
        X["providers/social.py<br/>token check"]
        NORM["Normalize artifact / provider TTL / lock / fallback"]
        SNAP["Deduplicate papers / interleave artifacts / metric momentum"]
        CACHE[("github_cache.json / research_cache.json<br/>openalex_cache.json / models_cache.json / datasets_cache.json<br/>patents_cache.json / social_cache.json / metric_snapshots.json")]
        V --> SVC --> GH & AR
        V --> OA & HF & EPO & X
        NORM --> CACHE
        NORM --> SNAP --> CACHE
    end
    GHAPI["GET api.github.com/search/repositories"]
    ARAPI["GET export.arxiv.org/api/query<br/>Atom XML"]
    OAAPI["GET api.openalex.org/works"]
    HFAPI["GET huggingface.co/api/models<br/>GET huggingface.co/api/datasets"]
    ETOK["POST ops.epo.org/3.2/auth/accesstoken"]
    EAPI["ops.epo.org/3.2/rest-services/published-data/search"]
    XAPI["GET api.x.com/2/tweets/search/recent"]
    UI --> API --> READ --> LOCAL
    API --> REF
    REF -.-> RELAY -. "Planned authorized execution" .-> V
    GH --> GHAPI --> NORM
    AR --> ARAPI --> NORM
    OA --> OAAPI --> NORM
    HF --> HFAPI --> NORM
    EPO -->|configured| ETOK --> EAPI --> NORM
    X -->|configured| XAPI --> NORM
    EPO -->|not configured| NORM
    X -->|not configured| NORM
    CACHE -. "Proposed cache snapshot / versioned response" .-> LOCAL
    NORM -->|refresh failure| CACHE
```

Existing provider code includes direct refresh and background refresh of stale caches. Linux cached browsing passed; live refresh failed in feasibility. A hard offline read policy and delegated refresh are planned, not already wired. EPO and X are conditional providers, not guaranteed working sources. Hugging Face metadata retrieval is separate from downloading local model weights. Direct publisher links opened by employees remain client-side navigation and subject to corporate access.

## 7. Report, export, internal content and Jira calls

```mermaid
flowchart TB
    UI["Selected articles / Create Report / Draft Export / Create Jira / Create News"]
    ACL["Capability checks / signed viewer"]
    REPORT["/reports/status / history / drafts<br/>Local HTML sanitize / save / revision"]
    DRAFT[("private_reports.json")]
    AI["POST /reports/analysis / impact / ask"]
    RELAY["Planned remote AI execution"]
    CHAT["Traxon Samsung Chat adapter"]
    WEB["Traxon Samsung Web Search adapter"]
    CAPI["Samsung Chat API"]
    WAPI["Samsung Web Search API"]
    EX["POST /export-ppt / export-word / export-excel<br/>POST /reports/export/FMT"]
    PPT["python-pptx / template.pptx<br/>NewsLayoutFirst / NewsLayout"]
    DOC["Word / Excel / PDF / HTML generation"]
    IMG["Secure image retrieval / offline missing-image handling"]
    PUB["Publisher image host"]
    INT["/internal-content/import / drafts / submit / publish / review"]
    PARSE["PDF / DOCX parsing / optional Docling<br/>cover extraction / normalization"]
    IS[("internal_content/contributions.json<br/>originals/ / covers/")]
    NOTIF[("internal_content/internal_notifications.json")]
    J["POST /jira/news-drafts"]
    JOB["GET /jira/news-jobs/JOB_ID<br/>edit draft / regenerate insight"]
    CONF["Explicit publish confirmation"]
    JP["POST /jira/news-drafts/JOB_ID/publish"]
    OPS["Traxon JiraOps vendor / CDP browser / SSO"]
    MAP[("jira_news_issues.sqlite3")]
    JEXT["Enterprise Jira<br/>issue / Status Report / attachments"]
    UI --> ACL
    ACL --> REPORT & AI & EX & INT & J
    REPORT <--> DRAFT
    AI -.-> RELAY -.-> CHAT & WEB
    CHAT --> CAPI
    WEB --> WAPI
    EX --> PPT & DOC & IMG
    IMG --> PUB
    INT --> PARSE --> IS
    INT --> NOTIF
    PARSE -. "AI metadata / summary when configured" .-> CHAT
    J -. "Planned relay to Traxon" .-> JOB
    JOB --> CHAT & WEB
    JOB --> CONF --> JP --> OPS --> JEXT
    OPS <--> MAP
```

Report editor and draft persistence are local; cross-article analysis, Samsung impact and Ask AI have external dependencies. Existing Jira jobs are in-memory; successful issue identity mappings are durable. Jira writes must not be blindly retried after ambiguous failure. Linux PPT template transfer and internal document/Docling verification remain deployment tasks. Offline export of remote images may require fallback improvements. No Jira credential or token appears in this document.

## 8. Migration contract / exact direction of cross-host traffic

```mermaid
sequenceDiagram
    participant L as Server 2 Linux sync client
    participant T as Server 1 Traxon existing API
    participant S as Approved production export source (TBD)
    participant D as Linux intelligence.db
    participant U as Linux user-state stores
    participant A as Traxon authorized integration execution (TBD)
    participant Q as Linux durable outbox (planned)
    loop Metadata check (proposed 5 minutes)
        L->>T: GET /briefing/meta; GET /status as needed
        T-->>L: filename / last_updated / count / status
        alt Completed edition changed
            L->>S: Request manifest / changed edition payloads
            S-->>L: edition IDs, timestamps, hashes, article IDs
            L->>L: Validate schema / hash / revision / identity
            L->>D: Transactional import, preserve source share IDs
            D-->>L: Commit / health result
            L->>L: Advance durable checkpoint after success
        else No change or source unavailable
            L->>L: Keep last known good content / retry with backoff
        end
    end
    U->>U: Local reactions / following / preferences / VOC / analytics
    U->>Q: Explicit authorized training event only
    Q->>A: Authenticated event with idempotency key
    A-->>Q: Durable acknowledgement (contract required)
    L->>A: Authorized report AI / Research / Jira request
    A-->>L: Correlated result or job status
```

Existing `/latest-briefing` is personalized and filtered; it is not a full-corpus replication endpoint. Authoritative storage publication currently assigns IDs locally if identity is new, so an importer must explicitly preserve the source identity mapping rather than simply call the existing JSON import method. Initial production snapshots use SQLite online backup, not raw copying of live WAL files. Keep DEV test state separate, replace it before cutover, and do not send test feedback upstream. No changes to running Traxon without separate approval. Simultaneous production writes at both URLs require reconciliation; this design does not claim active-active consistency.

## 9. Runtime file and code map

Paths below are relative to their configured roots, not absolute production mount paths. Traxon uses the Windows portable bundle; Linux uses an isolated backend, frontend, runtime and model_weights layout.

| Domain | Implementation / consumer | Persistent or transient state |
|---|---|---|
| Entry point / SSO (target) | Sampark portal; enterprise SSO; Linux identity/capability boundary | Approved session / principal mapping (contract pending) |
| Startup / HTTP / SPA | main.py; core/settings.py; application.py | .env (private), frontend dist, runtime paths |
| Scheduler | application.py; scheduler_runtime.py; runtime_safety.py | scheduler_state.json, ownership lock, temporary job JSON |
| Sources / crawler | source_catalog.py; core/profile.py; universal_spider.py; crawler pipelines | config/sites.json, sites_broadcast.json, ui_results_JOB.json |
| Web enrichment / Chat | adapters/samsung_web_search.py; adapters/samsung_chat.py; adapters/article_metadata.py | samsung_pipeline_cache/web_search_success.json, chat_summary_success.json |
| Fusion | semantic_clustering.py; local_summary_cache.py | clustered_results_JOB.json, seen_registry.json, local BART cache |
| Training / drops | train_bouncer.py; learner.py; application.py | trainingData.json, training_dataset.csv, bouncer_model.pkl, dropped_articles.json, gatekeeper_restore_queue.json, gatekeeper_training_applied.json |
| Publication | briefing_repository.py; intelligence_store.py; intelligence_migrate.py | intelligence_store/intelligence.db; pending JSON; retained legacy unified/history |
| Article identity | article_sharing.py; archive_projection.py | articles, article_versions, briefings, briefing_articles tables |
| Viewer identity / authorization | recommendation/identity.py; access_control/service.py; router.py | viewer_profiles.json, viewer_identity_claims.json, access_control.json, access_control_audit.json |
| Recommendations | recommendation/{candidates,interest_model,scoring,diversity,semantic,preferences,reactions,router}.py | recommendation/viewers/, recommendation/reactions.json, viewer_personalization.json |
| Follow / hidden / URL briefing | application.py; recommendation/following.py | viewer_saved_store.json, viewer_hidden_store.json, viewer_url_briefings.json |
| Region correction | application.py | region_learning.json |
| Analytics | activity_store.py; analytics_reporting.py; engagement_time.py | analytics.db, legacy usage_tracker.json |
| Employee directory | employee_directory.py | employee_directory.db |
| VOC | voc_router.py; voc_store.py | voc.db, legacy voc_feedback.json |
| Review | application.py | workflow_store.json, legacy workflow_store_broadcast.json |
| Reports / exports | reports/{router,service,analysis,impact,document,exports,pptx_render}.py; application.py | private_reports.json, template.pptx |
| Internal documents | internal_content/{router,service,storage,document_parser,pdf_extraction_pipeline,pdf_cover_extractor,image_processor}.py | internal_content/contributions.json, internal_notifications.json, originals/, covers/ |
| Research | venture_lens/{router,service,discovery,intelligence,catalog}.py; providers/ | provider caches, metric_snapshots.json, viewer_claims.json, per-viewer state |
| Jira | jira_integration/{router,jobs,generation,service}.py; vendor/ | jira_news_issues.sqlite3; in-memory jobs; approved browser session |
| Translation | translation.py | opus-mt-tc-big-en-ko; translation_tokenizer_cache |
| Planned migration | Linux-only sync client / remote relay / feedback outbox | manifest checkpoint, durable outbox and job correlation records (not implemented) |

## 10. Operational failure paths

| Failure | Intended behavior |
|---|---|
| Traxon unavailable | Linux serves last synced corpus and local user state; remote features unavailable or queued according to approved contract |
| New edition malformed / checksum mismatch | Reject, retain previous edition and checkpoint |
| Samsung Web Search failure | Targeted extraction fallback / explicit stage accounting |
| Samsung Chat failure | BART / extractive summary fallback; report AI returns explicit error where generation is required |
| Research provider error | Retain prior provider cache where available and report stale/error state |
| Jira publish ambiguous | Check existing ticket mapping / Jira before retry; avoid duplicate ticket |
| SQLite lock contention | Bounded retries or explicit failure; no cross-host live SQLite writes |
| Identity mismatch at cutover | Validate Sampark SSO identity, map authorized employee principal, reconcile existing signed viewer mapping and cookie scope before exposure |
| Linux restart | Restore local committed state; proposed durable queue replay after implementation |
| Missing template or model | Report local asset failure or supported fallback; verify asset inventory before release |

Capacity calculations remain in [TECHAXIS_HLD.md](TECHAXIS_HLD.md). This file describes detailed dependencies and the proposed distribution contract; it does not certify a 2,000-session load test or completed production migration.
