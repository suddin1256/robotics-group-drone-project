import unittest
from scripts.benchmark_autonomy import schedule


class SchedulingTests(unittest.TestCase):
    def test_fast_depth_does_not_hide_stale_person_updates(self):
        result=schedule(.8,.2,.02)
        self.assertTrue(result['depth_four_second_budget_met'])
        self.assertFalse(result['person_one_second_budget_met'])
        self.assertFalse(result['flight_authorized'])
    def test_slow_depth_cannot_meet_budget_with_fast_detector(self):
        result=schedule(4.,.05,.01)
        self.assertFalse(result['depth_four_second_budget_met'])
        self.assertGreater(result['estimated_stopped_rescan_seconds'],7.)
    def test_fast_combination_is_timing_only(self):
        result=schedule(.2,.1,.01)
        self.assertTrue(result['person_one_second_budget_met'])
        self.assertFalse(result['flight_authorized'])
