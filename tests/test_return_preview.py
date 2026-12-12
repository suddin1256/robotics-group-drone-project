import unittest
import numpy as np
from unittest.mock import patch
from pathlib import Path
from vision.return_preview import ReturnPreview


class ReturnPreviewTests(unittest.TestCase):
    def ready(self):
        tracker=ReturnPreview();tracker.launch=np.eye(4);tracker.origin='1';tracker.scale={'state':'checked','scale_m_per_slam_unit':2.,'heldout_p95_m':.02}
        return tracker
    def pose(self,t=100.,origin=1):
        pose=np.eye(4);pose[:3,3]=[1,0,-1]
        return {'source_stamp':t,'map_origin':origin,'camera_to_world':pose.tolist()}
    def test_live_estimate_has_no_motion_or_landing_authority(self):
        result=self.ready().evaluate({'state':'Tracking'},self.pose(),100.1)
        self.assertEqual(result['state'],'estimate');self.assertAlmostEqual(result['distance_to_launch_camera_m'],np.sqrt(8))
        self.assertFalse(result['motion_authorized']);self.assertFalse(result['landing_authorized'])
    def test_lost_stale_unscaled_and_unconnected_are_unavailable(self):
        tracker=self.ready()
        self.assertEqual(tracker.evaluate({'state':'Lost'},self.pose(),100.1)['state'],'unavailable')
        self.assertEqual(tracker.evaluate({'state':'Tracking'},self.pose(),101.)['state'],'unavailable')
        tracker.scale={'state':'unavailable'}
        self.assertEqual(tracker.evaluate({'state':'Tracking'},self.pose(),100.1)['state'],'unavailable')
        tracker.launch=None
        self.assertEqual(tracker.evaluate({'state':'Tracking'},self.pose(),100.1)['state'],'unavailable')
    def test_reset_invalidates_old_launch_and_scale(self):
        tracker=self.ready();result=tracker.evaluate({'state':'Tracking'},self.pose(origin=2),100.1)
        self.assertEqual(result['state'],'unavailable');self.assertIsNone(tracker.launch);self.assertEqual(tracker.scale['state'],'unavailable')
    def test_tracking_recovery_does_not_silently_reuse_old_launch(self):
        tracker=self.ready();tracker.evaluate({'state':'Lost'},self.pose(),100.)
        result=tracker.evaluate({'state':'Tracking'},self.pose(),100.1)
        self.assertEqual(result['state'],'unavailable');self.assertIn('recheck',result['reason'])
    def test_no_fabricated_launch_when_ground_pose_is_missing(self):
        tracker=self.ready();tracker.observe_ground('grounded',100.,np.zeros((240,320,3),np.uint8),{})
        self.assertIsNone(tracker.launch);self.assertIsNotNone(tracker.ground_image)
    def test_launch_image_can_be_relocalized_without_a_grounded_marker(self):
        tracker=ReturnPreview();tracker.ground_image=np.zeros((240,320,3),np.uint8)
        slam={'state':'Tracking','map_origin':1,'points':np.zeros((40,3)).tolist(),'landmark_descriptors':np.zeros((40,32),np.uint8).tolist()}
        with patch('vision.map_relocalization.locate_image',return_value=({'pose':np.eye(4)},{})) as locate:
            result=tracker.tick(Path('/does-not-exist'),slam,self.pose(),100.,[],'airborne',tracker.ground_image,np.eye(3),np.zeros(5))
        self.assertTrue(locate.called);self.assertIsNotNone(tracker.launch)
        self.assertFalse(result['motion_authorized']);self.assertEqual(result['state'],'unavailable')
    def test_tick_uses_read_only_marker_recovery_during_visual_loss(self):
        tracker=self.ready();tracker.last_fit=100.;tag=np.eye(4);tag[2,3]=1
        marker={'id':1,'marker_to_camera':tag.tolist(),'pose_usable_for_testing':True,'edge_px':80,'reprojection_rms_px':.3}
        for i in range(12):tracker.marker_recovery.learn(1,i*.1,[marker],np.eye(4),np.eye(4),2.)
        slam={'state':'Lost','map_origin':1}
        with patch.object(tracker,'pair'):
            for t in [100.,100.1,100.2]:
                result=tracker.tick(Path('/unused'),slam,self.pose(t),t,[marker],'airborne',np.zeros((240,320,3),np.uint8),np.eye(3),np.zeros(5))
        self.assertEqual(result['state'],'estimate');self.assertEqual(result['localization_source'],'marker_recovery')
        self.assertEqual(slam['state'],'Lost');self.assertFalse(result['motion_authorized']);self.assertTrue(tracker.needs_launch_recheck)
        tracker.observe_ground('grounded',101.,np.zeros((240,320,3),np.uint8),{})
        self.assertFalse(tracker.marker_recovery.anchors)
