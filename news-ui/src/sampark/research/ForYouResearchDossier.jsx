import React, { useEffect, useRef, useState } from 'react';
import { apiRequest } from '../../shared/api/client.js';
import { trackEvent } from '../../news-scrapper/api.js';
import ResearchArtifactDetail from './ResearchArtifactDetail.jsx';
import ResearchHuggingFaceNotice, { isHuggingFaceResearchUrl } from './ResearchHuggingFaceNotice.jsx';
import { isWatchSupported, isCompareSupported } from './researchCapabilities.js';
import './research.css';

const KINDS = new Set(['repository','paper','model','dataset','patent']);
const COMPARE_KEY = 'sampark-research-compare-v1';
const keyOf = x => x.key || String(x.kind) + ':' + String(x.id);
function readComparison() {
  try { const values = JSON.parse(sessionStorage.getItem(COMPARE_KEY) || '[]'); return Array.isArray(values) ? values.filter(x => x?.kind && x?.id).slice(0,4) : []; } catch { return []; }
}
function researchPath(kind, id) {
  const encoded = kind === 'paper' ? encodeURIComponent(id) : String(id).split('/').map(encodeURIComponent).join('/');
  return '/venture-lens/dossier/' + kind + '/' + encoded;
}
export default function ForYouResearchDossier({ item, onClose }) {
  const kind = item.content_type;
  const id = String(item.artifact_id);
  const artifact = { kind, id, article_id:item.article_id, title:item.title, category:item.category, source:item.src || item.source, summary:item.summary, url:item.url || item.link, metrics:item.research_metrics || {}, momentum:item.research_momentum, published_at:item.date };
  const [detail,setDetail] = useState(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState('');
  const [retry,setRetry] = useState(0);
  const [hf,setHf] = useState('');
  const [watchlist,setWatchlist] = useState(null);
  const [watchPending,setWatchPending] = useState(false);
  const [compare,setCompare] = useState(readComparison);
  const [notice,setNotice] = useState('');
  const recorded = useRef(false);
  const alive = useRef(true);
  const watchLock = useRef(false);
  useEffect(() => { alive.current=true; return () => { alive.current=false; }; }, []);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(''), 4500);
    return () => clearTimeout(timer);
  },[notice]);
  useEffect(() => {
    if (!KINDS.has(kind) || !id) { setLoading(false); setError('Unknown research artifact.'); return; }
    const controller = new AbortController();
    let current = true;
    setLoading(true); setError(''); setDetail(null);
    apiRequest(researchPath(kind,id),{signal:controller.signal}).then(data => {
      if (!current) return;
      setDetail(data);
      if (!recorded.current) {
        recorded.current = true;
        trackEvent(undefined,'research_open',{surface:'for_you',kind,id,title:item.title}).catch(()=>{});
        apiRequest('/viewer/research-interest',{method:'POST',body:JSON.stringify({kind,id,event_id:globalThis.crypto?.randomUUID?.() || String(Date.now())+'-'+Math.random()})}).catch(()=>{});
      }
    }).catch(e => { if(current && e?.name !== 'AbortError') setError(e?.message || 'This dossier could not be loaded.'); }).finally(()=>{if(current) setLoading(false);});
    return () => { current=false; controller.abort(); };
  },[kind,id,retry]);
  useEffect(()=>{
    if(!isWatchSupported(kind)) return;
    let current=true;
    apiRequest('/venture-lens/intelligence').then(result=>{if(current) setWatchlist(result?.watchlist || []);}).catch(()=>{if(current) setNotice('Watchlist could not be loaded.');});
    return ()=>{current=false;};
  },[kind]);
  const watched = Boolean(watchlist?.some(x=>keyOf(x)===kind+':'+id));
  const compared = compare.some(x=>keyOf(x)===kind+':'+id);
  async function toggleWatch() {
    if(watchLock.current || !watchlist) return;
    watchLock.current=true; setWatchPending(true);
    try {
      const result=await apiRequest('/venture-lens/watchlist/toggle',{method:'POST',body:JSON.stringify({kind,id,label:item.title})});
      const next=result?.items || [];
      const isWatched=next.some(x=>keyOf(x)===kind+':'+id);
      if(watched!==isWatched) trackEvent(undefined,isWatched?'research_watch':'research_unwatch',{surface:'for_you',kind,id,title:item.title}).catch(()=>{});
      window.dispatchEvent(new CustomEvent('techaxis:research-watchlist',{detail:next}));
      if(alive.current) setWatchlist(next);
    } catch(e){if(alive.current)setNotice(e?.message || 'Watchlist update failed.');}
    finally{watchLock.current=false;if(alive.current)setWatchPending(false);}
  }
  function toggleCompare() {
    const current=readComparison(), key=kind+':'+id;
    let next;
    if(current.some(x=>keyOf(x)===key)) next=current.filter(x=>keyOf(x)!==key);
    else {
      if(current.length && current[0].kind!==kind){setNotice('Compare items of the same type. Clear the existing selection in Research first.');return;}
      if(current.length>=4){setNotice('A comparison can contain at most four items.');return;}
      next=[...current,{kind,id,label:item.title}];
    }
    try{sessionStorage.setItem(COMPARE_KEY,JSON.stringify(next));setCompare(next);window.dispatchEvent(new CustomEvent('techaxis:research-comparison',{detail:next}));}
    catch{setNotice('Comparison selection could not be saved.');}
  }
  function handleSource(event) {
    if(event.type==='auxclick' && event.button!==1)return;
    const target=event.target;
    if(!(target instanceof Element)||target.closest('.research-hf-notice'))return;
    const link=target.closest('a[href]');
    if(!link)return;
    if(isHuggingFaceResearchUrl(link.href)){
      event.preventDefault();event.stopPropagation();setHf(link.href);
    } else if(/^https?:\/\//i.test(link.getAttribute('href')||'')){
      trackEvent(undefined,'research_source_open',{surface:'for_you',kind,id}).catch(()=>{});
    }
  }
  return <div className="sampark-research-workspace tax-for-you-research-host" onClickCapture={handleSource} onAuxClickCapture={handleSource}>
    <ResearchArtifactDetail artifact={artifact} detail={detail} loading={loading} error={error} onClose={onClose} onRetry={()=>setRetry(v=>v+1)} accessNoticeOpen={Boolean(hf)}
      watched={watched} watchPending={watchPending || !watchlist} onWatch={isWatchSupported(kind)?toggleWatch:undefined}
      compared={compared} onCompare={isCompareSupported(kind)?toggleCompare:undefined}/>
    {hf && <ResearchHuggingFaceNotice key={hf} url={hf} onClose={()=>setHf('')}/>}
    {notice && <div className="tax-for-you-research-feedback" role="status">{notice}</div>}
  </div>;
}
