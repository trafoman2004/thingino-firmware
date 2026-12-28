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

bins, base, res, profile, presets = [Path(a).resolve() for a in sys.argv[1:]]
mock=bins/'mock.so'
qemu=shutil.which('qemu-mipsel')
tmp=tempfile.TemporaryDirectory()
here=Path(tmp.name)
os.chdir(here)
root=here/'root'
(root/'etc').mkdir(parents=True)
(root/'lib').symlink_to(base/'lib')
(root/'bin').mkdir()
(root/'bin/motors').symlink_to(bins/'motors')
(root/'etc/raptor.conf').touch()
shutil.copy(profile,root/'etc/thingino.json')
# Replace only the absolute executable paths for host-side system() under QEMU.
template = base/'etc/onvif.json' if res == base/'var/www/onvif' else res/'onvif.json'
config=template.read_text().replace('/bin/motors',str(here/'motors')).replace('/sbin/ptz_presets',str(here/'ptz_presets'))
(root/'etc/onvif.json').write_text(config)
os.environ['MOTORS_SOCK']=str(here/'sock')
os.environ['PATH']=str(here)+':'+os.environ['PATH']
shutil.copy(presets,'ptz_presets')
Path('ptz_presets').chmod(0o700)
Path('raptorctl').write_text('#!/bin/sh\ncase "$4" in username) echo test;; password) echo local-only;; esac\n')
Path('raptorctl').chmod(0o700)
Path('motors').write_text(f'#!/bin/sh\nexec "{qemu}" -L "{base}" "{bins}/motors" "$@"\n')
Path('motors').chmod(0o700)
def events():
    return [s.split(' ',1)[1] for s in Path('events').read_text().splitlines() if s[:1].isdigit()]
def b64(x):
    return base64.b64encode(x).decode()
def soap(name, body='', ok=True, wrong=False):
    t=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    n=os.urandom(12)
    pwd=b64(hashlib.sha1(n+t.encode()+(b'invalid' if wrong else b'local-only')).digest())
    xml=f'''<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd" xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd" xmlns:t="http://www.onvif.org/ver20/ptz/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema">
<s:Header><wsse:Security><wsse:UsernameToken><wsse:Username>test</wsse:Username><wsse:Password>{pwd}</wsse:Password><wsse:Nonce>{b64(n)}</wsse:Nonce><wsu:Created>{t}</wsu:Created></wsse:UsernameToken></wsse:Security></s:Header>
<s:Body><t:{name}><t:ProfileToken>Profile_0</t:ProfileToken>{body}</t:{name}></s:Body></s:Envelope>'''
    env={**os.environ,'CONTENT_LENGTH':str(len(xml)),'REQUEST_METHOD':'POST','REMOTE_ADDR':'127.0.0.1','REQUEST_URI':'/onvif/ptz_service','SERVER_PORT':'80','CONTENT_TYPE':'application/soap+xml'}
    p=sp.run([qemu,'-L',root,bins/'onvif.cgi','ptz_service'],cwd=res,
             env=env,input=xml,text=True,capture_output=True,timeout=4)
    expected='401' if wrong else name+'Response' if ok else 'Fault'
    assert expected in p.stdout, (p.returncode,p.stdout,p.stderr[-500:],events())
    print('PASS',name,expected,flush=True)
    return p.stdout

def vector(x,y,limit='',ok=True):
    timeout=f'<t:Timeout>{limit}</t:Timeout>' if limit else ''
    soap('ContinuousMove',f'<t:Velocity><tt:PanTilt x="{x}" y="{y}"/></t:Velocity>'+timeout,ok)


log=open('events','w')
daemon=sp.Popen([qemu,'-L',base,'-E','LD_PRELOAD='+str(mock),bins/'motors-daemon','-D','-c',root/'etc/thingino.json','-P','pid'],stderr=log)
try:
    for _ in range(150):
        if Path('sock').exists():break
        time.sleep(.02)
    assert Path('sock').exists(),Path('events').read_text()
    soap('GetStatus',wrong=True)
    assert 'IDLE' in soap('GetStatus')
    soap('GetNodes')
    soap('GetConfigurationOptions','<t:ConfigurationToken>PTZConfig_0</t:ConfigurationToken>')
    vector(.4,-.8,'PT0.75S')
    assert events()[-2:]==['SPEED 400 800','MOVE 800 -1600'],events()
    vector(.4,-.8,'PT0.75S')
    assert len(events())==4,events()
    vector(0,0)
    assert events()[-1]=='STOP'
    vector('NaN',0,ok=False)
    vector('1.1',0,ok=False)
    vector(.1,0,'PT0S',ok=False)
    count=len(events())
    for speed in (0.1,0.4,0.8):
        soap('AbsoluteMove','<t:Position><tt:PanTilt x="-0.66675" y="0.056190476"/></t:Position>'
             f'<t:Speed><tt:PanTilt x="{speed}" y="{speed}"/></t:Speed>')
    soap('Stop')
    time.sleep(5.1)
    assert events()[count:]==['SPEED 100 100','MOVE -2608 0','STOP'],events()
    print('PASS absolute 100/400/800, one MOVE, quiet for 5.1 s')
    soap('RelativeMove','<t:Translation><tt:PanTilt x="0.1" y="0"/></t:Translation>')
    soap('Stop')
    soap('SetHomePosition')
    soap('GotoHomePosition')
    soap('GetPresets')
    soap('SetPreset','<t:PresetName>Door</t:PresetName>')
    token='<t:PresetToken>PresetToken_1</t:PresetToken>'
    soap('GotoPreset',token)
    soap('RemovePreset',token)
    vector(.1,0,'PT0.25S')
    time.sleep(.35)
    assert events()[-1]=='STOP'
    Path('bad-speed').touch()
    vector(.2,0,ok=False)
finally:
    daemon.terminate()
    daemon.wait(timeout=4)
    log.close()
