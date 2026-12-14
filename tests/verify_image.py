"""Cross-check the local, disassemblable 1.6.1170 image. Never modifies the input."""
import argparse
import hashlib
import random
import re
import struct
import zlib
from pathlib import Path

import pefile

# RVA, byte count through RET, original SHA-256, FNV value used by Guard.h
BODIES = {
    4: (0xCC83E0, 110, "3c8f23f8f8e9ace3c6fc9665fac7a6acd2f8ec27ea6924fa09491eb0ceba8d54", 0xA09BF709C881BD04),
    8: (0xCC8460, 198, "9906c312a39b635a3541ccc6ff3fa971aac66a11a2764134549961698939beb4", 0xA247CDF5BDAB74A8),
}
TABLE = 0x19A2660


def crc(data):
    return zlib.crc32(data, 0xFFFFFFFF) ^ 0xFFFFFFFF


def check_image(image):
    for width, (start, length, digest, expected) in BODIES.items():
        code = image[start:start + length]
        if hashlib.sha256(code).hexdigest() != digest:
            raise ValueError(f"{width}-byte function does not match the 1.6.1170 analysis image")
        h = 14695981039346656037
        for b in code:
            h = ((h ^ b) * 1099511628211) & ((1 << 64) - 1)
        table = start + 15 + struct.unpack_from("<i", code, 11)[0]
        if h != expected or table != TABLE or code[-1] != 0xC3:
            raise ValueError("Unexpected fingerprint, table reference or ending")
        print(f"{width}-byte function RVA {start:#x}: full body and table reference verified")
    if image[TABLE:TABLE + 1024] != b"".join(struct.pack("<I", crc(bytes([i]))) for i in range(256)):
        raise ValueError("Unexpected CRC table")


def emulate(image, base):
    # Map only two verified math functions, the CRC table, and scratch space
    # inside the emulator. No native execution or runtime process access.
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
    from unicorn.x86_const import (UC_X86_REG_RSP, UC_X86_REG_RCX, UC_X86_REG_RDX,
                                   UC_X86_REG_RAX, UC_X86_REG_RBX, UC_X86_REG_RIP)
    vm = Uc(UC_ARCH_X86, UC_MODE_64)
    vm.mem_map(base + 0xCC8000, 4096)
    vm.mem_map(base + (TABLE & ~4095), 4096)
    vm.mem_write(base + TABLE, image[TABLE:TABLE + 1024])
    vm.mem_map(0x10000, 4096)
    stack, out = 0x10808, 0x10108
    stop = base + 0xCC8F00
    vm.mem_write(stack, struct.pack("<Q", stop))
    for width, (rva, length, _, _) in BODIES.items():
        vm.mem_write(base + rva, image[rva:rva + length])
        rng = random.Random(1170)
        values = [v << shift for shift in range(0, width * 8, 8) for v in range(256)]
        values.extend(rng.getrandbits(width * 8) for _ in range(4096))
        values.append((1 << (width * 8)) - 1)
        for value in values:
            expected = crc(value.to_bytes(width, "little"))
            vm.mem_write(out - 4, b"X" * 12)
            vm.reg_write(UC_X86_REG_RSP, stack)
            vm.reg_write(UC_X86_REG_RCX, out)
            vm.reg_write(UC_X86_REG_RDX, value)
            vm.reg_write(UC_X86_REG_RBX, 0xCAFEBABEDEADBEEF)
            vm.emu_start(base + rva, stop, count=100)
            if (vm.reg_read(UC_X86_REG_RIP) != stop or vm.reg_read(UC_X86_REG_RSP) != stack + 8 or
                    vm.reg_read(UC_X86_REG_RBX) != 0xCAFEBABEDEADBEEF or
                    vm.reg_read(UC_X86_REG_RAX) != expected or
                    vm.mem_read(out - 4, 12) != b"XXXX" + struct.pack("<I", expected) + b"XXXX"):
                raise ValueError(f"Emulation mismatch on {width}-byte key {value:#x}")
        print(f"{width}-byte original emulated: {len(values)} passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--emulate", action="store_true")
    args = parser.parse_args()
    with pefile.PE(str(args.image), fast_load=True) as pe:
        image = pe.get_memory_mapped_image()
        check_image(image)
        section = pe.sections[0]
        low = section.VirtualAddress
        high = low + section.Misc_VirtualSize
        sites = {rva: 0 for rva, *_ in BODIES.values()}
        for m in re.finditer(b"\xe8", image[low:high - 4]):
            pos = low + m.start()
            dest = pos + 5 + struct.unpack_from("<i", image, pos + 1)[0]
            if dest in sites:
                sites[dest] += 1
        for dest, count in sites.items():
            print(f"RVA {dest:#x}: {count} direct-call candidates (static, not a runtime count)")
        if args.emulate:
            emulate(image, pe.OPTIONAL_HEADER.ImageBase)


if __name__ == "__main__":
    main()
