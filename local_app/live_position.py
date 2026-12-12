"""Read an actual tracked camera pose; never substitute a last keyframe or takeoff."""
import json
import math
import time
from pathlib import Path


def position(live, capture, room_map, choice='room', now=None):
    now=time.time() if now is None else now
    try:
        data=json.loads((Path(live)/'map.json').read_text())
        stamp=data['frame_timestamp']
        if data.get('state')!='Tracking' or not -.1<=now-stamp<=1.5:
            return {'state':'unavailable','reason':'Live SLAM lost or stale'}
        observation=json.loads((Path(live)/'observations'/f'{round(stamp*1e6)}.json').read_text())
        if observation['map_origin']!=data['map_origin'] or abs(observation['source_stamp']-stamp)>.00001:
            return {'state':'unavailable','reason':'Live pose frame changed'}
        matrix=observation['camera_to_world']
        if len(matrix)!=4 or any(len(row)!=4 for row in matrix):raise ValueError('Invalid pose')
        point=[matrix[i][3] for i in range(3)]
        if not all(math.isfinite(v) for row in matrix for v in row):raise ValueError('Invalid pose')
        if not capture or str(data['map_origin'])!=capture['origin']:
            return {'state':'unaligned','reason':'Current live map has no matching saved capture'}
        if choice=='room':
            match=next((s for s in room_map.get('sessions',[]) if s['map_id']==capture['id'] and s.get('aligned')),None)
            if match is None:return {'state':'unaligned','reason':'Live flight has not been aligned to this room'}
            t=match['transform'];scale=t['scale'];rotation=t['rotation'];translation=t['translation']
            if not math.isfinite(scale) or scale<=0:raise ValueError('Invalid alignment')
            point=[scale*sum(rotation[i][j]*point[j] for j in range(3))+translation[i] for i in range(3)]
        elif choice!=capture['id']:
            return {'state':'unaligned','reason':'Live flight uses a different capture frame'}
        if not all(math.isfinite(v) for v in point):raise ValueError('Invalid position')
        return {'state':'tracked','point':point,'source_stamp':stamp,'expires_at':stamp+1.5,
                'reason':'Live SLAM estimate · not navigation verified'}
    except (OSError,ValueError,KeyError,TypeError,IndexError,StopIteration):
        return {'state':'unavailable','reason':'Waiting for a fresh tracked camera pose'}
