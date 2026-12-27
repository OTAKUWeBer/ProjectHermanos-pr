from __future__ import annotations

from . import art, events

AD_ROYALE, AD_ROYALE_BACKDROP, AD_ROYALE_BACKDROP_EXTRA = 3, 14, 15
ROYALE_CHESTS = (4, 5, 6)
TAB_KEY = 100
TURNTABLE_KEY = 10000
ALWAYS = {"ad_start_time": "2018-01-01 00:00:00", "ad_end_time": "2099-12-31 23:59:59"}


def royale_adverts() -> list[dict[str, object]]:
    found = []
    for chest_id in ROYALE_CHESTS:
        for sub_type, image in (
            (chest_id, f"royale_poster_{chest_id}.jpg"),
            (chest_id * TAB_KEY + 1, f"royale_tab_{chest_id}.png"),
            (chest_id * TURNTABLE_KEY + 1, f"royale_turntable_{chest_id}.jpg"),
        ):
            found.append({"id": sub_type, "type": AD_ROYALE, "sub_type": sub_type, "image": image, "go_pos": events.GO_GACHA})
    for kind in (AD_ROYALE_BACKDROP, AD_ROYALE_BACKDROP_EXTRA):
        found.append({"id": kind, "type": kind, "image": "royale_backdrop.jpg"})
    return found


def advert_list(language: str = "en") -> dict[str, object]:
    return {"advert_items": [
        {**{key: value for key, value in row.items() if key != "image"},
         "sort_id": order, "language": language, "advertisment_url": art.url(row["image"]), **ALWAYS}
        for order, row in enumerate(royale_adverts() + events.lobby_adverts(), 1)
    ]}
