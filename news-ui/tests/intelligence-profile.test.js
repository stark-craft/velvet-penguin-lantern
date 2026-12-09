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
test('profile separates explicit preferences and learned activity in a simpler order',()=>{
  const profile=read('IntelligenceProfile.jsx');
  assert.match(profile,/professional_worlds/);
  assert.doesNotMatch(profile,/intelligence examples selected|onboarding_topics/);
  assert.match(profile,/diagnostics\?\.learned_topics/);
  assert.match(profile,/paused \? \[\] : list/);
  assert.match(profile,/Not enough consistent activity/);
  assert.match(profile,/Existing detailed preferences/);
  assert.doesNotMatch(profile,/apiRequest|localStorage/);
});

test('detailed preferences stay visible with advanced settings and learned interests are last and collapsed',()=>{
  const profile=read('IntelligenceProfile.jsx');
  const professional=profile.indexOf('<h3>Your professional interests</h3>');
  const existing=profile.indexOf('<h3>Existing detailed preferences</h3>');
  const following=profile.indexOf("Stories you're following");
  const learned=profile.indexOf('<details className="tax-profile-details tax-profile-learned-details">');
  assert.ok(professional>=0 && professional<existing && existing<following && following<learned);
  assert.match(profile,/<summary tabIndex=\{0\}>Interests emerging from your activity/);
  assert.match(profile,/onClick=\{onAdvanced\}/);
  assert.doesNotMatch(profile,/<summary>Existing detailed preferences/);
});
