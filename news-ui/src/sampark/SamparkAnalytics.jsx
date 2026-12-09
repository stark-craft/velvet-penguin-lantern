import React, { useEffect, useState } from 'react';
import { getAnalyticsV2, getAnalyticsV2Users, getAnalyticsV2User } from '../news-scrapper/api.js';
import SamparkWorkspaceShell from './shared/SamparkWorkspaceShell.jsx';
import { duration, istDay, rangeFor, eventLabel, istStamp } from './shared/analyticsFormat.js';
import './analytics.css';

const TABS = ['Overview', 'Users', 'Content', 'Navigation', 'For You', 'Legacy'];
const number = value => Number(value || 0).toLocaleString('en-IN');
const rowsOf = obj => Object.entries(obj || {}).sort((a,b) => b[1]-a[1]);
const empty = 'No recorded activity for this period.';
const count = (data, key) => data?.actions?.[key] || 0;

function Metric({ label, value, note }) {
  return <div className="sa2-metric"><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</div>;
}
function Panel({ title, children, note }) {
  return <section className="sa2-panel"><h2>{title}</h2>{note && <p className="sa2-note">{note}</p>}{children}</section>;
}
function Bars({ data, time = false }) {
  const rows = rowsOf(data);
  const max = Math.max(1, ...rows.map(r=>r[1]));
  if (!rows.length) return <p className="sa2-note">{empty}</p>;
  return <div className="sa2-bars">{rows.slice(0,30).map(([key,value])=><div className="sa2-bar" key={key}>
    <div><span>{eventLabel(key)}</span><strong>{time ? duration(value) : number(value)}</strong></div>
    <span className="sa2-track"><i style={{width: Math.max(0,value/max*100)+'%'}} /></span>
  </div>)}</div>;
}
function Daily({ daily }) {
  const max = Math.max(1,...daily.map(d=>d.active_ms));
  return <div className="sa2-daily">{daily.map(d=><div key={d.day} title={d.day+' · '+duration(d.active_ms)+' · '+number(d.events)+' events'}>
    <span className="sa2-column"><i style={{height: Math.max(0,d.active_ms/max*100)+'%'}} /></span><small>{d.day.slice(5)}</small>
    <span className="sa2-sr">{duration(d.active_ms)}</span>
  </div>)}</div>;
}
function Table({ headers, children }) {
  return <div className="sa2-table-wrap"><table className="sa2-table"><thead><tr>{headers.map(h=><th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}
function Pager({ total, offset, limit=100, change }) {
  return <div className="sa2-pager"><span>{total ? offset+1 : 0}–{Math.min(total,offset+limit)} of {number(total)}</span>
    <button type="button" disabled={!offset} onClick={()=>change(Math.max(0,offset-limit))}>Previous</button>
    <button type="button" disabled={offset+limit>=total} onClick={()=>change(offset+limit)}>Next</button></div>;
}
function ContentTable({ items }) {
  if (!items.length) return <p className="sa2-note">{empty}</p>;
  return <Table headers={['Content','Active time','Opens','Reads*','Likes','Dislikes','Follows']}>{items.map(item=><tr key={item.article_id}>
    <td>{item.title || item.article_id.slice(0,24)}</td><td>{duration(item.active_ms)}</td><td>{number((item.actions.dossier_open||0)+(item.actions.article_click||0)+(item.actions.research_open||0))}</td>
    <td>{number((item.actions.dossier_dwell||0)+(item.actions.source_open||0))}</td><td>{number(item.actions.like)}</td><td>{number(item.actions.dislike)}</td><td>{number(item.actions.save_for_later)}</td>
  </tr>)}</Table>;
}
function useRequest(enabled, load, dependencies, auto=false) {
  const [state,setState] = useState({loading:true,error:'',data:null});
  useEffect(()=>{
    if (!enabled) { setState({loading:false,error:'',data:null}); return undefined; }
    let alive=true, pending=false, controller;
    const run=async (initial=false)=>{
      if (pending || (!initial && document.visibilityState!=='visible')) return;
      pending=true; controller=new AbortController();
      if (initial) setState({loading:true,error:'',data:null});
      try {
        const data=await load(controller.signal);
        if (alive) setState({loading:false,error:'',data});
      } catch(e) {
        if (alive && e?.name!=='AbortError') setState({loading:false,error:e?.message||'Could not load analytics.',data:null});
      } finally { pending=false; }
    };
    run(true);
    const timer=auto ? window.setInterval(()=>run(),30000) : null;
    return ()=>{ alive=false; controller?.abort(); if(timer) window.clearInterval(timer); };
    // The caller passes all inputs of its request explicitly.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled,auto,...dependencies]);
  return state;
}
function Status({ state }) {
  return state.loading ? <p role="status" className="sa2-note">Loading analytics…</p> : state.error ? <p role="alert" className="sa2-error">{state.error}</p> : null;
}

function Users({ first,last,allowed,revision }) {
  const [query,setQuery]=useState('');
  const [search,setSearch]=useState('');
  const [offset,setOffset]=useState(0);
  const [selected,setSelected]=useState(null);
  const [eventOffset,setEventOffset]=useState(0);
  const [action,setAction]=useState('');
  const list=useRequest(allowed, signal=>getAnalyticsV2Users(first,last,offset,search,{signal}),[first,last,offset,search,revision]);
  const detail=useRequest(allowed&&!!selected,signal=>getAnalyticsV2User(selected.viewer_id,first,last,eventOffset,action,{signal}),[selected?.viewer_id,first,last,eventOffset,action,revision]);
  if (!allowed) return <Panel title="Individual activity is restricted"><p className="sa2-note">Requires analytics.users.view in addition to analytics.view. Ask an authorized access administrator.</p></Panel>;
  const d=detail.data;
  return <>
    <Panel title="Viewer directory" note="Current Knox accounts use their authenticated employee ID. Historical browser identities are not inferred to be employees.">
      <form className="sa2-filters" onSubmit={e=>{e.preventDefault();setSearch(query.trim());setOffset(0);setSelected(null);}}>
        <input aria-label="Find viewer" placeholder="Find Knox ID or viewer" value={query} onChange={e=>setQuery(e.target.value)} /><button type="submit">Search</button>
      </form>
      <Status state={list}/>
      {list.data && <><Table headers={['Viewer','Identity label','Active time','Events','Days active','Last seen']}>{list.data.viewers.map(v=><tr key={v.viewer_id}>
        <td><button className="sa2-link" type="button" onClick={()=>{setSelected(v);setEventOffset(0);setAction('');}}>{v.display_name}</button><small>{v.viewer_id.split(':')[1].slice(0,12)}</small></td>
        <td>{eventLabel(v.name_source)}</td><td>{duration(v.active_ms)}</td><td>{number(v.events)}</td><td>{v.active_days}</td><td>{istStamp(v.last_activity)}</td>
      </tr>)}</Table><Pager total={list.data.total} offset={offset} change={setOffset}/></>}
    </Panel>
    {selected && <Panel title={'Activity · '+selected.display_name}>
      <button type="button" className="sa2-link" onClick={()=>setSelected(null)}>Close viewer details</button>
      <Status state={detail}/>
      {d && <>
        <div className="sa2-metrics"><Metric label="Active" value={duration(d.totals.active_ms)}/><Metric label="Idle" value={duration(d.totals.idle_ms)}/><Metric label="Events" value={number(d.totals.events)}/><Metric label="Sessions" value={number(d.totals.sessions)}/></div>
        <div className="sa2-columns"><Panel title="Workspace time"><Bars data={d.workspace_ms} time/></Panel><Panel title="Actions"><Bars data={d.actions}/></Panel></div>
        <Panel title="Article and research dossier time">{d.article_times.length ? <Table headers={['Title','Workspace','Active time']}>{d.article_times.map(a=><tr key={a.surface+':'+a.article_id}><td>{a.title||a.article_id.slice(0,24)}</td><td>{eventLabel(a.surface)}</td><td>{duration(a.active_ms)}</td></tr>)}</Table> : <p className="sa2-note">{empty}</p>}</Panel>
        <Panel title="Sessions" note="Sessions use observed intervals, with a new session after a 30-minute gap. Unobserved time is not counted as idle.">
          <Table headers={['Start IST','End IST','Active','Idle']}>{d.sessions.map(s=><tr key={s.start_ms}><td>{istStamp(s.start_ms)}</td><td>{istStamp(s.end_ms)}</td><td>{duration(s.active_ms)}</td><td>{duration(s.idle_ms)}</td></tr>)}</Table>
        </Panel>
        <Panel title="Event timeline" note="Newest first. Timestamp is server-recorded receipt time.">
          <label>Action <select value={action} onChange={e=>{setAction(e.target.value);setEventOffset(0);}}><option value="">All actions</option>{rowsOf(d.actions).map(([a])=><option key={a} value={a}>{eventLabel(a)}</option>)}</select></label>
          <Table headers={['Time IST','Action','Context','Profile']}>{d.timeline.items.map((e,i)=><tr key={e.occurred_at+':'+i}><td>{istStamp(e.occurred_at)}</td><td>{eventLabel(e.action)}</td><td>{[e.detail.title,e.detail.surface&&eventLabel(e.detail.surface),e.detail.navigation,e.detail.location,e.detail.format,e.detail.kind,e.detail.interaction,e.detail.active_ms!=null?duration(e.detail.active_ms):null].filter(Boolean).join(' · ')||'—'}</td><td>{e.profile||'—'}</td></tr>)}</Table>
          <Pager total={d.timeline.total} offset={eventOffset} change={setEventOffset}/>
        </Panel>
      </>}
    </Panel>}
  </>;
}

export default function SamparkAnalytics({ capabilities=[] }) {
  const hasAccess=capabilities.includes('analytics.view');
  const individual=hasAccess&&capabilities.includes('analytics.users.view');
  const [tab,setTab]=useState('Overview');
  const [period,setPeriod]=useState('today');
  const [dates,setDates]=useState(()=>rangeFor('today'));
  const [revision,setRevision]=useState(0);
  const today=istDay();
  const range=period==='custom'?dates:rangeFor(period,today);
  const {first,last}=range;
  const valid=first&&last&&first<=last&&last<=today&&first>=rangeFor('30',today).first;
  const overview=useRequest(hasAccess&&valid&&tab!=='Users',signal=>getAnalyticsV2(first,last,{signal}),[first,last,revision,tab],period==='today'&&tab!=='Users');
  const d=overview.data;
  const changePeriod=p=>{setPeriod(p);if(p==='custom')setDates(range);};
  if(!hasAccess) return <SamparkWorkspaceShell title="Analytics 2.0" error="Requires analytics.view." />;
  return <SamparkWorkspaceShell title="Analytics 2.0" description="Measured engagement, content performance and authorized individual activity. All dates and times are IST.">
    <div className="sa2">
      <div className="sa2-toolbar"><div className="sa2-filters">
        <label>Period <select value={period} onChange={e=>changePeriod(e.target.value)}><option value="today">Today</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="custom">Custom</option></select></label>
        {period==='custom'&&<><label>From <input type="date" value={first} min={rangeFor('30',today).first} max={today} onChange={e=>setDates(v=>({...v,first:e.target.value}))}/></label><label>To <input type="date" value={last} min={first} max={today} onChange={e=>setDates(v=>({...v,last:e.target.value}))}/></label></>}
        <button type="button" onClick={()=>setRevision(v=>v+1)}>Refresh</button>
      </div><small>{first} — {last} · {period==='today'&&tab!=='Users'?'30s refresh when visible':'Manual refresh'}</small></div>
      <nav className="sa2-tabs" aria-label="Analytics sections">{TABS.map(t=><button type="button" key={t} aria-pressed={tab===t} className={tab===t?'active':''} onClick={()=>setTab(t)}>{t}{t==='Users'&&!individual?' · Restricted':''}</button>)}</nav>
      {!valid ? <p role="alert" className="sa2-error">Choose a valid range within the last 30 days.</p> : tab==='Users' ? <Users key={first+':'+last} first={first} last={last} allowed={individual} revision={revision}/> : <>
        <Status state={overview}/>
        {d&&<>
          <p className="sa2-note">Updated {istStamp(d.generated_at)} · Historical imports are separate. Active time is an estimate, not a measure of employee productivity.</p>
          {tab==='Overview'&&<>
            <div className="sa2-metrics"><Metric label="Active viewers" value={number(d.totals.viewers)} note={d.identity_scope === 'knox' ? 'Distinct Knox accounts' : 'Distinct observed browsers'}/><Metric label="Total active time" value={duration(d.totals.active_ms)}/><Metric label="Recorded idle time" value={duration(d.totals.idle_ms)}/><Metric label="Interaction events" value={number(d.totals.events)}/><Metric label="Qualified read signals" value={number(d.totals.qualified_reads)} note="Distinct recorded viewer/article/day keys"/><Metric label="Sessions" value={number(d.totals.sessions)}/></div>
            <Panel title="Daily active time" note="Hover each bar for date, duration and event count."><Daily daily={d.daily}/></Panel>
            <div className="sa2-columns"><Panel title="Workspace engagement"><Bars data={d.workspace_ms} time/></Panel><Panel title="Interaction breakdown"><Bars data={d.actions}/></Panel></div>
            <Panel title="Daily activity"><Table headers={['Day','Viewers','Events','Active','Idle']}>{d.daily.map(day=><tr key={day.day}><td>{day.day}</td><td>{day.viewers}</td><td>{number(day.events)}</td><td>{duration(day.active_ms)}</td><td>{duration(day.idle_ms)}</td></tr>)}</Table></Panel>
          </>}
          {tab==='Content'&&<><div className="sa2-metrics"><Metric label="Article opens" value={number(count(d,'dossier_open'))}/><Metric label="Likes" value={number(count(d,'like'))}/><Metric label="Dislikes" value={number(count(d,'dislike'))}/><Metric label="Follows" value={number(count(d,'save_for_later'))}/><Metric label="Research opens" value={number(count(d,'research_open'))}/><Metric label="Exports generated" value={number(count(d,'export_generated'))}/></div><Panel title="Top content" note="Up to 100 records, ordered by active time. *Read-event count includes dwell and source opens; it is not a unique-reader metric. Content aliases may remain separate."><ContentTable items={d.content}/></Panel></>}
          {tab==='Navigation'&&<div className="sa2-columns"><Panel title="Workspace active time"><Bars data={d.workspace_ms} time/></Panel><Panel title="Observed visits and Samsung newsroom navigation"><Bars data={d.navigation}/></Panel></div>}
          {tab==='For You'&&<><div className="sa2-metrics"><Metric label="Qualified impressions" value={number(d.for_you.qualified_impression)}/><Metric label="Dossier opens" value={number(d.for_you.dossier_open)}/><Metric label="Dwell events" value={number(d.for_you.dossier_dwell)}/><Metric label="Source opens" value={number(d.for_you.source_open)}/><Metric label="Active time" value={duration(d.workspace_ms.for_you)}/></div><Panel title="For You interaction signals" note="Accepted recommendation events with a For You surface. Counts are not a unique impression conversion funnel."><Bars data={d.for_you}/></Panel></>}
          {tab==='Legacy'&&<Panel title="Imported activity" note="Historical IP/device imports and pre-Knox browser events are retained separately. No inferred employee identity or reconstructed reading time."><Metric label="Imported events in range" value={number(d.legacy.events)}/><Bars data={d.legacy.actions}/></Panel>}
        </>}
      </>}
    </div>
  </SamparkWorkspaceShell>;
}
