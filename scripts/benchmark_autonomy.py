"""Offline perception benchmark and conservative serial scheduling simulation.

Never imports ROS, connects to a drone, or changes flight configuration. Timing
and image consistency are not obstacle accuracy or closed-loop flight validation.
"""
import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'vision')]


def telemetry_context(live):
    """Audit host-associated telemetry without treating it as ground truth."""
    from collections import Counter
    phases=Counter();ages=[];dimensions=Counter();stamps=[];invalid=0
    for file in (Path(live)/'frame-telemetry').glob('*.json'):
        try:
            data=json.loads(file.read_text());phases[data.get('phase','unknown')]+=1
            dimensions[f"{data['width']}x{data['height']}"]+=1
            stamps.append(data['image_stamp_ns']/1e9)
            flight=data.get('flight',{})
            if flight.get('valid') and isinstance(flight.get('age_ms'),(int,float)):ages.append(flight['age_ms'])
            else:invalid+=1
        except (OSError,ValueError,KeyError,TypeError):invalid+=1
    stamps=sorted(set(stamps));gaps=[b-a for a,b in zip(stamps,stamps[1:])]
    def quantile(values,q):
        if not values:return None
        values=sorted(values);return values[min(len(values)-1,int((len(values)-1)*q))]
    return {'phase_counts':dict(phases),'dimensions':dict(dimensions),'saved_frame_count':len(stamps),
            'flight_association_age_p95_ms':quantile(ages,.95),'invalid_or_missing_flight_associations':invalid,
            'saved_frame_interval_p50_seconds':quantile(gaps,.5),'saved_frame_interval_p95_seconds':quantile(gaps,.95),
            'note':'Saved host-associated metadata; not hardware synchronization, true sensor rate or position ground truth.'}


def schedule(depth_seconds,person_seconds,feature_seconds,camera_hz=30.,settle=3.):
    """Latest-frame, no backlog, serial CPU budget; not a physics simulator."""
    cycle=depth_seconds+person_seconds+feature_seconds
    camera_wait=1/camera_hz
    # A serial round begins with person detection, then depth, then features.
    # Report a conservative maximum age between subsequent person results.
    person_age=person_seconds+cycle+camera_wait
    return {'serial_cycle_seconds':cycle,'serial_cycles_per_second':1/max(cycle,1e-9),
            'person_max_age_seconds':person_age,'person_one_second_budget_met':person_age<=1.,
            'depth_result_age_seconds':person_seconds+depth_seconds+camera_wait,
            'depth_four_second_budget_met':person_seconds+depth_seconds+camera_wait<=4.,
            'estimated_stopped_rescan_seconds':settle+cycle+camera_wait,
            'flight_authorized':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=ROOT/'.local/room_app')
    parser.add_argument('--output',type=Path,default=ROOT/'.local/benchmarks/autonomy')
    parser.add_argument('--frames',type=int,default=6)
    parser.add_argument('--stress',action='store_true',help='Also benchmark simulated blur and JPEG degradation')
    args=parser.parse_args()
    if not 3<=args.frames<=120:parser.error('--frames must be between 3 and 120')
    os.environ.setdefault('HF_HUB_OFFLINE','1');os.environ.setdefault('TRANSFORMERS_OFFLINE','1')
    os.environ.setdefault('OMP_NUM_THREADS','2');os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
    os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'vision/models/matplotlib'))
    os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'vision/models/ultralytics-config'))
    import cv2
    import numpy as np
    import torch
    from room_models import IndoorDepth
    from avoidance_evidence import depth_evidence
    torch.set_num_threads(2);cv2.setNumThreads(1)
    folders=sorted(args.data.glob('rooms/*/sessions/*/runtime/live/depth-frames'),key=lambda p:p.stat().st_mtime,reverse=True)
    folders=[p for p in folders if next(p.glob('*.npz'),None)][:3]
    if not folders:raise SystemExit('No saved camera/depth packets found. Record or process a flight first.')
    frames=[];inputs=[]
    for folder in folders:
        files=sorted(folder.glob('*.npz'));count=max(1,args.frames//len(folders))
        indices=np.linspace(0,len(files)-1,count,dtype=int)
        for i in indices:
            with np.load(files[i],allow_pickle=False) as packet:
                if 'rgb' not in packet:continue
                frame=packet['rgb'].copy();stamp=float(packet['source_stamp'])
            for variant in (['original','blur','jpeg'] if args.stress else ['original']):
                image=frame.copy()
                if variant=='blur':image=cv2.GaussianBlur(image,(7,7),1.8)
                if variant=='jpeg':image=cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,35])[1],1)
                frames.append((str(files[i]),stamp,variant,image))
        live=folder.parent
        telemetry=list((live/'frame-telemetry').glob('*.json'))
        state={}
        try:state=json.loads((live/'map.json').read_text())
        except (OSError,ValueError):pass
        inputs.append({'session':str(live),'saved_depth_packets':len(files),'telemetry_packets':len(telemetry),
                       'telemetry':telemetry_context(live),
                       'recorded_slam_summary':{k:state.get(k) for k in ['state','processed_frames','tracked_frames','tracking_losses','image_width','image_height','mean_feed_seconds']}})
    if not frames:raise SystemExit('Saved packets contain no source images.')
    report={'hardware':{'platform':platform.platform(),'machine':platform.machine(),'logical_cpus':os.cpu_count(),'torch_device':'mps' if torch.backends.mps.is_available() else 'cpu','torch_version':torch.__version__},
            'inputs':inputs,'sample_count':len(frames),'bridge_dimensions':sorted({(f[3].shape[1],f[3].shape[0]) for f in frames}),
            'depth':[],'detectors':[],'features':[],'combinations':[],'combined_runs':[],'errors':[],
            'limitations':['No ground-truth depth, object labels or camera trajectory: accuracy ranking is unavailable.',
                          'Serial timing simulation does not measure parallel worker contention, network stalls or drone braking.',
                          'Blur/JPEG are controlled synthetic degradations, not a calibrated Tello camera simulator.',
                          'Feature extraction is a tracking proxy; it does not rerun or compare Stella/ORB-SLAM.',
                          'Telemetry is recorded context, not independent position ground truth. No flight settings are changed.']}
    def save():
        args.output.mkdir(parents=True,exist_ok=True)
        (args.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    def summary(times):return {'median_seconds':float(np.median(times)),'p95_seconds':float(np.quantile(times,.95)),'samples':len(times)}
    def measure(call):
        begin=time.perf_counter();value=call();return value,time.perf_counter()-begin
    # Warmups and initialization are excluded, then identical images are used.
    try:
        model=IndoorDepth()
        for size in [196,266,518]:
            print(f'Depth {size}: {len(frames)} frames',flush=True)
            model.predict(frames[0][3],input_size=size);times=[];rows=[]
            for key,stamp,variant,image in frames:
                depth,elapsed=measure(lambda:model.predict(image,input_size=size));times.append(elapsed)
                evidence=depth_evidence(depth,round(stamp*1e9))
                rows.append({'source':key,'variant':variant,'front_estimate_m':evidence['front_distance_m'],'coverage':evidence['coverage']})
            report['depth'].append({'name':f'metric-indoor-small-{size}',**summary(times),'results':rows});save()
        del model
    except Exception as error:report['errors'].append({'stage':'depth','error':str(error)});save()
    try:
        from ultralytics import YOLO
        for name,size in [('yolo11n-seg',320),('yolo11n-seg',416),('yolo11s-seg',320)]:
            weights=ROOT/'vision/models'/(name+'.pt')
            if not weights.exists():raise FileNotFoundError(weights)
            print(f'{name} {size}: {len(frames)} frames',flush=True)
            model=YOLO(str(weights));predict=lambda image:model.predict(image,imgsz=size,device=report['hardware']['torch_device'],verbose=False,conf=.35)
            predict(frames[0][3]);times=[];rows=[]
            for key,stamp,variant,image in frames:
                result,elapsed=measure(lambda:predict(image));times.append(elapsed)
                labels=[model.names[int(c)] for c in result[0].boxes.cls.cpu().tolist()]
                rows.append({'source':key,'variant':variant,'objects':len(labels),'people':labels.count('person')})
            report['detectors'].append({'name':f'{name}-{size}',**summary(times),'results':rows});save()
            del model
    except Exception as error:report['errors'].append({'stage':'detectors','error':str(error)});save()
    for width in [320,640]:
        orb=cv2.ORB_create(nfeatures=1200);times=[];counts=[]
        for _,_,_,image in frames:
            resized=cv2.resize(image,(width,round(image.shape[0]*width/image.shape[1])))
            features,elapsed=measure(lambda:orb.detectAndCompute(cv2.cvtColor(resized,cv2.COLOR_BGR2GRAY),None))
            times.append(elapsed);counts.append(len(features[0]))
        report['features'].append({'name':f'ORB-extraction-{width}',**summary(times),'median_keypoints':float(np.median(counts)),'upscaled_from_bridge':width>frames[0][3].shape[1]})
    for depth in report['depth']:
        for detector in report['detectors']:
            feature=report['features'][0]
            report['combinations'].append({'depth':depth['name'],'detector':detector['name'],'feature_proxy':feature['name'],
                **schedule(depth['p95_seconds'],detector['p95_seconds'],feature['p95_seconds'])})
    # Run real serial pipelines as well as the sum-of-isolated-times simulation.
    # Full SLAM, ROS and UI are intentionally absent and must be load-tested later.
    try:
        from ultralytics import YOLO
        model=IndoorDepth();detector=YOLO(str(ROOT/'vision/models/yolo11n-seg.pt'))
        orb=cv2.ORB_create(nfeatures=1200)
        for size in [196,266]:
            print(f'Combined pipeline depth {size} + YOLO nano 320 + ORB extraction',flush=True)
            times=[];person_times=[]
            model.predict(frames[0][3],input_size=size)
            detector.predict(frames[0][3],imgsz=320,device=model.device,verbose=False)
            for _,_,_,image in frames:
                begin=time.perf_counter()
                detector.predict(image,imgsz=320,device=model.device,verbose=False,conf=.35)
                person_times.append(time.perf_counter()-begin)
                model.predict(image,input_size=size)
                orb.detectAndCompute(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),None)
                times.append(time.perf_counter()-begin)
            report['combined_runs'].append({'depth_size':size,'detector':'yolo11n-seg-320',**summary(times),
                'conservative_person_age_seconds':float(np.quantile(times,.95)+np.quantile(person_times,.95)+1/30),
                'full_slam_and_ros_present':False,'flight_authorized':False});save()
    except Exception as error:report['errors'].append({'stage':'combined','error':str(error)});save()
    candidates=[c for c in report['combinations'] if c['person_one_second_budget_met'] and c['depth_four_second_budget_met']]
    report['timing_candidate']=min(candidates,key=lambda c:c['serial_cycle_seconds']) if candidates else None
    report['conclusion']='Timing candidate only; accuracy and closed-loop autonomy remain unverified.' if candidates else 'No tested serial combination meets both freshness budgets. No autonomous-flight configuration recommended.'
    save()
    lines=['# Tello offline benchmark','',report['conclusion'],'',f"Hardware: {report['hardware']['machine']}; device: {report['hardware']['torch_device']}. {len(frames)} sampled images.",'',
           '| Depth | Detector | p95 serial cycle (s) | Person ≤1s | Depth ≤4s | Stopped rescan (s) |','|---|---|---:|---|---|---:|']
    for c in report['combinations']:lines.append(f"| {c['depth']} | {c['detector']} | {c['serial_cycle_seconds']:.2f} | {c['person_one_second_budget_met']} | {c['depth_four_second_budget_met']} | {c['estimated_stopped_rescan_seconds']:.2f} |")
    lines+=['','## Measured combined pipelines','']
    for c in report['combined_runs']:lines.append(f"- Depth {c['depth_size']} + YOLO Nano 320 + ORB extraction: median {c['median_seconds']:.3f} s, p95 {c['p95_seconds']:.3f} s. Full SLAM/ROS absent.")
    lines+=['','## Limits','']+['- '+x for x in report['limitations']]
    if report['errors']:lines+=['','Errors: '+json.dumps(report['errors'])]
    (args.output/'report.md').write_text('\n'.join(lines)+'\n');print(report['conclusion'],flush=True)
    return 0 if report['combinations'] else 1

if __name__=='__main__':raise SystemExit(main())
