from __future__ import annotations

from datetime import datetime, timedelta
import json
import time

from . import art, clock, codec, elitepass, tables
from .ledger import Account, Ledger, LobbyError
from .progress import match_value

STATE_RECEIVED, STATE_FINISHED, STATE_AWARDED = range(3)
PROTOCOL_ACTIVITY = 10
CMD_ACTIVITY_UPDATE = 1
GO_MALL, GO_ACTIVITY, GO_GACHA, GO_ELITE_PASS = 3, 7, 15, 114
AD_LOBBY_ACTIVITY, AD_LOBBY = 10, 11
PASS_THEMES = {6: "8bit", 7: "steampunk", 8: "bio"}
WINTERLANDS = json.loads((codec.ASSET_DIR / "winterlands.json").read_text(encoding="utf-8"))
ACTIVITIES = {row["id"]: row for row in WINTERLANDS["activities"]}
GROUPS = {row["id"]: row for row in WINTERLANDS["groups"]}

def candy_rows(now: float) -> list[dict[str, object]]:
    start, _ = clock.season_window(now)
    moment = clock.SEASON_START + timedelta(hours=clock.RESET_HOUR) + (datetime.fromtimestamp(now) - start)
    return [
        row for row in tables.rows("TreasureTable") if clock.parse(str(row["StartTime"])) <= moment <= clock.parse(str(row["EndTime"]))
    ]


class Events:

    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger
        with ledger.store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS event_progress(
                    account_id INTEGER, period INTEGER, activity_id INTEGER, value INTEGER NOT NULL DEFAULT 0,
                    claimed INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(account_id, period, activity_id))"""
            )

    def routes(self) -> dict[str, tuple]:
        return {
            "getactivitydesc": (None, "ActivityMsg.GetActivityDescRes", lambda account_id, _: self.descriptions()),
            "getactivityrewards": ("GetActivityRewardsReq", "ActivityMsg.GetRewardsRes", self.claim),
            "activitytrigger": (None, None, lambda account_id, _: self.push_progress(account_id)),
        }

    @staticmethod
    def _period(activity: dict[str, object], now: float) -> int:
        return clock.day_key(now) if activity["daily"] else int(clock.season_window(now)[0].strftime("%Y%m%d"))

    def descriptions(self) -> dict[str, object]:
        now = time.time()
        start, end = clock.season_window(now)
        window = {
            "start_time": int(start.timestamp()),
            "end_time": int(end.timestamp()) - 1,
            "show_time": int(start.timestamp()),
            "original_start_time": f"{start:%Y-%m-%d %H:%M:%S}",
            "original_end_time": f"{end:%Y-%m-%d %H:%M:%S}",
        }
        found = []
        for order, activity in enumerate(ACTIVITIES.values(), 1):
            group = GROUPS[activity["group"]]
            found.append({
                "group_id": group["id"],
                "activity_id": activity["id"],
                "act_title": WINTERLANDS["title"],
                "act_text": WINTERLANDS["description"],
                "award_context": activity["title"],
                "image_url": art.url(group["image"]),
                "image_url_for_lobby": art.url(group["lobby_image"]),
                "sort_id": order,
                "is_process_show": 1,
                "cdt_value": activity["target"],
                "awards": [{"award_type": kind, "award_id": item, "award_num": count} for kind, item, count in activity["awards"]],
                "table_type": group["tab"],
                **window,
            })
        festival = {"event_id": 201, "table_type": 2, "language": "en", "event_title": WINTERLANDS["title"], "go_pos": GO_MALL}
        return {"activity_descs": found, "activity_festivals": [festival]}

    def _states(self, account: Account, now: float) -> list[dict[str, int]]:
        states = []
        for activity in ACTIVITIES.values():
            value, claimed = self._progress(account, activity, now)
            state = STATE_AWARDED if claimed else STATE_FINISHED if value >= activity["target"] else STATE_RECEIVED
            states.append({"id": activity["id"], "data": min(value, activity["target"]), "state": state})
        return states

    def progress(self, account_id: int) -> dict[str, object]:
        with self.ledger.open(account_id) as account:
            return {"activitys": self._states(account, time.time())}

    def push_progress(self, account_id: int) -> None:
        self.ledger.push(
            account_id, PROTOCOL_ACTIVITY, CMD_ACTIVITY_UPDATE, codec.encode("ActivityUpdateNtf", self.progress(account_id))
        )

    def _progress(self, account: Account, activity: dict[str, object], now: float) -> tuple[int, bool]:
        row = account.db.execute(
            "SELECT value,claimed FROM event_progress WHERE account_id=? AND period=? AND activity_id=?",
            (account.account_id, self._period(activity, now), activity["id"]),
        ).fetchone()
        return (row["value"], bool(row["claimed"])) if row else (0, False)

    def claim(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        now = time.time()
        with self.ledger.open(account_id) as account:
            for activity_id in req["activity_ids"]:
                activity = ACTIVITIES.get(activity_id)
                value, claimed = self._progress(account, activity, now) if activity else (0, True)
                if claimed or value < activity["target"]:
                    raise LobbyError("BR_ACTIVITY_NO_REWARDS_AVAILABLE")
                account.db.execute(
                    "UPDATE event_progress SET claimed=1 WHERE account_id=? AND period=? AND activity_id=?",
                    (account_id, self._period(activity, now), activity_id),
                )
                for kind, item, count in activity["awards"]:
                    account.award(kind, item, count)
        return {"awards": account.award_data()}

    def on_match(self, account: Account, stats: dict[str, object]) -> None:
        now = time.time()
        for activity in ACTIVITIES.values():
            self._advance(account, activity["id"], self._period(activity, now), match_value(activity["condition"], activity["details"], stats))
        for row in candy_rows(now):
            today = clock.day_key(now)
            found = account.db.execute(
                "SELECT value FROM event_progress WHERE account_id=? AND period=? AND activity_id=?",
                (account.account_id, today, int(row["ID"])),
            ).fetchone()
            count = min(int(row["Quantity"]), int(row["DailyQuantity"]) - (found["value"] if found else 0))
            if count > 0:
                self._advance(account, int(row["ID"]), today, count)
                account.add(int(row["ItemID"]), count)

    @staticmethod
    def _advance(account: Account, activity_id: int, period: int, amount: int) -> None:
        if amount:
            account.db.execute(
                """INSERT INTO event_progress(account_id,period,activity_id,value) VALUES(?,?,?,?)
                   ON CONFLICT(account_id,period,activity_id) DO UPDATE SET value=value+excluded.value""",
                (account.account_id, period, activity_id, amount),
            )


def pass_theme(season: elitepass.Season) -> str:
    return PASS_THEMES[season.event_id]


def announcements(region: str) -> dict[str, object]:
    now = time.time()
    start, end = clock.season_window(now)
    season = elitepass.season_at(now)
    entries = [
        (WINTERLANDS["title"], "winterlands_banner.jpg", "winterlands_lobby.jpg", WINTERLANDS["description"], start, end),
        ("Elite Pass", f"elite_pass_{pass_theme(season)}_lobby.jpg", f"elite_pass_{pass_theme(season)}_lobby.jpg", "", season.start, season.end),
    ]
    return {"announcements": [
        {
            "language": "en", "order_in_this_language": order, "id": order, "title": title, "desc": text, "region": region,
            "image_url": art.url(image), "image_url_for_lobby": art.url(lobby_image),
            "start_time": int(opens.timestamp()), "end_time": int(closes.timestamp()) - 1,
        }
        for order, (title, image, lobby_image, text, opens, closes) in enumerate(entries, 1)
    ]}


def splash_banners(region: str) -> dict[str, object]:
    now = time.time()
    start, end = clock.season_window(now)
    season = elitepass.season_at(now)
    entries = [
        (WINTERLANDS["title"], "winterlands_splash.jpg", GO_ACTIVITY, start, end),
        ("Elite Pass", f"elite_pass_{pass_theme(season)}_splash.jpg", GO_ELITE_PASS, season.start, season.end),
    ]
    return {"splashBanners": [
        {
            "region": region, "language": "en", "id": order, "name": name, "sort_id": order, "image_url": art.url(image),
            "gos_pos": target, "start_time": int(opens.timestamp()), "end_time": int(closes.timestamp()) - 1,
        }
        for order, (name, image, target, opens, closes) in enumerate(entries, 1)
    ]}


def lobby_adverts() -> list[dict[str, object]]:
    theme = pass_theme(elitepass.season_at(time.time()))
    return [
        {"id": 301, "type": AD_LOBBY_ACTIVITY, "image": "royale_mini.jpg", "go_pos": GO_GACHA},
        {"id": 302, "type": AD_LOBBY_ACTIVITY, "image": "winterlands_mini.jpg", "go_pos": GO_ACTIVITY},
        {"id": 303, "type": AD_LOBBY, "image": f"elite_pass_{theme}_lobby.jpg", "go_pos": GO_ELITE_PASS},
        {"id": 304, "type": AD_LOBBY, "image": "winterlands_lobby.jpg", "go_pos": GO_ACTIVITY},
    ]
