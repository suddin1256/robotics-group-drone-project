"""Lower-priority, exact-depth-frame labels and rolling occupancy previews."""
import json,os,signal,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

def read(path):
    try:return json.loads(path.read_text())
    except (OSError,ValueError):return {}
def atomic(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,allow_nan=False));temp.replace(path)

def main():
    folder=Path(os.environ['TELLO_RUNTIME_DIR']);stopping=False
    def stop(*_):
        nonlocal stopping;stopping=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    try:os.nice(5)
    except (AttributeError,OSError):pass
    try:
        import cv2,numpy as np,torch
        from ultralytics import YOLO
        from room_models import RoomStructure,doorway_candidates,structure_preview
        from metric_geometry import camera_parameters,object_distances
        from stage_worker import masks_json
        from mapping.local_occupancy import build_local_grid,exploration_preview
        torch.set_num_threads(1);cv2.setNumThreads(1)
        objects=YOLO(str(ROOT/'vision/models/yolo11n-seg.pt'));structure=RoomStructure()
        k,d=camera_parameters(folder.parent/'assets/tello_320_dense.yaml');previous=None;last_structure=0
        while not stopping:
            status=read(folder/'range-status.json');name=status.get('latest_packet')
            if not isinstance(name,str) or not name.endswith('.npz') or not name[:-4].isdigit() or name==previous:time.sleep(.1);continue
            file=folder/'depth-frames'/name
            try:
                with np.load(file,allow_pickle=False) as packet:
                    frame=packet['rgb'].copy();depth=packet['metric_depth'].copy();stamp_ns=int(packet['capture_stamp_ns']);source=float(packet['source_stamp'])
            except (OSError,ValueError,KeyError):time.sleep(.1);continue
            previous=name
            if time.time()-stamp_ns/1e9>5:continue
            begin=time.monotonic()
            result=objects.predict(frame,conf=.25,imgsz=320,device=structure.device,verbose=False)[0]
            detections=masks_json(result,objects.names)
            archive=folder/'depth-detections';archive.mkdir(exist_ok=True)
            atomic(archive/(file.stem+'.json'),{'source_stamp':source,'objects':detections})
            # Humans remain dynamic in the rolling local map. Persistent room
            # reconstruction already excludes their matching segmentation masks.
            scene={'stamp_ns':stamp_ns,'source_stamp':source,'range_validated':False,
                   'objects':object_distances(depth,detections,k,d),'people_are_dynamic':True}
            if time.monotonic()-last_structure>2:
                labels,confidence=structure.predict(frame);doors=doorway_candidates(frame,labels,confidence,depth)
                image=structure_preview(frame,labels,confidence,doors);ok,jpg=cv2.imencode('.jpg',image)
                if ok:temp=folder/'structure.tmp.jpg';temp.write_bytes(jpg.tobytes());temp.replace(folder/'structure.jpg')
                atomic(folder/'structure-status.json',{'state':'running','source_stamp':source,'stamp_ns':time.time_ns(),
                      'model':'SegFormer B0','doors':doors,'note':'Lower-priority matched-depth labels; door traversability unverified.'})
                scene['doors']=doors;last_structure=time.monotonic()
            grid=build_local_grid(depth,k,stamp_ns,distortion=d)
            preview=exploration_preview(grid)
            atomic(folder/'local-occupancy.json',grid)
            atomic(folder/'scan-preview.json',dict(preview,stamp_ns=stamp_ns,processing_seconds=time.monotonic()-begin))
            atomic(folder/'live-scene.json',scene)
            time.sleep(max(0,1-(time.monotonic()-begin)))
    except Exception as error:
        atomic(folder/'scan-preview.json',{'state':'error','reason':str(error),'preview_only':True,'motion_authorized':False,'goals':[]})
        traceback.print_exc();return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
