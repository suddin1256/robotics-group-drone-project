"""Checked metric marker constraints for experimental reconstruction, not navigation."""
import json
from pathlib import Path
import cv2
import numpy as np

VERSION=1
SIDE=.15
WALL_CENTER_HEIGHT=1.3612277777777777


def rotation_mean(rotations):
    u,_,vt=np.linalg.svd(np.sum(rotations,axis=0));fix=np.eye(3);fix[2,2]=np.linalg.det(u@vt)
    return u@fix@vt


def estimate_scale(rows):
    """Stationary known-size tags constrain monocular scale. Later frames held out."""
    if len(rows)<24:return {'state':'unavailable','reason':'Need 24 exact-frame marker/visual pairs'}
    rows=sorted(rows,key=lambda r:r['stamp']);cut=int(len(rows)*.6);groups={}
    for r in rows[:cut]:groups.setdefault(r['id'],[]).append(r)
    numerator=denominator=0.;train={}
    for id,group in groups.items():
        if len(group)<8:continue
        p=np.array([r['camera'] for r in group]);q=np.array([r['offset'] for r in group])
        pc=p-p.mean(0);qc=q-q.mean(0);numerator-=float(np.sum(pc*qc));denominator+=float(np.sum(pc*pc));train[id]=(p,q)
    if denominator<1e-9:return {'state':'unavailable','reason':'Insufficient visual movement for marker scale'}
    scale=numerator/denominator
    if not 1e-6<scale<1e6:return {'state':'rejected','reason':'Nonpositive or invalid marker scale'}
    baseline=max((float(np.linalg.norm(np.ptp(p,axis=0)))*scale for p,_ in train.values()),default=0.)
    if baseline<.15:return {'state':'unavailable','reason':'Need at least 15 cm of observed camera movement'}
    positions={id:np.median(scale*p+q,axis=0) for id,(p,q) in train.items()}
    errors=[float(np.linalg.norm(scale*r['camera']+r['offset']-positions[r['id']])) for r in rows[cut:] if r['id'] in positions]
    if len(errors)<8:return {'state':'unavailable','reason':'Not enough later marker observations for a scale check'}
    p50,p95=np.quantile(errors,[.5,.95])
    if p50>.08 or p95>.15:return {'state':'rejected','reason':'Later marker observations disagree with the early scale','heldout_p50_m':float(p50),'heldout_p95_m':float(p95)}
    return {'state':'checked','scale_m_per_slam_unit':float(scale),'heldout_pairs':len(errors),
            'heldout_p50_m':float(p50),'heldout_p95_m':float(p95),'baseline_m':baseline,
            'reason':'Same-session consistency checked; physical accuracy and navigation remain unverified'}


def constraints_from_rows(rows):
    report=estimate_scale(rows);report.update(version=VERSION,markers=[],navigation_validated=False)
    if report['state']!='checked':return report
    scale=report['scale_m_per_slam_unit'];groups={}
    for row in rows:groups.setdefault(row['id'],[]).append(row)
    for id,group in groups.items():
        if len(group)<8:continue
        points=np.array([scale*r['camera']+r['offset'] for r in group]);center=np.median(points,axis=0)
        scatter=float(np.quantile(np.linalg.norm(points-center,axis=1),.95))
        rotations=[r['rotation'] for r in group if 'rotation' in r]
        if len(rotations)<8 or scatter>.15:continue
        orientation=rotation_mean(rotations)
        angles=[np.degrees(np.arccos(np.clip((np.trace(orientation.T@r)-1)/2,-1,1))) for r in rotations]
        angle=float(np.quantile(angles,.95))
        if angle>15:continue
        report['markers'].append({'id':id,'position':(center/scale).tolist(),'rotation':orientation.tolist(),
            'length_m':SIDE,'observations':len(group),'scatter_p95_m':scatter,'rotation_p95_deg':angle})
    if not report['markers']:report.update(state='rejected',reason='No stationary marker poses passed position/orientation checks')
    return report


def pose_for_observation(data,observation,k,d):
    """Use current optimized keyframes or held-out PnP; never an old gauge blindly."""
    stamp=observation['source_stamp']
    for t,pose in zip(data.get('camera_times',[]),data.get('camera_poses',[])):
        if abs(t-stamp)<.00001:
            pose=np.asarray(pose,float)
            if pose.shape==(4,4) and np.isfinite(pose).all():return pose
    coordinates=dict(zip(data.get('landmark_ids',[]),data.get('points',[])))
    features=[f for f in observation.get('features',[]) if f[0] in coordinates]
    if len(features)<30:return None
    features=features[::max(1,len(features)//300)]
    points=np.array([coordinates[f[0]] for f in features],float);uv=np.array([f[1:3] for f in features],float)
    held=np.arange(len(points))%5==0
    if np.min(np.ptp(uv,axis=0))<16:return None
    cv2.setRNGSeed(7)
    ok,r,t,ids=cv2.solvePnPRansac(points[~held],uv[~held],k,d,iterationsCount=80,reprojectionError=2.5,flags=cv2.SOLVEPNP_EPNP)
    if not ok or ids is None or len(ids)<16:return None
    projected=cv2.projectPoints(points[held],r,t,k,d)[0].reshape(-1,2)
    if np.quantile(np.linalg.norm(projected-uv[held],axis=1),.9)>3.5:return None
    rotation=cv2.Rodrigues(r)[0]
    if np.mean(((points@rotation.T+t[:,0])[:,2])>0)<.9:return None
    pose=np.eye(4);pose[:3,:3]=rotation.T;pose[:3,3]=-rotation.T@t[:,0]
    return pose


def load_constraints(capture,data):
    """Immutable observations, filtered to this exact map origin; cached per snapshot."""
    empty={'state':'unavailable','reason':'No recorded marker source','markers':[],'navigation_validated':False}
    try:
        live=Path(json.loads((capture/'source.json').read_text())['live'])
        folder=live/'marker-frames-hq' if (live/'marker-frames-hq').exists() else live/'marker-frames'
        files=sorted(folder.glob('*.json'))
        fingerprint=[VERSION,str(live),str(data.get('map_origin')),int((capture/'map.json').stat().st_mtime_ns),
                     len(files),folder.stat().st_mtime_ns]
        cache=capture/'marker-constraints.json'
        try:
            saved=json.loads(cache.read_text())
            if saved.get('fingerprint')==fingerprint:return saved['constraints']
        except (OSError,ValueError):pass
        try:
            from .marker_pose import MarkerDetector
        except ImportError:
            from marker_pose import MarkerDetector
        detector=MarkerDetector(live.parent/'assets/tello_320_dense.yaml');k=detector.base_k;d=detector.distortion
        rows=[]
        for file in files[::max(1,int(np.ceil(len(files)/900)))]:
            try:
                packet=json.loads(file.read_text());stamp=packet['source_stamp']
                observation=json.loads((live/'observations'/f'{round(stamp*1e6)}.json').read_text())
                if observation.get('map_origin')!=data.get('map_origin') or abs(observation['source_stamp']-stamp)>.00001:continue
                pose=pose_for_observation(data,observation,k,d)
                if pose is None:continue
                for marker in packet['markers']:
                    if not marker.get('pose_usable_for_testing') or marker.get('edge_px',0)<24 or marker.get('reprojection_rms_px',99)>2:continue
                    tag=np.asarray(marker['marker_to_camera'],float)
                    if tag.shape!=(4,4) or not np.isfinite(tag).all():continue
                    rows.append({'stamp':stamp,'id':marker['id'],'camera':pose[:3,3],
                                 'offset':pose[:3,:3]@tag[:3,3],'rotation':pose[:3,:3]@tag[:3,:3]})
            except (OSError,ValueError,KeyError,TypeError,cv2.error):continue
        report=constraints_from_rows(rows);report['paired_observations']=len(rows);report['input_archive']=str(folder)
        temporary=cache.with_suffix('.tmp');temporary.write_text(json.dumps({'fingerprint':fingerprint,'constraints':report},allow_nan=False));temporary.replace(cache)
        return report
    except (OSError,ValueError,KeyError,TypeError):return empty


def anchor_transform(constraints):
    if constraints.get('state')!='checked':return None
    scale=constraints['scale_m_per_slam_unit'];walls=[m for m in constraints['markers'] if m['id'] in range(1,6)]
    rotation=np.eye(3);translation=np.zeros(3);height_state='unavailable'
    if walls:
        up=np.mean([np.array(m['rotation'])[:,1] for m in walls],axis=0)
        if np.linalg.norm(up)<.5:return {'scale':scale,'rotation':rotation,'translation':translation,'matches':0,'inliers':0,'heldout_median_error':constraints['heldout_p50_m'],'marker_constrained':True,'registration_source':'marker_scale','marker_floor_reference':'unavailable'}
        up/=np.linalg.norm(up)
        if max(np.degrees(np.arccos(np.clip(up@np.array(m['rotation'])[:,1],-1,1))) for m in walls)<=12:
            x=np.array([1.,0,0]);x-=up*(x@up)
            if np.linalg.norm(x)<.1:x=np.array([0.,1,0]);x-=up*(x@up)
            x/=np.linalg.norm(x);rotation=np.array([x,np.cross(up,x),up])
            offsets=[WALL_CENTER_HEIGHT-scale*(rotation@np.array(m['position']))[2] for m in walls]
            if np.ptp(offsets)<=.15:translation[2]=np.median(offsets);height_state='wall_mount_assumption'
    return {'scale':scale,'rotation':rotation,'translation':translation,'matches':0,'inliers':0,
            'heldout_median_error':constraints['heldout_p50_m'],'marker_constrained':True,'registration_source':'marker_scale',
            'marker_floor_reference':height_state}


def marker_registration(source,target):
    if source.get('state')!='checked' or target.get('state')!='checked':return None,'No checked marker constraints'
    a={m['id']:m for m in source['markers']};b={m['id']:m for m in target['markers']};common=sorted(set(a)&set(b))
    if len(common)<2:return None,'Need two shared checked markers to merge captures'
    sm=source['scale_m_per_slam_unit'];tm=target['scale_m_per_slam_unit']
    centers=np.array([b[id]['position'] for id in common])*tm
    if np.linalg.norm(np.ptp(centers,axis=0))<.4:return None,'Shared marker centres are too close'
    corners=np.array([[-1,1,0],[1,1,0],[1,-1,0],[-1,-1,0]],float)*SIDE/2
    x=np.concatenate([np.array(a[id]['position'])+corners@np.array(a[id]['rotation']).T/sm for id in common])
    y=np.concatenate([np.array(b[id]['position'])+corners@np.array(b[id]['rotation']).T/tm for id in common])
    try:
        from .fusion_geometry import similarity
    except ImportError:
        from fusion_geometry import similarity
    scale,rotation,translation=similarity(x,y)
    error=np.linalg.norm(scale*x@rotation.T+translation-y,axis=1)*tm
    angle=max(np.degrees(np.arccos(np.clip((np.trace((rotation@np.array(a[id]['rotation'])).T@np.array(b[id]['rotation']))-1)/2,-1,1))) for id in common)
    if abs(scale/(sm/tm)-1)>.1 or np.quantile(error,.95)>.1 or angle>12:return None,'Shared marker poses disagree geometrically'
    return {'scale':float(scale),'rotation':rotation,'translation':translation,'matches':len(common),'inliers':len(common),
            'heldout_median_error':float(np.median(error)/tm),'marker_constrained':True,'registration_source':'markers',
            'marker_ids':common,'marker_p95_error_m':float(np.quantile(error,.95))},None
