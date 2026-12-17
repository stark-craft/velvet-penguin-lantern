import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Icon from '../../news-scrapper/components/Icon.jsx';
import { getHuntLeaderboard } from './discoveryHuntApi.js';
import { useDiscoveryHunt, formatTime } from './useDiscoveryHunt.js';
import './discovery-hunt.css';

// All approved clues and the visual presentation are kept in this file.
// Parentheses in the brief were implementation criteria, not player hints.
export const MISSIONS = [
  {
    name: 'The Mirror of Interests',
    clue: 'No two minds are alike. So why should two people see the same world of news? Somewhere on this platform is a space that reflects your personalized news feed and brings the stories that cater to your interest. Can you find it?',
    action: 'Find the destination, set your preferences and unlock your first milestone.',
    icon: 'sparkle',
  },
  {
    name: 'The Knowledge Vault',
    clue: 'Some discoveries make headlines. Others become knowledge worth keeping. Hidden within this digital universe is a collection of Papers, Repositories, Models & Datasets waiting to be explored. Where would you go to uncover it?',
    action: 'Find the destination and unlock your second milestone.',
    icon: 'archive',
  },
  {
    name: 'Build Your Curiosity Trail',
    clue: 'Found something that caught your eye? Don’t let the discovery end there! Pick five news stories that spark your curiosity and hit FOLLOW button. Let Samsung Tech AXis keep bringing you more of what interests you.',
    action: 'Find five interesting stories, follow them and unlock your third milestone.',
    icon: 'bookmark',
  },
  {
    name: 'Pass The Curiosity On',
    clue: "Not every great discovery is meant to be kept to yourself. Somewhere in your network is a colleague who would love to stumble upon the news you've just discovered. Can you connect the dots and get the news to them?",
    action: 'Pick a news from Samsung Tech AXis and find a way to share it with a colleague through Knox Teams. Unlock the fourth milestone',
    icon: 'share',
  },
  {
    name: 'The Insider’s Secret',
    clue: 'The biggest stories aren’t always happening somewhere else. Some of the most interesting things are happening right here at SRI-D, within our own walls. There’s a place where these updates are waiting to be discovered. Can you find it?',
    action: 'Find the destination and unlock your final milestone.',
    icon: 'layers',
  },
];

function Compass({ complete = false }) {
  return <div className={'dh-compass' + (complete ? ' is-complete' : '')} aria-hidden="true">
    <div className="dh-compass-ring"/><div className="dh-compass-ring dh-compass-ring-inner"/>
    <span className="dh-orbit dh-orbit-top"/><span className="dh-orbit dh-orbit-right"/>
    <span className="dh-orbit dh-orbit-bottom"/><span className="dh-orbit dh-orbit-left"/>
    <div className="dh-compass-core"><Icon name={complete ? 'check' : 'radar'} size={44}/></div>
  </div>;
}

function Modal({ label, onCancel, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const node = ref.current;
    const previous = document.activeElement;
    if (!node.open) node.showModal();
    return () => { if (node.open) node.close(); if (previous?.isConnected) previous.focus?.(); };
  }, []);
  return <dialog ref={ref} className="dh-modal" aria-label={label}
    onCancel={e => { e.preventDefault(); onCancel(); }}>{children}</dialog>;
}

function MissionProgress({ step }) {
  return <ol className="dh-milestones" aria-label={step + ' of 5 missions completed'}>
    {MISSIONS.map((m, i) => <li key={m.name} className={i < step ? 'done' : i === step ? 'current' : ''} aria-label={'Mission ' + (i+1) + (i < step ? ' complete' : i === step ? ' current' : ' locked')}>
      <span><Icon name={i < step ? 'check' : m.icon} size={17}/></span>
      <small>{String(i+1).padStart(2,'0')}</small>
    </li>)}
  </ol>;
}

function Welcome({ onStart, onSkip, busy, error, preview }) {
  return <Modal label="The Great Discovery Hunt" onCancel={() => { if (!busy) onSkip(); }}>
    <div className="dh-welcome-hero">
      <div className="dh-wordmark">SAMSUNG <strong>TechAXis</strong></div>
      <Compass/>
      <h1>The Great<br/>Discovery Hunt</h1>
      <p>5 clues. 5 discoveries. One mission:<br/>Explore beyond the obvious.</p>
    </div>
    <div className="dh-welcome-body">
      <div className="dh-intro-items">
        <span><Icon name="radar" size={18}/> Discover five missions</span>
        <span><Icon name="clock" size={18}/> Race against the clock</span>
      </div>
      <p>Explore the portal to unlock each milestone. Complete all five to earn the Samsung TechAXis Explorer title and appear on the Discovery Hunt leaderboard.</p>
      {preview && <p className="dh-preview-label">Development replay · isolated test progress</p>}
      {error && <p className="dh-error" role="alert">{error}</p>}
      <button className="dh-primary" disabled={busy} onClick={onStart} type="button">Begin the Hunt <Icon name="chevR" size={20}/></button>
      <button className="dh-secondary" disabled={busy} onClick={onSkip} type="button">Skip</button>
    </div>
  </Modal>;
}

function Completion({ snapshot, onClose }) {
  const [board, setBoard] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const load = async () => {
    setLoading(true); setError('');
    try { setBoard((await getHuntLeaderboard()).items || []); }
    catch { setError('Leaderboard unavailable. Please try again.'); }
    finally { setLoading(false); }
  };
  return <Modal label="Samsung TechAXis Explorer" onCancel={onClose}>
    <div className="dh-welcome-hero dh-completion-hero">
      <div className="dh-wordmark">SAMSUNG <strong>TechAXis</strong></div>
      <Compass complete/>
      <h1>Samsung TechAXis<br/>Explorer</h1>
      <p>Five discoveries. One incredible journey.</p>
    </div>
    <div className="dh-welcome-body">
      <div className="dh-complete-stats">
        <div><strong>5 / 5</strong><span>Missions completed</span></div>
        <div><strong>{formatTime(snapshot.ended_at - snapshot.started_at)}</strong><span>Time taken</span></div>
      </div>
      {!board && <p>You've earned your Explorer title and a place on the Discovery Hunt leaderboard.</p>}
      {board && <section className="dh-leaderboard" aria-label="Discovery Hunt leaderboard">
        <h2>Discovery Hunt leaderboard</h2>
        {board.length ? <ol>{board.map(row => <li key={row.rank}>
          <span className="dh-rank">{row.rank}</span>
          <span>{row.name}{row.is_you ? ' (You)' : ''}</span>
          <strong>{formatTime(row.duration_ms)}</strong>
        </li>)}</ol> : <p>No explorers to display yet.</p>}
      </section>}
      {error && <p role="alert" className="dh-error">{error}</p>}
      <button className="dh-primary" type="button" disabled={loading} onClick={load}>{loading ? 'Loading…' : board ? 'Refresh leaderboard' : 'View leaderboard'} <Icon name="chevR" size={18}/></button>
      <button className="dh-secondary" type="button" onClick={onClose}>Return to TechAXis</button>
    </div>
  </Modal>;
}

function Tracker({ snapshot, elapsed, expanded, onExpand, onMinimize, onQuit, busy, error, onRetry }) {
  const [confirmQuit, setConfirmQuit] = useState(false);
  const mission = MISSIONS[snapshot.step];
  if (!mission) return null;
  if (!expanded) return <button type="button" className="dh-launcher" onClick={onExpand}>
    <Icon name="radar" size={23}/><span>Discovery Hunt<small>{snapshot.step}/5 completed · {elapsed}</small></span><Icon name="chevR" size={18}/>
  </button>;
  return <aside className="dh-tracker" aria-label="Discovery Hunt current mission" data-no-translate>
    <div className="dh-tracker-head">
      <span><Icon name="radar" size={21}/> Discovery Hunt</span>
      <span className="dh-timer"><Icon name="clock" size={15}/>{elapsed}</span>
      <button type="button" className="dh-icon-btn" aria-label="Minimize hunt" onClick={onMinimize}><Icon name="chevD" size={20}/></button>
    </div>
    <MissionProgress step={snapshot.step}/>
    <div className="dh-clue" key={snapshot.step} aria-live="polite">
      <div className="dh-mission-number">MISSION {String(snapshot.step+1).padStart(2,'0')} / 05</div>
      <h2>{mission.name}</h2>
      <blockquote>“{mission.clue}”</blockquote>
      <p>{mission.action}</p>
      {snapshot.step===2 && <div className="dh-follow-progress" aria-label={snapshot.followed_count+' of 5 stories followed'}>
        {Array.from({length:5},(_,i)=><span key={i} className={i<snapshot.followed_count?'done':''}><Icon name={i<snapshot.followed_count?'check':'bookmark'} size={17}/></span>)}
        <strong>{snapshot.followed_count}/5</strong>
      </div>}
    </div>
    <footer className="dh-tracker-footer">
      {error ? <p role="alert" className="dh-error">{error} <button type="button" onClick={onRetry}>Retry</button></p> : <span><i/> Waiting for your discovery</span>}
      {confirmQuit ? <div className="dh-quit-confirm"><span>End the hunt? You cannot start again.</span><button type="button" disabled={busy} onClick={onQuit}>End hunt</button><button type="button" disabled={busy} onClick={()=>setConfirmQuit(false)}>Keep playing</button></div>
        : <button className="dh-quit" type="button" onClick={()=>setConfirmQuit(true)}>Quit hunt</button>}
    </footer>
  </aside>;
}

// Visual layer only; the controller remains unchanged when design is replaced.
export default function DiscoveryHunt({ pathname }) {
  const { snapshot, intro, expanded, completion, playing, busy, error, elapsed,
    command, refresh, setExpanded, setCompletion } = useDiscoveryHunt(pathname);
  if (!snapshot?.available) return null;
  return createPortal(<div className="dh-root" data-no-translate>
    {intro && <Welcome onStart={()=>command('start')} onSkip={()=>command('skip')} busy={busy} error={error} preview={snapshot.preview}/>}
    {playing && <Tracker snapshot={snapshot} elapsed={elapsed} expanded={expanded} onExpand={()=>setExpanded(true)} onMinimize={()=>setExpanded(false)} onQuit={()=>command('quit')} onRetry={refresh} busy={busy} error={error}/>}
    {completion && <Completion snapshot={snapshot} onClose={()=>setCompletion(false)}/>}
    {snapshot.preview && !intro && !playing && !completion && <button className="dh-dev-replay" disabled={busy} type="button" onClick={()=>command('replay')}>Replay Discovery Hunt (DEV){error ? ' · Retry' : ''}</button>}
  </div>, document.body);
}
