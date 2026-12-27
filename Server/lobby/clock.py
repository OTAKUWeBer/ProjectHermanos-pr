from __future__ import annotations

from datetime import datetime, timedelta

RESET_HOUR = 4
SEASON_START = datetime(2018, 12, 8)
SEASON_DAYS = 25


def game_day(now: float) -> datetime:
    return (datetime.fromtimestamp(now) - timedelta(hours=RESET_HOUR)).replace(hour=0, minute=0, second=0, microsecond=0)


def day_key(now: float) -> int:
    return int(game_day(now).strftime("%Y%m%d"))


def next_reset(now: float) -> int:
    return int((game_day(now) + timedelta(days=1, hours=RESET_HOUR)).timestamp())


def month_start(moment: datetime, offset: int = 0) -> datetime:
    index = moment.year * 12 + moment.month - 1 + offset
    return datetime(index // 12, index % 12 + 1, 1)


def parse(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def season_window(now: float) -> tuple[datetime, datetime]:
    today = game_day(now)
    first = SEASON_START.replace(year=today.year if (today.month, today.day) >= (SEASON_START.month, SEASON_START.day) else today.year - 1)
    start = first + timedelta(days=(today - first).days // SEASON_DAYS * SEASON_DAYS, hours=RESET_HOUR)
    return start, start + timedelta(days=SEASON_DAYS)
