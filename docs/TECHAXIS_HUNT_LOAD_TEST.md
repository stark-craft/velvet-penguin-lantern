# Discovery Hunt capacity test — 21 December 2026

Use `scripts/stress_test_discovery_hunt.py` to measure the deployed Hunt code on
Linux without using the live database, restarting the portal, or creating fake
employees in the live leaderboard. The runner creates a uniquely named directory
under `~/techaxis-hunt-loadtests`, a fresh SQLite database and a single Uvicorn
process bound only to 127.0.0.1 on an automatically allocated port. It reads the
actual deployed Hunt router/service, Knox normalization/signed assertion
verification and limiter. The production .env, web application, and real corpus
are not loaded. The test-only preference/feed/follow hooks use the real Hunt
record_best_effort function; product work and shared article lookup are synthetic.
The test uses an ephemeral signing key, not production credentials. Test-only
routes/modules exist in the isolated process; never deploy this as an application
entrypoint. The process is terminated when the runner finishes or is interrupted.

## Running on the target Linux server

Copy the script from local Windows source to the Linux home directory, for example:

```powershell
scp C:\scrappyV3\scripts\stress_test_discovery_hunt.py s.vineet@107.108.92.189:~/
```

Use the existing backend virtual environment (Python 3.9+; FastAPI and Uvicorn
already supplied by the deployment). Start with a small ramp when portal traffic
is low. This is isolated but shares the same host CPU, memory and disk:

```bash
/data/AUTO/s.vineet/techaxis/venv/bin/python -B ~/stress_test_discovery_hunt.py \
  --backend /data/AUTO/s.vineet/techaxis/releases/production/backend \
  --levels 25,50,100,200,400 --think-seconds 2 --seed-completed 1000
```

Each level starts independent synthetic players within one second. Each player
opens the invitation, starts, executes all five mission transitions, polls
progress between steps and reads the leaderboard. Think times are jittered around
two seconds, with no retries on errors. The database accumulates synthetic
completions across levels and starts with 1000 completed synthetic participants.
The report includes total completed flows, request count, throughput, HTTP status
counts, p50/p95/p99/max latency, per-endpoint p95 and errors. A stage passes only
if every flow completes, all HTTP responses are 200, aggregate and endpoint p95
are at most 500 ms, and aggregate p99 is at most 2 seconds. Stop at the first
failed stage. These are proposed engineering acceptance targets, not previously
agreed SLAs. `--rounds 3` repeats fresh cohorts at each level; all rounds must pass
for the level to count. Use repeated rounds to confirm a candidate limit.
If all levels pass, the upper limit is still unknown. Increase gradually during
an approved low-traffic period, e.g. 400,600,800. Ctrl+C stops the isolated test.

`report.json` and `server.log` paths are printed. Only synthetic data is written.
The test creates no production backups or changes and uses no production port.
Its result represents concurrent Hunt gameplay API/database load at the stated
pace, not real end-to-end Sampark capacity. SSO uses signed synthetic assertions
rather than the production trusted gateway; the browser, external gateway,
real preference persistence/For You generation, article fetch, rendering,
images and actual Knox sharing are outside scope. Host resource contention and
load generation on the same machine can affect the result. A longer staged test
of the entire platform with dedicated test identities and isolated runtime is
needed for an end-to-end capacity claim. Do not test synthetic flows against
production identity endpoints or the live Hunt DB.

## Local verification

Smoke runs on the chat environment (not the production server): 3 and 10 players
passed; 25 and 50 players with 1000 seeded completions and 0.3 second think time
passed. At 50: 50 complete, 800 HTTP 200 responses, p95 54.3 ms, p99 78.1 ms.
The first target Linux attempt stopped at argument validation because the original runner required Python 3.11. Replaced asyncio.timeout with asyncio.wait_for; the updated client supports Python 3.9+ syntax/APIs. A 5-player smoke run after this change completed 80 successful requests on Python 3.12. Actual target run remains pending. Do not treat smoke numbers as the
capacity of TechAXis production.

## Target Linux baseline — 21 December 2026 (observed output)

The Python compatibility fix was applied to the uploaded script and the isolated
Linux test ran successfully. Single Uvicorn process, 1000 seeded completions,
2-second jittered think time, one fresh cohort per level, 16 requests per player.

| Concurrent players | Completed | HTTP 200 | Requests/s | p50 ms | p95 ms | p99 ms | Max ms | Acceptance |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 25 | 25 | 400 | 32.33 | 6.2 | 16.9 | 43.7 | 48.7 | Pass |
| 50 | 50 | 800 | 65.27 | 5.6 | 24.1 | 92.6 | 443.6 | Pass |
| 100 | 100 | 1600 | 125.48 | 4.7 | 47.5 | 1088.9 | 1642.0 | Pass |
| 200 | 200 | 3200 | 208.78 | 24.7 | 630.1 | 1239.9 | 2544.6 | Fail (latency only) |

Across all stages: 375/375 completed, 6000/6000 HTTP 200 responses, zero errors.
The 200-player stage lasted 15.33 seconds and missed the proposed 500 ms p95
threshold. Endpoint p95 at 200: offer 745.3 ms, test hook 738.0, state 639.3,
leaderboard 540.3, action 293.5. The 400-player stage was not attempted. Largest
passing stage is 100, not a hard server limit. 200 users completed despite the
latency miss. The test is a short isolated Hunt workload, not end-to-end Sampark.
The existing HuntStore.transaction uses BEGIN IMMEDIATE and schema checks even
for state/leaderboard reads; SQLite writer contention is a plausible contributor,
not yet established by profiling. Threadpool scheduling/disk/CPU could also play
a part. No code tuning made based solely on this run.

Report on Linux: ~/techaxis-hunt-loadtests/run-20261221-154518-10baed/report.json.
Next suggested test: --levels 100,125,150,175,200 --rounds 3 with the same think
time and seed to locate and repeat the latency knee. Run during low traffic.
No live database/backend changes were required for the test.

## Error-limit ramp (21 December 2026)

The user wants to find the first operational failure rather than stop at the
latency target. Use the updated runner with --stop-on error and 50-player
increments. Default latency-based mode remains unchanged. At each level all
requests and players must still succeed to be classified as reliable; p95/p99
acceptance is reported separately. HTTP failures, client timeouts, or bad Hunt
progress stop the ramp after the affected cohort finishes. Report both largest
passing stage (latency SLA) and largest error-free stage. Record attempted and
successful requests/sec, p50/p95/p99/max and per-endpoint p95; JSON and CSV are
saved after each round. The runner raises its own descriptor soft limit when
necessary within the existing hard limit; it does not change OS or production
service settings. Smoke tested with error-mode cohorts of 5 and 10 and CSV with
2 players. Actual Linux error-limit run pending.

Suggested first run (during a low-traffic window):

```bash
/data/AUTO/s.vineet/techaxis/venv/bin/python -B \
  ~/hunt_stress_test/stress_test_discovery_hunt.py \
  --backend /data/AUTO/s.vineet/techaxis/releases/production/backend \
  --levels "$(seq -s, 50 50 1000)" --stop-on error --think-seconds 2 --seed-completed 1000
````

The limit is the first observed failing workload under this specific test pattern,
not a universal break point or proof of server crash. If the cap passes, the
actual limit is still unknown. A process-local file descriptor limit or load
generator exhaustion may also be the cause of failures; inspect logs before
attribution. Although it uses separate storage and loopback port, the server
and client share CPU/disk/memory with the live portal; use low traffic and stop
with Ctrl+C if production performance degrades. No production code/db changes.

## Linux operational failure ramp — 21 December 2026 (observed)

Updated --stop-on error runner, 50 increments, 2 sec think, 1000 seed, one round.

| Players | Completed | HTTP 200 | RPS | P50 ms | P95 ms | P99 ms | Max ms | Reliable | Latency pass |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 50 | 50 | 800 | 63.87 | 6.3 | 18.4 | 31.3 | 73.3 | Yes | Yes |
| 100 | 100 | 1600 | 123.56 | 8.7 | 113.8 | 540.0 | 1043.7 | Yes | Yes |
| 150 | 150 | 2400 | 170.0 | 14.1 | 352.0 | 972.2 | 2050.4 | Yes | No |
| 200 | 200 | 3200 | 187.53 | 92.4 | 906.4 | 1679.3 | 3070.5 | Yes | No |
| 250 | 249 | 3995 | 205.35 | 243.9 | 1170.3 | 2249.4 | 5315.4 | No | No |

750 players across stages, 749 complete; 11995 HTTP responses all 200. At 250,
one player experienced Progress mismatch at step 3 (follow mission). No HTTP
failure or process crash observed. Largest error-free stage 200; first observed
flow failure 250 (0.4% of players in that cohort); largest latency-passing 100.
150 missed per-endpoint p95 even though aggregate p95 was 352 ms (offer 781.5,
test hook 501.8). Throughput growth slows sharply above 150. At 250 p95 by route:
offer 1498.5, action 1277.2, state 1137.6, test hook 1111.8, leaderboard 417.2 ms.

HuntStore uses BEGIN IMMEDIATE for reads as well as writes; busy_timeout 5000 ms.
record_best_effort catches/logs exceptions without propagating them. A 5315 ms
maximum and a dropped step-3 follow hook are consistent with lock-related
OperationalError, but this is an inference, not proven. Check isolated log for
'Discovery hunt progress write failed' or SQLite errors before optimizing:

```bash
grep -Ei 'progress write failed|database is locked|operationalerror|traceback' \
  ~/techaxis-hunt-loadtests/run-20261221-155329-2a82e5/server.log
```

Report: ~/techaxis-hunt-loadtests/run-20261221-155329-2a82e5/report.json and
report.csv. No more load needed to establish this first failure. Proposed next
work: split read/write transactions, initialize schema once, WAL, examine
leaderboard/read performance, and ensure transient hook errors do not silently
lose progress. Test improvements in an isolated instance with deployed-equivalent
code before any production rollout. No production code change yet. The load
shape is intentionally compressed and not full Sampark capacity.

## Candidate database optimization — 21 December 2026 (not deployed)

The user inspected the isolated 250-player failure log and reported:
`Discovery hunt progress write failed: OperationalError`. This confirms an
SQLite operational error in the best-effort progress hook; the previous log
omits the exact reason. The observed timing and write-only transaction design
make lock contention a strong hypothesis, not an exact proof.

Candidate changes, only news_scrapper/discovery_hunt/service.py for runtime:
- Cache a HuntStore per resolved database path in the process. Schema initializes
  once per store with a lock and WAL activation; no repeated CREATE TABLE per request.
- Keep one connection per operation with foreign keys, 5s busy timeout and FULL
  synchronization. Separate query-only deferred read snapshots for state and
  leaderboard from serialized writes. In-process writer queue avoids simultaneous
  threads racing for BEGIN IMMEDIATE; SQLite still enforces cross-process locks.
- Preserve identity, timer, rollback, existing schema/rows and all mission rules.
- Safe diagnostic classification distinguishes SQLite busy/locked from other
  operational failures without logging user details. Best-effort hook still does
  not fail the underlying product request; this is contention mitigation, not a
  guarantee against all dropped events or external failures.

WAL changes only the Hunt DB journal mode when this service initializes; it
requires WAL-compatible local filesystem. Do not deploy until isolated target
benchmark succeeds. Existing participants remain compatible, no reset needed.
If eventually rolling back the code, old service supports the unchanged schema
and can read WAL DB. Follow existing backup/restart procedure; do not discard WAL
sidecars or restore stale DB snapshots just to roll back code.

The load runner adds --hunt-service <candidate_service.py> to pin and load a
candidate in the isolated subprocess. Records variant and SHA-256 in report.
Deployed source is not overwritten; all other modules reference real deployed
code and all state remains synthetic. The runner without option is still the
baseline. Copy candidate service.py (rename candidate_service.py) and the new
runner to ~/hunt_stress_test, then run:

```bash
/data/AUTO/s.vineet/techaxis/venv/bin/python -B \
  ~/hunt_stress_test/stress_test_discovery_hunt.py \
  --backend /data/AUTO/s.vineet/techaxis/releases/production/backend \
  --hunt-service ~/hunt_stress_test/candidate_service.py \
  --levels "$(seq -s, 50 50 1000)" --stop-on error --think-seconds 2 --seed-completed 1000
````

19 local Hunt tests passed (new tests: read snapshot concurrent with live writer,
query-only enforcement, 80 independent concurrent complete flows). Same local
host/runner, one round at each level, 0.3s think time, seed 1000, 100/250/400,
old and candidate both 750/750 complete; comparison:

| Players | Old RPS | Candidate RPS | Old p95 ms | Candidate p95 ms | Old p99 ms | Candidate p99 ms |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 505.17 | 511.55 | 63.8 | 52.5 | 123.7 | 84.2 |
| 250 | 699.56 | 930.63 | 339.9 | 192.7 | 871.9 | 217.2 |
| 400 | 728.56 | 999.27 | 531.9 | 363.0 | 1138.0 | 382.8 |

Candidate 400 max 455.6ms vs old 2863.7ms; candidate passed all latency criteria,
old missed at 400. This is local smoke/experiment, not a production capacity
result; only target Linux comparison with identical load can estimate improvement.
No production files, DB or process changed. Await target result.

## Optimized candidate target Linux result — 21 December 2026 (observed)

User ran candidate service (SHA256 reported
7ffcd9661841fb5904f1eaf58d319b3f29960b3e0bb1eb926496a7e87f941433), same
50-player increments, two-second think time, 1000 seeded completed rows, one
round, stop-on error. Test ran to first failure at 900. Table from user output:

| Concurrent | Completed | RPS | p50 ms | p95 ms | p99 ms | Max ms | Reliable | Latency pass |
|---:|---:|---:|---:|---:|---:|---:|---|---|
| 50 | 50 | 63.20 | 5.8 | 17.3 | 498.4 | 533.1 | Yes | No |
| 100 | 100 | 127.48 | 6.8 | 149.3 | 196.4 | 205.3 | Yes | Yes |
| 150 | 150 | 142.10 | 96.0 | 689.5 | 1915.8 | 2118.5 | Yes | No |
| 200 | 200 | 192.22 | 102.5 | 691.4 | 899.6 | 935.5 | Yes | No |
| 250 | 250 | 219.79 | 259.7 | 966.9 | 1236.7 | 1304.0 | Yes | No |
| 300 | 300 | 239.04 | 383.7 | 1320.1 | 1609.5 | 1687.9 | Yes | No |
| 350 | 350 | 242.36 | 544.8 | 1557.5 | 1906.0 | 1990.3 | Yes | No |
| 400 | 400 | 227.27 | 837.4 | 1898.2 | 2277.4 | 2375.6 | Yes | No |
| 450 | 450 | 215.67 | 1116.3 | 2199.4 | 2564.1 | 2877.7 | Yes | No |
| 500 | 500 | 239.04 | 1151.7 | 1948.6 | 2298.7 | 2346.8 | Yes | No |
| 550 | 550 | 272.96 | 969.4 | 1938.8 | 2285.2 | 2543.3 | Yes | No |
| 600 | 600 | 275.07 | 1142.9 | 2139.1 | 2510.6 | 2658.9 | Yes | No |
| 650 | 650 | 268.57 | 1198.4 | 3325.9 | 4163.1 | 4588.7 | Yes | No |
| 700 | 700 | 268.20 | 1179.9 | 4247.4 | 4858.5 | 5026.5 | Yes | No |
| 750 | 750 | 206.02 | 2206.3 | 5750.8 | 6737.7 | 7055.0 | Yes | No |
| 800 | 800 | 201.92 | 2365.7 | 7196.3 | 8409.0 | 8632.0 | Yes | No |
| 850 | 850 | 180.11 | 2755.3 | 8911.3 | 10611.5 | 11133.6 | Yes | No |
| 900 | 888 | 161.88 | 3385.6 | 10503.8 | 14293.1 | 15002.0 | No | No |

8550 synthetic player flows attempted, 8538 completed; 136800 request attempts,
136788 HTTP 200, 12 transport timeouts. No lost step-3 progress was reported.
At 900, 12/900 timed out (1.33%), client threshold 15 seconds. No server crash
observed. 850 largest error-free stage vs 200 before (4.25x observed), first
failure stage 900 vs 250 (3.6x). Maximum measured throughput 275.07 req/s at
600, versus 205.35 old run at 250 (old ramp stopped there so not theoretical peak).
At matched 250: 250/250 vs 249/250, RPS 219.79 vs 205.35, p95 966.9 vs 1170.3,
p99 1236.7 vs 2249.4, max 1304 vs 5315.4. Largest latency passing stage still
100; 50 candidate missed offer p95 (514.3ms), although aggregate p95 17.3ms;
one round only and test host background load may vary. 150 candidate slower on
aggregate than old 150; don't claim uniform speed improvement. This is reliability
improvement under test load, not 850 comfortable simultaneous portal users.

Leaderboard endpoint p95 rises from 60.2 ms at 200 and 100.1 at 250 to 2576.7 at
600, 8535.8 at 800 and 14798.1 at 900; the current window ranking query scans
and ranks all completed participants on each request. The database accumulates
completions across stages, with 8650 seeded/prior completions entering the
900-player stage (1000 + sum(50..850)). Query growth, threadpool queueing and
shared hardware contention are plausible causes. No endpoint attribution for
individual timeouts from aggregate report. Next candidate optimization could
use indexed top-10 and indexed personal rank with deterministic ordering,
then repeat an isolated target benchmark, optionally fixed seed per stage for
capacity-vs-data-size separation. No need to continue increasing load beyond
observed 900 failure. No production deployment yet; preserve existing DB.

Linux report: ~/techaxis-hunt-loadtests/run-20261221-161236-076c68/report.json
and report.csv. The temporary process ended automatically. Synthetic DB remains
for analysis; reports can be retained and only isolated DB cleaned later.

## Production rollout note (pending)

Shareable current-only results in [TECHAXIS_DISCOVERY_HUNT_CAPACITY_REPORT_2026-12-21.md](TECHAXIS_DISCOVERY_HUNT_CAPACITY_REPORT_2026-12-21.md). User plans to copy the candidate into DEV and Linux production. Only `news_scrapper/discovery_hunt/service.py` is a runtime change. Keep the exact tested candidate already on Linux; verify its reported file SHA-256 before a guarded copy. Back up existing service.py, stop the existing backend gracefully, atomically replace the file, start with identical cwd/argv/environment and port. Preserve .env, dates, participant rows and other databases. SQLite has no separate server; no DB restart/delete/import required. WAL is enabled when the candidate initializes the Hunt store. Old code remains compatible with WAL and the unchanged schema; code-only rollback should retain all player progress. Never remove WAL sidecars or restore older DB snapshots merely for code rollback. If startup fails, restore backed-up service.py and relaunch existing backend settings. Test-run database cleanup is separate and only after the run is finished. Production remains unchanged by this report.
