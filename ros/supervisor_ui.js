let supervisorView=null;
const avoidanceModes=window.TELLO_AVOIDANCE_MODES||['step'];
const avoidanceSelect=document.getElementById('avoidanceMode');
document.getElementById('avoidanceModeLabel').hidden=!avoidanceModes.includes('continuous');
function avoidanceMode(){return avoidanceModes.includes('continuous')&&avoidanceSelect.value==='continuous'?'continuous':'step';}
function avoidanceHelp(){
 document.getElementById('avoidanceModeHelp').textContent=avoidanceMode()==='step'?
  'Step and rescan: manually take off, keep controls neutral, then turn ON. Hold forward for repeated estimated 2 ft steps, braking before the 2 ft budget. Estimated 4 ft plus margin required. Each completed step stops, settles and waits for a new scan before continuing. Release forward to stop; faults require release or re-enabling. Person detection limit: 1 second. Experimental session expires after 2 minutes; cycle OFF/ON to restart. Estimates are not collision protection. OFF bypasses object stops. Sideways/backward/vertical motion is unprotected.':
  'Continuous: forward input is filtered continuously, without fixed steps. Requires validated distance and fresh perception. Current model depth remains unvalidated and may block forward input even on faster hardware. OFF bypasses object stops. Sideways/backward/vertical motion is unprotected.';
}
avoidanceHelp();
avoidanceSelect.addEventListener('change',async()=>{
 avoidanceHelp();if(window.TELLO_PLAYBACK_ONLY)return;
 try{held.clear();resetController();await send('stop');await supervisorSetting({avoidance_paused:true,autonomy:'stop'});}
 catch(error){document.getElementById('stepModeStatus').textContent=error.message;}
});
async function supervisorSetting(data){
 const response=await fetch('/supervisor',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 if(!response.ok)throw Error('Supervisor setting was not accepted');
}
async function toggleAvoidance(){
 if(window.TELLO_PLAYBACK_ONLY||!supervisorView)return;
 const button=document.getElementById('avoidanceToggle');button.disabled=true;
 try{
  // Release any movement before changing a live interlock. This is also a
  // human takeover, so disabling avoidance cannot resume an old flight plan.
  held.clear();resetController();await send('stop');
  const setting=!supervisorView.avoidance_paused?{avoidance_paused:true,autonomy:'stop'}:
   avoidanceMode()==='step'?{step_experiment:true}:{step_mode:false,avoidance_paused:false};
  await supervisorSetting(setting);
 }catch(error){document.getElementById('supervisorStatus').textContent=error.message;}
}
async function resumeAutonomy(){
 if(window.TELLO_PLAYBACK_ONLY||!active()){
  document.getElementById('supervisorStatus').textContent='Enable dashboard controls and keep this window focused before requesting autonomy.';return;
 }
 try{
  held.clear();resetController();await send();
  await supervisorSetting({autonomy:'resume',source:document.getElementById('autonomySource').value});
 }catch(error){document.getElementById('supervisorStatus').textContent=error.message;}
}
async function stopAutonomy(){
 if(window.TELLO_PLAYBACK_ONLY)return;
 try{held.clear();resetController();await send('stop');await supervisorSetting({autonomy:'stop'});}
 catch(error){document.getElementById('supervisorStatus').textContent=error.message;}
}
document.getElementById('autonomySource').addEventListener('focus',()=>{held.clear();resetController();send('stop').catch(()=>{});});
async function refreshSupervisor(){
 try{
  const response=await fetch('/supervisor-status.json?t='+Date.now(),{cache:'no-store'});
  if(!response.ok)throw Error('Command supervisor unavailable');
  const data=await response.json(),age=Date.now()/1000-data.stamp_ns/1e9;
  if(!Number.isFinite(age)||age<-.1||age>1)throw Error('Command supervisor status stale');
  supervisorView=data;
  const step=data.step_scan||{};
  const health=data.tracking_health||{};
  document.getElementById('stepExperimentBanner').hidden=!step.experimental_estimates;
  document.getElementById('stepModeStatus').textContent=step.enabled?`${step.phase}: ${step.reason}\nEstimated path travelled: ${(Number(step.estimated_travel_m||0)/.3048).toFixed(2)} ft. Braking begins before the 2 ft budget; actual stopping distance is unverified.`:'Manual step mode off.';
  if(step.needs_reenable)document.getElementById('stepModeStatus').textContent+=`\nSTEP TEST STOPPED. No fallback to continuous movement. Resolve the reason, then cycle Object avoidance OFF/ON.`;
  if(step.experimental_estimates)document.getElementById('stepModeStatus').textContent+=`\nExperimental test expires in ${Math.max(0,Math.ceil(step.test_expires_at-Date.now()/1000))}s. Model clearance is NOT validated.`;
  const paused=data.avoidance_paused===true;
  document.body.classList.toggle('avoidance-paused',paused);
  document.getElementById('avoidanceBanner').hidden=!paused;
  const button=document.getElementById('avoidanceToggle');
  button.textContent=paused?'Object avoidance: OFF':'Object avoidance: ON';
  button.setAttribute('aria-pressed',String(!paused));button.disabled=!!window.TELLO_PLAYBACK_ONLY||!active();
  avoidanceSelect.disabled=!!window.TELLO_PLAYBACK_ONLY;
  document.getElementById('autonomyResume').disabled=!!window.TELLO_PLAYBACK_ONLY||paused||!active();
  document.getElementById('autonomyStop').disabled=!!window.TELLO_PLAYBACK_ONLY;
  document.getElementById('supervisorStatus').textContent=
   `${paused?'AVOIDANCE PAUSED':'Avoidance active'} · Input: ${data.selected_input} · Autonomy: ${data.autonomy_enabled?'ENABLED':'OFF'}\n`+
   `${data.reason}\n`+
   `Visual tracking: ${health.state||'unavailable'} · ${health.matched_landmarks??0} matched landmarks · ${health.reason||'waiting for SLAM observations'}\n`+
   `Forward readiness: ${paused?'manual avoidance bypassed':data.forward_readiness_reason||'current evidence passes checks'}\n`+
   (data.last_forward_stop_reason?`Last forward stop: ${data.last_forward_stop_reason}\n`:'')+
   `Distance: ${data.range_validated?'validated source':'NOT VALIDATED — three-foot clearance is not established'}\n`+
   `Output RC [side, forward, up, yaw]: ${data.commanded_rc.join(', ')}\n${data.scope}`;
 }catch(error){
  supervisorView=null;
  document.getElementById('avoidanceToggle').disabled=true;
  document.getElementById('autonomyResume').disabled=true;
  document.getElementById('supervisorStatus').textContent=error.message+' — supervised commands unavailable. Driver timeout remains active.';
 }
 setTimeout(refreshSupervisor,300);
}
refreshSupervisor();
