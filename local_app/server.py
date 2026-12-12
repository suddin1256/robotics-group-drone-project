import json,mimetypes,secrets,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from .live_position import position as live_position
from .store import Store
from .manager import Manager,ROOT,profile_settings
from .recordings import inventory,scan
from .controller_page import controller_page

WEB=Path(__file__).with_name('web')

def create_server(port=8000,data_dir=None,dashboard_port=8082):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.daemon_threads=True
    server.token=secrets.token_urlsafe(32)
    server.store=Store(data_dir or ROOT/'.local/room_app');server.manager=Manager(server.store,dashboard_port)
    return server

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,value,status=200):
        body=json.dumps(value,allow_nan=False).encode();self.send_bytes(body,'application/json',status)
    def send_bytes(self,body,kind,status=200):
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass
    def host_ok(self):
        return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
    def do_GET(self):
        if not self.host_ok():self.respond({'error':'Local host required'},403);return
        path=urlparse(self.path).path;store=self.server.store
        try:
            if path=='/controller-setup':
                self.send_bytes(controller_page(),'text/html; charset=utf-8');return
            if path=='/controller_setup.js':
                self.send_bytes((ROOT/'ros/controller_setup.js').read_bytes(),'application/javascript; charset=utf-8');return
            if path=='/api/state':
                profiles=store.rows('SELECT * FROM profiles ORDER BY created')
                for p in profiles:p['settings']=profile_settings(p['name'])
                rooms=store.rows('SELECT rooms.*, (SELECT count(*) FROM recordings WHERE room_id=rooms.id) AS flights,(SELECT count(*) FROM maps WHERE room_id=rooms.id) AS maps FROM rooms ORDER BY created DESC')
                background=self.server.manager.room_build_state(self.server.manager.batch_room) if self.server.manager.batch_room else None
                self.respond({'profiles':profiles,'rooms':rooms,'active':self.server.manager.state(),'background_build':background,'mapping_setup':self.server.manager.mapping_setup_state(),'deblur_setup':self.server.manager.deblur_setup_state(),'storage':str(store.root),'token':self.server.token});return
            if path=='/api/discover':
                found=[];folder=Path.home()/'Documents/tello-recordings'
                for p in sorted(folder.glob('*'),reverse=True):
                    assigned=store.rows('SELECT room_id FROM recordings WHERE path=?',(str(p.resolve()),))
                    if p.is_dir() and (p/'metadata.yaml').is_file() and not (assigned and assigned[0]['room_id']):found.append({'name':p.name,'path':str(p.resolve())})
                self.respond(found);return
            if path=='/api/recordings':self.respond(inventory(store));return
            parts=path.strip('/').split('/')
            if len(parts)==3 and parts[:2]==['api','live-position']:
                store.one('rooms',parts[2]);manager=self.server.manager
                with manager.lock:
                    row=store.one('sessions',manager.active) if manager.active else None
                if not row or row['kind']!='live' or row['room_id']!=parts[2]:
                    self.respond({'state':'inactive','reason':'No live flight in this room'});return
                live=Path(row['runtime'])/'live'
                try:
                    data=json.loads((live/'map.json').read_text())
                    captures=store.rows('SELECT * FROM maps WHERE session_id=? AND origin=?',(row['id'],str(data['map_origin'])))
                    room_file=store.root/'rooms'/parts[2]/'room-map.json'
                    room_map=json.loads(room_file.read_text()) if room_file.exists() else {}
                    choice=parse_qs(urlparse(self.path).query).get('choice',['room'])[0]
                    self.respond(live_position(live,captures[0] if captures else None,room_map,choice));return
                except (OSError,ValueError,KeyError):
                    self.respond({'state':'unavailable','reason':'Waiting for live tracking'});return
            if len(parts)==3 and parts[:2]==['api','rooms']:
                room=store.one('rooms',parts[2]);room['recordings']=store.rows('SELECT * FROM recordings WHERE room_id=? ORDER BY created DESC',(room['id'],));room['sessions']=store.rows('SELECT * FROM sessions WHERE room_id=? ORDER BY created DESC',(room['id'],));room['maps']=store.rows('SELECT * FROM maps WHERE room_id=? ORDER BY updated DESC',(room['id'],));room['build']=self.server.manager.room_build_state(room['id']);self.respond(room);return
            if len(parts)==4 and parts[:2]==['api','room-map']:
                store.one('rooms',parts[2]);name=parts[3]
                if name not in {'room-map.json','reconstruction.log','room-mesh.json','room-mesh.ply','room-surfaces.ply','occupancy.json','reconstruction-status.json','room.ot','room-texture.jpg'}:raise ValueError('Unknown artifact')
                f=store.root/'rooms'/parts[2]/name
                if not f.exists():self.respond({'state':'waiting','points':[],'sessions':[]});return
                self.send_bytes(f.read_bytes(),'application/json' if name.endswith('.json') else 'image/jpeg' if name.endswith('.jpg') else 'text/plain');return
            if len(parts)==4 and parts[:2]==['api','map']:
                item=store.one('maps',parts[2]);name=parts[3]
                if name not in {'map.json','floorplan.json'}:raise ValueError('Unknown artifact')
                f=Path(item['path'])/name;self.send_bytes(f.read_bytes(),'application/json');return
            if len(parts)==3 and parts[:2]==['api','log']:
                row=store.one('sessions',parts[2]);self.respond({'log':Path(row['log']).read_text(errors='replace')[-14000:]});return
            if path in {'/','/app.js','/app.css','/controller_profiles.js','/occupancy.js'}:
                f=WEB/('index.html' if path=='/' else path[1:]);body=f.read_bytes()
                if path=='/':body=body.replace(b'__APP_TOKEN__',self.server.token.encode())
                self.send_bytes(body,mimetypes.guess_type(str(f))[0] or 'text/plain');return
            self.respond({'error':'Not found'},404)
        except (ValueError,OSError) as error:self.respond({'error':str(error)},400)
    def do_POST(self):
        if not self.host_ok() or self.headers.get('X-App-Token')!=self.server.token:
            self.respond({'error':'Reload the local app before making changes.'},403);return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=12000:raise ValueError('Invalid request size')
            d=json.loads(self.rfile.read(length));path=urlparse(self.path).path;store=self.server.store;manager=self.server.manager
            if path=='/api/profiles':result=store.profile(d.get('name',''))
            elif path=='/api/scan-recordings':result={'found':scan(store)}
            elif path=='/api/preview-recording':
                recording=store.one('recordings',d['recording_id'])
                result=manager.start(recording['room_id'],d['profile_id'],'replay',recording['id'],quick=True)
            elif path=='/api/assign-recording':result=manager.manage_recording('assign',d['recording_id'],d.get('room_id'))
            elif path=='/api/delete-recording':
                if d.get('permanent') is not True:raise ValueError('Permanent deletion must be explicitly confirmed.')
                result=manager.manage_recording('delete',d['recording_id'],confirmation=d.get('confirmation'))
            elif path=='/api/rooms':result=store.room(d.get('name',''))
            elif path=='/api/import':
                allowed={str(p.resolve()) for p in (Path.home()/'Documents/tello-recordings').glob('*') if (p/'metadata.yaml').is_file()}
                if d.get('path') not in allowed:raise ValueError('Choose a recording from the discovered list.')
                item=store.recording(None,d['path']);result=manager.manage_recording('assign',item['id'],d['room_id'])
            elif path=='/api/start':result=manager.start(d['room_id'],d['profile_id'],d['kind'],d.get('recording_id'),d.get('ready'),d.get('quick') is True)
            elif path=='/api/stop':manager.stop(d.get('landed') is True);result={'ok':True}
            elif path=='/api/land':manager.request_land();result={'requested':True}
            elif path=='/api/prepare-mapping':result=manager.prepare_mapping()
            elif path=='/api/prepare-deblur':result=manager.prepare_deblur()
            elif path=='/api/build-room':result=manager.start_room_build(d['room_id'],d['profile_id'],d.get('force') is True,d.get('quality','standard'),d.get('deblur') is True)
            elif path=='/api/cancel-room-build':manager.cancel_room_build(d['room_id']);result={'requested':True}
            elif path=='/api/rebuild':store.one('rooms',d['room_id']);manager.rebuild(d['room_id'],force=True);result={'requested':True}
            else:raise ValueError('Unknown action')
            self.respond(result)
        except (ValueError,KeyError,TypeError,OSError) as error:self.respond({'error':str(error)},400)
