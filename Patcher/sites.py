from __future__ import annotations

from pathlib import Path

X86_LIB = "lib/x86/libil2cpp.so"
ARM_LIB = "lib/armeabi-v7a/libil2cpp.so"
Site = tuple[int, bytes, bytes]


def site(offset: int, original: str, patched: str) -> Site:
    return offset, bytes.fromhex(original), bytes.fromhex(patched)


def apply(path: Path, sites: list[Site]) -> int:
    data = bytearray(path.read_bytes())
    applied = 0
    for offset, original, patched in sites:
        current = bytes(data[offset : offset + len(patched)])
        if current == patched:
            continue
        if original and current != original:
            print(f"[!] {path.name}: unexpected bytes at 0x{offset:X}, site skipped")
            continue
        data[offset : offset + len(patched)] = patched
        applied += 1
    if applied:
        path.write_bytes(data)
    return applied


def apply_all(work_dir: Path, files: dict[str, list[Site]]) -> int:
    return sum(apply(work_dir / name, sites) for name, sites in files.items() if (work_dir / name).is_file())
