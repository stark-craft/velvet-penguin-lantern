import React from 'react';
import Icon from '../news-scrapper/components/Icon.jsx';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import CardVisual from './shared/CardVisual.jsx';
import './intelligence-profile.css';

const WORLD_LABELS = {software:'Software & Engineering',ai_research:'AI & Research',hardware:'Hardware & Electronics',product_design:'Product & Design',strategy:'Business & Strategy',people:'People & Talent',finance:'Finance & Operations',manufacturing:'Manufacturing & Quality',explore:'Explore Everything'};
const list = value => Array.isArray(value) ? value : [];
const selectedWorlds = prefs => list(prefs?.professional_worlds).filter(id => id !== 'explore' && Object.prototype.hasOwnProperty.call(WORLD_LABELS,id));
function profileMode(prefs, paused) {
  if (paused) return 'Personalization paused';
  if (selectedWorlds(prefs).length || list(prefs?.onboarding_story_ids).length) return 'Adaptive personalization';
  if (list(prefs?.topics).length || list(prefs?.outcomes).length || list(prefs?.source_families).length) return 'Existing preferences active';
  return prefs?.completed_at ? 'Balanced intelligence' : 'Discover your interests';
}
function labelFor(taxonomy, group, id) {
  return list(taxonomy?.[group]).find(item => item.id === id)?.label || String(id).replaceAll('_',' ');
}
function Tags({ values, taxonomy, group }) {
  return <div className="tax-profile-tags">{list(values).map(id => <span key={id}>{labelFor(taxonomy, group, id)}</span>)}</div>;
}
export function IntelligenceProfileBar({ preferences, paused, onOpen }) {
  return <section className="tax-profile-bar" aria-label="Your Intelligence Profile">
    <span className="tax-profile-bar-icon"><Icon name="sparkle" size={20}/></span>
    <div className="tax-profile-bar-copy"><strong>{paused ? 'Your intelligence, unpersonalized.' : 'Your intelligence, personalized.'}</strong><small>{paused ? 'Your saved interests are retained while personalization is paused.' : 'Your interests and activity shape your intelligence experience.'}</small></div>
    <button type="button" onClick={onOpen} className="tax-profile-bar-action">Your Intelligence Profile <Icon name="chevR" size={15}/></button>
  </section>;
}
export function IntelligenceProfile({ open, preferences, taxonomy, options, diagnostics, paused, followingCount, onClose, onRefine, onAdvanced, onFollowing }) {
  const dialogRef = useModalFocus(open,onClose);
  if (!open) return null;
  const worlds = selectedWorlds(preferences);
  const mode = profileMode(preferences,paused);
  const topics = list(preferences?.topics);
  const outcomes = list(preferences?.outcomes);
  const families = list(preferences?.source_families);
  const sampleTopics = list(preferences?.onboarding_topics);
  const sampleCount = list(preferences?.onboarding_story_ids).length;
  const learned = paused ? [] : list(diagnostics?.learned_topics).filter(row => row && typeof row.id === 'string' && Number.isFinite(row.affinity) && row.affinity >= .35 && row.affinity <= 1).slice(0,6);
  return <div className="sampark-modal-overlay" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="sampark-prefs-modal tax-profile-modal" ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="tax-profile-title" tabIndex={-1}>
      <header className="tax-profile-header"><div><span>TECHAXIS / PERSONAL INTELLIGENCE</span><h2 id="tax-profile-title">Your Intelligence Profile<span>.</span></h2><p>Your interests shape your experience. Your activity helps it evolve.</p><span className="tax-profile-mode">{mode}</span></div><button type="button" aria-label="Close intelligence profile" onClick={onClose}><Icon name="x" size={18}/></button></header>
      <div className="tax-profile-body">
        <section className="tax-profile-section"><div className="tax-profile-section-head"><h3>Your professional interests</h3><span>Selected by you</span></div>
          {worlds.length ? <div className="tax-profile-worlds">{worlds.map(id => {const world = list(options?.worlds).find(w => w.id === id);return <div className="tax-profile-world" key={id}><div className="tax-profile-world-art"><CardVisual kind={id} image={world?.image}/></div><strong>{world?.label || WORLD_LABELS[id]}</strong></div>;})}</div> : <p className="tax-profile-empty">{topics.length || outcomes.length || families.length ? 'Your existing detailed preferences are still active. You can add professional interests whenever you like.' : 'No professional interests selected. Explore a balanced feed or refine your interests.'}</p>}
          {sampleCount > 0 && <div className="tax-profile-samples"><strong>{sampleCount} intelligence examples selected</strong>{sampleTopics.length > 0 && <Tags values={sampleTopics} taxonomy={taxonomy} group="topics"/>}<small>Topics derived from the examples you picked, not from tracked activity.</small></div>}
        </section>
        <section className="tax-profile-section"><div className="tax-profile-section-head"><h3>Interests emerging from your activity</h3><span>Learned signals</span></div>
          {paused ? <p className="tax-profile-empty">Learning is paused. Saved preferences remain unchanged.</p> : learned.length ? <><div className="tax-profile-learned">{learned.map(row => <div key={row.id}><span>{labelFor(taxonomy,'topics',row.id)}</span><span className="tax-profile-affinity" role="img" aria-label={row.affinity >= .7 ? 'Stronger activity signal' : 'Emerging activity signal'}><i style={{width:Math.round(row.affinity*100)+'%'}}/></span></div>)}</div><small className="tax-profile-note">Based on recent activity signals, not explicit selections or probabilities.</small></> : <p className="tax-profile-empty">Not enough consistent activity to show learned interests yet. Your profile will evolve as you explore intelligence.</p>}
        </section>
        {(topics.length || outcomes.length || families.length) > 0 && <details className="tax-profile-details"><summary>Existing detailed preferences <Icon name="chevR" size={13}/></summary><div>{topics.length > 0 && <><strong>Topics</strong><Tags values={topics} taxonomy={taxonomy} group="topics"/></>}{outcomes.length > 0 && <><strong>Work outcomes</strong><Tags values={outcomes} taxonomy={taxonomy} group="outcomes"/></>}{families.length > 0 && <><strong>Source types</strong><Tags values={families} taxonomy={taxonomy} group="source_families"/></>}</div></details>}
        <button type="button" className="tax-profile-follow" onClick={onFollowing}><span className="tax-profile-follow-icon"><Icon name="bookmark" size={18}/></span><span><strong>Stories you're following</strong><small>Private to your profile{followingCount == null ? '' : ' · '+followingCount+' followed'}</small></span><Icon name="chevR" size={16}/></button>
      </div>
      <footer className="tax-profile-footer"><button type="button" className="tax-profile-advanced" onClick={onAdvanced}><Icon name="settings" size={15}/> Advanced personalization</button><button type="button" className="btn-primary" onClick={onRefine}>{worlds.length || sampleCount ? 'Refine my interests' : 'Discover my interests'} <Icon name="arrowRight" size={15}/></button></footer>
    </section>
  </div>;
}
