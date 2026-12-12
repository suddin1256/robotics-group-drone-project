import unittest
from ros.mission_sequence import MissionSequence,STAGES


class MissionSequenceTests(unittest.TestCase):
    def test_sequence_never_authorizes_commands_or_automatic_landing(self):
        mission=MissionSequence()
        for _,confirmation in STAGES:
            result=mission.update({'fresh_status':True,confirmation:True})
            self.assertFalse(result['motion_authorized']);self.assertFalse(result['automatic_landing'])
        self.assertEqual(result['stage'],'complete')
    def test_missing_data_does_not_advance(self):
        mission=MissionSequence()
        self.assertEqual(mission.update({'takeoff_height_reached':True})['stage'],'takeoff_2ft')
    def test_manual_takeover_latches_cancel(self):
        mission=MissionSequence();mission.update({'manual_override':True})
        self.assertEqual(mission.update({'fresh_status':True,'takeoff_height_reached':True})['stage'],'cancelled')
    def test_battery_return_needs_connected_home(self):
        mission=MissionSequence()
        self.assertEqual(mission.update({'fresh_status':True,'battery_return_requested':True})['stage'],'takeoff_2ft')
        self.assertEqual(mission.update({'fresh_status':True,'battery_return_requested':True,'home_alignment_valid':True})['stage'],'return_above_launch')
