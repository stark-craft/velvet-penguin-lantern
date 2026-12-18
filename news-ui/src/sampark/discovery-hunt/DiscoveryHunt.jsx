import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Icon from '../../news-scrapper/components/Icon.jsx';
import { getHuntLeaderboard } from './discoveryHuntApi.js';
import { useDiscoveryHunt, formatTime } from './useDiscoveryHunt.js';
import './discovery-hunt.css';

// Owner-provided internal artwork lives ONLY in the ignored local folder.
// Vite emits normal hashed static asset URLs in production. Missing artwork
// is allowed (for source-only builds) and falls back to the approved clues.
const ARTWORK = import.meta.glob('./artwork/*.png', { eager: true, query: '?url', import: 'default' });
const artworkFor = number => ARTWORK['./artwork/SQ' + String(number).padStart(2, '0') + '.png'];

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
    clue: 'Found something that caught your eye? Don’t let the discovery end there! Pick one news story that sparks your curiosity and hit LIKE or FOLLOW. Let Samsung Tech AXis keep bringing you more of what interests you.',
    action: 'Like or follow one interesting story and unlock your third milestone.',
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

function Modal({ label, onCancel, children, artwork = false, ratio, completion = false }) {
  const ref = useRef(null);
  useEffect(() => {
    const node = ref.current;
    const previous = document.activeElement;
    if (!node.open) node.showModal();
    return () => { if (node.open) node.close(); if (previous?.isConnected) previous.focus?.(); };
  }, []);
  return <dialog ref={ref} className={'dh-modal' + (artwork ? ' dh-art-modal' : '') + (completion ? ' dh-art-completion' : '')}
    style={ratio ? { '--dh-art-ratio': ratio } : undefined} aria-label={label}
    onCancel={e => { e.preventDefault(); onCancel(); }}>{children}</dialog>;
}

// Deliberately use one native button over the entire artwork: there is
// no dependence on an unknown pixel coordinate or image dimensions.
function ArtworkButton({ number, label, fallback, onClick, onRatio, disabled = false }) {
  const src = artworkFor(number);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const showImage = Boolean(src && loaded && !failed);
  return <button type="button" className="dh-artwork-button" disabled={disabled} onClick={onClick} aria-label={label}>
    {src && !failed && <img src={src} alt="" className={showImage ? 'dh-artwork-image' : 'dh-artwork-image is-loading'}
      draggable={false} decoding="async"
      onLoad={event => {
        const image = event.currentTarget;
        if (image.naturalWidth && image.naturalHeight) {
          onRatio(image.naturalWidth / image.naturalHeight);
          setLoaded(true);
        } else setFailed(true);
      }}
      onError={() => setFailed(true)}/>}
    {!showImage && fallback}
  </button>;
}

function Welcome({ onStart, onSkip, busy, error }) {
  const [ratio, setRatio] = useState(null);
  return <Modal label="The Great Discovery Hunt" onCancel={() => { if (!busy) onSkip(); }} artwork ratio={ratio}>
    <ArtworkButton number={0} onRatio={setRatio} disabled={busy} onClick={onStart}
      label="Begin the Discovery Hunt"
      fallback={<span className="dh-artwork-fallback"><span className="dh-fallback-title">The Great Discovery Hunt</span><span>5 clues. 5 discoveries. Explore beyond the obvious.</span><span className="dh-fallback-cta">Begin the hunt</span></span>}/>
    <footer className="dh-art-footer">
      {error && <p className="dh-error" role="alert">{error}</p>}
      <button className="dh-quit" disabled={busy} onClick={onSkip} type="button">Skip quiz</button>
    </footer>
  </Modal>;
}

function Completion({ snapshot, onClose }) {
  const [ratio, setRatio] = useState(null);
  const [board, setBoard] = useState(null);
  const [showBoard, setShowBoard] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    let active = true;
    getHuntLeaderboard().then(result => { if (active) setBoard(result.items || []); })
      .catch(() => { if (active) setError('Leaderboard unavailable. Please try again.'); });
    return () => { active = false; };
  }, []);
  const load = async () => {
    setShowBoard(true); setLoading(true); setError('');
    try { setBoard((await getHuntLeaderboard()).items || []); }
    catch { setError('Leaderboard unavailable. Please try again.'); }
    finally { setLoading(false); }
  };
  const you = board?.find(row => row.is_you);
  if (showBoard) return <Modal label="Discovery Hunt leaderboard" onCancel={() => setShowBoard(false)}>
    <section className="dh-board-page">
      <span className="dh-board-eyebrow">SAMSUNG TechAXis</span>
      <h1>Discovery explorers</h1><p>Top 10 · ranked by time</p>
      {you && <div className="dh-your-rank"><span>Your rank</span><strong>#{you.rank}</strong><span>{formatTime(you.duration_ms)}</span></div>}
      {loading && <p role="status">Updating leaderboard…</p>}
      {board && <ol className="dh-board-list">{board.map(row => <li key={row.rank} className={row.is_you ? 'is-you' : ''}>
        <span className="dh-board-rank">#{row.rank}</span><span>{row.name}{row.is_you && <strong className="dh-you-label">YOU</strong>}</span><strong>{formatTime(row.duration_ms)}</strong>
      </li>)}</ol>}
      {error && <p role="alert" className="dh-error">{error}</p>}
      <button className="dh-primary" type="button" disabled={loading} onClick={load}>Refresh leaderboard</button>
      <button className="dh-secondary" type="button" onClick={() => setShowBoard(false)}>Back to completion</button>
    </section>
  </Modal>;
  return <Modal label="Samsung TechAXis Explorer" onCancel={onClose} artwork completion ratio={ratio}>
    <ArtworkButton number={6} onRatio={setRatio} onClick={onClose}
      label="Samsung TechAXis Explorer. Return to TechAXis."
      fallback={<span className="dh-artwork-fallback"><span className="dh-fallback-title">Samsung TechAXis Explorer</span><span>All five missions complete</span></span>}/>
    <div className="dh-welcome-body dh-art-completion-body">
      <p className="dh-completion-time">Time taken: <strong>{formatTime(snapshot.ended_at - snapshot.started_at)}</strong>{you && <> · Your rank: <strong>#{you.rank}</strong></>}</p>
      {error && <p role="alert" className="dh-error">{error}</p>}
      <button className="dh-primary" type="button" onClick={load}>View top explorers</button>
      <button className="dh-secondary" type="button" onClick={onClose}>Return to TechAXis</button>
    </div>
  </Modal>;
}

function MissionArtwork({ snapshot, onMinimize, onQuit, busy, error, onRetry }) {
  const [ratio, setRatio] = useState(null);
  const [confirmQuit, setConfirmQuit] = useState(false);
  const mission = MISSIONS[snapshot.step];
  if (!mission) return null;
  return <Modal label={'Mission ' + (snapshot.step + 1) + ': ' + mission.name} onCancel={onMinimize} artwork ratio={ratio}>
    <ArtworkButton number={snapshot.step+1} onRatio={setRatio} onClick={onMinimize}
      label={'Start mission: ' + mission.name + '. ' + mission.clue + ' ' + mission.action}
      fallback={<span className="dh-artwork-fallback">
        <span className="dh-fallback-emblem"><Icon name={mission.icon} size={44}/></span>
        <span className="dh-fallback-title">{mission.name}</span>
        <span className="dh-fallback-clue">“{mission.clue}”</span>
        <span className="dh-fallback-description">{mission.action}</span>
        <span className="dh-fallback-cta">Start mission <Icon name="chevR" size={18}/></span>
      </span>}/>
    <footer className="dh-art-footer">
      <div className="dh-art-status">
        {error && <p role="alert" className="dh-error">{error} <button type="button" onClick={onRetry}>Retry</button></p>}
        {!confirmQuit && <button type="button" className="dh-quit" onClick={()=>setConfirmQuit(true)}>Quit hunt</button>}
      </div>
      {confirmQuit && <div className="dh-quit-confirm">
        <span>End the hunt? You cannot start again.</span>
        <button type="button" disabled={busy} onClick={onQuit}>End hunt</button>
        <button type="button" disabled={busy} onClick={()=>setConfirmQuit(false)}>Keep playing</button>
      </div>}
    </footer>
  </Modal>;
}

function Tracker({ snapshot, elapsed, expanded, onExpand, onMinimize, onQuit, busy, error, onRetry }) {
  const mission = MISSIONS[snapshot.step];
  if (!mission) return null;
  // The existing server state decides which mission is current. Clicking the
  // image only minimizes the visual; it does NOT award a milestone or reset time.
  if (expanded) return <MissionArtwork key={snapshot.step} snapshot={snapshot}
    onMinimize={onMinimize} onQuit={onQuit} busy={busy} error={error} onRetry={onRetry}/>;
  return <button type="button" className="dh-launcher dh-art-launcher" onClick={onExpand}
    aria-label={'Open mission: ' + mission.name}>
    <span className="dh-launcher-emblem"><Icon name="radar" size={26}/></span>
    <span className="dh-launcher-main">
      <strong>Discovery Hunt</strong>
      <small>{mission.name}</small>
      {error && <small className="dh-launcher-error">Progress reconnecting</small>}
    </span>
    <span className="dh-launcher-end"><span className="dh-timer"><Icon name="clock" size={14}/>{elapsed}</span><Icon name="external" size={16}/></span>
  </button>;
}

// Visual layer only; the controller remains unchanged when design is replaced.
export default function DiscoveryHunt({ pathname }) {
  const { snapshot, intro, expanded, completion, playing, busy, error, elapsed, popupPending,
    command, refresh, setExpanded, setCompletion } = useDiscoveryHunt(pathname);
  if (!snapshot?.available) return null;
  return createPortal(<div className="dh-root" data-no-translate>
    {intro && <Welcome onStart={()=>command('start')} onSkip={()=>command('skip')} busy={busy} error={error} preview={snapshot.preview}/>}
    {playing && <Tracker snapshot={snapshot} elapsed={elapsed} expanded={expanded} onExpand={()=>setExpanded(true)} onMinimize={()=>setExpanded(false)} onQuit={()=>command('quit')} onRetry={refresh} busy={busy} error={error}/>}
    {completion && <Completion snapshot={snapshot} onClose={()=>setCompletion(false)}/>}
    {snapshot.preview && !intro && !playing && !completion && !popupPending && <button className="dh-dev-replay" disabled={busy} type="button" onClick={()=>command('replay')}>Replay Discovery Hunt (DEV){error ? ' · Retry' : ''}</button>}
  </div>, document.body);
}
