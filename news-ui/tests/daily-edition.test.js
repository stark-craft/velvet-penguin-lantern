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


test('expanded bulletin preserves the cover and uses text rows with dossier actions',()=>{
  const source=read('AdaptiveIntelligence.jsx');
  const page=read('SamparkForYou.jsx');
  const bulletin=source.split('function EditionBulletin')[1].split('const editionItemId')[0];
  assert.match(source,/tax-edition-cover/);
  assert.match(bulletin,/tax-bulletin-row/);
  assert.match(bulletin,/View dossier/);
  assert.doesNotMatch(bulletin,/CardVisual|briefing_read_state/);
  assert.match(page,/tax-fy-activity-strip/);
  assert.ok(page.indexOf('className="tax-fy-activity-strip"') < page.indexOf('<DailyIntelligence edition='));
  assert.equal((page.match(/className="tax-fy-metric"/g)||[]).length,2);
  assert.doesNotMatch(page,/Active Days|sampark-metrics-grid/);
});
test('opened markers are text in the news card footers',()=>{
  const page=read('SamparkForYou.jsx');
  assert.equal((page.match(/className="tax-fy-opened"/g)||[]).length,2);
  assert.match(page,/item.viewer_opened === true \|\| reviewed.has/);
  assert.match(page,/if \(shouldRecordPassive\(\)\) \{\s*setReviewed/);
  assert.doesNotMatch(read('all-news/NewsCard.jsx'),/tax-fy-opened/);
});
