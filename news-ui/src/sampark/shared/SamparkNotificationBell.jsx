import React, { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import Icon from '../../news-scrapper/components/Icon.jsx';
import { getInternalNotifications, markInternalNotificationsRead } from '../../news-scrapper/api.js';
import {
  notificationDetail, notificationDestination, notificationTitle, unreadCount,
  notificationKind, notificationTime, notificationRows, unreadNotificationIds,
  applyReadNotifications, notificationPlacement,
} from './notificationModel.js';
import './notificationBell.css';

export default function SamparkNotificationBell() {
  const navigate=useNavigate();
  const location=useLocation();
  const panelId=useId();
  const root=useRef(null), trigger=useRef(null), panel=useRef(null);
  const mounted=useRef(false), loadRef=useRef(null), writeRef=useRef(null);
  const [items,setItems]=useState([]);
  const [open,setOpen]=useState(false);
  const [unreadOnly,setUnreadOnly]=useState(false);
  const [loading,setLoading]=useState(false);
  const [writing,setWriting]=useState(false);
  const [loadError,setLoadError]=useState('');
  const [readError,setReadError]=useState('');
  const [position,setPosition]=useState(null);

  const close=useCallback((returnFocus=false)=>{
    setOpen(false);
    if(returnFocus)trigger.current?.focus();
  },[]);
  const load=useCallback(async ()=>{
    if(!mounted.current||loadRef.current||writeRef.current||document.visibilityState==='hidden')return;
    const controller=new AbortController();
    loadRef.current=controller;setLoading(true);
    try{
      const data=await getInternalNotifications({signal:controller.signal});
      if(!mounted.current||loadRef.current!==controller||writeRef.current)return;
      setItems(Array.isArray(data?.items)?data.items:[]);setLoadError('');
    }catch(e){
      if(!mounted.current||loadRef.current!==controller||controller.signal.aborted)return;
      if(e.status===401||e.status===403)setItems([]);
      setLoadError(e.status===403?'Contribution notifications are not available for this account.':'Could not refresh notifications. Try again.');
    }finally{
      if(loadRef.current===controller){
        loadRef.current=null;
        if(mounted.current)setLoading(false);
      }
    }
  },[]);
  useEffect(()=>{
    mounted.current=true;load();
    const onVisible=()=>{if(document.visibilityState==='visible')load();};
    const timer=window.setInterval(onVisible,30000);
    window.addEventListener('focus',onVisible);
    document.addEventListener('visibilitychange',onVisible);
    return()=>{
      mounted.current=false;
      window.clearInterval(timer);
      window.removeEventListener('focus',onVisible);
      document.removeEventListener('visibilitychange',onVisible);
      loadRef.current?.abort();loadRef.current=null;
      // A read already sent to the server may finish after unmount; do not
      // attempt a UI update or a second navigation from its completion.
      writeRef.current=null;
    };
  },[load]);
  useEffect(()=>{close();},[location.key,close]);
  useLayoutEffect(()=>{
    if(!open)return undefined;
    const place=()=>{
      const rect=trigger.current?.getBoundingClientRect();
      if(!rect)return;
      if(rect.bottom<0||rect.top>window.innerHeight){close();return;}
      setPosition(notificationPlacement(rect,document.documentElement.clientWidth,window.innerHeight));
    };
    place();
    const onScroll=e=>{if(!panel.current?.contains(e.target))place();};
    window.addEventListener('resize',place);
    window.addEventListener('scroll',onScroll,true);
    return()=>{window.removeEventListener('resize',place);window.removeEventListener('scroll',onScroll,true);};
  },[open,close]);
  useEffect(()=>{
    if(!open)return undefined;
    const outside=e=>{if(!root.current?.contains(e.target))close();};
    const onKey=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close(true);}};
    document.addEventListener('pointerdown',outside,true);
    document.addEventListener('focusin',outside);
    document.addEventListener('keydown',onKey,true);
    return()=>{
      document.removeEventListener('pointerdown',outside,true);
      document.removeEventListener('focusin',outside);
      document.removeEventListener('keydown',onKey,true);
    };
  },[open,close]);

  const markRead=useCallback(async ids=>{
    if(!ids.length||writeRef.current)return;
    const token={};writeRef.current=token;
    // Discard any poll started before this write, including a late response.
    loadRef.current?.abort();loadRef.current=null;
    setLoading(false);setWriting(true);setReadError('');
    try{
      await markInternalNotificationsRead(ids);
      if(mounted.current&&writeRef.current===token)
        setItems(cur=>applyReadNotifications(cur,ids));
    }catch(e){
      if(mounted.current&&writeRef.current===token)
        setReadError('Could not mark notifications as read. Please retry.');
    }finally{
      if(writeRef.current===token){
        writeRef.current=null;
        if(mounted.current){setWriting(false);load();}
      }
    }
  },[load]);

  const unread=unreadCount(items);
  const rows=notificationRows(items,unreadOnly);
  const toggle=()=>{
    if(open){close(true);return;}
    setPosition(null);setOpen(true);load();
  };
  const openItem=n=>{
    if(!n.read)markRead([String(n.id)]);
    close();
    navigate(notificationDestination(n));
  };

  return <div className="sampark-notif-bell snb" ref={root}>
    <button ref={trigger} aria-label={unread?'Notifications, '+unread+' unread':'Notifications'}
      title="Notifications" aria-expanded={open} aria-controls={open?panelId:undefined}
      className={'icon-btn snb-trigger'+(open?' is-open':'')} onClick={toggle} type="button">
      <Icon name="bell" size={19}/>
      {unread>0&&<span className="snb-count" aria-hidden="true">{unread>99?'99+':unread}</span>}
    </button>
    {open&&<section id={panelId} ref={panel} className="snb-panel" aria-label="Notifications"
      style={position||{visibility:'hidden'}}>
      <header className="snb-header">
        <div><h2>Notifications</h2><p>{unread?unread+' unread update'+(unread===1?'':'s'):loadError?'Unable to refresh':loading?'Checking for updates…':'You’re up to date'} · Contributions</p></div>
        <div className="snb-tools">
          <button type="button" aria-label="Refresh notifications" title="Refresh" disabled={loading||writing} onClick={load}><Icon name="refresh" size={16}/></button>
          <button type="button" aria-label="Close notifications" title="Close" onClick={()=>close(true)}><Icon name="x" size={18}/></button>
        </div>
      </header>
      <div className="snb-toolbar">
        <div className="snb-tabs" aria-label="Notification filter">
          <button type="button" aria-pressed={!unreadOnly} onClick={()=>setUnreadOnly(false)}>All</button>
          <button type="button" aria-pressed={unreadOnly} onClick={()=>setUnreadOnly(true)}>Unread{unread?' ('+unread+')':''}</button>
        </div>
        <button className="snb-mark-all" type="button" disabled={!unread||writing} onClick={()=>markRead(unreadNotificationIds(items))}>
          <Icon name="check" size={15}/> {writing?'Updating…':'Mark all as read'}
        </button>
      </div>
      {(loadError||readError)&&<p className="snb-error" role="alert">{readError||loadError}</p>}
      <div className="snb-list" aria-busy={loading||writing}>
        {!rows.length?<div className="snb-empty">
          <span className="snb-empty-icon"><Icon name={loading?'refresh':'bell'} size={26}/></span>
          <strong>{loading?'Checking for updates…':loadError?'Notifications unavailable':unreadOnly?'No unread notifications':'No notifications yet'}</strong>
          <p>{loading?'':loadError?'Refresh to try again.':unreadOnly?'You have read all your contribution updates.':'Publication decisions and review requests will appear here.'}</p>
          {!loading&&loadError&&<button type="button" className="snb-mark-all" onClick={load}>Retry</button>}
        </div>:rows.map(n=>{
          const kind=notificationKind(n);
          const detail=notificationDetail(n);
          const time=notificationTime(n.created_at);
          return <button key={n.id} type="button" className={'snb-row'+(!n.read?' is-unread':'')}
            disabled={writing&&!n.read} onClick={()=>openItem(n)} aria-label={notificationTitle(n)+', '+kind.label+(!n.read?', unread':'')}>
            <span className={'snb-kind snb-kind-'+kind.tone}><Icon name={kind.icon} size={19}/></span>
            <span className="snb-row-main">
              <span className="snb-row-meta"><span className={'snb-label snb-label-'+kind.tone}>{kind.label}</span>{time&&<span className="snb-time" title={String(n.created_at)}>{time}</span>}</span>
              <strong>{notificationTitle(n)}</strong>
              {detail&&<span className="snb-detail">{detail}</span>}
            </span>
            {!n.read&&<span className="snb-dot" aria-hidden="true"/>}
          </button>;
        })}
      </div>
      <footer className="snb-footer"><Icon name="shield" size={13}/> Private contribution updates</footer>
    </section>}
  </div>;
}
