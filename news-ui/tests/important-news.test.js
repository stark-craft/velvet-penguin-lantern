import test from 'node:test';
import assert from 'node:assert/strict';
import { selectImportantNews, importanceSignals } from '../src/sampark/all-news/allNewsModel.js';
import { articleKey } from '../src/news-scrapper/utils/intelligence.js';
const news=(id,sources=1,likes=0,dislikes=0,vote='neutral')=>({article_id:id,article_key:id,title:id,url:'https://example.com/'+id,date:'2026-12-08',source_count:sources,reactions:{like_count:likes,dislike_count:dislikes,viewer_reaction:vote}});
test('one community like admits single-source news and likes outweigh coverage',()=>{
  const liked=news('liked',1,2), coverage=news('coverage',5), unliked=news('unliked'), single=news('single',1,1);
  assert.deepEqual(selectImportantNews([coverage,unliked,liked,single]).map(x=>x.title),['liked','coverage','single']);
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
  assert.deepEqual(selectImportantNews([a],{votes}),[]);
  assert.equal(selectImportantNews([a,{...a}]).length,1);
});
