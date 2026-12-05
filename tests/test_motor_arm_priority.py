"""Exercise the real driver's command loop with no ROS import or drone object."""
import ast,contextlib,io,threading,unittest
import json
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

SOURCE=Path(__file__).resolve().parents[1]/'ros/tello_manual_launch.py'

class MotorArmPriorityTests(unittest.TestCase):
    def input_driver(self):
        tree=ast.parse(SOURCE.read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ManualLaunch')
        scope={'Node':object,'json':json,'time':SimpleNamespace(time_ns=lambda:100000000000,monotonic=lambda:100.)}
        exec(compile(ast.Module(body=[cls],type_ignores=[]),str(SOURCE),'exec'),scope)
        d=object.__new__(scope['ManualLaunch']);d.lock=threading.Lock();d.phase='grounded';d.rc=[0]*4;d.actions=deque();d.last_input=0
        return d

    def test_driver_rejects_unsupervised_commands(self):
        d=self.input_driver()
        packet=dict(dry_run=False,sent_stamp_ns=100000000000,rc=[0,20,0,0],actions=[],input_fresh=True)
        d.receive_control(SimpleNamespace(data=json.dumps(packet)));self.assertEqual(d.rc,[0]*4)
        packet['supervised']=True
        d.receive_control(SimpleNamespace(data=json.dumps(packet)));self.assertEqual(d.rc,[0,20,0,0])

    def test_supervised_land_survives_disabled_input(self):
        d=self.input_driver()
        packet=dict(dry_run=False,supervised=True,sent_stamp_ns=100000000000,rc=[0]*4,actions=['land'],input_fresh=False)
        d.receive_control(SimpleNamespace(data=json.dumps(packet)));self.assertEqual(list(d.actions),['land'])

    def test_supervised_stop_survives_disabled_input(self):
        d=self.input_driver();d.actions.append('arm')
        packet=dict(dry_run=False,supervised=True,sent_stamp_ns=100000000000,rc=[0]*4,actions=['stop'],input_fresh=False)
        d.receive_control(SimpleNamespace(data=json.dumps(packet)))
        self.assertEqual(list(d.actions),['arm','stop']);self.assertEqual(d.rc,[0]*4)

    def run_cycle(self,actions,enabled=True,telemetry_age=0,input_age=0,battery=90,phase='grounded'):
        # Compile only the actual class definition, skipping hardware imports
        # and module startup. __init__ is never called.
        tree=ast.parse(SOURCE.read_text())
        cls=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='ManualLaunch')
        done=threading.Event()
        scope={'Node':object,'time':SimpleNamespace(monotonic=lambda:100.,sleep=lambda _:done.set())}
        exec(compile(ast.Module(body=[cls],type_ignores=[]),str(SOURCE),'exec'),scope)
        driver=object.__new__(scope['ManualLaunch'])
        driver.done=done;driver.lock=threading.Lock();driver.enabled=enabled
        driver.state={'em_sky':int(phase=='airborne'),'em_open':int(phase=='airborne'),'battery_percentage':battery}
        driver.state_time=100.-telemetry_age;driver.last_input=100.-input_age
        driver.rc=[0]*4;driver.actions=deque(actions);driver.closing=False
        driver.mode='slow';driver.phase=phase;driver.descent=False
        driver.neutral=Mock();driver.sticks=Mock()
        driver.drone=SimpleNamespace(fast_mode=False,manual_takeoff=Mock(),land=Mock())
        with contextlib.redirect_stdout(io.StringIO()):driver.command_loop()
        return driver

    def test_single_arm_uses_existing_manual_start(self):
        d=self.run_cycle(['arm']);d.drone.manual_takeoff.assert_called_once()
        self.assertEqual(d.phase,'arming')

    def test_cancel_and_land_win_regardless_of_queue_order(self):
        for actions in [['arm','stop'],['stop','arm'],['arm','land'],['land','arm']]:
            with self.subTest(actions=actions):
                d=self.run_cycle(actions);d.drone.manual_takeoff.assert_not_called()
                self.assertEqual(d.phase,'grounded')

    def test_existing_arming_checks_still_apply(self):
        for options in [{'enabled':False},{'telemetry_age':2},{'input_age':.5},{'battery':20}]:
            with self.subTest(options=options):
                d=self.run_cycle(['arm'],**options);d.drone.manual_takeoff.assert_not_called()
                self.assertEqual(d.phase,'grounded')

    def test_supervisor_loss_requests_landing_via_driver_watchdog(self):
        d=self.run_cycle([],phase='airborne',input_age=3)
        self.assertEqual(d.phase,'landing');d.drone.land.assert_called_once()

    def test_short_input_loss_neutralizes_without_immediate_landing(self):
        d=self.run_cycle([],phase='airborne',input_age=.5)
        self.assertEqual(d.phase,'airborne');d.sticks.assert_called_with([0]*4)
        d.drone.land.assert_not_called()

if __name__=='__main__':unittest.main()
