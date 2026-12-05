import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
try:
    import numpy as np
    from room_walls import fit_walls
except ImportError:np=None

@unittest.skipIf(np is None,'Requires vision environment')
class WallTests(unittest.TestCase):
    def floor(self):return {'state':'estimated','basis':np.eye(3).tolist(),'origin':[0,0,0]}
    def test_two_observed_walls_produce_bounded_corner(self):
        rng=np.random.default_rng(3);a=np.column_stack([rng.uniform(0,3,900),rng.normal(0,.004,900),rng.uniform(0,2,900)])
        b=np.column_stack([rng.normal(0,.004,900),rng.uniform(0,3,900),rng.uniform(0,2,900)])
        result=fit_walls(np.concatenate([a,b]),self.floor(),.02)
        self.assertEqual(result['state'],'estimated');self.assertGreaterEqual(len(result['walls']),2)
        self.assertGreaterEqual(len(result['corners']),1)
        self.assertLess(np.linalg.norm(np.asarray(result['corners'][0]['line'])[0,:2]),.1)
    def test_no_floor_and_separated_wall_extents_do_not_create_corners(self):
        self.assertEqual(fit_walls([],{},.02)['state'],'unavailable')
        rng=np.random.default_rng(4)
        a=np.column_stack([rng.uniform(2,4,600),np.zeros(600),rng.uniform(0,2,600)])
        b=np.column_stack([np.zeros(600),rng.uniform(2,4,600),rng.uniform(0,2,600)])
        result=fit_walls(np.concatenate([a,b]),self.floor(),.02)
        self.assertEqual(len(result['corners']),0)

if __name__=='__main__':unittest.main()
