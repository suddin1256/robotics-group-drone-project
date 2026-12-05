import importlib.util,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('team_updater',ROOT/'update.py')
updater=importlib.util.module_from_spec(spec);spec.loader.exec_module(updater)

class UpdateTests(unittest.TestCase):
    def test_remote_default_discovery(self):
        self.assertEqual(updater.default_branch('ref: refs/heads/checkpoint-4\tHEAD\nabc\tHEAD'),'checkpoint-4')
        with self.assertRaises(RuntimeError):updater.default_branch('abc\tHEAD')
    def test_dirty_checkout_never_pulls_or_switches(self):
        with patch.object(updater,'git',return_value=' M README.md'),patch.object(updater.subprocess,'run') as run:
            with self.assertRaisesRegex(RuntimeError,'Local edits'):updater.update_checkout()
            run.assert_not_called()
    def test_checkpoint_switch_keeps_old_branch_and_fast_forwards(self):
        with patch.object(updater,'git',side_effect=['','checkpoint-3','ref: refs/heads/checkpoint-4\tHEAD','']),patch.object(updater.subprocess,'run',return_value=SimpleNamespace(returncode=1)) as run:
            updater.update_checkout()
            commands=[call.args[0] for call in run.call_args_list]
            self.assertIn(['git','switch','--track','-c','checkpoint-4','origin/checkpoint-4'],commands)
            self.assertIn(['git','merge','--ff-only','origin/checkpoint-4'],commands)
            self.assertFalse(any('reset' in command for command in commands))
    def test_local_only_commits_block_migration(self):
        with patch.object(updater,'git',side_effect=['','checkpoint-3','ref: refs/heads/checkpoint-4\tHEAD','abc']),patch.object(updater.subprocess,'run') as run:
            with self.assertRaisesRegex(RuntimeError,'local-only'):updater.update_checkout()
            self.assertEqual(run.call_count,1)
    def test_custom_branch_is_not_moved(self):
        with patch.object(updater,'git',side_effect=['','my-work','ref: refs/heads/checkpoint-4\tHEAD']),patch.object(updater.subprocess,'run') as run:
            with self.assertRaisesRegex(RuntimeError,'my-work'):updater.update_checkout()
            self.assertEqual(run.call_count,1)
    def test_missing_models_trigger_full_preparation(self):
        with patch.object(sys,'argv',['update.py','--no-pull']),patch.object(updater,'update_checkout') as checkout,patch.object(updater.subprocess,'run',side_effect=[SimpleNamespace(returncode=1),SimpleNamespace(returncode=0)]) as run:
            self.assertEqual(updater.main(),0);checkout.assert_not_called()
            self.assertEqual(run.call_count,2)
            for call in run.call_args_list:
                for flag in ['--hardware','--vision','--slam','--deblur']:self.assertIn(flag,call.args[0])

if __name__=='__main__':unittest.main()
