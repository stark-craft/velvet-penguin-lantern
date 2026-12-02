// Pure notification presentation over the canonical backend record shape
// ({id, kind, record_id, title, note, created_at, read}). Tested behaviorally;
// both notification bells render from these.

const KIND_LABEL = { published: 'Published', changes: 'Changes requested', rejected: 'Not published' };

export function notificationTitle(n) {
  if (n?.title) return n.title;
  return KIND_LABEL[n?.kind] || 'Contribution update';
}

export function notificationDetail(n) {
  if (!n) return '';
  const note = String(n.note || '').trim();
  if (n.kind === 'published') return 'Published to Samsung Internal';
  if (n.kind === 'changes') return note ? `Changes requested — ${note}` : 'Changes requested';
  if (n.kind === 'rejected') return note ? `Not published — ${note}` : 'Not published';
  return note;
}

export function notificationDestination(n) {
  const recordId = n?.record_id || '';
  if (n?.kind === 'published' && recordId) return `/samsung-news?focus=${encodeURIComponent(recordId)}`;
  if (recordId) return `/create?open=${encodeURIComponent(recordId)}`;
  return '/create';
}

export function unreadCount(items) {
  return (items || []).filter((n) => !n.read).length;
}


export function notificationKind(n) {
  switch (n?.kind) {
    case 'published': return {label:'Published', icon:'check2', tone:'published'};
    case 'changes': return {label:'Changes requested', icon:'note', tone:'changes'};
    case 'rejected': return {label:'Not published', icon:'error', tone:'rejected'};
    default: return {label:'Update', icon:'bell', tone:'neutral'};
  }
}
export function notificationTime(value, now = Date.now()) {
  if (!value) return '';
  const date = new Date(value);
  const stamp = date.getTime();
  if (!Number.isFinite(stamp)) return '';
  const elapsed = Math.max(0, now - stamp);
  if (elapsed < 60000) return 'Just now';
  if (elapsed < 3600000) return Math.floor(elapsed / 60000) + 'm ago';
  if (elapsed < 86400000) return Math.floor(elapsed / 3600000) + 'h ago';
  if (elapsed < 7 * 86400000) return Math.floor(elapsed / 86400000) + 'd ago';
  return new Intl.DateTimeFormat('en-IN', {dateStyle:'medium',timeZone:'Asia/Kolkata'}).format(date);
}
export function notificationRows(items, unreadOnly = false) {
  return (Array.isArray(items) ? items : []).filter(n=>n && n.id && (!unreadOnly || !n.read))
    .slice().sort((a,b)=>(Date.parse(b.created_at)||0)-(Date.parse(a.created_at)||0));
}
export function unreadNotificationIds(items) {
  return [...new Set(notificationRows(items,true).map(n=>String(n.id)))];
}
export function applyReadNotifications(items, ids) {
  const wanted = new Set(ids.map(String));
  return items.map(n=>wanted.has(String(n.id))?{...n,read:true}:n);
}
// Prefer below the trigger; flip upward when there is substantially more
// space above. Clamp horizontal placement and keep a viewport safety margin.
export function notificationPlacement(rect, width, height) {
  const margin=12, gap=8;
  const panelWidth=Math.max(0,Math.min(400,width-2*margin));
  const below=Math.max(0,height-rect.bottom-gap-margin);
  const above=Math.max(0,rect.top-gap-margin);
  const flip=below<300 && above>below;
  const maxHeight=Math.min(520,flip?above:below);
  const left=Math.max(margin,Math.min(rect.right-panelWidth,width-margin-panelWidth));
  return {left,width:panelWidth,maxHeight,
    ...(flip?{bottom:Math.max(margin,height-rect.top+gap)}:{top:Math.max(margin,rect.bottom+gap)})};
}
