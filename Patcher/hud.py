from __future__ import annotations

import struct

from sites import ARM_LIB, X86_LIB, Site, site

EDITOR_PREFAB = "assets/bin/Data/b12601f50af264e4c821a9024e35efd6"
COLLIDER_FLAGS, COLLIDER_BOX = 24, 28
WEAPON_PANEL = 58400
GUN_SLOTS = (59128, 59296, 59408)


def _box(width: float, height: float, center_y: float) -> bytes:
    return struct.pack("<6f", width, height, 0.0, 0.0, center_y, 0.0)


def _weapon_panel_sites() -> list[Site]:
    grown = (WEAPON_PANEL + COLLIDER_BOX, _box(254.0, 77.0, 0.0), _box(254.0, 162.0, -42.0))
    return [grown, *((slot + COLLIDER_FLAGS, b"\x01\x01", b"\x01\x00") for slot in GUN_SLOTS)]


UNLOCK = {
    X86_LIB: [
        site(0x1D6C748, "0fb6493c", "31c99090"),
        site(0x1D6C7A1, "80793c000f94c1", "b1019090909090"),
    ],
    ARM_LIB: [
        site(0x1EA15C4, "4010d5e5", "0010a0e3"),
        site(0x1EA1614, "0010a0e301100003", "0110a0e30000a0e1"),
    ],
    EDITOR_PREFAB: _weapon_panel_sites(),
}
