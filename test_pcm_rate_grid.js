const assert=require("node:assert/strict");
require("./pcm_rate_grid.js");
let seed=1;
function rand(n){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n}
for(const a of [8000,16000,22050,24000,44100,48000])
for(const b of [24000,44100,48000])
for(let trial=0;trial<30;trial++){
 const g=createPcmRateGrid(a,b),origin=[],received=[];
 for(let i=0;i<50;i++){
  const p=Int16Array.from({length:1+rand(161)},()=>rand(65536)-32768);
  origin.push(...p);const r=g.push(p);p.fill(0);
  assert.equal((r.length*b)%a,0);assert(g.pendingFrames()<g.quantum);
  received.push(...r);
 }
 const tail=g.finish();
 assert(tail.length<g.quantum);
 received.push(...tail);
 assert.deepEqual(received,origin);
 assert.throws(()=>g.push(Int16Array.of(1)));assert.throws(()=>g.finish());
}
const g=createPcmRateGrid(24000,44100);
assert.equal(g.quantum,80);
const widths=Array.from({length:80},()=>g.push(new Int16Array(2401)).length);
assert.equal(widths.filter(n=>n===2400).length,79);
assert.equal(widths[79],2480);assert.equal(g.finish().length,0);
assert.throws(()=>createPcmRateGrid(0,44100));
console.log("540 randomized partitions preserve every source sample; fixed 80-packet control passes.");
