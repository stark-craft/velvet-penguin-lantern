import React, { useEffect, useState } from 'react';
import { samsungItemKey } from './samsungNewsModel.js';

export const LEADERSHIP_INTERVAL_MS = 20_000;
import Icon from '../../news-scrapper/components/Icon.jsx';
import CardVisual from '../shared/CardVisual.jsx';
function imageScaleOf(item) {
  return Math.min(
    1.8,
    Math.max(
      0.6,
      Number(
        item?.imageScale ??
        item?.image_scale ??
        1,
      ) || 1,
    ),
  );
}
export default function LeadershipMessageHero({
  items = [],
  onOpen,
}) {
  const [selectedKey, setSelectedKey] = useState('');
  const [paused, setPaused] = useState(false);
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

  if (!item) {
    return <article className="samsung-leadership-hero is-empty">
      <div className="samsung-leadership-copy"><h2>Leadership Messages</h2><p>No published leadership messages are currently available.</p></div>
    </article>;
  }
  const image =
    item.image_url ||
    item.top_image ||
    '';
  const author =
    item.author ||
    item.source ||
    item.src ||
    'Samsung Research Institute Delhi';
  const designation =
    item.designation ||
    item.role ||
    '';
  const summary = String(
  item.body ||
  item.summary ||
  ''
)
  .replace(/\s+/g, ' ')
  .trim();
  const imageScale =
    imageScaleOf(item);
  return (
    <article className="samsung-leadership-hero"
      aria-label="Leadership messages" aria-roledescription={count > 1 ? 'carousel' : undefined}
      onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
      onFocusCapture={() => setFocused(true)}
      onBlurCapture={event => { if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false); }}>
      <div className="samsung-leadership-image">
        <CardVisual key={activeKey} item={item} image={image} kind="strategy" fit="contain" className="is-contain" photoStyle={{ transform: `scale(${imageScale})` }} eager/>
      </div>
      <div className="samsung-leadership-copy">
        {/* <div className="samsung-leadership-eyebrow">
          <Icon
            name="quote"
            size={16}
          />
          <span>
            Leadership Message
          </span>
        </div> */}
        <div
          aria-hidden="true"
          className="samsung-leadership-quote"
        >
          “
        </div>
        <h2>
          {item.title ||
            'Leadership Message'}
        </h2>
        {summary && (
          <p>
            {summary}
          </p>
        )}
        <div className="samsung-leadership-footer">
          {count > 1 && <div className="samsung-leadership-controls" aria-label="Leadership carousel controls">
            <button type="button" aria-label="Previous leadership message" onClick={() => move(-1)}><Icon name="chevL" size={15} /></button>
            <span className="samsung-leadership-position" aria-live="off">{index + 1} / {count}</span>
            <button type="button" aria-label="Next leadership message" onClick={() => move(1)}><Icon name="chevR" size={15} /></button>
            <button type="button" className="samsung-leadership-play" aria-label={paused ? 'Resume automatic rotation' : 'Pause automatic rotation'} onClick={() => setPaused(value => !value)}>{paused ? 'Play' : 'Pause'}</button>
          </div>}
          {/* <div className="samsung-leadership-author">
            <strong>
              {author}
            </strong>
            <span>
              {designation}
            </span>
          </div> */}
          <button
            className="samsung-leadership-read"
            onClick={() =>
              onOpen?.(item)
            }
            type="button"
          >
            Read Message
            <Icon
              name="arrowRight"
              size={16}
            />
          </button>
        </div>
      </div>
    </article>
  );
}
