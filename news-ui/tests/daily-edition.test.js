import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=path=>readFileSync(new URL('../src/sampark/'+path,import.meta.url),'utf8');
test('Daily edition offers section controls and explicit follow explanations',()=>{
  const source=read('AdaptiveIntelligence.jsx');
  assert.match(source,/tax-edition-cover/);
  assert.match(source,/tax-edition-nav/);
  assert.match(source,/briefing_follow/);
  assert.match(source,/Because you follow:/);
  assert.match(source,/You follow this story/);
  assert.match(source,/onClick=\{\(\) => onOpen\(item\)\}/);
});
test('Following refreshes the edition without replacing loaded feed pages',()=>{
  const page=read('SamparkForYou.jsx');
  assert.match(page,/refreshDaily/);
  assert.match(page,/daily_intelligence: result\.daily_intelligence/);
  assert.match(page,/onFollowing=\{openFollowing\}/);
  assert.match(page,/await saveArticleForLater\(item\);\s*if \(status\?\.adaptive_enabled\) refreshDaily\(\)/);
});
