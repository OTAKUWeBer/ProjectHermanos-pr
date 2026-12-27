from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .common import POSE_CROUCHING, POSE_DASHING, POSE_STANDING, DASH_SPEED, RUN_SPEED, heading

if TYPE_CHECKING:
    from battle import MatchRoom, Participant

MAP_KEY = "WaitingIsland"


def step_waiting_bots(room: MatchRoom, dt: float, bounds: dict) -> None:
    x_range = (float(bounds["x"][0]) + 2.0, float(bounds["x"][1]) - 2.0)
    z_range = (float(bounds["z"][0]) + 2.0, float(bounds["z"][1]) - 2.0)
    spawns = room.cfg.waiting_island.get("spawns", [])
    deck_y = float(spawns[0][1]) if spawns else float(bounds.get("y", 20.93))
    for p in room.players.values():
        if not p.is_bot:
            continue
        p.next_ai_action_t -= dt
        if p.next_ai_action_t <= 0.0:
            _choose_activity(room, p, x_range, z_range, deck_y)
        if not _stroll(room, p, deck_y, dt):
            _socialise(room, p, dt)


def _choose_activity(room: MatchRoom, p: Participant, x_range, z_range, deck_y: float) -> None:
    human = next((m for m in room.teammates(p) if not m.is_bot), None)
    p.next_ai_action_t = random.uniform(3.0, 8.0)
    p.physx_pose = POSE_CROUCHING if random.random() < 0.15 else POSE_STANDING
    if random.random() < 0.35:
        return
    if human is not None and random.random() < 0.6:
        angle = random.uniform(0.0, math.tau)
        x, z = human.pos[0] + math.cos(angle) * 4.0, human.pos[2] + math.sin(angle) * 4.0
    else:
        x, z = random.uniform(*x_range), random.uniform(*z_range)
    x, z = room.cfg.nearest_clear(MAP_KEY, min(x_range[1], max(x_range[0], x)), min(z_range[1], max(z_range[0], z)), 6)
    p.target_pos = (x, deck_y, z)


def _stroll(room: MatchRoom, p: Participant, deck_y: float, dt: float) -> bool:
    dx, dz = p.target_pos[0] - p.pos[0], p.target_pos[2] - p.pos[2]
    gap = math.hypot(dx, dz)
    if gap < 0.5:
        p.vel = [0.0, 0.0, 0.0]
        return False
    dash = p.profile.get("bot_personality") == "rusher"
    speed = DASH_SPEED if dash else RUN_SPEED
    base = math.atan2(dz, dx)
    for turn in (0.0, 0.5, -0.5, 1.0, -1.0, 1.6, -1.6):
        x = p.pos[0] + math.cos(base + turn) * min(gap, speed * dt)
        z = p.pos[2] + math.sin(base + turn) * min(gap, speed * dt)
        if not room.cfg.is_blocked(MAP_KEY, x, z):
            p.vel = [math.cos(base + turn) * speed, 0.0, math.sin(base + turn) * speed]
            p.rot = [0.0, heading(p.pos[0], p.pos[2], x, z), 0.0]
            p.aim_xz = p.rot[1]
            p.pos = [x, deck_y, z]
            p.physx_pose = POSE_DASHING if dash else POSE_STANDING
            return True
    p.target_pos = tuple(p.pos)
    p.vel = [0.0, 0.0, 0.0]
    p.physx_pose = POSE_STANDING
    return False


def _socialise(room: MatchRoom, p: Participant, dt: float) -> None:
    p.next_emote_t -= dt
    if p.physx_pose == POSE_DASHING:
        p.physx_pose = POSE_STANDING
    if p.next_emote_t <= 0.0:
        p.next_emote_t = random.uniform(10.0, 24.0)
        p.next_ai_action_t = max(p.next_ai_action_t, 3.0)
        p.physx_pose = POSE_STANDING
        room.bot_play_emote(p, int(random.choice(p.profile["emotes"])))
