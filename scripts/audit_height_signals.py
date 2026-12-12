"""Read separate recorded height/range channels. No calibration or flight writes."""
import collections
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'ros'),str(ROOT/'scripts')]
from surface_monitor import tof_records,SurfaceMonitor
from audit_return_home import inventory,stats


def main():
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from std_msgs.msg import String
    output=ROOT/'.local/audits/height-signals';output.mkdir(parents=True,exist_ok=True)
    bags,_,_=inventory(ROOT/'.local/room_app');results=[]
    for bag in bags:
        print('Height audit: '+bag.name,flush=True)
        try:
            reader=rosbag2_py.SequentialReader();storage='sqlite3' if list(bag.glob('*.db3')) else 'mcap'
            reader.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id=storage),rosbag2_py.ConverterOptions('cdr','cdr'))
            available={x.name:x.type for x in reader.get_all_topics_and_types()}
            reader.set_filter(rosbag2_py.StorageFilter(topics=[x for x in ['/tello/raw_log','/tello/telemetry','/tello/control_status'] if available.get(x)=='std_msgs/msg/String']))
            phase='unknown';height=None;rows=[];flags=collections.Counter();fields=collections.Counter();ratio=[];monitor=SurfaceMonitor();candidates=[]
            while reader.has_next():
                topic,payload,stamp=reader.read_next();d=json.loads(deserialize_message(payload,String).data)
                if topic=='/tello/control_status':phase=d.get('phase','unknown')
                elif topic=='/tello/telemetry':
                    state=d.get('state',{});height=state.get('height')
                    fields.update(k for k in state if any(s in k.lower() for s in ['height','tof','baro','pressure','range']))
                elif topic=='/tello/raw_log':
                    raw=d.get('data',{});z=raw.get('mvo',{}).get('pos_z')
                    for reading in tof_records(d):
                        flags[(reading['flag'],reading['distance_raw']>0)]+=1
                        rows.append([reading['stamp_ns']/1e9,reading['distance_raw'],reading['flag'],phase,height,z])
                        event=monitor.update(reading,None if height is None else height*.1,z)
                        if event and event['surface_state']=='range_change_candidate':candidates.append(event)
                        if phase=='airborne' and reading['distance_raw']>0 and type(height) in (int,float) and height>=3:
                            ratio.append(reading['distance_raw']/(height*.1))
            result={'bag':str(bag),'tof_samples':len(rows),'positive_tof_samples':sum(r[1]>0 for r in rows),
                'tof_raw':stats([r[1] for r in rows if r[1]>0]),
                'flags_and_positive_distance':{str(k):v for k,v in flags.items()},'reported_height_fields':dict(fields),
                'tof_raw_per_reported_height_m':stats(ratio),'surface_change_candidates':candidates,
                'rows':rows,'unit_verified':False,'landing_authorized':False}
        except Exception as error:result={'bag':str(bag),'error':str(error)}
        results.append(result);(output/'report.json').write_text(json.dumps(results,indent=2,allow_nan=False))
    lines=['# Separate height/range signal audit','',
        'Native log record 16 exposes a distinct ToF-labelled raw channel in the installed decoder. This is not an unfused reconstruction of reported altitude. Units and surface-change interpretation remain unvalidated.','',
        '| Recording | ToF samples | Positive | Raw distance median | Raw/height-m median | Change candidates |','|---|---:|---:|---:|---:|---:|']
    for r in results:lines.append(f"| {Path(r['bag']).name} | {r.get('tof_samples',0)} | {r.get('positive_tof_samples',0)} | {r.get('tof_raw',{}).get('p50','—')} | {r.get('tof_raw_per_reported_height_m',{}).get('p50','—')} | {len(r.get('surface_change_candidates',[]))} |")
    lines+=['','Neither the reported height nor MVO Z is an independent ground-truth altitude. A range increase can result from climbing, changing surface height, tilting or an invalid return. Unidentified binary records are not labelled as barometer measurements. Automatic platform detection and object landing remain disabled.']
    (output/'report.md').write_text('\n'.join(lines)+'\n')

if __name__=='__main__':main()
