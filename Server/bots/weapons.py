from __future__ import annotations

import math
from typing import TYPE_CHECKING

from .common import SLOT_WEAPON_P1, SLOT_WEAPON_P2, SLOT_WEAPON_S1

if TYPE_CHECKING:
    from battle import MatchRoom, Participant
    from .mind import BotMind

CLASSES = {
    "rifle": (2, 6, 11, 12, 14, 24, 28, 19, 30),
    "smg": (7, 8, 13, 15, 32),
    "shotgun": (5, 20, 29),
    "sniper": (4, 18, 21, 26, 94),
    "pistol": (3, 9, 10, 25),
}
CLASS_OF = {did: name for name, ids in CLASSES.items() for did in ids}
FALLOFF = {"rifle": 95.0, "smg": 48.0, "shotgun": 13.0, "sniper": 230.0, "pistol": 34.0}
REACH = {"rifle": 110.0, "smg": 55.0, "shotgun": 17.0, "sniper": 150.0, "pistol": 38.0}
QUALITY = {
    6: 1.15, 14: 1.35, 28: 1.1, 12: 1.08, 2: 1.05, 24: 1.05, 11: 1.0, 19: 1.25, 30: 1.2,
    15: 1.05, 32: 1.05, 7: 1.0, 8: 0.98, 13: 0.95,
    4: 1.35, 94: 1.35, 26: 1.15, 21: 1.05, 18: 1.05,
    5: 0.95, 29: 0.95, 20: 0.85, 9: 0.6, 25: 0.62, 10: 0.5, 3: 0.48,
}
SHOTGUN_BLAST = 88.0
RELOAD_S = {"rifle": 2.3, "smg": 1.9, "shotgun": 2.6, "sniper": 2.9, "pistol": 1.6}


def is_gun(data_id: int) -> bool:
    return data_id in CLASS_OF


def value_of(data_id: int, mind: BotMind) -> float:
    if not is_gun(data_id):
        return 0.0
    return QUALITY.get(data_id, 1.0) * mind.style.weapon_bias.get(CLASS_OF[data_id], 1.0)


def guns(p: Participant) -> list[tuple[int, int, int]]:
    return [
        (slot, did, uid)
        for slot, did, uid in p.equipments
        if slot in (SLOT_WEAPON_P1, SLOT_WEAPON_P2, SLOT_WEAPON_S1) and is_gun(did) and uid in p.inventory
    ]


def rounds_left(room: MatchRoom, p: Participant, did: int, uid: int) -> int:
    return p.inventory[uid][2] + p.count_item(room.cfg.weapon_stats[did].ammo_id)


def best_gun(room: MatchRoom, p: Participant, mind: BotMind, gap: float) -> tuple[int, int] | None:
    best = None
    best_score = 0.0
    for _slot, did, uid in guns(p):
        if rounds_left(room, p, did, uid) <= 0:
            continue
        kind = CLASS_OF[did]
        reach = REACH[kind]
        fit = math.exp(-gap / FALLOFF[kind]) if gap <= reach else 0.05
        if kind == "sniper" and gap < 14.0:
            fit *= 0.55
        if kind == "shotgun" and gap < 10.0:
            fit *= 1.9
        score = value_of(did, mind) * fit * (1.0 if p.inventory[uid][2] > 0 else 0.55)
        if uid == p.item_on_hand:
            score *= 1.25
        if score > best_score:
            best, best_score = (did, uid), score
    return best
