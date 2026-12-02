import test from 'node:test';
import assert from 'node:assert/strict';
import { ActiveTime, activitySurface } from '../src/sampark/shared/activeTime.js';

function model() {
  const rows = [];
  const clock = new ActiveTime({ now: 0, surface: 'for_you', foreground: true, emit: row => rows.push(row) });
  return { clock, rows };
}
const total = (rows, state) => rows.filter(row => row.state === state)
  .reduce((sum, row) => sum + row.end_ms - row.start_ms, 0);

test('foreground only, idle cutoff and resume', () => {
  const { clock, rows } = model();
  for (let t = 15000; t <= 75000; t += 15000) clock.sample(t);
  assert.equal(total(rows, 'active'), 60000);
  assert.equal(total(rows, 'idle'), 15000);
  clock.interact(78000);
  clock.sample(80000);
  assert.equal(total(rows, 'active'), 62000);
  assert.equal(total(rows, 'idle'), 18000);
  clock.setForeground(82000, false);
  clock.sample(95000);
  assert.equal(total(rows, 'active'), 64000);
  clock.setForeground(96000, true);
  clock.sample(100000);
  assert.equal(total(rows, 'active'), 68000);
});

test('workspace and dossier boundaries do not double count', () => {
  const { clock, rows } = model();
  clock.setContext(4000, 'for_you', { article_id: 'a', title: 'News' });
  clock.setContext(9000, 'for_you', null);
  clock.setContext(12000, 'research', { article_id: 'b' });
  clock.sample(15000);
  assert.deepEqual(rows.map(row => [row.surface, row.article_id, row.end_ms-row.start_ms]),
    [['for_you', undefined, 4000], ['for_you', 'a', 5000], ['for_you', undefined, 3000], ['research', 'b', 3000]]);
});

test('suspend and unknown routes do not invent time', () => {
  const { clock, rows } = model();
  clock.sample(50000);
  assert.equal(rows.length, 0);
  clock.setContext(55000, '', null);
  clock.sample(60000);
  assert.equal(total(rows, 'active'), 5000);
  assert.equal(activitySurface('/all-news'), 'all_news');
  assert.equal(activitySurface('/unknown'), '');
  assert.equal(activitySurface('/constructor'), '');
});
