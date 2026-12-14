import { contentUrl } from '../shared/deployment.js';
// Thin API wrappers. In dev, vite proxies these paths to the backend.
import { getFingerprint, getSessionId } from './utils/session.js';
import { samparkIdentityHint, expectedKnoxPrincipal } from '../sampark/auth/samparkIdentity.js';
import { beginReactionWrite, endReactionWrite, publishReactionUpdate } from './utils/reactionSync.js';
import {
  DEFAULT_REQUEST_TIMEOUT_MS,
  UPLOAD_REQUEST_TIMEOUT_MS,
  fetchWithTimeout,
} from '../shared/api/requestTimeout.js';

// Always use same-origin API paths. Vite proxies these paths during local
// development, while the production bundle is served by the same FastAPI app
// that owns the endpoints. Baking localhost or a machine name into the bundle
// would make a copied Windows build call the viewer's own PC instead.
const BASE = '';
const GET_CACHE = new Map();
const GET_IN_FLIGHT = new Map();

function selectedProfileOverride() {
  if (typeof window === 'undefined') return '';
  const developerSwitcherEnabled = import.meta.env.DEV
    && String(import.meta.env.VITE_ENABLE_PROFILE_SWITCHER || '').toLowerCase() === 'true';
  if (!developerSwitcherEnabled) return '';
  const value = localStorage.getItem('news-profile-override');
  return value === 'broadcast' || value === 'default' ? value : '';
}

// Same-request coalescing for idempotent GET reads only. Simultaneous mounts
// (including StrictMode replay) share one network request; mutations are never
// coalesced. Scoped to this browser session (one signed viewer at a time).
// A mutation epoch guards the read caches: a GET that began before a
// successful mutation resolves must not repopulate caches with pre-mutation
// data. Aborting one waiter's shared read never cancels the underlying request
// for other waiters (see abortableSharedPromise's race).
const JSON_IN_FLIGHT = new Map();
let mutationEpoch = 0;

// Read-only queries and telemetry do not invalidate product-data caches.
const CACHE_NEUTRAL_POSTS = new Set([
  '/viewer/reactions/query', '/track', '/viewer/recommendation-events',
  '/insight', '/translation/korean', '/translation/warmup',
]);

export function clearApiReadCache() {
  mutationEpoch += 1;
  GET_CACHE.clear();
  GET_IN_FLIGHT.clear();
  JSON_IN_FLIGHT.clear();
}

function notifyDataChange(url, method) {
  if (method === 'GET' || (method === 'POST' && CACHE_NEUTRAL_POSTS.has(url.split('?')[0]))) return;
  clearApiReadCache();
  if (typeof window !== 'undefined' && typeof CustomEvent !== 'undefined') {
    window.dispatchEvent(new CustomEvent('sense-workspace-data-change', { detail: { url, method } }));
  }
}

async function jsonFetch(url, opts = {}) {
  const profileOverride = selectedProfileOverride();
  const knoxHint = samparkIdentityHint();
  const { timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS, coalesce = true, ...fetchOptions } = opts;
  const method = String(fetchOptions.method || 'GET').toUpperCase();
  // Coalesce key includes the resolved profile override and explicit headers
  // so different principals/overrides never share one request. Caller abort
  // signals are intentionally excluded: one caller aborting its wait must not
  // cancel the shared underlying request for other callers.
  const { signal: callerSignal, ...sharedOptions } = fetchOptions;
  const cacheKey = method === 'GET' && coalesce
    ? `${method} ${url} ${profileOverride} ${knoxHint} ${JSON.stringify(sharedOptions.headers || {})}`
    : '';
  if (cacheKey && JSON_IN_FLIGHT.has(cacheKey)) {
    return abortableSharedPromise(JSON_IN_FLIGHT.get(cacheKey).promise, callerSignal);
  }
  const epochAtStart = mutationEpoch;
  const request = (async () => {
    const res = await fetchWithTimeout(BASE + url, {
      ...sharedOptions,
      headers: {
        'Content-Type': 'application/json',
        ...(profileOverride ? { 'X-Sense-Profile': profileOverride } : {}),
        ...(knoxHint ? { 'X-TechAXis-Knox-Hint': knoxHint } : {}),
        ...(sharedOptions.headers || {}),
      },
    }, timeoutMs);
    const body = await readApiResponse(res);
    notifyDataChange(url, method);
    return body;
  })();
  if (cacheKey) {
    JSON_IN_FLIGHT.set(cacheKey, { promise: request, epoch: epochAtStart });
    // Cleanup detaches only this exact promise and drops its abort listener,
    // so a newer same-key request is never removed and settled callers leak
    // no listeners. The wrapper below (not this await) is what each caller
    // receives, so aborting settles that caller immediately.
    request.then(
      () => { if (JSON_IN_FLIGHT.get(cacheKey)?.promise === request) JSON_IN_FLIGHT.delete(cacheKey); },
      () => { if (JSON_IN_FLIGHT.get(cacheKey)?.promise === request) JSON_IN_FLIGHT.delete(cacheKey); },
    );
    return abortableSharedPromise(request, callerSignal);
  }
  return request;
}

function abortableSharedPromise(promise, signal) {
  if (!signal) return promise;
  if (signal.aborted) return Promise.reject(new DOMException('Request aborted', 'AbortError'));
  let onAbort;
  const aborter = new Promise((_, reject) => {
    onAbort = () => reject(new DOMException('Request aborted', 'AbortError'));
    signal.addEventListener('abort', onAbort, { once: true });
  });
  // Detach the abort listener once either side settles so resolved/rejected
  // callers retain no listeners.
  const detach = () => signal.removeEventListener('abort', onAbort);
  promise.then(detach, detach);
  return Promise.race([promise, aborter]);
}

/**
 * Tiny same-origin stale-while-revalidate cache for read-heavy product data.
 * Shared in-flight promises deduplicate route switches. A caller can stop
 * waiting with AbortController without cancelling another screen's request.
 */
async function cachedJsonFetch(url, { staleMs = 30_000, maxStaleMs = 5 * 60_000, signal } = {}) {
  const now = Date.now();
  const cacheKey = `${samparkIdentityHint()}|${selectedProfileOverride()}|${url}`;
  const cached = GET_CACHE.get(cacheKey);
  const age = cached ? now - cached.savedAt : Number.POSITIVE_INFINITY;
  if (cached && age <= staleMs) return cached.data;

  const refresh = () => {
    if (GET_IN_FLIGHT.has(cacheKey)) return GET_IN_FLIGHT.get(cacheKey).promise;
    const epochAtStart = mutationEpoch;
    const request = jsonFetch(url)
      .then((data) => {
        // Never repopulate the cache with pre-mutation data: if a mutation
        // succeeded while this read was in flight, drop the result from cache
        // (the awaiting caller still receives it; component request tokens
        // guard UI reconciliation).
        if (epochAtStart !== mutationEpoch) return data;
        GET_CACHE.set(cacheKey, { data, savedAt: Date.now() });
        if (typeof window !== 'undefined' && typeof CustomEvent !== 'undefined') {
          window.dispatchEvent(new CustomEvent('sense-api-cache-update', { detail: { url, data } }));
        }
        return data;
      })
      .finally(() => { if (GET_IN_FLIGHT.get(cacheKey)?.promise === request) GET_IN_FLIGHT.delete(cacheKey); });
    GET_IN_FLIGHT.set(cacheKey, { promise: request, epoch: epochAtStart });
    return request;
  };

  if (cached && age <= maxStaleMs) {
    // A background refresh cannot update React consumers by itself. Await the
    // shared fresh read so mounted routes converge, but keep the last known
    // value as the resilient fallback when the refresh fails.
    return abortableSharedPromise(refresh().catch(error => { if (error?.status === 401 || error?.status === 403) throw error; return cached.data; }), signal);
  }
  return abortableSharedPromise(refresh(), signal);
}

// Same-origin multipart upload. The browser supplies the Content-Type with its
// form boundary; adding one manually would break the request.
async function uploadFetch(url, formData, method = 'POST') {
  const profileOverride = selectedProfileOverride();
  const knoxHint = samparkIdentityHint();
  const res = await fetchWithTimeout(BASE + url, {
    method,
    headers: { ...(profileOverride ? { 'X-Sense-Profile': profileOverride } : {}), ...(knoxHint ? { 'X-TechAXis-Knox-Hint': knoxHint } : {}) },
    body: formData,
  }, UPLOAD_REQUEST_TIMEOUT_MS);
  const body = await readApiResponse(res);
  notifyDataChange(url, String(method).toUpperCase());
  return body;
}

async function readApiResponse(res, { revalidateOn401 = false } = {}) {
  const contentType = res.headers.get('content-type') || '';
  const body = contentType.includes('application/json')
    ? await res.json().catch(() => ({}))
    : await res.text().catch(() => '');
  if (!res.ok || (body && typeof body === 'object' && body.status === 'error')) {
    const rawDetail = body && typeof body === 'object'
      ? body.detail || body.message || ''
      : body;
    const detail = rawDetail && typeof rawDetail === 'object'
      ? rawDetail.message || rawDetail.cause || ''
      : rawDetail;
    const error = new Error(detail || `${res.status} ${res.statusText}`);
    error.status = res.status;
    if (res.status === 401 && typeof window !== 'undefined') {
      // Only a failed optional notification READ may request verification.
      // If no live Knox provider acknowledges it, keep the original fail-closed
      // behavior. A failed request still throws; no protected data is accepted.
      const recheckAccepted = revalidateOn401 && expectedKnoxPrincipal()
        && !window.dispatchEvent(new Event('techaxis:identity-recheck', { cancelable: true }));
      if (!recheckAccepted) {
        clearApiReadCache();
        window.dispatchEvent(new Event('techaxis:identity-invalid'));
      }
    }
    error.payload = body;
    if (rawDetail && typeof rawDetail === 'object') {
      error.operation = rawDetail.operation;
      error.operationState = rawDetail.state;
      error.recoverable = Boolean(rawDetail.recoverable);
    }
    throw error;
  }
  return body;
}

function normalizeKeywordsForApi(keywords) {
  if (Array.isArray(keywords)) {
    return keywords.map(String).map((k) => k.trim()).filter(Boolean);
  }

  return String(keywords || '')
    .split(',')
    .map((k) => k.trim())
    .filter(Boolean);
}

// ---------- Briefing / feed ----------
export const getLatestBriefing = ({ includeHero = false } = {}) => cachedJsonFetch('/latest-briefing' + (includeHero ? '?include_hero=true' : ''), { staleMs: 30_000 });
export const getSharedBriefing = ({ includeHero = false } = {}) => cachedJsonFetch('/briefing/shared/latest' + (includeHero ? '?include_hero=true' : ''), { staleMs: 30_000 });
export const getSamsungInternalFeed = (limit = 100, { englishOnly = false } = {}) =>
  cachedJsonFetch(`/internal-content/samsung-feed?limit=${Math.max(1, Math.min(Number(limit) || 100, 100))}${englishOnly ? '&english_only=true' : ''}`, { staleMs: 60_000 });

// Samsung News only: each request is bounded, but offset can reach all
// eligible records retained in the Samsung briefing archive.
export const getSamsungInternalFeedPage = ({
  limit = 100, offset = 0, channel = '', order = 'newest', focus = '', englishOnly = true,
} = {}) => {
  const params = new URLSearchParams({
    limit: String(Math.max(1, Math.min(100, Math.trunc(Number(limit) || 100)))),
    offset: String(Math.max(0, Math.trunc(Number(offset) || 0))),
    order: order === 'ranked' ? 'ranked' : 'newest',
  });
  if (['global', 'local', 'sampark'].includes(channel)) params.set('channel', channel);
  if (focus) params.set('focus', String(focus));
  if (englishOnly) params.set('english_only', 'true');
  return cachedJsonFetch('/internal-content/samsung-feed?' + params.toString(), { staleMs: 60_000 });
};
export const getBriefingMeta   = () => cachedJsonFetch('/briefing/meta', { staleMs: 30_000 });
export const removeFromBriefing  = (title)   => jsonFetch('/briefing/remove',  { method:'POST', body: JSON.stringify({ title }) });
export const restoreToBriefing   = (article) => jsonFetch('/briefing/restore', { method:'POST', body: JSON.stringify({ article }) });
export const getInsight = (article) => jsonFetch('/insight', { method:'POST', body: JSON.stringify(article) });

// ---------- Per-browser English -> Korean translation ----------
export const getKoreanTranslationStatus = () => jsonFetch('/translation/status');
export const warmupKoreanTranslation = () =>
  jsonFetch('/translation/warmup', { method: 'POST' });
export const translateToKorean = (texts) =>
  jsonFetch('/translation/korean', {
    method: 'POST',
    body: JSON.stringify({
      texts: Array.isArray(texts) ? texts : [String(texts || '')],
      source_language: 'en',
      target_language: 'ko',
    }),
  });

// ---------- Read-only extracted intelligence search ----------
export function searchExtractedIntelligence(params, signal) {
  const u = new URLSearchParams();
  if (params.query)        u.set('query', params.query);
  if (params.from_date)    u.set('from_date', params.from_date);
  if (params.to_date)      u.set('to_date', params.to_date);
  if (params.target_sites) u.set('target_sites', params.target_sites);
  if (params.limit)        u.set('limit', String(params.limit));
  if (params.offset) u.set('offset', String(params.offset));
  if (params.sort) u.set('sort', params.sort);
  return jsonFetch(`/archive/search?${u.toString()}`, { signal });
}

export function getArchiveArticle({ link, url, title } = {}, signal) {
  const u = new URLSearchParams();
  if (link) u.set('link', link);
  if (url) u.set('url', url);
  if (title) u.set('title', title);
  return jsonFetch(`/archive/article?${u.toString()}`, { signal });
}

// ---------- Train / votes ----------
export const trainVote = (keywords, summary, vote, title = '') =>
  jsonFetch('/train', {
    method: 'POST',
    body: JSON.stringify({
      keywords: normalizeKeywordsForApi(keywords),
      summary: String(summary || title || '').trim(),
      vote: vote === 'up' ? 'interested' : vote,
      title: String(title || '').trim(),
    }),
  });
export const correctRegion = (article, region, keywords, reason) =>
  jsonFetch('/region/correct', {
    method: 'POST',
    body: JSON.stringify({
      title: article.title,
      previous_region: article.region || 'Global',
      region,
      keywords,
      reason,
    }),
  });

// ---------- Not interested ----------
export const getNotInterested  = () => jsonFetch('/not-interested');
export const markNotInterested = (article) =>
  jsonFetch('/not-interested', { method:'POST', body: JSON.stringify(article) });
export const restoreNotInterested = (title) =>
  jsonFetch('/not-interested/restore', { method:'POST', body: JSON.stringify({ title }) });

// The backend commits the global Not Interested decision and shared briefing
// mutation as one recoverable operation. Never recreate the old two-request
// sequence here: it could leave the two JSON stores disagreeing.
export async function rejectArticle(article) {
  return markNotInterested(article);
}
export async function unrejectArticle(article) {
  return restoreNotInterested(article.title);
}

// ---------- Personal hidden signals ----------
// Hidden signals retain their legacy viewer/IP-hash scope. They never train
// the bouncer and never remove an article from another user's feed. Saved
// Signals and private URL briefings below use the signed browser identity.
export const getViewerHidden = () => jsonFetch('/viewer/hidden');
export const hideArticleForViewer = (article) =>
  jsonFetch('/viewer/hidden', { method:'POST', body: JSON.stringify(article) });
export const restoreArticleForViewer = (article) =>
  jsonFetch('/viewer/hidden/restore', { method:'POST', body: JSON.stringify(article) });

// ---------- Personal saved-for-later signals ----------
export const getViewerSaved = () => jsonFetch('/viewer/saved');
export const saveArticleForLater = async (article) =>
  jsonFetch('/viewer/saved', {
    method:'POST',
    body: JSON.stringify({ ...article, _tracking_fingerprint: await getFingerprint() }),
  });
export const removeSavedArticle = async (article) =>
  jsonFetch('/viewer/saved/remove', {
    method:'POST',
    body: JSON.stringify({ ...article, _tracking_fingerprint: await getFingerprint() }),
  });

// ---------- Personal URL briefings ----------
export const getViewerBriefings = () => jsonFetch('/viewer/briefings');
export const createViewerBriefings = async (urls) =>
  jsonFetch('/viewer/briefings', {
    method: 'POST',
    body: JSON.stringify({
      urls,
      _tracking_fingerprint: await getFingerprint(),
    }),
  });
export const retryViewerBriefing = (jobId) =>
  jsonFetch(`/viewer/briefings/${encodeURIComponent(jobId)}/retry`, {
    method: 'POST',
  });
export const clearViewerBriefings = async (scope = 'finished') =>
  jsonFetch('/viewer/briefings/clear', {
    method: 'POST',
    body: JSON.stringify({
      scope,
      _tracking_fingerprint: await getFingerprint(),
    }),
  });

// ---------- Private viewer personalization ----------
export const getViewerPersonalization = () => jsonFetch('/viewer/personalization');
export const resetViewerPersonalization = () =>
  jsonFetch('/viewer/personalization/reset', { method: 'POST' });

// ---------- Explainable For You ----------
export const getRecommendationStatus = () => cachedJsonFetch('/viewer/recommendation-status', { staleMs: 60_000 });
export const getViewerPreferences = () => jsonFetch('/viewer/preferences');
export const updateViewerPreferences = (preferences) =>
  jsonFetch('/viewer/preferences', { method: 'PUT', body: JSON.stringify(preferences) });
export const completeViewerPreferences = (preferences) =>
  jsonFetch('/viewer/preferences/complete', { method: 'POST', body: JSON.stringify(preferences) });
export const confirmViewerMigration = (confirmed = true) =>
  jsonFetch('/viewer/preferences/migrate', {
    method: 'POST',
    body: JSON.stringify({ confirmed: Boolean(confirmed) }),
  });
export const pauseViewerPersonalization = (paused) =>
  jsonFetch('/viewer/preferences/pause', { method: 'POST', body: JSON.stringify({ paused }) });
export const resetRecommendationProfile = () =>
  jsonFetch('/viewer/preferences/reset', { method: 'POST' });
export function getForYou({ cursor = '', limit = 20 } = {}) {
  const params = new URLSearchParams({ limit: String(limit), include_sections: 'false' });
  if (cursor) params.set('cursor', cursor);
  // Keep the JSON request under /viewer so Vite can proxy it without taking
  // ownership of the browser's /for-you SPA deep link. The backend retains
  // GET /for-you as a documented API alias for non-browser clients.
  // Sampark renders from canonical items only; sections are omitted to avoid
  // serializing every record twice.
  return jsonFetch(`/viewer/for-you?${params.toString()}`);
}
export const sendRecommendationEvents = (feedRequestId, events, options = {}) =>
  jsonFetch('/viewer/recommendation-events', {
    method: 'POST',
    body: JSON.stringify({ feed_request_id: feedRequestId || '', events }),
    ...options,
  });
export async function setViewerReaction(article, reaction) {
  beginReactionWrite();
  try {
    const result = await jsonFetch('/viewer/reactions', {
      method: 'PUT',
      body: JSON.stringify({ article, reaction }),
    });
    publishReactionUpdate(article, result);
    return result;
  } finally {
    endReactionWrite();
  }
}
export async function getViewerReactions(articleIds = []) {
  const unique = [...new Set(articleIds.filter(Boolean).map(String))];
  if (!unique.length) return { status: 'success', reactions: {} };
  const batches = [];
  for (let index = 0; index < unique.length; index += 200) {
    batches.push(jsonFetch('/viewer/reactions/query', {
      method: 'POST',
      body: JSON.stringify({ article_ids: unique.slice(index, index + 200) }),
    }));
  }
  const responses = await Promise.all(batches);
  return {
    status: 'success',
    reactions: Object.assign({}, ...responses.map((response) => response?.reactions || {})),
  };
}
export const getFollowingThreads = () => jsonFetch('/viewer/following');
export const getViewerActivitySummary = (tz) => {
  const param = encodeURIComponent(String(tz || 'UTC'));
  return jsonFetch(`/viewer/activity-summary?tz=${param}`);
};

// ---------- Jira (one issue containing all selected news) ----------
// Only card metadata travels to FastAPI.
// Browser SSO and Jira credentials remain server-side.
export const createJiraNewsTicket = (items) => jsonFetch('/jira/news-tickets', {
  method: 'POST',
  timeoutMs: 600_000,
  body: JSON.stringify({
    articles: (items || []).map((item) => ({
      title: String(item?.title || '').trim(),
      summary: String(
        item?.master_summary
        || item?.summary
        || item?.summary_lead
        || item?.ppt_summary
        || item?.snippet
        || ''
      ).trim().slice(0, 15000),
      image_url: String(
        item?.image_url
        || item?.imageUrl
        || item?.thumbnail_url
        || item?.og_image
        || item?.top_image
        || item?.image
        || item?.thumbnail
        || ''
      ).trim().slice(0, 3000),
      source_url: String(
        item?.canonical_link || item?.link || item?.url || ''
      ).trim().slice(0, 3000),
      source: String(item?.src || item?.source || '').trim().slice(0, 500),
      date: String(item?.date || item?.published_at || '').trim().slice(0, 100),
    })),
  }),
});

// ---------- Tech Sensing Jira (draft, review, one issue per article) ----------
function toJiraArticle(item) {
  const sources = item?.sources || item?.source_list || [];
  return {
    title: String(item?.title || '').trim().slice(0, 500),
    summary: String(
      item?.master_summary || item?.summary || item?.summary_lead
      || item?.ppt_summary || item?.snippet || ''
    ).trim().slice(0, 15000),
    category: String(item?.category || '').trim().slice(0, 300),
    full_contents: String(item?.full_contents || item?.full_content || '').slice(0, 24000),
    sources: (Array.isArray(sources) ? sources : []).slice(0, 30).map((source) => (
      typeof source === 'string'
        ? { url: source }
        : {
            name: String(source?.name || source?.source || source?.publisher || '').slice(0, 120),
            url: String(source?.url || source?.link || '').slice(0, 3000),
            date: String(source?.date || item?.date || '').slice(0, 60),
          }
    )),
    image_url: String(
      item?.image_url || item?.imageUrl || item?.thumbnail_url
      || item?.og_image || item?.top_image || item?.image || item?.thumbnail || ''
    ).trim().slice(0, 3000),
    source_url: String(
      item?.source_url || item?.canonical_link || item?.link || item?.url || ''
    ).trim().slice(0, 3000),
    source: String(item?.src || item?.source || '').trim().slice(0, 500),
    date: String(item?.date || item?.published_at || '').trim().slice(0, 100),
  };
}

export const createJiraNewsDrafts = (items) => jsonFetch('/jira/news-drafts', {
  method: 'POST',
  body: JSON.stringify({ articles: (items || []).map(toJiraArticle) }),
});

export const getJiraNewsJob = (jobId) =>
  jsonFetch(`/jira/news-jobs/${encodeURIComponent(jobId)}`);

export const publishJiraNewsDrafts = (jobId, reports) =>
  jsonFetch(`/jira/news-drafts/${encodeURIComponent(jobId)}/publish`, {
    method: 'POST',
    body: JSON.stringify({ reports }),
  });

export const regenerateJiraNewsInsight = (jobId, index, edits) =>
  jsonFetch(`/jira/news-drafts/${encodeURIComponent(jobId)}/insights/${index}`, {
    method: 'POST',
    body: JSON.stringify(edits),
  });

// ---------- Workflow ----------
export const getWorkflow = () => jsonFetch('/workflow');
export const selectWorkflow = (article) =>
  jsonFetch('/workflow/select', { method:'POST', body: JSON.stringify(article) });
export const importWorkflow = async (items) =>
  jsonFetch('/workflow/import', {
    method: 'POST',
    body: JSON.stringify({
      items,
      _tracking_fingerprint: await getFingerprint(),
    }),
  });
export const approveWorkflow = (title, key='1357') =>
  jsonFetch('/workflow/approve', { method:'POST', body: JSON.stringify({ title, key }) });
export const removeWorkflow = (title, list_type) =>
  jsonFetch('/workflow/remove', { method:'POST', body: JSON.stringify({ title, list_type }) });

// ---------- Sources ----------
export const getSites = () => jsonFetch('/sites');
export const addSite  = (site) => jsonFetch('/sites', { method:'POST', body: JSON.stringify(site) });
export const updateSite = (sourceId, payload) => jsonFetch(`/sites/${encodeURIComponent(String(sourceId||'').trim())}`, { method:'PUT', body: JSON.stringify(payload || {}) });
export const deleteSite = (sourceId) => jsonFetch(`/sites/${encodeURIComponent(String(sourceId||'').trim())}`, { method:'DELETE' });

// ---------- History ----------
export function getHistoryList() {
  const u = new URLSearchParams({ session_id: getSessionId() });
  return cachedJsonFetch('/history/list?' + u.toString(), { staleMs: 30_000 });
}

export function getHistoryFile(filename) {
  return jsonFetch('/history/' + encodeURIComponent(filename));
}

export function getHistoryRange(from_date, to_date) {
  const u = new URLSearchParams({ from_date, to_date, session_id: getSessionId() });
  return jsonFetch('/history/range?' + u.toString());
}

// ---------- Tracking ----------
export const trackEvent = (fingerprint, action, detail) =>
  jsonFetch('/track', { method:'POST', body: JSON.stringify({ fingerprint, action, detail }) });

export const sendEngagementIntervals = (principal, intervals, { keepalive = false } = {}) =>
  jsonFetch('/track', { method: 'POST', keepalive, timeoutMs: 10000, body: JSON.stringify({
    action: 'engagement_intervals', detail: { principal, intervals },
  }) });

// ---------- Status ----------
export const getStatus = () => cachedJsonFetch('/status', { staleMs: 10_000, maxStaleMs: 30_000 });
export const getProfile = () => jsonFetch('/profile');
export const getViewerProfile = ({ fresh = false } = {}) => jsonFetch('/viewer/profile', {
  cache: 'no-store', ...(fresh ? { coalesce: false, timeoutMs: 15000 } : {}),
});
export const updateViewerProfile = (profile) =>
  jsonFetch('/viewer/profile', {
    method: 'POST',
    body: JSON.stringify({
      display_name: String(profile?.display_name || '').trim(),
      email: String(profile?.email || '').trim(),
    }),
  });

// ---------- VOC feedback ----------
// Never coalesce private ticket reads across browser identity/role changes.
// VOC writes do not invalidate unrelated news workspace caches.
async function vocFetch(url, options = {}) {
  const { timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS, ...rest } = options;
  const res = await fetchWithTimeout(BASE + url, {
    ...rest, cache: 'no-store', headers: { 'Content-Type': 'application/json', ...(rest.headers || {}) },
  }, timeoutMs);
  return readApiResponse(res);
}
export const submitVocFeedback = (payload) =>
  vocFetch('/voc', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 30000 });
export const getVocFeedback = (reviewer, params = {}, options = {}) =>
  vocFetch('/voc/' + (reviewer ? 'review' : 'mine') + '?' + new URLSearchParams(params), options);
export const getVocTicket = (reviewer, id, options = {}) =>
  vocFetch('/voc/' + (reviewer ? 'review' : 'mine') + '/' + encodeURIComponent(id), options);
export const updateVocTicket = (id, payload) =>
  vocFetch('/voc/' + encodeURIComponent(id) + '/status', { method: 'POST', body: JSON.stringify(payload) });

// ---------- Analytics ----------
export const getAnalyticsAccess = () => jsonFetch('/analytics/access');
export const getAnalyticsV2 = (first, last, options = {}) =>
  jsonFetch('/analytics/v2/overview?' + new URLSearchParams({ first, last }), options);
export const getAnalyticsV2Users = (first, last, offset = 0, q = '', options = {}) =>
  jsonFetch('/analytics/v2/users?' + new URLSearchParams({ first, last, offset: String(offset), q }), options);
export const getAnalyticsV2User = (id, first, last, offset = 0, action = '', options = {}) =>
  jsonFetch('/analytics/v2/users/' + encodeURIComponent(id) + '?' +
    new URLSearchParams({ first, last, offset: String(offset), ...(action ? { action } : {}) }), options);
export const getTrendsAccess = () => jsonFetch('/trends/access');
export const getAnalytics = (key) => {
  const normalized = String(key || '').trim();
  return jsonFetch(normalized ? `/analytics?${new URLSearchParams({ key: normalized }).toString()}` : '/analytics');
};
export const getRecommendationAnalytics = (key) => {
  const normalized = String(key || '').trim();
  return jsonFetch(normalized ? `/analytics/recommendation-summary?${new URLSearchParams({ key: normalized }).toString()}` : '/analytics/recommendation-summary');
};

// ---------- Gatekeeper Review ----------
function gatekeeperHeaders(key) {
  const normalizedKey = String(key || '').trim();
  return normalizedKey ? { 'X-Gatekeeper-Key': normalizedKey } : {};
}

// ---------- Internal contributions editorial review ----------
// The editor session lives in an HttpOnly cookie set by /review/unlock; page
// JavaScript never stores or sees the key.
export const getInternalReviewQueue = () => jsonFetch('/internal-content/review');

export const unlockInternalReview = (key) =>
  jsonFetch('/internal-content/review/unlock', {
    method: 'POST',
    body: JSON.stringify({ key: String(key || '') }),
  });

export const lockInternalReview = () =>
  jsonFetch('/internal-content/review/lock', { method: 'POST' });

export const publishInternalContent = (recordId) =>
  jsonFetch(`/internal-content/${recordId}/publish`, { method: 'POST' });

export const requestInternalContentChanges = (recordId, note) =>
  jsonFetch(`/internal-content/${recordId}/changes`, {
    method: 'POST',
    body: JSON.stringify({ note: String(note || '') }),
  });

export const rejectInternalContent = (recordId, note = '') =>
  jsonFetch(`/internal-content/${recordId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ note: String(note || '') }),
  });

// Published notices are removed through the reversible archive transition.
// The permanent-delete endpoint is intentionally reserved for access admins.
export const archiveInternalContent = (recordId) =>
  jsonFetch(`/internal-content/${recordId}/archive`, { method: 'POST' });

// Notification reads are private and must not join an old identity's in-flight
// request. Marking a notice read should not invalidate unrelated news feeds.
async function internalNotificationFetch(path, options = {}) {
  const knoxHint = samparkIdentityHint();
  const method = String(options.method || 'GET').toUpperCase();
  const res = await fetchWithTimeout(BASE + path, {
    ...options, cache: 'no-store',
    headers: {
      'Content-Type': 'application/json',
      ...(knoxHint ? { 'X-TechAXis-Knox-Hint': knoxHint } : {}),
      ...(options.headers || {}),
    },
  }, 15000);
  return readApiResponse(res, {
    revalidateOn401: path === '/internal-content/notifications' && method === 'GET',
  });
}
export const getInternalNotifications = (options = {}) =>
  internalNotificationFetch('/internal-content/notifications', options);

export const markInternalNotificationsRead = (ids, options = {}) =>
  internalNotificationFetch('/internal-content/notifications/read', {
    ...options, method: 'POST',
    body: JSON.stringify({ ids: Array.isArray(ids) ? ids : [] }),
  });

export const getGatekeeperAccess = () => jsonFetch('/gatekeeper/access');

// ---------- Capability authorization / operations ----------
export const getAccessCapabilities = ({ fresh = false } = {}) => jsonFetch('/access-control/capabilities', {
  cache: 'no-store', ...(fresh ? { coalesce: false, timeoutMs: 15000 } : {}),
});
export const unlockCapabilitySession = (role, key) => jsonFetch('/access-control/session/unlock', {
  method: 'POST',
  body: JSON.stringify({ role: String(role || ''), key: String(key || '') }),
});
export const logoutCapabilitySession = () => jsonFetch('/access-control/session/logout', { method: 'POST' });
export const getAccessPrincipals = () => jsonFetch('/access-control/principals');
export const updateAccessPrincipal = (principal, record) => jsonFetch(`/access-control/principals/${encodeURIComponent(principal)}`, {
  method: 'PUT',
  body: JSON.stringify(record || {}),
});
export const getAccessAudit = (limit = 200) => jsonFetch(`/access-control/audit?limit=${Math.max(1, Math.min(Number(limit) || 200, 1000))}`);
export const getSchedulerStatus = () => jsonFetch('/scheduler/status');
export const runSchedulerNow = () => jsonFetch('/scheduler/run', { method: 'POST' });

export function getGatekeeperDropped({
  key,
  profile = 'all',
  status = 'all',
  search = '',
  offset = 0,
  limit = 100,
} = {}) {
  const params = new URLSearchParams({
    profile: String(profile || 'all'),
    status: String(status || 'all'),
    search: String(search || ''),
    offset: String(offset || 0),
    limit: String(limit || 100),
  });
  return jsonFetch(`/gatekeeper/dropped?${params.toString()}`, {
    headers: gatekeeperHeaders(key),
  });
}

export function getGatekeeperQueue({ key, profile = 'all' } = {}) {
  const params = new URLSearchParams({ profile: String(profile || 'all') });
  return jsonFetch(`/gatekeeper/queue?${params.toString()}`, {
    headers: gatekeeperHeaders(key),
  });
}

export function queueGatekeeperRestore(droppedId, key) {
  return jsonFetch('/gatekeeper/restore', {
    method: 'POST',
    headers: gatekeeperHeaders(key),
    body: JSON.stringify({ id: String(droppedId || '').trim() }),
  });
}

export function retryGatekeeperRestore(droppedId, key) {
  return jsonFetch('/gatekeeper/retry', {
    method: 'POST',
    headers: gatekeeperHeaders(key),
    body: JSON.stringify({ id: String(droppedId || '').trim() }),
  });
}

// ---------- Exports (binary) ----------
function normalizeSourcesForExport(item) {
  const rawSources = item.sources || item.source_list || [];

  if (Array.isArray(rawSources) && rawSources.length) {
    return rawSources.map((source) => {
      if (typeof source === 'string') return { name: source };

      return {
        name: source.name || source.title || source.source || 'Unknown',
      };
    });
  }

  return [{ name: item.source || item.src || 'Unknown' }];
}

function normalizeExportItem(item, index = 0) {
  const title = String(item.title || `Untitled Signal ${index + 1}`).trim();

  const summary = String(
    item.master_summary ||
    item.summary ||
    item.ppt_summary ||
    item.snippet ||
    title
  ).trim();

  const link = String(
    item.link ||
    item.url ||
    item.source_url ||
    item.article_url ||
    '#'
  ).trim();

  const date = String(
    item.date ||
    item.published_at ||
    item.publishedAt ||
    item.first_seen ||
    new Date().toISOString().slice(0, 10)
  ).slice(0, 10);

  const image = (
    item.top_image ||
    item.image_url ||
    item.image ||
    item.thumbnail ||
    item.urlToImage ||
    ''
  );

  return {
    title,
    master_summary: summary,
    summary_lead: String(item.summary_lead || item.summary || summary).trim(),
    summary_points: Array.isArray(item.summary_points)
      ? item.summary_points.filter(Boolean).slice(0, 6)
      : [],
    ppt_summary: String(item.ppt_summary || summary).trim(),
    snippet: String(item.snippet || summary).trim(),
    date,
    link,
    top_image: image || null,
    sources: normalizeSourcesForExport(item),
    importance_score: Number(item.importance_score ?? item.score ?? item.signal_score ?? 50),
    keywords_found: normalizeKeywordsForApi(item.keywords_found || item.keywords || []),
    region: item.region || 'Global',
    full_contents: item.full_contents || item.full_content || '',
    selected_by: item.selected_by || null,
    category: item.category || 'Tech News',
    why_it_matters: item.why_it_matters || item.why_matters || '',
    article_intent: item.article_intent || '',
    summarized_by: item.summarized_by || '',
  };
}

async function exportBinary(path, items, filename) {
  const payloadItems = Array.isArray(items)
    ? items.map((item, index) => normalizeExportItem(item, index))
    : [];

  if (!payloadItems.length) {
    throw new Error('Export failed: no items selected');
  }

  const profileOverride = selectedProfileOverride();
  const res = await fetchWithTimeout(BASE + path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(profileOverride ? { 'X-Sense-Profile': profileOverride } : {}),
    },
    body: JSON.stringify({
      items: payloadItems,
      filename,
    }),
  }, UPLOAD_REQUEST_TIMEOUT_MS);

  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`Export failed: ${res.status} ${res.statusText}: ${body}`);
  }

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');

  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
export const exportPpt   = (items, filename='digest.pptx') => exportBinary('/export-ppt',   items, filename);
export const exportExcel = (items, filename='digest.xlsx') => exportBinary('/export-excel', items, filename);
export const exportWord  = (items, filename='digest.docx') => exportBinary('/export-word',  items, filename);

// ==========================================
// --- INTERNAL CONTRIBUTIONS (Contribute) ---
// ==========================================
// The backend owns parsing, cover normalization, and persistence. These
// wrappers stay same-origin in dev (Vite proxy), portable builds, and Linux.

export const getContributionAccess = () => jsonFetch('/internal-content/contribute-access');

const toBackendDraftFields = (draft) => ({
  title: draft.title || '',
  summary: draft.summary || '',
  body: draft.body || '',
  category: draft.category || '',
  team: draft.team || '',
  author: draft.author || '',
  owner_name: draft.ownerName || localStorage.getItem('news-viewer-name') || '',
  content_type: draft.contentType || '',
  layout: draft.layout || '',
  display_section: draft.displaySection || '',
  image_scale: Number(draft.imageScale || 1),
  template_data: draft.templateData || {},
  card_image_source: draft.cardImageSource || 'primary',
});

const fromBackendRecord = (record) => ({
  id: record.id,
  contentType: ['document_import', 'leadership', 'announcement'].includes(record.content_type)
    ? record.content_type
    : 'story',
  title: record.title || '',
  summary: record.summary || '',
  body: record.body || '',
  category: record.category || '',
  team: record.team || '',
  author: record.author || '',
  layout: record.layout || '',
  displaySection: record.display_section || '',
  imageScale: Number(record.image_scale || 1),
  templateData: record.template_data && typeof record.template_data === 'object'
    ? {
      desc0: record.template_data.desc0 || '',
      desc1: record.template_data.desc1 || '',
    }
    : { desc0: '', desc1: '' },
  ownerName: record.owner_name || '',
  cover: record.cover
    ? {
        name: record.cover.name || '',
        type: record.cover.type || '',
        size: Number(record.cover.size) || 0,
        width: Number(record.cover.width) || 0,
        height: Number(record.cover.height) || 0,
        focalX: Number.isFinite(Number(record.cover.focal_x)) ? Number(record.cover.focal_x) : 0.5,
        focalY: Number.isFinite(Number(record.cover.focal_y)) ? Number(record.cover.focal_y) : 0.5,
        // Cache-bust on every update so replaced covers render immediately.
        url: contentUrl(`/internal-content/${record.id}/cover?v=${encodeURIComponent(record.updated_at || '')}`),
      }
    : null,
  secondaryCover: record.secondary_cover
    ? {
        name: record.secondary_cover.name || '',
        type: record.secondary_cover.type || '',
        size: Number(record.secondary_cover.size) || 0,
        width: Number(record.secondary_cover.width) || 0,
        height: Number(record.secondary_cover.height) || 0,
        focalX: Number.isFinite(Number(record.secondary_cover.focal_x))
          ? Number(record.secondary_cover.focal_x)
          : 0.5,
        focalY: Number.isFinite(Number(record.secondary_cover.focal_y))
          ? Number(record.secondary_cover.focal_y)
          : 0.5,
        url: contentUrl(`/internal-content/${record.id}/secondary-cover?v=${encodeURIComponent(record.updated_at || '')}`),
      }
    : null,
  sourceDocument: record.source_document
    ? {
        name: record.source_document.name || '',
        type: record.source_document.type || '',
        size: Number(record.source_document.size) || 0,
        pageCount: record.source_document.page_count ?? null,
        extractedCharacters: Number(record.source_document.extracted_characters) || 0,
        url: contentUrl(`/internal-content/${encodeURIComponent(record.id)}/document`
          + `?v=${encodeURIComponent(record.updated_at || '')}`),
      }
    : null,
  status: record.status || 'draft',
  reviewNote: record.review_note || '',
  createdAt: record.created_at || '',
  updatedAt: record.updated_at || '',
  submittedAt: record.submitted_at || null,
  publishedAt: record.published_at || null,
  cardImageSource: record.card_image_source === 'secondary' ? 'secondary' : 'primary',
});

/**
 * Returns the selected card image URL for external surfaces (All News, SRI-D cards).
 * Uses the persisted card_image_source selection with fallback to primary.
 * @param {Object} record - Backend contribution record with cover/secondary_cover/card_image_source
 * @returns {string} URL to use for the card image, or empty string if no image available
 */
export function contributionCardImage(record = {}) {
  const cardSource = record.card_image_source || 'primary';
  if (cardSource === 'secondary' && record.secondary_cover?.url) {
    return record.secondary_cover.url;
  }
  return record.cover?.url || '';
}

export const getMyContributions = async () => {
  const response = await jsonFetch('/internal-content/mine');
  return (response?.items || []).map(fromBackendRecord);
};

export const getOwnedContribution = async (id) =>
  fromBackendRecord(await jsonFetch(`/internal-content/${encodeURIComponent(id)}`));

export const withdrawContribution = async (id) =>
  fromBackendRecord(await jsonFetch(`/internal-content/${encodeURIComponent(id)}/withdraw`, { method: 'POST' }));

// Future Samsung Internal contract: only records already marked published.
export const getPublishedInternalContent = async () => {
  const response = await jsonFetch('/internal-content/published');
  return (response?.items || []).map(fromBackendRecord);
};

export const getPublishedInternalRecord = async (id) =>
  fromBackendRecord(await jsonFetch(`/internal-content/published/${encodeURIComponent(id)}`));

export const importContributionDocument = async (file, ownerName = '', contentType = '') => {
  const form = new FormData();
  form.append('document', file);
  if (ownerName) form.append('owner_name', ownerName);
  if (contentType) form.append('content_type', contentType);
  return fromBackendRecord(await uploadFetch('/internal-content/import', form));
};

export const replaceContributionDocument = async (
  id,
  pdf,
  filename = 'edited-document.pdf',
) => {
  if (!id) {
    throw new Error('A contribution ID is required to save the edited PDF.');
  }
  if (!pdf) {
    throw new Error('No edited PDF was provided.');
  }

  // The PDF editor typically returns a Blob; send a named PDF file to FastAPI.
  const uploadFile = pdf instanceof File
    ? pdf
    : new File([pdf], filename || 'edited-document.pdf', {
        type: pdf.type || 'application/pdf',
      });
  const form = new FormData();
  form.append('document', uploadFile);
  const record = await uploadFetch(
    `/internal-content/${encodeURIComponent(id)}/document`,
    form,
    'PUT',
  );
  return fromBackendRecord(record);
};

export const createContributionDraft = async (fields) =>
  fromBackendRecord(
    await jsonFetch('/internal-content/drafts', { method: 'POST', body: JSON.stringify(toBackendDraftFields(fields)) }),
  );

export const updateContributionDraft = async (id, fields) =>
  fromBackendRecord(
    await jsonFetch(`/internal-content/${id}`, { method: 'PUT', body: JSON.stringify(toBackendDraftFields(fields)) }),
  );

export const uploadContributionCover = async (id, file, focalX = 0.5, focalY = 0.5) => {
  const form = new FormData();
  form.append('cover', file);
  form.append('focal_x', String(focalX));
  form.append('focal_y', String(focalY));
  return fromBackendRecord(await uploadFetch(`/internal-content/${id}/cover`, form));
};

export const deleteContributionCover = (id) =>
  jsonFetch(`/internal-content/${encodeURIComponent(id)}/cover`, { method: 'DELETE' });

export const uploadContributionSecondaryCover = async (
  id,
  file,
  focalX = 0.5,
  focalY = 0.5,
) => {
  const form = new FormData();
  form.append('cover', file);
  form.append('focal_x', String(focalX));
  form.append('focal_y', String(focalY));
  return fromBackendRecord(
    await uploadFetch(
      `/internal-content/${id}/secondary-cover`,
      form,
    ),
  );
};

export const deleteContributionSecondaryCover = (id) =>
  jsonFetch(
    `/internal-content/${encodeURIComponent(id)}/secondary-cover`,
    { method: 'DELETE' },
  );

export const deleteContributionRecord = (id) => jsonFetch(`/internal-content/${id}`, { method: 'DELETE' });

// SRI-D document reactions
export const getDocumentReactions = (id) =>
  jsonFetch(`/internal-content/${encodeURIComponent(id)}/reactions`);

export const setDocumentReaction = (id, reaction) =>
  jsonFetch(`/internal-content/${encodeURIComponent(id)}/reactions`, {
    method: 'PUT',
    body: JSON.stringify({ reaction }),
  });

export const submitContributionDraft = async (id) =>
  fromBackendRecord(await jsonFetch(`/internal-content/${id}/submit`, { method: 'POST' }));
