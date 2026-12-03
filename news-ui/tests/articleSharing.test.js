import test from 'node:test';
import assert from 'node:assert/strict';
import { articleShareUrl, knoxCommand, validShareId } from '../src/sampark/shared/shareLinks.js';
import { normalizeArticle } from '../src/news-scrapper/utils/normalize.js';
import { canShareArticle } from '../src/sampark/shared/cardShare.js';
import { SAMPARK_SAMSUNG_CHANNELS } from '../src/sampark/samsung-news/samsungNewsModel.js';
import { readFileSync } from 'node:fs';

test('Knox command uses the exact fixed protocol and semicolon separators',()=>{
  assert.equal(knoxCommand([{id:'tony.stark'},{id:'steve.rogers'}]),'knoxim://tony.stark;steve.rogers');
});
test('invalid and duplicate recipients cannot inject a protocol command',()=>{
  for(const ids of [[],['tony;steve'],['tony?x=y'],['tony%3Bsteve'],['tony\n'],['tony','TONY'],['https://example.com'],Array.from({length:21},(_,i)=>'user.'+i)]){
    assert.throws(()=>knoxCommand(ids.map(id=>({id}))));
  }
});
test('canonical link preserves deployed origin and does not contain recipient IDs',()=>{
  const id='a'.repeat(32);
  assert.equal(articleShareUrl('http://example.test:8000',id),'http://example.test:8000/sampark/all-news?article='+id);
  assert.equal(validShareId('../x'),false);
  assert.throws(()=>articleShareUrl('https://example.test','../x'));
});
test('normalization preserves share identity without replacing legacy identity',()=>{
  const id='a'.repeat(32);
  const item=normalizeArticle({title:'Article',article_id:'legacy',share_id:id,link:'https://example.test/a'});
  assert.equal(item.share_id,id);
  assert.equal(item.article_id,'legacy');
});

test('card share only accepts retained scheduler IDs',()=>{
  const item={title:'Article',share_id:'a'.repeat(32)};
  assert.equal(canShareArticle(item),true);
  assert.equal(canShareArticle({...item,_published:true}),false);
  assert.equal(canShareArticle({...item,_isInternalPublished:true}),false);
  assert.equal(canShareArticle({title:'Old article'}),false);
});
test('Samsung channel order is internal, local, global without changing route ids',()=>{
  assert.deepEqual(SAMPARK_SAMSUNG_CHANNELS.map(x=>[x.id,x.label]),[
    ['internal','SRI-D Internal'],['local','Samsung Local'],['global','Samsung Global']]);
});
test('share tooltip is hover-only, not auto focus driven',()=>{
  const css=readFileSync(new URL('../src/sampark/shared/articleShare.css',import.meta.url),'utf8');
  assert.match(css,/\.tax-share-tooltip-anchor:hover \.tax-share-tooltip/);
  assert.doesNotMatch(css,/\.tax-share-tooltip-anchor:focus-within/);
});
test('both existing card menus open the same sharing host directly',()=>{
  for(const path of ['../src/sampark/all-news/NewsCard.jsx','../src/sampark/SamparkForYou.jsx']){
    const source=readFileSync(new URL(path,import.meta.url),'utf8');
    assert.match(source,/canShareArticle\(item\)/);
    assert.match(source,/requestCardShare\(item,/);
  }
  const host=readFileSync(new URL('../src/sampark/shared/CardShareHost.jsx',import.meta.url),'utf8');
  assert.match(host,/<ArticleShareDialog/);
});
