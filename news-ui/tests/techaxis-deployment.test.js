import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { normalizeMount, apiUrl, contentUrl, frontendPath, retiredSamparkPath, LEGACY_ROUTE } from '../src/shared/deployment.js';
import { articleShareUrl } from '../src/sampark/shared/shareLinks.js';

test('same-origin API prefix is independent of UI base and applied once', () => {
  const prefix = '/techaxis-api';
  assert.equal(apiUrl('/viewer/profile', prefix), '/techaxis-api/viewer/profile');
  assert.equal(apiUrl('/reports/export/docx?x=1', prefix), '/techaxis-api/reports/export/docx?x=1');
  assert.equal(apiUrl('/techaxis-api/viewer/profile', prefix), '/techaxis-api/viewer/profile');
  assert.equal(apiUrl('/viewer/profile', ''), '/viewer/profile');
  assert.equal(apiUrl('https://example.com/a', prefix), 'https://example.com/a');
  assert.equal(apiUrl('//example.com/a', prefix), '//example.com/a');
  assert.equal(contentUrl('/internal-content/123/document?v=2', prefix), '/techaxis-api/internal-content/123/document?v=2');
  assert.equal(contentUrl('/assets/app.js', prefix), '/assets/app.js');
  assert.equal(contentUrl('https://example.com/image.png', prefix), 'https://example.com/image.png');
  assert.equal(contentUrl('blob:example', prefix), 'blob:example');
  assert.throws(() => normalizeMount('https://host/api'));
  assert.throws(() => normalizeMount('/a/../b'));
  assert.throws(() => normalizeMount('/a?b'));
  assert.equal(normalizeMount('/'), '');
});

test('root and subpath deployments preserve old same-origin Sampark links', () => {
  assert.equal(frontendPath('/all-news', ''), '/all-news');
  assert.equal(frontendPath('/all-news', '/tools/techaxis'), '/tools/techaxis/all-news');
  assert.equal(retiredSamparkPath('/sampark/all-news', ''), '/all-news');
  assert.equal(retiredSamparkPath('/sampark/index.html', ''), '/');
  assert.equal(retiredSamparkPath('/sampark', ''), '/');
  assert.equal(retiredSamparkPath('/sampark-news', ''), null);
  assert.equal(retiredSamparkPath('/tools/techaxis/sampark/research', '/tools/techaxis'), '/tools/techaxis/research');
  assert.equal(retiredSamparkPath('/sampark/all-news', '/sampark'), null);
  assert.equal(articleShareUrl('https://portal.example', 'a'.repeat(32)), 'https://portal.example/all-news?article=' + 'a'.repeat(32));
});

test('support build has only root entry; legacy entry is dev-only and production requires SSO', () => {
  const read = p => readFileSync(new URL('../' + p, import.meta.url), 'utf8');
  assert.match(read('index.html'), /data-presentation="sampark"/);
  assert.match(read('index.html'), /src\/sampark\/main\.jsx/);
  assert.match(read('vite.config.js'), /apply: 'serve'/);
  assert.doesNotMatch(read('vite.config.js'), /rollupOptions/);
  assert.match(read('vite.config.js'), /__TECHAXIS_REQUIRE_SSO__: JSON.stringify\(command === 'build'\)/);
  assert.match(read('src/sampark/auth/SamparkAuthContext.jsx'), /REQUIRE_SAMPARK_SSO && viewer.identity_mode !== 'sampark_sso'/);
  assert.match(read(LEGACY_ROUTE.slice(1) + '/index.html'), /src\/main\.jsx/);
});
