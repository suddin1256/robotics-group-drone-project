"""Latest-frame metric depth only. No segmentation, ROS or flight connection."""
import argparse,json,os,re,signal,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def read(path):
    try:return json.loads(path.read_text())
    except (OSError,ValueError):return {}
def atomic(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,allow_nan=False));temp.replace(path)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input-size',type=int,choices=[196,266,518],default=266);parser.add_argument('--max-fps',type=float,default=4)
    args=parser.parse_args();folder=Path(os.environ['TELLO_RUNTIME_DIR']);folder.mkdir(parents=True,exist_ok=True)
    stopping=False
    def stop(*_):
        nonlocal stopping;stopping=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    state={'model':'Depth Anything V2 Metric Indoor Small','input_size':args.input_size,'range_validated':False}
    def status(phase,message,**extra):
        state.update(state=phase,message=message,stamp_ns=time.time_ns(),**extra)
        atomic(folder/'range-status.json',state);atomic(folder/'depth-status.json',state)
    status('loading','Loading metric depth; this process does not run YOLO or wall labeling.')
    try:
        os.environ.setdefault('HF_HUB_OFFLINE','1');os.environ.setdefault('TRANSFORMERS_OFFLINE','1')
        import cv2,numpy as np,torch
        from room_models import IndoorDepth
        from metric_geometry import camera_parameters,range_grid
        from avoidance_evidence import depth_evidence
        from range_measurements import DistanceTest
        from frame_io import read_packet
        torch.set_num_threads(2);cv2.setNumThreads(1);model=IndoorDepth()
        k,d=camera_parameters(folder.parent/'assets/tello_320_dense.yaml')
        previous=0;test=None;last_request=None;archive=folder/'depth-frames';archive.mkdir(exist_ok=True)
        last_idle=0;count=0
        while not stopping:
            request=read(folder/'distance-test-request.json')
            if request and request.get('id')!=last_request:
                last_request=request.get('id')
                try:
                    if not isinstance(last_request,str) or not re.fullmatch('[a-f0-9]{32}',last_request):raise ValueError('Invalid test id')
                    test=DistanceTest(request)
                except (ValueError,KeyError) as error:atomic(folder/'distance-test-status.json',{'state':'error','message':str(error),'flight_authorized':False})
            if test:
                report=test.report();atomic(folder/'distance-test-status.json',report)
                if report['state']!='collecting':
                    dest=folder/'distance-tests';dest.mkdir(exist_ok=True);atomic(dest/(test.id+'.json'),report);test=None
            packet=read_packet(folder/'frame.bin',previous,max_age=.35)
            if packet is None:
                if time.monotonic()-last_idle>.5:status('waiting','Waiting for a fresh camera frame.');last_idle=time.monotonic()
                time.sleep(.015);continue
            stamp,w,h,pixels=packet;previous=stamp;frame=np.frombuffer(pixels,np.uint8).reshape(h,w,3).copy()
            begin=time.monotonic();depth=model.predict(frame,input_size=args.input_size);elapsed=time.monotonic()-begin
            age=time.time()-stamp;count+=1;stamp_ns=int(stamp*1e9)
            evidence=depth_evidence(depth,stamp_ns);evidence.update(inference_seconds=elapsed,input_size=args.input_size,source_age_seconds=age)
            atomic(folder/'avoidance-depth.json',evidence)
            atomic(folder/'range-grid.json',range_grid(depth,k,d,stamp_ns))
            # Keep original images/depth for exact-frame semantics and offline mapping.
            source=read(folder/'frame-sources'/f'{round(stamp*1e6)}.json').get('source_stamp',stamp)
            name=f'{round(source*1e6)}.npz';target=archive/name
            temp=target.with_suffix('.tmp')
            with temp.open('wb') as stream:np.savez_compressed(stream,depth=1/np.maximum(depth,.01),metric_depth=depth,rgb=frame,
                source_stamp=source,capture_stamp_ns=stamp_ns,input_size=args.input_size)
            temp.replace(target)
            for old in sorted(archive.glob('*.npz'))[:-64]:
                if os.environ.get('TELLO_ARCHIVE_MAPPING')!='1':old.unlink(missing_ok=True)
            display=cv2.applyColorMap(np.uint8(np.clip(depth/6.,0,1)*255),cv2.COLORMAP_INFERNO)
            cv2.putText(display,'Estimated metres - NOT validated',(6,17),cv2.FONT_HERSHEY_SIMPLEX,.4,(255,255,255),1)
            cv2.rectangle(display,(int(w*.45),int(h*.45)),(int(w*.55),int(h*.55)),(255,255,255),1)
            ok,jpeg=cv2.imencode('.jpg',display)
            if ok:temp=folder/'depth.tmp.jpg';temp.write_bytes(jpeg.tobytes());temp.replace(folder/'depth.jpg')
            if test:
                if test.add(depth,stamp_ns,age,elapsed,args.input_size) and len(test.samples)==1:
                    tests=folder/'distance-tests';tests.mkdir(exist_ok=True);cv2.imwrite(str(tests/(test.id+'.jpg')),frame)
            status('running','Metric estimates only; clearance validation is still required.',device=model.device,
                   inference_seconds=elapsed,source_age_seconds=age,output_stamp_ns=stamp_ns,latest_packet=name,
                   observed_fps=1/max(time.monotonic()-begin,.001),processed_frames=count)
            time.sleep(max(0,1/args.max_fps-(time.monotonic()-begin)))
    except Exception as error:status('error',str(error));traceback.print_exc();return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
