"""Resolution-aware offline camera settings; scaling is not calibration validation."""
import re

def camera_config(text,width,height,quality=False):
    def number(key):return float(re.search(r'^\s*'+key+r':\s*([-+\d.eE]+)',text,re.M).group(1))
    sx=width/number('cols');sy=height/number('rows')
    values={'cols':width,'rows':height,'fx':number('fx')*sx,'fy':number('fy')*sy,
            'cx':number('cx')*sx,'cy':number('cy')*sy}
    if quality:values.update(ini_fast_threshold=15,min_fast_threshold=5)
    for key,value in values.items():
        text=re.sub(r'^(\s*'+key+r':)\s*[^\n]+',lambda m:m[1]+' '+str(value),text,flags=re.M)
    return text
