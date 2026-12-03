// Presentation-only helpers. Never change the search API or relevance score.
export function searchDisplayKey(query, from, to, source, sort) {
  return JSON.stringify([query,from,to,source,sort==='newest'?'newest':'relevance']);
}
export function searchPresentationGroups(items, sort, groupByDate) {
  if (!items.length) return [];
  if (sort !== 'newest') return [{key:'relevance',label:'',items}];
  return Object.entries(groupByDate(items)).map(([label,rows])=>({key:label,label,items:rows}));
}
export function searchDateLabel(value) {
  const date=String(value||'').slice(0,10);
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date))return '';
  const parsed=new Date(date+'T00:00:00Z');
  if(!Number.isFinite(parsed.getTime())||parsed.toISOString().slice(0,10)!==date)return '';
  return new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(parsed);
}
// Plain React text segments; never inject markup or construct a regex from a query.
export function searchHighlightParts(value, query) {
  const text=String(value||'');
  const needle=String(query||'').trim();
  if(!needle||!text)return [{text,match:false}];
  const lower=text.toLocaleLowerCase(), find=needle.toLocaleLowerCase();
  // Unicode case conversion can change length; skip highlighting in that case.
  if(lower.length!==text.length||find.length!==needle.length)return [{text,match:false}];
  const result=[];
  let cursor=0, index=lower.indexOf(find);
  while(index!==-1){
    if(index>cursor)result.push({text:text.slice(cursor,index),match:false});
    result.push({text:text.slice(index,index+needle.length),match:true});
    cursor=index+needle.length;
    index=lower.indexOf(find,cursor);
  }
  if(cursor<text.length)result.push({text:text.slice(cursor),match:false});
  return result.length?result:[{text,match:false}];
}
