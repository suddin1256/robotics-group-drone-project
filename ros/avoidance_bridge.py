"""Publish current model evidence as ROS data. Never controls a drone."""
import json,os,time,signal
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import String

def read(path):
    try:
        data=json.loads(path.read_text());return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}

class AvoidanceBridge(Node):
    def __init__(self):
        super().__init__('tello_avoidance_evidence')
        self.folder=Path(os.environ['TELLO_RUNTIME_DIR']);self.camera_stamp=0
        self.publisher=self.create_publisher(String,'/tello/avoidance_observation',1)
        self.images=self.create_subscription(Image,'/tello/image_raw',self.image,qos_profile_sensor_data)
        self.create_timer(.1,self.tick)
    def image(self,msg):self.camera_stamp=msg.header.stamp.sec*10**9+msg.header.stamp.nanosec
    def tick(self):
        objects=read(self.folder/'avoidance-objects.json');depth=read(self.folder/'avoidance-depth.json')
        slam=read(self.folder/'map.json')
        # These JSON files come from model estimates, never calibrated range.
        # A future validated range provider must publish its own observation
        # contract, not relabel these estimates as trusted measurements.
        data={'stamp_ns':time.time_ns(),'camera_stamp_ns':self.camera_stamp,
              'objects_stamp_ns':objects.get('image_stamp_ns',0),
              'depth_stamp_ns':depth.get('image_stamp_ns',0),
              'person_in_corridor':objects.get('person_in_corridor') is True,
              'front_distance_m':depth.get('front_distance_m'),'coverage':depth.get('coverage',0),
              'range_validated':False,'tracking':slam.get('state'),
              'tracking_stamp_ns':round(slam.get('frame_timestamp',0)*1e9),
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
