import HuntLeaderboard from './discovery-hunt/HuntLeaderboard.jsx';
import React, { useEffect, useRef, useState } from 'react';
import { NavLink, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import Icon from '../news-scrapper/components/Icon.jsx';
import { trackEvent, clearApiReadCache, getBriefingMeta, getAccessCapabilities, getRecommendationStatus, getViewerPreferences, getViewerProfile, updateViewerPreferences } from '../news-scrapper/api.js';
import { useLanguage } from '../news-scrapper/translation/LanguageProvider.jsx';
import { useSamparkAuth } from './auth/SamparkAuthContext.jsx';
import SamparkSearchResults from './SamparkSearchResults.jsx';
import SamparkSettingsModal, { readSamparkSettings } from './SamparkSettingsModal.jsx';
import { viewerStorageNamespace, settingsStorageKey, isKnoxMode } from './auth/samparkIdentity.js';
import SamparkForYou from './SamparkForYou.jsx';
import SamparkAllNews from './all-news/AllNewsPage.jsx';
import SamparkResearch from './SamparkResearch.jsx';
import SamparkSamsungNews from './SamparkSamsungNews.jsx';
import SamparkCreate from './SamparkCreate.jsx';
import SamparkCreateModal from './create-news/SamparkCreateModal.jsx';
import SamparkNotificationBell from './shared/SamparkNotificationBell.jsx';
import SharedArticleReader from './shared/SharedArticleReader.jsx';
import CardShareHost from './shared/CardShareHost.jsx';
import DiscoveryHunt from './discovery-hunt/DiscoveryHunt.jsx';
import { searchClearTarget, searchSubmitTarget } from './searchNav.js';
import SamparkLogin from './SamparkLogin.jsx';
import SamparkFollowing from './SamparkFollowing.jsx';
import SamparkHidden from './SamparkHidden.jsx';
import SamparkHistory from './SamparkHistory.jsx';
import SamparkVoc from './SamparkVoc.jsx';
import SamparkReview from './SamparkReview.jsx';
import SamparkApproved from './SamparkApproved.jsx';
import SamparkGatekeeper from './SamparkGatekeeper.jsx';
import SamparkSources from './SamparkSources.jsx';
import SamparkScheduler from './SamparkScheduler.jsx';
import SamparkAnalytics from './SamparkAnalytics.jsx';
import SamparkAccess from './SamparkAccess.jsx';
import { WorkspaceActivity } from './shared/WorkspaceActivity.jsx';
import useActiveEngagement from './shared/useActiveEngagement.js';
import { activitySurface } from './shared/activeTime.js';
import {
  WORKSPACE_DATA_CHANGE, NEWS_WORKSPACES, workspaceKey, visitWorkspace,
  invalidateWorkspaces, refreshWorkspace, workspacesForMutation, workspaceScope, briefingRevision,
} from './shared/workspaceRetention.js';
import './sampark.css';
import './search.css';
const SEARCH_HISTORY_KEY = 'sampark-search-history-v1';
const LEGACY_SEARCH_HISTORY_KEY = 'sampark-search-history-v1';

function getNamespacedHistoryKey(viewer) {
  const principal = String(viewer?.principal || '').trim();
  return `${SEARCH_HISTORY_KEY}:${viewerStorageNamespace(principal)}`;
}

function readSearchHistoryForViewer(viewer) {
  try {
    // Prefer privacy: if old global key exists and viewer is known, remove it (do not migrate)
    if (viewer?.principal && window.localStorage.getItem(LEGACY_SEARCH_HISTORY_KEY)) {
      window.localStorage.removeItem(LEGACY_SEARCH_HISTORY_KEY);
    }
    const key = getNamespacedHistoryKey(viewer);
    const value = JSON.parse(window.localStorage.getItem(key) || '[]');
    return Array.isArray(value) ? value.filter(Boolean).slice(0, 12) : [];
  } catch {
    return [];
  }
}

function ForYouStructure({ active = true }) {
  return <SamparkForYou active={active} />;
}

function AllNewsStructure({ capabilities = [], active = true, viewerName = '' }) {
  return <SamparkAllNews active={active} capabilities={capabilities} viewerName={viewerName} />;
}

function ResearchStructure({ active = true }) {
  return <SamparkResearch active={active} />;
}

function SamsungStructure({ active = true }) {
  return <SamparkSamsungNews active={active} />;
}

// Lazy retained routes keep data, filters and loaded pages. The location
// override isolates each inactive workspace from another tab's deep links.
function RetainedMainWorkspaces({ location, capabilities, viewerName = '' }) {
  const [state, setState] = useState(() => visitWorkspace({ active: null, entries: {} }, location));
  const current = state.location === location ? state : visitWorkspace(state, location);
  if (current !== state) setState(current);

  const revisionRef = useRef('');
  useEffect(() => {
    const onMutation = (event) => {
      const path = String(event?.detail?.url || '').split('?')[0];
      const keys = workspacesForMutation(path, event?.detail?.method);
      if (!keys.length) return;
      // A successful preference write invalidates API reads before this event.
      // Remount only the active For You workspace; do not leave a Refresh banner.
      if (path.startsWith('/viewer/preferences') || path === '/viewer/personalization/reset') {
        setState(value => value.active === 'for-you' ? refreshWorkspace(value, 'for-you') : invalidateWorkspaces(value, keys));
      } else {
        setState(value => invalidateWorkspaces(value, keys));
      }
    };
    window.addEventListener(WORKSPACE_DATA_CHANGE, onMutation);
    let disposed = false;
    let running = false;
    const checkEdition = async () => {
      if (running || document.visibilityState !== 'visible') return;
      running = true;
      try {
        const revision = briefingRevision(await getBriefingMeta());
        if (disposed || !revision) return;
        if (revisionRef.current && revisionRef.current !== revision) {
          clearApiReadCache();
          setState((value) => invalidateWorkspaces(value, NEWS_WORKSPACES));
        }
        revisionRef.current = revision;
      } catch {
        // Keep existing content available during metadata failures.
      } finally { running = false; }
    };
    checkEdition();
    const timer = window.setInterval(checkEdition, 60_000);
    window.addEventListener('focus', checkEdition);
    return () => {
      disposed = true;
      window.clearInterval(timer);
      window.removeEventListener('focus', checkEdition);
      window.removeEventListener(WORKSPACE_DATA_CHANGE, onMutation);
    };
  }, []);

  return Object.entries(current.entries).map(([key, entry]) => {
    const active = key === current.active;
    return <div className="sampark-retained-workspace" data-workspace={key}
      hidden={!active} key={key} style={active ? undefined : { display: 'none' }}>
      {active && entry.dirty && <div className="sampark-workspace-refresh" role="status">
        <span>Updated content is available.</span>
        <button className="btn-secondary" onClick={() => setState((value) => refreshWorkspace(value, key))} type="button">Refresh</button>
      </div>}
      <WorkspaceActivity.Provider value={active}>
        <Routes location={entry.location} key={entry.revision}>
          <Route path="/for-you" element={<ForYouStructure active={active} />} />
          <Route path="/all-news" element={<AllNewsStructure active={active} capabilities={capabilities} viewerName={viewerName} />} />
          <Route path="/research" element={<ResearchStructure active={active} />} />
          <Route path="/research/*" element={<ResearchStructure active={active} />} />
          <Route path="/samsung-news" element={<SamsungStructure active={active} />} />
        </Routes>
      </WorkspaceActivity.Provider>
    </div>;
  });
}

export default function SamparkApp() {
  const location = useLocation();
  const navigate = useNavigate();
  const query = new URLSearchParams(location.search).get('q') || '';
  const [searchDraft, setSearchDraft] = useState(query);
  const [searchHistory, setSearchHistory] = useState({ owner: '', items: [] });
  const [settings, setSettings] = useState(readSamparkSettings);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [viewer, setViewer] = useState(null);
  const [capabilities, setCapabilities] = useState([]);
  const [serviceError, setServiceError] = useState('');
  const returnPath = useRef('/for-you');
  const lastAnalyticsPath = useRef('');
  useActiveEngagement(viewer?.principal, location.pathname);
  const { language, setLanguage, translationState } = useLanguage();

  useEffect(() => {
    setSearchDraft(
      location.pathname === '/search'
        ? query
        : '',
    );
    if (location.pathname !== '/search') {
      returnPath.current =
        `${location.pathname}${location.search || ''}${location.hash || ''}`;
    }
  }, [
    location.pathname,
    location.search,
    location.hash,
    query,
  ]);

  const auth = (() => {
    try { return useSamparkAuth(); } catch { return null; }
  })();

  // Sync viewer/capabilities from auth seam (cookie-primary), keep local state for greeting
  useEffect(() => {
    if (!auth) return;
    setViewer(auth.viewer);
    setCapabilities(auth.capabilities);
    setServiceError(auth.error || '');
  }, [auth?.viewer, auth?.capabilities, auth?.error]);

  // Route changes, not retained workspace mounts, define actual visits.
  // Wait for the server-issued viewer identity; never send query strings.
  useEffect(() => {
    if (!viewer?.principal) return;
    const surface = activitySurface(location.pathname);
    if (!surface) return;
    const key = viewer.principal + ':' + surface;
    if (lastAnalyticsPath.current === key) return;
    lastAnalyticsPath.current = key;
    trackEvent(undefined, 'workspace_visit', { surface }).catch(() => {});
  }, [viewer?.principal, location.pathname]);

  // Reload search history when viewer identity becomes known (per-viewer namespace)
  useEffect(() => {
    if (viewer?.principal) {
      if (isKnoxMode(viewer.identity_mode)) setSettings(readSamparkSettings());
      setSearchHistory({ owner: viewer.principal, items: readSearchHistoryForViewer(viewer) });
    }
  }, [viewer?.principal]);

  // Recommendation status remains viewer-specific, fetched once; also mirror server authoritative search history preference
  useEffect(() => {
    if (!viewer?.principal) return undefined;
    let cancelled = false;
    getRecommendationStatus().then((result) => {
      if (cancelled) return;
      setSettings((current) => {
        const next = { ...current, personalizedFeed: result?.mode !== 'paused' };
        if (isKnoxMode(viewer?.identity_mode)) {
          try { window.localStorage.setItem(settingsStorageKey(), JSON.stringify(next)); } catch {}
        }
        return next;
      });
    }).catch(() => { });
    getViewerPreferences().then((result) => {
      if (cancelled) return;
      const pref = result?.preferences || {};
      const serverRemember = typeof pref.remember_search_history === 'boolean' ? pref.remember_search_history : typeof pref.rememberSearchHistory === 'boolean' ? pref.rememberSearchHistory : null;
      if (serverRemember !== null) {
        setSettings((current) => {
          if (current.saveSearchHistory === serverRemember) return current;
          const next = { ...current, saveSearchHistory: serverRemember };
          // localStorage is responsive cache, not authority
          window.localStorage.setItem(settingsStorageKey(), JSON.stringify(next));
          return next;
        });
        if (!serverRemember) {
          // clear cache when server says off
          try {
            window.localStorage.removeItem(getNamespacedHistoryKey(viewer));
            window.localStorage.removeItem(SEARCH_HISTORY_KEY);
          } catch { }
          setSearchHistory({ owner: '', items: [] });
        }
      }
    }).catch(() => { });
    return () => { cancelled = true; };
  }, [viewer?.principal]);

  // Allow SamparkSearchResults privacy panel to open settings and focus Remember Search History
  useEffect(() => {
    const handler = (e) => {
      setSettingsOpen(true);
      const focus = e?.detail?.focus;
      if (focus) {
        setTimeout(() => {
          const el = document.querySelector('[data-focus="remember_search_history"] input, input[aria-label="Remember Search History"]');
          if (el) { el.focus(); el.scrollIntoView({ block: 'center' }); }
        }, 100);
      }
    };
    window.addEventListener('sampark-open-settings', handler);
    return () => window.removeEventListener('sampark-open-settings', handler);
  }, []);

  const refreshAccess = async () => {
    if (auth?.refresh) {
      await auth.refresh();
      return;
    }
    const response = await getAccessCapabilities();
    setCapabilities(Array.isArray(response?.capabilities) ? response.capabilities : []);
  };

  const submitSearch = (event) => {
    event?.preventDefault();
    const clean = searchDraft.trim().slice(0, 200);
    if (!clean) {
      // Inside Search, an empty submit stays in the workspace (empty prompt);
      // elsewhere it returns to the previous route.
      const target =
        searchSubmitTarget(
          location.pathname,
          '',
          returnPath.current,
        );
      navigate(
        target,
        {
          state: {
            ...(location.state || {}),
            searchReturnPath:
              location.pathname === '/search'
                ? location.state?.searchReturnPath ||
                returnPath.current
                : returnPath.current,
          },
        },
      );
      return;
    }
    if (settings.saveSearchHistory && viewer?.principal) {
      const next = [clean, ...readSearchHistoryForViewer(viewer).filter((item) => item.toLocaleLowerCase() !== clean.toLocaleLowerCase())].slice(0, 12);
      setSearchHistory({ owner: viewer.principal, items: next });
      try { window.localStorage.setItem(getNamespacedHistoryKey(viewer), JSON.stringify(next)); } catch {}
    }
    const target =
      searchSubmitTarget(
        location.pathname,
        clean,
        returnPath.current,
      );
    navigate(
      target,
      {
        state: {
          ...(location.state || {}),
          searchReturnPath:
            location.pathname === '/search'
              ? location.state?.searchReturnPath ||
              returnPath.current
              : returnPath.current,
        },
      },
    );
  };

  const clearSearch = () => {
    setSearchDraft('');
    // Clearing inside Search keeps the user in the usable workspace.
    navigate(searchClearTarget(location.pathname, returnPath.current));
  };

  const changeLanguage = (nextLanguage) => {
    if (nextLanguage === 'ko') translationState.prepareBrowser?.();
    setLanguage(nextLanguage);
  };

  const tabClass = () => ({ isActive }) =>
    `main-tab${isActive ? ' active' : ''}`; const rawDisplayName = String(viewer?.display_name || '').trim();
  const hasName = rawDisplayName.length >= 2;
  const displayName = hasName ? rawDisplayName : '';
  const canWriteOrPublishNews = capabilities.some((capability) => [
    'contributions.create',
    'review.contributions.publish',
  ].includes(capability));
  // navigate('/create') legacy contract for tests — actual navigation uses backgroundLocation
  const backgroundLocation = location.state?.backgroundLocation || location.state?.background;
  const workspaceLocation = backgroundLocation || location;
  const workspaceCapabilities = auth?.capabilities || capabilities;
  const cacheScope = workspaceScope(auth ? auth.viewer : viewer, workspaceCapabilities,
    auth?.sessionRole, auth?.privilegedSessionActive);
  const waitingForIdentity = Boolean(auth && !auth.viewer);
  const identityFailed = waitingForIdentity && !auth.viewerLoading && !auth.capabilitiesLoading;
  const openCreateNews = () => navigate('/create', { state: { backgroundLocation: location } });
  const sharedId = !backgroundLocation && ['/all-news','/samsung-news'].includes(location.pathname)
    ? new URLSearchParams(location.search).get('article') : null;
  const closeSharedArticle = () => {
    const params = new URLSearchParams(location.search);
    params.delete('article');
    navigate({pathname:location.pathname,search:params.toString(),hash:location.hash},{replace:true});
  };
  return <div className="techscout-app">
    <a className="skip-link" href="#news-main-content">Skip to news</a>
    {/* Sampark supplies the surrounding portal chrome; TechAXis begins here. */}
    <header className="techscout-header">
      <div className="techscout-brand-row"><NavLink className="techscout-logo" to="/for-you" aria-label="Samsung TechAXis home" data-no-translate><span className="logo-samsung">Samsung</span><span className="logo-techscout techaxis-wordmark" data-no-translate>Tech<span className="techaxis-ax">AX</span>is</span></NavLink><div className="techscout-greeting"><p>{hasName ? <>Hi <span data-no-translate>{displayName}</span>! Your Personalized Technology briefing</> : 'Your Personalized Technology briefing'}</p></div></div>
      <div className="techscout-actions">
        <form className="search-bar tax-header-search" onSubmit={submitSearch} role="search" aria-label="Search Technologies News">
          <Icon name="search" size={18} className="tax-header-search-icon"/>
          <input aria-label="Search all archived news" list={settings.saveSearchHistory && viewer?.principal ? 'sampark-search-history' : undefined} onChange={(event) => setSearchDraft(event.target.value)} placeholder="Search news, companies, topics" type="search" value={searchDraft} maxLength={200}/>
          {searchDraft && <button aria-label="Clear search" title="Clear search" className="search-clear" onClick={clearSearch} type="button"><Icon name="x" size={15}/></button>}
          <button aria-label="Search Technologies News" title="Search news" className="tax-header-submit" type="submit"><Icon name="chevR" size={17}/></button>
          {settings.saveSearchHistory && viewer?.principal && <datalist id="sampark-search-history">{(searchHistory.owner === viewer.principal ? searchHistory.items : []).map((item) => <option key={item} value={item}/>)}</datalist>}
        </form>
        <label className="lang-btn" data-no-translate><Icon name="globe" size={16} /><select aria-label="Language" onChange={(event) => changeLanguage(event.target.value)} value={language}><option value="en">English</option><option value="ko">한국어</option></select></label>
        <button aria-label="Open settings" className="icon-btn settings-btn" onClick={() => setSettingsOpen(true)} type="button"><Icon name="settings" size={18} /></button>
        {capabilities.includes('voc.review') && <button aria-label="Open VOC review inbox" title="VOC review inbox" className="icon-btn settings-btn" onClick={() => navigate('/voc?view=review')} type="button"><Icon name="inbox" size={18} /></button>}
        {canWriteOrPublishNews && <SamparkNotificationBell key={cacheScope} />}
        {canWriteOrPublishNews && <button className="create-news-btn" onClick={openCreateNews} type="button"><Icon name="plus" size={16} /> Create News</button>}
      </div>
    </header>
    {serviceError && <div className="shell-status is-error" role="alert">{serviceError}</div>}
    {language === 'ko' && (translationState.translating || translationState.error) && <div className={`shell-status${translationState.error ? ' is-error' : ''}`} data-no-translate role={translationState.error ? 'alert' : 'status'}>{translationState.error ? <><span>{translationState.error}</span><button onClick={translationState.retry} type="button">Retry</button></> : <span>{translationState.phase === 'downloading' ? `한국어 번역 준비 중${translationState.downloadProgress === null ? '' : ` · ${translationState.downloadProgress}%`}` : `한국어로 번역 중 · ${translationState.completed}/${translationState.total}`}</span>}</div>}
    <div className="main-card-container">
      {/* White product-tab row inside the rounded workspace — exactly four pills */}
      <nav aria-label="TechAXis sections" className="main-tabs"><NavLink className={tabClass('/for-you')} to="/for-you"><Icon name="sparkle" size={16} />For You</NavLink><NavLink className={tabClass('/all-news')} to="/all-news"><Icon name="globe" size={16} />All News</NavLink><NavLink className={tabClass('/research')} to="/research"><Icon name="file" size={16} />Research</NavLink><NavLink className={tabClass('/samsung-news')} to="/samsung-news"><Icon name="layers" size={16} />Samsung News</NavLink>{!waitingForIdentity && !backgroundLocation && workspaceKey(location.pathname) === 'for-you' && <button type="button" className="tax-nav-preferences" onClick={() => window.dispatchEvent(new Event('techaxis:open-preferences'))}><Icon name="settings" size={16}/> View Preferences</button>}</nav>
      <main className="content-area" id="news-main-content" tabIndex={-1}>
        {!waitingForIdentity && <RetainedMainWorkspaces key={cacheScope} location={workspaceLocation} capabilities={workspaceCapabilities} viewerName={displayName} />}
        {waitingForIdentity && (identityFailed ? <div className="tsan-error" role="alert"><p>Open TechAXis through your authenticated Sampark session.</p><button className="btn-secondary" type="button" onClick={() => window.location.reload()}>Retry identity verification</button></div> : <div className="tsan-loading" role="status"><span className="sampark-spinner" /> Preparing your workspace…</div>)}
        {!waitingForIdentity && !workspaceKey(workspaceLocation.pathname) && <Routes key={cacheScope} location={workspaceLocation}>
          <Route path="/discovery-leaderboard" element={<HuntLeaderboard onBack={() => navigate('/for-you')} backLabel="Back to TechAXis"/>} /><Route path="/" element={<Navigate replace to="/for-you" />} /><Route path="/index.html" element={<Navigate replace to="/for-you" />} /><Route path="/home" element={<Navigate replace to="/all-news" />} /><Route path="/samsung-internal" element={<Navigate replace to="/samsung-news" />} /><Route path="/create" element={<SamparkCreate />} /><Route path="/login" element={<SamparkLogin />} /><Route path="/following" element={<SamparkFollowing />} /><Route path="/hidden" element={<SamparkHidden />} /><Route path="/history" element={<SamparkHistory capabilities={capabilities} />} /><Route path="/voc" element={<SamparkVoc key={cacheScope} capabilities={capabilities} />} /><Route path="/review" element={<SamparkReview capabilities={capabilities} />} /><Route path="/approved" element={<SamparkApproved capabilities={capabilities} />} /><Route path="/gatekeeper" element={<SamparkGatekeeper capabilities={capabilities} />} /><Route path="/sources" element={<SamparkSources capabilities={capabilities} />} /><Route path="/scheduler" element={<SamparkScheduler capabilities={capabilities} />} /><Route path="/analytics" element={<SamparkAnalytics capabilities={capabilities} />} /><Route path="/access" element={<SamparkAccess capabilities={capabilities} onAccessChanged={refreshAccess} viewer={auth?.viewer || viewer} />} /><Route path="/search" element={<SamparkSearchResults key={viewer?.principal || 'pending'} query={query} />} /><Route path="*" element={<Navigate replace to="/for-you" />} />
        </Routes>}
        {!waitingForIdentity && sharedId !== null && <SharedArticleReader
          key={cacheScope+':'+sharedId+':'+location.pathname} shareId={sharedId}
          workspace={location.pathname.slice(1)} onClose={closeSharedArticle}
          onWorkspace={next=>navigate({pathname:'/'+next,search:location.search},{replace:true})}/>}
        {!waitingForIdentity && backgroundLocation && (
          <Routes>
            <Route path="/create" element={<SamparkCreateModal onClose={() => navigate(-1)} />} />
          </Routes>
        )}
      </main>
    </div>
    {!waitingForIdentity && <CardShareHost key={cacheScope+':'+location.key}/>}
    {auth?.viewer?.principal && isKnoxMode(auth.viewer.identity_mode) && <DiscoveryHunt key={auth.viewer.principal} pathname={location.pathname}/>}
    <SamparkSettingsModal capabilities={capabilities} privilegedSessionActive={Boolean(auth?.privilegedSessionActive)} sessionRole={auth?.sessionRole || ''} onAccessChanged={refreshAccess} onClose={() => setSettingsOpen(false)} onSaved={async (nextSettings, nextViewer) => {
      setSettings(nextSettings); setViewer(nextViewer); if (auth?.refresh) await auth.refresh(); if (!nextSettings.saveSearchHistory) { setSearchHistory({ owner: '', items: [] }); window.localStorage.removeItem(getNamespacedHistoryKey(nextViewer || viewer)); window.localStorage.removeItem(SEARCH_HISTORY_KEY); } else if (nextViewer?.principal) { // refresh namespaced history after viewer change
        setSearchHistory({ owner: nextViewer.principal, items: readSearchHistoryForViewer(nextViewer) });
      }
    }} open={!waitingForIdentity && settingsOpen} settings={settings} viewer={viewer} />
  </div>;
}
