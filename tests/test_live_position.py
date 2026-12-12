import json
import tempfile
import unittest
from pathlib import Path
from local_app.live_position import position


class LivePositionTests(unittest.TestCase):
    def test_exact_pose_alignment_and_stale_lost_wrong_frame_gates(self):
        with tempfile.TemporaryDirectory() as folder:
            live=Path(folder);(live/'observations').mkdir()
            data={'frame_timestamp':100.,'map_origin':50.,'state':'Tracking','cameras':[[99,99,99]]}
            obs={'source_stamp':100.,'map_origin':50.,'camera_to_world':[[1,0,0,1],[0,1,0,2],[0,0,1,3],[0,0,0,1]]}
            def save():
                (live/'map.json').write_text(json.dumps(data))
                (live/'observations/100000000.json').write_text(json.dumps(obs))
            save();capture={'id':'live-capture','origin':'50.0'}
            room={'sessions':[{'map_id':'live-capture','aligned':True,'transform':{'scale':2.,'rotation':[[1,0,0],[0,1,0],[0,0,1]],'translation':[10,0,0]}}]}
            self.assertEqual(position(live,capture,room,now=100.5)['point'],[12,4,6])
            self.assertEqual(position(live,capture,room,'live-capture',100.5)['point'],[1,2,3])
            self.assertNotIn('point',position(live,capture,{},now=100.5))
            self.assertNotIn('point',position(live,capture,room,'other',100.5))
            self.assertNotIn('point',position(live,capture,room,now=102))
            data['state']='Lost';save()
            self.assertNotIn('point',position(live,capture,room,now=100.5))
            data['state']='Tracking';obs['map_origin']=51.;save()
            self.assertNotIn('point',position(live,capture,room,now=100.5))
