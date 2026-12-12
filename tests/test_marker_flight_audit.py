import unittest
import numpy as np
from scripts.audit_marker_flight import metric_map


class MarkerScaleTests(unittest.TestCase):
    def test_known_stationary_marker_supplies_metric_scale(self):
        rows=[]
        for i in range(40):
            camera=np.array([i*.01,np.sin(i*.1)*.1,0.]);marker=np.array([1.,0.,2.])
            rows.append({'stamp':i,'id':0,'camera':camera,'offset':marker-2*camera})
        result=metric_map(rows)
        self.assertAlmostEqual(result['scale_m_per_slam_unit'],2.)
        self.assertLess(result['heldout_p50_p95_m'][1],1e-9)
        self.assertFalse(result['navigation_validated'])
    def test_no_motion_cannot_establish_scale(self):
        rows=[{'stamp':i,'id':0,'camera':np.zeros(3),'offset':np.ones(3)} for i in range(30)]
        self.assertEqual(metric_map(rows)['state'],'insufficient_motion')
    def test_future_disagreement_is_not_fitted_away(self):
        rows=[]
        for i in range(40):
            camera=np.array([i*.01,0.,0.]);offset=np.array([1.,0.,2.])-2*camera
            if i>=24:offset+=np.array([.5,0.,0.])
            rows.append({'stamp':i,'id':0,'camera':camera,'offset':offset})
        result=metric_map(rows);self.assertAlmostEqual(result['scale_m_per_slam_unit'],2.)
        self.assertAlmostEqual(result['heldout_p50_p95_m'][0],.5)
