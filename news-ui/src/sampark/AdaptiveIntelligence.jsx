import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import { apiRequest } from '../shared/api/client.js';
import './adaptive-intelligence.css';

const LANES = { repository: 'repositories', paper: 'papers', model: 'models', dataset: 'datasets', patent: 'patents' };
const LABELS = { repository: 'Open source', paper: 'Research paper', model: 'AI model', dataset: 'Dataset', patent: 'Patent' };
export const isResearch = item => Boolean(item?.artifact_id && LANES[item?.content_type]);
const researchPath = item => '/research/' + LANES[item.content_type] + '?focus=' + encodeURIComponent(item.artifact_id);
const safeImage = value => {
  if (typeof value !== 'string' || !/^(https?:\/\/|\/)/i.test(value.trim())) return '';
  try { const url = new URL(value, window.location.origin); return ['http:', 'https:'].includes(url.protocol) ? url.href : ''; } catch { return ''; }
};
function Image({ value }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [value]);
  const src = safeImage(value);
  return src && !failed ? <img alt="" loading="lazy" onError={() => setFailed(true)} src={src} /> : <span className="tax-adaptive-art" aria-hidden="true" />;
}
function Story({ item }) {
  const summary = typeof item.summary_lead === 'string' ? item.summary_lead : typeof item.summary === 'string' ? item.summary : '';
  const source = typeof item.source === 'string' ? item.source : typeof item.src === 'string' ? item.src : 'TechAXis';
  return <><span className="tax-adaptive-type">{item.emerging_signal ? 'Emerging signal · ' : ''}{LABELS[item.content_type] || 'News'} · {source}</span><strong>{item.title}</strong>{summary && <p>{summary}</p>}{item.briefing_read_state && <small>{item.briefing_read_state === 'recorded' ? 'Previously explored' : 'No recorded read'}</small>}</>;
}
export function ResearchFeedCard({ item, large }) {
  return <Link className={'tax-adaptive-research-card' + (large ? ' is-large' : '')} to={researchPath(item)}>
    <div className="tax-adaptive-research-media"><Image value={item.image_url} /><span>{LABELS[item.content_type]}</span></div>
    <div className="tax-adaptive-research-body"><Story item={item}/><small>{item.research_status}</small><span className="tax-adaptive-open">Explore research →</span></div>
  </Link>;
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
  const stories = useMemo(() => {
    const all = options?.stories || [];
    const chosen = new Set(worlds);
    const relevant = all.filter(item => item.worlds?.some(w => chosen.has(w)));
    const remaining = all.filter(item => !relevant.includes(item));
    return [...relevant.slice(0, 8), ...remaining.slice(0, 4), ...relevant.slice(8), ...remaining.slice(4)].slice(0, 12);
  }, [options, worlds]);
  if (!open) return null;
  const toggleWorld = id => setWorlds(current => id === 'explore' ? (current.includes(id) ? [] : [id]) : current.includes(id) ? current.filter(v => v !== id) : [...current.filter(v => v !== 'explore'), id]);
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
      <div className="tax-adaptive-selection">
        {step === 0 ? (options?.worlds || []).map(w => <button aria-pressed={worlds.includes(w.id)} className={'tax-adaptive-choice' + (worlds.includes(w.id) ? ' is-selected' : '')} disabled={saving} key={w.id} onClick={() => toggleWorld(w.id)} type="button"><Image value={w.image}/><span><strong>{w.label}</strong></span><span className="tax-adaptive-check" aria-hidden="true">{worlds.includes(w.id) ? '✓' : '+'}</span></button>) : stories.map(item => <button aria-pressed={ids.includes(item.article_id)} className={'tax-adaptive-choice' + (ids.includes(item.article_id) ? ' is-selected' : '')} disabled={saving} key={item.article_id} onClick={() => toggleStory(item.article_id)} type="button"><Image value={item.image_url || item.image || item.top_image}/><span><small>{LABELS[item.content_type] || 'News'}</small><strong>{item.title}</strong></span><span className="tax-adaptive-check" aria-hidden="true">{ids.includes(item.article_id) ? '✓' : '+'}</span></button>)}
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
    {expanded && <div className="tax-adaptive-briefing-sections">{SECTIONS.map(([id, title, description]) => (section[id] || []).length > 0 && <section key={id}><h4>{title}</h4><p className="tax-adaptive-section-description">{description}</p>{section[id].map(item => <div className="tax-adaptive-briefing-row" key={item.article_id || item.id}>{isResearch(item) ? <Link to={researchPath(item)}><Story item={item}/></Link> : <button onClick={() => onOpen(item)} type="button"><Story item={item}/></button>}</div>)}</section>)}</div>}
  </section>;
}
