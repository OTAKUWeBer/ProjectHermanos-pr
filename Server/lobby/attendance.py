from __future__ import annotations

from datetime import datetime
import json

from . import art, clock, codec
from .guild import CLAIMED, NOT_SIGNED, SIGNED, Guild, award_desc
from .ledger import Account, Ledger, LobbyError

REWARDS = json.loads((codec.ASSET_DIR / "attendance.json").read_text(encoding="utf-8"))
DAILY, NEWBIE, VETERAN = "daily", "newbie", "veteran"
WAITING, TAKEN, READY = range(3)


class Attendance:

    def __init__(self, ledger: Ledger, guild: Guild) -> None:
        self.ledger = ledger
        self.guild = guild
        with ledger.store._connect() as db:
            db.executescript(
                """CREATE TABLE IF NOT EXISTS sign_in_logins(
                       day INTEGER, account_id INTEGER, PRIMARY KEY(day, account_id));
                   CREATE TABLE IF NOT EXISTS sign_in_rewards(
                       account_id INTEGER, track TEXT, period INTEGER, step INTEGER, day INTEGER, PRIMARY KEY(account_id, track, period, step));
                   CREATE TABLE IF NOT EXISTS sign_in_returns(account_id INTEGER PRIMARY KEY, returned_day INTEGER);"""
            )

    def routes(self) -> dict[str, tuple]:
        return {
            "getattendance": ("GetAttendanceReq", "GetAttendanceRes", self._overview),
            "getattendancelist": (None, "GetAttendanceListRes", self._opened(self._daily)),
            "getnewplayerrewardslist": (None, "GetNewPlayerRewardsListRes", self._opened(self._newbie)),
            "getveteranrewardlist": (None, "GetVeteranRewardListRes", self._opened(self._veteran)),
            "attendancesignin": (None, None, self._opened(self._sign_daily)),
            "newplayersignin": ("NewPlayerSigninReq", None, self._opened(self._sign_newbie)),
            "veteranclaimreward": ("VeteranClaimRewardReq", None, self._opened(self._claim_veteran)),
        }

    def _opened(self, handler):
        def run(account_id: int, request: dict[str, object]) -> dict[str, object] | None:
            with self.ledger.open(account_id) as account:
                self._note_login(account)
                return handler(account, request)
        return run

    @staticmethod
    def _note_login(account: Account) -> None:
        today = clock.day_key(account.now)
        previous = account.db.execute(
            "SELECT MAX(day) FROM sign_in_logins WHERE account_id=? AND day<?", (account.account_id, today)
        ).fetchone()[0]
        fresh = account.db.execute("INSERT OR IGNORE INTO sign_in_logins VALUES(?,?)", (today, account.account_id)).rowcount
        if fresh and previous:
            absence = clock.game_day(account.now) - datetime.strptime(str(previous), "%Y%m%d")
            if absence.days >= REWARDS["veteran_absence_days"]:
                account.db.execute("INSERT OR REPLACE INTO sign_in_returns VALUES(?,?)", (account.account_id, today))

    @staticmethod
    def _taken(account: Account, track: str, period: int = 0) -> dict[int, int]:
        return dict(account.db.execute(
            "SELECT step, day FROM sign_in_rewards WHERE account_id=? AND track=? AND period=?", (account.account_id, track, period)
        ).fetchall())

    @staticmethod
    def _take(account: Account, track: str, step: int, period: int = 0) -> None:
        account.db.execute(
            "INSERT INTO sign_in_rewards VALUES(?,?,?,?,?)", (account.account_id, track, period, step, clock.day_key(account.now))
        )
        account.award(*REWARDS[track][step - 1])

    def _overview(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        with self.ledger.open(account_id) as account:
            self._note_login(account)
            overview = {
                "new_player_res": self._newbie(account, {}), "attendance_res": self._daily(account, {}), "veteran_res": self._veteran(account, {}),
            }
            if request["need_clan_info"]:
                overview["clan_sign_in_info"] = self.guild.sign_in(account)
        return overview

    @staticmethod
    def _steps(track: str, taken: dict[int, int], today: int) -> list[dict[str, object]]:
        signed_today = today in taken.values()
        return [
            {
                "id": step, "awards": [award_desc(award)],
                "signed": TAKEN if step in taken else READY if step == len(taken) + 1 and not signed_today else WAITING,
            }
            for step, award in enumerate(REWARDS[track], 1)
        ]

    def _daily_period(self, account: Account) -> int:
        periods = account.db.execute(
            "SELECT period, COUNT(*), MAX(day) FROM sign_in_rewards WHERE account_id=? AND track=? GROUP BY period ORDER BY period DESC LIMIT 1",
            (account.account_id, DAILY),
        ).fetchone()
        if periods is None:
            return 1
        finished = periods[1] >= len(REWARDS[DAILY]) and periods[2] != clock.day_key(account.now)
        return periods[0] + finished

    def _daily(self, account: Account, _: dict[str, object]) -> dict[str, object]:
        today = clock.day_key(account.now)
        taken = self._taken(account, DAILY, self._daily_period(account))
        remaining = len(REWARDS[DAILY]) - len(taken)
        signed_today = today in taken.values()
        return {
            "attendance": self._steps(DAILY, taken, today),
            "end_time": clock.next_reset(account.now) + max(0, remaining - (not signed_today)) * 86400,
            "url": art.url("winterlands_banner.jpg"),
            "is_signed_today": signed_today,
        }

    def _newbie(self, account: Account, _: dict[str, object]) -> dict[str, object]:
        today, taken = clock.day_key(account.now), self._taken(account, NEWBIE)
        finished = len(taken) == len(REWARDS[NEWBIE]) and today not in taken.values()
        return {"rewards": [] if finished else self._steps(NEWBIE, taken, today)}

    def _return_state(self, account: Account) -> tuple[int, int]:
        row = account.db.execute("SELECT returned_day FROM sign_in_returns WHERE account_id=?", (account.account_id,)).fetchone()
        if row is None:
            return 0, 0
        logins = account.db.execute(
            "SELECT COUNT(*) FROM sign_in_logins WHERE account_id=? AND day>=?", (account.account_id, row[0])
        ).fetchone()[0]
        return row[0], logins

    def _veteran(self, account: Account, _: dict[str, object]) -> dict[str, object]:
        period, logins = self._return_state(account)
        taken = self._taken(account, VETERAN, period)
        if not period or len(taken) == len(REWARDS[VETERAN]):
            return {"is_veteran": False}
        return {"is_veteran": True, "rewards": [
            {
                "desc": {"id": step, "award": award_desc(award)},
                "status": CLAIMED if step in taken else SIGNED if step <= logins else NOT_SIGNED,
            }
            for step, award in enumerate(REWARDS[VETERAN], 1)
        ]}

    def _sign_daily(self, account: Account, _: dict[str, object]) -> None:
        period = self._daily_period(account)
        taken = self._taken(account, DAILY, period)
        if clock.day_key(account.now) in taken.values():
            raise LobbyError("BR_ATTENDANCE_ALREADY_GOT_REWARD_TODAY")
        self._take(account, DAILY, len(taken) + 1, period)

    def _sign_newbie(self, account: Account, request: dict[str, object]) -> None:
        taken, step = self._taken(account, NEWBIE), request["reward_id"]
        if not 1 <= step <= len(REWARDS[NEWBIE]):
            raise LobbyError("BR_ATTENDANCE_INVALID_NEW_PLAYER_REWARD_ID")
        if clock.day_key(account.now) in taken.values():
            raise LobbyError("BR_ATTENDANCE_NEW_PLAYER_REWARDS_FULL")
        if step != len(taken) + 1:
            raise LobbyError("BR_ATTENDANCE_CANNOT_GET_NEW_PLAYER_REWARD")
        self._take(account, NEWBIE, step)

    def _claim_veteran(self, account: Account, request: dict[str, object]) -> None:
        period, logins = self._return_state(account)
        step = request["reward_id"]
        if not period:
            raise LobbyError("BR_ATTENDANCE_NOT_VETERAN")
        if not 1 <= step <= len(REWARDS[VETERAN]):
            raise LobbyError("BR_ATTENDANCE_INVALID_VETERAN_REWARD_ID")
        if step > logins or step in self._taken(account, VETERAN, period):
            raise LobbyError("BR_ATTENDANCE_GET_VETERAN_REWARD_FAIL")
        self._take(account, VETERAN, step, period)
