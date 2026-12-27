from __future__ import annotations

import logging
import os
import random
import time

from . import tables
from .codec import encode

MATCH_CASUAL = 1
MATCH_RANKED = 2
DEFAULT_MODE = (MATCH_CASUAL, 1, 1)
PERMANENT_TIP = "Permanent"
ALWAYS_OPEN = {
    "start_week_day": 0,
    "start_time": "00:00:00",
    "end_week_day": 8,
    "end_time": "23:59:59",
    "config_start_time": "2018-01-01 00:00:00",
    "config_end_time": "2099-12-31 23:59:59",
}
ALL_GROUP_SIZES = "1,2,4"


def team_size(group_mode: int) -> int:
    return max(1, min(4, int(group_mode) + 1))


def _catalog() -> list[dict[str, object]]:
    rows = [
        {
            "MatchMode": DEFAULT_MODE[0],
            "MapID": DEFAULT_MODE[1],
            "ModeID": DEFAULT_MODE[2],
            "MapName": "TXT_ROOM_MAP_PARADISE",
            "MapStartTips": PERMANENT_TIP,
            "PlayerCountLimit": ALL_GROUP_SIZES,
        }
    ]
    return rows + [dict(row) for row in tables.rows("MapOpeningInfo")]


def opening_rows() -> list[dict[str, object]]:
    rows = _catalog()
    raw = os.environ.get("FF_OPENING_ROWS", "").strip()
    if not raw:
        return rows
    by_key = {(row["MatchMode"], row["MapID"], row["ModeID"]): row for row in rows}
    chosen = [by_key[DEFAULT_MODE]]
    for item in raw.split(";"):
        try:
            key = tuple(int(part) for part in item.strip().split(":"))
        except ValueError:
            key = ()
        if key not in by_key:
            logging.warning("FF_OPENING_ROWS: ignoring unknown entry %r", item)
        elif by_key[key] not in chosen:
            chosen.append(by_key[key])
    return chosen


def opening_info(language: str) -> bytes:
    descriptions = [
        {
            **ALWAYS_OPEN,
            "map_id": row["MapID"],
            "name": row["MapName"],
            "language": language,
            "tips": row["MapStartTips"],
            "enable": True,
            "game_mode": row["ModeID"],
            "match_mode": row["MatchMode"],
            "player_count_limit": str(row["PlayerCountLimit"]).replace(",", ";"),
            "level_visual_style": 2 if row["MapID"] == 1 else 0,
        }
        for row in opening_rows()
    ]
    return encode("GameOpeningInfoRes", {"opening_info_list": {"gameOpeningInfos": descriptions}})


def current_season(now: int | None = None) -> dict[str, object]:
    row = tables.rows("RankingSeasonInfo")[-1]
    start, end = tables.rolling_window(row["openTime"], row["endTime"], int(now or time.time()))
    return {
        "id": row["index"],
        "open_time": start,
        "end_time": end,
        "season_name": row["seasonName"],
        "starting_ranking_points": row["startingRP"],
        "map_id": str(row["MapID"]),
    }


def season_maps() -> list[int]:
    return tables.split_numbers(tables.rows("RankingSeasonInfo")[-1]["MapID"])


def pick_map(map_ids: list[int], ranked: bool) -> int:
    pool = [map_id for map_id in map_ids if map_id] or [1]
    if ranked:
        pool = [map_id for map_id in pool if map_id in season_maps()]
        pool = pool if len(pool) > 1 else season_maps()
    return random.choice(pool)


def _award(row: dict[str, object], prefix: str) -> list[dict[str, int]]:
    item_id = tables.number(row.get(f"{prefix}_ID"))
    kind = tables.number(row.get(f"{prefix}_Type"))
    count = tables.number(row.get(f"{prefix}_Count"))
    return [{"award_type": kind, "award_id": item_id, "award_num": count}] if kind and count else []


def rank_awards(rank: int) -> dict[str, list[dict[str, int]]]:
    row = tables.index("LadderAward", "Rank")[rank]
    return {
        "level_awards": _award(row, "AchieveAwardItem1") + _award(row, "AchieveAwardItem2"),
        "season_awards": _award(row, "SeasonEndAwardItem1"),
    }


def season_config() -> bytes:
    awards = [{"rank": row["Rank"], **rank_awards(row["Rank"])} for row in tables.rows("LadderAward")]
    return encode("GetCurrentOrRecentRankingSeasonConfigRes", {"season_info": current_season(), "awards": awards})
