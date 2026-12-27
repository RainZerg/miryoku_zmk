"""Check generated hardware, active keymap and UF2 blocks, not just source files."""
import hashlib
from pathlib import Path
import re
import string
import struct
import sys


def check(directory, side):
    dt = (directory / 'zephyr.dts').read_text(encoding='utf8')
    config = set((directory / '.config').read_text(encoding='utf8').splitlines())
    assert side in ('left', 'right', 'reset')
    assert 'CONFIG_SETTINGS_NVS=y' in config
    assert ('CONFIG_ZMK_SETTINGS_RESET_ON_START=y' in config) == (side == 'reset')
    assert ('CONFIG_SHIELD_SETTINGS_RESET=y' in config) == (side == 'reset')
    for fragment in ('regulator-initial-mode = < 0x0 >', 'jedec-id = [ ef 40 15 ]',
                     'storage_partition: partition@ec000', 'reg = < 0xec000 0x8000 >',
                     'vbat-enable {','output-ohms = < 0x3eddc >', 'full-ohms = < 0x170a70 >'):
        assert fragment in dt.lower(), fragment
    check_uf2(directory, side)
    if side == 'reset':
        assert 'CONFIG_ZMK_BLE=y' not in config and 'CONFIG_BT=y' not in config
        assert 'settings_reset_kscan' in dt
        return
    for flag in ('ZMK_SPLIT_BLE', 'ZMK_BATTERY_REPORTING', 'RGBLED_WIDGET',
                 'ZMK_BOOTMODE_MAGIC_VALUE_BOOTLOADER_TYPE_ADAFRUIT_NRF52'):
        assert f'CONFIG_{flag}=y' in config, flag
    assert {'CONFIG_MBEDTLS_INIT=y', 'CONFIG_MBEDTLS_ENABLE_HEAP=y',
            'CONFIG_MBEDTLS_HEAP_SIZE=8192', 'CONFIG_BT_SMP_SC_PAIR_ONLY=y'} <= config
    green, blue = (0, 2) if side == 'right' else (2, 0)
    for fragment in ('led-red = &led1', f'led-green = &led{green}', f'led-blue = &led{blue}'):
        assert fragment in dt.lower(), fragment
    assert ('CONFIG_ZMK_SPLIT_ROLE_CENTRAL=y' in config) == (side == 'left')
    if side == 'left':
        assert {'CONFIG_ZMK_HID_INDICATORS=y', 'CONFIG_BT_MAX_PAIRED=6',
                'CONFIG_ZMK_KEYBOARD_NAME="Ergonaut One"',
                'CONFIG_BT_DEVICE_NAME="Ergonaut One"',
                'CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_PROXY=y',
                'CONFIG_RGBLED_WIDGET_LAYER_1_COLOR=6',
                'CONFIG_RGBLED_WIDGET_LAYER_7_COLOR=5'} <= config
    layers = re.findall(r'\n\s*(\w+_layer)\s*\{\s*bindings = <([^>]+)>;', dt)
    assert [key for key, _ in layers] == [name + '_layer' for name in
        'base numbers symbols extra_symbols functions navigation media system'.split()]
    rows = []
    for name, row in layers:
        row = [tuple([k] + [int(v, 0) for v in args]) for k, *args in
               (part.split() for part in row.split('&')[1:])]
        assert len(row) == 42, name
        rows.append(row)
    base, num, sym, extra, fun, nav, med, syskeys = rows
    def kp(code):
        return ('kp', 0x70000 + code)
    left = [*range(6), *range(12,18), *range(24,30), 36,37,38]
    assert {base[i][-1] for i in range(36) if base[i][0]!='mom'} >= set(range(0x70004,0x7001e))
    assert {kp(n) for n in range(30,40)} <= {num[i] for i in left}
    assert {kp(n) for n in range(58,70)} <= {fun[i] for i in left}
    assert num[37] == kp(39) and base[24] == num[24] == ('mom',8)
    assert base[40] == ('thumb',1,0x7002a) and nav[40] == kp(42)
    assert nav[29] == ('kp',0x107002a)
    assert nav[2] == ('mom',16)
    assert num[11] == ('zeros2',) and num[39] == ('zeros3',)
    for n in (2,3):
        block = dt.split(f'zeros{n}: zeros{n} {{')[1].split('};')[0]
        assert block.split('bindings = <')[1].split('>')[0].split() == ['&kp','0x70027'] * n
    assert med[10] == ('lock_pc',0x807000f,0)
    lock = dt.split('lock_pc: lock_pc {')[1].split('};')[0]
    assert 'tapping-term-ms = < 0x258 >' in lock and '< &kp >, < &none >' in lock
    assert 'flavor = "tap-preferred"' in lock
    for layer, expected in [
        (nav,{1:0x107001c,17:0x107000b,6:0x107004a,11:0x107004d,32:0x107004b,33:0x107004e}),
        (med,{1:0x1070017,2:0x3070017,3:0x8070008,4:0x8070007}),
        (fun,{6:0x1070033,7:0x3070033,8:0x407002e,9:0x5070019,10:0x1070013,
              18:0x4070051,23:0x4070028,30:0x1070007,31:0x1070015,32:0x1070028})]:
        for pos,code in expected.items():
            assert layer[pos] == ('kp',code), (pos,layer[pos])
    assert fun[11] == ('none',)
    assert ('kp', 0x807002c) not in nav
    assert sym[37] == ('service',7,0x7002c)
    assert sym[15:17] == [('mom',44),('mom',46)]
    assert syskeys[0] == syskeys[11] == ('bootloader',)
    assert syskeys[1:6] == [('mom', n) for n in range(18,23)]
    assert syskeys[35] == ('mom',23)
    direct = {kp(45):'-',kp(46):'=',kp(49):chr(92),kp(84):'/',kp(85):'*',kp(87):'+',
              ('kp',0x207001e):'!',('kp',0x2070022):'%',('kp',0x2070026):'(',
              ('kp',0x2070027):')',('kp',0x207002d):'_'}
    signs=set()
    for layer in [sym, extra]:
        for pos in left:
            k=layer[pos]
            if k in direct:
                signs.add(direct[k])
            elif k[0]=='mom' and k[1]>=33:
                signs.add(chr(k[1]))
    assert signs == set(string.punctuation)


def check_uf2(directory, side):
    uf2 = (directory/'zmk.uf2').read_bytes()
    assert len(uf2)>(50000 if side == 'reset' else 100000) and len(uf2)%512 == 0
    payload = bytearray()
    addr = 0x27000
    for i in range(0,len(uf2),512):
        a,b,flags,start,size,index,count,chip = struct.unpack_from('<8I',uf2,i)
        assert (a,b,chip)==(0x0a324655,0x9e5d5157,0xada52840) and flags&0x2000
        assert (start,index,count)==(addr,i//512,len(uf2)//512)
        assert 0<size<=476 and struct.unpack_from('<I',uf2,i+508)[0]==0xab16f30
        payload.extend(uf2[i+32:i+32+size])
        addr+=size
    assert addr <= 0xec000
    if side == 'left':
        assert b'Ergonaut One\0' in payload
    binary = (directory/'zmk.bin').read_bytes()
    assert payload.startswith(binary) and 0 <= len(payload) - len(binary) < 256
    print(side, len(uf2), 'bytes, SHA-256', hashlib.sha256(uf2).hexdigest())

if __name__=='__main__':
    check(Path(sys.argv[1]),sys.argv[2])
