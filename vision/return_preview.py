"""Current-session visual return estimate. No command or landing interface."""
import math
import numpy as np
try:
    from .marker_mapping import estimate_scale
    from .marker_recovery import MarkerRecovery
except ImportError:
    from marker_mapping import estimate_scale
    from marker_recovery import MarkerRecovery


def valid_pose(value):
    try:
        pose=np.asarray(value,float)
        return pose.shape==(4,4) and np.isfinite(pose).all() and np.linalg.norm(pose[:3,:3].T@pose[:3,:3]-np.eye(3))<.02 and np.linalg.det(pose[:3,:3])>.98
    except (TypeError,ValueError):return False


class ReturnPreview:
    def __init__(self):
        self.launch=None;self.origin=None;self.ground_image=None;self.ground_stamp=None
        self.pending=[];self.paired=set();self.rows=[];self.scale={'state':'unavailable'}
        self.last_fit=0.;self.last_relocalize=0.
        self.pair_origin=None
        self.needs_launch_recheck=False
        self.marker_recovery=MarkerRecovery()
    def observe_ground(self,phase,source,image,observation):
        if phase!='grounded':return
        # A new grounded setup must not inherit the previous landing reference.
        self.marker_recovery.reset(observation.get('map_origin') if observation else None)
        self.ground_image=image.copy();self.ground_stamp=source
        self.launch=None;self.origin=None
        if observation and abs(source-observation.get('source_stamp',0))<=.3 and valid_pose(observation.get('camera_to_world')):
            self.launch=np.array(observation['camera_to_world']);self.origin=str(observation['map_origin']);self.needs_launch_recheck=False
    def pair(self,source,markers,live,origin):
        import json
        if origin is None:return
        if self.pair_origin!=str(origin):
            self.rows=[];self.pending=[];self.paired=set();self.scale={'state':'unavailable'};self.pair_origin=str(origin)
        self.pending.append((source,markers));self.pending=self.pending[-100:]
        remaining=[]
        for stamp,items in self.pending:
            if stamp in self.paired:continue
            try:
                observation=json.loads((live/'observations'/f'{round(stamp*1e6)}.json').read_text())
                if str(observation['map_origin'])!=str(origin):continue
                pose=np.array(observation['camera_to_world'])
                if not valid_pose(pose):continue
                for marker in items:
                    if not marker.get('pose_usable_for_testing'):continue
                    tag=np.array(marker['marker_to_camera'])
                    if not valid_pose(tag):continue
                    self.rows.append({'stamp':stamp,'id':marker['id'],'camera':pose[:3,3],
                                      'offset':pose[:3,:3]@tag[:3,3]})
                self.paired.add(stamp)
            except (OSError,ValueError,KeyError):
                if source-stamp<3:remaining.append((stamp,items))
        self.pending=remaining;self.rows=self.rows[-400:]
        if len(self.paired)>1500:self.paired={r['stamp'] for r in self.rows}
    def evaluate(self,slam,observation,source):
        result={'state':'unavailable','preview_only':True,'motion_authorized':False,'landing_authorized':False,
                'launch_reference_saved':self.launch is not None,'reason':'Waiting for current visual position'}
        if slam.get('state')!='Tracking':
            if self.launch is not None:self.needs_launch_recheck=True
            return dict(result,reason='SLAM lost or initializing; return estimate unavailable')
        if not observation or not valid_pose(observation.get('camera_to_world')):return result
        age=source-observation.get('source_stamp',0)
        if not -.1<=age<=.5:return dict(result,reason='Visual pose stale; return estimate unavailable')
        origin=str(observation.get('map_origin'))
        if self.origin is not None and self.origin!=origin:
            self.launch=None;self.rows=[];self.pending=[];self.paired=set();self.scale={'state':'unavailable'};self.origin=None
            return dict(result,launch_reference_saved=False,reason='Visual frame reset; launch must be relocalized')
        if self.launch is None:return dict(result,reason='No connected launch reference. Ground image may be relocalized once landmarks are available.')
        if self.needs_launch_recheck:return dict(result,reason='Launch reference needs a visual recheck after tracking recovery')
        if self.scale.get('state')!='checked':return dict(result,reason=self.scale.get('reason','Waiting for a checked marker-derived metric scale'))
        pose=np.array(observation['camera_to_world']);scale=self.scale['scale_m_per_slam_unit']
        delta=(self.launch[:3,3]-pose[:3,3])*scale;camera=pose[:3,:3].T@delta
        bearing=math.degrees(math.atan2(camera[0],camera[2]))
        distance=float(np.linalg.norm(delta))
        direction='Turn right toward launch' if bearing>15 else 'Turn left toward launch' if bearing< -15 else 'Launch direction aligned; path has not been checked'
        return dict(result,state='estimate',reason='Current-session visual estimate only; not a clear route or landing target',
                    distance_to_launch_camera_m=distance,camera_vector_m=camera.tolist(),camera_bearing_deg=bearing,
                    scale_heldout_p95_m=self.scale.get('heldout_p95_m'),proposal=direction+' (preview only)',
                    reference_note='Reference is the grounded camera position. Vertical difference is included; no descent is proposed.')
    def tick(self,live,slam,observation,source,markers,phase,image,k,d):
        import cv2
        self.observe_ground(phase,source,image,observation)
        origin=slam.get('map_origin')
        if self.origin is not None and str(origin)!=self.origin:
            # evaluate clears all scale/pair state before accepting another map.
            return self.evaluate(slam,observation,source)
        self.pair(source,markers,live,origin)
        if source-self.last_fit>=1:
            self.scale=estimate_scale(self.rows);self.last_fit=source
        if self.ground_image is not None and source-self.last_relocalize>=5 and slam.get('state')=='Tracking':
            self.last_relocalize=source
            try:
                try:
                    from .map_relocalization import locate_image
                except ImportError:
                    from map_relocalization import locate_image
                points=np.asarray(slam.get('points',[]),float);descriptors=slam.get('landmark_descriptors',[])
                ids=[i for i,x in enumerate(descriptors[:len(points)]) if isinstance(x,list) and len(x)==32]
                if len(ids)>=35:
                    # This is one frozen launch image, not continuous extra SLAM.
                    small=cv2.resize(self.ground_image,(320,240))
                    result,_=locate_image(small,points[ids],np.array([descriptors[i] for i in ids],np.uint8),k,d)
                    if result is not None and result.get('pose') is not None:
                        pose=np.array(result['pose'])
                        if valid_pose(pose):self.launch=pose;self.origin=str(origin);self.needs_launch_recheck=False
            except (ValueError,KeyError,cv2.error):pass
        visual=self.evaluate(slam,observation,source)
        if visual['state']=='estimate':
            self.marker_recovery.learn(origin,source,markers,observation['camera_to_world'],self.launch,self.scale['scale_m_per_slam_unit'])
        recovered=self.marker_recovery.locate(origin,source,markers)
        if visual['state']!='estimate' and recovered['state']=='estimate':
            return dict(recovered,visual_reason=visual['reason'],launch_reference_saved=True)
        return dict(visual,localization_source='visual_slam',marker_recovery=recovered)
