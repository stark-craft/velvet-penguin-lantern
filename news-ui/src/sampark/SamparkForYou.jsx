import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Icon from '../news-scrapper/components/Icon.jsx';
import {
  getFollowingThreads,
  getForYou,
  getRecommendationStatus,
  getViewerActivitySummary,
  getViewerPreferences,
  getViewerReactions,
  getViewerSaved,
  hideArticleForViewer,
  removeSavedArticle,
  saveArticleForLater,
  setViewerReaction,
  updateViewerPreferences,
} from '../news-scrapper/api.js';
import { articleKey, reactionIdentity } from '../news-scrapper/utils/intelligence.js';
import { REACTION_UPDATED, matchesReactionUpdate, reactionReadTicket, reactionReadIsCurrent, withReactionSnapshot } from '../news-scrapper/utils/reactionSync.js';
import { normalizeList } from '../news-scrapper/utils/normalize.js';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import useRecommendationEvents from '../news-scrapper/for-you/useRecommendationEvents.js';
import ArticleModal from '../news-scrapper/components/modals/ArticleModal.jsx';
import SamparkTooltip from './shared/SamparkTooltip.jsx';
import { requestCardShare, canShareArticle } from './shared/cardShare.js';
import { hideOptimistic, hideRollback, findNeighbors } from './shared/hideHelper.js';
import useAutoDismiss from './shared/useAutoDismiss.js';
// per-article per-action optimistic with ref-based deduplication (no stale closure)
import { readSamparkSettings } from './SamparkSettingsModal.jsx';
import { expectedKnoxPrincipal } from './auth/samparkIdentity.js';
import SamparkPreferencesModal from './AdvancedPersonalization.jsx';
import { IntelligenceProfile, IntelligenceProfileBar } from './IntelligenceProfile.jsx';
import { AdaptiveOnboarding, DailyIntelligence, ResearchFeedCard, isResearch } from './AdaptiveIntelligence.jsx';
import CardVisual from './shared/CardVisual.jsx';
import { newsCategoryLabel } from './shared/newsMetadata.js';
import ForYouResearchDossier from './research/ForYouResearchDossier.jsx';

function imageOf(item) {
  return item?.image_url || item?.imageUrl || item?.thumbnail_url || item?.og_image || item?.top_image || '';
}

function metaLabels(status, preferences) {
  const options = [...(status?.taxonomy?.topics || []), ...(status?.taxonomy?.outcomes || [])];
  const labels = [...(preferences?.topics || []), ...(preferences?.outcomes || [])]
    .slice(0, 5)
    .map((id) => options.find((option) => option.id === id)?.label || String(id).replaceAll('_', ' '));
  return labels.length ? labels : ['Balanced mix'];
}

// Real preference chips with stable group/id so the X control can persist a removal.
function prefChipItems(status, preferences) {
  const options = [...(status?.taxonomy?.topics || []), ...(status?.taxonomy?.outcomes || [])];
  const topics = Array.isArray(preferences?.topics) ? preferences.topics : [];
  const outcomes = Array.isArray(preferences?.outcomes) ? preferences.outcomes : [];
  const items = [
    ...topics.map((id) => ({ group: 'topics', id })),
    ...outcomes.map((id) => ({ group: 'outcomes', id })),
  ].slice(0, 5).map(({ group, id }) => ({
    group,
    id,
    label: options.find((option) => option.id === id)?.label || String(id).replaceAll('_', ' '),
  }));
  if (items.length) return items;
  return [{ group: '', id: '__balanced__', label: 'Balanced mix', locked: true }];
}

function categoryOf(item) {
  return newsCategoryLabel(item);
}

function summaryOf(item) {
  return item?.summary || item?.master_summary || item?.summary_lead || 'Open the dossier for the full summary.';
}

function sourceOf(item) {
  return item?.src || item?.source || 'TechAXis';
}

function timeOf(item) {
  return item?.date || item?.published_at || item?.publishedAt || 'Latest';
}

// ========== 3-Step Preferences Wizard — Sampark-native, behavior matches original InterestSetup ==========
// ========== Following — Sampark-native access within For You ==========
function SamparkFollowingModal({ open, onClose, threads, loading, error, onRetry, onOpenArticle, onUnfollow, busy }) {
  const dialogRef = useModalFocus(open, onClose);
  if (!open) return null;
  return (
    <div className="sampark-modal-overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <section aria-labelledby="sampark-following-title" aria-modal="true" className="sampark-following-modal" ref={dialogRef} role="dialog" tabIndex={-1}>
        <header className="sampark-following-header">
          <div>
            <span className="sampark-following-eyebrow">Private story watch</span>
            <h2 id="sampark-following-title">Following</h2>
            <p>Each followed story stays anchored here with only close semantic updates — not every article sharing a name. 30-day window.</p>
          </div>
          <button aria-label="Close following" onClick={onClose} type="button"><Icon name="x" size={18} /></button>
        </header>
        <div className="sampark-following-body">
          {loading && <div className="sampark-following-loading" role="status"><span className="sampark-spinner" /> Opening your story threads…</div>}
          {error && <div className="sampark-following-error" role="alert">{error} <button className="btn-secondary" onClick={onRetry} type="button">Retry</button></div>}
          {!loading && !error && !threads.length && <div className="sampark-following-empty"><Icon name="bookmark" size={28} /><h3>No followed stories yet</h3><p>Use Follow on a For You card. Closely related updates will collect here.</p></div>}
          {!loading && threads.length > 0 && (
            <div className="sampark-thread-list">
              {threads.map((thread) => (
                <section className="sampark-thread" key={thread.id}>
                  <article className="sampark-thread-anchor">
                    <span className="sampark-thread-label">Following</span>
                    <button className="sampark-thread-title" onClick={() => onOpenArticle(thread.anchor)} type="button">{thread.anchor.title}</button>
                    <p className="sampark-thread-summary">{thread.anchor.summary_lead || thread.anchor.summary || 'The original story you chose to follow.'}</p>
                    <div className="sampark-thread-meta">
                      <small>{thread.anchor.src || thread.anchor.source || 'Source'}</small>
                      <button className="sampark-thread-unfollow" disabled={busy === articleKey(thread.anchor)} onClick={() => onUnfollow(thread)} type="button"><Icon name="bookmark" size={14} /> {busy === articleKey(thread.anchor) ? 'Updating…' : 'Unfollow'}</button>
                    </div>
                  </article>
                  <div className="sampark-thread-updates">
                    <header>
                      <span>{thread.updates.length ? `${thread.update_count} close update${thread.update_count === 1 ? '' : 's'}` : 'No close updates yet'}</span>
                      <small>Semantic match · 30-day window</small>
                    </header>
                    {thread.updates.length ? thread.updates.map((item) => (
                      <button className="sampark-thread-update" key={articleKey(item)} onClick={() => onOpenArticle(item)} type="button">
                        <span className="sampark-thread-update-source">{item.src || item.source || 'Intelligence'}</span>
                        <strong className="sampark-thread-update-title">{item.title}</strong>
                        <small className="sampark-thread-update-score">{Math.round(Number(item.follow_match?.score || 0) * 100)}% story match</small>
                      </button>
                    )) : <p className="sampark-thread-waiting">We will add an update only when its meaning is genuinely close to this story.</p>}
                  </div>
                </section>
              ))}
            </div>
          )}
        </div>
        <footer className="sampark-following-footer">
          <span className="sampark-following-footnote">{threads.length ? `${threads.length} thread${threads.length===1?'':'s'} · private to this browser` : ''}</span>
          <button className="btn-secondary" onClick={onClose} type="button">Close</button>
        </footer>
      </section>
    </div>
  );
}

// ========== Three-dot action menu — visual placement matches the reference, behavior uses existing APIs ==========
function ForYouCardMenu({ item, saved, savedReady, isPending, onSave, onHide, onReact, dark }) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);
  const btnIdRef = useRef(`fy-menu-${Math.random().toString(36).slice(2, 9)}`);
  const viewerReaction = item?.reactions?.viewer_reaction || 'neutral';
  const likeCount = Number(item?.reactions?.like_count || 0);
  const dislikeCount = Number(item?.reactions?.dislike_count || 0);
  const busyReaction = isPending ? isPending(item, 'reaction') : false;
  const busySave = isPending ? isPending(item, 'save') : false;
  const busyHide = isPending ? isPending(item, 'hide') : false;

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => {
      if (!wrapRef.current?.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open ]);

  const act = async (fn) => {
    try { await fn(); } finally { setOpen(false); }
  };

  return (
    <span ref={wrapRef} className="fy-menu-wrap">
      <SamparkTooltip label="Actions">
      <button
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={`Actions for ${item?.title || 'article'}`}
        className={dark ? 'action-btn action-btn-light' : 'mfy-action-btn'}
        data-btn-id={btnIdRef.current}
        onClick={(e) => { e.stopPropagation(); e.preventDefault(); setOpen((v) => !v); }}
        type="button"
      >
        <Icon name="dots" size={16} />
      </button>
      </SamparkTooltip>
      {open && (
        <span className="cn-action-popup show" role="menu">
          <button
            className={`cn-action-item like-item${viewerReaction === 'like' ? ' liked' : ''}`}
            disabled={busyReaction}
            onClick={(e) => { e.stopPropagation(); act(() => onReact(item, 'like')); }}
            role="menuitem"
            type="button"
          >
            <Icon name="thumbsUp" size={14} />
            <span>{viewerReaction === 'like' ? 'Liked' : 'Like'}</span>
            <span className="cn-action-count" aria-label={`${likeCount} likes`}>{likeCount.toLocaleString()}</span>
          </button>
          <button
            className={`cn-action-item dislike-item${viewerReaction === 'dislike' ? ' disliked' : ''}`}
            disabled={busyReaction}
            onClick={(e) => { e.stopPropagation(); act(() => onReact(item, 'dislike')); }}
            role="menuitem"
            type="button"
          >
            <Icon name="thumbsDown" size={14} />
            <span>{viewerReaction === 'dislike' ? 'Disliked' : 'Dislike'}</span>
            <span className="cn-action-count" aria-label={`${dislikeCount} dislikes`}>{dislikeCount.toLocaleString()}</span>
          </button>
          <button
            className={`cn-action-item follow-item${saved ? ' following' : ''}`}
            disabled={busySave || !savedReady}
            onClick={(e) => { e.stopPropagation(); act(() => onSave(item)); }}
            role="menuitem"
            type="button"
          >
            <Icon name="bookmark" size={14} /> {saved ? 'Following' : 'Follow'}
          </button>
          {canShareArticle(item) && <button className="cn-action-item share-item" role="menuitem" type="button"
            onClick={e=>{e.stopPropagation();e.preventDefault();setOpen(false);requestCardShare(item,wrapRef.current?.querySelector('[aria-haspopup="menu"]'));}}>
            <Icon name="share" size={14}/><span>Share</span>
          </button>}
          <button
            className="cn-action-item hide-item"
            disabled={busyHide}
            onClick={(e) => { e.stopPropagation(); act(() => onHide(item)); }}
            role="menuitem"
            type="button"
          >
            <Icon name="eye" size={14} /> Hide content
          </button>
        </span>
      )}
    </span>
  );
}

// ========== Selected For You — full-image overlay cards (lead + 2×2), no white body ==========
function SamparkForYouCard({ item, paletteIndex, large, saved, savedReady, isPending, onOpen, onSave, onHide, onReact }) {
  const image = imageOf(item);
  return (
    <article className={large ? 'news-card-large fy-card-full fy-card-large' : 'news-card-small fy-card-full'}>
      <CardVisual item={item} image={image} paletteIndex={paletteIndex} className="is-fill"/>
      <div className="card-overlay-full">
        <button className="fy-overlay-open" onClick={() => onOpen(item)} type="button" aria-label={`Open dossier for ${item.title}`}>
          <h4>{item.title}</h4>
        </button>
        <p>{summaryOf(item)}</p>
        <div className="card-overlay-footer">
          <span className="card-source-text">Sources: {sourceOf(item)}</span>
          <ForYouCardMenu dark item={item} saved={saved} savedReady={savedReady} isPending={isPending} onHide={onHide} onReact={onReact} onSave={onSave} />
        </div>
      </div>
    </article>
  );
}

// ========== More For You — three-column editorial treatment with cropped top image ==========
function SamparkMoreForYouCard({ item, paletteIndex, saved, savedReady, isPending, onOpen, onSave, onHide, onReact }) {
  const image = imageOf(item);
  return (
    <article className="research-card mfy-card">
      <button className="mfy-card-image" onClick={() => onOpen(item)} type="button" aria-label={`Open dossier for ${item.title}`}>
        <CardVisual item={item} image={image} paletteIndex={paletteIndex}/>
      </button>
      <div className="research-card-body">
        <span className="research-tag">{categoryOf(item)}</span>
        <button className="sampark-card-title-btn" onClick={() => onOpen(item)} type="button"><h4>{item.title}</h4></button>
        <p className="mfy-summary">{summaryOf(item)}</p>
        <div className="card-footer">
          <span className="card-meta"><Icon name="clock" size={12} /> {timeOf(item)}</span>
          <span className="card-source-text">{sourceOf(item)}</span>
          <ForYouCardMenu item={item} saved={saved} savedReady={savedReady} isPending={isPending} onHide={onHide} onReact={onReact} onSave={onSave} />
        </div>
      </div>
    </article>
  );
}

function mapDailyItems(feed, mapper) {
  if (!feed?.daily_intelligence?.sections) return feed;
  const sections = Object.fromEntries(Object.entries(feed.daily_intelligence.sections).map(([id, values]) => [id, mapper(values)]));
  return { ...feed, daily_intelligence: { ...feed.daily_intelligence, sections, count: Object.values(sections).flat().length } };
}

function AdaptiveFeaturedCard(props) { return isResearch(props.item) ? <ResearchFeedCard item={props.item} large={props.large} featured onOpen={props.onOpen} /> : <SamparkForYouCard {...props} />; }
function AdaptiveMoreCard(props) { return isResearch(props.item) ? <ResearchFeedCard item={props.item} onOpen={props.onOpen} /> : <SamparkMoreForYouCard {...props} />; }

export default function SamparkForYou({ active = true } = {}) {
  const [status, setStatus] = useState(null);
  const [preferences, setPreferences] = useState(null);
  const [feed, setFeed] = useState(null);
  const [items, setItems] = useState([]);
  const [savedKeys, setSavedKeys] = useState(new Set());
  const [savedState, setSavedState] = useState({ status: 'loading', error: '' });
  const [openArticle, setOpenArticle] = useState(null);
  const [openResearch, setOpenResearch] = useState(null);
  const [prefsOpen, setPrefsOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [advancedPrefsOpen, setAdvancedPrefsOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionNotice, setActionNotice] = useState(null);
  const [busyActions, setBusyActions] = useState({});
  const [reviewed, setReviewed] = useState(() => new Set());
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [followingOpen, setFollowingOpen] = useState(false);
  const [followingThreads, setFollowingThreads] = useState([]);
  const [followingState, setFollowingState] = useState({ status: 'idle', error: '' });
  const [followingBusy, setFollowingBusy] = useState('');
  const moreRef = useRef(null);
  useEffect(() => {
    const refresh = () => setLoadAttempt(c => c + 1);
    window.addEventListener("techaxis:advanced-personalization", refresh);
    return () => window.removeEventListener("techaxis:advanced-personalization", refresh);
  }, []);
  const actionLocks = useRef(new Set());
  const savedRequest = useRef(0);
  const dailyRequest = useRef(0);

  useAutoDismiss(actionNotice, () => setActionNotice(null));

  const labels = useMemo(() => metaLabels(status, preferences), [status, preferences]);
  const { record, flush } = useRecommendationEvents(
    feed?.feed_request_id,
    status?.event_flush_seconds || 15,
    status?.event_batch_size || 10,
  );
  const dwellStarted = useRef(0);
  const dwellAccumulated = useRef(0);
  const [activity, setActivity] = useState(null);
  const activityRequest = useRef(0);
  const loadActivity = useCallback(async () => {
    const token = ++activityRequest.current;
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
      const res = await getViewerActivitySummary(tz);
      if (token === activityRequest.current) setActivity(res?.activity || null);
    } catch {}
  }, []);

  useEffect(() => () => { flush({ keepalive: true }); }, [flush]);

  const loadFeed = useCallback(async () => {
    dailyRequest.current += 1;
    const result = await getForYou({ limit: 20 });
    const normalized = normalizeList(result?.items || []);
    setFeed({ ...result, items: normalized });
    setItems(normalized);
    return result;
  }, []);

  // Refresh only the edition after a follow change; keep feed pages and scroll.
  const refreshDaily = useCallback(async () => {
    const ticket = ++dailyRequest.current;
    try {
      const result = await getForYou({ limit: 1 });
      if (ticket === dailyRequest.current && result?.daily_intelligence) {
        setFeed(current => current ? { ...current, daily_intelligence: result.daily_intelligence } : current);
      }
    } catch {} // Retain the previous edition if refresh fails.
  }, []);

  const loadMore = useCallback(async () => {
    if (!feed?.cursor || loadingMore) return;
    setLoadingMore(true);
    try {
      const result = await getForYou({ cursor: feed.cursor, limit: 20 });
      if (result?.cursor_reset) {
        const fresh = await getForYou({ limit: 20 });
        const normalized = normalizeList(fresh?.items || []);
        setFeed({ ...fresh, items: normalized });
        setItems(normalized);
        setActionNotice({ message: 'The edition changed — refreshed from the beginning.' });
        return;
      }
      const nextItems = normalizeList(result?.items || []);
      setItems((current) => {
        const known = new Set(current.map(articleKey));
        return [...current, ...nextItems.filter((it) => !known.has(articleKey(it)))];
      });
      setFeed((cur) => ({ ...cur, cursor: result?.cursor || null, total: result?.total ?? cur?.total, items: [...(cur?.items || []), ...nextItems] }));
    } catch (e) {
      setError(e?.message || 'Could not load more.');
    } finally {
      setLoadingMore(false);
    }
  }, [feed?.cursor, loadingMore]);

  useEffect(() => {
    if (!status?.adaptive_enabled || !active || !feed?.cursor || loadingMore || !moreRef.current || !window.IntersectionObserver) return;
    const observer = new IntersectionObserver(entries => { if (entries.some(entry => entry.isIntersecting)) loadMore(); }, { rootMargin: "160px" });
    observer.observe(moreRef.current);
    return () => observer.disconnect();
  }, [active, status?.adaptive_enabled, feed?.cursor, loading, loadingMore, loadMore]);

  const loadSavedState = useCallback(async () => {
    const requestId = savedRequest.current + 1;
    savedRequest.current = requestId;
    setSavedState((current) => ({ status: current.status === 'ready' ? 'stale' : 'loading', error: '' }));
    try {
      const saved = await getViewerSaved();
      if (savedRequest.current !== requestId) return;
      const keys = new Set(normalizeList(saved?.items || []).map(articleKey));
      setSavedKeys(keys);
      setSavedState({ status: 'ready', error: '' });
      return keys;
    } catch (nextError) {
      if (savedRequest.current !== requestId) return;
      setSavedState((current) => ({
        status: current.status === 'stale' ? 'stale-error' : 'error',
        error: nextError?.message || 'Following status could not be verified.',
      }));
    }
  }, []);

  const loadFollowing = useCallback(async () => {
    setFollowingState({ status: 'loading', error: '' });
    try {
      const response = await getFollowingThreads();
      const threads = (response?.threads || []).map((thread, index) => ({
        ...thread,
        anchor: normalizeList([thread.anchor])[0] || thread.anchor,
        updates: (thread.updates || []).map((item, idx) => normalizeList([item])[0] || item).filter(Boolean),
      })).filter((t) => t.anchor);
      setFollowingThreads(threads);
      setFollowingState({ status: 'ready', error: '' });
    } catch (e) {
      setFollowingState({ status: 'error', error: e?.message || 'Could not open your followed stories.' });
    }
  }, []);

  const openFollowing = () => {
    setFollowingOpen(true);
    loadFollowing();
  };

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const nextStatus = await getRecommendationStatus();
        if (cancelled) return;
        setStatus(nextStatus);
        const pref = await getViewerPreferences();
        if (cancelled) return;
        const prefData = pref?.preferences || {};
        setPreferences(prefData);
        // Fresh viewer onboarding: auto-open 3-step wizard if enabled and not completed
        if (nextStatus?.enabled && nextStatus?.mode !== "paused" && !prefData?.completed_at) {
          setPrefsOpen(true);
        }
        if (nextStatus?.enabled) await loadFeed();
      } catch (nextError) {
        if (!cancelled) setError(nextError?.message || 'Could not prepare your intelligence mix.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    loadSavedState();
    loadActivity();
    return () => {
      cancelled = true;
      savedRequest.current += 1;
    };
  }, [loadAttempt, loadFeed, loadSavedState, loadActivity]);

  // Refresh lightweight private status on return, not the ranked feed.
  const wasActiveRef = useRef(active);
  useEffect(() => {
    if (active && !wasActiveRef.current) {
      const before = savedKeys;
      loadSavedState().then(keys => {
        if (status?.adaptive_enabled && keys && (keys.size !== before.size || [...keys].some(key => !before.has(key)))) refreshDaily();
      });
      loadActivity();
    }
    wasActiveRef.current = active;
  }, [active, loadSavedState, loadActivity, savedKeys, status?.adaptive_enabled, refreshDaily]);

  const reactionSignature = useMemo(() => [...new Set([...items, ...Object.values(feed?.daily_intelligence?.sections || {}).flat()].filter(item => !isResearch(item)).map(reactionIdentity).filter(Boolean))].join("|"), [items, feed?.daily_intelligence]);
  useEffect(() => {
    if (!active || !reactionSignature) return undefined;
    let cancelled = false;
    let running = false;
    const identities = reactionSignature.split('|');
    const sync = async () => {
      if (running || document.visibilityState !== 'visible') return;
      const ticket = reactionReadTicket();
      if (ticket === null) return;
      running = true;
      try {
        const result = await getViewerReactions(identities);
        if (cancelled || !reactionReadIsCurrent(ticket)) return;
        const snapshots = result?.reactions || {};
        const apply = (candidate) => {
          const identity = reactionIdentity(candidate);
          return snapshots[identity] ? { ...candidate, reactions: snapshots[identity] } : candidate;
        };
        setItems((current) => current.map(apply));
        setFeed(current => mapDailyItems(current, section => section.map(apply)));
        setOpenArticle((current) => current ? apply(current) : current);
      } catch {} finally { running = false; }
    };
    sync();
    const timer = window.setInterval(sync, 12000);
    window.addEventListener('focus', sync);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      window.removeEventListener('focus', sync);
    };
  }, [active, reactionSignature]);

  useEffect(() => {
    const onReaction = (event) => {
      const update = event.detail;
      if (!update?.snapshot) return;
      const apply = item => matchesReactionUpdate(item, update)
        ? withReactionSnapshot(item, update.snapshot) : item;
      setItems(current => current.map(apply));
      setFeed(current => mapDailyItems(current, section => section.map(apply)));
      setOpenArticle(current => current ? apply(current) : current);
      // Refresh the actual weekly counter when any surface confirms a vote.
      if (active) loadActivity();
    };
    window.addEventListener(REACTION_UPDATED, onReaction);
    return () => window.removeEventListener(REACTION_UPDATED, onReaction);
  }, [active, loadActivity]);

  const runItemAction = async (action, item, work) => {
    const baseKey = articleKey(item);
    const key = `${baseKey}::${action}`;
    if (actionLocks.current.has(key)) return;
    actionLocks.current.add(key);
    setBusyActions((current) => ({ ...current, [key]: true }));
    setError('');
    try {
      return await work();
    } finally {
      actionLocks.current.delete(key);
      setBusyActions((current) => {
        const next = { ...current };
        delete next[key];
        return next;
      });
    }
  };
  const isPending = (item, action) => {
    const base = articleKey(item);
    return Boolean(busyActions[`${base}::${action}`]);
  };
  const isBusy = (item) => {
    const base = articleKey(item);
    return Boolean(busyActions[`${base}::reaction`] || busyActions[`${base}::save`] || busyActions[`${base}::hide`]);
  };

  const shouldRecordPassive = () => {
    if (expectedKnoxPrincipal()) return status?.mode !== 'paused' && !feed?.personalization_paused;
    try {
      const s = readSamparkSettings();
      if (s.personalizedFeed === false) return false;
    } catch {}
    return status?.mode !== 'paused';
  };

  const openDossier = (item) => {
    if (isResearch(item)) { setOpenResearch(item); return; }
    dwellAccumulated.current = 0;
    dwellStarted.current = document.visibilityState === 'visible' ? Date.now() : 0;
    setOpenArticle(item);
    setReviewed((current) => {
      const next = new Set(current);
      next.add(articleKey(item));
      return next;
    });
    if (shouldRecordPassive()) record('dossier_open', item, { section: 'for_you' });
  };

  const closeDossier = () => {
    const activeMs = dwellAccumulated.current + (dwellStarted.current ? Date.now() - dwellStarted.current : 0);
    const didRecord = openArticle && activeMs >= 5000 && shouldRecordPassive();
    if (didRecord) record('dossier_dwell', openArticle, { active_ms: activeMs, section: 'dossier' });
    dwellStarted.current = 0;
    dwellAccumulated.current = 0;
    setOpenArticle(null);
    flush();
    if (didRecord) setTimeout(() => loadActivity(), 900);
  };

  useEffect(() => {
    if (active) return;
    if (openArticle) closeDossier();
    setOpenResearch(null);
    setFollowingOpen(false);
    flush({ keepalive: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  useEffect(() => {
    if (!active || !openArticle) return undefined;
    const handleVisibility = () => {
      if (document.visibilityState === 'hidden' && dwellStarted.current) {
        dwellAccumulated.current += Date.now() - dwellStarted.current;
        dwellStarted.current = 0;
      } else if (document.visibilityState === 'visible' && !dwellStarted.current) {
        dwellStarted.current = Date.now();
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);
    return () => document.removeEventListener('visibilitychange', handleVisibility);
  }, [active, openArticle]);

  const toggleSave = async (item) => {
    if (savedState.status !== 'ready') {
      setError('Following status must be verified before it can be changed.');
      return;
    }
    const key = articleKey(item);
    if (actionLocks.current.has(`${key}::save`)) return;
    const wasSaved = savedKeys.has(key);
    // optimistic immediate update
    setSavedKeys((current) => {
      const next = new Set(current);
      if (wasSaved) next.delete(key);
      else next.add(key);
      return next;
    });
    setActionNotice({ message: wasSaved ? 'Removed from followed stories.' : 'Saved and followed privately.' });
    return runItemAction('save', item, async () => {
      try {
        if (wasSaved) await removeSavedArticle(item);
        else await saveArticleForLater(item);
        if (status?.adaptive_enabled) refreshDaily();
        setTimeout(() => loadActivity(), 700);
      } catch (e) {
        // precise rollback
        setSavedKeys((current) => {
          const next = new Set(current);
          if (wasSaved) next.add(key);
          else next.delete(key);
          return next;
        });
        setActionNotice({ message: e?.message || 'Follow action failed' });
        throw e;
      }
    });
  };

  const hide = async (item) => {
    const key = articleKey(item);
    if (actionLocks.current.has(`${key}::hide`)) return;
    const captured = item;
    const { prevKey, nextKey, idx: capturedIndex } = findNeighbors(items, key);
    // optimistic immediate hide via pure helper
    setItems((current) => hideOptimistic(current, key));
    setActionNotice({ message: 'Hidden only from your feed.' });
    return runItemAction('hide', item, async () => {
      try {
        await hideArticleForViewer(item);
        setFeed(current => mapDailyItems(current, section => section.filter(value => articleKey(value) !== key)));
        record('hide', item);
        setTimeout(() => loadActivity(), 700);
      } catch (e) {
        if (capturedIndex >= 0) setItems((current) => hideRollback(current, captured, prevKey, nextKey, capturedIndex));
        setActionNotice({ message: e?.message || 'Hide failed' });
        throw e;
      }
    });
  };

  const handleSourceOpen = (item) => { if (shouldRecordPassive()) record('source_open', item, { section: 'dossier' }); };
  const handleWhyOpen = (item) => { if (shouldRecordPassive()) record('why_this_story_open', item, { section: 'dossier' }); };

  const unfollowThread = async (thread) => {
    const key = articleKey(thread.anchor);
    if (followingBusy) return;
    setFollowingBusy(key);
    try {
      await removeSavedArticle(thread.anchor);
      setFollowingThreads((cur) => cur.filter((t) => articleKey(t.anchor) !== key));
      setSavedKeys((cur) => {
        const next = new Set(cur);
        next.delete(key);
        return next;
      });
      setActionNotice({ message: 'Unfollowed.' });
      if (status?.adaptive_enabled) refreshDaily();
    } catch (e) {
      setError(e?.message || 'Could not unfollow.');
    } finally {
      setFollowingBusy('');
    }
  };

  const react = async (item, reaction) => {
    const key = articleKey(item);
    if (actionLocks.current.has(`${key}::reaction`)) return;
    const prevSnap = item.reactions || { like_count: 0, dislike_count: 0, viewer_reaction: 'neutral' };
    const cur = prevSnap.viewer_reaction || 'neutral';
    const nextReaction = cur === reaction ? 'neutral' : reaction;
    const optimistic = (() => {
      let lc = Number(prevSnap.like_count || 0);
      let dc = Number(prevSnap.dislike_count || 0);
      if (cur === 'like') lc = Math.max(0, lc - 1);
      if (cur === 'dislike') dc = Math.max(0, dc - 1);
      if (nextReaction === 'like') lc += 1;
      if (nextReaction === 'dislike') dc += 1;
      return { like_count: lc, dislike_count: dc, viewer_reaction: nextReaction };
    })();
    const applyOptimistic = (candidate) => articleKey(candidate) === key ? { ...candidate, reactions: optimistic } : candidate;
    // optimistic immediate update with correct counts for neutral→like, like→neutral, like→dislike, etc.
    setItems((currentItems) => currentItems.map(applyOptimistic));
    setOpenArticle((currentArticle) => currentArticle && articleKey(currentArticle) === key ? applyOptimistic(currentArticle) : currentArticle);
    return runItemAction('reaction', item, async () => {
      try {
        const response = await setViewerReaction(item, nextReaction);
        const snap = { like_count: response.like_count, dislike_count: response.dislike_count, viewer_reaction: response.viewer_reaction };
        const applyServer = (candidate) => articleKey(candidate) === key ? { ...candidate, reactions: snap } : candidate;
        // reconcile with authoritative server response
        setItems((currentItems) => currentItems.map(applyServer));
        setOpenArticle((currentArticle) => currentArticle && articleKey(currentArticle) === key ? applyServer(currentArticle) : currentArticle);
        setActionNotice({ message: nextReaction === 'neutral' ? 'Reaction removed.' : `Your ${nextReaction} was counted.` });
        setTimeout(() => loadActivity(), 700);
      } catch (e) {
        // precise rollback
        const rollback = (candidate) => articleKey(candidate) === key ? { ...candidate, reactions: prevSnap } : candidate;
        setItems((currentItems) => currentItems.map(rollback));
        setOpenArticle((currentArticle) => currentArticle && articleKey(currentArticle) === key ? rollback(currentArticle) : currentArticle);
        setActionNotice({ message: e?.message || 'Reaction failed' });
      }
    });
  };

  // Five is a layout number, not a feed cap. Backend dictates count (limit 20 + cursor).
  // We keep the stable snapshot; pagination can extend far beyond 20 when cursor permits.
  const featured = items.slice(0, 5);
  const remaining = items.slice(5);

  const formatTrend = (current, previous, trend, state) => {
    if (state === 'new') return 'New';
    if (state === 'stable' && current === 0 && previous === 0) return '—';
    if (trend === null || trend === undefined) return '—';
    if (trend === 0) return '—';
    const sign = trend > 0 ? '↑' : '↓';
    return `${sign} ${Math.abs(trend)}%`;
  };
  const newsTrendLabel = activity ? `${formatTrend(activity.news_read.today, activity.news_read.yesterday, activity.news_read.trend_percent, activity.news_read.trend_state)} vs yesterday` : '—';
  const likesTrendLabel = activity ? `${formatTrend(activity.likes.this_week, activity.likes.last_week, activity.likes.trend_percent, activity.likes.trend_state)} vs last week` : '—';
  const newsTrendUp = (activity?.news_read?.trend_percent ?? 0) > 0;
  const likesTrendUp = (activity?.likes?.trend_percent ?? 0) > 0;
  const activeDaysMonth = activity?.active_days ? Number(activity.active_days.this_month ?? activity.active_days.total_30d ?? 0) : 0;
  const activeDays30d = activity?.active_days ? Number(activity.active_days.total_30d ?? 0) : 0;
  const chips = useMemo(() => prefChipItems(status, preferences), [status, preferences]);

  const removePrefChip = async (chip) => {
    if (!chip || chip.locked || !chip.group || !chip.id) return;
    const prev = preferences || {};
    const next = {
      ...prev,
      topics: Array.isArray(prev.topics) ? [...prev.topics] : [],
      outcomes: Array.isArray(prev.outcomes) ? [...prev.outcomes] : [],
      source_families: prev.source_families || [],
      regions: prev.regions || ['balanced'],
      surprise_me: prev.surprise_me !== false,
    };
    if (chip.group === 'topics') next.topics = next.topics.filter((id) => id !== chip.id);
    else if (chip.group === 'outcomes') next.outcomes = next.outcomes.filter((id) => id !== chip.id);
    else return;
    setPreferences(next);
    try {
      await updateViewerPreferences(next);
      setActionNotice({ message: 'Preference removed.' });
      setLoadAttempt((c) => c + 1);
    } catch (e) {
      setPreferences(prev);
      setActionNotice({ message: e?.message || 'Could not remove preference.' });
    }
  };

  if (loading) {
    return (
      <div className="sampark-for-you-page">
        <div className="sampark-for-you-loading" role="status"><span className="sampark-spinner" /> Preparing your intelligence mix…</div>
      </div>
    );
  }

  if (error && !feed) {
    return (
      <div className="sampark-for-you-page">
        <div className="sampark-for-you-error" role="alert"><Icon name="warning" size={20} /><p>{error}</p><button className="btn-primary" onClick={() => { setError(''); setLoading(true); setLoadAttempt((c) => c + 1); }} type="button">Try again</button></div>
      </div>
    );
  }

  if (status && !status.enabled) {
    return (
      <div className="sampark-for-you-page">
        <div className="sampark-for-you-disabled" role="status"><Icon name="sparkle" size={22} /><h2>For You is ready for its pilot</h2><p>The recommendation service is installed but disabled by configuration. Your shared Briefing remains unchanged.</p></div>
      </div>
    );
  }

  return (
    <div className="sampark-for-you-page">
      {actionNotice && <div className="sampark-for-you-feedback" role="status"><span>{actionNotice.message}</span><button aria-label="Dismiss" onClick={() => setActionNotice(null)} type="button"><Icon name="x" size={14} /></button></div>}
      {['error', 'stale-error'].includes(savedState.status) && <div className="sampark-for-you-feedback is-error" role="alert"><span>{savedState.error}</span> <button onClick={loadSavedState} type="button">Retry</button></div>}

      {/* Adaptive viewers get a private profile; legacy viewers retain the old controls. */}
      {status?.adaptive_enabled ? <IntelligenceProfileBar paused={Boolean(feed?.personalization_paused || status?.mode === 'paused')} preferences={preferences} onOpen={() => setProfileOpen(true)}/> : <section className="sampark-preferences-bar" aria-label="Your preferences">
        <span className="sampark-pref-label">Your Preferences:</span>
        <div className="sampark-pref-tags">
          {chips.map((chip) => (
            <span className="sampark-pref-tag" key={`${chip.group}:${chip.id}:${chip.label}`}>
              {chip.label}
              {!chip.locked && (
                <button aria-label={`Remove ${chip.label}`} className="remove-tag" onClick={() => removePrefChip(chip)} type="button">
                  <Icon name="x" size={12} />
                </button>
              )}
            </span>
          ))}
        </div>
        <button className="sampark-view-prefs-link view-prefs-link" onClick={() => setPrefsOpen(true)} type="button">View Preferences</button>
      </section>}

      {status?.adaptive_enabled && feed?.daily_intelligence && <DailyIntelligence edition={feed.daily_intelligence} onFollowing={openFollowing} onOpen={item => openDossier(normalizeList([item])[0] || item)} onExpand={() => { record("daily_briefing_open", null, { section: "daily_intelligence" }); flush(); }} />}

      {/* 2. Activity metrics — one unified four-column panel */}
      <section className="sampark-activity-section activity-section" aria-labelledby="sampark-activity-title">
        <div className="sampark-metrics-grid metrics-grid">
          <div className="sampark-metric-card metric-card">
            <span className="sampark-metric-icon metric-icon blue"><Icon name="eye" size={18} /></span>
            <span className="sampark-metric-text">
              <span className="sampark-metric-label metric-label">News read</span>
              <span className="sampark-metric-value metric-value">{activity ? activity.news_read.today : 0}</span>
            </span>
            <span className={`sampark-metric-trend metric-trend${newsTrendUp ? ' up' : ''}`}>{activity ? newsTrendLabel : '—'}</span>
          </div>
          <div className="sampark-metric-card metric-card">
            <span className="sampark-metric-icon metric-icon green"><Icon name="thumbsUp" size={18} /></span>
            <span className="sampark-metric-text">
              <span className="sampark-metric-label metric-label">Likes</span>
              <span className="sampark-metric-value metric-value">{activity ? activity.likes.this_week : 0}</span>
            </span>
            <span className={`sampark-metric-trend metric-trend${likesTrendUp ? ' up' : ''}`}>{activity ? likesTrendLabel : '—'}</span>
          </div>
          <button className="sampark-metric-card metric-card is-interactive" onClick={openFollowing} type="button" aria-label={`Open following, ${activity ? activity.following.total : savedKeys.size} stories`}>
            <span className="sampark-metric-icon metric-icon purple"><Icon name="bookmark" size={18} /></span>
            <span className="sampark-metric-text">
              <span className="sampark-metric-label metric-label">Follows</span>
              <span className="sampark-metric-value metric-value">{activity ? activity.following.total : savedKeys.size}</span>
            </span>
            <span className="sampark-metric-trend metric-trend">Total</span>
          </button>
          <div className="sampark-metric-card metric-card">
            <span className="sampark-metric-icon metric-icon blue"><Icon name="calendar" size={18} /></span>
            <span className="sampark-metric-text">
              <span className="sampark-metric-label metric-label">Active Days</span>
              <span className="sampark-metric-value metric-value">{activeDaysMonth}</span>
            </span>
            <span className="sampark-metric-trend metric-trend">{activeDays30d} in 30d</span>
          </div>
        </div>
      </section>

      {/* 3. News Selected For You — one lead + four overlay cards */}
      <section className="sampark-news-for-you news-for-you" aria-labelledby="sampark-selected-title">
        <h3 className="sampark-section-title section-title" id="sampark-selected-title">{status?.adaptive_enabled ? "Intelligence Selected For You" : "News Selected For You"}</h3>
        {featured.length ? (
          <>
            <div className="sampark-foryou-grid foryou-grid">
              <AdaptiveFeaturedCard
                isPending={isPending}
                item={featured[0]}
                paletteIndex={0}
                large
                onHide={hide}
                onOpen={openDossier}
                onReact={react}
                onSave={toggleSave}
                saved={savedKeys.has(articleKey(featured[0]))}
                savedReady={savedState.status === 'ready'}
              />
              <div className="sampark-news-card-small-grid news-card-small-grid">
                {featured.slice(1).map((item,index) => (
                  <AdaptiveFeaturedCard
                    isPending={isPending}
                    item={item}
                    paletteIndex={index+1}
                    key={articleKey(item)}
                    onHide={hide}
                    onOpen={openDossier}
                    onReact={react}
                    onSave={toggleSave}
                    saved={savedKeys.has(articleKey(item))}
                    savedReady={savedState.status === 'ready'}
                  />
                ))}
              </div>
            </div>

            {/* 4. More For You — three-column editorial treatment */}
            {remaining.length ? (
              <div className="sampark-for-you-remaining more-for-you">
                <h3 className="sampark-section-title section-title">More For You</h3>
                <div className="sampark-for-you-more-grid more-foryou-grid">
                  {remaining.map((item,index) => (
                    <AdaptiveMoreCard
                      isPending={isPending}
                      item={item}
                      paletteIndex={featured.length+index}
                      key={articleKey(item)}
                      onHide={hide}
                      onOpen={openDossier}
                      onReact={react}
                      onSave={toggleSave}
                      saved={savedKeys.has(articleKey(item))}
                      savedReady={savedState.status === 'ready'}
                    />
                  ))}
                </div>
              </div>
            ) : null}

            {feed?.cursor && (
              <div className="sampark-load-more" ref={moreRef}>
                <button className="btn-primary" disabled={loadingMore} onClick={loadMore} type="button">
                  {loadingMore ? 'Loading…' : `Load more · ${feed?.total ? `${Math.max(0, feed.total - items.length)} remaining` : 'more recommendations'}`}
                </button>
                <span className="sampark-load-hint">{items.length} of {feed?.total ?? '—'} ranked for you</span>
              </div>
            )}
          </>
        ) : (
          <div className="sampark-for-you-empty"><Icon name="sparkle" size={22} /><p>Your mix is waiting for fresh signals. Tune your interests or open the shared Briefing.</p><button className="btn-primary" onClick={() => setPrefsOpen(true)} type="button">Tune interests</button></div>
        )}
      </section>

      {status?.adaptive_enabled && <IntelligenceProfile open={active && profileOpen && !prefsOpen && !advancedPrefsOpen && !followingOpen} preferences={preferences} taxonomy={status?.taxonomy} options={feed?.onboarding} diagnostics={feed?.diagnostics} paused={Boolean(feed?.personalization_paused || status?.mode === 'paused')} followingCount={savedState.status === 'ready' ? savedKeys.size : null} onClose={() => setProfileOpen(false)} onRefine={() => { setProfileOpen(false); setPrefsOpen(true); }} onAdvanced={() => { setProfileOpen(false); setAdvancedPrefsOpen(true); }} onFollowing={() => { setProfileOpen(false); openFollowing(); }}/>}
      {status?.adaptive_enabled && <SamparkPreferencesModal initial={preferences} open={active && advancedPrefsOpen} taxonomy={status?.taxonomy} onClose={() => setAdvancedPrefsOpen(false)} onSaved={next => { setPreferences(next); setLoadAttempt(c => c + 1); }}/>}
      {status?.adaptive_enabled ? <AdaptiveOnboarding open={active && prefsOpen} options={feed?.onboarding} initial={preferences} onClose={() => setPrefsOpen(false)} onSaved={next => { setPreferences(next); setLoadAttempt(c => c + 1); }} /> : <SamparkPreferencesModal
        initial={preferences}
        onClose={() => setPrefsOpen(false)}
        onSaved={(next) => { setPreferences(next); setLoadAttempt((c) => c + 1); }}
        open={active && prefsOpen}
        taxonomy={status?.taxonomy}
      />}
      <SamparkFollowingModal
        busy={followingBusy}
        error={followingState.status === 'error' ? followingState.error : ''}
        loading={followingState.status === 'loading'}
        onClose={() => setFollowingOpen(false)}
        onOpenArticle={(item) => { setFollowingOpen(false); openDossier(item); }}
        onRetry={loadFollowing}
        onUnfollow={unfollowThread}
        open={active && followingOpen}
        threads={followingThreads}
      />
      {active && openResearch && <ForYouResearchDossier key={openResearch.content_type + ":" + openResearch.artifact_id} item={openResearch} onClose={() => setOpenResearch(null)} />}
      <ArticleModal
        item={active && openArticle ? withReactionSnapshot(openArticle,
          items.find(candidate => reactionIdentity(candidate) === reactionIdentity(openArticle))?.reactions) : null}
        variant="for-you"
        onClose={closeDossier}
        onHide={async (item) => { closeDossier(); await hide(item); }}
        onVote={react}
        onSave={savedState.status === 'ready' ? toggleSave : undefined}
        onSourceOpen={handleSourceOpen}
        onWhyThisStory={handleWhyOpen}
        isSaved={openArticle ? savedKeys.has(articleKey(openArticle)) : false}
      />
    </div>
  );
}
