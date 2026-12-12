"""Deterministic command arbitration. No ROS, models, sockets or drone imports.

This prototype gates forward input; it cannot certify clearance around a drone.
Unvalidated monocular depth is never treated as a measured metre distance.
"""
import math
try:
    from step_scan import StepScan
except ImportError:
    from ros.step_scan import StepScan

CLEARANCE_M=0.9144
STOP_MARGIN_M=0.25
INPUT_TTL=.35
OBS_TTL=.75

def finite(value):return type(value) in (int,float) and math.isfinite(value)
def fresh(stamp_ns,now,ttl):
    return finite(stamp_ns) and -.1 <= now-stamp_ns/1e9 <= ttl

class SupervisorPolicy:
    def __init__(self):
        self.inputs={};self.observation={};self.driver={};self.pending_actions=[]
        self.paused=False;self.autonomy=False;self.source='planner'
        self.reason='Autonomy off — manual control only'
        self.forward_latched=False;self.range_blocked=True
        self.forward_cause=''
        self.last_human_ns=0;self.last_settings_ns=0
        self.step=StepScan()

    def accept(self,source,data,now):
        if source not in {'manual','planner','scan'} or not isinstance(data,dict):return False
        rc=data.get('rc');actions=data.get('actions',[])
        if (data.get('dry_run') is not False or not fresh(data.get('sent_stamp_ns'),now,INPUT_TTL)
                or not isinstance(rc,list) or len(rc)!=4
                or any(type(v) is not int or abs(v)>35 for v in rc)
                or not isinstance(actions,list) or any(not isinstance(a,str) for a in actions)):
            return False
        previous=self.inputs.get(source,{})
        if data['sent_stamp_ns']<=previous.get('sent_stamp_ns',0):return False
        item=dict(data);item['rc']=list(rc)
        item['actions']=[a for a in actions if a in {'stop','land','toggle_flight'}] if source=='manual' else []
        self.inputs[source]=item
        if source=='manual':self.pending_actions.extend((a,item['sent_stamp_ns']) for a in item['actions'])
        # Latch at receipt time, even if a later neutral heartbeat arrives before
        # the next supervisor tick. Never allow an old autonomous command back in.
        if source=='manual' and (any(rc) or item['actions'] or item.get('manual_override') is True):
            self.last_human_ns=max(self.last_human_ns,item['sent_stamp_ns'])
            self.autonomy=False;self.reason='Human override — autonomy needs explicit resume'
        return True

    def dashboard_ready(self,now):
        m=self.inputs.get('manual',{})
        return fresh(m.get('sent_stamp_ns'),now,INPUT_TTL) and m.get('input_fresh') is True

    def driver_airborne(self,now):
        d=self.driver
        return fresh(d.get('stamp_ns'),now,1.) and (d.get('phase')=='airborne' or (d.get('simulation') is True and d.get('phase')=='airborne_simulated'))

    def front_reason(self,now):
        o=self.observation
        if not fresh(o.get('stamp_ns'),now,OBS_TTL):return 'Avoidance observation missing or stale'
        if not fresh(o.get('camera_stamp_ns'),now,OBS_TTL):return 'Camera missing or stale'
        if not fresh(o.get('objects_stamp_ns'),now,OBS_TTL):return 'Object/person detector missing or stale'
        if o.get('person_in_corridor') is True:return 'Person in forward corridor'
        if not fresh(o.get('depth_stamp_ns'),now,OBS_TTL):return 'Depth missing or stale'
        if o.get('range_validated') is not True:return 'Distance not validated — model depth cannot establish three-foot clearance'
        distance=o.get('front_distance_m')
        if not finite(distance) or distance<=0 or not finite(o.get('coverage')) or o['coverage']<.95:return 'Insufficient forward depth coverage'
        threshold=CLEARANCE_M+STOP_MARGIN_M
        if distance<=threshold:self.range_blocked=True
        elif distance>threshold+.1:self.range_blocked=False
        if self.range_blocked:return 'Obstacle within forward stopping zone'
        return None

    def auto_reason(self,now):
        if self.step.enabled:return 'Manual step mode selected — autonomy unavailable'
        if self.paused:return 'Avoidance paused — autonomy unavailable'
        if not self.dashboard_ready(now):return 'Dashboard controls must be active and focused'
        if not self.driver_airborne(now):return 'Fresh airborne driver status required'
        if self.driver.get('descent_assist') is True or self.driver.get('mode')=='descent':return 'Driver descent assistance active — autonomy unavailable'
        if not finite(self.driver.get('battery')) or self.driver['battery']<=40:return 'Battery at/below 40% or unavailable — stop autonomy; manual return and landing required'
        why=self.front_reason(now)
        if why:return why
        o=self.observation
        if o.get('tracking')!='Tracking' or not fresh(o.get('tracking_stamp_ns'),now,1.5):return 'SLAM tracking missing, lost or stale'
        intent=self.inputs.get(self.source,{})
        if intent.get('preview_only') is True or intent.get('motion_authorized') is False:return 'Planner is preview-only — motion not authorized'
        if not fresh(intent.get('sent_stamp_ns'),now,INPUT_TTL) or intent.get('input_fresh') is not True:return 'Selected autonomy input missing or stale'
        if intent['sent_stamp_ns']<=self.last_human_ns:return 'Autonomy input predates human takeover — new plan required'
        return None

    def settings(self,data,now):
        if not isinstance(data,dict) or not fresh(data.get('sent_stamp_ns'),now,INPUT_TTL):return False
        if data['sent_stamp_ns']<=self.last_settings_ns:return False
        self.last_settings_ns=data['sent_stamp_ns']
        if type(data.get('avoidance_paused')) is bool:
            self.paused=data['avoidance_paused'];self.autonomy=False
            self.forward_latched=True
            self.forward_cause='Avoidance setting changed'
            self.reason='Avoidance PAUSED — manual only; release forward input' if self.paused else 'Avoidance active — autonomy remains off'
            if self.paused:self.step.configure(False,now)
        if type(data.get('step_mode')) is bool:
            if data['step_mode'] and self.step.experimental:
                self.reason='Stop experimental test before selecting strict mode';return False
            self.autonomy=False;self.paused=False;self.forward_latched=True
            self.forward_cause='Step mode changed — release forward'
            self.step.configure(data['step_mode'],now)
            if data['step_mode']:self.pending_actions=[(a,s) for a,s in self.pending_actions if a!='stop' or s>=data['sent_stamp_ns']]
        if type(data.get('step_experiment')) is bool:
            self.autonomy=False
            if data['step_experiment'] and (not self.dashboard_ready(now) or not self.driver_airborne(now)
                or any(self.inputs.get('manual',{}).get('rc',[]))
                or any(a in {'land','toggle_flight'} for a,s in self.pending_actions)
                or not finite(self.driver.get('battery')) or self.driver['battery']<=40):
                self.step.configure(False,now)
                self.reason='Experimental steps require active neutral controls, fresh airborne status and battery above 40%'
                return False
            self.paused=False;self.forward_latched=True;self.forward_cause='Experimental step setting changed — release forward'
            self.step.configure(data['step_experiment'],now,experimental=data['step_experiment'])
            if data['step_experiment']:self.pending_actions=[(a,s) for a,s in self.pending_actions if a!='stop' or s>=data['sent_stamp_ns']]
        if data.get('autonomy')=='stop':self.autonomy=False;self.reason='Autonomy stopped by operator'
        elif data.get('autonomy')=='resume':
            if data['sent_stamp_ns']<=self.last_human_ns:
                self.autonomy=False;self.reason='Resume request predates human takeover';return False
            if data.get('source') not in {'planner','scan'}:return False
            self.source=data['source']
            # Cannot resume while the human is still commanding movement.
            m=self.inputs.get('manual',{})
            why='Release manual controls before resuming autonomy' if any(m.get('rc',[])) or m.get('manual_override') is True else self.auto_reason(now)
            self.autonomy=why is None
            self.reason=why or 'Autonomy enabled by operator'
        return True

    def tick(self,now):
        m=self.inputs.get('manual',{})
        manual_fresh=fresh(m.get('sent_stamp_ns'),now,INPUT_TTL)
        actions=[a for a,stamp in self.pending_actions if fresh(stamp,now,INPUT_TTL)]
        self.pending_actions.clear()
        # Consume action edges. Heartbeats cannot repeat arming/landing requests.
        m['actions']=[]
        ready=self.dashboard_ready(now)
        human=ready and (any(m.get('rc',[])) or m.get('manual_override') is True)
        selected='manual';rc=list(m.get('rc',[0]*4)) if ready else [0]*4
        reason=self.reason;blocked=False
        if 'land' in actions:
            actions=['land'];rc=[0]*4;self.autonomy=False;reason='Manual landing — forward input suppressed'
        elif 'stop' in actions:
            actions=['stop'];rc=[0]*4;self.autonomy=False;reason='Manual stop — autonomy remains off'
        elif 'toggle_flight' in actions:
            actions=['toggle_flight'] if ready and not any(m.get('rc',[0]*4)) else [];rc=[0]*4;self.autonomy=False
            reason='Manual motor-arm request' if actions else 'Arming blocked — dashboard inactive'
        elif human:
            self.autonomy=False;reason='Human override — autonomy needs explicit resume'
        elif self.autonomy:
            why=self.auto_reason(now)
            if why:
                self.autonomy=False;rc=[0]*4;reason=why+' — autonomy stopped; resume required'
            else:
                selected=self.source;rc=list(self.inputs[self.source]['rc']);reason='Supervised autonomy input'
                # Only forward and slow yaw have camera coverage in this first
                # prototype. No blind sideways/reverse/vertical autonomy.
                if rc[0] or rc[1]<0 or rc[2]:
                    rc=[0]*4;self.autonomy=False;reason='Autonomy direction lacks verified clearance';blocked=True
                else:rc=[0,min(rc[1],10),0,max(-10,min(10,rc[3]))]
        else:rc=[0]*4

        if selected=='manual' and (not ready or m.get('rc',[0]*4)[1]<=0):self.forward_latched=False
        step_active=self.step.enabled and selected=='manual'
        if step_active:
            requested_forward=rc[1]>0
            if self.step.experimental and (not self.driver_airborne(now) or not finite(self.driver.get('battery')) or self.driver['battery']<=40):
                battery=self.driver.get('battery')
                why=(f'Battery reserve reached ({battery:g}%) — step test stopped at 40%; land and recharge' if finite(battery) and battery<=40
                     else 'Airborne status or battery unavailable — step test stopped; fresh status and OFF/ON required')
                self.step.abort(now,why);rc[1]=min(rc[1],0)
            rc=self.step.apply(rc,self.observation,now,ready,self.driver_airborne(now),self.paused,bool(actions))
            if any(a in {'land','toggle_flight'} for a in actions):self.step.configure(False,now)
            if requested_forward and rc[1]==0:blocked=True
            if not actions:reason=self.step.reason
        if rc[1]>0 and not step_active:
            was_latched=self.forward_latched and selected=='manual'
            why='Release and reapply forward input after a stop: '+self.forward_cause if was_latched else None
            if not why and not self.paused:why=self.front_reason(now)
            if why:
                rc[1]=0;blocked=True;reason=why
                if selected=='manual':
                    if not was_latched:self.forward_cause=why
                    self.forward_latched=True
                else:self.autonomy=False
            elif not self.paused:rc[1]=min(rc[1],10)
        if selected!='manual' and self.paused:rc=[0]*4;self.autonomy=False
        mode=m.get('mode','slow') if selected=='manual' else 'slow'
        if mode not in {'slow','normal','fast','descent'}:mode='slow'
        if not self.paused and mode=='fast':mode='normal'
        output={'dry_run':False,'supervised':True,'rc':rc,'mode':mode,'input_fresh':ready,
                'sent_stamp_ns':int(now*1e9),'actions':actions,
                'launch_surface':m.get('launch_surface','ground'),'table_height_cm':m.get('table_height_cm')}
        status={'stamp_ns':int(now*1e9),'avoidance_paused':self.paused,'autonomy_enabled':self.autonomy,
                'autonomy_source':self.source,'selected_input':selected,'reason':reason,'forward_blocked':blocked,
                'commanded_rc':rc,'target_clearance_m':CLEARANCE_M,'stop_margin_m':STOP_MARGIN_M,
                'scope':'Forward camera corridor only; other directions are not protected. Landing is manual.',
                'range_validated':self.observation.get('range_validated') is True}
        status['forward_readiness_reason']=None if self.paused else self.front_reason(now)
        status['last_forward_stop_reason']=self.forward_cause or None
        status['step_scan']=self.step.status()
        status['tracking_health']=self.observation.get('tracking_health',{})
        if step_active:status['forward_readiness_reason']=self.step.reason
        return output,status
