async function refreshSurface(){
 const node=document.getElementById('surfaceStatus');
 try{
  const response=await fetch('/avoidance-status.json?t='+Date.now(),{cache:'no-store'});
  if(!response.ok)throw Error('Height telemetry unavailable.');
  const data=await response.json(),s=data.height_signals||{},age=Date.now()/1000-Number(s.stamp_ns)/1e9;
  if(!Number.isFinite(age)||age<-.1||age>.6)throw Error('Raw downward-range sample missing or stale; surface unknown.');
  node.textContent=`Raw ToF: ${s.distance_raw} · flag ${s.flag} · ${s.measurement_valid?'positive return; units unvalidated':'invalid return'}\n`+
   `Direction: ${s.range_geometry_reason||'attitude unavailable'}${Number.isFinite(s.tilt_estimate_deg)?' · tilt '+s.tilt_estimate_deg.toFixed(1)+' degrees':''}\n`+
   `Reported height estimate: ${Number.isFinite(s.reported_height_estimate_m)?s.reported_height_estimate_m.toFixed(2)+' m':'unavailable'}\n`+
   `Native visual Z: ${Number.isFinite(s.native_visual_z_m)?s.native_visual_z_m.toFixed(2)+' m (unaligned)':'unavailable'}\n`+
   `Wall-marker camera height: ${Number.isFinite(s.marker_camera_height_estimate_m)?s.marker_camera_height_estimate_m.toFixed(2)+' m (mounting assumptions, unvalidated)':'unavailable'}\n`+
   `Surface: ${s.surface_state||'unknown'} · ${s.reason||'unvalidated'}\nObject landing is not authorized.`;
 }catch(error){node.textContent=error.message;}
 setTimeout(refreshSurface,400);
}
refreshSurface();
