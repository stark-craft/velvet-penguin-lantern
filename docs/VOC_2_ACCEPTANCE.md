# Stage 6 — VOC 2.0
Employee feedback: type/category, subject, message, optional rating, receipt,
browser-owned history, reviewer responses and status. Reviewers use the inbox
icon in the header or Settings > Workspaces > VOC Review Inbox. The four main
news tabs and their page designs are unchanged. Team credits remain in the VOC
sidebar.

## Storage
A dedicated runtime/voc.db (SQLite WAL) replaces live voc_feedback.json writes.
Startup imports all surviving legacy records in a single transaction, once.
The JSON file stays untouched as an archival/rollback input. Previously
discarded records beyond the old 500-record cap cannot be recovered. Do not
delete the SQLite database or repeatedly re-import JSON. Malformed legacy JSON
fails closed with a 503 for VOC; the rest of TechScout can run. Repair the
source after backing it up and restart. No automatic ticket deletion/retention
policy is imposed; agree on corporate data retention before deployment.

Current ownership uses the existing signed browser identity, never an IP or
client-provided name. Legacy history is visible to an owner only on an exact
match of its previous pseudonym; unlinked records remain reviewer-only.
Browser identities and labels are not verified Knox/SSO identities.

## Access
Submit and My feedback require a signed browser, not administrator access.
The backend requires voc.review for ALL review list/detail/update routes.
The prior analytics.view fallback is intentionally removed. Full access IPs,
Director/Executive Control and explicit voc.review grants already work.
Optional .env: VOC_REVIEW_ALLOWED_IPS= (comma-separated exact reviewer IPs;
restart after changing). Prefer a narrow explicit grant rather than giving
users an executive key. No mandatory new environment setting.

## API and review
POST /voc (idempotent by signed owner + request_id), GET /voc/mine,
GET /voc/mine/{id}, GET /voc/review, GET /voc/review/{id},
POST /voc/{id}/status. Legacy status and submission clients remain supported,
but review results are now paginated, preview-only and restricted to voc.review.
Full feedback remains available in authorized ticket details.
Submitted -> Acknowledged -> In progress -> Resolved, with reopening allowed.
Category, type and priority are editable. Save review records changes without
closing; Resolve & close saves the draft and sets resolved in the same
transaction. Reopen feedback sets in_progress. A public resolution response is
optional. Assignment has been removed from the reviewer interface; existing
database fields and historical audit records remain intact for compatibility.
Reviewer changes are transactional and version checked; stale updates return
409. Internal notes remain reviewer-only. Public replies appear in My feedback.
No fabricated feedback metrics. SQLite activity telemetry records successful submission and
review action names, never the message or private notes.

## Acceptance
From project root:
    python -m unittest discover -s tests -p "test_voc_*.py" -v
    python -m unittest discover -s tests -p "test_activity_store.py" -v
    python -m unittest discover -s tests -p "test_analytics_*.py" -v
From news-ui: npm run build
Restart backend only when scheduler idle. Look for "[VOC] SQLite feedback store ready."
Verify old JSON count against imported records, submit a ticket, reload My
feedback, review from a separate authorized browser, acknowledge, then use
Resolve & close with a public reply and internal note. Verify the resolved
status and reply appear in My feedback. Reopen from the review details and
verify In progress. Confirm the assignment input and list label are absent. Confirm submitter sees public response
only, other ordinary browser receives 404 on ticket lookup, analytics-only
browser receives 403 on review endpoints, and revoked reviewer loses access.
Test retry after timeout, filters/paging, responsive layout, and production
embedded Python's SQLite support. Back up SQLite via online backup or stop the
backend before copying database files; WAL files may contain committed data.
