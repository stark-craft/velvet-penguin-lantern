import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  clearApiReadCache, getInternalNotifications, markInternalNotificationsRead,
  getViewerProfile, getAccessCapabilities,
} from '../src/news-scrapper/api.js';
import { bindVerifiedPrincipal } from '../src/sampark/auth/samparkIdentity.js';

const principal = 'knox' + 'a'.repeat(64);
const profile = { identity_mode: 'sampark_sso', knox_id: 'test.employee', principal };
const json = (status, body) => new Response(JSON.stringify(body), {
  status, headers: { 'content-type': 'application/json' },
});

test('only notification reads can request an acknowledged Knox identity recheck', async () => {
  const oldWindow = globalThis.window;
  const oldFetch = globalThis.fetch;
  const browser = new EventTarget();
  browser.location = new URL('https://example.invalid/tech-axis/');
  browser.__TECHAXIS_SAMPARK_IDENTITY__ = { knoxId: profile.knox_id };
  globalThis.window = browser;
  let invalidations = 0, rechecks = 0, acknowledge = true, status = 401;
  let sent;
  browser.addEventListener('techaxis:identity-invalid', () => invalidations++);
  browser.addEventListener('techaxis:identity-recheck', event => {
    rechecks++;
    if (acknowledge) event.preventDefault();
  });
  globalThis.fetch = async (url, options) => {
    sent = { url, options };
    return json(status, status === 200 ? { items: [] } : { detail: 'Denied' });
  };
  try {
    // No verified Knox document: even the optional read must fail closed.
    await assert.rejects(getInternalNotifications(), error => error.status === 401);
    assert.equal(invalidations, 1);
    assert.equal(rechecks, 0);

    bindVerifiedPrincipal(profile);
    // A failed read stays failed, even when revalidation is accepted.
    await assert.rejects(getInternalNotifications(), error => error.status === 401);
    assert.equal(rechecks, 1);
    assert.equal(invalidations, 1);
    const headers = new Headers(sent.options.headers);
    assert.equal(headers.get('X-TechAXis-Knox-Hint'), profile.knox_id);
    assert.equal(headers.get('X-TechAXis-Expected-Principal'), principal);
    assert.equal(headers.has('X-TechAXis-Knox-ID'), false);
    assert.equal(sent.options.cache, 'no-store');

    // A mixed/old bundle without an acknowledging provider fails closed.
    acknowledge = false;
    await assert.rejects(getInternalNotifications(), error => error.status === 401);
    assert.equal(rechecks, 2);
    assert.equal(invalidations, 2);

    // Mutations never take the optional read recovery path.
    acknowledge = true;
    await assert.rejects(markInternalNotificationsRead(['test-notice']), error => error.status === 401);
    assert.equal(rechecks, 2);
    assert.equal(invalidations, 3);

    status = 403;
    await assert.rejects(getInternalNotifications(), error => error.status === 403);
    assert.equal(rechecks, 2);
    assert.equal(invalidations, 3);

    status = 200;
    assert.deepEqual(await getInternalNotifications(), { items: [] });
    assert.equal(rechecks, 2);
    assert.equal(invalidations, 3);
  } finally {
    if (oldWindow === undefined) delete globalThis.window;
    else globalThis.window = oldWindow;
    globalThis.fetch = oldFetch;
    clearApiReadCache();
  }
});

test('fresh profile and capability probes bypass older in-flight reads and browser cache', async () => {
  const oldFetch = globalThis.fetch;
  const oldWindow = globalThis.window;
  delete globalThis.window;
  const calls = [];
  globalThis.fetch = (url, options) => new Promise(resolve => {
    calls.push({ url, options, resolve });
  });
  try {
    const oldProfile = getViewerProfile();
    const freshProfile = getViewerProfile({ fresh: true });
    const oldAccess = getAccessCapabilities();
    const freshAccess = getAccessCapabilities({ fresh: true });
    // All four requests must reach the mocked network independently.
    assert.equal(calls.length, 4);
    assert.deepEqual(calls.map(call => call.options.cache), Array(4).fill('no-store'));
    assert.deepEqual(calls.map(call => call.url), [
      '/viewer/profile', '/viewer/profile',
      '/access-control/capabilities', '/access-control/capabilities',
    ]);
    for (const call of calls) call.resolve(json(200, profile));
    await Promise.all([oldProfile, freshProfile, oldAccess, freshAccess]);
  } finally {
    for (const call of calls) call.resolve(json(200, profile));
    globalThis.fetch = oldFetch;
    if (oldWindow !== undefined) globalThis.window = oldWindow;
    clearApiReadCache();
  }
});

test('auth provider acknowledges only a bound Knox principal and uses fresh verified reads', () => {
  const source = readFileSync(new URL('../src/sampark/auth/SamparkAuthContext.jsx', import.meta.url), 'utf8');
  assert.match(source, /activePrincipal\.current !== expectedKnoxPrincipal\(\)/);
  assert.match(source, /event\.preventDefault\(\);\s*void refresh\(\{ revalidate: true \}\)/);
  assert.match(source, /getViewerProfile\(\{ fresh: revalidate \}\)/);
  assert.match(source, /getAccessCapabilities\(\{ fresh: revalidate \}\)/);
  assert.match(source, /verifyIdentityPair\(profile, access\)/);
  assert.match(source, /if \(ticket !== generation\.current\) return;/);
  assert.match(source, /catch \(error\) \{[\s\S]*?setSnapshot\(\{ viewer:null, capabilities:\[\]/);
  assert.match(source, /removeEventListener\('techaxis:identity-recheck', recheck\)/);
});
