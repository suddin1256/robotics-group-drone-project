import importlib.util,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('avoidance_evidence',ROOT/'vision/avoidance_evidence.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class EvidenceTests(unittest.TestCase):
    def test_person_intersecting_forward_corridor_blocks(self):
        person={'label':'person','confidence':.8,'polygon':[[90,20],[180,20],[180,220],[90,220]]}
        self.assertTrue(module.objects_evidence([person],320,240,100)['person_in_corridor'])
        person['polygon']=[[0,0],[30,0],[30,220],[0,220]]
        self.assertFalse(module.objects_evidence([person],320,240,100)['person_in_corridor'])
    def test_relative_depth_is_not_converted_into_metres(self):
        d=module.depth_evidence(None,100)
        self.assertIsNone(d['front_distance_m']);self.assertFalse(d['range_validated'])
    def test_metric_estimates_remain_unvalidated(self):
        try:import numpy as np
        except ImportError:self.skipTest('numpy unavailable')
        d=module.depth_evidence(np.full((240,320),.6),100)
        self.assertAlmostEqual(d['front_distance_m'],.6);self.assertFalse(d['range_validated'])
        d=module.depth_evidence(np.full((240,320),float('nan')),100)
        self.assertIsNone(d['front_distance_m']);self.assertEqual(d['coverage'],0)
if __name__=='__main__':unittest.main()
