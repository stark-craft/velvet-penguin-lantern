import React, { useEffect, useState } from 'react';
import Icon from '../Icon.jsx';
import useModalFocus from './useModalFocus.js';

export default function NameModal({
  open,
  onClose,
  onConfirm,
  article,
  viewerName,
  title = 'Select for Review',
  description = 'Enter your name to continue.',
  confirmLabel = 'Confirm Selection',
}) {
  // Sampark passes the current server profile (including an explicit empty
  // name). Only older callers use the legacy browser-local identity cache.
  const knownName = String(viewerName === undefined
    ? (localStorage.getItem('news-viewer-name') || localStorage.getItem('initiator-name') || '')
    : (viewerName || '')).trim();
  const hasKnownName = knownName.length >= 2;
  const [name, setName] = useState(hasKnownName ? knownName : '');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const dialogRef = useModalFocus(open, onClose);

  useEffect(() => {
    if (open) {
      setName(hasKnownName ? knownName : '');
      setErr('');
      setBusy(false);
    }
  }, [open, knownName, hasKnownName]);

  if (!open) return null;

  const submit = async () => {
    if (busy) return;
    const v = (hasKnownName ? knownName : name).trim();
    if (v.length < 2) {
      setErr('Enter a name containing at least two characters.');
      return;
    }
    if (viewerName === undefined) localStorage.setItem('initiator-name', v);
    setBusy(true);
    setErr('');
    try {
      await onConfirm(article, v);
      onClose();
    } catch (error) {
      setErr(error?.message || 'This action could not be completed. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={busy ? undefined : onClose}>
      <div aria-labelledby="selection-dialog-title" aria-modal="true" className="modal sm compact-dialog selection-dialog" onClick={(e) => e.stopPropagation()} ref={dialogRef} role="dialog" tabIndex={-1}>
        <div className="head">
          <Icon name="check" />
          <h3 id="selection-dialog-title">{title}</h3>
          <button aria-label="Close selection dialog" className="x" disabled={busy} onClick={onClose} type="button"><Icon name="x" /></button>
        </div>
        <div className="body">
          <div className="text-sm text-slate-400">
            {hasKnownName ? `This action will be attributed to ${knownName}.` : description}
          </div>
          {article?.title && (
            <div className="mt-4 rounded-2xl border border-white/10 bg-white/[0.04] p-4">
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-500">{article.src || 'Review Queue'}</div>
              <div className="mt-2 text-sm font-semibold leading-snug text-slate-100">{article.title}</div>
            </div>
          )}
          {hasKnownName ? (
            <div className="selection-identity mt-5">
              <span>{knownName.slice(0, 2).toUpperCase()}</span>
              <div>
                <small>Submitting as</small>
                <strong>{knownName}</strong>
              </div>
              <Icon name="shield" size={16} />
            </div>
          ) : (
            <div className="mt-5">
              <div className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-slate-500">Name</div>
              <input
                className="dark-input"
                aria-describedby={err ? 'selection-dialog-error' : undefined}
                aria-invalid={Boolean(err)}
                disabled={busy}
                value={name}
                onChange={(e) => { setName(e.target.value); setErr(''); }}
                onKeyDown={(e) => { if (e.key === 'Enter') submit(); }}
                placeholder="Set up your viewer profile"
                autoFocus
              />
            </div>
          )}
          {err && <div className="mt-2 text-sm text-red-300" id="selection-dialog-error" role="alert">{err}</div>}
        </div>
        <div className="foot">
          <button className="btn-dark-secondary" disabled={busy} onClick={onClose} type="button">Cancel</button>
          <button aria-busy={busy} className="btn-dark-primary" disabled={busy} onClick={submit} type="button">
            <Icon name="check" /> {busy ? 'Submitting…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
