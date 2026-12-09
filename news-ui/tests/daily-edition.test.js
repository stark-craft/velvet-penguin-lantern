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

test('edition closes by unmounting the reader independently of stylesheet state',()=>{
  const source=read('AdaptiveIntelligence.jsx');
  const css=read('daily-intelligence.css');
  assert.match(source,/\{expanded && <div id="tax-edition-reader" className="tax-edition-reader">/);
  assert.match(source,/function closeEdition\(\) \{\s*setExpanded\(false\)/);
  assert.match(source,/onClick=\{closeEdition\}/);
  assert.match(source,/if\(expanded\)closeEdition\(\);else toggle\(\)/);
  assert.doesNotMatch(source,/tax-edition-reveal|readerRef\.current\.inert/);
  assert.doesNotMatch(css,/tax-edition-reveal|grid-template-rows:0fr|overflow:clip|position:sticky/);
});
test('safe edition polish retains real explored progress without altering card geometry',()=>{
  const source=read('AdaptiveIntelligence.jsx');
  const css=read('daily-intelligence.css');
  assert.match(source,/role="progressbar"/);
  assert.match(source,/briefing_read_state === 'recorded' \|\| openedIds.has/);
  assert.match(source,/onOpen=\{openStory\}/);
  assert.match(css,/prefers-reduced-motion:reduce/);
  const polish=css.split('/* Safe Daily Intelligence details only.')[1];
  assert.ok(polish);
  assert.doesNotMatch(polish,/tax-card-visual|tax-research-artwork|tax-adaptive-research|grid-template|overflow:visible/);
});

test('compact daily summary is text-first with an independent disclosure and dossier action',()=>{
  const page=read('SamparkForYou.jsx');
  const summary=read('DailySummary.jsx');
  assert.match(page,/<DailySummary edition=/);
  assert.doesNotMatch(page,/<DailyIntelligence|Active Days|sampark-metrics-grid/);
  assert.ok(page.indexOf('className="tax-compact-activity"') < page.indexOf('<DailySummary edition='));
  assert.match(summary,/useState\(false\)/);
  assert.match(summary,/\{expanded && <div className="tax-daily-summary-body"/);
  assert.match(summary,/Top news for you/);
  assert.match(summary,/Beyond your interests/);
  assert.match(summary,/Stories you follow/);
  assert.match(summary,/View dossier/);
  assert.doesNotMatch(summary,/CardVisual|briefing_read_state|viewer_read|progressbar/);
});
test('read badges appear on For You cards only after a qualifying signal',()=>{
  const page=read('SamparkForYou.jsx');
  assert.match(page,/item.viewer_read === true \|\| reviewed.has/);
  assert.match(page,/activeMs >= 5000/);
  assert.match(page,/if \(didRecord\) \{\s*record\('dossier_dwell'/);
  assert.match(page,/record\('source_open', item/);
  assert.equal((page.match(/className="tax-for-you-read"/g)||[]).length,2);
  assert.doesNotMatch(read('all-news/NewsCard.jsx'),/tax-for-you-read/);
});
