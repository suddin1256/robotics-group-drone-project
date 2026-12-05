"""ROS scan-planning interface. Proposals only; never authorizes motion."""
import json,os,signal,time
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String

def read(path):
    try:
        data=json.loads(path.read_text());return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}

class ExplorationPreview(Node):
    def __init__(self):
        super().__init__('tello_exploration_preview');self.folder=Path(os.environ['TELLO_RUNTIME_DIR']);self.previous=None
        self.playback=os.environ.get('TELLO_PLAYBACK_ONLY')=='1'
        self.intent=None if self.playback else self.create_publisher(String,'/tello/scan_intent',1)
        self.maps=self.create_publisher(String,'/tello/local_occupancy',1)
        self.status=self.create_publisher(String,'/tello/scan_status',1);self.create_timer(.2,self.tick)
    def tick(self):
        grid=read(self.folder/'local-occupancy.json');plan=read(self.folder/'scan-preview.json');now=time.time_ns();slam=read(self.folder/'map.json')
        tracking=slam.get('state')=='Tracking' and 0<=now/1e9-slam.get('frame_timestamp',0)<1.5
        current=bool(grid.get('stamp_ns')) and 0<=now/1e9-grid['stamp_ns']/1e9<3
        state={'stamp_ns':now,'preview_only':True,'motion_authorized':False,'tracking_ready':tracking,'local_grid_fresh':current,
             'reason':('SLAM not tracking/fresh — scan motion blocked' if not tracking else 'Camera/world scale and stopping distance unvalidated — proposals only') if current else 'Waiting for fresh metric local occupancy',
             'goals':plan.get('goals',[]) if current else []}
        message=String();message.data=json.dumps(state,allow_nan=False)
        self.status.publish(message)
        temp=self.folder/'scan-status.tmp';temp.write_text(message.data);temp.replace(self.folder/'scan-status.json')
        if grid.get('stamp_ns') and grid['stamp_ns']!=self.previous:
            self.previous=grid['stamp_ns'];packet=String();packet.data=json.dumps(grid,allow_nan=False);self.maps.publish(packet)
        if self.intent:
            request=String();request.data=json.dumps({'dry_run':False,'preview_only':True,'motion_authorized':False,
                 'rc':[0,0,0,0],'input_fresh':False,'actions':[],'sent_stamp_ns':now,
                 'reason':'Distance, stopping clearance and world pose are not yet validated'})
            self.intent.publish(request)

def main():
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO);node=ExplorationPreview()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        signal.signal(signal.SIGINT,signal.SIG_IGN);node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
if __name__=='__main__':main()
