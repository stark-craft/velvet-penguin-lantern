import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

test('Sampark forwards the greeting identity to both review dialogs', () => {
  const shell = read('../src/sampark/SamparkApp.jsx');
  const page = read('../src/sampark/all-news/AllNewsPage.jsx');
  assert.match(shell, /<RetainedMainWorkspaces[^>]*viewerName=\{displayName\}/);
  assert.match(shell, /<AllNewsStructure[^>]*viewerName=\{viewerName\}/);
  assert.match(shell, /<SamparkAllNews[^>]*viewerName=\{viewerName\}/);
  assert.match(page, /<NameModal viewerName=\{viewerName\} article=\{pendingSelect\}/);
  assert.match(page, /<NameModal viewerName=\{viewerName\} article=\{batchSelect\}/);
});

test('typing a fallback name cannot switch the input to the identity card', () => {
  const modal = read('../src/news-scrapper/components/modals/NameModal.jsx');
  assert.match(modal, /const hasKnownName = knownName.length >= 2/);
  assert.match(modal, /\{hasKnownName \? \(\s*<div className="selection-identity/);
  assert.doesNotMatch(modal, /\{name \? \(\s*<div className="selection-identity/);
  assert.match(modal, /if \(v.length < 2\)/);
  assert.match(modal, /viewerName === undefined\) localStorage.setItem/);
});
