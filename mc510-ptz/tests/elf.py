"""Check the interpreter, ABI, dynamic closure and strong imports against SquashFS."""
import hashlib
import re
import subprocess as sp
import sys
from pathlib import Path

root, ram = map(Path, sys.argv[1:3])

def inspect(file, *args):
    return sp.check_output(['readelf','-W',*args,file], text=True)

def needed(file):
    return set(re.findall(r'NEEDED.*?\[(.*?)\]',inspect(file,'-d')))

def symbols(file, imported):
    names=set()
    for line in inspect(file,'--dyn-syms').splitlines():
        cols=line.split()
        if len(cols)<8 or not cols[0].endswith(':') or not cols[0][:-1].isdigit():
            continue
        if imported:
            if cols[6]!='UND' or cols[4]=='WEAK':
                continue
        elif cols[6]=='UND' or cols[4]=='LOCAL':
            continue
        names.add(cols[7])
    return names

def abi(file):
    data=inspect(file,'-h','-A','-l')
    for check in ['ELF32','little endian','MIPS R3000','o32, mips32r2',
                  'Hard float (double precision)','/lib/ld-uClibc.so.0','DYN (']:
        assert check in data, (file,check)
    return [l.strip() for l in data.splitlines() if any(
        k in l for k in ['Class:', 'Data:', 'Machine:', 'Flags:', 'ABI Version:',
                         'FP ABI:', 'ISA:', 'GPR size:', 'CPR1 size:', 'program interpreter:'])]

paths = ('usr/bin/motors', 'usr/bin/motors-daemon', 'var/www/onvif/onvif.cgi')
if sys.argv[3:] == ['--daemon']:
    paths = ('usr/bin/motors-daemon',)
for path in paths:
    original=root/path
    new=ram/original.name
    print(new.name,hashlib.sha256(new.read_bytes()).hexdigest(),new.stat().st_size,'bytes')
    assert abi(new)==abi(original), (abi(new),abi(original))
    assert needed(new)==needed(original), (needed(new),needed(original))
    assert not re.search('RPATH|RUNPATH|TEXTREL', inspect(new,'-d'))
    print('\n'.join(abi(new)))
    print('NEEDED', *sorted(needed(new)))
    files={new.resolve(), (root/'lib/ld-uClibc.so.0').resolve(strict=True)}
    while True:
        more={(root/'lib'/lib).resolve(strict=True) for f in files for lib in needed(f)}
        if more <= files:
            break
        files |= more
    assert all(f.is_relative_to(root.resolve()) for f in files if f != new.resolve())
    resolved=set.union(*(symbols(f,False) for f in files))
    missing=set.union(*(symbols(f,True) for f in files))-resolved
    assert not missing, missing
    print('All strong dynamic imports resolved. Closure:',*[f.name for f in sorted(files)])
    if new.name.startswith('motors'):
        assert not re.search(b'WebSocket|MOTORS_WS|motor_ws_|/sys/module|/dev/md',new.read_bytes())
        print('Private IPC only; no WebSocket frontend or kernel parameter writes')
