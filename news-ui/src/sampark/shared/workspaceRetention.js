// Four fixed, lazily visited workspaces. State is browser-memory only.
export const NEWS_WORKSPACES = ['for-you', 'all-news', 'samsung-news'];
export const WORKSPACE_DATA_CHANGE = 'sense-workspace-data-change';

export function workspaceKey(pathname = '') {
  const path = String(pathname).toLowerCase().replace(/\/+$/, '');
  if (path === '/research' || path.startsWith('/research/')) return 'research';
  const key = path.slice(1);
  return NEWS_WORKSPACES.includes(key) ? key : null;
}

export function visitWorkspace(state, location) {
  const active = workspaceKey(location.pathname);
  const entries = { ...state.entries };
  if (active) {
    const prior = entries[active];
    const refresh = Boolean(prior?.dirty && state.active !== active);
    entries[active] = {
      location,
      revision: (prior?.revision || 0) + Number(refresh),
      dirty: refresh ? false : Boolean(prior?.dirty),
    };
  }
  return { active, location, entries };
}

export function invalidateWorkspaces(state, keys) {
  const entries = { ...state.entries };
  let changed = false;
  for (const key of keys) {
    if (entries[key] && !entries[key].dirty) {
      entries[key] = { ...entries[key], dirty: true };
      changed = true;
    }
  }
  return changed ? { ...state, entries } : state;
}

export function refreshWorkspace(state, key) {
  const prior = state.entries[key];
  if (!prior) return state;
  return { ...state, entries: {
    ...state.entries,
    [key]: { ...prior, revision: prior.revision + 1, dirty: false },
  } };
}

export function workspacesForMutation(url, method) {
  const path = String(url || '').split('?')[0];
  if (path.startsWith('/viewer/preferences') || path === '/viewer/personalization/reset') return ['for-you'];
  if (path.startsWith('/viewer/hidden') || path.startsWith('/briefing/')
    || path.startsWith('/not-interested') || path === '/region/correct') return NEWS_WORKSPACES;
  if (path.startsWith('/workflow/')) return ['all-news'];
  if (/^\/internal-content\/[^/]+\/(publish|archive|withdraw)$/.test(path)
    || (method === 'DELETE' && /^\/internal-content\/[^/]+$/.test(path))) return ['samsung-news'];
  return [];
}

export function workspaceScope(viewer, capabilities, role, privileged) {
  return JSON.stringify([
    String(viewer?.principal || ''),
    [...(capabilities || [])].sort(),
    String(role || ''),
    Boolean(privileged),
  ]);
}

export function briefingRevision(meta) {
  return meta?.filename && meta?.last_updated
    ? JSON.stringify([meta.filename, meta.last_updated, meta.count])
    : '';
}
