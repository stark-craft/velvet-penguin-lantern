import test from 'node:test';
import assert from 'node:assert/strict';
import { workspaceKey, visitWorkspace, invalidateWorkspaces, refreshWorkspace,
  workspacesForMutation, workspaceScope, briefingRevision } from '../src/sampark/shared/workspaceRetention.js';

const loc = (pathname, search = '') => ({ pathname, search });
const empty = () => ({ active: null, entries: {} });

test('lazy visits retain the workspace revision and location', () => {
  let state = visitWorkspace(empty(), loc('/for-you'));
  assert.deepEqual(Object.keys(state.entries), ['for-you']);
  const first = state.entries['for-you'];
  state = visitWorkspace(state, loc('/all-news'));
  assert.equal(state.entries['for-you'], first);
  state = visitWorkspace(state, loc('/for-you'));
  assert.equal(state.entries['for-you'].revision, 0);
  assert.deepEqual(Object.keys(state.entries).sort(), ['all-news', 'for-you']);
});

test('research subroutes share one workspace; secondary pages are not retained', () => {
  let state = visitWorkspace(empty(), loc('/research/papers', '?focus=paper'));
  state = visitWorkspace(state, loc('/research/models'));
  assert.equal(state.entries.research.revision, 0);
  state = visitWorkspace(state, loc('/analytics'));
  assert.equal(state.active, null);
  assert.equal(state.entries.research.location.pathname, '/research/models');
  assert.equal(workspaceKey('/researcher'), null);
  assert.equal(workspaceKey('/research/'), 'research');
});

test('dirty workspaces refresh only on reentry or explicit refresh', () => {
  let state = visitWorkspace(empty(), loc('/all-news'));
  state = visitWorkspace(state, loc('/samsung-news'));
  state = invalidateWorkspaces(state, ['all-news']);
  assert.equal(state.entries['all-news'].revision, 0);
  state = visitWorkspace(state, loc('/all-news'));
  assert.equal(state.entries['all-news'].revision, 1);
  assert.equal(state.entries['all-news'].dirty, false);
  assert.equal(state.entries['samsung-news'].revision, 0);
  state = refreshWorkspace(invalidateWorkspaces(state, ['all-news']), 'all-news');
  assert.equal(state.entries['all-news'].revision, 2);
});

test('routine telemetry and reaction queries do not invalidate workspaces', () => {
  assert.deepEqual(workspacesForMutation('/viewer/reactions/query'), []);
  assert.deepEqual(workspacesForMutation('/viewer/reactions'), []);
  assert.deepEqual(workspacesForMutation('/viewer/recommendation-events'), []);
  assert.deepEqual(workspacesForMutation('/viewer/preferences/pause'), ['for-you']);
  assert.deepEqual(workspacesForMutation('/internal-content/ic123/publish'), ['samsung-news']);
  assert.deepEqual(workspacesForMutation('/viewer/hidden'), ['for-you', 'all-news', 'samsung-news']);
});

test('viewer scope and edition revisions are isolated', () => {
  const a = workspaceScope({ principal: 'A' }, ['b', 'a'], 'editor', true);
  assert.equal(a, workspaceScope({ principal: 'A' }, ['a', 'b'], 'editor', true));
  assert.notEqual(a, workspaceScope({ principal: 'B' }, ['a', 'b'], 'editor', true));
  assert.notEqual(a, workspaceScope({ principal: 'A' }, ['a'], '', false));
  assert.equal(briefingRevision({}), '');
  assert.notEqual(briefingRevision({ filename: 'a', last_updated: '1' }),
    briefingRevision({ filename: 'b', last_updated: '2' }));
});
