#!/usr/bin/env python3
"""Verify Android TV ABI-split APKs and Android's 16 KB ELF/ZIP requirements."""

import argparse
import struct
import sys
import zipfile

EXPECTED = {
    "arm64-v8a": (2, 183),   # ELF64, EM_AARCH64
    "armeabi-v7a": (1, 40),  # ELF32, EM_ARM
    "x86": (1, 3),           # ELF32, EM_386
    "x86_64": (2, 62),       # ELF64, EM_X86_64
}
PAGE_SIZE = 16 * 1024
PT_LOAD = 1
PT_GNU_RELRO = 0x6474E552
PF_W = 2


def parse_elf(data: bytes):
    if len(data) < 52 or data[:4] != b"\x7fELF":
        raise ValueError("not a valid ELF shared library")
    elf_class = data[4]
    endian = data[5]
    if endian != 1:
        raise ValueError("only little-endian Android ELF libraries are expected")

    if elf_class == 2:
        e_machine = struct.unpack_from("<H", data, 18)[0]
        phoff = struct.unpack_from("<Q", data, 32)[0]
        phentsize, phnum = struct.unpack_from("<HH", data, 54)
        header_size = 56

        def read_ph(offset):
            p_type, p_flags = struct.unpack_from("<II", data, offset)
            p_offset, p_vaddr = struct.unpack_from("<QQ", data, offset + 8)
            p_memsz = struct.unpack_from("<Q", data, offset + 40)[0]
            p_align = struct.unpack_from("<Q", data, offset + 48)[0]
            return p_type, p_flags, p_offset, p_vaddr, p_memsz, p_align

    elif elf_class == 1:
        e_machine = struct.unpack_from("<H", data, 18)[0]
        phoff = struct.unpack_from("<I", data, 28)[0]
        phentsize, phnum = struct.unpack_from("<HH", data, 42)
        header_size = 32

        def read_ph(offset):
            p_type = struct.unpack_from("<I", data, offset)[0]
            p_offset, p_vaddr, _p_paddr, _p_filesz, p_memsz, p_flags, p_align = struct.unpack_from(
                "<IIIIIII", data, offset + 4
            )
            return p_type, p_flags, p_offset, p_vaddr, p_memsz, p_align
    else:
        raise ValueError(f"unsupported ELF class {elf_class}")

    if phentsize < header_size or phoff + phentsize * phnum > len(data):
        raise ValueError("invalid ELF program-header table")

    loads = []
    relro = []
    for index in range(phnum):
        entry = read_ph(phoff + index * phentsize)
        if entry[0] == PT_LOAD:
            loads.append(entry)
        elif entry[0] == PT_GNU_RELRO:
            relro.append(entry)

    if not loads:
        raise ValueError("ELF library has no PT_LOAD segments")
    return elf_class, e_machine, loads, relro


def verify_elf_16k(name: str, data: bytes, failures: list[str]) -> None:
    _elf_class, _machine, loads, relro_segments = parse_elf(data)

    for _type, _flags, p_offset, p_vaddr, _memsz, p_align in loads:
        if p_align < PAGE_SIZE:
            failures.append(f"{name}: PT_LOAD p_align {hex(p_align)} is below 16 KB")
        if p_vaddr % PAGE_SIZE != p_offset % PAGE_SIZE:
            failures.append(f"{name}: PT_LOAD p_vaddr/p_offset are not congruent modulo 16 KB")

    # A non-aligned GNU_RELRO end is only a problem when writable data follows
    # RELRO inside the same writable PT_LOAD segment.
    for _rtype, _rflags, _roffset, r_vaddr, r_memsz, _ralign in relro_segments:
        relro_end = r_vaddr + r_memsz
        writable_loads = [
            load for load in loads
            if (load[1] & PF_W)
            and load[3] <= r_vaddr
            and relro_end <= load[3] + load[4]
        ]
        for load in writable_loads:
            if load[3] + load[4] > relro_end and relro_end % PAGE_SIZE != 0:
                failures.append(
                    f"{name}: GNU_RELRO end {hex(relro_end)} is not 16 KB aligned "
                    "while writable data follows in the same PT_LOAD"
                )
                break


def verify_apks(apk_paths: list[str]) -> None:
    failures = []
    found_abis = set()

    for apk_path in apk_paths:
        try:
            with zipfile.ZipFile(apk_path) as apk:
                names = set(apk.namelist())
                native_entries = sorted(
                    name for name in names
                    if name.startswith("lib/") and name.endswith(".so")
                )
                apk_abis = set()
                for entry in native_entries:
                    parts = entry.split("/")
                    if len(parts) != 3:
                        continue
                    abi = parts[1]
                    if abi not in EXPECTED:
                        continue
                    apk_abis.add(abi)
                    data = apk.read(entry)
                    elf_class, machine, _loads, _relro = parse_elf(data)
                    expected = EXPECTED[abi]
                    if (elf_class, machine) != expected:
                        failures.append(
                            f"{apk_path}:{entry}: ELF class/machine "
                            f"{(elf_class, machine)} != expected {expected}"
                        )
                    if abi in ("arm64-v8a", "x86_64"):
                        verify_elf_16k(f"{apk_path}:{entry}", data, failures)

                if not apk_abis:
                    failures.append(f"{apk_path}: no supported native ABI libraries found")
                if len(apk_abis) > 1:
                    failures.append(
                        f"{apk_path}: expected a single ABI split, found {sorted(apk_abis)}"
                    )
                found_abis.update(apk_abis)
        except (OSError, zipfile.BadZipFile) as exc:
            failures.append(f"{apk_path}: could not read APK: {exc}")

    missing = set(EXPECTED) - found_abis
    if missing:
        failures.append(f"APK set is missing ABI splits: {sorted(missing)}")

    if failures:
        for failure in failures:
            print(f"ERROR: {failure}", file=sys.stderr)
        raise SystemExit(1)

    print("Found installable TV APK splits for ARM32, ARM64, x86 and x86_64.")
    print("All ARM64/x86_64 native libraries pass ELF PT_LOAD and GNU_RELRO checks.")
    print("Run Android SDK zipalign -c -P 16 separately on every APK.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("apks", nargs="+", help="ABI-split app-tv-*-debug.apk files")
    args = parser.parse_args()
    verify_apks(args.apks)


if __name__ == "__main__":
    main()
