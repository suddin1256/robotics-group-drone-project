const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('ros/supervisor_ui.js','utf8').replace(/refreshSupervisor\(\);\s*$/,'');
function setup(modes){
 const elements=new Map(),requests=[],events=[];
 const get=id=>{if(!elements.has(id))elements.set(id,{value:id==='avoidanceMode'?'step':'planner',textContent:'',hidden:false,disabled:false,setAttribute(){},addEventListener(name,fn){this[name]=fn;}});return elements.get(id);};
 const c=vm.createContext({window:{TELLO_AVOIDANCE_MODES:modes},document:{getElementById:get,body:{classList:{toggle(){}}}},held:{clear(){events.push('clear');}},resetController(){events.push('reset');},send:async()=>{events.push('stop');},active:()=>true,setTimeout(){},Date,fetch:async(url,options)=>{if(options?.body)requests.push(JSON.parse(options.body));return {ok:true,json:async()=>({stamp_ns:Date.now()*1e6,avoidance_paused:true,step_scan:{},commanded_rc:[0,0,0,0]})};}});
 vm.runInContext(source,c);return {c,get,requests,events};
}
(async()=>{
 let t=setup(['step']);assert.equal(t.get('avoidanceModeLabel').hidden,true);
 vm.runInContext('supervisorView={avoidance_paused:true}',t.c);await vm.runInContext('toggleAvoidance()',t.c);
 assert.equal(JSON.stringify(t.requests.pop()),JSON.stringify({step_experiment:true}));assert.ok(t.events.includes('stop'));
 vm.runInContext('supervisorView={avoidance_paused:false}',t.c);await vm.runInContext('toggleAvoidance()',t.c);
 assert.equal(JSON.stringify(t.requests.pop()),JSON.stringify({avoidance_paused:true,autonomy:'stop'}));
 t=setup(['step','continuous']);assert.equal(t.get('avoidanceModeLabel').hidden,false);t.get('avoidanceMode').value='continuous';
 vm.runInContext('supervisorView={avoidance_paused:true}',t.c);await vm.runInContext('toggleAvoidance()',t.c);
 assert.equal(JSON.stringify(t.requests.pop()),JSON.stringify({step_mode:false,avoidance_paused:false}));
 await t.get('avoidanceMode').change();assert.equal(t.requests.pop().avoidance_paused,true);
 await vm.runInContext('refreshSupervisor()',t.c);assert.equal(t.get('avoidanceToggle').textContent,'Object avoidance: OFF');
 vm.runInContext('window.TELLO_PLAYBACK_ONLY=true',t.c);const count=t.requests.length;await vm.runInContext('toggleAvoidance()',t.c);assert.equal(t.requests.length,count);
 const html=fs.readFileSync('ros/dashboard.html','utf8');assert.equal((html.match(/id="avoidanceToggle"/g)||[]).length,1);
 assert.equal(html.includes('id="stepModeToggle"'),false);assert.equal(html.includes('id="stepExperimentToggle"'),false);
 console.log('Single avoidance toggle, profile mode selector, mode-change stop and playback guards passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
