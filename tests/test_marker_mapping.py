import unittest
import numpy as np
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from vision.marker_mapping import constraints_from_rows,marker_registration,anchor_transform


def rows():
    result=[]
    for i in range(80):
        camera=np.array([i*.015,np.sin(i*.1)*.1,0.])
        for id,point in [(0,np.array([1.,0.,2.])),(1,np.array([2.,0.,2.]))]:
            result.append({'stamp':i,'id':id,'camera':camera,'offset':point-2*camera,'rotation':np.eye(3)})
    return result


class MarkerMappingTests(unittest.TestCase):
    def test_metric_scale_and_floor_mount_anchor(self):
        result=constraints_from_rows(rows());self.assertEqual(result['state'],'checked')
        self.assertAlmostEqual(result['scale_m_per_slam_unit'],2.)
        self.assertEqual(len(result['markers']),2)
        anchor=anchor_transform(result);self.assertAlmostEqual(anchor['scale'],2.)
        wall=next(m for m in result['markers'] if m['id']==1)
        world=anchor['scale']*anchor['rotation']@wall['position']+anchor['translation']
        self.assertAlmostEqual(world[2],1.3612277777777777)
    def test_later_disagreement_rejects_scale(self):
        data=rows()
        for r in data[int(len(data)*.6):]:r['offset']=r['offset']+np.array([.5,0,0])
        self.assertEqual(constraints_from_rows(data)['state'],'rejected')
    def test_two_shared_markers_recover_similarity(self):
        target=constraints_from_rows(rows());source=dict(target,scale_m_per_slam_unit=4.)
        angle=.4;rotation=np.array([[np.cos(angle),-np.sin(angle),0],[np.sin(angle),np.cos(angle),0],[0,0,1.]])
        translation=np.array([3.,2.,1.]);source['markers']=[]
        for m in target['markers']:
            source['markers'].append(dict(m,position=((np.array(m['position'])-translation)@rotation/2).tolist(),rotation=(rotation.T@np.array(m['rotation'])).tolist()))
        fit,reason=marker_registration(source,target);self.assertIsNone(reason)
        self.assertAlmostEqual(fit['scale'],2.);np.testing.assert_allclose(fit['rotation'],rotation,atol=1e-8);np.testing.assert_allclose(fit['translation'],translation,atol=1e-8)
    def test_single_marker_cannot_merge_captures(self):
        target=constraints_from_rows(rows());source=dict(target,markers=target['markers'][:1])
        fit,reason=marker_registration(source,target);self.assertIsNone(fit);self.assertIn('two shared',reason)
    def test_shared_marker_can_veto_an_inconsistent_descriptor_merge(self):
        from scripts import rebuild_room_map as roommap
        rng=np.random.default_rng(8);points=rng.normal(size=(60,3));descriptors=rng.integers(0,256,(60,32),dtype=np.uint8)
        target=constraints_from_rows(rows());target=dict(target,markers=target['markers'][:1])
        wrong=dict(target,markers=[dict(target['markers'][0],position=(np.array(target['markers'][0]['position'])+[1,0,0]).tolist())])
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name in ['a','b']:
                folder=root/'maps'/name;folder.mkdir(parents=True)
                (folder/'map.json').write_text(json.dumps({'points':points.tolist(),'landmark_descriptors':descriptors.tolist(),'cameras':[]}))
            with patch.object(roommap,'load_constraints',side_effect=lambda path,data:target if path.name=='a' else wrong):roommap.rebuild(root)
            result=json.loads((root/'room-map.json').read_text())
            self.assertEqual(result['aligned_maps'],1);self.assertEqual(result['separate_maps'],1)
