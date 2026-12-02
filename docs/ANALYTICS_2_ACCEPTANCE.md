# Analytics 2.0 — deployment and acceptance

This update keeps legacy JSON tracking and recommendation training separate from the new SQLite reports. Existing analytics.db is upgraded automatically; do not delete it.

## Development acceptance

From the project root in the Python environment:

    python -m unittest discover -s tests -p "test_activity_store.py" -v
    python -m unittest discover -s tests -p "test_analytics_*.py" -v

From news-ui:

    node --test tests/activeTime.test.js tests/analyticsFormat.test.js
    npm run build

Restart the backend only when the scheduler is idle. Verify that the Analytics SQLite store is ready. Refresh the deployed frontend.

## Access

analytics.view permits aggregate reporting. Individual browser activity requires analytics.view AND analytics.users.view. The latter is deliberately excluded from full-access IP defaults, network grants and temporary role sessions; an authorized access.manage administrator can assign it to a signed principal in Access Management (Edit current browser grant is available for the current browser). Labels are administrator-assigned or self-reported, not verified employee identities. Individual report reads are logged best-effort. The legacy /analytics endpoint only returns individual/device detail to holders of both capabilities.

## Acceptance checks

- Overview: today, 7 days, 30 days and a valid custom range; all dates in IST; zero data and denied access states.
- Active time: use two workspaces, open an article for 25 seconds and close it; leave the app focused without interaction for more than 60 seconds; then switch away. Confirm active, idle and dossier durations.
- Two tabs: use overlapping intervals from the same browser; total active time must not exceed the union. Different signed identities remain separate.
- Users: grant individual permission explicitly, verify filtering/pagination, select one viewer and inspect timeline, reading and sessions. Revoke permission and verify both individual endpoints return 403.
- Content: like/dislike/remove reaction, follow/unfollow, open source, search with history on and off, export and contribution operations. No raw search text, feedback text or document contents in analytics.
- Navigation: switch Samsung channel, region, market and business desk; verify counts. Research source visits and watchlist changes.
- Verify no new scheduler or recommendation requests from timing. Today reports refresh every 30 seconds when visible; wider ranges are manual.
- Load-test at expected concurrency before production rollout. Reports are bounded to retained 30 calendar days; telemetry is batched and uses indexes. Raw interval rows may overlap; reports deduplicate them. Sessions are derived from intervals, not persisted as separate session rows.

## Caveats

Active time is estimated from foreground focus and activity, not actual reading comprehension or employee productivity. Browser identity cannot identify a person reliably without SSO. Historical duration cannot be reconstructed. Network interruption can drop telemetry. Article identifiers may differ across surfaces, so content totals may contain aliases. The dashboard's For You signals are observed counts, not a validated conversion funnel. Use appropriate organizational privacy notices and authorized access before collecting employee activity. Do not use the metrics as an employee performance score.
