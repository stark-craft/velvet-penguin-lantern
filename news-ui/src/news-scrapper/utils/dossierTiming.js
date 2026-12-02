import { useEffect } from 'react';

// Article portals publish their current context. No network requests here.
const entries = new Map();
const listeners = new Set();
export function currentDossier() {
  return Array.from(entries.values()).at(-1) || null;
}
function changed() { for (const fn of listeners) fn(currentDossier()); }
export function subscribeDossier(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
export function useDossierTiming(item, enabled = true) {
  const id = enabled ? String(item?.article_id || item?.article_key || item?.id ||
    item?.canonical_link || item?.link || item?.url || (item?.title ? 'title:' + item.title : '')) : '';
  const title = id ? String(item?.title || item?.label || '').slice(0, 256) : '';
  useEffect(() => {
    if (!id) return undefined;
    const token = Symbol();
    entries.set(token, { article_id: id.slice(0, 2000), title });
    changed();
    return () => { entries.delete(token); changed(); };
  }, [id, title]);
}
