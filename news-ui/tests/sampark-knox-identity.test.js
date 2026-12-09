import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {isKnoxMode, verifyIdentityPair, viewerStorageNamespace, bindVerifiedPrincipal, expectedKnoxPrincipal, settingsStorageKey} from '../src/sampark/auth/samparkIdentity.js';

test('Knox identities use full principal namespaces, not the common prefix',()=>{
  const a='knox'+'a'.repeat(64), b='knox'+'a'.repeat(63)+'b';
  assert.notEqual(viewerStorageNamespace(a),viewerStorageNamespace(b));
  assert.equal(viewerStorageNamespace(a),a);
  assert.equal(viewerStorageNamespace('123456789abc'),'12345678');
});
test('verified server profile and capability identity must agree',()=>{
  const profile={identity_mode:'sampark_sso',knox_id:'a.b',principal:'knox'+'a'.repeat(64)};
  assert.equal(isKnoxMode(profile.identity_mode),true);
  assert.equal(verifyIdentityPair(profile,{...profile}),profile);
  assert.throws(()=>verifyIdentityPair(profile,{...profile,knox_id:'b.b'}));
  assert.throws(()=>verifyIdentityPair(profile,{...profile,principal:'different'}));
  bindVerifiedPrincipal(profile);
  assert.equal(expectedKnoxPrincipal(),profile.principal);
  assert.equal(settingsStorageKey(),'sampark-shell-settings-v1:'+profile.principal);
  assert.throws(()=>bindVerifiedPrincipal({...profile,principal:'knox'+'b'.repeat(64)}));
});
test('production requests bind expected identity and frontend does not authenticate via a raw ID',()=>{
  const read=p=>readFileSync(new URL('../src/'+p,import.meta.url),'utf8');
  assert.match(read('shared/api/requestTimeout.js'),/X-TechAXis-Expected-Principal/);
  assert.match(read('news-scrapper/api.js'),/X-TechAXis-Knox-Hint/);
  assert.match(read('sampark/SamparkAccess.jsx'),/Add Knox ID/);
  assert.match(read('sampark/SamparkApp.jsx'),/viewerStorageNamespace\(principal\)/);
});
