import { useCallback, useEffect, useRef, useState } from 'react';
import { HUNT_SIGNAL, openHunt, readHunt, huntAction, replayHunt, isSriDVisible } from './discoveryHuntApi.js';
import { REACTION_UPDATED } from '../../news-scrapper/utils/reactionSync.js';

const AUTO_POPUP_DELAY_MS = 1000;

export function formatTime(ms) {
  const seconds = Math.max(0, Math.floor((Number(ms) || 0) / 1000));
  const pad = n => String(n).padStart(2, '0');
  const hours = Math.floor(seconds / 3600);
  return (hours ? pad(hours) + ':' : '') + pad(Math.floor(seconds / 60) % 60) + ':' + pad(seconds % 60);
}

function serverTime(snapshot) {
  return snapshot ? snapshot.server_now + Math.max(0, performance.now() - snapshot.receivedAt) : 0;
}

// Mounted once per verified employee, outside retained workspaces. Modal is
// only claimed once on the server, not via localStorage or a browser-only flag.
export function useDiscoveryHunt(pathname) {
  const [snapshot, setSnapshot] = useState(null);
  const [intro, setIntro] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [completion, setCompletion] = useState(false);
  const [popupRequest, setPopupRequest] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [, tick] = useState(0);
  const opening = useRef(null);
  const stateRef = useRef(null);
  const alive = useRef(false);
  const operation = useRef(false);
  const unavailable = useRef(false);

  const queuePopup = useCallback((kind, value) => {
    setIntro(false); setExpanded(false); setCompletion(false);
    setPopupRequest({ kind, status: value.status, step: value.step, startedAt: value.started_at });
  }, []);

  const apply = useCallback((value, showIntro = false) => {
    if (!alive.current || !value || typeof value.available !== 'boolean') return;
    const previous = stateRef.current;
    if (unavailable.current && value.available) return;
    if (!value.available) unavailable.current = true;
    if (value.available && previous?.available && (value.revision ?? 0) < (previous.revision ?? 0)) return;
    const next = { ...value, receivedAt: performance.now() };
    stateRef.current = next;
    setSnapshot(next);
    if (showIntro && value.show_intro && value.available) { setPopupRequest(null); setExpanded(false); setCompletion(false); setIntro(true); }
    if (!value.available || value.status !== 'offered') setIntro(false);
    // Delay automatic artwork changes, without restarting the delay for
    // same-mission polls, partial progress, or reaction synchronization.
    if (value.available && value.status === 'playing'
      && (previous?.status === 'offered' || (previous?.status === 'playing' && value.step > previous.step))) {
      queuePopup('mission', value);
    }
    if (previous?.status === 'playing' && value.status === 'completed' && value.available) queuePopup('completion', value);
    if (!value.available || value.status === 'quit' || value.status === 'skipped') {
      setIntro(false); setExpanded(false); setCompletion(false); setPopupRequest(null);
    }
  }, [queuePopup]);

  useEffect(() => {
    if (!popupRequest) return;
    const timer = window.setTimeout(() => {
      const current = stateRef.current;
      if (!alive.current) return;
      setPopupRequest(null);
      if (!current?.available || current.status !== popupRequest.status
        || current.step !== popupRequest.step || current.started_at !== popupRequest.startedAt
        || (current.ends_at != null && serverTime(current) >= current.ends_at)) return;
      if (popupRequest.kind === 'intro') setIntro(true);
      if (popupRequest.kind === 'mission') setExpanded(true);
      if (popupRequest.kind === 'completion') setCompletion(true);
    }, AUTO_POPUP_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [popupRequest]);

  const changeExpanded = useCallback(value => {
    setPopupRequest(null); setExpanded(value);
  }, []);
  const changeCompletion = useCallback(value => {
    setPopupRequest(null); setCompletion(value);
  }, []);

  useEffect(() => {
    alive.current = true;
    let disposed = false;
    // React StrictMode replays effects, but retains the ref/promise.
    if (!opening.current) opening.current = openHunt();
    opening.current.then(value => { if (!disposed) apply(value, true); }).catch(() => {});
    return () => { disposed = true; alive.current = false; };
  }, [apply]);

  const refresh = useCallback(async () => {
    try { apply(await readHunt()); setError(''); }
    catch (e) {
      if (e.status===401 || e.status===403 || e.status===404) { apply({available:false}); return; }
      if (alive.current && stateRef.current?.status==='playing') setError('Progress is reconnecting.');
    }
  }, [apply]);

  const record = useCallback(async (name, detail = {}) => {
    const current = stateRef.current;
    if (!current?.available || current.status !== 'playing') return;
    try { apply(await huntAction(name, detail)); if (alive.current) setError(''); }
    catch (e) {
      if (e.status===401 || e.status===403 || e.status===404) { apply({available:false}); return; }
      if (alive.current) setError('Progress could not be saved. Retry or repeat the action.');
    }
  }, [apply]);

  const command = useCallback(async name => {
    if (operation.current) return;
    operation.current = true; setBusy(true); setError('');
    try {
      const next = name === 'replay' ? await replayHunt() : await huntAction(name);
      if (!alive.current) return;
      apply(next, name === 'replay');
      if (name === 'start' && next.status === 'playing') setIntro(false);
      if (name === 'replay') { setCompletion(false); setExpanded(false); }
    } catch (e) {
      if (e.status===401 || e.status===403 || e.status===404) { apply({available:false}); return; }
      if (alive.current) setError(e.message || 'Try again.');
    } finally {
      operation.current = false;
      if (alive.current) setBusy(false);
    }
  }, [apply]);

  const playing = snapshot?.available && snapshot.status === 'playing';
  useEffect(() => {
    if (!playing) return;
    const signal = event => {
      const { action, share_id } = event.detail || {};
      if (action === 'sri_d_visited') void record(action);
      if (action === 'knox_launch') void record(action, { share_id });
    };
    window.addEventListener(HUNT_SIGNAL, signal);
    const poll = window.setInterval(refresh, 6000);
    const focus = () => { if (document.visibilityState === 'visible') void refresh(); };
    const mutation = event => {
      const url = event.detail?.url || '';
      if (url.startsWith('/viewer/saved') || url.startsWith('/viewer/preferences')) void refresh();
    };
    window.addEventListener('sense-workspace-data-change', mutation);
    window.addEventListener(REACTION_UPDATED, refresh);
    window.addEventListener('focus', focus);
    document.addEventListener('visibilitychange', focus);
    // Backend-only progress hooks are reflected by the next read.
    return () => {
      window.removeEventListener(HUNT_SIGNAL, signal);
      window.clearInterval(poll);
      window.removeEventListener('sense-workspace-data-change', mutation);
      window.removeEventListener(REACTION_UPDATED, refresh);
      window.removeEventListener('focus', focus);
      document.removeEventListener('visibilitychange', focus);
    };
  }, [playing, record, refresh]);

  useEffect(() => {
    if (!playing) return;
    if (snapshot.step === 1 && /^\/research(?:\/|$)/.test(pathname)) void record('research_visited');
    if (snapshot.step === 4 && pathname === '/samsung-news' && isSriDVisible()) void record('sri_d_visited');
  }, [playing, snapshot?.step, pathname, record]);

  // Render time based on server timestamps and monotonic elapsed time; the
  // server, not this display, decides completion time and the exact deadline.
  useEffect(() => {
    if (!snapshot?.available || (!intro && !playing && !completion && !popupRequest)) return;
    const pulse = () => {
      const current = stateRef.current;
      if (current?.ends_at != null && serverTime(current) >= current.ends_at) {
        apply({ available: false }); return;
      }
      tick(t => t+1);
    };
    const interval = window.setInterval(pulse, 1000);
    return () => window.clearInterval(interval);
  }, [snapshot?.available, intro, playing, completion, Boolean(popupRequest), apply]);

  const elapsed = snapshot ? formatTime(serverTime(snapshot) - (snapshot.started_at || serverTime(snapshot))) : '00:00';
  return { snapshot, intro, expanded, completion, playing, busy, error, elapsed, popupPending: Boolean(popupRequest),
    command, refresh, setExpanded: changeExpanded, setCompletion: changeCompletion };
}
