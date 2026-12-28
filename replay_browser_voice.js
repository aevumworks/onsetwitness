(async () => {
 const RATE=48000, LENGTH=1280;
 function createGraph(channels){
  const ctx=new OfflineAudioContext(channels+1,LENGTH,RATE);
  const bus=ctx.createChannelMerger(channels+1);bus.connect(ctx.destination);
  function add(channel,start,len,value){
   const buffer=ctx.createBuffer(1,len,RATE);buffer.getChannelData(0).fill(value);
   const node=ctx.createBufferSource();node.buffer=buffer;
   node.connect(bus,0,channel);node.connect(bus,0,channels);node.start(start/RATE);return node;
  }
  const runs=(data)=>{
   const out=[];let begin=0;
   for(let i=1;i<=data.length;i++)if(i===data.length||data[i]!==data[begin]){
    out.push([begin,i,data[begin]]);begin=i;
   }
   return out;
  };
  const report=render=>Array.from({length:channels+1},(_,i)=>runs(render.getChannelData(i)));
  return {ctx,add,report,bus};
 }
 const cases=[];
 for(const stop of [false,true])for(const reset of [false,true]){
  const {ctx,add,report,bus}=createGraph(2);
  if(stop&&reset){
   const scheduler=createVoiceSchedule(ctx,(node,owner)=>{node.connect(bus,0,owner==="A"?0:1);node.connect(bus,0,2);});
   const grant=scheduler.begin("A",0);scheduler.schedule(grant,new Float32Array(512).fill(.25));scheduler.schedule(grant,new Float32Array(256).fill(.5));
   const sus=ctx.suspend(256/RATE),r=ctx.startRendering();await sus;const frame=Math.round(ctx.currentTime*RATE);
   const next=scheduler.begin("B",384);if(scheduler.schedule(grant,new Float32Array(32))!==null)throw Error("stale grant accepted");
   const position=scheduler.schedule(next,new Float32Array(256).fill(-.25));if(position.startFrame!==384)throw Error("wrong cursor");
   await ctx.resume();cases.push({stop,reset,suspension_frame:frame,channels:report(await r)});continue;
  }
  const old=[add(0,0,512,.25),add(0,512,256,.5)];
  const suspend=ctx.suspend(256/RATE),render=ctx.startRendering();
  await suspend;const frame=Math.round(ctx.currentTime*RATE);
  if(stop)for(const node of old)node.stop(ctx.currentTime);
  const onset=reset?384:768;add(1,onset,256,-.25);
  await ctx.resume();const b=await render;
  cases.push({stop,reset,suspension_frame:frame,channels:report(b)});
 }
 const {ctx,report,bus}=createGraph(3);
 const owners={A:0,B:1,C:2},scheduler=createVoiceSchedule(ctx,(node,owner)=>{node.connect(bus,0,owners[owner]);node.connect(bus,0,3);});
 const a=scheduler.begin("A",0);
 scheduler.schedule(a,new Float32Array(512).fill(.25));scheduler.schedule(a,new Float32Array(256).fill(.5));
 const s1=ctx.suspend(256/RATE),s2=ctx.suspend(512/RATE),render=ctx.startRendering();
 await s1;const first=Math.round(ctx.currentTime*RATE);
 const b=scheduler.begin("B",384);scheduler.schedule(b,new Float32Array(256).fill(-.25));scheduler.schedule(b,new Float32Array(128).fill(-.5));
 await ctx.resume();await s2;const second=Math.round(ctx.currentTime*RATE);
 const c=scheduler.begin("C",640);if(scheduler.schedule(b,new Float32Array(32))!==null)throw Error("stale B");
 scheduler.schedule(c,new Float32Array(256).fill(.125));await ctx.resume();
 const consecutive={suspension_frames:[first,second],channels:report(await render)};
 return {rate:RATE,frames:LENGTH,cases,consecutive,hardware_audio:false};
})()
