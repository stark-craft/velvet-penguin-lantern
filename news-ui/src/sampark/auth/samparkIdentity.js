// Single Sampark integration seam. The host may set this runtime object
// before mounting TechAXis. It is a display/routing hint, NOT a credential.
// Server-side gateway authentication remains mandatory.
export function samparkIdentityHint() {
  if (typeof window === 'undefined') return '';
  const value = window.__TECHAXIS_SAMPARK_IDENTITY__?.knoxId;
  return typeof value === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(value.trim())
    ? value.trim().toLowerCase() : '';
}
export function isKnoxMode(identityMode) {
  return identityMode === 'knox_development' || identityMode === 'sampark_sso';
}
export function verifyIdentityPair(profile, access) {
  if (!profile?.principal || profile.principal !== access?.principal) {
    throw new Error('Employee session changed. Reopen TechAXis from Sampark.');
  }
  if (isKnoxMode(profile.identity_mode)) {
    if (profile.identity_mode !== access.identity_mode || !profile.knox_id || profile.knox_id !== access.knox_id) {
      throw new Error('Employee identity could not be verified.');
    }
    const hint = samparkIdentityHint();
    if (hint && hint !== profile.knox_id) throw new Error('Sampark employee session does not match the verified identity.');
  }
  return profile;
}

// Document-lifetime binding is an anti-mixing guard, never authentication.
let verifiedPrincipal = '';
export function bindVerifiedPrincipal(profile) {
  if (isKnoxMode(profile?.identity_mode) && /^knox[0-9a-f]{64}$/.test(profile?.principal || '')) {
    if (verifiedPrincipal && verifiedPrincipal !== profile.principal) throw new Error('Employee session changed. Reload TechAXis.');
    verifiedPrincipal = profile.principal;
  }
}
export function expectedKnoxPrincipal() { return verifiedPrincipal; }

export function viewerStorageNamespace(principal = expectedKnoxPrincipal()) {
  const value = String(principal || '').trim();
  // The Knox prefix is common to every employee; truncating to 8 characters
  // would collapse identities into only 65,536 buckets.
  return /^knox[0-9a-f]{64}$/.test(value) ? value : value.length >= 8 ? value.slice(0,8) : 'anon';
}
export function settingsStorageKey() {
  const principal = expectedKnoxPrincipal();
  return principal ? 'sampark-shell-settings-v1:' + principal : 'sampark-shell-settings-v1';
}
