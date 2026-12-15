import test from 'node:test';
import assert from 'node:assert/strict';
import { portraitGeometry, portraitFrame, isFramedPortrait, PORTRAIT_FILENAME, PORTRAIT_WIDTH, PORTRAIT_HEIGHT } from '../src/sampark/samsung-news/leadershipPortraitModel.js';
test('default fit preserves all pixels of a tall portrait',()=>{
  const g=portraitGeometry(718,960,{});
  assert.equal(g.sy,0); assert.equal(g.sh,960);
  assert.ok(g.dx>=-0.001 && g.dy>=-0.001);
  assert.ok(g.dw<=PORTRAIT_WIDTH+.001 && g.dh<=PORTRAIT_HEIGHT+.001);
});
test('zoom and position control the composition',()=>{
  const base=portraitGeometry(670,900,{});
  const moved=portraitGeometry(670,900,{zoom:2,x:.5,y:-.5});
  assert.equal(moved.dw,base.dw*2);
  assert.equal(moved.dx,(670-moved.dw)/2+167.5);
  assert.equal(moved.dy,(900-moved.dh)/2-225);
  assert.deepEqual(portraitFrame({zoom:99,x:10,y:-10}),{zoom:3,x:1,y:-1});
});
test('reopening a baked cover recovers the exact portrait area',()=>{
  assert.ok(isFramedPortrait(PORTRAIT_FILENAME));
  assert.ok(!isFramedPortrait('old-md.jpg'));
  const g=portraitGeometry(1600,900,{},true);
  assert.equal(g.sx,465); assert.equal(g.sw,670);
  assert.equal(g.dx,0); assert.equal(g.dy,0);
  assert.equal(g.dw,670); assert.equal(g.dh,900);
});
