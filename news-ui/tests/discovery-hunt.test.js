import test from 'node:test';
import assert from 'node:assert/strict';

test('hunt API uses the established gateway prefix and no browser Knox credential', async () => {
  globalThis.__TECHAXIS_API_PREFIX__ = '/techaxis-api';
  globalThis.window = new EventTarget();
  window.location = { href: 'https://example.invalid/for-you', origin: 'https://example.invalid' };
  const identity = await import('../src/sampark/auth/samparkIdentity.js');
  const principal = 'knox' + 'a'.repeat(64);
  identity.bindVerifiedPrincipal({ identity_mode: 'sampark_sso', principal });
  const api = await import('../src/sampark/discovery-hunt/discoveryHuntApi.js');
  const old = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([url, opts]);
    return new Response(JSON.stringify({ available: true, status: 'offered' }), {
      headers:{'Content-Type':'application/json'},
    });
  };
  try {
    await api.openHunt();
    await api.huntAction('start');
    assert.equal(calls[0][0], '/techaxis-api/viewer/discovery-hunt/open');
    assert.equal(calls[1][0], '/techaxis-api/viewer/discovery-hunt/action');
    assert.equal(calls[0][1].headers.get('X-TechAXis-Expected-Principal'), principal);
    assert.equal(calls[0][1].headers.get('X-TechAXis-Knox-ID'), null);
    assert.deepEqual(JSON.parse(calls[1][1].body), { action:'start' });
    let observed;
    window.addEventListener(api.HUNT_SIGNAL, event => { observed=event.detail; });
    api.setSriDVisible(true);
    assert.equal(api.isSriDVisible(),true);
    assert.deepEqual(observed,{action:'sri_d_visited'});
    api.setSriDVisible(false);
    assert.equal(api.isSriDVisible(),false);
  } finally { globalThis.fetch=old; delete globalThis.window; delete globalThis.__TECHAXIS_API_PREFIX__; }
});
