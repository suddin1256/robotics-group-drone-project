"""Publish current model evidence as ROS data. Never controls a drone."""
import json,os,time,signal,math
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import String
from step_motion import MotionSamples
from tracking_health import TrackingHealth
from surface_monitor import SurfaceMonitor,tof_records,range_geometry

def read(path):
    try:
        data=json.loads(path.read_text());return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}

class AvoidanceBridge(Node):
    def __init__(self):
        super().__init__('tello_avoidance_evidence')
        self.folder=Path(os.environ['TELLO_RUNTIME_DIR']);self.camera_stamp=0
        self.motion={}
        self.motion_samples=MotionSamples()
        self.surface_monitor=SurfaceMonitor();self.height_signals={};self.reported_height=None;self.reported_height_stamp=0
        self.tracking_health=TrackingHealth();self.visual_observation={};self.visual_file=None;self.last_visual_scan=0.
        self.publisher=self.create_publisher(String,'/tello/avoidance_observation',1)
        self.images=self.create_subscription(Image,'/tello/image_raw',self.image,qos_profile_sensor_data)
        self.logs=self.create_subscription(String,'/tello/raw_log',self.motion_sample,1)
        self.flight_height=self.create_subscription(String,'/tello/telemetry',self.flight_sample,1)
        self.create_timer(.1,self.tick)
    def image(self,msg):self.camera_stamp=msg.header.stamp.sec*10**9+msg.header.stamp.nanosec
    def flight_sample(self,msg):
        try:
            data=json.loads(msg.data);height=data.get('state',{}).get('height')
            self.reported_height=height*.1 if type(height) in (int,float) and math.isfinite(height) else None
            self.reported_height_stamp=data.get('received_stamp_ns',0)
        except (ValueError,TypeError):pass
    def motion_sample(self,msg):
        try:
            sample=json.loads(msg.data);self.motion_samples.update(sample);self.motion=self.motion_samples.motion
            for reading in tof_records(sample):
                z=self.motion.get('position_m',[None,None,None])[2] if abs(reading['stamp_ns']-self.motion.get('pose_stamp_ns',0))<=350_000_000 else None
                height=self.reported_height if abs(reading['stamp_ns']-self.reported_height_stamp)<=300_000_000 else None
                result=self.surface_monitor.update(reading,height,z)
                if result:self.height_signals=dict(result,**range_geometry(sample),native_visual_z_m=z,altitude_independently_validated=False)
        except (ValueError,TypeError):pass
    def tick(self):
        objects=read(self.folder/'avoidance-objects.json');depth=read(self.folder/'avoidance-depth.json')
        slam=read(self.folder/'map.json')
        now=time.time()
        if now-self.last_visual_scan>=.2:
            self.last_visual_scan=now
            newest=max((self.folder/'observations').glob('*.json'),default=None,key=lambda p:p.name)
            if newest!=self.visual_file:
                self.visual_file=newest;self.visual_observation=read(newest) if newest else {}
        health=self.tracking_health.update(slam,self.visual_observation,now)
        marker_status=read(self.folder/'marker-status.json')
        marker_age=now-marker_status.get('image_stamp_ns',0)/1e9
        heights=[m['wall_camera_height_estimate_m'] for m in marker_status.get('markers',[])
                 if m.get('stable_for_testing') and m.get('wall_camera_height_estimate_m') is not None] if -.1<=marker_age<=.3 else []
        height_signals=dict(self.height_signals,marker_camera_height_estimate_m=sorted(heights)[len(heights)//2] if heights else None,
                            marker_height_validated=False)
        # These JSON files come from model estimates, never calibrated range.
        # A future validated range provider must publish its own observation
        # contract, not relabel these estimates as trusted measurements.
        data={'stamp_ns':time.time_ns(),'camera_stamp_ns':self.camera_stamp,
              **self.motion,
              'objects_stamp_ns':objects.get('image_stamp_ns',0),
              'depth_stamp_ns':depth.get('image_stamp_ns',0),
              'person_in_corridor':objects.get('person_in_corridor') is True,
              'front_distance_m':depth.get('front_distance_m'),'coverage':depth.get('coverage',0),
              'range_validated':False,'tracking':slam.get('state'),
              'tracking_stamp_ns':round(slam.get('frame_timestamp',0)*1e9),
              'tracking_health':health,
              'height_signals':height_signals,
              'note':'Forward image corridor only. Monocular distance has not been validated.'}
        msg=String();msg.data=json.dumps(data,allow_nan=False);self.publisher.publish(msg)
        temp=self.folder/'avoidance-status.tmp';temp.write_text(msg.data);temp.replace(self.folder/'avoidance-status.json')

def main():
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO);node=AvoidanceBridge()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        signal.signal(signal.SIGINT,signal.SIG_IGN)
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
if __name__=='__main__':main()
