from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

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


def patch_unpacked_dir(work_dir: Path, host: str) -> str:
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

    return f"Patched localConfig.json={cfg_updated}, smali files={smali_files_updated} -> {host}"


def main() -> Path:
    parser = argparse.ArgumentParser(description="Project Hermanos cross-platform APK host patcher")
    toolchain.add_arguments(parser)
    parser.add_argument("--host", default="", help="Server IPv4 / hostname / VPS domain")
    args = parser.parse_args()
    apk_path = toolchain.input_apk(args.apk)
    host = clean_host(args.host or input("Enter server DNS / hostname / VPS IP (e.g. 192.168.1.10 or play.example.com): "))
    if not host or any(c.isspace() for c in host):
        raise ValueError("Invalid host/IP.")
    return toolchain.rebuild(
        apk_path,
        re.sub(r"[^A-Za-z0-9._-]", "_", host),
        args,
        lambda work_dir: patch_unpacked_dir(work_dir, host),
    )


if __name__ == "__main__":
    sys.exit(toolchain.run(main))
