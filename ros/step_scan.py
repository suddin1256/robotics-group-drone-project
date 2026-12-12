"""Manual hold-to-step experiment; estimated ranges are never labelled validated."""
import math
STEP_M=.6096
SCAN_CLEARANCE_M=1.2192
BRAKE_MARGIN_M=.15
POSE_TTL=.35
SCAN_MAX_AGE=4.
SETTLE_SECONDS=3.

def number(v):return type(v) in (int,float) and math.isfinite(v)
def fresh(stamp,now,age):return number(stamp) and -.1<=now-stamp/1e9<=age
def vector(p):return isinstance(p,list) and len(p)==3 and all(number(v) for v in p)

class StepScan:
    def __init__(self):
        self.enabled=False;self.phase='off';self.reason='Step mode off'
        self.stop_time=0.;self.release_required=True;self.start=None;self.previous=None
        self.frame=None;self.last_pose_stamp=0;self.travel=0.;self.started=0.;self.scan_stamp=0
        self.experimental=False;self.test_until=0.
        self.blocked_reason=None
        self.settle_anchor=None;self.settle_frame=None;self.settle_stamp=0;self.fast_since=None
    def abort(self,now,reason):
        self.reset(now,reason);self.experimental=False;self.phase='blocked';self.blocked_reason=reason
    def reset(self,now,reason):
        self.phase='rescan' if self.enabled else 'off';self.reason=reason
        self.stop_time=now;self.release_required=True;self.start=None;self.previous=None;self.travel=0.
        self.settle_anchor=None;self.settle_frame=None;self.settle_stamp=0;self.fast_since=None
    def person_ttl(self):return 1. if self.experimental else .75
    def settle(self,o,now):
        point=o['position_m'];stamp=o['pose_stamp_ns'];frame=o['pose_frame']
        if (self.settle_anchor is None or frame!=self.settle_frame or stamp<self.settle_stamp
            or stamp-self.settle_stamp>500_000_000 or math.dist(point,self.settle_anchor)>.10):
            self.stop_time=now;self.settle_anchor=point[:];self.settle_frame=frame
        self.settle_stamp=stamp
        if o['speed_m_s']>.15:
            if self.fast_since is None:self.fast_since=now
            if now-self.fast_since>=.5:self.stop_time=now;self.settle_anchor=point[:]
        else:self.fast_since=None
    def configure(self,enabled,now,experimental=False):
        self.blocked_reason=None
        self.experimental=enabled and experimental;self.test_until=now+120 if self.experimental else 0.
        self.enabled=enabled;self.reset(now,'Release forward, hold still and wait for a post-stop scan')
    def pose_reason(self,o,now):
        if not self.experimental and o.get('position_validated') is not True:return 'Movement tracking unvalidated — cannot enforce a two-foot step'
        if not fresh(o.get('pose_stamp_ns'),now,POSE_TTL):return 'Movement tracking missing or stale'
        if not vector(o.get('position_m')) or not isinstance(o.get('pose_frame'),str) or not o['pose_frame']:return 'Movement position/frame missing'
        if not number(o.get('speed_m_s')) or not 0<=o['speed_m_s']<=.5:return 'Movement speed unavailable or too high'
    def scan_reason(self,o,now):
        if now-self.stop_time<SETTLE_SECONDS:return 'Stopped — waiting three seconds for settling and rescan'
        for key in ['depth_stamp_ns','objects_stamp_ns']:
            if not fresh(o.get(key),now,SCAN_MAX_AGE) or o[key]/1e9<=self.stop_time+SETTLE_SECONDS:return 'Waiting for depth and person frames captured after settling'
        if o.get('person_in_corridor') is True:return 'Person in forward corridor'
        if not fresh(o.get('objects_stamp_ns'),now,self.person_ttl()):return 'Need a current person-detection frame before moving'
        if not self.experimental and o.get('range_validated') is not True:return 'Four-foot clearance unvalidated — model estimates cannot authorize a step'
        if not number(o.get('coverage')) or o['coverage']<.95:return 'Insufficient scan depth coverage'
        if not number(o.get('front_distance_m')) or o['front_distance_m']<SCAN_CLEARANCE_M+.25:return 'Need four feet of forward range plus stopping margin (estimated in experimental mode)'
        if o.get('speed_m_s',1)>(.15 if self.experimental else .05):return 'Hold still for the scan'
    def apply(self,rc,o,now,ready,airborne,paused=False,cancel=False):
        if not self.enabled:return rc
        if self.blocked_reason:
            self.reason=self.blocked_reason
            return [rc[0],min(rc[1],0),rc[2],rc[3]]
        if self.experimental and now>=self.test_until:
            self.abort(now,'Two-minute step test expired — cycle Object avoidance OFF/ON to restart')
            return [rc[0],min(rc[1],0),rc[2],rc[3]]
        if not ready or not airborne or paused or cancel or rc[0] or rc[2] or rc[3] or rc[1]<0:
            self.reset(now,'Step cancelled — manual intervention or flight/input state changed')
            return [rc[0],0 if rc[1]>0 else rc[1],rc[2],rc[3]]
        # Frame transport must remain live even while depth processes older frames.
        why=None
        if not fresh(o.get('stamp_ns'),now,.75) or not fresh(o.get('camera_stamp_ns'),now,.75):why='Camera/observation missing or stale'
        if not why:why=self.pose_reason(o,now)
        health=o.get('tracking_health',{})
        if not why and health.get('ready') is not True:why=health.get('reason','Waiting for visual tracking health')
        if self.phase=='moving':
            if not why and o.get('pose_frame')!=self.frame:why='Movement coordinate frame changed'
            if not why and o.get('person_in_corridor') is True:why='Person detected — step stopped'
            if not why and not fresh(o.get('objects_stamp_ns'),now,self.person_ttl()):why='Person detector stale — step stopped'
            if not why and not self.experimental and o.get('range_validated') is not True:why='Range validation lost — step stopped'
            if not why and o.get('depth_stamp_ns',0)>self.scan_stamp and (not number(o.get('front_distance_m')) or o['front_distance_m']<=.9144+.25):why='New depth reports obstacle or invalid range'
            if not why and now-self.started>10:why='Step time limit reached'
            if not why and o['pose_stamp_ns']<self.last_pose_stamp:why='Movement timestamp moved backward'
            if not why and o['pose_stamp_ns']>self.last_pose_stamp:
                point=o['position_m'];delta=math.dist(point,self.previous)
                if delta>.25:why='Movement tracking jumped — step stopped'
                else:
                    self.travel=math.dist(point[:2],self.start[:2]);self.previous=point[:];self.last_pose_stamp=o['pose_stamp_ns']
                    if abs(point[2]-self.start[2])>.15:why='Unexpected height change — step stopped'
            if not why and self.travel>=STEP_M-BRAKE_MARGIN_M:why='Step braking point reached — stop and rescan'
            if why or rc[1]<=0:
                completed=why=='Step braking point reached — stop and rescan'
                progress=self.travel;self.reset(now,why or 'Forward released — stop and rescan');self.travel=progress
                if completed and rc[1]>0:self.release_required=False
                return [0,0,0,0]
            return [0,min(rc[1],10),0,0]
        if rc[1]<=0:self.release_required=False
        if self.experimental:
            if why:self.stop_time=now;self.settle_anchor=None
            else:self.settle(o,now)
        elif number(o.get('speed_m_s')) and o['speed_m_s']>.05:self.stop_time=now
        if not why:why=self.scan_reason(o,now)
        if why:self.phase='rescan';self.reason=why;return [0,0,0,0]
        self.phase='ready';self.reason='Scan accepted — hold forward for a bounded step; completed steps repeat after rescan'
        if rc[1]>0 and not self.release_required:
            self.phase='moving';self.reason='Manual step running — release forward to stop'
            self.start=o['position_m'][:];self.previous=self.start[:];self.frame=o['pose_frame'];self.travel=0.
            self.last_pose_stamp=o['pose_stamp_ns'];self.scan_stamp=o['depth_stamp_ns'];self.started=now
            return [0,min(rc[1],10),0,0]
        return [0,0,0,0]
    def status(self):
        return {'enabled':self.enabled,'phase':self.phase,'reason':self.reason,'estimated_travel_m':self.travel,
                'experimental_estimates':self.experimental,'test_expires_at':self.test_until,
                'needs_reenable':self.blocked_reason is not None,
                'person_frame_limit_seconds':self.person_ttl(),
                'max_step_m':STEP_M,'braking_target_m':STEP_M-BRAKE_MARGIN_M,'required_scan_clearance_m':SCAN_CLEARANCE_M,
                'settle_seconds':SETTLE_SECONDS,'physical_stopping_distance_verified':False}
