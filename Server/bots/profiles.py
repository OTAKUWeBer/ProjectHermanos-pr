from dataclasses import dataclass
import random

from lobby import tables


@dataclass(frozen=True)
class Difficulty:
    accuracy: float
    headshot: float
    reaction: float
    aim_time: float
    turn_rate: float
    view_range: float
    memory: float
    burst: tuple[int, int]
    pause: tuple[float, float]
    cover: float
    gloo: float
    grenade: float
    rotate_margin: float
    levels: tuple[int, int]


@dataclass(frozen=True)
class Personality:
    engage_min: float
    engage_max: float
    heal_ratio: float
    push: float
    weapon_bias: dict[str, float]


DIFFICULTIES = {
    "rookie": Difficulty(0.34, 0.015, 1.0, 1.5, 240.0, 75.0, 5.0, (3, 5), (0.7, 1.3), 0.25, 0.15, 0.10, 8.0, (5, 18)),
    "normal": Difficulty(0.46, 0.030, 0.65, 1.0, 360.0, 100.0, 8.0, (4, 7), (0.45, 0.9), 0.50, 0.45, 0.25, 18.0, (16, 38)),
    "veteran": Difficulty(0.58, 0.055, 0.42, 0.7, 480.0, 125.0, 11.0, (5, 9), (0.3, 0.6), 0.72, 0.75, 0.40, 28.0, (34, 58)),
    "pro": Difficulty(0.70, 0.085, 0.27, 0.45, 620.0, 150.0, 14.0, (6, 11), (0.2, 0.4), 0.88, 0.95, 0.60, 38.0, (52, 78)),
}

DIFFICULTY_WEIGHTS = {"rookie": 20, "normal": 40, "veteran": 27, "pro": 13}

PERSONALITIES = {
    "rusher": Personality(4.0, 32.0, 0.35, 0.70, {"smg": 1.3, "shotgun": 1.35, "sniper": 0.6}),
    "tactical": Personality(12.0, 60.0, 0.50, 0.35, {"rifle": 1.15}),
    "sniper": Personality(28.0, 95.0, 0.55, 0.10, {"sniper": 1.5, "shotgun": 0.6}),
    "medic_support": Personality(12.0, 50.0, 0.55, 0.20, {"smg": 1.1}),
    "looter": Personality(10.0, 45.0, 0.60, 0.15, {}),
}


def pick_difficulty() -> str:
    return random.choices(list(DIFFICULTY_WEIGHTS), list(DIFFICULTY_WEIGHTS.values()))[0]


def pick_personality() -> str:
    return random.choice(list(PERSONALITIES))


def _pick_from_tier(pool: list[int], tier: str) -> int:
    if len(pool) <= 2:
        return int(random.choice(pool))
    mid = len(pool) // 2
    if tier == "pro":
        sub = pool[mid:]
    elif tier == "rookie":
        sub = pool[:mid]
    else:
        sub = pool
    return int(random.choice(sub))


def pick_bot_cosmetics(pools: dict, difficulty: str, is_female: bool) -> dict:
    cbt = pools.get("clothes_by_type", {})
    cloth: list[int] = []
    bundles = cbt.get("12", [])
    bundle_prob = {"rookie": 0.10, "normal": 0.35, "veteran": 0.60, "pro": 0.85}.get(difficulty, 0.35)
    if bundles and random.random() < bundle_prob:
        cloth.append(_pick_from_tier(bundles, difficulty))
        if cbt.get("11") and random.random() < 0.60:
            cloth.append(_pick_from_tier(cbt["11"], difficulty))
        if cbt.get("9") and difficulty in ("pro", "veteran") and random.random() < 0.45:
            cloth.append(_pick_from_tier(cbt["9"], difficulty))
    elif cbt:
        if difficulty == "rookie":
            keys = ("11", "3", "4", "5")
            opt_prob = 0.0
        elif difficulty == "normal":
            keys = ("11", "8", "3", "4", "5")
            opt_prob = 0.40
        else:
            keys = ("11", "10", "8", "9", "3", "4", "5")
            opt_prob = 0.70
        for key in keys:
            pool = cbt.get(key)
            if pool and (key in ("11", "3", "4", "5") or random.random() < opt_prob):
                cloth.append(_pick_from_tier(pool, difficulty))
    else:
        for pkey in ("hairs", "tops", "bottoms", "shoes"):
            pool = pools.get(pkey, [])
            if pool:
                cloth.append(int(random.choice(pool)))

    wskins = pools.get("weapon_skins", [])
    skin_chance = {"rookie": 0.10, "normal": 0.45, "veteran": 0.75, "pro": 0.95}.get(difficulty, 0.5)
    shows = [int(random.choice(wskins))] if (wskins and random.random() < skin_chance) else []

    skills_pool = pools.get("skills", [])
    skill_cnt = {"rookie": 0, "normal": 1, "veteran": 2, "pro": 3}.get(difficulty, 1)
    skills = (
        [int(s) for s in random.sample(skills_pool, min(skill_cnt, len(skills_pool)))]
        if (skills_pool and skill_cnt > 0)
        else []
    )

    slots = []
    for skey in ("backpacks", "parachutes", "skyboards", "lootboxes"):
        spool = pools.get(skey, [])
        if spool:
            slots.append(int(random.choice(spool)))

    pet_chance = {"rookie": 0.0, "normal": 0.15, "veteran": 0.35, "pro": 0.60}.get(difficulty, 0.2)
    pet = None
    if random.random() < pet_chance:
        kind = random.choice(tables.rows("Pet"))
        pet = {"id": kind["ID"], "name": kind["Name"], "level": random.randint(1, 10)}

    emotes = [int(e) for e in pools.get("emotes", [])] or [909000001, 909000002, 909000003, 909000004]
    has_ep = difficulty == "pro" or (difficulty == "veteran" and random.random() < 0.45)
    ep_cnt = random.randint(40, 220) if has_ep else 0

    return {
        "clothes": cloth,
        "shows": shows,
        "skills": skills,
        "slots": slots,
        "pet": pet,
        "emotes": emotes,
        "has_elite_pass": has_ep,
        "ep_badge_cnt": ep_cnt,
    }
