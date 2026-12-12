import unittest
from ros.step_motion import MotionSamples

def sample(count=1,source=10.,raw_time=10.,received=100_000_000_000,x=0.):
    return {'received_stamp_ns':received,'data':{'recv_time':raw_time,'mvo':{'count':count,'recv_time':source,
           'pos_x':x,'pos_y':0.,'pos_z':0.,'vel_x':.8,'vel_y':0.,'vel_z':0.},'imu':{}}}

class MotionTests(unittest.TestCase):
    def test_duplicate_record_does_not_retimestamp_or_change_pose(self):
        reader=MotionSamples();self.assertTrue(reader.update(sample()));before=dict(reader.motion)
        self.assertFalse(reader.update(sample(raw_time=10.1,received=100_090_000_000,x=5.)))
        self.assertEqual(reader.motion,before);self.assertEqual(reader.duplicates,1)
    def test_out_of_order_source_and_host_timestamps_are_rejected(self):
        reader=MotionSamples();reader.update(sample())
        self.assertFalse(reader.update(sample(2,9.9,10.1,100_100_000_000)))
        self.assertFalse(reader.update(sample(2,10.1,10.1,99_999_000_000)))
        self.assertEqual(reader.motion['pose_stamp_ns'],100_000_000_000)
    def test_new_record_updates_once_and_preserves_unvalidated_flag(self):
        reader=MotionSamples();reader.update(sample())
        self.assertTrue(reader.update(sample(2,10.1,10.1,100_100_000_000,.01)))
        self.assertAlmostEqual(reader.motion['speed_m_s'],.08)
        self.assertEqual(reader.motion['position_m'],[.01,0,0]);self.assertFalse(reader.motion['position_validated'])
    def test_bad_input_cannot_refresh_a_good_measurement(self):
        reader=MotionSamples();reader.update(sample());before=dict(reader.motion)
        for bad in [{},None,sample(received=float('nan')),sample(source=None)]:self.assertFalse(reader.update(bad))
        self.assertEqual(reader.motion,before)

if __name__=='__main__':unittest.main()
