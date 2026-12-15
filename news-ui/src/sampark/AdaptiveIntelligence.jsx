import React, { useEffect, useMemo, useRef, useState } from 'react';
import CardVisual from './shared/CardVisual.jsx';
import ResearchArtifactCard, { ResearchArtifactIdentity } from './research/ResearchArtifactCard.jsx';
import { isWatchSupported, isCompareSupported } from './research/researchCapabilities.js';
import { trackEvent } from '../news-scrapper/api.js';
import './research/research.css';
import { researchArtifactTitle } from './shared/researchHelper.js';
import Icon from '../news-scrapper/components/Icon.jsx';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import { apiRequest } from '../shared/api/client.js';
import './adaptive-intelligence.css';
import './daily-intelligence.css';

const LANES = { repository: 'repositories', paper: 'papers', model: 'models', dataset: 'datasets', patent: 'patents' };
const LABELS = { repository: 'Open source', paper: 'Research paper', model: 'AI model', dataset: 'Dataset', patent: 'Patent' };
export const isResearch = item => Boolean(item?.artifact_id && LANES[item?.content_type]);
function Story({ item }) {
  const summary = typeof item.summary_lead === 'string' ? item.summary_lead : typeof item.summary === 'string' ? item.summary : '';
  const source = typeof item.source === 'string' ? item.source : typeof item.src === 'string' ? item.src : 'TechAXis';
  return <><span className="tax-adaptive-type">{item.emerging_signal ? 'Emerging signal · ' : ''}{LABELS[item.content_type] || 'News'} · {source}</span><strong>{researchArtifactTitle(item)}</strong>{summary && <p>{summary}</p>}{item.briefing_read_state && <small>{item.briefing_read_state === 'recorded' ? 'Previously explored' : 'No recorded read'}</small>}</>;
}
function metricLine(item) {
  const metrics = item.research_metrics || {};
  const entries = {repository:['stars','stars'],paper:['citations','citations'],model:['downloads','downloads'],dataset:['downloads','downloads'],patent:['family_count','family members']};
  const pair = entries[item.content_type];
  return pair && metrics[pair[0]] != null ? Number(metrics[pair[0]]).toLocaleString() + ' ' + pair[1] : '';
}
const COMPARE_KEY = 'sampark-research-compare-v1';
const researchKey = item => item.key || item.kind + ':' + item.id;
function readResearchComparison() {
  try {
    const value = JSON.parse(window.sessionStorage.getItem(COMPARE_KEY) || '[]');
    return Array.isArray(value) ? value.filter(item => item?.kind && item?.id).slice(0, 4) : [];
  } catch { return []; }
}

export function useResearchFeedActions({ active, items, onNotice }) {
  const [watchlist, setWatchlist] = useState(null);
  const [watchLoading, setWatchLoading] = useState(false);
  const [watchBusy, setWatchBusy] = useState(false);
  const [comparison, setComparison] = useState(readResearchComparison);
  const watchRequest = useRef(0);
  const mutationLock = useRef(false);
  const alive = useRef(true);
  const hasWatchable = items.some(item => isResearch(item) && isWatchSupported(item.content_type));
  useEffect(() => { alive.current = true; return () => { alive.current = false; watchRequest.current += 1; }; }, []);

  useEffect(() => {
    const watchChanged = event => {
      if (!Array.isArray(event.detail)) return;
      watchRequest.current += 1;
      setWatchlist(event.detail);
      setWatchLoading(false);
    };
    const compareChanged = event => { if (Array.isArray(event.detail)) setComparison(event.detail); };
    window.addEventListener('techaxis:research-watchlist', watchChanged);
    window.addEventListener('techaxis:research-comparison', compareChanged);
    return () => {
      window.removeEventListener('techaxis:research-watchlist', watchChanged);
      window.removeEventListener('techaxis:research-comparison', compareChanged);
    };
  }, []);

  async function loadWatchlist() {
    const ticket = ++watchRequest.current;
    setWatchLoading(true);
    try {
      const result = await apiRequest('/venture-lens/intelligence');
      if (alive.current && ticket === watchRequest.current) {
        const next = Array.isArray(result?.watchlist) ? result.watchlist : [];
        setWatchlist(next);
        return next;
      }
    } catch (error) {
      if (alive.current && ticket === watchRequest.current) setWatchlist(null);
    } finally {
      if (alive.current && ticket === watchRequest.current) setWatchLoading(false);
    }
    return null;
  }

  useEffect(() => {
    if (!active) { watchRequest.current += 1; setWatchLoading(false); return; }
    setComparison(readResearchComparison());
    if (hasWatchable && !mutationLock.current) loadWatchlist();
    // One hydration per activation or first watchable result, not one per card.
  }, [active, hasWatchable]);

  async function toggleWatch(artifact) {
    if (!active || !isWatchSupported(artifact.kind) || mutationLock.current || watchLoading) return;
    mutationLock.current = true;
    setWatchBusy(true);
    try {
      const current = watchlist || await loadWatchlist();
      if (!current) { onNotice?.('Watchlist could not be loaded. Please try again.'); return; }
      const { kind, id, title } = artifact;
      const key = researchKey(artifact);
      const wasWatched = current.some(item => researchKey(item) === key);
      watchRequest.current += 1;
      const result = await apiRequest('/venture-lens/watchlist/toggle', {
        method: 'POST', body: JSON.stringify({ kind, id, label: title || id }),
      });
      if (!Array.isArray(result?.items)) throw new Error('Watchlist response unavailable.');
      const next = result.items;
      const watched = next.some(item => researchKey(item) === key);
      if (watched !== wasWatched) trackEvent(undefined, watched ? 'research_watch' : 'research_unwatch',
        { surface: 'for_you', kind, id: String(id), title: String(title || id) }).catch(() => {});
      window.dispatchEvent(new CustomEvent('techaxis:research-watchlist', { detail: next }));
      if (alive.current) setWatchlist(next);
    } catch (error) {
      // A failed response may follow a committed toggle. Rehydrate before retry.
      if (alive.current) { setWatchlist(null); onNotice?.(error?.message || 'Watchlist update failed.'); }
    } finally {
      mutationLock.current = false;
      if (alive.current) setWatchBusy(false);
    }
  }

  function toggleCompare(artifact) {
    if (!active || !isCompareSupported(artifact.kind)) return;
    const current = readResearchComparison(), key = researchKey(artifact);
    let next;
    if (current.some(item => researchKey(item) === key)) next = current.filter(item => researchKey(item) !== key);
    else {
      if (current.length && current[0].kind !== artifact.kind) { onNotice?.('Compare items of the same type. Clear the existing selection in Research first.'); return; }
      if (current.length >= 4) { onNotice?.('A comparison can contain at most four items.'); return; }
      next = [...current, { kind: artifact.kind, id: artifact.id, label: artifact.title || artifact.id }];
    }
    try {
      window.sessionStorage.setItem(COMPARE_KEY, JSON.stringify(next));
      setComparison(next);
      window.dispatchEvent(new CustomEvent('techaxis:research-comparison', { detail: next }));
    } catch { onNotice?.('Comparison selection could not be saved.'); }
  }

  return {
    active,
    onWatch: toggleWatch, onCompare: toggleCompare,
    watchPending: watchLoading || watchBusy,
    watchMap: new Set((watchlist || []).map(researchKey)),
    compareMap: new Set(comparison.map(researchKey)),
  };
}

export function ResearchFeedCard({ item, large, onOpen, featured = false, researchActions = {} }) {
  // Project the feed item into the shared card contract, without changing
  // the original feed item, its stable ID or the dossier/analytics payload.
  const artifact = {
    ...item,
    kind: item.content_type,
    id: String(item.artifact_id),
    source: item.src || item.source || LABELS[item.content_type],
    url: item.url || item.link,
    metrics: item.research_metrics || {},
    momentum: item.research_momentum,
  };
  const key = researchKey(artifact);
  return <ResearchArtifactCard artifact={artifact}
    className={'tax-fy-evidence-card' + (large ? ' is-large' : '') + (featured ? ' is-featured' : '')}
    contextLabel={item.emerging_signal ? 'Emerging signal' : ''}
    onOpen={() => onOpen?.(item)}
    onWatch={researchActions.onWatch} onCompare={researchActions.onCompare}
    watched={researchActions.watchMap?.has(key)} compared={researchActions.compareMap?.has(key)}
    watchPending={researchActions.watchPending} onSourceOpen={researchActions.onSourceOpen}
    active={researchActions.active !== false}/>;
}
const WORLD_DESCRIPTIONS = {
  software:'Software architecture, cloud, security and engineering tools',
  ai_research:'Models, agents, papers and emerging research',
  hardware:'Chips, compute, displays and next-generation devices',
  product_design:'Products, user experience and design trends',
  strategy:'Competition, markets, partnerships and strategic moves',
  people:'Workforce, talent, learning and workplace technology',
  finance:'Markets, financial performance, operations and supply chains',
  manufacturing:'Production, automation, robotics and quality',
  explore:'A balanced view across technology and business',
};
function diverseStories(all, worlds) {
  const chosen = worlds.filter(w => w !== 'explore');
  const primary = all.filter(item => item.worlds?.some(w => chosen.includes(w)));
  const output = [], ids = new Set(), subjects = new Set();
  function add(item, strict) {
    if (!item || ids.has(item.article_id) || output.length >= 12) return false;
    const names = item.visual_subjects || [];
    if (strict && names.some(x => subjects.has(x))) return false;
    output.push(item); ids.add(item.article_id); names.forEach(x => subjects.add(x)); return true;
  }
  // Alternate selected worlds so one busy topic cannot occupy the first row.
  for (let round = 0; round < 3; round++) {
    for (const world of chosen) {
      if (output.length >= 8) break;
      primary.some(item => item.worlds?.includes(world) && add(item, true));
    }
  }
  for (const item of primary) { if (output.length >= 8) break; add(item, true); }
  // Include distinct research types, but retain the user's selected interests.
  for (const type of ['repository','paper','model','dataset','patent']) {
    if (output.length >= 11) break;
    if (!output.some(item => item.content_type === type)) {
      const pool = [...primary, ...all];
      pool.some(item => item.content_type === type && add(item, true));
    }
  }
  all.forEach(item => add(item, true));
  [...primary, ...all].forEach(item => add(item, false));
  return output;
}
export function AdaptiveOnboarding({ open, options, initial, onClose, onSaved }) {
  const [step, setStep] = useState(0);
  const [worlds, setWorlds] = useState([]);
  const [ids, setIds] = useState([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const dialogRef = useModalFocus(open, onClose);
  const selectionRef = useRef(null);
  useEffect(() => { if (open && selectionRef.current) selectionRef.current.scrollTop = 0; }, [open, step]);
  useEffect(() => {
    if (!open) return;
    setStep(0); setWorlds(initial?.professional_worlds || []); setIds([]); setError(''); setSaving(false);
  }, [open, initial]);
  const stories = useMemo(() => diverseStories(options?.stories || [], worlds), [options, worlds]);
  if (!open) return null;
  const toggleWorld = id => {
    // Changing the initial world selection resets prior story choices, so no
    // off-screen selection remains hidden after the sample mix changes.
    setIds([]);
    setWorlds(current => id === 'explore' ? (current.includes(id) ? [] : [id]) : current.includes(id) ? current.filter(v => v !== id) : [...current.filter(v => v !== 'explore'), id]);
  };
  const toggleStory = id => setIds(current => current.includes(id) ? current.filter(v => v !== id) : [...current, id].slice(0, 12));
  const save = async (skip = false) => {
    if (saving) return;
    setSaving(true); setError('');
    try {
      const result = await apiRequest('/viewer/preferences/onboarding', { method: 'POST', body: JSON.stringify({ worlds: skip ? [] : worlds, story_ids: skip ? [] : ids }) });
      onSaved(result.preferences); onClose();
    } catch (e) { setError(e?.message || 'Unable to save your interests. Try again.'); }
    finally { setSaving(false); }
  };
  return <div className="sampark-modal-overlay" onMouseDown={e => { if (e.target === e.currentTarget && !saving) onClose(); }}>
    <section ref={dialogRef} className="sampark-prefs-modal tax-adaptive-onboarding" role="dialog" aria-modal="true" aria-labelledby="tax-adaptive-title" tabIndex={-1}>
      <header className="sampark-prefs-header"><div><span className="sampark-prefs-eyebrow">Samsung TechAXis · {step + 1} / 2</span><h2 id="tax-adaptive-title">{step === 0 ? 'Discover your world.' : 'What catches your attention?'}</h2><p className="sampark-prefs-subtitle">{step === 0 ? 'Choose the areas closest to what you do.' : 'Pick intelligence you would actually want to explore.'}</p></div><button aria-label="Close" disabled={saving} onClick={onClose} type="button">×</button></header>
      <div className="tax-adaptive-selection-meta"><span>{step === 0 ? 'Choose one or more professional interests' : 'Choose the stories you would want to read'}</span><strong>{step === 0 ? worlds.length : ids.length} selected</strong></div>
      <div ref={selectionRef} className={'tax-adaptive-selection ' + (step === 0 ? 'is-worlds' : 'is-stories')} role="group" aria-label={step === 0 ? 'Professional interests' : 'Story choices — scroll to view more'}>
        {step === 0 ? (options?.worlds || []).map(w => <button aria-pressed={worlds.includes(w.id)} className={'tax-adaptive-choice' + (worlds.includes(w.id) ? ' is-selected' : '')} disabled={saving} key={w.id} onClick={() => toggleWorld(w.id)} type="button">
          <div className="tax-adaptive-choice-media"><CardVisual image={w.image} kind={w.id}/><span className="tax-adaptive-check" aria-hidden="true"><Icon name={worlds.includes(w.id) ? 'check' : 'plus'} size={16}/></span></div>
          <span className="tax-adaptive-choice-copy"><strong>{w.label}</strong><small>{WORLD_DESCRIPTIONS[w.id]}</small>{w.headline && <span className="tax-adaptive-example"><span>In the news</span><b>{w.headline}</b></span>}</span>
        </button>) : stories.map((item,index) => <button aria-pressed={ids.includes(item.article_id)} className={'tax-adaptive-choice' + (ids.includes(item.article_id) ? ' is-selected' : '')} disabled={saving} key={item.article_id} onClick={() => toggleStory(item.article_id)} type="button">
          <div className="tax-adaptive-choice-media">{isResearch(item) ? <ResearchArtifactIdentity kind={item.content_type} source={item.source || item.src}/> : <CardVisual item={item} paletteIndex={index}/>}<span className="tax-adaptive-check" aria-hidden="true"><Icon name={ids.includes(item.article_id) ? 'check' : 'plus'} size={16}/></span></div>
          <span className="tax-adaptive-choice-copy"><small className="tax-adaptive-story-kicker">{LABELS[item.content_type] || 'News'}{item.source || item.src ? ' · ' + (item.source || item.src) : ''}</small><strong>{researchArtifactTitle(item)}</strong>{isResearch(item) && metricLine(item) && <small>{metricLine(item)}</small>}</span>
        </button>)}

        {!options && <p role="status">Your latest intelligence is not available. You can continue with a balanced feed.</p>}
        {step === 1 && options && !stories.length && <p>No recent story examples are available.</p>}
      </div>
      {error && <p className="sampark-prefs-error" role="alert">{error}</p>}
      <footer className="sampark-prefs-footer"><button className="sampark-skip-btn" disabled={saving} onClick={() => initial?.completed_at ? onClose() : save(true)} type="button">{initial?.completed_at ? 'Keep current preferences' : 'Skip — balanced feed'}</button><div className="sampark-prefs-actions">{step === 1 && <button className="btn-secondary" disabled={saving} onClick={() => setStep(0)} type="button">Back</button>}{step === 0 ? <button className="btn-primary" disabled={saving} onClick={() => setStep(1)} type="button">Continue</button> : <button className="btn-primary" disabled={saving} onClick={() => save()} type="button">{saving ? 'Saving…' : 'Explore my For You'}</button>}</div></footer>
    </section>
  </div>;
}
const SECTIONS = [
  {id:'following',title:'On your radar',description:'Stories you follow and related developments.',icon:'bookmark',tone:'mint'},
  {id:'trending',title:'Beyond your interests',description:'Significant developments, independent of your preferences.',icon:'globe',tone:'blue'},
  {id:'personal',title:'Selected for you',description:'Intelligence matched to your interests and activity.',icon:'sparkle',tone:'blue'},
  {id:'emerging',title:'Ahead of the headlines',description:'Unusual activity in research and open technology.',icon:'radar',tone:'violet'},
  {id:'missed',title:'While you were away',description:'Newer stories without a recorded read since your last visit.',icon:'clock',tone:'amber'},
];
function followLabel(item) {
  const follow = item.briefing_follow;
  if (!follow) return '';
  if (follow.kind === 'following') return 'You follow this story';
  if (isResearch(item)) return 'Related research';
  return follow.published_after_follow ? 'Related · published since you followed' : 'Related to a followed story';
}
function FollowExplanation({ item }) {
  const label = followLabel(item);
  if (!label) return null;
  const follow = item.briefing_follow;
  return <div className="tax-edition-follow"><span><Icon name="bookmark" size={13}/>{label}</span>
    {follow.kind === 'related' && follow.anchor_title && <small>Because you follow: {follow.anchor_title}</small>}
    {follow.kind === 'related' && <small>Matched by topic and headline similarity.</small>}
  </div>;
}
// Expanded edition is a news bulletin, not another feed of cards.
function EditionBulletin({ item, onOpen, index }) {
  const summary = [item.summary_lead, item.summary, item.master_summary].find(v => typeof v === 'string' && v.trim())?.trim() ||
    (Array.isArray(item.summary_points) ? item.summary_points.filter(v => typeof v === 'string' && v.trim()).slice(0,2).join(' ') : '');
  const source = typeof item.src === 'string' ? item.src : typeof item.source === 'string' ? item.source : 'TechAXis';
  return <article className="tax-bulletin-row">
    <span className="tax-bulletin-index" aria-hidden="true">{String(index+1).padStart(2,'0')}</span>
    <div className="tax-bulletin-copy">
      <span className="tax-bulletin-kicker">{LABELS[item.content_type] || (typeof item.category === 'string' ? item.category : 'News')} · {source}</span>
      <h6>{researchArtifactTitle(item)}</h6>
      <p>{summary || 'Open the dossier for the available details.'}</p>
      <FollowExplanation item={item}/>
    </div>
    <button type="button" className="tax-bulletin-dossier" onClick={() => onOpen(item)} aria-label={`View dossier: ${researchArtifactTitle(item)}`}>View dossier <Icon name="chevR" size={14}/></button>
  </article>;
}
const editionItemId = item => String(item.article_id || item.article_key || item.id || item.url || '');

// The four cover tiles own one shared reader. A second click on the same
// tile closes it; switching tiles keeps the reader open and changes its lens.
function dailyTileSelection(current, tile) {
  if (current === tile) return { tile: '', filter: 'all' };
  return { tile, filter: tile === 'following' || tile === 'emerging' ? tile : 'all' };
}

export function DailyIntelligence({ edition, onOpen, onExpand, onFollowing }) {
  const [activeTile, setActiveTile] = useState('');
  const [filter,setFilter] = useState('all');
  const [opened, setOpened] = useState({ date: '', ids: [] });
  const tileRefs = useRef({});
  const expanded = Boolean(activeTile) && !(edition?.personalization_paused && activeTile === 'following');
  const editionDate = edition?.date || '';
  const section = edition?.sections || {};
  const all = Object.values(section).flat();
  const openedIds = new Set(opened.date === editionDate ? opened.ids : []);
  const isExplored = item => item.briefing_read_state === 'recorded' || openedIds.has(editionItemId(item));
  const exploredCount = all.filter(isExplored).length;
  const progress = all.length ? Math.round(100 * exploredCount / all.length) : 0;
  function openStory(item) {
    const id = editionItemId(item);
    if (id && !edition.personalization_paused) setOpened(current => ({ date: editionDate, ids: [...new Set([...(current.date === editionDate ? current.ids : []), id])] }));
    onOpen(item);
  }
  function closeEdition() {
    const trigger = tileRefs.current[activeTile];
    setActiveTile('');
    setFilter('all');
    trigger?.focus({ preventScroll: true });
    trigger?.scrollIntoView({ block: 'nearest', behavior: 'auto' });
  }
  const followRows = all.filter(item => Boolean(item.briefing_follow));
  const followCount = followRows.length;
  const sections = SECTIONS.map(group => ({...group, rows:section[group.id] || []})).filter(group => group.rows.length);
  // A trending story can also be followed. Show it in the radar filter
  // without duplicating it in the full edition.
  const tabs = SECTIONS.filter(group => group.id === 'following' ? followCount > 0 : (section[group.id] || []).length);
  const selected = filter === 'all' || tabs.some(tab=>tab.id===filter) ||
    (filter === 'following' && !edition?.personalization_paused) || filter === 'emerging' ? filter : 'all';
  const groups = selected === 'all' ? sections : [{...SECTIONS.find(group=>group.id===selected),rows:selected === 'following' ? followRows : section[selected] || []}];
  const date = edition?.date ? new Date(edition.date + 'T12:00:00').toLocaleDateString('en-IN', { weekday:'long', day:'numeric',month:'long',year:'numeric' }) : '';
  const words = all.reduce((n,item)=> n+String(item.summary_lead || item.summary || '').split(/\s+/).length+12,0);
  const minutes = Math.max(1, Math.ceil(words / 200));
  const lead = followRows[0] || section.trending?.[0] || section.personal?.[0] || all[0];
  const emerging = (section.emerging || []).length;
  const tiles = [
    { id:'developments', label:'Key developments', value:all.length, icon:'layers' },
    ...(!edition?.personalization_paused ? [{ id:'following', label:'On your radar', value:followCount, icon:'bookmark' }] : []),
    { id:'emerging', label:'Emerging signals', value:emerging, icon:'radar' },
    { id:'summary', label:'Your Summary', value:minutes + ' min read', icon:'file' },
  ];
  function toggle(tile) {
    const next = dailyTileSelection(expanded ? activeTile : '', tile);
    if (!next.tile) { closeEdition(); return; }
    if (!expanded) onExpand?.();
    setFilter(next.filter);
    setActiveTile(next.tile);
  }
  if (!edition?.count || !all.length) return null;
  return <section className={'tax-edition tax-edition-v2' + (expanded ? ' is-expanded' : '')} aria-labelledby="tax-edition-title">
    <div className="tax-edition-cover">
      <div className="tax-edition-main">
        <div className="tax-edition-masthead"><span>TECHAXIS / THE DAILY EDITION</span><time dateTime={edition.date}>{date}</time></div>
        <h3 id="tax-edition-title">Your Daily Intelligence<span>.</span></h3>
        <p>{edition.personalization_paused ? 'A global view of significant news and emerging technology.' : 'The developments that matter to you, and the ones you shouldn’t miss.'}</p>
        <div className="tax-edition-tiles" role="group" aria-label="Daily intelligence sections">
          {tiles.map(tile=>{
            const open = expanded && activeTile === tile.id;
            return <button key={tile.id} ref={node=>{tileRefs.current[tile.id]=node;}} type="button"
              className={'tax-edition-tile'+(tile.id==='summary'?' is-summary':'')+(open?' is-active':'')}
              aria-expanded={open} aria-controls={open?'tax-edition-reader':undefined}
              onClick={()=>toggle(tile.id)}>
              <span className="tax-edition-tile-label"><Icon name={tile.icon} size={16}/>{tile.label}</span>
              <span className="tax-edition-tile-bottom">
                {tile.id==='summary' ? <span className="tax-edition-estimate"><Icon name="clock" size={13}/>{tile.value}</span> : <strong>{tile.value}</strong>}
                <span className="tax-edition-tile-chevron" aria-hidden="true"><Icon name="chevD" size={16}/></span>
              </span>
            </button>;
          })}
        </div>
      </div>
      {lead && <button type="button" className="tax-edition-preview" key={editionItemId(lead)} onClick={() => openStory(lead)}>
        <CardVisual item={lead} className="tax-edition-preview-visual" label={isResearch(lead)}/>
        <div className="tax-edition-preview-copy"><span>{followLabel(lead) || 'IN THE SPOTLIGHT'}</span><strong>{researchArtifactTitle(lead)}</strong><small>Open dossier <Icon name="arrowRight" size={12}/></small></div>
      </button>}

    </div>
    {expanded && <div id="tax-edition-reader" className="tax-edition-reader" role="region" aria-label="Daily intelligence briefing">
      <header className="tax-edition-reader-head"><div><span>THE DAILY EDITION</span><h4>{selected==='all'?'The industry briefing':SECTIONS.find(group=>group.id===selected)?.title}</h4><p>Key developments at a glance. Open a dossier for the full context.</p></div><button type="button" className="tax-edition-close" onClick={closeEdition} aria-label="Close daily edition"><Icon name="x" size={18}/></button></header>
      <div className="tax-edition-reader-tools">
        {!edition.personalization_paused && <div className="tax-edition-progress"><span><Icon name="file" size={13}/> Edition progress</span><div className="tax-edition-progress-track" role="progressbar" aria-label="Stories explored or opened" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}><i style={{width:progress + "%"}}/></div><strong>{exploredCount} / {all.length} explored</strong></div>}
      <nav className="tax-edition-nav" aria-label="Daily intelligence sections">
        <button type="button" aria-pressed={selected==='all'} onClick={()=>setFilter('all')}>Full edition <span>{all.length}</span></button>
        {tabs.filter(group=>!edition.personalization_paused || group.id!=='following').map(group=><button key={group.id} type="button" aria-pressed={selected===group.id} onClick={()=>setFilter(group.id)}><Icon name={group.icon} size={14}/>{group.title}<span>{group.id==='following'?followCount:(section[group.id]||[]).length}</span></button>)}
      </nav>
      </div>
      <div className="tax-edition-groups">{groups.map((group,groupIndex)=><section key={group.id} className={'tax-edition-group tone-'+group.tone}>
        <div className="tax-edition-group-head"><div className="tax-edition-group-icon"><Icon name={group.icon} size={20}/></div><div><h5>{group.title}</h5><p>{group.description}</p></div><span>{String(group.rows.length).padStart(2,'0')}</span></div>
        {group.rows.length ? <div className="tax-bulletin-list">{group.rows.map((item,index)=><EditionBulletin key={editionItemId(item)} item={item} index={groups.slice(0,groupIndex).reduce((n,g)=>n+g.rows.length,0)+index} onOpen={openStory}/>)}</div> :
          <div className="tax-edition-empty">
            <p>{group.id==='following'?'No followed developments in this edition yet.':'No emerging signals in this edition yet.'}</p>
            {group.id==='following' && onFollowing && <button type="button" onClick={onFollowing}>View followed stories <Icon name="arrowRight" size={14}/></button>}
          </div>}
      </section>)}</div>
      {!edition.personalization_paused && <footer className="tax-edition-footer"><span>Following is private to you. Related stories are similarity-based, not verified event updates.</span>{onFollowing && <button type="button" onClick={onFollowing}>View all followed stories <Icon name="arrowRight" size={14}/></button>}</footer>}
    </div>}
  </section>;
}
