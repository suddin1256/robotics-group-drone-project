"""Render the shared input tester without importing ROS or any flight driver."""
from pathlib import Path

def controller_page():
    dashboard=(Path(__file__).resolve().parents[1]/'ros/dashboard.html').read_text()
    style=dashboard.split('<style>',1)[1].split('</style>',1)[0]
    panel=dashboard.split('<details id="controllerSetup">',1)[1].split('<pre id="inputStatus">',1)[0]
    core=dashboard.split('// BEGIN GAMEPAD OVERRIDE',1)[1].split('// END GAMEPAD OVERRIDE',1)[0]
    return ('''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TelloTubby — Controller setup</title><style>'''+style+'''</style>
<a href="/" style="color:#a6e0cb">← Back to TelloTubby</a>
<h1>Controller setup</h1><p>No drone connection needed. This page only reads controller inputs.</p>
<details id="controllerSetup" open>'''+panel+'''
<script src="/controller_setup.js?v=4"></script><script>'''+core+'''
const controller=new ControllerOverride();
const controllerUI=createControllerSetup({controller,disable:()=>controller.reset()});
setInterval(()=>{
 let pads=[];try{pads=navigator.getGamepads?navigator.getGamepads():[];}catch(error){}
 controllerUI.update(pads);
},50);
</script></html>''').encode()
