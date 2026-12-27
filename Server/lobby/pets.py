from __future__ import annotations

from bisect import bisect_right
import sqlite3

from . import codec, tables
from .ledger import Account, Ledger, LobbyError

PROTOCOL_PET = 21
CMD_LEVEL_UP = 1
CURRENCY_GEMS = 2
MATCH_EXP_DIVISOR = 10
NAME_LENGTH = range(1, 13)
LEVELS = [row["ExpNormal"] for row in tables.rows("PetLevelExp")]


def level_of(exp: int) -> int:
    return bisect_right(LEVELS, exp)


def describe(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["pet_id"], "name": row["name"], "level": level_of(row["exp"]), "exp": row["exp"], "is_selected": bool(row["is_selected"]),
    }


def carried(store, account_id: int) -> dict[str, object] | None:
    with store._connect() as db:
        row = db.execute("SELECT * FROM pets WHERE account_id=? AND is_selected=1", (account_id,)).fetchone()
    return describe(row) if row else None


class Pets:

    def __init__(self, ledger: Ledger, region: str) -> None:
        self.ledger = ledger
        costs = tables.index("PetRenameCost", "Region")
        self.rename_cost = costs.get(region, costs["SG"])["DiamondCost"]
        with ledger.store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS pets(
                    account_id INTEGER, pet_id INTEGER, name TEXT NOT NULL DEFAULT '', exp INTEGER NOT NULL DEFAULT 0,
                    is_selected INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(account_id, pet_id))"""
            )

    def routes(self) -> dict[str, tuple]:
        return {
            "getpetlist": (None, "PetMsg.GetPetListRes", self._list),
            "selectpet": ("SelectPetReq", "PetMsg.GetPetListRes", self._select),
            "feedpet": ("FeedPetReq", "PetMsg.FeedPetRes", self._feed),
            "renamepet": ("RenamePetReq", "PetMsg.RenameRes", self._rename),
        }

    @staticmethod
    def owned(account: Account) -> list[dict[str, object]]:
        for row in tables.rows("Pet"):
            if account.count(row["ID"]):
                account.db.execute("INSERT OR IGNORE INTO pets(account_id,pet_id,name) VALUES(?,?,?)", (account.account_id, row["ID"], row["Name"]))
        found = account.db.execute("SELECT * FROM pets WHERE account_id=? ORDER BY pet_id", (account.account_id,)).fetchall()
        return [describe(row) for row in found if account.count(row["pet_id"])]

    def _pet(self, account: Account, pet_id: int) -> dict[str, object]:
        pet = next((pet for pet in self.owned(account) if pet["id"] == pet_id), None)
        if pet is None:
            raise LobbyError("BR_INVENTORY_NOT_ENOUGH_ITEMS")
        return pet

    def _list(self, account_id: int, _: dict[str, object]) -> dict[str, object]:
        with self.ledger.open(account_id) as account:
            return {"pets": self.owned(account)}

    def _select(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        with self.ledger.open(account_id) as account:
            self._pet(account, request["pet_id"])
            account.db.execute(
                "UPDATE pets SET is_selected=(pet_id=? AND ?) WHERE account_id=?", (request["pet_id"], request["is_selected"], account_id)
            )
            return {"pets": self.owned(account)}

    def _feed(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        count = max(1, request["food_num"])
        food = tables.index("PetFood", "Id").get(request["food_id"])
        if food is None or request["pet_id"] not in tables.split_numbers(food["Suitable"], ","):
            raise LobbyError("BR_INVENTORY_NOT_ENOUGH_ITEMS")
        with self.ledger.open(account_id) as account:
            pet = self._pet(account, request["pet_id"])
            if pet["exp"] >= LEVELS[-1]:
                raise LobbyError("T_12_O_PET_LEVELMAX")
            account.take(food["Id"], count)
            return self._grow(account, pet, food["Exp"] * count)

    def _grow(self, account: Account, pet: dict[str, object], amount: int) -> dict[str, int]:
        exp = min(LEVELS[-1], pet["exp"] + amount)
        account.db.execute("UPDATE pets SET exp=? WHERE account_id=? AND pet_id=?", (exp, account.account_id, pet["id"]))
        change = {
            "old_level": pet["level"], "new_level": level_of(exp), "old_exp": pet["exp"], "new_exp": exp, "add_exp": exp - pet["exp"],
        }
        if change["new_level"] > change["old_level"]:
            self.ledger.push(account.account_id, PROTOCOL_PET, CMD_LEVEL_UP, codec.encode("PetLevelUpNtf", {"id": pet["id"], **change}))
        return change

    def _rename(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        name = request["name"].strip()
        if len(name) not in NAME_LENGTH:
            raise LobbyError("BR_PET_INVALID_NAME_LEN")
        with self.ledger.open(account_id) as account:
            self._pet(account, request["pet_id"])
            account.pay(CURRENCY_GEMS, self.rename_cost)
            account.db.execute("UPDATE pets SET name=? WHERE account_id=? AND pet_id=?", (name, account_id, request["pet_id"]))
        return {"pet_id": request["pet_id"], "name": name}

    def on_match(self, account: Account, stats: dict[str, object]) -> None:
        pet = next((pet for pet in self.owned(account) if pet["is_selected"]), None)
        if pet is None:
            return
        change = self._grow(account, pet, int(stats["exp_gain"]) // MATCH_EXP_DIVISOR)
        stats["report"]["pet_exp_detail"] = {
            "id": pet["id"], "name": pet["name"], "level_before": change["old_level"], "level_after": change["new_level"],
            "exp_before": change["old_exp"], "exp_after": change["new_exp"],
        }
