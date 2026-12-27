from __future__ import annotations

from collections.abc import Callable
import logging

from . import adverts, codec, events, pets
from .accounts import Accounts
from .attendance import Attendance
from .boards import Boards
from .elitepass import ElitePass
from .events import Events
from .exchange import ExchangeStores
from .gacha import LuckRoyale
from .gifts import Gifts
from .guild import Guild
from .income import Income
from .ledger import Ledger
from .loadouts import Loadouts
from .mailbox import Mailbox
from .pets import Pets
from .social import Social
from .store import Store


class Lobby:

    def __init__(self, store, push: Callable[[int, int, int, bytes], bool], region: str) -> None:
        self.store = store
        self.region = region
        self.ledger = Ledger(store, push)
        self.loadouts = Loadouts(self.ledger)
        self.elite_pass = ElitePass(self.ledger)
        self.events = Events(self.ledger)
        self.royale = LuckRoyale(self.ledger, self.elite_pass)
        self.mails = Mailbox(self.ledger)
        self.guild = Guild(self.ledger, self.mails, region)
        self.income = Income(self.ledger, self.elite_pass, self.guild)
        self.accounts = Accounts(self.ledger, region)
        self.features = (
            self.elite_pass, self.events, self.royale, Store(self.ledger), ExchangeStores(self.ledger), Social(self.ledger, self.royale, region),
            self.mails, self.guild, self.income, Attendance(self.ledger, self.guild), Pets(self.ledger, region), Gifts(self.ledger, self.mails, self.guild),
            Boards(self.ledger, self.elite_pass, self.guild, region), self.accounts,
        )
        self.routes = {tail: route for feature in self.features for tail, route in feature.routes().items()}
        for tail in ("getads", "getadvert"):
            self.routes[tail] = (None, "GetAdvertRes", lambda account_id, _: adverts.advert_list())
        self.routes["logingetsplash"] = (None, "LoginSplashRes", lambda account_id, _: self.splash(account_id))

    def dispatch(self, tail: str, account_id: int, body: bytes) -> tuple[bytes, str]:
        request, response, handler = self.routes[tail]
        values = codec.decode(request, body) if request else {}
        result = handler(account_id, values)
        if isinstance(result, bytes):
            return result, response
        return (codec.encode(response, result) if response else b""), response or "Empty"

    def splash(self, account_id: int) -> dict[str, object]:
        return {
            "accouncement_res": events.announcements(self.region),
            "splash_res": events.splash_banners(self.region),
            "activity_info_res": self.events.progress(account_id),
        }

    def battle_profile(self, account_id: int, nickname: str) -> dict[str, object]:
        elite = self.elite_pass.summary(account_id)
        return {
            **self.store.battle_player_profile(account_id, nickname),
            "has_elite_pass": elite["owned_pass"],
            "ep_badge_cnt": elite["badge_cnt"],
            "ep_badge_id": elite["ep_badge"],
            "ep_gold_bonus": elite["gold_limit_improved"],
            "show_rank": self.accounts.shows_rank(account_id),
            "pet": pets.carried(self.store, account_id),
        }

    def match_profile(self, account_id: int, nickname: str, with_loadouts: bool) -> dict[str, object]:
        profile = self.battle_profile(account_id, nickname)
        carried = self.loadouts.expend(account_id, profile["loadouts"]) if with_loadouts else []
        return {**profile, "loadouts": carried}

    def record_match(self, account_id: int, stats: dict[str, object]) -> dict[str, object]:
        report = self.income.settle(account_id, stats)
        progress = self.store.record_match_result(account_id, stats)
        stats["report"] = report
        self.on_match(account_id, stats)
        report.update(self.income.rank_up(account_id, progress))
        return {**progress, "income": self.income.message(stats, progress, report)}

    def on_match(self, account_id: int, stats: dict[str, object]) -> None:
        if stats["custom"]:
            return
        clan_id = self.store.account_progress(account_id)["clan_id"]
        mates = [mate for mate in stats["teammates"] if mate]
        stats = {
            **stats,
            "with_clan": clan_id and any(self.store.account_progress(m)["clan_id"] == clan_id for m in mates if self._is_human(m)),
            "with_friend": bool(set(mates) & set(self.store.friend_ids(account_id))),
        }
        with self.ledger.open(account_id) as account:
            for feature in self.features:
                if hasattr(feature, "on_match"):
                    feature.on_match(account, stats)
        self.events.push_progress(account_id)
        logging.info("LOBBY match recorded account=%d rank=%s", account_id, stats["rank"])

    def _is_human(self, account_id: int) -> bool:
        with self.store._connect() as db:
            return db.execute("SELECT 1 FROM wallet WHERE account_id=?", (account_id,)).fetchone() is not None
