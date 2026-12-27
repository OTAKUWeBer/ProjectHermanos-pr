from __future__ import annotations

from dataclasses import dataclass

from lobby import tables

CROUCHING, _HEALTH, SINGLE_MAIN_WEAPON = range(1, 4)


@dataclass(frozen=True)
class SkinBuff:
    precondition: int
    behavior: int
    damage_bonus: float

    def holds(self, crouching: bool, main_weapons: int) -> bool:
        return {CROUCHING: crouching, SINGLE_MAIN_WEAPON: main_weapons == 1}.get(self.precondition, False)


def equipped(skin_ids: list[int]) -> dict[int, SkinBuff]:
    skins = tables.index("WeaponSkinBuff", "SkinId")
    return {
        row["WeaponId"]: SkinBuff(row["PreconditionId"], row["BehaviorId"], row["DamageBonus"])
        for row in (skins[skin_id] for skin_id in skin_ids if skin_id in skins)
    }
