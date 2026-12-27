from __future__ import annotations

import json

from . import clock, codec
from .gacha import LuckRoyale
from .ledger import Ledger

MARQUEES = json.loads((codec.ASSET_DIR / "lobby-social.json").read_text(encoding="utf-8"))["marquees"]
OPEN_FROM, OPEN_UNTIL = "2018-12-01 00:00:00", "2037-12-31 23:59:59"


class Social:

    def __init__(self, ledger: Ledger, royale: LuckRoyale, region: str) -> None:
        self.ledger = ledger
        self.royale = royale
        self.region = region

    def routes(self) -> dict[str, tuple]:
        return {
            "logingetbroadcast": (None, "LoginBroadcastRes", lambda account_id, _: {
                "scroll_res": self.marquees(), "broadcast_res": self.broadcasts(account_id),
            }),
            "getscrollmarquee": (None, "ScrollMarqueeRes", lambda account_id, _: self.marquees()),
            "getbroadcastlist": (None, "GetBroadcastListRes", lambda account_id, _: self.broadcasts(account_id)),
        }

    def marquees(self) -> dict[str, object]:
        return {"scrollMarquees": [
            {
                "language": row["language"], "order_in_this_language": order, "content": row["content"],
                "start_time": int(clock.parse(OPEN_FROM).timestamp()), "end_time": int(clock.parse(OPEN_UNTIL).timestamp()),
                "region": self.region, "gos_pos": row["gos_pos"], "gos_url": row["gos_url"],
            }
            for order, row in enumerate(MARQUEES, 1)
        ]}

    def broadcasts(self, account_id: int) -> dict[str, object]:
        enabled, closed = self.ledger.store.get_broadcast_state(account_id)
        return {
            "broadcast_messages": [win for win in self.royale.recent_wins() if win["source_id"] not in closed],
            "silence_show_switch": not enabled,
        }
