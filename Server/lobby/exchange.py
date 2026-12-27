from __future__ import annotations

from datetime import datetime
import json
import time

from . import clock, codec, tables
from .ledger import Ledger, LobbyError

STORES = {row["store_id"]: row for row in json.loads((codec.ASSET_DIR / "exchange-stores.json").read_text(encoding="utf-8"))}
REASON_EXCHANGE = 32
STAMP = "%Y-%m-%d %H:%M:%S"


def goods(store: dict[str, object]) -> dict[int, list[int]]:
    return {store["store_id"] * 1000 + order: row for order, row in enumerate(store["goods"], 1)}


def window(store: dict[str, object], now: float) -> tuple[datetime, datetime]:
    return clock.season_window(now) if store["seasonal"] else (datetime(2018, 12, 1), datetime(2037, 12, 31))


def period(store: dict[str, object], now: float) -> int:
    return int(window(store, now)[0].strftime("%Y%m%d"))


class ExchangeStores:

    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger
        with ledger.store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS exchange_purchases(
                    account_id INTEGER, period INTEGER, commodity_id INTEGER, bought INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(account_id, period, commodity_id))"""
            )

    def routes(self) -> dict[str, tuple]:
        return {
            "getexchangestore": (None, "GetExchangeStoreRes", lambda account_id, _: self.listing(account_id)),
            "exchangestorepurchase": ("ExchangeStorePurchaseReq", "ExchangeStorePurchaseRes", self.purchase),
        }

    def _bought(self, db, account_id: int, since: int) -> dict[int, int]:
        rows = db.execute("SELECT commodity_id,bought FROM exchange_purchases WHERE account_id=? AND period=?", (account_id, since))
        return {row["commodity_id"]: row["bought"] for row in rows}

    def listing(self, account_id: int) -> dict[str, object]:
        now = time.time()
        with self.ledger.open(account_id) as account:
            return {"exchangeStores": [
                self._describe(store, now, self._bought(account.db, account_id, period(store, now))) for store in STORES.values()
            ]}

    @staticmethod
    def _describe(store: dict[str, object], now: float, bought: dict[int, int]) -> dict[str, object]:
        opens, closes = window(store, now)
        desc = {
            "store_id": store["store_id"],
            "store_name": store["name"],
            "open_time": opens.strftime(STAMP),
            "close_time": closes.strftime(STAMP),
            "open_time_stamp": int(opens.timestamp()),
            "close_time_stamp": int(closes.timestamp()) - 1,
            "is_show_time": store["seasonal"],
        }
        items = [
            {
                "store_id": store["store_id"],
                "commodity_id": commodity_id,
                "sort_id": order,
                "name": tables.item_name(item),
                "item_id": item,
                "currency_id": currency,
                "currency_name": tables.item_name(currency),
                "currency_price": price,
                "limited_purchase_times": limit,
                "purchase_times": bought.get(commodity_id, 0),
                "language": "en",
                "added_time": desc["open_time"],
                "expire_time": desc["close_time"],
            }
            for order, (commodity_id, (item, currency, price, limit)) in enumerate(goods(store).items(), 1)
        ]
        return {"exchange_store_desc": desc, "exchange_store_items": items}

    def purchase(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        store, count = STORES.get(req["store_id"]), max(1, req["cnt"])
        row = goods(store).get(req["commodity_id"]) if store else None
        if row is None:
            raise LobbyError("BR_INVENTORY_INVALID_STORE_PRICE")
        item, currency, price, limit = row
        since = period(store, time.time())
        with self.ledger.open(account_id) as account:
            bought = self._bought(account.db, account_id, since).get(req["commodity_id"], 0) + count
            if limit and bought > limit:
                raise LobbyError("BR_LOTTERY_EXCHANGE_OVER_PURCHASE_LIMITED")
            account.take(currency, price * count)
            account.add(item, count)
            account.db.execute(
                """INSERT INTO exchange_purchases(account_id,period,commodity_id,bought) VALUES(?,?,?,?)
                   ON CONFLICT(account_id,period,commodity_id) DO UPDATE SET bought=excluded.bought""",
                (account_id, since, req["commodity_id"], bought),
            )
        return {"data": account.change_data(REASON_EXCHANGE, req["trans_id"]), "purchase_times": bought}
