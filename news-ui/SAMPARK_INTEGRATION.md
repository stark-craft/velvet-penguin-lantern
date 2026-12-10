# Samsung TechAXis — Sampark integration

## Knox ID integration

The frontend Knox ID integration point is:

- `src/sampark/auth/samparkIdentity.js` — `samparkIdentityHint()` reads the optional Sampark identity hint from `window.__TECHAXIS_SAMPARK_IDENTITY__.knoxId`.
- `src/sampark/auth/SamparkAuthContext.jsx` — `SamparkAuthProvider` handles the verified employee identity and access permissions.

These are the relevant files for any Sampark-specific identity integration changes. The browser identity hint is not authentication; the authoritative Knox ID comes from the authenticated backend through the Sampark gateway. The detailed authentication contract is in the separately supplied `TECHAXIS_KNOX_SSO_INTEGRATION.md`.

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
