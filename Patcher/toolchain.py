from __future__ import annotations

import argparse
from collections.abc import Callable
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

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


def run_step(cmd: list[str], label: str, verbose: bool = False) -> None:
    print(f"[*] {label}...")
    if verbose:
        print(f"    cmd: {' '.join(cmd)}")
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {proc.returncode}")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--apk", default="", help="Path to input APK")
    parser.add_argument("--out", default="", help="Output patched APK path")
    parser.add_argument("--aapt2", default="", help="Explicit path to aapt2/aapt binary")
    parser.add_argument("--java", default="", help="Explicit path to java binary")
    parser.add_argument("--jarsigner", default="", help="Explicit path to jarsigner binary")
    parser.add_argument("--keystore", default=str(KEYSTORE_PATH), help="PKCS12 keystore path")
    parser.add_argument("--alias", default=KEYSTORE_ALIAS, help="Keystore alias")
    parser.add_argument("--keep-temp", action="store_true", help="Keep temporary unpacked directory")
    parser.add_argument("--verbose", action="store_true", help="Print full tool commands")


def input_apk(raw: str) -> Path:
    path = Path((raw or input("Enter game APK path: ")).strip().strip('"').strip("'")).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"APK file not found: {path}")
    return path


def rebuild(apk_path: Path, suffix: str, args: argparse.Namespace, change: Callable[[Path], str]) -> Path:
    keystore_path = Path(args.keystore).expanduser().resolve()
    for label, path in (("apktool jar", APKTOOL_JAR), ("keystore", keystore_path)):
        if not path.is_file():
            raise FileNotFoundError(f"Missing {label}: {path}")
    out_path = Path(args.out).expanduser().resolve() if args.out else apk_path.with_name(f"{apk_path.stem}-{suffix}.apk")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    java_exe = find_tool("java", args.java)
    jarsigner_exe = find_tool("jarsigner", args.jarsigner)
    aapt2_exe = find_aapt2(args.aapt2)
    print(f"[*] Environment: {'Android/Termux' if is_termux() else f'{platform.system()} ({platform.machine()})'}")
    print(f"[*] Using java: {java_exe}")
    print(f"[*] Using jarsigner: {jarsigner_exe}")
    print(f"[*] Using aapt2: {aapt2_exe or 'apktool bundled'}")

    tmp_root = Path(tempfile.mkdtemp(prefix="ph_patch_"))
    try:
        unpacked_dir = tmp_root / "src"
        built_apk = tmp_root / "built.apk"
        apktool = [java_exe, "-jar", str(APKTOOL_JAR)]
        run_step([*apktool, "d", "-f", "-o", str(unpacked_dir), str(apk_path)], "Unpacking APK", args.verbose)
        print(f"[+] {change(unpacked_dir)}")
        aapt2_option = ["-a", aapt2_exe] if aapt2_exe else []
        run_step([*apktool, "b", *aapt2_option, str(unpacked_dir), "-o", str(built_apk)], "Rebuilding APK", args.verbose)
        run_step(
            [
                jarsigner_exe, "-keystore", str(keystore_path), "-storetype", "PKCS12", "-storepass", KEYSTORE_PASS,
                "-keypass", KEYSTORE_PASS, "-sigalg", "SHA256withRSA", "-digestalg", "SHA-256", str(built_apk), args.alias,
            ],
            "Signing APK",
            args.verbose,
        )
        run_step([jarsigner_exe, "-verify", str(built_apk)], "Verifying APK signature", args.verbose)
        shutil.move(str(built_apk), str(out_path))
    finally:
        if args.keep_temp:
            print(f"[*] Kept temp directory: {tmp_root}")
        else:
            shutil.rmtree(tmp_root, ignore_errors=True)
    return out_path


def run(main: Callable[[], Path]) -> int:
    try:
        out_path = main()
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[DONE] Patched APK saved to: {out_path}")
    return 0
