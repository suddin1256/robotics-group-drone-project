import unittest
from ros.step_scan import StepScan
from ros.safety_policy import SupervisorPolicy

def observation(now,x=0.,**changes):
    data={'stamp_ns':int(now*1e9),'camera_stamp_ns':int(now*1e9),'objects_stamp_ns':int(now*1e9),
          'depth_stamp_ns':int((now-2)*1e9),'position_validated':True,'range_validated':True,
          'pose_stamp_ns':int(now*1e9),'pose_frame':'mock_fixed','position_m':[x,0.,0.],
          'speed_m_s':0.,'coverage':1.,'front_distance_m':2.,'person_in_corridor':False,
          'tracking_health':{'ready':True,'reason':'Visual tracking stable'}}
    data.update(changes);return data

class StepTests(unittest.TestCase):
    def experimental_ready(self,speed=0.):
        step=StepScan();step.configure(True,100,experimental=True)
        for i in range(61):
            now=100+i*.1
            step.apply([0]*4,observation(now,range_validated=False,position_validated=False,speed_m_s=speed),now,True,True)
        self.assertEqual(step.phase,'ready');return step
    def ready(self):
        step=StepScan();step.configure(True,100)
        step.apply([0]*4,observation(103),103,True,True)
        self.assertEqual(step.apply([0]*4,observation(106),106,True,True),[0]*4)
        self.assertEqual(step.phase,'ready');return step
    def moving(self):
        step=self.ready()
        self.assertEqual(step.apply([0,20,0,0],observation(106.1),106.1,True,True),[0,10,0,0]);return step
    def test_wait_for_three_seconds_and_post_settle_capture_not_just_completion(self):
        step=StepScan();step.configure(True,100)
        for now in [101,103,104.9]:
            self.assertEqual(step.apply([0]*4,observation(now),now,True,True),[0]*4)
            self.assertNotEqual(step.phase,'ready')
        step.apply([0]*4,observation(106),106,True,True);self.assertEqual(step.phase,'ready')
    def test_unvalidated_range_and_pose_never_start(self):
        for flag in ['range_validated','position_validated']:
            step=self.ready();out=step.apply([0,20,0,0],observation(106.1,**{flag:False}),106.1,True,True)
            self.assertEqual(out,[0]*4);self.assertNotEqual(step.phase,'moving')
    def test_four_foot_scan_plus_margin(self):
        step=self.ready()
        out=step.apply([0,20,0,0],observation(106.1,front_distance_m=1.2192),106.1,True,True)
        self.assertEqual(out,[0]*4);self.assertIn('four feet',step.reason)
    def test_completed_step_repeats_only_after_post_stop_scan(self):
        step=self.moving()
        for now,x in [(106.2,.2),(106.3,.4)]:
            self.assertEqual(step.apply([0,20,0,0],observation(now,x),now,True,True)[1],10)
        self.assertEqual(step.apply([0,20,0,0],observation(106.4,.47),106.4,True,True),[0]*4)
        self.assertEqual(step.phase,'rescan');self.assertAlmostEqual(step.travel,.47)
        self.assertEqual(step.apply([0,20,0,0],observation(108,.47),108,True,True),[0]*4)
        self.assertEqual(step.apply([0,20,0,0],observation(112,.47),112,True,True)[1],10)

    def test_position_noise_does_not_accumulate_into_step_distance(self):
        step=self.moving()
        for i in range(1,21):
            now=106.1+i*.1
            step.apply([0,20,0,0],observation(now,.03 if i%2 else 0.),now,True,True)
        self.assertEqual(step.phase,'moving');self.assertAlmostEqual(step.travel,0.)
    def test_fault_does_not_repeat_with_forward_held(self):
        step=self.moving()
        step.apply([0,20,0,0],observation(106.2,person_in_corridor=True),106.2,True,True)
        self.assertTrue(step.release_required)
        self.assertEqual(step.apply([0,20,0,0],observation(112),112,True,True),[0]*4)

    def test_person_stale_pose_detector_frame_change_and_jump_stop(self):
        cases=[{'person_in_corridor':True},{'pose_stamp_ns':int(105*1e9)},
               {'objects_stamp_ns':int(105*1e9)},{'pose_frame':'changed'},
               {'position_m':[2.,0,0]},{'range_validated':False}]
        for changes in cases:
            step=self.moving();self.assertEqual(step.apply([0,20,0,0],observation(106.2,**changes),106.2,True,True),[0]*4)
            self.assertEqual(step.phase,'rescan')
    def test_visual_loss_stops_step_and_cannot_resume_held_forward(self):
        step=self.moving()
        out=step.apply([0,20,0,0],observation(106.2,tracking_health={'ready':False,'reason':'Visual pose stale'}),106.2,True,True)
        self.assertEqual(out,[0]*4);self.assertTrue(step.release_required)
        self.assertEqual(step.apply([0,20,0,0],observation(112),112,True,True),[0]*4)
        self.assertEqual(step.reason,'Scan accepted — hold forward for a bounded step; completed steps repeat after rescan')
    def test_release_focus_grounded_and_timer_stop(self):
        for rc,ready,airborne,now in [([0]*4,True,True,106.2),([0,20,0,0],False,True,106.2),([0,20,0,0],True,False,106.2),([0,20,0,0],True,True,116.2)]:
            step=self.moving();self.assertEqual(step.apply(rc,observation(now),now,ready,airborne),[0]*4)
    def test_backward_and_other_manual_axes_cancel_without_blocking_recovery(self):
        step=self.moving();self.assertEqual(step.apply([10,20,0,0],observation(106.2),106.2,True,True),[10,0,0,0])
        step=self.moving();self.assertEqual(step.apply([0,-10,0,0],observation(106.2),106.2,True,True),[0,-10,0,0])
    def test_speed_restarts_settling(self):
        step=self.ready();step.apply([0]*4,observation(106.1,speed_m_s=.1),106.1,True,True)
        step.apply([0]*4,observation(108),108,True,True);self.assertEqual(step.phase,'rescan')
    def test_experimental_opt_in_permits_estimates_without_relabelling_them(self):
        step=self.experimental_ready()
        data=lambda now,x=0:observation(now,x,range_validated=False,position_validated=False)
        out=step.apply([0,20,0,0],data(106.1),106.1,True,True)
        self.assertEqual(out,[0,10,0,0]);self.assertFalse(data(106.1)['range_validated'])
        self.assertTrue(step.status()['experimental_estimates'])
        step.apply([0,20,0,0],data(106.2,.2),106.2,True,True)
        step.apply([0,20,0,0],data(106.3,.4),106.3,True,True)
        self.assertEqual(step.apply([0,20,0,0],data(106.4,.47),106.4,True,True),[0]*4)
    def test_experimental_still_checks_people_stale_pose_and_clearance(self):
        for change in [{'person_in_corridor':True},{'front_distance_m':.5},{'pose_stamp_ns':100_000_000_000}]:
            step=self.experimental_ready()
            out=step.apply([0,20,0,0],observation(106.1,range_validated=False,position_validated=False,**change),106.1,True,True)
            self.assertEqual(out,[0]*4)
    def test_experimental_one_second_person_limit_and_positive_person_stop(self):
        step=self.experimental_ready()
        out=step.apply([0,20,0,0],observation(106.1,objects_stamp_ns=105_200_000_000),106.1,True,True)
        self.assertEqual(out,[0,10,0,0])
        self.assertEqual(step.apply([0,20,0,0],observation(106.2,objects_stamp_ns=105_100_000_000),106.2,True,True),[0]*4)
        step=self.experimental_ready()
        self.assertEqual(step.apply([0,20,0,0],observation(106.1,person_in_corridor=True),106.1,True,True),[0]*4)
    def test_small_hover_corrections_settle_but_real_drift_and_pose_gap_reset(self):
        step=self.experimental_ready(speed=.08)
        step.apply([0]*4,observation(106.1,.15,speed_m_s=.08),106.1,True,True)
        self.assertEqual(step.phase,'rescan');self.assertAlmostEqual(step.stop_time,106.1)
        step=self.experimental_ready()
        step.apply([0]*4,observation(107),107,True,True)
        self.assertEqual(step.phase,'rescan');self.assertEqual(step.stop_time,107)
    def test_experimental_expires_and_is_not_persisted(self):
        step=StepScan();step.configure(True,100,experimental=True)
        self.assertEqual(step.apply([0,20,0,0],observation(221),221,True,True),[0]*4)
        self.assertFalse(step.experimental);self.assertFalse(StepScan().experimental)
    def test_experimental_requires_fresh_manual_airborne_and_battery(self):
        p=SupervisorPolicy()
        self.assertFalse(p.settings({'sent_stamp_ns':100_000_000_000,'step_experiment':True},100))
        self.assertFalse(p.step.experimental)
    def test_battery_cutoff_latches_step_instead_of_falling_back_to_continuous(self):
        p=SupervisorPolicy();p.step=self.experimental_ready();p.driver={'stamp_ns':106_100_000_000,'phase':'airborne','battery':40}
        p.observation=observation(106.1,range_validated=False,position_validated=False)
        def request(now):
            p.accept('manual',{'dry_run':False,'sent_stamp_ns':int(now*1e9),'input_fresh':True,'rc':[0,20,0,0],'actions':[]},now)
            return p.tick(now)
        out,status=request(106.1);self.assertEqual(out['rc'][1],0)
        self.assertTrue(p.step.enabled);self.assertEqual(p.step.phase,'blocked');self.assertTrue(status['step_scan']['needs_reenable'])
        self.assertIn('40%',status['reason'])
        p.driver.update(stamp_ns=106_200_000_000,battery=90);p.observation=observation(106.2)
        out,status=request(106.2);self.assertEqual(out['rc'][1],0);self.assertIn('Battery reserve',status['reason'])
        p.step.configure(False,106.3);p.step.configure(True,106.4,experimental=True)
        self.assertIsNone(p.step.blocked_reason);self.assertTrue(p.step.experimental)
    def test_hover_stop_keeps_step_test_selected(self):
        p=SupervisorPolicy();p.step=self.experimental_ready();p.observation=observation(106.1)
        p.driver={'stamp_ns':106_100_000_000,'phase':'airborne','battery':90}
        p.accept('manual',{'dry_run':False,'sent_stamp_ns':106_100_000_000,'input_fresh':True,'rc':[0]*4,'actions':['stop']},106.1)
        out,status=p.tick(106.1);self.assertEqual(out['actions'],['stop']);self.assertTrue(p.step.experimental);self.assertEqual(p.step.phase,'rescan')
    def test_preceding_ui_stop_does_not_cancel_opt_in_but_land_does(self):
        p=SupervisorPolicy();p.driver={'stamp_ns':100_000_000_000,'phase':'airborne','battery':90}
        p.accept('manual',{'dry_run':False,'sent_stamp_ns':100_000_000_000,'input_fresh':True,'rc':[0]*4,'actions':['stop']},100)
        self.assertTrue(p.settings({'sent_stamp_ns':100_010_000_000,'step_experiment':True},100.01))
        p.observation=observation(100.02);p.tick(100.02);self.assertTrue(p.step.experimental)
        p.accept('manual',{'dry_run':False,'sent_stamp_ns':100_030_000_000,'input_fresh':True,'rc':[0]*4,'actions':['land']},100.03)
        out,_=p.tick(100.03);self.assertEqual(out['actions'],['land']);self.assertFalse(p.step.enabled)
    def test_supervisor_routes_manual_step_and_keeps_land_priority(self):
        p=SupervisorPolicy();p.settings({'sent_stamp_ns':100_000_000_000,'step_mode':True},100)
        def tick(now,forward=0,actions=None):
            p.observation=observation(now);p.driver={'stamp_ns':int(now*1e9),'phase':'airborne','battery':90}
            p.accept('manual',{'dry_run':False,'sent_stamp_ns':int(now*1e9),'input_fresh':True,'rc':[0,forward,0,0],'actions':actions or []},now)
            return p.tick(now)
        tick(103);tick(106)
        out,status=tick(106.1,20);self.assertEqual(out['rc'],[0,10,0,0]);self.assertEqual(status['step_scan']['phase'],'moving')
        out,_=tick(106.2,20,['land']);self.assertEqual(out['actions'],['land']);self.assertEqual(out['rc'],[0]*4)

if __name__=='__main__':unittest.main()
