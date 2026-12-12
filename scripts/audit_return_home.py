"""All-recording offline timing/localization audit. No flight commands or models.

Extract in ROS Python, then analyze in vision Python. Estimated start/end
displacement is NOT landing error: actual landing locations are not labelled.
"""
import argparse
import collections
import json
import math
import sqlite3
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'vision'),str(ROOT/'ros')]


def stats(values):
    values=sorted(float(v) for v in values if isinstance(v,(int,float)) and math.isfinite(v))
    if not values:return {'count':0}
    return {'count':len(values),'p50':values[(len(values)-1)//2],
            'p95':values[int((len(values)-1)*.95)],'max':values[-1]}


def inventory(data):
    with sqlite3.connect(f'file:{data}/library.sqlite3?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        recordings=[dict(x) for x in db.execute('SELECT * FROM recordings')]
        sessions=[dict(x) for x in db.execute('SELECT * FROM sessions')]
    paths={Path(r['path']).resolve() for r in recordings}
    for root in [data,Path.home()/'Documents/tello-recordings']:
        paths.update(p.parent.resolve() for p in root.rglob('metadata.yaml'))
    return sorted(paths),recordings,sessions


def extract_bag(bag):
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from std_msgs.msg import String
    from step_motion import MotionSamples
    storage='sqlite3' if list(bag.glob('*.db3')) else 'mcap'
    reader=rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id=storage),rosbag2_py.ConverterOptions('cdr','cdr'))
    available={t.name:t.type for t in reader.get_all_topics_and_types()}
    wanted=['/tello/raw_log','/tello/control_status','/tello/image_metadata','/tello/avoidance_observation','/tello/supervisor_status']
    reader.set_filter(rosbag2_py.StorageFilter(topics=[t for t in wanted if available.get(t)=='std_msgs/msg/String']))
    motion=MotionSamples();rows=[];phases=[];counts=collections.Counter();dimensions=collections.Counter();reasons=collections.Counter()
    age=collections.defaultdict(list);last_phase='unknown';last_control=None;control_gaps=[];first=None;end=None
    while reader.has_next():
        topic,payload,stamp=reader.read_next();now=stamp/1e9
        first=now if first is None else first;end=now;counts[topic]+=1
        try:d=json.loads(deserialize_message(payload,String).data)
        except (ValueError,TypeError):continue
        if topic=='/tello/raw_log':
            if motion.update(d):
                m=motion.motion;rows.append([m['pose_stamp_ns']/1e9,*m['position_m'],last_phase])
        elif topic=='/tello/control_status':
            if last_control is not None and last_phase=='airborne':control_gaps.append(now-last_control)
            last_control=now;last_phase=d.get('phase','unknown');phases.append([now,last_phase,d.get('battery')])
        elif topic=='/tello/image_metadata':
            dimensions[f"{d.get('width')}x{d.get('height')}"]+=1
            if d.get('phase')=='airborne':
                for field in ['flight','log']:
                    if d.get(field,{}).get('valid'):age[field+'_association_ms'].append(d[field].get('age_ms'))
        elif topic=='/tello/avoidance_observation' and last_phase=='airborne':
            for field in ['camera_stamp_ns','objects_stamp_ns','depth_stamp_ns','pose_stamp_ns','tracking_stamp_ns']:
                value=d.get(field)
                if isinstance(value,(int,float)) and value>0:age[field+'_age_s'].append(now-value/1e9)
        elif topic=='/tello/supervisor_status':
            step=d.get('step_scan',{})
            if step.get('enabled'):reasons[step.get('reason','unknown')]+=1
    return {'bag':str(bag),'duration_s':None if first is None else end-first,'topics':dict(counts),
            'dimensions':dict(dimensions),'motion':rows,'phases':phases,
            'motion_duplicates_ignored':motion.duplicates,'motion_rejected':motion.rejected,
            'airborne_control_publish_interval_s':stats(control_gaps),
            'airborne_ages':{k:stats(v) for k,v in age.items()},'step_reasons':dict(reasons)}


def motion_summary(rows,phases):
    import numpy as np
    if len(rows)<2:return {'state':'missing','reason':'No usable native motion stream'}
    times=np.array([r[0] for r in rows]);positions=np.array([r[1:4] for r in rows]);air=[p[0] for p in phases if p[1]=='airborne']
    result={'state':'available','samples':len(rows),'interval_s':stats(np.diff(times).tolist()),
            'coordinate_units':'decoded native metres; absolute accuracy unverified'}
    if not air:return dict(result,home_state='unavailable: airborne phase labels missing')
    takeoff=min(air);last_air=max(air)
    ground=np.array([r[4]=='grounded' for r in rows])
    pre=times[(times<takeoff)&ground];post=times[(times>last_air)&ground]
    if not len(pre) or not len(post):return dict(result,home_state='missing grounded start/end samples')
    before=ground&(times>=pre[-1]-3)&(times<=pre[-1])
    after=ground&(times>=post[0])&(times<=post[0]+3)
    if before.sum()<3 or after.sum()<3:return dict(result,home_state='incomplete start/end ground window')
    start=np.median(positions[before],axis=0);end=np.median(positions[after],axis=0)
    result.update(home_state='estimated endpoints only',home_native_m=start.tolist(),end_native_m=end.tolist(),
                  horizontal_start_end_estimate_m=float(np.linalg.norm((end-start)[:2])),
                  start_window_scatter_p95_m=float(np.quantile(np.linalg.norm(positions[before]-start,axis=1),.95)),
                  end_window_scatter_p95_m=float(np.quantile(np.linalg.norm(positions[after]-end,axis=1),.95)),
                  endpoint_is_ground_truth=False)
    landing_index=int(np.flatnonzero(after)[0])
    if landing_index:
        indices=[i for i in range(1,len(times)) if last_air-.5<=times[i]<=post[0]+.5]
        jumps=[(float(np.linalg.norm(positions[i]-positions[i-1])),i) for i in indices]
        jump,index=max(jumps,default=(0.,landing_index))
        result['landing_transition_jump_m']=jump
        previous=positions[index-1];current=positions[index]
        if jump>.5 and np.linalg.norm(current)<.1*max(np.linalg.norm(previous),1e-9):
            result['grounded_coordinate_difference_m']=result.pop('horizontal_start_end_estimate_m')
            result['home_state']='invalid endpoint comparison: landing coordinate reset'
    airborne_indices=np.flatnonzero(np.array([r[4]=='airborne' for r in rows]))
    if len(airborne_indices)>1:
        result['first_to_last_airborne_horizontal_displacement_estimate_m']=float(np.linalg.norm((positions[airborne_indices[-1]]-positions[airborne_indices[0]])[:2]))
    return result


def audit_session(session):
    import numpy as np
    from fusion_geometry import fit_similarity,native_sample
    live=Path(session['runtime'])/'live';origins=collections.defaultdict(list);counts=collections.Counter();feature_counts=[]
    for path in sorted((live/'observations').glob('*.json')):
        try:
            obs=json.loads(path.read_text());stamp=obs['source_stamp'];origin=str(obs['map_origin'])
            pose=np.asarray(obs['camera_to_world'],float)
            if pose.shape!=(4,4) or not np.isfinite(pose).all():continue
            feature_counts.append(len(obs.get('features',[])));counts['visual_observations']+=1
            meta_path=live/'frame-telemetry'/path.name
            if not meta_path.exists():counts['missing_exact_frame_telemetry']+=1;continue
            meta=json.loads(meta_path.read_text())
            # Replay packets retain original source timestamps. Do not align
            # merely similar filenames or interpolate across unrelated flights.
            source=meta.get('source_stamp',meta.get('image_stamp_ns',0)/1e9)
            if abs(source-stamp)>.00001:counts['different_frame_clocks']+=1;continue
            native=native_sample(meta)
            if not native or not native['airborne']:counts['stale_or_nonairborne_pairs']+=1;continue
            origins[origin].append((stamp,pose[:3,3],native['position']))
        except (OSError,ValueError,KeyError,TypeError):counts['invalid_packets']+=1
    map_data={}
    try:map_data=json.loads((live/'map.json').read_text())
    except (OSError,ValueError):pass
    results=[]
    for origin,pairs in origins.items():
        pairs.sort(key=lambda p:p[0]);x=np.array([p[1] for p in pairs]);y=np.array([p[2] for p in pairs]);cut=int(len(pairs)*.6)
        row={'origin':origin,'pairs':len(pairs),'fit_pairs':cut,'heldout_pairs':len(pairs)-cut,
             'visual_observation_gap_s':stats(np.diff([p[0] for p in pairs]).tolist())}
        fit=fit_similarity(x[:cut],y[:cut]) if cut>=8 else None
        if fit is None:row.update(alignment='rejected',reason='Insufficient motion geometry or inconsistent visual/native positions in early 60%')
        else:
            predicted=fit['scale']*x[cut:]@fit['rotation'].T+fit['translation']
            error=np.linalg.norm(predicted-y[cut:],axis=1)
            row.update(alignment='accepted_early_segment',scale=fit['scale'],fit_median_error_m=fit['error'],
                       heldout_disagreement_m=stats(error.tolist()),
                       heldout_horizontal_disagreement_m=stats(np.linalg.norm((predicted-y[cut:])[:,:2],axis=1).tolist()),
                       heldout_final_disagreement_m=float(error[-1]),absolute_accuracy_established=False)
        results.append(row)
    return {'session_id':session['id'],'recording_id':session.get('recording_id'),'kind':session['kind'],
            'available':live.exists(),'counts':dict(counts),'matched_landmarks':stats(feature_counts),
            'map_summary':{k:map_data.get(k) for k in ['processed_frames','tracked_frames','untracked_frames','tracking_losses','image_width','image_height','mean_feed_seconds']},
            'aligned_segments':results}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['extract','analyze'])
    p.add_argument('--data',type=Path,default=ROOT/'.local/room_app');p.add_argument('--output',type=Path,default=ROOT/'.local/audits/return-home')
    p.add_argument('--reuse-sessions',action='store_true',help='Regenerate endpoint summary using previously analyzed session results')
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    bags,recordings,sessions=inventory(args.data)
    if args.stage=='extract':
        output=[]
        for bag in bags:
            print('Extracting '+bag.name,flush=True)
            try:result=extract_bag(bag)
            except Exception as error:result={'bag':str(bag),'error':str(error)}
            output.append(result)
            (args.output/'extracted.json').write_text(json.dumps(output,allow_nan=False))
        return
    extracted=json.loads((args.output/'extracted.json').read_text());report={'recording_count':len(bags),'recordings':[],'sessions':[],
        'limitations':['Actual takeoff/landing coordinates and intended return flights are not labelled.',
                       'Native endpoint displacement is not measured landing error or proof of drift.',
                       'SLAM/native agreement is not independent ground truth; both can be wrong.',
                       'Alignment uses early 60% only; later 40% measures generalization rather than refitting the endpoint.',
                       'Archived processing sessions are versions, not independent flights. Missing/deleted archives cannot be reconstructed by this audit.',
                       'No flight control or live configuration changes were made.']}
    names={r['id']:r['name'] for r in recordings}
    for d in extracted:
        row={k:v for k,v in d.items() if k not in ['motion','phases']}
        if 'error' not in d:row['position']=motion_summary(d['motion'],d['phases'])
        report['recordings'].append(row)
    if args.reuse_sessions:
        report['sessions']=json.loads((args.output/'report.json').read_text())['sessions']
    for session in ([] if args.reuse_sessions else sessions):
        if not session.get('recording_id'):continue
        print('Analyzing '+session['id']+' '+session['kind'],flush=True)
        row=audit_session(session);row['recording']=names.get(session.get('recording_id'),'unknown');report['sessions'].append(row)
        (args.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    segments=[a for s in report['sessions'] for a in s['aligned_segments']]
    accepted=[a for a in segments if a['alignment']!='rejected']
    reset_count=sum('reset' in r.get('position',{}).get('home_state','') for r in report['recordings'])
    report['summary']={'recordings_with_motion':sum(r.get('position',{}).get('samples',0)>0 for r in report['recordings']),
                       'landing_coordinate_reset_cases':reset_count,'aligned_segments_tested':len(segments),
                       'early_alignment_accepted_segments':len(accepted),
                       'accepted_segments_with_later_horizontal_p95_over_1m':sum(a['heldout_horizontal_disagreement_m']['p95']>1 for a in accepted),
                       'return_to_takeoff_accuracy_established':False}
    (args.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    lines=['# Return-to-takeoff recording audit','',f"{len(bags)} recording paths; {len(report['sessions'])} archived processing sessions examined.",'',
           '**This audit cannot certify precise return-to-takeoff without measured endpoint ground truth.**','',
           '| Recording | Motion samples | Estimated start/end separation (m) | Airborne control gap p95 / max (s) |','|---|---:|---:|---|']
    for r in report['recordings']:
        pos=r.get('position',{});gap=r.get('airborne_control_publish_interval_s',{});delta=pos.get('horizontal_start_end_estimate_m')
        lines.append(f"| {Path(r['bag']).name} | {pos.get('samples',0)} | {delta if delta is not None else 'unavailable'} | {gap.get('p95','—')} / {gap.get('max','—')} |")
    lines+=['','## Findings','',
            f'- {reset_count} landing windows show reset-like coordinate jumps toward zero. Grounded endpoint similarity is not return accuracy.',
            f'- Early alignment accepted in {len(accepted)} of {len(segments)} analyzed trajectory segments. Rejection can reflect insufficient geometry or inconsistency; it is not a hardware impossibility verdict.',
            f"- {report['summary']['accepted_segments_with_later_horizontal_p95_over_1m']} accepted segments exceed 1 m horizontal disagreement at the later-trajectory 95th percentile. These are processing versions, not independent flights.",
            '- A persistent home coordinate frame, explicit reset handling, stable live visual/native alignment and independently measured return trials are still required.']
    lines+=['','## SLAM/native alignment on held-out later trajectory','',
            '| Recording | Session | Origin | Pairs | Alignment | Later disagreement p50 / p95 (m) |','|---|---|---|---:|---|---|']
    for s in report['sessions']:
        for a in s['aligned_segments']:
            e=a.get('heldout_disagreement_m',{})
            lines.append(f"| {s['recording']} | {s['session_id'][:8]} ({s['kind']}) | {a['origin']} | {a['pairs']} | {a['alignment']} | {e.get('p50','—')} / {e.get('p95','—')} |")
    lines+=['','## Limits','']+['- '+x for x in report['limitations']]
    (args.output/'report.md').write_text('\n'.join(lines)+'\n')

if __name__=='__main__':main()
