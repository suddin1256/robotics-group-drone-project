let supervisorView=null;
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
  await supervisorSetting({avoidance_paused:!supervisorView.avoidance_paused});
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
  const paused=data.avoidance_paused===true;
  document.body.classList.toggle('avoidance-paused',paused);
  document.getElementById('avoidanceBanner').hidden=!paused;
  const button=document.getElementById('avoidanceToggle');
  button.textContent=paused?'Resume obstacle avoidance':'Pause obstacle avoidance (manual only)';
  button.setAttribute('aria-pressed',String(paused));button.disabled=!!window.TELLO_PLAYBACK_ONLY;
  document.getElementById('autonomyResume').disabled=!!window.TELLO_PLAYBACK_ONLY||paused||!active();
  document.getElementById('autonomyStop').disabled=!!window.TELLO_PLAYBACK_ONLY;
  document.getElementById('supervisorStatus').textContent=
   `${paused?'AVOIDANCE PAUSED':'Avoidance active'} · Input: ${data.selected_input} · Autonomy: ${data.autonomy_enabled?'ENABLED':'OFF'}\n`+
   `${data.reason}\n`+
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
