import sys,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
try:
    import cv2,numpy as np
    from map_relocalization import locate_image,static_feature_mask,verify_restored
except ImportError:np=None

@unittest.skipIf(np is None,'Requires vision environment')
class RelocalizationTests(unittest.TestCase):
    def test_person_regions_are_excluded_from_tracking_features(self):
        mask=static_feature_mask({'objects':[{'label':'person','polygon':[[20,20],[60,20],[60,60],[20,60]]}]},(80,80,3))
        self.assertEqual(mask[40,40],0);self.assertEqual(mask[10,10],255)
        self.assertEqual(mask[19,40],0) # Padding excludes moving silhouette edges.
    def fixture(self,corrupt=False):
        rng=np.random.default_rng(22);points=rng.uniform([-1,-.8,2],[1,.8,5],(100,3));descs=rng.integers(0,256,(100,32),dtype=np.uint8)
        k=np.array([[400,0,320],[0,400,240],[0,0,1.]]);r=np.array([.02,.03,.01]);t=np.array([.1,.15,.02])
        uv=cv2.projectPoints(points,r,t,k,np.zeros(5))[0].reshape(-1,2)
        if corrupt:uv[::5]+=rng.uniform(100,200,(20,2))
        orb=Mock();orb.detectAndCompute.return_value=([cv2.KeyPoint(float(u),float(v),31) for u,v in uv],descs)
        return points,descs,k,r,t,orb
    def test_image_pose_recovers_known_world_location(self):
        points,descs,k,r,t,orb=self.fixture()
        with patch('map_relocalization.cv2.ORB_create',return_value=orb):fit,report=locate_image(np.zeros((480,640,3),np.uint8),points,descs,k,np.zeros(5))
        self.assertIsNotNone(fit,report);rotation=cv2.Rodrigues(r)[0]
        np.testing.assert_allclose(fit['pose'][:3,3],-rotation.T@t,atol=1e-5)
        self.assertGreaterEqual(report['held_inliers'],6)
    def test_training_fit_cannot_override_failed_independent_matches(self):
        points,descs,k,r,t,orb=self.fixture(True)
        with patch('map_relocalization.cv2.ORB_create',return_value=orb):fit,report=locate_image(np.zeros((480,640,3),np.uint8),points,descs,k,np.zeros(5))
        self.assertIsNone(fit);self.assertIn('independent',report['reason'])
    def test_restored_matches_must_transfer_to_original_pixels(self):
        points,descs,k,r,t,orb=self.fixture();rng=np.random.default_rng(4);image=rng.integers(0,255,(480,640,3),dtype=np.uint8)
        with patch('map_relocalization.cv2.ORB_create',return_value=orb):fit,report=locate_image(image,points,descs,k,np.zeros(5))
        checked,report=verify_restored(image,image.copy(),fit,points,k,np.zeros(5))
        self.assertIsNotNone(checked,report);self.assertTrue(report['original_pixel_checked'])
        failed,report=verify_restored(np.zeros_like(image),image,fit,points,k,np.zeros(5))
        self.assertIsNone(failed)

if __name__=='__main__':unittest.main()
