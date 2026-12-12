"""Deduplicate native MVO records without refreshing old measurement timestamps."""
import math
try:
    from telemetry_units import metric_log
except ImportError:
    from ros.telemetry_units import metric_log

class MotionSamples:
    def __init__(self):
        self.motion={};self.key=None;self.source_time=None;self.duplicates=0;self.rejected=0
    def update(self,sample):
        try:
            raw=sample['data'];mvo=raw['mvo'];received=sample['received_stamp_ns']
            source=mvo['recv_time'];raw_time=raw['recv_time']
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in [received,source,raw_time]):raise ValueError('Invalid clock')
            key=(mvo.get('count'),source)
            if key==self.key:self.duplicates+=1;return False
            if self.source_time is not None and source<=self.source_time:self.rejected+=1;return False
            converted=metric_log(raw);point=converted.get('position_native_m');speed=converted.get('velocity_native_m_s')
            if point is None or speed is None:raise ValueError('Missing MVO position/velocity')
            stamp=int(received-max(0.,raw_time-source)*1e9)
            if stamp<=self.motion.get('pose_stamp_ns',0):self.rejected+=1;return False
            self.motion={'position_m':point,'pose_stamp_ns':stamp,'pose_frame':'tello_native_local_unaligned',
                         'position_validated':False,'speed_m_s':math.sqrt(sum(v*v for v in speed))}
            self.key=key;self.source_time=source;return True
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError):
            self.rejected+=1;return False
