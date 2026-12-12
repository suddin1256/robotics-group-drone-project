import unittest
from pathlib import Path
from unittest.mock import patch
from local_app.manager import profile_settings,Manager

class AvoidanceProfiles(unittest.TestCase):
    def test_shadib_always_step_only(self):
        for cpu in ['arm64','x86_64']:
            with patch('local_app.manager.platform.system',return_value='Darwin'),patch('local_app.manager.platform.machine',return_value=cpu):
                self.assertEqual(profile_settings('Shadib')['avoidance_ui'],'step')
    def test_silicon_teammates_get_selector_and_intel_does_not(self):
        for name in ['Nahil','Rian']:
            for cpu,expected in [('arm64','select'),('x86_64','step')]:
                with patch('local_app.manager.platform.system',return_value='Darwin'),patch('local_app.manager.platform.machine',return_value=cpu):
                    self.assertEqual(profile_settings(name)['avoidance_ui'],expected)
    def test_session_command_passes_profile_choice(self):
        manager=Manager.__new__(Manager);manager.port=8082
        with patch('local_app.manager.platform.system',return_value='Darwin'),patch('local_app.manager.platform.machine',return_value='arm64'):
            command,_=manager.command({'name':'Nahil'},'live',Path('runtime'),destination=Path('recording'))
            self.assertEqual(command[command.index('--avoidance-ui')+1],'select')
    def test_live_intel_uses_benchmarked_small_depth_without_changing_replay(self):
        manager=Manager.__new__(Manager);manager.port=8082
        with patch('local_app.manager.platform.system',return_value='Darwin'),patch('local_app.manager.platform.machine',return_value='x86_64'):
            command,_=manager.command({'name':'Shadib'},'live',Path('runtime'),destination=Path('recording'))
            self.assertEqual(command[command.index('--metric-depth-input-size')+1],'196')
            command,_=manager.command({'name':'Shadib'},'replay',Path('runtime'),recording=Path('recording'))
            self.assertNotIn('--metric-depth-input-size',command)

if __name__=='__main__':unittest.main()
