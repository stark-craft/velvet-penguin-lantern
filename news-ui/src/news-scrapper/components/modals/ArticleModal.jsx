import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import Icon from '../Icon.jsx';
import Bouncer from '../Bouncer.jsx';
import { getInsight } from '../../api.js';
import { scoreOf, sourceList } from '../../utils/intelligence.js';
import { SignalVisual } from '../ArticleCard.jsx';
import CardVisual from '../../../sampark/shared/CardVisual.jsx';
import { newsCategoryLabel, newsSourceCount } from '../../../sampark/shared/newsMetadata.js';
import useModalFocus from './useModalFocus.js';
import { useDossierTiming } from '../../utils/dossierTiming.js';
import ArticleShareDialog from '../../../sampark/shared/ArticleShareDialog.jsx';
import { isSamparkPresentation } from '../../../shared/deployment.js';
import { validShareId } from '../../../sampark/shared/shareLinks.js';

function WorkflowBlock({ item, onSelect, onApprove, onRemove, onHide, onRestore, onVote, onSave, isSaved }) {
  const approved = item.approved_at || item.approved_by;
  const hidden = item.rejected_at || item.rejected_by;
  const state = approved
    ? 'Approved for Briefing'
    : item.selected_by
      ? 'In Review Queue'
      : hidden
        ? 'Hidden Signal'
        : 'Discovered Signal';

  return (
    <div className="dossier-tile dossier-workflow rounded-2xl border border-white/10 bg-white/[0.04] p-4">
      <div className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-500">Workflow</div>
      <div className="mt-2 text-base font-semibold text-white">{state}</div>
      {item.selected_by && <div className="mt-1 text-sm text-slate-400">Selected by {item.selected_by}</div>}
      {item.approved_by && <div className="mt-1 text-sm text-slate-400">Approved by {item.approved_by}</div>}
      <div className="mt-4 flex flex-col gap-2">
        {onSave && (
          <button className="btn-dark-secondary justify-center" onClick={() => onSave(item)} type="button">
            <Icon name={isSaved ? 'check' : 'bookmark'} size={15} />
            {isSaved ? 'Following' : 'Follow'}
          </button>
        )}
        {!item.selected_by && !approved && !hidden && onSelect && (
          <button className="btn-dark-primary justify-center" onClick={() => onSelect(item)} type="button">
            Select for Review
          </button>
        )}
        {item.selected_by && !approved && onApprove && (
          <button className="btn-dark-primary justify-center" onClick={() => onApprove(item)} type="button">
            Approve Briefing
          </button>
        )}
        {approved && onRemove && (
          <button className="btn-dark-secondary justify-center" onClick={() => onRemove(item)} type="button">
            Remove Approval
          </button>
        )}
        {item.selected_by && !approved && onRemove && (
          <button className="btn-dark-secondary justify-center" onClick={() => onRemove(item)} type="button">
            Remove from Review
          </button>
        )}
        {hidden && onRestore && (
          <button className="btn-dark-primary justify-center" onClick={() => onRestore(item)} type="button">
            Restore Signal
          </button>
        )}
        {hidden && (
          <span className="btn-dark-secondary justify-center">
            Keep Hidden
          </span>
        )}
        {!hidden && onHide && (
          <button className="btn-dark-secondary justify-center" onClick={() => onHide(item)} type="button">
            Hide Signal
          </button>
        )}
        {!approved && !hidden && onVote && (
          <div className="dossier-feedback rounded-xl border border-white/10 bg-white/[0.035] p-3">
            <span className="mb-3 block text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">Relevance Feedback</span>
            <Bouncer reactions={item?.reactions} onVote={(value) => onVote(item, value)} />
          </div>
        )}
      </div>
    </div>
  );
}

function ForYouActions({ item, onHide, onVote, onSave, onViewDocument, isSaved, isDocument = false, documentNotice = '', documentActionLabel = 'View Document', documentDownloading = false, reactionReady = true, onRetryReaction }) {
  const reactions = item?.reactions || {};
  const current = reactions.viewer_reaction || 'neutral';
  const likes = Number(reactions.like_count || 0);
  const dislikes = Number(reactions.dislike_count || 0);
  const choose = (reaction) => onVote?.(item, current === reaction ? 'neutral' : reaction);

  return (
    <section className="dossier-section dossier-for-you-actions">
      <div className="dossier-for-you-actions-head">
        <h4>Your actions</h4>
        <span>{isDocument ? 'Document feedback' : 'Personalize your news'}</span>
      </div>
      <div className="dossier-for-you-action-row">
        <button
          aria-pressed={current === 'like'}
          className={`dossier-inline-action is-like${current === 'like' ? ' is-active' : ''}`}
          disabled={!onVote}
          onClick={() => choose('like')}
          type="button"
        >
          <Icon name="thumbsUp" size={16} />
          <span>Like</span>
          <strong>{!reactionReady ? '—' : likes}</strong>
        </button>
        <button
          aria-pressed={current === 'dislike'}
          className={`dossier-inline-action is-dislike${current === 'dislike' ? ' is-active' : ''}`}
          disabled={!onVote}
          onClick={() => choose('dislike')}
          type="button"
        >
          <Icon name="thumbsDown" size={16} />
          <span>Dislike</span>
          <strong>{!reactionReady ? '—' : dislikes}</strong>
        </button>
        {onViewDocument && (
          <button
            className="dossier-inline-action is-follow"
            disabled={documentDownloading}
            aria-busy={documentDownloading}
            onClick={() => onViewDocument(item)}
            type="button"
          >
            <Icon name="file" size={16} />
            <span>{documentDownloading ? 'Downloading…' : documentActionLabel}</span>
          </button>
        )}
        {onSave && (
          <button
            aria-pressed={isSaved}
            className={`dossier-inline-action is-follow${isSaved ? ' is-active' : ''}`}
            onClick={() => onSave(item)}
            type="button"
          >
            <Icon name={isSaved ? 'check' : 'bookmark'} size={16} />
            <span>{isSaved ? 'Following' : 'Follow'}</span>
          </button>
        )}
        {onHide && (
          <button className="dossier-inline-action is-hide" onClick={() => onHide(item)} type="button">
            <Icon name="eye" size={16} />
            <span>Hide</span>
          </button>
        )}
      </div>
      {documentNotice && (
        <div className="sri-document-action-alert" role="alert">
          <span>{documentNotice}</span>
          {onRetryReaction && (
            <button onClick={onRetryReaction} type="button">Retry reactions</button>
          )}
        </div>
      )}
    </section>
  );
}

function RegionCorrection({ item, onCorrectRegion }) {
  const currentRegion = item.region || 'Global';
  const alternateRegion = currentRegion === 'Local' ? 'Global' : 'Local';
  const [editing, setEditing] = useState(false);
  const [target, setTarget] = useState(alternateRegion);
  const [keywords, setKeywords] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [confirmation, setConfirmation] = useState('');

  useEffect(() => {
    setEditing(false);
    setTarget((item.region || 'Global') === 'Local' ? 'Global' : 'Local');
    setKeywords('');
    setReason('');
    setError('');
    setConfirmation('');
  }, [item.title]);

  const submit = async (event) => {
    event.preventDefault();
    const learnedKeywords = keywords.split(/[,;\n]/).map((value) => value.trim()).filter(Boolean);
    if (!learnedKeywords.length) {
      setError('Add at least one keyword for future classification.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const result = await onCorrectRegion(item, { region: target, keywords: learnedKeywords, reason });
      setConfirmation(result?.message || `Region corrected to ${target}.`);
      setEditing(false);
    } catch (err) {
      setError(err.message || 'Could not save region correction.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="dossier-tile dossier-region rounded-2xl border border-white/10 bg-white/[0.04] p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-500">Region</div>
          <div className="mt-2 font-semibold text-white">{currentRegion}</div>
          {item.region_basis && <div className="mt-1 text-xs text-sky-200">{item.region_basis}</div>}
        </div>
        {onCorrectRegion && !editing && (
          <button className="btn-dark-secondary h-9 px-3" onClick={() => setEditing(true)} type="button">
            Correct Tag
          </button>
        )}
      </div>
      {confirmation && <div className="mt-3 rounded-xl border border-sky-300/20 bg-sky-400/[0.08] p-3 text-xs text-sky-100">{confirmation}</div>}
      {editing && (
        <form className="mt-4 space-y-3 border-t border-white/10 pt-4" onSubmit={submit}>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">Change classification to</div>
          <div className="grid grid-cols-2 gap-2">
            {['Local', 'Global'].map((region) => (
              <button
                className={target === region ? 'btn-dark-primary justify-center' : 'btn-dark-secondary justify-center'}
                key={region}
                onClick={() => setTarget(region)}
                type="button"
              >
                {region}
              </button>
            ))}
          </div>
          <label className="block">
            <span className="mb-2 block text-xs font-semibold uppercase tracking-[0.16em] text-slate-400">Learning keywords</span>
            <input
              className="dark-input w-full rounded-xl border px-3 py-2.5 text-sm"
              onChange={(event) => setKeywords(event.target.value)}
              placeholder="India, Bengaluru, domestic launch"
              value={keywords}
            />
          </label>
          <label className="block">
            <span className="mb-2 block text-xs font-semibold uppercase tracking-[0.16em] text-slate-400">Why this tag fits</span>
            <textarea
              className="dark-textarea !min-h-[76px] text-sm"
              onChange={(event) => setReason(event.target.value)}
              placeholder="Optional context for this correction."
              value={reason}
            />
          </label>
          <p className="text-xs leading-5 text-slate-400">Keywords are learned for future scans and can classify similar stories as {target}.</p>
          {error && <div className="text-xs text-red-200">{error}</div>}
          <div className="flex gap-2">
            <button className="btn-dark-secondary flex-1 justify-center" onClick={() => setEditing(false)} type="button">Cancel</button>
            <button className="btn-dark-primary flex-1 justify-center" disabled={busy} type="submit">
              {busy ? 'Saving...' : 'Save Correction'}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

export default function ArticleModal({
  item,
  onClose,
  onSelect,
  onApprove,
  onRemove,
  onHide,
  onRestore,
  onVote,
  onCorrectRegion,
  onSave,
  isSaved = false,
  onSourceOpen,
  onWhyThisStory,
  onViewDocument,
  documentNotice = '',
  documentActionLabel = 'View Document',
  documentDownloading = false,
  reactionReady = true,
  onRetryReaction,
  hideWhyThisMatters = false,
  detailPending = false,
  detailUnavailable = false,
  variant = 'default',
}) {
  const [shareOpen, setShareOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [sourcesExpanded, setSourcesExpanded] = useState(variant === 'document');
  const [reasonsExpanded, setReasonsExpanded] = useState(false);
  const [whyMatters, setWhyMatters] = useState('');
  const [insightLoading, setInsightLoading] = useState(false);
  const dialogRef = useModalFocus(Boolean(item), onClose);
  useDossierTiming(item, Boolean(item));

  useEffect(() => {
    setShareOpen(false);
    setExpanded(false);
    setSourcesExpanded(variant === 'document');
    setReasonsExpanded(false);
  }, [item?.id, item?.url, item?.title, variant]);

  useEffect(() => {
    let cancelled = false;

    if (!item || hideWhyThisMatters) {
      setWhyMatters('');
      setInsightLoading(false);
      return undefined;
    }

    if (item.why_matters || item.why_it_matters) {
      setWhyMatters(item.why_matters || item.why_it_matters);
      setInsightLoading(false);
      return undefined;
    }

    // Search may be enriching a compact result from an older backend.
    // Do not generate insight from a truncated record while that is pending.
    if (detailPending || detailUnavailable) {
      setWhyMatters('');
      setInsightLoading(false);
      return undefined;
    }

    // Internal PDFs are not articles from the briefing. Never ask the
    // news insight service to invent an implication for a PDF.
    if (variant === 'document') {
      setWhyMatters('No extracted impact statement is available for this document.');
      setInsightLoading(false);
      return undefined;
    }

    setWhyMatters('');
    setInsightLoading(true);
    getInsight({
      title: item.title,
      master_summary: item.master_summary || item.summary,
      summary: item.summary,
      category: item.category,
      source_count: item.source_count,
    })
      .then((response) => {
        if (!cancelled) setWhyMatters(response?.why_matters || '');
      })
      .catch(() => {
        if (!cancelled) setWhyMatters('');
      })
      .finally(() => {
        if (!cancelled) setInsightLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [item?.id, item?.title, item?.summary, item?.master_summary, item?.why_matters, item?.why_it_matters, variant, hideWhyThisMatters, detailPending, detailUnavailable]);

  useEffect(() => {
    if (!item) return undefined;

    document.body.classList.add('dossier-open');

    return () => {
      document.body.classList.remove('dossier-open');
    };
  }, [item]);

  if (!item) return null;

  const score = scoreOf(item);
  const sources = sourceList(item);
  const coverageCount = newsSourceCount(item, sources);
  const visibleSources = expanded ? sources : sources.slice(0, 5);
  const summaryLead = item.summary_lead || item.summary || 'No summary available.';
  const summaryPoints = Array.isArray(item.summary_points)
    ? item.summary_points.filter(Boolean)
    : [];
  const isForYou = variant === 'for-you';
  const isDocument = variant === 'document';
  const isAllBriefings = variant === 'all-briefings';
  const isStreamlined = isForYou || isAllBriefings || isDocument;
  const canShare = !isDocument && isSamparkPresentation() && validShareId(item.share_id);
  const hasArticleActions = Boolean(onVote || onSave || onHide || (isDocument && onViewDocument) || documentNotice);

  return createPortal(
    <div className="modal-overlay" onClick={onClose}>
      <div
        aria-labelledby="intelligence-dossier-title"
        aria-modal="true"
        className={`modal dossier${isStreamlined ? ' dossier--for-you' : ''}`}
        onClick={(e) => e.stopPropagation()}
        ref={dialogRef}
        role="dialog"
        tabIndex={-1}
      >
        <div className="head dossier-head">
          <div>
            <h3 id="intelligence-dossier-title">{isDocument ? 'Document Details' : isStreamlined ? 'Article Details' : 'Intelligence Dossier'}</h3>
            {!isStreamlined && (
              <div className="mt-1 text-xs font-semibold uppercase tracking-[0.18em] text-slate-500">
                {score >= 80 ? 'High Signal' : 'Signal'} · {item.source_count || sources.length || 1} sources · {item.date || 'Latest'}
              </div>
            )}
          </div>
          <div className="tax-dossier-header-actions">
            {canShare && <span className="tax-share-tooltip-anchor">
              <button className="tax-share-trigger" type="button" aria-label="Share" aria-haspopup="dialog" onClick={()=>setShareOpen(true)}><Icon name="share" size={19}/></button>
              <span className="tax-share-tooltip" aria-hidden="true">Share</span>
            </span>}
            <button aria-label="Close dossier" className="x" onClick={onClose} type="button"><Icon name="x" size={19}/></button>
          </div>
        </div>

        {canShare && shareOpen && <ArticleShareDialog key={item.share_id} item={item} onClose={()=>setShareOpen(false)}/>}
        <div className="dossier-layout grid min-h-0 flex-1 overflow-hidden lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="dossier-reading overflow-y-auto p-5 sm:p-6">
            {isForYou || isAllBriefings ? <CardVisual item={item} eager className="dossier-hero tax-dossier-visual h-72 rounded-[24px]" /> : <SignalVisual item={item} className="dossier-hero h-72 rounded-[24px]" />}
            <div className="mt-6 flex flex-wrap gap-2">
              <span className="signal-chip">{isForYou || isAllBriefings ? newsCategoryLabel(item) : (item.category || (isDocument ? 'Internal Document' : 'News'))}</span>
              {!isDocument && <span className="signal-chip">{item.region || 'Global'}</span>}
              {!isStreamlined && <span className="signal-chip">Score {score}</span>}
              {!isStreamlined && <span className="signal-chip">{item.source_count || sources.length || 1} sources</span>}
            </div>
            <h2 className="dossier-title mt-5 text-3xl font-semibold leading-tight text-white sm:text-4xl">{item.title}</h2>
            <div className="mt-3 text-sm text-slate-500">
              {[item.date, item.time, item.src].filter(Boolean).join(' · ')}
            </div>

            {!isStreamlined && (item.what_changed || item.attention_hook || item.why_now) && (
              <section className="dossier-section dossier-attention mt-7">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h4 className="text-xs font-semibold uppercase tracking-[0.22em] text-emerald-200">AI Context · What Changed</h4>
                  {item.hook_source && <span className="signal-chip">{item.hook_source === 'samsung_chat' ? 'Samsung Chat' : 'Local fallback'}</span>}
                </div>
                <p className="mt-3 text-lg font-medium leading-8 text-slate-100">{item.what_changed || item.attention_hook}</p>
                {item.why_now && <p className="mt-3 text-sm leading-6 text-slate-400"><strong className="text-slate-200">Why now:</strong> {item.why_now}</p>}
                {item.watch_next && <p className="mt-2 text-sm leading-6 text-slate-400"><strong className="text-slate-200">Watch next:</strong> {item.watch_next}</p>}
              </section>
            )}

            {!isStreamlined && item.recommendation?.reasons?.length > 0 && (
              <section className="dossier-section mt-7">
                <button className="btn-dark-secondary" onClick={() => onWhyThisStory?.(item)} type="button">Why you’re seeing this</button>
                <ul className="mt-4 space-y-2 text-sm text-slate-300">
                  {item.recommendation.reasons.map((reason) => <li key={reason}>• {reason}</li>)}
                </ul>
              </section>
            )}

            <section className="dossier-section mt-8">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h4 className="text-xs font-semibold uppercase tracking-[0.22em] text-sky-200">{isDocument ? 'Document Summary' : 'AI Summary'}</h4>
                {item.summarized_by === 'samsung_chat' && (
                  <span className="signal-chip">Samsung Chat</span>
                )}
              </div>
              <p className="mt-4 text-lg font-medium leading-8 text-slate-100">{summaryLead}</p>
              {summaryPoints.length > 0 && (
                <ul className="mt-5 space-y-3">
                  {summaryPoints.map((point, index) => (
                    <li
                      className="flex gap-3 rounded-2xl border border-white/10 bg-white/[0.035] px-4 py-3 text-sm leading-6 text-slate-300"
                      key={`${point}-${index}`}
                    >
                      <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-sky-300" />
                      <span>{point}</span>
                    </li>
                  ))}
                </ul>
              )}
              {item.article_intent && (
                <div className="mt-5 flex items-center gap-3 border-t border-white/10 pt-4">
                  <span className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-500">Article intent</span>
                  <span className="signal-chip">{item.article_intent}</span>
                </div>
              )}
            </section>

            {!hideWhyThisMatters && (
              <section className="dossier-section mt-8">
                <h4 className="text-xs font-semibold uppercase tracking-[0.22em] text-sky-200">{isStreamlined && !isDocument ? 'Why this matters to Samsung' : 'Why This Matters'}</h4>
                <p className="mt-3 text-base leading-8 text-slate-300">
                  {detailUnavailable && !(item.why_matters || item.why_it_matters)
                    ? 'Additional article context is unavailable. Close and reopen to retry.'
                    : detailPending && !(item.why_matters || item.why_it_matters)
                    ? 'Loading article context…'
                    : insightLoading
                    ? 'Generating strategic implication...'
                    : whyMatters || (isStreamlined
                      ? (isForYou
                        ? 'This article was selected for its relevance to your interests and recent activity.'
                        : 'This article highlights developments that may affect the wider technology landscape.')
                      : `This signal is ranked at ${score}/100 from ${item.source_count || sources.length || 1} source${(item.source_count || sources.length || 1) === 1 ? '' : 's'}, with category and regional context for briefing review.`)}
                </p>
              </section>
            )}

            <section className={`dossier-section dossier-sources mt-8${isStreamlined ? ' is-collapsible' : ''}`}>
              {isStreamlined ? (
                <button
                  aria-expanded={sourcesExpanded}
                  className="dossier-sources-toggle"
                  onClick={() => setSourcesExpanded((value) => !value)}
                  type="button"
                >
                  <strong>{isDocument ? 'Source Coverage' : `Source Coverage (${coverageCount})`}</strong>
                  <Icon name={sourcesExpanded ? 'up' : 'down'} size={18} />
                </button>
              ) : (
                <div className="flex items-center justify-between gap-4">
                  <h4 className="text-xs font-semibold uppercase tracking-[0.22em] text-sky-200">Source Coverage</h4>
                  <span className="text-sm text-slate-500">Clustered from {item.source_count || sources.length || 1} sources</span>
                </div>
              )}
              {(!isStreamlined || sourcesExpanded) && <div className="mt-4 space-y-3 dossier-source-list">
                {(isStreamlined ? sources : visibleSources).length ? (isStreamlined ? sources : visibleSources).map((source, idx) => {
                  const name = source.name || source.source || item.src || `Source ${idx + 1}`;
                  const url = source.url || source.link || item.url;
                  return (
                    <div key={`${name}-${idx}`} className="source-coverage-card rounded-2xl border border-white/10 bg-white/[0.035] p-4">
                      <div className="font-semibold text-slate-100">{name}</div>
                      <div className="mt-1 text-sm text-slate-400">{source.title || item.title}</div>
                      <div className="mt-1 text-xs text-slate-500">{source.published || source.date || item.date}</div>
                      {url && (
                        <a className="mt-3 inline-flex items-center gap-2 text-sm font-semibold text-sky-200 hover:text-white" href={url} onClick={() => onSourceOpen?.(item, source)} target="_blank" rel="noreferrer">
                          Open original article <Icon name="external" size={13} />
                        </a>
                      )}
                    </div>
                  );
                }) : (
                  <div className="source-coverage-card rounded-2xl border border-white/10 bg-white/[0.035] p-4 text-sm text-slate-400">No source metadata available.</div>
                )}
              </div>}
              {!isStreamlined && sources.length > 5 && (
                <button className="mt-4 btn-dark-secondary" onClick={() => setExpanded((v) => !v)} type="button">
                  {expanded ? 'Show first 5 sources' : `View all ${sources.length} sources`}
                </button>
              )}
            </section>

            {isStreamlined && (
              <>
                {hasArticleActions && <ForYouActions item={item} onHide={onHide} onVote={onVote} onSave={onSave} onViewDocument={isDocument ? onViewDocument : undefined} isDocument={isDocument} isSaved={isSaved} documentNotice={documentNotice} documentActionLabel={documentActionLabel} documentDownloading={documentDownloading} reactionReady={reactionReady} onRetryReaction={onRetryReaction} />}
                {isForYou && item.recommendation?.reasons?.length > 0 && (
                  <section className="dossier-section dossier-why-seen">
                    <button
                      aria-expanded={reasonsExpanded}
                      className="dossier-why-seen-toggle"
                      onClick={() => {
                        setReasonsExpanded((value) => {
                          if (!value) onWhyThisStory?.(item);
                          return !value;
                        });
                      }}
                      type="button"
                    >
                      <span>Why you’re seeing this</span>
                      <Icon name={reasonsExpanded ? 'up' : 'down'} size={17} />
                    </button>
                    {reasonsExpanded && (
                      <ul className="dossier-why-seen-list">
                        {item.recommendation.reasons.map((reason, index) => (
                          <li key={`${reason}-${index}`}><span>{index + 1}</span><p>{reason}</p></li>
                        ))}
                      </ul>
                    )}
                  </section>
                )}
              </>
            )}
          </div>

          {!isStreamlined && <aside className="dossier-rail overflow-y-auto border-t border-white/10 bg-[#0b1220]/80 p-5 lg:border-l lg:border-t-0">
            <div className="sticky top-4 space-y-4">
              <div className="dossier-strength rounded-2xl border border-sky-300/15 bg-sky-400/[0.06] p-4">
                <div className="text-xs font-semibold uppercase tracking-[0.2em] text-sky-200">Signal Strength</div>
                <div className="mt-3 text-4xl font-semibold text-white">{score}<span className="text-lg text-slate-500"> / 100</span></div>
                <div className="mt-1 text-sm text-slate-400">{score >= 80 ? 'High Signal' : score >= 58 ? 'Normal Intelligence' : 'Compact Signal'}</div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="signal-stat"><span>Coverage</span><strong>{item.source_count || sources.length || 1}</strong></div>
                <div className="signal-stat"><span>Region</span><strong>{item.region || 'Global'}</strong></div>
              </div>
              <RegionCorrection item={item} onCorrectRegion={onCorrectRegion} />
              <div className="dossier-tile rounded-2xl border border-white/10 bg-white/[0.04] p-4">
                <div className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-500">Category</div>
                <div className="mt-2 font-semibold text-white">{item.category || 'News'}</div>
              </div>
              <div className="dossier-tile rounded-2xl border border-white/10 bg-white/[0.04] p-4">
                <div className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-500">Keywords</div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {(item.keywords || []).length
                    ? item.keywords.slice(0, 8).map((k) => <span className="signal-chip" key={k}>{k}</span>)
                    : <span className="text-sm text-slate-500">No keywords</span>}
                </div>
              </div>
              <WorkflowBlock
                item={item}
                onSelect={onSelect}
                onApprove={onApprove}
                onRemove={onRemove}
                onHide={onHide}
                onRestore={onRestore}
                onVote={onVote}
                onSave={onSave}
                isSaved={isSaved}
              />
            </div>
          </aside>}
        </div>
      </div>
    </div>,
    document.body
  );
}
