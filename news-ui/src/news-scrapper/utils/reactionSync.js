// Only browser-local synchronization metadata; no persisted personal data.
export const REACTION_UPDATED = 'sense-reaction-updated';
let revision = 0;
let pending = 0;

export function beginReactionWrite() {
  pending += 1;
  revision += 1;
}
export function endReactionWrite() {
  pending = Math.max(0, pending - 1);
  revision += 1;
}
export function reactionReadTicket() {
  return pending ? null : revision;
}
export function reactionReadIsCurrent(ticket) {
  return ticket !== null && pending === 0 && ticket === revision;
}

export function reactionSnapshot(value) {
  if (!value || !['like', 'dislike', 'neutral'].includes(value.viewer_reaction)
    || !Number.isFinite(Number(value.like_count)) || !Number.isFinite(Number(value.dislike_count))
    || value.like_count == null || value.dislike_count == null) {
    throw new Error('The server did not return a valid reaction snapshot.');
  }
  return {
    like_count: Math.max(0, Number(value.like_count)),
    dislike_count: Math.max(0, Number(value.dislike_count)),
    viewer_reaction: value.viewer_reaction,
  };
}

function aliases(item) {
  if (!item) return [];
  const values = [item.article_id, item.article_key, item.canonical_link, item.link, item.url];
  // A title is only a fallback when no stable reference exists.
  if (!values.some(Boolean)) values.push(item.id || item.title);
  return [...new Set(values.filter(Boolean).map(value => String(value).trim().toLowerCase()))];
}

export function matchesReactionUpdate(item, update) {
  if (!item || !update) return false;
  const ids = new Set([...aliases(update.article), ...aliases({ article_id: update.articleId })]);
  return aliases(item).some(id => ids.has(id));
}

export function publishReactionUpdate(article, result) {
  const snapshot = reactionSnapshot(result);
  if (typeof window !== 'undefined' && typeof CustomEvent !== 'undefined') {
    window.dispatchEvent(new CustomEvent(REACTION_UPDATED, {
      detail: { article, articleId: result.article_id, snapshot },
    }));
  }
  return snapshot;
}

export function withReactionSnapshot(item, snapshot) {
  return item && snapshot ? { ...item, reactions: snapshot } : item;
}
