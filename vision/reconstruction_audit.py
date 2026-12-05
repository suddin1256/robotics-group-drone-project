"""Local image/pose measurements. Reads saved data only; no network or model calls."""
import json
from pathlib import Path
import cv2,numpy as np

def sharpness(image):
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray,cv2.CV_64F).var())

def audit_capture(capture,limit=80):
    from dense_reconstruction import camera_parameters
    capture=Path(capture);data=json.loads((capture/'map.json').read_text());source=json.loads((capture/'source.json').read_text());live=Path(source['live'])
    k,d,_,_=camera_parameters(live.parent/'assets/tello_320_dense.yaml')
    coordinates=dict(zip(data.get('landmark_ids',[]),data['points']));rows=[]
    packets=sorted((live/'depth-frames').glob('*.npz'));packets=packets[::max(1,int(np.ceil(len(packets)/limit)))]
    for packet in packets:
        try:
            obs=json.loads((live/'observations'/(packet.stem+'.json')).read_text())
            if obs.get('map_origin')!=data.get('map_origin'):continue
            with np.load(packet,allow_pickle=False) as p:image=p['rgb'].copy()
            features=[f for f in obs['features'] if f[0] in coordinates]
            if len(features)<20:continue
            points=np.array([coordinates[f[0]] for f in features],float);uv=np.array([f[1:3] for f in features],float)
            held=np.arange(len(points))%5==0;ok,r,t,ids=cv2.solvePnPRansac(points[~held],uv[~held],k,d,iterationsCount=150,reprojectionError=2.5,flags=cv2.SOLVEPNP_EPNP)
            if not ok or ids is None:continue
            projected=cv2.projectPoints(points[held],r,t,k,d)[0].reshape(-1,2);error=np.linalg.norm(projected-uv[held],axis=1)
            rows.append({'stamp':obs['source_stamp'],'sharpness':sharpness(image),'heldout_median_px':float(np.median(error)),'heldout_p90_px':float(np.quantile(error,.9)),'features':len(features)})
        except (OSError,KeyError,ValueError,cv2.error):continue
    return {'capture':capture.name,'sampled_keyframes':len(rows),'median_sharpness':float(np.median([r['sharpness'] for r in rows])) if rows else None,'median_heldout_px':float(np.median([r['heldout_median_px'] for r in rows])) if rows else None,'frames':rows,'calibration_verified':False}
