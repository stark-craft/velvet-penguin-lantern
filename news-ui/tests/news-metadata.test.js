import test from 'node:test';
import assert from 'node:assert/strict';
import { newsCategoryLabel, newsSourceCount } from '../src/sampark/shared/newsMetadata.js';
test('category labels preserve the stored category instead of the artwork palette',()=>{
  assert.equal(newsCategoryLabel({category:'AI Models', title:'GPU chips'}),'AI Models');
  assert.equal(newsCategoryLabel({category:{value:'Display Tech',name:'Other'}}),'Display Tech');
  assert.equal(newsCategoryLabel({category:' ',vertical:'Robotics'}),'Robotics');
  assert.equal(newsCategoryLabel({title:'New product'}),'General Intelligence');
});
test('coverage uses the reported cluster count, then available source metadata',()=>{
  assert.equal(newsSourceCount({source_count:8},[{}]),8);
  assert.equal(newsSourceCount({source_count:'3'},[]),3);
  assert.equal(newsSourceCount({source_count:0},[{},{}]),2);
  assert.equal(newsSourceCount({},[]),0);
});
