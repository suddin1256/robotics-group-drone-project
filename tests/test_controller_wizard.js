const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.join(__dirname,'..');
const control=fs.readFileSync(path.join(root,'ros/dashboard.html'),'utf8').split('// BEGIN GAMEPAD OVERRIDE')[1].split('// END GAMEPAD OVERRIDE')[0];
const wizard=fs.readFileSync(path.join(root,'ros/controller_setup.js'),'utf8').split('// BEGIN CONTROLLER WIZARD')[1].split('// END CONTROLLER WIZARD')[0];
vm.runInNewContext(control+wizard+`
const assert=require('node:assert/strict');
const pad=()=>({id:'PocketPad',index:2,mapping:'',connected:true,axes:[.03,-.04,0,.02],buttons:Array.from({length:12},()=>({pressed:false}))});
const p=pad(),w=new ControllerWizard(p);
const tick=(n=14)=>{for(let i=0;i<n;i++)w.update(p);};
// Held buttons cannot be captured as the initial centered state.
p.buttons[3].pressed=true;tick();assert.equal(w.baseline,null);
p.buttons[3].pressed=false;tick();assert.notEqual(w.baseline,null);
const center=()=>{p.axes=[.03,-.04,0,.02];p.buttons.forEach(b=>b.pressed=false);tick(7);};
// Deliberately shuffled and inverted HID axes.
p.axes[3]=-1;w.update(p);assert.equal(w.step,1);
tick();assert.equal(w.step,1); // Holding an input cannot skip prompts.
center();p.axes[3]=1;w.update(p);assert.equal(w.step,1); // Duplicate axis ignored.
center();p.axes[1]=1;w.update(p);assert.equal(w.step,2);
center();p.axes[0]=1;w.update(p);
center();p.axes[2]=-1;w.update(p);
center();p.buttons[8].pressed=true;w.update(p);
center();p.buttons[8].pressed=true;w.update(p);assert.equal(w.step,5); // Duplicate button.
center();p.buttons[0].pressed=true;p.buttons[3].pressed=true;w.update(p);assert.equal(w.step,5); // Ambiguous press.
center();p.buttons[0].pressed=true;w.update(p);
center();p.buttons[3].pressed=true;w.update(p);
assert.equal(w.finished,false); // Final button must be released too.
center();assert.equal(w.finished,true);assert.equal(validControllerLayout(w.layout),true);
assert.deepEqual(w.layout.axes,[3,1,0,2]);
assert.deepEqual(w.layout.invert,[true,true,false,false]);
assert.deepEqual(w.layout.buttons,[8,0,3]);
// The learned layout really drives the intended logical controls.
const c=new ControllerOverride();c.configure(w.layout,p.id,true,p.index);
c.sample([p],true);p.buttons[8].pressed=true;p.axes[2]=-1;
assert.deepEqual(c.sample([p],true).keys,['ArrowUp']);
c.uiBlocked=true;assert.deepEqual(c.sample([p],true).keys,[]);
assert.equal(c.sample([p],true).action,null);
c.uiBlocked=false;p.axes[2]=NaN;assert.equal(c.sample([p],true).lost,true);
const disconnected=new ControllerWizard(pad());disconnected.update(null);assert.match(disconnected.error,/disconnected/);
const swapped=new ControllerWizard(pad());swapped.update({...pad(),index:3});assert.match(swapped.error,/changed/);
// Analog triggers may also expose an auxiliary axis. Only mapped sticks must
// stay centered when learning a button, so trigger buttons remain usable.
const triggerPad=pad();triggerPad.axes.push(-1);
const triggerWizard=new ControllerWizard(triggerPad);
triggerWizard.baseline=triggerPad.axes.slice();triggerWizard.needsRelease=false;
triggerWizard.step=4;triggerWizard.layout.axes=[0,1,2,3];
triggerPad.axes[4]=1;triggerPad.buttons[6].pressed=true;triggerWizard.update(triggerPad);
assert.equal(triggerWizard.step,5);assert.equal(triggerWizard.layout.buttons[0],6);
// Wrong index cannot silently take over even if the device ID is identical.
const other=pad();c.configure(w.layout,p.id,true,1);
assert.deepEqual(c.sample([other],true).keys,[]);
console.log('Guided mapping, input gates, identity and disconnect tests passed');
`,{require,console});
