from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import start

class PerformanceModes(unittest.TestCase):
    def args(self, **changes):
        data=dict(reuse_existing=True,portable=False,bag='recording',rate=1,demo=False,
                  replay=None,enable_flight=False,no_slam=False,vision=True,
                  vision_mode='split',slam_all_frames=False)
        data.update(changes)
        return SimpleNamespace(**data)

    def test_split_models_are_separate_processes(self):
        jobs,_=start.plan(self.args())
        jobs=dict(jobs)
        self.assertEqual(jobs['vision'][-1],'objects')
        self.assertEqual(jobs['depth'][-1],'depth')
        self.assertNotIn('--max-fps',jobs['vision'])

    def test_metric_range_is_separate_from_scene_labeling(self):
        jobs=dict(start.plan(self.args(depth_model='metric-indoor'))[0])
        self.assertIn(str(ROOT/'vision/live_range_worker.py'),jobs['depth'])
        self.assertIn('local_mapping',jobs);self.assertIn('scan_preview',jobs)
        depth=dict(start.plan(self.args(depth_model='metric-indoor',metric_depth_input_size=518))[0])['depth']
        self.assertEqual(depth[depth.index('--input-size')+1],'518')

    def test_depth_model_defaults_to_midas_and_passes_choice(self):
        jobs,_=start.plan(self.args())
        self.assertNotIn('--depth-model',dict(jobs)['depth'])
        jobs,_=start.plan(self.args(depth_model='depth-anything'))
        depth=dict(jobs)['depth']
        self.assertEqual(depth[depth.index('--depth-model')+1],'depth-anything')
        self.assertEqual(depth[-1],'depth')

    def test_live_metric_defaults_to_lean_without_duplicate_scene_models(self):
        jobs=dict(start.plan(self.args(bag=None,depth_model='metric-indoor'))[0])
        self.assertIn(str(ROOT/'vision/live_occupancy_worker.py'),jobs['local_mapping'])
        self.assertIn('--threads',jobs['vision']);self.assertNotIn('floorplan',jobs)
        self.assertIn('slam',jobs);self.assertIn('supervisor',jobs);self.assertIn('avoidance',jobs)
        full=dict(start.plan(self.args(bag=None,depth_model='metric-indoor',live_perception='full'))[0])
        self.assertIn(str(ROOT/'vision/live_mapping_worker.py'),full['local_mapping'])
        self.assertIn('floorplan',full)

    def test_depth_model_requires_split_vision(self):
        for extra in ([],['--vision','--vision-mode','objects-only']):
            result=subprocess.run([sys.executable,str(ROOT/'start.py'),'--demo','--no-slam',
                                   '--depth-model','depth-anything','--dry-run']+extra,capture_output=True)
            self.assertEqual(result.returncode,2)

    def test_objects_only_does_not_start_depth(self):
        jobs,_=start.plan(self.args(vision_mode='objects-only'))
        self.assertNotIn('depth',dict(jobs))

    def test_ordered_slam_requires_updated_adapter(self):
        jobs,binary=start.plan(self.args(slam_all_frames=True))
        self.assertEqual(binary,ROOT/'build/adapter-legacy/tello_live_slam')
        self.assertIn('--ordered-input',dict(jobs)['slam'])

    def test_ordered_slam_rejected_for_live_source(self):
        result=subprocess.run([sys.executable,str(ROOT/'start.py'),'--slam-all-frames','--dry-run'],capture_output=True)
        self.assertEqual(result.returncode,2)

if __name__=='__main__':unittest.main()
