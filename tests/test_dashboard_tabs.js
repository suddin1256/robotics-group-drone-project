const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
class Element{
 constructor(id=''){this.id=id;this.children=[];this.attributes={};this.listeners={};this.classList={add(){}};}
 appendChild(node){node.remove();this.children.push(node);node.parent=this;return node;}
 insertBefore(node,before){node.remove();const i=this.children.indexOf(before);this.children.splice(i<0?this.children.length:i,0,node);node.parent=this;}
 remove(){if(this.parent){this.parent.children=this.parent.children.filter(n=>n!==this);this.parent=null;}}
 setAttribute(key,value){this.attributes[key]=value;}
 addEventListener(type,fn){this.listeners[type]=fn;}
 focus(){this.focused=true;}
 get firstChild(){return this.children[0];}
}
function run(playback){
 const nodes={},body=new Element('body');
 for(const id of ['pad','visionModels','cameraViews','legacyMapHelp','telemetry','slamPerformance','visionHeading','visionDescription','metricRangePanel','markerPreview','markerStatus','surfaceSignals','driverTelemetryPanel','comparisonPanel','status','environmentMapPanel','localOccupancyPanel','markerPanel','dashboardControlState',...['manual','vision','maps','telemetry'].map(x=>'tab-'+x)]){nodes[id]=new Element(id);body.appendChild(nodes[id]);}
 nodes.cameraViews.appendChild(new Element('cameraCard'));nodes.cameraViews.appendChild(nodes.legacyMapHelp);
 nodes.markerPanel.appendChild(nodes.surfaceSignals);nodes.markerPanel.appendChild(nodes.markerPreview);nodes.markerPanel.appendChild(nodes.markerStatus);nodes.metricRangePanel.appendChild(nodes.localOccupancyPanel);
 const actions=[new Element(),new Element()];let stops=0;
 const context={document:{body,createElement:()=>new Element(),getElementById:id=>nodes[id]||body.children.find(n=>n.id===id),querySelectorAll:()=>actions},window:{TELLO_PLAYBACK_ONLY:playback,dispatchEvent(){}},Event:class{},controlsEnabled:true,setControls(value){assert.equal(value,false);stops++;context.controlsEnabled=false;},setInterval(){}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ros/dashboard_tabs.js'),'utf8'),context);
 assert.equal(nodes.pad.parent.id,'panel-manual');assert.equal(nodes.markerPreview.parent.parent.id,'visionModels');assert.equal(nodes.metricRangePanel.parent.id,'visionModels');
 assert.equal(nodes.localOccupancyPanel.parent.id,'panel-maps');assert.equal(nodes.surfaceSignals.parent.id,'panel-telemetry');
 nodes['tab-vision'].listeners.click();assert.equal(stops,1);assert.equal(nodes['tab-vision'].attributes['aria-selected'],'true');assert.equal(nodes.pad.parent.hidden,true);
 nodes['tab-maps'].listeners.click();assert.equal(stops,1);
 nodes['tab-maps'].listeners.keydown({key:'End',preventDefault(){}});assert.equal(nodes['tab-telemetry'].focused,true);
 if(playback)assert(actions.every(n=>n.disabled));
}
run(false);run(true);console.log('Dashboard tabs preserve panels, stop hidden manual input and disable playback actions');
