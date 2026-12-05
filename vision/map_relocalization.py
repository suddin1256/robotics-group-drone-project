"""Local image-to-existing-map relocalization, with held-out pixel checks."""
import cv2,numpy as np

def static_feature_mask(detection,shape):
    mask=np.full(shape[:2],255,np.uint8)
    for obj in detection.get('objects',[]):
        if obj.get('label')!='person':continue
        polygon=np.asarray(obj.get('polygon',[]),np.float32)
        if polygon.ndim==2 and polygon.shape[0]>=3 and polygon.shape[1]==2:cv2.fillPoly(mask,[np.rint(polygon).astype(np.int32)],0)
    return cv2.erode(mask,np.ones((7,7),np.uint8))

def locate_image(image,points,descriptors,k,d,mask=None):
    orb=cv2.ORB_create(nfeatures=4000,fastThreshold=15)
    keypoints,query=orb.detectAndCompute(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),mask)
    if query is None or len(descriptors)<20:return None,{'reason':'not enough image/map features'}
    matcher=cv2.BFMatcher(cv2.NORM_HAMMING);pairs=[];used=set()
    for group in matcher.knnMatch(query,descriptors,k=2):
        if len(group)!=2:continue
        m,n=group
        if m.distance<.7*n.distance and m.distance<60 and m.trainIdx not in used:
            pairs.append((m.queryIdx,m.trainIdx));used.add(m.trainIdx)
    if len(pairs)<35:return None,{'reason':'too few image/map matches','matches':len(pairs)}
    uv=np.array([keypoints[i].pt for i,j in pairs],float)
    return locate_correspondences(uv,pairs,points,k,d,image.shape)

def locate_correspondences(uv,pairs,points,k,d,shape):
    if len(pairs)<35:return None,{'reason':'too few original-image correspondences','matches':len(pairs)}
    xyz=np.array([points[j] for i,j in pairs],float)
    held=np.arange(len(pairs))%5==0;train=~held
    ok,r,t,ids=cv2.solvePnPRansac(xyz[train],uv[train],k,d,iterationsCount=500,reprojectionError=2.5,flags=cv2.SOLVEPNP_EPNP)
    if not ok or ids is None or len(ids)<15 or len(ids)<.4*train.sum():return None,{'reason':'image/map pose rejected','matches':len(pairs)}
    r,t=cv2.solvePnPRefineLM(xyz[train][ids.ravel()],uv[train][ids.ravel()],k,d,r,t)
    projected=cv2.projectPoints(xyz[held],r,t,k,d)[0].reshape(-1,2);error=np.linalg.norm(projected-uv[held],axis=1);valid=error<3
    report={'matches':len(pairs),'train_inliers':len(ids),'held_inliers':int(valid.sum()),'held_total':int(held.sum()),'held_error_px':float(np.median(error[valid])) if valid.any() else None}
    if valid.sum()<6 or valid.mean()<.4:return None,dict(report,reason='independent image/map pose rejected')
    area=cv2.contourArea(cv2.convexHull(uv[train][ids.ravel()].astype(np.float32)))
    if area<shape[0]*shape[1]*.02:return None,dict(report,reason='image matches too concentrated')
    rotation=cv2.Rodrigues(r)[0];pose=np.eye(4);pose[:3,:3]=rotation.T;pose[:3,3]=-rotation.T@t.ravel()
    if ((xyz@rotation.T+t.ravel())[:,2]>0).mean()<.9:return None,dict(report,reason='map points behind camera')
    return {'pose':pose,'pairs':pairs,'uv':uv,'inlier_mask':np.linalg.norm(cv2.projectPoints(xyz,r,t,k,d)[0].reshape(-1,2)-uv,axis=1)<3},dict(report,reason='accepted')

def verify_restored(original,restored,fit,points,k,d):
    """Move restored features back onto original pixels; do not trust AI detail."""
    if original.shape!=restored.shape:return None,{'reason':'restoration changed image dimensions'}
    gray=cv2.cvtColor(original,cv2.COLOR_BGR2GRAY);enhanced=cv2.cvtColor(restored,cv2.COLOR_BGR2GRAY)
    uv=fit['uv'].astype(np.float32).reshape(-1,1,2)
    forward,status,error=cv2.calcOpticalFlowPyrLK(enhanced,gray,uv,None,winSize=(21,21),maxLevel=2)
    if forward is None:return None,{'reason':'restored features not supported in original'}
    backward,back_status,_=cv2.calcOpticalFlowPyrLK(gray,enhanced,forward,None,winSize=(21,21),maxLevel=2)
    if backward is None:return None,{'reason':'original-image round trip failed'}
    valid=(status.ravel()>0)&(back_status.ravel()>0)&(error.ravel()<25)&(np.linalg.norm(forward[:,0]-uv[:,0],axis=1)<2)&(np.linalg.norm(backward[:,0]-uv[:,0],axis=1)<1)
    pairs=[pair for pair,good in zip(fit['pairs'],valid) if good]
    result,report=locate_correspondences(forward[valid,0].astype(float),pairs,points,k,d,original.shape)
    report['original_pixel_checked']=True
    return result,report
