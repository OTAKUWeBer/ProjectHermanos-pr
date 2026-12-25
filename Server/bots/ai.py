from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Callable

from .nav import advance_bot_walk, find_cover_pos, has_los
from .profiles import DIFFICULTIES, PERSONALITIES, pick_bot_cosmetics, pick_difficulty, pick_personality

if TYPE_CHECKING:
    from battle import MatchRoom, Participant

SLOT_WEAPON_P1 = 0
SLOT_WEAPON_P2 = 1
SLOT_WEAPON_S1 = 2
SLOT_EXPLOSIVE = 3
SLOT_WEAPON_M1 = 4
SLOT_HELMET = 5
SLOT_BAG = 6
SLOT_VEST = 7
SLOT_CAMOUFLAGE = 11

PHYSX_WALKING = 0
PHYSX_FALLING = 1
PHYSX_PARACHUTING = 2
PHYSX_ONBOARD = 3
PHYSX_SKYDIVING = 4
PHYSX_SWIMMING = 6

POSE_STANDING = 0
POSE_CROUCHING = 1
POSE_DASHING = 2
POSE_CREEPING = 3
POSE_SKYDIVING = 5
POSE_KNOCKDOWN = 8
POSE_HIGHFALLING = 10

BOT_NAMES = [
    "ShadowFox", "IronWolf", "ViperStrike", "BlazeHawk", "FrostBite",
    "GhostRider", "StormBreaker", "NightOwl", "CrimsonFang", "ThunderBolt",
    "CyberKnight", "LoneRanger", "ApexPredator", "SilverBullet", "DarkPhoenix",
    "CobaltVortex", "SilentBlade", "TitanFury", "NeonReaper", "ArcticSniper",
    "VenomClaw", "AlphaOmega", "RogueAgent", "SolarFlare", "PhantomAce",
    "SteelValkyrie", "ObsidianWolf", "InfernoRex", "TurboFalcon", "OmegaZero",
    "NovaHunter", "PulseRunner", "KobraKai", "DeltaForce", "HawkEye",
    "RavenClaw", "FrostNova", "BlitzKrieg", "WraithKing", "VoltEdge",
    "DuskWalker", "EmberStrike", "GlacierByte", "SandStorm", "RapidFire",
    "VortexZero", "MagmaCore", "IroncladX", "GhostRecon", "Hyperion",
]


def make_player_id(team_id: int, short_id: int) -> int:
    return ((team_id & 0xFF) << 24) | (short_id & 0xFF)


def player_team_id(player_id: int) -> int:
    return (player_id >> 24) & 0xFF


def player_short_id(player_id: int) -> int:
    return player_id & 0xFF


def team_size_for_group_mode(group_mode: int) -> int:
    if group_mode <= 0:
        return 1
    if group_mode == 1:
        return 2
    if group_mode == 2:
        return 3
    return 4


def assign_bot_schedule(
    airline_start: tuple[float, float, float],
    airline_end: tuple[float, float, float],
    fly_duration: float,
    ground_points: list[tuple[float, float, float]],
    terrain_fn: Callable[[float, float], float],
    anchor: tuple[float, float, float] | None = None,
    avoid_points: list[tuple[float, float]] | None = None,
) -> tuple[float, tuple[float, float, float]]:
    if anchor is not None:
        ang = random.uniform(0.0, math.tau)
        dist = random.uniform(10.0, 28.0)
        tx = anchor[0] + math.cos(ang) * dist
        tz = anchor[2] + math.sin(ang) * dist
        ty = terrain_fn(tx, tz)
    else:
        chosen = None
        if avoid_points and len(ground_points) > 1:
            best_d2 = -1.0
            for gp in random.sample(ground_points, min(24, len(ground_points))):
                gx, gz = float(gp[0]), float(gp[2])
                min_d2 = min((gx - ax) ** 2 + (gz - az) ** 2 for ax, az in avoid_points)
                if min_d2 >= 75.0 * 75.0:
                    chosen = gp
                    break
                if min_d2 > best_d2:
                    best_d2 = min_d2
                    chosen = gp
        if chosen is None:
            chosen = random.choice(ground_points)
        tx = float(chosen[0]) + random.uniform(-14.0, 14.0)
        tz = float(chosen[2]) + random.uniform(-14.0, 14.0)
        ty = terrain_fn(tx, tz)

    ax, az = float(airline_start[0]), float(airline_start[2])
    bx, bz = float(airline_end[0]), float(airline_end[2])
    dx, dz = bx - ax, bz - az
    len2 = dx * dx + dz * dz
    if len2 > 1.0:
        proj = ((tx - ax) * dx + (tz - az) * dz) / len2
        proj = max(0.08, min(0.88, proj + random.uniform(-0.04, 0.04)))
    else:
        proj = random.uniform(0.12, 0.84)
    eject_t = max(1.8, min(fly_duration - 2.2, proj * fly_duration))
    return eject_t, (tx, max(0.5, ty), tz)


def build_bot_roster(
    *,
    count: int,
    room_type: int,
    group_mode: int,
    cosmetic_pools: dict,
    ranks: list[dict],
    waiting_island: dict,
    spec: dict,
    terrain_fn: Callable[[float, float], float],
    participant_cls: type[Participant],
    alloc_uid: Callable[[], int],
    human_team_id: int = 1,
) -> list[Participant]:
    pools = cosmetic_pools or {}
    names = list(BOT_NAMES)
    random.shuffle(names)
    rank_ids = [int(r.get("Rank", 1)) for r in ranks] or [1, 2, 3, 4]

    wi = waiting_island or {}
    wi_center = wi.get("center", [-31.26, 20.93, -60.78])
    wi_spawns = wi.get("spawns", [])
    bounds = wi.get("deck_bounds", {"x": [-54.0, -13.0], "z": [-88.0, -48.0], "y": 20.93})
    deck_y = float(wi_spawns[0][1]) if wi_spawns else float(bounds.get("y", wi_center[1]))

    tsize = team_size_for_group_mode(group_mode)
    al_start, al_end = spec["airline"]
    fly_dur = float(spec.get("fly_sec", 30.0))
    ground = spec["ground"]
    zones = spec.get("zones") or []
    if zones:
        z0 = zones[0]
        zcx, zcz, zr = float(z0[1]), float(z0[2]), float(z0[3])
        filtered = [gp for gp in ground if math.hypot(float(gp[0]) - zcx, float(gp[2]) - zcz) <= zr * 1.05]
        if filtered:
            ground = filtered
    max_hp = int(spec.get("player_max_hp", 200))

    human_teammates_needed = max(0, tsize - 1)
    team_anchors: dict[int, tuple[float, float, float]] = {}
    used_drop_pts: list[tuple[float, float]] = []
    out: list[Participant] = []

    for idx in range(count):
        short_id = idx + 2
        if idx < human_teammates_needed:
            team_id = human_team_id
            team_index = idx + 2
        else:
            enemy_idx = idx - human_teammates_needed
            if tsize == 1:
                team_id = 2 + enemy_idx
                team_index = 1
            else:
                team_id = 2 + (enemy_idx // tsize)
                team_index = (enemy_idx % tsize) + 1

        pid = make_player_id(team_id, short_id)
        uid_bot = 2_000_000 + short_id
        difficulty = pick_difficulty()
        personality = "medic_support" if (team_id == human_team_id and idx == 0) else pick_personality()
        diff_cfg = DIFFICULTIES[difficulty]
        is_female = (idx % 2 == 1)
        avatars = pools.get("avatars_female" if is_female else "avatars_male", []) or [101000001]
        avatar_id = int(random.choice(avatars))
        cosmetics = pick_bot_cosmetics(pools, difficulty, is_female)
        banner_id = int(random.choice(pools.get("banners", [901000001]) or [901000001]))
        head_pic = int(random.choice(pools.get("head_pics", [902000001]) or [902000001]))

        if room_type == 0:
            if wi_spawns:
                sp = random.choice(wi_spawns)
                bx = float(sp[0]) + random.uniform(-3.0, 3.0)
                bz = float(sp[2]) + random.uniform(-3.0, 3.0)
                by = float(sp[1])
            else:
                bx = random.uniform(float(bounds["x"][0]) + 2.0, float(bounds["x"][1]) - 2.0)
                bz = random.uniform(float(bounds["z"][0]) + 2.0, float(bounds["z"][1]) - 2.0)
                by = deck_y
            pos = [bx, by, bz]
            pstate = PHYSX_WALKING
            eject_t = 0.0
            land_target = (bx, by, bz)
        else:
            pos = [float(al_start[0]), float(al_start[1]), float(al_start[2])]
            pstate = PHYSX_ONBOARD
            anchor = team_anchors.get(team_id)
            eject_t, land_target = assign_bot_schedule(
                al_start,
                al_end,
                fly_dur,
                ground,
                terrain_fn,
                anchor=anchor,
                avoid_points=used_drop_pts if anchor is None else None,
            )
            if team_id not in team_anchors:
                team_anchors[team_id] = land_target
                used_drop_pts.append((land_target[0], land_target[2]))

        fist_uid = alloc_uid()
        lvl_lo, lvl_hi = diff_cfg["levels"]
        bot = participant_cls(
            user_id=uid_bot,
            player_id=pid,
            rep_id=short_id,
            nickname=names[idx % len(names)] if idx < len(names) else f"Player{short_id}",
            is_bot=True,
            team_index=team_index,
            profile={
                "avatar_id": avatar_id,
                "clothes": cosmetics["clothes"],
                "banner_id": banner_id,
                "head_pic": head_pic,
                "clan_name": "",
                "season_rank": random.choice(rank_ids),
                "level": random.randint(lvl_lo, lvl_hi),
                "slots": cosmetics["slots"],
                "shows": cosmetics["shows"],
                "skills": cosmetics["skills"],
                "has_elite_pass": cosmetics["has_elite_pass"],
                "ep_badge_cnt": cosmetics["ep_badge_cnt"],
                "emotes": cosmetics["emotes"],
                "bot_difficulty": difficulty,
                "bot_personality": personality,
            },
            pos=pos,
            rot=[0.0, random.uniform(0.0, 360.0), 0.0],
            physx_state=pstate,
            physx_pose=POSE_STANDING,
            hp=max_hp,
            max_hp=max_hp,
            ep=0,
            max_ep=200,
            item_on_hand=1,
            equipments=[(SLOT_WEAPON_M1, 1, fist_uid)],
            inventory={fist_uid: (1, 1, 0)},
            target_pos=land_target,
            eject_t=eject_t,
            next_ai_action_t=random.uniform(0.6, 2.5),
            next_emote_t=random.uniform(5.0, 14.0),
            pet_id=(5000 + short_id) if cosmetics["pet_data_id"] > 0 else 0,
            pet_data_id=cosmetics["pet_data_id"],
        )
        out.append(bot)
    return out


def step_waiting_bots(
    room: MatchRoom,
    dt: float,
    wi_bounds: dict,
    rudp_emotion_cmd: int,
    write_emotion_fn: Callable[[int, int], bytes],
) -> None:
    xmin = float(wi_bounds["x"][0]) + 2.0
    xmax = float(wi_bounds["x"][1]) - 2.0
    zmin = float(wi_bounds["z"][0]) + 2.0
    zmax = float(wi_bounds["z"][1]) - 2.0
    wi_spawns = room.cfg.waiting_island.get("spawns", []) if hasattr(room.cfg, "waiting_island") else []
    wy = float(wi_spawns[0][1]) if wi_spawns else float(wi_bounds.get("y", 20.93))
    humans = [h for h in room.players.values() if not h.is_bot and h.alive]
    primary_human = humans[0] if humans else None

    for p in room.players.values():
        if not p.is_bot:
            continue
        pers = p.profile.get("bot_personality", "tactical")
        diff = p.profile.get("bot_difficulty", "normal")
        p.next_ai_action_t -= dt
        if p.next_ai_action_t <= 0.0:
            if pers == "medic_support" and primary_human is not None:
                ang = random.uniform(0.0, math.tau)
                rad = random.uniform(2.5, 6.5)
                tx, tz = room.cfg.nearest_clear(
                    "WaitingIsland",
                    max(xmin, min(xmax, primary_human.pos[0] + math.cos(ang) * rad)),
                    max(zmin, min(zmax, primary_human.pos[2] + math.sin(ang) * rad)),
                    6,
                )
                p.next_ai_action_t = random.uniform(2.5, 5.0)
            elif pers == "sniper":
                cx = xmin + 3.0 if random.random() < 0.5 else xmax - 3.0
                cz = random.uniform(zmin + 3.0, zmax - 3.0)
                tx, tz = room.cfg.nearest_clear("WaitingIsland", cx, cz, 6)
                p.next_ai_action_t = random.uniform(4.5, 8.5)
            else:
                tx, tz = room.cfg.nearest_clear(
                    "WaitingIsland",
                    random.uniform(xmin, xmax),
                    random.uniform(zmin, zmax),
                    6,
                )
                p.next_ai_action_t = random.uniform(2.0, 5.5)
            p.target_pos = (tx, wy, tz)
            p.nav_path.clear()

        dist = math.hypot(p.target_pos[0] - p.pos[0], p.target_pos[2] - p.pos[2])
        if dist > 0.7:
            spd = 3.9 if pers == "rusher" else 3.0
            if not advance_bot_walk(
                room.cfg,
                "WaitingIsland",
                p,
                p.target_pos[0],
                p.target_pos[2],
                spd,
                dt,
                lambda _x, _z: wy,
            ):
                p.next_ai_action_t = random.uniform(1.0, 2.5)
                p.physx_pose = POSE_STANDING
            else:
                p.physx_pose = POSE_DASHING if pers == "rusher" else POSE_STANDING
        else:
            p.vel = [0.0, 0.0, 0.0]
            if pers == "medic_support" and primary_human is not None:
                dx_h = primary_human.pos[0] - p.pos[0]
                dz_h = primary_human.pos[2] - p.pos[2]
                yaw_h = math.degrees(math.atan2(dx_h, dz_h)) % 360.0
                p.rot = [0.0, yaw_h, 0.0]
                p.aim_xz = yaw_h
                p.physx_pose = POSE_CROUCHING if random.random() < 0.45 else POSE_STANDING
            elif pers == "sniper":
                p.physx_pose = POSE_CROUCHING if random.random() < 0.60 else POSE_STANDING
            else:
                p.physx_pose = POSE_CROUCHING if random.random() < 0.25 else POSE_STANDING

        p.next_emote_t -= dt
        if p.next_emote_t <= 0.0:
            p.next_emote_t = random.uniform(5.0, 10.0) if diff == "pro" else random.uniform(8.0, 18.0)
            emotes = p.profile.get("emotes") or [909000001, 909000002, 909000003, 909000004]
            room._broadcast_rudp(
                rudp_emotion_cmd,
                write_emotion_fn(p.player_id, int(random.choice(emotes))),
                reliable=True,
            )


def _step_bot_airborne(
    room: MatchRoom,
    p: Participant,
    dt: float,
    elapsed: float,
    plane_pos: tuple[float, float, float],
    terrain_y: float,
) -> None:
    if p.physx_state == PHYSX_ONBOARD:
        p.pos = [plane_pos[0], plane_pos[1], plane_pos[2]]
        p.vel = [0.0, 0.0, 0.0]
        p.physx_pose = POSE_STANDING
        if elapsed >= p.eject_t:
            p.physx_state = PHYSX_SKYDIVING
            p.physx_pose = POSE_SKYDIVING
            p.vel = [0.0, -30.0, 0.0]
        return

    tx, _ty, tz = p.target_pos
    dx = tx - p.pos[0]
    dz = tz - p.pos[2]
    dist = math.hypot(dx, dz)
    if p.physx_state == PHYSX_SKYDIVING:
        h_spd = 15.0
        v_spd = 34.0
        if dist > 2.0:
            p.pos[0] += (dx / dist) * min(dist, h_spd * dt)
            p.pos[2] += (dz / dist) * min(dist, h_spd * dt)
            yaw = math.degrees(math.atan2(dx, dz)) % 360.0
            p.rot = [0.0, yaw, 0.0]
            p.aim_xz = yaw
        p.pos[1] -= v_spd * dt
        p.vel = [(dx / dist) * h_spd if dist > 2.0 else 0.0, -v_spd, (dz / dist) * h_spd if dist > 2.0 else 0.0]
        if p.pos[1] <= terrain_y + 110.0:
            p.physx_state = PHYSX_PARACHUTING
            p.physx_pose = POSE_HIGHFALLING
    elif p.physx_state == PHYSX_PARACHUTING:
        h_spd = 9.5
        v_spd = 12.5
        if dist > 1.5:
            p.pos[0] += (dx / dist) * min(dist, h_spd * dt)
            p.pos[2] += (dz / dist) * min(dist, h_spd * dt)
            yaw = math.degrees(math.atan2(dx, dz)) % 360.0
            p.rot = [0.0, yaw, 0.0]
            p.aim_xz = yaw
        p.pos[1] -= v_spd * dt
        p.vel = [(dx / dist) * h_spd if dist > 1.5 else 0.0, -v_spd, (dz / dist) * h_spd if dist > 1.5 else 0.0]
        if p.pos[1] <= terrain_y + 0.5:
            map_key = "Azores" if room.spec.get("is_azores") else "Paradise"
            cx, cz = room.cfg.nearest_clear(map_key, p.pos[0], p.pos[2], 8)
            p.pos[0] = cx
            p.pos[2] = cz
            p.pos[1] = room.cfg.terrain_y(bool(room.spec.get("is_azores")), cx, cz)
            p.vel = [0.0, 0.0, 0.0]
            p.physx_state = PHYSX_WALKING
            p.physx_pose = POSE_STANDING
            p.nav_path.clear()
            p.next_ai_action_t = random.uniform(0.3, 1.4)


VEST_TIER = {307: 1, 301: 2, 302: 3, 303: 4, 309: 5}
HELMET_TIER = {308: 1, 304: 2, 305: 3, 306: 4}
WEAK_GUNS = {1, 3, 9, 10, 16, 17, 25, 27}
SNIPER_GUNS = {4, 18, 21, 26}
SHOTGUN_GUNS = {5, 20, 29}
SMG_GUNS = {7, 8, 13, 15, 32}


def _weapon_profile(did: int, dcfg: dict) -> tuple[tuple[float, float], tuple[int, int], float]:
    if did in SNIPER_GUNS:
        return (0.75, 1.15), (1, 2), 0.12
    if did in SHOTGUN_GUNS:
        return (0.38, 0.55), (1, 2), 0.04
    if did in SMG_GUNS:
        return (0.09, 0.13), (4, 6), 0.0
    return dcfg["shot_dt"], dcfg["burst"], 0.0


def _active_weapon(p: Participant) -> tuple[int, int, int]:
    if p.item_on_hand > 100 and p.item_on_hand in p.inventory:
        did, _c, clip = p.inventory[p.item_on_hand]
        return p.item_on_hand, did, clip
    for s, did, uid in p.equipments:
        if s in (SLOT_WEAPON_P1, SLOT_WEAPON_P2) and uid in p.inventory:
            return uid, did, p.inventory[uid][2]
    return p.item_on_hand, 1, 0


def _bot_try_loot_nearby(
    room: MatchRoom,
    p: Participant,
    st: dict,
    weapons_meta: dict[int, tuple[str, int, int, int]],
    equip_durability: dict[int, int],
    rudp_del_pickup_cmd: int,
    encode_del_pickup_fn: Callable[[int, int, int, int, int], bytes],
) -> None:
    px, pz = p.pos[0], p.pos[2]
    cur_vest_did = next((did for s, did, _ in p.equipments if s == SLOT_VEST), 0)
    cur_helm_did = next((did for s, did, _ in p.equipments if s == SLOT_HELMET), 0)
    cur_vest_tier = VEST_TIER.get(cur_vest_did, 0) if p.vest_durability > 0 else 0
    cur_helm_tier = HELMET_TIER.get(cur_helm_did, 0) if p.helmet_durability > 0 else 0
    p1_did = next((did for s, did, _ in p.equipments if s == SLOT_WEAPON_P1), 0)
    p2_did = next((did for s, did, _ in p.equipments if s == SLOT_WEAPON_P2), 0)

    chosen_uid = 0
    for uid, it in list(room.pickups.items()):
        did = it.data_id
        is_gun = did in weapons_meta and did >= 2 and (
            p1_did == 0
            or p2_did == 0
            or (did not in WEAK_GUNS and (p1_did in WEAK_GUNS or p2_did in WEAK_GUNS))
        )
        is_vest = did in VEST_TIER and VEST_TIER[did] > cur_vest_tier
        is_helm = did in HELMET_TIER and HELMET_TIER[did] > cur_helm_tier
        is_med = did == 102 and st["medkits"] < 4
        is_gloo = did == 1201 and st["gloo_walls"] < 4
        is_grenade = did in (601, 602, 603) and st["grenades"] < 3
        is_ammo = 201 <= did <= 208 and sum(c for d, c, _ in p.inventory.values() if 201 <= d <= 208) < 90
        if not (is_gun or is_vest or is_helm or is_med or is_gloo or is_grenade or is_ammo):
            continue
        if (it.pos[0] - px) ** 2 + (it.pos[2] - pz) ** 2 <= 36.0:
            chosen_uid = uid
            break
    if chosen_uid == 0:
        return
    it = room.pickups.pop(chosen_uid, None)
    if it is None:
        return
    room._broadcast_rudp(
        rudp_del_pickup_cmd,
        encode_del_pickup_fn(it.unique_id, it.data_id, it.count, it.container_obj_id, it.container_type),
        reliable=True,
    )
    did = it.data_id
    if did in VEST_TIER:
        p.vest_durability = equip_durability.get(did, 190)
        room._equip_item(p, SLOT_VEST, chosen_uid, did, p.vest_durability)
    elif did in HELMET_TIER:
        p.helmet_durability = equip_durability.get(did, 70)
        room._equip_item(p, SLOT_HELMET, chosen_uid, did, p.helmet_durability)
    elif did == 102:
        st["medkits"] = min(5, st["medkits"] + max(1, it.count))
        p.inventory[chosen_uid] = (did, max(1, it.count), 0)
    elif did == 1201:
        st["gloo_walls"] = min(5, st["gloo_walls"] + max(1, it.count))
    elif did in (601, 602, 603):
        st["grenades"] = min(4, st["grenades"] + max(1, it.count))
    elif 201 <= did <= 208:
        p.inventory[chosen_uid] = (did, max(1, it.count), 0)
    elif did in weapons_meta and did >= 2:
        if p1_did == 0 or p1_did in WEAK_GUNS:
            slot = SLOT_WEAPON_P1
        else:
            slot = SLOT_WEAPON_P2
        clip = it.runtime_value if it.runtime_value > 0 else (weapons_meta.get(did, ("gun", 30, 201, 25))[1] or 30)
        p.inventory[chosen_uid] = (did, 1, clip)
        room._equip_item(p, slot, chosen_uid, did, clip)


_BOT_COMBAT: dict[tuple[int, int], dict] = {}


def _combat_state(room: MatchRoom, p: Participant) -> dict:
    key = (id(room), p.player_id)
    st = _BOT_COMBAT.get(key)
    if st is None:
        diff = p.profile.get("bot_difficulty", "normal")
        pers = p.profile.get("bot_personality", "tactical")
        dcfg = DIFFICULTIES.get(diff, DIFFICULTIES["normal"])
        st = {
            "difficulty": diff,
            "personality": pers,
            "cd": random.uniform(*dcfg["cd"]),
            "burst": 0,
            "shot_t": 0.0,
            "target_pid": 0,
            "last_enemy_pos": None,
            "strafe_sign": random.choice((-1, 1)),
            "strafe_t": random.uniform(0.8, 1.6),
            "loot_t": 0.0,
            "medkits": 0,
            "gloo_walls": 0,
            "grenades": 0,
            "heal_cd": 0.0,
            "heal_channel_t": 0.0,
            "reload_t": 0.0,
            "reload_wuid": 0,
            "gloo_cd": 0.0,
            "grenade_cd": random.uniform(4.0, 9.0),
            "drop_cd": random.uniform(6.0, 14.0),
            "emote_cd": random.uniform(4.0, 10.0),
            "cover_pos": None,
            "cover_t": 0.0,
            "last_hp": p.hp,
            "last_kills": p.kills,
            "last_attacker_pos": None,
        }
        _BOT_COMBAT[key] = st
    return st


def _prune_combat_state(room: MatchRoom) -> None:
    rid = id(room)
    if room.ended:
        for k in [k for k in _BOT_COMBAT if k[0] == rid]:
            _BOT_COMBAT.pop(k, None)
        return
    for k in [k for k in _BOT_COMBAT if k[0] == rid]:
        p = room.players.get(k[1])
        if p is None or not p.alive:
            _BOT_COMBAT.pop(k, None)


def _nearest_weapon_pos(
    room: MatchRoom,
    px: float,
    pz: float,
    weapons_meta: dict[int, tuple[str, int, int, int]],
    max_dist: float = 48.0,
) -> tuple[float, float] | None:
    best: tuple[float, float] | None = None
    best_d2 = max_dist * max_dist
    for it in room.pickups.values():
        if it.data_id not in weapons_meta or it.data_id < 2:
            continue
        d2 = (it.pos[0] - px) ** 2 + (it.pos[2] - pz) ** 2
        if d2 < best_d2:
            best_d2 = d2
            best = (it.pos[0], it.pos[2])
    return best


def _find_nearest_enemy(
    room: MatchRoom,
    shooter: Participant,
    max_dist: float,
    cfg,
    map_key: str,
) -> tuple[Participant | None, float]:
    shooter_tid = player_team_id(shooter.player_id)
    best: Participant | None = None
    best_d2 = max_dist * max_dist
    sx, sz = shooter.pos[0], shooter.pos[2]
    for other in room.players.values():
        if not other.alive or other.knocked or other.player_id == shooter.player_id:
            continue
        if player_team_id(other.player_id) == shooter_tid:
            continue
        if other.physx_state not in (PHYSX_WALKING, PHYSX_SWIMMING):
            continue
        d2 = (other.pos[0] - sx) ** 2 + (other.pos[2] - sz) ** 2
        if d2 < best_d2 and has_los(cfg, map_key, sx, sz, other.pos[0], other.pos[2], room.icewalls):
            best_d2 = d2
            best = other
    return best, math.sqrt(best_d2) if best is not None else 9999.0


def _find_knocked_teammate(room: MatchRoom, bot: Participant, max_dist: float) -> Participant | None:
    tid = player_team_id(bot.player_id)
    best: Participant | None = None
    best_d2 = max_dist * max_dist
    for other in room.players.values():
        if not other.alive or not other.knocked or other.player_id == bot.player_id:
            continue
        if player_team_id(other.player_id) != tid:
            continue
        if other.rescuer_pid > 0 and other.rescuer_pid != bot.player_id:
            continue
        d2 = (other.pos[0] - bot.pos[0]) ** 2 + (other.pos[2] - bot.pos[2]) ** 2
        if d2 < best_d2:
            best_d2 = d2
            best = other
    return best


def step_battle_bots(
    room: MatchRoom,
    dt: float,
    elapsed: float,
    plane_pos: tuple[float, float, float],
    weapons_meta: dict[int, tuple[str, int, int, int]],
    weapons_pool: list[int],
    equip_durability: dict[int, int],
    rudp_start_fire_cmd: int,
    rudp_stop_fire_cmd: int,
    write_fire_fn: Callable[[int, int], bytes],
    write_stop_fire_fn: Callable[[int, int], bytes],
    rudp_del_pickup_cmd: int,
    encode_del_pickup_fn: Callable[[int, int, int, int, int], bytes],
) -> None:
    is_azores = bool(room.spec.get("is_azores"))
    map_key = "Azores" if is_azores else "Paradise"
    humans = [h for h in room.players.values() if not h.is_bot and h.alive]
    primary_human = humans[0] if humans else None
    landed_all = [
        q for q in room.players.values()
        if q.alive and not q.knocked and q.physx_state in (PHYSX_WALKING, PHYSX_SWIMMING)
    ]

    for p in list(room.players.values()):
        if not p.alive or not p.is_bot:
            continue

        ty = room.cfg.terrain_y(is_azores, p.pos[0], p.pos[2])
        if p.physx_state in (PHYSX_ONBOARD, PHYSX_SKYDIVING, PHYSX_PARACHUTING):
            _step_bot_airborne(room, p, dt, elapsed, plane_pos, ty)
            continue

        if p.knocked:
            p.vel = [0.0, 0.0, 0.0]
            p.physx_pose = POSE_KNOCKDOWN
            if p.firing:
                p.firing = False
                rem_ammo = p.inventory.get(p.item_on_hand, (1, 1, 0))[2] if p.item_on_hand > 100 else 0
                room._broadcast_rudp(rudp_stop_fire_cmd, write_stop_fire_fn(p.player_id, max(0, rem_ammo)), reliable=True)
            continue

        st = _combat_state(room, p)
        dcfg = DIFFICULTIES.get(st["difficulty"], DIFFICULTIES["normal"])
        pcfg = PERSONALITIES.get(st["personality"], PERSONALITIES["tactical"])

        for k_cd in ("heal_cd", "gloo_cd", "grenade_cd", "drop_cd", "emote_cd", "cover_t"):
            if st[k_cd] > 0.0:
                st[k_cd] = max(0.0, st[k_cd] - dt)

        took_damage = p.hp < st["last_hp"]
        st["last_hp"] = p.hp

        if p.kills > st["last_kills"]:
            st["last_kills"] = p.kills
            if st["emote_cd"] <= 0.0 and random.random() < dcfg["emote_chance"]:
                near_e, _ = _find_nearest_enemy(room, p, 22.0, room.cfg, map_key)
                if near_e is None and hasattr(room, "bot_play_emote"):
                    st["emote_cd"] = 12.0
                    emotes = p.profile.get("emotes") or [909000001, 909000002]
                    room.bot_play_emote(p, int(random.choice(emotes)))

        if p.vehicle_id > 0:
            v = room.vehicles.get(p.vehicle_id)
            if v is not None and not v.is_dead:
                dist_z = math.hypot(v.pos[0] - room.inner_center[0], v.pos[2] - room.inner_center[1])
                if took_damage or dist_z <= max(20.0, room.inner_radius * 0.65):
                    if hasattr(room, "bot_exit_vehicle"):
                        room.bot_exit_vehicle(p)
                else:
                    p.next_ai_action_t -= dt
                    if p.next_ai_action_t <= 0.0:
                        roads = room.spec.get("road_points") or room.spec["ground"]
                        wp = random.choice(roads)
                        wx, wz = float(wp[0]), float(wp[2])
                        wy = room.cfg.terrain_y(is_azores, wx, wz)
                        p.target_pos = (wx, wy, wz)
                        p.next_ai_action_t = random.uniform(4.0, 9.0)
                    tx, _ty, tz = p.target_pos
                    dx, dz = tx - v.pos[0], tz - v.pos[2]
                    dist = math.hypot(dx, dz)
                    if dist > 2.0:
                        spd = 11.5
                        v.pos[0] += (dx / dist) * min(dist, spd * dt)
                        v.pos[2] += (dz / dist) * min(dist, spd * dt)
                        v.pos[1] = room.cfg.terrain_y(is_azores, v.pos[0], v.pos[2]) + 0.35
                        p.pos = [v.pos[0], v.pos[1], v.pos[2]]
                        yaw = math.degrees(math.atan2(dx, dz)) % 360.0
                        p.rot = [0.0, yaw, 0.0]
                        p.aim_xz = yaw
                    continue

        has_gun = any(s in (SLOT_WEAPON_P1, SLOT_WEAPON_P2) for s, _, _ in p.equipments)
        st["loot_t"] -= dt
        if (not has_gun or p.vest_durability <= 0 or st["medkits"] < 3 or st["gloo_walls"] < 2 or st["grenades"] < 2) and st["loot_t"] <= 0.0:
            st["loot_t"] = 0.45
            _bot_try_loot_nearby(
                room,
                p,
                st,
                weapons_meta,
                equip_durability,
                rudp_del_pickup_cmd,
                encode_del_pickup_fn,
            )
            has_gun = any(s in (SLOT_WEAPON_P1, SLOT_WEAPON_P2) for s, _, _ in p.equipments)

        enemy, enemy_dist = _find_nearest_enemy(room, p, 54.0, room.cfg, map_key)
        if enemy is not None:
            st["last_enemy_pos"] = (enemy.pos[0], enemy.pos[2])

        if took_damage and st["gloo_walls"] > 0 and st["gloo_cd"] <= 0.0 and random.random() < dcfg["gloo_chance"]:
            ref_pos = (enemy.pos[0], enemy.pos[2]) if enemy is not None else st["last_enemy_pos"]
            if ref_pos is not None and hasattr(room, "place_bot_icewall"):
                st["gloo_walls"] -= 1
                st["gloo_cd"] = 7.0
                room.place_bot_icewall(p, ref_pos)
                st["cover_pos"] = (p.pos[0], p.pos[2])
                st["cover_t"] = 2.6

        if (took_damage or p.hp < pcfg["heal_hp"]) and st["cover_t"] <= 0.0 and random.random() < dcfg["cover_chance"]:
            ref_pos = (enemy.pos[0], enemy.pos[2]) if enemy is not None else st["last_enemy_pos"]
            if ref_pos is not None:
                cpos = find_cover_pos(room.cfg, map_key, p.pos[0], p.pos[2], ref_pos[0], ref_pos[1], room.icewalls)
                if cpos is not None:
                    st["cover_pos"] = cpos
                    st["cover_t"] = 3.2
                    p.nav_path.clear()

        if st["reload_t"] > 0.0:
            st["reload_t"] = max(0.0, st["reload_t"] - dt)
            if st["reload_t"] <= 0.0 and st["reload_wuid"] in p.inventory:
                r_did = p.inventory[st["reload_wuid"]][0]
                full_clip = weapons_meta.get(r_did, ("gun", 30, 201, 25))[1] or 30
                if hasattr(room, "bot_finish_reload"):
                    room.bot_finish_reload(p, st["reload_wuid"], full_clip)
                st["reload_wuid"] = 0

        if st["heal_channel_t"] > 0.0:
            st["heal_channel_t"] = max(0.0, st["heal_channel_t"] - dt)
            p.vel = [0.0, 0.0, 0.0]
            p.physx_pose = POSE_CROUCHING
            if st["heal_channel_t"] <= 0.0:
                p.hp = min(p.max_hp, p.hp + 75)
                st["heal_cd"] = 6.0
            continue

        if p.hp < pcfg["heal_hp"] and st["medkits"] > 0 and st["heal_cd"] <= 0.0:
            if enemy is None or st["cover_t"] > 0.0 or enemy_dist > 18.0:
                st["medkits"] -= 1
                st["heal_channel_t"] = 3.5
                p.vel = [0.0, 0.0, 0.0]
                p.physx_pose = POSE_CROUCHING
                continue

        p_tid = player_team_id(p.player_id)
        for mate in humans:
            if player_team_id(mate.player_id) == p_tid and not mate.knocked:
                mdist = math.hypot(mate.pos[0] - p.pos[0], mate.pos[2] - p.pos[2])
                if mdist <= 8.5 and st["drop_cd"] <= 0.0 and hasattr(room, "bot_drop_item"):
                    if mate.hp < 95 and st["medkits"] > 1:
                        st["medkits"] -= 1
                        st["drop_cd"] = 22.0
                        room.bot_drop_item(p, 102, 1)
                        if hasattr(room, "bot_play_emote") and st["emote_cd"] <= 0.0:
                            st["emote_cd"] = 10.0
                            emotes = p.profile.get("emotes") or [909000001]
                            room.bot_play_emote(p, int(emotes[0]))
                        break

        knocked_mate = _find_knocked_teammate(room, p, pcfg["rescue_range"]) if room.group_mode >= 2 else None
        if knocked_mate is not None:
            kdist = math.hypot(knocked_mate.pos[0] - p.pos[0], knocked_mate.pos[2] - p.pos[2])
            if kdist <= 4.2:
                p.vel = [0.0, 0.0, 0.0]
                p.physx_pose = POSE_CROUCHING
                if knocked_mate.rescuer_pid != p.player_id and hasattr(room, "bot_start_rescue"):
                    room.bot_start_rescue(p, knocked_mate)
                continue
            moved = advance_bot_walk(
                room.cfg,
                map_key,
                p,
                knocked_mate.pos[0],
                knocked_mate.pos[2],
                4.9,
                dt,
                lambda cx, cz: room.cfg.terrain_y(is_azores, cx, cz),
            )
            p.physx_pose = POSE_DASHING if moved else POSE_STANDING
            continue

        if st["grenades"] > 0 and st["grenade_cd"] <= 0.0 and random.random() < dcfg["grenade_chance"]:
            g_target = (enemy.pos[0], enemy.pos[2]) if (enemy is not None and 11.0 <= enemy_dist <= 32.0) else None
            if g_target is None and st["last_enemy_pos"] is not None:
                ld = math.hypot(st["last_enemy_pos"][0] - p.pos[0], st["last_enemy_pos"][1] - p.pos[2])
                if 10.0 <= ld <= 30.0:
                    g_target = st["last_enemy_pos"]
            if g_target is not None and hasattr(room, "throw_bot_projectile"):
                st["grenades"] -= 1
                st["grenade_cd"] = 12.0
                g_did = random.choice([601, 601, 602, 603])
                room.throw_bot_projectile(p, g_did, g_target)

        dist_zone = math.hypot(p.pos[0] - room.outer_center[0], p.pos[2] - room.outer_center[1])
        need_zone_pull = dist_zone > max(28.0, room.outer_radius * 0.84)
        is_human_teammate = (
            primary_human is not None
            and player_team_id(p.player_id) == player_team_id(primary_human.player_id)
            and primary_human.physx_state in (PHYSX_WALKING, PHYSX_SWIMMING)
        )

        if st["cover_t"] > 0.0 and st["cover_pos"] is not None and not need_zone_pull:
            cx, cz = st["cover_pos"]
            cdist = math.hypot(cx - p.pos[0], cz - p.pos[2])
            if cdist > 1.2:
                advance_bot_walk(
                    room.cfg,
                    map_key,
                    p,
                    cx,
                    cz,
                    4.5,
                    dt,
                    lambda vx, vz: room.cfg.terrain_y(is_azores, vx, vz),
                )
                p.physx_pose = POSE_DASHING
            else:
                p.vel = [0.0, 0.0, 0.0]
                p.physx_pose = POSE_CROUCHING
            continue

        in_combat = (not need_zone_pull) and has_gun and (enemy is not None) and (enemy_dist <= pcfg["engage_max"])
        if in_combat and enemy is not None:
            st["target_pid"] = enemy.player_id
            ex, ez = enemy.pos[0], enemy.pos[2]
            dx_e, dz_e = ex - p.pos[0], ez - p.pos[2]
            aim_yaw = math.degrees(math.atan2(dx_e, dz_e)) % 360.0

            st["strafe_t"] -= dt
            if st["strafe_t"] <= 0.0:
                st["strafe_sign"] = -st["strafe_sign"]
                st["strafe_t"] = random.uniform(0.8, 1.7)

            if enemy_dist > pcfg["engage_max"] * 0.78:
                step_x, step_z = ex, ez
                move_spd = 3.7
            elif enemy_dist < pcfg["engage_min"]:
                inv = 1.0 / max(0.5, enemy_dist)
                step_x = p.pos[0] - dx_e * inv * 6.0
                step_z = p.pos[2] - dz_e * inv * 6.0
                move_spd = pcfg["strafe_spd"]
            else:
                inv = 1.0 / max(0.5, enemy_dist)
                perp_x = -dz_e * inv * st["strafe_sign"]
                perp_z = dx_e * inv * st["strafe_sign"]
                step_x = p.pos[0] + perp_x * 4.5
                step_z = p.pos[2] + perp_z * 4.5
                move_spd = pcfg["strafe_spd"]

            step_x, step_z = room.cfg.nearest_clear(map_key, step_x, step_z, 4)
            moved = advance_bot_walk(
                room.cfg,
                map_key,
                p,
                step_x,
                step_z,
                move_spd,
                dt,
                lambda cx, cz: room.cfg.terrain_y(is_azores, cx, cz),
            )
            p.rot = [0.0, aim_yaw, 0.0]
            p.aim_xz = aim_yaw
            if not moved:
                p.vel = [0.0, 0.0, 0.0]
            p.physx_pose = POSE_CROUCHING if (p.firing or st["burst"] > 0) else POSE_STANDING
        else:
            p.next_ai_action_t -= dt
            if p.next_ai_action_t <= 0.0 or need_zone_pull:
                wx = p.pos[0]
                wz = p.pos[2]
                if need_zone_pull:
                    ang = random.uniform(0.0, math.tau)
                    rad = random.uniform(8.0, max(20.0, room.inner_radius * 0.72))
                    wx = room.inner_center[0] + math.cos(ang) * rad
                    wz = room.inner_center[1] + math.sin(ang) * rad
                    act_t = random.uniform(2.8, 5.0)
                elif not has_gun:
                    wspot = _nearest_weapon_pos(room, p.pos[0], p.pos[2], weapons_meta, 160.0)
                    if wspot is not None:
                        wx, wz = wspot
                    elif enemy is not None and enemy_dist < 30.0:
                        inv = 1.0 / max(0.5, enemy_dist)
                        wx = p.pos[0] - (enemy.pos[0] - p.pos[0]) * inv * 24.0
                        wz = p.pos[2] - (enemy.pos[2] - p.pos[2]) * inv * 24.0
                    else:
                        ang = random.uniform(0.0, math.tau)
                        wx = p.pos[0] + math.cos(ang) * random.uniform(16.0, 32.0)
                        wz = p.pos[2] + math.sin(ang) * random.uniform(16.0, 32.0)
                    act_t = random.uniform(1.4, 2.8)
                elif is_human_teammate and primary_human is not None:
                    hdist = math.hypot(p.pos[0] - primary_human.pos[0], p.pos[2] - primary_human.pos[2])
                    ang = random.uniform(0.0, math.tau)
                    rad = random.uniform(8.0, 18.0) if hdist > 26.0 else random.uniform(6.0, 16.0)
                    wx = (primary_human.pos[0] if hdist > 26.0 else p.pos[0]) + math.cos(ang) * rad
                    wz = (primary_human.pos[2] if hdist > 26.0 else p.pos[2]) + math.sin(ang) * rad
                    act_t = random.uniform(2.0, 4.0)
                elif enemy is not None:
                    wx = enemy.pos[0] + random.uniform(-10.0, 10.0)
                    wz = enemy.pos[2] + random.uniform(-10.0, 10.0)
                    act_t = random.uniform(2.0, 3.8)
                else:
                    roam_target: tuple[float, float] | None = None
                    if len(landed_all) >= 2 and random.random() < 0.55:
                        tid = player_team_id(p.player_id)
                        near_enemies = [
                            q for q in landed_all
                            if player_team_id(q.player_id) != tid
                            and math.hypot(q.pos[0] - p.pos[0], q.pos[2] - p.pos[2]) <= 220.0
                        ]
                        if near_enemies:
                            pick_e = random.choice(near_enemies)
                            roam_target = (
                                pick_e.pos[0] + random.uniform(-16.0, 16.0),
                                pick_e.pos[2] + random.uniform(-16.0, 16.0),
                            )
                    if roam_target is None:
                        local_pts = [
                            gp for gp in room.spec["ground"]
                            if 18.0 <= math.hypot(float(gp[0]) - p.pos[0], float(gp[2]) - p.pos[2]) <= 130.0
                            and math.hypot(float(gp[0]) - room.outer_center[0], float(gp[2]) - room.outer_center[1]) <= room.outer_radius * 0.9
                        ]
                        if local_pts:
                            gp = random.choice(local_pts)
                            roam_target = (
                                float(gp[0]) + random.uniform(-8.0, 8.0),
                                float(gp[2]) + random.uniform(-8.0, 8.0),
                            )
                        else:
                            ang = random.uniform(0.0, math.tau)
                            rad = random.uniform(10.0, max(25.0, room.inner_radius * 0.85))
                            roam_target = (
                                room.inner_center[0] + math.cos(ang) * rad,
                                room.inner_center[1] + math.sin(ang) * rad,
                            )
                    wx, wz = roam_target
                    act_t = random.uniform(2.5, 4.8)

                wx, wz = room.cfg.nearest_clear(map_key, wx, wz, 8)
                wy = room.cfg.terrain_y(is_azores, wx, wz)
                p.target_pos = (wx, wy, wz)
                p.nav_path.clear()
                p.next_ai_action_t = act_t

            tx, _ty, tz = p.target_pos
            dist = math.hypot(tx - p.pos[0], tz - p.pos[2])
            if dist > 1.2:
                spd = 4.7 if need_zone_pull else 3.7
                if not advance_bot_walk(
                    room.cfg,
                    map_key,
                    p,
                    tx,
                    tz,
                    spd,
                    dt,
                    lambda cx, cz: room.cfg.terrain_y(is_azores, cx, cz),
                ):
                    p.next_ai_action_t = 0.0
                    p.physx_pose = POSE_STANDING
                else:
                    p.physx_pose = POSE_DASHING if (need_zone_pull or dist > 18.0) else POSE_STANDING
            else:
                p.pos[1] = room.cfg.terrain_y(is_azores, p.pos[0], p.pos[2])
                p.vel = [0.0, 0.0, 0.0]
                p.physx_pose = POSE_STANDING

        if st["burst"] > 0:
            tgt = room.players.get(st["target_pid"])
            tgt_dist = math.hypot(tgt.pos[0] - p.pos[0], tgt.pos[2] - p.pos[2]) if tgt is not None else 9999.0
            if (
                tgt is None
                or not tgt.alive
                or tgt.knocked
                or tgt.physx_state not in (PHYSX_WALKING, PHYSX_SWIMMING)
                or tgt_dist > pcfg["engage_max"] + 8.0
                or not has_los(room.cfg, map_key, p.pos[0], p.pos[2], tgt.pos[0], tgt.pos[2], room.icewalls)
            ):
                st["burst"] = 0
                if p.firing:
                    p.firing = False
                    rem_ammo = p.inventory.get(p.item_on_hand, (1, 1, 0))[2] if p.item_on_hand > 100 else 0
                    room._broadcast_rudp(
                        rudp_stop_fire_cmd,
                        write_stop_fire_fn(p.player_id, max(0, rem_ammo)),
                        reliable=True,
                    )
                continue
            dx_t = tgt.pos[0] - p.pos[0]
            dz_t = tgt.pos[2] - p.pos[2]
            yaw_t = math.degrees(math.atan2(dx_t, dz_t)) % 360.0
            p.rot[1] = yaw_t
            p.aim_xz = yaw_t
            st["shot_t"] -= dt
            if st["shot_t"] <= 0.0:
                wuid, hand_did, cur_clip = _active_weapon(p)
                shot_dt_rng, _br, hs_bonus = _weapon_profile(hand_did, dcfg)
                if wuid in p.inventory and cur_clip <= 0:
                    st["burst"] = 0
                    if p.firing:
                        p.firing = False
                        room._broadcast_rudp(rudp_stop_fire_cmd, write_stop_fire_fn(p.player_id, 0), reliable=True)
                    alt = next(((s, d, u) for s, d, u in p.equipments if s in (SLOT_WEAPON_P1, SLOT_WEAPON_P2) and u != wuid and p.inventory.get(u, (0, 0, 0))[2] > 0), None)
                    if alt is not None:
                        room._equip_item(p, alt[0], alt[2], alt[1], p.inventory[alt[2]][2])
                    elif st["reload_t"] <= 0.0 and hasattr(room, "bot_start_reload"):
                        st["reload_t"] = 2.0
                        st["reload_wuid"] = wuid
                        room.bot_start_reload(p, 1.0)
                    continue
                if wuid in p.inventory and cur_clip > 0:
                    d_w, c_w, _ = p.inventory[wuid]
                    p.inventory[wuid] = (d_w, c_w, max(0, cur_clip - 1))
                st["shot_t"] = random.uniform(*shot_dt_rng)
                st["burst"] -= 1
                is_tgt_human = not tgt.is_bot
                hit_chance = dcfg["hit_human"] if is_tgt_human else dcfg["hit_bot"]
                if random.random() < hit_chance:
                    is_hs = random.random() < (dcfg["headshot"] + hs_bonus)
                    base_dmg = random.randint(7, 13) if is_tgt_human else random.randint(11, 21)
                    dmg = int(base_dmg * (1.7 if is_hs else 1.0))
                    if hasattr(room, "damage_icewall_on_ray") and room.damage_icewall_on_ray(p.pos[0], p.pos[2], tgt.pos[0], tgt.pos[2], dmg):
                        pass
                    else:
                        hit_part = 1 if is_hs else 2
                        room._apply_damage(p, tgt, dmg, hand_did, hit_part)
                if st["burst"] <= 0:
                    st["cd"] = random.uniform(*dcfg["cd"])
                    if p.firing:
                        p.firing = False
                        rem_ammo = p.inventory.get(p.item_on_hand, (1, 1, 0))[2] if p.item_on_hand > 100 else 0
                        room._broadcast_rudp(
                            rudp_stop_fire_cmd,
                            write_stop_fire_fn(p.player_id, max(0, rem_ammo)),
                            reliable=True,
                        )
        else:
            if p.firing:
                p.firing = False
                rem_ammo = p.inventory.get(p.item_on_hand, (1, 1, 0))[2] if p.item_on_hand > 100 else 0
                room._broadcast_rudp(
                    rudp_stop_fire_cmd,
                    write_stop_fire_fn(p.player_id, max(0, rem_ammo)),
                    reliable=True,
                )
            st["cd"] -= dt
            if has_gun and enemy is not None and enemy_dist <= pcfg["engage_max"] and st["cd"] <= 0.0 and st["reload_t"] <= 0.0:
                _wuid, hand_did, cur_clip = _active_weapon(p)
                if _wuid in p.inventory and cur_clip <= 0:
                    if hasattr(room, "bot_start_reload"):
                        st["reload_t"] = 2.0
                        st["reload_wuid"] = _wuid
                        room.bot_start_reload(p, 1.0)
                    continue
                _sdt, burst_rng, _hb = _weapon_profile(hand_did, dcfg)
                st["target_pid"] = enemy.player_id
                st["burst"] = random.randint(*burst_rng)
                st["shot_t"] = 0.04
                dx_t = enemy.pos[0] - p.pos[0]
                dz_t = enemy.pos[2] - p.pos[2]
                yaw_t = math.degrees(math.atan2(dx_t, dz_t)) % 360.0
                p.rot[1] = yaw_t
                p.aim_xz = yaw_t
                p.firing = True
                room._broadcast_rudp(rudp_start_fire_cmd, write_fire_fn(p.player_id, 1), reliable=True)

    _prune_combat_state(room)
