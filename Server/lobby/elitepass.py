from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import time

from . import clock, modes, tables
from .ledger import AWARD_ITEM, Account, Ledger, LobbyError
from .progress import match_value, shown_value

ONGOING, REACHED, CLAIMED = range(3)
DAILY, ELITE, FIRE = range(3)
SINGLE_MATCH = 1
FIRST_EVENT_WITH_LOBBY_ICON = 6
FIRST_ICON_MONTH = 11


@dataclass(frozen=True)
class Season:
    key: int
    event: dict[str, object]
    start: datetime
    end: datetime

    @property
    def event_id(self) -> int:
        return int(self.event["EPEventId"])

    @property
    def badge(self) -> int:
        return int(self.event["EPBadge"])


def season_at(now: float, offset: int = 0) -> Season:
    start = clock.month_start(datetime.fromtimestamp(now), offset)
    events = [row for row in tables.rows("EPEventSetting") if int(row["EPEventId"]) >= FIRST_EVENT_WITH_LOBBY_ICON]
    event = events[(start.month - FIRST_ICON_MONTH) % len(events)]
    return Season(start.year * 100 + start.month, event, start, clock.month_start(start, 1))


def weekday(now: float) -> int:
    return clock.game_day(now).isoweekday()


def conditions(row: dict[str, object]) -> list[tuple[int, list[int], int]]:
    found = [(int(row["Condition"]), tables.split_numbers(row["SubCondition"]), int(row["TargetValue"]))]
    if tables.number(row.get("Condition2")):
        found.append((int(row["Condition2"]), [], int(row["TargetValue2"])))
    return found


def match_applies(row: dict[str, object], stats: dict[str, object]) -> bool:
    game_mode = tables.number(row["GameMode"])
    avatar = tables.number(row["RoleCondition"])
    players = tables.number(row["PlayerCount"])
    return (
        game_mode in (0, int(stats["game_mode"]))
        and avatar in (0, int(stats["avatar_id"]))
        and players in (0, modes.team_size(int(stats["group_mode"])))
    )


class ElitePass:

    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger
        with ledger.store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS elite_pass(
                    account_id INTEGER, season INTEGER, owned INTEGER NOT NULL DEFAULT 0,
                    badge_day INTEGER NOT NULL DEFAULT 0, badges_today INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(account_id, season))"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS elite_pass_rewards(
                    account_id INTEGER, season INTEGER, unlock_id INTEGER, is_ep INTEGER,
                    PRIMARY KEY(account_id, season, unlock_id, is_ep))"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS elite_pass_challenges(
                    account_id INTEGER, season INTEGER, day INTEGER, challenge_id INTEGER,
                    value1 INTEGER NOT NULL DEFAULT 0, value2 INTEGER NOT NULL DEFAULT 0, claimed INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(account_id, season, day, challenge_id))"""
            )

    def routes(self) -> dict[str, tuple]:
        return {
            "getepinfo": (None, "GetEPInfoRes", lambda account_id, _: self.info(account_id)),
            "epclaimreward": ("EPClaimRewardReq", None, self.claim_reward),
            "epclaimbadge": ("EPClaimBadgeReq", None, self.claim_badge),
            "eppurchase": ("EPPurchaseReq", None, self.purchase),
            "eppurchasebadge": ("EPPurchaseBadgeReq", None, self.purchase_badge),
            "eppreorder": ("EPPreorderReq", None, self.preorder),
            "epvideoadportal": ("EPVideoAdPortalReq", "EPVideoAdPortalRes", lambda account_id, req: {"video_url": ""}),
        }

    def _state(self, account: Account, season: Season) -> dict[str, int]:
        key = (account.account_id, season.key)
        if account.db.execute("INSERT OR IGNORE INTO elite_pass(account_id,season) VALUES(?,?)", key).rowcount:
            for item in (season.badge, int(season.event["FPChallenge"])):
                if account.count(item):
                    account.set_count(item, 0)
        return dict(account.db.execute("SELECT * FROM elite_pass WHERE account_id=? AND season=?", key).fetchone())

    def _challenges(self, season: Season, now: float) -> list[dict[str, object]]:
        today = weekday(now)
        daily = [r for r in tables.grouped("EPDailyChallenge", "EPEventId")[season.event_id] if int(r["Date"]) == today]
        return daily + list(tables.grouped("EPChallenge", "EPEventId")[season.event_id])

    @staticmethod
    def _day(row: dict[str, object], now: float) -> int:
        return clock.day_key(now) if int(row["ChallengeType"]) == DAILY else 0

    def _progress(self, account: Account, season: Season, row: dict[str, object], now: float) -> tuple[list[int], bool]:
        found = account.db.execute(
            "SELECT value1,value2,claimed FROM elite_pass_challenges WHERE account_id=? AND season=? AND day=? AND challenge_id=?",
            (account.account_id, season.key, self._day(row, now), int(row["ChallengeId"])),
        ).fetchone()
        return ([found["value1"], found["value2"]], bool(found["claimed"])) if found else ([0, 0], False)

    @staticmethod
    def _reached(row: dict[str, object], values: list[int]) -> bool:
        return all(shown_value(kind, value) >= target for (kind, _, target), value in zip(conditions(row), values))

    def info(self, account_id: int) -> dict[str, object]:
        now = time.time()
        season, upcoming = season_at(now), season_at(now, 1)
        with self.ledger.open(account_id) as account:
            state = self._state(account, season)
            booked = self._owned(account, upcoming)
            badges = account.count(season.badge)
            claimed = self._claimed(account, season)
            challenges = [self._challenge_status(account, season, row, now) for row in self._challenges(season, now)]
            fire_unlocked = account.count(int(season.event["FPChallenge"])) > 0
        opens, closes = self._preorder_window(upcoming)
        return {
            "owned_pass": bool(state["owned"]),
            "rewards": self._reward_statuses(season, badges, bool(state["owned"]), claimed),
            "challenges": challenges,
            "ep_event_id": season.event_id,
            "start_time": int(season.start.timestamp()),
            "end_time": int(season.end.timestamp()) - 1,
            "ep_badge": season.badge,
            "gold_limit_improved": int(season.event["GoldLimitImproved"]) if state["owned"] else 0,
            "fp_challenge_item": int(season.event["FPChallenge"]),
            "owned_fp_challenge": fire_unlocked,
            "purchase_badge_count_today": state["badges_today"] if state["badge_day"] == clock.day_key(now) else 0,
            "week": weekday(now),
            "daily_reset_time": clock.next_reset(now),
            "epid_preorder": upcoming.event_id if booked else 0,
            "ep_preorder_start_time": opens,
            "ep_preorder_end_time": closes,
        }

    def summary(self, account_id: int) -> dict[str, object]:
        info = self.info(account_id)
        with self.ledger.open(account_id) as account:
            badges = account.count(int(info["ep_badge"]))
        return {
            "owned_pass": info["owned_pass"],
            "ep_event_id": info["ep_event_id"],
            "start_time": info["start_time"],
            "end_time": info["end_time"],
            "ep_badge": info["ep_badge"],
            "gold_limit_improved": info["gold_limit_improved"],
            "owned_fp_challenge": info["owned_fp_challenge"],
            "badge_cnt": badges,
        }

    @staticmethod
    def _reward_statuses(season: Season, badges: int, owned: bool, claimed: set[tuple[int, int]]) -> list[dict[str, int]]:
        statuses = []
        for row in tables.grouped("EPUnlock", "EPEventId")[season.event_id]:
            unlock_id = int(row["UnlockId"])
            for is_ep in (0, 1):
                if (unlock_id, is_ep) in claimed:
                    status = CLAIMED
                elif badges >= int(row["RequireNum"]) and (owned or not is_ep):
                    status = REACHED
                else:
                    status = ONGOING
                statuses.append({"unlock_id": unlock_id, "status": status, "is_ep": is_ep})
        return statuses

    def _challenge_status(self, account: Account, season: Season, row: dict[str, object], now: float) -> dict[str, object]:
        values, claimed = self._progress(account, season, row, now)
        return {
            "challenge_id": int(row["ChallengeId"]),
            "status": CLAIMED if claimed else REACHED if self._reached(row, values) else ONGOING,
            "role_condition": [tables.number(row["RoleCondition"])] if tables.number(row["RoleCondition"]) else [],
            "count_type": int(row["CountType"]),
            "game_mode": tables.number(row["GameMode"]),
            "player_count": tables.number(row["PlayerCount"]),
            "conditions": [
                {
                    "condition_type": kind,
                    "current_value": min(target, shown_value(kind, value)),
                    "target_value": target,
                    "sub_condition": details,
                }
                for (kind, details, target), value in zip(conditions(row), values)
            ],
            "date": tables.number(row["Date"]),
        }

    @staticmethod
    def _owned(account: Account, season: Season) -> bool:
        row = account.db.execute(
            "SELECT owned FROM elite_pass WHERE account_id=? AND season=?", (account.account_id, season.key)
        ).fetchone()
        return bool(row and row["owned"])

    @staticmethod
    def _claimed(account: Account, season: Season) -> set[tuple[int, int]]:
        rows = account.db.execute(
            "SELECT unlock_id,is_ep FROM elite_pass_rewards WHERE account_id=? AND season=?", (account.account_id, season.key)
        )
        return {(row["unlock_id"], row["is_ep"]) for row in rows}

    def claim_reward(self, account_id: int, req: dict[str, object]) -> None:
        season = season_at(time.time())
        levels = {int(row["UnlockId"]): row for row in tables.grouped("EPUnlock", "EPEventId")[season.event_id]}
        with self.ledger.open(account_id) as account:
            state = self._state(account, season)
            badges = account.count(season.badge)
            claimed = self._claimed(account, season)
            for wanted in req["unlock_reward"]:
                row, is_ep = levels.get(wanted["id"]), int(bool(wanted["is_ep"]))
                if row is None or (wanted["id"], is_ep) in claimed:
                    raise LobbyError("BR_CLAN_ALREADY_CLAIMED")
                if badges < int(row["RequireNum"]) or (is_ep and not state["owned"]):
                    raise LobbyError("BR_ACTIVITY_NO_REWARDS_AVAILABLE")
                claimed.add((wanted["id"], is_ep))
                account.db.execute(
                    "INSERT INTO elite_pass_rewards(account_id,season,unlock_id,is_ep) VALUES(?,?,?,?)",
                    (account_id, season.key, wanted["id"], is_ep),
                )
                track = "EP" if is_ep else "FP"
                if tables.number(row[f"{track}AwardType"]):
                    account.award(int(row[f"{track}AwardType"]), tables.number(row[f"{track}AwardId"]), int(row[f"{track}AwardNum"]))

    def claim_badge(self, account_id: int, req: dict[str, object]) -> None:
        now = time.time()
        season = season_at(now)
        row = next((r for r in self._challenges(season, now) if int(r["ChallengeId"]) == req["challenge_id"]), None)
        if row is None:
            raise LobbyError("BR_ACTIVITY_NO_REWARDS_AVAILABLE")
        with self.ledger.open(account_id) as account:
            state = self._state(account, season)
            values, claimed = self._progress(account, season, row, now)
            kind = int(row["ChallengeType"])
            locked = (kind == ELITE and not state["owned"]) or (kind == FIRE and not account.count(int(season.event["FPChallenge"])))
            if claimed or locked or not self._reached(row, values):
                raise LobbyError("BR_ACTIVITY_NO_REWARDS_AVAILABLE")
            account.db.execute(
                "UPDATE elite_pass_challenges SET claimed=1 WHERE account_id=? AND season=? AND day=? AND challenge_id=?",
                (account_id, season.key, self._day(row, now), req["challenge_id"]),
            )
            account.award(int(row["AwardType"]), int(row["AwardId"]), int(row["AwardNum"]))

    def purchase(self, account_id: int, req: dict[str, object]) -> None:
        season = season_at(time.time())
        with self.ledger.open(account_id) as account:
            if self._state(account, season)["owned"]:
                raise LobbyError("BR_INVENTORY_NO_LEFT_PURCHASE_TIMES")
            price = tables.index("EPPrice", "EPEventId")[season.event_id]
            account.pay(int(price["CostType"]), int(price["BundleValue" if req["is_bundle"] else "CostValue"]))
            self._own(account, season)
            if req["is_bundle"]:
                account.award(AWARD_ITEM, season.badge, int(price["BundleBadge"]))

    @staticmethod
    def _own(account: Account, season: Season) -> None:
        account.db.execute(
            """INSERT INTO elite_pass(account_id,season,owned) VALUES(?,?,1)
               ON CONFLICT(account_id,season) DO UPDATE SET owned=1""",
            (account.account_id, season.key),
        )

    def purchase_badge(self, account_id: int, req: dict[str, object]) -> None:
        now = time.time()
        season, today = season_at(now), clock.day_key(now)
        count = max(1, req["count"])
        price = tables.index("EPBadgePrice", "EPEventId")[season.event_id]
        with self.ledger.open(account_id) as account:
            state = self._state(account, season)
            account.pay(int(price["CostType"]), int(price["CostValue"]) * count)
            account.award(AWARD_ITEM, season.badge, count)
            bought = count + (state["badges_today"] if state["badge_day"] == today else 0)
            account.db.execute(
                "UPDATE elite_pass SET badge_day=?,badges_today=? WHERE account_id=? AND season=?",
                (today, bought, account_id, season.key),
            )

    @staticmethod
    def _preorder_window(season: Season) -> tuple[int, int]:
        row = tables.index("EPPreorderSetting", "EPID").get(season.event_id)
        if row is None:
            return 0, 0
        begins = clock.parse(str(season.event["StartTime"]))
        return tuple(int((season.start - (begins - clock.parse(str(row[side])))).timestamp()) for side in ("StartTime", "EndTime"))

    def preorder(self, account_id: int, req: dict[str, object]) -> None:
        now = time.time()
        season = season_at(now, 1)
        opens, closes = self._preorder_window(season)
        if not opens <= now <= closes:
            raise LobbyError("BR_ACTIVITY_NO_REWARDS_AVAILABLE")
        row = tables.index("EPPreorderSetting", "EPID")[season.event_id]
        price = tables.index("EPPrice", "EPEventId")[season.event_id]
        with self.ledger.open(account_id) as account:
            if self._owned(account, season):
                raise LobbyError("BR_INVENTORY_NO_LEFT_PURCHASE_TIMES")
            account.pay(int(price["CostType"]), int(price["CostValue"]))
            self._state(account, season)
            self._own(account, season)
            account.award(int(row["ExtraAwardType1"]), int(row["ExtraAwardId1"]), int(row["ExtraAwardNum1"]))

    def _record(self, account: Account, season: Season, row: dict[str, object], gained: list[int], now: float) -> None:
        values, claimed = self._progress(account, season, row, now)
        if claimed or not any(gained):
            return
        if int(row["CountType"]) == SINGLE_MATCH:
            if self._reached(row, values):
                return
            complete = self._reached(row, gained)
            values = gained if complete or len(gained) == 1 and gained[0] > values[0] else values
        else:
            values = [old + new for old, new in zip(values, gained)]
        values = (values + [0])[:2]
        account.db.execute(
            """INSERT INTO elite_pass_challenges(account_id,season,day,challenge_id,value1,value2) VALUES(?,?,?,?,?,?)
               ON CONFLICT(account_id,season,day,challenge_id) DO UPDATE SET value1=excluded.value1,value2=excluded.value2""",
            (account.account_id, season.key, self._day(row, now), int(row["ChallengeId"]), *values),
        )

    def on_match(self, account: Account, stats: dict[str, object]) -> None:
        now = time.time()
        season = season_at(now)
        self._state(account, season)
        for row in self._challenges(season, now):
            if match_applies(row, stats):
                gained = [match_value(kind, details, stats) for kind, details, _ in conditions(row)]
                self._record(account, season, row, gained, now)

    def on_action(self, account: Account, condition: int, amount: int) -> None:
        now = time.time()
        season = season_at(now)
        self._state(account, season)
        for row in self._challenges(season, now):
            wanted = conditions(row)
            if len(wanted) == 1 and wanted[0][0] == condition:
                self._record(account, season, row, [amount], now)
