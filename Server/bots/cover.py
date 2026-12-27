from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .common import CHEST, EYE

if TYPE_CHECKING:
    from battle import MatchRoom, Participant


def hidden_from(room: MatchRoom, x: float, z: float, threat: tuple[float, float, float]) -> bool:
    tx, ty, tz = threat
    if room.icewalls and room.icewall_between(tx, tz, x, z):
        return True
    return not room.terrain.has_sight(tx, ty + EYE, tz, x, room.terrain.ground(x, z) + CHEST, z)


def find_cover(
    room: MatchRoom,
    p: Participant,
    threat: tuple[float, float, float],
    radius: float,
) -> tuple[tuple[float, float], tuple[float, float] | None] | None:
    px, pz = p.pos[0], p.pos[2]
    zone = room.zone
    spin = random.uniform(0.0, math.tau)
    options = []
    for ring, count in ((2.5, 8), (5.0, 10), (8.0, 12), (12.0, 12), (17.0, 12)):
        if ring > radius:
            break
        for k in range(count):
            a = spin + k * math.tau / count
            x, z = px + math.cos(a) * ring, pz + math.sin(a) * ring
            if not room.terrain.is_walkable(x, z) or zone.is_outside(x, z):
                continue
            nearer = math.hypot(px - threat[0], pz - threat[2]) - math.hypot(x - threat[0], z - threat[2])
            options.append((ring + max(0.0, nearer) * 1.5, x, z))
    options.sort()
    for _score, x, z in options[:26]:
        if hidden_from(room, x, z, threat) and room.terrain.line_walkable(px, pz, x, z):
            return (x, z), find_peek(room, x, z, threat)
    return None


def find_peek(room: MatchRoom, x: float, z: float, threat: tuple[float, float, float]) -> tuple[float, float] | None:
    dx, dz = threat[0] - x, threat[2] - z
    length = max(0.1, math.hypot(dx, dz))
    side_x, side_z = -dz / length, dx / length
    signs = [1, -1]
    random.shuffle(signs)
    for reach in (1.3, 2.1, 3.0):
        for sign in signs:
            qx, qz = x + side_x * reach * sign, z + side_z * reach * sign
            if room.terrain.line_walkable(x, z, qx, qz) and not hidden_from(room, qx, qz, threat):
                return qx, qz
    return None
