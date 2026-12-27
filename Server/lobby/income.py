from __future__ import annotations

from datetime import datetime
import json

from . import codec, tables
from .elitepass import ElitePass
from .guild import Guild
from .ledger import Account, Ledger

RULES = json.loads((codec.ASSET_DIR / "income.json").read_text(encoding="utf-8"))
TOKENS = RULES["rank_tokens"]
COIN_CARDS = {1101000001: 50, 1101000002: 100}
EXP_CARDS = {1102000001: 50, 1102000002: 100}
RANKED = 2


class Income:

    def __init__(self, ledger: Ledger, elite_pass: ElitePass, guild: Guild) -> None:
        self.ledger = ledger
        self.elite_pass = elite_pass
        self.guild = guild
        with ledger.store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS daily_income(
                    day TEXT, account_id INTEGER, coins INTEGER NOT NULL DEFAULT 0, exp_bonus INTEGER NOT NULL DEFAULT 0,
                    coin_bonus INTEGER NOT NULL DEFAULT 0, tokens INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(day, account_id))"""
            )

    def routes(self) -> dict[str, tuple]:
        return {"getmatchdailybonus": (None, "MatchDailyBonusRes", self._daily_bonus)}

    @staticmethod
    def _today(account: Account) -> tuple[tuple[str, int], dict[str, int]]:
        key = (datetime.fromtimestamp(account.now).date().isoformat(), account.account_id)
        account.db.execute("INSERT OR IGNORE INTO daily_income(day,account_id) VALUES(?,?)", key)
        return key, dict(account.db.execute("SELECT * FROM daily_income WHERE day=? AND account_id=?", key).fetchone())

    def _daily_bonus(self, account_id: int, _: dict[str, object]) -> dict[str, object]:
        with self.ledger.open(account_id) as account:
            today = self._today(account)[1]
        return {
            "has_exp_achieved": bool(today["exp_bonus"]), "exp_bonus": RULES["daily_exp_bonus"],
            "has_gold_achieved": bool(today["coin_bonus"]), "gold_bonus": RULES["daily_coin_bonus"],
        }

    @staticmethod
    def _card(account: Account, cards: dict[int, int]) -> int:
        return max((percent for item_id, percent in cards.items() if account.row(item_id)["expire_time"] > account.now), default=0)

    def settle(self, account_id: int, stats: dict[str, object]) -> dict[str, object]:
        if stats["custom"]:
            stats.update(coins_gain=0, exp_gain=0)
            return {}
        pass_limit = int(self.elite_pass.summary(account_id)["gold_limit_improved"])
        with self.ledger.open(account_id) as account:
            key, today = self._today(account)
            buffs = self.guild.buffs(account.db, account_id)
            exp, coins = int(stats["exp_gain"]), int(stats["coins_gain"])
            exp_detail = {
                "exp_match": exp, "exp_clan_buff": exp * buffs["exp"] // 1000, "exp_card": exp * self._card(account, EXP_CARDS) // 100,
            }
            coin_detail = {
                "coin_match": coins, "coin_clan_buff": coins * buffs["coins"] // 1000,
                "coin_card": coins * self._card(account, COIN_CARDS) // 100,
            }
            exp_bonus = 0 if today["exp_bonus"] else RULES["daily_exp_bonus"]
            earned_bonus = not today["coin_bonus"] and int(stats["survival_time"]) >= RULES["daily_coin_survival_s"]
            coin_bonus = RULES["daily_coin_bonus"] if earned_bonus else 0
            limit = RULES["daily_coin_limit"] + pass_limit + buffs["coin_limit"]
            stats["exp_gain"] = sum(exp_detail.values()) + exp_bonus
            stats["coins_gain"] = min(sum(coin_detail.values()) + coin_bonus, max(0, limit - today["coins"]))
            tokens = self._rank_tokens(account, stats, today["tokens"])
            account.db.execute(
                "UPDATE daily_income SET coins=coins+?, exp_bonus=exp_bonus+?, coin_bonus=coin_bonus+?, tokens=tokens+? WHERE day=? AND account_id=?",
                (stats["coins_gain"], exp_bonus, coin_bonus, tokens, *key),
            )
            report = {
                "exp_detail": exp_detail, "coins_detail": coin_detail, "daily_reward_exp": exp_bonus, "daily_reward_coins": coin_bonus,
                "coins_gained_today": today["coins"] + stats["coins_gain"], "coins_gain_limit": limit,
            }
            if stats["match_mode"] == RANKED:
                report.update(
                    ranking_token_id=TOKENS["item_id"], ranking_token_delta=tokens,
                    ranking_token_num=today["tokens"] + tokens, ranking_token_max=TOKENS["daily_limit"],
                )
            return report

    @staticmethod
    def _rank_tokens(account: Account, stats: dict[str, object], given: int) -> int:
        if stats["match_mode"] != RANKED:
            return 0
        earned = next((amount for rank, amount in TOKENS["by_rank"] if stats["rank"] <= rank), 0)
        amount = min(earned, TOKENS["daily_limit"] - given)
        if amount > 0:
            account.add(TOKENS["item_id"], amount)
        return amount

    def rank_up(self, account_id: int, progress: dict[str, int]) -> dict[str, object]:
        reached = [row for row in tables.rows("LadderAward") if progress["max_rank_before"] < row["Rank"] <= progress["rank_after"]]
        with self.ledger.open(account_id) as account:
            for row in reached:
                for slot in (1, 2):
                    if row[f"AchieveAwardItem{slot}_ID"]:
                        account.award(row[f"AchieveAwardItem{slot}_Type"], row[f"AchieveAwardItem{slot}_ID"], row[f"AchieveAwardItem{slot}_Count"])
            return {"has_rank_upgrade_rewards": bool(account.awards)}

    @staticmethod
    def message(stats: dict[str, object], progress: dict[str, int], report: dict[str, object]) -> bytes:
        ranked = stats["match_mode"] == RANKED
        return codec.encode("MatchIncome", {
            **report,
            **{name: progress[name] for name in ("level_before", "level_after", "exp_before", "exp_after", "coins_before", "coins_after", "rank_before", "rank_after")},
            "exp": stats["exp_gain"], "coins": stats["coins_gain"],
            "rank_points": max(0, progress["rp_delta"]) if ranked else 0,
            "kill_points": stats["kills"] * 4, "damage_points": min(10, stats["damage"] // 100),
            "ranking_points_delta": progress["rp_delta"], "ranking_points_before": progress["rp_before"],
            "ranking_points_after": progress["rp_after"], "is_rank": ranked,
        })
