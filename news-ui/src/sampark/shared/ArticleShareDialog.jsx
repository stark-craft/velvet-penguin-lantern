import React,{useEffect,useRef,useState} from 'react';
import Icon from '../../news-scrapper/components/Icon.jsx';
import {articleShareUrl,copyArticleLink,knoxCommand,MAX_RECIPIENTS,validKnoxId} from './shareLinks.js';
import './articleShare.css';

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
        const res=await fetch('/viewer/employee-directory/search',{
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
    setStatus('Knox launch requested. Paste the article link into the conversation.');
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
    <div className="tax-share-head"><div><h3 id="tax-share-title">Share intelligence</h3><p>Samsung TechAXis</p></div>
      <button type="button" className="tax-share-close" aria-label="Close sharing" onClick={onClose}><Icon name="x" size={20}/></button></div>
    <div className="tax-share-preview">{item.title}</div>
    <section><h4>Copy news link</h4><p>Share an article directly with your colleagues.</p>
      <div className="tax-share-link"><input ref={input} aria-label="Article link" readOnly value={url} onFocus={e=>e.target.select()}/>
        <button type="button" onClick={copy}><Icon name="duplicate"/> Copy</button></div>
      <p role="status">{copyStatus}</p>
      {['localhost','127.0.0.1','[::1]'].includes(window.location.hostname)&&<p className="tax-share-warning">Local testing address. Use the deployed LAN portal to share with other devices.</p>}
    </section>
    <section><h4>Share via Knox Messenger</h4><p>Choose colleagues, then open their Knox conversation.</p>
      <div className="tax-share-selected">{selected.map(person=><button key={person.id} type="button" title={'Remove '+person.name}
        disabled={launching} onClick={()=>{setPrepared(false);setSelected(old=>old.filter(p=>p.id!==person.id));}}>{person.name}<Icon name="x" size={13}/></button>)}</div>
      <label className="tax-share-search"><Icon name="search"/><input ref={search} aria-label="Find colleagues" placeholder="Search name or Knox ID" autoComplete="off" spellCheck={false}
        value={query} maxLength={100} disabled={launching} onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{
          if(e.key==='Enter'&&visible.length){e.preventDefault();add(visible[0]);}
        }}/></label>
      {query.trim().length>=2&&<div className="tax-share-results" aria-label="Matching colleagues">
        {loading?<p role="status">Searching…</p>:visible.length?visible.map(p=><button key={p.id} type="button" disabled={launching||selected.length>=MAX_RECIPIENTS} onClick={()=>add(p)}>
          <span className="tax-share-avatar">{p.name.split(/\s+/).slice(0,2).map(t=>t[0]).join('').toUpperCase()}</span>
          <span><strong>{p.name}</strong><small>{p.id}</small></span><Icon name="plus"/></button>):!status&&<p>No matching colleagues.</p>}
      </div>}
      <div className="tax-share-count">{selected.length} of {MAX_RECIPIENTS} colleagues selected</div>
      <button className="tax-share-launch" type="button" disabled={!selected.length||launching} onClick={launch}><Icon name="external"/> {prepared?'Open Knox Messenger':'Copy link & open Knox Messenger'}</button>
      <p>Paste the link and send it in Knox. Nothing is sent automatically.</p>
      {status&&<p role="status">{status}</p>}
    </section>
  </dialog>;
}
