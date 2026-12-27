from __future__ import annotations

from datetime import timedelta
from functools import lru_cache
import json
import logging
import random

import tally

from . import clock, codec, tables
from .elitepass import ElitePass
from .ledger import AWARD_ITEM, Account, Ledger, LobbyError, duplicate_of

CONFIG = json.loads((codec.ASSET_DIR / "luck-royale.json").read_text(encoding="utf-8"))
SPIN_ONCE, SPIN_MULTI = 1, 2
WHEEL, WHEEL_SLOTS = 1, 12
REASON_LOTTERY = 27
NAVIGATION_GACHA = 15
OPEN_UNTIL = "2037-12-31 23:59:59"
WHEEL_COUNTERS = {808000001: 1, 808000003: 2}
WORKSHOP_NAME = "T_12_Z_INCUBATIOR_TITLE"
RECENT_WINS = 20
FLAGS = ("extra_reward_switch", "first_reward_switch", "drop_probability_switch", "open_priority_switch")


@lru_cache(maxsize=None)
def chests() -> dict[int, dict[str, object]]:
    found = {}
    for rule in tables.rows("ChestType"):
        chest = {
            **{name: value if isinstance(value, str) and value else tables.number(value) for name, value in rule.items()},
            **CONFIG["chests"][str(rule["chest_id"])],
        }
        chest["prizes"] = [
            {"item_id": item, "count": count, "weight": weight, "grand": grand} for item, count, weight, grand in chest["prizes"]
        ]
        if chest["type"] == WHEEL and len(chest["prizes"]) != WHEEL_SLOTS:
            raise ValueError(f"luck-royale.json: wheel {rule['chest_id']} needs exactly {WHEEL_SLOTS} prizes")
        found[int(rule["chest_id"])] = chest
    return found


def rarity(item_id: int) -> int:
    return tables.number(tables.index("Item", "Id").get(item_id, {}).get("Rare"))


def item_award(item_id: int, count: int) -> dict[str, int]:
    return {"award_type": AWARD_ITEM, "award_id": item_id, "award_num": count, "award_level": rarity(item_id)}


def stamp(text: str) -> int:
    return int(clock.parse(text).timestamp())


def week_of(now: float) -> int:
    today = clock.game_day(now)
    return int((today - timedelta(days=today.weekday())).strftime("%Y%m%d"))


class LuckRoyale:

    def __init__(self, ledger: Ledger, elite_pass: ElitePass) -> None:
        self.ledger = ledger
        self.elite_pass = elite_pass
        chests()
        with ledger.store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS royale_state(
                    account_id INTEGER, chest_id INTEGER, week INTEGER NOT NULL, spins INTEGER NOT NULL DEFAULT 0,
                    claimed TEXT NOT NULL DEFAULT '[]', next_free INTEGER NOT NULL DEFAULT 0,
                    luck INTEGER NOT NULL DEFAULT 0, opening INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(account_id, chest_id))"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS royale_workshop(
                    account_id INTEGER, item_id INTEGER, crafted INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(account_id, item_id))"""
            )

    def routes(self) -> dict[str, tuple]:
        spin = ("LotteryReq", "AccountLotteryRes", self.spin)
        odds = ("GetLotteryProbabilityReq", "GetLotteryProbabilityRes", self.odds)
        return {
            "getgachadesc": (None, "GetGachaDescRes", lambda account_id, _: self.describe()),
            "getgachainfo": (None, "GetGachaInfoRes", lambda account_id, _: self.info(account_id)),
            "getgachaprobability": odds,
            "getlotteryprobability": odds,
            "purchasegacha": spin,
            "accountlottery": spin,
            "lottery": spin,
            "exchangegachaextrareward": ("LotteryExtraRewardReq", "ExchangeGachaExtraRewardRes", self.claim_weekly),
            "getgachaspecialexchangedesc": (None, "GetGachaSpecialExchangeDescRes", lambda account_id, _: self.workshop(account_id)),
            "dogachaspecialexchange": ("DoGachaSpecialExchangeReq", "DoGachaSpecialExchangeRes", self.craft),
        }

    @staticmethod
    def _chest(chest_id: int) -> dict[str, object]:
        if chest_id not in chests():
            raise LobbyError("BR_LOTTERY_ID_NOT_FOUND")
        return chests()[chest_id]

    @staticmethod
    def _rules(chest: dict[str, object]) -> dict[str, object]:
        copied = (
            "chest_id", "chest_sub_id", "type", "color_id", "priority", "start_time", "chest_name", "first_reward_max", "second_level_count",
            "third_level_count", "chest_model_id", "chest_model_id2", "chest_model_id3", "show_model_male", "show_model_female",
            "chest_activity", "forge_tab_id",
        )
        flags = {name: bool(chest[name]) for name in FLAGS}
        return {
            **{name: chest[name] for name in copied},
            "extra_reward": flags.pop("extra_reward_switch"),
            **flags,
            "extra_reward_reset_day": [chest["extra_reward_reset_day"]],
            "rare_item_max": chest["Rare_item_max"],
            "end_time": OPEN_UNTIL,
            "start_time_stamp": stamp(chest["start_time"]),
            "end_time_stamp": stamp(OPEN_UNTIL),
            "coin_type": chest["currency"],
            "exchange_itemid": chest["voucher"],
            "free_type": int(bool(chest["free_hours"])),
            "once_num": chest["spins"][0], "ten_num": chest["spins"][1],
            "once_price": chest["prices"][0], "ten_price": chest["prices"][1],
            "exchange_once_num": chest["spins"][0], "exchange_ten_num": chest["spins"][1],
        }

    def describe(self) -> dict[str, object]:
        return {"gacha_desc_list": [
            {
                "chest_id": chest["chest_id"],
                "chest_type": self._rules(chest),
                "item_list": [
                    {
                        "item_id": prize["item_id"], "item_num": prize["count"], "item_type": AWARD_ITEM, "is_show": True,
                        "repeated_item_id": duplicate_of(prize["item_id"])[0], "repeated_item_num": duplicate_of(prize["item_id"])[1],
                        "reward_level": rarity(prize["item_id"]), "turntable_props_type": WHEEL_COUNTERS.get(prize["item_id"], 0),
                    }
                    for prize in chest["prizes"]
                ],
                "extra_rewards": [
                    {
                        "chest_id": chest["chest_id"], "chest_sub_id": chest["chest_sub_id"], "cdt_type": 1, "cdt_value": spins,
                        "reward_list": [item_award(*reward) for reward in rewards],
                    }
                    for spins, rewards in chest["weekly"]
                ],
            }
            for chest in sorted(chests().values(), key=lambda chest: -chest["priority"])
        ]}

    @staticmethod
    def _state(account: Account, chest: dict[str, object]) -> dict[str, object]:
        chest_id, week = chest["chest_id"], week_of(account.now)
        row = account.db.execute("SELECT * FROM royale_state WHERE account_id=? AND chest_id=?", (account.account_id, chest_id)).fetchone()
        if row is None:
            opening = random.randint(chest["first_reward_min"], chest["first_reward_max"]) if chest["first_reward_switch"] else 0
            state = {"week": week, "spins": 0, "claimed": [], "next_free": 0, "luck": 0, "opening": opening}
        else:
            state = {**dict(row), "claimed": json.loads(row["claimed"])}
            if state["week"] != week:
                state.update(week=week, spins=0, claimed=[])
        return state

    @staticmethod
    def _save(account: Account, chest_id: int, state: dict[str, object]) -> None:
        account.db.execute(
            "INSERT OR REPLACE INTO royale_state(account_id,chest_id,week,spins,claimed,next_free,luck,opening) VALUES(?,?,?,?,?,?,?,?)",
            (
                account.account_id, chest_id, state["week"], state["spins"], json.dumps(state["claimed"]), state["next_free"],
                state["luck"], state["opening"],
            ),
        )

    def info(self, account_id: int) -> dict[str, object]:
        shown = []
        with self.ledger.open(account_id) as account:
            for chest in chests().values():
                state = self._state(account, chest)
                self._save(account, chest["chest_id"], state)
                shown.append({
                    "chest_id": chest["chest_id"], "lottery_count_weekly": state["spins"], "exchanged_reward_list": state["claimed"],
                    "next_free_time": state["next_free"], "not_got_num": state["luck"], "first_draw_reward_num": state["opening"],
                })
        return {"gacha_info_list": shown}

    def odds(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        weights: dict[int, float] = {}
        for prize in self._chest(req["chest_id"])["prizes"]:
            level = rarity(prize["item_id"])
            weights[level] = weights.get(level, 0) + prize["weight"]
        total = sum(weights.values())
        return {"rare_pr": [
            {"rare": level, "probability": round(weight / total * CONFIG["probability_scale"])}
            for level, weight in sorted(weights.items(), reverse=True)
        ]}

    @staticmethod
    def _draw(chest: dict[str, object], state: dict[str, object]) -> dict[str, object]:
        prizes, luck = chest["prizes"], state["luck"] + 1
        grand = [prize for prize in prizes if prize["grand"]]
        boost = 1
        if chest["third_level_count"] and luck > chest["third_level_count"]:
            boost = CONFIG["luck"]["third_level"]
        elif chest["second_level_count"] and luck > chest["second_level_count"]:
            boost = CONFIG["luck"]["second_level"]
        if chest["Rare_item_max"] and luck >= chest["Rare_item_max"]:
            pool = grand
        elif state["opening"] == 1:
            pool = [prize for prize in prizes if not prize["grand"] and duplicate_of(prize["item_id"])[0] and rarity(prize["item_id"]) >= 4]
        elif luck < chest["Rare_item_min"]:
            pool = [prize for prize in prizes if not prize["grand"]]
        else:
            pool = prizes
        won = random.choices(pool, weights=[prize["weight"] * (boost if prize["grand"] else 1) for prize in pool])[0]
        state["luck"] = 0 if won["grand"] else luck
        state["opening"] = max(0, state["opening"] - 1)
        return won

    @staticmethod
    def _deliver(account: Account, prize: dict[str, object]) -> dict[str, int]:
        item_id, count = prize["item_id"], prize["count"]
        swap_id, swap_count = duplicate_of(item_id)
        dest = (swap_id, swap_count) if swap_id and account.count(item_id) else (item_id, count)
        account.add(*dest)
        return {
            "origin_award_type": AWARD_ITEM, "origin_award_id": item_id, "origin_award_num": count,
            "dest_award_type": AWARD_ITEM, "dest_award_id": dest[0], "dest_award_num": dest[1],
        }

    @staticmethod
    def _charge(account: Account, chest: dict[str, object], state: dict[str, object], multi: bool) -> str:
        spins, price = chest["spins"][multi], chest["prices"][multi]
        if not multi and chest["free_hours"] and account.now >= state["next_free"]:
            state["next_free"] = account.now + chest["free_hours"] * 3600
            return "free"
        if account.count(chest["voucher"]) >= spins:
            account.take(chest["voucher"], spins)
            return "voucher"
        if account.wallet["coins" if chest["currency"] == 1 else "gems"] < price:
            raise LobbyError("BR_LOTTERY_NOT_ENOUGH_MONEY")
        account.pay(chest["currency"], price)
        return "money"

    def spin(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        chest = self._chest(req["chest_id"])
        if req["gacha_type"] not in (SPIN_ONCE, SPIN_MULTI):
            raise LobbyError("BR_LOTTERY_INVALID_LOTTERY_TYPE")
        multi = req["gacha_type"] == SPIN_MULTI
        with self.ledger.open(account_id) as account:
            state = self._state(account, chest)
            paid = self._charge(account, chest, state, multi)
            won = [self._draw(chest, state) for _ in range(chest["spins"][multi])]
            bonus = [self._draw(chest, state)] if multi and chest["extra_reward_switch"] else []
            goods, extra = [self._deliver(account, prize) for prize in won], [self._deliver(account, prize) for prize in bonus]
            state["spins"] += len(won)
            self._save(account, chest["chest_id"], state)
            account.db.execute(
                "INSERT INTO lottery_draws(account_id,chest_id,draw_count,cost_gems,reward_ids_json,created_at) VALUES(?,?,?,?,?,?)",
                (
                    account_id, chest["chest_id"], len(won) + len(bonus), -account.deltas["gems"],
                    json.dumps([prize["item_id"] for prize in won + bonus]), account.now,
                ),
            )
            self.elite_pass.on_action(account, tally.LOTTERY, len(won))
            left = account.count(chest["voucher"])
        logging.info("Luck Royale account=%d chest=%d paid=%s won=%s", account_id, chest["chest_id"], paid, [prize["item_id"] for prize in won + bonus])
        return {
            "lottery_goods": goods, "extra_one_goods": extra, "lottery_count_weekly": state["spins"], "next_free_time": state["next_free"],
            "not_got_num": state["luck"], "first_draw_reward_num": state["opening"], "exchange_item_num": left,
            "has_big_reward": any(prize["grand"] for prize in won + bonus),
        }

    def claim_weekly(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        chest = self._chest(req["chest_id"])
        rewards = dict((spins, rewards) for spins, rewards in chest["weekly"]).get(req["condition_num"])
        with self.ledger.open(account_id) as account:
            state = self._state(account, chest)
            if rewards is None or state["spins"] < req["condition_num"]:
                raise LobbyError("BR_LOTTERY_ER_INVALID_CONDITION_NUM")
            if req["condition_num"] in state["claimed"]:
                raise LobbyError("BR_LOTTERY_ER_ALREADY_GOT_THIS_WEEK")
            for item_id, count in rewards:
                account.add(item_id, count)
            state["claimed"].append(req["condition_num"])
            self._save(account, chest["chest_id"], state)
        return {"award_data": account.award_data(), "exchanged_reward_list": state["claimed"]}

    @staticmethod
    def _workshop_tab() -> int:
        return next(chest["forge_tab_id"] for chest in chests().values() if chest["forge_tab_id"])

    def workshop(self, account_id: int) -> dict[str, object]:
        with self.ledger.open(account_id) as account:
            crafted = dict(account.db.execute("SELECT item_id,crafted FROM royale_workshop WHERE account_id=?", (account_id,)).fetchall())
        return {"chest_special_exchange_descs": [
            {
                "forge_tab_id": self._workshop_tab(), "tab_name": WORKSHOP_NAME, "item_id": item_id, "item_num": 1, "sort_id": order,
                "added_time": next(iter(chests().values()))["start_time"], "expire_time": OPEN_UNTIL, "limited_purchase_times": 1,
                "language": "en", "is_show": True, "exchange_items": [item_award(*cost) for cost in costs],
                "reward_level": rarity(item_id), "purchase_times": crafted.get(item_id, 0),
            }
            for order, (item_id, costs) in enumerate(CONFIG["workshop"], 1)
        ]}

    def craft(self, account_id: int, req: dict[str, object]) -> dict[str, object]:
        costs = dict((item_id, costs) for item_id, costs in CONFIG["workshop"]).get(req["item_id"])
        if costs is None or req["forge_tab_id"] != self._workshop_tab():
            raise LobbyError("BR_LOTTERY_INVALID_NOT_FOUND_ITEM")
        if req["exchange_cnt"] != 1:
            raise LobbyError("BR_LOTTERY_INVALID_EXCHANGE_CNT")
        with self.ledger.open(account_id) as account:
            done = account.db.execute(
                "SELECT 1 FROM royale_workshop WHERE account_id=? AND item_id=?", (account_id, req["item_id"])
            ).fetchone()
            if done:
                raise LobbyError("BR_LOTTERY_EXCHANGE_OVER_PURCHASE_LIMITED")
            for item_id, count in costs:
                account.take(item_id, count)
            account.add(req["item_id"])
            account.db.execute("INSERT INTO royale_workshop VALUES(?,?,1)", (account_id, req["item_id"]))
        return {"data": account.change_data(REASON_LOTTERY), "purchase_times": 1}

    def recent_wins(self) -> list[dict[str, object]]:
        grand = {(chest["chest_id"], prize["item_id"]) for chest in chests().values() for prize in chest["prizes"] if prize["grand"]}
        with self.ledger.store._connect() as db:
            draws = db.execute("SELECT * FROM lottery_draws ORDER BY draw_id DESC LIMIT 500").fetchall()
        wins = [(row, item_id) for row in draws for item_id in json.loads(row["reward_ids_json"]) if (row["chest_id"], item_id) in grand]
        return [
            {
                "nickname": self.ledger.store.nickname_for(row["account_id"], "Player"), "navigation_type": NAVIGATION_GACHA,
                "source": chests()[row["chest_id"]]["chest_name"], "item_id": item_id, "time_stamp": row["created_at"],
                "source_id": row["chest_id"],
            }
            for row, item_id in wins[:RECENT_WINS]
        ]
