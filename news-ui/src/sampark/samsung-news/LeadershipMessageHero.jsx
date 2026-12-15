import React, { useEffect, useState } from 'react';
import { samsungItemKey } from './samsungNewsModel.js';
import Icon from '../../news-scrapper/components/Icon.jsx';
import { LeadershipPortrait } from './LeadershipPortrait.jsx';

export const LEADERSHIP_INTERVAL_MS = 20_000;

// One presentational card for all three surfaces. Preview uses the same body,
// type, dimensions and portrait frame as the published carousel.
export function LeadershipMessageCard({ item, onOpen, portraitFrame, coverName, children, interactionProps = {} }) {
  if (!item) return <article className="samsung-leadership-hero tax-leadership-card is-empty"><div className="samsung-leadership-copy"><h2>Leadership Messages</h2><p>No published leadership messages are currently available.</p></div></article>;
  const image = item.image_url || item.cover?.url || item.top_image || '';
  const summary = String(item.body || item.summary || '').replace(/\s+/g,' ').trim();
  return <article className="samsung-leadership-hero tax-leadership-card" {...interactionProps}>
    <div className="samsung-leadership-image">
      <LeadershipPortrait key={image} url={image} name={coverName ?? item.cover?.name} frame={portraitFrame} alt={item.author ? 'Portrait of '+item.author : 'Leadership portrait'} />
    </div>
    <div className="samsung-leadership-copy">
      <div className="samsung-leadership-quote" aria-hidden="true">“</div>
      <h2>{item.title || 'Leadership Message'}</h2>
      {summary && <p>{summary}</p>}
      <div className="samsung-leadership-footer">
        <button className="samsung-leadership-read" onClick={()=>onOpen?.(item)} type="button" disabled={!onOpen}>Read Message <Icon name="arrowRight" size={16}/></button>
      </div>
    </div>
    {children}
  </article>;
}

export default function LeadershipMessageHero({ items = [], onOpen }) {
  const [selectedKey, setSelectedKey] = useState('');
  const [paused, setPaused] = useState(() => typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches));
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [visible, setVisible] = useState(() => typeof document === 'undefined' || !document.hidden);
  const keys = items.map(samsungItemKey);
  const signature = JSON.stringify(keys);
  const count = keys.length;
  const index = Math.max(0, keys.indexOf(selectedKey));
  const item = items[index];
  const activeKey = keys[index] || '';

  // Keep the selected record on refresh, but reset to the first leader if removed.
  useEffect(() => {
    if (selectedKey && !JSON.parse(signature).includes(selectedKey)) setSelectedKey('');
  }, [signature, selectedKey]);
  useEffect(() => {
    if (typeof document === 'undefined') return undefined;
    const sync = () => setVisible(!document.hidden);
    document.addEventListener('visibilitychange', sync);
    return () => document.removeEventListener('visibilitychange', sync);
  }, []);
  useEffect(() => {
    if (count < 2 || paused || hovered || focused || !visible) return undefined;
    const next = JSON.parse(signature);
    const timer = window.setTimeout(() => {
      setSelectedKey(next[(index + 1) % next.length]);
    }, LEADERSHIP_INTERVAL_MS);
    return () => window.clearTimeout(timer);
  }, [signature, count, index, activeKey, paused, hovered, focused, visible]);
  const move = step => setSelectedKey(keys[(index + step + count) % count]);

  return <LeadershipMessageCard item={item} onOpen={onOpen} interactionProps={{
    'aria-label':'Leadership messages', 'aria-roledescription':count>1?'carousel':undefined,
    onMouseEnter:()=>setHovered(true), onMouseLeave:()=>setHovered(false),
    onFocusCapture:()=>setFocused(true),
    onBlurCapture:event=>{if(!event.currentTarget.contains(event.relatedTarget))setFocused(false);}
  }}>
    {count>1 && <div className="tax-leader-nav" aria-label="Leadership carousel controls">
      <button type="button" className="is-prev" aria-label="Previous leadership message" onClick={()=>move(-1)}><Icon name="chevL" size={18}/></button>
      <button type="button" className="is-next" aria-label="Next leadership message" onClick={()=>move(1)}><Icon name="chevR" size={18}/></button>
      <button type="button" className="is-pause" aria-label={paused?'Resume automatic rotation':'Pause automatic rotation'} aria-pressed={paused} onClick={()=>setPaused(value=>!value)}><Icon name={paused?'play':'pause'} size={13}/></button>
    </div>}
  </LeadershipMessageCard>;
}
