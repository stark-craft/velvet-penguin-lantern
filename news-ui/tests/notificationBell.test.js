import test from 'node:test';
import assert from 'node:assert/strict';
import { notificationRows, unreadNotificationIds, applyReadNotifications,
  notificationPlacement, notificationTime, notificationKind, notificationDestination } from '../src/sampark/shared/notificationModel.js';

const older={id:'a',read:false,created_at:'2026-12-01T08:00:00Z',kind:'changes'};
const newer={id:'b',read:true,created_at:'2026-12-02T08:00:00Z',kind:'published'};
test('newest first and unread filter preserve original input',()=>{
  const items=[older,newer];
  assert.deepEqual(notificationRows(items).map(n=>n.id),['b','a']);
  assert.deepEqual(notificationRows(items,true),[older]);
  assert.deepEqual(items,[older,newer]);
});
test('mark only snapshot ids, not newly arrived notifications',()=>{
  const ids=unreadNotificationIds([older,newer]);
  const arrival={id:'c',read:false};
  const result=applyReadNotifications([arrival,older,newer],ids);
  assert.equal(result[0].read,false);assert.equal(result[1].read,true);
  assert.equal(older.read,false);
});
test('empty unread set never calls for an all-inbox write',()=>{
  assert.deepEqual(unreadNotificationIds([newer]),[]);
});
test('placement stays within desktop and narrow mobile viewports',()=>{
  const desktop=notificationPlacement({top:20,bottom:58,right:1400},1440,900);
  assert.equal(desktop.width,400);assert.equal(desktop.top,66);
  assert.ok(desktop.left+desktop.width<=1428);
  const mobile=notificationPlacement({top:80,bottom:118,right:40},320,600);
  assert.equal(mobile.left,12);assert.equal(mobile.width,296);
  assert.ok(mobile.top+mobile.maxHeight<=588);
});
test('placement flips up when bottom space is limited',()=>{
  const pos=notificationPlacement({top:550,bottom:588,right:310},320,640);
  assert.equal(pos.bottom,98);assert.ok(pos.maxHeight<=530);
  assert.equal(pos.top,undefined);
});
test('relative time, status and existing destinations',()=>{
  assert.equal(notificationTime('invalid'),'');
  assert.equal(notificationTime('2026-12-02T08:00:00Z',Date.parse('2026-12-02T08:03:00Z')),'3m ago');
  assert.equal(notificationKind({kind:'published'}).label,'Published');
  assert.equal(notificationDestination({kind:'published',record_id:'a b'}),'/samsung-news?focus=a%20b');
  assert.equal(notificationDestination({kind:'changes',record_id:'a'}),'/create?open=a');
});
