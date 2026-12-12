"""Only normal publisher to the driver's supervised command topic."""
import json,os,time,signal
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String
from safety_policy import SupervisorPolicy

class CommandSupervisor(Node):
    def __init__(self):
        super().__init__('tello_command_supervisor');self.policy=SupervisorPolicy()
        if os.environ.get('TELLO_AVOIDANCE_UI') in {'step','select'}:
            self.policy.paused=True;self.policy.reason='Object avoidance OFF — manual control only; explicitly enable a test after takeoff'
        self.folder=Path(os.environ['TELLO_RUNTIME_DIR']);self.playback=os.environ.get('TELLO_PLAYBACK_ONLY')=='1'
        self.output=None if self.playback else self.create_publisher(String,'/tello/manual_control',1)
        self.status=self.create_publisher(String,'/tello/supervisor_status',1)
        self.cancel=self.create_publisher(String,'/tello/autonomy_cancel',1)
        self.pending_settings=[];self.was_autonomy=False
        self.subscriptions_live=[]
        for source,topic in [('manual','/tello/manual_intent'),('planner','/tello/autonomy_intent'),('scan','/tello/scan_intent')]:
            self.subscriptions_live.append(self.create_subscription(String,topic,lambda msg,s=source:self.intent(s,msg),1))
        self.subscriptions_live.append(self.create_subscription(String,'/tello/supervisor_settings',self.settings,1))
        self.subscriptions_live.append(self.create_subscription(String,'/tello/avoidance_observation',lambda m:self.data('observation',m),1))
        self.subscriptions_live.append(self.create_subscription(String,'/tello/control_status',lambda m:self.data('driver',m),1))
        self.create_timer(.05,self.tick)
    def parse(self,msg):
        try:
            data=json.loads(msg.data)
            return data if isinstance(data,dict) else {}
        except (ValueError,TypeError):return {}
    def data(self,name,msg):setattr(self.policy,name,self.parse(msg))
    def intent(self,source,msg):
        if not self.playback:self.policy.accept(source,self.parse(msg),time.time())
    def settings(self,msg):
        if not self.playback:self.pending_settings.append(self.parse(msg))
    def tick(self):
        for setting in self.pending_settings:self.policy.settings(setting,time.time())
        self.pending_settings.clear()
        output,status=self.policy.tick(time.time());status['playback_only']=self.playback
        if self.was_autonomy and not status['autonomy_enabled']:
            event=String();event.data=json.dumps({'stamp_ns':time.time_ns(),'cancel':True,'reason':status['reason']});self.cancel.publish(event)
        self.was_autonomy=status['autonomy_enabled']
        if self.output:
            msg=String();msg.data=json.dumps(output,allow_nan=False);self.output.publish(msg)
        msg=String();msg.data=json.dumps(status,allow_nan=False);self.status.publish(msg)
        temp=self.folder/'supervisor-status.tmp';temp.write_text(msg.data);temp.replace(self.folder/'supervisor-status.json')
    def neutral_shutdown(self):
        if self.output and rclpy.ok():
            output,_=self.policy.tick(time.time());output.update(rc=[0]*4,input_fresh=False,actions=['stop'])
            msg=String();msg.data=json.dumps(output)
            try:self.output.publish(msg)
            except Exception:
                # ROS may invalidate the publisher while processing shutdown.
                # This best-effort zero is not the driver's independent watchdog.
                pass

def main():
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO);node=CommandSupervisor()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        signal.signal(signal.SIGINT,signal.SIG_IGN)
        node.neutral_shutdown();node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
if __name__=='__main__':main()
