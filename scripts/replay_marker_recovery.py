"""Chronological read-only marker recovery test using recorded launch-check events.

The launch connection is borrowed only when the live worker actually published a
checked estimate at that timestamp. This tests fallback localization, not launch
recognition, live latency, independent position accuracy or flight control.
"""
import argparse,collections,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'vision'))
from return_preview import ReturnPreview,valid_pose


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    data=json.loads((a.live/'map.json').read_text());history=data['tracking_history'];start=history[0][0]
    observations=sorted((json.loads(p.read_text()) for p in (a.live/'observations').glob('*.json')),key=lambda d:d['source_stamp'])
    stamps=np.array([d['source_stamp'] for d in observations]);tracker=ReturnPreview();rows=[];timings=[]
    for file in sorted((a.live/'marker-frames').glob('*.json')):
        import time
        begin=time.perf_counter();packet=json.loads(file.read_text());source=packet['source_stamp'];markers=packet['markers']
        index=int(np.searchsorted(stamps,source,side='right'))-1;obs=observations[index] if index>=0 else None
        origin=obs.get('map_origin') if obs else data.get('map_origin')
        state=next((v for t,v in reversed(history) if t<=source),'Initializing')
        tracker.pair(source,markers,a.live,origin)
        if source-tracker.last_fit>=1:
            from marker_mapping import estimate_scale
            tracker.scale=estimate_scale(tracker.rows);tracker.last_fit=source
        recorded=packet.get('return_preview',{});launch_event=False
        if recorded.get('state')=='estimate' and tracker.scale.get('state')=='checked' and obs and valid_pose(obs.get('camera_to_world')) and 0<=source-obs['source_stamp']<=.5 and state=='Tracking':
            pose=np.array(obs['camera_to_world']);scale=tracker.scale['scale_m_per_slam_unit']
            home=pose.copy();home[:3,3]+=pose[:3,:3]@np.array(recorded['camera_vector_m'])/scale
            # Recorded result supplies translation only; keep one fixed gauge orientation.
            home[:3,:3]=np.eye(3)
            tracker.marker_recovery.learn(origin,source,markers,pose,home,scale);launch_event=True
        result=tracker.marker_recovery.locate(origin,source,markers)
        timings.append(time.perf_counter()-begin)
        rows.append({'seconds':source-start,'slam_state':state,'recorded_return_state':recorded.get('state'),
                     'recorded_launch_check_used':launch_event,**result})
    counts=collections.Counter(r['state'] for r in rows)
    recovered=[r for r in rows if r['state']=='estimate' and r['slam_state']!='Tracking']
    summary={'frames':len(rows),'states':dict(counts),'recovered_observations_while_slam_lost':len(recovered),
             'learned_marker_ids':sorted(tracker.marker_recovery.anchors),
             'recovered_seconds_first_last':[recovered[0]['seconds'],recovered[-1]['seconds']] if recovered else None,
             'timing_p50_p95_s':np.quantile(timings,[.5,.95]).tolist(),
             'motion_authorized':False,'landing_authorized':False,
             'limitation':__doc__}
    (a.output/'marker-recovery-replay.json').write_text(json.dumps({'summary':summary,'results':rows},indent=2,allow_nan=False))
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
