from __future__ import annotations

from dataclasses import dataclass
import random

from loot import AMMO_STACK, LootGenerator

DETECTOR = 104
LEG_POCKETS = 404
FIRST_AID_KIT = 102
BONFIRE = 1001
AIRDROP_FLARE = 1002
RESUPPLY_MAP = 1003
BOUNTY_TOKEN = 1004

ARMOR_CRATE, SUPPLY_CRATE, LEG_POCKET_ITEM, DETECTOR_ITEM = 500000001, 500000002, 500000003, 500000004
SURVIVAL_ITEMS = {BONFIRE: 500000005, AIRDROP_FLARE: 500000006, RESUPPLY_MAP: 500000007, BOUNTY_TOKEN: 500000008}
GEAR = {
    LEG_POCKET_ITEM: LEG_POCKETS,
    DETECTOR_ITEM: DETECTOR,
    **{item_id: data_id for data_id, item_id in SURVIVAL_ITEMS.items()},
}
UNDROPPABLE = (DETECTOR, *SURVIVAL_ITEMS)
ARMOR_LEVELS = (301, 302, 303, 304, 305, 306)
MAX_CARE_PACKAGES = 3
CARE_PACKAGE_HEIGHT = 500.0


@dataclass(frozen=True)
class Charge:
    full: int
    per_second: int
    per_damage: int = 0
    per_kill: int = 0

    def gain(self, seconds: int, damage: int, kills: int) -> int:
        return seconds * self.per_second + damage * self.per_damage + kills * self.per_kill


CHARGES = {
    BONFIRE: Charge(3600, 10),
    AIRDROP_FLARE: Charge(6000, 10, 1, 300),
}


@dataclass
class Bonfire:
    RADIUS = 5.0
    DURATION_S = 10.0
    HEALTH = 10
    OWNER_ENERGY = 10
    TEAM_ENERGY = 8

    fire_id: int
    owner_id: int
    team_id: int
    pos: tuple[float, float, float]
    ends_at: float
    next_heal_t: float

    @property
    def name(self) -> str:
        return f"campFire{self.fire_id}"


@dataclass
class Treasure:
    treasure_id: int
    owner_id: int
    pos: tuple[float, float, float]
    dug: bool = False


def starting_items(chosen: list[int], loot: LootGenerator) -> list[tuple[int, int]]:
    items: list[tuple[int, int]] = []
    for item_id in chosen:
        if item_id == ARMOR_CRATE:
            items.append((random.choice(loot.usable(ARMOR_LEVELS)), 1))
        elif item_id == SUPPLY_CRATE:
            items += random.choice(([(FIRST_AID_KIT, 1)], loot.ammo(random.choice(loot.usable(AMMO_STACK)))))
        elif item_id in GEAR:
            items.append((GEAR[item_id], 1))
    return items
