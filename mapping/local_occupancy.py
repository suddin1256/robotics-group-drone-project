"""Rolling camera-frame occupancy evidence, never a flight-clearance certificate.

Coordinates: X right, Y forward, Z camera-up. Camera-up is not verified gravity.
Each image replaces the local grid; people are temporary obstacles, not fused
into the persistent room model. Unknown cells are implicit and never free.
"""
import math
import numpy as np

def build_local_grid(depth,k,stamp_ns,resolution=.15,max_range=4.,stride=10,distortion=None):
    depth=np.asarray(depth);k=np.asarray(k,float)
    if depth.ndim!=2 or k.shape!=(3,3) or not np.isfinite(k).all() or k[0,0]<=0 or k[1,1]<=0:raise ValueError('Invalid camera/depth geometry')
    if not .05<=resolution<=.5 or not .5<=max_range<=8 or stride<1:raise ValueError('Invalid map bounds')
    h,w=depth.shape;yy,xx=np.mgrid[stride//2:h:stride,stride//2:w:stride]
    z=depth[yy,xx].ravel();uv=np.c_[xx.ravel(),yy.ravel()].astype(float)
    good=np.isfinite(z)&(z>.15)&(z<=max_range)
    uv=uv[good];z=z[good]
    if distortion is not None and np.any(distortion):
        import cv2
        norm=cv2.undistortPoints(uv[:,None,:],k,np.asarray(distortion,float)).reshape(-1,2) if len(uv) else uv
    else:norm=(uv-k[:2,2])/np.array([k[0,0],k[1,1]])
    points=np.c_[norm[:,0]*z,z,-norm[:,1]*z]
    points=points[np.isfinite(points).all(1)&(np.linalg.norm(points,axis=1)<=max_range)]
    hits={tuple(np.floor(p/resolution).astype(int)) for p in points}
    free=set()
    for point in points:
        distance=float(np.linalg.norm(point));end=max(0.,distance-.3)
        # Leave an unknown uncertainty band in front of every estimated surface.
        samples=np.arange(0.,end,resolution*.45)
        for cell in np.floor(samples[:,None]*point[None,:]/max(distance,1e-6)/resolution).astype(int):free.add(tuple(cell))
    free.difference_update(hits)
    rows=[{'cell':[int(v) for v in p],'state':'occupied_candidate'} for p in sorted(hits)]
    rows += [{'cell':[int(v) for v in p],'state':'free_candidate'} for p in sorted(free)]
    return {'stamp_ns':int(stamp_ns),'resolution':resolution,'units':'model-estimated metres',
            'frame':'camera_local_x_right_y_forward_z_camera_up','camera_up_verified':False,
            'range_validated':False,'navigation_allowed':False,'rolling':True,'cells':rows,
            'surface_samples':len(points),'occupied_cells':len(hits),'free_candidate_cells':len(free),
            'unknown':'implicit; blocked for navigation','note':'Single-frame estimates; no persistent world alignment or clearance guarantee.'}

def exploration_preview(grid,body_clearance=.75):
    """Cost/information scoring, not a command or traversable-room assertion."""
    cells=grid.get('cells',[]);res=grid.get('resolution',.15)
    occupied={tuple(c['cell']) for c in cells if c['state']=='occupied_candidate'}
    free={tuple(c['cell']) for c in cells if c['state']=='free_candidate'}
    known=free|occupied
    if not free:return {'preview_only':True,'motion_authorized':False,'goals':[],'reason':'No observed free-space candidates','costs':[]}
    # Bounded local volume: EDT includes unknown space as blocked, not just hits.
    from scipy.ndimage import distance_transform_edt
    all_points=np.asarray(list(free|occupied),int);lo=all_points.min(0)-2;hi=all_points.max(0)+2
    shape=hi-lo+1
    if np.prod(shape)>2_000_000:raise ValueError('Local cost volume too large')
    observed=np.zeros(tuple(shape),bool);occ=np.zeros(tuple(shape),bool)
    for p in free:observed[tuple(np.asarray(p)-lo)]=True
    for p in occupied:occ[tuple(np.asarray(p)-lo)]=True
    clearance=distance_transform_edt(observed)*res
    wall=distance_transform_edt(~occ)*res if occupied else np.full(tuple(shape),np.inf)
    costs=[];candidates=[]
    for p in free:
        index=tuple(np.asarray(p)-lo);d=float(clearance[index]);wall_d=float(wall[index])
        overhead=[(q[2]-p[2])*res for q in ((p[0],p[1],z) for z in range(p[2]+1,p[2]+15)) if q in occupied]
        cost=1.+2./max(wall_d,.1)+1./max(d,.1)+(2./max(min(overhead),.1) if overhead else 0.)
        blocked=d<body_clearance
        costs.append({'cell':list(p),'cost':round(cost,3),'blocked':blocked,'clearance_estimated_m':round(d,3)})
        # Viewpoint stands back from unknown space. It does not target an unknown
        # cell as a flight destination. Full room frontiers require world poses.
        if not blocked and p[1]*res>.5:
            unknown=sum(tuple(p[i]+o[i] for i in range(3)) not in known for o in [(8,0,0),(-8,0,0),(0,8,0),(0,0,8),(0,0,-8)])
            if unknown:candidates.append({'cell':list(p),'score':round(unknown/cost,4),'cost':round(cost,3)})
    candidates.sort(key=lambda c:c['score'],reverse=True)
    goals=[]
    for candidate in candidates:
        if all(np.linalg.norm(np.asarray(candidate['cell'])-np.asarray(g['cell']))*res>.5 for g in goals):goals.append(candidate)
        if len(goals)==5:break
    return {'preview_only':True,'motion_authorized':False,'goals':goals,'costs':costs,
            'reason':'Viewpoint candidates only; metric/world alignment and stopping clearance remain unvalidated' if goals else 'Insufficient observed clearance for a scan viewpoint',
            'cost_policy':'Unknown blocked; higher cost near surfaces/unknown boundaries and under low overhead surfaces',
            'body_clearance_estimated_m':body_clearance}
