from __future__ import annotations

from . import clock, mailbox, people, tables
from .guild import Guild
from .ledger import AWARD_ITEM, CURRENCY_COLUMNS, Ledger, LobbyError
from .mailbox import Mailbox
from .store import catalogue, discount

STORE = tables.rows("GiftStore")[0]
FRIEND, CLAN = 1, 2
MAX_MESSAGE = 200


class Gifts:

    def __init__(self, ledger: Ledger, mails: Mailbox, guild: Guild) -> None:
        self.ledger = ledger
        self.mails = mails
        self.guild = guild
        with ledger.store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS gift_log(
                    id INTEGER PRIMARY KEY, giver_id INTEGER, receiver_id INTEGER, item_id INTEGER, cnt INTEGER, value INTEGER, day INTEGER)"""
            )
            db.execute("CREATE TABLE IF NOT EXISTS gift_sends(id INTEGER PRIMARY KEY, giver_id INTEGER, day INTEGER)")

    def routes(self) -> dict[str, tuple]:
        return {
            "getgiftstore": (None, "GetGiftStoreRes", lambda account_id, _: self._store()),
            "getgiftstoredetails": (None, "GetGiftStoreDetailsRes", self._details),
            "sendgift": ("SendGiftReq", "SendGiftRes", self._send),
            "getgiftrankdesc": (None, "GetGiftRankDescRes", lambda account_id, _: {}),
            "getgiftrankrewardinfo": (None, "GetGiftRankRewardInfoRes", lambda account_id, _: {}),
            "getgiftrankreward": (None, "GetGiftRankRewardRes", lambda account_id, _: {}),
        }

    @staticmethod
    def _store() -> dict[str, object]:
        return {
            "store_id": STORE["StoreID"], "is_time_show": bool(STORE["IsTimeShow"]),
            "open_time": int(clock.parse(STORE["OpenTime"]).timestamp()), "close_time": int(clock.parse(STORE["CloseTime"]).timestamp()),
            "giver_level": STORE["GiverLevel"], "receiver_level": STORE["ReceiverLevel"],
            "gift_time_limited": STORE["GiftTimeLimited"], "gift_num_limited": STORE["GiftNumLimited"],
        }

    @staticmethod
    def _sent_today(db, account_id: int, now: float) -> int:
        return db.execute("SELECT COUNT(*) FROM gift_sends WHERE giver_id=? AND day=?", (account_id, clock.day_key(now))).fetchone()[0]

    def _details(self, account_id: int, _: dict[str, object]) -> dict[str, object]:
        with self.ledger.open(account_id) as account:
            sent = self._sent_today(account.db, account_id, account.now)
        shared = ("item_id", "sort_id", "coins_price", "gems_price", "type_override", "is_original_type_remain")
        return {
            "store_id": STORE["StoreID"], "send_gift_times_today": sent,
            "items": [
                {"commodity_id": item_id, "is_quick_gift_recommended": row["is_recommended"], **{name: row[name] for name in shared}}
                for item_id, row in catalogue().items()
            ],
        }

    def _send(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        item_id, count = request["commodity_id"], max(1, request["commodity_cnt"])
        row, column = catalogue().get(item_id), CURRENCY_COLUMNS.get(request["currency_type"])
        if row is None:
            raise LobbyError("BR_STORE_INVALID_GIFT_STORE_ITEM")
        if column is None or not row[f"{column}_price"]:
            raise LobbyError("BR_STORE_INVALID_GIFT_PRICE")
        receivers = list(dict.fromkeys(request["receiver_account_ids"]))
        if account_id in receivers:
            raise LobbyError("BR_STORE_CAN_NOT_SEND_SELF")
        if not 1 <= len(receivers) <= STORE["GiftNumLimited"]:
            raise LobbyError("BR_STORE_INVALID_PLAYER_COUNT")
        buddies = self._buddies(account_id, request["buddy_type"])
        with self.ledger.open(account_id) as account:
            db = account.db
            sent = self._sent_today(db, account_id, account.now)
            if sent >= STORE["GiftTimeLimited"]:
                raise LobbyError("BR_STORE_OVER_DAILY_GIFT_LIMITED")
            if self._level(db, account_id) < STORE["GiverLevel"]:
                raise LobbyError("BR_STORE_INVALID_GIVER_LEVEL")
            allowed = [receiver for receiver in receivers if receiver in buddies]
            if not allowed:
                raise LobbyError("BR_STORE_NO_BUDDY_TO_SEND")
            if any(self._level(db, receiver) < STORE["ReceiverLevel"] for receiver in allowed):
                raise LobbyError("BR_STORE_INVALID_RECEIVER_LEVEL")
            total = row[f"{column}_price"] * count * len(allowed)
            if request["voucher_id"]:
                total -= discount(request["voucher_id"], request["currency_type"], item_id, total)
                account.take(request["voucher_id"])
            account.pay(request["currency_type"], total)
            sender = {
                "sender_id": account_id, "sender_nick": people.nickname(db, account_id),
                "gift_message": request["message_content"][:MAX_MESSAGE],
            }
            award = {"award_type": AWARD_ITEM, "award_id": item_id, "award_num": count}
            for receiver in allowed:
                self.mails.send(db, receiver, mailbox.STORE_GIFT, sender=sender, awards=[award], action=mailbox.ATTACHMENT)
                db.execute(
                    "INSERT INTO gift_log(giver_id,receiver_id,item_id,cnt,value,day) VALUES(?,?,?,?,?,?)",
                    (account_id, receiver, item_id, count, total // len(allowed), clock.day_key(account.now)),
                )
            db.execute("INSERT INTO gift_sends(giver_id,day) VALUES(?,?)", (account_id, clock.day_key(account.now)))
        return {"remove_ids": [receiver for receiver in receivers if receiver not in allowed], "send_gift_times_today": sent + 1}

    def _buddies(self, account_id: int, kind: int) -> set[int]:
        if kind == FRIEND:
            return set(self.ledger.store.friend_ids(account_id))
        if kind == CLAN:
            return set(self.guild.mates(account_id))
        raise LobbyError("BR_STORE_INVALID_BUDDY_TYPE")

    @staticmethod
    def _level(db, account_id: int) -> int:
        row = db.execute("SELECT level FROM account_progress WHERE account_id=?", (account_id,)).fetchone()
        return row[0] if row else 0
