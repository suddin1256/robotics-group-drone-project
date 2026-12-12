import struct
import unittest
from ros.surface_monitor import tof_records,SurfaceMonitor,metric_surface_change,range_geometry


class SurfaceTests(unittest.TestCase):
    def test_inverted_attitude_never_means_downward_clearance(self):
        sample={'data':{'recv_time':10.,'imu':{'recv_time':10.,'q0':0.,'q1':1.,'q2':0.,'q3':0.}}}
        result=range_geometry(sample)
        self.assertAlmostEqual(result['tilt_estimate_deg'],180.)
        self.assertFalse(result['downward_geometry_usable_for_testing'])
        sample['data']['imu'].update(q0=1.,q1=0.)
        self.assertTrue(range_geometry(sample)['downward_geometry_usable_for_testing'])
        sample['data']['imu']['recv_time']=9.
        self.assertFalse(range_geometry(sample)['downward_geometry_usable_for_testing'])
    def test_saved_unknown_record_payload_can_be_decoded(self):
        sample={'received_stamp_ns':100,'data':{'records':[{'record_id':16,'tick':10,'payload':{'hex':struct.pack('<hBB',750,1,4).hex()}}]}}
        result=list(tof_records(sample))[0]
        self.assertEqual(result['distance_raw'],750);self.assertIsNone(result['range_m']);self.assertFalse(result['raw_unit_verified'])
    def test_invalid_return_is_not_distance(self):
        sample={'received_stamp_ns':100,'data':{'records':[{'record_id':16,'tick':10,'distance':-1,'flag':0,'counter':3}]}}
        self.assertFalse(list(tof_records(sample))[0]['measurement_valid'])
    def test_duplicate_and_invalid_return_do_not_create_surface_events(self):
        monitor=SurfaceMonitor();r={'stamp_ns':100_000_000_000,'tick':1,'counter':1,'distance_raw':500,'measurement_valid':True}
        self.assertEqual(monitor.update(r)['surface_state'],'unknown');self.assertIsNone(monitor.update(r))
        r.update(stamp_ns=100_200_000_000,tick=2,counter=2,distance_raw=-1,measurement_valid=False)
        self.assertEqual(monitor.update(r)['surface_state'],'unknown')
        r.update(stamp_ns=100_400_000_000,tick=3,counter=3,distance_raw=1000,measurement_valid=True)
        self.assertEqual(monitor.update(r)['surface_state'],'unknown')
    def test_raw_step_is_only_ambiguous_candidate(self):
        monitor=SurfaceMonitor()
        monitor.update({'stamp_ns':100_000_000_000,'tick':1,'counter':1,'distance_raw':500,'measurement_valid':True})
        result=monitor.update({'stamp_ns':100_200_000_000,'tick':2,'counter':2,'distance_raw':1000,'measurement_valid':True})
        self.assertEqual(result['surface_state'],'range_change_candidate');self.assertFalse(result['landing_authorized'])
    def test_climb_does_not_look_like_platform_drop(self):
        result=metric_surface_change(.5,1.,1.,1.5,range_validated=True,altitude_independent=True)
        self.assertEqual(result['state'],'no_large_surface_change')
    def test_surface_drop_requires_independent_altitude_and_valid_range(self):
        self.assertEqual(metric_surface_change(.5,1.,1.,1.)['state'],'unknown')
        result=metric_surface_change(.5,1.,1.,1.,range_validated=True,altitude_independent=True)
        self.assertEqual(result['state'],'surface_lower_candidate');self.assertFalse(result['landing_authorized'])
