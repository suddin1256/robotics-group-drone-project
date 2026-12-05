"""Recover existing depth keyframes by image-to-room localization. No drone or uploads."""
import argparse,json,sys,hashlib,time
from pathlib import Path
import cv2,numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'vision'),str(ROOT/'scripts')]
from local_app.store import Store,uid
from rebuild_room_map import read_map
from dense_reconstruction import camera_parameters,atomic
from map_relocalization import locate_image,static_feature_mask,verify_restored

def read(path):
    try:return json.loads(path.read_text())
    except (OSError,ValueError):return {}

def recover(store,room_id,capture_id,progress=None,use_deblur=False,max_deblur=8):
    room=store.root/'rooms'/room_id;combined=json.loads((room/'room-map.json').read_text());anchor=combined['anchor_id']
    original=room/'maps'/capture_id;source=json.loads((original/'source.json').read_text());live=Path(source['live'])
    k,d,w,h=camera_parameters(live.parent/'assets/tello_320_dense.yaml')
    points=[];descriptors=[]
    for row in combined['sessions']:
        if not row['aligned']:continue
        item=read_map(room/'maps'/row['map_id']/'map.json');transform=row['transform']
        # Do not recursively localize against earlier recovered frames.
        peer=json.loads((room/'maps'/row['map_id']/'source.json').read_text())
        if peer.get('image_relocalized'):continue
        peer_live=Path(peer['live']);dynamic=set()
        for detection_path in (peer_live/'depth-detections').glob('*.json'):
            detection=read(detection_path)
            if not any(o.get('label')=='person' for o in detection.get('objects',[])):continue
            observation=read(peer_live/'observations'/detection_path.name)
            mask=static_feature_mask(detection,(h,w));features=np.asarray(observation.get('features',[]))
            if features.ndim!=2 or features.shape[1]!=3:continue
            xy=np.rint(features[:,1:3]).astype(int);valid=(xy[:,0]>=0)&(xy[:,0]<w)&(xy[:,1]>=0)&(xy[:,1]<h)
            dynamic.update(int(f[0]) for f,p in zip(features[valid],xy[valid]) if mask[p[1],p[0]]==0)
        indices=[i for i,desc in enumerate(item[0].get('landmark_descriptors',[])[:len(item[1])]) if isinstance(desc,list) and len(desc)==32];indices=indices[::max(1,int(np.ceil(len(indices)/12000)))]
        keep=np.array([item[0]['landmark_ids'][i] not in dynamic for i in indices])
        points.append(transform['scale']*item[2][keep]@np.asarray(transform['rotation']).T+transform['translation']);descriptors.append(item[3][keep])
    if not points:raise ValueError('No aligned room landmarks')
    points=np.concatenate(points);descriptors=np.concatenate(descriptors)
    origin=-float(json.loads((original/'map.json').read_text())['map_origin'])
    tag='image-relocalized-'+hashlib.sha256((anchor+capture_id).encode()).hexdigest()[:12];observations=live/tag/'observations';observations.mkdir(parents=True,exist_ok=True)
    reports=[];accepted=[];used=set();candidates=[]
    restoration={'enabled':bool(use_deblur),'attempted':0,'accepted':0,'state':'disabled'}
    def accept(packet,stamp,fitted,report):
        features=[]
        for pair,uv,valid in zip(fitted['pairs'],fitted['uv'],fitted['inlier_mask']):
            if valid:features.append([pair[1],*uv.tolist()]);used.add(pair[1])
        pose=fitted['pose'];atomic(observations/(packet.stem+'.json'),{'source_stamp':stamp,'map_origin':origin,'camera_to_world':pose.tolist(),'features':features})
        accepted.append((packet.stem,stamp,pose,report))
    for packet in sorted((live/'depth-frames').glob('*.npz')):
        if progress:progress()
        with np.load(packet,allow_pickle=False) as p:image=p['rgb'].copy();stamp=float(p['source_stamp'])
        if image.shape!=(h,w,3):continue
        mask=static_feature_mask(read(live/'depth-detections'/(packet.stem+'.json')),image.shape)
        fitted,report=locate_image(image,points,descriptors,k,d,mask);report['stamp']=stamp;reports.append(report)
        if fitted is None:
            if use_deblur:
                from reconstruction_audit import sharpness
                score=sharpness(image);report['sharpness']=score
                if 10<=score<=180 and report.get('matches',0)>=12:candidates.append((packet,stamp,report))
            continue
        accept(packet,stamp,fitted,report)
        print(f'Image localization: {len(reports)} checked / {len(accepted)} validated',flush=True)
    if use_deblur:
        from deblur import ready,Deblur,SHA256
        restoration['state']='model not prepared' if not ready() else 'no eligible failed frames'
        if ready() and candidates:
            started=time.monotonic()
            try:
                model=Deblur();budget=min(max_deblur,8 if model.device=='mps' else 4)
                cache=live/'restoration'/('nafnet-'+SHA256[:12]);cache.mkdir(parents=True,exist_ok=True)
                for packet,stamp,report in sorted(candidates,key=lambda c:-c[2].get('matches',0))[:budget]:
                    if progress:progress()
                    with np.load(packet,allow_pickle=False) as p:image=p['rgb'].copy()
                    key=packet.stem+'-'+hashlib.sha256(image.tobytes()).hexdigest()[:12]+'.png';path=cache/key
                    restored=cv2.imread(str(path)) if path.exists() else None
                    if restored is None:
                        restored=model.restore(image)
                        if not cv2.imwrite(str(path),restored):raise OSError('Could not cache restored candidate')
                    restoration['attempted']+=1;mask=static_feature_mask(read(live/'depth-detections'/(packet.stem+'.json')),image.shape)
                    fitted,trial=locate_image(restored,points,descriptors,k,d,mask)
                    if fitted is not None:fitted,trial=verify_restored(image,restored,fitted,points,k,d)
                    report['restoration_test']=trial
                    if fitted is not None:
                        report['restored_accepted']=True;accept(packet,stamp,fitted,report);restoration['accepted']+=1
                    print(f'Deblur retry: {restoration["attempted"]}/{budget} attempted, {restoration["accepted"]} original-pixel-verified recoveries',flush=True)
                restoration.update(state='finished',device=model.device,seconds=time.monotonic()-started)
            except (OSError,RuntimeError,ValueError) as error:restoration.update(state='unavailable; originals retained',error=str(error))
    accepted.sort(key=lambda a:a[1])
    audit={'checked':len(reports),'accepted':len(accepted),'frames':reports,'anchor_id':anchor,'source_capture':capture_id,'restoration':restoration}
    atomic(live/(tag+'.json'),audit)
    if len(accepted)<3:raise ValueError('Fewer than three independently validated camera views; recording kept separate')
    centers=np.array([pose[:3,3] for _,_,pose,_ in accepted]);radius=float(np.median(np.linalg.norm(points-np.median(points,axis=0),axis=1)))
    if np.linalg.norm(np.ptp(centers,axis=0))<radius*.01:raise ValueError('Validated views lack useful camera displacement')
    ids=sorted(used);data={'timestamp':time.time(),'frame_timestamp':accepted[-1][1],'map_origin':origin,'state':'Image-relocalized keyframes','points':points[ids].tolist(),'landmark_ids':ids,'landmark_descriptors':descriptors[ids].tolist(),'cameras':[pose[:3,3].tolist() for _,_,pose,_ in accepted],'camera_times':[stamp for _,stamp,_,_ in accepted],'image_relocalized':True,'recovery':{'checked_keyframes':len(reports),'validated_keyframes':len(accepted),'source_capture':capture_id,'restoration':restoration}}
    rows=store.rows('SELECT * FROM maps WHERE session_id=? AND origin=?',(source['session_id'],str(origin)))
    key=rows[0]['id'] if rows else uid();folder=room/'maps'/key;folder.mkdir(exist_ok=True)
    atomic(folder/'map.json',data)
    atomic(folder/'source.json',dict(source,image_relocalized=True,localization_only_landmarks=True,source_capture=capture_id,observation_dir=tag+'/observations',depth_stamps=[stem for stem,_,_,_ in accepted],anchor_id=anchor))
    with store.connect() as db:db.execute('INSERT INTO maps VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(session_id,origin) DO UPDATE SET updated=excluded.updated,landmarks=excluded.landmarks,state=excluded.state',(key,room_id,source['session_id'],str(origin),str(folder),time.time(),len(ids),data['state']))
    return key,audit

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--store',type=Path,required=True);parser.add_argument('--room',required=True);parser.add_argument('--capture',required=True);parser.add_argument('--deblur',action='store_true');args=parser.parse_args()
    key,audit=recover(Store(args.store),args.room,args.capture,use_deblur=args.deblur);print(json.dumps({'capture':key,'accepted':audit['accepted'],'checked':audit['checked'],'restoration':audit['restoration']}),flush=True)
