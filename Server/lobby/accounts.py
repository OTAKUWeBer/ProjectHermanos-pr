from __future__ import annotations

import logging

from . import clock, codec, tables
from .ledger import AWARD_GEMS, Ledger, LobbyError

SPECIAL_STORE_ICON, GIFT_STORE_IOS, EXCHANGE_STORE_IOS = 3, 4, 5
LOTTERY_ODDS, CRATE_ODDS = 1, 2
OPEN_SWITCHES = (LOTTERY_ODDS, CRATE_ODDS, SPECIAL_STORE_ICON, GIFT_STORE_IOS, EXCHANGE_STORE_IOS)
MEMBERSHIPS = tables.index("RebateCard", "ID")
DAY = 86400


class Accounts:

    def __init__(self, ledger: Ledger, region: str) -> None:
        self.ledger = ledger
        self.region = region
        with ledger.store._connect() as db:
            db.executescript(
                """CREATE TABLE IF NOT EXISTS match_reports(
                       account_id INTEGER, match_id INTEGER, report BLOB, PRIMARY KEY(account_id, match_id));
                   CREATE TABLE IF NOT EXISTS hidden_ranks(account_id INTEGER PRIMARY KEY);
                   CREATE TABLE IF NOT EXISTS memberships(
                       account_id INTEGER, card_id INTEGER, expires_at INTEGER, claimed_day INTEGER NOT NULL DEFAULT 0,
                       PRIMARY KEY(account_id, card_id));"""
            )

    def routes(self) -> dict[str, tuple]:
        nothing = (None, None, lambda account_id, _: None)
        return {
            "accountmatchstats": ("GetAccountMatchStatsReq", "GetAccountMatchStatsRes", self._match_report),
            "setshowrank": ("SetShowRankReq", "SetShowRankRes", self._show_rank),
            "getallswitchs": (None, "GetAllSwitchsRes", lambda account_id, _: {
                "switchs": [{"id": switch, "is_open": True} for switch in OPEN_SWITCHES],
            }),
            "gethideavatar": (None, "GetHideAvatarRes", lambda account_id, _: {}),
            "chooseregion": (None, "ChooseRegionRes", lambda account_id, _: {"region": self.region}),
            "platformregister": (None, "PlatformRegisterRes", lambda account_id, _: {"success": True}),
            "getplatformfriends": (None, "AccountFriendRes", lambda account_id, _: {}),
            "getplatformfriendids": (None, "AccountIDSlice", lambda account_id, _: {}),
            "iappurchase": ("IAPPurchaseReq", "IAPPurchaseRes", self._buy_membership),
            "getrebatereward": ("GetRebateRewardReq", None, self._claim_membership),
            "delaccount": (None, None, self._refuse_deletion),
            "platformguestbind": (None, "PlatformGuestBindRes", lambda account_id, _: {}),
            "getdailyrankingreward": (None, "GetDailyRankingRewardRes", lambda account_id, _: {}),
            "getcardsandiapinfo": (None, "GetCardsAndIAPInfoRes", lambda account_id, _: {"cards_res": {}, "iap_info_res": {}}),
            "flipcard": nothing,
            "logout": nothing,
            "logevent": nothing,
            "friendinvite": nothing,
        }

    def save_report(self, account_id: int, match_id: int, report: bytes) -> None:
        with self.ledger.store._connect() as db:
            db.execute("INSERT OR REPLACE INTO match_reports VALUES(?,?,?)", (account_id, match_id, report))

    def _match_report(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        with self.ledger.store._connect() as db:
            row = db.execute(
                "SELECT report FROM match_reports WHERE account_id=? AND match_id=?", (account_id, request["match_id"])
            ).fetchone()
        if row is None:
            return {}
        report = codec.decode("MatchStatsRes", row["report"])
        return {"income": codec.decode("MatchIncome", report["income"]), "stats": codec.decode("MatchStats", report["match_stats"])}

    def shows_rank(self, account_id: int) -> bool:
        with self.ledger.store._connect() as db:
            return db.execute("SELECT 1 FROM hidden_ranks WHERE account_id=?", (account_id,)).fetchone() is None

    def _show_rank(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        with self.ledger.store._connect() as db:
            if request["show_rank"]:
                db.execute("DELETE FROM hidden_ranks WHERE account_id=?", (account_id,))
            else:
                db.execute("INSERT OR IGNORE INTO hidden_ranks VALUES(?)", (account_id,))
        return {"show_rank": request["show_rank"]}

    def _buy_membership(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        card = MEMBERSHIPS.get(request["rebate_card_id"])
        if card is None:
            return {}
        with self.ledger.open(account_id) as account:
            row = account.db.execute(
                "SELECT expires_at FROM memberships WHERE account_id=? AND card_id=?", (account_id, card["ID"])
            ).fetchone()
            expires_at = max(account.now, row[0] if row else 0) + card["RebateDays"] * DAY
            account.db.execute(
                """INSERT INTO memberships(account_id,card_id,expires_at) VALUES(?,?,?)
                   ON CONFLICT(account_id,card_id) DO UPDATE SET expires_at=excluded.expires_at""", (account_id, card["ID"], expires_at),
            )
            if card["FirstRebateAmount"]:
                account.award(AWARD_GEMS, 0, card["FirstRebateAmount"])
            return {"awards": account.awards}

    def _claim_membership(self, account_id: int, request: dict[str, object]) -> None:
        with self.ledger.open(account_id) as account:
            today = clock.day_key(account.now)
            for card_id in dict.fromkeys(request["rebate_card_ids"]):
                claimed = account.db.execute(
                    "UPDATE memberships SET claimed_day=? WHERE account_id=? AND card_id=? AND expires_at>? AND claimed_day!=?",
                    (today, account_id, card_id, account.now, today),
                ).rowcount
                if claimed:
                    account.award(AWARD_GEMS, 0, MEMBERSHIPS[card_id]["RebateAmount"])
            if not account.awards:
                raise LobbyError("TXT_REBATECARD_CANNOT_RECEIVE")

    @staticmethod
    def _refuse_deletion(account_id: int, _: dict[str, object]) -> None:
        logging.warning("ACCOUNT deletion requested account=%d, nothing was removed", account_id)
