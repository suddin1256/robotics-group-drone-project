"""Read-only localization from frozen current-session markers. No flight outputs."""
import math
import numpy as np
try:
    from .marker_mapping import rotation_mean
except ImportError:
    from marker_mapping import rotation_mean


def angle(a,b):
    return float(np.degrees(np.arccos(np.clip((np.trace(a.T@b)-1)/2,-1,1))))


class MarkerRecovery:
    def __init__(self):
        self.origin=None;self.scale=None;self.launch=None;self.samples={};self.anchors={}
        self.last_source=None;self.previous=None;self.streak=0
    def reset(self,origin):
        self.__init__();self.origin=str(origin)
    def learn(self,origin,source,markers,pose,launch,scale):
        if self.origin!=str(origin):self.reset(origin)
        metric=np.array(pose,float).copy();metric[:3,3]*=scale
        home=np.array(launch,float).copy();home[:3,3]*=scale
        if self.scale is None:self.scale=scale;self.launch=home
        if abs(scale/self.scale-1)>.1 or np.linalg.norm(home[:3,3]-self.launch[:3,3])>.15 or angle(home[:3,:3],self.launch[:3,:3])>10:
            return
        for marker in markers:
            if not self.usable(marker):continue
            tag=metric@np.asarray(marker['marker_to_camera'],float);id=marker['id']
            # Frozen anchors must not drift along with a failing visual map.
            if id in self.anchors:continue
            group=self.samples.setdefault(id,[])
            if group and source<=group[-1][0]:continue
            group.append((source,tag));self.samples[id]=group=group[-60:]
            if len(group)<12 or group[-1][0]-group[0][0]<1.:continue
            cut=len(group)//2;training=[t for _,t in group[:cut]];held=[t for _,t in group[cut:]]
            center=np.median([t[:3,3] for t in training],axis=0);rotation=rotation_mean([t[:3,:3] for t in training])
            errors=[np.linalg.norm(t[:3,3]-center) for t in held]
            angles=[angle(rotation,t[:3,:3]) for t in held]
            if np.quantile(errors,.95)>.08 or np.quantile(angles,.95)>8:continue
            anchor=np.eye(4);anchor[:3,:3]=rotation;anchor[:3,3]=center
            self.anchors[id]={'pose':anchor,'learned_at':source,'heldout_p95_m':float(np.quantile(errors,.95))}
    @staticmethod
    def usable(marker):
        try:
            t=np.asarray(marker['marker_to_camera'],float)
            return (marker.get('pose_usable_for_testing',False) and marker.get('edge_px',0)>=40
                    and marker.get('reprojection_rms_px',99)<=1.5 and t.shape==(4,4)
                    and np.isfinite(t).all() and t[2,3]>0
                    and np.linalg.norm(t[:3,:3].T@t[:3,:3]-np.eye(3))<.02 and np.linalg.det(t[:3,:3])>.98)
        except (KeyError,ValueError,TypeError):return False
    def locate(self,origin,source,markers):
        empty={'state':'unavailable','preview_only':True,'motion_authorized':False,'landing_authorized':False,
               'localization_source':'marker_recovery','learned_marker_ids':sorted(self.anchors),
               'reason':'No trusted current-session marker visible'}
        if self.origin!=str(origin):self.reset(origin);return dict(empty,learned_marker_ids=[],reason='Map reset; marker anchors cleared')
        if self.last_source is not None and source<=self.last_source:
            return dict(empty,reason='Duplicate or reversed marker frame')
        self.last_source=source;candidates=[]
        for marker in markers:
            anchor=self.anchors.get(marker['id'])
            if anchor is None or not self.usable(marker):continue
            if source<=anchor['learned_at']:continue
            pose=anchor['pose']@np.linalg.inv(np.asarray(marker['marker_to_camera'],float))
            candidates.append((marker['id'],pose,anchor['heldout_p95_m']))
        if not candidates:
            self.previous=None;self.streak=0;return empty
        poses=[p for _,p,_ in candidates];center=np.median([p[:3,3] for p in poses],axis=0);rotation=rotation_mean([p[:3,:3] for p in poses])
        if any(np.linalg.norm(p[:3,3]-center)>.12 or angle(rotation,p[:3,:3])>10 for p in poses):
            self.previous=None;self.streak=0;return dict(empty,reason='Visible marker poses disagree; recovery rejected')
        pose=np.eye(4);pose[:3,:3]=rotation;pose[:3,3]=center
        if self.previous is not None:
            dt=source-self.previous[0]
            consistent=0<dt<=.5 and np.linalg.norm(center-self.previous[1][:3,3])<=.08+dt*.8 and angle(rotation,self.previous[1][:3,:3])<=5+dt*100
            self.streak=self.streak+1 if consistent else 1
        else:self.streak=1
        self.previous=(source,pose)
        if self.streak<3:return dict(empty,reason='Collecting three fresh consistent marker poses')
        delta=self.launch[:3,3]-center;camera=rotation.T@delta;bearing=math.degrees(math.atan2(camera[0],camera[2]))
        return dict(empty,state='estimate',reason='Marker-assisted position preview; physical accuracy and route unverified',
                    source_stamp=source,marker_ids=[id for id,_,_ in candidates],camera_to_world_metric=pose.tolist(),
                    distance_to_launch_camera_m=float(np.linalg.norm(delta)),camera_vector_m=camera.tolist(),camera_bearing_deg=bearing,
                    anchor_heldout_p95_m=max(e for _,_,e in candidates),
                    proposal=('Turn right toward launch' if bearing>15 else 'Turn left toward launch' if bearing< -15 else 'Launch direction aligned; path has not been checked')+' (marker preview only)',
                    reference_note='Grounded camera reference; vertical separation included. No descent or movement authorized.')
