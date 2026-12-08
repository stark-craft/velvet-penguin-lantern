import React, { useRef } from 'react';
import Icon from '../../news-scrapper/components/Icon.jsx';
import { articleKey } from '../../news-scrapper/utils/intelligence.js';
import NewsCard from './NewsCard.jsx';

export default function LatestNews({ items=[], onOpen, onLike, onDislike, onFollow, onHide, onSourceOpen, votes={}, savedKeys, busyMap={}, savedHydrated, reactionsHydrated }){
  const safeItems = (items || []).filter(Boolean);
  const scrollerRef = useRef(null);

  if(!safeItems.length) return null;

  const count = safeItems.length;

  const scroll = (dir)=>{
    const el = scrollerRef.current;
    if(!el) return;
    const card = el.querySelector('.tsan-news-card');
    const gap = 14;
    const step = card ? card.offsetWidth + gap : 314;
    el.scrollBy({ left: dir * step, behavior: 'smooth' });
  };

  return (
    <section className="tsan-latest tsan-important" aria-label="Important News">
      <header className="tsan-latest-header">
        <div className="tsan-important-heading"><span className="tsan-important-icon"><Icon name="radar" size={18}/></span><div><h3>Important News <span className="tsan-latest-count">({count} stories)</span></h3><p>Highlighted by employee engagement and breadth of coverage.</p></div></div>
        <div className="tsan-latest-controls">
          <button aria-label="Scroll important news left" className="tsan-latest-arrow" onClick={()=> scroll(-1)} type="button"><Icon name="chevL" size={16} /></button>
          <button aria-label="Scroll important news right" className="tsan-latest-arrow" onClick={()=> scroll(1)} type="button"><Icon name="chevR" size={16} /></button>
        </div>
      </header>
      <div className="tsan-latest-scroll" ref={scrollerRef}>
        {safeItems.map(item=> {
          const key = articleKey(item);
          const v = (votes && votes[key]) || item.reactions || { like_count: 0, dislike_count: 0, viewer_reaction: 'neutral' };
          const busyReaction = busyMap?.[`${key}::reaction`];
          const busySave = busyMap?.[`${key}::save`];
          const busyHide = busyMap?.[`${key}::hide`];
          const reactionReady = Boolean(reactionsHydrated || (votes && votes[key]) || item.reactions);
          const saveReady = Boolean(savedHydrated);
          return <NewsCard key={key} variant="important" item={item} onOpen={onOpen} onLike={onLike} onDislike={onDislike} onFollow={onFollow} onHide={onHide} onSourceOpen={onSourceOpen} isFollowing={savedKeys?.has(key)} likeActive={v.viewer_reaction==='like'} dislikeActive={v.viewer_reaction==='dislike'} likeCount={Number(v.like_count || 0)} dislikeCount={Number(v.dislike_count || 0)} busyReaction={busyReaction} busySave={busySave} busyHide={busyHide} savedHydrated={saveReady} reactionsHydrated={reactionReady} />;
        })}
      </div>
    </section>
  );
}
