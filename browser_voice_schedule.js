// Small receiver-owned Web Audio scheduling prototype.
// The context and destination router are supplied by the trusted application.
globalThis.createVoiceSchedule=function(ctx,route){
 let generation=0,grant=null,nextFrame=0;
 const nodes=new Set();
 const frameNow=()=>Math.ceil(ctx.currentTime*ctx.sampleRate-1e-9);
 return {
  begin(owner,earliestFrame,sourceRate=ctx.sampleRate){
   if(typeof owner!=='string'||!owner||!Number.isSafeInteger(earliestFrame)||earliestFrame<0||!Number.isSafeInteger(sourceRate)||sourceRate<8000||sourceRate>192000)
    throw Error('invalid grant');
   // Invalidate locally BEFORE touching old nodes. A failing stop must not
   // publish a new grant; the application needs to resolve the device state.
   grant=null;
   for(const node of nodes)node.stop(ctx.currentTime);
   nodes.clear();
   nextFrame=Math.max(earliestFrame,frameNow());
   grant=Object.freeze({owner,generation:++generation,sourceRate});
   return grant;
  },
  schedule(token,data){
   if(token!==grant||grant===null)return null;
   if(!(data instanceof Float32Array)||data.length===0||data.length>65536)
    throw Error('invalid PCM buffer');
   // Do not silently round the time of every short source chunk.
   const outputFrames=data.length*ctx.sampleRate/grant.sourceRate;
   if(!Number.isSafeInteger(outputFrames)) throw Error("source chunk requires coalescing or continuous resampling");
   const start=Math.max(nextFrame,frameNow());
   const buffer=ctx.createBuffer(1,data.length,grant.sourceRate);
   buffer.copyToChannel(data,0);
   const node=ctx.createBufferSource();
   node.buffer=buffer;route(node,grant.owner);
   node.start(start/ctx.sampleRate);
   nodes.add(node);
   node.onended=()=>nodes.delete(node);
   nextFrame=start+outputFrames;
   return {startFrame:start,endFrame:nextFrame};
  }
 };
};
