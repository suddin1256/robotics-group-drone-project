"""Offline ArUco home-marker extraction and measured-distance audit. No flight I/O."""
import argparse
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def extract(bag,output,fps,preview=False):
    import cv2
    import rosbag2_py
    from cv_bridge import CvBridge
    from sensor_msgs.msg import Image,CompressedImage
    from rclpy.serialization import deserialize_message
    reader=rosbag2_py.SequentialReader()
    storage='sqlite3' if list(bag.glob('*.db3')) else 'mcap'
    reader.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id=storage),rosbag2_py.ConverterOptions('cdr','cdr'))
    reader.set_filter(rosbag2_py.StorageFilter(topics=['/tello/preview/compressed' if preview else '/tello/image_raw']))
    bridge=CvBridge();first=None;previous=-1e30;rows=[];total=0
    folder=output/'frames';folder.mkdir(parents=True,exist_ok=True)
    while reader.has_next():
        topic,payload,stamp=reader.read_next();total+=1
        message=deserialize_message(payload,CompressedImage if preview else Image)
        source=message.header.stamp.sec+message.header.stamp.nanosec/1e9
        if first is None:first=source
        if source-previous<1/fps:continue
        previous=source
        if preview:
            import numpy as np
            image=cv2.imdecode(np.frombuffer(message.data,np.uint8),cv2.IMREAD_COLOR)
        else:image=bridge.imgmsg_to_cv2(message,desired_encoding='bgr8')
        if image is None:continue
        name=f'{len(rows):06d}.jpg'
        if preview:(folder/name).write_bytes(bytes(message.data))
        else:cv2.imwrite(str(folder/name),image,[cv2.IMWRITE_JPEG_QUALITY,97])
        rows.append({'file':name,'source_stamp':source,'seconds':source-first,'width':image.shape[1],'height':image.shape[0]})
    (output/'frames.json').write_text(json.dumps({'bag':str(bag),'preview_stream':preview,'all_camera_frames':total,'sample_fps':fps,'frames':rows},indent=2))
    print(f'Extracted {len(rows)} / {total} frames',flush=True)


def camera(path,width,height):
    import numpy as np
    import yaml
    c=yaml.safe_load(path.read_text())['Camera']
    k=np.array([[c['fx'],0,c['cx']],[0,c['fy'],c['cy']],[0,0,1.]],float)
    k[0]*=width/c['cols'];k[1]*=height/c['rows']
    return k,np.array([c.get(x,0) for x in ['k1','k2','p1','p2','k3']],float)


def detect(image,k,d):
    import cv2
    import numpy as np
    dictionary=cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    parameters=cv2.aruco.DetectorParameters();parameters.cornerRefinementMethod=cv2.aruco.CORNER_REFINE_SUBPIX
    corners,ids,_=cv2.aruco.ArucoDetector(dictionary,parameters).detectMarkers(image)
    if ids is None or 0 not in ids:return {'detected':False}
    quad=corners[ids.flatten().tolist().index(0)][0].astype(float)
    half=.15/2;objects=np.array([[-half,half,0],[half,half,0],[half,-half,0],[-half,-half,0]],float)
    ok,rs,ts,errors=cv2.solvePnPGeneric(objects,quad,k,d,flags=cv2.SOLVEPNP_IPPE_SQUARE)
    candidates=[]
    if ok:
        for r,t in zip(rs,ts):
            if t[2,0]<=0:continue
            uv=cv2.projectPoints(objects,r,t,k,d)[0].reshape(-1,2)
            error=float(np.sqrt(np.mean(np.sum((uv-quad)**2,axis=1))))
            normal=cv2.Rodrigues(r)[0][:,2]
            candidates.append({'camera_to_marker_m':float(np.linalg.norm(t)),
                'wall_normal_distance_m':float(abs(normal@t[:,0])),'optical_axis_distance_m':float(t[2,0]),
                'angle_deg':float(np.rad2deg(np.arccos(np.clip(abs(normal[2]),0,1)))),
                'reprojection_rms_px':error})
    result={'detected':True,'corners':quad.tolist(),'edge_px':float(np.mean(np.linalg.norm(quad-np.roll(quad,1,axis=0),axis=1)))}
    if candidates:result.update(min(candidates,key=lambda x:x['reprojection_rms_px']))
    return result


def analyze(output,calibration):
    import cv2
    import numpy as np
    manifest=json.loads((output/'frames.json').read_text());rows=[]
    for f in manifest['frames']:
        image=cv2.imread(str(output/'frames'/f['file']));h,w=image.shape[:2];k,d=camera(calibration,w,h)
        native=detect(image,k,d)
        small=cv2.resize(image,(320,240));ks,ds=camera(calibration,320,240)
        rows.append({**f,'native':native,'bridge_320':detect(small,ks,ds)})
    report={'marker':{'dictionary':'DICT_4X4_50','id':0,'black_square_m':.15},'calibration':str(calibration),
            'bag':manifest['bag'],'frames':rows,'flight_authorized':False,
            'note':'Camera-relative pose estimates from existing intrinsics. Measured distance labels must be verified before any correction is fitted.'}
    (output/'detections.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('Detected native / bridge:',sum(r['native']['detected'] for r in rows),sum(r['bridge_320']['detected'] for r in rows),'/',len(rows),flush=True)
    # Sparse contact sheets are for verifying setup and gesture timing locally.
    indices=list(range(0,len(rows),max(1,round(len(rows)/48))))
    for page in range(0,len(indices),16):
        chosen=indices[page:page+16];sheet=np.full((4*220,4*320,3),255,np.uint8)
        for slot,index in enumerate(chosen):
            r=rows[index];im=cv2.imread(str(output/'frames'/r['file']))
            if r['native']['detected']:cv2.polylines(im,[np.array(r['native']['corners'],int)],True,(0,255,0),2)
            tile=cv2.resize(im,(320,180));x=(slot%4)*320;y=(slot//4)*220
            sheet[y:y+180,x:x+320]=tile
            text=f"{r['seconds']:.1f}s | "+(f"{r['native'].get('camera_to_marker_m',0)/.3048:.2f} ft est." if r['native']['detected'] else 'not detected')
            cv2.putText(sheet,text,(x+5,y+203),cv2.FONT_HERSHEY_SIMPLEX,.48,(0,0,0),1)
        cv2.imwrite(str(output/f'contact-{page//16+1}.jpg'),sheet)


def summarize(output):
    import numpy as np
    data=json.loads((output/'detections.json').read_text());frames=data['frames']
    if Path(data['bag']).name!='flight_20261212_110323_068815':
        raise ValueError('These hold windows were visually verified only for the December 12 marker test. Annotate new recordings separately.')
    # Verified visually against the two thumbs-up cues and subsequent steady
    # holds. Later distance labels follow the user's stated ordered sequence;
    # image size is not used to choose the numerical distance labels.
    windows=[(1,93,102),(2,154,160),(3,173,189),(4,200,214),(5,222,231),
             (6,242,263),(7,274,282),(8,291,302),(9,310,328)]
    rows=[]
    for feet,start,end in windows:
        sampled=[r for r in frames if start<=r['seconds']<=end]
        good=[r['native'] for r in sampled if 'camera_to_marker_m' in r['native']]
        if not good:continue
        ranges=np.array([r['camera_to_marker_m']/.3048 for r in good])
        wall=np.array([r['wall_normal_distance_m']/.3048 for r in good])
        rows.append({'measured_feet':feet,'start_seconds':start,'end_seconds':end,
            'label_basis':'User sequence; first two confirmed with visible thumbs-up cues',
            'detected_frames':len(good),'sampled_frames':len(sampled),
            'range_feet_p05_median_p95':np.quantile(ranges,[.05,.5,.95]).tolist(),
            'wall_normal_feet_median':float(np.median(wall)),
            'median_marker_edge_px':float(np.median([r['edge_px'] for r in good])),
            'raw_range_error_cm':float((np.median(ranges)-feet)*30.48)})
    measured=np.array([r['measured_feet'] for r in rows]);estimated=np.array([r['range_feet_p05_median_p95'][1] for r in rows])
    # A two-point, one-dimensional range correction is diagnostic only. It
    # cannot calibrate camera intrinsics, marker orientation or room position.
    a=(measured[1]-measured[0])/(estimated[1]-estimated[0]);b=measured[0]-a*estimated[0]
    corrected=a*estimated+b
    for row,value in zip(rows,corrected):row['diagnostic_corrected_range_feet']=float(value)
    summary={'recording':data['bag'],'marker':data['marker'],'dimensions':[frames[0]['width'],frames[0]['height']],
        'thumbs_up_seconds':[87.3,153.2],'holds':rows,
        'setup_frames_excluded':True,'flight_authorized':False,'camera_intrinsics_changed':False,
        'range_correction_candidate':{'enabled':False,'scale':float(a),'offset_m':float(b*.3048),
            'training_distance_feet':[1,2],'evaluation_distance_feet':[3,4,5,6,7,8,9],
            'raw_evaluation_mae_cm':float(np.mean(abs(estimated[2:]-measured[2:]))*30.48),
            'candidate_evaluation_mae_cm':float(np.mean(abs(corrected[2:]-measured[2:]))*30.48),
            'scope':'Exploratory camera-to-marker range correction for this one setup only; not a camera or room-pose calibration.'},
        'proposed_pose_quality_gate':{'minimum_marker_edge_px':24,'maximum_reprojection_rms_px':2,
            'maximum_source_age_seconds':.3,'stable_distinct_frames':5,'validated_for_flight':False},
        'limitations':['Tape distance endpoint/normal direction is not independently visible; camera-to-marker-centre range and wall-normal distance are both reported.',
            'One static test, one marker and one room; many video frames are correlated measurements, not independent trials.',
            'Far-marker orientation and subpixel corner estimates are sensitive to the saved 320x240 image resolution.',
            'Range correction is saved disabled. No flight controller, landing logic or intrinsic calibration is changed.']}
    (output/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    lines=['# Home marker stationary-distance test','',Path(data['bag']).name,'',
        'ArUco DICT_4X4_50, ID 0, measured black square 150 mm. Recorded camera frames: 320x240.',
        'Setup excluded. Thumbs-up cues: approximately 1:27 and 2:33. Later labels follow the stated ordered 3-9 ft sequence.','',
        '| Measured (ft) | Hold (s) | Range median (ft) | Range p05-p95 (ft) | Wall-normal median (ft) | Marker edge (px) | Detection |',
        '|---:|---|---:|---|---:|---:|---|']
    for r in rows:
        lo,median,hi=r['range_feet_p05_median_p95'];lines.append(f"| {r['measured_feet']} | {r['start_seconds']}-{r['end_seconds']} | {median:.2f} | {lo:.2f}-{hi:.2f} | {r['wall_normal_feet_median']:.2f} | {r['median_marker_edge_px']:.1f} | {r['detected_frames']}/{r['sampled_frames']} |")
    lines+=['','## Interpretation','',
        'Detection succeeds well beyond the range suitable for precise pose. The marker falls below 24 pixels per edge around the 7-foot hold; use longer-range detections as coarse references until further testing.',
        'A trial range-only correction fitted at 1 and 2 ft is saved disabled in summary.json. This is not full camera calibration and must not be applied directly to 3D room poses.',
        f"On the later 3-9 ft holds, raw centre-range MAE is {summary['range_correction_candidate']['raw_evaluation_mae_cm']:.1f} cm; the diagnostic correction gives {summary['range_correction_candidate']['candidate_evaluation_mae_cm']:.1f} cm. These are same-session exploratory results, not navigation accuracy.",
        '', '## Limits','']+['- '+x for x in summary['limitations']]
    (output/'report.md').write_text('\n'.join(lines)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(12,4.7),layout='constrained')
    valid=[r for r in frames if 'camera_to_marker_m' in r['native']]
    axes[0].scatter([r['seconds'] for r in valid],[r['native']['camera_to_marker_m']/.3048 for r in valid],s=5,alpha=.5,label='Estimated camera-to-marker range')
    for r in rows:axes[0].plot([r['start_seconds'],r['end_seconds']],[r['measured_feet']]*2,color='black',linewidth=2)
    axes[0].set(xlabel='Seconds from first camera frame',ylabel='Distance (ft)',title='Recording and selected measured holds')
    axes[0].legend(fontsize=8);axes[0].grid(alpha=.2)
    low=np.array([r['range_feet_p05_median_p95'][0] for r in rows]);high=np.array([r['range_feet_p05_median_p95'][2] for r in rows])
    axes[1].errorbar(measured,estimated,yerr=[estimated-low,high-estimated],fmt='o',capsize=3,label='Raw range: median and p05-p95')
    axes[1].plot([0,10],[0,10],'k--',label='Measured reference');axes[1].set(xlabel='Reported measured distance (ft)',ylabel='Estimated range (ft)',title='Stationary test; existing camera intrinsics',xlim=(0,10),ylim=(0,10));axes[1].legend(fontsize=8);axes[1].grid(alpha=.2)
    fig.suptitle('Home marker ID 0 - offline distance check, not flight validation',fontsize=12)
    fig.savefig(output/'distance-check.png',dpi=170);plt.close(fig)
    print(json.dumps(summary['range_correction_candidate'],indent=2),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['extract','analyze','summarize'])
    p.add_argument('--bag',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--calibration',type=Path,default=ROOT/'slam/assets/tello_320_dense.yaml');p.add_argument('--fps',type=float,default=3.)
    p.add_argument('--preview',action='store_true',help='Extract the recorded higher-resolution compressed preview without re-encoding')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    if a.stage=='extract':
        if not a.bag:p.error('--bag is required for extract')
        extract(a.bag,a.output,a.fps,a.preview)
    elif a.stage=='analyze':analyze(a.output,a.calibration)
    else:summarize(a.output)

if __name__=='__main__':main()
