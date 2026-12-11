# Samsung TechAXis — Sampark integration

## Knox ID integration

The frontend Knox ID integration point is:

- `src/sampark/auth/samparkIdentity.js` — `samparkIdentityHint()` reads the optional Sampark identity hint from `window.__TECHAXIS_SAMPARK_IDENTITY__.knoxId`.
- `src/sampark/auth/SamparkAuthContext.jsx` — `SamparkAuthProvider` handles the verified employee identity and access permissions.

The browser identity hint is not authentication. No React source changes are required for the simplified Knox integration. The frontend continues to use the existing verified `sampark_sso` identity mode and backend profile response.

For the new `trusted_gateway` method, Sampark must authenticate each request server-side, remove all client-supplied identity headers (including any old timestamp and signature headers), and set exactly one `X-TechAXis-Knox-ID` header from the authenticated employee session before forwarding to Linux. No signing secret, timestamp or HMAC signature is required. Do not put the authentication header in browser JavaScript. Existing optional frontend consistency headers remain unchanged. Use the authenticated same-origin `/techaxis-api` gateway route and strip the prefix upstream.

Activation requires a verified dedicated gateway source, restricted protected ingress and Uvicorn `--no-proxy-headers` on Linux. The detailed contract and acceptance tests are in the separately supplied `TECHAXIS_KNOX_SSO_INTEGRATION.md`.

## Backend connection

- Linux upstream: `http://107.108.92.189:18080` (deployment in progress)
- Default API prefix: `/techaxis-api`
- Frontend mount and API prefix are configurable at build time through `VITE_TECHAXIS_UI_BASE` and `VITE_TECHAXIS_API_PREFIX` in `vite.config.js`.

## Build

```bash
npm ci
npm run build
```

Build output: `dist/`.
