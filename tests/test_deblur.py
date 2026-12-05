import sys,unittest,importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'vision')]
try:
    import numpy as np,torch
    from deblur import Deblur,WEIGHTS
except ImportError:torch=None

@unittest.skipIf(torch is None,'Requires vision environment')
class DeblurTests(unittest.TestCase):
    def test_context_tiles_preserve_pixel_layout_and_dimensions(self):
        model=Deblur.__new__(Deblur);model.torch=torch;model.device='cpu';model.model=torch.nn.Identity()
        image=np.random.default_rng(12).integers(0,256,(233,419,3),dtype=np.uint8)
        np.testing.assert_array_equal(model.restore(image),image)
    def test_native_channel_norm_matches_pytorch(self):
        from third_party.nafnet.arch import LayerNorm2d
        image=torch.randn(1,4,12,17);module=LayerNorm2d(4)
        expected=torch.nn.functional.layer_norm(image.permute(0,2,3,1),(4,),eps=1e-6).permute(0,3,1,2)
        torch.testing.assert_close(module(image),expected)
    def test_cached_official_weights_run_without_network(self):
        if not WEIGHTS.exists():self.skipTest('Optional pretrained weights not prepared')
        model=Deblur(device='cpu');image=np.full((33,47,3),100,np.uint8);restored=model.restore(image)
        self.assertEqual(restored.shape,image.shape);self.assertEqual(restored.dtype,image.dtype)

if __name__=='__main__':unittest.main()
