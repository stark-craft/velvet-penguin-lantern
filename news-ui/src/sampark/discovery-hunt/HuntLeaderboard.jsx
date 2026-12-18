import React, { useEffect, useRef, useState } from 'react';
import { getHuntLeaderboard } from './discoveryHuntApi.js';
import { formatTime } from './useDiscoveryHunt.js';
import './discovery-hunt.css';

export default function HuntLeaderboard({ onBack, backLabel = 'Back to completion' }) {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const active = useRef(false);
  const pending = useRef(false);
  async function load() {
    if (pending.current) return;
    pending.current = true; setLoading(true); setError('');
    try {
      const next = await getHuntLeaderboard();
      if ((next.items || []).some(row => !row.knox_id)) throw new Error('The leaderboard backend needs its Knox ID update.');
      if (active.current) setResult(next);
    } catch (e) {
      if (active.current) setError(e.message || 'Leaderboard unavailable. Please try again.');
    } finally {
      pending.current = false;
      if (active.current) setLoading(false);
    }
  }
  useEffect(() => { active.current = true; void load(); return () => { active.current = false; }; }, []);
  useEffect(() => {
    if (!result?.available || result.ends_at == null) return;
    const timer = window.setTimeout(() => setResult({ available: false, items: [] }),
      Math.max(0, result.ends_at - result.server_now));
    return () => window.clearTimeout(timer);
  }, [result]);
  const items = result?.items || [];
  const you = items.find(row => row.is_you);
  return <div className="dh-root dh-leaderboard-host" data-no-translate>
    <section className="dh-ranking" aria-label="Discovery Hunt leaderboard">
      <header className="dh-ranking-hero">
        <div><p className="dh-ranking-eyebrow">SAMSUNG TechAXis · Discovery Hunt</p><h1>Leaderboard</h1><p>Top 10, plus your position.</p></div>
        <button className="dh-ranking-refresh" type="button" disabled={loading} onClick={load}>{loading ? 'Updating…' : 'Refresh'}</button>
      </header>
      <div className="dh-ranking-body">
        {result?.available && <div className="dh-ranking-personal">
          <div><span>Your rank</span><strong>{you ? '#' + you.rank : 'Unranked'}</strong></div>
          <div><span>{you ? 'Knox ID' : 'Join the explorers'}</span><strong className="dh-ranking-id">{you?.knox_id || 'Complete all five missions'}</strong></div>
          <div><span>Completion time</span><strong>{you ? formatTime(you.duration_ms) : '—'}</strong></div>
        </div>}
        {error && <p role="alert" className="dh-ranking-message">{error}</p>}
        {!result && loading && <p role="status" className="dh-ranking-message">Loading explorers…</p>}
        {result && !result.available && <p className="dh-ranking-message">The Discovery Hunt leaderboard is currently unavailable.</p>}
        {result?.available && <>
          <div className="dh-ranking-caption"><h2>Top explorers</h2><span>Ranked by completion time</span></div>
          {items.length ? <div className="dh-ranking-table-wrap"><table className="dh-ranking-table">
            <thead><tr><th scope="col">Rank</th><th scope="col">Knox ID</th><th scope="col">Time</th></tr></thead>
            <tbody>{items.map(row => <tr key={row.knox_id} className={row.is_you ? 'is-you' : ''}>
              <td><span className={'dh-ranking-place place-' + row.rank}>#{row.rank}</span></td>
              <th scope="row">{row.knox_id}{row.is_you && <span className="dh-ranking-you">YOU</span>}</th>
              <td>{formatTime(row.duration_ms)}</td>
            </tr>)}</tbody>
          </table></div> : <p className="dh-ranking-message">No finishers yet. Be the first explorer.</p>}
          {you?.rank > 10 && <p className="dh-ranking-note">Your position is included below the top 10.</p>}
        </>}
        <button className="dh-ranking-back" type="button" onClick={onBack}>{backLabel}</button>
      </div>
    </section>
  </div>;
}
