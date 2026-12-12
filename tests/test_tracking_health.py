import unittest
from ros.tracking_health import TrackingHealth


def observation(stamp,origin=1.,count=100):
    return {'source_stamp':stamp,'map_origin':origin,'features':[[i,10,10] for i in range(count)]}


class TrackingHealthTests(unittest.TestCase):
    def locked(self):
        monitor=TrackingHealth()
        for i in range(6):result=monitor.update({'state':'Tracking'},observation(100+i*.5),100+i*.5)
        self.assertTrue(result['ready']);return monitor
    def test_recovery_requires_time_and_distinct_frames(self):
        monitor=TrackingHealth()
        for now in [100,100.2,100.4,100.6]:
            self.assertFalse(monitor.update({'state':'Tracking'},observation(100),now)['ready'])
        self.assertFalse(monitor.update({'state':'Tracking'},observation(100),102.1)['ready'])
        self.locked()
    def test_weak_features_loss_age_and_reset_clear_recovery(self):
        for slam,obs,now in [({'state':'Lost'},observation(103),103),
                             ({'state':'Tracking'},observation(103,count=10),103),
                             ({'state':'Tracking'},observation(103,count=25),103),
                             ({'state':'Tracking'},observation(102.5),104),
                             ({'state':'Tracking'},observation(103,origin=2.),103)]:
            monitor=self.locked();result=monitor.update(slam,obs,now)
            self.assertFalse(result['ready']);self.assertEqual(result['state'],'weak')
            self.assertIsNone(monitor.good_since)
    def test_backward_timestamp_cannot_recover(self):
        monitor=self.locked()
        self.assertFalse(monitor.update({'state':'Tracking'},observation(102.4),102.6)['ready'])
