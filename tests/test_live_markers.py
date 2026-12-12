import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import cv2
import numpy as np
from vision.marker_pose import MarkerDetector,MarkerStability

ROOT=Path(__file__).resolve().parents[1]


class LiveMarkerTests(unittest.TestCase):
    def image(self,id):
        image=np.full((240,320,3),255,np.uint8)
        marker=cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50),id,96)
        image[72:168,112:208]=marker[:,:,None]
        return image
    def test_all_printed_ids_and_quality(self):
        detector=MarkerDetector(ROOT/'slam/assets/tello_320_dense.yaml')
        for id in range(6):
            markers=detector.detect(self.image(id));self.assertEqual([m['id'] for m in markers],[id])
            self.assertTrue(markers[0]['pose_usable_for_testing']);self.assertFalse(markers[0]['flight_authorized'])
            self.assertEqual(markers[0]['wall_camera_height_estimate_m'] is None,id==0)
            self.assertFalse(markers[0]['height_validated'])
    def test_stability_resets_on_loss_jump_and_old_frames(self):
        tracker=MarkerStability()
        def marker(x=0):
            matrix=np.eye(4);matrix[:3,3]=[x,0,1]
            return {'id':0,'marker_to_camera':matrix.tolist(),'pose_usable_for_testing':True}
        for i in range(5):result=tracker.update([marker()],100+i*.1)
        self.assertTrue(result[0]['stable_for_testing'])
        self.assertFalse(tracker.update([marker(.2)],100.5)[0]['stable_for_testing'])
        tracker.update([],100.6)
        self.assertEqual(tracker.update([marker()],100.7)[0]['stable_frames'],1)
        self.assertEqual(tracker.update([marker()],100.7)[0]['stable_frames'],1)
    def test_passive_worker_saves_reference_and_hides_stale_frames(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime=Path(directory);folder=runtime/'live';folder.mkdir();(runtime/'assets').mkdir()
            (runtime/'assets/tello_320_dense.yaml').write_bytes((ROOT/'slam/assets/tello_320_dense.yaml').read_bytes())
            env=dict(os.environ,TELLO_RUNTIME_DIR=str(folder),PYTHONDONTWRITEBYTECODE='1')
            process=subprocess.Popen([sys.executable,str(ROOT/'vision/live_marker_worker.py')],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                image=self.image(0)
                for _ in range(30):
                    stamp=time.time();temp=folder/'packet.tmp'
                    temp.write_bytes(struct.pack('<dII',stamp,320,240)+image.tobytes());temp.replace(folder/'frame.bin')
                    (folder/'image-metadata.json').write_text(json.dumps({'phase':'grounded','image_stamp_ns':round(stamp*1e9)}))
                    time.sleep(.1)
                self.assertTrue((folder/'marker-home-reference.json').exists())
                home=json.loads((folder/'marker-home-reference.json').read_text());self.assertFalse(home['landing_authorized'])
                self.assertTrue(list((folder/'marker-frames').glob('*.json')))
                time.sleep(.9)
                status=json.loads((folder/'marker-status.json').read_text());self.assertEqual(status['state'],'waiting');self.assertEqual(status['markers'],[])
                self.assertFalse(status['flight_authorized'])
            finally:
                process.terminate();process.communicate(timeout=5)
    def test_worker_prefers_timestamped_640_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime=Path(directory);folder=runtime/'live';folder.mkdir();(runtime/'assets').mkdir()
            (runtime/'assets/tello_320_dense.yaml').write_bytes((ROOT/'slam/assets/tello_320_dense.yaml').read_bytes())
            env=dict(os.environ,TELLO_RUNTIME_DIR=str(folder),PYTHONDONTWRITEBYTECODE='1')
            process=subprocess.Popen([sys.executable,str(ROOT/'vision/live_marker_worker.py')],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                image=cv2.resize(self.image(0),(640,480),interpolation=cv2.INTER_NEAREST)
                jpeg=cv2.imencode('.jpg',image)[1].tobytes()
                for _ in range(25):
                    stamp=time.time();temp=folder/'marker-preview.bin.tmp'
                    temp.write_bytes(struct.pack('<dd',stamp,stamp)+jpeg);temp.replace(folder/'marker-preview.bin')
                    (folder/'image-metadata.json').write_text(json.dumps({'phase':'grounded','image_stamp_ns':round(stamp*1e9)}));time.sleep(.1)
                status=json.loads((folder/'marker-status.json').read_text())
                self.assertEqual(status['image_width'],640);self.assertEqual(status['input_stream'],'compressed_preview')
                self.assertTrue(status['markers']);self.assertFalse(status['flight_authorized'])
                self.assertIsNone(process.poll(), 'Marker worker must survive concurrent preview writes')
                self.assertIsNotNone(cv2.imread(str(folder/'marker-preview.jpg')))
                self.assertTrue((folder/'marker-preview.bin').read_bytes().endswith(jpeg))
                time.sleep(.9)
                status=json.loads((folder/'marker-status.json').read_text());self.assertEqual(status['state'],'waiting')
            finally:
                process.terminate();process.communicate(timeout=5)
