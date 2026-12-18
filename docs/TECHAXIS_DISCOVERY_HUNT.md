# Samsung TechAXis — The Great Discovery Hunt

## Latest staged update — Settings leaderboard, Knox labels and SQ06

Owner requested a Settings View leaderboard button, clearer leaderboard/completion presentation, verified Knox IDs instead of Explorer/directory names, and making SQ06's whole-image click open the leaderboard.

Root cause confirmed: participants already stores normalized verified knox_id; leaderboard router was replacing it using optional EMPLOYEE_DIRECTORY.search and falling back to Explorer rank. Removed that lookup. API now emits knox_id and compatibility name=knox_id directly from stored rows. Identity still comes from resolve_knox_id on the authenticated Sampark gateway request, never from a user-supplied display-name/Knox JSON field. Existing and future participants use the same stored IDs. No DB migration, reset, extra name column, demo seeding or launch-window change needed. Existing start/end timestamps produce duration_ms; progress/status metadata remains necessary.

During the active Hunt window, any authenticated employee can now READ the board, including before finishing/skipped participants. Only completed participants appear in ranks. Top10 plus current ranked employee outside top10 remains. No row for an unranked viewer; UI explains how to join. This is the intentional access expansion for the requested Settings entry. Untrusted/unauthenticated requests remain denied. After expiry Settings hides the entry and the dedicated board view expires using server timing.

Frontend: new shared HuntLeaderboard.jsx used by /discovery-leaderboard route in SamparkApp and SQ06 completion modal. Settings shows View leaderboard while authenticated Hunt availability is true, using a read-only state call (never claims/reoffers an invitation). Existing settings close/cancel behavior retained. SQ06 click and its button both open the shared leaderboard; back returns to completion, Return to TechAXis remains separately available. Completion time/rank now use larger two-column cards and show resolved Knox ID. Shared board has navy header, light readable table, rank/time summary, top3 rank accents, green YOU row, loading/empty/error/expiry/refresh/back states. No new UI package or route outside the existing SPA.

Runtime files for THIS incremental update:
- news_scrapper/discovery_hunt/service.py
- news_scrapper/discovery_hunt/router.py
- news-ui/src/sampark/SamparkApp.jsx
- news-ui/src/sampark/SamparkSettingsModal.jsx
- news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx
- news-ui/src/sampark/discovery-hunt/HuntLeaderboard.jsx (NEW)
- news-ui/src/sampark/discovery-hunt/discovery-hunt.css

Deploy backend pair before new UI; compatibility name already contains Knox ID for the prior UI. Rebuild/integrate the five frontend files through Sampark team. Preserve current .env, production participation DB and fixed Dec18 14:31:15 IST start/Dec25 expiry. Do NOT rerun the previous six-file installer for this small patch: it forces Hunt disabled and could revert new files. No Traxon/sync/media/artwork changes. No deployment of this patch has been performed by assistant.

Verification: 16 focused backend tests passed, including verified-ID labels, authenticated unranked read, rejected untrusted peer, and ignoring a browser-supplied impersonation identity on Start. Temporary real React renderer checked top10+rank15, Knox ID/own row highlighting, unranked state, expiry, navigation back, SQ06 click opening the shared board and returning to completion. All edited JSX/CSS parses. Full portal/Vite build, Settings browser interaction and actual Sampark deployment remain pending.


Launch-only, one-time, five-mission onboarding. No score, campaign ID, scheduler changes, or new network service. Frontend and backend feature modules are isolated; the FastAPI application uses the current Sampark Knox authentication and /viewer gateway. Feature disabled by default.

## User flow

An authenticated employee receives one atomic invitation per Knox ID, across tabs/devices. Start stamps server UTC time; Skip permanently dismisses. If the welcome is closed without a decision (browser closed), it is not auto-displayed again. A playing employee can minimize the hunt artwork or reopen the portal: the tracker resumes without a new welcome. Each newly unlocked mission automatically reopens its large artwork once after a two-second pause; repeated reads within that mission respect the minimized state and do not restart the delay. Timer continues until the final discovery or explicit Quit; browser closures cannot reliably be distinguished from temporary suspension. Quit is permanent. The final discovery stops the timer automatically, awards the Explorer title, and opens a one-time completion/leaderboard view. Completed/skipped/quit employees see no hunt UI on subsequent loads, except development-only replay.

Clues use the owner's wording, with mission three updated to one Like or Follow at the owner's request; parenthesized implementation answers are not shown. Missions are sequential:
1. Save preferences via the successful preference completion endpoint, then successfully build the configured/learned personalized feed (not starter/paused).
2. Visit the active Research route.
3. Like or Follow one news story during this mission. New successful /viewer/reactions Like writes and /viewer/saved Follow writes call backend-only hooks after storage succeeds. Existing reactions/follows, duplicate Like requests, Dislike, clearing a reaction, failed writes and client-supplied hunt events do not complete it. A new Follow retains a hashed story identity; a Like does not need a follow record. Existing participants and legacy follow rows remain compatible without a DB reset; an in-progress participant can perform either action to advance.
4. Launch the existing Knox sharing action using a valid, accessible shared article. It is a launch request, not a delivery receipt; no recipients or message contents collected.
5. Visit the real active Samsung News SRI-D internal channel (not a hidden retained workspace).

Navigation and Knox launch are authenticated client UI signals, not independent proofs of user intent/delivery. This is onboarding recognition, not a high-stakes anti-cheat competition. Preferences, personalized feed, successful Likes and successful Follows are recorded by server hooks, not client-supplied completion values. All transitions and timestamps are server-owned. Leaderboard ranks completed explorers by elapsed time; no raw Knox IDs exposed; existing employee directory display names if available, otherwise anonymous Explorer labels.

## Production activation — one week

Deploy backend files to Linux's existing backend tree and build/deploy the normal Sampark frontend through the existing approved release procedure. The API is under /viewer/discovery-hunt (existing gateway prefix and same-origin request helper, no new gateway credentials). Do not change Traxon worker, reverse gates, intelligence synchronization, or existing identity/trusted-peer policy. Feature files are passive when disabled. Enable on Linux only, with the approved start date including timezone, for example (illustrative proposed Dec 18 launch, not independently confirmed):

    DISCOVERY_HUNT_ENABLED=true
    DISCOVERY_HUNT_START_AT=2026-12-18T00:00:00+05:30
    DISCOVERY_HUNT_DEV_REPLAY=false

The backend computes exactly seven days from the start instant (example: expires Dec 25 at 00:00 IST). Before start, at/after expiry, or invalid/missing start, all public hunt UI and mutations are disabled; the leaderboard disappears too. Open tabs hide the feature at the server-provided deadline. No scheduled cleanup process needed. Records remain available for authorized recognition/export. Set DISCOVERY_HUNT_ENABLED=false as an emergency disable switch, then perform normal controlled app config reload if required. Existing DB is preserved. Do not delete state to repeat a live hunt.

Dedicated path: NEWS_RUNTIME_DIR/discovery_hunt/discovery_hunt.db. With existing Linux runtime override, this is under the Linux application runtime/news_scrapper directory, **not** inside intelligence_store. DB is created lazily on eligible use. Never copy it from Traxon or to GitHub. The participants table keys on normalized verified Knox ID; columns include offered/start/end timestamps, status, progress step, preferences action timestamp, monotonic revision. Separate followed table has at most five hashed article identities per participant. No score or campaign columns. Use the existing protected runtime directory permissions. After expiry an authorized operator can open it read-only and select completed rows ordered by ended_at-started_at for recognition; do not publicly distribute the raw IDs or DB.

## Windows DEV repeated testing (no production restriction bypass)

Copy the changed/new files in this commit to identical relative paths inside C:\scrappyV3 (or current DEV repo). Back up the DEV .env first. Keep production environment and live databases untouched. Add/update the following in the **DEV backend .env only**:

    NEWSSCRAPPER_ENV=development
    TECHAXIS_IDENTITY_MODE=knox_development
    TECHAXIS_DEV_KNOX_ID=discovery.test
    DISCOVERY_HUNT_ENABLED=true
    DISCOVERY_HUNT_DEV_REPLAY=true

Use a dedicated dummy DEV ID or your existing DEV test ID. Keep other settings unchanged. Start/restart only DEV backend through the normal dev workflow, listening on loopback (for example uvicorn main:app --host 127.0.0.1 --port 8000 --no-proxy-headers). Run npm run dev in news-ui, open local Sampark UI at http://localhost:5173/. The current production SSO build must not be weakened. Replay is permitted only in NEWSSCRAPPER_ENV=development + TECHAXIS_IDENTITY_MODE=knox_development (existing identity verification requires loopback) with both hunt flags true. It bypasses the launch-window date only in this mode and uses discovery_hunt_dev.db instead of the real DB.

After Skip, Quit, or finishing and dismissing the completion dialog, click **Replay Discovery Hunt (DEV)** in the bottom-right corner. This resets just the test user's hunt record and retained follow digests; existing DEV preferences, Likes and real Follow selections are not reset. Save preferences again, then Like or Follow one story during mission three. Use a story not already liked/followed, or clear the old selection before performing a new Like/Follow. No database deletion or code edits are needed. For testing the exact real window/one-time behavior, turn replay off; the production-style gate specifically requires sampark_sso. Do not fake production credentials or change production SSO. If a valid localhost Knox development user is unavailable, correct only DEV .env and local server.

## Owner-supplied design handoff

Only news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx and discovery-hunt.css control the visual presentation/clue text. Design team can replace these without touching the useDiscoveryHunt.js controller or discoveryHuntApi.js transport/event contract. Preserve component props, the controller return contract, button actions, accessible dialog semantics, and existing five exact clues. No global UI CSS changes and no new UI dependency.

## Included files / required deployment

Backend:
- main.py (router inclusion)
- news_scrapper/application.py (one best-effort successful Follow hook)
- news_scrapper/recommendation/router.py (successful preference and personalized feed hooks)
- news_scrapper/discovery_hunt/__init__.py, service.py, router.py (new)
- .env.example (documentation only; don't replace actual .env)

Frontend:
- news-ui/src/sampark/SamparkApp.jsx (mount outside retained workspaces)
- news-ui/src/sampark/samsung-news/SamsungNewsPage.jsx (active SRI-D signal)
- news-ui/src/sampark/shared/ArticleShareDialog.jsx (Knox launch signal)
- news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx, discovery-hunt.css, useDiscoveryHunt.js, discoveryHuntApi.js (new)

Tests: tests/test_discovery_hunt.py, news-ui/tests/discovery-hunt.test.js.
Run targeted tests with python -m unittest discover -s tests -p test_discovery_hunt.py -v; in news-ui, node --test tests/discovery-hunt.test.js and npm run build when dependencies are installed. Full production launch test: first visit through genuine Knox, Skip survives reload, start/resume across routes, one Like or one Follow incl duplicate/failed writes, share launch, actual SRI-D internal, completion and timer, no second popup, independent different Knox, after expiry no UI, disabled/missing config safe, optional API failure doesn't log employee out. Check gateway/Knox path and UI on actual DEV and Sampark before activation. No production deployment is performed by this commit.

## 17 December — Design team's local artwork skin (no assets in GitHub)

Owner confirmed SQ01.png–SQ05.png are the five mission graphics and SQ06.png is the completion graphic. Copy these six existing restricted PNGs from the authorized DEV machine's C:\scrappyV3\assets into news-ui/src/sampark/discovery-hunt/artwork/. The artwork folder and the original root six PNGs are gitignored. Do not upload them, add them forcibly, or send them to an external service. Vite's optional URL-only glob emits the images into its standard hashed assets directory when present in the local source at build time; the protected Sampark frontend bundle must be built internally with all six files present. Source-only builds work with text fallbacks, not with the design team's images. Asset dimensions are read through the browser's naturalWidth/naturalHeight; preserve aspect ratio and fit in the viewport. No assumed pixel hitboxes, crop, or stretching. The welcome modal keeps the two real Start/Skip controls. After Begin, the current artwork opens after a two-second pause as a centered modal with rounded artwork and no outer frame. The native whole-artwork button minimizes the mission without completing it or altering timing; Escape also minimizes. Only Quit hunt remains below the mission artwork in normal operation, with error/retry and quit confirmation shown when needed. Mission artwork supplies its own labels and progress: no extra mission header, counters or milestone strip are rendered. The compact tracker shows the current clue name and elapsed time and reopens the current image on click. Every newly unlocked mission automatically reopens the large artwork once after two seconds; same-step polling does not restart the delay or reopen it. Welcome and completion auto-popups use the same delay; manually reopening the tracker remains immediate. SQ06 is clickable to return to the portal; elapsed time and the real leaderboard/Return controls remain outside its artwork, without a duplicate completed-missions count. No changes to server/database/API, feature window, event detection, or dev replay. Original art not viewed; exact color match, embedded labels and real DEV visual/build verification remain pending. Navy UI uses a chosen dark-blue approximation.


## 17 December — Reopen each clue and simplify the artwork frame

Owner requested that each newly unlocked mission reopen the large artwork, that clicking its embedded Start Mission area minimize it again, and that redundant milestone/counter UI be removed. The frontend controller now expands only on an accepted playing-to-playing step increase. The existing revision guard rejects stale responses; same-step refreshes and partial follow updates keep the user's minimized choice. Completion still opens on the existing completed transition. The visual view retains a full-artwork native button, rounds both the dialog and image corners, removes duplicate progress from the large and compact views, and preserves Quit hunt and its confirmation. No server writes, timing rules, one-time participation, expiry, or replay permissions changed.

For an existing DEV installation, replace only these three files from Phoenix:
- news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx
- news-ui/src/sampark/discovery-hunt/discovery-hunt.css
- news-ui/src/sampark/discovery-hunt/useDiscoveryHunt.js

Keep all six local PNGs in the ignored artwork folder. Vite normally applies these changes automatically; refresh the browser. Rebuild the frontend if testing the bundle served by FastAPI. No backend restart or DB reset is needed. Existing DEV replay remains available.

Verification: a temporary React 18 renderer harness exercised start, all four mission advances, minimizing each mission, same-step polling, partial-progress updates, stale-response rejection, and one-time completion dismissal. All five mission views exercised the whole-artwork minimize action and confirmed only Quit hunt below the artwork; the real quit command and simplified tracker were also checked. The existing frontend gateway/identity contract test passed, and JSX/CSS parsed successfully. This is component/controller verification, not a full portal build or visual verification of the owner's restricted PNGs.


## 17 December — One Like or Follow, two-second popups, transparent artwork frame

Latest owner requirements supersede the former five-Follow target and immediate popups. Mission three now advances after one successful new Like OR one successful new Follow while mission three is active. The Like hook runs only after the existing reaction and viewer writes succeed, using the server-resolved article identifier and the verified request identity. No changes to the reaction quota, consensus training policy, or existing Like counts. Direct story_liked/story_followed hunt requests remain rejected. Dislike, neutral, duplicate unchanged Likes and failed requests cannot award this mission. No schema migration or DB deletion is needed. The source fallback clue and accessible artwork description now say one Like or Follow. The owner will replace the local SQ03.png with the updated design; the filename and ignored artwork path stay the same.

All automatic popups (welcome, first mission, new mission and completion) wait 2000 ms. Same-step refreshes do not restart the timeout. A newer step replaces an older pending popup. Manual reopen/minimize cancels a pending automatic popup and acts immediately. Quit, skip, unavailability, expiry, replay and component cleanup prevent an obsolete popup from appearing; the scheduled callback also checks the current status, step and start timestamp before showing anything. The existing successful-reaction synchronization event triggers a fresh server read so the Like action does not wait for the six-second polling interval.

The artwork dialog has a transparent background, no border and no outer shadow. Image and image-button corners remain rounded, preserving the source artwork. Only the separate Quit hunt block immediately below a mission image has a thin 1px border. Error/retry and quit confirmation are retained when needed. No extra mission header, progress strip or counters are reintroduced.

DEV deployment for this revision — copy these five runtime files from Phoenix:
- news_scrapper/discovery_hunt/service.py
- news_scrapper/recommendation/router.py
- news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx
- news-ui/src/sampark/discovery-hunt/useDiscoveryHunt.js
- news-ui/src/sampark/discovery-hunt/discovery-hunt.css

Restart DEV Uvicorn after copying the two Python files. Build news-ui with npm run build for the FastAPI-served frontend, or let the running Vite dev server refresh. Replace C:\scrappyV3\news-ui\src\sampark\discovery-hunt\artwork\SQ03.png when the new graphic is ready, and rebuild if serving the bundled frontend. No .env change is required; keep the existing DEV replay settings. No production/Linux/worker deployment is performed here.

Validation: all 14 focused backend tests passed, including either engagement path, order, duplicate/failed Like writes, old partial-follow rows, identity boundaries, expiry and replay. A temporary real React renderer harness verified the full 2000ms delay, same-step polling, successful reaction refresh, manual open/minimize, cancellation on quit/unavailability/expiry/unmount and stale snapshot guards. All five mission views retained the image click and quit actions. The existing frontend API contract test and JSX/CSS parsing passed. Full portal production-build and appearance checks with the restricted PNG artwork remain for DEV; the artwork was not uploaded or viewed here.

## 18 December — Seven images, connected action bars and personal leaderboard rank

SQ00 is the new welcome artwork: the whole image starts the hunt via the existing server command; Skip quiz remains below it and preserves permanent dismissal. SQ01–SQ05 remain mission images, SQ06 completion. Welcome is immediate upon the authenticated invitation response; mission/first-mission/completion automatic transitions now wait 1000ms. Existing one-time invitation, expiry, replay, timer and one Like OR Follow requirement remain.

The artwork uses 100% image width with automatic proportional height and scroll for short viewports. Footer shares exactly the same border-box width and touches the image without margins. Warm amber Skip/Quit controls and centered contrasting quit-confirmation buttons improve visibility. Source PNGs were not viewed; final pixel appearance is for DEV review.

Completion fetches current position without showing a numeric score. View top explorers opens a separate leaderboard view; server SQL ranks all completed participants deterministically by duration, end timestamp and employee identifier, returns top 10 plus current employee when outside, without duplicates. Current employee is highlighted with YOU and a rank panel. Only completed employees can access the board, as before; API does not expose raw employee IDs.

Copy runtime files: DiscoveryHunt.jsx, discovery-hunt.css, useDiscoveryHunt.js, news_scrapper/discovery_hunt/service.py and router.py. Copy the two scripts under scripts/. Update .gitignore to include SQ00 and the local revised-artwork source folder. Keep restricted images out of GitHub. scripts/copy_discovery_hunt_artwork.ps1 takes PNGs from C:\\scrappyV3\\assets\\discovery-hunt-revised by default and normalizes SQ00–SQ06 (including spaced/zero-padded names such as SQ 002) into the ignored Vite artwork folder. Exactly one PNG per screen is expected; ambiguous duplicates are not guessed.

scripts/seed_discovery_hunt_dev.py adds nine clearly named discovery.demo.01–09 completed participants to discovery_hunt_dev.db only. Requires the DEV Knox replay settings and an already initialized DEV store, never opens production hunt DB. --remove deletes these nine identities only. Real participant progress is untouched. To see your own outside-top-10 rank, more than ten completed participants are needed; nine demos plus one real test employee show ten rows.

Checks: Python compilation, controller syntax, JSX parsing, focused hunt tests and SQL top-10/outside-rank fixtures. Full Vite build, actual artwork and live browser verification remain pending. No Linux/Sampark deployment performed.

## 18 December — Adjustable panel width, gap and solid blue
CSS-only refinement requested by owner: action panels use solid bright dark royal blue #172f96, no background image/gradient/shadow. Three custom properties at the end of discovery-hunt.css control panel inset (6px per side, selected as a small initial narrowing), overlap (0px: zero CSS gap), and color. Increase inset to narrow more; set 0px for the full PNG canvas width. Positive overlap can cover transparent bottom padding already inside the original PNG; CSS margins cannot remove pixels embedded in the file. The PNGs have not been inspected, so exact visible-edge matching still needs DEV adjustment. Only the stylesheet needs replacing/rebuilding for this revision. No backend or Linux deployment.

## 18 December — Owner-supplied artwork alignment values

Owner reports local adjustment for transparent PNG padding: --dh-panel-inset: 18px; --dh-panel-overlap: 21px; --dh-panel-color: #040c2e. Saved these exact values as the stylesheet defaults, superseding the earlier 6px/0px/#172f96 choices. No other layout or behavior changes; no deployment performed.
