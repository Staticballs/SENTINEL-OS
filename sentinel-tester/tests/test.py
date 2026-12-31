"""Local fixture tests only. No root, mounts, network probes or writes to a live Pi."""
import os, subprocess, tempfile, sys, types, json, unittest, io, contextlib
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parents[1]
STAGE=HERE/'stage4/99-sentinel'
sys.path.insert(0,str(HERE/'scripts'))
sys.path.insert(0,str(STAGE/'files'))
import audit,home as h,sentinel
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(v)
    return p
class Image(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=r=Path(t.name)/'rootfs'
        self.boot=b=Path(t.name)/'fat'
        write(r/'etc/os-release','ID=debian')
        write(r/'usr/bin/python3','fixture').chmod(0o755)
        (r/'home/pi').mkdir(parents=True)
        for d in ('root','var/lib','var/log','boot'): (r/d).mkdir(parents=True)
        write(r/'etc/passwd','root:x:0:0::/root:/bin/bash\npi:x:1000:1000::/home/pi:/bin/bash\n')
        write(r/'etc/shadow','root:*:1:0:99999:7:::\npi:!:1:0:99999:7:::\n')
        write(r/'etc/machine-id','uninitialized\n')
        write(r/'etc/hostname','sentinel-test\n')
        write(r/'etc/xdg/autostart/piwiz.desktop','[Desktop Entry]\n')
        write(b/'cmdline.txt','root=PARTUUID=demo rw')
        subprocess.run(['bash',str(STAGE/'01-run.sh')],check=True,env={'PATH':'/usr/bin:/bin','ROOTFS_DIR':str(r)})
        w=r/'etc/systemd/system/multi-user.target.wants'
        w.mkdir()
        (w/'sentinel-dashboard.service').symlink_to('../sentinel-dashboard.service')
    def test_clean(self):
        self.assertTrue(audit.check_os(self.root,self.boot).startswith('PASS'))
    def test_reject(self):
        r,b=self.root,self.boot
        for f in [r/'home/pi/.ssh/authorized_keys',r/'etc/NetworkManager/system-connections/sample',
                  r/'etc/shadow-',r/'etc/pihole/pihole.toml',r/'home/pi/.bash_history',r/'home/pi/.config/sentinel/network.json',
                  r/'etc/ssh/ssh_host_ed25519_key',r/'home/pi/.local/state/sentinel/watch-events.json',
                  r/'var/lib/systemd/random-seed',r/'var/lib/dhcp/test.leases',r/'var/log/old',
                  b/'ssh',b/'userconf.txt',b/'firstrun.sh',b/'user-data',b/'network-config']:
            with self.subTest(artifact=f.name):
                write(f,'planted')
                with self.assertRaises(ValueError):audit.check_os(r,b)
                f.unlink()
                if f.parent.name in (".ssh","sentinel"):f.parent.rmdir()
                audit.check_os(r,b)
        for f,data in [(r/'etc/shadow','pi:!dummy:1:0:99999:7:::\n'),(r/'etc/hostname','old-host'),
                       (r/'etc/machine-id','a'*32),(r/'etc/passwd','demo:x:1000:1000::/home/demo:/bin/bash'),
                       (r/'usr/local/lib/sentinel/home.py','changed'),(b/'cmdline.txt','ip=dhcp')]:
            prior=f.read_bytes()
            with self.subTest(artifact=f.name):
                write(f,data)
                with self.assertRaises(ValueError):audit.check_os(r,b)
                f.write_bytes(prior)
        self.assertTrue(audit.check_os(r,b))
    def test_overlay_guard(self):
        self.assertNotEqual(subprocess.run(['bash',str(STAGE/'01-run.sh')],env={'ROOTFS_DIR':str(self.boot),'PATH':'/usr/bin:/bin'}).returncode,0)
class Profile(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp=Path(t.name)
        self.user('one')
    def user(self,name):
        h.HOME=self.tmp/name
        h.PREF=h.HOME/'.config/sentinel/choices.json'
        h.WATCH=h.HOME/'.config/sentinel/network.json'
    def test_empty_and_no_remote_jobs(self):
        self.assertEqual(h.load_net(),[])
        self.assertEqual(h.choices(),{})
        with patch.object(h,'local_dns',side_effect=AssertionError),patch.object(h,'local_links',side_effect=AssertionError),patch.object(h.socket,'create_connection',side_effect=AssertionError),patch.object(h.socket,'getaddrinfo',side_effect=AssertionError):
            self.assertTrue(all(x[1]=='Not enabled' for x in h.collect_all(h.monitored())))
        self.assertFalse(h.PREF.exists())
    def test_login(self):
        with patch.object(h.os,'getuid',return_value=1000),patch('pwd.getpwuid',return_value=types.SimpleNamespace(pw_name='tester')),patch.dict(os.environ,DISPLAY=':99'),patch.object(h,'verify_gui'),patch.object(h,'welcome',return_value=None) as dialog,patch.object(h,'manager') as service,patch.object(h,'open_app') as gui:
            h.first_login('session')
            service.assert_not_called()
            gui.assert_not_called()
            self.assertFalse(h.PREF.exists())
            dialog.return_value=dict(version=1,external=False,pihole=False,fullscreen=True)
            h.first_login('session')
            self.assertEqual(h.PREF.stat().st_mode&0o777,0o600)
            self.assertTrue(h.choices()['fullscreen'])
            h.first_login('session')
            self.assertEqual(gui.call_count,2)
            self.assertEqual(dialog.call_count,2)
            self.user('two')
            self.assertFalse(h.choices())
            self.assertEqual(h.load_net(),[])
    def test_wizard(self):
        with patch.object(h.os,'getuid',return_value=1000),patch('pwd.getpwuid',return_value=types.SimpleNamespace(pw_name='rpi-first-boot-wizard')),patch.object(h,'welcome') as dialog:
            h.first_login('session')
            dialog.assert_not_called()
    def test_offline(self):
        h.test_alerts();h.test_health();h.test_filter()
    def test_local_api(self):
        import threading, http.client
        with sentinel.LocalServer(0) as server:
            host,port=server.server_address
            self.assertEqual(host,'127.0.0.1')
            server.timeout=3
            t=threading.Thread(target=server.handle_request,daemon=True)
            t.start()
            c=http.client.HTTPConnection(host,port,timeout=3)
            c.request('GET','/healthz')
            r=c.getresponse()
            self.assertEqual(r.status,200)
            self.assertEqual(r.read().strip(),b'ok')
            c.close()
            t.join(4)
            self.assertFalse(t.is_alive())
    def test_pages(self):
        import cairo
        d=h.state();h.net_init(d)
        bg=h.banner()
        c=cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,1280,800))
        for page in range(8):
            d['page']=page
            self.assertTrue(h.draw(c,d,bg))
if __name__=='__main__':unittest.main(verbosity=1)
