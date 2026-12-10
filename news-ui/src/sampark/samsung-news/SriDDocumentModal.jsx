import { fetchWithTimeout } from '../../shared/api/requestTimeout.js';
import { contentUrl } from '../../shared/deployment.js';
import React, { useMemo, useState } from 'react';
import ArticleModal from '../../news-scrapper/components/modals/ArticleModal.jsx';
import { documentSignalOf } from './documentPresentation.js';

/**
 * Reuse the exact All News detail modal for internal published PDFs.
 * The original PDF opens in a separate tab ONLY when View Document is used,
 * so the details view is never coupled to browser PDF plugin lifecycle.
 */
export default function SriDDocumentModal({ item, onClose, feedback }) {
  const [documentError, setDocumentError] = useState('');
  const docId = item?._publishedId || item?.id || '';
  const signal = useMemo(() => documentSignalOf(item), [item]);

  async function viewOriginalDocument() {
    const originalUrl = item?.sourceDocument?.url || item?.source_document?.url ||
      (docId ? '/internal-content/' + encodeURIComponent(docId) + '/document' : '');
    if (!originalUrl || !item?.sourceDocument && !item?.source_document) {
      setDocumentError('No original PDF is attached to this record.');
      return;
    }
    const fullUrl = contentUrl(originalUrl) + (originalUrl.includes('?') ? '&' : '?') + 'inline=1';
    // Reserve a new tab synchronously in response to the click (popup-safe).
    const viewer = window.open('about:blank', '_blank');
    if (!viewer) {
      setDocumentError('The browser blocked the document tab. Allow pop-ups for Sampark.');
      return;
    }
    try {
      viewer.opener = null;
      setDocumentError('');
      // Detect missing originals BEFORE sending the user into a JSON 404 page.
      // A range probe avoids downloading the entire PDF for validation.
      const response = await fetchWithTimeout(fullUrl, {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { Range: 'bytes=0-0' },
      });
      const contentType = response.headers.get('content-type') || '';
      if (!response.ok || !contentType.includes('application/pdf')) {
        const status = response.status;
        await response.body?.cancel?.();
        throw new Error(status === 404
          ? 'The original PDF file is missing on the server. Restore it in the runtime originals folder.'
          : 'The original PDF could not be opened (HTTP ' + status + ').');
      }
      await response.body?.cancel?.();
      if (!viewer.closed) viewer.location.replace(fullUrl);
    } catch (error) {
      if (!viewer.closed) viewer.close();
      setDocumentError(error?.message || 'The original PDF is unavailable.');
    }
  }

  if (!signal) return null;
  const visibleSignal = {
    ...signal,
    ...(feedback?.snapshot ? { reactions: feedback.snapshot } : {}),
  };

  return (
    <>
      <ArticleModal
        item={visibleSignal}
        onClose={onClose}
        variant="document"
        hideWhyThisMatters
        onVote={feedback?.onVote}
        onViewDocument={viewOriginalDocument}
        reactionReady={Boolean(feedback?.ready)}
        documentNotice={documentError || feedback?.error}
        onRetryReaction={feedback?.error ? feedback.onRetry : undefined}
      />
    </>
  );
}
