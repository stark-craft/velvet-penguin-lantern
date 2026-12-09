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

test('onboarding rows grow with full headlines and use the shared research identity',()=>{
  const adaptive=read('AdaptiveIntelligence.jsx');
  const css=read('adaptive-intelligence.css');
  assert.match(adaptive,/<ResearchArtifactIdentity kind=\{item\.content_type\}/);
  assert.match(read('research/ResearchArtifactCard.jsx'),/<ResearchArtifactIdentity kind=\{kind\}/);
  assert.match(css,/grid-auto-rows:max-content/);
  assert.match(css,/overflow-y:auto/);
  assert.match(css,/-webkit-line-clamp:unset/);
  assert.match(adaptive,/selectionRef\.current\.scrollTop = 0/);
});
test('ordinary image-less news uses a newspaper icon rather than settings',()=>{
  const visual=read('shared/CardVisual.jsx');
  assert.doesNotMatch(visual,/\['settings',/);
  assert.match(visual,/\? 'newspaper' : typeIcon/);
  assert.match(read('../news-scrapper/components/Icon.jsx'),/newspaper:/);
});

test('For You artwork is the canonical cover across TechAXis research surfaces',()=>{
  const visual=read('shared/CardVisual.jsx');
  assert.match(visual,/export function ResearchArtwork/);
  assert.match(visual,/<CardVisual kind=\{type\} label=\{!compact\}/);
  assert.match(visual,/technology: \['radar'/);
  assert.match(visual,/social: \['globe'/);
  assert.match(read('AdaptiveIntelligence.jsx'),/<ResearchArtwork kind=\{item.content_type\}/);
  assert.match(read('research/ResearchArtifactCard.jsx'),/<ResearchArtwork kind=\{kind\}/);
  assert.match(read('research/ResearchArtifactDetail.jsx'),/<ResearchArtwork kind=\{kind\} compact/);
  const research=read('SamparkResearch.jsx');
  assert.match(research,/<ResearchArtwork kind=\{item.kind\} compact/);
  assert.match(research,/<ResearchArtwork kind=\{it.kind\} compact/);
  assert.match(research,/<ResearchArtwork kind="technology" compact/);
});

test('research artwork uses a single visual root and critical artwork has a local fallback',()=>{
  const visual=read('shared/CardVisual.jsx');
  const css=read('shared/cardVisual.css');
  assert.match(visual,/return <CardVisual kind=\{type\} label=\{!compact\} source=\{provider\}/);
  assert.doesNotMatch(visual,/return <span className=\{'tax-research-artwork '/);
  assert.match(visual,/researchRoot = research \? \{ position: 'relative', display: 'block', minHeight: 64/);
  assert.match(visual,/style=\{researchArt\}/);
  assert.match(visual,/style=\{researchIcon\}/);
  assert.match(css,/\.tax-adaptive-research-media > \.tax-card-visual\.tax-research-artwork/);
});

test('news fallback artwork shows a category and respects the stored category before the headline',()=>{
  const visual=read('shared/CardVisual.jsx');
  assert.match(visual,/worldFromText\(item\?\.category\) \|\| worldFromText\(item\?\.vertical\) \|\| worldFromText\(item\?\.title\)/);
  assert.match(visual,/const showLabel = label \|\| \(newsArtwork && !compact\)/);
  assert.match(visual,/newsCategoryLabel\(item\)/);
  assert.match(read('shared/newsMetadata.js'),/General Intelligence/);
  assert.match(visual,/\{showLabel && <span className="tax-card-art-label"/);
  assert.match(visual,/onLoad=\{\(\) => setLoaded\(true\)\}/);
  const css=read('shared/cardVisual.css');
  assert.match(css,/\.is-news-art:has\(> img\.tax-card-photo\[data-loaded="true"\]\) > \.tax-card-art \{ visibility:hidden; \}/);
});
test('TechAXis news dossiers reuse CardVisual and preserve legacy and document variants',()=>{
  const modal=read('../news-scrapper/components/modals/ArticleModal.jsx');
  assert.match(modal,/isForYou \|\| isAllBriefings \? <CardVisual item=\{item\} eager className="dossier-hero tax-dossier-visual/);
  assert.match(modal,/: <SignalVisual item=\{item\}/);
  const dossier=read('shared/SamparkArticleDossier.jsx');
  assert.match(dossier,/<CardVisual item=\{item\} image=\{view.image\} eager fit="contain"/);
  assert.doesNotMatch(dossier,/sampark-dossier-media is-placeholder/);
  assert.match(read('shared/cardVisual.css'),/\.dossier--for-you \.dossier-hero\.tax-dossier-visual:not\(:has\(> img\.tax-card-photo\)\)/);
});

test('category labels share a single source and numeric coverage is not repeated on card images',()=>{
  const visual=read('shared/CardVisual.jsx');
  assert.match(visual,/newsArtwork \? \(categoryLabel \|\| newsCategoryLabel\(item\)\) : title/);
  for (const path of ['SamparkForYou.jsx','all-news/NewsCard.jsx','all-news/FeaturedCarousel.jsx','samsung-news/SamsungChannelContent.jsx']) assert.match(read(path),/newsCategoryLabel\(item\)/);
  for (const path of ['all-news/NewsCard.jsx','all-news/FeaturedCarousel.jsx','samsung-news/SamsungChannelContent.jsx']) assert.doesNotMatch(read(path),/\{(?:count|sourceCount)\} Source/);
  assert.match(read('../news-scrapper/components/modals/ArticleModal.jsx'),/Source Coverage \(\$\{coverageCount\}\)/);
  assert.match(read('shared/SamparkArticleDossier.jsx'),/Source Coverage \(\{view.sourceCount\}\)/);
  assert.doesNotMatch(read('shared/dossierModel.js'),/\$\{sourceCount\} source/);
});

test('news fallback art hides duplicate tags only when no successfully loaded photo exists',()=>{
  const css=read('shared/cardVisual.css');
  const visual=read('shared/CardVisual.jsx');
  assert.match(visual,/has-category-art/);
  assert.match(visual,/newsArtworkPalette\(paletteIndex, defaultPalette\)/);
  assert.match(css,/has-category-art\):not\(:has\([^\n]+data-loaded="true"/);
  assert.match(css,/\.tax-news-category-tag/);
  assert.match(css,/\.research-tag/);
  assert.doesNotMatch(read('all-news/NewsCard.jsx'),/Multiple sources/);
  assert.doesNotMatch(read('all-news/LatestNews.jsx'),/tsan-important-icon/);
  for (const path of ['all-news/DayWiseNews.jsx','all-news/LatestNews.jsx','all-news/FeaturedCarousel.jsx','SamparkForYou.jsx','samsung-news/SamsungChannelContent.jsx']) assert.match(read(path),/paletteIndex=\{/);
});
test('briefing archives filter before applying the display limit',()=>{
  const history=read('SamparkHistory.jsx');
  assert.match(history,/filterArchiveRegion\(items, regionFilter\)/);
  assert.match(history,/filteredItems\.slice\(0, visibleCount\)/);
  assert.match(history,/Filter briefing archive by region/);
});
