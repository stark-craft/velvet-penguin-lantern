import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';
import Icon from '../news-scrapper/components/Icon.jsx';
import ArticleModal from '../news-scrapper/components/modals/ArticleModal.jsx';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import {
  approveWorkflow, getWorkflow, removeWorkflow, getInternalReviewQueue,
  publishInternalContent, requestInternalContentChanges, rejectInternalContent,
  unlockInternalReview, lockInternalReview,
} from '../news-scrapper/api.js';
import { articleKey, scoreOf, publishedTime } from '../news-scrapper/utils/intelligence.js';
import { normalizeList } from '../news-scrapper/utils/normalize.js';
import { imageOf } from './all-news/allNewsModel.js';
import { sanitizeExternalUrl } from './shared/safeLink.js';
import SamsungNewsPublishingPreview, { SamsungNewsPublishingPreviewDialog } from './SamsungNewsPublishingPreview.jsx';
import './review-center.css';

const reviewerPermissions = [
  'review.news.view', 'review.news.approve',
  'review.contributions.view', 'review.contributions.publish',
];
const articleId = (item) => articleKey(item) || String(item?.id || item?.title || '');
const number = (value) => {
  const result = Number(value);
  return Number.isFinite(result) ? result : 0;
};
const sourceCount = (item) => {
  const reported = number(item?.source_count);
  return reported > 0 ? reported : Array.isArray(item?.sources) && item.sources.length ? item.sources.length : 1;
};
const readableDate = (value) => {
  if (!value) return 'Date not available';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? String(value).slice(0, 10)
    : parsed.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
};
const todayKey = () => new Date().toLocaleDateString('en-CA');
const readableCategory = (value) => {
  if (value && typeof value === 'object') return String(value.value || value.name || 'Internal');
  return String(value || 'Internal');
};
const submissionKind = (item) => {
  const kind = String(item?.content_type || item?.contentType || 'story').toLowerCase();
  if (kind === 'leadership') return 'Leadership';
  if (kind === 'announcement') return 'Announcement';
  if (kind === 'document' || kind === 'document_import') return 'Document';
  return 'Story';
};

function StatusIcon({ name }) {
  return <Icon name={name} size={16} />;
}
function ApprovalDialog({ item, busy, error, onClose, onConfirm }) {
  const [key, setKey] = useState('');
  const dialogRef = useModalFocus(Boolean(item), () => { if (!busy) onClose(); });
  useEffect(() => { setKey(''); }, [item]);
  if (!item) return null;
  return (
    <div className="srq-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) onClose(); }}>
      <form aria-labelledby="srq-approval-title" aria-modal="true" className="srq-approval-dialog"
        onSubmit={(event) => { event.preventDefault(); if (key.length === 4 && !busy) onConfirm(item, key); }}
        ref={dialogRef} role="dialog" tabIndex={-1}>
        <div className="srq-dialog-symbol"><Icon name="shield" size={22} /></div>
        <h2 id="srq-approval-title">Approve for briefing?</h2>
        <p>The selected story will move from the review queue into <strong>Approved Briefing</strong>. This does not publish a Samsung Internal contribution.</p>
        <div className="srq-approval-article">{item.title}</div>
        <label className="srq-field">
          <span>4-digit editorial approval key</span>
          <input aria-invalid={Boolean(error)} autoComplete="off" autoFocus disabled={busy}
            inputMode="numeric" maxLength={4}
            onChange={(event) => setKey(event.target.value.replace(/\D/g, '').slice(0, 4))}
            placeholder="••••" type="password" value={key} />
        </label>
        {error && <p className="srq-inline-error" role="alert">{error}</p>}
        <div className="srq-dialog-actions">
          <button className="srq-btn srq-btn-light" disabled={busy} onClick={onClose} type="button">Cancel</button>
          <button className="srq-btn srq-btn-primary" disabled={key.length !== 4 || busy} type="submit">
            <Icon name="check2" size={15} /> {busy ? 'Approving…' : 'Confirm approval'}
          </button>
        </div>
      </form>
    </div>
  );
}
function EmptyPanel({ title, description, icon = 'inbox' }) {
  return <div className="srq-empty">
    <div className="srq-empty-icon"><Icon name={icon} size={24} /></div>
    <h3>{title}</h3><p>{description}</p>
  </div>;
}

export default function SamparkReview({ capabilities = [] }) {
  const permissions = useMemo(() => new Set(capabilities), [capabilities]);
  const permitted = reviewerPermissions.some((permission) => permissions.has(permission));
  const newsAllowed = permissions.has('review.news.view') || permissions.has('review.news.approve');
  const canApproveNews = permissions.has('review.news.approve');
  const canRemoveNews = permissions.has('review.news.submit');
  const [tab, setTab] = useState(newsAllowed ? 'news' : 'internal');
  const [workflow, setWorkflow] = useState({ status: 'loading', selected: [], approved: [], error: '' });
  const [internal, setInternal] = useState({ status: 'loading', items: [], error: '', unlocked: false });
  const [search, setSearch] = useState('');
  const [newsLens, setNewsLens] = useState('all');
  const [internalLens, setInternalLens] = useState('all');
  const [newsSort, setNewsSort] = useState('recent');
  const [selectedNewsId, setSelectedNewsId] = useState('');
  const [selectedInternalId, setSelectedInternalId] = useState('');
  const [fullDossier, setFullDossier] = useState(null);
  const [publishingPreview, setPublishingPreview] = useState(null);
  const [approvalItem, setApprovalItem] = useState(null);
  const [approvalError, setApprovalError] = useState('');
  const [approvalBusy, setApprovalBusy] = useState(false);
  const [removalItem, setRemovalItem] = useState(null);
  const [newsBusy, setNewsBusy] = useState('');
  const [internalBusy, setInternalBusy] = useState('');
  const [noteById, setNoteById] = useState({});
  const [decision, setDecision] = useState(null);
  const [editorKey, setEditorKey] = useState('');
  const [unlockBusy, setUnlockBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [actionError, setActionError] = useState('');
  const pendingAction = useRef(new Set());
  useEffect(() => {
    if (!newsAllowed && tab === 'news') setTab('internal');
  }, [newsAllowed, tab]);
  const refreshWorkflow = useCallback(async ({ silent = false } = {}) => {
    if (!newsAllowed) return;
    if (!silent) setWorkflow((current) => ({ ...current, status: 'loading', error: '' }));
    try {
      const data = await getWorkflow();
      setWorkflow({ status: 'ready', selected: normalizeList(data?.selected || []),
        approved: normalizeList(data?.approved || []), error: '' });
    } catch (error) {
      setWorkflow((current) => ({ ...current, status: current.status === 'ready' && silent ? 'ready' : 'error',
        error: error?.message || 'Briefing Review Queue could not be loaded.' }));
    }
  }, [newsAllowed]);
  const refreshInternal = useCallback(async () => {
    if (!permitted) return;
    setInternal((current) => ({ ...current, status: 'loading', error: '' }));
    try {
      const data = await getInternalReviewQueue();
      setInternal({ status: 'ready', items: Array.isArray(data?.items) ? data.items : [], unlocked: true, error: '' });
    } catch (error) {
      if (error?.status === 403) {
        setInternal({ status: 'locked', items: [], unlocked: false, error: '' });
        setPublishingPreview(null);
      } else {
        setInternal((current) => ({ ...current, status: 'error', error: error?.message || 'Internal submissions could not be loaded.' }));
      }
    }
  }, [permitted]);
  useEffect(() => { if (newsAllowed) refreshWorkflow(); }, [newsAllowed, refreshWorkflow]);
  useEffect(() => { if (permitted) refreshInternal(); }, [permitted, refreshInternal]);
  const highSignalCount = workflow.selected.filter((item) => number(scoreOf(item)) >= 80).length;
  const filteredNews = useMemo(() => {
    const query = search.trim().toLowerCase();
    const day = todayKey();
    return workflow.selected.filter((item) => {
      if (newsLens === 'high' && number(scoreOf(item)) < 80) return false;
      if (newsLens === 'today' && String(item?.selected_at || item?.date || '').slice(0, 10) !== day) return false;
      if (!query) return true;
      return [item?.title, item?.summary, item?.category, item?.src, item?.source, item?.region]
        .some((value) => String(value || '').toLowerCase().includes(query));
    }).sort((a, b) => {
      if (newsSort === 'signal') return number(scoreOf(b)) - number(scoreOf(a)) || number(publishedTime(b)) - number(publishedTime(a));
      if (newsSort === 'sources') return sourceCount(b) - sourceCount(a) || number(publishedTime(b)) - number(publishedTime(a));
      const aStamp = Date.parse(a?.selected_at || a?.date || '') || number(publishedTime(a));
      const bStamp = Date.parse(b?.selected_at || b?.date || '') || number(publishedTime(b));
      return bStamp - aStamp;
    });
  }, [workflow.selected, search, newsLens, newsSort]);
  const selectedNews = filteredNews.find((item) => articleId(item) === selectedNewsId) || filteredNews[0] || null;
  const filteredInternal = useMemo(() => {
    const query = search.trim().toLowerCase();
    return internal.items.filter((item) => {
      const kind = submissionKind(item).toLowerCase();
      if (internalLens !== 'all' && kind !== internalLens) return false;
      if (!query) return true;
      return [item?.title, item?.summary, item?.author, item?.team, item?.category, item?.body]
        .some((value) => String(value || '').toLowerCase().includes(query));
    }).sort((a, b) => (Date.parse(b?.submitted_at || '') || 0) - (Date.parse(a?.submitted_at || '') || 0));
  }, [internal.items, search, internalLens]);
  const selectedInternal = filteredInternal.find((item) => String(item.id) === selectedInternalId) || filteredInternal[0] || null;
  const activeNote = selectedInternal ? noteById[selectedInternal.id] || '' : '';
  const switchTab = (value) => {
    setTab(value); setSearch(''); setActionError(''); setDecision(null); setPublishingPreview(null);
  };
  const submitApproval = async (item, key) => {
    const id = articleId(item);
    if (pendingAction.current.has(id) || !canApproveNews) return;
    pendingAction.current.add(id); setApprovalBusy(true); setApprovalError('');
    try {
      // Explicit user-entered key; no hardcoded key or client-side verification.
      await approveWorkflow(item.title, key);
      setWorkflow((current) => ({
        ...current, selected: current.selected.filter((entry) => articleId(entry) !== id),
        approved: [item, ...current.approved.filter((entry) => articleId(entry) !== id)],
      }));
      setApprovalItem(null); setFullDossier(null);
      setNotice('“' + item.title + '” moved to Approved Briefing.');
      await refreshWorkflow({ silent: true });
    } catch (error) {
      setApprovalError(error?.message || 'Approval failed. The story remains in review.');
    } finally { pendingAction.current.delete(id); setApprovalBusy(false); }
  };
  const removeFromQueue = async (item) => {
    const id = articleId(item);
    if (pendingAction.current.has(id) || !canRemoveNews) return;
    pendingAction.current.add(id); setNewsBusy(id); setActionError('');
    try {
      await removeWorkflow(item.title, 'selected');
      setWorkflow((current) => ({ ...current, selected: current.selected.filter((entry) => articleId(entry) !== id) }));
      setRemovalItem(null); setFullDossier(null); setNotice('Story removed from the briefing review queue.');
    } catch (error) { setActionError(error?.message || 'This story could not be removed.'); }
    finally { pendingAction.current.delete(id); setNewsBusy(''); }
  };
  const unlock = async (event) => {
    event.preventDefault();
    if (!editorKey.trim() || unlockBusy) return;
    setUnlockBusy(true); setActionError('');
    try { await unlockInternalReview(editorKey.trim()); setEditorKey(''); await refreshInternal(); }
    catch (error) { setActionError(error?.message || 'Editor access could not be unlocked.'); }
    finally { setUnlockBusy(false); }
  };
  const lockInternal = async () => {
    setActionError('');
    try {
      await lockInternalReview();
      setInternal({ status: 'locked', items: [], unlocked: false, error: '' });
      setEditorKey(''); setSelectedInternalId(''); setDecision(null); setPublishingPreview(null);
    } catch (error) { setActionError(error?.message || 'Could not lock the internal desk.'); }
  };
  const decideInternal = async (item, action) => {
    const id = String(item.id);
    if (pendingAction.current.has('internal:' + id)) return;
    const note = String(noteById[id] || '').trim();
    if (action === 'changes' && !note) { setActionError('Write a change request before sending the submission back.'); return; }
    pendingAction.current.add('internal:' + id); setInternalBusy(id); setActionError('');
    try {
      if (action === 'publish') await publishInternalContent(id);
      if (action === 'changes') await requestInternalContentChanges(id, note);
      if (action === 'reject') await rejectInternalContent(id, note);
      setInternal((current) => ({ ...current, items: current.items.filter((entry) => String(entry.id) !== id) }));
      setDecision(null); setPublishingPreview(null);
      setNoteById((current) => { const next = { ...current }; delete next[id]; return next; });
      setNotice(action === 'publish' ? '“' + item.title + '” published to Samsung News.'
        : action === 'changes' ? 'Change request sent for “' + item.title + '”.' : '“' + item.title + '” rejected.');
    } catch (error) { setActionError(error?.message || 'Could not complete this editorial decision.'); }
    finally { pendingAction.current.delete('internal:' + id); setInternalBusy(''); }
  };
  if (!permitted) return <div className="srq-shell"><div className="srq-access-denied">
    <Icon name="shield" size={28} /><h2>Restricted editorial workspace</h2>
    <p>Your current account does not have permission to view the Review Center. Ask an access administrator for review permissions.</p>
  </div></div>;
  return (
    <div className="srq-shell">
      <section className="srq-hero">
        <div className="srq-hero-copy">
          <span className="srq-overline"><Icon name="shield" size={13} /> PRIVATE EDITORIAL WORKSPACE</span>
          <h1>Review Center<span className="srq-hero-dot">.</span></h1>
          <p>Review the evidence. Preview the publication. Make the editorial decision.</p>
          <div className="srq-hero-actions">
            <button className="srq-btn srq-btn-hero" onClick={() => tab === 'news' ? refreshWorkflow() : refreshInternal()} type="button">
              <Icon name="refresh" size={15} /> Refresh queue
            </button>
            {(newsAllowed || permissions.has('approved.view')) && <NavLink className="srq-hero-link" to="/approved">Approved Briefing <Icon name="chevR" size={14} /></NavLink>}
          </div>
        </div>
        <div className="srq-status-orb" aria-hidden="true"><Icon name="layers" size={54} /></div>
      </section>
      <section className="srq-metrics" aria-label="Review overview">
        <div className="srq-metric"><span className="srq-metric-symbol is-blue"><StatusIcon name="inbox" /></span>
          <div><strong>{newsAllowed && workflow.status !== 'loading' ? workflow.selected.length : newsAllowed ? '…' : '—'}</strong><span>Briefings in review</span></div></div>
        <div className="srq-metric"><span className="srq-metric-symbol is-orange"><StatusIcon name="trend" /></span>
          <div><strong>{newsAllowed ? highSignalCount : '—'}</strong><span>High-signal stories</span></div></div>
        <div className="srq-metric"><span className="srq-metric-symbol is-green"><StatusIcon name="check2" /></span>
          <div><strong>{newsAllowed ? workflow.approved.length : '—'}</strong><span>Approved briefings</span></div></div>
        <div className="srq-metric"><span className="srq-metric-symbol is-violet"><StatusIcon name="file" /></span>
          <div><strong>{internal.unlocked ? internal.items.length : '—'}</strong><span>Internal submissions</span></div></div>
      </section>
      {notice && <div className="srq-notice" role="status"><Icon name="check2" size={16}/><span>{notice}</span><button onClick={() => setNotice('')} aria-label="Dismiss notification" type="button"><Icon name="x" size={14}/></button></div>}
      {actionError && <div className="srq-error" role="alert"><Icon name="warning" size={16}/><span>{actionError}</span><button onClick={() => setActionError('')} aria-label="Dismiss error" type="button"><Icon name="x" size={14}/></button></div>}
      <section className="srq-workspace" aria-label="Editorial review desk">
        <header className="srq-workspace-top">
          <div className="srq-workspace-title"><span className="srq-section-kicker">EDITORIAL DESK</span><h2>{tab === 'internal' ? 'Publication review' : 'Briefing review'}</h2></div>
          <div className="srq-tabs" role="tablist" aria-label="Queue type">
            {newsAllowed && <button aria-selected={tab === 'news'} className={'srq-tab'+(tab === 'news' ? ' active' : '')} onClick={() => switchTab('news')} role="tab" type="button">
              <Icon name="layers" size={15}/> Briefing queue <span>{workflow.selected.length}</span>
            </button>}
            <button aria-selected={tab === 'internal'} className={'srq-tab'+(tab === 'internal' ? ' active' : '')} onClick={() => switchTab('internal')} role="tab" type="button">
              <Icon name="file" size={15}/> Internal contributions {internal.unlocked && <span>{internal.items.length}</span>}
            </button>
          </div>
        </header>
        {tab === 'news' ? <>
          <div className="srq-toolbar">
            <label className="srq-search"><Icon name="search" size={16}/><input aria-label="Search briefing review queue" onChange={(event) => setSearch(event.target.value)} placeholder="Search titles, sources or topics…" type="search" value={search}/></label>
            <div className="srq-filter-pills" aria-label="Briefing filters">
              {[['all','All'],['high','High signal'],['today','Added today']].map(([value,label]) => <button aria-pressed={newsLens===value} className={newsLens===value?'active':''} key={value} onClick={()=>setNewsLens(value)} type="button">{label}</button>)}
            </div>
            <label className="srq-sort">Sort <select value={newsSort} onChange={(event)=>setNewsSort(event.target.value)}><option value="recent">Newest first</option><option value="signal">Signal score</option><option value="sources">Source coverage</option></select></label>
          </div>
          {workflow.error && <div className="srq-error" role="alert">{workflow.error}<button className="srq-btn srq-btn-light" onClick={() => refreshWorkflow()} type="button">Retry</button></div>}
          {workflow.status === 'loading' && !workflow.selected.length ?
            <EmptyPanel title="Opening briefing queue…" description="Loading selected news signals from the editorial workflow." icon="refresh" /> :
            workflow.status === 'error' && !workflow.selected.length ?
            <EmptyPanel title="Briefing queue unavailable" description="The connection failed. Refresh to try loading the queue again." icon="warning" /> :
            !workflow.selected.length ? <EmptyPanel title="All caught up" description="Stories submitted from All News will appear here as soon as they enter the review queue." /> :
            !filteredNews.length ? <EmptyPanel title="No matching stories" description="Clear your search or select another filter to return to the queue." icon="filter" /> :
            <div className="srq-desk-grid">
              <div className="srq-inbox" aria-label="Briefings awaiting review">
                <div className="srq-inbox-head"><strong>Selected stories</strong><span>{filteredNews.length} in view</span></div>
                <div className="srq-inbox-list">{filteredNews.map((item, index) => {
                  const id = articleId(item);
                  const isActive = selectedNews && articleId(selectedNews) === id;
                  return <button aria-current={isActive ? 'true' : undefined} className={'srq-inbox-item'+(isActive?' active':'')} key={id+'-'+index} onClick={() => { setSelectedNewsId(id); setRemovalItem(null); setActionError(''); }} type="button">
                    <span className="srq-inbox-item-top"><span className="srq-category">{String(item.category || 'Technology')}</span><span className="srq-signal">Signal {Math.round(number(scoreOf(item)))}</span></span>
                    <strong>{item.title || 'Untitled news signal'}</strong>
                    <span className="srq-inbox-item-bottom"><span>{String(item.src || item.source || 'TechScout')}</span><span>{sourceCount(item)} source{sourceCount(item)===1?'':'s'}</span></span>
                  </button>;
                })}</div>
              </div>
              {selectedNews && <article className="srq-inspector" aria-label="Selected briefing details">
                <div className="srq-inspector-kicker"><span><Icon name="eye" size={14}/> STORY INSPECTION</span><span className="srq-pending-tag">Awaiting approval</span></div>
                {imageOf(selectedNews) && <div className="srq-article-image" style={{backgroundImage:'url("'+imageOf(selectedNews)+'")'}} role="img" aria-label="Story cover"/>}
                <div className="srq-inspector-body">
                  <div className="srq-chips"><span>{String(selectedNews.category || 'Technology')}</span><span>{String(selectedNews.region || 'Global')}</span><span>{sourceCount(selectedNews)} source{sourceCount(selectedNews)===1?'':'s'}</span><span>Signal {Math.round(number(scoreOf(selectedNews)))}</span></div>
                  <h3>{selectedNews.title}</h3>
                  <p className="srq-summary">{selectedNews.summary || selectedNews.master_summary || selectedNews.description || 'This briefing has no summary. Open the dossier to inspect the original story.'}</p>
                  <div className="srq-detail-grid">
                    <div><span>Selected by</span><strong>{selectedNews.selected_by || 'Briefing team'}</strong></div>
                    <div><span>Selected on</span><strong>{readableDate(selectedNews.selected_at || selectedNews.date)}</strong></div>
                    <div><span>Primary source</span><strong>{selectedNews.src || selectedNews.source || 'Not specified'}</strong></div>
                  </div>
                  {sanitizeExternalUrl(selectedNews.link || selectedNews.url || '') && <a className="srq-source-link" href={sanitizeExternalUrl(selectedNews.link || selectedNews.url || '')} rel="noopener noreferrer" target="_blank">Open original source <Icon name="chevR" size={13}/></a>}
                </div>
                <footer className="srq-inspector-footer">
                  <button className="srq-btn srq-btn-light" onClick={() => setFullDossier(selectedNews)} type="button"><Icon name="file" size={15}/> Open full dossier</button>
                  <div className="srq-inspector-footer-right">
                    {canRemoveNews && <button className="srq-btn srq-btn-danger-outline" disabled={newsBusy===articleId(selectedNews)} onClick={()=>setRemovalItem(selectedNews)} type="button">Remove</button>}
                    {canApproveNews && <button className="srq-btn srq-btn-primary" onClick={()=>{setApprovalError('');setApprovalItem(selectedNews);}} type="button"><Icon name="check2" size={15}/> Approve briefing</button>}
                  </div>
                </footer>
                {removalItem && articleId(removalItem) === articleId(selectedNews) && <div className="srq-confirm-strip" role="group" aria-label="Confirm remove from queue">
                  <span>Remove this story from review?</span><button className="srq-btn srq-btn-light" onClick={()=>setRemovalItem(null)} type="button">Cancel</button>
                  <button className="srq-btn srq-btn-danger" disabled={Boolean(newsBusy)} onClick={()=>removeFromQueue(removalItem)} type="button">{newsBusy?'Removing…':'Remove story'}</button>
                </div>}
              </article>}
            </div>}
        </> : <>
          <div className="srq-toolbar">
            <label className="srq-search"><Icon name="search" size={16}/><input aria-label="Search internal contributions" onChange={(event)=>setSearch(event.target.value)} placeholder="Search internal submissions…" type="search" value={search}/></label>
            {internal.unlocked && <div className="srq-filter-pills" aria-label="Submission filters">{[['all','All'],['leadership','Leadership'],['announcement','Announcements'],['story','Stories'],['document','Documents']].map(([value,label])=><button aria-pressed={internalLens===value} className={internalLens===value?'active':''} key={value} onClick={()=>setInternalLens(value)} type="button">{label}</button>)}</div>}
            <div className="srq-toolbar-actions"><button className="srq-btn srq-btn-light" disabled={internal.status==='loading'} onClick={refreshInternal} type="button"><Icon name="refresh" size={14}/> Refresh</button>{internal.unlocked && <button className="srq-btn srq-btn-light" onClick={lockInternal} type="button"><Icon name="shield" size={14}/> Lock desk</button>}</div>
          </div>
          {internal.status === 'locked' ? <div className="srq-gate">
            <div className="srq-gate-icon"><Icon name="shield" size={27}/></div><span className="srq-section-kicker">EDITOR ACCESS</span>
            <h3>Internal review desk is locked</h3><p>Unlock with an authorized editor key or an eligible privileged session. The editor key is used only for the server request.</p>
            <form onSubmit={unlock}><input aria-label="Internal editor key" autoComplete="off" disabled={unlockBusy} onChange={(event)=>setEditorKey(event.target.value)} placeholder="Enter editor key" type="password" value={editorKey}/><button className="srq-btn srq-btn-primary" disabled={!editorKey.trim()||unlockBusy} type="submit">{unlockBusy?'Unlocking…':'Unlock desk'}</button></form>
          </div> : internal.status === 'loading' ? <EmptyPanel title="Opening internal review…" description="Checking privileged editor access and loading colleague submissions." icon="refresh" /> :
          internal.status === 'error' ? <div><div className="srq-error" role="alert">{internal.error}</div><EmptyPanel title="Internal review unavailable" description="Try refreshing after checking your editor session." icon="warning" /></div> :
          !internal.items.length ? <EmptyPanel title="No internal submissions waiting" description="Colleague stories, documents, announcements and leadership messages will appear here when submitted for review." /> :
          !filteredInternal.length ? <EmptyPanel title="No matching contributions" description="Try another content type or clear your search." icon="filter" /> :
          <div className="srq-desk-grid">
            <div className="srq-inbox" aria-label="Internal contributions awaiting review">
              <div className="srq-inbox-head"><strong>Submitted content</strong><span>{filteredInternal.length} in view</span></div>
              <div className="srq-inbox-list">{filteredInternal.map((item)=>{
                const isActive=selectedInternal && String(selectedInternal.id)===String(item.id);
                return <button aria-current={isActive?'true':undefined} className={'srq-inbox-item'+(isActive?' active':'')} key={item.id} onClick={()=>{setSelectedInternalId(String(item.id));setDecision(null);setActionError('');}} type="button"><span className="srq-inbox-item-top"><span className="srq-category">{submissionKind(item)}</span><span>{readableDate(item.submitted_at)}</span></span><strong>{item.title||'Untitled submission'}</strong><span className="srq-inbox-item-bottom"><span>{item.author||'Colleague submission'}</span><span>{readableCategory(item.category)}</span></span></button>;
              })}</div>
            </div>
            {selectedInternal && <article className="srq-inspector srq-publishing-inspector" aria-label="Selected internal contribution">
              <div className="srq-inspector-kicker"><span><Icon name="eye" size={14} /> PUBLISHING REVIEW</span><span className="srq-pending-tag">Awaiting editorial decision</span></div>
              <div className="srq-live-preview">
                <div className="srq-live-preview-heading">
                  <div><span className="srq-preview-eyebrow">SAMSUNG NEWS / SRI-D</span><h3>How it will appear after approval</h3><p>Rendered by the actual Samsung News card or hero component.</p></div>
                  <button className="srq-btn srq-btn-light" onClick={() => setPublishingPreview(selectedInternal)} type="button"><Icon name="external" size={14} /> Expand preview</button>
                </div>
                <div className="srq-real-publishing-canvas"><SamsungNewsPublishingPreview record={selectedInternal} onOpen={() => setPublishingPreview(selectedInternal)} /></div>
                <div className="srq-preview-guidance"><Icon name="shield" size={13}/><span>Preview only. Publication date and final placement are assigned when the item is published.</span></div>
              </div>
              <div className="srq-inspector-body srq-editorial-information">
                <div className="srq-chips"><span>{submissionKind(selectedInternal)}</span>{selectedInternal.category && <span>{readableCategory(selectedInternal.category)}</span>}<span>Submitted {readableDate(selectedInternal.submitted_at)}</span></div>
                <div className="srq-detail-grid"><div><span>Submitted by</span><strong>{selectedInternal.author || 'Not specified'}</strong></div><div><span>Team</span><strong>{selectedInternal.team || 'Not specified'}</strong></div></div>
                <details className="srq-submission-details">
                  <summary><Icon name="file" size={15}/> Read complete submitted content</summary>
                  <div className="srq-full-copy">{String(selectedInternal.body || selectedInternal.summary || '').trim()
                    ? String(selectedInternal.body || selectedInternal.summary).split(/\n\s*\n/).filter(Boolean).map((paragraph,index)=><p key={index}>{paragraph}</p>)
                    : <p>No body text was supplied.</p>}</div>
                  {(selectedInternal.source_document?.name || selectedInternal.sourceDocument?.name) && <p className="srq-document-note"><Icon name="file" size={14}/> Attached document: {selectedInternal.source_document?.name || selectedInternal.sourceDocument?.name}</p>}
                </details>
                <label className="srq-note-field"><strong>Editorial feedback</strong><span>Required when requesting changes; optional for rejection.</span>
                  <textarea aria-label={'Editorial feedback for '+selectedInternal.title} onChange={(event)=>setNoteById((current)=>({...current,[selectedInternal.id]:event.target.value}))} placeholder="What should the contributor revise? Be specific." rows={3} value={activeNote}/>
                </label>
              </div>
              <footer className="srq-inspector-footer srq-publishing-footer">
                <button className="srq-btn srq-btn-light" disabled={Boolean(internalBusy)} onClick={()=>{setDecision(null);decideInternal(selectedInternal,'changes');}} type="button">Request changes</button>
                <div className="srq-inspector-footer-right">
                  <button className="srq-btn srq-btn-danger-outline" disabled={Boolean(internalBusy)} onClick={()=>setDecision({id:String(selectedInternal.id),action:'reject'})} type="button">Reject</button>
                  <button className="srq-btn srq-btn-primary" disabled={Boolean(internalBusy)} onClick={()=>setDecision({id:String(selectedInternal.id),action:'publish'})} type="button"><Icon name="check2" size={15}/> Approve &amp; publish</button>
                </div>
              </footer>
              {decision && decision.id === String(selectedInternal.id) && <div className="srq-confirm-strip" role="group" aria-label="Confirm internal editorial decision">
                <span>{decision.action === 'publish' ? 'Publish this content to Samsung News?' : 'Reject this submission?'}</span>
                <button className="srq-btn srq-btn-light" onClick={()=>setDecision(null)} type="button">Cancel</button>
                <button className={'srq-btn '+(decision.action==='reject'?'srq-btn-danger':'srq-btn-primary')} disabled={Boolean(internalBusy)} onClick={()=>decideInternal(selectedInternal,decision.action)} type="button">{internalBusy?'Saving…':'Confirm decision'}</button>
              </div>}
            </article>}
          </div>}
        </>}
      </section>
      <div className="srq-footnote"><Icon name="shield" size={14}/> Briefing approval moves a story to Approved Briefing. Internal approval publishes a contribution to Samsung News. Both require server authorization.</div>
      <ArticleModal item={fullDossier} onClose={()=>setFullDossier(null)} onApprove={canApproveNews ? (item)=>{setFullDossier(null);setApprovalError('');setApprovalItem(item);} : undefined} onRemove={canRemoveNews ? (item)=>{setFullDossier(null);setRemovalItem(item);setSelectedNewsId(articleId(item));} : undefined}/>
      <ApprovalDialog item={approvalItem} busy={approvalBusy} error={approvalError} onClose={()=>{setApprovalItem(null);setApprovalError('');}} onConfirm={submitApproval}/>
      {publishingPreview && internal.unlocked && internal.status === 'ready' && internal.items.some(item=>String(item.id)===String(publishingPreview.id)) &&
        <SamsungNewsPublishingPreviewDialog record={publishingPreview} onClose={()=>setPublishingPreview(null)} />}
    </div>
  );
}
