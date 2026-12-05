"""Recheck saved stationary reference images locally; never calibrates flight."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'vision'))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--tests',type=Path,default=ROOT/'runtime/live/distance-tests')
    args=parser.parse_args()
    import cv2,numpy as np,torch
    from room_models import IndoorDepth
    torch.set_num_threads(2);cv2.setNumThreads(1)
    model=IndoorDepth();rows=[]
    for file in sorted(args.tests.glob('*.json')):
        record=json.loads(file.read_text());image=cv2.imread(str(file.with_suffix('.jpg')))
        if image is None or not record.get('samples'):continue
        row={'test':file.name,'expected_m':record['expected_m'],'variants':[]}
        for size in (266,518):
            rgb=cv2.cvtColor(image,cv2.COLOR_BGR2RGB)
            inputs=model.processor(images=rgb,size={'height':size,'width':size},return_tensors='pt').to(model.device)
            begin=time.monotonic()
            with torch.inference_mode():raw=model.model(**inputs).predicted_depth[:,None]
            elapsed=time.monotonic()-begin
            for mode in ('bilinear','bicubic'):
                depth=torch.nn.functional.interpolate(raw,size=image.shape[:2],mode=mode,align_corners=False)[0,0].cpu().numpy()
                h,w=depth.shape;prediction=float(np.median(depth[int(h*.45):int(h*.55),int(w*.45):int(w*.55)]))
                row['variants'].append({'input_target':size,'tensor_shape':list(inputs['pixel_values'].shape),'interpolation':mode,'prediction_m':prediction,'error_m':prediction-record['expected_m'],'inference_seconds':elapsed})
        rows.append(row);print(json.dumps(row),flush=True)
    output={'model_config':model.model.config.to_dict(),'processor':model.processor.to_dict(),'device':model.device,
            'note':'One saved JPEG per test, not all original frames. No flight approval or fitted correction.','results':rows}
    target=args.tests/'preprocessing-audit.json'
    target.write_text(json.dumps(output,indent=2,default=str));print('Saved',target)

if __name__=='__main__':main()
