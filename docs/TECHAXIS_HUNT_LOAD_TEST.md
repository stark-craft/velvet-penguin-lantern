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
