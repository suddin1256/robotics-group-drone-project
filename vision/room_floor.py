"""Fit an observed floor; never infer a floor from takeoff origins alone."""
import numpy as np

def camera_orientation(up_vectors):
    """Display basis from mostly-level camera poses, not an inferred floor."""
    values=np.asarray(up_vectors,float).reshape(-1,3)
    values=values[np.isfinite(values).all(axis=1)]
    if len(values)<8:return {'state':'unavailable','reason':'Insufficient camera up observations'}
    up=np.median(values,axis=0)
    if np.linalg.norm(up)<.5:return {'state':'unavailable','reason':'Camera up directions disagree'}
    up/=np.linalg.norm(up);consistent=values@up>np.cos(np.radians(30))
    if np.mean(consistent)<.7:return {'state':'unavailable','reason':'Camera attitude spread too large'}
    x=np.cross([0,1,0],up)
    if np.linalg.norm(x)<.1:x=np.cross([1,0,0],up)
    x/=np.linalg.norm(x)
    return {'state':'estimated','basis':[x.tolist(),np.cross(up,x).tolist(),up.tolist()],
            'source':'accepted_camera_up','support':int(consistent.sum()),
            'note':'Display orientation from mostly-level camera poses; no floor or gravity measurement'}

def floor_plane(points,cameras,up_hint=None):
    p=np.asarray(points,float).reshape(-1,3)
    p=p[np.isfinite(p).all(axis=1)]
    if len(p)<30:return {'state':'unavailable','reason':'Not enough observed floor depth samples'}
    p=p[::max(1,int(np.ceil(len(p)/12000)))];spread=np.linalg.norm(np.ptp(p,axis=0))
    gate=max(spread*.015,1e-6);rng=np.random.default_rng(9);best=None
    for _ in range(180):
        a,b,c=p[rng.choice(len(p),3,replace=False)];n=np.cross(b-a,c-a)
        if np.linalg.norm(n)<1e-10:continue
        n/=np.linalg.norm(n);good=np.abs((p-a)@n)<gate
        if best is None or good.sum()>best.sum():best=good
    if best is None or best.sum()<max(25,len(p)*.55):return {'state':'unavailable','reason':'Floor samples do not agree on a flat surface'}
    q=p[best];origin=np.median(q,axis=0);_,singular,vt=np.linalg.svd(q-origin,full_matrices=False)
    if singular[1]<spread*.05:return {'state':'unavailable','reason':'Floor observations cover too narrow a strip'}
    n=vt[-1];cams=np.asarray(cameras,float).reshape(-1,3)
    if len(cams):
        side=float(np.median((cams-origin)@n))
        if abs(side)<gate*2:return {'state':'unavailable','reason':'Cannot establish which side of the floor contains the camera'}
        if side<0:n=-n
    elif up_hint is not None:
        if n@up_hint<0:n=-n
    else:return {'state':'unavailable','reason':'No evidence for floor up direction'}
    if up_hint is not None and n@up_hint<.7:return {'state':'unavailable','reason':'Telemetry and observed floor orientation disagree'}
    x=np.cross([0,1,0],n)
    if np.linalg.norm(x)<.1:x=np.cross([1,0,0],n)
    x/=np.linalg.norm(x);y=np.cross(n,x);basis=np.array([x,y,n])
    uv=(q-origin)@basis[:2].T;lo,hi=np.quantile(uv,[.02,.98],axis=0)
    corners=[(origin+x*u+y*v).tolist() for u,v in [(lo[0],lo[1]),(hi[0],lo[1]),(hi[0],hi[1]),(lo[0],hi[1])]]
    return {'state':'estimated','normal':n.tolist(),'origin':origin.tolist(),'basis':basis.tolist(),'corners':corners,'support':int(best.sum()),'error':float(np.median(np.abs((q-origin)@n))),'telemetry_checked':up_hint is not None,'note':'Flat floor estimate within observed bounds; not measured clearance'}
