from __future__ import annotations

import random
from typing import TYPE_CHECKING

from .common import AIRBORNE, CHEST, EYE, flat_distance, heading, turn_gap
from .mind import BotMind, Contact, brain_of

if TYPE_CHECKING:
    from battle import MatchRoom, Participant

LOOK_INTERVAL = 0.3
HALF_FOV = 65.0
CLOSE_SENSE = 9.0
ZOMBIE_SENSE = 26.0
SHOT_RANGE = 130.0
RADIO_MEMORY = 6.0


def can_see(room: MatchRoom, a, b) -> bool:
    ax, ay, az = a.pos
    bx, by, bz = b.pos
    if room.icewalls and room.icewall_between(ax, az, bx, bz):
        return False
    return room.terrain.has_sight(ax, ay + EYE, az, bx, by + CHEST, bz)


def entity_id(entity) -> int:
    return entity.ai_id if is_zombie(entity) else entity.player_id


def is_zombie(entity) -> bool:
    return hasattr(entity, "ai_id")


def look_around(room: MatchRoom, p: Participant, mind: BotMind) -> None:
    now = room.elapsed
    if now < mind.next_look:
        return
    mind.next_look = now + LOOK_INTERVAL
    team = p.team_id
    for q in room.players.values():
        if q.alive and q.team_id != team and q.physx_state not in AIRBORNE:
            _consider(room, p, mind, q, mind.skill.view_range, now)
    for z in room.zombies.values():
        if z.alive:
            _consider(room, p, mind, z, ZOMBIE_SENSE, now)
    _hear_radio(p, mind, now)
    for cid, contact in list(mind.contacts.items()):
        if not contact.entity.alive or now - contact.last_seen > mind.skill.memory:
            del mind.contacts[cid]


def _consider(room: MatchRoom, p: Participant, mind: BotMind, entity, view_range: float, now: float) -> None:
    gap = flat_distance(p.pos, entity.pos)
    cid = entity_id(entity)
    known = mind.contacts.get(cid)
    if gap > view_range:
        if known is not None:
            known.visible = False
        return
    noticed = known is not None and (known.visible or now - known.last_seen < 3.0)
    if not noticed and gap > CLOSE_SENSE:
        bearing = heading(p.pos[0], p.pos[2], entity.pos[0], entity.pos[2])
        if turn_gap(p.rot[1], bearing) > HALF_FOV:
            return
    if not can_see(room, p, entity):
        if known is not None:
            known.visible = False
        return
    if known is None:
        known = mind.contacts[cid] = Contact(entity, tuple(entity.pos), now, now)
    elif not known.visible and now - known.last_seen > 1.5:
        known.first_seen = now
    known.visible = True
    known.seen_directly = True
    known.pos = tuple(entity.pos)
    known.last_seen = now
    if not is_zombie(entity) and not entity.knocked and known.settled_for(now) >= mind.skill.reaction:
        mind.last_threat = now
        mind.squad.report(cid, entity, known.pos, now)


def _hear_radio(p: Participant, mind: BotMind, now: float) -> None:
    for cid, (entity, pos, at) in list(mind.squad.contacts.items()):
        if now - at > RADIO_MEMORY or not entity.alive:
            del mind.squad.contacts[cid]
            continue
        if cid not in mind.contacts and flat_distance(p.pos, pos) < 80.0:
            mind.contacts[cid] = Contact(entity, pos, at, at)
            mind.last_threat = max(mind.last_threat, at)


def hear_shot(room: MatchRoom, shooter: Participant) -> None:
    brain_of(room)
    now = room.elapsed
    for p in room.players.values():
        if not p.is_bot or not p.fighting_fit or p.team_id == shooter.team_id or p.physx_state in AIRBORNE:
            continue
        gap = flat_distance(p.pos, shooter.pos)
        if gap > SHOT_RANGE:
            continue
        blur = gap * 0.08
        pos = (shooter.pos[0] + random.uniform(-blur, blur), shooter.pos[1], shooter.pos[2] + random.uniform(-blur, blur))
        known = p.mind.contacts.get(shooter.player_id)
        if known is None:
            p.mind.contacts[shooter.player_id] = Contact(shooter, pos, now, now)
        elif not known.visible:
            known.pos = pos
            known.last_seen = now
        if gap < 60.0:
            p.mind.last_threat = now


def notice_damage(room: MatchRoom, target: Participant, attacker: Participant | None, amount: int) -> None:
    if not target.is_bot or amount <= 0:
        return
    brain_of(room)
    mind = target.mind
    now = room.elapsed
    if attacker is None or attacker is target:
        return
    mind.last_hurt = now
    mind.last_threat = now
    mind.last_attacker = attacker.player_id
    mind.crouch_until = 0.0
    mind.emote_until = 0.0
    if attacker.alive:
        known = mind.contacts.get(attacker.player_id)
        if known is None:
            mind.contacts[attacker.player_id] = Contact(attacker, tuple(attacker.pos), now, now)
        elif not known.visible:
            known.pos = tuple(attacker.pos)
            known.last_seen = now
        mind.squad.report(attacker.player_id, attacker, tuple(attacker.pos), now)
        mind.next_look = min(mind.next_look, now)


def pick_target(room: MatchRoom, p: Participant, mind: BotMind) -> Contact | None:
    now = room.elapsed
    mates = [m.mind for m in mind.squad.members if m.is_bot and m is not p and m.fighting_fit]
    best = None
    best_score = 1e9
    for cid, contact in mind.contacts.items():
        entity = contact.entity
        if not entity.alive or (contact.seen_directly and contact.settled_for(now) < mind.skill.reaction):
            continue
        gap = flat_distance(p.pos, contact.pos)
        score = gap + (now - contact.last_seen) * 6.0
        if not contact.visible:
            score += 35.0
        if is_zombie(entity):
            score += 25.0 if gap > 10.0 else 0.0
        else:
            score -= 25.0 if cid == mind.last_attacker and now - mind.last_hurt < 4.0 else 0.0
            score -= 18.0 * (1.0 - entity.hp / max(1, entity.max_hp))
            score += 60.0 if entity.knocked else 0.0
            score -= 8.0 * sum(1 for m in mates if m.tactic and m.last_target == cid)
        if score < best_score:
            best, best_score = contact, score
    mind.last_target = entity_id(best.entity) if best else 0
    return best
