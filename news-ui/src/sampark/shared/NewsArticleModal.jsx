import React, { useEffect } from 'react';
import ArticleModal from '../../news-scrapper/components/modals/ArticleModal.jsx';
import { articleKey } from '../../news-scrapper/utils/intelligence.js';
import { useArticleEngagement } from './useArticleEngagement.js';

// The canonical All News reader. Archive search uses this exact component,
// not a separate copy or a legacy modal with similar styles.
export default function NewsArticleModal({ item, surface='shared_briefing', onClose,
  saved=false, onSave, onHide, onReact, savedHydrated=false, reactionsHydrated=false,
  notice='', onRetryReaction, reactionReady=true, detailPending=false, detailUnavailable=false }) {
  const engagement=useArticleEngagement(item || {}, {surface});
  const id=item ? articleKey(item) : '';
  useEffect(()=>{ if(item && id) engagement.onDossierOpen(item); },[id]);
  if(!item)return null;
  const close=()=>{engagement.onDossierClose();onClose();};
  return <ArticleModal
    item={item}
    variant="all-briefings"
    onClose={close}
    isSaved={saved}
    onSave={savedHydrated ? onSave : undefined}
    onHide={onHide ? it=>onHide(it, engagement.onDossierClose) : undefined}
    onVote={reactionsHydrated ? onReact : undefined}
    reactionReady={reactionReady}
    documentNotice={notice}
    detailPending={detailPending}
    detailUnavailable={detailUnavailable}
    onRetryReaction={onRetryReaction}
    onSourceOpen={()=>engagement.onSourceOpen()}
  />;
}
