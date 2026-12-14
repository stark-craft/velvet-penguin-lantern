import React, { useEffect, useState } from 'react';
import NewsCard from './NewsCard.jsx';
import { articleKey } from '../../news-scrapper/utils/intelligence.js';

const INITIAL_DAYS = 3;
const MORE_DAYS = 5;

function dayHeading(value, now = new Date()) {
  const raw = String(value || '').slice(0, 10);
  const key = date => [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-');
  if (raw === key(now)) return 'Today';
  const yesterday = new Date(now);
  yesterday.setDate(yesterday.getDate() - 1);
  if (raw === key(yesterday)) return 'Yesterday';
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) return 'Date unavailable';
  const parsed = new Date(raw + 'T12:00:00');
  if (!Number.isFinite(parsed.getTime()) || key(parsed) !== raw) return 'Date unavailable';
  return parsed.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
}

export default function DayWiseNews({ grouped, onOpen, onLike, onDislike, onFollow, onHide, onSourceOpen, votes, savedKeys, busyMap, savedHydrated, reactionsHydrated, reviewAllowed, workflowReady, checkedMap, selectedIds, approvedIds, onCheck, onSubmitForReview }){
  const safeGrouped = (grouped || []).filter(Boolean).map(([d, its])=> [d, (its||[]).filter(Boolean)]).filter(([,its])=> its.length);
  const [visibleDays, setVisibleDays] = useState(INITIAL_DAYS);
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const refresh = () => setNow(new Date());
    const timer = window.setInterval(refresh, 60_000);
    document.addEventListener('visibilitychange', refresh);
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', refresh); };
  }, []);
  useEffect(() => { setVisibleDays(INITIAL_DAYS); }, [grouped]);
  if(!safeGrouped.length){
    return <p className="tsan-empty">No news matches these filters.</p>;
  }
  const shown = safeGrouped.slice(0, visibleDays);
  const remaining = safeGrouped.length - shown.length;
  const remainingCards = safeGrouped.slice(visibleDays).reduce((n, [, its]) => n + its.length, 0);
  return (
    <div className="tsan-daywise">
      {shown.map(([date, items], groupIndex)=>(
        <section key={date} className="tsan-day-section" aria-label={`News for ${date}`}>
          <header className="tsan-day-header">
            <h3 title={date}>{dayHeading(date, now)}</h3>
            <span className="tsan-day-rule" aria-hidden="true" />
            <span className="tsan-day-count">{items.length} {items.length === 1 ? 'story' : 'stories'}</span>
          </header>
          <div className="tsan-day-grid">
            {items.map((item,index)=> {
              const key = articleKey(item);
              const v = votes?.[key] || item.reactions || {};
              const busyReaction = Boolean(busyMap?.[`${key}::reaction`]);
              const busySave = Boolean(busyMap?.[`${key}::save`]);
              const busyHide = Boolean(busyMap?.[`${key}::hide`]);
              const reactionReady = Boolean(reactionsHydrated || votes[key] || item.reactions);
              const saveReady = Boolean(savedHydrated);
              return <NewsCard key={key} paletteIndex={shown.slice(0,groupIndex).reduce((n,[,rows])=>n+rows.length,0)+index} variant="daywise" item={item} onOpen={onOpen} onLike={onLike} onDislike={onDislike} onFollow={onFollow} onHide={onHide} onSourceOpen={onSourceOpen} isFollowing={savedKeys?.has(key)} likeActive={v.viewer_reaction==='like'} dislikeActive={v.viewer_reaction==='dislike'} likeCount={Number(v.like_count || 0)} dislikeCount={Number(v.dislike_count || 0)} busyReaction={busyReaction} busySave={busySave} busyHide={busyHide} savedHydrated={saveReady} reactionsHydrated={reactionReady} reviewAllowed={reviewAllowed} workflowReady={workflowReady} checked={Boolean(checkedMap?.[key])} isSelected={selectedIds?.has(key)} isApproved={approvedIds?.has(key)} onCheck={onCheck} onSubmitForReview={onSubmitForReview} />;
            })}
          </div>
        </section>
      ))}
      {remaining > 0 && (
        <div style={{ marginTop: 12 }}>
          <button className="btn-secondary" onClick={() => setVisibleDays((d) => d + MORE_DAYS)} type="button">
            Show older days ({remaining} more day{remaining === 1 ? '' : 's'} · {remainingCards} stories)
          </button>
        </div>
      )}
    </div>
  );
}
