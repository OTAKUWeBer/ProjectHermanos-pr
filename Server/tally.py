from __future__ import annotations

from collections import Counter

KILL_WEAPON, KILL_CAR, KILL, DAMAGE, GRENADE, ITEM_COLLECT, LAND, AIRDROP, MOVE, MOVE_CAR = range(1, 11)
HP_PACK, MOVE_CAR_TIME, MATCH_BUDDY, MATCH, SEASON_RANK_LEVEL, WIN, RANK_OVER, MATCH_TIME, MATCH_CLAN, SURVIVAL_TIME = range(11, 21)
LOADOUT, CAREPACKAGE, TREASURE, KILL_HEADSHOT, LOTTERY, KILL_SWIMMING, MOVE_SWIM, DAMAGE_STROP = range(21, 29)
KILL_WEAPON_SKIN, KILL_DAMAGE_SKIN, REVIVAL, KILL_ORDER, MOVE_STROP, KILL_WEAPON_HEAD, DAMAGE_WEAPON = range(29, 36)
KILL_OILDRUM, KILL_VEHICLE_EXPLODE, RANK_NO_KILL, RANK_NO_DAMAGE, KILL_CAMOUFLAGE, ICE_WALL, KILL_VEHICLE = range(36, 43)
KILL_POSE, SMOG_OIL_DRUM, KILL_UAV = range(43, 46)


class Tally:

    def __init__(self) -> None:
        self.counts: Counter[tuple[int, int]] = Counter()

    def add(self, condition: int, amount: float = 1, *details: int) -> None:
        self.counts[(condition, -1)] += amount
        for detail in details:
            self.counts[(condition, detail)] += amount

    def value(self, condition: int, details: list[int]) -> int:
        if not details:
            return int(self.counts[(condition, -1)])
        return int(sum(self.counts[(condition, detail)] for detail in details))
