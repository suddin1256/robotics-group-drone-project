import unittest
import numpy as np
from vision.room_floor import camera_orientation

class CameraOrientationTests(unittest.TestCase):
    def test_native_down_axis_becomes_display_up(self):
        result=camera_orientation([[0,-1,0]]*12)
        basis=np.array(result['basis']);np.testing.assert_allclose(basis@np.array([0,-1,0]),[0,0,1])
        self.assertAlmostEqual(np.linalg.det(basis),1.)
        self.assertNotIn('corners',result)
    def test_inconsistent_or_missing_attitudes_do_not_invent_floor(self):
        self.assertEqual(camera_orientation([])['state'],'unavailable')
        self.assertEqual(camera_orientation([[0,1,0]]*8+[[0,-1,0]]*8)['state'],'unavailable')
