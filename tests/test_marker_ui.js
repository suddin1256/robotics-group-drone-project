const fs=require('fs'),vm=require('vm'),assert=require('assert');
const nodes={markerStatus:{textContent:''},markerPreview:{hidden:true},returnPreviewStatus:{textContent:''}};
let data={state:'observing',image_stamp_ns:Date.now()*1e6,markers:[{id:0,range_m:.6096,wall_normal_distance_m:.6,edge_px:70,stable_for_testing:true}],home_reference_saved:true,room_alignment:'not established'};
const box={document:{getElementById:id=>nodes[id]},Date,Number,Error,setTimeout(){},fetch:async()=>({ok:true,json:async()=>data})};
vm.createContext(box);vm.runInContext(fs.readFileSync(require('path').join(__dirname,'../ros/marker_ui.js'),'utf8'),box);
(async()=>{
 await new Promise(setImmediate);
 assert(nodes.markerStatus.textContent.includes('ID 0: range 2.00 ft'));assert(!nodes.markerPreview.hidden);
 assert(nodes.markerStatus.textContent.includes('no autonomous movement'));
 data.return_preview={state:'estimate',localization_source:'marker_recovery',marker_ids:[0,1],distance_to_launch_camera_m:.6096,camera_bearing_deg:12,proposal:'Preview direction',reference_note:'No movement'};
 await box.refreshMarkers();assert(nodes.returnPreviewStatus.textContent.includes('Marker-assisted recovery · IDs 0, 1'));
 assert(nodes.returnPreviewStatus.textContent.includes('PREVIEW ONLY'));
 data={...data,image_stamp_ns:(Date.now()-2000)*1e6};await box.refreshMarkers();
 assert(nodes.markerPreview.hidden);assert(nodes.markerStatus.textContent.includes('stale'));
 assert(nodes.returnPreviewStatus.textContent.includes('unavailable'));
 data={...data,image_stamp_ns:Date.now()*1e6,markers:[],home_reference_saved:false};await box.refreshMarkers();
 assert(nodes.markerStatus.textContent.includes('No known marker visible'));assert(nodes.markerStatus.textContent.includes('ID 0 need not be visible from launch'));
 console.log('Marker display, stale-frame hiding and passive-only status passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
