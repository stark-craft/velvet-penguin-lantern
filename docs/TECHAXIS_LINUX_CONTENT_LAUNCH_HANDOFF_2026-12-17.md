# Samsung TechAXis — current handoff and Linux content launch preparation

Updated: 17 December 2026, IST. Owner: Vineet Singh.
Repository: stark-craft/velvet-penguin-lantern
Branch: test/phoenix-workstation-truth-20261112 (Phoenix)
Latest application commit at this handoff: 9b2ff71104744c65af4681789deb690d76aa1372.

## Start here

Read this document, TECHAXIS_DISCOVERY_HUNT.md, and the latest section at the top of TECHAXIS_MIGRATION_PROGRESS.md before asking the owner to repeat context. Historical commands and rollout status farther down the migration log are not the current next steps. Distinguish committed source, owner-reported deployment, and actual supplied terminal evidence.

Current priority: prepare Linux's already deployed Samsung News > SRI-D internal content for the planned launch on 18 December. Owner will remove mock contribution records, update the MD leadership message/title, and repair the PDF attachment on an existing published story. Preparation can begin on a backed-up Windows working copy. The exact Windows authoring copy must be identified before mutation: owner mentioned both App_Portable and TechAXis_Worker; worker does not become the contribution authority merely because it now owns intelligence generation.

Explicit owner decision: DO NOT deploy the new Discovery Hunt changes to Linux or Sampark yet. Keep that feature staged on Phoenix/DEV. No Linux source, environment, database, service, gateway, scheduler, or media was changed by the assistant in this handoff.

## Deployment map and ownership

- DEV: C:\scrappyV3; source backend at the root, frontend news-ui. User tests locally with a virtualenv and uvicorn main:app. Frontend build news-ui/dist; npm run dev is optional local Vite.
- Old Traxon portable app: C:\App_Portable\backend, frontend, python_embed. Retained for rollback and legacy business content; do not restart its old production scheduler while the new headless worker owns generation.
- Active Traxon worker: C:\TechAXis_Worker\backend; embedded Python C:\TechAXis_Worker\python_embed\python.exe. Production intelligence DB C:\TechAXis_Worker\backend\news_scrapper\runtime\intelligence_store\intelligence.db. Headless scheduler, no HTTP listener. Worker is not a replacement employee portal.
- Windows forward sync: C:\TechAXis_Worker\sync; source_database points to the worker intelligence.db. Preserve publisher generation history, current manifest, restricted SSH trust and receiver checkpoint.
- Linux last documented deployment: /data/AUTO/s.vineet/techaxis/releases/production; backend subdirectory, separate shared runtime under runtime/news_scrapper; venv /data/AUTO/s.vineet/techaxis/venv. Backend last documented at 107.108.92.189:18080, one Uvicorn worker. These are recorded host paths, not a fresh live process inspection.
- Linux serves employee requests and owns employee state, while Traxon generates shared intelligence. Linux scheduler and Samsung pipeline are disabled in its application-serving role. Preserve existing Knox/trusted-gateway authentication, proxy settings and bootstrap admin choices. Do not copy a DEV .env to Linux.
- Intelligence replication transfers the committed intelligence corpus; it does not automatically transfer internal_content/contributions.json, covers, originals, internal_notifications.json, or the Discovery Hunt DB. Shared business content/media needs an explicitly scoped separate handoff. Employee state must not be swept into that transfer.
- Reverse feedback/training and remote execution have separate historical gates. No activation was performed in this conversation; do not turn them on while repairing content.

## Verified December 17 generation and synchronization evidence

Owner supplied a genuine completed worker run:
- Edition: briefing_2026-12-17_11-05-41.json, 168 final retained articles.
- Image metadata: 168/168 processed; fetched 68, already present 49, failed 41, other 10; elapsed 2631.3s. Thus 117/168 (69.6%) have images, 51 do not. This is partial extraction coverage, not a claim that all 117 image URLs were downloaded/rendered successfully.
- Samsung Chat: 137 API attempts, 136 API successful, 31 cache hits, 1 failure. Local BART fallback ran for that 1 article. Final Chat eligible 168, success 167 plus 1 local fallback, final retained 168.
- Publication stages completed, including sqlite_publication 0.16s and unified briefing publication.
- Cycle completed 17 Dec 2026 11:58:52 AM IST, duration 3208.7s; next scheduled run printed 03:58:52 PM IST. This next-run line is a schedule, not evidence that the later run finished.
- Subsequent read-only owner DB check: integrity ok; foreign key errors 0; expected articles 168; actual 168; with images 117.

Forward sync had been disabled during image incident diagnosis. Owner then explicitly requested resumption and supplied this actual successful transfer log:
- Started 17 Dec 2026 13:27:09 IST.
- Publication schema_version 1; generation 1797494230161657100.
- Filename snapshot-1797494230161657100.db.
- Fingerprint f515dc6a3b1721bafb50dfe4f55f0d5b92c40294e555c39f5a37d89c6fc7b0d6.
- SHA-256 7b6673fd7e9d352e7b8dad7b6b36a3b9bba86bd31bf5e40561425ac0a9f06fba.
- Size 190935040 bytes; 174 briefings; 23077 occurrences; latest briefing_2026-12-17_11-05-41.json.
- Pre-transfer receiver reported older generation 1797419406765915800 and hash 6ab3aa87c2d2e16121ed69e295a0ae2c64575f4220faed563b746c02abc4fa3f.
- Transaction committed; receiver status ok at the new generation and hash; Linux checkpoint verified; END-TO-END SYNCHRONIZATION PASSED; SYNCHRONIZATION SUCCESSFUL.
- This proves that controlled transfer was acknowledged. The last pasted task state before it was Disabled; a later automatic task-enabled state, natural recurrence and reboot/logoff persistence were not pasted. Do not replay validation or restart tasks unnecessarily; inspect only if relevant to a later synchronization issue.
- Do not copy a live raw intelligence.db over Linux. Use the existing transactional synchronization when corpus publication is needed.

## Image metadata incident — established findings, no speculative root cause

December 16 legacy edition had 199 articles / 123 images; failed 67, success 116, no_image_found 9, already_present 7. Dominant error was 57 Samsung News read timeouts (12 seconds), plus publisher 401/403.

The first worker edition briefing_2026-12-16_14-45-25.json had 155 articles / zero images, all failed. Supplied errors redirected to a corporate MWG authentication endpoint. Configuration and three installed network source files matched between portable and worker. Both old and worker Windows first-hop probes got HTTP 302 to the same corporate authentication host for Samsung News, Android Authority and Engadget. Those tests used Windows embedded Python and reported the Windows system certificate store; they were not tests executed by the assistant from Linux. Do not attribute the failure simply to this assistant using a Linux tool environment.

An early smoke test reused article payloads carrying stale image/error fields and printed success together with an old authentication error; it was not clean proof. Later clean inputs showed Engadget extraction success, Samsung News read timeout=12, Android Authority HTTP 403, without the earlier gateway-auth marker. December 17's full run confirms useful image extraction is functioning again, with residual failures. Specific source of each remaining 403/timeout, reliable long-term network recovery, old edition repair and full URL rendering remain unproven. No SSL verification bypass, gateway bypass or metadata code patch was introduced for this incident. Normal browser Google access is not proof of unattended Python request access.

## Discovery Hunt — implemented and staged, not authorized for Linux deployment

Feature specification:
- Five sequential exploration missions, one participation per verified Knox employee ID; no campaign identifier and no numerical score.
- Welcome auto-offered once. Skip, Quit and completed states prevent future normal invitations. Playing can resume via compact tracker; no repeated welcome.
- Server-owned timing begins on Start and ends on mission completion or explicit Quit. Closing a browser alone cannot reliably stop it; it keeps running until completion/quit.
- Production visibility requires DISCOVERY_HUNT_ENABLED plus explicit timezone-aware DISCOVERY_HUNT_START_AT, exactly seven days. No launch date has been approved in this conversation; illustrative dates in docs are not activation authorization.
- Separate hunt SQLite storage under NEWS_RUNTIME_DIR/discovery_hunt, never part of intelligence replication. DEV replay uses discovery_hunt_dev.db and requires development environment, Knox development identity and explicit replay flag. Existing production SSO policy must remain unchanged.
- Missions: (1) save preferences and build personalized For You feed; (2) active Research visit; (3) ONE successful new Like OR ONE successful new Follow during that mission; (4) existing valid Knox share launch; (5) actual active Samsung News SRI-D internal visit. Share launch is not proof of message delivery.
- Preferences, personalized feed, Follow and Like progress are server hooks after authenticated product writes succeed. Direct client story_liked/story_followed hunt actions are rejected. Dislike, clearing a reaction, unchanged duplicate Like and failed writes do not qualify.
- Existing hunt participant rows remain compatible; no DB reset/schema migration is needed for the one-engagement requirement.

Implementation history:
1. a66825ec2b1bdcd20d320a3652f28ea9abb8aa37 — initial hunt implementation, backend and frontend integration.
2. 5df13435480eb48664f6af96f79b6b970fea903e — optional local artwork skin; no original PNGs committed.
3. b57bcff96226241c9dd3b7eb1c20bd0786f4af36 — new mission reopens large artwork; remove duplicate progress/counts; rounded artwork; retain Quit.
4. 9b2ff71104744c65af4681789deb690d76aa1372 — mission 3 one Like or Follow; two-second automatic popup delay; transparent borderless artwork frame and thin Quit footer.

Current UI:
- Artwork SQ01.png through SQ05.png map to missions 1–5; SQ06.png is completion.
- Whole artwork is a native clickable button, so clicking its embedded Start Mission area (or anywhere else on the image) minimizes it without awarding progress or resetting the timer.
- Each newly unlocked mission opens large automatically after 2000 ms. Welcome, first mission and completion also use this pause. Manual tracker reopen is immediate.
- Same-mission polling does not reopen the current question or restart the timeout. Superseding steps replace old pending popups; manual minimize/open, terminal state, expiry and component cleanup cancel obsolete automatic popups.
- No duplicate milestone strip, 1/5 counts or extra mission header. Compact tracker retains current mission name and elapsed time. Mission image keeps rounded corners; dialog background is transparent with no outer border/shadow. Quit block directly below has a 1px border. Error/retry and quit confirmation remain conditional.
- Completion image closes back to portal; elapsed time and existing leaderboard controls remain. Leaderboard is based on duration, not a numerical score.

Visual source separated from controller:
- news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx — clues and visual components.
- news-ui/src/sampark/discovery-hunt/discovery-hunt.css — isolated styling.
- news-ui/src/sampark/discovery-hunt/useDiscoveryHunt.js — controller, timing, reads and signals.
- news-ui/src/sampark/discovery-hunt/discoveryHuntApi.js — existing relative authenticated gateway transport.
- Backend service/router under news_scrapper/discovery_hunt; hooks in application.py and recommendation/router.py; see TECHAXIS_DISCOVERY_HUNT.md for the initial complete integration file set.

Restricted assets:
- Owner originals: C:\scrappyV3\assets\SQ01.png ... SQ06.png, approximately 6.7–10 MB each.
- Local Vite input: C:\scrappyV3\news-ui\src\sampark\discovery-hunt\artwork\ with those exact filenames.
- Ignored source/original paths; never force-add or upload these graphics. Build internally with actual PNGs present. Vite optional glob emits hashed normal assets; without PNGs the view uses text fallbacks.
- Owner will update local SQ03.png to match one Like/Follow. Source fallback text already updated. No new graphic has been supplied/viewed by the assistant.
- Actual proportions read from natural image size; no coordinate hitbox guessing. Exact artwork colour match, full portal build and final appearance remain for DEV validation.

Most recent DEV-only runtime copy set (not a complete initial feature installation):
- news_scrapper/discovery_hunt/service.py
- news_scrapper/recommendation/router.py
- the three DiscoveryHunt.jsx / useDiscoveryHunt.js / discovery-hunt.css frontend files.
Restart DEV Uvicorn for backend changes; npm run build in news-ui for a bundled frontend. No real .env replacement or DB reset. Previous DEV settings development + knox_development + development test Knox identity + enabled/replay true remain documented; do not copy these settings to Linux.

Verification at 9b2ff711:
- 14 focused backend tests passed: both engagement paths, duplicates, failed/rejected Like writes, ordering, legacy partial-follow rows, window/identity/replay/terminal behavior.
- Existing frontend gateway/identity API contract test passed.
- Temporary real React renderer harness exercised exact 2000ms delays, same-step reads, reaction refresh, manual open/minimize, cancellation and stale-response guards, plus all five view click/quit actions.
- JSX/CSS parsing passed. No claim of full portal production build, actual PNG visual testing or Linux/Sampark installation.
- Detailed design/activation notes are in TECHAXIS_DISCOVERY_HUNT.md.

## Samsung News / SRI-D content state and PDF repair

Owner says Linux already displays the leadership carousel, MD message and SRI-D stories copied from Windows business content. Earlier migration logs recorded a missing source PDF during snapshot validation; owner now wants to repair the attachment on an existing published story rather than create another story. Treat current Linux rendering as owner-reported; no live browser inspection performed here.

Verified Phoenix implementation:
- news_scrapper/internal_content/storage.py defines RUNTIME_DIR = NEWS_RUNTIME_DIR/internal_content.
- contributions.json envelope is {"version": 1, "items": {"record_id": {...}}}. Each record ID key and its id field must remain consistent. Originals and covers are separate files.
- Within internal_content: contributions.json; originals/; covers/; internal_notifications.json.
- A record may contain source_document with file (stored UUID-style basename), name (human-visible filename), type, size, page_count and extracted_characters.
- Example schema only: source_document = {"file":"stored-id.pdf","name":"Visible title.pdf","type":"application/pdf","size":12345,"page_count":1,"extracted_characters":0}. Example values are not real target values.
- GET /internal-content/{record_id}/document uses source_document.file under storage.ORIGINALS_DIR; source_document.name is the download label. The endpoint checks record visibility and existence, then serves the actual file. A Windows C:\... path or file:// URL is not a browser-accessible Linux attachment.
- A missing originals/<stored-name>.pdf explains the route's no-original-document 404 if other request/auth conditions succeed. Do not diagnose a gateway 401 as a missing disk file.
- The service's import_document creates a NEW record. Do not use it as an assumed replacement endpoint for a published story; there is no generic original-document replacement upload endpoint in the inspected router. Cover upload is separate.
- To restore a genuinely missing original for the existing published story: retain record ID, published status and existing source_document.file basename; place the supplied PDF in that runtime's originals directory under that exact basename. If replacing with a different PDF, align its label/type/size/page metadata as appropriate. Changing attached bytes does not regenerate the saved story body, summary or cover.
- Do not reset the story to draft, duplicate/import it or erase the contribution file to repair a missing attachment.
- The Linux runtime root is determined by the actual Linux configuration; last documented shared root is /data/AUTO/s.vineet/techaxis/releases/production/runtime/news_scrapper. Confirm the installed target before copying. Do not guess a backend/news_scrapper/runtime target when the configured shared runtime differs.
- Business content JSON, required cover files and original PDFs need a separate scoped Windows-to-Linux transfer. Preserve Linux notifications and all unrelated private/runtime stores. Do not transfer an entire worker runtime.

Owner's preparation plan (authorized, not claimed completed):
1. Back up and edit a Windows working copy of contribution JSON.
2. Remove chosen mock stories and update the intended MD title/message.
3. Repair the selected existing published story's original PDF.
4. Preview the cleaned content temporarily.
5. Install the approved content/media on Linux through a scoped transfer, after target/source selection and owner decision. No new Discovery Hunt deployment included.

Preview constraint: use an isolated DEV/test serving runtime with scheduler disabled and the intended JSON/media working copy. Do not launch the headless worker as a public HTTP portal, enable a second scheduler, weaken Linux SSO, or resurrect App_Portable production scheduling just for the preview. The existing DEV checkout is ahead of Linux and can contain staged Hunt UI, so DEV preview does not prove source equality with Linux.

## Current next step — install the uploaded App_Portable snapshot

Owner confirmed the cleaned page looks correct and explicitly requested this exact snapshot on Linux for Sampark. Source is now confirmed:
C:\App_Portable\backend\news_scrapper\runtime\internal_content\contributions.json.

Owner supplied the existing story attachment reference and was instructed to restore the PDF using that source_document contract. The page is owner-accepted; PDF restoration/open/render was not independently inspected. Selected published record is the existing AI code-migration story; the source_document stored basename is da32bf2795cd46c99a9082627297c029.pdf. No story reimport or ID change is required.

Actual terminal evidence at 19:09 IST:
- Package techaxis-srid-20261217_190903.zip, approximately 21 MB, uploaded successfully using password/keyboard-interactive SCP to s.vineet@107.108.92.189 home directory.
- SHA256: c275724bcede662bf0683ca6c5404c0842a2b6fa2094d9bf4ed524f1fae273cc.
- Windows package source is App_Portable (not the headless worker).
- Packet contains contributions.json and the existing covers/ and originals/ directories; notification and other employee stores were not included.
- Windows staging archive is under the user's TEMP directory. Linux file expected at ~/techaxis-srid-20261217_190903.zip.
- Upload is confirmed. Linux extraction/installation, restart and Sampark content verification are NOT yet confirmed.

Data-only installer prepared at deploy/linux/install_srid_snapshot.py:
- Requires the supplied archive SHA256 and the existing single standalone Uvicorn listener on 18080, correct production backend cwd/owner, application_server + sampark_sso, disabled Linux scheduler/pipeline and explicit configured runtime. Resolves the target from the installed backend configuration, never a guessed backend-local fallback.
- Reads no application modules/models. Stages and checks the packet before pausing the backend; rejects unexpected archive paths, links and ID mismatches; requires the selected story PDF if its record/reference is present. Other already-missing source media are reported as warnings to preserve the owner's source snapshot policy.
- Backs up only contribution JSON, media directories and old contributions.json.bak into production/backups/srid_content_<timestamp>_<suffix>/previous. Leaves internal_notifications.json and unrelated runtime content in place. Replaces instead of merging, so deleted mock stories cannot persist.
- Refreshes the JSON backup to the new snapshot rather than retaining an old fallback that could resurrect mock records.
- Captures the existing Uvicorn arguments/environment/cwd in memory, gracefully pauses that process, replaces content, and restarts the same command to a new backend_srid log. No .env changes, code deployment, intelligence DB copy, scheduler changes, gateway changes or Discovery Hunt deployment.
- Includes automatic restoration of the previous contribution components on an ordinary installation/startup error when the port is free. Backups remain if another backend appears or graceful stop cannot complete; it refuses broad kill/force-kill. This is an operational rollback, not a power-loss transaction across all files.
- Refuses a service-managed backend; if the live deployment has changed from the documented standalone launcher, inspect and use that manager rather than bypassing it.
- Five isolated fixture tests passed for exact replacement/private-state preservation, whole/partial rollback, bad SHA/missing selected PDF and unsafe ZIP; script compiles. Tests did not exercise the actual Linux listener, process restart or private source ZIP.

Issue the data-only installer with the known ZIP/hash. Wait for actual terminal result before marking installed. After its success, owner should hard-refresh Sampark and check the MD message, removed mock stories and the existing PDF. No frontend rebuild should be needed for business-data-only replacement; installed source compatibility and live cache behavior still require this browser observation. Do not deploy or build Phoenix application changes to Sampark/Linux as part of this repair.

## Suggested continuation prompt

Continue Samsung TechAXis on Phoenix. Read docs/TECHAXIS_LINUX_CONTENT_LAUNCH_HANDOFF_2026-12-17.md, docs/TECHAXIS_DISCOVERY_HUNT.md and the latest migration checkpoint first. Discovery Hunt through 9b2ff711 is staged only; do not deploy it. Current priority is cleaning already deployed Samsung News > SRI-D business content and restoring a PDF to an existing published contribution, preserving its ID and Linux-owned employee state. Use the recorded storage contract and latest verified December 17 corpus/sync evidence; do not restart the migration or repeat unrelated validations.

## 18 December — Download original PDF instead of opening browser viewer

Owner reports that the original opens in Adobe Reader but not the browser/internal PDF viewers. Treat this as a viewer/possibly enterprise protection compatibility issue; absence of a conventional PDF header in the earlier snapshot preflight is not definitive proof of a corrupt document if the approved desktop reader opens it. No document conversion or content repair is requested.

Current Phoenix source confirmed SriDDocumentModal opens an about:blank tab synchronously, adds inline=1 and makes a Range probe before navigating the browser viewer to the original. The established backend document route already uses FileResponse(filename=...), with default attachment disposition, and the same existing record visibility controls.

Frontend-only patch:
- news-ui/src/sampark/samsung-news/SriDDocumentModal.jsx now downloads the complete unchanged original with fetchWithTimeout, same-origin credentials and the established gateway/expected-principal handling. It uses a temporary Blob URL with an anchor download attribute and the original stored display filename. No new tab, inline request, Range probe, PDF parsing or re-encoding.
- Button label Download PDF (Download Document for a non-PDF source), Downloading state, duplicate-click guard, HTTP error notice and abort on close/record switch.
- news-ui/src/news-scrapper/components/modals/ArticleModal.jsx accepts optional documentActionLabel/documentDownloading presentation props, disables a busy download action and removes the misleading external-tab icon. Default label remains View Document for existing callers.
- No backend, PDF bytes, contribution JSON, media, SSO configuration, intelligence DB or Discovery Hunt changes.

Use only this targeted two-file patch in the Sampark team's currently deployed frontend and rebuild there. It is not authorization to ship the entire current Phoenix bundle, whose Discovery Hunt feature remains staged. No Linux backend restart is needed for this frontend-only change. Actual Sampark rollout and browser download are pending; desktop PDF opening follows employee/browser/OS settings and cannot be forced by the portal.

Verification: temporary React renderer exercised unchanged binary/protected-file byte preservation, original filename, gateway prefix/expected-principal header, no Range/inline/new-tab behavior, HTTP 404/401/500 errors, busy action, duplicate clicks, close cancellation, non-PDF label and shared button rendering. JSX parses. Full frontend build and live Sampark/Adobe workflow were not tested here.

Content-transfer incident since prior checkpoint:
- The original guarded installer stopped in prepare with "code-migration attachment is not a PDF" before any backend stop or live replacement.
- At owner's request, a simplified data copy was then issued using ZipFile.extractall, scoped backups under srid_copy_*, media folder replacement and JSON publication, without content/PDF checks. Owner subsequently reported missing images.
- A likely cause identified was Windows ZIP backslash member names not being normalized by that simplified extraction. This is a hypothesis, not archive inspection or proven live root cause.
- A media-only repair was issued to normalize member separators and restore cover/original basenames from the uploaded archive, plus recover missing media from the srid_copy_* backups. It preserves cleaned JSON and other employee stores. No terminal result or image recovery confirmation was supplied.
- Current record: owner is now discussing PDF downloads and reports Adobe can open the document. Do not infer a completed image-recovery check, full content parity or successful guarded installer execution from that statement.
