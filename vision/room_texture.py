"""Bake photographed colors into triangle tiles after depth/visibility checks."""
import time
import cv2,numpy as np

def texture_mesh(room,vertices,triangles,frames,voxel,size=4096,tile=16):
    count=len(triangles)
    if not count or not frames:return {'state':'unavailable','textured_triangles':0}
    columns=size//tile;capacity=columns**2;step=max(1,int(np.ceil(count/capacity)))
    selected=np.arange(0,count,step);faces=triangles[selected];centers=vertices[faces].mean(axis=1)
    scores=np.zeros(len(faces));chosen=np.full(len(faces),-1,int);source_uv=np.zeros((len(faces),3,2),np.float32)
    for index,frame in enumerate(frames):
        pose=frame['pose'];k=frame['k'];image=frame['rgb'];depth=frame['depth'];h,w=depth.shape
        camera=(vertices-pose[:3,3])@pose[:3,:3];z=camera[:,2]
        uv=(camera@k.T)/np.maximum(z[:,None],1e-8);uv=uv[:,:2]
        coords=np.rint(uv).astype(np.int64);valid=(z>1e-5)&(coords[:,0]>=1)&(coords[:,0]<w-1)&(coords[:,1]>=1)&(coords[:,1]<h-1)
        ids=np.flatnonzero(valid);measured=depth[coords[ids,1],coords[ids,0]]
        valid[ids]=(measured>0)&(np.abs(measured-z[ids])<np.maximum(voxel*2,z[ids]*.04))
        good=valid[faces].all(axis=1);projected=uv[faces]
        a=projected[:,1]-projected[:,0];b=projected[:,2]-projected[:,0]
        area=np.abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])*.5
        # Sharpness is a preference, not a claim that restored detail is real.
        score=np.sqrt(area)*np.clip(frame['sharpness']/100,.3,3)
        take=good&(area>=.4)&(score>scores)
        chosen[take]=index;source_uv[take]=projected[take];scores[take]=score[take]
    atlas=np.zeros((size,size,3),np.uint8);tiles=np.full(count,-1,int);destination=np.array([[1,1],[tile-2,1],[1,tile-2]],np.float32)
    used=0
    for face_index,frame_index in enumerate(chosen):
        if frame_index<0:continue
        transform=cv2.getAffineTransform(source_uv[face_index],destination)
        patch=cv2.warpAffine(frames[frame_index]['rgb'],transform,(tile,tile),flags=cv2.INTER_LINEAR)
        x=(used%columns)*tile;y=(used//columns)*tile;atlas[y:y+tile,x:x+tile]=patch
        tiles[selected[face_index]]=used;used+=1
    if not used:return {'state':'unavailable','textured_triangles':0}
    target=room/'room-texture.jpg';temporary=room/'room-texture.tmp.jpg'
    if not cv2.imwrite(str(temporary),atlas,[cv2.IMWRITE_JPEG_QUALITY,94]):raise OSError('Could not write room texture')
    temporary.replace(target)
    return {'state':'ready','file':'room-texture.jpg','version':str(time.time_ns()),'tile_size':tile,'columns':columns,'tiles':tiles.tolist(),'textured_triangles':used,'total_triangles':count,'note':'Photographs projected only where measured/predicted surface depths agree; not AI-completed geometry'}
