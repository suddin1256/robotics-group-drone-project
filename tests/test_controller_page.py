import tempfile,threading,unittest
from urllib.request import urlopen
from local_app.controller_page import controller_page
from local_app.server import create_server

class ControllerPageTests(unittest.TestCase):
    def test_standalone_has_no_flight_transport(self):
        page=controller_page().decode()
        self.assertIn('Controller setup',page)
        self.assertIn('createControllerSetup',page)
        self.assertNotIn('fetch(',page)
        self.assertNotIn('/input',page)
        self.assertNotIn('requestAction(',page)
    def test_routes_work_without_a_flight_session(self):
        with tempfile.TemporaryDirectory() as folder:
            server=create_server(0,data_dir=folder)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                for route,expected in [('/controller-setup',b'No drone connection needed'),('/controller_setup.js',b'ControllerWizard'),('/controller_profiles.js',b'tello-controller-request')]:
                    with urlopen(f'http://127.0.0.1:{server.server_port}{route}') as response:
                        self.assertEqual(response.status,200);self.assertIn(expected,response.read())
                self.assertIsNone(server.manager.active)
            finally:server.manager.close();server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
