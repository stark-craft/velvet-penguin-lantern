import React, { useEffect, useMemo, useState } from 'react';
import CardVisual from './shared/CardVisual.jsx';
import Icon from '../news-scrapper/components/Icon.jsx';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import { apiRequest } from '../shared/api/client.js';
import './adaptive-intelligence.css';

const LANES = { repository: 'repositories', paper: 'papers', model: 'models', dataset: 'datasets', patent: 'patents' };
const LABELS = { repository: 'Open source', paper: 'Research paper', model: 'AI model', dataset: 'Dataset', patent: 'Patent' };
export const isResearch = item => Boolean(item?.artifact_id && LANES[item?.content_type]);
function Story({ item }) {
  const summary = typeof item.summary_lead === 'string' ? item.summary_lead : typeof item.summary === 'string' ? item.summary : '';
  const source = typeof item.source === 'string' ? item.source : typeof item.src === 'string' ? item.src : 'TechAXis';
  return <><span className="tax-adaptive-type">{item.emerging_signal ? 'Emerging signal · ' : ''}{LABELS[item.content_type] || 'News'} · {source}</span><strong>{item.title}</strong>{summary && <p>{summary}</p>}{item.briefing_read_state && <small>{item.briefing_read_state === 'recorded' ? 'Previously explored' : 'No recorded read'}</small>}</>;
}
function metricLine(item) {
  const metrics = item.research_metrics || {};
  const entries = {repository:['stars','stars'],paper:['citations','citations'],model:['downloads','downloads'],dataset:['downloads','downloads'],patent:['family_count','family members']};
  const pair = entries[item.content_type];
  return pair && metrics[pair[0]] != null ? Number(metrics[pair[0]]).toLocaleString() + ' ' + pair[1] : '';
}
export function ResearchFeedCard({ item, large, onOpen, featured = false }) {
  return <button type="button" className={'tax-adaptive-research-card' + (large ? ' is-large' : '') + (featured ? ' is-featured' : '')} onClick={() => onOpen?.(item)} aria-label={'Open ' + item.title}>
    <div className="tax-adaptive-research-media"><CardVisual item={item} kind={item.content_type} label/><span className="tax-adaptive-media-source">{item.src || item.source || LABELS[item.content_type]}</span></div>
    <div className="tax-adaptive-research-body"><span className="tax-adaptive-type">{item.emerging_signal ? 'Emerging signal · ' : ''}{LABELS[item.content_type]}{item.category ? ' · ' + item.category : ''}</span><strong>{item.title}</strong>{item.summary && <p>{item.summary}</p>}<div className="tax-adaptive-research-meta"><span>{metricLine(item)}</span>{item.research_momentum != null && <span>{item.research_momentum >= 0 ? '+' : ''}{item.research_momentum}% momentum</span>}</div><small>{item.research_status}</small><span className="tax-adaptive-open">Open research dossier <Icon name="chevR" size={13}/></span></div>
  </button>;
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
      <div className={'tax-adaptive-selection ' + (step === 0 ? 'is-worlds' : 'is-stories')}>
        {step === 0 ? (options?.worlds || []).map(w => <button aria-pressed={worlds.includes(w.id)} className={'tax-adaptive-choice' + (worlds.includes(w.id) ? ' is-selected' : '')} disabled={saving} key={w.id} onClick={() => toggleWorld(w.id)} type="button">
          <div className="tax-adaptive-choice-media"><CardVisual image={w.image} kind={w.id}/><span className="tax-adaptive-check" aria-hidden="true"><Icon name={worlds.includes(w.id) ? 'check' : 'plus'} size={16}/></span></div>
          <span className="tax-adaptive-choice-copy"><strong>{w.label}</strong><small>{WORLD_DESCRIPTIONS[w.id]}</small>{w.headline && <span className="tax-adaptive-example"><span>In the news</span><b>{w.headline}</b></span>}</span>
        </button>) : stories.map(item => <button aria-pressed={ids.includes(item.article_id)} className={'tax-adaptive-choice' + (ids.includes(item.article_id) ? ' is-selected' : '')} disabled={saving} key={item.article_id} onClick={() => toggleStory(item.article_id)} type="button">
          <div className="tax-adaptive-choice-media"><CardVisual item={item} label={isResearch(item)}/><span className="tax-adaptive-check" aria-hidden="true"><Icon name={ids.includes(item.article_id) ? 'check' : 'plus'} size={16}/></span></div>
          <span className="tax-adaptive-choice-copy"><small className="tax-adaptive-story-kicker">{LABELS[item.content_type] || 'News'}{item.source || item.src ? ' · ' + (item.source || item.src) : ''}</small><strong>{item.title}</strong>{isResearch(item) && metricLine(item) && <small>{metricLine(item)}</small>}</span>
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
  ['trending', 'Top trending developments', 'Recent editorial importance and breadth of coverage, regardless of your interests.'],
  ['personal', 'What matters to you', 'Selected from your interests and activity.'],
  ['emerging', 'Ahead of the headlines', 'Unusual activity in research and open technology.'],
  ['missed', 'What you might have missed', 'Developments since your last visit without a recorded read.'],
  ['following', 'Stories you are following', 'Material developments related to your saved stories.'],
];
export function DailyIntelligence({ edition, onOpen, onExpand }) {
  const [expanded, setExpanded] = useState(false);
  const section = edition?.sections || {};
  if (!edition?.count) return null;
  const date = edition.date ? new Date(edition.date + 'T12:00:00').toLocaleDateString(undefined, { dateStyle: 'long' }) : '';
  const words = Object.values(section).flat().reduce((n, item) => n + String(item.summary_lead || item.summary || '').split(/\s+/).length + 12, 0);
  const minutes = Math.max(1, Math.ceil(words / 200));
  return <section className="tax-adaptive-daily" aria-labelledby="tax-adaptive-daily-title"><header><div><span className="tax-adaptive-eyebrow">YOUR INTELLIGENCE EDITION · {date}</span><h3 id="tax-adaptive-daily-title">Your Daily Intelligence</h3><p>{edition.count} key developments · {minutes} min read · {(section.emerging || []).length} emerging signals</p></div><button className="btn-primary" aria-expanded={expanded} onClick={() => { if (!expanded) onExpand?.(); setExpanded(!expanded); }} type="button">{expanded ? 'Close briefing' : 'Read your briefing'}</button></header>
    {expanded && <div className="tax-adaptive-briefing-sections">{SECTIONS.map(([id, title, description]) => (section[id] || []).length > 0 && <section key={id}><h4>{title}</h4><p className="tax-adaptive-section-description">{description}</p>{section[id].map(item => <div className="tax-adaptive-briefing-row" key={item.article_id || item.id}><button onClick={() => onOpen(item)} type="button"><CardVisual item={item} className="tax-briefing-thumb"/><div className="tax-briefing-copy"><Story item={item}/></div></button></div>)}</section>)}</div>}
  </section>;
}
