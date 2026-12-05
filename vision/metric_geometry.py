"""Camera-space geometry for estimated model depth, not measured clearance."""
import numpy as np

def camera_parameters(path,width=320,height=240):
    values={}
    for line in path.read_text().splitlines():
        if ':' not in line:continue
        key,value=line.strip().split(':',1)
        try:values[key]=float(value)
        except ValueError:pass
    sx=width/values['cols'];sy=height/values['rows']
    k=np.array([[values['fx']*sx,0,values['cx']*sx],[0,values['fy']*sy,values['cy']*sy],[0,0,1.]])
    return k,np.array([values.get(s,0) for s in ['k1','k2','p1','p2','k3']])

def range_grid(depth,k,distortion,stamp_ns,columns=32,rows=24):
    import cv2
    h,w=depth.shape;depths=[];ranges=[]
    for row in range(rows):
        for col in range(columns):
            x1=col*w//columns;x2=(col+1)*w//columns;y1=row*h//rows;y2=(row+1)*h//rows
            patch=depth[y1:y2,x1:x2];good=np.isfinite(patch)&(patch>.05)&(patch<20)
            if good.size and good.mean()>.95:
                z=float(np.median(patch[good]));uv=np.array([[[float((x1+x2)/2),float((y1+y2)/2)]]])
                xy=cv2.undistortPoints(uv,k,distortion)[0,0];distance=z*float(np.sqrt(1+np.dot(xy,xy)))
                depths.append(round(z,3));ranges.append(round(distance,3))
            else:depths.append(None);ranges.append(None)
    return {'stamp_ns':int(stamp_ns),'columns':columns,'rows':rows,'image_width':w,'image_height':h,
            'depth_m':depths,'camera_distance_m':ranges,'range_validated':False,
            'note':'Model optical-axis depth and estimated ray distance; camera calibration unverified.'}

def object_distances(depth,objects,k,distortion):
    import cv2
    h,w=depth.shape;result=[]
    for obj in objects:
        polygon=np.asarray(obj.get('polygon',[]),np.float32)
        if polygon.ndim!=2 or polygon.shape[0]<3 or polygon.shape[1]!=2:continue
        mask=np.zeros((h,w),np.uint8);cv2.fillPoly(mask,[np.rint(polygon).astype(int)],1)
        yy,xx=np.where((mask>0)&np.isfinite(depth)&(depth>.05)&(depth<12))
        if len(xx)<20:continue
        xy=cv2.undistortPoints(np.c_[xx,yy].astype(float)[:,None,:],k,distortion).reshape(-1,2)
        z=depth[yy,xx];points=np.c_[xy*z[:,None],z]
        result.append({'label':obj['label'],'confidence':obj['confidence'],'camera_xyz_estimated_m':np.median(points,axis=0).tolist(),
                       'near_depth_estimated_m':float(np.quantile(z,.1)),
                       'near_distance_estimated_m':float(np.quantile(np.linalg.norm(points,axis=1),.1)),
                       'dynamic':obj['label']=='person','persistent_model_allowed':obj['label']!='person',
                       'range_validated':False})
    return result
