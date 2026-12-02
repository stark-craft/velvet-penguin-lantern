import test from 'node:test';
import assert from 'node:assert/strict';
import { istDay,rangeFor,duration,eventLabel } from '../src/sampark/shared/analyticsFormat.js';
test('IST date boundary and inclusive ranges',()=>{
  assert.equal(istDay(Date.parse('2026-12-01T18:30:00Z')),'2026-12-02');
  assert.deepEqual(rangeFor('7','2026-12-02'),{first:'2026-11-26',last:'2026-12-02'});
  assert.deepEqual(rangeFor('30','2026-12-02'),{first:'2026-11-03',last:'2026-12-02'});
});
test('durations and backwards compatible action names',()=>{
  assert.equal(duration(70296),'1m 10s');
  assert.equal(duration(3661000),'1h 1m 1s');
  assert.equal(duration(0),'0s');
  assert.equal(eventLabel('save_for_later'),'Follow');
});
