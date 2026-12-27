from __future__ import annotations

import argparse
from pathlib import Path
import sys

import sites
from sites import ARM_LIB, X86_LIB, site
import toolchain

X86_RETURN_TRUE, X86_RETURN_HIGH = "b801000000c3", "b803000000c3"
ARM_RETURN_TRUE, ARM_RETURN_HIGH = "0100a0e31eff2fe1", "0300a0e31eff2fe1"
ARM_NOP = "0000a0e1"

HIGH_FPS = {
    X86_LIB: [
        site(0x109083E, "5589e55383e4", X86_RETURN_TRUE),
        site(0x109072B, X86_RETURN_TRUE, "5589e55383e4"),
    ],
    ARM_LIB: [site(0x10C63CC, "30482de908b08de2", ARM_RETURN_TRUE)],
}
ALL_GRAPHICS = {
    X86_LIB: [
        site(0x10908E1, "5589e55383e4", X86_RETURN_TRUE),
        site(0x109052E, "5589e5535756", X86_RETURN_HIGH),
        site(0x109AAD4, "be0200000085c074038b7024", "be0300000090909090909090"),
        site(0xC65AC6, "744980782a007443", "9090909090909090"),
    ],
    ARM_LIB: [
        site(0x10C64C0, "30482de908b08de2", ARM_RETURN_TRUE),
        site(0x10C5F4C, "704c2de910b08de2", ARM_RETURN_HIGH),
        site(0x10D2F88, "0250a0e3", "0350a0e3"),
        site(0x10D2F90, "24509015", ARM_NOP),
        site(0xC79A30, "0f00000a", ARM_NOP),
    ],
}


def main() -> Path:
    parser = argparse.ArgumentParser(description="Project Hermanos graphics unlocker: High FPS toggle, shadows and top graphics level on every device")
    toolchain.add_arguments(parser)
    parser.add_argument("--fps-only", action="store_true", help="Unlock the High FPS toggle and leave graphics as they are")
    args = parser.parse_args()
    groups = [HIGH_FPS] if args.fps_only else [HIGH_FPS, ALL_GRAPHICS]

    def change(work_dir: Path) -> str:
        return f"Patched graphics sites: {sum(sites.apply_all(work_dir, group) for group in groups)}"

    return toolchain.rebuild(toolchain.input_apk(args.apk), "graphics", args, change)


if __name__ == "__main__":
    sys.exit(toolchain.run(main))
