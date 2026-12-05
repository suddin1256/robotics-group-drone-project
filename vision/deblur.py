"""Optional offline NAFNet experiment. No network calls during inference."""
import hashlib,json,sys,time
from pathlib import Path
import cv2,numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
WEIGHTS=ROOT/'vision/models/nafnet-gopro-width32.pth'
MARKER=ROOT/'vision/models/deblur-ready.json'
SHA256='19394e6155d12ef6371d1d57496f87f0ec88f92bdffa27c0792690722d5d1a5c'
URL='https://drive.usercontent.google.com/download?id=1Fr2QadtDCEXg6iwWX8OzeZLbHOx2t5Bj&export=download&confirm=t'

def ready():return WEIGHTS.is_file() and MARKER.is_file()

class Deblur:
    def __init__(self,device=None):
        import torch
        from third_party.nafnet.arch import NAFNet
        if not WEIGHTS.exists():raise ValueError('Prepare the optional deblur model while online first')
        if hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()!=SHA256:raise ValueError('Deblur checkpoint checksum mismatch')
        torch.set_num_threads(2)
        self.torch=torch;self.device=device or ('mps' if torch.backends.mps.is_available() else 'cpu')
        self.model=NAFNet(width=32,enc_blk_nums=[1,1,1,28],middle_blk_num=1,dec_blk_nums=[1,1,1,1])
        checkpoint=torch.load(WEIGHTS,map_location='cpu',weights_only=True)
        self.model.load_state_dict(checkpoint.get('params',checkpoint),strict=True)
        self.model.to(self.device).eval()
    def restore(self,image):
        """Context tiles bound memory; output stays at the original dimensions."""
        torch=self.torch;h,w=image.shape[:2];output=np.empty_like(image)
        for y in range(0,h,192):
            for x in range(0,w,192):
                left=max(0,x-32);top=max(0,y-32);right=min(w,x+224);bottom=min(h,y+224)
                rgb=cv2.cvtColor(image[top:bottom,left:right],cv2.COLOR_BGR2RGB)
                tensor=torch.from_numpy(rgb.copy()).permute(2,0,1).float()[None]/255
                try:
                    with torch.inference_mode():result=self.model(tensor.to(self.device))
                except RuntimeError:
                    if self.device!='mps':raise
                    self.device='cpu';self.model.to('cpu')
                    with torch.inference_mode():result=self.model(tensor)
                patch=(result[0].clamp(0,1).permute(1,2,0).cpu().numpy()*255).round().astype(np.uint8)
                patch=cv2.cvtColor(patch,cv2.COLOR_RGB2BGR)
                rows=min(192,h-y);cols=min(192,w-x);output[y:y+rows,x:x+cols]=patch[y-top:y-top+rows,x-left:x-left+cols]
        return output

def prepare():
    if not WEIGHTS.exists():
        import requests
        WEIGHTS.parent.mkdir(parents=True,exist_ok=True);temp=WEIGHTS.with_suffix('.part')
        with requests.get(URL,stream=True,timeout=(15,120)) as response:
            response.raise_for_status()
            with temp.open('wb') as stream:
                for block in response.iter_content(1024*1024):stream.write(block)
        if hashlib.sha256(temp.read_bytes()).hexdigest()!=SHA256:raise ValueError('Downloaded checkpoint checksum mismatch')
        temp.replace(WEIGHTS)
    started=time.monotonic();model=Deblur();model.restore(np.zeros((48,48,3),np.uint8))
    data={'model':'NAFNet-GoPro-width32','device':model.device,'sha256':SHA256,'prepared':time.time(),'warmup_seconds':time.monotonic()-started,'scope':'optional offline recovery only; no uploads'}
    MARKER.write_text(json.dumps(data));print(json.dumps(data),flush=True)

if __name__=='__main__':prepare()
