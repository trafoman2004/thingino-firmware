"""Inspect the assembled NOR image, independent of Buildroot's size checks."""
from pathlib import Path
import json, re, sys, zlib

out, root, full = map(Path,sys.argv[1:])
image = full.read_bytes()
assert len(image) == 8388608
config = (out/'.config').read_text()
for feature in ('THINGINO_MOTORS_MC510','THINGINO_MOTORS_BACKEND_VENDOR','THINGINO_ONVIF',
                'SPI_TMI8152','WIFI_WQ9001','THINGINO_STREAMER_RAPTOR','THINGINO_RAPTOR_WEBRTC',
                'THINGINO_RAPTOR_RIC','THINGINO_RAPTOR_RSD','THINGINO_RAPTOR_RMR','THINGINO_RAPTOR_RMD'):
    assert 'BR2_PACKAGE_'+feature+'=y' in config, feature
assert 'BR2_PACKAGE_THINGINO_MOTORS_WS=y' not in config
assert re.findall(r'BR2_PACKAGE_THINGINO_MOTORS_BACKEND_(\w+)=y',config)==['VENDOR']
uboot = (out/'build/uboot-2026.10/.config').read_text()
for key, val in [('ENV_SIZE',32768),('ENV_OFFSET',327680),('ENV_SECT_SIZE',65536)]:
    assert int(re.search(r'^CONFIG_'+key+'=(.*)$',uboot,re.M)[1],0)==val
assert (root/'etc/fw_env.config').read_text().split()==['/dev/mtd1','0x0','0x8000','0x10000']
env=image[327680:360448]
assert zlib.crc32(env[4:])==int.from_bytes(env[:4],'little')
assert image[360448:458752]==b'\xff'*98304
layout=re.search(rb'320k\(boot\),64k\(env\),64k\(backup\),1600k\(kernel\),(\d+)k\(rootfs\),(\d+)k\(data\),8192k@0\(all\)',env)
assert layout
squash,data=[int(v)*1024 for v in layout.groups()]
assert squash+data==6291456 and data>=5*32768
name=re.search(r'BR2_TARGET_UBOOT_FORMAT_CUSTOM_NAME="([^"]+)"',config)[1]
for file,offset,space in [(name,0,327680),('u-boot-env.bin',327680,32768),
                          ('uImage',458752,1638400),('rootfs.squashfs',2097152,squash),
                          ('data.jffs2',2097152+squash,data)]:
    content=(out/'images'/file).read_bytes()
    assert 0<len(content)<=space and image[offset:offset+len(content)]==content,file
    print(file,'bytes',len(content),'partition',space,'padding',space-len(content))
assert image[2097152:2097156]==b'hsqs'
assert image[458752:458756]==bytes.fromhex('27051956')
assert len(list((root/'etc/init.d').glob('S*motor*')))==1
for name in ('motors','motors-daemon','onvif.cgi'):
    assert len([p for p in root.rglob(name) if p.is_file() and not p.is_symlink()])==1,name
assert not list(root.rglob('ptzctl')) and not (root/'etc/mc510-ptz').exists()
cfg=json.loads((root/'etc/thingino.json').read_text())
m=cfg['motors']
assert (m['driver'],m['steps_pan'],m['steps_tilt'],m['speed_pan'],m['speed_tilt'])==('vendor',7850,4200,1000,1000)
assert not m['invert_x'] and not m['invert_y'] and m['gpio_power']==38 and cfg['gpio']['ircut']==999
assert any((p['id'],p['x'],p['y'])==(0,3925,2218) for p in m['presets'])
ptz=json.loads((root/'etc/onvif.json').read_text())['ptz']
for axis in ('x','y','both'):
    assert ptz['move_'+axis+'_speed'].endswith('--lease 750')
assert ptz['set_home_position']=='/bin/motors preset save 0 Home'
release=next((out/'build').glob('linux-*/include/config/kernel.release')).read_text().strip()
assert release.startswith('3.10.14')
for name in ('motor','tmi8152_spi_dev'):
    module,=root.rglob(name+'.ko')
    assert b'vermagic='+release.encode()+b' ' in module.read_bytes()
print('PASS NOR, environment CRC, modules, profile, PTZ')
