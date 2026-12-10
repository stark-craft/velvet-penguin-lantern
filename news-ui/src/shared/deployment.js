// Shared deployment contract. The gateway prefix is independent of the SPA mount.
export function normalizeMount(value = '') {
  const path = String(value ?? '').trim().replace(/\/+$/, '');
  if (!path) return '';
  if (!/^\/[A-Za-z0-9._~-]+(?:\/[A-Za-z0-9._~-]+)*$/.test(path)
      || path.split('/').some(part => part === '.' || part === '..')) {
    throw new Error('TechAXis mount/prefix must be a same-origin absolute path.');
  }
  return path;
}

export const API_PREFIX = normalizeMount(
  typeof __TECHAXIS_API_PREFIX__ === 'undefined' ? '' : __TECHAXIS_API_PREFIX__
);
export const UI_BASE = normalizeMount(import.meta.env?.BASE_URL || '/');
export const LEGACY_ROUTE = '/quartz-vault-7e91c2';
export const REQUIRE_SAMPARK_SSO = typeof __TECHAXIS_REQUIRE_SSO__ !== 'undefined'
  && __TECHAXIS_REQUIRE_SSO__;

// Call only for known backend requests, not frontend navigation or static assets.
export function apiUrl(path, prefix = API_PREFIX) {
  if (typeof path !== 'string' || !/^\/(?![\/\\])/.test(path)) return path;
  const base = normalizeMount(prefix);
  if (!base || path === base || path.startsWith(base + '/') || path.startsWith(base + '?')) return path;
  return base + path;
}

// Server-owned content URLs are distinct from Vite /assets and external media.
export function contentUrl(path, prefix = API_PREFIX) {
  if (typeof path !== 'string') return path;
  return /^\/internal-content(?:\/|$)/.test(path) ? apiUrl(path, prefix) : path;
}

export function frontendPath(path = '/', base = UI_BASE) {
  if (typeof path !== 'string' || !/^\/(?![\/\\])/.test(path)) throw new Error('Invalid frontend route.');
  return normalizeMount(base) + path;
}

export function retiredSamparkPath(pathname, base = UI_BASE) {
  const mount = normalizeMount(base);
  if (mount && pathname !== mount && !pathname.startsWith(mount + '/')) return null;
  const relative = pathname.slice(mount.length) || '/';
  if (!/^\/sampark(?:\/|$)/.test(relative)) return null;
  const next = relative.slice('/sampark'.length);
  return frontendPath(!next || next === '/index.html' ? '/' : next, mount);
}

export function isSamparkPresentation() {
  return typeof document !== 'undefined' && document.documentElement.dataset.presentation === 'sampark';
}
