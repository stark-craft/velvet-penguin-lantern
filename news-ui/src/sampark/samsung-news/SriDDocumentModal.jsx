import { fetchWithTimeout } from '../../shared/api/requestTimeout.js';
import { contentUrl } from '../../shared/deployment.js';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import ArticleModal from '../../news-scrapper/components/modals/ArticleModal.jsx';
import { documentSignalOf } from './documentPresentation.js';

/**
 * Reuse the exact All News detail modal for internal published PDFs.
 * Download the unchanged original through the authenticated gateway so the
 * employee can open it in their desktop reader instead of a browser plugin.
 */
export default function SriDDocumentModal({ item, onClose, feedback }) {
  const [documentError, setDocumentError] = useState('');
  const [downloading, setDownloading] = useState(false);
  const pending = useRef(null);
  const docId = item?._publishedId || item?.id || '';
  const signal = useMemo(() => documentSignalOf(item), [item]);
  const sourceDocument = item?.sourceDocument || item?.source_document;
  const isPdf = /\.pdf$/i.test(sourceDocument?.name || '') || sourceDocument?.type === 'application/pdf';

  useEffect(() => {
    setDocumentError('');
    setDownloading(false);
    return () => {
      pending.current?.abort();
      pending.current = null;
    };
  }, [docId]);

  async function downloadOriginalDocument() {
    if (pending.current) return;
    const originalUrl = item?.sourceDocument?.url || item?.source_document?.url ||
      (docId ? '/internal-content/' + encodeURIComponent(docId) + '/document' : '');
    if (!originalUrl || !item?.sourceDocument && !item?.source_document) {
      setDocumentError('No original PDF is attached to this record.');
      return;
    }
    const fullUrl = contentUrl(originalUrl);
    const controller = new AbortController();
    pending.current = controller;
    setDownloading(true);
    setDocumentError('');
    try {
      // Keep the established gateway prefix and expected-principal header.
      // Fetch the complete original: no Range probe, inline tab, or PDF parser.
      const response = await fetchWithTimeout(fullUrl, {
        credentials: 'same-origin',
        cache: 'no-store',
        signal: controller.signal,
      });
      if (!response.ok) {
        const status = response.status;
        await response.body?.cancel?.();
        throw new Error(status === 404
          ? 'The original PDF file is missing on the server. Restore it in the runtime originals folder.'
          : 'The original document could not be downloaded (HTTP ' + status + ').');
      }
      const blob = await response.blob();
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = (sourceDocument?.name || (isPdf ? 'document.pdf' : 'document'))
        .replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_');
      document.body.appendChild(link);
      try { link.click(); }
      finally {
        link.remove();
        // Give the browser time to consume the download before releasing it.
        window.setTimeout(() => URL.revokeObjectURL(url), 60000);
      }
    } catch (error) {
      if (!controller.signal.aborted) setDocumentError(error?.message || 'The original document could not be downloaded.');
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setDownloading(false);
      }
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
        onViewDocument={downloadOriginalDocument}
        documentActionLabel={isPdf ? 'Download PDF' : 'Download Document'}
        documentDownloading={downloading}
        reactionReady={Boolean(feedback?.ready)}
        documentNotice={documentError || feedback?.error}
        onRetryReaction={feedback?.error ? feedback.onRetry : undefined}
      />
    </>
  );
}
