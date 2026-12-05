"""Independent latest-frame segmentation/depth workers; no flight commands or ROS imports."""
import argparse
import json
import os
from pathlib import Path
import signal
import time
import traceback
from frame_io import read_packet

ROOT = Path(__file__).resolve().parents[1]

def atomic_json(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data))
    temporary.replace(path)

def masks_json(result, names):
    if result.boxes is None or result.masks is None:return []
    return [{'label':names[int(cls)],'confidence':confidence,'polygon':polygon.tolist()}
            for cls,confidence,polygon in zip(result.boxes.cls.tolist(),result.boxes.conf.tolist(),result.masks.xy)
            if confidence >= .25 and len(polygon) >= 3]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=['objects', 'depth'], required=True)
    parser.add_argument('--max-fps', type=float, default=15)
    parser.add_argument('--threads',type=int,choices=[1,2],default=2)
    parser.add_argument('--depth-model', choices=['midas', 'depth-anything','metric-indoor'], default='midas',
                        help='depth stage only: MiDaS DPT-Hybrid or Depth Anything V2 Small (ONNX, CPU)')
    args = parser.parse_args()
    folder = Path(os.environ.get('TELLO_RUNTIME_DIR', str(ROOT/'runtime/live')))
    folder.mkdir(parents=True, exist_ok=True)
    name = 'vision' if args.stage == 'objects' else 'depth'
    status_path = folder / f'{name}-status.json'
    stopping = False
    def stop(signum, frame):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    last_result = {}
    def status(state, message, **extra):
        data = dict(last_result, state=state, message=message, stage=args.stage, stamp_ns=time.time_ns(), **extra)
        atomic_json(status_path, data)
    try:
        status('loading', f'Loading independent {args.stage} model.')
        os.environ.setdefault('ULTRALYTICS_AUTOINSTALL', 'false')
        os.environ.setdefault('HF_HOME', str(ROOT/'vision/models/huggingface'))
        os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT/'vision/models/ultralytics-config'))
        os.environ.setdefault('MPLCONFIGDIR', str(ROOT/'vision/models/matplotlib'))
        import cv2
        import numpy as np
        import torch
        torch.set_num_threads(args.threads)
        cv2.setNumThreads(1)
        device = 'mps' if torch.backends.mps.is_available() else 'cpu'
        def sync():
            if device == 'mps':
                torch.mps.synchronize()
        models = ROOT/'vision/models'
        models.mkdir(parents=True, exist_ok=True)
        os.chdir(models)
        if args.stage == 'objects':
            from ultralytics import YOLO
            from rian_style import render
            model_name = 'yolo11n-seg.pt'
            if not (models/model_name).exists():
                raise RuntimeError('Nano model is not cached. While online, run vision/prepare_yolo.py with the vision Python environment.')
            model = YOLO(str(models/model_name))
        else:
            structure=None
            if args.depth_model == 'metric-indoor':
                from room_models import IndoorDepth,RoomStructure,DEPTH_REPO
                model_name=DEPTH_REPO;model=IndoorDepth();structure=RoomStructure()
            elif args.depth_model == 'depth-anything':
                from depth_anything import DepthAnything, REPO, MODEL_FILE
                model_name = f'{REPO}/{MODEL_FILE}'
                model = DepthAnything()
            else:
                from transformers import pipeline
                from PIL import Image
                model_name = 'Intel/dpt-hybrid-midas'
                model = pipeline(task='depth-estimation', model=model_name, device=device)
            # A lightweight semantic pass on this EXACT depth frame avoids combining
            # a slow depth result with an unrelated newer YOLO mask.
            from ultralytics import YOLO
            depth_segmenter=YOLO(str(models/'yolo11n-seg.pt'))
        # Depth Anything runs on ONNX Runtime CPU; only its YOLO pass uses `device`.
        shown_device = f'cpu (YOLO: {device})' if args.stage == 'depth' and args.depth_model == 'depth-anything' else device
        last_result.update(device=shown_device, model=model_name)
        previous = 0
        processed = 0
        last_idle = 0
        last_complete = None
        status('waiting', 'Model ready; waiting for a fresh frame.')
        while not stopping:
            read_start = time.monotonic()
            packet = read_packet(folder/'frame.bin', previous,
                                 max_age=0.35 if args.stage == 'objects' else 3)
            read_seconds = time.monotonic() - read_start
            if packet is None:
                if time.monotonic() - last_idle > .5:
                    status('waiting', 'Waiting for a new camera frame.')
                    last_idle = time.monotonic()
                time.sleep(.01)
                continue
            stamp, width, height, pixels = packet
            source_stamp=stamp
            try:
                source_stamp=json.loads((folder/'frame-sources'/f'{round(stamp*1e6)}.json').read_text())['source_stamp']
            except FileNotFoundError:pass
            previous = stamp
            frame = np.frombuffer(pixels, dtype=np.uint8).reshape(height, width, 3).copy()
            frame_age_at_start = time.time() - stamp
            status('processing', f'Independent {args.stage} inference.')
            sync()
            start = time.monotonic()
            if args.stage == 'objects':
                with torch.inference_mode():
                    result = model.track(frame, persist=True, tracker='bytetrack.yaml', conf=.25,
                                         iou=.5, imgsz=320, device=device, verbose=False)[0]
                sync()
                inference_seconds = time.monotonic() - start
                render_start = time.monotonic()
                display, count = render(frame,result,model.names)
                # Store masks in the ORIGINAL 320x240 image coordinates, not preview coordinates.
                detections = []
                if result.boxes is not None and result.masks is not None:
                    for cls, confidence, polygon in zip(result.boxes.cls.tolist(), result.boxes.conf.tolist(), result.masks.xy):
                        if confidence >= .25 and len(polygon) >= 3:
                            detections.append({'label': model.names[int(cls)], 'confidence': confidence,
                                               'polygon': polygon.tolist()})
                source_stamp = stamp
                from avoidance_evidence import objects_evidence
                atomic_json(folder/'avoidance-objects.json',objects_evidence(detections,width,height,int(stamp*1e9)))
                try:
                    metadata = json.loads((folder/'frame-sources'/f'{round(stamp*1e6)}.json').read_text())
                    source_stamp = metadata['source_stamp']
                except FileNotFoundError:
                    pass
                archive = folder/'detections'
                archive.mkdir(exist_ok=True)
                atomic_json(archive/f'{round(source_stamp*1e6)}.json',
                            {'source_stamp': source_stamp, 'objects': detections})
                for old in sorted(archive.glob('*.json'))[:-2048]:
                    old.unlink(missing_ok=True)
            else:
                metric_depth=None;semantic_labels=None;semantic_confidence=None
                if args.depth_model == 'metric-indoor':
                    metric_depth=model.predict(frame)
                    # The existing floor-plan mapper expects relative INVERSE depth.
                    raw=np.divide(1.,metric_depth,out=np.zeros_like(metric_depth),where=metric_depth>.05)
                elif args.depth_model == 'depth-anything':
                    raw = model.predict(frame)
                else:
                    with torch.inference_mode():
                        result = model(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
                    raw = result['predicted_depth'].squeeze().detach().cpu().numpy()
                    sync()
                inference_seconds = time.monotonic() - start
                from avoidance_evidence import depth_evidence
                atomic_json(folder/'avoidance-depth.json',depth_evidence(metric_depth,int(stamp*1e9)))
                render_start = time.monotonic()
                raw = cv2.resize(raw, (width,height))
                if structure is not None:
                    from room_models import doorway_candidates,structure_preview
                    semantic_labels,semantic_confidence=structure.predict(frame)
                    doors=doorway_candidates(frame,semantic_labels,semantic_confidence,metric_depth)
                    structure_image=structure_preview(frame,semantic_labels,semantic_confidence,doors)
                    ok,image=cv2.imencode('.jpg',structure_image)
                    if ok:
                        temp=folder/'structure.tmp.jpg';temp.write_bytes(image.tobytes());temp.replace(folder/'structure.jpg')
                    atomic_json(folder/'structure-status.json',{'source_stamp':source_stamp,'updated':time.time(),'doors':doors,
                        'labels':['wall','floor','ceiling','window','door'],'state':'running','model':'SegFormer B0',
                        'note':'Door/frame and open/closed proposals are tentative. No doorway is verified traversable.'})
                    structure_folder=folder/'structure-frames';structure_folder.mkdir(exist_ok=True)
                    atomic_json(structure_folder/f'{round(source_stamp*1e6)}.json',{'source_stamp':source_stamp,'doors':doors})
                depth_folder=folder/'depth-frames';depth_folder.mkdir(exist_ok=True)
                destination=depth_folder/f'{round(source_stamp*1e6)}.npz'
                temporary=destination.with_suffix('.tmp')
                with temporary.open('wb') as stream:
                    payload={'depth':raw.astype(np.float32),'source_stamp':source_stamp,'rgb':frame}
                    if metric_depth is not None:payload.update(metric_depth=metric_depth,labels=semantic_labels,confidence=semantic_confidence)
                    np.savez_compressed(stream,**payload)
                temporary.replace(destination)
                with torch.inference_mode():
                    semantic=depth_segmenter.predict(frame,conf=.25,imgsz=320,device=device,verbose=False)[0]
                semantic_folder=folder/'depth-detections';semantic_folder.mkdir(exist_ok=True)
                atomic_json(semantic_folder/f'{round(source_stamp*1e6)}.json',
                            {'source_stamp':source_stamp,'objects':masks_json(semantic,depth_segmenter.names)})
                for old in ([] if os.environ.get('TELLO_ARCHIVE_MAPPING')=='1' else sorted(depth_folder.glob('*.npz'))[:-128]):
                    old.unlink(missing_ok=True)
                    (semantic_folder/(old.stem+'.json')).unlink(missing_ok=True)
                normalized = cv2.normalize(raw,None,0,255,cv2.NORM_MINMAX).astype(np.uint8)
                display = cv2.applyColorMap(normalized,cv2.COLORMAP_INFERNO)
                count = None
                cv2.putText(display, 'Metric model - estimates, not measured' if metric_depth is not None else 'Relative depth - not meters', (5,15),
                            cv2.FONT_HERSHEY_SIMPLEX,.4,(255,255,255),1)
            render_seconds = time.monotonic() - render_start
            encode_start = time.monotonic()
            ok, jpeg = cv2.imencode('.jpg',display,[cv2.IMWRITE_JPEG_QUALITY,80])
            if ok:
                temporary = folder/f'{name}.tmp.jpg'
                temporary.write_bytes(jpeg.tobytes())
                temporary.replace(folder/f'{name}.jpg')
            encode_seconds = time.monotonic() - encode_start
            complete = time.monotonic()
            processed += 1
            last_result.update(frame_stamp_ns=int(stamp*1e9), output_stamp_ns=int(stamp*1e9),
                               inference_seconds=inference_seconds, render_seconds=render_seconds,
                               encode_seconds=encode_seconds, frame_read_seconds=read_seconds,
                               input_age_seconds=frame_age_at_start, objects=count,
                               observed_fps=(1/(complete-last_complete) if last_complete is not None else None),
                               processed_frames=processed)
            last_complete = complete
            status('running', 'Latest-frame processing; old frames are deliberately skipped, never queued.')
            print(f'{args.stage}: model={inference_seconds:.3f}s render={render_seconds:.3f}s '
                  f'encode={encode_seconds:.3f}s input_age={frame_age_at_start:.3f}s '
                  f'output_age={time.time()-stamp:.3f}s device={device}',flush=True)
            time.sleep(max(0, 1/max(args.max_fps,.1) - (complete-start)))
    except Exception as error:
        status('error', str(error))
        traceback.print_exc()
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
