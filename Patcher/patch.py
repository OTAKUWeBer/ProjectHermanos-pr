import argparse
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
APKTOOL_JAR = BASE_DIR / "tools" / "apktool_2.12.1.jar"
KEYSTORE_PATH = BASE_DIR / "keys" / "freefire-local-guest.p12"
KEYSTORE_ALIAS = "freefirelocal"
KEYSTORE_PASS = "android"


def is_termux() -> bool:
    prefix = os.environ.get("PREFIX", "")
    return "com.termux" in prefix or Path("/data/data/com.termux/files/usr/bin").is_dir()


def find_tool(name: str, explicit_path: str = "") -> str:
    if explicit_path:
        p = Path(explicit_path).expanduser().resolve()
        if p.is_file():
            return str(p)
        raise FileNotFoundError(f"Specified {name} binary not found: {p}")

    java_home = os.environ.get("JAVA_HOME", "").strip()
    if java_home:
        jh_bin = Path(java_home) / "bin" / (f"{name}.exe" if os.name == "nt" else name)
        if jh_bin.is_file():
            return str(jh_bin)

    found = shutil.which(name)
    if found:
        return found

    if os.name == "nt":
        for root in (
            Path(r"C:\Program Files\Eclipse Adoptium"),
            Path(r"C:\Program Files\Java"),
            Path(r"C:\Program Files\Microsoft"),
        ):
            if root.exists():
                for exe in root.rglob(f"{name}.exe"):
                    return str(exe)
    elif platform.system() == "Darwin":
        for root in (Path("/Library/Java/JavaVirtualMachines"), Path("/opt/homebrew/opt")):
            if root.exists():
                for exe in root.rglob(f"bin/{name}"):
                    return str(exe)
    else:
        for root in (Path("/data/data/com.termux/files/usr/bin"), Path("/usr/lib/jvm")):
            if root.exists():
                candidate = root / name
                if candidate.is_file():
                    return str(candidate)
                for exe in root.rglob(f"bin/{name}"):
                    return str(exe)

    hint = (
        "Install with: pkg install openjdk-21 -y"
        if is_termux()
        else "Install a Java JDK (e.g. Eclipse Adoptium JDK 17/21) and ensure JAVA_HOME or PATH is set."
    )
    raise FileNotFoundError(f"Required tool '{name}' not found. {hint}")


def find_aapt2(explicit_path: str = "") -> str | None:
    if explicit_path:
        p = Path(explicit_path).expanduser().resolve()
        if p.is_file():
            return str(p)
        raise FileNotFoundError(f"Specified aapt2 binary not found: {p}")

    for cand in ("aapt2", "aapt"):
        found = shutil.which(cand)
        if found:
            return found

    if is_termux():
        for cand in (
            Path("/data/data/com.termux/files/usr/bin/aapt2"),
            Path("/data/data/com.termux/files/usr/bin/aapt"),
        ):
            if cand.is_file():
                return str(cand)
        raise FileNotFoundError(
            "Native 'aapt2' is required on Termux (Apktool's bundled aapt2 cannot run on Android).\n"
            "Install it with: pkg install aapt2 -y"
        )

    return None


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


def _apply_patch_sites(data: bytearray, sites: list[tuple[int, bytes, bytes]]) -> int:
    applied = 0
    for off, expected, patched in sites:
        if off + len(patched) > len(data):
            continue
        cur = bytes(data[off : off + len(patched)])
        if cur == patched:
            continue
        if expected and cur != expected:
            continue
        data[off : off + len(patched)] = patched
        applied += 1
    return applied


def patch_native_libs(work_dir: Path) -> int:
    total = 0

    x86_il = work_dir / "lib" / "x86" / "libil2cpp.so"
    if x86_il.is_file():
        data = bytearray(x86_il.read_bytes())
        n = _apply_patch_sites(
            data,
            [
                (
                    0x109072B,
                    bytes.fromhex("5589e55383e4"),
                    bytes.fromhex("b801000000c3"),
                ),
                (
                    0x1D6C748,
                    bytes.fromhex("0fb6493c"),
                    bytes.fromhex("31c99090"),
                ),
                (
                    0x1D6C7A1,
                    bytes.fromhex("80793c000f94c1"),
                    bytes.fromhex("b1019090909090"),
                ),
            ],
        )
        if n > 0:
            x86_il.write_bytes(data)
            total += n

    arm_il = work_dir / "lib" / "armeabi-v7a" / "libil2cpp.so"
    if arm_il.is_file():
        data = bytearray(arm_il.read_bytes())
        cave = _build_arm_login_cave()
        arm_sites: list[tuple[int, bytes, bytes]] = [
            (
                0x10C623C,
                bytes.fromhex("704c2de910b08de2"),
                bytes.fromhex("0100a0e31eff2fe1"),
            ),
            (
                0x1384260,
                bytes.fromhex("b010d4e5"),
                bytes.fromhex("0110a0e3"),
            ),
            (
                0x1EA15C4,
                bytes.fromhex("4010d5e5"),
                bytes.fromhex("0010a0e3"),
            ),
            (
                0x1EA1614,
                bytes.fromhex("0010a0e301100003"),
                bytes.fromhex("0110a0e30000a0e1"),
            ),
            (
                0x1D0D03C,
                b"",
                bytes.fromhex("0000a0e31eff2fe1"),
            ),
            (
                0x1D0D044,
                b"",
                cave,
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
        n = _apply_patch_sites(data, arm_sites)
        if n > 0:
            arm_il.write_bytes(data)
            total += n

    return total


def patch_unpacked_dir(work_dir: Path, host: str, skip_binary: bool = False) -> tuple[int, int, int]:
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

    bin_patches = 0 if skip_binary else patch_native_libs(work_dir)
    return cfg_updated, smali_files_updated, bin_patches


def run_step(cmd: list[str], label: str, verbose: bool = False) -> None:
    print(f"[*] {label}...")
    if verbose:
        print(f"    cmd: {' '.join(cmd)}")
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {proc.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Project Hermanos cross-platform APK patcher")
    parser.add_argument("--apk", default="", help="Path to input APK")
    parser.add_argument("--host", default="", help="Server IPv4 / hostname / VPS domain")
    parser.add_argument("--out", default="", help="Output patched APK path")
    parser.add_argument("--aapt2", default="", help="Explicit path to aapt2/aapt binary")
    parser.add_argument("--java", default="", help="Explicit path to java binary")
    parser.add_argument("--jarsigner", default="", help="Explicit path to jarsigner binary")
    parser.add_argument("--keystore", default=str(KEYSTORE_PATH), help="PKCS12 keystore path")
    parser.add_argument("--alias", default=KEYSTORE_ALIAS, help="Keystore alias")
    parser.add_argument("--skip-binary-patch", action="store_true", help="Skip native libil2cpp.so patches")
    parser.add_argument("--keep-temp", action="store_true", help="Keep temporary unpacked directory")
    parser.add_argument("--verbose", action="store_true", help="Print full tool commands")
    args = parser.parse_args()

    keystore_path = Path(args.keystore).expanduser().resolve()
    if not APKTOOL_JAR.is_file():
        print(f"[ERROR] Missing apktool jar: {APKTOOL_JAR}", file=sys.stderr)
        return 1
    if not keystore_path.is_file():
        print(f"[ERROR] Missing keystore: {keystore_path}", file=sys.stderr)
        return 1

    apk_raw = args.apk or input("Enter game APK path: ")
    apk_path = Path(apk_raw.strip().strip('"').strip("'")).expanduser().resolve()
    if not apk_path.is_file():
        print(f"[ERROR] APK file not found: {apk_path}", file=sys.stderr)
        return 1

    host_raw = args.host or input("Enter server DNS / hostname / VPS IP (e.g. 192.168.1.10 or play.example.com): ")
    host = clean_host(host_raw)
    if not host or any(c.isspace() for c in host):
        print("[ERROR] Invalid host/IP.", file=sys.stderr)
        return 1

    safe_host = re.sub(r"[^A-Za-z0-9._-]", "_", host)
    out_path = (
        Path(args.out).expanduser().resolve()
        if args.out
        else apk_path.with_name(f"{apk_path.stem}-{safe_host}.apk")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        java_exe = find_tool("java", args.java)
        jarsigner_exe = find_tool("jarsigner", args.jarsigner)
        aapt2_exe = find_aapt2(args.aapt2)
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    env_kind = "Android/Termux" if is_termux() else f"{platform.system()} ({platform.machine()})"
    print(f"[*] Environment: {env_kind}")
    if args.verbose or aapt2_exe:
        print(f"[*] Using java: {java_exe}")
        print(f"[*] Using jarsigner: {jarsigner_exe}")
        print(f"[*] Using aapt2: {aapt2_exe or 'apktool bundled'}")

    tmp_root = Path(tempfile.mkdtemp(prefix="ph_patch_"))
    try:
        unpacked_dir = tmp_root / "src"
        unsigned_apk = tmp_root / "unsigned.apk"
        staged_out = tmp_root / "signed.apk"

        run_step(
            [java_exe, "-jar", str(APKTOOL_JAR), "d", "-f", "-o", str(unpacked_dir), str(apk_path)],
            "Unpacking APK",
            args.verbose,
        )
        cfg_cnt, smali_cnt, bin_cnt = patch_unpacked_dir(unpacked_dir, host, args.skip_binary_patch)
        print(f"[+] Patched localConfig.json={cfg_cnt}, smali files={smali_cnt}, binary sites={bin_cnt} -> {host}")

        build_cmd = [java_exe, "-jar", str(APKTOOL_JAR), "b"]
        if aapt2_exe:
            build_cmd.extend(["-a", aapt2_exe])
        build_cmd.extend([str(unpacked_dir), "-o", str(unsigned_apk)])
        run_step(build_cmd, "Rebuilding APK", args.verbose)

        shutil.copy2(unsigned_apk, staged_out)
        run_step(
            [
                jarsigner_exe,
                "-keystore",
                str(keystore_path),
                "-storetype",
                "PKCS12",
                "-storepass",
                KEYSTORE_PASS,
                "-keypass",
                KEYSTORE_PASS,
                "-sigalg",
                "SHA256withRSA",
                "-digestalg",
                "SHA-256",
                str(staged_out),
                args.alias,
            ],
            "Signing APK",
            args.verbose,
        )
        run_step([jarsigner_exe, "-verify", str(staged_out)], "Verifying APK signature", args.verbose)
        shutil.move(str(staged_out), str(out_path))
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        if args.keep_temp:
            print(f"[*] Kept temp directory: {tmp_root}", file=sys.stderr)
        return 1
    finally:
        if not args.keep_temp and tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)

    print(f"[DONE] Patched APK saved to: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
