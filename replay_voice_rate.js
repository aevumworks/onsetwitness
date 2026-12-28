(async ()=>{
 const rate=48000,frames=2048,start=128;
 const rows=[];
 for(const sourceRate of [16000,24000,48000])for(const preserve of [false,true]){
  const ctx=new OfflineAudioContext(2,frames,rate);
  const merger=ctx.createChannelMerger(2);merger.connect(ctx.destination);
  const sourceFrames=sourceRate/100;
  const useRate=preserve?sourceRate:rate;
  let cursor=start;
  let channel=0;
  const scheduler=createVoiceSchedule(ctx,node=>node.connect(merger,0,channel++));
  const grant=preserve?scheduler.begin("fixture",start,sourceRate):null;
  for(let i=0;i<2;i++){
   if(preserve){
    const position=scheduler.schedule(grant,new Float32Array(sourceFrames).fill(i===0?.25:-.25));
    if(position.startFrame!==cursor)throw Error("cursor mismatch");
    cursor=position.endFrame;continue;
   }
   const buf=ctx.createBuffer(1,sourceFrames,useRate);buf.getChannelData(0).fill(i===0?.25:-.25);
   const node=ctx.createBufferSource();node.buffer=buf;node.connect(merger,0,i);
   node.start(cursor/rate);cursor+=Math.round(buf.duration*rate);
  }
  const b=await ctx.startRendering();
  const extent=channel=>{
   const data=b.getChannelData(channel);
   const indices=[];for(let i=0;i<data.length;i++)if(Math.abs(data[i])>.125)indices.push(i);
   return [indices[0],indices.at(-1)+1,indices.length];
  };
  rows.push({source_rate:sourceRate,preserve,source_frames:sourceFrames,reported_end:cursor,
             first:extent(0),second:extent(1)});
 }
 const ctx=new OfflineAudioContext(1,64,rate);
 const scheduler=createVoiceSchedule(ctx,node=>node.connect(ctx.destination));
 const grant=scheduler.begin("fixture",0,44100);
 let rejection=false;try{scheduler.schedule(grant,new Float32Array(1).fill(.25));}catch(e){rejection=true;}
 if(!rejection)throw Error("fractional chunk admitted");
 return {rows,fractional_chunk_refused:rejection};
})()
