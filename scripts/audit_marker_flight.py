"""Offline marker/SLAM/height teaching-flight inspection; never changes flight controls."""
import argparse
import collections
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'ros'),str(ROOT/'scripts')]
from surface_monitor import tof_records


def metric_map(rows):
    """Fit monocular scale using known-size stationary marker observations.

    s * camera_position_slam + R_world_camera * tag_position_camera = fixed tag.
    Fit early 60%, then report later disagreement without refitting endpoints.
    """
    import numpy as np
    if len(rows)<15:return {'state':'insufficient','pairs':len(rows)}
    rows=sorted(rows,key=lambda x:x['stamp']);cut=int(len(rows)*.6);train=rows[:cut];test=rows[cut:]
    groups=collections.defaultdict(list)
    for r in train:groups[r['id']].append(r)
    numerator=0.;denominator=0.;usable={}
    for id,group in groups.items():
        if len(group)<5:continue
        p=np.array([r['camera'] for r in group]);q=np.array([r['offset'] for r in group])
        pc=p-p.mean(0);qc=q-q.mean(0);numerator-=float(np.sum(pc*qc));denominator+=float(np.sum(pc*pc))
        usable[id]=(p,q)
    if denominator<1e-9:return {'state':'insufficient_motion','pairs':len(rows)}
    scale=numerator/denominator
    if not 1e-6<scale<1e6:return {'state':'rejected_scale','pairs':len(rows),'candidate_scale':scale}
    positions={id:np.median(scale*p+q,axis=0) for id,(p,q) in usable.items()}
    errors=[];by_id=collections.defaultdict(list)
    for r in test:
        if r['id'] not in positions:continue
        error=float(np.linalg.norm(scale*np.array(r['camera'])+r['offset']-positions[r['id']]))
        errors.append(error);by_id[r['id']].append(error)
    # Once the scale has been tested, later-only markers may be added as
    # candidates. They must not be counted as having held-out validation.
    full_groups=collections.defaultdict(list)
    for r in rows:full_groups[r['id']].append(scale*np.array(r['camera'])+r['offset'])
    extended={id:np.median(points,axis=0) for id,points in full_groups.items() if len(points)>=5}
    return {'state':'candidate_only','pairs':len(rows),'scale_m_per_slam_unit':scale,'train_pairs':cut,
            'heldout_duration_seconds':test[-1]['stamp']-test[0]['stamp'] if test else 0.,
            'heldout_pairs':len(errors),'heldout_p50_p95_m':np.quantile(errors,[.5,.95]).tolist() if errors else None,
            'training_marker_positions_m':{str(k):v.tolist() for k,v in positions.items()},
            'marker_positions_in_scaled_visual_frame_m':{str(k):v.tolist() for k,v in extended.items()},
            'paired_frames_by_id':{str(k):len(v) for k,v in full_groups.items()},
            'later_only_marker_ids_without_holdout':[k for k in extended if k not in positions],
            'heldout_by_id':{str(k):{'pairs':len(v),'p50_p95_m':np.quantile(v,[.5,.95]).tolist()} for k,v in by_id.items()},
            'navigation_validated':False,'interpretation':'Short same-session marker consistency check, not independent navigation or landing accuracy'}


def main():
    import numpy as np
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--live',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--usable-start',type=float,default=0.);p.add_argument('--usable-end',type=float,default=float('inf'))
    p.add_argument('--marker-dir',type=Path,help='Optional offline reprocessed marker archive')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((a.output/'frames.json').read_text());start=manifest['frames'][0]['source_stamp']
    slam=json.loads((a.live/'map.json').read_text());counts=collections.Counter();quality=collections.Counter();stable=collections.Counter()
    edges=collections.defaultdict(list);by_origin=collections.defaultdict(list);marker_rows=[]
    marker_dir=a.marker_dir or a.live/'marker-frames'
    for f in sorted(marker_dir.glob('*.json')):
        data=json.loads(f.read_text());stamp=data['source_stamp'];good=[]
        for m in data['markers']:
            counts[m['id']]+=1
            if m.get('stable_for_testing'):stable[m['id']]+=1
            if m.get('pose_usable_for_testing'):quality[m['id']]+=1;good.append(m)
            marker_rows.append({'seconds':stamp-start,**m})
        for i,left in enumerate(good):
            for right in good[i+1:]:
                l,r=sorted([left,right],key=lambda m:m['id'])
                relative=np.linalg.inv(np.array(l['marker_to_camera']))@np.array(r['marker_to_camera'])
                edges[(l['id'],r['id'])].append(relative[:3,3])
        if not a.usable_start<=stamp-start<=a.usable_end:continue
        obs_path=a.live/'observations'/f'{round(stamp*1e6)}.json'
        if not obs_path.exists():continue
        observation=json.loads(obs_path.read_text());pose=np.array(observation['camera_to_world'])
        if abs(observation['source_stamp']-stamp)>.00001:continue
        for m in good:
            tag=np.array(m['marker_to_camera'])
            by_origin[str(observation['map_origin'])].append({'stamp':stamp,'id':m['id'],'camera':pose[:3,3],
                'offset':pose[:3,:3]@tag[:3,3]})
    heights=[];acceleration=[];flight=[];seen_imu=set()
    for file in (a.live/'captures').glob('*/telemetry.jsonl'):
        for line in file.open():
            d=json.loads(line);stamp=d['received_stamp_ns']/1e9
            if d.get('kind')=='log':
                raw=d.get('data',{})
                for reading in tof_records(d):heights.append({'seconds':stamp-start,**reading})
                imu=raw.get('imu',{});key=imu.get('recv_time')
                if key is not None and key not in seen_imu and all(type(imu.get('acc_'+s)) in (int,float) for s in 'xyz'):
                    seen_imu.add(key);acceleration.append([stamp-start,float(np.linalg.norm([imu['acc_'+s] for s in 'xyz']))])
            elif d.get('kind')=='flight':flight.append([stamp-start,d['data'].get('height'),d['data'].get('em_sky')])
    gaps=[];history=slam.get('tracking_history',[])
    for i,(stamp,state) in enumerate(history):
        end=history[i+1][0] if i+1<len(history) else manifest['frames'][-1]['source_stamp']
        gaps.append({'start_seconds':stamp-start,'end_seconds':end-start,'state':state})
    mapping={key:metric_map(value) for key,value in by_origin.items()}
    home_candidate={'state':'unavailable','navigation_validated':False,'landing_authorized':False}
    signals=json.loads((a.output/'bag-signals.json').read_text())
    phases=signals['phases'];runs=[];air_start=None
    for stamp,phase,_ in phases:
        if phase=='airborne' and air_start is None:air_start=stamp
        elif phase!='airborne' and air_start is not None:runs.append((air_start,stamp));air_start=None
    if runs:
        launch,_=max(runs,key=lambda pair:pair[1]-pair[0])
        grounded=[t for t,phase,_ in phases if t<launch and phase=='grounded']
        if grounded:
            end=grounded[-1]-.1;begin=end-1.5;launch_poses=[];origin=None
            for file in (a.live/'observations').glob('*.json'):
                observation=json.loads(file.read_text())
                if begin<=observation['source_stamp']<=end:
                    origin=str(observation['map_origin']);launch_poses.append(np.array(observation['camera_to_world'])[:3,3])
            scale=mapping.get(origin,{}).get('scale_m_per_slam_unit')
            if scale is not None and len(launch_poses)>=5:
                points=scale*np.array(launch_poses);point=np.median(points,axis=0)
                home_candidate.update(state='offline_launch_camera_candidate',source_window_seconds=[begin-start,end-start],
                    frames=len(points),visual_origin=origin,position_in_scaled_visual_frame_m=point.tolist(),
                    within_window_scatter_p95_m=float(np.quantile(np.linalg.norm(points-point,axis=1),.95)),
                    basis='Stable visual poses before the longest airborne run, scaled by later known-size marker observations. Historical-pose consistency and physical box alignment are not independently validated.')
                marker0=mapping.get(origin,{}).get('marker_positions_in_scaled_visual_frame_m',{}).get('0')
                if marker0 is not None:home_candidate['launch_camera_to_marker0_center_estimate_m']=float(np.linalg.norm(point-np.array(marker0)))
    (a.output/'learned-home-candidate.json').write_text(json.dumps(home_candidate,indent=2,allow_nan=False))
    report={'recording':manifest['bag'],'duration_seconds':manifest['frames'][-1]['seconds'],
        'marker_archive':str(marker_dir),
        'marker_detections':dict(counts),'usable_pose_frames':dict(quality),'stable_pose_frames':dict(stable),
        'co_visible_edges':[{ 'ids':list(k),'samples':len(v),'translation_median_m':np.median(v,axis=0).tolist(),
            'translation_dispersion_p95_m':float(np.quantile(np.linalg.norm(np.array(v)-np.median(v,axis=0),axis=1),.95))} for k,v in edges.items()],
        'slam':{k:slam.get(k) for k in ['processed_frames','tracked_frames','tracking_losses','mean_feed_seconds']},
        'tracking_intervals':gaps,'marker_scaled_slam':mapping,
        'tof_samples':len(heights),'tof_positive_samples':sum(r['measurement_valid'] for r in heights),
        'acceleration_peaks_g_unverified':sorted(acceleration,key=lambda v:v[1],reverse=True)[:15],
        'grounded_home_reference_saved':(a.live/'marker-home-reference.json').exists(),
        'offline_launch_reference':home_candidate,
        'mapping_window_seconds':[a.usable_start,min(a.usable_end,manifest['frames'][-1]['seconds'])],
        'landing_reference_validated':False,'flight_authorized':False,
        'limitations':['User reports an initial impact and unsuccessful box landing. Final touchdown is not home-position ground truth.',
            'Marker sightings, matched poses and inertial peaks alone do not prove precise localization or identify a collision.',
            'Marker-scaled SLAM is an offline scale candidate with held-out checks, not an active navigation map.',
            'Raw ToF unit remains unverified; positive returns do not establish surface type or landing safety.']}
    (a.output/'flight-audit.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    # Store a local figure to inspect sensor transitions against marker/SLAM coverage.
    import os
    os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'vision/models/matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(3,1,figsize=(12,9),sharex=True,layout='constrained')
    for id in sorted(counts):
        rows=[r for r in marker_rows if r['id']==id]
        axes[0].scatter([r['seconds'] for r in rows],[id]*len(rows),s=5,label=f'ID {id}')
    axes[0].set(ylabel='Marker ID',title='Marker sightings (visibility alone does not validate pose)',yticks=range(5));axes[0].legend(ncols=5,fontsize=8)
    valid=[r for r in heights if r['measurement_valid']]
    axes[1].plot([r['seconds'] for r in valid],[r['distance_raw'] for r in valid],linewidth=.8)
    axes[1].set(ylabel='Raw ToF units',title='Independent raw range channel; unit and surface interpretation unvalidated')
    axes[2].plot([r[0] for r in acceleration],[r[1] for r in acceleration],linewidth=.8)
    axes[2].set(ylabel='Acceleration norm (g estimate)',xlabel='Seconds from first camera frame',title='IMU peaks are inspection cues, not confirmed collision labels')
    for ax in axes:
        for interval in gaps:
            if interval['state']=='Lost':ax.axvspan(interval['start_seconds'],interval['end_seconds'],color='red',alpha=.08)
        ax.grid(alpha=.2)
    fig.suptitle('Bedroom marker teaching flight - red shading: SLAM Lost')
    fig.savefig(a.output/'flight-signals.png',dpi=150);plt.close(fig)
    lines=['# Bedroom marker teaching-flight audit','',Path(manifest['bag']).name,'',
        'All four wall IDs and ID 0 were observed. This is useful development data, not a successful autonomous flight or validated box landing.',
        f'Marker-to-SLAM mapping uses {a.usable_start:.1f}-{min(a.usable_end,manifest["frames"][-1]["seconds"]):.1f} seconds; visibility counts cover the whole recording. Impact/recovery and final approach are excluded from that fit when specified.','',
        '| Marker | Sightings | Usable pose frames | Stable pose frames |','|---|---:|---:|---:|']
    for id in sorted(counts):lines.append(f'| {id} | {counts[id]} | {quality[id]} | {stable[id]} |')
    lines+=['','## Tracking intervals','']
    for interval in gaps:lines.append(f"- {interval['start_seconds']:.1f}-{interval['end_seconds']:.1f} s: {interval['state']}")
    lines+=['','## Marker-to-SLAM scale checks','', '```json',json.dumps(mapping,indent=2),'```','',
            '## Provisional launch reference','', '```json',json.dumps(home_candidate,indent=2),'```','',
            '## Limits','']+['- '+s for s in report['limitations']]
    (a.output/'report.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({k:report[k] for k in ['marker_detections','usable_pose_frames','marker_scaled_slam','tof_samples','tof_positive_samples','grounded_home_reference_saved']},indent=2),flush=True)

if __name__=='__main__':main()
