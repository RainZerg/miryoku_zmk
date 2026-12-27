"""Run a Bluetooth pairing prerequisite directly from the linked Cortex-M4 ELF.

The data is Example 2 in RFC 4493, section 4. No device or bond data is read.
https://www.rfc-editor.org/rfc/rfc4493#section-4
"""
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)


def check(filename):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    cpu.mem_map(0, 0x100000)
    cpu.mem_map(0x20000000, 0x40000)
    scratch = 0x20038000
    stop = 0xfe000
    with filename.open('rb') as stream:
        elf = ELFFile(stream)
        symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()
                   if s.name}
        for seg in elf.iter_segments():
            if seg['p_type'] != 'PT_LOAD':
                continue
            addr = seg['p_vaddr']
            assert addr + seg['p_memsz'] <= (scratch if addr >= 0x20000000 else stop)
            if seg['p_filesz']:
                cpu.mem_write(addr, seg.data())

    def call(name, *args):
        cpu.reg_write(UC_ARM_REG_SP, 0x2003fff0)
        cpu.reg_write(UC_ARM_REG_LR, stop | 1)
        for reg, val in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            cpu.reg_write(reg, val)
        cpu.emu_start(symbols[name] | 1, stop, count=2000000)
        assert cpu.reg_read(UC_ARM_REG_PC) == stop, name
        rc = cpu.reg_read(UC_ARM_REG_R0)
        if rc:
            raise RuntimeError(f'{filename}: {name} returned {rc if rc < 2**31 else rc - 2**32}')

    call('_mbedtls_init')
    cpu.mem_write(scratch, bytes.fromhex('2b7e151628aed2a6abf7158809cf4f3c'))
    cpu.mem_write(scratch + 32, bytes.fromhex('6bc1bee22e409f96e93d7e117393172a'))
    for _ in range(32):
        cpu.mem_write(scratch + 64, bytes(16))
        call('bt_crypto_aes_cmac', scratch, scratch + 32, 16, scratch + 64)
        assert cpu.mem_read(scratch + 64, 16) == bytes.fromhex('070a16b46b4d4144f79bdd9dd04a287c')
    print(filename, 'Bluetooth CMAC passed 32 iterations')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('Expected paths to zmk.elf')
    for filename in sys.argv[1:]:
        check(Path(filename))
