import test from 'node:test';
import assert from 'node:assert/strict';
import { searchPresentationGroups, searchDateLabel, searchHighlightParts, searchDisplayKey } from '../src/sampark/shared/searchPresentation.js';
import { groupedByDate } from '../src/news-scrapper/utils/intelligence.js';

test('relevance mode preserves server ranking even across archive dates',()=>{
  const items=[{id:'best',date:'2026-11-20'},{id:'recent',date:'2026-12-01'},{id:'next',date:'2026-11-20'}];
  const groups=searchPresentationGroups(items,'relevance',groupedByDate);
  assert.deepEqual(groups.flatMap(g=>g.items.map(i=>i.id)),['best','recent','next']);
  assert.equal(groups[0].label,'');
});
test('newest mode keeps date groups and chronological order',()=>{
  const items=[{id:'old',date:'2026-11-20'},{id:'new',date:'2026-12-01'}];
  assert.deepEqual(searchPresentationGroups(items,'newest',groupedByDate).flatMap(g=>g.items.map(i=>i.id)),['new','old']);
});
test('highlight preserves original text and treats regex metacharacters literally',()=>{
  const parts=searchHighlightParts('C++ and c++ <script>','c++');
  assert.equal(parts.map(p=>p.text).join(''),'C++ and c++ <script>');
  assert.deepEqual(parts.filter(p=>p.match).map(p=>p.text),['C++','c++']);
  assert.equal(searchHighlightParts('news','.*').some(p=>p.match),false);
});
test('date labels reject invalid calendar dates',()=>{
  assert.equal(searchDateLabel('2026-02-30'),'');
  assert.equal(searchDateLabel('invalid'),'');
  assert.match(searchDateLabel('2026-12-01'),/2026/);
});
test('display key distinguishes query, filters and sort',()=>{
  assert.notEqual(searchDisplayKey('AI','','','','relevance'),searchDisplayKey('AI','','','Reuters','relevance'));
  assert.notEqual(searchDisplayKey('AI','','','','relevance'),searchDisplayKey('AI','','','','newest'));
});
