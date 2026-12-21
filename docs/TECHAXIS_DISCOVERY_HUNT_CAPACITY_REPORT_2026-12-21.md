# Samsung TechAXis — Discovery Hunt capacity test

**Test date:** 21 December 2026  
**Scope:** optimized Discovery Hunt backend candidate, measured on the target Linux server  
**Status:** tested in an isolated instance; production rollout pending when this report was published

## Team update (ready to share)

Quick update on the TechAXis Discovery Hunt stress test:

We simulated up to 900 people playing at the same time on the target Linux server, using the actual Hunt logic and a separate test database. The test began with 1,000 simulated completed participants and added new players in increments of 50. Each player went through all five missions, progress checks and the leaderboard, with only about two seconds between missions.

✅ All 850 simultaneous players successfully completed the Hunt at the highest error-free stage (13,600 successful requests, no errors).  
📊 Peak measured throughput: 275 requests per second at 600 simultaneous players.  
⚠️ At 900 players, 888 completed and 12 timed out; no backend crash was observed. Response times increase at high concurrency: 95% of requests at 850 completed within 8.91 seconds.

This is a deliberately compressed gameplay workload. In normal use, people will generally spend longer exploring each feature, spreading requests over time. Actual capacity may therefore differ. This test measures Hunt API and database capacity; it does not certify the full Sampark portal or more than 900 concurrent players. Real employee data and the live portal database were unaffected.

## What was tested?

A separate instance of the Hunt backend was started on the same Linux machine as the production backend. It used the deployed Hunt router, the optimized candidate service and a dedicated temporary database. Production traffic was not sent to the test process.

- One FastAPI/Uvicorn server process, on a private loopback port.
- A fresh synthetic SQLite database initially containing **1,000 completed participants**.
- New independent synthetic Knox identities, with cohorts of 50, 100, 150, and so on, up to a planned cap of 1,000.
- Each cohort began within a one-second launch window. Every participant opened the Hunt, started it, completed the five mission transitions, checked progress and retrieved their ranking. Each successful flow used **16 HTTP requests**.
- Thinking time between missions varied around two seconds. The test checked correct state progression and leaderboard identity, not just successful HTTP status.
- Participants accumulated across the stages to represent a growing leaderboard. The 800-player stage started with 7,000 existing synthetic completions; the 850-player stage started with 7,800 and the 900-player stage with 8,650.
- The ramp stopped at the first failed gameplay stage or transport error. Requests had a 15-second client timeout. The 950 and 1,000 stages were not reached.
- The real preference persistence, personalized feed generation, story follow persistence, share lookup and Sampark rendering/network gateway were not exercised; synthetic successful actions invoked the real Hunt progress hooks. No actual Knox messages were sent.

## Key findings

| Measure | Observed result |
|---|---:|
| Highest error-free simultaneous gameplay cohort | **850 players** |
| HTTP requests at that stage | 13,600/13,600 successful |
| Stage duration at 850 | 75.51 seconds |
| Highest measured throughput | **275.07 requests/second at 600 players** |
| First observed failure stage | 900 players |
| Completed at 900 | 888/900 (98.67%) |
| Timeouts at 900 | 12/900 players (1.33%) |
| Gameplay attempts across all stages | 8,550 |
| Successful gameplay flows across all stages | 8,538 (99.86%) |
| HTTP requests across all stages | 136,800 attempts; 136,788 HTTP 200; 12 transport timeouts |
| Highest stage meeting the proposed latency targets | 100 players (one round; 50 missed an endpoint target) |

**How to read these results:** 850 is the highest tested group to complete every mission without a request error; it is not a service-level guarantee for the production portal. At 850, 95% of requests completed within 8.91 seconds and 99% within 10.61 seconds. At 800, all 800 completed, with P95 7.20 seconds. The optimized backend remained functional at high load, but requests became noticeably slower. The first timeouts occurred at 900; this was a client timeout threshold, not evidence of a backend crash. At 100 players, P95 was 149.3 ms and P99 was 196.4 ms.

### Actual results (spreadsheet-style data)

All rows below come from the **current optimized Linux run only**. Latency is measured end to end by the loopback HTTP client in milliseconds. Throughput is attempted HTTP requests divided by stage duration. Each attempt returned HTTP 200 except the 12 transport timeouts at 900, where successful throughput was 161.74 req/s (attempted throughput 161.88 req/s). “Latency target met” requires aggregate and individual endpoint P95 no higher than 500 ms and aggregate P99 no higher than 2,000 ms, plus error-free completion. These are test acceptance targets, not an agreed production service-level promise.

| Concurrent players | Completed | HTTP attempts | Timeouts | Stage duration (s) | Throughput (req/s) | P50 (ms) | P95 (ms) | P99 (ms) | Max (ms) | Latency target met |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| 50 | 50/50 | 800 | 0 | 12.66 | 63.20 | 5.8 | 17.3 | 498.4 | 533.1 | No |
| 100 | 100/100 | 1600 | 0 | 12.55 | 127.48 | 6.8 | 149.3 | 196.4 | 205.3 | Yes |
| 150 | 150/150 | 2400 | 0 | 16.89 | 142.10 | 96.0 | 689.5 | 1915.8 | 2118.5 | No |
| 200 | 200/200 | 3200 | 0 | 16.65 | 192.22 | 102.5 | 691.4 | 899.6 | 935.5 | No |
| 250 | 250/250 | 4000 | 0 | 18.20 | 219.79 | 259.7 | 966.9 | 1236.7 | 1304.0 | No |
| 300 | 300/300 | 4800 | 0 | 20.08 | 239.04 | 383.7 | 1320.1 | 1609.5 | 1687.9 | No |
| 350 | 350/350 | 5600 | 0 | 23.11 | 242.36 | 544.8 | 1557.5 | 1906.0 | 1990.3 | No |
| 400 | 400/400 | 6400 | 0 | 28.16 | 227.27 | 837.4 | 1898.2 | 2277.4 | 2375.6 | No |
| 450 | 450/450 | 7200 | 0 | 33.38 | 215.67 | 1116.3 | 2199.4 | 2564.1 | 2877.7 | No |
| 500 | 500/500 | 8000 | 0 | 33.47 | 239.04 | 1151.7 | 1948.6 | 2298.7 | 2346.8 | No |
| 550 | 550/550 | 8800 | 0 | 32.24 | 272.96 | 969.4 | 1938.8 | 2285.2 | 2543.3 | No |
| 600 | 600/600 | 9600 | 0 | 34.90 | 275.07 | 1142.9 | 2139.1 | 2510.6 | 2658.9 | No |
| 650 | 650/650 | 10400 | 0 | 38.72 | 268.57 | 1198.4 | 3325.9 | 4163.1 | 4588.7 | No |
| 700 | 700/700 | 11200 | 0 | 41.76 | 268.20 | 1179.9 | 4247.4 | 4858.5 | 5026.5 | No |
| 750 | 750/750 | 12000 | 0 | 58.25 | 206.02 | 2206.3 | 5750.8 | 6737.7 | 7055.0 | No |
| 800 | 800/800 | 12800 | 0 | 63.39 | 201.92 | 2365.7 | 7196.3 | 8409.0 | 8632.0 | No |
| 850 | 850/850 | 13600 | 0 | 75.51 | 180.11 | 2755.3 | 8911.3 | 10611.5 | 11133.6 | No |
| 900 | 888/900 | 14400 | 12 | 88.95 | 161.88 | 3385.6 | 10503.8 | 14293.1 | 15002.0 | No |

### Metric glossary

- **Concurrent players:** independently progressing through the Hunt during the same test stage. This does not mean all requests arrive in the exact same millisecond.
- **Throughput:** how many HTTP requests the backend processes per second during a stage. It is not the number of players per second.
- **Latency:** time between a request and its response. P50 is the median; P95 and P99 mean 95% and 99% of requests finished within the stated time. Max is the slowest observed attempt.
- **Completion:** all five missions finished and the player appeared with the correct identity on the leaderboard.
- **Timeout:** the test client did not obtain a result before its 15-second request deadline. A timeout does not establish that the server process crashed.

## Interpretation and next steps

The results demonstrate that the optimized Hunt service can retain correct gameplay state during a compressed 850-player workload on the tested Linux host. Users in real gameplay usually read clues, browse and think for longer than two seconds; if request frequency per player is lower, a larger active population may be sustainable at the same aggregate request rate. However, traffic bursts, real product API work, browser/gateway traffic and other server activity could change the result. We have not measured or guaranteed 1,000+ active players or end-to-end Sampark capacity. A repeat with realistic think times and full staging traffic is needed for that claim.

At high concurrency the latency grows and throughput levels off. The leaderboard read path is a candidate for further optimization: at 900, endpoint P95 was 14.80 seconds. The current results support evaluating the optimized service for rollout, with existing participant data preserved and post-deployment monitoring. No production change was performed by this load test.

## Reproducibility

- Source: [isolated load runner](../scripts/stress_test_discovery_hunt.py), [optimized Hunt service](../news_scrapper/discovery_hunt/service.py).
- Candidate implementation commit: `c2b226428ba1a0224782f949df7a60799e53fb28`.
- Tested candidate byte SHA-256 recorded by runner: `7ffcd9661841fb5904f1eaf58d319b3f29960b3e0bb1eb926496a7e87f941433`.
- Run identifier: `run-20261221-161236-076c68`. Report and CSV were saved on the Linux test host. The figures above are transcribed from the operator-provided terminal output; the underlying raw files were not independently retrieved.
- Results are one run per level, using the same physical server as production with isolated process/storage. No production Hunt database was modified.
