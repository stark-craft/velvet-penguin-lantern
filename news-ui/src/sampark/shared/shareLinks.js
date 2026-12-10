import { frontendPath } from '../../shared/deployment.js';

export const MAX_RECIPIENTS = 20;
export const validShareId = value => typeof value==='string' && value.length===32 && /^[0-9a-f]{32}$/.test(value);
export const validKnoxId = value => typeof value==='string' && value.length<=128 && /^[A-Za-z0-9]/.test(value) && !/[^A-Za-z0-9._-]/.test(value);

export function articleShareUrl(origin, shareId) {
  if (!validShareId(shareId)) throw new Error('Article is not shareable.');
  const base = new URL(origin);
  if (!['http:','https:'].includes(base.protocol)) throw new Error('Unsupported portal address.');
  return new URL(frontendPath('/all-news?article='+shareId),base.origin).href;
}

export function knoxCommand(recipients) {
  if (!Array.isArray(recipients) || !recipients.length || recipients.length>MAX_RECIPIENTS)
    throw new Error('Select between 1 and 20 colleagues.');
  const ids = recipients.map(p=>p.id);
  if (!ids.every(validKnoxId) || new Set(ids.map(x=>x.toLowerCase())).size!==ids.length)
    throw new Error('Invalid or duplicate Knox ID.');
  return 'knoxim://'+ids.join(';');
}

// HTTP intranet pages do not always have navigator.clipboard. Use a visible
// input selection as a reliable manual fallback; never report false success.
export function copyArticleLink(input) {
  const value = input.value;
  input.focus();
  input.select();
  // Synchronous copy works on many managed HTTP intranets and preserves
  // user activation for Knox. If unavailable, try the secure Clipboard API.
  try { if (document.execCommand('copy')) return Promise.resolve(true); } catch {}
  if (globalThis.isSecureContext && navigator.clipboard?.writeText) {
    try { return navigator.clipboard.writeText(value).then(()=>true,()=>false); }
    catch {}
  }
  return Promise.resolve(false);
}
