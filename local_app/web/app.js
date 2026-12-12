'use strict';
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state={rooms:[],profiles:[],active:null},profileId=localStorage.getItem('tellotubby-profile') || localStorage.getItem('roomflight-profile'),room=null,lastKey='',viewer=null,polling=false;
let recordingItems=[],recordingsScanned=false,managedRecording=null,deleteRecording=null;
let recordingQuery='',recordingFilterChoice='all';
const date=t=>new Date(t*1000).toLocaleString();
// Show on every page load, including when a profile was previously selected.
const welcome=$('welcomeDialog');
welcome.showModal();
welcome.addEventListener('cancel',event=>event.preventDefault());
let welcomeDismissed=false;
function dismissWelcome(){
 if(welcomeDismissed)return;
 welcomeDismissed=true;clearTimeout(welcomeTimer);
 welcome.classList.add('welcome-fading');
 setTimeout(()=>{welcome.close();welcome.remove();poll();},600);
}
// Backdrop clicks target the modal dialog too, so any click dismisses it.
welcome.addEventListener('click',dismissWelcome);
const welcomeTimer=setTimeout(dismissWelcome,7400);
function toast(message){$('toast').textContent=message;$('toast').hidden=false;setTimeout(()=>$('toast').hidden=true,9000);}
async function api(path,data){const r=await fetch('/api/'+path,{cache:'no-store',...(data?{method:'POST',headers:{'Content-Type':'application/json','X-App-Token':window.APP_TOKEN},body:JSON.stringify(data)}:{})});const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;}
function chosen(){return state.profiles.find(p=>p.id===profileId);}
function buildRunning(job){return ['queued','running','stopping'].includes(job?.state);}
function busy(){return !!state.active||buildRunning(state.background_build);}
function route(){return location.hash.slice(1).split('/');}
function navigate(value){location.hash=value;lastKey='';}
function button(label,action,cls='',extra=''){return `<button class="${cls}" data-action="${action}" ${extra}>${label}</button>`;}
function sessionChip(){if(buildRunning(state.background_build)){$('sessionChip').innerHTML=`<a href="#room/${state.background_build.room_id}/map">Building room in background →</a>`;return;}const a=state.active;$('sessionChip').innerHTML=a?`<a href="#session/${a.id}"><span class="dot"></span>${a.kind==='live'?'Recorded flight':'Playback'} · ${esc(a.state)} →</a>`:'No session running';}
function profileChip(){const p=chosen();$('profileChip').innerHTML=p?`<span class="avatar">${esc(p.name[0].toUpperCase())}</span><strong>${esc(p.name)}</strong> ${button('Change','profile','small')}<p style="font-size:11px;margin:8px 0 0">${esc(p.settings.label)}</p>`:button('Choose profile','profile');}
function roomOptions(selected){return `<option value="">Unassigned</option>${state.rooms.map(r=>`<option value="${r.id}" ${r.id===selected?'selected':''}>${esc(r.name)}</option>`).join('')}<option value="__new__">+ Create a new room…</option>`;}
function recordingById(id){return recordingItems.find(r=>r.id===id)||room?.recordings.find(r=>r.id===id)||(state.active?.recording?.id===id?state.active.recording:null);}
function recordingRows(items){return items.map(r=>`<div class="flight-row"><div><strong>${esc(r.name)}</strong><small>${r.room_id?esc(state.rooms.find(x=>x.id===r.room_id)?.name||r.room_name||'Assigned room'):'Unassigned'}${r.duration_seconds!=null?' · '+Math.floor(r.duration_seconds/60)+'m '+Math.round(r.duration_seconds%60)+'s':''}${r.size_bytes!=null?' · '+(r.size_bytes/1024**2).toFixed(1)+' MiB':''}${r.missing?' · Folder missing':r.incomplete?' · Incomplete recording':''}</small><small style="overflow-wrap:anywhere">${esc(r.path)}</small></div><div class="actions">${button('Preview','preview-recording','',`data-id="${r.id}" ${busy()||r.missing||r.incomplete?'disabled':''}`)}${button('Manage','manage-recording','',`data-id="${r.id}"`)}</div></div>`).join('');}
function recordingsPage(){
 $('breadcrumb').textContent='Workspace / All recordings';
 $('content').innerHTML=`<div class="hero"><div><p class="eyebrow">SORT THE FLIGHT PILE</p><h1>All recordings</h1><p>Preview a flight, choose its room, or clear recordings you no longer need.</p></div>${button('Scan for recordings','scan-recordings')}</div><div class="card"><div class="actions"><input id="recordingSearch" aria-label="Search recordings" placeholder="Search recording name or room"><select id="recordingFilter" aria-label="Filter recordings"><option value="all">All recordings</option><option value="unassigned">Unassigned only</option>${state.rooms.map(r=>`<option value="${r.id}">${esc(r.name)}</option>`).join('')}</select></div><p id="recordingCount"></p><div id="recordingRows"></div></div>`;
 $('recordingSearch').value=recordingQuery;$('recordingFilter').value=recordingFilterChoice;
 $('recordingSearch').oninput=filterRecordings;$('recordingFilter').onchange=filterRecordings;filterRecordings();
}
function filterRecordings(){
 if(!$('recordingRows'))return;
 const query=$('recordingSearch').value.toLowerCase(),filter=$('recordingFilter').value;
 recordingQuery=$('recordingSearch').value;recordingFilterChoice=filter;
 const items=recordingItems.filter(r=>(filter==='all'||filter==='unassigned'&&!r.room_id||filter===r.room_id)&&[r.name,r.room_name,r.path].join(' ').toLowerCase().includes(query));
 $('recordingCount').textContent=`${items.length} shown · ${recordingItems.filter(r=>!r.room_id).length} unassigned`;
 $('recordingRows').innerHTML=recordingRows(items)||'<p>No matching recordings. Scan finds ROS bag folders in Documents/tello-recordings.</p>';
}
function openRecordingManager(recording){
 managedRecording=recording;
 if(!$('recordingManager'))document.body.insertAdjacentHTML('beforeend','<dialog id="recordingManager"></dialog>');
 $('recordingManager').innerHTML=`<div class="modal-body"><h2>${esc(recording.name)}</h2><p style="overflow-wrap:anywhere">${esc(recording.path)}</p><label for="managedRoom">Room</label><select id="managedRoom">${roomOptions(recording.room_id)}</select><input id="managedNewRoom" aria-label="New room name" placeholder="New room name" hidden><p>Unlinking keeps the original files and saved processing results in the recording library.</p><div class="actions">${button('Save room assignment','save-recording-room','primary')}${recording.room_id?button('Unlink from room','unlink-recording'):''}${button('Close','close-recording-manager')}</div><hr><p>Permanent deletion removes the original folder and saved processing results.</p>${button('Delete recording permanently…','confirm-delete-recording','danger',state.active?.recording_id===recording.id?'disabled':'')}</div>`;
 $('managedRoom').onchange=()=>$('managedNewRoom').hidden=$('managedRoom').value!=='__new__';$('recordingManager').showModal();
}
function confirmRecordingDeletion(recording){
 deleteRecording=recording;
 if(!$('deleteRecordingDialog'))document.body.insertAdjacentHTML('beforeend','<dialog id="deleteRecordingDialog"></dialog>');
 $('deleteRecordingDialog').innerHTML=`<div class="modal-body"><h2>Permanently delete this recording?</h2><p>This deletes the original recording folder and its saved processing results. It cannot be undone. The room map will be refreshed.</p><p style="overflow-wrap:anywhere">${esc(recording.path)}</p><label for="deleteRecordingName">Type ${esc(recording.name)} to confirm</label><input id="deleteRecordingName" autocomplete="off"><div class="actions">${button('Cancel','cancel-delete-recording')}${button('Delete permanently','delete-recording','danger')}</div></div>`;$('deleteRecordingDialog').showModal();
}
async function assignRecording(id,selectId,newNameId){
 let roomId=$(selectId).value||null;
 if(roomId==='__new__'){
  const name=$(newNameId).value.trim();if(!name)throw Error('Enter a room name.');
  const created=await api('rooms',{name});state.rooms.push(created);roomId=created.id;
  $(selectId).insertAdjacentHTML('beforeend',`<option value="${created.id}">${esc(created.name)}</option>`);$(selectId).value=created.id;$(newNameId).hidden=true;
 }
 await api('assign-recording',{recording_id:id,room_id:roomId});toast(roomId?'Recording linked to its room.':'Recording unlinked; original files kept.');
 if($('recordingManager')?.open)$('recordingManager').close();
 lastKey='';if(route()[0]==='session')lastKey=location.hash+':active';await poll();
}
function library(){
 $('breadcrumb').textContent='Workspace / Room library';
 $('content').innerHTML=`<div class="hero"><div><p class="eyebrow">YOUR FLIGHTS, IN ONE PLACE</p><h1>Room library</h1><p>Collect flights, revisit recordings, and build a persistent 3D view for each room.</p></div>${button('+ Create room','new-room','primary')}</div><div class="section-label">${state.rooms.length} ROOM${state.rooms.length===1?'':'S'} · SAVED ON THIS LAPTOP</div><div class="cards">${state.rooms.map(r=>`<a class="card room-card" href="#room/${r.id}/flights"><div class="room-icon">▱</div><h3>${esc(r.name)}</h3><p>${r.flights} saved flight${r.flights===1?'':'s'} · ${r.maps} map capture${r.maps===1?'':'s'}</p><span class="row"><small>Open room</small><span>↗</span></span></a>`).join('')}</div>${state.rooms.length?'':`<div class="empty"><h3>Your first room starts here.</h3><p>Create “Robotics classroom”, then add a recording or make a new flight.</p>${button('Create your first room','new-room','primary')}</div>`}<details><summary>Where is my data?</summary><p>${esc(state.storage)}<br>Existing recordings are linked, not moved. New flights and reconstruction data are saved inside their room folder. They are excluded from Git.</p></details>`;
 $('content').insertAdjacentHTML('beforeend',`<div class="card"><h3>Room mapping models</h3><p>Indoor metric depth + wall/door segmentation · ${esc(state.mapping_setup?.state||'not prepared')}. Prepare once while online, before connecting to TELLO Wi-Fi. Original MiDaS / Apple Silicon vision modes remain as fallbacks.</p>${button('Prepare mapping models','prepare-mapping','',state.active||state.mapping_setup?.state==='running'?'disabled':'')}<details><summary>Model setup output</summary><pre>${esc(state.mapping_setup?.log||'No setup run yet.')}</pre></details></div>`);
 $('content').insertAdjacentHTML('afterbegin','<p><a href="#recordings">Browse all recordings, including unassigned flights →</a></p>');
 $('content').insertAdjacentHTML('beforeend',`<div class="card"><h3>Optional AI deblur recovery</h3><p>NAFNet width-32 · ${esc(state.deblur_setup?.state||'not prepared')}. Downloads about 65 MB once. Runs offline on MPS when supported, with CPU fallback. Only failed recovery frames are retried; original recordings are never replaced or uploaded.</p>${button('Prepare optional deblur model','prepare-deblur','',busy()||state.deblur_setup?.state==='running'?'disabled':'')}<details><summary>Deblur setup output</summary><pre>${esc(state.deblur_setup?.log||'No setup run yet.')}</pre></details></div>`);
}
function roomPage(tab){
 $('breadcrumb').textContent='Room library / '+room.name;
 const active=busy();
 $('content').innerHTML=`<div class="hero"><div><p class="eyebrow">ROOM WORKSPACE</p><h1>${esc(room.name)}</h1><p>${room.recordings.length} recordings · ${room.maps.length} saved map captures</p></div><div class="actions">${button('+ New recorded flight','connect','primary',active?'disabled':'')}${button('Add existing recording','discover')}</div></div><div class="tabs"><a class="${tab==='flights'?'current':''}" href="#room/${room.id}/flights">Flights & recordings</a><a class="${tab==='map'?'current':''}" href="#room/${room.id}/map">3D room view</a></div><div id="roomBody"></div>`;
 const tabs=$('content').querySelector('.tabs');tabs.insertAdjacentHTML('beforeend',`<a class="${tab==='occupancy'?'current':''}" href="#room/${room.id}/occupancy">Occupancy map</a>`);
 if(tab==='map')mapPage();else if(tab==='occupancy')occupancyPage();else flightsPage();
}
let occupancyViewer=null,occupancyRequest=0;
async function occupancyPage(){
 occupancyViewer?.destroy();
 $('roomBody').innerHTML=`<div class="card"><h3>Saved room occupancy</h3><p>Built from the same geometrically aligned recordings as the 3D room model. Orange: occupied candidates · blue: observed free candidates · gray: uncertain evidence · dark: unseen. Unknown space stays blocked. Distances and map alignment remain unvalidated.</p><div class="actions"><label>View <select id="occupancyMode"><option value="two">2D travel-height slice</option><option value="three">3D occupancy</option></select></label><label><input type="checkbox" id="occupancyFree" checked> Show free candidates</label>${button('Refresh saved occupancy','refresh-occupancy')}${button('Fit view','fit-occupancy')}<a href="#room/${room.id}/map">Build / process room recordings →</a></div><label>Slice height in map units <input type="range" id="occupancyHeight" min="0" max="1" step="0.01" value="0"></label><p id="occupancyStatus" role="status">Loading saved occupancy…</p></div><canvas class="map-view" id="occupancyCanvas" aria-label="Saved room occupancy map"></canvas><p>2D starts at the average saved camera height, which may include takeoff and landing. Adjust the height to inspect other levels. Floor orientation is estimated when available. 3D: drag to rotate; scroll to zoom. This view does not authorize a flight or prove full-room coverage.</p>`;
 occupancyViewer=new RoomOccupancyViewer($('occupancyCanvas'));
 $('occupancyMode').onchange=()=>{occupancyViewer.mode=$('occupancyMode').value;occupancyViewer.draw();};
 $('occupancyFree').onchange=()=>{occupancyViewer.showFree=$('occupancyFree').checked;occupancyViewer.draw();};
 $('occupancyHeight').oninput=()=>{occupancyViewer.height=Number($('occupancyHeight').value);occupancyViewer.draw();};
 await loadOccupancy();
}
async function loadOccupancy(){
 const target=occupancyViewer,id=room.id,request=++occupancyRequest;
 try{
  const results=await Promise.allSettled(['occupancy.json','room-mesh.json','room-map.json'].map(name=>api(`room-map/${id}/${name}`)));
  if(request!==occupancyRequest||target!==occupancyViewer||!$('occupancyCanvas')||room.id!==id)return;
  if(results[0].status!=='fulfilled')throw Error('Unable to load saved occupancy');
  const data=occupancyGeometry(results[0].value,results[1].value,results[2].value);target.set(data);
  const heights=data.cells.map(c=>c.point[2]),slider=$('occupancyHeight');
  const bounds=heights.reduce((a,h)=>[Math.min(a[0],h),Math.max(a[1],h)],[data.averageHeight,data.averageHeight]);
  slider.min=bounds[0]-data.resolution;slider.max=bounds[1]+data.resolution;slider.step=data.resolution/2;slider.value=data.averageHeight;slider.disabled=!data.cells.length;
  const counts=state=>data.cells.filter(c=>c.state===state).length;
  $('occupancyStatus').textContent=data.cells.length?`${counts('occupied_candidate').toLocaleString()} occupied candidates · ${counts('free_candidate').toLocaleString()} free candidates · ${counts('unknown').toLocaleString()} explicit uncertain cells; other space is unknown. Units: ${data.units}. ${data.floorEstimated?'Estimated floor oriented down.':'Floor unavailable: native axes, height direction unverified.'} ${data.hasCameraHeight?'Average camera height':'Fallback geometry height'}: ${data.averageHeight.toFixed(3)}. ${results[2].value?.separate_maps||0} captures kept separate.`:'No occupancy saved yet. Open 3D room view and build this room from its recordings.';
 }catch(error){if($('occupancyStatus'))$('occupancyStatus').textContent=error.message;}
}
function flightsPage(){
 $('roomBody').innerHTML=`<div id="importBox" hidden class="card"><h3>Add a recording</h3><p>Choose a complete ROS bag folder from Documents/tello-recordings. Linking keeps the original files in place.</p><label for="existingRecording">Recording folder</label><select id="existingRecording"></select><div class="actions" style="margin-top:14px">${button('Link to this room','import','primary')}${button('Cancel','cancel-import')}</div></div>${room.recordings.length?`<div class="card"><div class="row"><h3>Saved flights</h3><small>Playback never connects to the drone</small></div>${room.recordings.map(r=>`<div class="flight-row"><div><strong>${esc(r.name)}</strong><small>${r.linked?'Linked recording':'Recorded in this room'} · ${date(r.created)}</small></div><div class="actions">${button('View & process →','play','primary',`data-id="${r.id}" ${busy()?'disabled':''}`)}${button('Camera only','quick','',`data-id="${r.id}" ${busy()?'disabled':''}`)}</div></div>`).join('')}</div>`:`<div class="empty"><h3>No flights here yet.</h3><p>Link an existing recording to start building this room, or connect the drone for a new flight.</p>${button('Find existing recordings','discover','primary')}</div>`}<div class="section-label">PROCESSING HISTORY</div>${room.sessions.length?`<div class="card">${room.sessions.map(s=>`<div class="flight-row"><div><strong>${s.kind==='live'?'Recorded flight':'Recording playback'}</strong><small>${date(s.created)} · ${esc(s.state)}</small>${s.error?`<small class="status-warn">${esc(s.error)}</small>`:''}</div>${button('View session','session','',`data-id="${s.id}"`)}</div>`).join('')}</div>`:'<p>No processing sessions yet. Viewing a recording creates a saved session and preserves its map output.</p>'}`;
 for(const recording of room.recordings){
  const play=$('roomBody').querySelector(`[data-action="play"][data-id="${recording.id}"]`);
  play?.parentElement.insertAdjacentHTML('beforeend',button('Manage','manage-recording','',`data-id="${recording.id}"`));
 }
}
async function mapPage(){
 $('roomBody').innerHTML=`<div class="map-tools"><select id="mapChoice" aria-label="Map capture"><option value="room">Combined room reconstruction</option>${room.maps.map((m,i)=>`<option value="${m.id}">Capture ${room.maps.length-i} · ${m.landmarks} landmarks · ${esc(m.state)}</option>`).join('')}</select>${button('Fit view','fit-map')}${button('Update room map','rebuild')}<select id="viewMode" aria-label="Camera view"><option value="inside">Inside room</option><option value="orbit">Outside overview</option></select><span class="pill">Drag to look · Shift/right-drag to move · scroll to move/zoom</span></div><canvas id="roomCanvas" class="map-view" aria-label="Interactive 3D room reconstruction"></canvas><p id="mapStatus" class="meta-line">Loading saved reconstruction…</p><div class="callout">Experimental observed surfaces. Unknown space is not clear space. Separate flights are combined only when matching landmarks pass geometric checks; otherwise they stay available as individual captures. Path planning comes later.</div><div id="mapSources"></div>`;
 $('roomBody').insertAdjacentHTML('afterbegin',`<div class="card" id="buildPanel"><h3>Build this room from its recordings</h3><p>Process every saved flight in the background. No video viewing or drone connection needed. All images go through SLAM; tracked keyframes get depth, YOLO and room-structure processing.</p><div class="actions">${button('Build room from all recordings','build-room','primary')}${button('Stop room build','cancel-build')}</div><label>Offline image quality <select id="roomQuality"><option value="detail">Higher detail · up to 640 px, slower</option><option value="standard">Standard · 320 px</option></select></label><p>Uses matching recorded high-quality images where available. Original timestamps and all frames are preserved. Calibration is scaled, not newly validated.</p><label class="check"><input type="checkbox" id="deblurRecovery" ${state.deblur_setup?.ready?'checked':'disabled'}> Try optional AI deblurring on failed recovery frames</label><p>Offline experiment · up to 8 retries on Apple Silicon or 4 on CPU. Originals stay unchanged. Restored matches must also pass checks on original pixels.</p><label class="check"><input type="checkbox" id="forceRoomBuild"> Reprocess recordings even if they already have saved results</label><p id="buildProgress" role="status"></p><details><summary>Background build log</summary><pre id="buildLog"></pre></details></div>`);
 updateBuildPanel(room.build);
 $('mapChoice').insertAdjacentHTML('afterend','<select id="roomLayer" aria-label="Reconstruction layer"><option value="photo">Photographic surfaces</option><option value="surface">Connected surfaces</option><option value="dense">Fine colored points</option><option value="structure">Wall / floor / door labels</option><option value="points">SLAM point evidence</option></select>');
 $('roomLayer').insertAdjacentHTML('afterend','<label><input type="checkbox" id="showRoomStructure" checked> Wall and corner outlines</label><label><input type="checkbox" id="showRoomObjects" checked> Object labels</label>');viewer=new CloudViewer($('roomCanvas'));$('showRoomStructure').onchange=()=>{viewer.showStructure=$('showRoomStructure').checked;viewer.draw();};$('showRoomObjects').onchange=()=>{viewer.showObjects=$('showRoomObjects').checked;viewer.draw();};$('viewMode').onchange=()=>{viewer.mode=$('viewMode').value;viewer.pitch=viewer.mode==='inside'?0:.45;viewer.fit();};$('mapChoice').onchange=()=>loadMap();$('roomLayer').onchange=()=>loadMap();await loadMap();
}
function updateBuildPanel(job){
 if(!$('buildPanel'))return;
 const running=buildRunning(job);
 $('buildPanel').querySelector('[data-action="build-room"]').disabled=busy()||!room.recordings.length;
 $('buildPanel').querySelector('[data-action="cancel-build"]').hidden=!running;
 $('forceRoomBuild').disabled=running;$('deblurRecovery').disabled=running||!state.deblur_setup?.ready;$('roomQuality').disabled=running;
 $('buildProgress').textContent=job?`${job.state} · ${job.stage} · ${job.completed||0}/${job.total||0} recordings completed · ${job.cached||0} reused`+(job.recording?' · '+job.recording:'')+(job.images_total?` · SLAM ${job.images_done||0}/${job.images_total} images`:'')+(job.keyframes_total?` · Models ${job.keyframes_done||0}/${job.keyframes_total} keyframes`:'')+(job.error?' · '+job.error:'')+(job.failures?.length?` · ${job.failures.length} recordings need attention`:''):'Ready. Completed recordings are reused automatically; new flights are added on the next build.';
 if(job?.image_quality){const q=job.image_quality;$('buildProgress').textContent+=' · '+q.width+'×'+q.height+' · '+q.matched_high_quality+'/'+q.images+' high-quality frames';}
 if(job?.tracking){const t=job.tracking;$('buildProgress').textContent+=' · tracked '+(t.tracked_frames||0)+'/'+(t.processed_frames||0)+' · '+(t.tracking_losses||0)+' losses · '+((t.mean_feed_seconds||0)*1000).toFixed(0)+' ms/frame';}
 if(job?.recovered?.length)$('buildProgress').textContent+=' · '+job.recovered.reduce((sum,r)=>sum+(r.restoration?.accepted||0),0)+' additional original-verified deblur recoveries';
 $('buildLog').textContent=job?.log||'No background room build yet.';
}
async function loadMap(){
 if(!$('mapChoice'))return;
 const choice=$('mapChoice').value,target=viewer,layer=$('roomLayer')?.value,roomId=room.id;
 const request=(target.request||0)+1;target.request=request;
 const current=()=>viewer===target&&target.request===request&&$('mapChoice')?.value===choice&&$('roomLayer')?.value===layer;
 try{
  const d=await api(choice==='room'?`room-map/${roomId}/room-map.json`:`map/${choice}/map.json`);
  if(!current())return;
  const frameKey=choice==='room'?(d.coordinate_frame_id||'room:'+roomId):'capture:'+choice;
  if(target.coordinateFrame&&target.coordinateFrame!==frameKey)target.initialized=false;
  target.coordinateFrame=frameKey;target.markerAnchors=d.marker_mapping?.markers||[];
  const points=d.points||[],paths=d.paths||(d.cameras?[{points:d.cameras}]:[]);
  let mesh=null;
  if(choice==='room'&&d.dense&&layer!=='points'){
   mesh=await api(`room-map/${roomId}/room-mesh.json`);
  }
  if(!current())return;
  // Swap complete geometry once, keeping the old map visible during requests.
  if(mesh?.vertices?.length){target.paths=paths;target.setMesh({...mesh,textureUrl:'/api/room-map/'+roomId+'/room-texture.jpg',style:layer,colors:layer==='structure'?mesh.structure_colors:mesh.colors});}
  else target.set(points,paths);
  $('mapStatus').textContent=points.length?`${points.length.toLocaleString()} displayed points/cells · ${choice==='room'?d.units:'arbitrary SLAM units'} · ${d.aligned_maps??1} captures included (${Math.max(0,(d.aligned_maps??1)-1)} joined to reference) · ${d.separate_maps??0} separate. Green points have support from more than one aligned capture.`:'No reconstruction saved yet. Process a recording with all systems to create a map. A low-texture flight may not initialize SLAM.';
  $('mapSources').innerHTML=(d.sessions||[]).length?`<div class="card"><h3>Capture alignment</h3>${d.sessions.map((s,i)=>`<p><span class="${s.aligned?'status-ok':'status-warn'}">${s.map_id===d.anchor_id?'Reference flight':s.aligned?(s.recovery?'Recovered recording section':'Merged flight'):'Kept separate'}</span> · Capture ${i+1}${s.recovery?' · '+s.recovery.validated_keyframes+' image-localized keyframes · '+(s.integrated_depth_frames??'pending')+' depth frames fused':s.reason?' — '+esc(s.reason):' · '+(s.landmarks||0)+' landmarks'}</p>`).join('')}</div>`:'';
  if(d.separate_maps)$('mapSources').insertAdjacentHTML('afterbegin',"<div class='callout'>Partial room: "+d.separate_maps+" full capture map(s) could not be positioned reliably. Validated recovered sections, when listed below, are still included. Select an individual capture above to inspect unplaced geometry.</div>");
  if(d.alignment_refinement)$('mapSources').insertAdjacentHTML('beforeend',`<p>Cross-flight alignment: ${d.alignment_refinement.overlap_edges} checked overlaps · joint error ${Number(d.alignment_refinement.error_before).toPrecision(3)} → ${Number(d.alignment_refinement.error_after).toPrecision(3)} map units.</p>`);
  if(d.overlap_bundle_adjustment){const b=d.overlap_bundle_adjustment;$('mapSources').insertAdjacentHTML('beforeend',`<p>Overlap camera refinement: ${esc(b.state)}${b.heldout_before_px!=null?' · held-out pixel error '+Number(b.heldout_before_px).toFixed(2)+' → '+Number(b.heldout_after_px).toFixed(2):' · '+esc(b.reason||'')}. Rejected refinements do not replace the existing geometry.</p>`);}
  for(const [i,capture] of (d.sessions||[]).entries()){const t=capture.tracking;if(t?.processed_frames)$('mapSources').insertAdjacentHTML('beforeend',`<p>Capture ${i+1} tracking: ${Number(t.image_width)}×${Number(t.image_height)} · ${Number(t.tracked_frames)}/${Number(t.processed_frames)} frames tracked · ${Number(t.tracking_losses)} losses · ${(Number(t.mean_feed_seconds)*1000).toFixed(0)} ms/frame.</p>`);}
  if(d.dense)$('mapSources').insertAdjacentHTML('afterbegin',`<div class="card"><h3>Reconstructed surfaces</h3><p>${d.dense.integrated_frames||0} matched depth frames · ${d.dense.triangles||0} mesh triangles. ${esc(d.dense.reason||'Metric scale and door clearance are not verified. Path planning / autonomous flight remain blocked.')}</p><p>${esc(JSON.stringify(d.dense.rejected||{}))}</p><a href="/api/room-map/${room.id}/room-mesh.ply" download>Download surface mesh</a> · <a href="/api/room-map/${room.id}/occupancy.json" download>Download tentative occupancy</a></div>`);
  if(viewer.mesh)$('mapStatus').textContent=`${viewer.mesh.vertices.length.toLocaleString()} surface vertices · ${viewer.mesh.triangles.length.toLocaleString()} triangles · ${d.units||'arbitrary map units'}. `+($('roomLayer').value==='structure'?'Blue: wall · green: floor · pink: ceiling · orange: door candidates.':`Textured surfaces · ${viewer.mesh.objects?.length||0} depth-positioned objects · ${viewer.mesh.floor_points?.length||0} observed floor samples. Photo-textured triangles: ${viewer.mesh.texture?.textured_triangles||0}. Floor: ${viewer.mesh.floor?.state||'not fitted'} · ${viewer.mesh.room_structure?.walls?.length||0} wall patches · ${viewer.mesh.room_structure?.corners?.length||0} corner candidates. Rebuild older captures to add these layers.`);
  const live=await api(`live-position/${roomId}?choice=${encodeURIComponent(choice)}`);
  if(d.marker_mapping){const m=d.marker_mapping;const ids=[...new Set((m.markers||[]).map(x=>x.id))];$('mapSources').insertAdjacentHTML('beforeend',`<div class="card"><h3>Marker-assisted reconstruction</h3><p>${esc(m.state)} · connected IDs: ${ids.length?ids.join(', '):'none'} · ${m.metric_scale_applied?'known-size marker scale applied':'marker metric scale unavailable'}. Experimental constraints; navigation and landing remain unverified.</p>${(m.captures||[]).map(c=>`<p>Capture ${esc(c.map_id.slice(0,8))}: ${esc(c.state)} — ${esc(c.reason||'')}</p>`).join('')}</div>`);}
  if(!current())return;target.livePosition=live;target.draw();
  if(live.state==='tracked')setTimeout(()=>{if(viewer===target)target.draw();},Math.max(0,(live.expires_at-Date.now()/1000)*1000)+20);
  $('mapStatus').textContent+=' Live position: '+live.reason+'.';
  if(d.dense?.octomap?.startsWith('exported'))$('mapSources').insertAdjacentHTML('beforeend',`<p><a href="/api/room-map/${room.id}/room.ot" download>Download experimental OctoMap</a> · clearance and metric scale unverified</p>`);
 }catch(e){if(current()&&$('mapStatus'))$('mapStatus').textContent=e.message;}
}
function sessionPage(id){
 const a=state.active?.id===id?state.active:null;
 $('breadcrumb').textContent='Room workspace / '+(a?.kind==='live'?'Recorded flight':'Playback');
 if(!a){$('content').innerHTML=`<div class="hero"><div><h1>Session saved</h1><p>Return to the room to view the recording and saved map captures.</p></div>${button('Back to room','back-room','primary')}</div><details open><summary>Session output</summary><pre id="sessionLog">Loading…</pre></details>`;api('log/'+id).then(d=>{if($('sessionLog'))$('sessionLog').textContent=d.log;}).catch(e=>toast(e.message));return;}
 $('content').innerHTML=`<div class="hero"><div><p class="eyebrow">${a.kind==='live'?'LIVE · RECORDING TO THIS ROOM':'RECORDED FLIGHT · CONTROLS DISABLED'}</p><h1>${a.kind==='live'?'Flight workspace':esc(a.recording?.name||'Recording workspace')}</h1><p id="sessionStatus">${esc(a.state)}</p></div><div class="actions">${a.kind==='live'?button('Request landing','land','danger'):''}${button(a.kind==='live'?'End flight session':'End playback','stop')}<a href="#recordings">All recordings</a></div></div>${a.kind==='live'?'<label class="check"><input type="checkbox" id="landedCheck"> Drone is physically landed; ready to finish saving.</label>':''}<div id="frameLoading" class="loading"><div class="spinner"></div><h3>Starting your session</h3><p>The camera and processing workers are starting. The flight controls will appear here.</p></div><iframe id="flightFrame" class="session-frame" title="Existing Tello flight and processing dashboard" hidden allow="fullscreen; gamepad *"></iframe><details><summary>Startup and processing log</summary><pre id="sessionLog"></pre></details>`;
 if(a.kind==='replay'&&a.recording){
  $('frameLoading').insertAdjacentHTML('beforebegin',`<div class="card"><h3>Which room is this flight?</h3><p id="previewAssignment"></p><div class="actions"><select id="previewRoom" aria-label="Room for this recording">${roomOptions(a.room_id)}</select><input id="previewNewRoom" aria-label="New room name" placeholder="New room name" hidden>${button('Save room assignment','assign-preview','primary')}</div></div>`);
  $('previewRoom').onchange=()=>$('previewNewRoom').hidden=$('previewRoom').value!=='__new__';
 }
 updateSession(a);
}
function updateSession(a){
 if(!$('sessionStatus'))return;
 $('sessionStatus').textContent=a.state==='stopping'?'Finishing recording and saving maps. Keep this window open.':`${a.state} · ${a.room_id?'Output stays with this room.':'Unassigned preview; recording stays in the library.'}`;
 if($('previewAssignment'))$('previewAssignment').textContent=a.room_id?'Currently linked to '+(state.rooms.find(r=>r.id===a.room_id)?.name||'its room')+'. You can change it while watching.':'Not linked to a room yet. Choose a room or create one while watching.';
 $('sessionLog').textContent=a.log_tail||'Waiting for startup output…';
 if(a.playback)$('sessionStatus').textContent=`Recording: ${a.playback.state} · ${(a.playback.position_seconds||0).toFixed(1)}s · ${a.playback.image_count||0} images`;
 if(!a.dashboard_ready&&$('frameLoading'))$('frameLoading').querySelector('p').textContent='Starting the dashboard. Startup details are shown in the log below; model loading does not block camera playback.';
 if(a.dashboard_ready&&$('flightFrame').getAttribute('src')!==a.dashboard_url){$('flightFrame').src=a.dashboard_url;$('flightFrame').hidden=false;$('frameLoading').hidden=true;}
}
async function render(force=false){
 const r=route();let key=location.hash;
 if(r[0]==='recordings'){
  if(!recordingsScanned){recordingsScanned=true;await api('scan-recordings',{});}
  recordingItems=await api('recordings');key+=':'+recordingItems.map(x=>x.id+x.room_id+x.missing+x.incomplete).join(',')+':'+busy();
  if(force||key!==lastKey){lastKey=key;recordingsPage();}
 }else if(r[0]==='room'&&r[1]){
  room=await api('rooms/'+r[1]);if(r[2]!=='map')key+=':'+room.recordings.length+':'+room.sessions.map(s=>s.state).join(',')+':'+room.maps.length+':'+room.build?.state;
  if(force||key!==lastKey){lastKey=key;roomPage(r[2]||'flights');}else updateBuildPanel(room.build);
 }else if(r[0]==='session'&&r[1]){
  const a=state.active?.id===r[1]?state.active:null;if(a)room=a.room_id?await api('rooms/'+a.room_id):null;
  key+=':'+(a?'active':'done');if(force||key!==lastKey){lastKey=key;sessionPage(r[1]);}else if(a)updateSession(a);
 }else{key+=':'+state.rooms.map(r=>r.id+r.flights+r.maps).join(',')+':'+state.mapping_setup?.state+':'+state.deblur_setup?.state;if(force||key!==lastKey){lastKey=key;library();}}
}
async function poll(){
 if(polling)return;polling=true;
 try{state=await api('state');sessionChip();profileChip();if(!chosen()&&!$('profileDialog').open&&!welcome.open)$('profileDialog').showModal();await render();if(route()[2]==='map')await loadMap();}
 catch(e){toast(e.message);}finally{polling=false;}
}
async function start(kind,recordingId,quick=false){
 if(!chosen()){$('profileDialog').showModal();return;}
 const a=await api('start',{room_id:room.id,profile_id:profileId,kind,recording_id:recordingId,quick,ready:kind==='live'&&$('readyFlight').checked});
 if($('connectDialog').open)$('connectDialog').close();state.active=a;navigate('session/'+a.id);await poll();
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-action]');if(!el)return;const action=el.dataset.action;
 try{
  if(action==='profile'){if(state.active)throw Error('End the current session before switching profiles.');$('profileDialog').showModal();}
  if(action==='scan-recordings'){const result=await api('scan-recordings',{});toast(`Found ${result.found} new recordings.`);lastKey='';await poll();}
  if(action==='preview-recording'){
   if(!chosen()){$('profileDialog').showModal();return;}
   const active=await api('preview-recording',{recording_id:el.dataset.id,profile_id:profileId});state.active=active;navigate('session/'+active.id);await poll();
  }
  if(action==='manage-recording'){const recording=recordingById(el.dataset.id);if(recording)openRecordingManager(recording);}
  if(action==='close-recording-manager')$('recordingManager').close();
  if(action==='save-recording-room')await assignRecording(managedRecording.id,'managedRoom','managedNewRoom');
  if(action==='unlink-recording'){await api('assign-recording',{recording_id:managedRecording.id,room_id:null});$('recordingManager').close();lastKey='';await poll();toast('Unlinked from room. Recording files kept.');}
  if(action==='assign-preview')await assignRecording(state.active.recording_id,'previewRoom','previewNewRoom');
  if(action==='confirm-delete-recording')confirmRecordingDeletion(managedRecording);
  if(action==='cancel-delete-recording')$('deleteRecordingDialog').close();
  if(action==='delete-recording'){
   await api('delete-recording',{recording_id:deleteRecording.id,confirmation:$('deleteRecordingName').value,permanent:true});
   $('deleteRecordingDialog').close();if($('recordingManager')?.open)$('recordingManager').close();lastKey='';await poll();toast('Recording and saved processing files permanently deleted.');
  }
  if(action==='new-room')$('roomDialog').showModal();
  if(action==='connect'){$('readyFlight').checked=false;$('connectDialog').showModal();}
  if(action==='discover'){
   if(route()[2]==='map'){navigate('room/'+room.id+'/flights');await render(true);}
   const items=await api('discover');$('importBox').hidden=false;$('existingRecording').innerHTML=items.map(x=>`<option value="${esc(x.path)}">${esc(x.name)}</option>`).join('');if(!items.length)toast('No ROS bag folders found in Documents/tello-recordings. Put transferred recordings there first.');
  }
  if(action==='cancel-import')$('importBox').hidden=true;
  if(action==='import'){await api('import',{room_id:room.id,path:$('existingRecording').value});await render(true);await poll();}
  if(action==='play'||action==='quick')await start('replay',el.dataset.id,action==='quick');
  if(action==='session')navigate('session/'+el.dataset.id);
  if(action==='land'){await api('land',{});toast('Landing requested. Watch the drone and confirm it is landed before ending.');}
  if(action==='stop'){
   await api('stop',{landed:$('landedCheck')?.checked===true});await poll();
  }
  if(action==='back-room')navigate(room?'room/'+room.id+'/flights':'recordings');
  if(action==='fit-map')viewer?.fit();
  if(action==='refresh-occupancy')await loadOccupancy();
  if(action==='fit-occupancy')occupancyViewer?.fit();
  if(action==='rebuild'){await api('rebuild',{room_id:room.id});toast('Room reconstruction requested. Existing captures stay saved.');}
  if(action==='prepare-deblur'){await api('prepare-deblur',{});toast('Preparing the optional local deblur model. Recordings are not uploaded.');await poll();}
  if(action==='prepare-mapping'){await api('prepare-mapping',{});toast('Preparing models. Stay connected to the internet; progress is shown in the library.');await poll();}
  if(action==='build-room'){
   if(!chosen()){$('profileDialog').showModal();return;}
   await api('build-room',{room_id:room.id,profile_id:profileId,force:$('forceRoomBuild').checked,quality:$('roomQuality').value,deblur:$('deblurRecovery').checked});await poll();
  }
  if(action==='cancel-build'){await api('cancel-room-build',{room_id:room.id});toast('Stopping the background build; completed work and source recordings are retained.');await poll();}
 }catch(error){toast(error.message);}
});
$('profileForm').onsubmit=async e=>{e.preventDefault();try{const p=await api('profiles',{name:$('profileName').value});profileId=p.id;localStorage.setItem('tellotubby-profile',profileId);$('profileDialog').close();await poll();}catch(e){toast(e.message);}};
document.querySelectorAll('[data-name]').forEach(b=>b.onclick=()=>{$('profileName').value=b.dataset.name;$('profileForm').requestSubmit();});
$('roomForm').onsubmit=async e=>{e.preventDefault();try{const r=await api('rooms',{name:$('roomName').value});$('roomDialog').close();$('roomForm').reset();navigate('room/'+r.id+'/flights');await poll();}catch(e){toast(e.message);}};
$('cancelRoom').onclick=()=>$('roomDialog').close();$('cancelConnect').onclick=()=>$('connectDialog').close();$('startFlight').onclick=()=>{if(!$('readyFlight').checked){toast('Connect to TELLO Wi-Fi and check the ready box first.');return;}start('live').catch(e=>toast(e.message));};
window.addEventListener('hashchange',()=>{lastKey='';render().catch(e=>toast(e.message));});

class PhotoRenderer{
 constructor(){
  this.canvas=document.createElement('canvas');const gl=this.canvas.getContext('webgl',{alpha:true,antialias:true,preserveDrawingBuffer:true});if(!gl)throw Error('WebGL unavailable');this.gl=gl;
  const compile=(type,source)=>{const shader=gl.createShader(type);gl.shaderSource(shader,source);gl.compileShader(shader);if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));return shader;};
  const vertex=`attribute vec3 position;attribute vec3 color;attribute vec2 uv;uniform vec3 center;uniform mat3 basis;uniform vec4 camera;uniform vec4 projection;varying vec3 rgb;varying vec2 tex;
  void main(){vec3 p=(position-center)*basis;float a=cos(camera.x)*p.x-sin(camera.x)*p.y;float b=sin(camera.x)*p.x+cos(camera.x)*p.y;float up=cos(camera.y)*p.z-sin(camera.y)*b;float depth=sin(camera.y)*p.z+cos(camera.y)*b;
  if(camera.z>0.5){float near=projection.z;float far=projection.w;gl_Position=vec4(a*projection.x,up*projection.y,((far+near)*depth-2.0*far*near)/(far-near),depth);}else{gl_Position=vec4(a*projection.x,up*projection.y,depth/projection.w,1.0);}rgb=color;tex=uv;}`;
  const fragment=`precision mediump float;varying vec3 rgb;varying vec2 tex;uniform sampler2D atlas;uniform float textured;void main(){gl_FragColor=(textured>0.5&&tex.x>=0.0)?texture2D(atlas,tex):vec4(rgb,1.0);}`;
  this.program=gl.createProgram();gl.attachShader(this.program,compile(gl.VERTEX_SHADER,vertex));gl.attachShader(this.program,compile(gl.FRAGMENT_SHADER,fragment));gl.linkProgram(this.program);if(!gl.getProgramParameter(this.program,gl.LINK_STATUS))throw Error('Photo shader link failed');
  this.buffer=gl.createBuffer();this.texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,this.texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
 }
 draw(viewer,w,h,ratio){
  const gl=this.gl,mesh=viewer.mesh,key=mesh.texture?.version||mesh.vertices.length+':'+mesh.triangles.length;
  gl.useProgram(this.program);gl.bindBuffer(gl.ARRAY_BUFFER,this.buffer);
  if(this.key!==key){const data=[],t=mesh.texture;
   mesh.triangles.forEach((ids,index)=>{const slot=t?.tiles?.[index],tile=t?.tile_size||16,col=t?.columns||256;const x=(slot%col)*tile,y=Math.floor(slot/col)*tile;const uvs=[[1,1],[tile-2,1],[1,tile-2]];
    ids.forEach((id,j)=>{const p=mesh.vertices[id],c=mesh.colors?.[id]||[.6,.6,.6];data.push(...p,...c,...(slot>=0?[(x+uvs[j][0])/(col*tile),(y+uvs[j][1])/(col*tile)]:[-1,-1]));});});
   gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);this.count=data.length/8;this.key=key;
  }
  for(const [name,size,offset] of [['position',3,0],['color',3,12],['uv',2,24]]){const location=gl.getAttribLocation(this.program,name);gl.enableVertexAttribArray(location);gl.vertexAttribPointer(location,size,gl.FLOAT,false,32,offset);}
  if(this.image!==viewer.textureImage&&viewer.textureImage){gl.bindTexture(gl.TEXTURE_2D,this.texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,viewer.textureImage);this.image=viewer.textureImage;}
  const width=Math.max(1,Math.round(w*ratio)),height=Math.max(1,Math.round(h*ratio));if(this.canvas.width!==width||this.canvas.height!==height){this.canvas.width=width;this.canvas.height=height;}
  gl.viewport(0,0,width,height);gl.clearColor(0,0,0,0);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  const location=name=>gl.getUniformLocation(this.program,name);gl.uniform3fv(location('center'),viewer.center);gl.uniformMatrix3fv(location('basis'),false,new Float32Array(viewer.basis.flat()));
  const inside=viewer.mode==='inside',factor=inside?Math.min(w,h)*.8:Math.min(w,h)*.36/viewer.radius*viewer.zoom;
  gl.uniform4f(location('camera'),viewer.yaw,inside?viewer.pitch:-viewer.pitch,inside?1:0,0);gl.uniform4f(location('projection'),factor*2/w,factor*2/h,viewer.radius*.005,viewer.radius*1000);
  gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,this.texture);gl.uniform1i(location('atlas'),0);gl.uniform1f(location('textured'),viewer.textureImage?1:0);gl.drawArrays(gl.TRIANGLES,0,this.count);return this.canvas;
 }
}
class CloudViewer{
 constructor(canvas){this.canvas=canvas;this.mode='inside';this.showStructure=true;this.showObjects=true;this.yaw=.65;this.pitch=0;this.zoom=1;this.center=[0,0,0];this.radius=1;this.points=[];this.paths=[];this.basis=[[1,0,0],[0,1,0],[0,0,1]];let drag=null;canvas.style.touchAction='none';canvas.oncontextmenu=e=>e.preventDefault();
  canvas.onpointerdown=e=>{if(e.button!==0&&e.button!==2)return;drag=[e.clientX,e.clientY,e.shiftKey||e.button===2];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(!drag)return;const dx=e.clientX-drag[0],dy=e.clientY-drag[1];
   if(drag[2]||e.shiftKey){const unit=this.radius*.003/(this.mode==='orbit'?this.zoom:1);this.move(-dx*Math.cos(this.yaw)*unit,dx*Math.sin(this.yaw)*unit,dy*unit);}
   else{this.yaw-=dx*.006;this.pitch=Math.max(this.mode==='orbit'?.08:-1.45,Math.min(1.45,this.pitch+dy*.006));}
   drag=[e.clientX,e.clientY,drag[2]];this.draw();};
  canvas.onpointerup=()=>drag=null;canvas.onpointercancel=()=>drag=null;canvas.onlostpointercapture=()=>drag=null;
  canvas.onwheel=e=>{e.preventDefault();const delta=Math.max(-120,Math.min(120,e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?canvas.clientHeight:1)));
   if(this.mode==='inside'){const step=-delta*this.radius*.001;this.move(Math.sin(this.yaw)*step,Math.cos(this.yaw)*step,0);}
   else this.zoom=Math.max(.1,Math.min(20,this.zoom*Math.exp(-delta*.001)));this.draw();};
  this.resize=new ResizeObserver(()=>this.draw());this.resize.observe(canvas);
 }
 set(points,paths){this.mesh=null;this.points=points.filter(p=>p.length>=3&&p.slice(0,3).every(Number.isFinite));this.paths=paths;if(!this.initialized&&this.points.length){this.initialized=true;this.fit();}else this.draw();}
 setMesh(mesh){this.mesh=mesh;this.prepareTexture(mesh);this.basis=mesh.floor?.state==='estimated'?mesh.floor.basis:mesh.orientation?.state==='estimated'?mesh.orientation.basis:[[1,0,0],[0,1,0],[0,0,1]];this.points=mesh.vertices;if(!this.initialized&&this.points.length){this.initialized=true;this.fit();}else this.draw();}
 fit(){if(this.points.length){const axes=[0,1,2].map(i=>this.points.map(p=>p[i]).sort((a,b)=>a-b));const lo=axes.map(a=>a[Math.floor(a.length*.01)]),hi=axes.map(a=>a[Math.min(a.length-1,Math.floor(a.length*.99))]);this.center=lo.map((v,i)=>(v+hi[i])/2);this.radius=Math.max(...hi.map((v,i)=>v-lo[i]),.001)/2;}if(this.mode==='inside'){const route=this.paths.find(p=>p.points?.length);if(route)this.center=route.points[Math.floor(route.points.length/2)].slice(0,3);this.pitch=0;}this.zoom=1;this.draw();}
 prepareTexture(mesh){const key=mesh.texture?.state==='ready'?mesh.textureUrl+'?v='+mesh.texture.version:null;if(!key||key===this.textureKey||typeof Image==='undefined')return;this.textureKey=key;this.textureImage=null;const image=new Image();image.onload=()=>{if(this.textureKey===key){this.textureImage=image;this.draw();}};image.src=key;}
 move(x,y,z){const delta=[x,y,z];this.center=this.center.map((v,i)=>v+this.basis.reduce((sum,row,j)=>sum+row[i]*delta[j],0));}
 clipPolygon(points){if(this.mode!=='inside')return points;const near=this.radius*.005,out=[];for(let i=0;i<points.length;i++){const a=points[i],b=points[(i+1)%points.length],za=this.project(a)[2],zb=this.project(b)[2];if(za>near)out.push(a);if((za>near)!==(zb>near)){const t=(near*1.001-za)/(zb-za);out.push(a.map((v,j)=>v+t*(b[j]-v)));}}return out;}
 project(point){const delta=point.map((v,i)=>v-this.center[i]);const [x,y,z]=this.basis.map(row=>row.reduce((sum,v,i)=>sum+v*delta[i],0)),c=Math.cos(this.yaw),s=Math.sin(this.yaw),a=c*x-s*y,b=s*x+c*y;const tilt=this.mode==='orbit'?-this.pitch:this.pitch;return [a,Math.cos(tilt)*z-Math.sin(tilt)*b,Math.sin(tilt)*z+Math.cos(tilt)*b];}
 draw(){const c=this.canvas;if(!c.isConnected){this.resize.disconnect();return;}const ratio=devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=w*ratio;c.height=h*ratio;const ctx=c.getContext('2d');ctx.scale(ratio,ratio);ctx.fillStyle=this.mesh?.style==='dense'?'#f1f3f1':'#101922';ctx.fillRect(0,0,w,h);const scale=Math.min(w,h)*.36/this.radius*this.zoom;const screen=p=>{const q=this.project(p);if(this.mode==='inside'){if(q[2]<=this.radius*.005)return null;const f=Math.min(w,h)*.8;return [w/2+q[0]*f/q[2],h/2-q[1]*f/q[2],q[2]];}return [w/2+q[0]*scale,h/2-q[1]*scale,q[2]];};
  ctx.strokeStyle='#20313e';ctx.lineWidth=1;for(let i=-4;this.mesh?.style!=='dense'&&i<=4;i++){ctx.beginPath();ctx.moveTo(w/2+i*50,0);ctx.lineTo(w/2+i*50,h);ctx.stroke();ctx.beginPath();ctx.moveTo(0,h/2+i*50);ctx.lineTo(w,h/2+i*50);ctx.stroke();}
  if(this.mesh?.floor?.state==='estimated'){
   const corners=this.clipPolygon(this.mesh.floor.corners).map(screen);
   if(corners.length>=3&&corners.every(Boolean)){ctx.fillStyle=this.mesh.style==='dense'?'#cfd9cc':'#344c3d';ctx.globalAlpha=.55;ctx.beginPath();corners.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.closePath();ctx.fill();ctx.globalAlpha=1;}
  }
  let photoDrawn=false;
  if(this.mesh?.style==='photo'&&typeof document!=='undefined'&&!this.gpuFailed){try{if(!this.photoRenderer)this.photoRenderer=new PhotoRenderer();ctx.drawImage(this.photoRenderer.draw(this,w,h,ratio),0,0,w,h);photoDrawn=true;}catch(error){this.gpuFailed=true;}}
  if(this.mesh&&this.mesh.style!=='dense'&&!photoDrawn){
   const vertices=this.mesh.vertices.map(screen),colors=this.mesh.colors||[],triangles=this.mesh.triangles||[];
   const stride=Math.max(1,Math.ceil(triangles.length/120000));const faces=[];
   for(let i=0;i<triangles.length;i+=stride){const ids=triangles[i],polygon=this.clipPolygon(ids.map(id=>this.mesh.vertices[id])).map(screen);if(polygon.length<3||polygon.some(p=>!p))continue;faces.push({ids,polygon,index:i,z:polygon.reduce((sum,p)=>sum+p[2],0)/polygon.length});}
   faces.sort((a,b)=>b.z-a.z);ctx.globalAlpha=.92;
   for(const face of faces){const ids=face.ids,c=[0,1,2].map(axis=>ids.reduce((sum,id)=>sum+(colors[id]?.[axis]??.6),0)/ids.length);ctx.fillStyle=`rgb(${c.map(v=>Math.round(v*255)).join(',')})`;ctx.beginPath();face.polygon.forEach((p,i)=>{i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]);});ctx.closePath();ctx.fill();
    const texture=this.mesh.texture,slot=texture?.tiles?.[face.index];
    if(this.mesh.style==='photo'&&this.textureImage&&slot>=0&&ids.every(id=>vertices[id])){
     const [a,b,c]=ids.map(id=>vertices[id]),tile=texture.tile_size,span=tile-3;
     ctx.save();ctx.beginPath();face.polygon.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.closePath();ctx.clip();ctx.globalAlpha=1;
     ctx.transform((b[0]-a[0])/span,(b[1]-a[1])/span,(c[0]-a[0])/span,(c[1]-a[1])/span,a[0],a[1]);
     ctx.drawImage(this.textureImage,(slot%texture.columns)*tile,Math.floor(slot/texture.columns)*tile,tile,tile,-1,-1,tile,tile);ctx.restore();
    }
   }
   ctx.globalAlpha=1;
  }
  if(this.mesh?.style==='dense'){
   const samples=this.mesh.surface_points?.length?this.mesh.surface_points:this.mesh.vertices;
   const colors=this.mesh.surface_points?.length?this.mesh.surface_colors:this.mesh.colors;
   const stride=Math.max(1,Math.ceil(samples.length/60000)),dots=[];
   for(let i=0;i<samples.length;i+=stride){const q=screen(samples[i]);if(!q)continue;
    const radius=Math.min(4,Math.max(.7,this.mode==='inside'?((this.mesh.surface_radius||this.radius*.006)*.45)*Math.min(w,h)*.8/q[2]:((this.mesh.surface_radius||this.radius*.006)*.45)*scale));
    if(q[0]<-radius||q[0]>w+radius||q[1]<-radius||q[1]>h+radius)continue;
    dots.push({q,radius,color:colors?.[i]||[.55,.65,.65]});
   }
   dots.sort((a,b)=>b.q[2]-a.q[2]);
   for(const {q,radius,color} of dots){ctx.fillStyle='rgb('+color.map(v=>Math.round(Math.max(0,Math.min(1,v))*255)).join(',')+')';ctx.beginPath();ctx.arc(q[0],q[1],radius,0,Math.PI*2);ctx.fill();}
  }
  if(this.mesh?.room_structure&&this.showStructure){
   const line=(a,b)=>{let points=[a,b];if(this.mode==='inside'){const near=this.radius*.005,za=this.project(a)[2],zb=this.project(b)[2];if(za<=near&&zb<=near)return;if((za>near)!==(zb>near)){const t=(near*1.001-za)/(zb-za),cut=a.map((v,j)=>v+t*(b[j]-v));points=za<=near?[cut,b]:[a,cut];}}const q=points.map(screen);if(q.some(p=>!p))return;ctx.beginPath();ctx.moveTo(q[0][0],q[0][1]);ctx.lineTo(q[1][0],q[1][1]);ctx.stroke();};
   ctx.strokeStyle='#42788a';ctx.lineWidth=1.2;ctx.setLineDash([5,4]);
   for(const wall of this.mesh.room_structure.walls||[])wall.corners.forEach((p,i)=>line(p,wall.corners[(i+1)%4]));
   ctx.setLineDash([]);ctx.strokeStyle='#b16b32';ctx.lineWidth=2;
   for(const corner of this.mesh.room_structure.corners||[])line(...corner.line);
  }
  const pts=this.mesh?[]:this.points.map(p=>{const q=screen(p);return q?[...q,p[3]||1]:null;}).filter(Boolean).sort((a,b)=>b[2]-a[2]);for(const p of pts){if(p[0]<0||p[0]>w||p[1]<0||p[1]>h)continue;ctx.fillStyle=p[3]>1?'#b8e8c6':'#86a6bd';ctx.globalAlpha=p[3]>1?.9:.6;ctx.fillRect(p[0],p[1],p[3]>1?2.8:2,p[3]>1?2.8:2);}ctx.globalAlpha=1;
  this.paths.forEach((route,i)=>{ctx.strokeStyle=['#edba7d','#e99d9d','#90b7ee'][i%3];ctx.lineWidth=1.5;ctx.beginPath();(route.points||[]).forEach((p,j)=>{const q=screen(p);if(!q){ctx.stroke();ctx.beginPath();return;}ctx.lineTo(q[0],q[1]);});ctx.stroke();});if(this.mesh){
   ctx.fillStyle='#659b77';ctx.globalAlpha=.35;
   for(const point of (this.mesh.style==='dense'?[]:this.mesh.floor_points||[])){const q=screen(point);if(q)ctx.fillRect(q[0]-2,q[1]-2,4,4);}ctx.globalAlpha=1;
   for(const object of (this.showObjects?this.mesh.objects||[]:[])){
    const corners=object.corners?object.corners.map(screen):Array.from({length:8},(_,i)=>screen([0,1,2].map(axis=>(i&(1<<axis))?object.max[axis]:object.min[axis])));
    ctx.strokeStyle='#edba7d';ctx.lineWidth=1;ctx.setLineDash(object.support<2?[4,4]:[]);
    for(let i=0;i<8;i++)for(let axis=0;axis<3;axis++){const j=i^(1<<axis);if(j<i||!corners[i]||!corners[j])continue;ctx.beginPath();ctx.moveTo(...corners[i].slice(0,2));ctx.lineTo(...corners[j].slice(0,2));ctx.stroke();}ctx.setLineDash([]);
    const q=screen(object.center);if(q){ctx.fillStyle='#fff0cd';ctx.font='13px system-ui';ctx.fillText(object.label+(object.support<2?' (tentative)':''),q[0],q[1]);}
   }
  }
  for(const marker of this.markerAnchors||[]){const q=screen(marker.position);if(!q)continue;ctx.fillStyle='#48ccdc';ctx.fillRect(q[0]-4,q[1]-4,8,8);ctx.font='12px system-ui';ctx.fillText('Marker '+marker.id,q[0]+7,q[1]-5);}
  if(this.livePosition?.state==='tracked'&&this.livePosition.expires_at>Date.now()/1000){const q=screen(this.livePosition.point);if(q){ctx.fillStyle='#68eadb';ctx.strokeStyle='#ffffff';ctx.lineWidth=2;ctx.beginPath();ctx.arc(q[0],q[1],8,0,Math.PI*2);ctx.fill();ctx.stroke();ctx.font='12px system-ui';ctx.fillText('Live drone (SLAM estimate)',q[0]+12,q[1]);}}
  ctx.fillStyle=this.mesh?.style==='dense'?'#344b50':'#819baa';ctx.font='12px system-ui';ctx.fillText(this.points.length?'OBSERVED GEOMETRY · experimental alignment':'No saved geometry yet',18,25);
 }
}
poll();setInterval(poll,3000);
