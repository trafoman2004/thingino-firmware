"""Real daemon, simulated TMI8152. Pass binary directory, profile JSON and optional QEMU sysroot."""
import json, os, shutil, socket, subprocess as sp, sys, tempfile, time
from pathlib import Path

bins, profile, *roots = [Path(a).resolve() for a in sys.argv[1:]]
qemu = ['qemu-mipsel','-L',str(roots[0])] if roots else []
work = tempfile.TemporaryDirectory()
os.chdir(work.name)
os.environ['MOTORS_SOCK'] = str(Path('sock').resolve())
shutil.copy(profile,'config')
log = open('events','w')
def start():
    env = os.environ.copy()
    cmd = [*qemu]
    mock = str(bins/'mock.so')
    if qemu:
        cmd += ['-E','LD_PRELOAD='+mock]
    else:
        env['LD_PRELOAD'] = mock
    return sp.Popen([*cmd,bins/'motors-daemon','-D','-P','pid','-c','config'],env=env,stderr=log)

def connect():
    s=socket.socket(socket.AF_UNIX)
    s.settimeout(2)
    s.connect('sock')
    return s

def request(cmd,ok=True,**args):
    with connect() as s:
        s.sendall((json.dumps(dict(cmd=cmd,**args))+'\n').encode())
        result=json.loads(s.makefile().readline())
        assert (result['status']=='ok')==ok,(args,result)
        return result

def cli(*args):
    return sp.check_output([*qemu,bins/'motors',*args],text=True,timeout=3).strip()

def events(prefix):
    return [line.split(' ',1)[1] for line in Path('events').read_text().splitlines() if ' '+prefix in line]

def now():
    return time.monotonic_ns()//1000

def passed(name):
    print('PASS',name,flush=True)

def vector(x,y,**kw):
    request('continuous',x=x,y=y,created_us=kw.pop('created_us',now()),**kw)

def ready():
    for i in range(200):
        if Path('sock').exists(): return
        time.sleep(.02)
    raise AssertionError(Path('events').read_text())

Path('bad-limit').touch()
assert start().wait(timeout=3)!=0
Path('bad-limit').unlink()
passed('reject TILT 2730')
daemon=start()
try:
    ready()
    assert start().wait(timeout=3)!=0
    assert len(events('RESET'))==len(events('HOMING 430'))==1
    assert cli('position')=='3925,2218'
    passed('ABI 28, one daemon, one RESET at 430, CLI position')
    for speed in [10,50,100,200,400,600,800,1000]:
        for sign in [-1,1]:
            for axis in [0,1]:
                v=[0,0]
                v[axis]=sign*speed/1000
                vector(*v)
                assert int(events('SPEED')[-1].split()[axis+1])==max(speed,50)
                delta=list(map(int,events('MOVE')[-1].split()[1:]))
                assert sign*delta[axis]>0 and delta[1-axis]==0
        passed('PAN/TILT +/- '+str(speed/1000))
    vector(.4,-.8)
    assert events('SPEED')[-1]=='SPEED 400 800'
    n=len(events('MOVE'))
    vector(.4,-.8)
    assert len(events('MOVE'))==n
    vector(-.4,.8)
    assert events('MOVE')[-1]=='MOVE -800 1600'
    passed('diagonal, renewal, reversal without neutral')
    request('goto',x=1308)
    time.sleep(.81)
    st=request('status')
    assert st['busy'] and not st['tilt_moving'] and not st['continuous']
    passed('diagonal to PAN only, absolute survives 750 ms')
    request('stop')
    n=len(events('STOP'))
    request('stop')
    assert len(events('STOP'))==n and not request('status')['busy']
    passed('Stop confirmed and idle Stop suppressed')
    time.sleep(.65)
    vector(.2,0,created_us=now()-610000,ok=False)
    vector(.2,0,created_us=now()+100000,ok=False)
    stamp=now()
    request('stop')
    vector(.2,0,created_us=stamp,ok=False)
    for reason in ('barrier','future','too_old'):
        assert 'reason='+reason in Path('events').read_text()
        passed(reason)
    time.sleep(.5)
    t=now()
    vector(.2,0,created_us=t-450000)
    assert request('status')['busy']
    while len(events('STOP'))==n and now()-t<600000: time.sleep(.01)
    elapsed=now()-t
    assert 270000<=elapsed<=450000 and not request('status')['busy'],elapsed
    passed('450 ms accepted, watchdog after %d us'%elapsed)
    n=len(events('MOVE'))
    request('goto',x=3930,y=2217)
    assert len(events('MOVE'))==n
    request('goto',x=0,ok=False)
    for speed in (100,400,800): request('goto',x=1308,y=2218,speed=speed)
    assert events('MOVE')[n:]==['MOVE -2608 0']
    request('stop')
    for i in range(51):
        time.sleep(.1)
        assert not request('status')['busy'] and len(events('MOVE'))==n+1
    passed('16 steps, edge, repeated absolute 100/400/800, no replay 5.1s')
    request('move',x=160,y=-320)
    assert events('MOVE')[-1]=='MOVE 160 -320'
    Path('phase').touch()
    request('stop')
    Path('phase').unlink()
    assert cli('position')=='3941,2186'
    cli('home')
    assert events('MOVE')[-1]=='MOVE -16 32' and len(events('RESET'))==1
    vector(.1,0)
    assert events('MOVE')[-1]=='MOVE 192 0'
    vector(0,0)
    assert not request('status')['busy']
    passed('relative, position after Stop, Home, manual takeover, zero')
    cli('preset','save','2','Door','2200','1600')
    cli('preset','order','2,0')
    cli('preset','goto','2')
    cli('stop')
    cli('home')
    assert events('MOVE')[-1]=='MOVE -16 32'
    cli('stop')
    cli('preset','delete','2')
    passed('preset CRUD, interrupt, Home by id after reorder')
    with connect() as s: s.sendall(b'{"cmd":"watch"}\n')
    time.sleep(.05)
    assert cli('position')=='3941,2186'
    passed('disconnected watcher')
    def rss():
        return int(Path('/proc/%d/status'%daemon.pid).read_text().split('VmRSS:')[1].split()[0])
    before=rss()
    for i in range(5000): request('status')
    growth=rss()-before
    assert growth<2048,growth
    passed('5000 queries, RSS delta %d KiB'%growth)
    request('goto',x=1308,y=2218,speed=50)
    t=time.monotonic()
    while request('status')['busy'] and time.monotonic()-t<13:
        time.sleep(.05)
    assert 11.85 < time.monotonic()-t < 12.35 and not request('status')['busy']
    passed('absolute watchdog 12s')
    before=rss()
    t=time.monotonic()
    while time.monotonic()-t < 60:
        vector(.2,-.4)
        assert request('status')['busy']
        time.sleep(.25)
    request('stop')
    growth=rss()-before
    assert growth < 2048,growth
    passed('60s at 250 ms, RSS delta %d KiB'%growth)
    Path('bad-speed').touch()
    vector(.1,0,ok=False)
    Path('bad-speed').unlink()
    vector(.1,0)
    Path('stuck').touch()
    request('stop',ok=False)
    Path('stuck').unlink()
    time.sleep(.16)
    assert events('STOP')[-1]=='STOP'
    vector(.2,0,ok=False)
    passed('SPEED_AXIS failure, unconfirmed STOP disarms')
    daemon.terminate()
    daemon.wait(timeout=3)
    daemon=start()
    ready()
    vector(.1,.2)
    n=len(events('STOP'))
    Path('bad-status').touch()
    request('status',ok=False)
    time.sleep(.13)
    assert len(events('STOP'))==n+1
    Path('bad-status').unlink()
    request('stop')
    passed('restart and GET_STATUS failure')
    daemon.terminate()
    daemon.wait(timeout=3)
    daemon=start()
    ready()
    cli('preset','save','0','Home','4085','2186')
    n=len(events('RESET'))
    daemon.terminate()
    daemon.wait(timeout=3)
    daemon=start()
    ready()
    assert len(events('RESET'))==n+1 and events('MOVE')[-1]=='MOVE 160 -32'
    assert request('status')['busy']
    passed('saved Home after restart, one RESET and one goto')
    n=len(events('STOP'))
    Path('bad-stop').touch()
    request('stop',ok=False)
    Path('bad-stop').unlink()
    time.sleep(.20)
    assert len(events('STOP'))==n+2
    vector(.2,0,ok=False)
    passed('STOP EIO propagated, retry and disarm')
except BaseException:
    print(Path('events').read_text()[-1200:],file=sys.stderr)
    raise
finally:
    daemon.terminate()
    daemon.wait(timeout=3)
    log.close()
