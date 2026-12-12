import ast
from pathlib import Path
import struct
import tempfile
import time
from types import SimpleNamespace
import unittest
from vision.frame_io import read_preview

ROOT=Path(__file__).resolve().parents[1]


class PreviewPacketTests(unittest.TestCase):
    def test_original_clock_and_jpeg_are_preserved_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'preview.bin';stamp=time.time()
            file.write_bytes(struct.pack('<dd',stamp,123.)+b'jpeg')
            captured,source,jpeg=read_preview(file)
            self.assertEqual(captured,stamp);self.assertEqual(source,123.);self.assertEqual(jpeg,b'jpeg')
            self.assertIsNone(read_preview(file,previous=stamp))
    def test_stale_and_invalid_header_never_produce_position_input(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'preview.bin'
            for stamp in [time.time()-2,float('nan')]:
                file.write_bytes(struct.pack('<dd',stamp,123.)+b'jpeg')
                self.assertIsNone(read_preview(file))
            file.write_bytes(b'broken');self.assertIsNone(read_preview(file))
    def test_bridge_stamps_compressed_preview_without_loading_ros(self):
        tree=ast.parse((ROOT/'ros/slam_frame_bridge.py').read_text())
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='FrameBridge')
        method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='receive_preview')
        with tempfile.TemporaryDirectory() as directory:
            namespace={'folder':Path(directory),'struct':struct,'time':time}
            exec(compile(ast.Module(body=[method],type_ignores=[]),'<preview-bridge>','exec'),namespace)
            stamp=time.time_ns();header=SimpleNamespace(stamp=SimpleNamespace(sec=stamp//10**9,nanosec=stamp%10**9),frame_id='camera|source_ns=123000000000')
            namespace['receive_preview'](SimpleNamespace(),SimpleNamespace(header=header,data=b'jpeg'))
            packet=read_preview(Path(directory)/'marker-preview.bin')
            self.assertEqual(packet[1],123.);self.assertEqual(packet[2],b'jpeg')
