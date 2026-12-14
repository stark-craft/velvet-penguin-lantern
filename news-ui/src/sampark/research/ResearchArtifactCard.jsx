import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import Icon from '../../news-scrapper/components/Icon.jsx';
import { isCompareSupported, isWatchSupported } from './researchCapabilities.js';
import { ResearchArtwork } from '../shared/CardVisual.jsx';
import { researchArtifactTitle } from '../shared/researchHelper.js';
export { researchArtifactTitle } from '../shared/researchHelper.js';

export function ResearchArtifactIdentity({ kind = 'paper', source, starter = false }) {
  return <ResearchArtwork kind={kind} source={source} starter={starter}/>;
}

const METRICS = {
  repository: [['stars', 'stars', 'star'], ['forks', 'forks', 'fork']],
  paper: [['citations', 'citations', 'file']],
  model: [['downloads', 'downloads', 'download'], ['likes', 'likes', 'thumbsUp']],
  dataset: [['downloads', 'downloads', 'download'], ['likes', 'likes', 'thumbsUp']],
  patent: [['family_count', 'family members', 'layers']],
  technology: [['evidence_count', 'evidence', 'layers']],
  social: [['engagement', 'engagement', 'trend']],
};
const compactCount = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });
const exactCount = new Intl.NumberFormat('en');

function MetricIcon({ name }) {
  if (name !== 'fork') return <Icon name={name} size={14}/>;
  return <svg aria-hidden="true" focusable="false" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><circle cx="6" cy="5" r="2"/><circle cx="18" cy="5" r="2"/><circle cx="12" cy="19" r="2"/><path d="M6 7v3a6 6 0 0 0 6 6v1M18 7v3a6 6 0 0 1-6 6"/></svg>;
}

function ArtifactMetrics({ kind, metrics }) {
  const entries = (METRICS[kind] || []).flatMap(([key, label, icon]) => {
    const raw = metrics?.[key];
    const count = typeof raw === 'number' || (typeof raw === 'string' && raw.trim()) ? Number(raw) : NaN;
    return Number.isFinite(count) && count >= 0 ? [{ key, label, icon, count }] : [];
  });
  return <div className="sampark-research-card-metrics" aria-label="Provider metrics">
    {entries.length ? entries.map(({ key, label, icon, count }) => (
      <span className="sampark-research-card-metric" key={key} title={exactCount.format(count) + ' ' + label}>
        <MetricIcon name={icon}/><span aria-label={exactCount.format(count) + ' ' + label}>{compactCount.format(count)} <span className="sampark-research-metric-label">{label}</span></span>
      </span>
    )) : <span className="sampark-research-card-metric-empty">Metrics unavailable</span>}
  </div>;
}

function externalSource(url) {
  try {
    const parsed = new URL(String(url || '').trim());
    return /^https?:$/.test(parsed.protocol) && Boolean(parsed.hostname);
  } catch { return false; }
}

function internalSource(url) {
  const value = String(url || '').trim();
  return value.startsWith('/') && !value.startsWith('//') &&
    (value.includes('/venturelens') || value.includes('/radar') || value.includes('/research'));
}

function ResearchCardActions({ artifact, displayTitle, onOpen, onWatch, onCompare, watched, compared, watchPending, onSourceOpen, active = true }) {
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState(null);
  const triggerRef = useRef(null);
  const menuRef = useRef(null);
  const menuId = useId();
  const navigate = useNavigate();
  const kind = artifact.kind || 'paper';
  const showWatch = isWatchSupported(kind) && Boolean(onWatch);
  const showCompare = isCompareSupported(kind) && Boolean(onCompare);
  const showExternal = externalSource(artifact.url);
  const showInternal = internalSource(artifact.url);

  useEffect(() => { if (!active) setOpen(false); }, [active]);

  function close(restoreFocus = false) {
    setOpen(false);
    if (restoreFocus) triggerRef.current?.focus({ preventScroll: true });
  }

  useLayoutEffect(() => {
    if (!open || !triggerRef.current || !menuRef.current) return;
    const trigger = triggerRef.current.getBoundingClientRect();
    const menu = menuRef.current;
    const width = Math.min(menu.offsetWidth, window.innerWidth - 16);
    const height = menu.offsetHeight;
    const below = window.innerHeight - trigger.bottom - 8;
    const above = trigger.top - 8;
    const flip = below < height + 6 && above > below;
    const maxHeight = Math.max(40, (flip ? above : below) - 6);
    const top = flip ? Math.max(8, trigger.top - Math.min(height, maxHeight) - 6) : trigger.bottom + 6;
    setPosition({ left: Math.max(8, Math.min(trigger.right - width, window.innerWidth - width - 8)), top, maxHeight });
  }, [open]);

  // Focus only after the positioning pass removes visibility:hidden.
  useLayoutEffect(() => {
    if (open && position) menuRef.current?.querySelector('[role="menuitem"]:not([disabled])')?.focus({ preventScroll: true });
  }, [open, position]);

  useEffect(() => {
    if (!open) return undefined;
    const outside = event => {
      if (!triggerRef.current?.contains(event.target) && !menuRef.current?.contains(event.target)) setOpen(false);
    };
    const onScroll = event => {
      if (!menuRef.current?.contains(event.target)) setOpen(false);
    };
    const onResize = () => setOpen(false);
    const onEscape = event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        close(true);
      }
    };
    document.addEventListener('pointerdown', outside, true);
    document.addEventListener('focusin', outside);
    document.addEventListener('keydown', onEscape, true);
    window.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', onResize);
    return () => {
      document.removeEventListener('pointerdown', outside, true);
      document.removeEventListener('focusin', outside);
      document.removeEventListener('keydown', onEscape, true);
      window.removeEventListener('scroll', onScroll, true);
      window.removeEventListener('resize', onResize);
    };
  }, [open]);

  function handleMenuKeys(event) {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
    const items = Array.from(menuRef.current?.querySelectorAll('[role="menuitem"]:not([disabled])') || []);
    if (!items.length) return;
    event.preventDefault();
    const index = items.indexOf(document.activeElement);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 :
      event.key === 'ArrowDown' ? (index + 1) % items.length : (index <= 0 ? items.length - 1 : index - 1);
    items[next].focus();
  }

  function act(callback, restoreFocus = true) {
    close(restoreFocus);
    callback?.(artifact);
  }

  return <>
    <button ref={triggerRef} type="button" className="sampark-research-card-more" aria-label={'Actions for ' + displayTitle}
      aria-haspopup="menu" aria-expanded={open} aria-controls={open ? menuId : undefined}
      onClick={event => { event.stopPropagation(); setPosition(null); setOpen(value => !value); }}
      onKeyDown={event => { if (!open && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) { event.preventDefault(); setPosition(null); setOpen(true); } }}>
      <Icon name="dots" size={19}/>
    </button>
    {active && open && createPortal(
      <div ref={menuRef} id={menuId} role="menu" aria-label={'Actions for ' + displayTitle}
        className="sampark-research-card-menu" style={position || { top: 0, left: 0, visibility: 'hidden' }}
        onClick={event => event.stopPropagation()} onKeyDown={handleMenuKeys}>
        {onOpen && <button type="button" role="menuitem" onClick={() => act(onOpen, false)}><Icon name="file" size={16}/> <span>Open dossier</span></button>}
        {showWatch && <button type="button" role="menuitem" disabled={Boolean(watchPending)} onClick={() => act(onWatch)}><Icon name={watched ? 'check' : 'bookmark'} size={16}/> <span>{watched ? 'Remove from watchlist' : 'Watch / Follow'}</span></button>}
        {showCompare && <button type="button" role="menuitem" onClick={() => act(onCompare)}><Icon name={compared ? 'check' : 'sort'} size={16}/> <span>{compared ? 'Remove from comparison' : 'Compare'}</span></button>}
        {(showExternal || showInternal) && <div className="sampark-research-card-menu-divider" role="separator"/>}
        {showExternal && <a href={artifact.url} target="_blank" rel="noreferrer noopener" role="menuitem" onClick={event => { close(true); onSourceOpen?.(event, artifact); }} onAuxClick={event => { if (event.button === 1 && onSourceOpen) { close(true); onSourceOpen(event, artifact); } }}><Icon name="external" size={16}/> <span>View source</span></a>}
        {showInternal && <button type="button" role="menuitem" onClick={() => {
          close(false);
          try { navigate('/research/radar' + new URL(artifact.url, window.location.origin).search); }
          catch { navigate('/research/radar'); }
        }}><Icon name="external" size={16}/> <span>View in Research</span></button>}
      </div>, document.body)}
  </>;
}

export default function ResearchArtifactCard({ artifact, onOpen, onWatch, onCompare, watched, compared, watchPending, onSourceOpen, active = true, className = '', contextLabel = '' }) {
  const kind = artifact.kind || 'paper';
  const displayTitle = researchArtifactTitle(artifact);
  const handleOpen = () => onOpen?.(artifact);
  return (
    <article className={`sampark-research-artifact is-${kind} is-compact-evidence ${className}`}
      onClick={event => {
        // The full card opens the existing dossier. Interactive footer controls
        // and portaled menu actions never trigger an accidental dossier.
        if (!event.target.closest?.('button, a, [role="menu"]')) handleOpen();
      }}>
      <button type="button" className="sampark-research-artifact-visual tax-universal-research-cover"
        onClick={handleOpen} aria-label={'Open ' + displayTitle}>
        <ResearchArtifactIdentity kind={kind} source={artifact.source} starter={artifact.starter_snapshot}/>
      </button>
      <div className="sampark-research-artifact-body">
        {contextLabel && <span className="tax-fy-research-context">{contextLabel}</span>}
        <button type="button" className="sampark-research-artifact-title" onClick={handleOpen}>
          <h4>{displayTitle}</h4>
        </button>
        {artifact.summary && <p className="sampark-research-artifact-summary">{artifact.summary}</p>}
        <div className="sampark-research-card-footer">
          <ArtifactMetrics kind={kind} metrics={artifact.metrics}/>
          <ResearchCardActions artifact={artifact} displayTitle={displayTitle} onOpen={onOpen} onWatch={onWatch}
            onCompare={onCompare} watched={watched} compared={compared} watchPending={watchPending} onSourceOpen={onSourceOpen} active={active}/>
        </div>
      </div>
    </article>
  );
}
