// Exercise the actual dashboard mapping logic without sending flight input.
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../ros/dashboard.html'),'utf8');
const source=html.split('// BEGIN GAMEPAD OVERRIDE')[1].split('// END GAMEPAD OVERRIDE')[0];
vm.runInNewContext(source+`
const assert=require('node:assert/strict');
const c=new ControllerOverride();
const layout={axes:[3,2,1,0],invert:[true,false,false,true],buttons:[7,5,2]};
const p={index:1,id:'PocketPad',mapping:'',connected:true,axes:[0,0,0,0],buttons:Array.from({length:10},()=>({pressed:false}))};
assert.equal(validControllerLayout(layout),true);
assert.equal(validControllerLayout({...layout,buttons:[7,7,2]}),false);
assert.equal(validControllerLayout({...layout,axes:[3,3,1,0]}),false);
assert.equal(validControllerLayout({...layout,invert:[0,0,0,0]}),false);
c.configure(layout,'PocketPad',true);
c.sample([p],true);
p.buttons[7].pressed=true;p.axes[3]=1;p.axes[0]=1;
assert.deepEqual(c.sample([p],true).keys,['a','ArrowUp']);
p.buttons[7].pressed=false;
assert.deepEqual(c.sample([p],true).keys,[]);
p.buttons[5].pressed=true;
assert.equal(c.sample([p],true).action,'stop');
assert.equal(c.sample([p],true).action,null);
p.buttons[5].pressed=false;p.axes=[0,0,0,0];c.sample([p],true);
p.buttons[2].pressed=true;assert.equal(c.sample([p],true).action,'land');
assert.equal(c.sample([],true).lost,true);
// A saved custom layout must never silently apply to another controller.
const xbox={...p,id:'Xbox',mapping:'standard'};
assert.deepEqual(c.sample([xbox],true).keys,[]);
assert.equal(c.index,null);
// Invalid or unavailable bindings cannot move or issue actions.
c.configure({...layout,buttons:[7,7,2]},'PocketPad',true);
assert.equal(c.sample([p],true).action,null);
assert.deepEqual(c.sample([p],true).keys,[]);
c.configure({...layout,axes:[12,2,1,0]},'PocketPad',true);
assert.deepEqual(c.sample([p],true).keys,[]);
console.log('Custom controller layout tests passed');
`,{require,console});
