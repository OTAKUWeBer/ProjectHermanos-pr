from __future__ import annotations

import sqlite3

from . import codec, people
from .elitepass import ElitePass
from .guild import Guild
from .ledger import Ledger

CLAN_BOARDS = {1001: "honor", 1002: "week", 1003: "race"}
RANKING_SCORE, RANKED_KILLS, RANKED_WINS, CASUAL_KILLS, CASUAL_WINS, PASS_BADGES, GIFTS = range(1, 8)
RANKED = 2
DEFAULT_PAGE = 100


class Boards:

    def __init__(self, ledger: Ledger, elite_pass: ElitePass, guild: Guild, region: str) -> None:
        self.ledger = ledger
        self.elite_pass = elite_pass
        self.guild = guild
        self.region = region

    def routes(self) -> dict[str, tuple]:
        return {"leaderboard": ("LeaderboardReq", "AccountLeaderboardRes", self._board)}

    def _board(self, account_id: int, request: dict[str, object]) -> dict[str, object] | bytes:
        kind = request["main_type"]
        badge = int(self.elite_pass.summary(account_id)["ep_badge"])
        with self.ledger.open(account_id) as account:
            db = account.db
            if kind in CLAN_BOARDS:
                rows = self._ranked(self.guild.scores(db, CLAN_BOARDS[kind]))
                return codec.encode("ClanLeaderboardRes", self._page(rows, self.guild.clan_of(db, account_id), request, lambda *row: self._clan_item(db, *row)))
            rows = self._ranked(self._account_scores(db, kind, badge))
            return self._page(rows, account_id, request, lambda *row: self._account_item(db, *row))

    @staticmethod
    def _ranked(scores: list[tuple[int, float]]) -> list[tuple[int, float, int]]:
        ordered = sorted((row for row in scores if row[1] > 0), key=lambda row: (-row[1], row[0]))
        return [(key, score, position) for position, (key, score) in enumerate(ordered, 1)]

    @staticmethod
    def _page(rows: list[tuple[int, float, int]], own_id: int, request: dict[str, object], build) -> dict[str, object]:
        size = request["page_size"] or DEFAULT_PAGE
        first = request["page_index"] * size
        page: dict[str, object] = {"items": [build(*row) for row in rows[first:first + size]]}
        own = next((row for row in rows if row[0] == own_id), None)
        if request["get_self"] and own:
            page["self"] = build(*own)
        return page

    @staticmethod
    def _account_scores(db: sqlite3.Connection, kind: int, badge: int) -> list[tuple[int, float]]:
        if kind in (RANKED_KILLS, RANKED_WINS, CASUAL_KILLS, CASUAL_WINS):
            score = "SUM(kills)" if kind in (RANKED_KILLS, CASUAL_KILLS) else "SUM(rank=1)"
            mode = "=" if kind in (RANKED_KILLS, RANKED_WINS) else "!="
            query = f"SELECT account_id, {score} FROM match_history WHERE match_mode{mode}{RANKED} GROUP BY account_id", ()
        elif kind == PASS_BADGES:
            query = "SELECT account_id, cnt FROM inventory WHERE item_id=?", (badge,)
        elif kind == GIFTS:
            query = "SELECT giver_id, SUM(value) FROM gift_log GROUP BY giver_id", ()
        else:
            query = "SELECT account_id, ranking_points FROM account_progress WHERE account_id IN (SELECT account_id FROM wallet)", ()
        return [(row[0], float(row[1] or 0)) for row in db.execute(*query)]

    def _account_item(self, db: sqlite3.Connection, account_id: int, score: float, position: int) -> dict[str, object]:
        info = people.basic(db, account_id, self.region)
        totals = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(rank=1),0), COALESCE(SUM(kills),0) FROM match_history WHERE account_id=?", (account_id,)
        ).fetchone()
        return {
            "account_id": account_id, "score": score, "pos": position,
            "account_profile": {
                "basic_info": info, "rank": info.get("rank", 0), "ranking_points": info.get("ranking_points", 0),
                "stat": {"account_id": account_id, "games_played": totals[0], "wins": totals[1], "kills": totals[2]},
            },
        }

    def _clan_item(self, db: sqlite3.Connection, clan_id: int, score: float, position: int) -> dict[str, object]:
        clan = db.execute("SELECT * FROM clans WHERE clan_id=?", (clan_id,)).fetchone()
        return {"clan_id": clan_id, "score": score, "pos": position, "clan_profile": {"clan_info": self.guild.info(db, clan)}}
