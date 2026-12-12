"""Measured-size camera-relative ArUco poses. No room-frame or flight authority."""
import cv2
import numpy as np


class MarkerDetector:
    def __init__(self,calibration):
        import yaml
        c=yaml.safe_load(calibration.read_text())['Camera']
        self.base_k=np.array([[c['fx'],0,c['cx']],[0,c['fy'],c['cy']],[0,0,1.]],float)
        self.size=(c['cols'],c['rows'])
        self.distortion=np.array([c.get(x,0) for x in ['k1','k2','p1','p2','k3']],float)
        dictionary=cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        parameters=cv2.aruco.DetectorParameters();parameters.cornerRefinementMethod=cv2.aruco.CORNER_REFINE_SUBPIX
        self.detector=cv2.aruco.ArucoDetector(dictionary,parameters)
    def detect(self,image):
        height,width=image.shape[:2];k=self.base_k.copy();k[0]*=width/self.size[0];k[1]*=height/self.size[1]
        corners,ids,_=self.detector.detectMarkers(image);results=[]
        if ids is None:return results
        half=.075;points=np.array([[-half,half,0],[half,half,0],[half,-half,0],[-half,-half,0]],float)
        for corner,tag in zip(corners,ids.flatten()):
            if int(tag) not in range(6):continue
            uv=corner[0].astype(float);ok,rotations,translations,_=cv2.solvePnPGeneric(points,uv,k,self.distortion,flags=cv2.SOLVEPNP_IPPE_SQUARE)
            candidates=[]
            if not ok:continue
            for r,t in zip(rotations,translations):
                if not np.isfinite(t).all() or not np.isfinite(r).all() or t[2,0]<=0:continue
                projected=cv2.projectPoints(points,r,t,k,self.distortion)[0].reshape(-1,2)
                error=float(np.sqrt(np.mean(np.sum((projected-uv)**2,axis=1))))
                matrix=np.eye(4);matrix[:3,:3]=cv2.Rodrigues(r)[0];matrix[:3,3]=t[:,0]
                candidates.append((error,matrix))
            if not candidates:continue
            error,matrix=min(candidates,key=lambda p:p[0]);edge=float(np.mean(np.linalg.norm(uv-np.roll(uv,1,axis=0),axis=1)))
            camera_height=1.3612277777777777-float(matrix[:3,1]@matrix[:3,3]) if int(tag) in range(1,6) else None
            results.append({'id':int(tag),'corners':uv.tolist(),'marker_to_camera':matrix.tolist(),
                'wall_camera_height_estimate_m':camera_height,
                'height_basis':'Assumes upright vertical wall print, untrimmed sheet bottom at 4 ft; camera height, not sensor or drone-centre height' if camera_height is not None else 'ID 0 mounting height is unknown',
                'height_validated':False,
                'range_m':float(np.linalg.norm(matrix[:3,3])),
                'wall_normal_distance_m':float(abs(matrix[:3,2]@matrix[:3,3])),
                'edge_px':edge,'reprojection_rms_px':error,
                'pose_usable_for_testing':edge>=24 and error<=2.,'flight_authorized':False})
        return results


class MarkerStability:
    def __init__(self):self.previous={};self.counts={}
    def update(self,markers,stamp):
        visible={m['id'] for m in markers}
        for key in set(self.previous)-visible:self.previous.pop(key,None);self.counts.pop(key,None)
        for marker in markers:
            key=marker['id'];point=np.array(marker['marker_to_camera'])[:3,3]
            previous=self.previous.get(key)
            same=(previous is not None and 0<stamp-previous[0]<=.4 and np.linalg.norm(point-previous[1])<=.03)
            self.counts[key]=(self.counts.get(key,0)+1 if same else 1) if marker['pose_usable_for_testing'] else 0
            marker['stable_frames']=self.counts[key];marker['stable_for_testing']=self.counts[key]>=5
            self.previous[key]=(stamp,point)
        return markers
