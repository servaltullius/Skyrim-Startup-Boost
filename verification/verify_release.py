"""Reproduce the Win64 register checks for the exact release DLL, in Unicorn only."""
import hashlib
import random
import struct
import sys
import zlib
from pathlib import Path

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn.x86_const import (UC_X86_REG_RSP, UC_X86_REG_RCX, UC_X86_REG_RDX,
                               UC_X86_REG_RBX, UC_X86_REG_RDI, UC_X86_REG_RIP, UC_X86_REG_RAX)


def check(path):
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha256 != "df787a65c7c9b32b0608e8ad0a134eba520c60501cba974fb03d32ca9e56d8be":
        raise ValueError("This check uses the RVAs of the specific 1.0.0 verification build")
    print(f"DLL SHA-256 {sha256}")
    with pefile.PE(str(path), fast_load=True) as pe:
        data = pe.get_memory_mapped_image()
        base = pe.OPTIONAL_HEADER.ImageBase
    vm = Uc(UC_ARCH_X86, UC_MODE_64)
    vm.mem_map(base + 0xE000, 4096)
    vm.mem_map(base + 0x4B000, 3 * 4096)
    vm.mem_write(base + 0x4BDC0, data[0x4BDC0:0x4BDC0 + 8192])
    vm.mem_map(0x10000, 4096)
    rsp, output, ret = 0x10808, 0x10400, 0x10000
    vm.mem_write(rsp, struct.pack("<Q", ret))

    for width, start, end in [(4, 0xE8C0, 0xE908), (8, 0xE910, 0xE9B2)]:
        vm.mem_write(base + start, data[start:end])
        rng = random.Random(1170)
        values = [b << sh for sh in range(0, 8 * width, 8) for b in range(256)]
        values.extend(rng.getrandbits(width * 8) for _ in range(4096))
        values.append((1 << (8 * width)) - 1)
        for key in values:
            expected = zlib.crc32(key.to_bytes(width, "little"), 0xFFFFFFFF) ^ 0xFFFFFFFF
            vm.mem_write(output - 4, b"Z" * 12)
            vm.reg_write(UC_X86_REG_RSP, rsp)
            vm.reg_write(UC_X86_REG_RCX, output)
            vm.reg_write(UC_X86_REG_RDX, key | (0xABCDEF3000000000 if width == 4 else 0))
            vm.reg_write(UC_X86_REG_RBX, 0x123456789)
            vm.reg_write(UC_X86_REG_RDI, 0xABCDEF)
            vm.emu_start(base + start, ret, count=100)
            if (vm.reg_read(UC_X86_REG_RBX) != 0x123456789 or vm.reg_read(UC_X86_REG_RDI) != 0xABCDEF or
                    vm.reg_read(UC_X86_REG_RIP) != ret or vm.reg_read(UC_X86_REG_RSP) != rsp + 8 or
                    vm.mem_read(output - 4, 12) != b"ZZZZ" + struct.pack("<I", expected) + b"ZZZZ" or
                    vm.reg_read(UC_X86_REG_RAX) != expected):
                raise ValueError(f"Win64 or CRC mismatch for {width}-byte key {key:#x}")
        print(f"{width}-byte DLL emulated: {len(values)} passed")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
