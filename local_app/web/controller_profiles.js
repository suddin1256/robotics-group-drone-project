// Share only controller layouts with the app's actual local dashboard iframe.
// This keeps standalone setup (8000) and flight dashboard (8082) in sync.
function validSharedControllerProfile(key,value){
 if(typeof key!=='string'||!key.startsWith('tello-controller:')||key.length>700||typeof value!=='string'||value.length>4096)return false;
 try{
  const profile=JSON.parse(value),l=profile.layout;
  return typeof profile.custom==='boolean'&&!!l&&Array.isArray(l.axes)&&l.axes.length===4&&new Set(l.axes).size===4&&l.axes.every(i=>Number.isInteger(i)&&i>=0&&i<64)&&Array.isArray(l.invert)&&l.invert.length===4&&l.invert.every(v=>typeof v==='boolean')&&Array.isArray(l.buttons)&&l.buttons.length===3&&new Set(l.buttons).size===3&&l.buttons.every(i=>Number.isInteger(i)&&i>=0&&i<128)&&(!l.centers||(Array.isArray(l.centers)&&l.centers.length===4&&l.centers.every(v=>Number.isFinite(v)&&Math.abs(v)<.35)));
 }catch(error){return false;}
}
window.addEventListener('message',event=>{
 const frame=document.getElementById('flightFrame');
 if(!frame||event.source!==frame.contentWindow||!frame.src)return;
 let origin;try{const u=new URL(frame.src);if(u.protocol!=='http:'||!['localhost','127.0.0.1'].includes(u.hostname))return;origin=u.origin;}catch(error){return;}
 if(event.origin!==origin||!event.data||typeof event.data.nonce!=='string')return;
 const data=event.data;
 if(data.type==='tello-controller-request'){
  const profiles=[];
  try{for(let i=0;i<localStorage.length&&profiles.length<64;i++){
   const key=localStorage.key(i),value=localStorage.getItem(key);
   if(validSharedControllerProfile(key,value))profiles.push([key,value]);
  }}catch(error){}
  event.source.postMessage({type:'tello-controller-profiles',nonce:data.nonce,profiles},origin);
 }else if(data.type==='tello-controller-save'&&validSharedControllerProfile(data.key,data.value)){
  let saved=true;try{localStorage.setItem(data.key,data.value);}catch(error){saved=false;}
  event.source.postMessage({type:'tello-controller-saved',nonce:data.nonce,saved},origin);
 }
});
