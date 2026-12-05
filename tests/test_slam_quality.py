import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'ros'))
from slam_quality import camera_config

class CameraQualityTests(unittest.TestCase):
    def test_scaled_intrinsics_preserve_rays_for_native_aspect_ratio(self):
        text=(ROOT/'slam/assets/tello_320_dense.yaml').read_text()
        def numbers(config):
            values={}
            for line in config.splitlines():
                if ':' in line:
                    key,value=line.strip().split(':',1)
                    try:values[key]=float(value)
                    except ValueError:pass
            return values
        base=numbers(text);large=numbers(camera_config(text,640,360,True))
        for pixel,center,focal,ratio in [(210,'cx','fx',2),(160,'cy','fy',1.5)]:
            self.assertAlmostEqual((pixel-base[center])/base[focal],(pixel*ratio-large[center])/large[focal])
        self.assertEqual(large['cols'],640);self.assertEqual(large['rows'],360)
        for key in ['k1','k2','k3','p1','p2']:self.assertEqual(base[key],large[key])
        self.assertEqual(large['ini_fast_threshold'],15)
    def test_standard_mode_retains_original_feature_settings(self):
        text=(ROOT/'slam/assets/tello_320_dense.yaml').read_text()
        self.assertIn('ini_fast_threshold: 20',camera_config(text,320,240))

if __name__=='__main__':unittest.main()
