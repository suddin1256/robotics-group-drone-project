// The wizard and preview never send network requests or flight commands.
// BEGIN CONTROLLER WIZARD
const controllerMappingSteps=[
 {kind:'axis',slot:0,sign:1,text:'Move your LEFT stick fully RIGHT (turn right).'},
 {kind:'axis',slot:1,sign:-1,text:'Move your LEFT stick fully UP (climb).'},
 {kind:'axis',slot:2,sign:1,text:'Move your RIGHT stick fully RIGHT (slide right).'},
 {kind:'axis',slot:3,sign:-1,text:'Move your RIGHT stick fully UP (fly forward).'},
 {kind:'button',slot:0,text:'Press the shoulder button you will HOLD to enable movement (LB/L1).'},
 {kind:'button',slot:1,text:'Press the button for HOVER / manual takeover (B/Circle).'},
 {kind:'button',slot:2,text:'Press the button for LAND (Y/Triangle).'}
];
function controllerPadKey(p){return p.id+'|'+p.axes.length+'|'+p.buttons.length;}
function controllerLayoutFits(layout,p){
 return validControllerLayout(layout)&&layout.axes.every(i=>i<p.axes.length&&Number.isFinite(p.axes[i]))&&layout.buttons.every(i=>i<p.buttons.length);
}
class ControllerWizard {
 constructor(p){
  this.key=controllerPadKey(p);this.index=p.index;this.step=0;this.quiet=0;this.baseline=null;
  this.needsRelease=true;this.finished=false;this.error='';
  this.layout={axes:[null,null,null,null],invert:[false,false,false,false],centers:[0,0,0,0],buttons:[null,null,null]};
 }
 update(p){
  if(!p||!p.connected||p.index!==this.index||controllerPadKey(p)!==this.key){this.error='Controller disconnected or changed. Start mapping again.';return;}
  if(this.finished||this.error)return;
  if(p.axes.some(v=>!Number.isFinite(v))){this.error='Invalid stick readings. Reconnect and try again.';return;}
  const down=p.buttons.map((b,i)=>b.pressed?i:-1).filter(i=>i>=0);
  if(this.baseline===null){
   if(down.length){this.quiet=0;return;}
   if(!this.centerCandidate||p.axes.some((v,i)=>Math.abs(v-this.centerCandidate[i])>0.06)){
    this.centerCandidate=Array.from(p.axes);this.quiet=0;return;
   }
   if(++this.quiet>=12){this.baseline=Array.from(p.axes);this.quiet=0;this.needsRelease=false;}
   return;
  }
  const deltas=p.axes.map((v,i)=>v-this.baseline[i]);
  const centered=deltas.every(v=>Math.abs(v)<0.18)&&!down.length;
  if(this.needsRelease){
   this.quiet=centered?this.quiet+1:0;
   if(this.quiet>=6){this.needsRelease=false;this.quiet=0;if(this.step===controllerMappingSteps.length)this.finished=true;}
   return;
  }
  const target=controllerMappingSteps[this.step];
  if(target.kind==='axis'){
   if(down.length)return;
   const candidates=deltas.map((v,i)=>({i,v})).filter(x=>Math.abs(this.baseline[x.i])<0.35).sort((a,b)=>Math.abs(b.v)-Math.abs(a.v));
   const best=candidates[0];
   if(!best||Math.abs(best.v)<0.65||(candidates[1]&&Math.abs(best.v)-Math.abs(candidates[1].v)<0.2))return;
   if(this.layout.axes.includes(best.i))return;
   this.layout.axes[target.slot]=best.i;
   this.layout.invert[target.slot]=Math.sign(best.v)!==target.sign;
   this.layout.centers[target.slot]=this.baseline[best.i];
  }else{
   if(down.length!==1||this.layout.axes.some(i=>Math.abs(deltas[i])>0.2)||this.layout.buttons.includes(down[0]))return;
   this.layout.buttons[target.slot]=down[0];
  }
  this.step++;this.needsRelease=true;this.quiet=0;
 }
 get prompt(){
  if(this.error)return this.error;
  if(this.finished)return 'Mapping complete. Test the diagram, then click Save device layout.';
  if(this.baseline===null)return 'Center both sticks and release every button. Hold still for a moment.';
  if(this.needsRelease)return 'Input captured. Center both sticks and release all buttons to continue.';
  return `Step ${this.step+1} of ${controllerMappingSteps.length}: ${controllerMappingSteps[this.step].text}`;
 }
}
// END CONTROLLER WIZARD

function createControllerSetup({controller,disable}){
 const el=id=>document.getElementById(id),root=el('controllerSetup');
 const deviceSelect=el('controllerDevice'),layoutSelect=el('controllerLayout');
 const standard=()=>({axes:[0,1,2,3],invert:[false,false,false,false],centers:[0,0,0,0],buttons:[4,1,3]});
 let devices=[],signature='',wizard=null,unsaved=false,previewMessageUntil=0,previewMessage='';
 const preview=new ControllerOverride();
 const selected=()=>devices.find(p=>String(p.index)===deviceSelect.value);
 const setText=(id,text)=>{if(el(id).textContent!==text)el(id).textContent=text;};
 const status=text=>setText('controllerSetupStatus',text);
 // The standalone tester uses the app origin; the flight iframe uses another
 // port. Synchronize layouts only with its verified local parent, never '*'.
 let parentOrigin=null;
 const nonce=String(Math.random()).slice(2)+String(Date.now());
 if(window.parent!==window){
  try{const u=new URL(document.referrer);if(u.protocol==='http:'&&['localhost','127.0.0.1'].includes(u.hostname))parentOrigin=u.origin;}catch(error){}
 }
 if(parentOrigin){
  window.addEventListener('message',event=>{
   if(event.source!==window.parent||event.origin!==parentOrigin||event.data?.nonce!==nonce)return;
   if(event.data.type==='tello-controller-profiles'&&Array.isArray(event.data.profiles)){
    try{for(const pair of event.data.profiles.slice(0,64)){
     if(!Array.isArray(pair)||pair.length!==2)continue;
     const [key,value]=pair;
     if(typeof key!=='string'||!key.startsWith('tello-controller:')||key.length>700||typeof value!=='string'||value.length>4096)continue;
     const profile=JSON.parse(value);if(typeof profile.custom==='boolean'&&validControllerLayout(profile.layout))localStorage.setItem(key,value);
    }}catch(error){status('Unable to import saved app layouts. Map this device here instead.');return;}
    load();
   }else if(event.data.type==='tello-controller-saved'&&!event.data.saved)status('Saved in this dashboard only. App storage unavailable; standalone changes will not sync.');
  });
  window.parent.postMessage({type:'tello-controller-request',nonce},parentOrigin);
 }
 const axisLabels=['Left stick horizontal / yaw','Left stick vertical / height','Right stick horizontal / sideways','Right stick vertical / forward'];
 el('controllerBindings').innerHTML=axisLabels.map((label,i)=>`<p><label>${label} — axis <input id="controllerAxis${i}" type="number" min="0" max="63" value="${i}"></label> <label><input id="controllerInvert${i}" type="checkbox"> Invert</label></p>`).join('')+['Hold to move','Hover / manual takeover','Land'].map((label,i)=>`<p><label>${label} — button <input id="controllerButton${i}" type="number" min="0" max="127" value="${[4,1,3][i]}"></label></p>`).join('');
 let centers=[0,0,0,0];
 function fields(layout){
  layout.axes.forEach((v,i)=>{el('controllerAxis'+i).value=v??'';el('controllerInvert'+i).checked=layout.invert[i];});
  layout.buttons.forEach((v,i)=>{el('controllerButton'+i).value=v??'';});
  centers=layout.centers||[0,0,0,0];
  for(const input of el('controllerBindings').querySelectorAll('input'))input.disabled=layoutSelect.value==='standard'||!!wizard;
 }
 function readFields(){
  const number=id=>el(id).value.trim()===''?null:Number(el(id).value);
  return {axes:[0,1,2,3].map(i=>number('controllerAxis'+i)),invert:[0,1,2,3].map(i=>el('controllerInvert'+i).checked),centers:centers.slice(),buttons:[0,1,2].map(i=>number('controllerButton'+i))};
 }
 function stopWizard(message){
  wizard=null;el('cancelControllerWizard').hidden=true;el('startControllerWizard').disabled=false;
  fields(readFields());if(message)setText('controllerWizardStep',message);
 }
 function configure(layout,p,custom){
  controller.configure(layout,p?.id||null,custom,p?.index??null);
  preview.configure(layout,p?.id||null,custom,p?.index??null);
 }
 function load(){
  disable();stopWizard();unsaved=false;
  const p=selected();let saved=null;
  if(p){try{saved=JSON.parse(localStorage.getItem('tello-controller:'+controllerPadKey(p))||localStorage.getItem('tello-controller:'+p.id));}catch(error){}}
  const custom=!!(p&&saved?.custom&&controllerLayoutFits(saved.layout,p));
  const known=!!p&&p.mapping==='standard';
  const layout=custom?saved.layout:standard();
  layoutSelect.value=custom||!known?'custom':'standard';
  fields(layout);configure(layout,p,custom);
  controller.uiBlocked=!p||(!custom&&!known);
  status(!p?'Press a controller button to detect it.':custom?'Saved custom layout loaded.':known?'Browser-standard layout detected. No mapping needed.':'Nonstandard controller: run guided mapping and save before flying.');
  setText('controllerWizardStep',custom||known?'Use the diagram below to check your controls.':'Choose Start guided mapping.');
  el('saveController').disabled=!p||(!custom&&!known);
 }
 root.addEventListener('toggle',()=>{if(root.open)disable();else stopWizard('Setup closed.');});
 deviceSelect.addEventListener('change',load);
 layoutSelect.addEventListener('change',()=>{
  disable();stopWizard();unsaved=true;fields(standard());
  // A draft layout must never be used for flight before an explicit save.
  configure(standard(),selected(),false);
  controller.uiBlocked=true;
  el('saveController').disabled=layoutSelect.value==='custom';
  status('Layout changed. Complete mapping and save before enabling controller input.');
 });
 el('startControllerWizard').onclick=()=>{
  disable();const p=selected();if(!p){status('Connect your controller and press a button first.');return;}
  if(p.axes.length<4||p.buttons.length<3){status('This layout needs four stick axes and three distinct buttons. Check the PocketPad HID output.');return;}
  layoutSelect.value='custom';wizard=new ControllerWizard(p);unsaved=true;
  configure(standard(),p,false);fields(wizard.layout);
  controller.uiBlocked=true;
  el('saveController').disabled=true;el('cancelControllerWizard').hidden=false;el('startControllerWizard').disabled=true;
  setText('controllerWizardStep',wizard.prompt);status('Mapping in progress — no flight commands are sent.');
 };
 el('cancelControllerWizard').onclick=()=>{disable();load();status('Mapping cancelled. Previous saved layout restored.');};
 el('controllerBindings').addEventListener('input',()=>{
  disable();unsaved=true;configure(standard(),selected(),false);preview.reset();
  controller.uiBlocked=true;
  el('saveController').disabled=false;status('Unsaved layout. Test it and save before flying.');
 });
 el('saveController').onclick=()=>{
  disable();const p=selected(),custom=layoutSelect.value==='custom',layout=custom?readFields():standard();
  if(wizard||!p||(!custom&&p.mapping!=='standard')||!controllerLayoutFits(layout,p)){
   status('Choose a compatible device and four different valid axes and three different buttons.');return;
  }
  const key='tello-controller:'+controllerPadKey(p),value=JSON.stringify({version:2,custom,layout});
  try{localStorage.setItem(key,value);}catch(error){status('Browser storage unavailable — layout was not saved.');return;}
  if(parentOrigin)window.parent.postMessage({type:'tello-controller-save',nonce,key,value},parentOrigin);
  unsaved=false;configure(layout,p,custom);controller.uiBlocked=false;
  setText('controllerWizardStep','Layout saved. Check the sticks and buttons in the diagram.');
  status('Saved for this device. Close setup, center sticks and release buttons before enabling controls.');
 };
 // Diagram shows logical Xbox controls, including custom PocketPad assignments.
 el('controllerDiagram').innerHTML=`<svg class="controller-diagram" viewBox="0 0 680 350" role="img" aria-label="Live Xbox-style controller diagram. Left stick controls height and yaw; right stick controls horizontal flight; LB enables movement, B hovers, Y lands.">
 <path class="shell" d="M155 82 Q110 76 85 128 L40 272 Q28 330 74 330 Q100 330 148 271 L218 247 L462 247 L532 271 Q580 330 606 330 Q652 330 640 272 L595 128 Q570 76 525 82 Z"/>
 <rect class="control" data-pad-button="6" x="126" y="17" width="98" height="28" rx="9"/><text x="175" y="37">LT</text>
 <rect class="control" data-pad-button="7" x="456" y="17" width="98" height="28" rx="9"/><text x="505" y="37">RT</text>
 <rect class="control" data-pad-role="hold" x="112" y="53" width="125" height="32" rx="10"/><text x="174" y="75">LB · HOLD</text>
 <rect class="control" data-pad-button="5" x="443" y="53" width="125" height="32" rx="10"/><text x="505" y="75">RB</text>
 <circle class="control" cx="176" cy="145" r="39"/><circle class="control" id="controllerLeftStick" cx="176" cy="145" r="23"/>
 <rect class="control" data-pad-button="12" x="222" y="190" width="24" height="24"/><rect class="control" data-pad-button="13" x="222" y="237" width="24" height="24"/>
 <rect class="control" data-pad-button="14" x="198" y="214" width="24" height="24"/><rect class="control" data-pad-button="15" x="246" y="214" width="24" height="24"/>
 <rect class="control" data-pad-button="8" x="290" y="136" width="28" height="22" rx="6"/><text x="304" y="152">▢</text>
 <rect class="control" data-pad-button="9" x="362" y="136" width="28" height="22" rx="6"/><text x="376" y="152">≡</text>
 <circle class="control" data-pad-button="16" cx="340" cy="111" r="15"/>
 <circle class="control" cx="441" cy="226" r="39"/><circle class="control" id="controllerRightStick" cx="441" cy="226" r="23"/>
 <circle class="control" data-pad-button="0" cx="523" cy="178" r="19"/><text x="523" y="184">A</text>
 <circle class="control" data-pad-role="hover" cx="560" cy="141" r="19"/><text x="560" y="147">B</text>
 <circle class="control" data-pad-button="2" cx="486" cy="141" r="19"/><text x="486" y="147">X</text>
 <circle class="control" data-pad-role="land" cx="523" cy="104" r="19"/><text x="523" y="110">Y</text>
 <text class="caption" x="176" y="105">HEIGHT / YAW</text><text class="caption" x="441" y="285">FORWARD / SIDEWAYS</text>
 <text class="caption" x="593" y="177">HOVER</text><text class="caption" x="583" y="103">LAND</text>
 <text class="caption" x="340" y="316">ARM: hold LB + both sticks down and inward · 2 seconds</text></svg>`;
 function draw(p,layout,usable){
  for(const node of root.querySelectorAll('.mapping-target'))node.classList.remove('mapping-target');
  if(wizard&&wizard.baseline&&!wizard.needsRelease&&!wizard.finished){
   const target=controllerMappingSteps[wizard.step];
   const node=target.kind==='axis'?el(target.slot<2?'controllerLeftStick':'controllerRightStick'):root.querySelector('[data-pad-role="'+['hold','hover','land'][target.slot]+'"]');
   node.classList.add('mapping-target');
  }
  for(const node of root.querySelectorAll('[data-pad-button]')){
   const b=p?.buttons[Number(node.dataset.padButton)];
   node.classList.toggle('pressed',!!p&&layoutSelect.value==='standard'&&!!b&&(b.pressed||b.value>0.15));
  }
  ['hold','hover','land'].forEach((role,i)=>root.querySelector('[data-pad-role="'+role+'"]').classList.toggle('pressed',!!p&&usable&&!!p.buttons[layout.buttons[i]]?.pressed));
  const axes=usable?layout.axes.map((a,i)=>Math.max(-1,Math.min(1,(p.axes[a]-(layout.centers?.[i]||0))*(layout.invert[i]?-1:1)))):[0,0,0,0];
  for(const [id,offset] of [['controllerLeftStick',0],['controllerRightStick',2]]){
   el(id).setAttribute('transform',`translate(${axes[offset]*17} ${axes[offset+1]*17})`);
   el(id).classList.toggle('pressed',axes.slice(offset,offset+2).some(v=>Math.abs(v)>.25)||(layoutSelect.value==='standard'&&!!p?.buttons[offset===0?10:11]?.pressed));
  }
 }
 return {update(pads){
  devices=Array.from(pads||[]).filter(p=>p&&p.connected);
  const next=JSON.stringify(devices.map(p=>[p.index,controllerPadKey(p),p.mapping]));
  if(next!==signature){
   signature=next;const previous=deviceSelect.value;
   deviceSelect.replaceChildren();
   if(!devices.length)deviceSelect.add(new Option('Press a controller button to detect it',''));
   for(const p of devices)deviceSelect.add(new Option(p.id,String(p.index)));
   if(devices.some(p=>String(p.index)===previous))deviceSelect.value=previous;
   // Disable on topology changes, including reconnection under a reused index.
   load();
  }
  const p=selected();
  if(!root.open)return;
  if(wizard){
   wizard.update(p);setText('controllerWizardStep',wizard.prompt);
   if(wizard.error){status(wizard.error);stopWizard(wizard.error);el('saveController').disabled=true;}
   else if(wizard.finished){const completed=wizard.layout;stopWizard(wizard.prompt);fields(completed);preview.configure(completed,p.id,true,p.index);el('saveController').disabled=false;status('All seven inputs captured. Verify the diagram, then save.');}
  }
  setText('controllerRaw',p?p.id+'\nAxes: '+p.axes.map((v,i)=>i+': '+v.toFixed(2)).join(' | ')+'\nPressed buttons: '+(p.buttons.map((b,i)=>b.pressed?i:null).filter(i=>i!==null).join(', ')||'none'):'Waiting for controller — press a button');
  const layout=layoutSelect.value==='standard'?standard():readFields();
  const usable=!!p&&controllerLayoutFits(layout,p)&&!wizard&&(!controller.uiBlocked||unsaved);
  draw(p,layout,usable);
  if(usable){
   // Separate interpreter: preview output cannot enter the flight command path.
   if(!preview.custom||preview.selectedIndex!==p.index||JSON.stringify(preview.layout)!==JSON.stringify(layout))preview.configure(layout,p.id,true,p.index);
   const result=preview.sample([p],true,{canArm:true});
   if(result.action==='toggle_flight'){previewMessage='MOTOR ARM request detected — TEST ONLY';previewMessageUntil=Date.now()+2500;}
   const input=p.buttons[layout.buttons[1]]?.pressed?'HOVER input':p.buttons[layout.buttons[2]]?.pressed?'LAND input':result.keys.join(', ')||result.status;
   setText('controllerMapped','TEST ONLY · '+(unsaved?'unsaved layout · ':'')+(Date.now()<previewMessageUntil?previewMessage:input));
  }else setText('controllerMapped','TEST ONLY · '+(wizard?'Mapping in progress':'Complete and save the layout to test movement'));
 }};
}
