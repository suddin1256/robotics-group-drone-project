"""Heuristic live SLAM interlock; telemetry never substitutes for visual lock."""
import math


class TrackingHealth:
    def __init__(self):
        self.origin=None;self.last_stamp=0.;self.good_since=None
        self.baseline=0.;self.good_frames=0

    def update(self,slam,observation,now):
        stamp=observation.get('source_stamp',0)
        origin=observation.get('map_origin')
        features=observation.get('features',[])
        count=len(features) if isinstance(features,list) else 0
        why=None
        if not isinstance(stamp,(float,int)) or not math.isfinite(stamp) or not -.1<=now-stamp<=.75:
            why='Visual pose stale — stop and wait for landmarks'
        elif slam.get('state')!='Tracking':why='SLAM not tracking — stop and wait for landmarks'
        elif count<20:why='Too few matched landmarks — hold still'
        elif self.baseline>=60 and count<self.baseline*.35:why='Matched landmarks dropped sharply — hold still'
        changed=self.origin is not None and origin!=self.origin
        if changed:why='SLAM coordinate frame reset — release forward and reacquire'
        if stamp<self.last_stamp:why='Visual timestamp moved backward'
        is_new=stamp>self.last_stamp
        if is_new:
            self.last_stamp=stamp
            self.baseline=count if self.origin!=origin else .9*self.baseline+.1*count
            self.origin=origin
        if why:
            self.good_since=None;self.good_frames=0
            return {'state':'weak','ready':False,'reason':why,'matched_landmarks':count,'source_stamp':stamp,'map_origin':origin}
        if self.good_since is None:self.good_since=now
        if is_new:self.good_frames+=1
        ready=now-self.good_since>=2. and self.good_frames>=4
        return {'state':'ready' if ready else 'recovering','ready':ready,
                'reason':'Visual tracking stable' if ready else 'Reacquiring: need two seconds and four fresh tracked frames',
                'matched_landmarks':count,'source_stamp':stamp,'map_origin':origin,
                'stable_seconds':max(0.,now-self.good_since),'fresh_frames':self.good_frames}
