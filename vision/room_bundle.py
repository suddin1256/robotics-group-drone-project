"""Bounded two-flight overlap bundle adjustment with held-out pixel validation.

This refines shared landmarks and selected camera poses, not unseen geometry or
the entire room trajectory. Original capture files are never modified.
"""
import json
import cv2,numpy as np
from pathlib import Path

def refine_overlap(aligned,items):
    report={'state':'unavailable','reason':'Needs two aligned flights'}
    if len(aligned)<2:return aligned,report
    if any(not data.get('landmark_ids') or not (capture/'source.json').exists() for capture,data,_ in aligned[:2]):return aligned,dict(report,reason='Missing landmark IDs or camera sources')
    try:
        from scipy.optimize import least_squares
        from scipy.sparse import lil_matrix
        from dense_reconstruction import camera_parameters
    except ImportError:return aligned,dict(report,reason='SciPy unavailable')
    a,b=aligned[:2];first=items[a[0].name];second=items[b[0].name]
    def world(p,t):return t['scale']*p@t['rotation'].T+t['translation']
    matcher=cv2.BFMatcher(cv2.NORM_HAMMING)
    pairs=[]
    target=world(first[2],a[2]);source=world(second[2],b[2]);gate=max(np.median(np.linalg.norm(target-np.median(target,axis=0),axis=1))*.04,1e-6)
    used=set()
    for matches in matcher.knnMatch(second[3],first[3],k=2):
        if len(matches)!=2:continue
        m,n=matches
        if m.distance<.7*n.distance and m.distance<60 and m.trainIdx not in used and np.linalg.norm(source[m.queryIdx]-target[m.trainIdx])<gate:
            pairs.append((m.trainIdx,m.queryIdx));used.add(m.trainIdx)
    if len(pairs)<20:return aligned,dict(report,reason='Too few checked shared landmarks')
    pairs=pairs[:160];xyz=np.array([(target[i]+source[j])/2 for i,j in pairs]);spread=max(np.linalg.norm(np.ptp(xyz,axis=0)),1e-5)
    views=[];ids_by_map=[];indices_by_map=[]
    for side,(capture,data,transform) in enumerate([a,b]):
        descriptors=data.get('landmark_descriptors',[]);indices=[i for i,d in enumerate(descriptors[:len(data['points'])]) if isinstance(d,list) and len(d)==32];indices=indices[::max(1,int(np.ceil(len(indices)/12000)))]
        selected=[indices[pair[side]] for pair in pairs];landmark_ids=data['landmark_ids'];ids={landmark_ids[index]:i for i,index in enumerate(selected)};ids_by_map.append(ids);indices_by_map.append(selected)
        try:
            live=Path(json.loads((capture/'source.json').read_text())['live']);k,d,_,_=camera_parameters(live.parent/'assets/tello_320_dense.yaml')
        except (OSError,ValueError,KeyError):return aligned,dict(report,reason='Missing camera observations')
        packets=sorted((live/'depth-frames').glob('*.npz'));packets=packets[::max(1,int(np.ceil(len(packets)/32)))]
        coordinates=dict(zip(landmark_ids,world(np.asarray(data['points']),transform)))
        for packet in packets:
            try:obs=json.loads((live/'observations'/(packet.stem+'.json')).read_text())
            except (OSError,ValueError):continue
            features=[f for f in obs['features'] if f[0] in coordinates];shared=[f for f in features if f[0] in ids]
            if len(shared)<10 or len(features)<20:continue
            p=np.array([coordinates[f[0]] for f in features]);uv=np.array([f[1:3] for f in features])
            ok,r,t,inliers=cv2.solvePnPRansac(p,uv,k,d,iterationsCount=100,reprojectionError=2.5,flags=cv2.SOLVEPNP_EPNP)
            if not ok:continue
            views.append({'map':side,'r':r.ravel(),'t':t.ravel(),'k':k,'d':d,'ids':np.array([ids[f[0]] for f in shared]),'uv':np.array([f[1:3] for f in shared])})
    if len(views)<4 or len({v['map'] for v in views})<2:return aligned,dict(report,reason='Shared landmarks lack enough cross-flight camera views')
    cameras=np.array([np.r_[v['r'],v['t']] for v in views]);initial=np.r_[cameras[1:].ravel(),xyz.ravel()];camera_size=(len(views)-1)*6
    held=[np.arange(len(v['ids']))%5==0 for v in views]
    def unpack(x):return np.vstack([cameras[0],x[:camera_size].reshape(-1,6)]),x[camera_size:].reshape(-1,3)
    def pixel_errors(x,validation=False):
        poses,points=unpack(x);out=[]
        for i,v in enumerate(views):
            mask=held[i] if validation else ~held[i];ids=v['ids'][mask]
            image=cv2.projectPoints(points[ids],poses[i,:3],poses[i,3:],v['k'],v['d'])[0].reshape(-1,2)
            out.append((image-v['uv'][mask]).ravel())
        return np.concatenate(out)
    def residual(x):
        poses,points=unpack(x)
        return np.r_[pixel_errors(x),(points-xyz).ravel()/(spread*.015),(poses[1:]-cameras[1:]).ravel()/.1]
    # Sparse finite differences: each image residual depends on one camera and landmark.
    total=len(residual(initial));pattern=lil_matrix((total,len(initial)),dtype=int);row=0
    for i,v in enumerate(views):
        for landmark in v['ids'][~held[i]]:
            if i:pattern[row:row+2,(i-1)*6:i*6]=1
            pattern[row:row+2,camera_size+landmark*3:camera_size+(landmark+1)*3]=1;row+=2
    for j in range(len(xyz)*3):pattern[row+j,camera_size+j]=1
    row+=len(xyz)*3
    for j in range(camera_size):pattern[row+j,j]=1
    result=least_squares(residual,initial,jac_sparsity=pattern.tocsr(),loss='soft_l1',f_scale=2,max_nfev=25)
    if not np.isfinite(result.x).all():return aligned,dict(report,state='rejected',reason='Non-finite optimization')
    before=np.linalg.norm(pixel_errors(initial,True).reshape(-1,2),axis=1);after=np.linalg.norm(pixel_errors(result.x,True).reshape(-1,2),axis=1)
    report={'state':'rejected','views':len(views),'shared_landmarks':len(xyz),'heldout_before_px':float(np.median(before)),'heldout_after_px':float(np.median(after)),'scope':'bounded overlap; not whole-room bundle adjustment'}
    if np.median(after)>=np.median(before)*.98 or np.quantile(after,.9)>np.quantile(before,.9)*1.05:return aligned,report
    poses,points=unpack(result.x);output=list(aligned)
    if np.max(np.linalg.norm(points-xyz,axis=1))>spread*.1:return aligned,dict(report,state='rejected',reason='Landmark displacement exceeded bounded refinement')
    for side,(capture,data,transform) in enumerate([a,b]):
        copy=dict(data);coordinates=np.array(data['points'],float);local=(points-np.asarray(transform['translation']))@transform['rotation']/transform['scale'];coordinates[indices_by_map[side]]=local;copy['points']=coordinates.tolist();output[side]=(capture,copy,transform)
    report['state']='accepted';return output,report
