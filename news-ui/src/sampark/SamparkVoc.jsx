import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import Icon from '../news-scrapper/components/Icon.jsx';
import { TEAM_DIRECTORY } from '../news-scrapper/data/teamDirectory.js';
import { submitVocFeedback, getVocFeedback, getVocTicket, updateVocTicket } from '../news-scrapper/api.js';
import SamparkWorkspaceShell from './shared/SamparkWorkspaceShell.jsx';
import './voc.css';

const CATEGORIES = {general:'General',signal_quality:'News & signal quality',for_you:'For You & personalization',
  search:'Search',research:'Research',samsung_news:'Samsung News',ux:'Design & usability',
  performance:'Performance',access:'Access & permissions',analytics:'Analytics',other:'Other'};
const KINDS = {suggestion:'Suggestion',bug:'Bug report',question:'Question',appreciation:'Appreciation',other:'Other'};
const STATUSES = {open:'Submitted',acknowledged:'Acknowledged',in_progress:'In progress',resolved:'Resolved'};
const ACTIVE_STATUSES = {open:'Submitted',acknowledged:'Acknowledged',in_progress:'In progress'};
const PRIORITIES = {untriaged:'Untriaged',low:'Low',normal:'Normal',high:'High',urgent:'Urgent'};
const RATINGS = ['Poor','Fair','Okay','Good','Excellent'];
const LIMIT=30;
const makeId=()=>globalThis.crypto?.randomUUID?.() || Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
function stamp(value) {
  if (!value) return '—';
  const date=new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : new Intl.DateTimeFormat('en-IN',{
    timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'}).format(date);
}
function Select({label,options,value,onChange,all=false,disabled=false}) {
  return <label className="voc2-field"><span>{label}</span><select value={value} disabled={disabled} onChange={e=>onChange(e.target.value)}>
    {all&&<option value="">All</option>}{Object.entries(options).map(([key,text])=><option value={key} key={key}>{text}</option>)}
  </select></label>;
}
function Status({value}) {
  return <span className={'voc2-status voc2-status-'+value}>{STATUSES[value]||value||'Submitted'}</span>;
}
function Empty({text='No feedback found.'}) {
  return <div className="voc2-empty"><Icon name="inbox" size={28}/><strong>{text}</strong><span>New submissions and updates will appear here.</span></div>;
}
function Panel({title,note,children}) {
  return <section className="voc2-panel"><h2>{title}</h2>{note&&<p className="voc2-muted">{note}</p>}{children}</section>;
}
function SubmitForm({onMine}) {
  const [draft,setDraft]=useState({subject:'',message:'',kind:'suggestion',category:'general',rating:null});
  const [receipt,setReceipt]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const pending=useRef(false);
  const attempt=useRef({signature:'',id:''});
  const change=(key,value)=>setDraft(old=>({...old,[key]:value}));
  const submit=async e=>{
    e.preventDefault();
    if(pending.current||!draft.message.trim()||!draft.subject.trim())return;
    const payload={...draft,subject:draft.subject.trim(),message:draft.message.trim(),page:'voc',surface:'sampark-voc'};
    const signature=JSON.stringify(payload);
    if(attempt.current.signature!==signature)attempt.current={signature,id:makeId()};
    pending.current=true;setBusy(true);setError('');
    try {
      const result=await submitVocFeedback({...payload,request_id:attempt.current.id});
      if(!result?.receipt_id)throw new Error('No receipt returned. Please retry the same submission.');
      setReceipt(result.item||{id:result.receipt_id,subject:payload.subject,status:'open'});
      setDraft({subject:'',message:'',kind:'suggestion',category:'general',rating:null});
      attempt.current={signature:'',id:''};
    }catch(e){setError(e?.message||'Feedback could not be submitted. Your draft is retained.');}
    finally{pending.current=false;setBusy(false);}
  };
  if(receipt)return <Panel title="Feedback submitted">
    <div className="voc2-success" role="status" data-testid="voc-receipt-parent"><Icon name="check2" size={38}/><h3>Thank you for helping improve TechAXis.</h3>
      <p>{receipt.subject}</p><span className="voc2-muted">Receipt ID</span><code>{receipt.id}</code><Status value={receipt.status}/>
      <div className="voc2-actions"><button type="button" className="btn-primary" onClick={()=>onMine(receipt.id)}>Track feedback</button>
      <button type="button" className="btn-secondary" onClick={()=>setReceipt(null)}>Submit another</button></div>
    </div>
  </Panel>;
  return <Panel title="Tell us how we can improve" note="Report a problem, share an idea or ask a question. Your feedback goes to authorized reviewers.">
    <form className="voc2-form" onSubmit={submit}>
      <div className="voc2-field"><span>Feedback type</span><div className="voc2-kind-grid">
        {Object.entries(KINDS).map(([key,name])=><button key={key} type="button" className={'voc2-choice'+(draft.kind===key?' active':'')}
          aria-pressed={draft.kind===key} disabled={busy} onClick={()=>change('kind',key)}>{name}</button>)}
      </div></div>
      <Select label="Category" options={CATEGORIES} value={draft.category} onChange={v=>change('category',v)} disabled={busy}/>
      <label className="voc2-field"><span>Subject <small>Required</small></span><input value={draft.subject} onChange={e=>change('subject',e.target.value)}
        placeholder="A short summary of your feedback" required maxLength={120} disabled={busy}/></label>
      <label className="voc2-field"><span>Feedback <small>Required</small></span><textarea value={draft.message} onChange={e=>change('message',e.target.value)}
        placeholder="What happened, what could be better, or what would you like to see?" required rows={7} maxLength={2000} disabled={busy}/>
        <small className="voc2-count">{draft.message.length}/2000</small></label>
      <div className="voc2-field"><span>How is your experience? <small>Optional</small></span><div className="voc2-rating">
        {RATINGS.map((name,i)=><button key={name} type="button" disabled={busy} aria-pressed={draft.rating===i+1}
          className={'voc2-rating-option'+(draft.rating===i+1?' active':'')} onClick={()=>change('rating',draft.rating===i+1?null:i+1)}>
          <Icon name="star" size={19}/><span>{i+1} · {name}</span></button>)}
      </div></div>
      <p className="voc2-muted">Please do not include passwords, credentials or confidential documents. Feedback is linked to your current authenticated account in Knox mode, or your private browser identity in legacy mode.</p>
      {error&&<p className="voc2-error" role="alert">{error}</p>}
      <div className="voc2-submit"><button className="btn-primary" type="submit" disabled={busy||!draft.subject.trim()||!draft.message.trim()}>
        {busy?'Submitting…':'Submit feedback'}</button></div>
    </form>
  </Panel>;
}
function TicketDetail({reviewer,id,onClose,onUpdated}) {
  const [state,setState]=useState({loading:true,item:null,error:''});
  const [edit,setEdit]=useState(null);
  const [revision,setRevision]=useState(0);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const pending=useRef(false);
  useEffect(()=>{
    let live=true;const controller=new AbortController();
    setState({loading:true,item:null,error:''});setEdit(null);setError('');
    getVocTicket(reviewer,id,{signal:controller.signal}).then(res=>{
      if(!live)return;const item=res.item;
      setState({loading:false,item,error:''});
      setEdit({status:item.status,category:item.category,kind:item.kind,priority:item.priority||'untriaged',
        version:item.version,public_note:'',internal_note:''});
    }).catch(e=>{if(live&&e?.name!=='AbortError')setState({loading:false,item:null,error:e.message||'Could not load feedback.'});});
    return()=>{live=false;controller.abort();};
  },[reviewer,id,revision]);
  const change=(key,value)=>setEdit(old=>({...old,[key]:value}));
  const save=async (e,statusOverride)=>{
    e.preventDefault();if(!reviewer||pending.current||!edit)return;
    const payload={...edit,...(statusOverride?{status:statusOverride}:{})};
    pending.current=true;setBusy(true);setError('');setNotice('');
    try{
      await updateVocTicket(id,payload);
      setNotice(statusOverride==='resolved'?'Feedback resolved and closed. The submitter can see the updated status and any public response.':
        statusOverride==='in_progress'?'Feedback reopened and marked in progress.':'Review saved.');
      setRevision(v=>v+1);onUpdated();
    }catch(e){setError(e.message||'Could not save changes.');}
    finally{pending.current=false;setBusy(false);}
  };
  const item=state.item;
  return <Panel title="Feedback details">
    <div className="voc2-actions"><button className="btn-secondary" type="button" onClick={onClose}>Back to list</button>
      <button className="btn-secondary" type="button" onClick={()=>{setNotice('');setRevision(v=>v+1);}} disabled={busy}>Refresh details</button></div>
    {notice&&<p className="voc2-review-notice" role="status"><Icon name="check2" size={17}/>{notice}</p>}
    {state.loading?<p role="status" className="voc2-muted">Loading feedback…</p>:state.error?<p className="voc2-error" role="alert">{state.error}</p>:item&&<>
      <div className="voc2-detail-head"><div><h3>{item.subject}</h3><small>{item.id}</small></div><Status value={item.status}/></div>
      <div className="voc2-meta"><span>{KINDS[item.kind]||item.kind}</span><span>{CATEGORIES[item.category]||item.category}</span>
        <span>Rating: {item.rating==null?'Not rated':item.rating+'/5'}</span><span>Submitted: {stamp(item.created_at)} IST</span></div>
      {reviewer&&<p className="voc2-muted">Submitted by: {item.viewer_name||'Browser viewer'} · {String(item.label_source||'browser').replaceAll('_',' ')} · {item.label_source === 'verified_knox' ? 'SSO verified' : item.label_source === 'knox_development' ? 'Local development identity' : 'Not SSO verified'}</p>}
      <p className="voc2-message">{item.message}</p>
      {reviewer&&edit&&<form className="voc2-form voc2-review-form" onSubmit={save}>
        <h3>Triage and response</h3>
        <div className="voc2-fields">
          <Select label="Status" options={item.status==='resolved'?{resolved:'Resolved'}:ACTIVE_STATUSES} value={edit.status} onChange={v=>change('status',v)} disabled={busy||item.status==='resolved'}/>
          <Select label="Priority" options={PRIORITIES} value={edit.priority} onChange={v=>change('priority',v)} disabled={busy}/>
          <Select label="Category" options={CATEGORIES} value={edit.category} onChange={v=>change('category',v)} disabled={busy}/>
          <Select label="Feedback type" options={KINDS} value={edit.kind} onChange={v=>change('kind',v)} disabled={busy}/>
        </div>
        <label className="voc2-field"><span>Response to submitter <small>Optional</small></span><textarea rows={3} maxLength={2000} value={edit.public_note} onChange={e=>change('public_note',e.target.value)} disabled={busy} placeholder="Explain what was fixed, decided or done. Visible to the submitter."/></label>
        <label className="voc2-field"><span>Internal note <small>Reviewers only</small></span><textarea rows={3} maxLength={2000} value={edit.internal_note} onChange={e=>change('internal_note',e.target.value)} disabled={busy} placeholder="Investigation or resolution notes"/></label>
        {error&&<p className="voc2-error" role="alert">{error}</p>}
        <div className="voc2-review-footer">
          <p className="voc2-muted">{item.status==='resolved'?'This feedback is closed. Reopen it if further work is needed.':'Resolve & close saves your changes and response, marks the ticket resolved and retains its history.'}</p>
          <div className="voc2-submit">
            <button className="btn-secondary" type="submit" disabled={busy}>{busy?'Saving…':'Save review'}</button>
            {item.status==='resolved'?
              <button className="btn-primary voc2-close-action" type="button" disabled={busy} onClick={e=>save(e,'in_progress')}><Icon name="refresh" size={16}/> Reopen feedback</button>:
              <button className="btn-primary voc2-close-action" type="button" disabled={busy} onClick={e=>save(e,'resolved')}><Icon name="check" size={16}/> Resolve &amp; close</button>}
          </div>
        </div>
      </form>}
      <div className="voc2-timeline"><h3>Activity history <small>Latest 100 updates</small></h3>
        {(item.history||[]).map((h,i)=><article key={h.occurred_at+'-'+i}><div><strong>{h.old_status&&h.old_status!==h.new_status?
          (STATUSES[h.old_status]||h.old_status)+' → '+(STATUSES[h.new_status]||h.new_status):h.old_status?'Review update':STATUSES[h.new_status]||h.new_status}</strong>
          <small>{stamp(h.occurred_at)} IST{reviewer&&h.actor?' · '+h.actor:''}</small></div>
          {h.public_note&&<p className="voc2-message">{h.public_note}</p>}
          {reviewer&&h.changes&&Object.entries(h.changes).map(([k,v])=><small key={k}>{k.replaceAll('_',' ')}: {String(v.from||'—')} → {String(v.to||'—')}</small>)}
          {reviewer&&h.internal_note&&<p className="voc2-internal">Internal: {h.internal_note}</p>}
        </article>)}
      </div>
    </>}
  </Panel>;
}
function TicketList({reviewer,selected='',onSelect}) {
  const [filters,setFilters]=useState({status:'',category:'',priority:'',kind:''});
  const [query,setQuery]=useState('');
  const [search,setSearch]=useState('');
  const [offset,setOffset]=useState(0);
  const [revision,setRevision]=useState(0);
  const [state,setState]=useState({loading:true,data:null,error:''});
  useEffect(()=>{
    let live=true;const controller=new AbortController();
    setState({loading:true,data:null,error:''});
    const params={status:filters.status,category:filters.category,q:search,offset,limit:LIMIT};
    if(reviewer)Object.assign(params,{priority:filters.priority,kind:filters.kind});
    getVocFeedback(reviewer,params,{signal:controller.signal}).then(data=>{
      if(live)setState({loading:false,data,error:''});
    }).catch(e=>{if(live&&e?.name!=='AbortError')setState({loading:false,data:null,error:e.message||'Could not load feedback.'});});
    return()=>{live=false;controller.abort();};
  },[reviewer,filters,search,offset,revision]);
  const change=(key,value)=>{setFilters(old=>({...old,[key]:value}));setOffset(0);};
  const data=state.data;
  const refresh=()=>setRevision(v=>v+1);
  if(selected)return <TicketDetail key={selected} id={selected} reviewer={reviewer} onClose={()=>{onSelect('');refresh();}} onUpdated={refresh}/>;
  return <>
    <div className="voc2-metrics">{[{name:reviewer?'Total feedback':'My submissions',value:data?.scope_total},
      {name:'Submitted',value:data?.statuses?.open},{name:'Acknowledged / in progress',value:data?(data.statuses?.acknowledged||0)+(data.statuses?.in_progress||0):null},
      {name:'Resolved',value:data?.statuses?.resolved},...(reviewer?[{name:'Average rating',value:data?.average_rating,empty:'Not rated'}]:[])].map(m=>
      <div className="voc2-metric" key={m.name}><span>{m.name}</span><strong>{!data?'—':m.value??m.empty??0}</strong></div>)}</div>
    <Panel title={reviewer?'Review inbox':'My feedback'} note={reviewer?'Review, categorize and resolve submissions. Counts cover all feedback.':'Check the status of feedback submitted by your current identity.'}>
      <form className="voc2-search" onSubmit={e=>{e.preventDefault();setSearch(query.trim());setOffset(0);}}>
        <input aria-label="Search feedback" value={query} onChange={e=>setQuery(e.target.value)} maxLength={200} placeholder={reviewer?'Search receipt, subject, message or viewer':'Search your feedback'}/>
        <button className="btn-secondary" type="submit">Search</button><button className="btn-secondary" type="button" onClick={()=>{setQuery('');setSearch('');setFilters({status:'',category:'',priority:'',kind:''});setOffset(0);refresh();}}>Clear</button>
        <button className="btn-secondary" type="button" onClick={refresh}><Icon name="refresh" size={14}/> Refresh</button>
      </form>
      <div className="voc2-fields">
        <Select label="Status" options={STATUSES} all value={filters.status} onChange={v=>change('status',v)}/>
        <Select label="Category" options={CATEGORIES} all value={filters.category} onChange={v=>change('category',v)}/>
        {reviewer&&<><Select label="Priority" options={PRIORITIES} all value={filters.priority} onChange={v=>change('priority',v)}/>
          <Select label="Type" options={KINDS} all value={filters.kind} onChange={v=>change('kind',v)}/></>}
      </div>
      {state.loading?<p role="status" className="voc2-muted">Loading feedback…</p>:state.error?<p className="voc2-error" role="alert">{state.error} <button className="btn-secondary" onClick={refresh} type="button">Retry</button></p>:data&&<>
        {!data.items?.length?<Empty/>:<div className="voc2-list">{data.items.map(item=><article key={item.id} className="voc2-ticket">
          <div className="voc2-ticket-main"><button className="voc2-ticket-title" type="button" onClick={()=>onSelect(item.id)}>{item.subject}</button>
            <p>{item.message}</p><div className="voc2-meta"><span>{CATEGORIES[item.category]||item.category}</span><span>{KINDS[item.kind]||item.kind}</span>
              {reviewer&&<><span>{item.viewer_name||'Browser viewer'}</span><span>{PRIORITIES[item.priority]||item.priority}</span></>}
              <span>{stamp(item.created_at)} IST</span></div></div>
          <div className="voc2-ticket-side"><Status value={item.status}/><button className="btn-secondary" type="button" onClick={()=>onSelect(item.id)}>{reviewer?'Review':'View details'}</button></div>
        </article>)}</div>}
        <div className="voc2-pager"><span>{data.total?offset+1:0}–{Math.min(offset+LIMIT,data.total)} of {data.total}</span>
          <button className="btn-secondary" type="button" disabled={!offset} onClick={()=>setOffset(v=>Math.max(0,v-LIMIT))}>Previous</button>
          <button className="btn-secondary" type="button" disabled={offset+LIMIT>=data.total} onClick={()=>setOffset(v=>v+LIMIT)}>Next</button></div>
      </>}
    </Panel>
    {reviewer&&data&&<Panel title="Feedback themes" note="All recorded feedback, not just the current page.">
      {Object.entries(data.themes||{}).length?Object.entries(data.themes).sort((a,b)=>b[1]-a[1]).map(([key,count])=><div className="voc2-theme" key={key}>
        <span>{CATEGORIES[key]||key}</span><div className="voc2-track"><i style={{width:(count/Math.max(1,data.scope_total)*100)+'%'}}/></div><strong>{count}</strong></div>):<Empty/>}
    </Panel>}
  </>;
}
export default function SamparkVoc({capabilities=[]}) {
  const [params,setParams]=useSearchParams();
  const allowed=capabilities.includes('voc.review');
  const requested=params.get('view');
  const restricted=requested==='review'&&!allowed;
  const view=requested==='review'&&allowed?'review':requested==='mine'?'mine':'submit';
  const choose=(next,id='')=>setParams(next==='submit'?{}:{view:next,...(id?{ticket:id}:{})});
  return <SamparkWorkspaceShell title="Feedback" description="Voice of Customer · Help shape a better TechAXis experience.">
    <div className="voc2">
      <aside className="voc2-sidebar">
        <div className="voc2-nav">
          <small>Feedback workspace</small>
          {[{key:'submit',icon:'plus',name:'Share feedback'},{key:'mine',icon:'clock',name:'My feedback'},...(allowed?[{key:'review',icon:'inbox',name:'Review inbox'}]:[])].map(tab=>
            <button key={tab.key} className={view===tab.key?'active':''} aria-current={view===tab.key?'page':undefined} type="button" onClick={()=>choose(tab.key)}><Icon name={tab.icon} size={17}/>{tab.name}</button>)}
        </div>
        <div className="voc2-side-card"><h3>TechAXis team</h3>{TEAM_DIRECTORY.map(member=><div className="voc2-member" key={member.id}><span>{member.initials}</span><div><strong>{member.name}</strong><small>{member.role}</small></div></div>)}
          <p>Your feedback helps prioritize product improvements.</p></div>
      </aside>
      <div className="voc2-content">
        {restricted?<Panel title="Review access restricted" note="The review inbox requires voc.review. You can still submit and track your own feedback."><button type="button" className="btn-secondary" onClick={()=>choose('mine')}>My feedback</button></Panel>:
          view==='submit'?<SubmitForm onMine={id=>choose('mine',id)}/>:<TicketList key={view} reviewer={view==='review'} selected={params.get('ticket')||''} onSelect={id=>choose(view,id)}/>}
      </div>
    </div>
  </SamparkWorkspaceShell>;
}
