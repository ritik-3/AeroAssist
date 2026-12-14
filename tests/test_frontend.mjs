import test from 'node:test';
import assert from 'node:assert/strict';
import {esc,money,createSSEParser} from '../frontend/utils.mjs';

test('escape HTML and attribute injection',()=>assert.equal(esc(`<img src=x onerror="alert(1)">&'`),'&lt;img src=x onerror=&quot;alert(1)&quot;&gt;&amp;&#39;'));
test('render null as empty string',()=>assert.equal(esc(null),''));
test('format INR',()=>assert.equal(money(6499),'₹6,499'));
test('SSE parser handles every possible byte boundary and Unicode',()=>{
 const content='event: start\ndata: {"conversation_id":1}\n\nevent: delta\ndata: {"text":"₹ और सामान"}\n\nevent: done\ndata: {"status":"ok"}\n\n';const bytes=new TextEncoder().encode(content);
 for(let i=0;i<bytes.length;i++){const events=[];const parser=createSSEParser((...args)=>events.push(args));parser.push(bytes.slice(0,i));parser.push(bytes.slice(i));parser.finish();assert.deepEqual(events,[['start',{conversation_id:1}],['delta',{text:'₹ और सामान'}],['done',{status:'ok'}]]);}
});
test('SSE parser catches truncated response',()=>{const p=createSSEParser(()=>{});p.push(new TextEncoder().encode('event: delta\ndata: {"text":"partial"}'));assert.throws(()=>p.finish(),/Incomplete/);});
