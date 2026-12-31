#!/usr/bin/python3 -I
"""SENTINEL Home | 0.3.0 tester. System-wide code, private account state."""
import datetime as dt
import fcntl
import errno
import http.client
import json
import math
import ipaddress
import os
import hashlib
from pathlib import Path
import queue
import random
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time
from collections import deque

HOME = Path.home()
APP = HOME/'.config/sentinel/session'
PREF = HOME/'.config/sentinel/choices.json'
def choices():
    try:
        if PREF.is_symlink() or not PREF.is_file() or PREF.stat().st_size>1024:return {}
        data=json.loads(PREF.read_bytes())
        if isinstance(data,dict) and data.get('version')==1:
            return {k:data.get(k) is True for k in ('external','pihole','fullscreen')}
    except (ValueError,RecursionError,OSError):pass
    return {}
BASE = 'http://127.0.0.1:8787/'
SERVICES = [('SENTINEL dashboard','sentinel-dashboard'),('SSH','ssh'),('Pi-hole DNS','pihole-FTL'),('Unbound','unbound')]
PACKAGES = ['python3-gi', 'python3-cairo', 'python3-gi-cairo', 'gir1.2-gtk-3.0',
            'fonts-dejavu-core','lxterminal']
def read(path):
    try: return Path(path).read_text(errors='replace').strip('\0\n ')
    except OSError: return ''

def call(argv):
    try:
        p = sp.run(argv, capture_output=True, text=True, timeout=2, check=False)
        return p.stdout.strip()
    except (OSError, sp.TimeoutExpired, UnicodeError): return ''

def atomic(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(),mode)
            os.fsync(f.fileno())
            os.replace(f.name,path)
        finally: Path(f.name).unlink(missing_ok=True)

def verify_gui():
    import gi
    gi.require_version('Gtk','3.0')
    gi.require_foreign('cairo')
    from gi.repository import Gtk
    import cairo

def get_status():
    conn=http.client.HTTPConnection('127.0.0.1',8787,timeout=1.5)
    try:
        conn.request('GET','/api/status')
        response=conn.getresponse()
        if response.status!=200: return None
        s=json.loads(response.read(16385))
        if not isinstance(s,dict) or not isinstance(s.get('hostname'),str) or 'memory_total_mib' not in s: return None
        for k in ('hostname','model','version','architecture','kernel'):
            if k in s and not isinstance(s[k],str):return None
        return s
    except (OSError,ValueError,http.client.HTTPException,RecursionError): return None
    finally: conn.close()

def num(n):
    return n if type(n) in (int,float) and abs(n)<1e14 else None

def pct(a,b):
    a,b=num(a),num(b)
    return min(100,max(0,100*a/b)) if a is not None and b and b>0 else None

def cpu_now():
    try:
        fields=read('/proc/stat').splitlines()[0].split()
        if fields[0]!='cpu' or len(fields)<5: return None
        vals=list(map(int,fields[1:9]))
        return sum(vals),sum(vals[3:5])
    except (ValueError,IndexError): return None

def usage(old,new):
    if not old or not new: return None
    ticks=new[0]-old[0]
    idle=new[1]-old[1]
    return pct(ticks-idle,ticks) if 0<=idle<=ticks else None

def service(unit):
    fields=dict(line.split('=',1) for line in call(['systemctl','show','-p','LoadState','-p','ActiveState',unit+'.service']).splitlines() if '=' in line)
    if fields.get('LoadState')=='not-found': return 'Not installed'
    return {'active':'Running','inactive':'Stopped','failed':'Failed','activating':'Starting',
            'deactivating':'Stopping','reloading':'Reloading'}.get(fields.get('ActiveState'),'Unknown')

def address():
    for line in call(['ip','-4','-o','addr','show','scope','global']).splitlines():
        parts=line.split()
        if len(parts)>3 and parts[1].startswith(('eth','wlan','end','enp','enx','wlp')):
            try: ipaddress.IPv4Interface(parts[3])
            except ValueError: continue
            return parts[3].split('/')[0]
    return 'No LAN IPv4'

def age(s):
    if num(s) is None: return '—'
    days,r=divmod(int(s),86400)
    return f'{days}d {r//3600:02}h {r//60%60:02}m'

def state():
    return {'s':{},'hist':[deque(maxlen=60) for i in range(3)],'cpu':None,
            'ip':'Checking…','services':['Checking…']*4,'now':dt.datetime.now(),
            'online':None, 'error':'','page':0,'hover':None,'focus':None}

def record(d,s,cpu):
    d['s']=s or {}
    d['online']=s is not None
    d['cpu']=cpu
    d['now']=dt.datetime.now()
    for hist,n in zip(d['hist'],(cpu,pct(d['s'].get('memory_used_mib'),d['s'].get('memory_total_mib')),num(d['s'].get('temperature_c')))):
        hist.append(n)

def worker(q,stop):
    prev=cpu_now()
    cycle=0
    while not stop.is_set():
        s=get_status()
        cur=cpu_now()
        q.put(('reading',s,usage(prev,cur)))
        prev=cur
        if cycle%5==0: q.put(('details',address(),[service(u) for name,u in SERVICES]))
        cycle+=1
        stop.wait(5)

# Native renderer: no JS, webview, external fonts, or downloaded artwork.
MINT='#5AEBCA'
INK='#F1F6FA'
QUIET='#9AAFC1'
BASE_BG='#0A111A'
PANEL='#121E2B'
RULE='#253543'
BLUE='#78B8FF'
GOLD='#FFB582'
W,H=1280,800
def rgba(color,alpha=1):
    return (*[int(color[j:j+2],16)/255 for j in (1,3,5)],alpha)

def source(c,color,alpha=1):
    c.set_source_rgba(*rgba(color,alpha))
def box(c,x,y,w,h,r=0,fill=None,border=None):
    c.new_path()
    if r:
        for a,b,k in [(x+w-r,y+r,-1),(x+w-r,y+h-r,0),(x+r,y+h-r,1),(x+r,y+r,2)]:
            c.arc(a,b,r,k*math.pi/2,(k+1)*math.pi/2)
        c.close_path()
    else: c.rectangle(x,y,w,h)
    if fill:
        source(c,fill); c.fill_preserve()
    if border:
        source(c,border);c.set_line_width(1);c.stroke_preserve()
    if fill or border:c.new_path()
def dot(c,x,y,r,color):
    source(c,color);c.new_path();c.arc(x,y,r,0,2*math.pi);c.fill()
def line(c,pts,color,weight=1):
    source(c,color); c.set_line_width(weight)
    c.move_to(*pts[0])
    for xy in pts[1:]:c.line_to(*xy)
    c.stroke()
def label(c,x,y,value,size=16,color=INK,bold=False,align=0,limit=None,mono=False):
    s=' '.join(str(value).split())[:128]
    c.select_font_face('DejaVu Sans Mono' if mono else 'DejaVu Sans',0,int(bold))
    c.set_font_size(size)
    if limit:
        while len(s)>1 and c.text_extents(s).x_advance>limit:s=s[:-2]+'…'
    if align:x-=c.text_extents(s).x_advance*align
    source(c,color);c.move_to(x,y);c.show_text(s);c.new_path()
def icon(c,name,x,y,col=MINT,size=22):
    c.new_path();c.save(); c.translate(x,y); c.scale(size/24,size/24)
    c.set_line_join(1);c.set_line_cap(1);c.set_line_width(1.8)
    source(c,col)
    if name=='brand':
        c.move_to(12,1); c.line_to(22,5);c.line_to(22,11);c.curve_to(22,16,19,20,12,23)
        c.curve_to(5,20,2,16,2,11);c.line_to(2,5);c.close_path();c.stroke()
        c.move_to(5.5,11.5);c.curve_to(9,6,15,6,18.5,11.5);c.curve_to(15,17,9,17,5.5,11.5);c.stroke()
        dot(c,12,11.5,2.3,col)
    elif name=='lan':
        for X,Y in ((12,5),(4,19),(20,19)):
            dot(c,X,Y,3.7,col);dot(c,X,Y,2.2,PANEL)
        line(c,[(10,8),(6,16)],col,1.55)
        line(c,[(14,8),(18,16)],col,1.55)
        line(c,[(8,19),(16,19)],col,1.55)
    elif name=='terminal':
        box(c,2,3,20,18,3,None,col)
        line(c,[(6,8),(10,12),(6,16)],col,1.8);line(c,[(13,16),(17,16)],col,1.8)
    elif name=='files':
        line(c,[(2,19),(2,5),(9,5),(12,8),(22,8),(22,20),(2,20),(2,19)],col,1.8)
        line(c,[(2,11),(22,11)],col,1.7)
    elif name=='portal':
        c.arc(12,12,10,0,math.tau);c.stroke()
        c.save();c.translate(12,12);c.scale(.43,1);c.arc(0,0,10,0,math.tau);c.restore();c.stroke()
        line(c,[(2,12),(22,12)],col,1.6)
    elif name=='desktop':
        box(c,2,3,20,14,2,None,col)
        line(c,[(12,18),(12,21)],col,1.7); line(c,[(7,21),(17,21)],col,1.7)
    elif name=='cpu':
        box(c,5,5,14,14,2,None,col);box(c,9,9,6,6,1,None,col)
        for a in [8,12,16]:
            for i,j in [(2,5),(19,22)]:
                line(c,[(a,i),(a,j)],col,1.4);line(c,[(i,a),(j,a)],col,1.4)
    elif name=='ram':
        box(c,1,6,22,12,2,None,col)
        for i in [5,9.5,14,18.5]:
            line(c,[(i,10),(i,13)],col,1.6);line(c,[(i,18),(i,20)],col,1.6)
    elif name=='heat':
        c.move_to(9,14);c.line_to(9,5);c.arc(12,5,3,math.pi,math.tau);c.line_to(15,14)
        c.arc(12,17,4.3,-.79,math.pi+.79);c.close_path();c.stroke()
        line(c,[(12,10),(12,17)],col,1.7);dot(c,12,17,1.9,col)
    elif name=='arrow':
        line(c,[(6,18),(18,6),(6,6)],col,1.8);line(c,[(18,6),(18,18)],col,1.8)
    elif name=='clock':
        c.arc(12,12,9,0,math.tau);c.stroke();line(c,[(12,6),(12,12),(16,14)],col,1.6)
    elif name=='net':
        for xx,yy in [(9,1),(2,16),(16,16)]:box(c,xx,yy,6,6,1,None,col)
        line(c,[(5,16),(5,12),(19,12),(19,16)],col,1.8)
        line(c,[(12,7),(12,12)],col,1.8)
    c.restore()

def landscape(c):
    import cairo
    rng=random.Random(71)
    c.save()
    box(c,0,0,1184,196,20);c.clip()
    g=cairo.LinearGradient(0,0,0,196)
    for t,clr in [(0,'#0C2233'),(.45,'#215461'),(.85,'#81CEAE'),(1,'#4C9D93')]:
        g.add_color_stop_rgb(t,*rgba(clr)[:3])
    c.set_source(g);c.paint()
    glow=cairo.RadialGradient(899,87,20,899,87,254)
    glow.add_color_stop_rgba(0,.6,1,.82,.58);glow.add_color_stop_rgba(1,.3,1,.85,0)
    c.set_source(glow);c.paint()
    for i in range(152):
        source(c,'#EEFFF7',rng.uniform(.23,.8));c.arc(rng.uniform(380,1184),rng.uniform(0,112),rng.uniform(.25,1.13),0,math.tau);c.fill()
    dot(c,895,87,55,'#C7FFE0')
    for x,y,w in [(776,78,89),(913,100,130),(821,90,96),(768,103,68)]:
        source(c,'#629E97',.36);c.move_to(x,y);c.line_to(x+w,y-1);c.line_to(x+w/3,y+3);c.fill()
    def peak(a,b,noise):
        if b[0]-a[0]<2: return [a]
        m=((a[0]+b[0])/2,(a[1]+b[1])/2+rng.uniform(-noise,noise))
        return peak(a,m,noise*.61)+peak(m,b,noise*.61)
    def ridge(points,col,tree=0):
        pts=[]
        for a,b in zip(points,points[1:]):pts+=peak(a,b,7)
        pts.append(points[-1])
        source(c,col);c.move_to(0,196)
        for x,y in pts:c.line_to(x,y)
        c.line_to(1184,196);c.fill()
        if tree:
            for x,y in pts[::2]:
                h=rng.uniform(.25,1.1)*tree; yy=y-h
                c.move_to(x,yy)
                for sign in (-1,1):
                    for j in range(1,6):
                        c.line_to(x+sign*h*(.06+j*.022),yy+h*j/5)
                        c.line_to(x+sign*h*.042,yy+h*(j-.9)/5)
                    c.line_to(x,yy+h+4);c.close_path();c.fill();c.move_to(x,yy)
            c.new_path()
    ridge([(0,150),(525,133),(644,86),(717,130),(794,96),(809,100),(855,78),(926,111),(1042,61),(1107,96),(1184,76)],'#417A79')
    ridge([(0,150),(535,111),(650,136),(761,91),(839,137),(913,113),(965,132),(1065,88),(1184,125)],'#2D5B64')
    ridge([(0,157),(513,101),(613,120),(718,148),(809,136),(916,158),(1051,132),(1184,83)],'#1B434D',10)
    ridge([(0,145),(427,110),(594,143),(657,135),(801,173),(934,166),(1091,134),(1184,119)],'#102D37',20)
    ridge([(0,157),(444,132),(589,162),(762,183),(855,187),(962,175),(1071,152),(1184,153)],'#0B202B',39)
    for x,y,h in [(1120,116,89),(1165,146,73),(1064,160,67),(1018,158,42),(655,157,55),(604,131,80),(566,151,49)]:
        source(c,'#0B202B')
        for j in range(1,13):
            w=(.04+.011*j)*h
            c.move_to(x,y-h*.25+h*(j-1)/12);c.line_to(x-w,y+h*j/12);c.line_to(x+w,y+h*j/12);c.fill()
        box(c,x-1,y+h*.7,2,60,0,'#0B202B')
    fade=cairo.LinearGradient(240,0,750,0)
    for t,a in [(0,1),(.37,.96),(.68,.56),(1,0)]:fade.add_color_stop_rgba(t,*rgba('#10222F',a))
    c.set_source(fade);c.paint()
    c.restore()

def banner():
    import cairo
    surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,1184,196)
    landscape(cairo.Context(surf))
    return surf

def chart(c,x,y,w,h,hist,col):
    import cairo
    if len(hist)<2 or hist[-1] is None:return
    scale=max(100,max((n or 0) for n in hist))
    pts=[]
    for i,v in enumerate(reversed(hist)):
        if v is None:break
        pts.append((x+w-w*i/59,y+h-max(0,v)*h/scale))
    if len(pts)<2:return
    pts.reverse()
    g=cairo.LinearGradient(0,y,0,y+h);g.add_color_stop_rgba(0,*rgba(col,.32));g.add_color_stop_rgba(1,*rgba(col,.015))
    c.set_source(g);c.move_to(pts[0][0],y+h)
    for p in pts:c.line_to(*p)
    c.line_to(x+w,y+h);c.close_path();c.fill()
    line(c,pts,col,2)
    dot(c,*pts[-1],3,col)

# ---- User-selected local service monitors. No listeners, discovery or proxy. ----
import socket
import re
from concurrent.futures import ThreadPoolExecutor

WATCH = HOME/'.config/sentinel/network.json'
KINDS = ('Plex','Device','TCP')
ROWS=5
INTERVAL=30
MAX_HOSTS=15
PRIVATE=tuple(ipaddress.ip_network(n) for n in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'])
RED='#FF8897'
def endpoint(name,addr,kind,port):
    if not isinstance(name,str) or not 1<=len(name.strip())<=28 or not name.isprintable():
        raise ValueError('Use a name of 1–28 printable characters.')
    if not isinstance(addr,str):raise ValueError('Use one private IPv4 address.')
    try: ip=ipaddress.IPv4Address(addr.strip())
    except ValueError: raise ValueError('Enter just the private IPv4 address, not a URL, range or hostname.') from None
    if not any(ip in n for n in PRIVATE):
        raise ValueError('Only private home IPv4 addresses are supported.')
    if kind not in KINDS:raise ValueError('Use Plex, Device or TCP.')
    if kind=='Device':port=0
    elif isinstance(port,str) and port.strip().isascii() and port.strip().isdigit():port=int(port)
    if kind!='Device' and (type(port)!=int or not 1<=port<=65535):
        raise ValueError('Enter one port between 1 and 65535.')
    return (name.strip(),str(ip),kind,port)

def validate(items):
    if not isinstance(items,list) or len(items)>MAX_HOSTS:raise ValueError('Up to 15 checks allowed.')
    result=[]
    for row in items:
        if not isinstance(row,(list,tuple)) or len(row)!=4: raise ValueError('Invalid device entry.')
        dev=endpoint(*row)
        if any(dev[0].casefold()==e[0].casefold() or dev[1:]==e[1:] for e in result):
            raise ValueError('This name or address and check is already saved.')
        result.append(dev)
    return result

def load_net():
    if WATCH.is_symlink():raise ValueError('Cannot read linked network configuration.')
    if not WATCH.exists():return []
    if not WATCH.is_file() or WATCH.stat().st_size>16384:raise ValueError('Check the network settings file.')
    return validate(json.loads(WATCH.read_text(encoding='utf-8')))

def save_net(old,new):
    if os.geteuid()==0:raise ValueError('Use your regular Pi account, not sudo.')
    new=validate(new)
    if load_net()!=old:raise ValueError('Device list changed. Reopen Home to reload it.')
    atomic(WATCH,(json.dumps(new,indent=2)+'\n').encode())
    return new

def local_links():
    links=[]
    for ln in call(['ip','-o','-4','addr','show','scope','global']).splitlines():
        cols=ln.split()
        if len(cols)<4 or cols[2]!='inet': continue
        try:links.append(ipaddress.IPv4Interface(cols[3]))
        except ValueError:continue
    return links

def on_lan(host,links):
    ip=ipaddress.IPv4Address(host)
    if any(ip==nic.ip for nic in links):return False
    return any(ip in nic.network and (nic.network.prefixlen>=31 or
             ip not in (nic.network.network_address,nic.network.broadcast_address)) for nic in links)

def ping_lan(ip):
    path=shutil.which('ping')
    if not path:return 'No ping tool'
    try:
        p=sp.run([path,'-4','-n','-c','1','-W','1',ip],timeout=2,
                 stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        return {0:'Replied',1:'No reply'}.get(p.returncode,'Ping error')
    except sp.TimeoutExpired:return 'No reply'
    except OSError:return 'Ping error'

def probe_service(dev):
    name,addr,kind,port=dev
    t=time.monotonic()
    try:
        if kind=='TCP':
            with socket.create_connection((addr,port),timeout=1.5):pass
            title='Port open'
        else:
            conn=http.client.HTTPConnection(addr,port,timeout=1.8)
            try:
                conn.request('GET','/identity',headers={'Accept':'application/xml','Connection':'close'})
                r=conn.getresponse()
                if r.status in (401,403):return 'Access denied',None
                if 300<=r.status<400:return 'Redirected',None
                if r.status!=200:return f'HTTP {r.status}',None
                # Inspect only a bounded prefix. Never echo or store the server identifier.
                body=r.read(4096)
                if not (re.search(rb'<MediaContainer(?:\s|>)',body) and b'machineIdentifier=' in body):
                    return 'Unconfirmed',None
                title='Plex replied'
            finally:conn.close()
        return title,max(1,round((time.monotonic()-t)*1000))
    except ConnectionRefusedError:return 'Refused',None
    except TimeoutError:return 'Timed out',None
    except http.client.HTTPException:return 'Bad response',None
    except OSError as e:
        return {errno.EHOSTUNREACH:'No host route',errno.ENETUNREACH:'No LAN route',
                errno.ECONNRESET:'Reset by peer',errno.EPIPE:'Closed',
                errno.EACCES:'Access denied',errno.EPERM:'Blocked',
                errno.ECONNABORTED:'Aborted'}.get(e.errno,'Unreachable'),None

def probe(dev,links):
    # Never infer power state from ICMP silence. Never follow HTTP redirects.
    _,ip,kind,_=dev
    if not links:return ('LAN unknown','Not checked',None,None)
    if not on_lan(ip,links):return ('Not on LAN','Not checked',None,None)
    host=ping_lan(ip)
    if kind=='Device':
        return host,'Ping only',None,(True if host=='Replied' else False if host=='No reply' else None)
    status,ms=probe_service(dev)
    return host,status,ms,ms is not None

def measure(devs):
    if not devs:return []
    links=local_links()
    def run(dev):
        try:return probe(dev,links)
        except Exception:return 'Check error','Unknown',None,None
    with ThreadPoolExecutor(max_workers=3,thread_name_prefix='home-lan') as pool:
        return list(pool.map(run,devs))

def network_cli(args):
    if os.geteuid()==0:raise ValueError('Use your regular Pi account.')
    devs=load_net()
    if args==['remove']:
        if not devs:print('No saved checks.');return
        for j,dev in enumerate(devs,1):print(j,dev[0],dev[1],dev[2])
        answer=input('Number to remove (Enter cancels): ').strip()
        if not answer:return
        if not answer.isdecimal() or not 1<=int(answer)<=len(devs):raise ValueError('Invalid number.')
        save_net(devs,[d for j,d in enumerate(devs,1) if j!=int(answer)])
        print('Removed. Home will reload the list.')
        return
    if args==['add']:
        kind=input('Type: Plex, Device (ping only), or TCP [Device]: ').strip().title() or 'Device'
        name=input('Device name: ')
        addr=input('Private IPv4 address: ')
        port=(input('Port [32400]: ').strip() or '32400') if kind=='Plex' else input('Known TCP port: ') if kind=='Tcp' else 0
        dev=endpoint(name,addr,'TCP' if kind=='Tcp' else kind,port)
        devs=save_net(devs,devs+[dev])
        print('Saved. Home refreshes after the next background check.')
        return
    if args==['plex']:
        print('Add a Plex server on your directly connected home network. No URL or Plex token.')
        host=input('Plex server IPv4 address: ').strip()
        dev=endpoint('Plex',host,'Plex',32400)
        if dev not in devs:
            kept=[d for d in devs if d[0].casefold()=='plex']
            if kept:
                print('A different check is already named Plex. Use add with another name or remove to replace it.')
                return
            devs=save_net(devs,devs+[dev])
        print('Saved for this user:',WATCH)
        print('The background service reloads the list at the next check.')
        return
    return
def net_init(d):
    d.update(health={},health_view=False,active=[],notices=[],alert_page=0,active_only=False,preview_alerts=False,alert_wait='Waiting for monitor',targets=[],results={},net_page=0,net_error='',measuring=False,
             checked=None,net_epoch=0,net_start=None,net_when=None)
    try:d['targets']=monitored()
    except (ValueError,OSError,RecursionError) as e:d['net_error']=str(e)

def net_change(d,items):
    d['targets']=save_net(d['targets'][:-len(UPLINK)],items)+list(UPLINK)
    d['net_epoch']+=1
    d['results']={x:d['results'][x] for x in items if x in d['results']}
    d['net_page']=min(d['net_page'],max(0,(len(d['targets'])-1)//ROWS))
    d.update(net_error='',checked=None,net_when=None,health={},active=[],alert_wait='Waiting for updated checks',refresh_after=0)

# The user service is the sole collector. Home reads the private runtime snapshot.
import signal
UNIT_NAME='sentinel-watch.service'
EVENTS=HOME/'.local/state/sentinel/watch-events.json'
def runtime():
    root=Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
    if not root.is_absolute() or not root.is_dir() or root.stat().st_uid!=os.getuid():
        raise ValueError('User runtime unavailable. Sign in by SSH as your desktop account.')
    folder=root/'sentinel-watch'
    folder.mkdir(exist_ok=True,mode=0o700)
    if folder.is_symlink() or folder.stat().st_uid!=os.getuid() or folder.stat().st_mode & 0o077:
        raise ValueError('Incorrect private runtime directory permissions.')
    return folder

def events():
    if not EVENTS.exists():return []
    if EVENTS.is_symlink() or EVENTS.stat().st_size>262144:raise ValueError('Review the event log.')
    log=json.loads(EVENTS.read_bytes())
    if not isinstance(log,list) or not all(isinstance(i,str) and i.isprintable() for i in log):
        raise ValueError('Bad event log.')
    return log[-120:]

def history():
    return '\n'.join(reversed(events())) or 'No monitoring events yet.'

def sample_net(devs,rows,prev,stamp):
    results={};changes=[]
    for key,row in zip(devs,rows,strict=True):
        prior=prev.get(key,{})
        ok=row[3]
        fails=prior.get('fails',0)+1 if ok is False else 0
        last=prior.get('stable')
        stable=True if ok is True else False if fails>=2 else last
        if stable is not last:
            reason=row[0] if key[2]=='Device' else row[1]
            what=('Recovered' if last is False else 'Passed') if stable else 'Two failures'
            changes.append(f'{key[0]}  |  {what}  |  {reason}')
        results[key]=dict(row=row,hits=(prior.get('hits',[])+[ok])[-16:],
                          seen=stamp if ok else prior.get('seen'),fails=fails,stable=stable)
    return results,changes

# Local in-app alerts: read only existing check outcomes. No extra probes or daemon.
def transitions(old,current,stamp):
    notices=[]
    for key,r in current.items():
        prior=old.get(key,{})
        down=r['stable'] is False
        was=prior.get('stable') is False
        if down:
            r['since']=prior['since'] if was else stamp
        if down==was:continue
        reason=r['row'][0 if key[2]=='Device' else 1]
        notices.append(dict(name=key[0],kind=key[2],down=down,reason=reason,at=stamp,
                            since=r.get('since',prior.get('since',stamp))))
    return notices

def live_alerts(results):
    return [dict(name=k[0],kind=k[2],down=True,since=v['since'],at=v['since'],
                 reason='No current result' if v['row'][3] is None and k[2]!='Health' else v['row'][0 if k[2]=='Device' else 1])
            for k,v in results.items() if v.get('stable') is False and 'since' in v]

def example_alerts(t):
    return [dict(name='CPU temperature',kind='Health',down=False,reason='68.4°C',at=t-30,since=t-210),
            dict(name='CPU temperature',kind='Health',down=True,reason='76.8°C',at=t-210,since=t-210),
            dict(name='Plex',kind='TCP',down=False,reason='Port open',at=t-60,since=t-360),
            dict(name='Plex',kind='TCP',down=True,reason='Refused',at=t-360,since=t-360)]

def elapsed(seconds):
    if seconds<0:return 'Clock changed'
    n=int(seconds)
    if n<60:return f'{n}s'
    if n<3600:return f'{n//60}m {n%60:02d}s'
    return f'{n//3600}h {n//60%60:02d}m'

def alert_title(a):
    if a['down'] and a.get('kind')=='Health':return 'Warning'
    return 'Check failed' if a['down'] else 'Recovered'

def alert_time(a):
    return dt.datetime.fromtimestamp(a['at']).strftime('%b %d  %H:%M:%S')

def show_alerts():
    snap=snapshot()
    if not snap or snap['error'] or 'health' not in snap or [tuple(k) for k,v in snap['devices']]!=monitored():
        raise ValueError('No current 0.3.0 sample. Check sentinel-home status.')
    active=all_active(snap)
    print('Active alerts:',len(active),'| Recent transitions:',len(snap['notices']))
    for heading,rows in [('ACTIVE',active),('RECENT',snap['notices'])]:
        for a in rows:
            print(heading,alert_time(a),'|',a['name'],'|',alert_title(a),'|',a['reason'])
    print('Local display only. The recent list resets when the monitor restarts. See history for older events.')

def test_alerts():
    dev=('Example server','192.0.2.20','TCP',32400)
    old={}
    for i,(success,expect) in enumerate([(True,[]),(False,[]),(True,[]),(False,[]),(False,[True]),
                                           (False,[]),(None,[]),(True,[False]),(True,[])]):
        row=('—','Port open' if success else 'Refused' if success is False else 'Not checked',None,success)
        now,_=sample_net([dev],[row],old,i*30)
        new=transitions(old,now,i*30)
        if [a['down'] for a in new]!=expect:raise ValueError('Alert simulation failed.')
        if i==7 and new[0]['since']!=120:raise ValueError('Recovery timing failed.')
        old=now
    print('PASS | Simulated: one missed check stayed quiet, one failure alert, one recovery.')
    print('Simulation complete. No settings changed.')

# Read only the Pi's own Linux counters, independently of the local web API.
# These are preview policy choices, not hardware limits or SD-card wear tests.
HEALTH=(
    ('CPU temperature','°C',75,70,'Check airflow and the busiest processes.'),
    ('Available RAM','%',10,15,'Check memory use before starting more apps.'),
    ('Root space available','%',10,15,'Review large files on / and back up before removing anything.'))
HEALTH_KEYS=tuple((name,'local','Health',i) for i,(name,*_) in enumerate(HEALTH))

def percent_free(free,total):
    if type(free)!=int or type(total)!=int or not 0<=free<=total or total==0:return None
    return free*100/total

def read_health():
    temp=ram=disk=None
    try:
        raw=int(read('/sys/class/thermal/thermal_zone0/temp'))
        if -40000<=raw<=150000:temp=raw/1000
    except (ValueError,OSError):pass
    try:
        fields={}
        for row in read('/proc/meminfo').splitlines():
            part=row.split()
            if len(part)==3 and part[0] in ('MemAvailable:','MemTotal:') and part[2]=='kB':
                fields[part[0]]=int(part[1])
        ram=percent_free(fields.get('MemAvailable:'),fields.get('MemTotal:'))
    except (ValueError,OSError,OverflowError):pass
    try:
        fs=os.statvfs('/')
        disk=percent_free(fs.f_bavail,fs.f_blocks)
    except (OSError,OverflowError):pass
    return temp,ram,disk

def health_value(i,x):
    if x is None:return 'Unavailable'
    return f'{x:.1f}'+HEALTH[i][1]

def health_limits(i):
    name,unit,warn,clear,_=HEALTH[i]
    return (('≥ ' if warn>clear else '≤ ')+str(warn)+unit,('≤ ' if warn>clear else '≥ ')+str(clear)+unit)

def health_rows(values,old):
    rows=[]
    for i,(key,x) in enumerate(zip(HEALTH_KEYS,values,strict=True)):
        name,unit,warn,clear,_=HEALTH[i]
        if x is None:ok=None
        else:
            tripped=x>=warn if warn>clear else x<=warn
            recovered=x<=clear if warn>clear else x>=clear
            if tripped:ok=False
            elif recovered or old.get(key,{}).get('stable') is not False:ok=True
            else:ok=None  # Keep a confirmed warning until the clear threshold.
        rows.append(('Local',health_value(i,x),x,ok))
    return rows

def sample_health(old,stamp,values):
    current,_=sample_net(HEALTH_KEYS,health_rows(values,old),old,stamp)
    alerts=transitions(old,current,stamp)
    log=[a['name']+'  |  '+alert_title(a)+'  |  '+a['reason'] for a in alerts]
    return current,alerts,log

def health_state(r):
    if not r:return 'Waiting'
    alarm=r['stable'] is False
    if r['row'][2] is None:return 'Warning · no data' if alarm else 'Unavailable'
    if alarm:return 'Warning'
    return 'Confirming' if r['fails'] else 'Normal'

def health_dict(snap):
    return {tuple(k):v for k,v in snap.get('health',[]) if tuple(k) in HEALTH_KEYS}

def all_active(snap):
    return live_alerts({tuple(k):v for k,v in snap['devices']})+live_alerts(health_dict(snap))

def health_report(items):
    print('Pi health | Reading | State | Warn | Clear')
    for i,key in enumerate(HEALTH_KEYS):
        row=items.get(key)
        print(key[0],row['row'][1] if row else '—',health_state(row),*health_limits(i),sep=' | ')

def test_health():
    # The offline simulation does not talk to systemd or change any sensor.
    test_alerts()
    for i in range(3):
        warn,clear=HEALTH[i][2:4]
        old={}
        for n,(x,events_expected) in enumerate([(warn,[]),(None,[]),(warn,[]),(warn,[True]),(warn,[]),
                                      ((warn+clear)/2,[]),(None,[]),(clear,[False]),(clear,[])]):
            values=[42,70,90];values[i]=x
            old,changes,_=sample_health(old,30*n,values)
            if [a['down'] for a in changes]!=events_expected:raise ValueError('Health simulation failed.')
            if n in (3,4,5,6) and len(live_alerts(old))!=1:raise ValueError('Lost an active warning.')
    print('PASS | Temperature, available RAM and free space: warning, missing data and recovery.')

def preflight():
    test_health()
    items,_,_=sample_health({},time.time(),read_health())
    print('Local readings only, taken now. No load test or changes.')
    health_report(items)
    if any(r['row'][2] is None for r in items.values()):print('Unavailable readings cannot open new alerts.')

def watch_loop():
    if os.geteuid()==0:raise ValueError('Not a root service.')
    base=runtime()
    with open(base/'owner','a') as lock:
        collect_loop(base,lock)

def collect_loop(base,lock):
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,lambda *_:stop.set())
    old={};prior_health={};last=None;fault='';start=True;notices=[]
    request=base/'request'
    while not stop.is_set():
        tick=time.monotonic()
        if last is not None and tick-last>90:
            start=True;old={}
            # A gap breaks the streak but is not proof of recovery.
            prior_health={k:dict(r,fails=0) for k,r in prior_health.items()}
        last=tick
        request.unlink(missing_ok=True)
        err=''
        try:
            entries=monitored()
            rows=collect_all(entries)
        except (OSError,ValueError,RecursionError):
            entries=[];rows=[];err='Could not load checks. Review network.json.'
        stamp=time.time()
        current,changes=sample_net(entries,rows,old,stamp)
        pi,extra,updates=sample_health(prior_health,stamp,read_health())
        prior_health=pi
        changes+=updates
        notices=(extra[::-1]+transitions(old,current,stamp)[::-1]+notices)[:40]
        if start:changes.insert(0,'Monitoring started | New baseline')
        if err!=fault:changes.insert(0,err or 'Configuration readable again')
        if changes:
            when=dt.datetime.fromtimestamp(stamp).astimezone().isoformat(timespec='seconds')
            atomic(EVENTS,(json.dumps((events()+[when+'  '+m for m in changes])[-120:])+'\n').encode())
        old=current;start=False;fault=err
        data=dict(stamp=stamp,tick=time.monotonic(),error=err,devices=list(current.items()),notices=notices,health=list(pi.items()),filter_version=1)
        atomic(base/'latest.json',json.dumps(data).encode())
        due=max(tick+INTERVAL,time.monotonic()+3)
        while not stop.wait(1) and time.monotonic()<due:
            if time.monotonic()-tick>=3 and request.is_file():break

def snapshot():
    p=runtime()/'latest.json'
    if not p.exists():return None
    if p.is_symlink() or p.stat().st_size>65536:raise ValueError('Invalid monitor snapshot.')
    info=json.loads(p.read_bytes())
    if not 0<=time.monotonic()-info['tick']<75:return None
    return info

def sync_home(d):
    now=time.monotonic()
    if now<d.get('refresh_after',0):return False
    d['refresh_after']=now+1
    try:
        selected=monitored()
        d['targets']=selected
        d['net_page']=max(0,min(d['net_page'],(len(selected)-1)//ROWS))
        d['net_error']=''
        snap=snapshot()
        if snap is None or snap['error'] or [tuple(k) for k,v in snap['devices']]!=selected:
            msg=(snap or {}).get('error') or ('Waiting for updated checks' if snap else 'No recent background results')
            d.update(health={},active=[],alert_wait=msg)
            if d.get('watch_msg')==msg and not d['results'] and d.get('last_targets')==selected:return False
            d['last_targets']=selected
            d.update(watch_msg=msg,checked=None,results={})
            return True
        if d.get('net_start') is not None and snap['tick']>=d['net_start']:
            d['net_start']=None
            if d['error'].startswith('Check requested'):d['error']=''
        if d.get('snapshot_tick')==snap['tick'] and not d.get('watch_msg'):return False
        out={}
        for k,r in snap['devices']:
            out[tuple(k)]=dict(row=r['row'],hits=r['hits'],seen=dt.datetime.fromtimestamp(r['seen']) if r['seen'] else None)
        d.update(health=health_dict(snap),active=all_active(snap),notices=snap.get('notices',[]),
                 alert_wait='' if 'health' in snap else 'Waiting for monitor data')
        d.update(results=out,checked=dt.datetime.fromtimestamp(snap['stamp']),watch_msg='',snapshot_tick=snap['tick'])
    except (ValueError,KeyError,OSError,TypeError,RecursionError,OverflowError,IndexError):
        d.update(health={},active=[],alert_wait='Monitor unavailable',results={},checked=None,watch_msg='Check service and device list',targets=[],net_error='Could not load local monitor data.')
    return True

def manager(*args):
    sp.run(['systemctl','--user',*args],check=True,timeout=35)

# These are fixed checks, separate from editable LAN devices. No public target input.
LOCAL_DNS=('Pi-hole DNS','127.0.0.1','DNS',53)
UPLINK=(('Internet path','1.1.1.1','TCP4',443),('DNS lookup','example.com','DNS',0),LOCAL_DNS)

def local_dns():
    if call(['systemctl','show','-p','LoadState','--value','pihole-FTL.service'])=='not-found':
        return '—','Not installed',None,None
    start=time.monotonic()
    def result(name,healthy):
        return '—',name,max(1,round(1000*(time.monotonic()-start))) if healthy else None,healthy
    try:
        querying=False
        proc=sp.run(['/usr/bin/systemctl','is-active','pihole-FTL.service'],
                    stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=2,
                    env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        active=proc.stdout.strip()
        if active in (b'inactive',b'failed',b'deactivating'):return result('FTL stopped',False)
        if active not in (b'active',b'reloading'):return result('FTL unknown',None)
        start=time.monotonic()
        querying=True
        proc=sp.run(['/usr/bin/dig','-r','-4','@127.0.0.1','-p','53','example.com.','A',
                     '+time=2','+tries=1','+noall','+comments','+answer'],
                    stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=5,
                    env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        answer=proc.stdout[:65536]
        status=re.search(rb'^;; .*?status: ([A-Z0-9]+),',answer,re.M)
        if not status:
            return result('No DNS reply' if proc.returncode else 'Bad response',False)
        code=status.group(1)
        if code!=b'NOERROR':
            return result(code.decode('ascii')[:14],False)
        if proc.returncode!=0:return result('Query error',False)
        found=False
        for line in answer.splitlines():
            cols=line.split()
            if len(cols)!=5 or cols[0].lower()!=b'example.com.' or cols[2:4]!=[b'IN',b'A']:continue
            try:addr=ipaddress.IPv4Address(cols[4].decode('ascii'))
            except ValueError:continue
            found=True
            if addr.is_global and not addr.is_multicast:return result('Resolved',True)
        return result('Nonpublic IP' if found else 'No IPv4 result',False)
    except FileNotFoundError as e:return result('Missing dig' if e.filename=='/usr/bin/dig' else 'Missing tool',None)
    except sp.TimeoutExpired:return result('Timed out',False if querying else None)
    except OSError:return result('Check error',None)

def monitored():
    return load_net()+list(UPLINK)

def outside(key):
    settings=choices()
    if not settings.get('pihole' if key==LOCAL_DNS else 'external'):
        return '—','Not enabled',None,None
    if key==LOCAL_DNS:return local_dns()
    t=time.monotonic()
    try:
        if key==UPLINK[0]:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as conn:
                conn.settimeout(3)
                conn.connect(('1.1.1.1',443))
            title='Port open'
        elif key==UPLINK[1]:
            # Use glibc's DNS service rather than /etc/hosts or a hardcoded DNS server.
            child=sp.run(['/usr/bin/getent','-s','dns','ahostsv4','example.com.'],
                       stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=5,
                       env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
            if child.returncode not in (0,2):return '—','Lookup error',None,None
            ips=[]
            for ln in child.stdout.splitlines():
                if not ln.split():continue
                try:ips.append(ipaddress.IPv4Address(ln.split()[0].decode('ascii')))
                except ValueError:continue
            if not ips:return '—','No IPv4 result',None,False
            if not any(ip.is_global and not ip.is_multicast for ip in ips):
                return '—','Nonpublic IP',None,False
            title='Resolved'
        else:raise ValueError('Not a built-in check.')
        return '—',title,max(1,round((time.monotonic()-t)*1000)),True
    except (TimeoutError,sp.TimeoutExpired):return '—','Timed out',None,False
    except FileNotFoundError:return '—','Missing tool',None,None
    except ConnectionRefusedError:return '—','Refused',None,False
    except OSError:
        if key==UPLINK[1]:return '—','Check error',None,None
        return '—','No connection',None,False

def collect_all(items):
    n=len(items)-len(UPLINK)
    if n<0 or tuple(items[n:])!=UPLINK:raise ValueError('Invalid check set.')
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending=[pool.submit(outside,k) for k in UPLINK]
        return measure(items[:n])+[f.result() for f in pending]

def test_line():
    print('One-time test | pihole-FTL and example.com via 127.0.0.1:53')
    _,status,ms,ok=local_dns()
    print('Pi-hole DNS |',status,(str(ms)+' ms' if ms is not None else ''))
    if ok is not True:
        if status=='Missing dig':print('Install bind9-dnsutils, then repeat the test.')
        raise ValueError('Local test did not pass. No changes made.')

def line_report(snap):
    rows={tuple(k):r['row'] for k,r in snap['devices']}
    if all(k in rows for k in UPLINK):print(diagnose(rows))

def diagnose(rows):
    if any(rows[k][1]=='Not enabled' for k in UPLINK):
        return 'Optional checks are off. Run sentinel-home setup to choose checks. Gray means no verdict.'
    wan,dns,pi=(rows[k][3] for k in UPLINK)
    if pi is None:return 'Pi-hole check unavailable. Check FTL status and dig.'
    if pi is False:
        if dns is True:return 'Pi DNS works. Check local FTL, filtering or the Pi-hole upstream resolver.'
        if wan is True:return 'TCP works but both DNS checks failed. Check upstream DNS and filtering.'
        return 'Multiple checks need attention. Check the Pi connection and local Pi-hole status.'
    if dns is False:return 'Local Pi-hole answered. Check the system DNS path or filtering.'
    if wan is False:return 'Pi-hole answered. The separate TCP connection failed; a cached DNS answer is possible.'
    if dns is True and wan is True:return 'Both DNS paths and TCP passed. This does not verify ad blocking.'
    return 'Pi-hole answered. Review the other checks.'

def report():
    print('SENTINEL Home 0.3.0 | Lab map')
    print('Background service:',call(['systemctl','--user','is-active',UNIT_NAME]) or 'unavailable')
    print('User lingering:',call(['loginctl','show-user',str(os.getuid()),'-p','Linger','--value']) or 'unknown')
    snap=snapshot()
    if not snap:print('No recent sample.');return
    if snap['error']:print(snap['error']);return
    if [tuple(k) for k,v in snap['devices']]!=monitored():print('Waiting for next update.');return
    print('Last check:',dt.datetime.fromtimestamp(snap['stamp']).astimezone().isoformat(timespec='seconds'))
    if not snap['devices']:print('No saved checks.')
    for (name,addr,kind,port),item in snap['devices']:
        host,svc,ms,ok=item['row']
        print(name,addr+(f':{port}' if port else ''),('|' if kind in ('TCP4','DNS') else '| Ping: '+host+' |'),svc,(str(ms)+' ms' if ms!=None else ''))

    line_report(snap)
    if 'health' in snap:health_report(health_dict(snap))
    if 'notices' in snap:print('Active alerts:',len(all_active(snap)))

# Opt-in diagnostic, not a scheduled check. Only fixed names and loopback.
DNS_TRIALS=(('example.com.','A'),('doubleclick.net.','A'),('doubleclick.net.','AAAA'))
def classify_dns(name,rr,raw,rc):
    if (name,rr) not in DNS_TRIALS:raise ValueError('Unknown test question.')
    if len(raw)>65536 or rc:return 'Unknown','Lookup failed'
    hdr=re.search(rb'^;; ->>HEADER<<- .*?status: ([A-Z0-9]+),',raw,re.M)
    if not hdr:return 'Unknown','No DNS header'
    status=hdr[1].decode('ascii')
    if status not in ('NOERROR','NXDOMAIN'):return 'Unknown',status[:15]
    blocked=bool(re.search(rb'^; EDE: 15(?:\s|$)',raw,re.M))
    addresses=set();answer=False
    for ln in raw.splitlines():
        if ln.strip()==b';; ANSWER SECTION:':answer=True;continue
        if not answer:continue
        if not ln.strip() or ln.startswith(b';'):break
        parts=ln.split()
        if len(parts)<4:return 'Unknown','Invalid answer'
        if parts[3]==b'CNAME':return 'Unknown','Alias returned'
        if len(parts)!=5 or parts[0].lower()!=name.encode('ascii') or parts[2:4]!=[b'IN',rr.encode('ascii')]:
            return 'Unknown','Unexpected answer'
        try:ip=ipaddress.ip_address(parts[-1].decode('ascii'))
        except ValueError:return 'Unknown','Invalid address'
        if ip.version!=(4 if rr=='A' else 6):return 'Unknown','Wrong record type'
        addresses.add(ip)
    if status=='NXDOMAIN' and addresses:return 'Unknown','Mixed response'
    if addresses and all(x.is_unspecified for x in addresses):
        return 'Null reply','0.0.0.0' if rr=='A' else '::'
    if addresses:
        if blocked or any(x.is_unspecified for x in addresses):return 'Unknown','Mixed response'
        if all(x.is_global and not x.is_multicast for x in addresses):return 'Public IP','Address returned'
        return 'Unknown','Local or special IP'
    if blocked:return 'Block reported','EDE 15'
    return 'Unknown','NXDOMAIN' if status=='NXDOMAIN' else 'No address'

def one_dns(name,rr):
    if (name,rr) not in DNS_TRIALS:raise ValueError('Only built-in DNS checks are allowed.')
    try:
        child=sp.run(['/usr/bin/dig','-r','-4','@127.0.0.1','-p','53',name,rr,
                      '+time=2','+tries=1','+edns=0','+nocookie','+nosearch'],
                     stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=5,
                     env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        return classify_dns(name,rr,child.stdout,child.returncode)
    except FileNotFoundError:return 'Unknown','Missing dig'
    except sp.TimeoutExpired:return 'Unknown','Timed out'
    except OSError:return 'Unknown','Query error'

def dns_verdict(rows):
    # Never interpret a failed control, empty answer or missing IPv6 record as proof of filtering.
    if rows[0][0]!='Public IP':return ('Check the control lookup','example.com did not return a public IPv4 address. Check DNS before judging blocking.',GOLD)
    states=[r[0] for r in rows[1:]]
    yes=('Null reply','Block reported')
    if all(st in yes for st in states):
        return ('Both replies indicate blocking','The resolver returned a block signal for both address types. Check the Pi-hole query log to identify the source.',MINT)
    if 'Public IP' in states:
        if any(st in yes for st in states):
            return ('Different results by address type','One lookup returned a public address. Compare A and AAAA in the Pi-hole query log.',GOLD)
        return ('Public address returned','At least one lookup returned a public address. Check the rule for this domain and client.',GOLD)
    if any(st in yes for st in states):
        return ('One block signal','The other lookup is inconclusive. Check the matching A and AAAA entries in the Pi-hole query log.',GOLD)
    return ('No clear result','Check the Pi-hole query log and blocking mode. Empty replies alone do not prove a block.',GOLD)

def run_dns():
    try:
        proc=sp.run(['/usr/bin/systemctl','is-active','pihole-FTL.service'],stdin=sp.DEVNULL,
                    stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=3,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        if proc.returncode or proc.stdout.strip() not in (b'active',b'reloading'):
            raise ValueError('FTL is not confirmed active. Check the Pi-hole service.')
    except (OSError,sp.TimeoutExpired):
        raise ValueError('Cannot confirm Pi-hole status. No test sent.') from None
    rows=[one_dns(n,r) for n,r in DNS_TRIALS]
    return dict(stamp=time.time(),rows=rows)

def dns_cli():
    print('On demand | loopback 127.0.0.1:53 | three DNS queries only',flush=True)
    result=run_dns()
    for (name,rr),(state,reason) in zip(DNS_TRIALS,result['rows'],strict=True):
        print(name.rstrip('.'),rr,'|',state,'|',reason)
    title,why,_=dns_verdict(result['rows'])
    print(title+':',why)
    print('This is the Pi’s local view, not your Windows DNS path or all domains.')

def test_filter():
    control=b';; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 42\n;; ANSWER SECTION:\n'
    outcomes=[classify_dns(n,k,control+n.encode()+b' 60 IN '+k.encode()+b' '+v+b'\n',0)
              for (n,k),v in zip(DNS_TRIALS,(b'93.184.216.34',b'0.0.0.0',b'::'),strict=True)]
    if dns_verdict(outcomes)[2]!=MINT:raise ValueError('DNS simulation failed.')
    for idx in range(3):
        trial=outcomes.copy();trial[idx]=('Unknown','No address')
        if dns_verdict(trial)[2]!=GOLD:raise ValueError('Inconclusive result misclassified.')
    print('PASS | Simulated DNS replies and missing results. No DNS test queries sent.')

def filter_draw(c,d,button):
    busy=d.get('testing_dns')
    report=d.get('dns_report')
    def ctl(key,x,w,title,enabled=True,main=False):
        on=enabled and button(key,x,113,w,48)
        box(c,x,113,w,48,10,MINT if main and enabled else '#223646' if on else PANEL,None if main and enabled else RULE)
        label(c,x+w/2,143,title,15,BASE_BG if main and enabled else INK if enabled else QUIET,True,.5)
    ctl('tab2return',846,174,'←  Network')
    ctl('dnsrun',1034,198,'Testing…' if busy else 'Run again' if report else 'Run test',not busy,True)
    label(c,48,144,'Pi-hole DNS test',34,INK,True)
    stamp=dt.datetime.fromtimestamp(report['stamp']).strftime('%b %d   %H:%M:%S') if report else 'On demand'
    label(c,50,180,'Local resolver    /    127.0.0.1:53    /    '+stamp,15,QUIET)
    if busy:
        title,note,col='Waiting for DNS replies','The monitor keeps running. You can leave this page during the test.',GOLD
    elif d.get('dns_problem'):
        title,note,col='Test unavailable',d['dns_problem'],GOLD
    elif report:title,note,col=dns_verdict(report['rows'])
    else:
        title,note,col='Ready to test','Run three DNS queries through the Pi. They may appear in the query log or be forwarded upstream.',MINT
    box(c,48,205,1184,112,15,'#112C31' if col==MINT else '#2B2524',RULE)
    dot(c,80,246,5,col)
    label(c,99,254,title,24,col,True,limit=1088)
    label(c,76,290,note,16,INK,limit=1120)
    box(c,48,338,1184,269,16,PANEL,RULE)
    for x,t in [(75,'DOMAIN'),(444,'RECORD'),(641,'RESPONSE'),(967,'DETAIL')]:
        label(c,x,374,t,12,QUIET,True)
    for i,(name,kind) in enumerate(DNS_TRIALS):
        y=391+70*i
        line(c,[(73,y),(1207,y)],RULE)
        label(c,75,y+43,name[:-1],18,INK,True)
        label(c,444,y+42,kind+'   /   IPv'+('4' if kind=='A' else '6'),15,QUIET,mono=True)
        state,why=report['rows'][i] if report else ('Waiting' if busy else 'Not run','—')
        color=QUIET if not report else MINT if (state=='Public IP' if i==0 else state in ('Block reported','Null reply')) else GOLD
        dot(c,646,y+36,4,color)
        label(c,663,y+42,state,16,color,True)
        label(c,967,y+42,why,16,INK,limit=234,mono=True)
    label(c,50,644,'This tests the Pi’s own DNS path. Other clients can have different rules or use a different resolver.',15,QUIET)
    label(c,50,676,'The test runs only on request. No browsing history, passwords or DNS settings are read or changed.',15,QUIET)

def filter_worker(q):
    try:q.put(('dnsresult',run_dns(),''))
    except ValueError as e:q.put(('dnsresult',None,str(e)))
    except Exception:q.put(('dnsresult',None,'Could not finish the test. Check Pi-hole and dig.'))

# Logical monitor map. No packets generated on entry, paging or cache refresh.
# Parse a one-time local kernel cache snapshot. Do not store MACs or infer identity.
MAP_ROWS=3
CACHE_ROWS=5
HOSTS_LOCAL=('eth','wlan','end','enp','enx','wlp')
def selected_lan(d):
    return [k for k in d.get('targets',[]) if k not in UPLINK]

def cache_list(interfaces,entries):
    if not isinstance(interfaces,list) or not isinstance(entries,list):
        raise ValueError('Unexpected network data.')
    links={};own=set()
    for dev in interfaces:
        if not isinstance(dev,dict):continue
        nic=dev.get('ifname','')
        if not isinstance(nic,str) or not re.fullmatch('[a-zA-Z0-9_.-]{1,15}',nic):continue
        for addr in dev.get('addr_info') or []:
            if not isinstance(addr,dict) or addr.get('family')!='inet':continue
            try:link=ipaddress.IPv4Interface(str(addr['local'])+'/'+str(addr['prefixlen']))
            except (ValueError,KeyError):continue
            own.add(link.ip)
            if nic.startswith(HOSTS_LOCAL) and addr.get('scope')=='global' and any(link.ip in p for p in PRIVATE):
                links.setdefault(nic,[]).append(link)
    if not links:raise ValueError('No private IPv4 address found on Ethernet or Wi-Fi.')
    visible={}
    for item in entries:
        if not isinstance(item,dict):continue
        nic=item.get('dev')
        if not isinstance(nic,str) or nic not in links:continue
        try:ip=ipaddress.IPv4Address(str(item['dst']))
        except (KeyError,ValueError):continue
        if ip in own or not any(ip in p for p in PRIVATE) or not on_lan(str(ip),links[nic]):continue
        flag=item.get('state',[])
        if isinstance(flag,list) and len(flag)==1:flag=flag[0]
        if not isinstance(flag,str) or flag.upper() not in ('REACHABLE','DELAY','PROBE','STALE'):continue
        mac=item.get('lladdr','')
        if not isinstance(mac,str) or not re.fullmatch(r'(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}',mac):continue
        if int(mac[:2],16)&1 or mac=='00:00:00:00:00:00':continue
        visible[ip,nic]=flag.upper()
    return [(str(ip),nic,visible[ip,nic]) for ip,nic in sorted(visible)][:1024]

def read_cache():
    exe=next((f for f in ['/usr/sbin/ip','/usr/bin/ip','/sbin/ip'] if Path(f).is_file()),None)
    if not exe:raise ValueError('The ip utility is missing. Your saved checks are unchanged.')
    def listing(args):
        p=sp.run([exe,'-j','-4',*args],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,
                 env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C'},timeout=2)
        if p.returncode or len(p.stdout)>2097152:raise ValueError('Could not read the local network tables.')
        return json.loads(p.stdout)
    return cache_list(listing(['address','show','scope','global']),listing(['neigh','show']))

def cache_worker(q):
    try:items=read_cache();problem=''
    except (OSError,sp.TimeoutExpired,ValueError,TypeError,RecursionError) as exc:
        items=[];problem=str(exc) if type(exc)==ValueError else 'Could not read the Pi network cache.'
    except Exception:items=[];problem='Cache unavailable. The saved checks still work.'
    q.put(('peers',items,problem,time.time()))

def not_saved(d):
    watched={k[1] for k in selected_lan(d)}
    return [row for row in d.get('peers',[]) if row[0] not in watched]

def map_status(k,sample):
    result=sample.get('row',('—','Waiting',None,None))
    desc=result[0] if k[2]=='Device' else result[1]
    if result[3] is None:return QUIET,desc
    return (MINT if result[3] else GOLD if desc in ('Access denied','Redirected','Unconfirmed') else RED),desc

def map_addr(k):
    return k[1]+(':'+str(k[3]) if k[3] else '')

def map_cli():
    d=state();net_init(d);sync_home(d)
    print('SENTINEL Home 0.3.0 | Lab map | Background results only')
    if d.get('watch_msg'):print(d['watch_msg'])
    for k in d['targets']:
        print(k[0],map_addr(k),'|',map_status(k,d['results'].get(k,{}))[1])
    print('No new probes. Open Network > Lab map > Neighbors for cached IPv4 addresses.')

def map_button(c,button,key,x,y,w,h,txt,accent=False):
    on=button(key,x,y,w,h)
    box(c,x,y,w,h,10,('#95F5DE' if on else MINT) if accent else '#213646' if on else PANEL,None if accent else RULE)
    label(c,x+w/2,y+h/2+5,txt,15,BASE_BG if accent else INK,True,.5,limit=w-11)

def wire(c,a,b,y,tint,chosen=False):
    # Curved paths indicate check relationships, not physical hops.
    x,o=a
    for width,opacity in [(7,.055),(2.1 if chosen else 1.5,.92 if chosen else .57)]:
        c.new_path();c.move_to(x,y)
        c.curve_to(x+o*104,y,b-o*92,369,b,369)
        source(c,tint,opacity);c.set_line_width(width);c.stroke()
    dot(c,x,y,5,tint);dot(c,x,y,2,PANEL)
    dot(c,x+.5*(b-x)+4.5*o,(y+369)/2,3,tint)

def map_key(k):
    return 'node:'+json.dumps(k,separators=(',',':'))

def lab_draw(c,d,button):
    lan=selected_lan(d)
    checks=[k for k in (LOCAL_DNS,UPLINK[1],UPLINK[0]) if k in d['targets']]
    count=len(lan)+len(checks)
    good=sum(1 for item in d['results'].values() if item['row'][3] is True)
    pages=max(1,(len(lan)+MAP_ROWS-1)//MAP_ROWS)
    pg=d['map_pg']=min(pages-1,max(0,d.get('map_pg',0)))
    left=lan[pg*MAP_ROWS:pg*MAP_ROWS+MAP_ROWS]
    shown=left+checks
    k=d.get('map_key')
    if k not in shown:
        k=next((a for a in shown if d['results'].get(a,{}).get('row',[None]*4)[3] is False),shown[0] if shown else None)
        d['map_key']=k
    label(c,48,143,'Lab map',35,INK,True)
    when=d.get('watch_msg') or ('Last check  '+d['checked'].strftime('%H:%M:%S') if d.get('checked') else 'Waiting for checks')
    label(c,50,179,when+'   /   Select a card to inspect its results.',15,GOLD if d.get('watch_msg') else QUIET,limit=650)
    map_button(c,button,'tab2return',723,111,144,46,'←  Network')
    if count:map_button(c,button,'poll',881,111,149,46,'Check now')
    map_button(c,button,'peers',1044,111,188,46,'Neighbors  →',True)
    box(c,48,202,1184,343,16,'#0D1925',RULE)
    for x in range(390,908,22):
        for y in range(224,543,22):dot(c,x,y,1,'#1E3140')
    for i,group in enumerate((left,checks)):
        for j,dev in enumerate(group):
            y=273+105*j if len(group)==3 else 319+106*j if len(group)==2 else 369
            tone,_=map_status(dev,d['results'].get(dev,{}))
            wire(c,(920,-1) if i else (360,1),717 if i else 563,y,tone,dev==k)
    for radius,col in [(112,'#142736'),(94,'#1B3842'),(77,'#173A40'),(69,'#102731')]:
        dot(c,640,369,radius,col)
    for ring,col in [(112,'#243C4F'),(93,'#29515A'),(77,MINT)]:
        c.new_path();source(c,col,.8);c.set_line_width(1);c.arc(640,369,ring,0,math.tau);c.stroke()
    icon(c,'brand',618,313,MINT,44)
    label(c,640,382,'SENTINEL',17,INK,True,.5)
    label(c,640,406,'Pi  ·  '+str(good)+' / '+str(count),14,MINT,True,.5,limit=119)
    label(c,640,497,d.get('ip','—'),15,INK,False,.5,235,True)
    label(c,640,519,'Checks passed',13,QUIET,False,.5)
    label(c,73,233,'SAVED LAN CHECKS',12,QUIET,True)
    label(c,922,233,'DNS & INTERNET',12,QUIET,True)
    if pages>1:
        if pg>0:map_button(c,button,'map_prev',403,218,78,34,'Prev')
        label(c,521,240,f'{pg+1} / {pages}',14,INK,True,.5)
        if pg+1<pages:map_button(c,button,'map_next',560,218,78,34,'Next')
    for side,group in enumerate((left,checks)):
        x=920 if side else 72
        for j,dev in enumerate(group):
            y=(273+105*j if len(group)==3 else 319+106*j if len(group)==2 else 369)-35
            tone,txt=map_status(dev,d['results'].get(dev,{}))
            on=button(map_key(dev),x,y,288,70)
            box(c,x,y,288,70,12,'#193343' if dev==k else '#1A2C3B' if on else PANEL,tone if on or dev==k else RULE)
            ic='portal' if dev==UPLINK[0] else 'cpu' if dev==LOCAL_DNS else 'lan' if dev==UPLINK[1] else 'desktop' if dev[2]=='Device' else 'terminal'
            box(c,x+13,y+15,40,40,10,'#0C1A27')
            icon(c,ic,x+22,y+24,tone,22)
            label(c,x+66,y+29,dev[0],17,INK,True,limit=211)
            dot(c,x+71,y+49,3,tone)
            label(c,x+82,y+54,txt,14,tone,True,limit=194)
        if not group:
            label(c,x+144,345,'No saved checks' if not side else 'Waiting for results',18,QUIET,True,.5)
            if not side and not d.get('net_error') and checks:map_button(c,button,'add',x+54,371,180,44,'+  Add device')
    box(c,48,560,1184,113,14,PANEL,RULE)
    if k:
        item=d['results'].get(k,{})
        host,svc,ms,ok=item.get('row',('—','Waiting',None,None))
        trend=item.get('hits',[])[-16:]
        seen=item.get('seen')
        tick='—' if seen is None else seen.strftime('%H:%M:%S' if seen.date()==d['now'].date() else '%b %d %H:%M')
        label(c,73,596,k[0],19,INK,True,limit=300)
        typ='Ping' if k[2]=='Device' else 'TCP' if k[2]=='TCP4' else k[2]
        label(c,73,633,typ+'  '+map_addr(k),15,QUIET,limit=300,mono=True)
        for x,title,value in [(388,'LAST SUCCESS',tick),(575,'RESPONSE',str(ms)+' ms' if ms!=None else '—')]:
            label(c,x,594,title,12,QUIET,True)
            label(c,x,631,value,17,INK,mono=True,limit=176)
        label(c,729,594,'LAST 16 CHECKS',12,QUIET,True)
        for i,v in enumerate([None]*(16-len(trend))+trend):
            box(c,729+13*i,612,9,23,3,MINT if v is True else RED if v is False else '#34495C')
        if k in lan:map_button(c,button,'map_edit',1055,590,149,49,'Edit check')
        else:label(c,1200,620,'Fixed check',15,QUIET,True,1)
    else:label(c,640,621,d.get('net_error') or 'Waiting for updated checks.',17,GOLD,True,.5,limit=1070)
    if not d['error'] and d['online'] is not False:label(c,50,701,'Lines connect each check to the Pi, not physical cables. A failed check does not prove a device is offline.',14,QUIET,limit=1180)

def peers_draw(c,d,button):
    rows=not_saved(d)
    pages=max(1,(len(rows)+CACHE_ROWS-1)//CACHE_ROWS)
    page=d['peer_pg']=min(max(d.get('peer_pg',0),0),pages-1)
    busy=d.get('cache_busy')
    msg=d.get('cache_problem')
    stamp=dt.datetime.fromtimestamp(d['cache_stamp']).strftime('%H:%M:%S') if d.get('cache_stamp') else '—'
    label(c,48,144,'Neighbors',35,INK,True)
    label(c,50,180,'Pi cache at '+stamp+'    /    '+str(len(rows))+' unsaved addresses    /    IPv4 only',15,QUIET,limit=725)
    map_button(c,button,'lab',846,111,176,46,'←  Lab map')
    if busy:label(c,1128,140,'Reading…',15,MINT,True,.5)
    else:map_button(c,button,'cache',1038,111,194,46,'Refresh cache',True)
    box(c,48,208,1184,382,16,PANEL,RULE)
    for x,title in [(75,'PRIVATE ADDRESS'),(403,'INTERFACE'),(676,'CACHE STATE'),(1038,'MONITORING')]:
        label(c,x,244,title,12,QUIET,True)
    if not rows or busy or msg:
        label(c,640,387,'Reading local tables' if busy else 'Cache unavailable' if msg else 'No other addresses cached',25,INK,True,.5)
        label(c,640,432,msg or 'Only private addresses the Pi has learned on Ethernet or Wi-Fi can appear here.',16,QUIET,False,.5,1100)
    else:
        for j,(addr,nic,flag) in enumerate(rows[page*CACHE_ROWS:page*CACHE_ROWS+CACHE_ROWS]):
            y=261+65*j
            line(c,[(72,y),(1208,y)],RULE)
            label(c,75,y+40,addr,18,INK,True,mono=True)
            label(c,403,y+40,nic,16,QUIET,mono=True)
            label(c,676,y+40,flag,15,BLUE if flag=='REACHABLE' else QUIET,True)
            if len(selected_lan(d))<MAX_HOSTS and not d.get('net_error'):
                map_button(c,button,'peer:'+addr,1038,y+12,163,40,'+  Review')
            else:label(c,1038,y+40,'List unavailable' if d.get('net_error') else 'List full',14,GOLD)
    label(c,50,624,'A cache entry is not proof a device is online. Verify the IP before saving.',15,QUIET,limit=856)
    label(c,50,654,'Review opens the device form. Monitoring starts only after you save.',15,QUIET,limit=850)
    if pages>1 and not busy:
        if page:map_button(c,button,'prev_peer',929,613,100,45,'Previous')
        label(c,1080,641,str(page+1)+' / '+str(pages),14,INK,False,.5)
        if page+1<pages:map_button(c,button,'next_peer',1132,613,100,45,'Next')


def net_draw(c,d,button):
    if 'targets' not in d:net_init(d)
    selected=d['targets']
    results=d['results']
    def ctl(action,x,y,w,h,t,mint=False):
        on=button(action,x,y,w,h)
        box(c,x,y,w,h,10,('#91F5DD' if on else MINT) if mint else '#223646' if on else PANEL,None if mint else RULE)
        label(c,x+w/2,y+h/2+5,t,15,BASE_BG if mint else INK,True,.5)
    def pill(x,y,t,col):
        box(c,x,y,117,29,14,{'ok':'#143630','bad':'#39212E','wait':'#342D26','quiet':'#1E2B3C'}[col])
        label(c,x+58.5,y+19,t,13,{'ok':MINT,'bad':RED,'wait':GOLD,'quiet':QUIET}[col],True,.5)
    label(c,48,146,'Network',36,INK,True)
    count=sum(it.get('row',[None]*4)[3] is True for it in results.values())
    st='Checking…' if d['measuring'] else 'Last check  '+d['checked'].strftime('%H:%M:%S') if d['checked'] else 'No checks yet'
    note=d.get('watch_msg') or f'{count} of {len(selected)} checks passed    /    {st}    /    Background · 30 sec'
    label(c,50,180,note,15,GOLD if d.get('watch_msg') else QUIET,limit=790)
    ctl('lab',406,114,153,48,'Lab map')
    ctl('filter',575,114,148,48,'DNS test')
    ctl('history',738,114,132,48,'History')
    if selected:ctl('poll',888,114,148,48,'Check now')
    if len(selected)<MAX_HOSTS+len(UPLINK) and not d['net_error']:ctl('add',1050,114,182,48,'+  Add device',True)
    if not selected:
        box(c,48,218,1184,376,17,PANEL,RULE)
        icon(c,'lan',610,267,MINT,60)
        label(c,640,384,'Keep an eye on your home network',26,INK,True,.5)
        if d['net_error']:
            label(c,640,436,'Unable to load ~/.config/sentinel/network.json',17,GOLD,False,.5)
            label(c,640,479,d['net_error'],16,QUIET,False,.5,1080)
        else:
            label(c,640,428,'Add a Plex server, a device that replies to ping, or a service with a known TCP port.',17,QUIET,False,.5)
            label(c,640,463,'Add your own devices. Optional DNS and Internet checks: sentinel-home setup.',16,QUIET,False,.5)
            ctl('first',521,502,238,52,'Add your first device',True)
        return
    box(c,48,209,1184,396,17,PANEL,RULE)
    for x,t in [(74,'DEVICE'),(348,'PING'),(502,'SERVICE'),(689,'TIME'),(803,'LAST SUCCESS'),(988,'RECENT CHECKS')]:
        label(c,x,246,t,12,QUIET,True)
    start=d['net_page']*ROWS
    for i,dev in enumerate(selected[start:start+ROWS]):
        y=263+68*i
        j=start+i
        name,addr,kind,port=dev
        row=results.get(dev,{})
        host,svc,ms,ok=row.get('row',('Waiting…','—',None,None))
        line(c,[(72,y),(1208,y)],RULE)
        label(c,75,y+28,name,17,INK,True,limit=250)
        label(c,75,y+51,(kind if port or dev in UPLINK else 'Ping')+'   '+addr+(f':{port}' if port else ''),14,QUIET,mono=True,limit=255)
        pill(348,y+19,host,'ok' if host=='Replied' else 'wait' if host in ('No reply','Ping error','No ping tool') else 'quiet')
        clr=MINT if ok else RED if ok is False else QUIET
        if kind=='Device':clr=QUIET
        if svc in ('Access denied','Redirected','Unconfirmed'):clr=GOLD
        dot(c,506,y+34,4,clr)
        label(c,519,y+39,svc,15,clr,True,limit=163)
        label(c,689,y+39,f'{ms} ms' if ms is not None else '—',14,INK,mono=True,limit=100)
        seen=row.get('seen')
        ts='—' if not seen else seen.strftime('%H:%M:%S' if seen.date()==d["now"].date() else '%b %d %H:%M')
        label(c,803,y+39,ts,15,INK if seen else QUIET,mono=True)
        hist=row.get('hits',[])
        for n,v in enumerate([None]*(16-len(hist))+hist):
            box(c,989+9.5*n,y+24,6,20,3,MINT if v is True else RED if v is False else '#34495C')
        if dev in UPLINK:
            label(c,1186,y+39,'Fixed',13,QUIET,False,.5)
            continue
        on=button('edit'+str(j),1160,y+13,53,41)
        box(c,1160,y+13,53,41,9,'#1A3941' if on else None,RULE)
        label(c,1186,y+39,'Edit',14,MINT if on else INK,False,.5)
    rows={k:v['row'] for k,v in results.items()}
    hint=diagnose(rows) if all(k in rows for k in UPLINK) else 'DNS lookup uses the Pi resolver. Pi-hole DNS checks FTL and queries 127.0.0.1.'
    label(c,50,639,hint,15,QUIET,limit=887)
    for x,color,t in [(54,MINT,'Passed'),(158,RED,'Failed'),(251,'#49627D','No sample')]:
        dot(c,x,665,4,color)
        label(c,x+12,670,t,14,QUIET)
    label(c,415,670,'Latest result on the right',14,QUIET)
    pages=(len(selected)+ROWS-1)//ROWS
    if pages>1:
        if d['net_page']>0:ctl('back',960,623,92,47,'Previous')
        label(c,1094,653,str(d['net_page']+1)+' / '+str(pages),14,INK,False,.5)
        if d['net_page']<pages-1:ctl('next',1136,623,96,47,'Next')

def edit_net(Gtk,parent,d,index,peer=None):
    orig=d['targets'][index] if index is not None else ('Plex','','Plex',32400)
    if peer is not None and index is None:orig=('Device '+peer,peer,'Device',0)
    form=Gtk.Dialog(title='Device details' if index is not None else 'Add device',transient_for=parent,modal=True)
    form.set_default_size(476,300)
    if index is not None:form.add_button('Remove',10)
    form.add_button('Cancel',Gtk.ResponseType.CANCEL)
    form.add_button('Save & monitor' if peer is not None else 'Save',Gtk.ResponseType.OK)
    form.set_default_response(Gtk.ResponseType.OK)
    grid=Gtk.Grid(column_spacing=16,row_spacing=12,margin=18)
    form.get_content_area().add(grid)
    name=Gtk.Entry(text=orig[0],max_length=28,hexpand=True)
    addr=Gtk.Entry(text=orig[1],max_length=15,placeholder_text='Private IPv4')
    kind=Gtk.ComboBoxText()
    for k,t in zip(KINDS,['Plex Media Server','Device · ping only','TCP · port check']):kind.append(k,t)
    kind.set_active_id(orig[2])
    port=Gtk.Entry(text=str(orig[3] or ''),max_length=5)
    for i,(title,control) in enumerate([('Name',name),('LAN IPv4',addr),('Check',kind),('Port',port)]):
        grid.attach(Gtk.Label(label=title,xalign=0),0,i,1,1)
        grid.attach(control,1,i,1,1)
    tip=Gtk.Label(xalign=0,wrap=True,max_width_chars=45)
    grid.attach(tip,0,4,2,1)
    warning=Gtk.Label(xalign=0,wrap=True,max_width_chars=45)
    grid.attach(warning,0,5,2,1)
    def changed(widget=None):
        k=kind.get_active_id()
        port.set_sensitive(k!='Device')
        if k=='Plex' and (widget or not port.get_text()):port.set_text('32400')
        if widget and name.get_text() in ('Plex','Device','Service'):
            name.set_text({'Plex':'Plex','Device':'Device','TCP':'Service'}[k])
        tip.set_text(('Confirm this IP belongs to your device. Saving enables background checks. ' if peer else '')+{'Plex':'Sends a local HTTP /identity request. No password or token.',
                      'Device':'Sends one ping. Some devices ignore ping even when online.',
                      'TCP':'Checks that your chosen port accepts a connection, not that the app works.'}[k])
    kind.connect('changed',changed)
    changed()
    form.show_all()
    addr.grab_focus()
    try:
        while True:
            reply=form.run()
            items=d['targets'][:-len(UPLINK)]
            if reply==10 and index is not None:
                confirm=Gtk.MessageDialog(transient_for=form,modal=True,message_type=Gtk.MessageType.QUESTION,
                        buttons=Gtk.ButtonsType.YES_NO,text='Remove '+orig[0]+' from monitoring?')
                ok=confirm.run()==Gtk.ResponseType.YES
                confirm.destroy()
                if not ok:continue
                del items[index]
            elif reply==Gtk.ResponseType.OK:
                try:dev=endpoint(name.get_text(),addr.get_text(),kind.get_active_id(),port.get_text())
                except ValueError as e:warning.set_text(str(e));continue
                if index is None:items.append(dev)
                else:items[index]=dev
            else:return
            try:net_change(d,items)
            except (ValueError,OSError,RecursionError) as e:warning.set_text(str(e));continue
            if index is None:d['net_page']=(len(items)-1)//ROWS
            if d['page'] in (6,7):
                d['map_pg']=max(0,(len(items)-1)//MAP_ROWS) if index is None else d.get('map_pg',0)
                d.update(page=6,map_key=dev if reply==Gtk.ResponseType.OK else None)
            return
    finally:form.destroy()


def draw_health(c,d):
    items=d.get('health',{})
    stamp=d.get('checked')
    if d.get('alert_wait') or not stamp:items={}
    note=d.get('alert_wait') or ('Last reading  '+stamp.strftime('%H:%M:%S')+'   /   Background · 30 sec' if stamp else 'Waiting for Pi readings')
    label(c,49,181,note,15,GOLD if not items else QUIET,limit=500)
    box(c,48,211,1184,388,16,PANEL,RULE)
    for x,title in [(76,'RESOURCE'),(412,'LATEST'),(637,'STATE'),(882,'WARN AT'),(1060,'CLEAR AT')]:
        label(c,x,246,title,12,QUIET,True)
    for i,k in enumerate(HEALTH_KEYS):
        y=262+110*i
        line(c,[(74,y),(1206,y)],RULE)
        r=items.get(k)
        status=health_state(r)
        color={'Normal':MINT,'Waiting':QUIET,'Warning':RED}.get(status,GOLD)
        label(c,76,y+48,k[0],20,INK,True)
        label(c,76,y+79,('SoC sensor','Linux · MemAvailable','Root filesystem  /')[i],14,QUIET)
        value=r['row'][1] if r and r['row'][2] is not None else '—'
        label(c,412,y+60,value,25,INK,True)
        dot(c,644,y+54,4,color)
        label(c,662,y+60,status,16,color,True,limit=205)
        op,clear=health_limits(i)
        label(c,882,y+60,op,17,INK,mono=True)
        label(c,1060,y+60,clear,17,INK,mono=True)
        if r and (r['stable'] is False or r['row'][2] is None):
            hint='No reading. Check the sensor or system counters.' if r['row'][2] is None else HEALTH[i][4]
            label(c,413,y+88,hint,14,GOLD,limit=770)
    label(c,50,638,'Two consecutive readings at or beyond a warning limit open an alert. One reading at the clear limit resolves it.',15,QUIET,limit=1170)
    label(c,50,669,'Memory and space show what is available, not what is used. Missing readings never clear a warning.',14,QUIET,limit=1170)

def alert_draw(c,d,button):
    active=d.get('active',[])
    demo=d.get('preview_alerts',False)
    recent=d.get('notices',[])
    t=d['now'].timestamp()
    items=example_alerts(t) if demo else (active if d.get('active_only') else recent)
    def pill(key,x,y,w,title,sel=False):
        on=button(key,x,y,w,44)
        box(c,x,y,w,44,10,'#1A4042' if sel else '#223646' if on else PANEL,MINT if sel or on else RULE)
        label(c,x+w/2,y+28,title,15,MINT if sel else INK,True,.5)
    label(c,48,146,'Alerts',36,INK,True)
    if d.get('health_view') or not demo:
        pill('health',590,114,142,'Pi health',d.get('health_view'))
    if d.get('health_view'):
        pill('live',744,114,144,'Active  ·  '+str(len(active)) if not d.get('alert_wait') else 'Active')
        pill('recent',900,114,144,'Recent')
        pill('example',1056,114,176,'Preview alerts')
        draw_health(c,d)
        return
    if demo:
        label(c,50,182,'PREVIEW   /   Simulated events only. Live checks continue.',15,GOLD,True)
    else:
        label(c,50,182,d.get('alert_wait') or 'Two failures open an alert. See Pi health for clear limits.',15,
              GOLD if d.get('alert_wait') else QUIET,limit=525)
    if not demo:
        pill('live',744,114,144,'Active  ·  '+str(len(active)) if not d.get('alert_wait') else 'Active',d.get('active_only'))
        pill('recent',900,114,144,'Recent',not d.get('active_only'))
    pill('example',1056,114,176,'Exit preview' if demo else 'Preview alerts',demo)
    box(c,48,211,1184,388,16,PANEL,RULE)
    for x,title in [(74,'TIME  /  LOCAL'),(285,'CHECK'),(574,'STATE'),(782,'RESULT'),(1048,'DURATION')]:
        label(c,x,247,title,12,QUIET,True)
    pages=max(1,(len(items)+4)//5)
    page=d['alert_page']=max(0,min(d.get('alert_page',0),pages-1))
    for i,a in enumerate(items[5*page:5*page+5]):
        y=262+66*i
        line(c,[(72,y),(1208,y)],RULE)
        label(c,74,y+39,alert_time(a),14,QUIET,mono=True)
        label(c,285,y+39,a['name'],17,INK,True,limit=264)
        col=RED if a['down'] else MINT
        dot(c,578,y+33,4,col)
        label(c,594,y+39,alert_title(a),16,col,True)
        label(c,782,y+39,a['reason'],16,INK,limit=246)
        end=t if a['down'] and not demo and d.get('active_only') else a['at']
        label(c,1048,y+39,'—' if a['down'] and end==a['at'] else elapsed(end-a['since']),15,INK,mono=True,limit=150)
    if not items:
        label(c,640,404,'Waiting for results' if d.get('alert_wait') else 'No active alerts' if d.get('active_only') else 'No confirmed alerts yet',25,INK,True,.5)
        label(c,640,442,'See Pi health and Network for individual readings.',16,QUIET,False,.5)
    label(c,49,637,'Duration starts at the second failed check. Pi warnings clear at the thresholds shown in Pi health.',15,QUIET,limit=850)
    label(c,49,669,'Recent shows the last 40 changes since monitoring started. Network → History includes earlier events.',14,QUIET,limit=865)
    if pages>1:
        if page:pill('earlierpage',933,626,109,'Previous')
        label(c,1089,654,f'{page+1} / {pages}',15,INK,False,.5)
        if page+1<pages:pill('laterpage',1136,626,96,'Next')

def alert_bar(c,d,button):
    active=d.get('active',[])
    recent=d.get('notices',[])
    on=button('alertbar',670,731,357,52)
    col=QUIET;title='Alerts';detail=d.get('alert_wait') or 'No confirmed failures'
    if active:
        col=RED
        title=str(len(active))+' active  ·  '+active[0]['name']
        detail=active[0]['reason']
    elif d.get('alert_wait'):col=GOLD
    elif any(h['row'][2] is None for h in d.get('health',{}).values()):
        col=GOLD;title='Pi health';detail='Reading unavailable'
    elif recent and not recent[0]['down']:
        col=MINT
        title=recent[0]['name']+' recovered'
        detail='Last recovery  ·  '+alert_time(recent[0])
    box(c,670,731,357,52,12,'#35202D' if active else '#203341' if on else PANEL,col if on or active else RULE)
    dot(c,691,757,4,col)
    label(c,707,753,title,15,col,True,limit=275)
    label(c,707,773,detail,13,INK,limit=275)
    icon(c,'arrow',990,747,col,16)

def draw(c,d,bg):
    s=d['s']
    c.set_line_cap(1);c.set_line_join(1)
    source(c,BASE_BG);c.paint()
    actions={}
    def button(key,x,y,w,h):
        actions[key]=(x,y,w,h)
        if d['focus']==key:box(c,x-2,y-2,w+4,h+4,11,None,MINT)
        return d['hover']==key or d['focus']==key
    def data(k,default='—'):return s.get(k) if s.get(k) is not None else default
    def unit(k,suffix):
        val=num(s.get(k))
        return '—' if val is None else f'{val:g} {suffix}'
    def service_row(i,y,full=False):
        name,u=SERVICES[i]
        st=d['services'][i]
        clr={'Running':MINT,'Stopped':GOLD,'Failed':'#FF8192'}.get(st,QUIET)
        x=76 if full else 681
        dot(c,x,y-5,4,clr)
        label(c,x+17,y,name,16 if full else 15)
        if full:label(c,571,y,u+'.service',15,QUIET,mono=True)
        label(c,1201,y,st,15,clr,align=1)
    line(c,[(0,78),(W,78)],RULE)
    icon(c,'brand',48,19,MINT,39)
    label(c,99,46,'SENTINEL',21,INK,True)
    label(c,227,46,'OS',21,MINT,True)
    tab=2 if d['page'] in (5,6,7) else d['page']
    for j,(x,t) in enumerate([(307,'Overview'),(444,'Services'),(581,'Network'),(718,'Device'),(855,'Alerts')]):
        on=button('tab'+str(j),x,15,130,48)
        if on:box(c,x,15,130,48,9,PANEL)
        if j==4 and d.get('active'):
            dot(c,x+14,39,4,RED)
            t+=' · '+str(len(d['active']))
        label(c,x+65,45,t,16,MINT if tab==j else INK if on else QUIET,True,.5)
        if tab==j:box(c,x+18,75,94,3,1.5,MINT)
    now=d['now']
    label(c,1129,45,now.strftime('%a, %b %d'),15,QUIET,False,1)
    line(c,[(1146,29),(1146,49)],RULE)
    label(c,1232,46,now.strftime('%H:%M'),19,INK,True,1)
    if d['page']==0:
        c.set_source_surface(bg,48,103);c.paint()
        if d['online']:
            status='LIVE' if not s.get('preview') else 'PREVIEW'
            clr=MINT
        else:
            status='WAITING' if d['online'] is None else 'API OFFLINE'
            clr=GOLD
        dot(c,79,141,4,clr)
        label(c,92,146,status,13,clr,True)
        label(c,74,200,data('hostname','SENTINEL'),44,INK,True,limit=515)
        label(c,76,230,data('model','Waiting for the local dashboard on port 8787'),17,'#CDDEE6',limit=450)
        icon(c,'net',76,253,MINT,18)
        label(c,104,268,d['ip'],15,INK,False,limit=210,mono=True)
        icon(c,'clock',320,253,MINT,18)
        label(c,347,268,age(s.get('uptime_s')),15,INK,False,limit=180)
        mem,cap=num(s.get('memory_used_mib')),num(s.get('memory_total_mib'))
        cards=[('cpu','Processor',d['cpu'],'%',str(data('cores'))+' logical CPUs',MINT),
               ('ram','Memory',pct(mem,cap),'%',f'{mem:.0f} of {cap:.0f} MiB' if mem is not None and cap else 'No reading',BLUE),
               ('heat','Temperature',num(s.get('temperature_c')),'°C','CPU sensor',GOLD)]
        for i,(sym,name,v,u,desc,col) in enumerate(cards):
            x=48+i*400
            box(c,x,319,384,164,16,PANEL,RULE)
            icon(c,sym,x+23,340,col,22)
            label(c,x+56,357,name,16,INK,True)
            label(c,x+23,419,'—' if v is None else (f'{v:.1f}' if i==2 else f'{v:.0f}')+(' ' if i==2 else '')+u,34,INK,True)
            label(c,x+24,455,desc,14,QUIET)
            chart(c,x+193,370,166,78,d['hist'][i],col)
        box(c,48,503,584,167,16,PANEL,RULE)
        label(c,72,539,'Root storage',17,INK,True)
        label(c,606,539,'/',16,QUIET,align=1,mono=True)
        used,total=num(s.get('root_used_gib')),num(s.get('root_total_gib'))
        percent=pct(used,total)
        label(c,72,584,'—' if percent is None else f'{percent:.1f}%',27,INK,True)
        label(c,606,584,'Unavailable' if percent is None else f'{used:g} of {total:g} GiB used',15,QUIET,align=1)
        box(c,72,602,534,9,4,'#293A4C')
        if percent:box(c,72,602,534*percent/100,9,min(4,2.67*percent),MINT)
        label(c,72,645,'Storage not reported' if percent is None else f'{total-used:.2f} GiB available',14,QUIET)
        box(c,648,503,584,167,16,PANEL,RULE)
        label(c,673,539,'Services',17,INK,True)
        on=button('more',1088,515,128,34)
        if on:box(c,1088,515,128,34,7,'#1A3740')
        label(c,1204,538,'View all  →',15,MINT,False,1)
        for n,i in enumerate([0,1,2]):
            service_row(i,575+n*34)
            if n<2:line(c,[(673,586+34*n),(1206,586+34*n)],RULE)
    elif d['page']==4:alert_draw(c,d,button)
    elif d['page']==6:lab_draw(c,d,button)
    elif d['page']==7:peers_draw(c,d,button)
    elif d['page']==5:filter_draw(c,d,button)
    elif d['page']==2:net_draw(c,d,button)
    elif d['page']==1:
        label(c,49,156,'Services',38,INK,True)
        label(c,50,193,'Local service status   /   Read-only   /   Updated about every 25 seconds',16,QUIET)
        box(c,48,232,1184,368,16,PANEL,RULE)
        for x,t in [(76,'SERVICE'),(571,'SYSTEMD UNIT'),(1129,'STATE')]:label(c,x,274,t,13,MINT,True)
        for i in range(4):
            line(c,[(75,297+74*i),(1205,297+74*i)],RULE)
            service_row(i,339+74*i,True)
        label(c,50,645,'Running means systemd reports an active unit. It does not test DNS resolution or blocking.',15,QUIET)
    else:
        label(c,49,156,'Device',38,INK,True)
        label(c,50,193,'SENTINEL Home   /   0.3.0   /   '+str(data('model','Local monitor')),16,QUIET,limit=1140)
        for i,(heading,items) in enumerate([
          ('System',[('Hostname',data('hostname')),('OS version',data('version')),('Kernel',data('kernel')),
                     ('Architecture',data('architecture')),('Uptime',age(s.get('uptime_s'))),('Load · 1 minute',data('load_1m'))]),
          ('Local access',[('LAN IPv4',d['ip']),('Dashboard','127.0.0.1:8787'),('Memory',unit('memory_total_mib','MiB')),
                         ('Processors',data('cores')),('Last check',now.strftime('%H:%M:%S')),('Return to desktop','Esc')])]):
            x=48+i*600
            box(c,x,232,584,368,16,PANEL,RULE)
            label(c,x+26,274,heading,18,MINT,True)
            for j,(k,v) in enumerate(items):
                y=295+j*49
                line(c,[(x+26,y),(x+558,y)],RULE)
                label(c,x+26,y+31,k,15,QUIET);label(c,x+558,y+31,v,15,INK,False,1,338,True)
        label(c,50,645,'Change login and privacy preferences:    sentinel-home setup',15,QUIET,mono=True)
    if d['error']:label(c,640,699,d['error'],15,GOLD,False,.5,1160)
    elif d['page']!=2 and d['online']==False:label(c,640,699,'No status data. Retrying automatically. Open Terminal and run sentinelctl status.',15,GOLD,False,.5)
    line(c,[(0,714),(W,714)],RULE)
    for key,title,x,wide,col in [('terminal','Terminal',48,182,MINT),('files','Files',248,143,BLUE),('portal','Web dashboard',409,244,'#C6AEFF'),('desktop','Desktop',1046,186,QUIET)]:
        on=button(key,x,731,wide,52)
        box(c,x,731,wide,52,12,'#203341' if on else PANEL,col if on else RULE)
        icon(c,key,x+19,745,col,24);label(c,x+56,763,title,16,INK,True)
        if key=='desktop':label(c,x+wide-17,762,'Esc' if d['page'] not in (6,7) else '↗',13,QUIET,False,1)
        else:icon(c,'arrow',x+wide-34,749,QUIET,16)
    alert_bar(c,d,button)
    return actions

def fit(width,height):
    scale=min(width/W,height/H)
    return scale,(width-scale*W)/2,(height-scale*H)/2

def hit(actions,width,height,x,y):
    scale,dx,dy=fit(width,height)
    if scale<=0:return None
    x,y=(x-dx)/scale,(y-dy)/scale
    return next((k for k,(l,t,w,h) in actions.items() if l<=x<l+w and t<=y<t+h),None)

def open_app():
    if os.geteuid()==0: raise ValueError('Do not run Home as root.')
    if not (os.getenv('WAYLAND_DISPLAY') or os.getenv('DISPLAY')):
        raise ValueError('Open Home on your Pi monitor after graphical login, not in SSH.')
    verify_gui()
    import gi
    gi.require_version("Gdk","3.0")
    from gi.repository import Gtk,Gdk,GLib,Gio
    APP.parent.mkdir(parents=True,exist_ok=True)
    lock=open(APP.parent/'sentinel-home.lock','a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: return
    d=state()
    net_init(d)
    q=queue.SimpleQueue()
    stop=threading.Event()
    bg=banner()
    window=Gtk.Window(title='SENTINEL Home')
    window.set_default_size(1024,640)
    window.set_icon_name('utilities-system-monitor')
    area=Gtk.DrawingArea()
    window.add(area)
    actions={}
    def render(widget,c):
        scale,x,y=fit(widget.get_allocated_width(),widget.get_allocated_height())
        if scale<=0:return False
        c.save();c.translate(x,y);c.scale(scale,scale)
        actions.clear();actions.update(draw(c,d,bg))
        c.restore()
        return True
    def update():
        changed=False
        while not q.empty():
            item=q.get()
            if item[0]=='peers':d.update(peers=item[1],cache_problem=item[2],cache_stamp=item[3],cache_busy=False,peer_pg=0)
            elif item[0]=='dnsresult':d.update(testing_dns=False,dns_report=item[1],dns_problem=item[2])
            elif item[0]=='reading':record(d,item[1],item[2])
            else:d['ip'],d['services']=item[1:]
            changed=True
        if sync_home(d):changed=True
        if changed:area.queue_draw()
        return True
    def activate(action):
        if not action:return
        d.update(error='',focus=None,hover=None)
        if action=='desktop':
            window.destroy()
            return
        if action in ('tab4','alertbar','live','recent','example','health'):
            d.update(page=4,health_view=action=='health',alert_page=0,active_only=action in ('live','alertbar') and bool(d['active'] or action=='live'),
                     preview_alerts=action=='example' and not d['preview_alerts'])
        elif action in ('earlierpage','laterpage'):
            d['alert_page']+=1 if action=='laterpage' else -1
        elif action in ('tab0','tab1','tab2','tab3','more'):
            d['preview_alerts']=False
            d['page']=1 if action=='more' else int(action[-1])
        elif action=='lab':d.update(page=6)
        elif action in ('map_prev','map_next'):
            d['map_pg']=max(0,d.get('map_pg',0)+(1 if action=='map_next' else -1))
            d['map_key']=None
        elif action.startswith('node:'):
            d['map_key']=next((k for k in d['targets'] if map_key(k)==action),None)
        elif action=='map_edit':
            selected=selected_lan(d)
            if d.get('map_key') in selected:edit_net(Gtk,window,d,selected.index(d['map_key']))
        elif action in ('peers','cache'):
            d.update(page=7)
            if not d.get('cache_busy'):
                d.update(cache_busy=True,cache_problem='',peers=[],cache_stamp=None,peer_pg=0)
                try:threading.Thread(target=cache_worker,args=(q,),daemon=True).start()
                except RuntimeError:d.update(cache_busy=False,cache_problem='Could not start the local read. Try again.')
        elif action in ('prev_peer','next_peer'):
            d['peer_pg']=max(0,d.get('peer_pg',0)+(1 if action=='next_peer' else -1))
        elif action.startswith('peer:'):
            addr=action[5:]
            if not d.get('cache_busy') and not d.get('net_error') and len(selected_lan(d))<MAX_HOSTS and any(t[0]==addr for t in not_saved(d)):
                edit_net(Gtk,window,d,None,addr)
        elif action=='filter':d.update(page=5)
        elif action=='tab2return':d.update(page=2)
        elif action=='dnsrun' and not d.get('testing_dns'):
            d.update(testing_dns=True,dns_report=None,dns_problem='')
            try:threading.Thread(target=filter_worker,args=(q,),daemon=True).start()
            except RuntimeError:d.update(testing_dns=False,dns_problem='Could not start a test. Try again.')
        elif action=='history':
            dialog=Gtk.Dialog(title='Monitoring history',transient_for=window,modal=True)
            dialog.add_button('Close',Gtk.ResponseType.CLOSE)
            dialog.set_default_size(760,370)
            view=Gtk.TextView(editable=False,cursor_visible=False,wrap_mode=Gtk.WrapMode.WORD_CHAR)
            view.set_margin_start(14);view.set_margin_end(14);view.set_margin_top(12)
            try:view.get_buffer().set_text(history())
            except (ValueError,OSError):view.get_buffer().set_text('Could not read the local event log.')
            sc=Gtk.ScrolledWindow();sc.add(view)
            dialog.get_content_area().pack_start(sc,True,True,0)
            dialog.show_all();dialog.run();dialog.destroy()
        elif action=='poll':
            try:
                (runtime()/'request').touch(mode=0o600,exist_ok=True)
                d['net_start']=time.monotonic()
                d['error']='Check requested. Waiting for the background service.'
            except (ValueError,OSError) as e:d['error']=str(e)
        elif action in ('add','first') or action.startswith('edit'):
            idx=int(action[4:]) if action.startswith('edit') else None
            if (idx is None and len(d['targets'])<MAX_HOSTS+len(UPLINK)) or (idx is not None and 0<=idx<len(d['targets'])-len(UPLINK)):
                edit_net(Gtk,window,d,idx)
        elif action in ('back','next'):
            d['net_page']=max(0,min((len(d['targets'])-1)//ROWS,d['net_page']+(1 if action=='next' else -1)))
        elif action in ('terminal','files','portal'):
            try:
                if action=='terminal':sp.Popen(['/usr/bin/lxterminal'],cwd=HOME)
                elif action=='files':
                    if not Gio.AppInfo.launch_default_for_uri(HOME.as_uri(),None):
                        raise ValueError('Select a default file manager first.')
                else:
                    if d['online'] is False:raise ValueError('Dashboard offline: check sentinelctl status.')
                    if not Gio.AppInfo.launch_default_for_uri(BASE,None):raise ValueError('Select a default browser first.')
                window.unfullscreen()
                window.iconify()
            except (OSError,GLib.Error,ValueError) as e:d['error']=str(e)
        area.queue_draw()
    def point(widget,event):
        return hit(actions,widget.get_allocated_width(),widget.get_allocated_height(),event.x,event.y)
    def motion(widget,event):
        key=point(widget,event)
        if key!=d['hover']:
            d['hover']=key
            win=widget.get_window()
            if win:win.set_cursor(Gdk.Cursor.new_from_name(win.get_display(),'pointer') if key else None)
            widget.queue_draw()
    def click(widget,event):
        if event.button==1 and event.type==Gdk.EventType.BUTTON_PRESS:activate(point(widget,event))
    def keys(widget,event):
        k=Gdk.keyval_name(event.keyval)
        if k=='Escape' and d['page'] in (6,7):
            d.update(page=6 if d['page']==7 else 2,focus=None,hover=None);area.queue_draw()
        elif k=='Escape':window.destroy()
        elif k in ('Tab','ISO_Left_Tab') and actions:
            order=list(actions);index=order.index(d['focus']) if d['focus'] in order else None
            back=k=='ISO_Left_Tab' or event.state&Gdk.ModifierType.SHIFT_MASK
            d['focus']=order[((index if index is not None else (0 if back else -1))+(-1 if back else 1))%len(order)]
            area.queue_draw()
        elif k in ('Return','space','KP_Enter'):activate(d['focus'])
        elif k=='F11':
            if window.get_window().get_state()&Gdk.WindowState.FULLSCREEN:window.unfullscreen()
            else:window.fullscreen()
        else:return False
        return True
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK|Gdk.EventMask.POINTER_MOTION_MASK)
    area.connect('draw',render);area.connect('button-press-event',click)
    area.connect('motion-notify-event',motion)
    window.connect('key-press-event',keys)
    window.connect('destroy',lambda *args:Gtk.main_quit())
    window.fullscreen();window.show_all()
    threading.Thread(target=worker,args=(q,stop),daemon=True).start()
    GLib.timeout_add(500,update)
    try:Gtk.main()
    finally:stop.set();lock.close()

def welcome(previous):
    import gi
    gi.require_version('Gtk','3.0')
    from gi.repository import Gtk
    dlg=Gtk.Dialog(title='SENTINEL OS   /   Start here',modal=True)
    dlg.set_default_size(570,396)
    dlg.add_button('Later',Gtk.ResponseType.CANCEL)
    dlg.add_button('Save and open Home',Gtk.ResponseType.OK)
    col=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=13,margin=24)
    dlg.get_content_area().add(col)
    def note(t):
        lab=Gtk.Label(xalign=0,wrap=True,max_width_chars=63,selectable=False)
        lab.set_markup(t); col.pack_start(lab,False,False,0)
    note('<span size="xx-large"><b>Welcome to SENTINEL</b></span>')
    import html
    note('Signed in as <b>'+html.escape(HOME.name)+'</b> on <b>'+html.escape(socket.gethostname())+'</b>.')
    note('Your Pi uses its own network settings. Use the desktop network menu for Wi-Fi or Ethernet. Change your hostname in raspi-config if needed.')
    note('<b>Choose what runs after sign-in</b>')
    fields={}
    for key,text in [('fullscreen','Open Home full-screen after login'),
                     ('external','Test Internet and DNS every 30 seconds'),
                     ('pihole','Test my locally installed Pi-hole every 30 seconds')]:
        t=Gtk.CheckButton(label=text)
        t.set_active(previous.get(key,key=='fullscreen'))
        fields[key]=t
        col.pack_start(t,False,False,0)
    note('Internet checks connect to 1.1.1.1:443 and resolve example.com. The optional Pi-hole check queries example.com through local FTL. Queries can reach upstream resolvers. Both checks are off by default.')
    note('Health, saved checks and recent history stay on this card. Add devices in Network. Run <b>sentinel-home setup</b> to change these choices.')
    dlg.show_all()
    try:
        if dlg.run()!=Gtk.ResponseType.OK:return None
        return dict(version=1,**{k:v.get_active() for k,v in fields.items()})
    finally:dlg.destroy()

def first_login(op):
    import pwd
    uid=os.getuid()
    if uid<1000 or uid>=65534 or pwd.getpwuid(uid).pw_name in ('rpi-first-boot-wizard','piwiz','lightdm'):
        if op=='session':return
        raise ValueError('Complete Raspberry Pi setup first, then sign in as your desktop user.')
    if not (os.getenv('WAYLAND_DISPLAY') or os.getenv('DISPLAY')):
        raise ValueError('Use a terminal on the Pi desktop.')
    os.umask(0o077)
    cfg=choices()
    if op=='setup' or not cfg:
        verify_gui()
        saved=welcome(cfg)
        if not saved:return
        atomic(PREF,(json.dumps(saved)+'\n').encode())
        cfg=saved
        manager('restart',UNIT_NAME)
    else:manager('start',UNIT_NAME)
    if op!='session' or cfg['fullscreen']:open_app()

def main():
    op=sys.argv[1:] or ['open']
    if op in (['setup'],['session'],['open']):first_login(op[0]);return
    if op==['network']:report()
    elif op in (['plex'],['add'],['remove']):network_cli(op)
    elif op==['map']:map_cli()
    elif op==['dns']:dns_cli()
    elif op==['health']:
        snap=snapshot()
        if not snap or 'health' not in snap:raise ValueError('No recent Pi health results. Check the monitor service.')
        health_report(health_dict(snap))
    elif op==['alerts']:show_alerts()
    elif op==['watch']:watch_loop()
    elif op==['history']:print(history())
    elif op==['status']:report()
    else:raise ValueError('Usage: sentinel-home open|setup|map|dns|network|status|alerts|health|history|add|plex|remove')
if __name__=='__main__':
    try:main()
    except (ValueError,ImportError,OSError,sp.CalledProcessError,sp.TimeoutExpired,EOFError,RecursionError) as e:sys.exit('SENTINEL: '+str(e))
