"""Live camera-local geometry only; heavy scene labels run in postprocessing."""
import json,os,signal,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
def read(path):
    try:return json.loads(path.read_text())
    except (OSError,ValueError):return {}
def atomic(path,data):
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(data,allow_nan=False));temporary.replace(path)
def main():
    folder=Path(os.environ['TELLO_RUNTIME_DIR']);stopping=False
    atomic(folder/'structure-status.json',{'state':'deferred','model':'Lean live mode','doors':[],
           'note':'Wall/door labels and duplicate object inference are deferred to post-flight processing. Depth still estimates unlabelled surfaces.'})
    def stop(*_):
        nonlocal stopping;stopping=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    try:
        import cv2,numpy as np
        from metric_geometry import camera_parameters
        from mapping.local_occupancy import build_local_grid,exploration_preview
        cv2.setNumThreads(1)
        k,d=camera_parameters(folder.parent/'assets/tello_320_dense.yaml');previous=None
        while not stopping:
            name=read(folder/'range-status.json').get('latest_packet')
            if not isinstance(name,str) or not name.endswith('.npz') or not name[:-4].isdigit() or name==previous:time.sleep(.1);continue
            try:
                with np.load(folder/'depth-frames'/name,allow_pickle=False) as packet:
                    depth=packet['metric_depth'].copy();stamp=int(packet['capture_stamp_ns'])
            except (OSError,ValueError,KeyError):time.sleep(.1);continue
            previous=name
            if not 0<=time.time()-stamp/1e9<=5:continue
            grid=build_local_grid(depth,k,stamp,distortion=d)
            atomic(folder/'local-occupancy.json',grid)
            atomic(folder/'scan-preview.json',dict(exploration_preview(grid),stamp_ns=stamp,live_mode='lean',heavy_labels='postprocessing only'))
    except Exception as error:
        atomic(folder/'scan-preview.json',{'state':'error','reason':str(error),'preview_only':True,'motion_authorized':False,'goals':[]});traceback.print_exc();return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
