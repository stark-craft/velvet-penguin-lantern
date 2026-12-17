import { fetchWithTimeout } from '../../shared/api/requestTimeout.js';
import React,{useEffect,useRef,useState} from 'react';
import Icon from '../../news-scrapper/components/Icon.jsx';
import {articleShareUrl,copyArticleLink,knoxCommand,MAX_RECIPIENTS,validKnoxId} from './shareLinks.js';
import './articleShare.css';
import { emitHuntSignal } from '../discovery-hunt/discoveryHuntApi.js';

export default function ArticleShareDialog({item,onClose}) {
  const dialog=useRef(null), input=useRef(null), search=useRef(null);
  const [query,setQuery]=useState(''),[selected,setSelected]=useState([]);
  const [results,setResults]=useState([]),[status,setStatus]=useState(''),[loading,setLoading]=useState(false);
  const [copyStatus,setCopyStatus]=useState(''),[prepared,setPrepared]=useState(false),[launching,setLaunching]=useState(false);
  const [resultQuery,setResultQuery]=useState('');
  const launchLock=useRef(false);
  const alive=useRef(true);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  const url=articleShareUrl(window.location.origin,item.share_id);
  useEffect(()=>{
    const node=dialog.current, previous=document.activeElement;
    node.showModal();
    search.current?.focus();
    return ()=>{if(node.open)node.close();previous?.focus?.();};
  },[]);
  useEffect(()=>{
    const q=query.trim();
    setResults([]);setStatus('');setLoading(false);
    if(q.length<2)return;
    const controller=new AbortController();
    let disposed=false;
    setLoading(true);
    const timer=window.setTimeout(async()=>{
      try {
        const res=await fetchWithTimeout('/viewer/employee-directory/search',{
          method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',
          cache:'no-store',signal:controller.signal,body:JSON.stringify({query:q})
        });
        if(!res.ok)throw new Error(res.status===429?'Too many searches. Try again shortly.':'Colleague directory unavailable.');
        const data=await res.json();
        if(!disposed){setResultQuery(q);setResults((data.items||[]).filter(p=>validKnoxId(p.id)&&typeof p.name==='string'));}
      }catch(e){if(!disposed&&e.name!=='AbortError')setStatus(e.message||'Search unavailable.');}
      finally{if(!disposed)setLoading(false);}
    },120);
    return ()=>{disposed=true;window.clearTimeout(timer);controller.abort();};
  },[query]);
  const add=person=>{
    setSelected(old=>old.length>=MAX_RECIPIENTS||old.some(p=>p.id.toLowerCase()===person.id.toLowerCase())?old:[...old,person]);
    setPrepared(false);setQuery('');setResults([]);search.current?.focus();
  };
  const visible=resultQuery===query.trim()?results.filter(p=>!selected.some(s=>s.id.toLowerCase()===p.id.toLowerCase())):[];
  const copy=()=>copyArticleLink(input.current).then(ok=>{
    if(!alive.current)return false;
    setCopyStatus(ok?'Link copied.':'Copy unavailable. Select the link and press Ctrl+C.');
    if(!ok){input.current?.focus();input.current?.select();}
    return ok;
  });
  const openKnox=command=>{
    window.location.href=command;
    // Track only the launch request, never recipients, message text or delivery.
    emitHuntSignal('knox_launch', {share_id:item.share_id});
    setStatus('Knox launch requested. In the message box, press Ctrl+V to paste the article link, then send.');
    setPrepared(false);
  };
  const launch=async()=>{
    if(launchLock.current)return;
    launchLock.current=true;setLaunching(true);
    try {
      const command=knoxCommand(selected);
      if(prepared){openKnox(command);return;}
      const ok=await copy();
      if(!alive.current)return;
      // Clipboard permissions can consume user activation. If that happens,
      // show a second genuine click rather than claiming Knox opened.
      if(!ok){
        setPrepared(true);
        setStatus('Copy the selected link manually, then choose Open Knox Messenger.');
      }else if(navigator.userActivation && !navigator.userActivation.isActive){
        setPrepared(true);
        setStatus('Link copied. Choose Open Knox Messenger to continue.');
      }else{
        openKnox(command);
      }
    }catch{if(alive.current)setStatus('Unable to launch Knox. Copy the link and open Messenger manually.');}
    finally{launchLock.current=false;if(alive.current)setLaunching(false);}
  };
  return <dialog ref={dialog} className="tax-share-dialog" data-techaxis-share data-no-translate
    aria-labelledby="tax-share-title" onCancel={e=>{e.preventDefault();onClose();}}
    onClick={e=>{e.stopPropagation();if(e.target===dialog.current){
      const r=dialog.current.getBoundingClientRect();
      if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)onClose();
    }}}>
    <header className="tax-share-head">
      <div className="tax-share-heading">
        <span className="tax-share-heading-icon"><Icon name="share" size={22}/></span>
        <div><h3 id="tax-share-title">Share intelligence</h3><p>Samsung TechAXis</p></div>
      </div>
      <button type="button" className="tax-share-close" aria-label="Close sharing" onClick={onClose}><Icon name="x" size={20}/></button>
    </header>
    <div className="tax-share-body">
      <div className="tax-share-preview">
        <span className="tax-share-preview-icon"><Icon name="file" size={20}/></span>
        <div className="tax-share-preview-copy">
          <span className="tax-share-eyebrow">SHARING ARTICLE</span>
          <strong title={item.title}>{item.title}</strong>
        </div>
      </div>
      <section className="tax-share-section" aria-labelledby="tax-share-link-heading">
        <div className="tax-share-section-heading">
          <span className="tax-share-section-icon"><Icon name="duplicate" size={18}/></span>
          <div><h4 id="tax-share-link-heading">Copy news link</h4><p>Share a direct link to this article.</p></div>
        </div>
        <div className="tax-share-link"><input ref={input} aria-label="Article link" readOnly value={url} onFocus={e=>e.target.select()}/>
          <button type="button" onClick={copy} className={copyStatus==='Link copied.'?'is-copied':''}><Icon name={copyStatus==='Link copied.'?'check':'duplicate'} size={15}/> {copyStatus==='Link copied.'?'Copied':'Copy link'}</button>
        </div>
        {copyStatus&&<p className="tax-share-copy-status" role="status">{copyStatus}</p>}
        {['localhost','127.0.0.1','[::1]'].includes(window.location.hostname)&&<p className="tax-share-warning"><Icon name="warning" size={14}/> Local testing link. Use the deployed LAN portal for sharing with other devices.</p>}
      </section>
      <section className="tax-share-section tax-share-knox" aria-labelledby="tax-share-knox-heading">
        <div className="tax-share-section-heading">
          <span className="tax-share-section-icon"><Icon name="external" size={18}/></span>
          <div><h4 id="tax-share-knox-heading">Share via Knox Messenger</h4><p>Find and select colleagues to start a conversation.</p></div>
        </div>
        <div className="tax-share-recipient-label"><span>Recipients</span><span className="tax-share-count" aria-live="polite">{selected.length} / {MAX_RECIPIENTS} selected</span></div>
        <div className="tax-share-recipient-field">
          {selected.length>0&&<div className="tax-share-selected">{selected.map(person=><button key={person.id} type="button" title={'Remove '+person.name} aria-label={'Remove '+person.name}
            disabled={launching} onClick={()=>{setPrepared(false);setSelected(old=>old.filter(p=>p.id!==person.id));}}>
            <span>{person.name}</span><Icon name="x" size={13}/></button>)}</div>}
          <label className="tax-share-search"><Icon name="search" size={19}/><input ref={search} aria-label="Find colleagues" placeholder="Search name or Knox ID" autoComplete="off" spellCheck={false}
            value={query} maxLength={100} disabled={launching} onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{
              if(e.key==='Enter'&&visible.length){e.preventDefault();add(visible[0]);}
            }}/></label>
        </div>
        {query.trim().length>=2&&<div className="tax-share-results" aria-label="Matching colleagues" aria-busy={loading}>
          {loading?<p className="tax-share-result-state" role="status">Searching…</p>:visible.length?<>
            <div className="tax-share-result-label">Matching colleagues</div>
            {visible.map(p=><button key={p.id} type="button" disabled={launching||selected.length>=MAX_RECIPIENTS} onClick={()=>add(p)}>
              <span className="tax-share-avatar">{p.name.split(/\s+/).slice(0,2).map(t=>t[0]).join('').toUpperCase()}</span>
              <span className="tax-share-person"><strong>{p.name}</strong><small>{p.id}</small></span>
              <span className="tax-share-result-add"><Icon name="plus" size={17}/></span>
            </button>)}</>:!status&&<p className="tax-share-result-state">No matching colleagues.</p>}
        </div>}
        {status&&<p className="tax-share-status" role="status">{status}</p>}
      </section>
    </div>
    <footer className="tax-share-footer">
      <button className="tax-share-launch" type="button" disabled={!selected.length||launching} onClick={launch}>
        <Icon name="external" size={18}/> {prepared?'Open Knox Messenger':'Open Knox & paste link'}<Icon name="chevR" size={16}/>
      </button>
      <div className="tax-share-paste-guide">
        <span><Icon name="duplicate" size={14}/> Link copied to clipboard when you open Knox.</span>
        <span>In the Knox message box, press <kbd>Ctrl</kbd> + <kbd>V</kbd> to paste, then send.</span>
      </div>
    </footer>
  </dialog>;
}
