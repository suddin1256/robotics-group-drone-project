"""Observed vertical wall patches and bounded intersections, not completed occupancy."""
import numpy as np

def fit_walls(points,floor,voxel):
    if floor.get('state')!='estimated':return {'state':'unavailable','reason':'A fitted floor is needed to establish vertical','walls':[],'corners':[]}
    p=np.asarray(points,float).reshape(-1,3);p=p[np.isfinite(p).all(axis=1)]
    if len(p)<40:return {'state':'unavailable','reason':'Not enough observed wall samples','walls':[],'corners':[]}
    p=p[::max(1,int(np.ceil(len(p)/10000)))];basis=np.asarray(floor['basis']);origin=np.asarray(floor['origin']);local=(p-origin)@basis.T
    tol=max(voxel*2,.005*np.linalg.norm(np.ptp(local,axis=0)),1e-6)
    remaining=np.arange(len(p));walls=[];rng=np.random.default_rng(17)
    def world(q):return (np.asarray(q)@basis+origin).tolist()
    for _ in range(12):
        if len(remaining)<40:break
        xy=local[remaining,:2];best=None
        for _ in range(180):
            a,b=xy[rng.choice(len(xy),2,replace=False)];u=b-a
            if np.linalg.norm(u)<tol*4:continue
            u/=np.linalg.norm(u);n=np.array([-u[1],u[0]]);good=np.abs((xy-a)@n)<tol
            if best is None or good.sum()>best.sum():best=good
        if best is None or best.sum()<40:break
        ids=remaining[best];remaining=remaining[~best];q=local[ids];center=np.median(q[:,:2],axis=0)
        _,_,vt=np.linalg.svd(q[:,:2]-center,full_matrices=False);u=vt[0];n=np.array([-u[1],u[0]])
        distance=np.abs((q[:,:2]-center)@n);q=q[distance<tol];along=(q[:,:2]-center)@u
        order=np.argsort(along);groups=np.split(order,np.where(np.diff(along[order])>tol*6)[0]+1)
        for group in groups:
            if len(group)<30:continue
            patch=q[group];a,b=np.quantile(along[group],[.02,.98]);low,high=np.quantile(patch[:,2],[.02,.98])
            if b-a<tol*5 or high-low<tol*4:continue
            start=center+u*a;end=center+u*b
            corners=world([[*start,low],[*end,low],[*end,high],[*start,high]])
            walls.append({'id':len(walls),'corners':corners,'support':len(group),'error':float(np.median(np.abs((patch[:,:2]-center)@n))),'start':start.tolist(),'end':end.tolist(),'low':float(low),'high':float(high),'inferred':True})
    corners=[]
    for i,a in enumerate(walls):
        for b in walls[:i]:
            start=np.array(a['start']);end=np.array(b['start']);u=np.array(a['end'])-start;v=np.array(b['end'])-end
            if abs(np.cross(u,v))/(np.linalg.norm(u)*np.linalg.norm(v))<.35:continue
            t,s=np.linalg.solve(np.column_stack([u,-v]),end-start)
            # Intersections must lie near observed extents, not across the room.
            pad_a=min(.15,tol*3/np.linalg.norm(u));pad_b=min(.15,tol*3/np.linalg.norm(v))
            if not -pad_a<=t<=1+pad_a or not -pad_b<=s<=1+pad_b:continue
            low=max(a['low'],b['low']);high=min(a['high'],b['high'])
            if high-low<tol*3:continue
            xy=start+t*u
            corners.append({'walls':[a['id'],b['id']],'line':world([[*xy,low],[*xy,high]]),'inferred':True})
    return {'state':'estimated' if walls else 'unavailable','walls':walls,'corners':corners,'note':'Wall outlines and corner candidates fitted within observed extents; openings and clearance are not verified'}
