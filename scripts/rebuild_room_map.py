"""Rebuild a persistent experimental room cloud from checked cross-session matches.

No ICP guessing: independent maps need ORB landmark descriptor matches and a
robust 3D similarity fit. Unaligned maps remain separately viewable in the app.
"""
import argparse,json,sys,time
from pathlib import Path
import cv2,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
from fusion_geometry import similarity
from marker_mapping import load_constraints,anchor_transform,marker_registration

def registration(source,target,sd,td):
    if len(sd)<20 or len(td)<20:return None,'Not enough descriptor-backed landmarks'
    matcher=cv2.BFMatcher(cv2.NORM_HAMMING)
    forward={m.queryIdx:m.trainIdx for pair in matcher.knnMatch(sd,td,k=2) if len(pair)==2 for m,n in [pair] if m.distance<.7*n.distance and m.distance<60}
    backward={m.queryIdx:m.trainIdx for pair in matcher.knnMatch(td,sd,k=2) if len(pair)==2 for m,n in [pair] if m.distance<.7*n.distance and m.distance<60}
    pairs=[(i,j) for i,j in forward.items() if backward.get(j)==i]
    if len(pairs)<20:return None,'Too few unique matching landmarks'
    x=source[[i for i,j in pairs]];y=target[[j for i,j in pairs]]
    radius=float(np.median(np.linalg.norm(y-np.median(y,axis=0),axis=1)))
    if radius<1e-6:return None,'Insufficient spatial extent'
    gate=.04*radius;rng=np.random.default_rng(11);best=None
    # Reserve descriptor matches for an independent registration check.
    train=np.array([i for i in range(len(x)) if i%5]);held=np.array([i for i in range(len(x)) if not i%5])
    for _ in range(1500):
        ids=rng.choice(train,3,replace=False)
        if np.linalg.matrix_rank(x[ids]-x[ids].mean(0),tol=1e-7)<2:continue
        try:s,r,t=similarity(x[ids],y[ids])
        except (ValueError,np.linalg.LinAlgError):continue
        if not .05<s<20:continue
        errors=np.linalg.norm(s*x@r.T+t-y,axis=1);good=errors<gate
        if best is None or good[train].sum()>best[0][train].sum():best=(good,s,r,t)
    if best is None:return None,'No consistent 3D transform'
    good,s,r,t=best
    # Descriptor matches contain outliers across flights. Require substantial
    # independent support instead of assuming almost all matches are correct.
    if good[train].sum()<20 or good[train].mean()<.3:return None,f'Insufficient training geometry: {good[train].sum()}/{len(train)} matching landmarks'
    try:s,r,t=similarity(x[train[good[train]]],y[train[good[train]]])
    except (ValueError,np.linalg.LinAlgError):return None,'Degenerate registration'
    errors=np.linalg.norm(s*x@r.T+t-y,axis=1)
    good=errors<gate
    if good[held].sum()<6 or good[held].mean()<.25:return None,f'Independent geometry rejected: {good[held].sum()}/{len(held)} held-out landmarks'
    supported=x[train[good[train]]];extent=np.linalg.svd(supported-supported.mean(0),compute_uv=False)
    if len(extent)<2 or extent[1]<extent[0]*.05:return None,'Matching landmarks cover too narrow a region'
    held_error=float(np.median(errors[held][good[held]]))
    if held_error>gate*.7:return None,'Held-out alignment uncertainty too high'
    return {'scale':s,'rotation':r,'translation':t,'matches':len(pairs),'inliers':int(good.sum()),'heldout_inliers':int(good[held].sum()),'heldout_total':len(held),'heldout_median_error':held_error,'threshold':gate,'correspondences':[pair for pair,ok in zip(pairs,good) if ok]},None

def refine_alignments(aligned,items):
    """Anchor-fixed joint similarity refinement from independently checked overlaps."""
    edges=[];transforms=[dict(t) for _,_,t in aligned]
    def apply(p,t):return t['scale']*p@t['rotation'].T+t['translation']
    for i,(path,_,_) in enumerate(aligned):
        if aligned[i][1].get('image_relocalized'):continue
        a=items[path.name]
        for j in range(i):
            if aligned[j][1].get('image_relocalized'):continue
            b=items[aligned[j][0].name]
            match,_=registration(a[2],b[2],a[3],b[3])
            if match is None:continue
            pairs=np.asarray(match['correspondences'],int)
            x=a[2][pairs[:,0]];y=b[2][pairs[:,1]]
            error=np.median(np.linalg.norm(apply(x,transforms[i])-apply(y,transforms[j]),axis=1))
            # A locally plausible match must also agree with the connected room.
            if error>max(match['threshold']*transforms[j]['scale']*3,1e-6):continue
            edges.append((i,j,x,y))
    def cost(ts):return float(np.mean([np.mean(np.sum((apply(x,ts[i])-apply(y,ts[j]))**2,axis=1)) for i,j,x,y in edges])) if edges else 0.
    before=cost(transforms);initial=[dict(t) for t in transforms]
    for _ in range(12):
        for i in range(1,len(transforms)):
            if transforms[i].get('marker_constrained'):continue
            source=[];target=[]
            for a,b,x,y in edges:
                if a==i:source.append(x);target.append(apply(y,transforms[b]))
                elif b==i:source.append(y);target.append(apply(x,transforms[a]))
            if not source:continue
            try:s,r,t=similarity(np.concatenate(source),np.concatenate(target))
            except (ValueError,np.linalg.LinAlgError):continue
            if not .5<s/initial[i]['scale']<2:continue
            transforms[i]=dict(transforms[i],scale=s,rotation=r,translation=t)
    after=cost(transforms)
    if after>before+1e-12:transforms=initial;after=before
    return [(path,data,t) for (path,data,_),t in zip(aligned,transforms)],{'overlap_edges':len(edges),'error_before':float(np.sqrt(before)),'error_after':float(np.sqrt(after)),'anchor_fixed':True}

def read_map(path):
    d=json.loads(path.read_text());p=np.asarray(d.get('points',[]),float).reshape(-1,3)
    if len(p)<6 or not np.isfinite(p).all():return None
    desc=d.get('landmark_descriptors',[]);indices=[i for i,x in enumerate(desc[:len(p)]) if isinstance(x,list) and len(x)==32]
    indices=indices[::max(1,int(np.ceil(len(indices)/12000)))]
    dp=p[indices];ds=np.array([desc[i] for i in indices],np.uint8).reshape(-1,32)
    surface=np.empty((0,3));floor=path.with_name('floorplan.json')
    if floor.exists():
        f=json.loads(floor.read_text())
        if f.get('map_origin')==d.get('map_origin'):
            surface=np.asarray(f.get('surface_points',[]),float).reshape(-1,3)
            if f.get('world_frame')!='slam_arbitrary':
                trans=f.get('native_from_slam')
                if trans and trans['scale']>0:surface=(surface-np.array(trans['translation']))@np.array(trans['rotation'])/trans['scale']
                else:surface=np.empty((0,3))
    return d,p,dp,ds,surface

def rebuild(room):
    previous={};dest=room/'room-map.json'
    try:previous=json.loads(dest.read_text())
    except (OSError,ValueError):pass
    maps=[]
    try:excluded=set(json.loads((room/'superseded-captures.json').read_text()))
    except (OSError,ValueError):excluded=set()
    for path in (room/'maps').glob('*/map.json'):
        if path.parent.name in excluded:continue
        try:
            item=read_map(path)
            if item:
                item[0]['_marker_constraints']=load_constraints(path.parent,item[0])
                maps.append((path,item))
        except (OSError,ValueError):continue
    maps.sort(key=lambda x:(x[0].parent.name!=previous.get('anchor_id'),x[0].stat().st_mtime))
    clouds=[];rows=[];target_points=[];target_desc=[];paths=[];anchor=None;aligned=[]
    pending=maps
    while pending:
        deferred=[];made_progress=False
        for path,(d,p,dp,ds,surface) in pending:
            key=path.parent.name
            if anchor is None:
                anchor=key;transform=anchor_transform(d['_marker_constraints']) or {'scale':1.,'rotation':np.eye(3),'translation':np.zeros(3),'matches':0,'inliers':0,'heldout_median_error':0};reason=None
            else:
                transform,reason=registration(dp,np.concatenate(target_points),ds,np.concatenate(target_desc)) if target_desc else (None,'Anchor lacks matching descriptors; reprocess its flight')
                # Repeated landmarks in a merged descriptor pool can fail the
                # uniqueness ratio test. Also search each connected flight alone.
                if transform is None:
                    candidates=[]
                    for peer,peer_data,world in aligned:
                        if peer_data.get('image_relocalized'):continue
                        peer_item=next(item for file,item in maps if file.parent==peer)
                        relative,_=registration(dp,peer_item[2],ds,peer_item[3])
                        if relative is not None:
                            candidates.append(dict(relative,scale=world['scale']*relative['scale'],rotation=world['rotation']@relative['rotation'],translation=world['scale']*world['rotation']@relative['translation']+world['translation']))
                    if candidates:transform=max(candidates,key=lambda t:t['inliers']);reason=None
                marker_candidates=[]
                for peer,peer_data,world in aligned:
                    relative,_=marker_registration(d['_marker_constraints'],peer_data['_marker_constraints'])
                    if relative is not None:
                        candidate=dict(relative,scale=world['scale']*relative['scale'],rotation=world['rotation']@relative['rotation'],translation=world['scale']*world['rotation']@relative['translation']+world['translation'])
                        factor=peer_data['_marker_constraints']['scale_m_per_slam_unit']/world['scale']
                        marker_candidates.append((candidate,factor))
                if marker_candidates:
                    candidate,factor=max(marker_candidates,key=lambda p:p[0]['inliers'])
                    centers=np.array([m['position'] for m in d['_marker_constraints']['markers']])
                    if transform is not None and np.max(np.linalg.norm((transform['scale']*centers@transform['rotation'].T+transform['translation'])-(candidate['scale']*centers@candidate['rotation'].T+candidate['translation']),axis=1))*factor>.15:
                        transform=None;reason='Marker and visual registration disagree; capture kept separate'
                    else:transform=candidate;reason=None
                if transform is not None and d['_marker_constraints'].get('state')=='checked':
                    source_markers={m['id']:m for m in d['_marker_constraints']['markers']}
                    for _,peer_data,world in aligned:
                        c=peer_data['_marker_constraints']
                        if c.get('state')!='checked':continue
                        factor=c['scale_m_per_slam_unit']/world['scale']
                        expected=world['scale']*d['_marker_constraints']['scale_m_per_slam_unit']/c['scale_m_per_slam_unit']
                        conflict=abs(transform['scale']/expected-1)>.1
                        for marker in c['markers']:
                            if marker['id'] not in source_markers:continue
                            source=np.array(source_markers[marker['id']]['position']);target=np.array(marker['position'])
                            delta=transform['scale']*transform['rotation']@source+transform['translation']-(world['scale']*world['rotation']@target+world['translation'])
                            conflict=conflict or np.linalg.norm(delta)*factor>.15
                        if conflict:
                            transform=None;reason='Known-size marker constraints disagree with registration; capture kept separate';break
            if transform is None:deferred.append((path,(d,p,dp,ds,surface),reason));continue
            made_progress=True
            def apply(x):return transform['scale']*x@transform['rotation'].T+transform['translation']
            aligned.append((path.parent,d,transform))
            clouds.append(apply(np.concatenate([p,surface])))
            if not d.get('image_relocalized'):target_points.append(apply(dp));target_desc.append(ds)
            route=np.asarray(d.get('cameras',[]),float).reshape(-1,3);paths.append({'map_id':key,'points':apply(route).tolist()})
            rows.append({'map_id':key,'aligned':True,'landmarks':len(p),'surface_samples':len(surface),'recovery':d.get('recovery'),'tracking':{k:d.get(k) for k in ['processed_frames','tracked_frames','untracked_frames','tracking_losses','image_width','image_height','mean_feed_seconds']},'transform':{k:(v.tolist() if isinstance(v,np.ndarray) else v) for k,v in transform.items()}})
        if not made_progress:
            rows.extend({'map_id':path.parent.name,'aligned':False,'reason':reason,'tracking':{k:item[0].get(k) for k in ['processed_frames','tracked_frames','untracked_frames','tracking_losses','image_width','image_height','mean_feed_seconds']}} for path,item,reason in deferred)
            break
        pending=[(path,item) for path,item,reason in deferred]
    aligned,refinement=refine_alignments(aligned,{path.parent.name:item for path,item in maps})
    try:
        from room_bundle import refine_overlap
        if any(t.get('marker_constrained') for _,_,t in aligned):bundle={'state':'skipped','reason':'Preserving checked marker constraints; unconstrained overlap refinement not applied'}
        else:aligned,bundle=refine_overlap(aligned,{path.parent.name:item for path,item in maps})
    except Exception as error:
        bundle={'state':'unavailable','reason':str(error)}
    clouds=[];paths=[]
    for path,d,t in aligned:
        item=next(item for file,item in maps if file.parent==path)
        def apply(x):return t['scale']*x@t['rotation'].T+t['translation']
        # Reused localization landmarks are not independent geometry votes.
        if not d.get('image_relocalized'):clouds.append(apply(np.concatenate([np.asarray(d['points']),item[4]])))
        paths.append({'map_id':path.name,'points':apply(np.asarray(d.get('cameras',[]),float).reshape(-1,3)).tolist()})
        next(row for row in rows if row['map_id']==path.name)['transform']={k:(v.tolist() if isinstance(v,np.ndarray) else v) for k,v in t.items()}
    cloud=np.concatenate(clouds) if clouds else np.empty((0,3));cloud=cloud[np.isfinite(cloud).all(axis=1)]
    voxel=0.;evidence=[]
    if len(cloud):
        lo,hi=np.quantile(cloud,[.01,.99],axis=0);voxel=max(float(np.max(hi-lo))/180,1e-6)
        cells={}
        # Rebuild from one latest snapshot per source, so polling never adds votes.
        for source,points in enumerate(clouds):
            for point in points:
                if not np.isfinite(point).all():continue
                key=tuple(np.floor(point/voxel).astype(int));entry=cells.setdefault(key,[np.zeros(3),0,set()]);entry[0]+=point;entry[1]+=1;entry[2].add(source)
        evidence=[[*v[0]/v[1],len(v[2])] for v in cells.values()]
        if len(evidence)>18000:evidence=evidence[::int(np.ceil(len(evidence)/18000))]
    result={'state':'ready' if evidence else 'waiting','updated':time.time(),'anchor_id':anchor,'units':'arbitrary anchor-map units','points':evidence,'paths':paths,'sessions':rows,'voxel_size':voxel,'aligned_maps':sum(x['aligned'] for x in rows),'separate_maps':sum(not x['aligned'] for x in rows),'note':'Experimental observed surfaces. Repeated-session support is not occupancy probability. Blank space is unknown; metric scale and clearance are not verified.'}
    marker_rows=[]
    for path,data,transform in aligned:
        constraints=data['_marker_constraints']
        for marker in constraints.get('markers',[]) if constraints.get('state')=='checked' else []:
            marker_rows.append({'id':marker['id'],'map_id':path.name,'position':(transform['scale']*transform['rotation']@np.array(marker['position'])+transform['translation']).tolist(),
                'rotation':(transform['rotation']@np.array(marker['rotation'])).tolist(),'scatter_p95_m':marker['scatter_p95_m'],'observations':marker['observations']})
    metric=bool(aligned and aligned[0][2].get('marker_constrained'))
    result['marker_mapping']={'state':'checked_constraints' if marker_rows else 'unavailable','markers':marker_rows,
        'captures':[{'map_id':path.parent.name,**item[0]['_marker_constraints']} for path,item in maps],
        'metric_scale_applied':metric,'navigation_validated':False,'note':'Known-size stationary markers constrain scale and checked cross-capture registration. Missing views remain unknown.'}
    if metric:result['units']='marker-scaled metres (experimental; navigation unverified)'
    result['coordinate_frame_id']=str(anchor)+(' / marker-metres' if metric else ' / arbitrary')
    result['alignment_refinement']=refinement
    result['overlap_bundle_adjustment']=bundle
    # The sparse view stays usable when the optional dense dependencies are absent.
    if aligned and voxel>0 and any((path/'source.json').exists() for path,_,_ in aligned):
        try:
            from dense_reconstruction import reconstruct
            dense,semantics=reconstruct(room,aligned,max(voxel*2,1e-5),units=result['units'])
            result['dense']=dense;result['semantic_points']=semantics[::max(1,int(np.ceil(len(semantics)/12000)))]
            for row in rows:row['integrated_depth_frames']=sum(frame['map_id']==row['map_id'] for frame in dense.get('frames',[]))
        except ImportError as error:result['dense']={'state':'unavailable','reason':str(error),'planning_ready':False}
        except Exception as error:
            import traceback;traceback.print_exc()
            result['dense']={'state':'error','reason':str(error),'planning_ready':False}
    temp=dest.with_suffix('.tmp');temp.write_text(json.dumps(result,allow_nan=False));temp.replace(dest);print(f'Room rebuilt: {len(evidence)} cells, {result["aligned_maps"]} aligned / {result["separate_maps"]} separate maps',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--room',type=Path,required=True);a=p.parse_args();rebuild(a.room)
