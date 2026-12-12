/* Reparent existing panels, preserving their IDs, listeners and model updates. */
(()=>{
 const names=['manual','vision','maps','telemetry'];
 const panels={};
 const descriptions={manual:'Enable manual input, set up your controller and choose object avoidance.',vision:'Camera and model outputs. Status and timing appear beneath each preview.',maps:'Live map estimates, marker positioning and the return-direction preview.',telemetry:'Flight state, raw sensor readings and recorded-flight comparisons.'};
 for(const name of names){
  const panel=document.createElement('main');panel.id='panel-'+name;
  panel.className='dashboard-panel';panel.setAttribute('role','tabpanel');
  panel.setAttribute('aria-labelledby','tab-'+name);panel.hidden=name!=='manual';
  const intro=document.createElement('p');intro.className='map-caption';intro.textContent=descriptions[name];panel.appendChild(intro);
  document.body.appendChild(panel);panels[name]=panel;
 }
 function move(id,name){const node=document.getElementById(id);if(node)panels[name].appendChild(node);}
 move('pad','manual');
 const grid=document.getElementById('visionModels');grid.classList.add('model-grid');
 const cameras=document.getElementById('cameraViews');
 for(const child of Array.from(cameras.children)){
  if(child.id==='legacyMapHelp'){child.hidden=true;continue;}
  child.classList.add('vision-card');grid.insertBefore(child,grid.firstChild);
 }
 cameras.remove();
 move('telemetry','telemetry');move('slamPerformance','vision');
 move('visionHeading','vision');move('visionDescription','vision');move('visionModels','vision');
 const metric=document.getElementById('metricRangePanel');metric.classList.add('vision-card');grid.appendChild(metric);
 const markerImage=document.getElementById('markerPreview');
 const markerCard=document.createElement('div');markerCard.className='vision-card';
 const title=document.createElement('h4');title.textContent='Marker detection';markerCard.appendChild(title);
 markerCard.appendChild(markerImage);markerCard.appendChild(document.getElementById('markerStatus'));grid.appendChild(markerCard);
 const note=document.createElement('p');note.className='map-caption';note.textContent='Marker positions and return-reference checks are in Maps.';markerCard.appendChild(note);
 move('surfaceSignals','telemetry');move('driverTelemetryPanel','telemetry');move('comparisonPanel','telemetry');
 move('status','maps');move('environmentMapPanel','maps');move('localOccupancyPanel','maps');move('markerPanel','maps');
 let current='manual';
 function select(name,focus=false){
  if(!names.includes(name))return;
  if(current==='manual'&&name!=='manual')setControls(false);
  current=name;
  for(const item of names){
   const button=document.getElementById('tab-'+item),chosen=item===name;
   panels[item].hidden=!chosen;button.setAttribute('aria-selected',String(chosen));button.tabIndex=chosen?0:-1;
  }
  if(focus)document.getElementById('tab-'+name).focus();
  window.dispatchEvent(new Event('resize'));
 }
 for(const name of names){
  const button=document.getElementById('tab-'+name);
  button.addEventListener('click',()=>select(name));
  button.addEventListener('keydown',event=>{
   let index=names.indexOf(name);
   if(event.key==='ArrowRight')index=(index+1)%names.length;
   else if(event.key==='ArrowLeft')index=(index+names.length-1)%names.length;
   else if(event.key==='Home')index=0;
   else if(event.key==='End')index=names.length-1;
   else return;
   event.preventDefault();select(names[index],true);
  });
 }
 if(window.TELLO_PLAYBACK_ONLY)document.querySelectorAll('[data-flight-action]').forEach(button=>button.disabled=true);
 function controlSummary(){document.getElementById('dashboardControlState').textContent=window.TELLO_PLAYBACK_ONLY?'Recording playback · flight controls disabled':controlsEnabled?'Manual controls ON':'Manual controls OFF';}
 controlSummary();setInterval(controlSummary,250);
})();
