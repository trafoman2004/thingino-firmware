"""Run the shipped ELF files with release libraries and synthetic ioctls."""
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

base, ram, mock = [Path(item).resolve() for item in sys.argv[1:]]
qemu = shutil.which('qemu-mipsel')
assert qemu
context = tempfile.TemporaryDirectory()
here = Path(context.name)
os.chdir(here)
root = here / 'root'
private = root / 'run/mc510-ptz'
private.mkdir(parents=True)
(root / 'dev').mkdir()
(root / 'dev/motor').touch()
(root / 'etc').mkdir()
(root / 'usr').symlink_to(base/'usr')
(root / 'bin').symlink_to('usr/bin')
(root / 'lib').symlink_to('usr/lib')
config = json.loads((base/'etc/thingino.json').read_text())
assert config['motors']['steps_tilt'] == 2730
config['motors']['steps_tilt'] = 4200
(root/'etc/thingino.json').write_text(json.dumps(config))
(root/'etc/prudynt.json').write_text('{"rtsp":{"username":"test","password":"local-only"}}')
shutil.copy(base/'etc/onvif.json',private/'onvif.json')
fragment = (ram/'ptz.json').read_text().replace('/run/mc510-ptz/', str(here)+'/')
Path('ptz.json').write_text(fragment)
sp.run([qemu,'-L',base,base/'bin/jct.real',private/'onvif.json','import','ptz.json'],check=True)
shutil.copy(ram/'ptz.sh','convert.sh')
for name,cmd in {
    'motors': f'cd "{here}"\nexec "{qemu}" -L root -E LD_PRELOAD="{mock}" "{ram}/motors"',
    'ptz.sh': f'export PATH="{here}:$PATH"\nexec "{qemu}" -L "{base}" "{base}/bin/busybox" sh "{here}/convert.sh"',
    'awk': f'exec "{qemu}" -L "{base}" "{base}/bin/busybox" awk'
}.items():
    Path(name).write_text('#!/bin/sh\n'+cmd+' "$@"\n')
    Path(name).chmod(0o700)
for file in ram.glob('*.sh'):
    sp.run([qemu,'-L',base,base/'bin/busybox','sh','-n',file],check=True)
def b64(x):
    return base64.b64encode(x).decode()
def soap(name, body='', ok=True):
    t=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    n=os.urandom(12)
    pwd=b64(hashlib.sha1(n+t.encode()+b'local-only').digest())
    xml=f'''<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd" xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd" xmlns:t="http://www.onvif.org/ver20/ptz/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema">
<s:Header><wsse:Security><wsse:UsernameToken><wsse:Username>test</wsse:Username><wsse:Password>{pwd}</wsse:Password><wsse:Nonce>{b64(n)}</wsse:Nonce><wsu:Created>{t}</wsu:Created></wsse:UsernameToken></wsse:Security></s:Header>
<s:Body><t:{name}><t:ProfileToken>Profile_0</t:ProfileToken>{body}</t:{name}></s:Body></s:Envelope>'''
    env={**os.environ,'CONTENT_LENGTH':str(len(xml)),'REQUEST_METHOD':'POST','REMOTE_ADDR':'127.0.0.1','REQUEST_URI':'/onvif/ptz_service','SERVER_PORT':'80','CONTENT_TYPE':'application/soap+xml'}
    p=sp.run([qemu,'-L',root,ram/'onvif.cgi','ptz_service'],cwd=base/'var/www/onvif',
             env=env,input=xml,text=True,capture_output=True,timeout=4)
    expected=name+'Response' if ok else 'Fault'
    assert expected in p.stdout, (p.returncode,p.stdout,p.stderr[-500:],events())
    return p.stdout

def vector(x,y,limit='',ok=True):
    timeout=f'<t:Timeout>{limit}</t:Timeout>' if limit else ''
    soap('ContinuousMove',f'<t:Velocity><tt:PanTilt x="{x}" y="{y}"/></t:Velocity>'+timeout,ok)

def start():
    return sp.Popen([qemu,'-L',root,'-E',f'LD_PRELOAD={mock}',ram/'motors-daemon','-p'],
                    stderr=log)
def cli(*args,stamp=None):
    env=os.environ.copy()
    if stamp is not None:
        env['PTZ_CREATED']=str(stamp)
    return sp.run(['./motors',*args],env=env,text=True,capture_output=True,timeout=2)
def records():
    return Path('events').read_text().splitlines()
def events():
    return [s.split(' ',1)[1] for s in records() if s[:1].isdigit()]
def ready():
    for _ in range(60):
        if cli('-i').returncode == 0:
            return
        time.sleep(.02)
    raise RuntimeError(records())

log=open('events','w')
Path('bad-limit').touch()
assert start().wait(timeout=3) != 0
Path('bad-limit').unlink()
print('PASS reject incompatible 7850/2730 status')
daemon=start()
try:
    ready()
    status=json.loads(cli('-i').stdout)
    assert (status['xmax'],status['ymax'],status['invert'])==('7850','4200','2'), status
    assert cli('-p').stdout.strip()=='3925,2100'
    assert 'IDLE' in soap('GetStatus')
    vector(.01,0)
    assert events()==['SPEED 50 50','MOVE 96 0'],records()
    vector(.01,0)
    assert len(events())==2
    vector(0,1)
    assert events()[-3:]==['STOP','SPEED 50 1000','MOVE 0 -2000']
    vector(.4,-.8)
    assert events()[-3:]==['STOP','SPEED 400 800','MOVE 800 1600']
    vector(0,0)
    assert events()[-1]=='STOP'
    count=len(events())
    soap('Stop')
    vector('NaN',0,ok=False)
    vector('0.1junk',0,ok=False)
    vector('1.01',0,ok=False)
    vector(.1,0,'PT0S',ok=False)
    soap('RelativeMove',ok=False)
    assert len(events())==count
    print('PASS signed X, Y, diagonal, min/max, Y mirror, keepalive, zero, idle Stop, invalid input')
    for speed in (0.1,0.4,0.8):
        soap('AbsoluteMove','<t:Position><tt:PanTilt x="-0.66675" y="0"/></t:Position>'
             f'<t:Speed><tt:PanTilt x="{speed}" y="{speed}"/></t:Speed>')
    assert events()[count:]==['SPEED 100 100','MOVE -2608 0'],records()
    old=time.monotonic_ns()//1000
    soap('Stop')
    assert cli('-d','v','-x','500','-y','0',stamp=old).returncode==2
    time.sleep(5.1)
    assert events()[count:]==['SPEED 100 100','MOVE -2608 0','STOP'],records()
    print('PASS three AbsoluteMove commands to X=1308 at 100/400/800, single MOVE, Stop, stale request, 5.1 s quiet')
    for duration,expected in [('PT0.25S',.25),('PT00H00M05S',.75),('',.75)]:
        start_time=time.monotonic()
        vector(-.1,0,duration)
        time.sleep(expected+.1)
        assert events()[-3:]==['SPEED 100 50','MOVE -192 0','STOP'],records()
        elapsed=float(records()[-1].split()[0])-start_time
        assert expected-.04 < elapsed < expected+.12, elapsed
        print(f'PASS timeout {duration or "default"} observed {elapsed:.3f} s from CGI launch')
    Path('bad-speed').touch()
    vector(.5,.6,ok=False)
    assert events()[-1]=='SPEED 500 600'
    Path('bad-speed').unlink()
    vector(.1,0)
    Path('bad-stop').touch()
    soap('Stop',ok=False)
    Path('bad-stop').unlink()
    time.sleep(.06)
    vector(.2,.2,ok=False)
    assert cli('-b').stdout.strip()=='0'
    print('PASS speed/stop IOCTL faults propagate as SOAP faults; disarmed after failed Stop')
finally:
    daemon.terminate()
    daemon.wait(timeout=3)
    print('Simulated IOCTL trace (monotonic s)')
    print('\n'.join(records()[:50]))
    log.close()
