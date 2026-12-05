"""Read a bag directly into ordered SLAM input. No ROS node, publishing, Wi-Fi, or flight."""
import argparse,json,struct,shutil
from pathlib import Path
import rosbag2_py
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import Image,CompressedImage
from std_msgs.msg import String
from cv_bridge import CvBridge

def extract(bag,folder,quality='standard'):
    import cv2,numpy as np
    from slam_quality import camera_config
    folder.mkdir(parents=True,exist_ok=True);telemetry=folder/'frame-telemetry';telemetry.mkdir(exist_ok=True)
    reader=rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id='mcap'),rosbag2_py.ConverterOptions('cdr','cdr'))
    topics={t.name:t.type for t in reader.get_all_topics_and_types()}
    if topics.get('/tello/image_raw')!='sensor_msgs/msg/Image':raise ValueError('Recording has no supported camera images')
    if '/tello/image_metadata' in topics and topics['/tello/image_metadata']!='std_msgs/msg/String':raise ValueError('Unexpected telemetry metadata type')
    previews=folder/'source-previews';previews.mkdir(exist_ok=True)
    dimensions=None;preview_count=0
    if quality=='detail' and topics.get('/tello/preview/compressed')=='sensor_msgs/msg/CompressedImage':
        reader.set_filter(rosbag2_py.StorageFilter(topics=['/tello/preview/compressed']))
        while reader.has_next():
            _,payload,_=reader.read_next();message=deserialize_message(payload,CompressedImage)
            stamp=message.header.stamp.sec+message.header.stamp.nanosec/1e9
            image=cv2.imdecode(np.frombuffer(message.data,np.uint8),cv2.IMREAD_COLOR)
            if image is None:continue
            h,w=image.shape[:2]
            if dimensions is None and w>320:
                width=min(640,w);dimensions=(width,round(h*width/w))
            if dimensions and abs(w/h-dimensions[0]/dimensions[1])<.01:
                if shutil.disk_usage(folder).free<512*1024**2:raise ValueError('Not enough disk space for high-quality images')
                (previews/f'{round(stamp*1e6)}.jpg').write_bytes(bytes(message.data));preview_count+=1
        reader=rosbag2_py.SequentialReader()
        reader.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id='mcap'),rosbag2_py.ConverterOptions('cdr','cdr'))
    reader.set_filter(rosbag2_py.StorageFilter(topics=['/tello/image_raw','/tello/image_metadata']))
    target=dimensions;matched=0;fallback=0
    converter=CvBridge();index=[];previous=-1
    with (folder/'slam-input.bin').open('wb') as stream:
        while reader.has_next():
            topic,payload,_=reader.read_next()
            if topic=='/tello/image_metadata':
                data=json.loads(deserialize_message(payload,String).data)
                (telemetry/f'{round(data["image_stamp_ns"]/1000)}.json').write_text(json.dumps(data));continue
            message=deserialize_message(payload,Image);stamp=message.header.stamp.sec+message.header.stamp.nanosec/1e9
            if stamp<=previous:raise ValueError('Camera timestamps are not strictly increasing')
            frame=converter.imgmsg_to_cv2(message,desired_encoding='bgr8')
            if target is None:target=(min(frame.shape[1],320),round(frame.shape[0]*min(frame.shape[1],320)/frame.shape[1]))
            source=previews/f'{round(stamp*1e6)}.jpg'
            native=cv2.imread(str(source)) if source.exists() else None
            if native is not None:frame=native;matched+=1
            else:fallback+=1
            frame=cv2.resize(frame,target,interpolation=cv2.INTER_AREA)
            if len(index)%100==0 and shutil.disk_usage(folder).free<512*1024**2:raise ValueError('Less than 512 MiB of disk space remains; extraction stopped')
            index.append({'stamp':stamp,'offset':stream.tell()});stream.write(struct.pack('<dII',stamp,*target)+frame.tobytes());previous=stamp
            if len(index)%100==0:(folder/'extraction-progress.json').write_text(json.dumps({'images':len(index)}))
    if not index:raise ValueError('Recording contains no images')
    config=folder.parent/'assets/tello_320_dense.yaml'
    config.write_text(camera_config(config.read_text(),*target,quality=quality=='detail'))
    report={'mode':quality,'width':target[0],'height':target[1],'images':len(index),'matched_high_quality':matched,'raw_fallback':fallback,'available_previews':preview_count,'calibration_verified':False,'note':'Original timestamps preserved. Higher resolution does not restore missing detail in fallback images.'}
    (folder/'image-quality.json').write_text(json.dumps(report))
    (folder/'frames-index.json').write_text(json.dumps(index));(folder/'slam-input.done').write_text(str(len(index)))
    print(f'Extracted {len(index)} original images and recorded image/telemetry metadata; no topics published.',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('bag',type=Path);p.add_argument('folder',type=Path);p.add_argument('--quality',choices=['standard','detail'],default='standard');a=p.parse_args();extract(a.bag,a.folder,a.quality)
