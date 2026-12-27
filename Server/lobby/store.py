from __future__ import annotations

from functools import lru_cache
import json
import random

from . import codec, tables
from .ledger import AWARD_ITEM, Account, Ledger, LobbyError, duplicate_of

AVATAR, CLOTHES, CRATE, LOADOUT, BUNDLE, DEBRIS, COLLECTION, PET = 1, 2, 4, 5, 7, 8, 9, 13
WEAPON_SKIN = 7
OVERRIDE_PROPS, OVERRIDE_ARMORY, OVERRIDE_FRAGMENT = 5, 12, 301
FRAGMENT_SUB_TYPE = "Fragment"
FEMALE_COPY = 10000000
REASON_PURCHASE, REASON_BUNDLE = 2, 15
CURRENT_VERSION = "T_12_"
ON_SALE_SINCE, ON_SALE_UNTIL = "2018-12-01 00:00:00", "2037-12-31 23:59:59"
PRICES = json.loads((codec.ASSET_DIR / "store-prices.json").read_text(encoding="utf-8"))


def bundle_rows(item_id: int) -> tuple[dict[str, object], ...]:
    contents = tables.grouped("Bundle", "Id")
    return contents.get(item_id) or contents.get(item_id - FEMALE_COPY) or contents.get(item_id + FEMALE_COPY) or ()


def crate_rows(item_id: int) -> tuple[dict[str, object], ...]:
    return tables.grouped("StoreBoxShoot", "Id").get(item_id, ())


def skin_of(item_id: int) -> int:
    card = tables.index("LimitedCard", "Id").get(item_id)
    return tables.number(card["EffectedId"]) if card else item_id


def is_weapon_crate(item_id: int) -> bool:
    items = tables.index("Item", "Id")
    awards = [items.get(skin_of(int(row["AwardId1"])), {}) for row in crate_rows(item_id) if row["AwardType1"] == AWARD_ITEM]
    return bool(awards) and all(item.get("CollectionType") == WEAPON_SKIN for item in awards)


def exclusive_items() -> set[int]:
    found = {int(row[f"{track}AwardId"]) for row in tables.rows("EPUnlock") for track in ("FP", "EP") if tables.number(row[f"{track}AwardId"])}
    royale = json.loads((codec.ASSET_DIR / "luck-royale.json").read_text(encoding="utf-8"))
    found |= {int(prize[0]) for chest in royale["chests"].values() for prize in chest["prizes"]}
    found |= {int(row[0]) for row in royale["workshop"]}
    found |= {int(good[0]) for store in json.loads((codec.ASSET_DIR / "exchange-stores.json").read_text(encoding="utf-8")) for good in store["goods"]}
    found |= {item_id + FEMALE_COPY for item_id in found if item_id // FEMALE_COPY == 70}
    found |= {item_id - FEMALE_COPY for item_id in found if item_id // FEMALE_COPY == 71}
    return found - {int(item_id) for item_id in PRICES["items"]}


def badge_bundles() -> set[int]:
    badges = {row["EPBadge"] for row in tables.rows("EPEventSetting")}
    return {int(row["Id"]) for row in tables.rows("Bundle") if row["AwardId"] in badges}


def shelf(item: dict[str, object]) -> tuple[dict[str, int], int, bool] | None:
    item_id, kind, rarity = int(item["Id"]), item["Type"], str(max(1, tables.number(item["Rare"], 1)))
    if str(item_id) in PRICES["items"]:
        return PRICES["items"][str(item_id)], 0 if kind == LOADOUT else OVERRIDE_PROPS, False
    if kind == AVATAR:
        return PRICES["avatar"], 0, False
    if kind == PET:
        return PRICES["pet"], 0, False
    if kind == DEBRIS and FRAGMENT_SUB_TYPE in tables.item_name(item_id) and item_id // 1000 == 800000:
        return PRICES["fragment"], OVERRIDE_FRAGMENT, False
    if kind == CLOTHES:
        return PRICES["clothes"][rarity], 0, False
    if kind == BUNDLE and item_id // FEMALE_COPY == 70 and bundle_rows(item_id):
        return PRICES["bundle"][rarity], 0, False
    if kind == CRATE and crate_rows(item_id):
        return (PRICES["crate"][rarity], OVERRIDE_ARMORY, True) if is_weapon_crate(item_id) else (PRICES["crate"][rarity], 0, False)
    if kind == COLLECTION and tables.index("ItemSource", "Id").get(item_id, {}).get("Source") == "Store":
        if item["CollectionType"] == WEAPON_SKIN:
            return PRICES["weapon"][rarity], OVERRIDE_ARMORY, True
        return PRICES["collection"][rarity], 0, False
    return None


@lru_cache(maxsize=None)
def catalogue() -> dict[int, dict[str, object]]:
    hidden = {int(row["ItemID"]) for row in tables.rows("CollectionHide")} | exclusive_items() | badge_bundles() | set(PRICES["without_art"])
    found: dict[int, dict[str, object]] = {}
    for item in tables.rows("Item"):
        item_id = int(item["Id"])
        place = shelf(item) if item_id not in hidden and tables.item_name(item_id) else None
        if place is None:
            continue
        price, override, keeps_own_tab = place
        found[item_id] = {
            "store_id": item_id,
            "sort_id": len(found) + 1,
            "item_id": item_id,
            "added_time": ON_SALE_SINCE,
            "expire_time": ON_SALE_UNTIL,
            "name": tables.item_name(item_id),
            "coins_price": price.get("coins", 0),
            "gems_price": price.get("gems", 0),
            "is_new": str(item["Name"]).startswith(CURRENT_VERSION),
            "type_override": override,
            "is_original_type_remain": keeps_own_tab,
            "is_recommended": tables.number(item["Rare"]) >= 5,
            "language": "en",
        }
    return found


def discount(voucher_id: int, currency: int, item_id: int, total: int) -> int:
    row = tables.index("Voucher", "ItemID").get(voucher_id)
    if (
        row is None
        or tables.number(row["VoucherType"]) != currency
        or total < tables.number(row["Maxmount"])
        or tables.number(row.get("DeductItemID")) not in (0, item_id)
        or tables.number(row.get("DeductItemType")) not in (0, tables.index("Item", "Id")[item_id]["Type"])
    ):
        raise LobbyError("BR_INVENTORY_INVALID_STORE_PRICE")
    return min(total, tables.number(row["Deductmount"]))


class Store:

    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger

    def routes(self) -> dict[str, tuple]:
        listing = (None, "GetStoreRes", lambda account_id, _: {"store_items": list(catalogue().values())})
        return {
            "getstore": listing,
            "getstoreinfo": listing,
            "store": listing,
            "purchase": ("PurchaseReq", "PurchaseRes", self.purchase),
            "openbundle": ("OpenBundleReq", "OpenBundleRes", self.open_bundle),
            "opentreasurebox": ("OpenTreasureBoxReq", "OpenTreasureBoxRes", self.open_crate),
            "getbundle": (None, "GetBundleRes", lambda account_id, _: self.bundle_contents()),
            "gettreasurebox": (None, "GetTreasureBoxRes", lambda account_id, _: self.crate_contents()),
            "gettreasureboxpr": ("GetTreasureBoxPRReq", "GetLotteryProbabilityRes", self.crate_odds),
            "buysticker": ("BuyStickerReq", None, self.buy_sticker),
        }

    def purchase(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        row, count = catalogue().get(req["store_item_id"]), max(1, req["cnt"])
        price = row and {1: row["coins_price"], 2: row["gems_price"]}.get(req["currency_type"], 0)
        if not price:
            raise LobbyError("BR_INVENTORY_INVALID_STORE_PRICE")
        item_id = int(row["item_id"])
        with self.ledger.open(account_id) as account:
            if tables.index("Item", "Id")[item_id]["IsUnique"] and account.count(item_id):
                raise LobbyError("BR_INVENTORY_NO_LEFT_PURCHASE_TIMES")
            total = price * count
            if req["voucher_id"]:
                total -= discount(req["voucher_id"], req["currency_type"], item_id, total)
                account.take(req["voucher_id"])
            account.pay(req["currency_type"], total)
            account.add(item_id, count)
        return {
            "data": account.change_data(REASON_PURCHASE, req["trans_id"]),
            "coins": account.wallet["coins"],
            "gems": account.wallet["gems"],
        }

    @staticmethod
    def _give(account: Account, kind: int, item_id: int, count: int, row: dict[str, object], swaps: list[dict[str, int]]) -> None:
        info = tables.index("Item", "Id").get(item_id, {})
        owned = kind == AWARD_ITEM and info.get("IsUnique") and account.count(item_id)
        given = (tables.number(row["ReturnType"]), tables.number(row["ReturnId"]), tables.number(row["ReturnNum"]))
        dest = (given if given[0] else (AWARD_ITEM, *duplicate_of(item_id))) if owned else (kind, item_id, count)
        account.award(*dest)
        swaps.append({
            "origin_award_type": kind, "origin_award_id": item_id, "origin_award_num": count,
            "dest_award_type": dest[0], "dest_award_id": dest[1], "dest_award_num": dest[2],
        })

    def open_bundle(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        rows, swaps = bundle_rows(req["item_id"]), []
        if not rows:
            raise LobbyError("BR_INVENTORY_INVALID_BUNDLE")
        with self.ledger.open(account_id) as account:
            account.take(req["item_id"])
            for row in rows:
                self._give(account, int(row["AwardType"]), tables.number(row["AwardId"]), int(row["AwardNum"]), row, swaps)
        moved = [
            {"award_type": swap["origin_award_type"], "award_id": swap["origin_award_id"], "award_num": swap["origin_award_num"]}
            for swap in swaps if swap["origin_award_id"] != swap["dest_award_id"]
        ]
        data = {**account.change_data(REASON_BUNDLE), "exchangeAward": swaps}
        return {"data": data, "transfer_to_items": moved}

    def open_crate(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        rows, swaps = crate_rows(req["treasure_id"]), []
        count = max(1, req["item_cnt"])
        if not rows:
            raise LobbyError("BR_TREASURE_BOX_EMPTY_BOX")
        with self.ledger.open(account_id) as account:
            account.take(req["treasure_id"], count)
            for row in random.choices(rows, weights=[int(row["Weight"]) for row in rows], k=count):
                for slot in (1, 2, 3):
                    kind = tables.number(row[f"AwardType{slot}"])
                    if kind:
                        low = tables.number(row[f"AwardNum{slot}"], 1)
                        amount = random.randint(low, max(low, tables.number(row[f"AwardMaxNum{slot}"])))
                        self._give(account, kind, tables.number(row[f"AwardId{slot}"]), amount, row, swaps)
            left = account.count(req["treasure_id"])
        return {"awards": account.award_data(), "left_box_num": left, "exchangedAwards": swaps}

    @staticmethod
    def bundle_contents() -> dict[str, object]:
        shown = [int(item["Id"]) for item in tables.rows("Item") if item["Type"] == BUNDLE]
        return {"bundle_show": [
            {"id": item_id, "bundles": [
                {
                    "award_id": tables.number(row["AwardId"]), "award_type": int(row["AwardType"]), "award_num": int(row["AwardNum"]),
                    "is_preview": bool(tables.number(row["IsPreview"])), "preview_avatar": tables.number(row["PreviewAvatar"]),
                    "return_type": tables.number(row["ReturnType"]), "return_id": tables.number(row["ReturnId"]),
                    "return_num": tables.number(row["ReturnNum"]),
                }
                for row in bundle_rows(item_id)
            ]}
            for item_id in shown if bundle_rows(item_id)
        ]}

    @staticmethod
    def crate_contents() -> dict[str, object]:
        return {"boxes": [
            {"id": item_id, "treasure_boxes": [
                {
                    "award_id": tables.number(row["AwardId1"]), "award_type": int(row["AwardType1"]), "award_num": tables.number(row["AwardNum1"], 1),
                    "is_preview": bool(tables.number(row["IsPreview"])), "preview_avatar": tables.number(row["PreviewAvatar"]),
                    "is_big_reward": bool(tables.number(row["IsBigReward"])),
                }
                for row in rows
            ]}
            for item_id, rows in tables.grouped("StoreBoxShoot", "Id").items()
        ]}

    @staticmethod
    def crate_odds(account_id: int, req: dict[str, object]) -> dict[str, object]:
        rows = crate_rows(req["treasure_id"])
        if not rows:
            raise LobbyError("BR_TREASURE_BOX_HIDE_PROBABILITY")
        items, weights = tables.index("Item", "Id"), {}
        for row in rows:
            rarity = max(1, tables.number(items.get(row["AwardId1"], {}).get("Rare"), 1))
            weights[rarity] = weights.get(rarity, 0) + int(row["Weight"])
        total = sum(weights.values())
        return {"rare_pr": [{"rare": rarity, "probability": round(weight / total * 10000)} for rarity, weight in sorted(weights.items(), reverse=True)]}

    def buy_sticker(self, account_id: int, req: dict[str, object]) -> None:
        row = tables.index("Sticker", "Id").get(req["item_id"])
        price = tables.number(row["CoinsPrice" if req["currency_type"] == 1 else "GemsPrice"]) if row else 0
        if not price:
            raise LobbyError("BR_INVENTORY_INVALID_STORE_PRICE")
        with self.ledger.open(account_id) as account:
            if account.count(req["item_id"]):
                raise LobbyError("BR_INVENTORY_NO_LEFT_PURCHASE_TIMES")
            account.pay(req["currency_type"], price)
            account.add(req["item_id"])
