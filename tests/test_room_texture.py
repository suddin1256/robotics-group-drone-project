import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
try:
    import cv2,numpy as np
    from room_texture import texture_mesh
except ImportError:np=None

@unittest.skipIf(np is None,'Requires vision environment')
class TextureTests(unittest.TestCase):
    def test_original_photo_patch_requires_visible_depth_agreement(self):
        vertices=np.array([[-.4,-.4,2],[.4,-.4,2],[-.4,.4,2]])
        triangles=np.array([[0,1,2]])
        image=np.zeros((100,100,3),np.uint8);image[:,:,1]=np.arange(100,dtype=np.uint8)[None,:]*2
        frame={'pose':np.eye(4),'k':np.array([[100,0,50],[0,100,50],[0,0,1.]]),'rgb':image,'depth':np.full((100,100),2.),'sharpness':100}
        with tempfile.TemporaryDirectory() as directory:
            result=texture_mesh(Path(directory),vertices,triangles,[frame],.01,size=64)
            self.assertEqual(result['state'],'ready');self.assertEqual(result['textured_triangles'],1)
            atlas=cv2.imread(str(Path(directory)/result['file']))
            self.assertGreater(np.ptp(atlas[:16,:16,1]),20)
            frame['depth'][:]=1 # A foreground surface occludes this triangle.
            rejected=texture_mesh(Path(directory),vertices,triangles,[frame],.01,size=64)
            self.assertEqual(rejected['state'],'unavailable')
    def test_sharpness_measurement_detects_blur_without_altering_image(self):
        from reconstruction_audit import sharpness
        rng=np.random.default_rng(6);image=rng.integers(0,255,(80,80,3),dtype=np.uint8);original=image.copy()
        self.assertGreater(sharpness(image),sharpness(cv2.GaussianBlur(image,(9,9),2)))
        np.testing.assert_array_equal(image,original)

if __name__=='__main__':unittest.main()
