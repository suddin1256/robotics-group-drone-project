import unittest
import numpy as np
from vision.marker_recovery import MarkerRecovery


class MarkerRecoveryTests(unittest.TestCase):
    def marker(self,id=1,x=0):
        t=np.eye(4);t[:3,3]=[x,0,1]
        return {'id':id,'marker_to_camera':t.tolist(),'pose_usable_for_testing':True,'edge_px':80,'reprojection_rms_px':.3}
    def trained(self):
        tracker=MarkerRecovery()
        for i in range(12):tracker.learn(1,i*.1,[self.marker()],np.eye(4),np.eye(4),1.)
        return tracker
    def test_frozen_anchor_recovers_pose_without_slam(self):
        tracker=self.trained()
        for t in [2.,2.1,2.2]:r=tracker.locate(1,t,[self.marker(x=-.3)])
        self.assertEqual(r['state'],'estimate');self.assertAlmostEqual(r['distance_to_launch_camera_m'],.3)
        self.assertFalse(r['motion_authorized']);self.assertFalse(r['landing_authorized'])
    def test_unknown_duplicate_and_missing_frames_do_not_recover(self):
        tracker=self.trained()
        self.assertEqual(tracker.locate(1,2.,[self.marker(id=2)])['state'],'unavailable')
        self.assertEqual(tracker.locate(1,2.,[self.marker()])['state'],'unavailable')
        for t in [2.1,2.2,2.3]:r=tracker.locate(1,t,[self.marker()])
        self.assertEqual(r['state'],'estimate')
        self.assertEqual(tracker.locate(1,2.4,[])['state'],'unavailable')
        self.assertEqual(tracker.locate(1,2.5,[self.marker()])['state'],'unavailable')
    def test_reset_clears_anchors(self):
        tracker=self.trained();r=tracker.locate(2,2.,[self.marker()])
        self.assertEqual(r['state'],'unavailable');self.assertFalse(tracker.anchors)
    def test_inconsistent_or_small_tags_are_rejected(self):
        tracker=self.trained();bad=self.marker();bad['edge_px']=20
        self.assertEqual(tracker.locate(1,2.,[bad])['state'],'unavailable')
        tracker.anchors[2]=tracker.anchors[1]
        r=tracker.locate(1,2.1,[self.marker(),self.marker(2,1.)])
        self.assertIn('disagree',r['reason'])
    def test_bad_training_cannot_create_or_move_anchor(self):
        tracker=self.trained();original=tracker.anchors[1]['pose'].copy()
        pose=np.eye(4);pose[0,3]=4
        for i in range(20):tracker.learn(1,3+i*.1,[self.marker(),self.marker(2)],pose,np.eye(4),2.)
        np.testing.assert_allclose(tracker.anchors[1]['pose'],original);self.assertNotIn(2,tracker.anchors)
    def test_unstable_training_never_creates_anchor(self):
        tracker=MarkerRecovery()
        for i in range(12):tracker.learn(1,i*.1,[self.marker(x=i*.1)],np.eye(4),np.eye(4),1.)
        self.assertFalse(tracker.anchors)
