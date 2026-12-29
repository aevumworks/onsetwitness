// Coalesce contiguous mono PCM source frames to exact output-clock boundaries.
// One instance per uninterrupted source stream. Does not resample waveform.
globalThis.createPcmRateGrid=function(sourceRate,outputRate){
 const valid=r=>Number.isSafeInteger(r)&&r>=8000&&r<=192000;
 if(!valid(sourceRate)||!valid(outputRate))throw Error("invalid rates");
 function gcd(a,b){while(b){[a,b]=[b,a%b]}return a}
 const quantum=sourceRate/gcd(sourceRate,outputRate);
 let carry=new Int16Array(0),closed=false;
 return {
  quantum,
  push(samples){
   if(closed)throw Error("closed");
   if(!(samples instanceof Int16Array)||samples.length===0||samples.length>65536)
    throw Error("invalid PCM");
   const all=new Int16Array(carry.length+samples.length);
   all.set(carry);all.set(samples,carry.length);
   const n=all.length-all.length%quantum;
   carry=all.slice(n);
   return all.slice(0,n);
  },
  finish(){
   if(closed)throw Error("closed");
   closed=true;
   const residual=carry;carry=new Int16Array(0);
   return residual; // explicit, unaligned end; caller decides how to render
  },
  pendingFrames(){return carry.length}
 };
};
