"""Known-distance test collection. Results never unlock flight automatically."""
import math,time
import numpy as np

class DistanceTest:
    def __init__(self,request,now=None):
        expected=request.get('expected_m');count=request.get('samples',10)
        if type(expected) not in (int,float) or not math.isfinite(expected) or not .15<=expected<=6:raise ValueError('Measured distance must be between 0.15 and 6 metres')
        if type(count) is not int or not 5<=count<=30:raise ValueError('Choose 5–30 samples')
        self.id=request['id'];self.expected=expected;self.count=count;self.samples=[];self.seen=set();self.started=now if now is not None else time.time()
    def add(self,depth,stamp_ns,age,inference_seconds,input_size):
        # Stationary measurement may wait for slow inference. Require a newly
        # captured frame, not a queued/stale image; never reuse flight freshness.
        if (len(self.samples)>=self.count or stamp_ns in self.seen
            or stamp_ns/1e9<self.started or not math.isfinite(age) or not 0<=age<=30
            or not math.isfinite(inference_seconds) or inference_seconds<0
            or age-inference_seconds>.75):return False
        h,w=depth.shape;patch=depth[int(h*.45):int(h*.55),int(w*.45):int(w*.55)]
        good=np.isfinite(patch)&(patch>.05)&(patch<20)
        if not good.size or good.mean()<.95:return False
        prediction=float(np.median(patch[good]));self.seen.add(stamp_ns)
        self.samples.append({'stamp_ns':int(stamp_ns),'prediction_m':prediction,'error_m':prediction-self.expected,
                             'source_age_seconds':age,'inference_seconds':inference_seconds,'input_size':input_size})
        return True
    def report(self,now=None):
        now=time.time() if now is None else now;complete=len(self.samples)>=self.count;expired=now-self.started>180
        errors=[r['error_m'] for r in self.samples]
        return {'id':self.id,'state':'complete' if complete else 'timeout' if expired else 'collecting',
                'expected_m':self.expected,'count':len(self.samples),'requested':self.count,'samples':self.samples,
                'mean_error_m':float(np.mean(errors)) if errors else None,
                'worst_overestimate_m':max(0.,max(errors)) if errors else None,
                'mean_absolute_error_m':float(np.mean(np.abs(errors))) if errors else None,
                'inference_p95_seconds':float(np.quantile([r['inference_seconds'] for r in self.samples],.95)) if errors else None,
                'range_validated':False,'flight_authorized':False,
                'note':'Stationary test: fresh captures with up to 30 seconds processing age; hold the measured surface still. No automatic flight approval.'}
