from __future__ import annotations

import random
from typing import TYPE_CHECKING, Callable

from .common import BOT_NAMES, SLOT_WEAPON_M1, make_player_id, team_size_for_group_mode
from .profiles import DIFFICULTIES, pick_bot_cosmetics, pick_difficulty, pick_personality

if TYPE_CHECKING:
    from battle import Participant


def _team_slots(count: int, team_size: int, human_team_sizes: list[int]) -> list[tuple[int, int]]:
    slots = [
        (team, index)
        for team, humans in enumerate(human_team_sizes, 1)
        for index in range(humans + 1, team_size + 1)
    ]
    team = len(human_team_sizes)
    while len(slots) < count:
        team += 1
        slots.extend((team, index) for index in range(1, team_size + 1))
    return slots[:count]


def _pick(pools: dict, key: str, default: int) -> int:
    return int(random.choice(pools.get(key) or [default]))


def build_bot_roster(
    *,
    count: int,
    room_type: int,
    group_mode: int,
    cosmetic_pools: dict,
    ranks: list[dict],
    waiting_island: dict,
    spec: dict,
    participant_cls: type[Participant],
    alloc_uid: Callable[[], int],
    human_team_sizes: list[int],
) -> list[Participant]:
    humans = sum(human_team_sizes)
    team_size = team_size_for_group_mode(group_mode)
    slots = _team_slots(count + 1 - humans, team_size, human_team_sizes)
    names = random.sample(BOT_NAMES, len(BOT_NAMES))
    rank_ids = [int(r.get("Rank", 1)) for r in ranks] or [1, 2, 3, 4]
    spawns = waiting_island.get("spawns") or [waiting_island.get("center", [-31.26, 20.93, -60.78])]
    max_hp = int(spec["player_max_hp"])

    roster = []
    for idx, (team_id, team_index) in enumerate(slots):
        short_id = humans + idx + 1
        spawn = random.choice(spawns)
        pos = [float(spawn[0]) + random.uniform(-3.0, 3.0), float(spawn[1]), float(spawn[2]) + random.uniform(-3.0, 3.0)]
        profile = _build_profile(cosmetic_pools, rank_ids, female=idx % 2 == 1)
        fist_uid = alloc_uid()
        pet_data_id = profile.pop("pet_data_id")
        roster.append(
            participant_cls(
                user_id=2_000_000 + short_id,
                player_id=make_player_id(team_id, short_id),
                rep_id=short_id,
                nickname=names[idx] if idx < len(names) else f"Player{short_id}",
                is_bot=True,
                team_index=team_index,
                profile=profile,
                pos=pos,
                rot=[0.0, random.uniform(0.0, 360.0), 0.0],
                hp=max_hp,
                max_hp=max_hp,
                item_on_hand=fist_uid,
                equipments=[(SLOT_WEAPON_M1, 1, fist_uid)],
                inventory={fist_uid: (1, 1, 0)},
                target_pos=tuple(pos),
                next_ai_action_t=random.uniform(0.6, 3.5),
                next_emote_t=random.uniform(5.0, 18.0),
                pet_id=5000 + short_id if pet_data_id else 0,
                pet_data_id=pet_data_id,
            )
        )
    return roster


def _build_profile(pools: dict, rank_ids: list[int], female: bool) -> dict:
    difficulty = pick_difficulty()
    cosmetics = pick_bot_cosmetics(pools, difficulty, female)
    return {
        **cosmetics,
        "avatar_id": _pick(pools, "avatars_female" if female else "avatars_male", 101000001),
        "banner_id": _pick(pools, "banners", 901000001),
        "head_pic": _pick(pools, "head_pics", 902000001),
        "clan_name": "",
        "season_rank": random.choice(rank_ids),
        "level": random.randint(*DIFFICULTIES[difficulty].levels),
        "bot_difficulty": difficulty,
        "bot_personality": pick_personality(),
    }
