import { fetchWithTimeout } from '../../shared/api/requestTimeout.js';
import React,{useEffect,useRef,useState} from 'react';
import {normalizeArticle,normalizeList} from '../../news-scrapper/utils/normalize.js';
import {articleKey} from '../../news-scrapper/utils/intelligence.js';
import {getViewerSaved,saveArticleForLater,removeSavedArticle,hideArticleForViewer} from '../../news-scrapper/api.js';
import {withReactionSnapshot} from '../../news-scrapper/utils/reactionSync.js';
import NewsArticleModal from './NewsArticleModal.jsx';
import useDossierReactions from './useDossierReactions.js';
import {validShareId} from './shareLinks.js';

export default function SharedArticleReader({shareId,workspace,onClose,onWorkspace}) {
  const [item,setItem]=useState(null),[error,setError]=useState(''),[retry,setRetry]=useState(0);
  const [saved,setSaved]=useState(false),[savedReady,setSavedReady]=useState(false);
  const [notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
  const lock=useRef(false),nav=useRef(onWorkspace);nav.current=onWorkspace;
  const feedback=useDossierReactions(item);
  useEffect(()=>{
    if(!validShareId(shareId)){setError('Invalid article link.');return;}
    const ctrl=new AbortController();let disposed=false;
    setError('');
    fetchWithTimeout('/archive/shared/'+shareId+'?workspace='+workspace,{cache:'no-store',credentials:'same-origin',signal:ctrl.signal})
      .then(async res=>{
        if(!res.ok)throw new Error(res.status===404?'This article has expired or is unavailable in your news view.':'Shared article unavailable. Please retry.');
        return res.json();
      }).then(data=>{
        if(disposed)return;
        if(data.workspace!==workspace && ['all-news','samsung-news'].includes(data.workspace)){nav.current(data.workspace);return;}
        if(!data.article)throw new Error('Article unavailable.');
        setItem(normalizeArticle(data.article));
      }).catch(e=>{if(!disposed&&e.name!=='AbortError')setError(e.message);});
    return ()=>{disposed=true;ctrl.abort();};
  },[shareId,workspace,retry]);
  const key=articleKey(item);
  useEffect(()=>{
    if(!key||workspace==='samsung-news')return;
    let disposed=false;setSavedReady(false);
    getViewerSaved().then(data=>{
      if(!disposed){setSaved(normalizeList(data?.items||[]).some(a=>articleKey(a)===key));setSavedReady(true);}
    }).catch(()=>{if(!disposed)setNotice('Follow status unavailable.');});
    return ()=>{disposed=true;};
  },[key,workspace]);
  const toggleSave=async()=>{
    if(!item||!savedReady||lock.current)return;
    lock.current=true;setBusy(true);
    try{await (saved?removeSavedArticle(item):saveArticleForLater(item));setSaved(!saved);setNotice('');}
    catch{setNotice('Could not update Follow status.');}
    finally{lock.current=false;setBusy(false);}
  };
  const hide=async(_item,closeEngagement)=>{
    if(lock.current)return;lock.current=true;setBusy(true);
    try{await hideArticleForViewer(item);closeEngagement();onClose();}
    catch{setNotice('Could not hide this article.');}
    finally{lock.current=false;setBusy(false);}
  };
  if(!item)return <div className="sampark-for-you-feedback" role={error?'alert':'status'}>
    <span>{error||'Opening shared article…'}</span>
    {error&&<button type="button" onClick={()=>setRetry(n=>n+1)}>Retry</button>}
    <button type="button" onClick={onClose}>Close</button>
  </div>;
  return <NewsArticleModal item={withReactionSnapshot(item,feedback.snapshot)} onClose={onClose}
    surface={workspace==='samsung-news'?'samsung_news':'shared_briefing'}
    saved={saved} savedHydrated={workspace==='all-news'&&savedReady&&!busy} onSave={toggleSave} onHide={workspace==='all-news'&&!busy?hide:undefined}
    onReact={feedback.onVote} reactionsHydrated={feedback.ready&&!feedback.busy} reactionReady={feedback.ready}
    onRetryReaction={feedback.onRetry} notice={notice||feedback.error}/>;
}
