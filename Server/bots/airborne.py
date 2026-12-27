from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .common import (
    PHYSX_ONBOARD,
    PHYSX_PARACHUTING,
    PHYSX_SKYDIVING,
    PHYSX_WALKING,
    POSE_HIGHFALLING,
    POSE_SKYDIVING,
    POSE_STANDING,
    heading,
)

if TYPE_CHECKING:
    from battle import MatchRoom, Participant

SURF_FALL = 10.0
SURF_GLIDE = 18.0
CHUTE_FALL = 6.0
CHUTE_GLIDE = 6.5
CHUTE_HEIGHT = 80.0
GLIDE_REACH = 380.0


def plan_team_drops(bots: list[Participant], spec: dict, human_teams: int) -> dict[int, tuple[float, tuple[float, float, float]]]:
    start, end = spec["airline"]
    line_x, line_z = end[0] - start[0], end[2] - start[2]
    length = max(1.0, math.hypot(line_x, line_z))
    ux, uz = line_x / length, line_z / length
    fly = float(spec["fly_sec"])

    def offset(point) -> tuple[float, float]:
        dx, dz = point[0] - start[0], point[2] - start[2]
        along = min(length, max(0.0, dx * ux + dz * uz))
        return along, math.hypot(dx - ux * along, dz - uz * along)

    points = spec["vehicle_points"] if spec["is_speed"] else spec["landing_points"]
    reachable = [p for p in points if offset(p)[1] <= GLIDE_REACH * 0.9] or points
    anchors: dict[int, tuple[float, float, float]] = {}
    plans = {}
    terrain = spec["terrain"]
    for bot in bots:
        team = bot.team_id
        if team not in anchors:
            anchors[team] = _spread_anchor(reachable, list(anchors.values()))
        ax, _ay, az = anchors[team]
        spot = terrain.random_land(ax, az, 18.0) or (ax, az)
        target = (spot[0], terrain.ground(*spot), spot[1])
        along, side = offset(target)
        lead = math.sqrt(max(0.0, GLIDE_REACH ** 2 - min(side, GLIDE_REACH) ** 2)) * random.uniform(0.35, 0.85)
        eject = min(fly - 2.0, max(1.5, (along - lead) / length * fly + random.uniform(0.0, 1.2)))
        plans[bot.player_id] = (eject, target)
    return plans


def _spread_anchor(points: list, taken: list) -> tuple[float, float, float]:
    sample = random.sample(points, min(14, len(points)))
    if not taken:
        return sample[0]
    spaced = [p for p in sample if min(math.hypot(p[0] - t[0], p[2] - t[2]) for t in taken) > 70.0]
    if spaced:
        return spaced[0]
    return max(sample, key=lambda p: min(math.hypot(p[0] - t[0], p[2] - t[2]) for t in taken))


def _follow_human(room: MatchRoom, p: Participant) -> bool:
    human = next((m for m in room.teammates(p) if not m.is_bot and m.alive and m.joined), None)
    if human is None:
        return False
    if human.physx_state == PHYSX_ONBOARD:
        p.eject_t = room.elapsed + random.uniform(0.4, 1.6)
        return True
    angle = p.team_index * 2.1
    x, z = human.pos[0] + math.cos(angle) * 9.0, human.pos[2] + math.sin(angle) * 9.0
    if room.terrain.is_walkable(x, z) or room.terrain.in_bounds(x, z):
        spot = room.terrain.nearest_walkable(x, z, 12.0)
        p.target_pos = (spot[0], room.terrain.ground(*spot), spot[1])
    return False


def step_airborne(room: MatchRoom, p: Participant, dt: float) -> None:
    waiting = _follow_human(room, p)
    if p.physx_state == PHYSX_ONBOARD:
        p.pos = list(room.plane_position(room.elapsed))
        p.vel = [0.0, 0.0, 0.0]
        plane_done = room.elapsed >= float(room.spec["fly_sec"]) - 1.0
        if plane_done or (not waiting and room.elapsed >= p.eject_t):
            p.physx_state = PHYSX_SKYDIVING
            p.physx_pose = POSE_SKYDIVING
        return
    surfing = p.physx_state == PHYSX_SKYDIVING
    fall, glide = (SURF_FALL, SURF_GLIDE) if surfing else (CHUTE_FALL, CHUTE_GLIDE)
    dx, dz = p.target_pos[0] - p.pos[0], p.target_pos[2] - p.pos[2]
    gap = math.hypot(dx, dz)
    move = min(gap, glide * dt)
    vx = vz = 0.0
    if gap > 0.5:
        vx, vz = dx / gap * move / dt, dz / gap * move / dt
        p.rot = [0.0, heading(0.0, 0.0, dx, dz), 0.0]
        p.aim_xz = p.rot[1]
    p.pos = [p.pos[0] + vx * dt, p.pos[1] - fall * dt, p.pos[2] + vz * dt]
    p.vel = [vx, -fall, vz]
    floor = max(room.terrain.ground(p.pos[0], p.pos[2]), room.terrain.water)
    if surfing and p.pos[1] <= floor + CHUTE_HEIGHT:
        p.physx_state = PHYSX_PARACHUTING
        p.physx_pose = POSE_HIGHFALLING
    elif not surfing and p.pos[1] <= floor + 0.4:
        _land(room, p)


def _land(room: MatchRoom, p: Participant) -> None:
    x, z = room.terrain.nearest_walkable(p.pos[0], p.pos[2], 160.0)
    p.pos = [x, room.terrain.ground(x, z), z]
    p.vel = [0.0, 0.0, 0.0]
    p.physx_state = PHYSX_WALKING
    p.physx_pose = POSE_STANDING
    p.mind.progress_pos = (x, z)
    p.mind.progress_at = room.elapsed
    p.mind.next_social = room.elapsed + random.uniform(40.0, 90.0)
