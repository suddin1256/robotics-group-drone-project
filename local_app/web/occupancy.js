/* Saved room evidence only. No control requests or flight authorization. */
function occupancyGeometry(grid, mesh, roomMap) {
 const valid=p=>Array.isArray(p)&&p.length>=3&&p.slice(0,3).every(Number.isFinite);
 const floor=mesh?.floor?.state==='estimated'?mesh.floor:null;
 const basis=floor?.basis||[[1,0,0],[0,1,0],[0,0,1]],origin=floor?.origin||[0,0,0];
 const project=p=>basis.map(axis=>axis.reduce((sum,v,i)=>sum+v*(p[i]-origin[i]),0));
 const resolution=Number(grid?.resolution);
 if(!Number.isFinite(resolution)||resolution<=0)return {cells:[],resolution:1,averageHeight:0,floorEstimated:!!floor,units:grid?.units||'unverified map units'};
 const cells=(grid.cells||[]).filter(r=>valid(r.cell)&&['occupied_candidate','free_candidate','unknown'].includes(r.state)).map(r=>({point:project(r.cell.slice(0,3).map(v=>(v+.5)*resolution)),state:r.state}));
 const cameras=(roomMap?.paths||[]).flatMap(path=>path.points||[]).filter(valid).map(project);
 const averageHeight=cameras.length?cameras.reduce((sum,p)=>sum+p[2],0)/cameras.length:cells.length?cells.reduce((sum,c)=>sum+c.point[2],0)/cells.length:0;
 return {cells,resolution,averageHeight,hasCameraHeight:!!cameras.length,floorEstimated:!!floor,units:grid.units||'unverified map units'};
}

class RoomOccupancyViewer {
 constructor(canvas){
  this.canvas=canvas;this.mode='two';this.yaw=.5;this.pitch=.6;this.zoom=1;this.data={cells:[],resolution:1};this.height=0;this.showFree=true;
  let drag=null;canvas.style.touchAction='none';
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(!drag||this.mode!=='three')return;this.yaw+=(e.clientX-drag[0])*.008;this.pitch=Math.max(.1,Math.min(1.5,this.pitch+(e.clientY-drag[1])*.008));drag=[e.clientX,e.clientY];this.draw();};
  canvas.onpointerup=canvas.onpointercancel=()=>drag=null;
  canvas.onwheel=e=>{e.preventDefault();this.zoom=Math.max(.2,Math.min(10,this.zoom*Math.exp(-e.deltaY*.001)));this.draw();};
  this.observer=new ResizeObserver(()=>this.draw());this.observer.observe(canvas);
 }
 set(data){this.data=data;this.height=data.averageHeight;this.fit();}
 fit(){this.zoom=1;this.draw();}
 destroy(){this.observer.disconnect();}
 draw(){
  const canvas=this.canvas,w=Math.max(canvas.clientWidth,300),h=520,ratio=window.devicePixelRatio||1;
  canvas.width=w*ratio;canvas.height=h*ratio;const ctx=canvas.getContext('2d');ctx.scale(ratio,ratio);ctx.fillStyle='#101c27';ctx.fillRect(0,0,w,h);
  const d=this.data,three=this.mode==='three';
  const project=p=>{if(!three)return [p[0],p[1],p[2]];const x=p[0]*Math.cos(this.yaw)-p[1]*Math.sin(this.yaw),y=p[0]*Math.sin(this.yaw)+p[1]*Math.cos(this.yaw);return [x,y*Math.cos(this.pitch)-p[2]*Math.sin(this.pitch),y*Math.sin(this.pitch)+p[2]*Math.cos(this.pitch)];};
  const all=d.cells.map(c=>({...c,q:project(c.point)}));
  if(!all.length){ctx.fillStyle='#b7c7d6';ctx.font='16px system-ui';ctx.fillText('No saved occupancy yet. Build this room from its recordings first.',20,42);return;}
  const bounds=all.reduce((a,c)=>[Math.min(a[0],c.q[0]),Math.min(a[1],c.q[1]),Math.max(a[2],c.q[0]),Math.max(a[3],c.q[1])],[Infinity,Infinity,-Infinity,-Infinity]);
  const lo=bounds.slice(0,2),hi=bounds.slice(2);
  const scale=Math.min((w-50)/Math.max(hi[0]-lo[0],d.resolution),(h-65)/Math.max(hi[1]-lo[1],d.resolution))*this.zoom;
  const rows=all.filter(c=>(this.showFree||c.state!=='free_candidate')&&(three||Math.abs(c.point[2]-this.height)<=d.resolution*1.5));
  // Occupied evidence draws last in the 2D slice; it never becomes clear space.
  rows.sort((a,b)=>three?a.q[2]-b.q[2]:({free_candidate:0,unknown:1,occupied_candidate:2}[a.state]-{free_candidate:0,unknown:1,occupied_candidate:2}[b.state]));
  const stride=Math.max(1,Math.ceil(rows.length/60000));
  for(let i=0;i<rows.length;i+=stride){const c=rows[i],x=w/2+(c.q[0]-(lo[0]+hi[0])/2)*scale,y=h/2-(c.q[1]-(lo[1]+hi[1])/2)*scale,size=Math.max(2,d.resolution*scale*.9);ctx.fillStyle=c.state==='occupied_candidate'?'#ffae65':c.state==='free_candidate'?'#326b86':'#636172';ctx.fillRect(x-size/2,y-size/2,size,size);}
  ctx.fillStyle='#d1deea';ctx.font='13px system-ui';ctx.fillText(`${three?'3D saved evidence':'2D height slice'} · ${rows.length.toLocaleString()} cells · ${stride>1?'display subsampled · ':''}UNKNOWN IS BLOCKED`,15,24);
 }
}
if(typeof module!=='undefined')module.exports={occupancyGeometry};
