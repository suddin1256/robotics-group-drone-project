const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../ros/dashboard.html'),'utf8');
const source=html.split('// BEGIN GAMEPAD OVERRIDE')[1].split('// END GAMEPAD OVERRIDE')[0];
vm.runInNewContext(source+`
const assert=require('node:assert/strict');
const p={id:'Xbox',index:0,mapping:'standard',connected:true,axes:[0,0,0,0],buttons:Array.from({length:16},()=>({pressed:false}))};
const c=new ControllerOverride();
const sample=(now,canArm=true)=>c.sample([p],true,{now,canArm});
const neutral=now=>{p.axes=[0,0,0,0];p.buttons.forEach(b=>b.pressed=false);return sample(now);};
const gesture=()=>{p.axes=[1,1,-1,1];p.buttons[4].pressed=true;};
neutral(0);gesture();
assert.equal(sample(10).action,null);assert.deepEqual(sample(1900).keys,[]);
assert.equal(sample(2009).action,null);
assert.equal(sample(2010).action,'toggle_flight');
assert.equal(sample(9000).action,null); // Cannot repeat while sticks remain held.
neutral(10000);gesture();sample(10010);
p.buttons[4].pressed=false;assert.equal(sample(11999).action,null);
p.buttons[4].pressed=true;assert.equal(sample(12000).action,null); // Restarts full countdown.
assert.equal(sample(13999).action,null);assert.equal(sample(14000).action,'toggle_flight');
neutral(15000);gesture();assert.equal(sample(15010,false).action,null);
assert.deepEqual(sample(25000,false).keys,[]); // No movement when telemetry/phase blocks arming.
assert.equal(sample(25010,true).action,null);assert.equal(sample(27010,true).action,'toggle_flight');
neutral(28000);gesture();sample(28010);p.buttons[1].pressed=true;
assert.equal(sample(29999).action,'stop'); // Hover has priority over arm gesture.
neutral(30000);gesture();assert.equal(sample(30010).action,null);
assert.equal(sample(32010).action,'toggle_flight'); // Cancellation reset the timer.
neutral(33000);gesture();sample(33010);
c.sample([p],false,{now:35010,canArm:true});assert.equal(sample(36000).action,null); // Focus/controls loss.
neutral(37000);gesture();sample(37010);
assert.equal(sample(39010,false).action,null);assert.equal(sample(39011,true).action,null);
// Custom mappings use the learned directions, not raw HID axis order.
const layout={axes:[3,1,0,2],invert:[true,true,false,false],buttons:[8,0,3]};
c.configure(layout,p.id,true);p.axes=[0,0,0,0];p.buttons.forEach(b=>b.pressed=false);sample(40000);
p.axes=[-1,-1,1,-1];p.buttons[8].pressed=true;
assert.equal(sample(40010).action,null);assert.equal(sample(42010).action,'toggle_flight');
// Holding the physical gesture at initial enable cannot arm until centered first.
c.reset();assert.equal(sample(50000).action,null);assert.equal(sample(55000).action,null);
console.log('Arming duration, neutral latch, deadman, stale status, cancellation and custom mapping tests passed');
`,{require,console});
