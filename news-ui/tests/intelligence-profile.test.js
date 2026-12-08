import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read = path => readFileSync(new URL('../src/sampark/'+path,import.meta.url),'utf8');
test('adaptive profile replaces chips but legacy controls remain available',()=>{
  const page=read('SamparkForYou.jsx');
  assert.match(page,/status\?\.adaptive_enabled \? <IntelligenceProfileBar/);
  assert.match(page,/: <section className="sampark-preferences-bar"/);
  assert.match(page,/setProfileOpen\(false\); setPrefsOpen\(true\)/);
  assert.match(page,/setProfileOpen\(false\); setAdvancedPrefsOpen\(true\)/);
  assert.match(page,/setProfileOpen\(false\); openFollowing\(\)/);
});
test('profile separates explicit preferences, sample topics and learned activity',()=>{
  const profile=read('IntelligenceProfile.jsx');
  assert.match(profile,/professional_worlds/);
  assert.match(profile,/onboarding_topics/);
  assert.match(profile,/diagnostics\?\.learned_topics/);
  assert.match(profile,/paused \? \[\] : list/);
  assert.match(profile,/Not enough consistent activity/);
  assert.match(profile,/Existing detailed preferences/);
  assert.doesNotMatch(profile,/apiRequest|localStorage/);
});
