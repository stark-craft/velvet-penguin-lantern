import React from 'react';
import Icon from '../../news-scrapper/components/Icon.jsx';

export default function DossierReactionActions({ item, feedback }) {
  if (!feedback) return null;
  const { snapshot, ready, onVote, error, onRetry } = feedback;
  const current = snapshot?.viewer_reaction || 'neutral';
  return <section className="dossier-section dossier-for-you-actions">
    <div className="dossier-for-you-actions-head"><h4>Your actions</h4><span>Article feedback</span></div>
    <div className="dossier-for-you-action-row">
      {['like', 'dislike'].map(reaction => <button key={reaction}
        aria-pressed={current === reaction}
        className={`dossier-inline-action is-${reaction}${current === reaction ? ' is-active' : ''}`}
        disabled={!onVote} onClick={() => onVote?.(item, current === reaction ? 'neutral' : reaction)} type="button">
        <Icon name={reaction === 'like' ? 'thumbsUp' : 'thumbsDown'} size={16} />
        <span>{reaction === 'like' ? 'Like' : 'Dislike'}</span>
        <strong>{ready ? snapshot[reaction + '_count'] : '—'}</strong>
      </button>)}
    </div>
    {error && <div className="sri-document-action-alert" role="alert"><span>{error}</span><button onClick={onRetry} type="button">Retry reactions</button></div>}
  </section>;
}
