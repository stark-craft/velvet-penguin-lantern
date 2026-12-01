import test from 'node:test';
import assert from 'node:assert/strict';
import { beginReactionWrite, endReactionWrite, reactionReadTicket, reactionReadIsCurrent, reactionSnapshot, matchesReactionUpdate, withReactionSnapshot } from '../src/news-scrapper/utils/reactionSync.js';

test('a polling response that started before a vote cannot overwrite it', () => {
  const before = reactionReadTicket();
  assert.equal(reactionReadIsCurrent(before), true);
  beginReactionWrite();
  assert.equal(reactionReadTicket(), null);
  assert.equal(reactionReadIsCurrent(before), false);
  endReactionWrite();
  assert.equal(reactionReadIsCurrent(before), false);
  assert.equal(reactionReadIsCurrent(reactionReadTicket()), true);
});
test('concurrent writes keep reads blocked until both settle', () => {
  beginReactionWrite();
  beginReactionWrite();
  endReactionWrite();
  assert.equal(reactionReadTicket(), null);
  endReactionWrite();
  assert.equal(reactionReadIsCurrent(reactionReadTicket()), true);
});
test('shared links and canonical ids synchronize across surfaces', () => {
  const update = { article: { link: 'https://example.com/story' }, articleId: 'abc' };
  assert.equal(matchesReactionUpdate({ article_id: 'abc' }, update), true);
  assert.equal(matchesReactionUpdate({ canonical_link: 'https://example.com/story' }, update), true);
  assert.equal(matchesReactionUpdate({ canonical_link: 'https://example.com/other' }, update), false);
  assert.equal(matchesReactionUpdate(null, update), false);
});
test('reopening the original article uses the latest snapshot without mutating it', () => {
  const original = { title: 'News', reactions: { viewer_reaction: 'neutral' } };
  const snapshot = reactionSnapshot({ like_count: 1, dislike_count: 0, viewer_reaction: 'like' });
  assert.equal(withReactionSnapshot(original, snapshot).reactions.viewer_reaction, 'like');
  assert.equal(original.reactions.viewer_reaction, 'neutral');
  assert.equal(reactionSnapshot({ like_count: 0, dislike_count: 1, viewer_reaction: 'dislike' }).dislike_count, 1);
  assert.throws(() => reactionSnapshot({ status: 'success' }));
});
