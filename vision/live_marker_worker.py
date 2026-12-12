"""Passive marker teaching/preview worker. No ROS imports or control commands."""
import json
import os
import signal
import time
from pathlib import Path
import cv2
import numpy as np
from frame_io import read_packet,read_preview
from marker_pose import MarkerDetector,MarkerStability
from return_preview import ReturnPreview


def read(path):
    try:return json.loads(path.read_text())
    except (OSError,ValueError):return {}


def atomic(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,allow_nan=False));temp.replace(path)


def main():
    folder=Path(os.environ['TELLO_RUNTIME_DIR']);folder.mkdir(parents=True,exist_ok=True)
    archive=folder/'marker-frames';archive.mkdir(exist_ok=True)
    cv2.setNumThreads(1);detector=MarkerDetector(folder.parent/'assets/tello_320_dense.yaml');stability=MarkerStability()
    stopping=False;previous=0;home=None;last_wait=0;return_tracker=ReturnPreview();latest_observation={};last_pose_scan=0
    def stop(*_):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    while not stopping:
        highres=folder/'marker-preview.bin'
        preview=read_preview(highres,previous,max_age=.3)
        packet=None if highres.exists() else read_packet(folder/'frame.bin',previous,max_age=.3)
        if preview:
            stamp,source,jpeg=preview;image=cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR)
            if image is None:time.sleep(.02);continue
            h,w=image.shape[:2];packet=(stamp,w,h,image.tobytes())
        if packet is None:
            if time.monotonic()-last_wait>.5:
                atomic(folder/'marker-status.json',{'state':'waiting','reason':'No fresh camera frame; marker positions unavailable','stamp_ns':time.time_ns(),'markers':[],'flight_authorized':False})
                last_wait=time.monotonic()
            time.sleep(.02);continue
        stamp,w,h,pixels=packet;previous=stamp;begin=time.monotonic()
        image=np.frombuffer(pixels,np.uint8).reshape(h,w,3).copy()
        markers=stability.update(detector.detect(image),stamp)
        if not preview:source=read(folder/'frame-sources'/f'{round(stamp*1e6)}.json').get('source_stamp',stamp)
        metadata=read(folder/'image-metadata.json')
        if time.monotonic()-last_pose_scan>.2:
            last_pose_scan=time.monotonic()
            newest=max((folder/'observations').glob('*.json'),default=None,key=lambda p:p.name)
            latest_observation=read(newest) if newest else {}
        slam=read(folder/'map.json')
        phase=metadata.get('phase') if abs(metadata.get('image_stamp_ns',0)/1e9-source)<.3 else 'unknown'
        return_status=return_tracker.tick(folder,slam,latest_observation,source,markers,phase,image,detector.base_k,detector.distortion)
        fresh_ground=(metadata.get('phase')=='grounded' and abs(metadata.get('image_stamp_ns',0)/1e9-stamp)<.3)
        zero=next((m for m in markers if m['id']==0 and m['stable_for_testing']),None)
        if home is None and zero and fresh_ground:
            home={'source_stamp':source,'camera_reference_marker_to_camera':zero['marker_to_camera'],
                  'basis':'First stable ID 0 observation with fresh grounded phase. Camera reference only, not a verified landing target.',
                  'landing_authorized':False}
            atomic(folder/'marker-home-reference.json',home)
        status={'state':'observing','stamp_ns':time.time_ns(),'image_stamp_ns':round(stamp*1e9),
                'source_stamp':source,'markers':markers,'home_reference_saved':home is not None,
                'image_width':w,'image_height':h,'input_stream':'compressed_preview' if preview else 'bridge_320',
                'return_preview':return_status,
                'inference_seconds':time.monotonic()-begin,'flight_authorized':False,
                'room_alignment':'not established','reason':'Manual teaching only. Stationary markers can anchor later alignment; RTH and landing are not enabled.'}
        atomic(folder/'marker-status.json',status)
        if markers:atomic(archive/f'{round(source*1e6)}.json',status)
        for marker in markers:
            cv2.polylines(image,[np.array(marker['corners'],int)],True,(0,220,0) if marker['pose_usable_for_testing'] else (0,190,255),1)
            x,y=np.array(marker['corners'],int)[0];cv2.putText(image,f"ID {marker['id']}: {marker['range_m']/.3048:.2f} ft",(max(0,x),max(12,y-4)),cv2.FONT_HERSHEY_SIMPLEX,.35,(0,220,0),1)
        ok,jpeg=cv2.imencode('.jpg',image)
        if ok:
            temp=folder/'marker-preview.jpg.tmp';temp.write_bytes(jpeg.tobytes());temp.replace(folder/'marker-preview.jpg')
        time.sleep(max(0,.1-(time.monotonic()-begin)))


if __name__=='__main__':main()
