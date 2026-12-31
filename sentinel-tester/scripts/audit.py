"""Targeted release gate for our own *unbooted* pi-gen root + boot, read only.
Never follow target symlinks into a builder home. Not a deleted-data sanitizer.
"""
import hashlib, re, os, stat, sys
from pathlib import Path
from fnmatch import fnmatchcase
ROOT=Path(__file__).resolve().parents[1]
FILES=ROOT/'stage4/99-sentinel/files'
def check_os(root,boot):
    issues=[]
    def complain(name):issues.append(name)
    def safe_file(name,limit=2048*1024):
        x=root/name
        if any(y.is_symlink() for y in (x,*x.parents) if y!=root and root in y.parents):
            complain('unexpected linked path: '+name);return b''
        if not x.is_file() or x.stat().st_size>limit:
            complain('missing/oversized: '+name);return b''
        return x.read_bytes()
    if safe_file('etc/hostname').strip()!=b'sentinel-test':complain('unexpected hostname')
    if safe_file('etc/machine-id').strip() not in (b'',b'uninitialized'):complain('machine identity present')
    for rel in ('var/lib/dbus/machine-id','var/lib/systemd/random-seed','etc/hostid',
                'var/lib/NetworkManager/secret_key','var/lib/NetworkManager/seen-bssids'):
        f=root/rel
        if f.is_symlink() and rel=='var/lib/dbus/machine-id' and os.readlink(f) in ('/etc/machine-id','../../../etc/machine-id'):continue
        if f.is_symlink() or (f.exists() and f.stat().st_size):complain('persistent identity: '+rel)
    locked=set()
    for line in safe_file('etc/shadow').splitlines():
        cols=line.split(b':')
        if len(cols)!=9 or not re.fullmatch(rb'[!*]+',cols[1]):complain('unlocked account or password material in shadow')
        else:locked.add(cols[0])
    if not {b'root',b'pi'} <= locked:complain('missing account locks')
    for old in ('etc/shadow-','etc/passwd-','var/backups/shadow.bak','var/backups/passwd.bak'):
        if (root/old).exists():complain('saved account database')
    accounts=[]
    for line in safe_file('etc/passwd').splitlines():
        cols=line.split(b':')
        if len(cols)!=7 or not cols[2].isdigit():complain('malformed account');continue
        if cols[1]!=b'x':complain('password outside shadow')
        uid=int(cols[2])
        if uid==0 and cols[0]!=b'root':complain('additional root account')
        if 1000<=uid<65534:
            accounts.append(cols[0])
            if cols[0] not in (b'pi',b'rpi-first-boot-wizard',b'piwiz'):complain('unexpected desktop account')
    if b'pi' not in accounts:complain('missing upstream locked staging account')
    for block in ('ssh','ssh.txt','userconf','userconf.txt','user-data','network-config','meta-data','firstrun.sh',
                  'wpa_supplicant.conf','custom.toml','ssh-import-id','ssh.authorized_keys','firstboot.sh'):
        if (boot/block).exists():complain('boot personalization: '+block)
    for f in boot.iterdir():
        if f.suffix.lower() in ('.pem','.key','.pub','.nmconnection','.ps1','.sh','.p12','.ovpn','.confidential'):
            complain('unexpected boot customization file')
    cmd=boot/'cmdline.txt'
    if not cmd.is_file() or re.search(rb'(?i)(?:^|\s)(ip=|systemd.run=|ds=|ssh=|cloud-config-url=|url=)',cmd.read_bytes()):
        complain('missing command line or unexpected boot override')
    for rel in ('etc/xdg/autostart/piwiz.desktop','etc/xdg/autostart/sentinel-session.desktop',
                'etc/systemd/system/sentinel-dashboard.service','etc/systemd/user/sentinel-watch.service',
                'etc/sentinel-release','usr/local/bin/sentinel-home','usr/local/bin/sentinelctl'):
        if not safe_file(rel):complain('missing component: '+rel)
    if not (root/'etc/systemd/system/multi-user.target.wants/sentinel-dashboard.service').is_symlink():
        complain('dashboard is not enabled')
    for f in (root/'etc/systemd/system').glob('*.wants/*'):
        if f.name in ('ssh.service','ssh.socket','sshd.service','sshd.socket','wayvnc.service','vncserver-x11-serviced.service'):
            complain('remote login enabled')
    for f in (root/'home').iterdir():
        if f.name not in ('pi','rpi-first-boot-wizard','piwiz') or f.is_symlink():complain('unexpected home')
    forbidden=('authorized_keys','authorized_keys2','known_hosts','id_rsa','id_ecdsa','id_ed25519',
               'ssh_host_*','*.nmconnection','*.ovpn','*.kdbx','*.p12','*.pfx','.bash_history','.python_history',
               '.zsh_history','.lesshst','.wget-hsts','.netrc','.git-credentials','.gitconfig','*.psk',
               'userconf.txt','userconf','watch-events.json','network.json','choices.json','*.lease','*.leases',
               'wpa_supplicant.conf','wpa_supplicant-*.conf','*.keyfile','*.sqlite-wal','*.log.old','*.ppk')
    private_folders=('etc/NetworkManager/system-connections/','etc/NetworkManager/dispatcher.d/private/',
                     'var/lib/NetworkManager/system-connections/','var/lib/iwd/','var/lib/dhcp/',
                     'var/lib/cloud/instances/','var/lib/systemd/linger/','etc/wireguard/','etc/pihole/',
                     'etc/NetworkManager/conf.d/private/','var/lib/tailscale/','var/lib/sentinel/','var/log/pihole/')
    for base in ('etc','var/lib','var/log','root','home','usr/local','boot'):
        if (root/base).is_symlink():raise ValueError('unexpected top-level symlink')
        for outer,dirs,files in os.walk(root/base,followlinks=False,onerror=lambda e: (_ for _ in ()).throw(e)):
            for name in files+dirs:
                f=Path(outer)/name
                rel=f.relative_to(root).as_posix()
                if rel.startswith(private_folders):complain('private network/application state');continue
                if any(fnmatchcase(name,x) for x in forbidden):complain('key, profile or history artifact')
                if base in ('home','root') and name in ('.ssh','.gnupg','.aws','.kube','.mozilla','.bash_sessions','chromium','sentinel','.docker'):
                    complain('user activity or private account state')
                if f.is_symlink() or name in dirs:continue
                if not stat.S_ISREG(f.lstat().st_mode):continue
                if base=='var/log' and f.stat().st_size>0:complain('populated logs')
                if base in ('home','root','etc','usr/local') and f.stat().st_size<2**21:
                    body=f.read_bytes()
                    if re.search(rb'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{20}',body):
                        complain('private key material')
                    if base in ('home','root','usr/local') and re.search(rb'(?<![0-9.])(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d./])',body):
                        complain('literal private host address')
    for rel in ('etc/hosts','etc/dhcpcd.conf','etc/resolv.conf','etc/network/interfaces','etc/NetworkManager/NetworkManager.conf'):
        f=root/rel
        if f.is_file() and not f.is_symlink() and re.search(rb'(?im)^\s*(?:static\s+|address\s+|gateway\s+|dns=\d|nameserver\s+(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)|(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.))',f.read_bytes()):
            complain('unexpected static network configuration')
    for line in (ROOT/'stage4/99-sentinel/01-run.sh').read_text().splitlines():
        if not line.startswith('put '):continue
        _,mode,name,rel=line.split()
        if (FILES/name).read_bytes()!=safe_file(rel):complain('overlay mismatch: '+name)
        if (root/rel).is_file() and ((root/rel).stat().st_mode & 0o777)!=int(mode,8):
            complain('permissions differ: '+name)
    if issues:raise ValueError('; '.join(sorted(set(issues))))
    return 'PASS | Unbooted image policy: account, setup, keys, identity, network, Home state and overlay checks.'
if __name__=='__main__':
    if len(sys.argv)!=3:sys.exit('Run from inspect.sh')
    try:print(check_os(Path(sys.argv[1]),Path(sys.argv[2])))
    except (OSError,ValueError) as exc:sys.exit('STOP — do not distribute: '+str(exc))
