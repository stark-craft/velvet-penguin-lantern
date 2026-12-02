// Pure timing model; no content of input events or browser history is captured.
export const HEARTBEAT_MS = 15000;
export const IDLE_MS = 60000;
const MAX_GAP_MS = 20000;

const SURFACES = Object.freeze({
  'for-you': 'for_you', 'all-news': 'all_news', 'samsung-news': 'samsung_news',
  research: 'research', following: 'following', hidden: 'hidden', history: 'history',
  search: 'search', create: 'create', voc: 'voc', review: 'review', approved: 'approved',
  gatekeeper: 'gatekeeper', sources: 'sources', scheduler: 'scheduler',
  analytics: 'analytics', access: 'access',
});
export function activitySurface(pathname) {
  const segment = String(pathname || '').split('/').filter(Boolean)[0] || '';
  return Object.hasOwn(SURFACES, segment) ? SURFACES[segment] : '';
}

export class ActiveTime {
  constructor({ now, surface = '', foreground = false, article = null, emit }) {
    this.emit = emit;
    this.surface = surface;
    this.foreground = foreground;
    this.article = article;
    this.lastSample = now;
    this.lastInteraction = now;
  }

  sample(now) {
    const start = this.lastSample;
    this.lastSample = now;
    // Do not infer activity across suspend, stalled timers or clock changes.
    if (!this.foreground || !this.surface || now <= start || now - start > MAX_GAP_MS) return;
    const activeEnd = Math.max(start, Math.min(now, this.lastInteraction + IDLE_MS));
    if (activeEnd > start) this.emit({
      start_ms: start, end_ms: activeEnd, state: 'active', surface: this.surface,
      ...(this.article || {}),
    });
    if (now > activeEnd) this.emit({
      start_ms: activeEnd, end_ms: now, state: 'idle', surface: this.surface,
    });
  }

  interact(now) {
    if (!this.foreground) return;
    if (now - this.lastInteraction >= IDLE_MS) this.sample(now);
    this.lastInteraction = now;
  }

  setForeground(now, value) {
    if (this.foreground === value) return;
    this.sample(now);
    this.foreground = value;
    if (value) this.lastInteraction = now;
  }

  setContext(now, surface, article) {
    const next = article || null;
    if (surface === this.surface && (next?.article_id || '') === (this.article?.article_id || '')
        && (next?.title || '') === (this.article?.title || '')) return;
    this.sample(now);
    this.surface = surface;
    this.article = next;
  }
}
