from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time as clock_time, timedelta
import json
import sqlite3
import time

from . import codec, mailbox, people, tables
from .ledger import Account, Ledger, LobbyError
from .mailbox import Mailbox

PROTOCOL = 12
REQUEST_JOIN, CONFIRM_ADD, REMOVE_MEMBER, INVITE, APPROVE_INVITATION, DISMISS, AUTO_JOIN = range(1, 8)
MEMBER, ELDER, CAPTAIN = 1, 2, 3
MAX_ELDERS = 3
MANUAL, AUTO = 1, 2
NOT_SIGNED, SIGNED, CLAIMED = range(3)
DAY = 86400
STAY_SECONDS, SIGN_IN_DAYS = DAY, 3
MAX_APPLICATIONS, MAX_INVITES = 10, 30
SEARCH_LIMIT = 20
HONOR_MATCH, HONOR_TEAM = 1, 2
CONFIG = json.loads((codec.ASSET_DIR / "guild.json").read_text(encoding="utf-8"))
TOURNAMENT = CONFIG["tournament"]
SCALE = tables.rows("ClanScales")[0]
RENAME_COST = tables.rows("ClanRename")[0]["DiamondCost"]
FORMER_SAMPLES = (2_000_001, 2_000_002, 2_000_003)


def award_desc(award: list[int], times: int = 1) -> dict[str, int]:
    return {"award_type": award[0], "award_id": award[1], "award_num": award[2] * times}


def clan_level(honor: int) -> dict[str, object]:
    return [row for row in tables.rows("ClanLevel") if honor >= row["MinHonor"]][-1]


def placing_points(rank: int) -> int:
    rows = [row for row in tables.rows("ClanHonor") if row["Type"] == HONOR_MATCH]
    return next((row["Honor"] for row in sorted(rows, key=lambda row: row["Division"]) if rank <= row["Division"]), 0)


def honor_rule(kind: int) -> dict[str, object]:
    return next(row for row in tables.rows("ClanHonor") if row["Type"] == kind)


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_id(first_day: date) -> int:
    return first_day.year * 100 + (first_day - monday(date(first_day.year, 1, 1))).days // 7 + 1


class Race:

    def __init__(self, now: float) -> None:
        moment = datetime.fromtimestamp(now)
        first_day = monday(moment.date())
        self.start, self.end = self._window(first_day)
        if moment < self.start:
            first_day -= timedelta(days=7)
            self.start, self.end = self._window(first_day)
        self.week = week_id(first_day)
        self.is_open = moment <= self.end

    @staticmethod
    def _window(first_day: date) -> tuple[datetime, datetime]:
        return tuple(
            datetime.combine(first_day + timedelta(days=TOURNAMENT[f"{edge}_week_day"] - 1), clock_time.fromisoformat(TOURNAMENT[f"{edge}_time"]))
            for edge in ("start", "end")
        )


class Guild:

    def __init__(self, ledger: Ledger, mails: Mailbox, region: str) -> None:
        self.ledger = ledger
        self.mails = mails
        self.region = region
        with ledger.store._connect() as db:
            db.executescript(
                """CREATE TABLE IF NOT EXISTS clan_glory(
                       day TEXT, clan_id INTEGER, account_id INTEGER, match_points INTEGER NOT NULL DEFAULT 0,
                       team_points INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(day, clan_id, account_id));
                   CREATE TABLE IF NOT EXISTS clan_tags(
                       week INTEGER, clan_id INTEGER, account_id INTEGER, gained INTEGER NOT NULL DEFAULT 0,
                       spent INTEGER NOT NULL DEFAULT 0, last_gain_at INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(week, clan_id, account_id));
                   CREATE TABLE IF NOT EXISTS clan_race_claims(
                       week INTEGER, clan_id INTEGER, claimed_at INTEGER, PRIMARY KEY(week, clan_id));
                   CREATE TABLE IF NOT EXISTS clan_race_exchanges(
                       week INTEGER, account_id INTEGER, stage INTEGER, exchanged_at INTEGER, PRIMARY KEY(week, account_id, stage));
                   CREATE TABLE IF NOT EXISTS clan_sign_ins(
                       day TEXT, account_id INTEGER, status INTEGER, PRIMARY KEY(day, account_id));
                   CREATE TABLE IF NOT EXISTS clan_invites(
                       clan_id INTEGER, invitee_id INTEGER, inviter_id INTEGER, day TEXT, PRIMARY KEY(clan_id, invitee_id));"""
            )
            self._drop_samples(db)

    @staticmethod
    def _drop_samples(db: sqlite3.Connection) -> None:
        marks = ",".join("?" * len(FORMER_SAMPLES))
        samples = [row[0] for row in db.execute(
            f"""SELECT clan_id FROM clans WHERE captain_id IN ({marks})
                AND captain_id NOT IN (SELECT account_id FROM wallet)""", FORMER_SAMPLES,
        )]
        for clan_id in samples:
            for table in ("clans", "clan_members", "clan_applicants"):
                db.execute(f"DELETE FROM {table} WHERE clan_id=?", (clan_id,))
            db.execute("UPDATE account_progress SET clan_id=0 WHERE clan_id=?", (clan_id,))

    def routes(self) -> dict[str, tuple]:
        return {
            "getrandomclanlist": (None, "ClanInfoBundleRes", self._opened(lambda account, _: self._search(account, ""))),
            "getclaninfobyclanname": ("ClanNameReq", "ClanInfoBundleRes", self._opened(lambda account, r: self._search(account, r["clan_name"]))),
            "fuzzysearchclanbyname": ("ClanNameReq", "ClanInfoBundleRes", self._opened(lambda account, r: self._search(account, r["clan_name"]))),
            "getclaninfobyclanid": ("ClanInfoReq", "ClanInfo", self._opened(self._info_by_id)),
            "createclan": ("CreateClanReq", "ClanIDRes", self._opened(self._create)),
            "getclanmembers": ("ClanIDReq", "ClanMemberListWithAccountInfo", self._opened(self._members)),
            "getclanapplicantlistbyclanid": ("ClanIDReq", "AccountInfoBasicBundleRes", self._opened(self._applicants)),
            "requestjoinclan": ("JoinClanReq", None, self._opened(self._request_join)),
            "approvejoinclanapplication": ("ProcessJoinClanReq", None, self._opened(self._approve)),
            "declinejoinclanapplication": ("ProcessJoinClanReq", None, self._opened(self._decline)),
            "invitetoclan": ("InviteToClanReq", None, self._opened(self._invite)),
            "approvejoinclaninvitation": ("ProcessInviteToClanReq", None, self._opened(self._accept_invite)),
            "modifyclaninfo": ("ModifyClanInfoReq", None, self._opened(self._modify)),
            "modifyclanname": ("ModifyClanNameReq", None, self._opened(self._rename)),
            "quitclan": ("QuitClanReq", None, self._opened(self._quit)),
            "dismissclan": ("ClanIDReq", None, self._opened(self._dismiss)),
            "removeclanmember": ("RemoveClanMemberReq", None, self._opened(self._kick)),
            "changemembertypebycaptain": ("ChangeMemberTypeReq", None, self._opened(self._change_role)),
            "reassigncaptain": ("ReassignCaptainReq", None, self._opened(self._reassign)),
            "extendclanscale": ("ClanIDReq", "ExtendClanScaleRes", self._opened(self._extend)),
            "clansignin": (None, "ClanSignInRes", self._opened(self._sign_in)),
            "getclansigninrewardsbylevel": ("GetClanSignInRewardsByLevelReq", "ClanSignInRes", self._opened(
                lambda account, r: {"rewards": self._sign_in_rewards(account, r["clan_level"])}
            )),
            "claimsigninreward": (None, None, self._opened(self._claim_sign_in)),
            "getclanraceinfo": ("ClanIDReq", "GetClanRaceInfoRes", self._opened(self._race_info)),
            "claimclanraceaward": ("ClanIDReq", None, self._opened(self._claim_race)),
            "exchangeawardwithrp": ("ExchangeAwardWithRPReq", None, self._opened(self._exchange_tags)),
            "getclanweekleaderboardinfo": (None, "GetClanWeekLeaderboardInfoRes", lambda account_id, _: self._board_week()),
        }

    def _opened(self, handler: Callable) -> Callable:
        def run(account_id: int, request: dict[str, object]) -> dict[str, object] | None:
            with self.ledger.open(account_id) as account:
                return handler(account, request)
        return run

    @staticmethod
    def clan_of(db: sqlite3.Connection, account_id: int) -> int:
        row = db.execute("SELECT clan_id FROM clan_members WHERE account_id=?", (account_id,)).fetchone()
        return row["clan_id"] if row else 0

    @staticmethod
    def _clan(db: sqlite3.Connection, clan_id: int) -> sqlite3.Row:
        row = db.execute("SELECT * FROM clans WHERE clan_id=?", (clan_id,)).fetchone()
        if row is None:
            raise LobbyError("NF_CLAN_CLAN_NOT_FOUND")
        return row

    @staticmethod
    def _member(db: sqlite3.Connection, account_id: int) -> sqlite3.Row:
        row = db.execute("SELECT * FROM clan_members WHERE account_id=?", (account_id,)).fetchone()
        if row is None:
            raise LobbyError("NF_CLAN_CLAN_NOT_FOUND")
        return row

    def _manager(self, account: Account, minimum: int = ELDER) -> sqlite3.Row:
        member = self._member(account.db, account.account_id)
        if member["member_type"] < minimum:
            raise LobbyError("BR_CLAN_NOT_QUALIFIED")
        return member

    @staticmethod
    def member_ids(db: sqlite3.Connection, clan_id: int) -> list[int]:
        return [row[0] for row in db.execute("SELECT account_id FROM clan_members WHERE clan_id=?", (clan_id,))]

    @staticmethod
    def _capacity(clan: sqlite3.Row) -> int:
        level = clan_level(clan["honor_point"])["Level"]
        grown = sum(row["SizeImproved"] for row in tables.rows("ClanLevel") if row["Level"] <= level)
        bought = sum(row["ExtendSize"] for row in tables.rows("ClanExtendScale") if row["ExtendTimes"] <= clan["extended_times"])
        return SCALE["max_member_count"] + grown + bought

    @staticmethod
    def _race_points(db: sqlite3.Connection, week: int, clan_id: int) -> tuple[int, int]:
        return tuple(db.execute(
            "SELECT COALESCE(SUM(gained),0), COALESCE(MAX(last_gain_at),0) FROM clan_tags WHERE week=? AND clan_id=?", (week, clan_id)
        ).fetchone())

    def info(self, db: sqlite3.Connection, clan: sqlite3.Row) -> dict[str, object]:
        clan_id = clan["clan_id"]
        race = Race(time.time())
        points, gained_at = self._race_points(db, race.week, clan_id)
        claim = db.execute("SELECT claimed_at FROM clan_race_claims WHERE week=? AND clan_id=?", (race.week, clan_id)).fetchone()
        elders = [row[0] for row in db.execute(
            "SELECT account_id FROM clan_members WHERE clan_id=? AND member_type=?", (clan_id, ELDER)
        )]
        return {
            **{name: clan[name] for name in ("clan_id", "clan_name", "create_at", "captain_id", "entry_level", "entry_type", "announcement", "slogan", "honor_point")},
            "clan_level": clan_level(clan["honor_point"])["Level"],
            "capacity": self._capacity(clan),
            "member_num": len(self.member_ids(db, clan_id)),
            "region": self.region,
            "misc": json.dumps({"extended_times": clan["extended_times"]}),
            "vice_captains": json.dumps(elders),
            "race_point": points,
            "last_gain_rp_at": gained_at,
            "claim_rp_award_at": claim["claimed_at"] if claim else 0,
        }

    def mates(self, account_id: int) -> list[int]:
        with self.ledger.store._connect() as db:
            return self.member_ids(db, self.clan_of(db, account_id))

    def profile(self, account_id: int) -> tuple[dict[str, object], dict[str, object]] | None:
        with self.ledger.store._connect() as db:
            clan_id = self.clan_of(db, account_id)
            if not clan_id:
                return None
            info = self.info(db, self._clan(db, clan_id))
            fields = codec.SCHEMA["ClanInfoBasic"]
            return {name: info[name] for name in fields}, people.basic(db, info["captain_id"], self.region)

    def _search(self, account: Account, name: str) -> dict[str, object]:
        order = "honor_point DESC" if name else "RANDOM()"
        pattern = "%" + name.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        found = account.db.execute(
            f"SELECT * FROM clans WHERE clan_name LIKE ? ESCAPE '\\' ORDER BY {order} LIMIT ?", (pattern, SEARCH_LIMIT)
        ).fetchall()
        return {"infos": [self.info(account.db, clan) for clan in found]}

    def _info_by_id(self, account: Account, request: dict[str, object]) -> dict[str, object]:
        return self.info(account.db, self._clan(account.db, request["clan_id"] or self.clan_of(account.db, account.account_id)))

    def _checked_name(self, db: sqlite3.Connection, name: str) -> str:
        if " " in name or not 3 <= len(name) <= 12:
            raise LobbyError("BR_CLAN_INVALID_CLAN_NAME")
        if db.execute("SELECT 1 FROM clans WHERE LOWER(clan_name)=LOWER(?)", (name,)).fetchone():
            raise LobbyError("BR_CLAN_DUPLICATE_CLAN_NAME")
        return name

    def _create(self, account: Account, request: dict[str, object]) -> dict[str, object]:
        if self.clan_of(account.db, account.account_id):
            raise LobbyError("BR_CLAN_ALREADY_IN_OTHER_CLAN")
        name = self._checked_name(account.db, request["clan_name"].strip())
        slogan = request["slogan"].strip()
        if slogan and not 3 <= len(slogan) <= 20:
            raise LobbyError("BR_CLAN_INVALID_TEXT_LENGTH")
        currency = request["currency_type"] or 1
        account.pay(currency, SCALE["create_gold_cost" if currency == 1 else "create_diamond_cost"])
        clan_id = account.db.execute(
            """INSERT INTO clans(clan_name,captain_id,create_at,entry_type,announcement,slogan,region,honor_point,race_point)
               VALUES(?,?,?,?,?,?,?,0,0)""",
            (name, account.account_id, account.now, request["entry_type"] or MANUAL, request["announcement"], slogan, self.region),
        ).lastrowid
        self._enrol(account.db, clan_id, account.account_id, account.now, CAPTAIN)
        return {"clan_id": clan_id}

    def _enrol(self, db: sqlite3.Connection, clan_id: int, account_id: int, now: int, role: int = MEMBER) -> None:
        db.execute("INSERT INTO clan_members(clan_id,account_id,member_type,join_at) VALUES(?,?,?,?)", (clan_id, account_id, role, now))
        db.execute("UPDATE account_progress SET clan_id=? WHERE account_id=?", (clan_id, account_id))
        db.execute("DELETE FROM clan_applicants WHERE applicant_id=?", (account_id,))
        db.execute("DELETE FROM clan_invites WHERE invitee_id=?", (account_id,))

    def _admit(self, db: sqlite3.Connection, clan_id: int, account_id: int, now: int) -> None:
        clan = self._clan(db, clan_id)
        if self.clan_of(db, account_id):
            raise LobbyError("BR_CLAN_ALREADY_IN_OTHER_CLAN")
        if len(self.member_ids(db, clan_id)) >= self._capacity(clan):
            raise LobbyError("BR_CLAN_CLAN_IS_FULL")
        self._enrol(db, clan_id, account_id, now)

    @staticmethod
    def _remove(db: sqlite3.Connection, member: sqlite3.Row) -> None:
        account_id = member["account_id"]
        db.execute("DELETE FROM clan_members WHERE account_id=?", (account_id,))
        db.execute("DELETE FROM clan_tags WHERE account_id=?", (account_id,))
        db.execute("UPDATE account_progress SET clan_id=0 WHERE account_id=?", (account_id,))

    def _members(self, account: Account, request: dict[str, object]) -> dict[str, object]:
        clan_id = request["clan_id"] or self.clan_of(account.db, account.account_id)
        week = Race(account.now).week
        found = account.db.execute(
            """SELECT m.*, COALESCE(t.gained-t.spent,0) AS tags, COALESCE(t.last_gain_at,0) AS gained_at FROM clan_members m
               LEFT JOIN clan_tags t ON t.week=? AND t.clan_id=m.clan_id AND t.account_id=m.account_id
               WHERE m.clan_id=? ORDER BY m.member_type DESC, m.join_at""", (week, clan_id),
        ).fetchall()
        return {"member_list": [
            {
                "basic_info": people.basic(account.db, row["account_id"], self.region), "clan_id": clan_id, "region": self.region,
                "member_type": row["member_type"], "join_at": row["join_at"], "honor_point": row["honor_point"],
                "race_point": row["tags"], "last_gain_rp_at": row["gained_at"],
            }
            for row in found
        ]}

    def _applicants(self, account: Account, _: dict[str, object]) -> dict[str, object]:
        clan_id = self._member(account.db, account.account_id)["clan_id"]
        found = account.db.execute("SELECT applicant_id FROM clan_applicants WHERE clan_id=? ORDER BY create_at DESC", (clan_id,)).fetchall()
        return {"infos": [people.basic(account.db, row[0], self.region) for row in found]}

    def _push(self, account_id: int, command: int, message: str, **values: object) -> bool:
        return self.ledger.push(account_id, PROTOCOL, command, codec.encode(message, values))

    def _request_join(self, account: Account, request: dict[str, object]) -> None:
        db, clan_id = account.db, request["clan_id"]
        clan = self._clan(db, clan_id)
        if self.clan_of(db, account.account_id):
            raise LobbyError("BR_CLAN_ALREADY_IN_OTHER_CLAN")
        if clan["entry_type"] == AUTO:
            self._admit(db, clan_id, account.account_id, account.now)
            self._push(account.account_id, AUTO_JOIN, "AutoJoinReq", clan_id=clan_id)
            return
        waiting = [row[0] for row in db.execute("SELECT clan_id FROM clan_applicants WHERE applicant_id=?", (account.account_id,))]
        if clan_id in waiting:
            raise LobbyError("BR_CLAN_SAME_CLAN_REQUEST")
        if len(waiting) >= MAX_APPLICATIONS:
            raise LobbyError("BR_CLAN_TOO_MANY_UNDEALT_REQUESTS")
        db.execute("INSERT INTO clan_applicants(clan_id,applicant_id,create_at) VALUES(?,?,?)", (clan_id, account.account_id, account.now))
        for row in db.execute("SELECT account_id FROM clan_members WHERE clan_id=? AND member_type>=?", (clan_id, ELDER)).fetchall():
            self._push(row[0], REQUEST_JOIN, "JoinClanReq", clan_id=clan_id)

    def _take_application(self, account: Account, applicant_id: int) -> int:
        clan_id = self._manager(account)["clan_id"]
        removed = account.db.execute("DELETE FROM clan_applicants WHERE clan_id=? AND applicant_id=?", (clan_id, applicant_id)).rowcount
        if not removed:
            raise LobbyError("BR_CLAN_ALREADY_HANDLED_BY_OTHERS")
        return clan_id

    def _approve(self, account: Account, request: dict[str, object]) -> None:
        applicant_id = request["applicant_id"]
        clan_id = self._take_application(account, applicant_id)
        self._admit(account.db, clan_id, applicant_id, account.now)
        self._push(applicant_id, CONFIRM_ADD, "ConfirmAddReq", clan_id=clan_id, confirmer_id=account.account_id)

    def _decline(self, account: Account, request: dict[str, object]) -> None:
        self._take_application(account, request["applicant_id"])

    def _invite(self, account: Account, request: dict[str, object]) -> None:
        db, invitee_id = account.db, request["invitee_id"]
        clan = self._clan(db, self._manager(account)["clan_id"])
        if not people.exists(db, invitee_id):
            raise LobbyError("BR_CLAN_INVITEE_IS_OFFLINE")
        if self.clan_of(db, invitee_id):
            raise LobbyError("BR_CLAN_ALREADY_IN_OTHER_CLAN")
        today = date.fromtimestamp(account.now).isoformat()
        sent = db.execute("SELECT COUNT(*) FROM clan_invites WHERE clan_id=? AND day=?", (clan["clan_id"], today)).fetchone()[0]
        if sent >= MAX_INVITES:
            raise LobbyError("BR_CLAN_REACH_MAX_INVITE")
        db.execute("INSERT OR REPLACE INTO clan_invites VALUES(?,?,?,?)", (clan["clan_id"], invitee_id, account.account_id, today))
        inviter = people.nickname(db, account.account_id)
        delivered = self._push(
            invitee_id, INVITE, "ClanInviteNtf",
            inviter_id=account.account_id, clan_id=clan["clan_id"], clan_name=clan["clan_name"], inviter_name=inviter,
        )
        if not delivered:
            self.mails.send(
                db, invitee_id, mailbox.CLAN_INVITE, action=mailbox.ACTION_CLAN_INVITE,
                sender=self._sender(account, clan),
            )

    @staticmethod
    def _sender(account: Account, clan: sqlite3.Row, captain_id: int = 0) -> dict[str, object]:
        captain_id = captain_id or clan["captain_id"]
        return {
            "sender_id": account.account_id, "sender_nick": people.nickname(account.db, account.account_id),
            "clan_id": clan["clan_id"], "clan_name": clan["clan_name"],
            "clan_captain_id": captain_id, "clan_captain_nick": people.nickname(account.db, captain_id),
        }

    def _accept_invite(self, account: Account, request: dict[str, object]) -> None:
        clan_id = request["clan_id"]
        invited = account.db.execute("SELECT 1 FROM clan_invites WHERE clan_id=? AND invitee_id=?", (clan_id, account.account_id)).fetchone()
        if invited is None:
            raise LobbyError("BR_CLAN_INVALID_JOIN_REQUEST")
        self._admit(account.db, clan_id, account.account_id, account.now)

    def _modify(self, account: Account, request: dict[str, object]) -> None:
        clan_id = self._manager(account)["clan_id"]
        if request["slogan"] and not 3 <= len(request["slogan"]) <= 20:
            raise LobbyError("BR_CLAN_INVALID_TEXT_LENGTH")
        for column in ("announcement", "slogan", "entry_type"):
            if request[column]:
                account.db.execute(f"UPDATE clans SET {column}=? WHERE clan_id=?", (request[column], clan_id))

    def _rename(self, account: Account, request: dict[str, object]) -> None:
        clan_id = self._manager(account, CAPTAIN)["clan_id"]
        name = self._checked_name(account.db, request["clan_name"].strip())
        account.pay(2, RENAME_COST)
        account.db.execute("UPDATE clans SET clan_name=? WHERE clan_id=?", (name, clan_id))

    def _quit(self, account: Account, _: dict[str, object]) -> None:
        member = self._member(account.db, account.account_id)
        if member["member_type"] == CAPTAIN:
            raise LobbyError("BR_CLAN_NOT_QUALIFIED")
        if account.now - member["join_at"] < STAY_SECONDS:
            raise LobbyError("BR_CLAN_TIME_TOO_SHORT")
        self._remove(account.db, member)

    def _dismiss(self, account: Account, _: dict[str, object]) -> None:
        clan = self._clan(account.db, self._manager(account, CAPTAIN)["clan_id"])
        sender = self._sender(account, clan)
        for member_id in self.member_ids(account.db, clan["clan_id"]):
            self._remove(account.db, self._member(account.db, member_id))
            if member_id != account.account_id:
                self.mails.send(account.db, member_id, mailbox.CLAN_DISMISS, sender=sender)
                self._push(member_id, DISMISS, "ClanIDReq", clan_id=clan["clan_id"])
        for table in ("clans", "clan_applicants", "clan_invites"):
            account.db.execute(f"DELETE FROM {table} WHERE clan_id=?", (clan["clan_id"],))

    def _subordinate(self, account: Account, target_id: int, minimum: int = ELDER) -> sqlite3.Row:
        manager, target = self._manager(account, minimum), self._member(account.db, target_id)
        if target["clan_id"] != manager["clan_id"] or target["member_type"] >= manager["member_type"]:
            raise LobbyError("BR_CLAN_NOT_QUALIFIED")
        return target

    def _kick(self, account: Account, request: dict[str, object]) -> None:
        target = self._subordinate(account, request["removee_id"])
        self._remove(account.db, target)
        self._push(target["account_id"], REMOVE_MEMBER, "RemoveClanMemberReq", clan_id=target["clan_id"], removee_id=target["account_id"])

    @staticmethod
    def _set_role(db: sqlite3.Connection, account_id: int, role: int) -> None:
        db.execute("UPDATE clan_members SET member_type=? WHERE account_id=?", (role, account_id))

    def _change_role(self, account: Account, request: dict[str, object]) -> None:
        target, role = self._subordinate(account, request["changee_id"], CAPTAIN), request["target_type"]
        if role not in (MEMBER, ELDER):
            raise LobbyError("BR_CLAN_NOT_QUALIFIED")
        elders = account.db.execute(
            "SELECT COUNT(*) FROM clan_members WHERE clan_id=? AND member_type=? AND account_id!=?",
            (target["clan_id"], ELDER, target["account_id"]),
        ).fetchone()[0]
        if role == ELDER and elders >= MAX_ELDERS:
            raise LobbyError("BR_CLAN_TOO_MANY_VICE_CAPTAIN")
        self._set_role(account.db, target["account_id"], role)

    def _reassign(self, account: Account, request: dict[str, object]) -> None:
        target = self._subordinate(account, request["reassignee_id"], CAPTAIN)
        clan = self._clan(account.db, target["clan_id"])
        self._set_role(account.db, account.account_id, MEMBER)
        self._set_role(account.db, target["account_id"], CAPTAIN)
        account.db.execute("UPDATE clans SET captain_id=? WHERE clan_id=?", (target["account_id"], clan["clan_id"]))
        sender = self._sender(account, clan, target["account_id"])
        for member_id in self.member_ids(account.db, clan["clan_id"]):
            self.mails.send(account.db, member_id, mailbox.CLAN_REASSIGN_CAPTAIN, sender=sender)

    def _extend(self, account: Account, _: dict[str, object]) -> dict[str, object]:
        clan_id = self._manager(account)["clan_id"]
        times = self._clan(account.db, clan_id)["extended_times"] + 1
        step = tables.index("ClanExtendScale", "ExtendTimes").get(times)
        if step is None:
            raise LobbyError("BR_CLAN_EXTEND_UPPERLIMIT")
        account.pay(2, step["DiamondCost"])
        account.db.execute("UPDATE clans SET extended_times=? WHERE clan_id=?", (times, clan_id))
        return {"clan_id": clan_id, "capacity": self._capacity(self._clan(account.db, clan_id)), "extended_times": times}

    @staticmethod
    def _sign_in_rewards(account: Account, level: int) -> list[dict[str, object]]:
        first_day = monday(date.fromtimestamp(account.now))
        signed = dict(account.db.execute(
            "SELECT day, status FROM clan_sign_ins WHERE account_id=? AND day>=?", (account.account_id, first_day.isoformat())
        ).fetchall())
        return [
            {
                "desc": {"sign_in_group": 1, "clan_level": level, "weekday": row["weekday"], "award": award_desc(row["award"], level)},
                "status": signed.get((first_day + timedelta(days=row["weekday"] - 1)).isoformat(), NOT_SIGNED),
            }
            for row in CONFIG["sign_in"]
        ]

    def sign_in(self, account: Account) -> dict[str, object]:
        clan_id = self.clan_of(account.db, account.account_id)
        return self._sign_in(account, {}) if clan_id else {"rewards": self._sign_in_rewards(account, 1)}

    def _sign_in(self, account: Account, _: dict[str, object]) -> dict[str, object]:
        member = self._member(account.db, account.account_id)
        newcomer = account.now - member["join_at"] < SIGN_IN_DAYS * DAY
        if not newcomer:
            account.db.execute(
                "INSERT OR IGNORE INTO clan_sign_ins VALUES(?,?,?)",
                (date.fromtimestamp(account.now).isoformat(), account.account_id, SIGNED),
            )
        level = clan_level(self._clan(account.db, member["clan_id"])["honor_point"])["Level"]
        return {"rewards": self._sign_in_rewards(account, level), "is_newcomer": newcomer}

    def _claim_sign_in(self, account: Account, _: dict[str, object]) -> None:
        state = self._sign_in(account, {})
        if state["is_newcomer"]:
            raise LobbyError("BR_CLAN_TOO_EARLY_TO_CLAIM_REWARD")
        today = date.fromtimestamp(account.now)
        reward = next(row for row in state["rewards"] if row["desc"]["weekday"] == today.isoweekday())
        if reward["status"] == CLAIMED:
            raise LobbyError("BR_CLAN_ALREADY_CLAIMED_SIGN_IN_REWARD")
        account.award(*(reward["desc"]["award"][name] for name in ("award_type", "award_id", "award_num")))
        account.db.execute("UPDATE clan_sign_ins SET status=? WHERE account_id=? AND day=?", (CLAIMED, account.account_id, today.isoformat()))

    def _race_info(self, account: Account, _: dict[str, object]) -> dict[str, object]:
        race = Race(account.now)
        clan_id = self.clan_of(account.db, account.account_id)
        points = self._race_points(account.db, race.week, clan_id)[0]
        exchanged = account.db.execute(
            "SELECT * FROM clan_race_exchanges WHERE week=? AND account_id=?", (race.week, account.account_id)
        ).fetchall()
        return {
            "opening_info": {"region": self.region, **{name: TOURNAMENT[name] for name in ("start_week_day", "start_time", "end_week_day", "end_time")}},
            "stage": len(self._reached(points)),
            "is_open": race.is_open,
            "rewards": [
                {
                    "stage_id": number, "all_member_award": award_desc(stage["all_member_award"]), "unlock_award": award_desc(stage["unlock_award"]),
                    **{name: stage[name] for name in ("min_race_point", "race_point_cost", "reward_honor")},
                }
                for number, stage in enumerate(TOURNAMENT["stages"], 1)
            ],
            "race_point": points,
            "latest_race_week_id": race.week,
            "exchange_info": [{"account_id": account.account_id, "stage": row["stage"], "exchange_at": row["exchanged_at"]} for row in exchanged],
            "timezone_offset_secs": int(datetime.fromtimestamp(account.now).astimezone().utcoffset().total_seconds()),
        }

    @staticmethod
    def _reached(points: int) -> list[dict[str, object]]:
        return [stage for stage in TOURNAMENT["stages"] if points >= stage["min_race_point"]]

    def _claim_race(self, account: Account, _: dict[str, object]) -> None:
        member, race = self._member(account.db, account.account_id), Race(account.now)
        clan = self._clan(account.db, member["clan_id"])
        reached = self._reached(self._race_points(account.db, race.week, clan["clan_id"])[0])
        if member["member_type"] < ELDER:
            raise LobbyError("BR_CLAN_NOT_QUALIFIED_FOR_RACE_AWARD")
        if race.is_open or not reached:
            raise LobbyError("BR_CLAN_NOT_ENOUGH_RACE_POINT")
        claimed = account.db.execute(
            "INSERT OR IGNORE INTO clan_race_claims VALUES(?,?,?)", (race.week, clan["clan_id"], account.now)
        ).rowcount
        if not claimed:
            raise LobbyError("BR_CLAN_ALREADY_CLAIMED")
        honor = sum(stage["reward_honor"] for stage in reached)
        account.db.execute("UPDATE clans SET honor_point=honor_point+? WHERE clan_id=?", (honor, clan["clan_id"]))
        awards = [award_desc(stage["all_member_award"]) for stage in reached]
        sender = {**self._sender(account, clan), "honor_delta": honor}
        for member_id in self.member_ids(account.db, clan["clan_id"]):
            self.mails.send(account.db, member_id, mailbox.CLAN_RACE_AWARD, sender=sender, awards=awards, action=mailbox.ATTACHMENT)

    def _exchange_tags(self, account: Account, request: dict[str, object]) -> None:
        db, race, stage_id = account.db, Race(account.now), request["stage"]
        clan_id = self._member(db, account.account_id)["clan_id"]
        if not 1 <= stage_id <= len(self._reached(self._race_points(db, race.week, clan_id)[0])):
            raise LobbyError("BR_CLAN_NOT_ENOUGH_RACE_POINT")
        stage = TOURNAMENT["stages"][stage_id - 1]
        if db.execute(
            "SELECT 1 FROM clan_race_exchanges WHERE week=? AND account_id=? AND stage=?", (race.week, account.account_id, stage_id)
        ).fetchone():
            raise LobbyError("BR_CLAN_ALREADY_EXCHANGED")
        paid = db.execute(
            "UPDATE clan_tags SET spent=spent+? WHERE week=? AND clan_id=? AND account_id=? AND gained-spent>=?",
            (stage["race_point_cost"], race.week, clan_id, account.account_id, stage["race_point_cost"]),
        ).rowcount
        if not paid:
            raise LobbyError("BR_CLAN_NOT_ENOUGH_RACE_POINT")
        db.execute("INSERT INTO clan_race_exchanges VALUES(?,?,?,?)", (race.week, account.account_id, stage_id, account.now))
        account.award(*stage["unlock_award"])

    @staticmethod
    def _board_week() -> dict[str, object]:
        first_day = monday(date.today())
        return {
            "main_key": week_id(first_day),
            "next_refresh_time": int(datetime.combine(first_day + timedelta(days=7), clock_time()).timestamp()),
        }

    def scores(self, db: sqlite3.Connection, board: str) -> list[tuple[int, float]]:
        now = time.time()
        query, values = {
            "honor": ("SELECT clan_id, honor_point FROM clans", ()),
            "week": (
                "SELECT clan_id, SUM(match_points+team_points) FROM clan_glory WHERE day>=? GROUP BY clan_id",
                (monday(date.fromtimestamp(now)).isoformat(),),
            ),
            "race": ("SELECT clan_id, SUM(gained) FROM clan_tags WHERE week=? GROUP BY clan_id", (Race(now).week,)),
        }[board]
        return [(row[0], float(row[1])) for row in db.execute(query, values)]

    def on_match(self, account: Account, stats: dict[str, object]) -> None:
        db, clan_id = account.db, self.clan_of(account.db, account.account_id)
        if not clan_id:
            return
        placing = placing_points(int(stats["rank"]))
        together = honor_rule(HONOR_TEAM)["Honor"] if stats["with_clan"] else 0
        stats["report"]["honor_point_delta"] = self._gain_glory(account, clan_id, placing, together)
        race = Race(account.now)
        if race.is_open and placing + together:
            db.execute(
                """INSERT INTO clan_tags(week,clan_id,account_id,gained,last_gain_at) VALUES(?,?,?,?,?)
                   ON CONFLICT(week,clan_id,account_id) DO UPDATE SET gained=gained+excluded.gained, last_gain_at=excluded.last_gain_at""",
                (race.week, clan_id, account.account_id, placing + together, account.now),
            )
            stats["report"]["race_point_delta"] = placing + together

    def _gain_glory(self, account: Account, clan_id: int, placing: int, together: int) -> int:
        db, today = account.db, date.fromtimestamp(account.now).isoformat()
        key = (today, clan_id, account.account_id)
        db.execute("INSERT OR IGNORE INTO clan_glory(day,clan_id,account_id) VALUES(?,?,?)", key)
        row = db.execute("SELECT * FROM clan_glory WHERE day=? AND clan_id=? AND account_id=?", key).fetchone()
        caps = {kind: honor_rule(kind)["Upperlimit"] for kind in (HONOR_MATCH, HONOR_TEAM)}
        placing = min(placing, caps[HONOR_MATCH] - row["match_points"])
        together = min(together, caps[HONOR_TEAM] - row["team_points"])
        clan = self._clan(db, clan_id)
        today_total = db.execute("SELECT SUM(match_points+team_points) FROM clan_glory WHERE day=? AND clan_id=?", (today, clan_id)).fetchone()[0]
        room = max(0, self._capacity(clan) * sum(caps.values()) - today_total)
        placing = min(placing, room)
        together = min(together, room - placing)
        db.execute(
            "UPDATE clan_glory SET match_points=match_points+?, team_points=team_points+? WHERE day=? AND clan_id=? AND account_id=?",
            (placing, together, *key),
        )
        db.execute("UPDATE clans SET honor_point=honor_point+? WHERE clan_id=?", (placing + together, clan_id))
        db.execute("UPDATE clan_members SET honor_point=honor_point+? WHERE account_id=?", (placing + together, account.account_id))
        return placing + together

    def buffs(self, db: sqlite3.Connection, account_id: int) -> dict[str, int]:
        clan_id = self.clan_of(db, account_id)
        if not clan_id:
            return {"exp": 0, "coins": 0, "coin_limit": 0}
        level = clan_level(self._clan(db, clan_id)["honor_point"])
        limit = sum(row["GoldLimitImproved"] for row in tables.rows("ClanLevel") if row["Level"] <= level["Level"])
        return {"exp": level["ExpBuffFactor"], "coins": level["GoldBuffFactor"], "coin_limit": limit}
