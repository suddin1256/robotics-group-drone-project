import unittest
from scripts.audit_return_home import stats,motion_summary


class ReturnAuditTests(unittest.TestCase):
    def test_stats_ignore_invalid_values(self):
        self.assertEqual(stats([None,float('nan'),1,2,3])['count'],3)
    def test_no_airborne_labels_cannot_establish_home(self):
        result=motion_summary([[0,0,0,0,'grounded'],[1,0,0,0,'grounded']],[])
        self.assertIn('unavailable',result['home_state'])
    def test_grounded_endpoint_estimate_is_not_truth(self):
        rows=[[i*.1,0,0,0,'grounded'] for i in range(10)]
        rows += [[2+i*.1,.2,0,0,'grounded'] for i in range(10)]
        result=motion_summary(rows,[[1,'airborne',80],[1.9,'airborne',75]])
        self.assertAlmostEqual(result['horizontal_start_end_estimate_m'],.2)
        self.assertFalse(result['endpoint_is_ground_truth'])
    def test_airborne_positions_cannot_supply_grounded_endpoint(self):
        rows=[[i*.1,0,0,0,'airborne'] for i in range(30)]
        self.assertIn('missing',motion_summary(rows,[[1,'airborne',80]])['home_state'])
    def test_landing_reset_cannot_be_counted_as_successful_return(self):
        rows=[[i*.1,0,0,0,'grounded'] for i in range(10)]
        rows += [[1+i*.1,10,0,-1,'airborne'] for i in range(10)]
        rows += [[2+i*.1,.01,0,0,'grounded'] for i in range(10)]
        result=motion_summary(rows,[[1,'airborne',80],[1.9,'airborne',75]])
        self.assertIn('reset',result['home_state'])
        self.assertNotIn('horizontal_start_end_estimate_m',result)
