"""Separate raw downward range from processed altitude; no flight authority."""
import math
import struct


def range_geometry(sample):
    """Native attitude check only; sensor extrinsics and range scale remain unverified."""
    unavailable={'downward_geometry_usable_for_testing':False,'tilt_estimate_deg':None,
                 'range_geometry_reason':'Fresh native attitude unavailable; do not interpret range as clearance below'}
    try:
        raw=sample['data'];imu=raw['imu']
        age=raw['recv_time']-imu['recv_time']
        if not 0<=age<=.25:return unavailable
        q=[imu['q'+str(i)] for i in range(4)]
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in q):return unavailable
        norm=math.sqrt(sum(v*v for v in q))
        if not .9<=norm<=1.1:return unavailable
        q=[v/norm for v in q];cosine=max(-1.,min(1.,1-2*(q[1]**2+q[2]**2)))
        tilt=math.degrees(math.acos(cosine));usable=tilt<=20
        return {'downward_geometry_usable_for_testing':usable,'tilt_estimate_deg':tilt,
                'range_geometry_reason':'Near-level native attitude; sensor alignment still unvalidated' if usable else 'Tilted/inverted: raw range is not clearance below the drone'}
    except (KeyError,TypeError,ValueError,OverflowError):return unavailable


def metric_surface_change(range_before,range_after,altitude_before,altitude_after,*,range_validated=False,altitude_independent=False):
    """Requires tilt-compensated vertical ranges and an independent up-positive altitude."""
    result={'state':'unknown','landing_authorized':False}
    values=[range_before,range_after,altitude_before,altitude_after]
    if not range_validated or not altitude_independent or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
        return dict(result,reason='Need validated vertical range and independently aligned altitude')
    if range_before<=0 or range_after<=0:return dict(result,reason='Invalid range')
    change=(altitude_after-altitude_before)-(range_after-range_before)
    return dict(result,state='surface_lower_candidate' if change<-.2 else 'surface_higher_candidate' if change>.2 else 'no_large_surface_change',
                surface_elevation_change_m=change,reason='Candidate only; requires persistence and visual confirmation')


def tof_records(sample):
    raw=sample.get('data',{});received=sample.get('received_stamp_ns',0)
    for record in raw.get('records',[]):
        if record.get('record_id')!=16:continue
        try:
            distance=record.get('distance');flag=record.get('flag');counter=record.get('counter')
            if distance is None:
                payload=bytes.fromhex(record['payload']['hex'])
                distance,flag,counter=struct.unpack_from('<hBB',payload)
            if any(type(x) is not int for x in [distance,flag,counter]):continue
            yield {'stamp_ns':received,'tick':record.get('tick'),'counter':counter,
                   'distance_raw':distance,'flag':flag,'source':'native log record 16',
                   'raw_unit_verified':False,'range_m':None,'measurement_valid':distance>0}
        except (KeyError,TypeError,ValueError,struct.error):continue


class SurfaceMonitor:
    def __init__(self):self.previous=None;self.last_key=None
    def update(self,reading,height_m=None,vertical_motion_m=None):
        result=dict(reading,reported_height_estimate_m=height_m,
                    surface_state='unknown',landing_authorized=False,
                    reason='Raw range units not validated; no platform classification')
        key=(reading.get('tick'),reading.get('counter'))
        if key==self.last_key:return None
        self.last_key=key
        previous=self.previous
        valid=reading.get('measurement_valid') is True
        if valid and previous:
            dt=(reading['stamp_ns']-previous['stamp_ns'])/1e9
            old=previous['distance_raw'];new=reading['distance_raw']
            if 0<dt<=.6 and abs(new-old)>max(20,.25*old):
                result.update(surface_state='range_change_candidate',raw_change=new-old,
                    direction='surface farther away or aircraft rising' if new>old else 'surface closer or aircraft descending',
                    reason='Large raw range change; platform edge, aircraft motion, tilt or sensor error are not distinguished')
        self.previous=reading if valid else None
        return result
