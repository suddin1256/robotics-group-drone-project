import importlib.util,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('safety_policy',ROOT/'ros/safety_policy.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
SupervisorPolicy=module.SupervisorPolicy

def command(now=100.,rc=None,actions=None,**extra):
    return dict(dry_run=False,input_fresh=True,sent_stamp_ns=int(now*1e9),rc=rc or [0]*4,actions=actions or [],**extra)
def observation(now=100.):
    return dict(stamp_ns=int(now*1e9),camera_stamp_ns=int(now*1e9),objects_stamp_ns=int(now*1e9),depth_stamp_ns=int(now*1e9),
                range_validated=True,front_distance_m=2.,coverage=1.,person_in_corridor=False,tracking='Tracking',tracking_stamp_ns=int(now*1e9))

class SupervisorTests(unittest.TestCase):
    def ready(self):
        p=SupervisorPolicy();p.observation=observation()
        p.driver={'phase':'airborne','stamp_ns':int(100*1e9),'battery':90}
        p.accept('manual',command(),100)
        p.accept('planner',command(rc=[0,20,0,0]),100)
        return p
    def arm(self,p,now=100.01,source='planner'):
        p.settings(dict(sent_stamp_ns=int(now*1e9),autonomy='resume',source=source),now)
        return p.tick(now)

    def test_default_and_autonomy_actions_cannot_arm(self):
        p=self.ready();self.assertFalse(p.autonomy)
        p.accept('planner',command(100.001,rc=[0,20,0,0],actions=['toggle_flight','land']),100.001)
        out,_=self.arm(p);self.assertEqual(out['actions'],[]);self.assertEqual(out['rc'],[0,10,0,0])

    def test_human_takes_over_and_neutral_does_not_resume(self):
        p=self.ready();out,_=self.arm(p);self.assertEqual(out['rc'][1],10)
        p.accept('manual',command(100.02,rc=[20,20,0,0]),100.02)
        out,status=p.tick(100.02);self.assertEqual(out['rc'],[20,10,0,0]);self.assertFalse(status['autonomy_enabled'])
        p.accept('manual',command(100.03),100.03)
        out,_=p.tick(100.03);self.assertEqual(out['rc'],[0]*4)
        # Even a fresh-looking plan produced before takeover cannot resume.
        self.arm(p,100.04);self.assertFalse(p.autonomy)
        p.accept('planner',command(100.05,rc=[0,10,0,0]),100.05)
        out,_=self.arm(p,100.06);self.assertEqual(out['rc'][1],10)

    def test_hold_button_neutral_is_a_takeover(self):
        p=self.ready();self.arm(p)
        p.accept('manual',command(100.02,manual_override=True),100.02)
        out,status=p.tick(100.02);self.assertFalse(status['autonomy_enabled']);self.assertEqual(out['rc'],[0]*4)

    def test_manual_action_not_lost_to_neutral_heartbeat(self):
        p=self.ready();self.arm(p)
        p.accept('manual',command(100.02,actions=['stop']),100.02)
        p.accept('manual',command(100.03),100.03)
        out,_=p.tick(100.04);self.assertEqual(out['actions'],['stop']);self.assertEqual(out['rc'],[0]*4)
        out,_=p.tick(100.05);self.assertEqual(out['actions'],[])

    def test_land_priority_and_disabled_controls(self):
        p=self.ready()
        p.accept('manual',command(100.02,rc=[0,20,0,0],actions=['toggle_flight','land','stop'],input_override=False),100.02)
        out,_=p.tick(100.02);self.assertEqual(out['actions'],['land']);self.assertEqual(out['rc'],[0]*4)
        p.accept('manual',{**command(100.03,actions=['land']),'input_fresh':False},100.03)
        out,_=p.tick(100.03);self.assertEqual(out['actions'],['land']);self.assertFalse(out['input_fresh'])

    def test_stale_inputs_and_unfocused_dashboard_stop(self):
        p=self.ready();self.arm(p)
        out,status=p.tick(100.4);self.assertEqual(out['rc'],[0]*4);self.assertFalse(out['input_fresh']);self.assertFalse(status['autonomy_enabled'])

    def test_pause_is_manual_only_and_resume_needs_new_request(self):
        p=self.ready();self.arm(p)
        p.settings({'sent_stamp_ns':100020000000,'avoidance_paused':True},100.02)
        p.tick(100.02) # neutral dashboard clears forward-release latch
        p.accept('manual',command(100.03,rc=[0,35,0,0],mode='fast'),100.03)
        out,status=p.tick(100.03);self.assertEqual(out['rc'][1],35);self.assertTrue(status['avoidance_paused']);self.assertFalse(status['autonomy_enabled'])
        self.arm(p,100.04);self.assertFalse(p.autonomy)
        p.settings({'sent_stamp_ns':100050000000,'avoidance_paused':False},100.05)
        out,_=p.tick(100.05);self.assertEqual(out['rc'][1],0)
        p.accept('manual',command(100.06),100.06);p.tick(100.06)
        p.accept('manual',command(100.07,rc=[0,20,0,0]),100.07)
        out,_=p.tick(100.07);self.assertEqual(out['rc'][1],10);self.assertFalse(p.autonomy)

    def test_missing_stale_relative_and_close_evidence_block_forward(self):
        cases=[{},dict(stamp_ns=98000000000),dict(camera_stamp_ns=98000000000),dict(objects_stamp_ns=98000000000),
               dict(depth_stamp_ns=98000000000),dict(range_validated=False),dict(front_distance_m=.6),
               dict(front_distance_m=float('nan')),dict(coverage=.8),dict(person_in_corridor=True)]
        for change in cases:
            with self.subTest(change=change):
                p=self.ready();p.observation={} if not change else {**observation(),**change}
                p.accept('manual',command(100.02,rc=[0,20,0,0]),100.02)
                out,status=p.tick(100.02);self.assertEqual(out['rc'][1],0);self.assertTrue(status['forward_blocked'])

    def test_stop_latches_until_manual_forward_released(self):
        p=self.ready();p.observation['person_in_corridor']=True
        p.accept('manual',command(100.02,rc=[0,20,0,0]),100.02);p.tick(100.02)
        p.observation['person_in_corridor']=False
        out,_=p.tick(100.03);self.assertEqual(out['rc'][1],0)
        p.accept('manual',command(100.04),100.04);p.tick(100.04)
        p.accept('manual',command(100.05,rc=[0,20,0,0]),100.05)
        out,_=p.tick(100.05);self.assertEqual(out['rc'][1],10)

    def test_hysteresis_and_no_horizontal_surface_exemption(self):
        p=self.ready();p.observation.update(front_distance_m=.8,surface='floor',landing_spot=True)
        self.assertIsNotNone(p.front_reason(100))
        p.observation['front_distance_m']=1.2;self.assertIsNotNone(p.front_reason(100))
        p.observation['front_distance_m']=1.3;self.assertIsNone(p.front_reason(100))

    def test_three_foot_buffer_and_forty_percent_reserve(self):
        p=self.ready();p.observation['front_distance_m']=.9144
        self.assertIsNotNone(p.front_reason(100))
        p.observation['front_distance_m']=2.
        p.driver['battery']=40
        self.arm(p);self.assertFalse(p.autonomy)
        p.driver['battery']=41
        self.arm(p,100.02);self.assertTrue(p.autonomy)

    def test_autonomy_tracking_loss_latches_off(self):
        p=self.ready();self.arm(p);p.observation['tracking']='Lost'
        out,status=p.tick(100.02);self.assertEqual(out['rc'],[0]*4);self.assertFalse(status['autonomy_enabled'])
        p.observation['tracking']='Tracking';out,_=p.tick(100.03);self.assertEqual(out['rc'],[0]*4)

    def test_no_blind_autonomy_axes(self):
        for rc in [[10,0,0,0],[0,-10,0,0],[0,0,10,0],[0,0,-10,0]]:
            p=self.ready();p.inputs['planner']['rc']=rc
            out,status=self.arm(p);self.assertEqual(out['rc'],[0]*4);self.assertFalse(status['autonomy_enabled'])

    def test_battery_and_driver_descent_block_autonomy(self):
        for change in [dict(battery=20),dict(battery=None),dict(descent_assist=True),dict(mode='descent')]:
            p=self.ready();p.driver.update(change);out,status=self.arm(p)
            self.assertFalse(status['autonomy_enabled']);self.assertEqual(out['rc'],[0]*4)

    def test_preview_planner_cannot_authorize_motion(self):
        p=self.ready();p.inputs['planner']['preview_only']=True
        out,status=self.arm(p);self.assertFalse(status['autonomy_enabled']);self.assertEqual(out['rc'],[0]*4)

    def test_manual_reverse_and_manual_landing_remain_available(self):
        p=self.ready();p.observation={}
        p.accept('manual',command(100.02,rc=[10,-20,0,0]),100.02)
        out,_=p.tick(100.02);self.assertEqual(out['rc'],[10,-20,0,0])

    def test_invalid_duplicate_and_old_commands_rejected(self):
        p=self.ready()
        for change in [dict(rc=[True,0,0,0]),dict(rc=[0,36,0,0]),dict(rc=[0,0]),dict(dry_run=True),dict(actions=[{}]),dict(sent_stamp_ns=98000000000)]:
            self.assertFalse(p.accept('manual',{**command(100.1),**change},100.1))
        self.assertFalse(p.accept('manual',command(),100.1))

    def test_late_resume_cannot_undo_a_newer_human_takeover(self):
        p=self.ready();self.arm(p)
        p.accept('manual',command(100.03,manual_override=True),100.03)
        p.accept('manual',command(100.04),100.04)
        self.assertFalse(p.settings(dict(sent_stamp_ns=100020000000,autonomy='resume',source='planner'),100.05))
        self.assertFalse(p.autonomy)

if __name__=='__main__':unittest.main()
