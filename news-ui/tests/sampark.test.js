import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const read = (file) => readFileSync(new URL(file, import.meta.url), 'utf8');

test('Sampark remains an independent frontend entry with persisted theme preference', () => {
  const entry = read('../src/sampark/main.jsx');
  assert.match(read('../vite.config.js'), /sampark\/index\.html/);
  assert.match(entry, /basename="\/sampark"/);
  assert.match(entry, /applySamparkTheme|theme\.js/);
  assert.match(read('../src/sampark/theme.js'), /sampark-theme/);
  assert.match(read('../src/sampark/theme.js'), /dark/);
  assert.doesNotMatch(read('../src/main.jsx'), /sampark/);
  assert.doesNotMatch(entry, /GuidePetProvider/);
  assert.match(entry, /index\.css|ui-polish\.css/);
  assert.match(read('../sampark/index.html'), /data-theme="light"/);
});

test('Sampark first milestone contains only the signed-off structural shell', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  // Sampark supplies the surrounding portal chrome; TechScout starts at its own header.
  assert.doesNotMatch(app, /sampark-header|sampark-nav/);
  assert.match(app, /techscout-header/);
  assert.match(app, /Search Technologies News/);
  assert.match(app, /Your Personalized Technology briefing/);
  assert.match(app, /main-card-container/);
  assert.match(app, /For You/);
  assert.match(app, /All News/);
  assert.match(app, /Research/);
  assert.match(app, /Samsung News/);
  assert.match(app, /SamparkAllNews|AllNewsStructure/);
  assert.match(app, /SamparkResearch|ResearchStructure/);
  assert.match(app, /SamparkSamsungNews|SamsungStructure/);
  // Final surfaces replace lightweight shell regions with real implementations
  assert.match(app, /SamparkForYou/);
  // Corporate nav preserves visual order without fake href="#" routes
  assert.doesNotMatch(app, /href="#"/);
});

test('Sampark shell mounts only allowed Search/Settings integrations and viewer APIs, not original presentation components', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /SamparkSearchResults/);
  assert.match(app, /SamparkSettingsModal/);
  assert.match(app, /SamparkForYou/);
  assert.match(app, /SamparkAllNews/);
  assert.match(app, /SamparkResearch/);
  assert.match(app, /SamparkSamsungNews/);
  assert.match(app, /SamparkCreate/);
  assert.match(app, /getViewerProfile/);
  assert.match(app, /getAccessCapabilities/);
  assert.match(app, /getRecommendationStatus/);
  assert.match(app, /useLanguage/);
  assert.match(app, /searchExtractedIntelligence|readSamparkSettings/);
  assert.doesNotMatch(app, /ForYouScreen|FeedScreen|SamsungNewsScreen|ArchiveSearchScreen/);
  assert.doesNotMatch(app, /SamparkForYouView|SamparkBriefingView/);
  assert.doesNotMatch(app, /UserProfileModal|ArticleModal|Dossier/);
  assert.doesNotMatch(app, /TopBar|theme-toggle|setTheme/);
  assert.doesNotMatch(app, /fetch\(|https?:\/\//);
  // Final surfaces replace lightweight shell placeholders with real implementations
  assert.match(read('../src/sampark/all-news/AllNewsPage.jsx'), /getSharedBriefing|getLatestBriefing|useBriefingFeed/);
  assert.match(read('../src/sampark/all-news/data/useBriefingFeed.js'), /getSharedBriefing|getLatestBriefing/);
  assert.match(read('../src/sampark/SamparkResearch.jsx') + read('../src/sampark/research/ResearchArchiveSearch.jsx'), /searchExtractedIntelligence/);
  assert.match(read('../src/sampark/samsung-news/SamsungNewsPage.jsx'), /getSamsungInternalFeedPage|getPublishedInternalContent/);
  assert.match(read('../src/sampark/SamparkCreate.jsx'), /createContributionDraft|submitContributionDraft/);
  assert.match(read('../src/sampark/SamparkSearchResults.jsx'), /searchExtractedIntelligence/);
  assert.match(read('../src/sampark/SamparkSearchResults.jsx'), /groupedByDate/);
  assert.match(read('../src/sampark/SamparkSettingsModal.jsx'), /updateViewerProfile|pauseViewerPersonalization/);
});

test('Sampark For You uses real recommendation APIs and Sampark-native presentation', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /SamparkForYou/);
  assert.doesNotMatch(app, /ForYouScreen/);
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  assert.match(forYou, /getForYou/);
  assert.match(forYou, /getViewerPreferences/);
  assert.match(forYou, /getRecommendationStatus/);
  assert.match(forYou, /getViewerSaved/);
  assert.match(forYou, /getViewerReactions/);
  assert.match(forYou, /hideArticleForViewer|saveArticleForLater|removeSavedArticle|setViewerReaction/);
  assert.match(forYou, /completeViewerPreferences/);
  assert.match(forYou, /articleKey|reactionIdentity/);
  assert.match(forYou, /normalizeList/);
  assert.match(forYou, /sampark-preferences-bar|sampark-metrics-grid|sampark-foryou-grid|sampark-news-card/);
  assert.match(forYou, /SamparkPreferencesModal|SamparkArticleDossier|SamparkForYouCard/);
  assert.match(forYou, /fy-card-full|card-overlay-full|ForYouCardMenu|cn-action-popup/);
  assert.match(forYou, /SamparkMoreForYouCard|more-foryou-grid/);
  assert.match(read('../src/sampark/shared/SamparkArticleDossier.jsx'), /object-fit|sampark-dossier-img/);
  assert.doesNotMatch(forYou, /ForYouScreen|presentation="sampark"/);
  assert.doesNotMatch(forYou, /fetch\(|https?:\/\/|127\.0\.0\.1/);
  assert.match(read('../src/sampark/sampark.css'), /sampark-for-you-page|sampark-foryou-grid|sampark-metrics-grid/);
  assert.match(read('../src/sampark/sampark.css'), /fy-card-img[\s\S]*object-fit:\s*cover/);
  assert.match(read('../src/sampark/sampark.css'), /sampark-dossier-img[\s\S]*object-fit:\s*contain/);
  assert.match(forYou, /onWhyThisStory|handleWhyOpen/);
});

test('Sampark For You featured layout is five-card composition and feed beyond five is preserved with pagination', () => {
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  const css = read('../src/sampark/sampark.css');
  // Five is a layout number for the first composition
  assert.match(forYou, /featured\s*=\s*items\.slice\(0,\s*5\)/);
  assert.match(forYou, /remaining\s*=\s*items\.slice\(5\)/);
  // No hard cap that discards beyond five
  assert.doesNotMatch(forYou, /items\.slice\(0,\s*[45]\)[\s\S]*return[\s\S]*stories\.length.*only 5/i);
  assert.match(forYou, /sampark-foryou-grid/);
  assert.match(forYou, /sampark-news-card-small-grid/);
  assert.match(css, /sampark-foryou-grid[\s\S]*1\.26fr 1\.1fr/);
  assert.match(css, /sampark-news-card-small-grid[\s\S]*repeat\(2/);
  assert.match(css, /fy-card-large[\s\S]*min-height:\s*527px/);
  assert.match(css, /sampark-metrics-grid[\s\S]*repeat\(4/);
  // Remaining feed is rendered and pagination is preserved
  assert.match(forYou, /sampark-for-you-remaining|sampark-for-you-more-grid|more-foryou-grid|More For You/);
  assert.match(forYou, /feed\?.cursor|loadMore|getForYou\(\{ cursor/);
  assert.match(forYou, /Load more|feed\.total/);
  // Editorial overlay contract: cover (edge-to-edge), never contain/letterbox
  assert.match(css, /fy-card-img[\s\S]*object-fit:\s*cover/);
  assert.match(css, /\.sampark-dossier-img[\s\S]*object-fit:\s*contain/);
  assert.doesNotMatch(forYou, /sampark-card-media-sm|sampark-card-img-placeholder/);
});

test('Sampark preferences wizard is three-step and Skip preserves automatic personalization', () => {
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  assert.match(forYou, /01.*Intelligence beats|What deserves your attention/);
  assert.match(forYou, /02.*Work outcomes|What makes a signal useful/);
  assert.match(forYou, /03.*Evidence mix|Where should your signal come from/);
  assert.match(forYou, /topics.*3.*5|minimum.*3.*maximum.*5/);
  assert.match(forYou, /source_families/);
  assert.match(forYou, /Skip.*starter mix|handleSkip|Use a balanced starter mix/);
  assert.match(forYou, /completeViewerPreferences/);
  assert.match(forYou, /sampark-prefs-progress|sampark-prefs-chip|sampark-prefs-wizard/);
});

test('Sampark preferences modal respects Rules of Hooks', () => {
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  // useMemo must appear before early return in SamparkPreferencesModal
  const modalSection = forYou.slice(forYou.indexOf('function SamparkPreferencesModal'));
  const memoIndex = modalSection.indexOf('useMemo');
  const returnIndex = modalSection.indexOf('if (!open) return null');
  assert.ok(memoIndex !== -1 && returnIndex !== -1 && memoIndex < returnIndex, 'useMemo must be before early return');
});

test('Sampark Following is within For You and uses real persisted threads', () => {
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  assert.match(forYou, /getFollowingThreads/);
  assert.match(forYou, /SamparkFollowingModal/);
  assert.match(forYou, /sampark-following-modal|sampark-thread/);
  assert.match(forYou, /Following.*savedKeys\.size|Following.*pill/);
  assert.match(forYou, /removeSavedArticle/);
  assert.doesNotMatch(read('../src/sampark/SamparkApp.jsx'), /FollowingScreen|getFollowingThreads/);
  assert.doesNotMatch(forYou, /fetch\(|localStorage.*following/i);
  assert.match(read('../src/sampark/sampark.css'), /sampark-following-modal|sampark-thread/);
});

test('Sampark viewing behavior feeds existing recommendation learning pipeline', () => {
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  assert.match(forYou, /useRecommendationEvents/);
  assert.match(forYou, /record\('dossier_open'/);
  assert.match(forYou, /record\('dossier_dwell'/);
  assert.match(forYou, />=\s*5000/);
  assert.match(forYou, /record\('source_open'/);
  assert.match(forYou, /record\('why_this_story_open'/);
  assert.match(forYou, /record\(.*hide/);
  assert.doesNotMatch(forYou, /record\(.*\bsave\b.*\)/);
  assert.doesNotMatch(forYou, /record\(.*unsave/);
  assert.match(forYou, /saveArticleForLater|removeSavedArticle/);
  assert.match(forYou, /flush\(\)|flush\(\{ keepalive/);
  assert.doesNotMatch(forYou, /second.*event.*pipeline|custom.*recommendation/i);
  assert.match(forYou, /feed\?\.feed_request_id/);
  assert.match(forYou, /useRecommendationEvents\(/);
});

test('Viewer/browser identity is cookie-primary and same-IP browsers remain isolated', () => {
  const identity = read('../../news_scrapper/recommendation/identity.py');
  assert.match(identity, /COOKIE_NAME.*techscout_viewer/);
  assert.match(identity, /def viewer_key/);
  assert.match(identity, /hmac/);
  assert.match(identity, /bind_viewer_request/);
  const hiddenApp = read('../../news_scrapper/application.py');
  assert.match(hiddenApp, /def get_viewer_hidden_items[\s\S]*claim_legacy_private_bucket/);
  assert.match(hiddenApp, /hide_for_current_viewer[\s\S]*claim_legacy_private_bucket/);
  assert.match(hiddenApp, /get_private_viewer_key/);
  // Ensure the hidden getter no longer directly uses IP hash without claim
  const hiddenSnippet = hiddenApp.slice(hiddenApp.indexOf('def get_viewer_hidden_items'), hiddenApp.indexOf('def get_viewer_hidden_items') + 500);
  assert.doesNotMatch(hiddenSnippet, /viewer_key = get_viewer_key\(get_client_ip/);
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  assert.doesNotMatch(forYou, /get_client_ip|fingerprint.*primary.*viewer_key/i);
});

test('Sampark header, auth and settings remain standalone and SSO-ready without portal chrome', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /techscout-header/);
  assert.doesNotMatch(app, /sampark-header|sampark-nav|Sampark corporate/);
  assert.match(app, /SamparkLogin/);
  assert.match(app, /path="\/login"/);
  assert.match(app, /Search Technologies News/);
  assert.match(app, /lang-btn/);
  // Corporate visual order preserved without fake href="#" jumps
  assert.doesNotMatch(app, /href="#"/);
  // Create News lives in the TechScout utility header, not as a fifth product tab
  assert.match(app, /create-news-btn/);
  assert.match(app, /Create News/);
  assert.match(app, /navigate\(['"]\/create['"]/);
  assert.doesNotMatch(app, />Create<\/NavLink>/);
  const login = read('../src/sampark/SamparkLogin.jsx');
  assert.match(login, /useSamparkAuth|login\(role/);
  assert.match(login, /Access TechAXis|Samsung Sampark SSO will be used/);
  assert.doesNotMatch(login, /localStorage.*key|localStorage.*token/i);
  assert.doesNotMatch(login, /\?user=|X-User-ID/);
  const auth = read('../src/sampark/auth/SamparkAuthContext.jsx');
  assert.match(auth, /getAccessCapabilities|getViewerProfile|unlockCapabilitySession|logoutCapabilitySession/);
  assert.match(auth, /ssoMode.*false|samparkPrincipal/);
  assert.match(auth, /useSamparkAuth/);
  const settings = read('../src/sampark/SamparkSettingsModal.jsx');
  assert.match(settings, /updateViewerProfile/);
  assert.match(settings, /pauseViewerPersonalization/);
  assert.match(settings, /SAMPARK_SETTINGS_KEY/);
  assert.doesNotMatch(settings, /fetch\(.*\/access-control.*key.*localStorage/i);
  const handoff = read('../../SAMPARK_SSO_INTEGRATION.md');
  assert.match(handoff, /Current State/);
  assert.match(handoff, /Final Sampark Goal/);
  assert.match(handoff, /TBD/);
  assert.match(handoff, /Integration Boundary/);
  assert.match(handoff, /Security Requirements/);
  assert.match(handoff, /Never trust.*frontend/i);
});

test('Sampark structural routes stay inside the separate entry', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  for (const route of ['/for-you', '/all-news', '/research', '/samsung-news']) {
    assert.match(app, new RegExp(`path="${route}"`));
  }
  assert.match(app, /path="\/search"/);
  assert.match(app, /Navigate replace to="\/for-you"/);
  assert.match(app, /Navigate replace to="\/all-news"/);
  assert.match(app, /Navigate replace to="\/samsung-news"/);
});

test('Original NewsScrapper screens remain presentation-agnostic and Sampark owns its presentation', () => {
  assert.doesNotMatch(read('../src/news-scrapper/for-you/ForYouScreen.jsx'), /presentation.*sampark|SamparkForYouView/);
  assert.doesNotMatch(read('../src/news-scrapper/screens/FeedScreen.jsx'), /presentation.*sampark|SamparkBriefingView/);
  assert.doesNotMatch(read('../src/sampark/SamparkApp.jsx'), /presentation="sampark"/);
});

test('Sampark secondary workspaces are Sampark-native under /sampark with real APIs and no old UI leakage', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  for (const route of ['/following', '/hidden', '/history', '/voc', '/review', '/approved', '/gatekeeper', '/sources', '/scheduler', '/analytics', '/access']) {
    assert.match(app, new RegExp(`path="${route}"`));
  }
  assert.match(app, /SamparkFollowing|SamparkHidden|SamparkHistory|SamparkVoc/);
  assert.match(app, /SamparkReview|SamparkApproved|SamparkGatekeeper/);
  assert.doesNotMatch(app, /href="\/rejected"|href="\/history"|href="\/voc"[^"]/);
  const settings = read('../src/sampark/SamparkSettingsModal.jsx');
  assert.match(settings, /to="\/following"/);
  assert.match(settings, /to="\/hidden"/);
  assert.doesNotMatch(settings, /href="\/rejected"/);
  const following = read('../src/sampark/SamparkFollowing.jsx');
  assert.match(following, /getFollowingThreads/);
  assert.doesNotMatch(following, /ForYouScreen|FeedScreen/);
  const hidden = read('../src/sampark/SamparkHidden.jsx');
  assert.match(hidden, /getViewerHidden|restoreArticleForViewer/);
  const history = read('../src/sampark/SamparkHistory.jsx');
  assert.match(history, /getHistoryList/);
  const voc = read('../src/sampark/SamparkVoc.jsx');
  assert.match(voc, /Voice of Customer|getTrendsAccess|\/voc/);
  const shell = read('../src/sampark/shared/SamparkWorkspaceShell.jsx');
  assert.match(shell, /WorkspaceHeader|WorkspaceEmpty|WorkspaceLoading/);
  const css = read('../src/sampark/sampark.css');
  assert.match(css, /sampark-workspace/);
  const doc = read('../../SAMPARK_WORKSPACES.md');
  assert.match(doc, /Saved & Following[\s\S]*\/sampark\/following/);
});

test('Sampark fresh viewer onboarding, search isolation, privacy and persistent activity', () => {
  const forYou = read('../src/sampark/SamparkForYou.jsx');
  assert.match(forYou, /completed_at[\s\S]*setPrefsOpen/);
  assert.match(forYou, /getViewerActivitySummary/);
  assert.match(forYou, /loadActivity/);
  assert.match(forYou, /shouldRecordPassive/);
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /getNamespacedHistoryKey/);
  assert.match(app, /readSearchHistoryForViewer/);
  assert.match(app, /SEARCH_HISTORY_KEY/);
  const api = read('../src/news-scrapper/api.js');
  assert.match(api, /getViewerActivitySummary/);
  const router = read('../../news_scrapper/recommendation/router.py');
  assert.match(router, /def activity_summary/);
  assert.match(router, /_validated_timezone/);
  assert.match(router, /news_read/);
  assert.match(router, /likes/);
  assert.match(forYou, /activity\.news_read\.today/);
});

test('Sampark All News is functional with real briefing APIs and Sampark-native presentation', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /path="\/all-news"/);
  assert.match(app, /AllNewsPage|SamparkAllNews/);
  const allNewsPage = read('../src/sampark/all-news/AllNewsPage.jsx');
  const allNewsModel = read('../src/sampark/all-news/allNewsModel.js');
  const useFeed = read('../src/sampark/all-news/data/useBriefingFeed.js');
  assert.match(allNewsPage, /getSharedBriefing|getLatestBriefing|useBriefingFeed/);
  assert.match(useFeed, /getSharedBriefing|getLatestBriefing/);
  assert.match(allNewsModel, /selectFeatured|selectAllNewsRail|selectLatestToday|deriveFilterOptions/);
  assert.match(allNewsPage, /CategoryTabs|FeaturedCarousel|AllNewsRail|LatestNews|FilterPanel|DayWiseNews/);
  assert.match(allNewsPage, /tsan-page|tsan-category-tabs|tsan-featured-rail|tsan-rail|tsan-latest|tsan-filter-panel|tsan-daywise/);
  assert.match(allNewsPage, /ArticleModal/);
  assert.match(read('../src/news-scrapper/components/modals/ArticleModal.jsx'), /dossier|useModalFocus/);
  assert.match(allNewsPage, /getViewerReactions|saveArticleForLater|hideArticleForViewer|setViewerReaction/);
  // ensure isolated tsan-* namespace, not old classes
  assert.match(read('../src/sampark/all-news/all-news.css'), /\.tsan-/);
  assert.doesNotMatch(allNewsPage, /FeedScreen/);
  assert.doesNotMatch(allNewsPage, /sampark-foryou-grid|SamparkForYouCard/);
  assert.doesNotMatch(allNewsPage, /fetch\(.*briefing\/shared/);
});

test('Sampark Research is Sampark-native archive search with real intelligence APIs', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /path="\/research"/);
  assert.match(app, /SamparkResearch/);
  assert.match(app, /path="\/research\/\*"/);
  const research = read('../src/sampark/SamparkResearch.jsx');
  assert.match(research, /getVentureDiscovery|venture-lens\/discovery/);
  assert.match(research, /Research.*Intelligence|technical artifacts.*evidence/);
  assert.match(research, /ResearchNavigation|ResearchOverview|ResearchArchiveSearch/);
  assert.match(research, /sampark-research-workspace|sampark-research-discovery-grid/);
  assert.match(research, /ResearchArtifactCard|ResearchArtifactDetail/);
  assert.match(research, /provider|stale|starter_snapshot/);
  assert.match(research, /Watchlist|Compare|Briefs|Archive Search/);
  assert.match(research, /ResearchArchiveSearch|searchExtractedIntelligence/);
  // Archive search remains as explicit secondary tool
  const archive = read('../src/sampark/research/ResearchArchiveSearch.jsx');
  assert.match(archive, /searchExtractedIntelligence/);
  assert.match(archive, /From|To|Source filter|target_sites/);
  assert.match(archive, /sampark-research-grid|sampark-dossier/);
  assert.match(archive, /setViewerReaction|saveArticleForLater|hideArticleForViewer/);
  assert.match(read('../src/sampark/research/research.css'), /sampark-research-discovery-grid/);
  assert.match(read('../src/sampark/research/research.css'), /repeat\(3.*minmax\(0, 1fr\)/);
});

test('Sampark Samsung News uses real Samsung feed and published internal content', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /path="\/samsung-news"/);
  assert.match(app, /SamparkSamsungNews/);
  const samsung = read('../src/sampark/samsung-news/SamsungNewsPage.jsx');
  const channel = read('../src/sampark/samsung-news/SamsungChannelContent.jsx');
  const model = read('../src/sampark/samsung-news/samsungNewsModel.js');
  assert.match(read('../src/sampark/SamparkSamsungNews.jsx'), /samsung-news\/SamsungNewsPage/);
  assert.match(samsung, /getSamsungInternalFeedPage/);
  assert.match(samsung, /getPublishedInternalContent/);
  assert.match(samsung, /SamsungChannelTabs|SamsungChannelContent/);
  assert.match(channel, /Briefing Stream/);
  assert.match(channel, /SRI-D Tech AXis|samsung-news-featured-rail/);
  assert.match(samsung, /SamsungDossier|ArticleModal/);
  assert.match(samsung, /isSamsungSignal|splitByScope/);
  assert.match(model, /rankTrending|publishedRecordToSignal/);
  assert.match(read('../src/sampark/samsung-news/samsung-news.css'), /samsung-news-page/);
});

test('Sampark Create News workflow is capability-gated with templates, preview and real submission', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  assert.match(app, /path="\/create"/);
  assert.match(app, /SamparkCreate/);
  assert.match(app, /navigate\('\/create'\)|navigate\("\/create"\)/);
  const create = read('../src/sampark/SamparkCreate.jsx');
  const model = read('../src/sampark/create-news/createNewsModel.js');
  const landing = read('../src/sampark/create-news/CreateNewsLanding.jsx');
  const sriOptions = read('../src/sampark/create-news/SriCreateOptions.jsx');
  const editor = read('../src/sampark/create-news/CreateNewsStoryEditor.jsx');
  const preview = read('../src/sampark/create-news/CreateNewsPreview.jsx');
  const urlImporter = read('../src/sampark/create-news/UrlStoryImporter.jsx');
  assert.match(create, /getContributionAccess|getAccessCapabilities/);
  assert.match(create, /createContributionDraft|updateContributionDraft|uploadContributionCover|submitContributionDraft|importContributionDocument/);
  assert.match(model, /STORY_TEMPLATES/);
  assert.match(sriOptions, /Create for SRI-D/);
  assert.match(model, /Create Story/);
  assert.match(model, /Leadership Message/);
  assert.match(model, /Announcement/);
  assert.match(landing, /Create from URL/);
  assert.match(urlImporter, /createViewerBriefings|getViewerBriefings|retryViewerBriefing/);
  assert.match(preview, /Live preview|Submit for approval/);
  assert.match(editor, /Choose Template|Hero Banner|SRI-D News|Save draft/);
  assert.match(create, /validateCoverFile|validateCoverDimensions|validateDocumentFile/);
  assert.match(read('../src/sampark/create-news/create-news.css'), /sampark-create-modal|sampark-create-template/);
});

test('Sampark Review Center integrates contribution approval and Approved reflects published', () => {
  const review = read('../src/sampark/SamparkReview.jsx');
  assert.match(review, /getInternalReviewQueue|publishInternalContent|requestInternalContentChanges|rejectInternalContent/);
  assert.match(review, /Approve & publish|Send Back|Reject/);
  assert.match(review, /getWorkflow/);
  const approved = read('../src/sampark/SamparkApproved.jsx');
  assert.match(approved, /getPublishedInternalContent/);
  assert.match(approved, /Published Internal|Approved Briefing/);
});

test('Sampark routing stays inside /sampark and four primary tabs remain', () => {
  const app = read('../src/sampark/SamparkApp.jsx');
  for (const route of ['/for-you', '/all-news', '/research', '/samsung-news', '/create', '/search', '/login', '/following', '/hidden', '/history', '/voc', '/review', '/approved', '/gatekeeper', '/sources', '/scheduler', '/analytics', '/access']) {
    assert.match(app, new RegExp(`path="${route}"`));
  }
  assert.doesNotMatch(app, /href="\/rejected"|href="\/selected"|href="\/approved"[^"]|href="\/history"[^a]/);
  assert.doesNotMatch(app, /navigate\("\/rejected"|navigate\("\/history"|navigate\("\/voc"/);
  assert.match(app, /to="\/for-you".*For You/s);
  assert.match(app, /to="\/all-news".*All News/s);
  assert.match(app, /to="\/research".*Research/s);
  assert.match(app, /to="\/samsung-news".*Samsung News/s);
  // Golden master: exactly four product pills; Create News is a header action, still routed
  assert.match(app, /create-news-btn/);
  assert.match(app, /navigate\(['"]\/create['"]/);
  assert.doesNotMatch(app, />Create<\/NavLink>/);
  assert.doesNotMatch(app, /SamparkForYouView|SamparkBriefingView|SamsungNewsScreen/);
});


test('Sampark uses the TechAXis display brand with a distinct AX wordmark', () => {
  const header = read('../src/sampark/SamparkApp.jsx');
  const login = read('../src/sampark/SamparkLogin.jsx');
  const html = read('../sampark/index.html');
  const css = read('../src/sampark/sampark.css');
  for (const source of [header, login]) {
    assert.ok(source.includes('Tech<span className="techaxis-ax">AX</span>is'));
    assert.doesNotMatch(source, />TechScout</);
  }
  assert.match(html, /<title>Samsung TechAXis · Sampark<\/title>/);
  assert.match(css, /\.techaxis-wordmark \.techaxis-ax\s*\{/);
  assert.match(header, /aria-label="Samsung TechAXis home"/);
});
