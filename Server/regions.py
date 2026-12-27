from __future__ import annotations

from lobby import tables


def standing_activities(map_id: int, room_type: int, now: float) -> list[int]:
    chosen: dict[int, dict[str, object]] = {}
    for row in tables.rows("RegionActivity"):
        if row["Region"] or row["RoomType"] != room_type or row["MapId"] not in ("", map_id):
            continue
        if not tables.timestamp(row["StartTime"]) <= now <= tables.timestamp(row["EndTime"]):
            continue
        current = chosen.get(row["Type"])
        if current is None or row["Priority"] > current["Priority"]:
            chosen[row["Type"]] = row
    return [row["Id"] for row in chosen.values()]
