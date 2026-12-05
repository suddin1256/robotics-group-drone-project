let metricGrid=null,localGrid=null,localPlan=null;
const rangeEl=id=>document.getElementById(id);
async function rangeJson(name){const r=await fetch('/'+name+'?t='+Date.now(),{cache:'no-store'});if(!r.ok)throw Error('Waiting');return r.json();}
rangeEl('metricRangeImage').onclick=event=>{
 if(!metricGrid)return;
 const box=event.currentTarget.getBoundingClientRect();
 const x=Math.min(metricGrid.columns-1,Math.max(0,Math.floor((event.clientX-box.left)/box.width*metricGrid.columns)));
 const y=Math.min(metricGrid.rows-1,Math.max(0,Math.floor((event.clientY-box.top)/box.height*metricGrid.rows)));
 const i=y*metricGrid.columns+x,d=metricGrid.camera_distance_m[i],z=metricGrid.depth_m[i];
 rangeEl('rangeInspect').textContent=d==null?'No supported depth for this image region.':
  `ESTIMATE · camera-to-surface: ${d.toFixed(2)} m / ${(d/.3048).toFixed(1)} ft · forward depth: ${z.toFixed(2)} m.\nCoarse image tile, not validated clearance. Walls/frames and background must be inspected separately.`;
};
rangeEl('distanceExpected').addEventListener('focus',()=>{held.clear();resetController();send('stop').catch(()=>{});});
async function captureDistanceCheck(){
 const value=Number(rangeEl('distanceExpected').value);
 if(window.TELLO_PLAYBACK_ONLY){rangeEl('distanceCheckStatus').textContent='Known-distance checks require a live camera and measured reference.';return;}
 const button=rangeEl('distanceCapture');button.disabled=true;
 try{
  held.clear();resetController();await send('stop');
  const r=await fetch('/distance-test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_ft:value,samples:10})});
  if(!r.ok)throw Error('Distance test could not start. Check that metric depth is producing frames and the distance is between 0.5 and 15 feet.');
  rangeEl('distanceCheckStatus').textContent='Request queued. Keep the measured surface steady in the center target. Slow processing is allowed for this stationary test; collection can take up to 3 minutes.';
 }catch(error){rangeEl('distanceCheckStatus').textContent=error.message;button.disabled=false;}
}
function drawLocalGrid(){
 const canvas=rangeEl('localGridCanvas'),ratio=window.devicePixelRatio||1;
 const w=Math.max(300,canvas.clientWidth),h=330;canvas.width=w*ratio;canvas.height=h*ratio;
 const ctx=canvas.getContext('2d');ctx.scale(ratio,ratio);ctx.fillStyle='#111d2c';ctx.fillRect(0,0,w,h);
 if(!localGrid)return;
 const three=rangeEl('localGridView').value==='three',costs=rangeEl('localGridCosts').checked;
 const costMap=new Map((localPlan?.costs||[]).map(p=>[p.cell.join(','),p]));
 const res=localGrid.resolution,scale=Math.min(w/9,h/7);
 const project=cell=>{const [x,y,z]=cell.map(v=>v*res);return three?[w*.5+(x-y*.4)*scale,h*.8-(y*.3+z*.7)*scale]:[w*.5+x*scale,h*.94-y*scale];};
 const rows=localGrid.cells.filter(row=>three||Math.abs(row.cell[2]*res)<.4);
 rows.sort((a,b)=>(a.state==='occupied_candidate')-(b.state==='occupied_candidate'));
 for(const row of rows){
  const point=project(row.cell),cost=costMap.get(row.cell.join(','));
  ctx.fillStyle=row.state==='occupied_candidate'?'#ffb05e':costs?(cost?.blocked?'#443848':`hsl(${Math.max(0,160-(cost?.cost||0)*8)},55%,45%)`):three?'#31596a':'#295e79';
  const size=Math.max(2,res*scale*.9);ctx.fillRect(point[0]-size/2,point[1]-size/2,size,size);
 }
 ctx.fillStyle='#85f2d2';const origin=project([0,0,0]);ctx.beginPath();ctx.arc(origin[0],origin[1],5,0,Math.PI*2);ctx.fill();
 for(const goal of localPlan?.goals||[]){const p=project(goal.cell);ctx.strokeStyle='#ff83ce';ctx.lineWidth=2;ctx.strokeRect(p[0]-6,p[1]-6,12,12);}
 ctx.fillStyle='#d5dfeb';ctx.font='13px system-ui';ctx.fillText('MODEL ESTIMATES · CAMERA FRAME · NO FLIGHT AUTHORIZATION',10,20);
}
rangeEl('localGridView').onchange=drawLocalGrid;rangeEl('localGridCosts').onchange=drawLocalGrid;
window.addEventListener('resize',drawLocalGrid);
async function refreshRange(){
 const results=await Promise.allSettled(['range-status.json','range-grid.json','local-occupancy.json','scan-preview.json','distance-test-status.json','live-scene.json','scan-status.json'].map(rangeJson));
 const value=i=>results[i].status==='fulfilled'?results[i].value:null;
 const status=value(0);
 if(status){
  const age=status.output_stamp_ns?Date.now()/1000-status.output_stamp_ns/1e9:null;
  rangeEl('rangeStatus').textContent=`${status.model} · ${status.state} · ${status.device||'loading'} · input target ${status.input_size}px · inference ${status.inference_seconds?.toFixed(2)??'?'}s · source age ${age?.toFixed(2)??'?'}s. ESTIMATED distances; not validated.`;
  if(status.output_stamp_ns){const image=rangeEl('metricRangeImage');image.hidden=false;image.src='/depth.jpg?t='+status.output_stamp_ns;}
 }
 metricGrid=value(1)||metricGrid;
 localGrid=value(2)||localGrid;localPlan=value(3)||localPlan;
 if(localGrid){
  const age=Date.now()/1000-localGrid.stamp_ns/1e9;
  rangeEl('localGridStatus').textContent=`${age>3?'STALE · ':''}${localGrid.occupied_cells} occupied candidates · ${localGrid.free_candidate_cells} free-space candidates · camera-up not verified gravity.\n${localPlan?.reason||'Waiting for viewpoint scoring'}\nViewpoint proposals: ${localPlan?.goals?.length||0}. Costs favor clearance and penalize low overhead surfaces. This is a rolling local preview; it is not a merged room map.\n${value(6)?.reason||'Waiting for ROS scan-readiness status'}`;
  drawLocalGrid();
 }
 const test=value(4);
 if(test){
  rangeEl('distanceCapture').disabled=test.state==='collecting';
  rangeEl('distanceCheckStatus').textContent=test.state==='error'?test.message:
   `${test.state} · ${test.count}/${test.requested} fresh samples at ${(test.expected_m/.3048).toFixed(1)} ft\n`+
   `Mean absolute error: ${test.mean_absolute_error_m?.toFixed(3)??'?'} m · worst overestimate: ${test.worst_overestimate_m?.toFixed(3)??'?'} m · inference p95: ${test.inference_p95_seconds?.toFixed(2)??'?'}s\nNo flight authorization is granted by this test.`;
 }
 const scene=value(5);
 if(scene&&scene.objects?.length)rangeEl('localGridStatus').textContent+='\nObjects on the exact depth frame: '+scene.objects.slice(0,8).map(o=>`${o.label}${o.dynamic?' (dynamic)':''}: ~${(o.near_distance_estimated_m/.3048).toFixed(1)} ft`).join(' · ');
 if(window.TELLO_PLAYBACK_ONLY)rangeEl('distanceCapture').disabled=true;
 setTimeout(refreshRange,700);
}
drawLocalGrid();refreshRange();
