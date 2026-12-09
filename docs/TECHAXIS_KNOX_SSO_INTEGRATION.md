# TechAXis — Knox identity migration and Sampark integration contract

## Status and safety
This is a configurable Knox identity adapter, not a completed Samsung SSO integration. Sampark support must confirm the gateway contract and test against the actual SSO infrastructure. Existing installations stay in legacy mode until explicitly configured. No scheduler, news pipeline, recommendation algorithm, SQLite schema or retention changes. Do not delete old stores. IP/browser data cannot be reliably attributed to an employee; no automatic migration is performed.

## Local development (Windows)
Merge the following into the existing backend .env; do not replace the complete file.

```dotenv
NEWSSCRAPPER_ENV=development
TECHAXIS_IDENTITY_MODE=knox_development
TECHAXIS_DEV_KNOX_ID=a.b
TECHAXIS_ADMIN_KNOX_IDS=a.b
```

Replace a.b with your own authorized test Knox ID. All requests on this local development instance use that one configured ID. Restart the backend after editing; run Uvicorn on 127.0.0.1 and Vite on localhost. Never expose this instance or its Vite proxy to other devices. Do not deploy this override to the Linux host. To test isolation, stop the backend, change only TECHAXIS_DEV_KNOX_ID to a different dummy ID, restart and reload the browser. The second ID must have a separate feed, preferences, reactions, follows, activity, tickets, and research watchlist; it should not have admin access unless expressly configured.

## Production (requires support)
```dotenv
NEWSSCRAPPER_ENV=production
TECHAXIS_IDENTITY_MODE=sampark_sso
TECHAXIS_DEV_KNOX_ID=
TECHAXIS_ADMIN_KNOX_IDS=
TECHAXIS_SSO_ASSERTION_SECRET=
```

Populate the approved Knox bootstrap admins and a random shared server-only secret of at least 32 bytes via approved secret-management channel. No frontend .env, JavaScript, browser storage, or URL may contain the secret. Retain existing production settings required at startup. Other employees receive no elevated capabilities by default. Grant precise roles in Access Management using Knox IDs. Remove bootstrap admin entries in config and restart when appropriate; bootstrap grants cannot be revoked via the UI.

### Single frontend integration seam
File: news-ui/src/sampark/auth/samparkIdentity.js.
If Sampark already exposes the authenticated employee to JavaScript, support can provide this optional runtime hint before the app mounts:

```js
window.__TECHAXIS_SAMPARK_IDENTITY__ = { knoxId: authenticatedEmployee.knoxId };
```

Never hardcode one ID into a production build. This hint is forwarded on JSON/upload requests for consistency checking only. It does NOT authenticate anyone. The frontend obtains authoritative identity from GET /viewer/profile and checks it against GET /access-control/capabilities. A change of account requires full document reload; Sampark should dispose/reload the old iframe/page on logout or account switch (or dispatch techaxis:sampark-identity-changed). Do not reuse a mounted document between employees.

### Proposed server-side gateway contract
Sampark support must authenticate the employee on every upstream request (including navigations, APIs, downloads, upload and streaming routes). Serve TechAXis through the authenticated same-origin reverse proxy. The gateway removes client-supplied X-TechAXis-Knox-ID, X-TechAXis-SSO-Timestamp and X-TechAXis-SSO-Signature headers and generates fresh values after SSO verification:

| Header | Value |
| --- | --- |
| X-TechAXis-Knox-ID | Authenticated canonical employee Knox ID, case-insensitive |
| X-TechAXis-SSO-Timestamp | Current UTC Unix seconds, ten decimal digits |
| X-TechAXis-SSO-Signature | Lowercase hex HMAC-SHA256 over the UTF-8 string below |

Message: `techaxis-sso-v1\n<normalized-lowercase-knox-id>\n<timestamp>` (actual LF separators, no trailing LF). Use the shared server-only secret. See assertion_signature in news_scrapper/recommendation/knox_identity.py. Timestamp must be within 60 seconds of backend clock. TLS, upstream network isolation, strict header sanitization, clock synchronization, secret rotation and gateway CSRF protection are required. Never log/return assertion headers or make the signer callable with a browser-supplied identity. The assertion is replayable within its short lifetime if stolen; do not expose it to clients. The app also rejects cross-site mutations and mismatched optional frontend hints or expected-principal headers. These client fields are never credentials. If Sampark uses a different verified token mechanism, adapt resolve_knox_id to their actual contract instead of issuing untrusted raw IDs.

No legacy cookies, role keys, IP allowlist, or arbitrary Knox header may authenticate/authorize in Knox mode. Direct requests without verified assertions fail closed (401). Existing direct /status probes and operational scripts must go through an approved authenticated gateway or have a separate approved health-check solution; do not weaken authentication for convenience.

## Identity storage and history
The canonical internal principal is knox + SHA256(lowercase normalized Knox ID); this separates legacy hash/cookie namespaces and avoids the existing filename sanitizer collisions. SQLite uses the existing browser-key columns for storage compatibility, now fed the employee principal. The current analytics report includes registered Knox accounts and keeps old IP/device and browser event counts in the Legacy tab, not in employee totals. Historical intervals are retained under existing retention but not reconstructed or reassigned. Authorized user directory labels show Knox IDs; local dev labels are explicitly distinct from verified SSO. Existing profile data, preferences, access records, feedback, follow/read histories and watchlists remain untouched under their old keys. Knox mode requires the unified/default corpus, no IP audience routing. IP may still exist in operational logs/proxy/security mechanisms. No employee identity is derived from IP.

## Verification and cutover
- Back up runtime JSON and SQLite stores and current deployment. Test using a separate development runtime; do not edit production data.
- Run python -m unittest discover -s tests -p "test_knox_identity.py" -v and test_analytics_reporting.py, existing access/VOC/recommendation/engagement tests.
- Run node --test tests/sampark-knox-identity.test.js and npm run build in news-ui.
- Confirm same Knox across devices/networks, different Knox on same IP, permission grants, denied direct requests, missing/expired/forged headers, account switch, privacy settings, VOC and analytics. Confirm Sampark shell, search, archive, research, exports, notifications and workflow publishing through actual gateway.
- Keep production in legacy mode until support verifies the contract and the approved change window begins. Rollback means explicitly restoring TECHAXIS_IDENTITY_MODE=legacy and restarting, not merging the two identities.
