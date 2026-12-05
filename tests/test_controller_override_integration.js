// Verify real dashboard input packets with a fake DOM/network, never a drone.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../ros/dashboard.html'),'utf8');
const source=html.slice(html.indexOf("const pad=document.getElementById('pad')"),html.indexOf('async function refreshControl()'));
const elements=new Map(),events={},packets=[];
function element(id){
 if(!elements.has(id))elements.set(id,{textContent:'',value:id==='launchSurface'?'ground':'',style:{},checked:false,open:false,addEventListener(){},focus(){}});
 return elements.get(id);
}
const window={addEventListener(name,fn){events[name]=fn;}};
const document={hidden:false,hasFocus:()=>true,getElementById:element,addEventListener(name,fn){events[name]=fn;}};
const context={window,document,HTMLElement:class {},navigator:{getGamepads:()=>[]},createControllerSetup:()=>({update(){}}),setInterval(){},console,require,fetch:async(url,options)=>{packets.push(JSON.parse(options.body));return {ok:true};}};
context.packets=packets;context.elements=elements;context.events=events;
const tests=`
(async()=>{
const assert=require('node:assert/strict');
controllerSetup.open=true;
setControls(true);assert.equal(active(),false);assert.equal(packets.length,0);
requestAction('toggle_flight');assert.equal(packets.length,0);
window.onkeydown({key:'w',target:{},preventDefault(){}});assert.equal(held.size,0);
controllerSetup.open=false;
setControls(true);assert.equal(active(),true);
held.add('ArrowUp');controllerKeys=['s'];await send();
assert.equal(packets.at(-1).keys.join(','),'ArrowUp'); // keyboard wins over controller
held.clear();await send();assert.equal(packets.at(-1).keys.join(','),'s');
events.blur();assert.equal(active(),false);assert.equal(packets.at(-1).keys.length,0);assert.equal(packets.at(-1).enabled,false);
assert.equal(packets.at(-1).action,'stop');
setControls(true);controller.index=0;
events.gamepaddisconnected({gamepad:{index:0}});
assert.equal(active(),false);assert.equal(packets.at(-1).enabled,false);
setControls(true);document.hidden=true;events.visibilitychange();assert.equal(active(),false);
document.hidden=false;
setControls(true);document.getElementById('controllerEnabled').checked=true;
const gamepad={id:'Xbox',index:0,mapping:'standard',connected:true,axes:[0,0,0,0],buttons:Array.from({length:16},()=>({pressed:false}))};
navigator.getGamepads=()=>[gamepad];controllerArmUntil=Date.now()+1000;sampleController();
controller.armStarted=Date.now()-2100;gamepad.axes=[1,1,-1,1];gamepad.buttons[4].pressed=true;sampleController();
assert.equal(packets.at(-1).action,'toggle_flight');assert.equal(packets.at(-1).keys.length,0);
assert.equal(packets.at(-1).enabled,true);
resetController();gamepad.axes=[0,0,0,0];gamepad.buttons[4].pressed=false;sampleController();
controllerArmUntil=0;controller.armStarted=Date.now()-2100;gamepad.axes=[1,1,-1,1];gamepad.buttons[4].pressed=true;
const beforeBlocked=packets.length;sampleController();assert.equal(packets.length,beforeBlocked);assert.equal(controllerKeys.length,0);
window.TELLO_PLAYBACK_ONLY=true;
setControls(true);await send();assert.equal(packets.at(-1).enabled,false);assert.equal(packets.at(-1).keys.length,0);
const count=packets.length;requestAction('toggle_flight');assert.equal(packets.length,count);
console.log('Setup, keyboard priority, focus loss, disconnect and playback input packet tests passed');
})()
`;
Promise.resolve(vm.runInNewContext(source+tests,context)).catch(error=>{console.error(error);process.exitCode=1;});
