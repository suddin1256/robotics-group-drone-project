"""Exercise the read-only return estimator on recorded sensing, never commands.

This checks estimator logic with saved timestamps; it does not reproduce live
CPU contention, transmission delays or independent position accuracy.
"""
import argparse
import collections
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'vision'))


def main():
    import cv2
    import numpy as np
    from return_preview import ReturnPreview
    from marker_pose import MarkerDetector
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',type=Path,required=True);parser.add_argument('--frames',type=Path,required=True)
    args=parser.parse_args();frames=json.loads((args.frames/'frames.json').read_text())['frames']
    data=json.loads((args.live/'map.json').read_text());history=data.get('tracking_history',[])
    observations=[]
    for file in (args.live/'observations').glob('*.json'):
        obs=json.loads(file.read_text());observations.append(obs)
    observations.sort(key=lambda o:o['source_stamp']);stamps=np.array([o['source_stamp'] for o in observations])
    tracker=ReturnPreview();detector=MarkerDetector(args.live.parent/'assets/tello_320_dense.yaml');counts=collections.Counter();rows=[]
    for frame in frames:
        source=frame['source_stamp'];index=int(np.searchsorted(stamps,source,side='right'))-1
        obs=observations[index] if index>=0 else None
        state=next((state for stamp,state in reversed(history) if stamp<=source),'Initializing')
        marker_file=args.frames/'marker-frames'/f'{round(source*1e6)}.json'
        try:markers=json.loads(marker_file.read_text())['markers']
        except (OSError,ValueError):markers=[]
        try:meta=json.loads((args.live/'frame-telemetry'/f'{round(source*1e6)}.json').read_text())
        except (OSError,ValueError):meta={}
        # Do not expose future final-map landmarks to the frozen launch image.
        slam={'state':state,'map_origin':obs.get('map_origin') if obs else data.get('map_origin')}
        image=cv2.imread(str(args.frames/'frames'/frame['file']))
        result=tracker.tick(args.live,slam,obs,source,markers,meta.get('phase','unknown'),image,detector.base_k,detector.distortion)
        counts[result['state']]+=1;rows.append({'seconds':frame['seconds'],**result})
    report={'frames':len(rows),'states':dict(counts),'preview_only':True,'motion_authorized':False,
            'note':'Saved-data logic test only; no live timing or physical return accuracy established. Future landmarks were not supplied for launch-image recovery.',
            'results':rows}
    (args.frames/'return-preview-replay.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2),flush=True)

if __name__=='__main__':main()
