import test from 'node:test';
import assert from 'node:assert/strict';
import { selectImportantNews, importanceSignals } from '../src/sampark/all-news/allNewsModel.js';
import { articleKey } from '../src/news-scrapper/utils/intelligence.js';
const news=(id,sources=1,likes=0,dislikes=0,vote='neutral')=>({article_id:id,article_key:id,title:id,url:'https://example.com/'+id,date:'2026-12-08',source_count:sources,reactions:{like_count:likes,dislike_count:dislikes,viewer_reaction:vote}});
test('one community like admits single-source news and likes outweigh coverage',()=>{
  const liked=news('liked',1,2), coverage=news('coverage',5), unliked=news('unliked'), single=news('single',1,1);
  assert.deepEqual(selectImportantNews([coverage,unliked,liked,single],{minimumCards:0}).map(x=>x.title),['liked','coverage','single']);
  assert.equal(importanceSignals(liked).score,10);
  assert.equal(importanceSignals(coverage).score,8);
});
test('dislikes demote without modifying chronological source data',()=>{
  const a=news('a',4,3,0), b=news('b',5,1,0), rows=[a,b];
  assert.equal(selectImportantNews(rows)[0],a);
  const votes={[articleKey(a)]:{like_count:3,dislike_count:4,viewer_reaction:'neutral'}};
  assert.equal(selectImportantNews(rows,{votes})[0],b);
  assert.equal(rows.length,2);
  assert.equal(a.reactions.dislike_count,0);
});
test('personally liked news is included even if featured or beyond ordinary limit',()=>{
  const personal=[news('a',1,1,20,'like'),news('b',1,1,0,'like')], featured=news('hero',20,20), community=news('community',10,10);
  const result=selectImportantNews([featured,community,...personal],{featured:[featured,personal[0]],limit:1});
  assert.deepEqual(new Set(result),new Set(personal));
});
test('clear personal reaction restores normal eligibility and duplicate keys are suppressed',()=>{
  const a=news('a',1,1,0,'like');
  const votes={[articleKey(a)]:{like_count:0,dislike_count:0,viewer_reaction:'neutral'}};
  assert.deepEqual(selectImportantNews([a],{votes,minimumCards:0}),[]);
  assert.equal(selectImportantNews([a,{...a}]).length,1);
});

test('stale source_count cannot hide distinct publishers',()=>{
  const multi={...news('multi'),sources:[{name:'Publisher A'},{name:'Publisher B'}]};
  const duplicate={...news('duplicate'),sources:[{name:'Publisher A'},{name:' publisher a '}]};
  assert.equal(importanceSignals(multi).sourceCount,2);
  assert.equal(importanceSignals(duplicate).sourceCount,1);
  assert.deepEqual(selectImportantNews([multi,duplicate],{minimumCards:0}),[multi]);
});
test('all non-hero multi-source stories survive the former 12-card cap',()=>{
  const rows=Array.from({length:20},(_,i)=>news('multi-'+i,2));
  assert.equal(selectImportantNews(rows,{featured:rows.slice(0,5)}).length,15);
});
test('stable fallback fills sparse rails without duplicates or fabricated engagement',()=>{
  const hero=news('hero',5), liked=news('liked',1,1), rows=Array.from({length:8},(_,i)=>news('single-'+i));
  const pool=[hero,liked,...rows,rows[0]];
  const selected=selectImportantNews(pool,{featured:[hero]});
  assert.equal(selected.length,5);
  assert.equal(selected[0],liked);
  assert.equal(new Set(selected.map(articleKey)).size,5);
  assert.ok(!selected.includes(hero));
  assert.deepEqual(selectImportantNews(pool,{featured:[hero]}),selected);
  assert.equal(selected.slice(1).every(item=>item.reactions.like_count===0),true);
  assert.equal(selectImportantNews([hero,...rows.slice(0,2)],{featured:[hero]}).length,2);
  assert.deepEqual(selectImportantNews([hero],{featured:[hero]}),[]);
});
