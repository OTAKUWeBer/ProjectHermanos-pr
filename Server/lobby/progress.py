from __future__ import annotations

import tally

RANK_CONDITIONS = {tally.RANK_OVER, tally.RANK_NO_KILL, tally.RANK_NO_DAMAGE}


def match_value(condition: int, details: list[int], stats: dict[str, object]) -> int:
    rank = int(stats["rank"])
    counts: tally.Tally = stats["tally"]
    if condition == tally.MATCH:
        return 1
    if condition == tally.WIN:
        return int(rank == 1)
    if condition in RANK_CONDITIONS:
        clean = {
            tally.RANK_OVER: True,
            tally.RANK_NO_KILL: not stats["kills"],
            tally.RANK_NO_DAMAGE: not stats["damage"],
        }[condition]
        return int(clean and rank <= details[0])
    if condition == tally.MATCH_TIME:
        return int(stats["survival_time"])
    if condition == tally.SURVIVAL_TIME:
        return int(int(stats["survival_time"]) >= details[0]) if details else int(stats["survival_time"])
    if condition == tally.MATCH_CLAN:
        return int(bool(stats["with_clan"]))
    if condition == tally.MATCH_BUDDY:
        return int(bool(stats["with_friend"]))
    return counts.value(condition, details)


def shown_value(condition: int, value: int) -> int:
    return value // 60 if condition == tally.MATCH_TIME else value
