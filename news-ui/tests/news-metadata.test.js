import test from 'node:test';
import assert from 'node:assert/strict';
import { newsCategoryLabel, newsSourceCount, newsArtworkPalette, NEWS_ART_PALETTES, archiveRegionLabel, filterArchiveRegion } from '../src/sampark/shared/newsMetadata.js';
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

test('ten consecutive slots never repeat a palette even across cycle boundaries',()=>{
  assert.equal(NEWS_ART_PALETTES.length,12);
  for(let offset=0;offset<48;offset++){
    const colors=Array.from({length:10},(_,i)=>newsArtworkPalette(offset+i,[]).join(','));
    assert.equal(new Set(colors).size,10);
  }
  const fallback=['a','b','c'];
  assert.equal(newsArtworkPalette(undefined,fallback),fallback);
});
test('archive region filtering uses actual metadata without converting unknown regions to Global',()=>{
  const rows=[{region:'Global'},{region:{value:'Local'}},{region:'India'},{region:'SRI-D'},{region:null}];
  assert.deepEqual(rows.map(archiveRegionLabel),['Global','Local','Local','SRI-D','Unknown']);
  assert.deepEqual(filterArchiveRegion(rows,'Local'),rows.slice(1,3));
  assert.deepEqual(filterArchiveRegion(rows,'Global'),rows.slice(0,1));
  assert.equal(filterArchiveRegion(rows,'all').length,5);
  const large=[...Array.from({length:40},()=>({region:'Global'})),{region:'Local'}];
  assert.equal(filterArchiveRegion(large,'Local').slice(0,30).length,1);
});
