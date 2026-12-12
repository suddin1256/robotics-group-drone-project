import unittest
from unittest.mock import Mock
from local_app.manager import Manager


class LivePriorityTests(unittest.TestCase):
    def test_active_session_defers_even_forced_dense_rebuild(self):
        manager=Manager.__new__(Manager)
        manager.pending_rooms=set();manager.active='live-session'
        manager.process=Mock();manager.process.poll.return_value=None
        # No reconstruction dependencies are accessed while the flight is active.
        manager._rebuild('room',force=True)
        self.assertEqual(manager.pending_rooms,{'room'})
