from __future__ import annotations

from . import tables
from .ledger import Account, Ledger


def play_card_active(account: Account, item_id: int) -> bool:
    card = tables.number(tables.index("Loadout", "ItemID").get(item_id, {}).get("PlayCardID"))
    return bool(card and account.count(card))


def stock(account: Account, chosen: list[int], unlimited: bool) -> list[dict[str, object]]:
    rows = [
        {"loadout_id": item_id, "loadout_num": account.count(item_id), "is_free_play": unlimited or play_card_active(account, item_id)}
        for item_id in chosen
    ]
    return [row for row in rows if row["loadout_num"] or row["is_free_play"]]


class Loadouts:

    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger

    def expend(self, account_id: int, chosen: list[int]) -> list[int]:
        with self.ledger.open(account_id) as account:
            carried = stock(account, chosen, self.ledger.store.unlock_all_items)
            for row in carried:
                if not row["is_free_play"]:
                    account.take(row["loadout_id"])
        return [row["loadout_id"] for row in carried]
