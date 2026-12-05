import importlib.util,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'vision'));sys.path.insert(0,str(ROOT))

class RangingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:import numpy as np
        except ImportError:raise unittest.SkipTest('numpy unavailable')
        cls.np=np
        from range_measurements import DistanceTest
        from metric_geometry import range_grid
        cls.DistanceTest=DistanceTest;cls.range_grid=staticmethod(range_grid)
    def test_known_distance_errors_not_flight_approval(self):
        test=self.DistanceTest({'id':'test','expected_m':.6096,'samples':5},now=0)
        depth=self.np.full((40,60),.7096)
        for i in range(5):self.assertTrue(test.add(depth,i,.2,.35,266))
        self.assertFalse(test.add(depth,10,.2,.35,266))
        report=test.report(now=2);self.assertEqual(report['state'],'complete')
        self.assertAlmostEqual(report['mean_absolute_error_m'],.1);self.assertAlmostEqual(report['worst_overestimate_m'],.1)
        self.assertFalse(report['flight_authorized']);self.assertFalse(report['range_validated'])
    def test_duplicates_stale_and_invalid_depth_not_counted(self):
        test=self.DistanceTest({'id':'test','expected_m':1.,'samples':5},now=0)
        depth=self.np.ones((40,60));test.add(depth,1,.2,.3,266)
        self.assertFalse(test.add(depth,1,.2,.3,266));self.assertFalse(test.add(depth,2,2.,.3,266))
        self.assertFalse(test.add(depth*self.np.nan,3,.2,.3,266))
        self.assertEqual(test.report(now=181)['state'],'timeout')
    def test_stationary_test_accepts_slow_inference_not_old_captures(self):
        test=self.DistanceTest({'id':'test','expected_m':1.,'samples':5},now=10)
        depth=self.np.ones((40,60))
        self.assertTrue(test.add(depth,11_000_000_000,5.2,5.,266))
        self.assertFalse(test.add(depth,9_000_000_000,5.2,5.,266))
        self.assertFalse(test.add(depth,12_000_000_000,8.,5.,266))
        self.assertFalse(test.add(depth,13_000_000_000,31.,31.,266))
        self.assertFalse(test.report(now=20)['flight_authorized'])
    def test_invalid_reference(self):
        for value in [True,float('nan'),0,30]:
            with self.assertRaises(ValueError):self.DistanceTest({'id':'test','expected_m':value})
    def test_ray_distance_and_depth_are_distinct_off_axis(self):
        np=self.np;k=np.array([[100.,0,50],[0,100,50],[0,0,1]])
        grid=self.range_grid(np.ones((100,100)),k,np.zeros(5),10,columns=2,rows=2)
        self.assertGreater(grid['camera_distance_m'][0],grid['depth_m'][0]);self.assertFalse(grid['range_validated'])

class LocalOccupancyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:import numpy as np;import scipy
        except ImportError:raise unittest.SkipTest('numpy/scipy unavailable')
        cls.np=np
        from mapping.local_occupancy import build_local_grid,exploration_preview
        cls.build=staticmethod(build_local_grid);cls.plan=staticmethod(exploration_preview)
    def test_wall_has_hits_and_no_carving_through_it(self):
        np=self.np;k=np.array([[50.,0,30],[0,50,20],[0,0,1]])
        grid=self.build(np.ones((40,60)),k,100,resolution=.1,stride=2)
        hits=[c for c in grid['cells'] if c['state']=='occupied_candidate'];free=[c for c in grid['cells'] if c['state']=='free_candidate']
        self.assertTrue(hits);self.assertTrue(free)
        self.assertTrue(all(c['cell'][1]>=9 for c in hits));self.assertTrue(all(c['cell'][1]<9 for c in free))
        self.assertFalse(grid['navigation_allowed']);self.assertTrue(grid['rolling'])
    def test_invalid_pixels_remain_unknown(self):
        np=self.np;k=np.array([[50.,0,30],[0,50,20],[0,0,1]])
        grid=self.build(np.full((40,60),float('nan')),k,100)
        self.assertEqual(grid['cells'],[]);self.assertEqual(self.plan(grid)['goals'],[])
    def test_costs_penalize_walls_and_unknown_space(self):
        cells=[]
        for x in range(-6,7):
            for y in range(0,13):
                for z in range(-6,7):cells.append({'cell':[x,y,z],'state':'occupied_candidate' if x==6 or z==6 else 'free_candidate'})
        grid={'cells':cells,'resolution':.2};plan=self.plan(grid,body_clearance=.3)
        costs={tuple(c['cell']):c for c in plan['costs']}
        self.assertGreater(costs[(5,6,0)]['cost'],costs[(0,6,0)]['cost'])
        self.assertTrue(costs[(5,6,0)]['blocked']);self.assertFalse(plan['motion_authorized'])
        free={tuple(c['cell']) for c in cells if c['state']=='free_candidate'}
        self.assertTrue(all(tuple(g['cell']) in free for g in plan['goals']))

if __name__=='__main__':unittest.main()
