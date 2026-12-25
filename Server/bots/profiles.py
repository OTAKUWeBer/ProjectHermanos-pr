import random

DIFFICULTIES = {
    "rookie": {
        "cd": (1.4, 2.5),
        "hit_human": 0.16,
        "hit_bot": 0.28,
        "headshot": 0.05,
        "burst": (2, 3),
        "shot_dt": (0.20, 0.30),
        "gloo_chance": 0.0,
        "grenade_chance": 0.05,
        "cover_chance": 0.20,
        "emote_chance": 0.10,
        "medkits": 1,
        "gloo_walls": 0,
        "grenades": 0,
        "levels": (5, 18),
    },
    "normal": {
        "cd": (0.9, 1.8),
        "hit_human": 0.25,
        "hit_bot": 0.42,
        "headshot": 0.10,
        "burst": (2, 4),
        "shot_dt": (0.16, 0.25),
        "gloo_chance": 0.20,
        "grenade_chance": 0.18,
        "cover_chance": 0.45,
        "emote_chance": 0.25,
        "medkits": 2,
        "gloo_walls": 1,
        "grenades": 1,
        "levels": (16, 38),
    },
    "veteran": {
        "cd": (0.5, 1.1),
        "hit_human": 0.34,
        "hit_bot": 0.54,
        "headshot": 0.18,
        "burst": (3, 5),
        "shot_dt": (0.13, 0.20),
        "gloo_chance": 0.55,
        "grenade_chance": 0.35,
        "cover_chance": 0.72,
        "emote_chance": 0.40,
        "medkits": 3,
        "gloo_walls": 2,
        "grenades": 2,
        "levels": (34, 58),
    },
    "pro": {
        "cd": (0.25, 0.65),
        "hit_human": 0.45,
        "hit_bot": 0.66,
        "headshot": 0.26,
        "burst": (3, 6),
        "shot_dt": (0.10, 0.16),
        "gloo_chance": 0.85,
        "grenade_chance": 0.55,
        "cover_chance": 0.90,
        "emote_chance": 0.60,
        "medkits": 4,
        "gloo_walls": 3,
        "grenades": 3,
        "levels": (52, 78),
    },
}

DIFFICULTY_WEIGHTS = [
    ("rookie", 15),
    ("normal", 40),
    ("veteran", 30),
    ("pro", 15),
]

PERSONALITIES = {
    "rusher": {
        "engage_min": 8.0,
        "engage_max": 26.0,
        "strafe_spd": 3.4,
        "heal_hp": 75,
        "rescue_range": 48.0,
    },
    "tactical": {
        "engage_min": 14.0,
        "engage_max": 38.0,
        "strafe_spd": 2.6,
        "heal_hp": 115,
        "rescue_range": 60.0,
    },
    "sniper": {
        "engage_min": 24.0,
        "engage_max": 52.0,
        "strafe_spd": 2.1,
        "heal_hp": 120,
        "rescue_range": 45.0,
    },
    "medic_support": {
        "engage_min": 12.0,
        "engage_max": 34.0,
        "strafe_spd": 2.5,
        "heal_hp": 110,
        "rescue_range": 95.0,
    },
    "looter": {
        "engage_min": 14.0,
        "engage_max": 34.0,
        "strafe_spd": 2.4,
        "heal_hp": 100,
        "rescue_range": 55.0,
    },
}

PERSONALITY_NAMES = list(PERSONALITIES.keys())


def pick_difficulty() -> str:
    names = [k for k, _ in DIFFICULTY_WEIGHTS]
    weights = [w for _, w in DIFFICULTY_WEIGHTS]
    return random.choices(names, weights=weights, k=1)[0]


def pick_personality() -> str:
    return random.choice(PERSONALITY_NAMES)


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

    pet_pool = pools.get("pets", [])
    pet_chance = {"rookie": 0.0, "normal": 0.15, "veteran": 0.35, "pro": 0.60}.get(difficulty, 0.2)
    pet_did = int(random.choice(pet_pool)) if (pet_pool and random.random() < pet_chance) else 0

    emotes = [int(e) for e in pools.get("emotes", [])] or [909000001, 909000002, 909000003, 909000004]
    has_ep = difficulty == "pro" or (difficulty == "veteran" and random.random() < 0.45)
    ep_cnt = random.randint(40, 220) if has_ep else 0

    return {
        "clothes": cloth,
        "shows": shows,
        "skills": skills,
        "slots": slots,
        "pet_data_id": pet_did,
        "emotes": emotes,
        "has_elite_pass": has_ep,
        "ep_badge_cnt": ep_cnt,
    }
