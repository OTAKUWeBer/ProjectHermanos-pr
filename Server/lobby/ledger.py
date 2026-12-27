from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Iterator
from contextlib import contextmanager
import sqlite3
import time

from . import codec, tables

PROTOCOL_INVENTORY = 8
CMD_WALLET_UPDATE = 1
CMD_ITEMS_CHANGE = 5
AWARD_ITEM, AWARD_COINS, AWARD_GEMS, AWARD_SKILL, AWARD_EXP = range(1, 6)
CURRENCY_COLUMNS = {1: "coins", 2: "gems"}
TYPE_LIMITED_CARD = 3
TYPE_BOOST_CARD = 11
CARD_KEYS = {TYPE_LIMITED_CARD: "Id", TYPE_BOOST_CARD: "EffectedId"}
ITEM_FIELDS = ("cnt", "expire_time", "left_use_times", "history_owned_cnt", "item_status", "item_type", "item_sub_type")
LEVEL_EXP_THRESHOLDS = tuple(int(row["MinExp"]) for row in tables.rows("LevelExp"))


class LobbyError(Exception):

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


TOKEN = 800000301
TOKENS_BY_RARITY = {3: 3, 4: 10, 5: 25}


def level_for_exp(exp: int) -> int:
    return max(1, bisect_right(LEVEL_EXP_THRESHOLDS, exp))


def item_info(item_id: int) -> dict[str, object]:
    return tables.index("Item", "Id").get(item_id, {})


def duplicate_of(item_id: int) -> tuple[int, int]:
    info = item_info(item_id)
    if not info.get("IsUnique"):
        return 0, 0
    if info.get("ReturnId"):
        return int(info["ReturnId"]), tables.number(info["ReturnNum"], 1)
    return TOKEN, TOKENS_BY_RARITY.get(tables.number(info["Rare"]), 1)


def item_message(row: dict[str, int], now: int) -> dict[str, int]:
    message = {"id": row["item_id"], **{name: row[name] for name in ITEM_FIELDS}}
    if row["expire_time"]:
        message["left_expire_time"] = max(0, row["expire_time"] - now)
    return message


class Account:

    def __init__(self, db: sqlite3.Connection, account_id: int, wallet: dict[str, int]) -> None:
        self.db = db
        self.account_id = account_id
        self.wallet = wallet
        self.now = int(time.time())
        self.touched: dict[int, None] = {}
        self.gained: list[dict[str, int]] = []
        self.removed: list[dict[str, int]] = []
        self.awards: list[dict[str, int]] = []
        self.deltas = {"coins": 0, "gems": 0, "exp": 0}

    def row(self, item_id: int) -> dict[str, int]:
        found = self.db.execute(
            "SELECT * FROM inventory WHERE account_id=? AND item_id=?", (self.account_id, item_id)
        ).fetchone()
        if found is None:
            info = item_info(item_id)
            return {
                "item_id": item_id, "cnt": 0, "expire_time": 0, "left_use_times": 0, "history_owned_cnt": 0,
                "item_status": 1, "item_type": tables.number(info.get("Type")), "item_sub_type": tables.number(info.get("SubType")),
            }
        return dict(found)

    def count(self, item_id: int) -> int:
        row = self.row(item_id)
        return 0 if row["expire_time"] and row["expire_time"] <= self.now else row["cnt"]

    def _write(self, row: dict[str, int]) -> None:
        self.touched[row["item_id"]] = None
        self.db.execute(
            f"""INSERT INTO inventory(account_id,item_id,{",".join(ITEM_FIELDS)}) VALUES(?,?,{",".join("?" * len(ITEM_FIELDS))})
                ON CONFLICT(account_id,item_id) DO UPDATE SET {",".join(f"{name}=excluded.{name}" for name in ITEM_FIELDS)}""",
            (self.account_id, row["item_id"], *(row[name] for name in ITEM_FIELDS)),
        )

    def set_count(self, item_id: int, count: int) -> None:
        row = self.row(item_id)
        row["cnt"] = count
        self._write(row)

    def add(self, item_id: int, count: int = 1) -> None:
        info = item_info(item_id)
        card = tables.index("LimitedCard", CARD_KEYS[info["Type"]]).get(item_id) if info.get("Type") in CARD_KEYS else None
        if card is not None and tables.number(card["EffectedId"]):
            self._lend(card, count)
            return
        if info.get("IsUnique") and self.count(item_id) and not self.row(item_id)["expire_time"]:
            self.add(*duplicate_of(item_id))
            return
        row = self.row(item_id)
        row["cnt"] = 1 if info.get("IsUnique") else row["cnt"] + count
        row["expire_time"] = 0
        row["history_owned_cnt"] += count
        self._write(row)
        self.gained.append({**item_message(row, self.now), "cnt": count})

    def _lend(self, card: dict[str, object], count: int) -> None:
        row = self.row(int(card["EffectedId"]))
        info = item_info(row["item_id"])
        if row["cnt"] and not row["expire_time"] and info.get("IsUnique") and info["Type"] != TYPE_BOOST_CARD:
            return
        minutes = tables.number(card["ExpireMins"])
        uses = tables.number(card["LeftUseTimes"])
        row["cnt"] = max(1, row["cnt"])
        if minutes:
            row["expire_time"] = max(self.now, row["expire_time"]) + minutes * 60 * count
        row["left_use_times"] += uses * count
        self._write(row)
        self.gained.append(item_message(row, self.now))

    def take(self, item_id: int, count: int = 1, error: str = "BR_INVENTORY_NOT_ENOUGH_ITEMS") -> None:
        row = self.row(item_id)
        if self.count(item_id) < count:
            raise LobbyError(error)
        row["cnt"] -= count
        self._write(row)
        self.removed.append({**item_message(row, self.now), "cnt": count})

    def earn(self, column: str, amount: int) -> None:
        self.wallet[column] += amount
        self.deltas[column] += amount
        self.db.execute(f"UPDATE wallet SET {column}=? WHERE account_id=?", (self.wallet[column], self.account_id))

    def pay(self, currency: int, amount: int) -> None:
        column = CURRENCY_COLUMNS.get(currency)
        if column is None or amount < 0:
            raise LobbyError("BR_STORE_INVALID_CURRENCY_TYPE")
        if self.wallet[column] < amount:
            raise LobbyError("BR_INVENTORY_NOT_ENOUGH_COINS" if column == "coins" else "BR_INVENTORY_NOT_ENOUGH_GEMS")
        self.earn(column, -amount)

    def award(self, award_type: int, award_id: int, count: int) -> None:
        self.awards.append({"award_type": award_type, "award_id": award_id, "award_num": count})
        if award_type == AWARD_ITEM:
            self.add(award_id, count)
        elif award_type == AWARD_COINS:
            self.earn("coins", count)
        elif award_type == AWARD_GEMS:
            self.earn("gems", count)
        elif award_type == AWARD_EXP:
            self._gain_exp(count)

    def _gain_exp(self, amount: int) -> None:
        exp = int(self.db.execute("SELECT exp FROM account_progress WHERE account_id=?", (self.account_id,)).fetchone()[0]) + amount
        self.db.execute(
            "UPDATE account_progress SET exp=?, level=MAX(level,?) WHERE account_id=?", (exp, level_for_exp(exp), self.account_id)
        )
        self.deltas["exp"] += amount

    def award_data(self) -> dict[str, object]:
        return {
            "items": self.gained,
            "coins": max(0, self.deltas["coins"]),
            "gems": max(0, self.deltas["gems"]),
            "exps": self.deltas["exp"],
        }

    def change_data(self, reason: int = 0, trans_id: int = 0) -> dict[str, object]:
        return {
            "trans_id": trans_id,
            "add_item_list": self.gained,
            "del_item_list": self.removed,
            "coins_delta": self.deltas["coins"],
            "gems_delta": self.deltas["gems"],
            "reason": reason,
        }


class Ledger:

    def __init__(self, store, push: Callable[[int, int, int, bytes], bool]) -> None:
        self.store = store
        self.push = push

    @contextmanager
    def open(self, account_id: int) -> Iterator[Account]:
        with self.store.lock, self.store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            wallet = dict(self.store._ensure_account(db, account_id))
            account = Account(db, account_id, wallet)
            yield account
            changed = [item_message(account.row(item_id), account.now) for item_id in account.touched]
        if changed:
            self.push(account_id, PROTOCOL_INVENTORY, CMD_ITEMS_CHANGE, codec.encode("InventoryChangeMessage", {"items": changed}))
        if account.deltas["coins"] or account.deltas["gems"]:
            self.push(
                account_id, PROTOCOL_INVENTORY, CMD_WALLET_UPDATE,
                codec.encode("InventoryWalletUpdateNtf", {"coins": account.wallet["coins"], "gems": account.wallet["gems"]}),
            )
