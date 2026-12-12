async function refreshMarkers(){
 const text=document.getElementById('markerStatus'),image=document.getElementById('markerPreview');
 try{
  const response=await fetch('/marker-status.json?t='+Date.now(),{cache:'no-store'});
  if(!response.ok)throw Error('Marker worker unavailable; start a session with vision enabled.');
  const data=await response.json(),age=Date.now()/1000-Number(data.image_stamp_ns)/1e9;
  if(!Number.isFinite(age)||age<-.1||age>.5||data.state!=='observing')throw Error(data.reason||'Marker frame stale — no current position.');
  image.hidden=false;image.src='/marker-preview.jpg?t='+Date.now();
  const lines=(data.markers||[]).map(m=>`ID ${m.id}: range ${(m.range_m/.3048).toFixed(2)} ft · marker-plane distance ${(m.wall_normal_distance_m/.3048).toFixed(2)} ft · ${m.edge_px.toFixed(0)} px · ${m.stable_for_testing?'stable estimate':m.pose_usable_for_testing?'settling':'coarse/small marker — precise pose unavailable'}`);
  text.textContent=(lines.length?lines.join('\n'):'No known marker visible.')+'\n'+
   (data.home_reference_saved?'Grounded ID 0 camera reference saved.':'ID 0 need not be visible from launch; visual launch association is checked separately below.')+
   '\nRoom alignment: '+data.room_alignment+'. Manual teaching only; no autonomous movement.';
  const preview=document.getElementById('returnPreviewStatus'),r=data.return_preview||{};
  const source=r.localization_source==='marker_recovery'?'Marker-assisted recovery':'Visual SLAM';
  const recovery=r.marker_recovery||r;
  if(preview)preview.textContent=r.state==='estimate'?`${source}${r.marker_ids?' · IDs '+r.marker_ids.join(', '):''}\nEstimated distance to launch camera: ${(r.distance_to_launch_camera_m/.3048).toFixed(2)} ft\nCamera-relative bearing: ${r.camera_bearing_deg.toFixed(1)} degrees\n${r.proposal}\n${r.reference_note}\nPREVIEW ONLY — no flight commands.`:(r.reason||'Waiting for return estimate; no flight commands.')+'\nMarker recovery: '+(recovery.reason||'waiting')+(recovery.learned_marker_ids?.length?' · learned IDs '+recovery.learned_marker_ids.join(', '):'');
 }catch(error){image.hidden=true;text.textContent=error.message;const preview=document.getElementById('returnPreviewStatus');if(preview)preview.textContent='Current position unavailable — no return estimate or commands.';}
 setTimeout(refreshMarkers,250);
}
refreshMarkers();
