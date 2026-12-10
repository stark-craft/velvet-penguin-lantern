# Samsung TechAXis — Sampark frontend handoff

## Build

Use a supported Node.js LTS compatible with the lockfile. In news-ui:
 
~~~bash
npm ci
npm test
npm run build
~~~

Production build defaults: UI mount /, API gateway prefix /techaxis-api. Set VITE_TECHAXIS_UI_BASE and VITE_TECHAXIS_API_PREFIX in the build environment (same-origin path only) if Sampark needs different paths. For example, if the UI is mounted at /tools/techaxis/ and the gateway at /techaxis-api/, build with those values. The UI mount and API prefix must not overlap such that API routing captures the UI. Vite emits static assets relative to the configured base. The default build produces dist/index.html plus assets; publish the contents of dist, not source or node_modules. Do not place credentials in VITE_* or browser JavaScript.

Development: npm run dev uses existing localhost backend proxy on port 8000 and allows the local backend identity mode. Open / for TechAXis; the previous Sense.AI presentation is development-only at /quartz-vault-7e91c2. It is not a secret or authorization mechanism. Old /sampark bookmarks on the new host normalize to the root presentation, preserving path, query and fragment, when the SPA fallback reaches the root entry. The already-deployed IP portal is not modified by this source change.

## Gateway contract (support confirmation required)

Host the UI behind authenticated Sampark at the agreed mount path. Route requests matching the agreed API prefix to the private Linux TechAXis backend; strip the prefix exactly once before forwarding. The proposed default prefix is /techaxis-api (not a deployed endpoint). Do not proxy directly to Windows. The Linux address/port and ingress must be agreed separately; the browser must never call a hardcoded host.

- Gateway routes API prefix first; do not send API errors to the SPA fallback. Serve static UI assets at the configured base, then use index.html as the fallback for browser deep links (including old /sampark bookmarks if same-origin and applicable). UI routes /for-you, /voc, /scheduler, /analytics and /history must not collide with API routes.
- Preserve method, query, JSON, multipart, range requests, binary files and downloads, streaming responses, status codes and content types. Disable buffering for streams; agree upload size and appropriate timeout limits. API-owned /internal-content cover/document URLs use the API prefix. Vite /assets are static assets; external media are not rewritten.
- Verify the employee session on every upstream request, including images and browser downloads. Preserve appropriate same-origin cookie/session behavior and CSRF protections. Do not cache private employee responses in shared gateway caches. Strip spoofable authentication headers.
- Production UI requires identity_mode=sampark_sso from the verified backend. Browser-provided Knox hints are not credentials. The existing optional runtime seam in src/sampark/auth/samparkIdentity.js is window.__TECHAXIS_SAMPARK_IDENTITY__ = { knoxId: authenticatedEmployee.knoxId }; set before mount if available. Authoritative identity comes from /viewer/profile and /access-control/capabilities. Reload/dispose the document on logout/account switch.
- Server-side assertion signing (or another mutually agreed verified token scheme) follows docs/TECHAXIS_KNOX_SSO_INTEGRATION.md supplied separately. Do not put signing secret in this folder or issue signed assertions from browser JS.

## Acceptance

Confirm actual mount/prefix and SSO scheme with support. Test navigation/deep links, authenticated profile/capabilities, same employee across devices, different employees on same IP, account switch, missing/forged assertions, share links, document images/PDFs, uploads, exports and streams through gateway. Linux backend setup and live synchronization are parallel work; this frontend handoff does not certify those systems. No production release until actual gateway and backend are verified.

Share source, package-lock.json, build configuration, this file and the Knox contract; exclude node_modules, private .env files, logs, credentials and user data. Include dist only if requested. Standalone FastAPI serving of this production build needs separate gateway/prefix handling; do not replace the old portable frontend with it.
