import React, { useState } from 'react';
import Icon from '../news-scrapper/components/Icon.jsx';
import { newsCategoryLabel } from './shared/newsMetadata.js';

const SECTIONS = [
  {id:'personal',title:'Top news for you'},
  {id:'trending',title:'Beyond your interests'},
  {id:'following',title:'Stories you follow'},
  {id:'emerging',title:'Emerging intelligence'},
  {id:'missed',title:'While you were away'},
];
const identity = item => String(item?.article_id || item?.article_key || item?.id || item?.link || item?.title || '');
function summaryOf(item) {
  const lead = typeof item.summary_lead === 'string' ? item.summary_lead.trim() : '';
  const summary = typeof item.summary === 'string' ? item.summary.trim() : '';
  const points = Array.isArray(item.summary_points) ? item.summary_points.filter(p => typeof p === 'string' && p.trim()) : [];
  return lead || summary || points.slice(0,2).join(' ') || 'Open the dossier for the available article details.';
}
export default function DailySummary({ edition, onOpen, onExpand, onFollowing }) {
  const [expanded,setExpanded] = useState(false);
  const sections = edition?.sections || {};
  const used = new Set();
  const groups = SECTIONS.map(group => ({...group, rows:(sections[group.id] || []).filter(item => {
    const key=identity(item);
    if(!key || used.has(key)) return false;
    used.add(key);
    return true;
  })})).filter(group=>group.rows.length);
  const count = groups.reduce((total,group)=>total+group.rows.length,0);
  if(!count) return null;
  const toggle = () => {if(!expanded)onExpand?.();setExpanded(current=>!current);};
  return <section className="tax-daily-summary" aria-labelledby="tax-daily-summary-title">
    <button type="button" className="tax-daily-summary-toggle" aria-expanded={expanded} aria-controls={expanded ? 'tax-daily-summary-body' : undefined} onClick={toggle}>
      <span><strong id="tax-daily-summary-title">Your Daily Intelligence Summary</strong><small>{count} key developments</small></span>
      <span className="tax-daily-summary-expand">{expanded?'Collapse':'Expand'} <Icon name={expanded?'up':'down'} size={16}/></span>
    </button>
    {expanded && <div className="tax-daily-summary-body" id="tax-daily-summary-body">
      {groups.map(group=><section className="tax-summary-group" key={group.id}>
        <h4>{group.title}</h4>
        {group.rows.map(item=><article className="tax-summary-row" key={identity(item)}>
          <div className="tax-summary-copy">
            <small>{newsCategoryLabel(item)}{item.briefing_follow?.kind === 'following' ? ' · You follow this story' : item.briefing_follow?.kind === 'related' ? ' · Related to a followed story' : ''}</small>
            <strong>{item.title}</strong>
            <p>{summaryOf(item)}</p>
            {item.briefing_follow?.kind === 'related' && item.briefing_follow.anchor_title && <small>Related to: {item.briefing_follow.anchor_title}</small>}
          </div>
          <button className="tax-summary-dossier" type="button" onClick={()=>onOpen(item)} aria-label={`View dossier: ${item.title}`}>View dossier <Icon name="chevR" size={14}/></button>
        </article>)}
      </section>)}
      {!edition.personalization_paused && onFollowing && <button type="button" className="tax-summary-following" onClick={onFollowing}>View all followed stories <Icon name="chevR" size={14}/></button>}
    </div>}
  </section>;
}
