import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
try:
    import numpy as np
    from room_floor import floor_plane
except ImportError:np=None

@unittest.skipIf(np is None,'Requires vision environment')
class FloorTests(unittest.TestCase):
    def test_tilted_upside_down_floor_is_leveled_with_camera_above(self):
        rng=np.random.default_rng(2)
        p=np.column_stack([rng.uniform(-2,2,300),rng.uniform(-2,2,300),rng.normal(0,.002,300)])
        rotation=np.array([[1,0,0],[0,-.8,-.6],[0,.6,-.8]])
        points=p@rotation.T+[2,3,4];up=rotation[:,2]
        result=floor_plane(points,[[2,3,4]+up],up)
        self.assertEqual(result['state'],'estimated')
        basis=np.array(result['basis']);leveled=(points-result['origin'])@basis.T
        self.assertLess(np.std(leveled[:,2]),.01)
        self.assertGreater(np.dot(result['normal'],up),.99)
        self.assertAlmostEqual(np.linalg.det(basis),1,places=6)
    def test_no_floor_or_conflicting_telemetry_is_not_fabricated(self):
        self.assertEqual(floor_plane([],[])['state'],'unavailable')
        x,y=np.meshgrid(np.linspace(-2,2,12),np.linspace(-2,2,12))
        p=np.column_stack([x.ravel(),y.ravel(),np.zeros(x.size)])
        self.assertEqual(floor_plane(p,[[0,0,1]],[0,0,-1])['state'],'unavailable')

if __name__=='__main__':unittest.main()
