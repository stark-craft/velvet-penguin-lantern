import test from 'node:test';
import assert from 'node:assert/strict';
import { filterSamsungArchive } from '../src/news-scrapper/internal/samsungInternalModel.js';

const stories = [
  { id: 'global', title: 'Galaxy launch', summary: 'A new device', category: 'Mobile', source: 'Samsung Newsroom' },
  { id: 'local', title: 'Campus opening', summary: 'Bengaluru welcomes engineers', category: 'People', source: 'Samsung India' },
  { id: 'inside', title: 'Meet the team', body: 'Research colleagues in Bengaluru', author: 'Mina', category: 'People' },
];
test('Samsung archive combines category and case-insensitive search without changing records', () => {
  assert.deepEqual(filterSamsungArchive(stories, { query: '  BENGALURU ', category: 'People' }).map(x => x.id), ['local', 'inside']);
  assert.deepEqual(filterSamsungArchive(stories, { query: 'Bengaluru', category: 'Mobile' }), []);
  assert.deepEqual(filterSamsungArchive(stories, { query: 'mina' }), [stories[2]]);
  assert.deepEqual(filterSamsungArchive(stories, { query: 'newsroom' }), [stories[0]]);
  assert.deepEqual(filterSamsungArchive(stories), stories);
  assert.equal(stories.length, 3);
});
test('Samsung archive supports empty channels and records without optional text', () => {
  assert.deepEqual(filterSamsungArchive([], { query: 'Samsung' }), []);
  assert.deepEqual(filterSamsungArchive([{ id: 'empty' }], { query: 'Samsung' }), []);
});

import { selectLeadershipSlides, buildSamparkSamsungModel } from '../src/sampark/samsung-news/samsungNewsModel.js';

test('SRI-D keeps the MD first, adds all published leaders and excludes non-leadership hero choices', () => {
  const leader = (id, title, day, extra = {}) => ({id, title, content_type: 'leadership',
    display_section: 'hero', status: 'published', published_at: '2026-12-'+day+'T00:00:00Z', ...extra});
  const md = leader('md', 'Vision from the MD', '10');
  const cto = leader('cto', 'Message from the CTO', '11');
  const other = leader('other', 'Message from another leader', '12');
  const archived = leader('archived', 'Old MD message', '09', {status:'archived'});
  const draft = leader('draft', 'Draft', '09', {status:'draft'});
  const story = leader('story', 'Story', '12', {content_type:'story'});
  const announcement = leader('announcement', 'Announcement', '12', {content_type:'announcement'});
  const srid = leader('srid', 'Other leader in archive', '12', {display_section:'srid'});
  const published = [other, cto, md, archived, draft, story, announcement, srid];
  assert.deepEqual(selectLeadershipSlides(published).map(row=>row.id), ['md','cto','other']);
  const model = buildSamparkSamsungModel({feed:{}, published});
  assert.deepEqual(model.internal.hero.map(row=>row.id), ['md','cto','other']);
  assert.deepEqual(new Set(model.internal.items.map(row=>row.id)), new Set(['story','announcement','srid']));
  assert.deepEqual(selectLeadershipSlides([cto,other]).map(row=>row.id), ['cto','other']);
  assert.deepEqual(buildSamparkSamsungModel({feed:{},published:[story,announcement]}).internal.hero, []);
  assert.equal(selectLeadershipSlides(Array.from({length:8},(_,i)=>leader('leader-'+i,'Leader '+i,'12'))).length,8);
});
