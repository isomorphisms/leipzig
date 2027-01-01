const fs=require("fs");
function midi(path){
 const b=fs.readFileSync(path),ppq=b.readUInt16BE(12), tracks=b.readUInt16BE(10),notes=[],meta=[],meter=[];
 let p=14;
 function vlq(){let v=0;do{v=v*128+(b[p]&127)}while(b[p++]&128);return v}
 for(let i=0;i<tracks;i++){
  if(b.toString("ascii",p,p+4)!=="MTrk") throw Error('track')
  let end=p+8+b.readUInt32BE(p+4),t=0,status,held={};
  p+=8
  while(p<end){
   t+=vlq()
   if(b[p]&128) status=b[p++]
   if(status===255){const type=b[p++],n=vlq();if(type<8)meta.push([i,t,type,b.toString("utf8",p,p+n)]);if(type===88)meter.push([i,t,b[p],2**b[p+1]]);p+=n;continue}
   if(status===240||status===247){const size=vlq();p+=size;continue}
   const ch=status&15,s=status>>4,k=b[p++],v=(s===12||s===13)?0:b[p++],id=ch+'-'+k;
   if(s===9&&v!==0){(held[id]??=[]).push(t)}
   else if(s===8||s===9){const start=held[id]?.shift(); if(start===undefined)throw Error('dangling');notes.push({track:i,ch,k,start:4*start/ppq,d:4*(t-start)/ppq})}
  }
  if(Object.values(held).some(h=>h.length))throw Error('held')
 }
 notes.sort((a,b)=>a.start-b.start||a.track-b.track||b.k-a.k)
 return {notes,meta,meter,ppq}
}
module.exports=midi;
