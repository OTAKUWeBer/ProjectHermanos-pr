from __future__ import annotations

import sqlite3

from . import modes

SEASON_ID = int(modes.current_season()["id"])


def exists(db: sqlite3.Connection, account_id: int) -> bool:
    return db.execute("SELECT 1 FROM wallet WHERE account_id=?", (account_id,)).fetchone() is not None


def nickname(db: sqlite3.Connection, account_id: int) -> str:
    row = db.execute("SELECT nickname FROM local_account_profile WHERE account_id=?", (account_id,)).fetchone()
    return str(row[0]) if row else str(account_id)


def basic(db: sqlite3.Connection, account_id: int, region: str) -> dict[str, object]:
    progress = db.execute(
        """SELECT p.*, COALESCE(c.clan_name, '') AS clan_name FROM account_progress p
           LEFT JOIN clans c ON c.clan_id=p.clan_id WHERE p.account_id=?""",
        (account_id,),
    ).fetchone()
    selected = db.execute(
        "SELECT banner_id, head_pic FROM selected_items_state WHERE account_id=?", (account_id,)
    ).fetchone()
    info: dict[str, object] = {
        "account_id": account_id, "nickname": nickname(db, account_id), "region": region, "level": 1, "show_rank": True,
        "season_id": SEASON_ID,
    }
    if progress is not None:
        info.update(
            level=progress["level"], exp=progress["exp"], clan_name=progress["clan_name"],
            rank=progress["rank"], ranking_points=progress["ranking_points"],
        )
    if selected is not None:
        info.update(banner_id=selected["banner_id"], head_pic=selected["head_pic"])
    return info
