from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .combat import stop_firing
from .common import GLOO, POSE_CROUCHING, POSE_KNOCKDOWN, POSE_STANDING, CRAWL_SPEED, flat_distance, heading
from .nav import place, walk_to
from .combat import raise_wall

if TYPE_CHECKING:
    from battle import MatchRoom, Participant
    from .mind import BotMind

RESCUE_RADIUS = 55.0
RESCUE_REACH = 2.0
FORMATION = 5.0
CALM_S = 15.0
SOCIAL_RADIUS = 12.0


def step_knocked(room: MatchRoom, p: Participant, mind: BotMind, dt: float) -> None:
    p.physx_pose = POSE_KNOCKDOWN
    p.vel = [0.0, 0.0, 0.0]
    if p.rescuer_pid:
        return
    mate = min((m for m in room.teammates(p) if m.fighting_fit), key=lambda m: flat_distance(m.pos, p.pos), default=None)
    if mate is None or flat_distance(mate.pos, p.pos) < 2.5:
        return
    yaw = heading(p.pos[0], p.pos[2], mate.pos[0], mate.pos[2])
    x = p.pos[0] + math.sin(math.radians(yaw)) * CRAWL_SPEED * dt
    z = p.pos[2] + math.cos(math.radians(yaw)) * CRAWL_SPEED * dt
    if room.terrain.is_walkable(x, z):
        place(room, p, x, z, dt)
        p.rot = [0.0, yaw, 0.0]
        p.aim_xz = yaw


def _claim_rescue(room: MatchRoom, p: Participant, mind: BotMind) -> Participant | None:
    squad = mind.squad
    best = None
    for mate in squad.members:
        if mate is p or not mate.alive or not mate.knocked:
            continue
        if mate.rescuer_pid and mate.rescuer_pid != p.player_id:
            continue
        gap = flat_distance(p.pos, mate.pos)
        holder = room.players.get(squad.rescuers.get(mate.player_id, 0))
        if holder is not None and holder is not p and holder.fighting_fit and flat_distance(holder.pos, mate.pos) < gap + 6.0:
            continue
        if gap <= RESCUE_RADIUS and (best is None or gap < best[0]):
            best = (gap, mate)
    return best[1] if best else None


def step_rescue(room: MatchRoom, p: Participant, mind: BotMind, dt: float) -> bool:
    mate = _claim_rescue(room, p, mind)
    if mate is None:
        return False
    gap = flat_distance(p.pos, mate.pos)
    reviving = mate.rescuer_pid == p.player_id
    threats = [c for c in mind.visible_threats() if flat_distance(p.pos, c.pos) < 60.0]
    if threats and not reviving:
        shield = min(threats, key=lambda c: flat_distance(p.pos, c.pos))
        covered = room.icewall_between(p.pos[0], p.pos[2], shield.pos[0], shield.pos[2])
        if not covered and not (gap <= 6.0 and p.count_item(GLOO) and raise_wall(room, p, mind, shield.pos)):
            return False
    if reviving and room.elapsed - mind.last_hurt < 0.4 and p.hp < p.max_hp * 0.4:
        room.stop_rescue(mate)
        return False
    mind.squad.rescuers[mate.player_id] = p.player_id
    stop_firing(room, p)
    if gap > RESCUE_REACH:
        goal = room.terrain.nearest_walkable(mate.pos[0], mate.pos[2], 3.0)
        walk_to(room, p, mind, goal, dt)
        if mind.path or flat_distance(p.pos, mate.pos) > 3.5:
            return True
    p.vel = [0.0, 0.0, 0.0]
    p.physx_pose = POSE_CROUCHING
    if not mate.rescuer_pid:
        room.start_rescue(p, mate)
    return True


def formation_spot(room: MatchRoom, p: Participant, leader: Participant) -> tuple[float, float]:
    angle = math.radians(leader.rot[1]) + math.pi + (p.team_index - 2.5) * 0.9
    x = leader.pos[0] + math.sin(angle) * FORMATION
    z = leader.pos[2] + math.cos(angle) * FORMATION
    return room.terrain.nearest_walkable(x, z, 6.0)


def is_calm(room: MatchRoom, mind: BotMind) -> bool:
    now = room.elapsed
    quiet_since = max(mind.last_threat, mind.last_hurt, mind.squad.last_threat)
    return now - quiet_since > CALM_S and not mind.contacts


def step_social(room: MatchRoom, p: Participant, mind: BotMind) -> bool:
    now = room.elapsed
    if not is_calm(room, mind):
        mind.crouch_until = mind.emote_until = 0.0
        return False
    if now < mind.emote_until:
        p.physx_pose = POSE_STANDING
        return True
    if now < mind.crouch_until:
        p.physx_pose = POSE_CROUCHING
        return True
    if now < mind.next_social:
        return False
    mind.next_social = now + random.uniform(35.0, 80.0)
    if not any(m.fighting_fit and flat_distance(m.pos, p.pos) < SOCIAL_RADIUS for m in room.teammates(p)):
        return False
    if random.random() < 0.5:
        mind.crouch_until = now + random.uniform(1.0, 2.5)
        return True
    mind.emote_until = now + 3.5
    p.physx_pose = POSE_STANDING
    room.bot_play_emote(p, int(random.choice(p.profile["emotes"])))
    return True
