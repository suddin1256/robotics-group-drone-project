"""Small live evidence summaries. Model metres are estimates, not calibration."""
def objects_evidence(objects,width,height,stamp_ns):
    person=False
    for obj in objects:
        if obj.get('label')!='person' or obj.get('confidence',0)<.35:continue
        points=obj.get('polygon',[])
        if not points:continue
        xs=[p[0] for p in points];ys=[p[1] for p in points]
        if max(xs)>=width*.3 and min(xs)<=width*.7 and max(ys)>=height*.15 and min(ys)<=height*.85:person=True
    return {'image_stamp_ns':stamp_ns,'person_in_corridor':person,'objects':len(objects)}

def depth_evidence(metric_depth,stamp_ns):
    result={'image_stamp_ns':stamp_ns,'range_validated':False,'front_distance_m':None,'coverage':0.,
            'note':'Model depth is unvalidated. Relative depth is not metres. No floor/landing exclusions.'}
    if metric_depth is None:return result
    import numpy as np
    h,w=metric_depth.shape
    roi=np.asarray(metric_depth[int(h*.15):int(h*.85),int(w*.3):int(w*.7)],dtype=float)
    valid=np.isfinite(roi)&(roi>.05)&(roi<20)
    result['coverage']=float(valid.mean()) if valid.size else 0.
    if valid.any():result['front_distance_m']=float(np.quantile(roi[valid],.02))
    return result
