import unittest
import cv2
import numpy as np
from scripts.audit_home_marker import detect


class HomeMarkerTests(unittest.TestCase):
    def image(self,id=0):
        image=np.full((480,640,3),255,np.uint8)
        marker=cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50),id,120)
        image[180:300,260:380]=marker[:,:,None]
        return image
    def test_known_size_and_intrinsics_give_expected_depth(self):
        k=np.array([[500,0,319.5],[0,500,239.5],[0,0,1.]],float)
        result=detect(self.image(),k,np.zeros(5))
        self.assertTrue(result['detected'])
        self.assertAlmostEqual(result['optical_axis_distance_m'],.625,delta=.02)
        self.assertLess(result['reprojection_rms_px'],1.)
    def test_other_marker_is_not_home(self):
        self.assertFalse(detect(self.image(1),np.eye(3),np.zeros(5))['detected'])
    def test_blank_frame_does_not_report_position(self):
        result=detect(np.full((240,320,3),255,np.uint8),np.eye(3),np.zeros(5))
        self.assertEqual(result,{'detected':False})
