import React, { useEffect, useRef, useState, useMemo } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { getArchiveArticle, getViewerPreferences, searchExtractedIntelligence, getViewerSaved, saveArticleForLater, removeSavedArticle, hideArticleForViewer } from '../news-scrapper/api.js';
import { createSearchRunner } from './searchRunner.js';
import { articleKey, groupedByDate } from '../news-scrapper/utils/intelligence.js';
import { normalizeArticle, normalizeList } from '../news-scrapper/utils/normalize.js';
import Icon from '../news-scrapper/components/Icon.jsx';
import NewsArticleModal from './shared/NewsArticleModal.jsx';
import useDossierReactions from './shared/useDossierReactions.js';
import { withReactionSnapshot } from '../news-scrapper/utils/reactionSync.js';
import { sanitizeExternalUrl } from './shared/safeLink.js';
import { shouldStartSearch } from './shared/searchHelper.js';
import { searchPresentationGroups, searchDateLabel, searchHighlightParts, searchDisplayKey } from './shared/searchPresentation.js';
import './search.css';

function sourceLink(item) {
  return sanitizeExternalUrl(item?.link || item?.url || '');
}

function normalizeQuery(value) {
  return String(value || '').trim().slice(0, 200);
}

export default function SamparkSearchResults({ query: initialQuery }) {
  const location = useLocation();
  const navigate = useNavigate();
  const params = new URLSearchParams(location.search);
  const qParam = params.get('q') || initialQuery || '';
  const fromParam = params.get('from') || '';
  const toParam = params.get('to') || '';
  const sourceParam = params.get('source') || '';
  const sortParam = params.get('sort') || 'relevance';

  const [draftQ, setDraftQ] = useState(qParam);
  const [draftFrom, setDraftFrom] = useState(fromParam);
  const [draftTo, setDraftTo] = useState(toParam);
  const [draftSource, setDraftSource] = useState(sourceParam);
  const [dateError, setDateError] = useState('');
  const [state, setState] = useState({ items: [], total: 0, loading: false, error: '', has_more: false, displayKey: '' });
  const [filterOpen, setFilterOpen] = useState(false);
  const [visibleLimit, setVisibleLimit] = useState(20);
  const [rememberHistory, setRememberHistory] = useState(null);
  const [prefsLoaded, setPrefsLoaded] = useState(false);
  const runnerRef = useRef(null);
  const activeRequestKey = useRef('');
  if (!runnerRef.current) {
    runnerRef.current = createSearchRunner({
      fetchPage: async ({ query, from, to, source, sort }, signal) => {
        const apiSort = sort === 'newest' ? 'date_desc' : 'relevance';
        const response = await searchExtractedIntelligence({ query, from_date: from || undefined, to_date: to || undefined, target_sites: source || undefined, sort: apiSort, limit: 100, offset: 0 }, signal);
        if (response?.status === 'error') throw new Error(response.message || 'Search could not be completed.');
        const batch = (response?.results || []).filter(Boolean).map((item, index) => ({
          ...normalizeArticle(item, index),
          archive_date: item.archive_date || item.date,
          reader_ready: item.reader_ready === true,
        }));
        const total = Number(response?.total ?? batch.length);
        const has_more = Boolean(response?.has_more) || total > batch.length;
        return { items: batch.slice(0, 100), total, has_more, displayKey: searchDisplayKey(query, from, to, source, sort) };
      },
      onState: (patch) => {
        const requestKey = activeRequestKey.current;
        setState((c) => ({ ...c, ...patch, displayKey: patch.displayKey ?? requestKey }));
      },
    });
  }
  useEffect(() => {
    // Setup path revives the runner after a StrictMode cleanup replay, so the
    // mounted component always searches with a usable runner. Real unmount
    // stays disposed via the cleanup below.
    runnerRef.current?.activate();
    return () => runnerRef.current?.dispose();
  }, []);

  useEffect(() => {
    setDraftQ(qParam);
    setDraftFrom(fromParam);
    setDraftTo(toParam);
    setDraftSource(sourceParam);
    setVisibleLimit(20);
  }, [qParam, fromParam, toParam, sourceParam, sortParam]);

  useEffect(() => {
    let cancelled = false;
    // Fetch preferences concurrently for privacy panel only; must not delay search
    getViewerPreferences().then((r) => {
      if (cancelled) return;
      const pref = r?.preferences || {};
      if (typeof pref.remember_search_history === 'boolean') {
        setRememberHistory(pref.remember_search_history);
      } else if (typeof pref.rememberSearchHistory === 'boolean') {
        setRememberHistory(pref.rememberSearchHistory);
      }
      setPrefsLoaded(true);
    }).catch(() => { if(!cancelled) setPrefsLoaded(true); });
    return () => { cancelled = true; };
  }, []);

  const validateDates = (from, to) => {
    if (from && !/^\d{4}-\d{2}-\d{2}$/.test(from)) return 'From date must be YYYY-MM-DD';
    if (to && !/^\d{4}-\d{2}-\d{2}$/.test(to)) return 'To date must be YYYY-MM-DD';
    if (from && to && from > to) return 'From date must be before To date';
    return '';
  };

  useEffect(() => {
    // Search starts immediately from route query/filters; preference loading is concurrent and never delays/cancels/duplicates search (uses production helper)
    const cleanQuery = normalizeQuery(qParam);
    if (!shouldStartSearch(cleanQuery, true)) {
      runnerRef.current?.cancel();
      setDateError('');
      setState({ items: [], total: 0, loading: false, error: '', has_more: false, displayKey: '' });
      return;
    }
    const from = fromParam.trim();
    const to = toParam.trim();
    const source = sourceParam.trim();
    const sort = sortParam === 'newest' ? 'newest' : 'relevance';
    const validation = validateDates(from, to);
    if (validation) {
      setDateError(validation);
      runnerRef.current?.cancel();
      setState({ items: [], total: 0, loading: false, error: validation, has_more: false, displayKey: searchDisplayKey(cleanQuery, from, to, source, sort) });
      return;
    }
    setDateError('');
    // One debounced request per navigation/filter application; cleanup via runner.
    activeRequestKey.current = searchDisplayKey(cleanQuery, from, to, source, sort);
    runnerRef.current?.run({ query: cleanQuery, from, to, source, sort });
    return () => runnerRef.current?.cancel();
  }, [qParam, fromParam, toParam, sourceParam, sortParam]);

  // Error-state retry performs a real request immediately without changing the URL.
  const retrySearch = () => {
    const cleanQuery = normalizeQuery(qParam);
    if (!shouldStartSearch(cleanQuery, true)) return;
    const validation = validateDates(fromParam.trim(), toParam.trim());
    if (validation) { setDateError(validation); return; }
    setDateError('');
    activeRequestKey.current = searchDisplayKey(cleanQuery, fromParam.trim(), toParam.trim(), sourceParam.trim(), sortParam);
    runnerRef.current?.retry({
      query: cleanQuery,
      from: fromParam.trim(),
      to: toParam.trim(),
      source: sourceParam.trim(),
      sort: sortParam === 'newest' ? 'newest' : 'relevance',
    });
  };

  const cleanQuery = normalizeQuery(qParam);
  const appliedSort = sortParam === 'newest' ? 'newest' : 'relevance';
  const displayKey = searchDisplayKey(cleanQuery, fromParam.trim(), toParam.trim(), sourceParam.trim(), appliedSort);
  const currentError = state.displayKey === displayKey ? state.error : '';
  const ready = Boolean(cleanQuery) && state.displayKey === displayKey && !state.loading && !currentError;
  const searching = Boolean(cleanQuery) && !currentError && !ready;
  const [hiddenKeys,setHiddenKeys] = useState(() => new Set());
  const visibleItems = useMemo(()=>{
    let list = ready ? state.items.filter(item=>!hiddenKeys.has(articleKey(item))) : [];
    // Date filtering over rendered result space without bypassing backend contract (backend already filtered, this ensures display consistency)
    const from = fromParam.trim();
    const to = toParam.trim();
    if(from || to){
      list = list.filter(it=>{
        const d = String(it.archive_date || it.date || '').slice(0,10);
        if(!d) return true;
        if(from && d < from) return false;
        if(to && d > to) return false;
        return true;
      });
    }
    return list;
  }, [state.items, ready, fromParam, toParam, hiddenKeys]);
  const groups = searchPresentationGroups(visibleItems.slice(0, visibleLimit), appliedSort, groupedByDate);
  const activeFilters = Number(Boolean(fromParam || toParam)) + Number(Boolean(sourceParam));
  const resultCount = ready ? state.total : 0;
  const [openArticle,setOpenArticle]=useState(null);
  const openedResultKey=useRef('');
  const openedReader=useRef(null);
  const [detailRequest,setDetailRequest]=useState(null);
  const [detailError,setDetailError]=useState('');
  const [savedKeys,setSavedKeys]=useState(()=>new Set());
  const [savedReady,setSavedReady]=useState(false);
  const [actionNotice,setActionNotice]=useState('');
  const [actionBusy,setActionBusy]=useState(false);
  const actionLock=useRef(false);
  const detailGeneration=useRef(0);
  const feedback=useDossierReactions(openArticle);
  // Older backend compatibility only: hydrate the already-open reader.
  // Current search responses contain every reader display field.
  useEffect(()=>{
    if(!detailRequest)return undefined;
    const token=++detailGeneration.current;
    const controller=new AbortController();
    const item=detailRequest.item;
    getArchiveArticle({link:item.canonical_link||item.link,url:item.url,title:item.title},controller.signal)
      .then(res=>{
        if(controller.signal.aborted||token!==detailGeneration.current)return;
        if(!res?.article || typeof res.article!=='object')throw new Error('Full article details unavailable.');
        const normalized=normalizeArticle(res.article);
        if(!normalized)throw new Error('Full article details unavailable.');
        // Keep the initial identity stable for engagement, reactions and
        // modal expansion state while the rest of the article is enriched.
        const enriched={...normalized,
          id:item.id||normalized.id,
          article_id:item.article_id||normalized.article_id,
          article_key:item.article_key||normalized.article_key,
          canonical_link:item.canonical_link||normalized.canonical_link,
          url:item.url||normalized.url,
          reader_ready:true,
        };
        setOpenArticle(enriched);setDetailRequest(null);setDetailError('');
      })
      .catch(e=>{
        if(controller.signal.aborted||token!==detailGeneration.current)return;
        if(e?.status===404 || e?.status===403 || e?.status===401){
          openedReader.current=null;openedResultKey.current='';
          setOpenArticle(null);setDetailRequest(null);
          setDetailError('This article is no longer available. Refresh your search.');
          return;
        }
        setDetailError(e?.message||'Additional article details unavailable.');
      });
    return()=>{controller.abort();};
  },[detailRequest]);
  useEffect(()=>{
    detailGeneration.current+=1;
    openedReader.current=null;openedResultKey.current='';
    setOpenArticle(null);setDetailRequest(null);setDetailError('');setActionNotice('');
  },[displayKey]);
  const readerKey=openArticle ? openedResultKey.current : '';
  useEffect(()=>{
    if(!readerKey)return undefined;
    let cancelled=false;
    setSavedReady(false);
    getViewerSaved().then(res=>{
      if(cancelled)return;
      setSavedKeys(new Set(normalizeList(res?.items||[]).map(articleKey)));setSavedReady(true);
    }).catch(()=>{if(!cancelled)setActionNotice('Follow status unavailable. Close and reopen the article to retry.');});
    return()=>{cancelled=true;};
  },[readerKey]);
  const requestArticle=item=>{
    if(actionLock.current)return;
    // Commit the reader immediately. No network wait before opening.
    detailGeneration.current+=1;
    openedResultKey.current=articleKey(item);
    openedReader.current=item;
    setSavedReady(false);setDetailError('');setActionNotice('');
    setOpenArticle(item);
    setDetailRequest(item.reader_ready?null:{item});
  };
  const closeArticle=()=>{
    openedReader.current=null;openedResultKey.current='';
    detailGeneration.current+=1;
    setSavedReady(false);setOpenArticle(null);setDetailRequest(null);setDetailError('');setActionNotice('');
  };
  const saveArticle=async item=>{
    if(!savedReady||actionLock.current)return;
    const key=articleKey(item), wasSaved=savedKeys.has(key), reader=openedReader.current;
    actionLock.current=true;setActionBusy(true);setActionNotice('');
    try{
      await (wasSaved?removeSavedArticle(item):saveArticleForLater(item));
      setSavedKeys(prev=>{const next=new Set(prev);if(wasSaved)next.delete(key);else next.add(key);return next;});
    }catch(e){if(openedReader.current===reader)setActionNotice(e?.message||'Could not update followed articles.');}
    finally{actionLock.current=false;setActionBusy(false);}
  };
  const hideArticle=async (item,closeEngagement)=>{
    if(actionLock.current)return;
    const reader=openedReader.current,resultKey=openedResultKey.current;
    actionLock.current=true;setActionBusy(true);setActionNotice('');
    try{
      await hideArticleForViewer(item);
      setHiddenKeys(prev=>new Set([...prev,articleKey(item),resultKey].filter(Boolean)));
      if(openedReader.current===reader){closeEngagement();closeArticle();}
    }catch(e){if(openedReader.current===reader)setActionNotice(e?.message||'Could not hide this article.');}
    finally{actionLock.current=false;setActionBusy(false);}
  };

  const handleSubmit = (e) => {
    e?.preventDefault();
    const clean = normalizeQuery(draftQ);
    const err = validateDates(draftFrom.trim(), draftTo.trim());
    if (err) { setDateError(err); return; }
    if (!clean) {
      setDateError('Archive search needs a query. Enter a company, technology or keyword.');
      return;
    }
    const next = new URLSearchParams();
    if (clean) next.set('q', clean);
    if (draftFrom.trim()) next.set('from', draftFrom.trim());
    if (draftTo.trim()) next.set('to', draftTo.trim());
    if (draftSource.trim()) next.set('source', draftSource.trim());
    if (appliedSort) next.set('sort', appliedSort);
    const target = `/search?${next.toString()}`;
    setDateError('');
    if (searchDisplayKey(clean, draftFrom.trim(), draftTo.trim(), draftSource.trim(), appliedSort) === displayKey) {
      if (currentError) retrySearch();
      return;
    }
    navigate(target, { state: location.state });
  };

  const handleClear = () => {
    setDraftQ('');
    setDraftFrom('');
    setDraftTo('');
    setDraftSource('');
    setDateError('');
    navigate('/search', { state: location.state });
  };

  const clearFilters = () => {
    setDraftFrom(''); setDraftTo(''); setDraftSource(''); setDateError('');
    const next = new URLSearchParams();
    if (cleanQuery) next.set('q', cleanQuery);
    if (appliedSort === 'newest') next.set('sort', 'newest');
    navigate(next.toString() ? '/search?' + next.toString() : '/search', { state: location.state });
  };

  const setSort = (value) => {
    if (!cleanQuery) return;
    const next = new URLSearchParams(location.search);
    next.set('sort', value);
    navigate('/search?' + next.toString(), { state: location.state });
  };

  const handleManageSettings = () => {
    // dispatch event for SamparkApp to open settings and focus Remember Search History
    window.dispatchEvent(new CustomEvent('sampark-open-settings', { detail: { focus: 'remember_search_history' } }));
    // fallback: try to set flag for settings modal to scroll
    try { window.localStorage.setItem('sampark-settings-focus', 'remember_search_history'); } catch {}
  };

  const renderMatch = (value) => searchHighlightParts(value, cleanQuery).map((part, index) =>
    part.match ? <mark key={index}>{part.text}</mark> : <React.Fragment key={index}>{part.text}</React.Fragment>);

  return <section aria-busy={searching} className="search-results-page tax-search">
    <header className="tax-search-heading">
      <div className="tax-search-heading-copy">
        <span className="tax-search-eyebrow"><Icon name="archive" size={15}/> News intelligence</span>
        <h1>Search news</h1>
        <p>Find technology, companies and developments in the retained TechAXis news archive.</p>
      </div>
      <span className="tax-search-scope"><Icon name="calendar" size={15}/> Last 30 days · Archive</span>
    </header>
    <form className="tax-search-query" role="search" aria-label="Refine archived news search" onSubmit={handleSubmit}>
      <div className="tax-search-input">
        <Icon name="search" size={20}/>
        <input id="sampark-search-q" aria-label="Search all archived news" placeholder="Search companies, technologies or topics"
          value={draftQ} onChange={e=>setDraftQ(e.target.value)} maxLength={200}/>
        {draftQ&&<button type="button" className="tax-search-icon" aria-label="Clear query" title="Clear query" onClick={()=>setDraftQ('')}><Icon name="x" size={17}/></button>}
      </div>
      <button className="btn-primary tax-search-go" type="submit"><Icon name="search" size={16}/> Search</button>
    </form>
    <div className="tax-search-layout">
      <aside className={'tax-search-sidebar'+(filterOpen?' is-expanded':'')}>
        <button type="button" className="tax-search-mobile-filter" aria-expanded={filterOpen} onClick={()=>setFilterOpen(v=>!v)}>
          <Icon name="filter" size={16}/> Filters{activeFilters?' ('+activeFilters+')':''}<Icon name="chevD" size={15}/>
        </button>
        <div className="tax-search-sidebar-body">
          <form className="tax-search-filter" onSubmit={handleSubmit}>
            <div className="tax-search-filter-head"><h2><Icon name="filter" size={16}/> Filters</h2><button type="button" className="tax-search-link" onClick={clearFilters}>Reset</button></div>
            <div className="tax-search-field"><label htmlFor="sampark-search-from">From date</label><input id="sampark-search-from" type="date" value={draftFrom} onChange={e=>setDraftFrom(e.target.value)}/></div>
            <div className="tax-search-field"><label htmlFor="sampark-search-to">To date</label><input id="sampark-search-to" type="date" value={draftTo} onChange={e=>setDraftTo(e.target.value)}/></div>
            <div className="tax-search-field"><label htmlFor="sampark-search-source">Source</label><input id="sampark-search-source" placeholder="e.g. Reuters" maxLength={200} value={draftSource} onChange={e=>setDraftSource(e.target.value)}/></div>
            {dateError&&<p className="tax-search-error" role="alert">{dateError}</p>}
            <button type="submit" className="btn-primary tax-search-apply">Apply filters</button>
          </form>
          <section className="tax-search-info">
            <h2><Icon name="archive" size={16}/> What is searched?</h2>
            <p>Retained briefing stories from the last 30 days. This does not search the current tab, live providers, drafts, private contributions or the public web.</p>
            <button className="tax-search-link" type="button" onClick={()=>navigate('/research')}>Explore technical research <Icon name="chevR" size={13}/></button>
          </section>
          <section className="tax-search-info sampark-search-privacy-panel" role="note">
            <h2><Icon name="shield" size={16}/> Search privacy</h2>
            <p>{!prefsLoaded?'Loading search preferences…':rememberHistory===true?'Searches help tune your For You briefing.':rememberHistory===false?'Search history is off. This search will not affect For You.':'Search history preference unavailable.'}</p>
            <button className="tax-search-link" type="button" onClick={handleManageSettings}>Manage Settings <Icon name="chevR" size={13}/></button>
          </section>
        </div>
      </aside>
      <div className="tax-search-results" role="region" aria-label="Archived news results">
        <div className="tax-search-result-head">
          <div className="tax-search-result-caption" aria-live="polite">
            <h2>{cleanQuery?'Results for “'+cleanQuery+'”':'Explore the news archive'}</h2>
            <p>{searching?'Updating results…':currentError?'Search unavailable':!cleanQuery?'Enter a keyword to begin.':resultCount.toLocaleString()+' '+(resultCount===1?'story':'stories')+' found'}</p>
          </div>
          <label className="tax-search-sort"><span>Sort by</span><select id="sampark-search-sort" value={appliedSort} onChange={e=>setSort(e.target.value)} disabled={!cleanQuery}><option value="relevance">Relevance</option><option value="newest">Newest</option></select></label>
        </div>
        {!!activeFilters&&<div className="tax-search-applied">
          {(fromParam||toParam)&&<span><Icon name="calendar" size={13}/>{fromParam||'Any date'} – {toParam||'Present'}</span>}
          {sourceParam&&<span><Icon name="filter" size={13}/>{sourceParam}</span>}
          <button type="button" className="tax-search-link" onClick={clearFilters}>Clear filters</button>
        </div>}
        {!openArticle&&detailError&&<div className="tax-search-limit" role="alert">{detailError} <button className="tax-search-link" type="button" onClick={()=>{setDetailError('');retrySearch();}}>Refresh search</button></div>}
        {ready && state.total > 100 && <p className="tax-search-limit">Showing 100 of {state.total.toLocaleString()} matches in this search. Refine filters to explore more.</p>}
        {dateError && !filterOpen && <p className="tax-search-mobile-error tax-search-error" role="alert">{dateError}</p>}
        {currentError?<div className="tax-search-state is-error" role="alert"><span className="tax-search-state-icon"><Icon name="warning" size={26}/></span><h3>Search could not be completed</h3><p>{currentError}</p>{validateDates(fromParam.trim(), toParam.trim())?<button type="button" className="btn-secondary" onClick={clearFilters}>Clear filters</button>:<button type="button" className="btn-secondary" onClick={retrySearch}>Try again</button>}</div>:
          searching?<div className="tax-search-skeleton" role="status" aria-label="Searching every retained briefing">{Array.from({length:4},(_,i)=><div key={i}><span/><span/><span/></div>)}<p>Searching every retained briefing…</p></div>:
          !cleanQuery?<div className="tax-search-state"><span className="tax-search-state-icon"><Icon name="search" size={30}/></span><h3>Find the intelligence you need</h3><p>{activeFilters?'Archive search needs a query — enter one above.':'Enter a search query above to discover relevant archived stories.'}</p><div className="tax-search-examples"><small>Try a search</small>{['AI models','Semiconductors','Display technology','Robotics'].map(topic=><button key={topic} type="button" onClick={()=>{setDraftQ(topic);setDateError('');const next=new URLSearchParams(location.search);next.set('q',topic);navigate('/search?'+next.toString(),{state:location.state});}}>{topic}<Icon name="chevR" size={12}/></button>)}</div></div>:
          !visibleItems.length?<div className="tax-search-state"><span className="tax-search-state-icon"><Icon name="search" size={28}/></span><h3>No matching stories</h3><p>Try another company, technology or keyword, or broaden your date and source filters.</p>{!!activeFilters&&<button type="button" className="btn-secondary" onClick={clearFilters}>Clear filters</button>}<button type="button" className="tax-search-link" onClick={handleClear}>Start a new search</button></div>:
          <div className="tax-search-groups">
            {groups.map(group=><section className="tax-search-group" key={group.key}>
              {group.label&&<header className="tax-search-date"><h3>{group.label}</h3><span>{group.items.length} {group.items.length===1?'story':'stories'}</span></header>}
              <div className="tax-search-list">
                {group.items.map((item,index)=>{
                  const title = item.title || 'Untitled news item';
                  const source = item.source || item.src || 'TechAXis';
                  const date = searchDateLabel(item.archive_date || item.date);
                  const href = sourceLink(item);
                  return <article className="tax-search-card" key={articleKey(item)||group.key+index}>
                    <button type="button" className="tax-search-card-button" onClick={()=>requestArticle(item)} aria-label={'Open article: '+title} disabled={actionBusy}>
                      <span className="tax-search-card-icon"><Icon name="file" size={23}/></span>
                      <span className="tax-search-card-body">
                        <span className="tax-search-card-meta"><span className="tax-search-publisher">{source}</span><span className="tax-search-dot" aria-hidden="true"/><span>{item.category||'News'}</span>{date&&<><span className="tax-search-dot" aria-hidden="true"/><span>{date}</span></>}</span>
                        <strong>{renderMatch(title)}</strong>
                        {item.summary&&<span className="tax-search-card-summary">{renderMatch(item.summary)}</span>}
                        <span className="tax-search-card-footer"><span>Read intelligence brief</span>{href&&<span className="tax-search-original"><Icon name="external" size={12}/> Source available</span>}</span>
                      </span>
                      <Icon name="chevR" size={19} className="tax-search-chevron"/>
                    </button>
                  </article>;
                })}
              </div>
            </section>)}
            <div className="tax-search-bottom"><span>Showing {Math.min(visibleLimit,visibleItems.length)} of {visibleItems.length} loaded stories</span>
              {visibleLimit<visibleItems.length&&<button className="btn-secondary" type="button" onClick={()=>setVisibleLimit(v=>v+20)}>Show more results <Icon name="chevD" size={15}/></button>}
            </div>
          </div>}
      </div>
    </div>
    {openArticle && <NewsArticleModal
      item={withReactionSnapshot(openArticle,feedback.snapshot)}
      surface="search_results"
      onClose={closeArticle}
      saved={savedKeys.has(articleKey(openArticle))}
      savedHydrated={savedReady&&openArticle.reader_ready}
      onSave={actionBusy?undefined:saveArticle}
      onHide={actionBusy||!openArticle.reader_ready?undefined:hideArticle}
      reactionsHydrated={feedback.ready&&openArticle.reader_ready}
      reactionReady={feedback.ready&&openArticle.reader_ready}
      onReact={feedback.onVote}
      detailPending={!openArticle.reader_ready && !detailError}
      detailUnavailable={!openArticle.reader_ready && Boolean(detailError)}
      notice={actionNotice||feedback.error||detailError}
      onRetryReaction={feedback.error?feedback.onRetry:undefined}
    />}
  </section>;
}
