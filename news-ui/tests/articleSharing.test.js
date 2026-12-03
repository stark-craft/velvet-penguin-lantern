import test from 'node:test';
import assert from 'node:assert/strict';
import { articleShareUrl, knoxCommand, validShareId } from '../src/sampark/shared/shareLinks.js';
import { normalizeArticle } from '../src/news-scrapper/utils/normalize.js';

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
