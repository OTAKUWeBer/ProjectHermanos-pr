from __future__ import annotations

import json
import sqlite3
import time

from . import codec
from .ledger import AWARD_COINS, AWARD_EXP, AWARD_GEMS, AWARD_ITEM, Account, Ledger, item_info

PROTOCOL_MAIL = 7
CMD_NEW_MAIL = 1
CLAN_INVITE, CLAN_DISMISS, CLAN_KICKOUT, CLAN_REASSIGN_CAPTAIN = range(1, 5)
STORE_GIFT, CLAN_RACE_AWARD = 9, 11
ATTACHMENT, NOTICE, ACTION_CLAN_INVITE = range(3)
UNREAD, PROCESSED, DELETED = range(3)
AWARD_COLUMNS = {"coins": AWARD_COINS, "gems": AWARD_GEMS, "exps": AWARD_EXP}


def package(awards: list[dict[str, int]]) -> dict[str, object]:
    out: dict[str, object] = {"items": [], "coins": 0, "gems": 0, "exps": 0}
    columns = {award_type: column for column, award_type in AWARD_COLUMNS.items()}
    for award in awards:
        if award["award_type"] == AWARD_ITEM:
            out["items"].append({"item_id": award["award_id"], "cnt": award["award_num"]})
        else:
            out[columns[award["award_type"]]] += award["award_num"]
    return out


class Mailbox:

    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger
        with ledger.store._connect() as db:
            if "sender_json" not in {row["name"] for row in db.execute("PRAGMA table_info(mails)")}:
                db.execute("ALTER TABLE mails ADD COLUMN sender_json TEXT NOT NULL DEFAULT '{}'")

    def routes(self) -> dict[str, tuple]:
        return {
            "getmaillist": (None, "MailMsg.GetMailListRes", lambda account_id, _: {"mails": self.listing(account_id)}),
            "readmail": ("ReadMailReq", "MailMsg.ReadMailRes", self._read),
        }

    def send(
        self, db: sqlite3.Connection, account_id: int, mail_type: int, *,
        sender: dict[str, object], awards: list[dict[str, int]] | None = None, action: int = NOTICE,
    ) -> None:
        mail_id = db.execute("SELECT COALESCE(MAX(mail_id), 0) + 1 FROM mails WHERE account_id=?", (account_id,)).fetchone()[0]
        db.execute(
            """INSERT INTO mails(account_id,mail_id,type,title,content,receive_time,status,source,action_type,awards_json,sender_json)
               VALUES(?,?,?,'','',?,?,0,?,?,?)""",
            (account_id, mail_id, mail_type, int(time.time()), UNREAD, action, json.dumps(package(awards or [])), json.dumps(sender)),
        )
        self.ledger.push(account_id, PROTOCOL_MAIL, CMD_NEW_MAIL, codec.encode("PushMailNtf", {"new_mail_cnt": 1}))

    def listing(self, account_id: int) -> list[dict[str, object]]:
        with self.ledger.open(account_id) as account:
            found = account.db.execute(
                "SELECT * FROM mails WHERE account_id=? AND status!=? ORDER BY mail_id", (account_id, DELETED)
            ).fetchall()
        return [self._message(row) for row in found]

    @staticmethod
    def _message(row: sqlite3.Row) -> dict[str, object]:
        awards = json.loads(row["awards_json"])
        items = [
            {
                "id": item["item_id"], "cnt": item.get("cnt", 1),
                "item_type": item_info(item["item_id"]).get("Type", 0), "item_sub_type": item_info(item["item_id"]).get("SubType", 0) or 0,
            }
            for item in awards.get("items", [])
        ]
        amounts = {column: awards.get(column, 0) for column in AWARD_COLUMNS}
        message = {
            **{name: row[name] for name in ("mail_id", "type", "title", "content", "receive_time", "status", "source", "action_type")},
            "sender_info": json.loads(row["sender_json"]),
        }
        if items or any(amounts.values()):
            message["attachment"] = {"rewards": {"items": items, **amounts}}
        return message

    def _read(self, account_id: int, request: dict[str, object]) -> dict[str, object]:
        status = request["status"] if request["status"] in (PROCESSED, DELETED) else PROCESSED
        with self.ledger.open(account_id) as account:
            targets = request["mail_ids"] or [
                row["mail_id"] for row in account.db.execute("SELECT mail_id FROM mails WHERE account_id=? AND status=?", (account_id, UNREAD))
            ]
            for mail_id in targets:
                self._process(account, mail_id, status)
            return {"rewards": account.award_data()}

    @staticmethod
    def _process(account: Account, mail_id: int, status: int) -> None:
        row = account.db.execute("SELECT * FROM mails WHERE account_id=? AND mail_id=?", (account.account_id, mail_id)).fetchone()
        if row is None:
            return
        if row["status"] == UNREAD and status == PROCESSED:
            awards = json.loads(row["awards_json"])
            for item in awards.get("items", []):
                account.award(AWARD_ITEM, item["item_id"], item.get("cnt", 1))
            for column, award_type in AWARD_COLUMNS.items():
                if awards.get(column):
                    account.award(award_type, 0, awards[column])
        account.db.execute("UPDATE mails SET status=? WHERE account_id=? AND mail_id=?", (status, account.account_id, mail_id))
