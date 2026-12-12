"""Re-detect all printed markers in recorded preview images, entirely offline."""
import argparse
import json
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'vision'))


def main():
    import cv2
    import numpy as np
    from marker_pose import MarkerDetector,MarkerStability
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--calibration',type=Path,default=ROOT/'slam/assets/tello_320_dense.yaml')
    args=parser.parse_args();frames=json.loads((args.input/'frames.json').read_text())['frames']
    output=args.input/'marker-frames';output.mkdir(exist_ok=True)
    detector=MarkerDetector(args.calibration);tracker=MarkerStability();times=[]
    cv2.setNumThreads(1)
    for frame in frames:
        image=cv2.imread(str(args.input/'frames'/frame['file']));start=time.perf_counter()
        markers=tracker.update(detector.detect(image),frame['source_stamp']);elapsed=time.perf_counter()-start;times.append(elapsed)
        if markers:
            result={'source_stamp':frame['source_stamp'],'image_stamp_ns':round(frame['source_stamp']*1e9),
                'image_width':image.shape[1],'image_height':image.shape[0],'markers':markers,
                'offline_reprocessed':True,'input_stream':'recorded_compressed_preview','inference_seconds':elapsed,'flight_authorized':False}
            (output/f"{round(frame['source_stamp']*1e6)}.json").write_text(json.dumps(result,allow_nan=False))
    timing={'frames':len(times),'median_seconds':float(np.median(times)),'p95_seconds':float(np.quantile(times,.95))}
    (args.input/'marker-timing.json').write_text(json.dumps(timing,indent=2));print(timing,flush=True)

if __name__=='__main__':main()
