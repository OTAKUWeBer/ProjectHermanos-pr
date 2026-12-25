import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
APKTOOL_JAR = BASE_DIR / "tools" / "apktool_2.12.1.jar"
KEYSTORE_PATH = BASE_DIR / "keys" / "freefire-local-guest.p12"
KEYSTORE_ALIAS = "freefirelocal"
KEYSTORE_PASS = "android"


def find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        for root in (
            Path(os.environ.get("JAVA_HOME", "")),
            Path(r"C:\Program Files\Eclipse Adoptium"),
            Path(r"C:\Program Files\Java"),
        ):
            if root.exists():
                for exe in root.rglob(f"{name}.exe"):
                    return str(exe)
    raise FileNotFoundError(f"Required tool '{name}' not found in PATH or Java directories.")


def clean_host(raw: str) -> str:
    h = raw.strip().strip('"').strip("'")
    h = re.sub(r"^https?://", "", h, flags=re.IGNORECASE)
    h = h.split("/", 1)[0]
    if h.count(":") == 1:
        host_part, port_part = h.split(":", 1)
        if port_part.isdigit():
            h = host_part
    return h.strip()


def patch_unpacked_dir(work_dir: Path, host: str) -> tuple[int, int]:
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
    return cfg_updated, smali_files_updated


def run_step(cmd: list[str], label: str) -> None:
    print(f"[*] {label}...")
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {proc.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", default="")
    parser.add_argument("--host", default="")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    if not APKTOOL_JAR.is_file():
        print(f"Missing apktool jar: {APKTOOL_JAR}")
        return 1
    if not KEYSTORE_PATH.is_file():
        print(f"Missing keystore: {KEYSTORE_PATH}")
        return 1

    apk_raw = args.apk or input("Enter game APK path: ")
    apk_path = Path(apk_raw.strip().strip('"').strip("'")).expanduser().resolve()
    if not apk_path.is_file():
        print(f"APK file not found: {apk_path}")
        return 1

    host_raw = args.host or input("Enter server DNS / hostname / VPS IP (e.g. 192.168.1.10 or play.example.com): ")
    host = clean_host(host_raw)
    if not host or any(c.isspace() for c in host):
        print("Invalid host/IP.")
        return 1

    safe_host = re.sub(r"[^A-Za-z0-9._-]", "_", host)
    out_path = (
        Path(args.out).expanduser().resolve()
        if args.out
        else apk_path.with_name(f"{apk_path.stem}-{safe_host}.apk")
    )

    java_exe = find_tool("java")
    jarsigner_exe = find_tool("jarsigner")

    with tempfile.TemporaryDirectory(prefix="ph_patch_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        unpacked_dir = tmp_root / "src"
        unsigned_apk = tmp_root / "unsigned.apk"

        run_step(
            [java_exe, "-jar", str(APKTOOL_JAR), "d", "-f", "-o", str(unpacked_dir), str(apk_path)],
            "Unpacking APK",
        )
        cfg_cnt, smali_cnt = patch_unpacked_dir(unpacked_dir, host)
        print(f"[+] Patched localConfig.json={cfg_cnt}, smali files={smali_cnt} -> {host}")

        run_step(
            [java_exe, "-jar", str(APKTOOL_JAR), "b", str(unpacked_dir), "-o", str(unsigned_apk)],
            "Rebuilding APK",
        )
        shutil.copy2(unsigned_apk, out_path)
        run_step(
            [
                jarsigner_exe,
                "-keystore",
                str(KEYSTORE_PATH),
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
                str(out_path),
                KEYSTORE_ALIAS,
            ],
            "Signing APK",
        )
        run_step([jarsigner_exe, "-verify", str(out_path)], "Verifying APK signature")

    print(f"[DONE] Patched APK saved to: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
