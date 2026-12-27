from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import struct
import sys

import graphics
import hud
import sites
from sites import ARM_LIB, Site
import toolchain


def clean_host(raw: str) -> str:
    h = raw.strip().strip('"').strip("'")
    h = re.sub(r"^https?://", "", h, flags=re.IGNORECASE)
    h = h.split("/", 1)[0]
    if h.count(":") == 1:
        host_part, port_part = h.split(":", 1)
        if port_part.isdigit():
            h = host_part
    return h.strip()


def _arm_b(pc_addr: int, target: int, link: bool = False) -> bytes:
    off = (target - (pc_addr + 8)) >> 2
    if not (-0x800000 <= off <= 0x7FFFFF):
        raise ValueError(f"ARM branch out of range: 0x{pc_addr:x} -> 0x{target:x}")
    op = 0xEB000000 if link else 0xEA000000
    return struct.pack("<I", op | (off & 0xFFFFFF))


def _build_arm_login_cave() -> bytes:
    cave_addr = 0x1D0D044
    buf = bytearray()
    buf += b"Project Hermanos\x00".ljust(20, b"\x00")
    buf += b"Login\x00".ljust(8, b"\x00")

    def cur() -> int:
        return cave_addr + len(buf)

    buf += struct.pack("<I", 0xE24F0024)
    buf += _arm_b(cur(), 0x2707FC8, link=False)

    buf += struct.pack("<I", 0xE24F0018)
    buf += _arm_b(cur(), 0x2707FC8, link=False)

    buf += struct.pack("<I", 0xE594002C)
    buf += struct.pack("<I", 0xE3500000)
    buf += struct.pack("<I", 0x15900044)
    buf += struct.pack("<I", 0x13500000)
    buf += struct.pack("<I", 0x0A000006)
    buf += struct.pack("<I", 0xE3A01000)
    buf += _arm_b(cur(), 0x1ED50D4, link=True)
    buf += struct.pack("<I", 0xE3500000)
    buf += struct.pack("<I", 0x0A000002)
    buf += struct.pack("<I", 0xE3A01000)
    buf += struct.pack("<I", 0xE3A02000)
    buf += _arm_b(cur(), 0x1EE5B38, link=True)
    buf += struct.pack("<I", 0xE594002C)
    buf += struct.pack("<I", 0xE3500000)
    buf += struct.pack("<I", 0x15905048)
    buf += struct.pack("<I", 0x13550000)
    buf += struct.pack("<I", 0x0A000004)
    buf += _arm_b(cur(), 0x1D0D068, link=True)
    buf += struct.pack("<I", 0xE1A01000)
    buf += struct.pack("<I", 0xE1A00005)
    buf += struct.pack("<I", 0xE3A02000)
    buf += _arm_b(cur(), 0x1BAC7A8, link=True)
    buf += struct.pack("<I", 0xE8BD8DF0)
    return bytes(buf)


def _login_sites() -> list[Site]:
    return [
        (
            0x1384260,
            bytes.fromhex("b010d4e5"),
            bytes.fromhex("0110a0e3"),
        ),
        (
            0x1D0D03C,
            b"",
            bytes.fromhex("0000a0e31eff2fe1"),
        ),
        (
            0x1D0D044,
            b"",
            _build_arm_login_cave(),
        ),
        (
            0x20B392C,
            _arm_b(0x20B392C, 0x1D06998, link=True),
            _arm_b(0x20B392C, 0x1D0D060, link=True),
        ),
        (
            0x1392300,
            _arm_b(0x1392300, 0x22B9DB4, link=True),
            _arm_b(0x1392300, 0x1D0D068, link=True),
        ),
        (
            0x1392384,
            bytes.fromhex("2500001a"),
            bytes.fromhex("250000ea"),
        ),
        (
            0x1392450,
            bytes.fromhex("0110a0e3"),
            bytes.fromhex("0010a0e3"),
        ),
        (0x1392AB0, bytes.fromhex("01100003"), bytes.fromhex("0000a0e1")),
        (0x1392B38, bytes.fromhex("01100003"), bytes.fromhex("0000a0e1")),
        (0x1392B74, bytes.fromhex("01100003"), bytes.fromhex("0000a0e1")),
        (0x1392BB0, bytes.fromhex("01100003"), bytes.fromhex("0000a0e1")),
        (0x1392BEC, bytes.fromhex("01100003"), bytes.fromhex("0000a0e1")),
        (0x1396A00, bytes.fromhex("3810d4e5"), bytes.fromhex("0010a0e3")),
        (
            0x1396A14,
            struct.pack("<I", 0x0A000000 | (((0x1396B18 - (0x1396A14 + 8)) >> 2) & 0xFFFFFF)),
            _arm_b(0x1396A14, 0x1D0D070, link=False),
        ),
    ]


def patch_unpacked_dir(work_dir: Path, host: str, skip_binary: bool = False) -> str:
    cfg_path = work_dir / "assets" / "localConfig.json"
    cfg_updated = 0
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
        cfg["serverUrl"] = f"http://{host}:18788/"
        cfg.setdefault("region", "ASIA")
        cfg["skipVersionCheck"] = True
        cfg["skipResourceDownload"] = True
        cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        cfg_updated = 1

    url_pat = re.compile(r"http://[^/\"\s:]+:(18787|18788)")
    auth_pat = re.compile(r'const-string(?:/jumbo)?\s+v\d+,\s+"[^":\s]+:18787"')
    smali_files_updated = 0
    for smali_root in sorted(work_dir.glob("smali*")):
        if not smali_root.is_dir():
            continue
        for p in smali_root.rglob("*.smali"):
            orig = p.read_text(encoding="utf-8", errors="ignore")
            updated = url_pat.sub(rf"http://{host}:\1", orig)
            if p.name == "ServerProtocol.smali":
                updated = auth_pat.sub(
                    lambda m: re.sub(r'"[^":\s]+:18787"', f'"{host}:18787"', m.group(0)),
                    updated,
                )
            if updated != orig:
                p.write_text(updated, encoding="utf-8")
                smali_files_updated += 1

    groups = () if skip_binary else ({ARM_LIB: _login_sites()}, hud.UNLOCK, graphics.HIGH_FPS)
    bin_patches = sum(sites.apply_all(work_dir, group) for group in groups)
    return f"Patched localConfig.json={cfg_updated}, smali files={smali_files_updated}, binary sites={bin_patches} -> {host}"


def main() -> Path:
    parser = argparse.ArgumentParser(description="Project Hermanos cross-platform APK patcher")
    toolchain.add_arguments(parser)
    parser.add_argument("--host", default="", help="Server IPv4 / hostname / VPS domain")
    parser.add_argument("--skip-binary-patch", action="store_true", help="Skip native library and HUD editor patches")
    args = parser.parse_args()
    apk_path = toolchain.input_apk(args.apk)
    host = clean_host(args.host or input("Enter server DNS / hostname / VPS IP (e.g. 192.168.1.10 or play.example.com): "))
    if not host or any(c.isspace() for c in host):
        raise ValueError("Invalid host/IP.")
    return toolchain.rebuild(
        apk_path, re.sub(r"[^A-Za-z0-9._-]", "_", host), args,
        lambda work_dir: patch_unpacked_dir(work_dir, host, args.skip_binary_patch),
    )


if __name__ == "__main__":
    sys.exit(toolchain.run(main))
