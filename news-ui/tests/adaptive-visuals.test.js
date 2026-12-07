import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const read = path => readFileSync(new URL('../src/sampark/'+path,import.meta.url),'utf8');
test('research cards and daily briefing use local dossier callback instead of a route link',()=>{
  const adaptive=read('AdaptiveIntelligence.jsx');
  assert.doesNotMatch(adaptive,/researchPath|<Link\b/);
  assert.match(adaptive,/onOpen\?\.\(item\)/);
  assert.match(adaptive,/onClick=\{\(\) => onOpen\(item\)\}/);
  const page=read('SamparkForYou.jsx');
  assert.match(page,/if \(isResearch\(item\)\) \{ setOpenResearch\(item\); return; \}/);
  assert.match(page,/<ForYouResearchDossier/);
  const dossier=read('research/ForYouResearchDossier.jsx');
  assert.match(dossier,/<ResearchArtifactDetail/);
  assert.match(dossier,/<ResearchHuggingFaceNotice/);
  assert.match(dossier,/controller\.abort\(\)/);
});
test('primary editorial cards share local art with broken-image fallback',()=>{
  for(const path of ['SamparkForYou.jsx','AdaptiveIntelligence.jsx','all-news/NewsCard.jsx','all-news/FeaturedCarousel.jsx','samsung-news/SamsungChannelContent.jsx','samsung-news/SriDDocumentCard.jsx','samsung-news/LeadershipMessageHero.jsx']) assert.match(read(path),/<CardVisual\b/);
  const visual=read('shared/CardVisual.jsx');
  assert.match(visual,/onError=\{\(\) => setFailed\(true\)\}/);
  assert.match(visual,/<ImageLayer key=\{src\}/);
  assert.match(visual,/tax-card-art/);
});
test('story onboarding has visible title and dedicated editorial copy',()=>{
  const adaptive=read('AdaptiveIntelligence.jsx');
  assert.match(adaptive,/tax-adaptive-choice-copy/);
  assert.match(adaptive,/<strong>\{item\.title\}<\/strong>/);
  assert.match(adaptive,/diverseStories/);
});
