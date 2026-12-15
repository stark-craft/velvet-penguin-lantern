import React from 'react';
import { createPortal } from 'react-dom';
import Icon from '../news-scrapper/components/Icon.jsx';
import useModalFocus from '../news-scrapper/components/modals/useModalFocus.js';
import SamsungChannelContent from './samsung-news/SamsungChannelContent.jsx';
import { LeadershipMessageCard } from './samsung-news/LeadershipMessageHero.jsx';
import { publishedRecordToSignal } from './samsung-news/samsungNewsModel.js';
import './all-news/all-news.css';
import './samsung-news/samsung-news.css';

// Use the same record mapping and components as the published Samsung News
// page. This is an editorial preview, not an API publication.
export function internalPreviewKind(record) {
  const kind = String(record?.contentType || record?.content_type || 'story').trim().toLowerCase();
  if (kind === 'leadership') return 'leadership';
  if (kind === 'announcement') return 'announcement';
  if (kind === 'document_import' || kind === 'document') return 'document';
  return 'story';
}
function previewDate(record) {
  const raw = record?.publishedAt || record?.published_at || record?.date || '';
  if (raw) return String(raw).slice(0,10);
  const now = new Date();
  return [now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-');
}
export function toSamsungPublishingPreviewItem(record) {
  if (!record) return null;
  const kind = internalPreviewKind(record);
  const type = kind === 'document' ? 'document_import' : kind;
  const item = publishedRecordToSignal({...record, contentType:type, content_type:type});
  // Preserve the cover filename (the portrait framing marker), author,
  // placement and normalized media URLs. Do not simulate a publication date
  // or activate a NEW badge for an unpublished record.
  return {
    ...item,
    title: String(record.title || 'Untitled submission'),
    image_url: item.image_url || record.image_url || record.top_image || '',
    top_image: item.top_image || record.image_url || record.top_image || '',
    date: previewDate(record),
    published_at: record.publishedAt || record.published_at || '',
  };
}
export default function SamsungNewsPublishingPreview({ record, onOpen }) {
  const item = toSamsungPublishingPreviewItem(record);
  if (!item) return null;
  const kind = internalPreviewKind(record);
  const hero = kind === 'leadership' && item.displaySection === 'hero';
  const channel = {
    id:'internal', label:'SRI-D', count:1, items:[item],
    hero:[], stream:[], groups:[{date:item.date, signals:[item]}],
  };
  const open = () => onOpen?.(record);
  return <div className={'srq-samsung-embed is-'+kind+(hero?' is-hero':'')}>
    <div className="samsung-news-page">
      {hero ? <div className="samsung-channel-content is-internal">
        <div className="tsan-featured-rail samsung-news-featured-rail">
          <LeadershipMessageCard item={item} onOpen={open} />
        </div>
      </div> : <SamsungChannelContent channel={channel} onOpen={open} />}
    </div>
  </div>;
}

// A wide editorial preview of the real renderer. The full-text pane is
// editorial context, not an alternative publishing or approval route.
export function SamsungNewsPublishingPreviewDialog({ record, onClose }) {
  const [showContent,setShowContent] = React.useState(false);
  const dialogRef = useModalFocus(Boolean(record),onClose);
  React.useEffect(()=>setShowContent(false),[record?.id]);
  if (!record) return null;
  const kind = internalPreviewKind(record);
  const text = String(record.body || record.summary || record.description || '').trim();
  const sourceDoc = record.source_document || record.sourceDocument || null;
  return createPortal(
    <div className="srq-publish-overlay" onMouseDown={event=>{if(event.target===event.currentTarget) onClose?.();}}>
      <section aria-label={'Samsung News publishing preview: '+(record.title||'Untitled')} aria-modal="true"
        className="srq-publish-dialog" ref={dialogRef} role="dialog" tabIndex={-1}>
        <header className="srq-publish-dialog-head">
          <div><span className="srq-publish-path">SAMSUNG NEWS / SRI-D / {kind.toUpperCase()}</span>
            <h2>Publishing preview</h2>
            <p>The same card or hero component used by Samsung News. No content has been published.</p>
          </div>
          <div className="srq-publish-head-actions">
            <span className="srq-preview-draft">DRAFT — NOT PUBLISHED</span>
            <button aria-label="Close publishing preview" className="srq-publish-close" onClick={onClose} type="button"><Icon name="x" size={18}/></button>
          </div>
        </header>
        <div className="srq-publish-dialog-body">
          <SamsungNewsPublishingPreview record={record} onOpen={()=>setShowContent(value=>!value)}/>
          <div className="srq-publish-dialog-actions">
            <button className="srq-btn srq-btn-light" onClick={()=>setShowContent(value=>!value)} type="button">
              <Icon name="file" size={14}/> {showContent?'Hide editorial full text':'Show editorial full text'}
            </button>
            <span>The live publication date and placement are determined after approval.</span>
          </div>
          {showContent && <section className="srq-publish-source-content" aria-label="Complete submitted content">
            <h3>Submitted content for editorial review</h3>
            {text ? text.split(/\n\s*\n/).filter(Boolean).map((paragraph,index)=><p key={index}>{paragraph}</p>) : <p>No body text was supplied.</p>}
            {sourceDoc?.name && <p className="srq-publish-file"><Icon name="file" size={14}/> Attached document: {sourceDoc.name}</p>}
          </section>}
        </div>
      </section>
    </div>,document.body
  );
}
