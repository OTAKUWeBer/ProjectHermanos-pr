
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import logging
import math
from pathlib import Path
import random
import socket
import struct
import threading
import time
from typing import Callable
import zlib

import bot as bot_ai



UDP_MSG_KEY = 0x6C

SEND_OPTION_NONE = 0
SEND_OPTION_HELLO = 1
SEND_OPTION_RELIABLE = 2
SEND_OPTION_BYEBYE = 3
SEND_OPTION_VAR = 4
SEND_OPTION_VAR_RELIABLE = 5

UDP_FLAG_ENCRYPTION = 1

UDP_CMD_HELLO = 1
UDP_CMD_ACK = 2
UDP_CMD_PING = 3
UDP_CMD_BYEBYE = 4
UDP_CMD_LONGTIMENOSEE = 5

RUDP_JOIN_MATCH = 100
RUDP_PLAYER_JOIN = 101
RUDP_PLAYER_QUIT = 102
RUDP_MATCH_END = 103
RUDP_START_FIRE = 104
RUDP_STOP_FIRE = 105
RUDP_TAKE_DAMAGE = 106
RUDP_DEAD = 107
RUDP_CHANGE_INVENTORY_ON_HAND = 108
RUDP_OPEN_DOOR = 109
RUDP_BATTLE_START = 110
RUDP_PICKUP_INVENTORY = 111
RUDP_DROP_INVENTORY = 112
RUDP_USE_INVENTORY = 113
RUDP_ADD_PICKUP = 114
RUDP_DEL_PICKUP = 115
RUDP_SYNC_SCENE_INFO = 116
RUDP_SAFE_ZONE_CHANGE = 117
RUDP_BIND_PRI = 118
RUDP_EQUIP = 119
RUDP_UNEQUIP = 120
RUDP_EQUIPMENT_CHANGED = 121
RUDP_EQUIP_ATTACHMENT = 122
RUDP_UNEQUIP_ATTACHMENT = 123
RUDP_ATTACHMENT_CHANGED = 124
RUDP_GETON_VEHICLE = 125
RUDP_GETOFF_VEHICLE = 126
RUDP_VEHICLE_TAKE_DAMAGE = 127
RUDP_VEHICLE_DEAD = 128
RUDP_FORCE_SYNC_VEHICLE_STATE = 129
RUDP_JOIN_MATCH_FINISHED = 130
RUDP_TRYUSE_INVENTORY = 131
RUDP_CANCELUSE_INVENTORY = 132
RUDP_START_RELOAD = 133
RUDP_STOP_RELOAD = 134
RUDP_READY_FIRE = 137
RUDP_KNOCK_DOWN = 140
RUDP_KNOCK_REVIVE = 141
RUDP_START_RESCURE = 142
RUDP_STOP_RESCURE = 143
RUDP_FORCE_SYNC_PLAYER_STATE = 144
RUDP_INIT_VEHICLE_STATE = 145
RUDP_MAPMARK_CHANGED = 146
RUDP_SWITCH_OBSERVE = 147
RUDP_SWITCH_CERTAIN_OBSERVE = 223
RUDP_OBSERVER_LIKE = 415
RUDP_NOTIFY_AI_INFO = 148
RUDP_AIRDROP_START = 149
RUDP_BOMB = 150
RUDP_PROJECTILE_STATE_SYNC = 152
RUDP_PROJECTILE_THROW = 153
RUDP_PROJECTILE_EXPLODE = 154
RUDP_CUSTOM_ANIMATION = 157
RUDP_SHOW_DAMAGE = 161
RUDP_VEHICLE_EXPLODE = 163
RUDP_SWITCH_ATTACHMENT = 165
RUDP_SYNC_INVENTORY_INFO = 166
RUDP_VEHICLE_CHANGE_SEAT = 179
RUDP_PLAYER_QUIT_REQ = 183
RUDP_PLAYER_QUIT_RES = 184
RUDP_START_CLIMB = 185
RUDP_TEAM_INFO = 187
RUDP_GETON_STROP = 190
RUDP_GETOFF_STROP = 191
RUDP_PLAYER_DO_ACTION = 193
RUDP_OILDRUMS_TAKE_DAMAGE = 194
RUDP_OILDRUMS_BROKEN = 196
RUDP_WEAPON_AMMO_IN_CLIP_SYNC = 205
RUDP_PICKUP_INVENTORY_CHECK_TIME = 206
RUDP_ADD_ICEWALL = 210
RUDP_ICEWALL_TAKE_DAMAGE = 211
RUDP_REMOVE_ICEWALL = 213
RUDP_ADD_PICKUPLIST = 217
RUDP_UPDATE_PICKUPLIST = 218
RUDP_ADD_CONTAINER = 219
RUDP_DEL_CONTAINER = 220
RUDP_PLAYER_RANK = 224
RUDP_LANDMINE_ADD = 225
RUDP_LANDMINE_DEL = 226
RUDP_PET_CREATE_BATCH = 232
RUDP_PET_DELETE = 233
RUDP_PET_ACTION = 234
RUDP_USE_ACTIVE_SKILL = 235
RUDP_STOP_ACTIVE_SKILL = 236
RUDP_AI_CREATE_BATCH = 417
RUDP_AI_CULLING_BATCH = 418
RUDP_AI_DEAD = 419
RUDP_EMOTION_ANIMATION = 420
RUDP_TAKE_HEALING = 421
RUDP_PLAYER_INROOM = 427
RUDP_VAR_SYNC_PRI_DATA = 500
RUDP_VAR_SYNC_GRI_DATA = 501
UDP_SYNC_SERVER_TIME = 1000
UDP_PLAYER_STATE_SYNC = 1001
UDP_VEHICLE_STATE_SYNC = 1002
UDP_AIRDROP_STATE_SYNC = 1003
UDP_SYNC_AI_MOVE = 1004
UDP_PASSENGER_STATE_SYNC = 1006
UDP_AI_STATE_SYNC = 1009
UDP_PLAYER_HURT = 1010
UDP_PET_STATE_SYNC = 1011
UDP_PLAYER_STATE_SYNC_V2 = 1012
UDP_PLAYER_HEAL = 1013

REP_INT8 = 0
REP_UINT8 = 1
REP_INT16 = 2
REP_UINT16 = 3
REP_INT32 = 4
REP_UINT32 = 5
REP_BOOL = 6
REP_FLOAT32 = 7
REP_UINT64 = 8
REP_INT64 = 9

TAG_PLAYER = 1
TAG_DOOR = 2
TAG_VEHICLE = 3
TAG_PVESAFEDOOR = 4
TAG_OILDRUM = 5
TAG_REDENVELOPE = 6
TAG_SMOKEDRUM = 7

PRI_CUR_HP = 0
PRI_MAX_HP = 1
PRI_VEST_DURABILITY = 2
PRI_HELMET_DURABILITY = 3
PRI_ITEM_ON_HAND = 4
PRI_IS_RESCUING = 5
PRI_CUR_EP = 6
PRI_MAX_EP = 7
PRI_STATUS = 8
PRI_SIGHTING_ID = 9
PRI_KILL_COUNT = 10
PRI_OB_COUNT = 11
PRI_BUFF = 12
PRI_CAMOUFLAGE_HP = 13
PRI_LIKED_COUNT = 14
PRI_CAMOUFLAGE_EP = 15
PRI_INROOM = 16

VPRI_CUR_HP = 0
VPRI_MAX_HP = 1
VPRI_IS_STABLE = 2
VPRI_SHAPE = 3
VPRI_PARACHUTE_STATE = 4
VPRI_AIRDROP_STATE = 5
VPRI_SKINID = 6

GAMEMODE_BATTLEROYALE = 1
GAMEMODE_SPEEDROYALE = 2
GAMEMODE_FATEROYALE = 3
GAMEMODE_SPEEDROYALE_ZOMBIE = 4
GAMEMODE_ZOMBIEGROUND = 7
GAMEMODE_PVE_HYAKKI = 101
GAMEMODE_SVZOMBIE = 102

ROOM_WAITING = 0
ROOM_BATTLE = 1

PHYSX_WALKING = 0
PHYSX_FALLING = 1
PHYSX_PARACHUTING = 2
PHYSX_ONBOARD = 3
PHYSX_SKYDIVING = 4
PHYSX_HITFLY = 5
PHYSX_SWIMMING = 6
PHYSX_ONSTROP = 7

POSE_STANDING = 0
POSE_CROUCHING = 1
POSE_DASHING = 2
POSE_CREEPING = 3
POSE_SKYDIVING = 5
POSE_KNOCKDOWN = 8
POSE_HIGHFALLING = 10

CONTAINER_NORMAL = 0
CONTAINER_DYNAMIC = 1
CONTAINER_DEADBOX = 2
CONTAINER_AIRDROP = 3
CONTAINER_CAREPACKAGE = 5
CONTAINER_MUSHROOM = 7

AI_BOT = 1
AI_ZOMBIE_WANDERING = 2
AI_ZOMBIE_ATT_PLAYER = 3
AI_ZOMBIE_ATT_STRONGHOLD = 4
AI_ZOMBIE_THROW = 5
AI_ZOMBIE_EXPLOSIVE = 6
AI_ZOMBIE_EVENT = 7
AI_BOSS_TYRANT = 8

SLOT_WEAPON_P1 = 0
SLOT_WEAPON_P2 = 1
SLOT_WEAPON_S1 = 2
SLOT_EXPLOSIVE = 3
SLOT_WEAPON_M1 = 4
SLOT_HELMET = 5
SLOT_BAG = 6
SLOT_VEST = 7
SLOT_CAMOUFLAGE = 11

FLOAT_PACK_FACTOR = 100.0
FLOAT_PACK_FACTOR_ERR = 0.001
FLOAT_PACK_FACTOR_POS = 1000.0
FLOAT_PACK_FACTOR_POS_ERR = 0.0001

WAITING_ISLAND_SECS = 38
TEA_KEY = bytes(range(1, 17))
TEA_DELTA = 0x9E3779B9
TEA_ROUNDS = 16

CRC7TAB = (
    0x00, 0x09, 0x12, 0x1B, 0x24, 0x2D, 0x36, 0x3F, 0x48, 0x41, 0x5A, 0x53, 0x6C, 0x65, 0x7E, 0x77,
    0x19, 0x10, 0x0B, 0x02, 0x3D, 0x34, 0x2F, 0x26, 0x51, 0x58, 0x43, 0x4A, 0x75, 0x7C, 0x67, 0x6E,
    0x32, 0x3B, 0x20, 0x29, 0x16, 0x1F, 0x04, 0x0D, 0x7A, 0x73, 0x68, 0x61, 0x5E, 0x57, 0x4C, 0x45,
    0x2B, 0x22, 0x39, 0x30, 0x0F, 0x06, 0x1D, 0x14, 0x63, 0x6A, 0x71, 0x78, 0x47, 0x4E, 0x55, 0x5C,
    0x64, 0x6D, 0x76, 0x7F, 0x40, 0x49, 0x52, 0x5B, 0x2C, 0x25, 0x3E, 0x37, 0x08, 0x01, 0x1A, 0x13,
    0x7D, 0x74, 0x6F, 0x66, 0x59, 0x50, 0x4B, 0x42, 0x35, 0x3C, 0x27, 0x2E, 0x11, 0x18, 0x03, 0x0A,
    0x56, 0x5F, 0x44, 0x4D, 0x72, 0x7B, 0x60, 0x69, 0x1E, 0x17, 0x0C, 0x05, 0x3A, 0x33, 0x28, 0x21,
    0x4F, 0x46, 0x5D, 0x54, 0x6B, 0x62, 0x79, 0x70, 0x07, 0x0E, 0x15, 0x1C, 0x23, 0x2A, 0x31, 0x38,
    0x41, 0x48, 0x53, 0x5A, 0x65, 0x6C, 0x77, 0x7E, 0x09, 0x00, 0x1B, 0x12, 0x2D, 0x24, 0x3F, 0x36,
    0x58, 0x51, 0x4A, 0x43, 0x7C, 0x75, 0x6E, 0x67, 0x10, 0x19, 0x02, 0x0B, 0x34, 0x3D, 0x26, 0x2F,
    0x73, 0x7A, 0x61, 0x68, 0x57, 0x5E, 0x45, 0x4C, 0x3B, 0x32, 0x29, 0x20, 0x1F, 0x16, 0x0D, 0x04,
    0x6A, 0x63, 0x78, 0x71, 0x4E, 0x47, 0x5C, 0x55, 0x22, 0x2B, 0x30, 0x39, 0x06, 0x0F, 0x14, 0x1D,
    0x25, 0x2C, 0x37, 0x3E, 0x01, 0x08, 0x13, 0x1A, 0x6D, 0x64, 0x7F, 0x76, 0x49, 0x40, 0x5B, 0x52,
    0x3C, 0x35, 0x2E, 0x27, 0x18, 0x11, 0x0A, 0x03, 0x74, 0x7D, 0x66, 0x6F, 0x50, 0x59, 0x42, 0x4B,
    0x17, 0x1E, 0x05, 0x0C, 0x33, 0x3A, 0x21, 0x28, 0x5F, 0x56, 0x4D, 0x44, 0x7B, 0x72, 0x69, 0x60,
    0x0E, 0x07, 0x1C, 0x15, 0x2A, 0x23, 0x38, 0x31, 0x46, 0x4F, 0x54, 0x5D, 0x62, 0x6B, 0x70, 0x79,
)

BOT_NAMES = (
    "Alex99", "ShadowFox", "Kira_FF", "ZeroTwo", "PhantomX", "NovaStrike",
    "ViperPro", "BlazeKing", "LunaMoon", "GhostReaper", "RexHunter", "SniperJoe",
    "TangoDelta", "StormRider", "RavenClaw", "CobraKai", "Dante_07", "PixelHero",
    "TitanFury", "WolfPack", "NeonVortex", "AceShooter", "Maverick9", "FrostByte",
    "DeltaForce", "IronClad", "AlphaWolf", "HawkEye88", "VenomStrike", "DarkKnight",
    "BlitzKrieg", "RapidFire", "StealthOp", "RazorEdge", "BulletProof", "FlashPoint",
    "ApexPred", "SilentKill", "CyberNinja", "TurboDrift", "crimsonX", "VectorPro",
    "OmegaZero", "ScarletRed", "ThunderBolt", "SilverFang", "NightStalker", "SavageBoy",
    "KawaiiCat", "ProGamer77", "DeadShot", "LuckyStar", "FuryRoad", "RangerOne",
)

WEAPON_META: dict[int, tuple[str, int, int, int]] = {
    1: ("fist", 0, 0, 20),
    2: ("M4A1", 30, 201, 29),
    3: ("USP", 12, 202, 24),
    4: ("AWM", 5, 203, 150),
    5: ("M1014", 6, 204, 88),
    6: ("AK", 30, 201, 38),
    7: ("UMPSG", 30, 205, 25),
    8: ("MP5", 30, 205, 24),
    9: ("EAGLE", 7, 202, 48),
    10: ("G18", 15, 202, 22),
    11: ("M14", 15, 201, 46),
    12: ("SCAR", 30, 201, 28),
    13: ("VSS", 15, 205, 27),
    14: ("GROZA", 30, 201, 38),
    15: ("MP40", 20, 205, 25),
    16: ("changuo", 0, 0, 50),
    17: ("Machete", 0, 0, 55),
    18: ("SKS", 10, 201, 56),
    19: ("M249", 100, 201, 34),
    20: ("M1873", 2, 204, 72),
    21: ("Kar98k", 5, 203, 110),
    22: ("Crossbow", 1, 206, 75),
    23: ("M79", 1, 207, 140),
    24: ("FAMAS", 30, 201, 28),
    25: ("M500", 5, 202, 36),
    26: ("SVD", 10, 201, 68),
    27: ("BaseballPole", 0, 0, 55),
    28: ("XM8", 25, 201, 30),
    29: ("SPAS12", 5, 204, 92),
    30: ("M60", 60, 201, 34),
    31: ("MGL140", 5, 207, 115),
    32: ("P90", 50, 205, 24),
    91: ("M79-sr", 1, 207, 160),
    93: ("TreatmentGun", 20, 208, 20),
    94: ("AWM-special", 5, 203, 150),
}

LOOT_TIERS = {
    "weapons_common": [2, 3, 5, 6, 7, 8, 10, 11, 12, 13, 15, 16, 17, 18, 20, 21, 24, 25, 27, 28, 29, 30, 32],
    "weapons_airdrop": [4, 14, 19, 23, 26, 31],
    "vests": [301, 302, 303],
    "helmets": [304, 305, 306],
    "bags": [401, 402, 403],
    "consumables": [102, 1201, 601, 602, 603, 1401],
    "throwables": [601, 602, 603, 1401],
    "gloo_walls": [1201],
    "mushrooms": [701, 702, 703],
    "attachments": [501, 502, 503, 504, 511, 512, 513, 521, 522, 523, 532, 533, 534, 535, 536, 541, 542, 543],
    "speed_upgrades": [1201, 303, 306, 403, 1401, 504, 515, 524, 537],
}

EQUIPMENT_DURABILITY = {
    301: 190, 302: 225, 303: 260, 307: 150, 309: 290,
    304: 70, 305: 155, 306: 240, 308: 60,
}

DEFAULT_PARADISE_AIRLINES = [
    ([1270.0, 350.0, 1047.0], [393.0, 350.0, -238.0]),
    ([-1260.0, 350.0, 668.0], [1360.0, 350.0, 68.0]),
    ([58.0, 350.0, -780.0], [920.0, 350.0, 1020.0]),
    ([1180.0, 350.0, -260.0], [-140.0, 350.0, 740.0]),
]

DEFAULT_AZORES_AIRLINES = [
    ([-960.0, 350.0, -720.0], [740.0, 350.0, 640.0]),
    ([760.0, 350.0, -780.0], [-880.0, 350.0, 620.0]),
    ([-820.0, 350.0, 420.0], [680.0, 350.0, -680.0]),
]

ITEM_WEIGHT_MAP = {
    101: 1,
    102: 15,
    103: 3,
    201: 1,
    202: 1,
    203: 2,
    204: 2,
    205: 1,
    206: 2,
    207: 10,
    208: 1,
    601: 3,
    602: 1,
    603: 1,
    1201: 3,
    1401: 3,
}

BAG_EXTRA_CAPACITY = {
    401: 50,
    402: 150,
    403: 250,
    404: 30,
}

MUSHROOM_ENERGY = {
    701: 50,
    702: 75,
    703: 100,
    707: 200,
}

SHOW_SKIN_TO_WEAPON = {
    907000001: 3,
    907000002: 19,
    907000003: 10,
    907000004: 23,
    907000005: 4,
    907000006: 21,
    907000007: 13,
    907000008: 7,
    907000009: 5,
    907000010: 2,
    907000011: 2,
    907000012: 7,
    907000013: 6,
    907000014: 12,
    907000015: 16,
    907000016: 20,
    907000017: 14,
    907000018: 18,
    907000019: 11,
    907000020: 8,
    907000021: 10,
    907000022: 6,
    907000023: 12,
    907000024: 24,
    907000025: 5,
    907000026: 21,
    907000027: 11,
    907000028: 24,
    907000029: 7,
    907000030: 17,
    907000031: 27,
    907000034: 12,
    907000035: 8,
    907000036: 14,
    907000037: 17,
    907000038: 17,
    907000039: 5,
    907000040: 6,
    907000041: 27,
    907000042: 2,
    907000043: 7,
    907000044: 5,
    907000045: 8,
    907000046: 29,
    907000047: 18,
    907000048: 18,
    907000049: 15,
    907000050: 7,
    907000051: 29,
    907000052: 24,
    907000053: 12,
    907000054: 8,
    907000055: 13,
    907000056: 19,
    907000057: 15,
    907000058: 11,
    907000059: 23,
    907000060: 5,
}


def _resolve_lobby_weapon_did(shows: list[int] | None) -> int:
    for sid in shows or []:
        wid = SHOW_SKIN_TO_WEAPON.get(int(sid))
        if wid and wid in WEAPON_META:
            return wid
    return 2


def _item_weight(data_id: int) -> int:
    if data_id in ITEM_WEIGHT_MAP:
        return ITEM_WEIGHT_MAP[data_id]
    if 500 <= data_id < 600:
        return 5
    return 0



def compute_crc7(buf: bytes | bytearray) -> int:
    crc = 0
    for b in buf:
        crc = CRC7TAB[((crc << 1) ^ b) & 0xFF]
    return crc


def _tea_decrypt_ecb(block: bytes, key_words: tuple[int, int, int, int]) -> bytes:
    y, z = struct.unpack("<II", block)
    sum_val = (TEA_DELTA << 4) & 0xFFFFFFFF
    k0, k1, k2, k3 = key_words
    for _ in range(TEA_ROUNDS):
        z = (z - (((y << 4) + k2) ^ (y + sum_val) ^ ((y >> 5) + k3))) & 0xFFFFFFFF
        y = (y - (((z << 4) + k0) ^ (z + sum_val) ^ ((z >> 5) + k1))) & 0xFFFFFFFF
        sum_val = (sum_val - TEA_DELTA) & 0xFFFFFFFF
    return struct.pack("<II", y, z)


def _tea_encrypt_ecb(block: bytes, key_words: tuple[int, int, int, int]) -> bytes:
    y, z = struct.unpack("<II", block)
    sum_val = 0
    k0, k1, k2, k3 = key_words
    for _ in range(TEA_ROUNDS):
        sum_val = (sum_val + TEA_DELTA) & 0xFFFFFFFF
        y = (y + (((z << 4) + k0) ^ (z + sum_val) ^ ((z >> 5) + k1))) & 0xFFFFFFFF
        z = (z + (((y << 4) + k2) ^ (y + sum_val) ^ ((y >> 5) + k3))) & 0xFFFFFFFF
    return struct.pack("<II", y, z)


def tea_decrypt(cipher: bytes, key: bytes = TEA_KEY) -> bytes | None:
    n = len(cipher)
    if n < 16 or (n & 7) != 0:
        return None
    key_words = struct.unpack("<4I", key)
    out = bytearray()
    pre_plain = _tea_decrypt_ecb(cipher[:8], key_words)
    pre_crypt = cipher[:8]
    out.extend(pre_plain)
    for pos in range(8, n, 8):
        chunk = cipher[pos:pos + 8]
        xored = bytes(chunk[i] ^ pre_plain[i] for i in range(8))
        plain = _tea_decrypt_ecb(xored, key_words)
        out.extend(bytes(plain[i] ^ pre_crypt[i] for i in range(8)))
        pre_plain = plain
        pre_crypt = chunk
    pad_len = out[0] & 7
    header_len = 1 + pad_len + 2
    zero_len = 7
    if header_len + zero_len > len(out):
        return None
    if any(b != 0 for b in out[-zero_len:]):
        return None
    return bytes(out[header_len:-zero_len])



class BinReader:

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def u8(self) -> int:
        val = self.data[self.pos]
        self.pos += 1
        return val

    def i8(self) -> int:
        val = struct.unpack_from("<b", self.data, self.pos)[0]
        self.pos += 1
        return val

    def bool(self) -> bool:
        return self.u8() != 0

    def u16(self) -> int:
        val = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return val

    def i16(self) -> int:
        val = struct.unpack_from("<h", self.data, self.pos)[0]
        self.pos += 2
        return val

    def u32(self) -> int:
        val = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return val

    def i32(self) -> int:
        val = struct.unpack_from("<i", self.data, self.pos)[0]
        self.pos += 4
        return val

    def u64(self) -> int:
        val = struct.unpack_from("<Q", self.data, self.pos)[0]
        self.pos += 8
        return val

    def f32(self) -> float:
        val = struct.unpack_from("<f", self.data, self.pos)[0]
        self.pos += 4
        return val

    def string(self) -> str:
        length = self.i32()
        if length <= 0:
            return ""
        raw = self.data[self.pos:self.pos + length]
        self.pos += length
        return raw.decode("utf-8", "replace")

    def vec3_pos(self) -> tuple[float, float, float]:
        return (self.i32() / FLOAT_PACK_FACTOR_POS, self.i32() / FLOAT_PACK_FACTOR_POS, self.i32() / FLOAT_PACK_FACTOR_POS)

    def vec3(self) -> tuple[float, float, float]:
        return (self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR)

    def vec2_pos(self) -> tuple[float, float]:
        return (self.i32() / FLOAT_PACK_FACTOR_POS, self.i32() / FLOAT_PACK_FACTOR_POS)

    def vec2(self) -> tuple[float, float]:
        return (self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR)

    def quat(self) -> tuple[float, float, float, float]:
        return (self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR)


class BinWriter:

    def __init__(self) -> None:
        self.buf = bytearray()

    def u8(self, v: int) -> None:
        self.buf.append(v & 0xFF)

    def i8(self, v: int) -> None:
        self.buf.extend(struct.pack("<b", v))

    def bool(self, v: bool) -> None:
        self.buf.append(1 if v else 0)

    def u16(self, v: int) -> None:
        self.buf.extend(struct.pack("<H", v & 0xFFFF))

    def i16(self, v: int) -> None:
        v = max(-32768, min(32767, int(v)))
        self.buf.extend(struct.pack("<h", v))

    def u32(self, v: int) -> None:
        self.buf.extend(struct.pack("<I", int(v) & 0xFFFFFFFF))

    def i32(self, v: int) -> None:
        self.buf.extend(struct.pack("<i", int(v)))

    def u64(self, v: int) -> None:
        self.buf.extend(struct.pack("<Q", int(v) & 0xFFFFFFFFFFFFFFFF))

    def i64(self, v: int) -> None:
        self.buf.extend(struct.pack("<q", int(v)))

    def f32(self, v: float) -> None:
        self.buf.extend(struct.pack("<f", float(v)))

    def raw(self, data: bytes | bytearray) -> None:
        self.buf.extend(data)

    def string(self, s: str) -> None:
        encoded = (s or "").encode("utf-8")
        self.i32(len(encoded))
        self.buf.extend(encoded)

    def vec3_pos(self, x: float, y: float, z: float) -> None:
        self.i32(int((x + (FLOAT_PACK_FACTOR_POS_ERR if x >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))
        self.i32(int((y + (FLOAT_PACK_FACTOR_POS_ERR if y >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))
        self.i32(int((z + (FLOAT_PACK_FACTOR_POS_ERR if z >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))

    def vec2_pos(self, x: float, z: float) -> None:
        self.i32(int((x + (FLOAT_PACK_FACTOR_POS_ERR if x >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))
        self.i32(int((z + (FLOAT_PACK_FACTOR_POS_ERR if z >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))

    def vec3(self, x: float, y: float, z: float) -> None:
        self.i16(int((x + (FLOAT_PACK_FACTOR_ERR if x >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((y + (FLOAT_PACK_FACTOR_ERR if y >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((z + (FLOAT_PACK_FACTOR_ERR if z >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))

    def vec2(self, x: float, z: float) -> None:
        self.i16(int((x + (FLOAT_PACK_FACTOR_ERR if x >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((z + (FLOAT_PACK_FACTOR_ERR if z >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))

    def quat(self, qx: float, qy: float, qz: float, qw: float) -> None:
        self.i16(int((qx + (FLOAT_PACK_FACTOR_ERR if qx >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((qy + (FLOAT_PACK_FACTOR_ERR if qy >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((qz + (FLOAT_PACK_FACTOR_ERR if qz >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((qw + (FLOAT_PACK_FACTOR_ERR if qw >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))

    def bytes(self) -> bytes:
        return bytes(self.buf)


def pack_rot_byte(deg: float) -> int:
    return int(round(((deg % 360.0) * 255.0) / 360.0)) & 0xFF


def unpack_rot_byte(b: int) -> float:
    return (b & 0xFF) * 360.0 / 255.0


def yaw_to_quat(yaw_deg: float) -> tuple[float, float, float, float]:
    half = math.radians(yaw_deg) * 0.5
    return (0.0, math.sin(half), 0.0, math.cos(half))



def _encode_varint(value: int) -> bytes:
    value &= 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _pb_varint(tag: int, value: int) -> bytes:
    return _encode_varint((tag << 3) | 0) + _encode_varint(value)


def _pb_bytes(tag: int, value: bytes | str) -> bytes:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return _encode_varint((tag << 3) | 2) + _encode_varint(len(raw)) + raw


def build_matchmaking_suss_ntf(
    match_id: int,
    server_addr: str,
    secret: str,
    prepare_token: str,
    map_id: int,
    game_mode: int,
    match_mode: int,
    *,
    sleep_ms: int = 0,
    use_cache: bool = False,
    level_visual_style: int = 0,
) -> bytes:
    return b"".join(
        [
            _pb_varint(1, match_id),
            _pb_bytes(2, server_addr),
            _pb_bytes(3, secret),
            _pb_bytes(4, prepare_token),
            _pb_varint(5, sleep_ms),
            _pb_varint(6, map_id),
            _pb_varint(7, game_mode),
            _pb_varint(8, match_mode),
            _pb_varint(9, 1 if use_cache else 0),
            _pb_varint(11, level_visual_style),
        ]
    )


def build_check_ingame_player_res(
    in_match: bool,
    reconnect_ntf: bytes = b"",
    *,
    player_state: int = 2,
) -> bytes:
    parts = [_pb_varint(1, 1 if in_match else 0)]
    if reconnect_ntf:
        parts.append(_pb_bytes(2, reconnect_ntf))
    parts.append(_pb_varint(3, player_state))
    return b"".join(parts)


def build_match_stats_res(
    account_id: int,
    match_id: int,
    *,
    rank: int,
    player_count: int,
    kills: int,
    damage: int,
    survival_time: int,
    headshots: int,
    headshot_kills: int,
    knockdowns: int,
    moving_distance: int,
    map_id: int,
    game_mode: int,
    match_mode: int,
    group_mode: int,
    avatar_id: int,
    banner_id: int,
    head_pic: int,
    clothes: list[int],
    clan_name: str,
    nickname: str,
    level_before: int,
    level_after: int,
    exp_before: int,
    exp_after: int,
    exp_gain: int,
    coins_before: int,
    coins_after: int,
    coins_gain: int,
    rank_before: int,
    rank_after: int,
    rp_before: int,
    rp_after: int,
    rp_delta: int,
    killer: tuple[int, int, int] | None = None,
    killed_players: list[tuple[int, int, int]] | None = None,
    teammates: list[dict] | None = None,
) -> bytes:
    is_survive = 1 if rank == 1 else 0
    coins_detail = _pb_varint(1, coins_gain) + _pb_varint(5, max(0, coins_gain // 4))
    exp_detail = _pb_varint(1, exp_gain) + _pb_varint(5, max(0, exp_gain // 4))

    income_parts = [
        _pb_varint(1, exp_gain),
        _pb_varint(2, coins_gain),
        _pb_varint(3, max(0, rp_delta)),
        _pb_varint(4, kills * 4),
        _pb_varint(5, min(10, damage // 100)),
        _pb_varint(6, level_before),
        _pb_varint(7, level_after),
        _pb_varint(8, exp_before),
        _pb_varint(9, exp_after),
        _pb_varint(10, coins_before),
        _pb_varint(11, coins_after),
        _pb_varint(12, coins_gain),
        _pb_varint(13, 10000),
        _pb_varint(14, max(0, rp_delta)),
        _pb_varint(15, rp_delta),
        _pb_varint(16, rp_before),
        _pb_varint(17, rp_after),
        _pb_varint(24, rank_before),
        _pb_varint(25, rank_after),
        _pb_varint(26, 1 if rank_after > rank_before else 0),
        _pb_varint(27, 1 if match_mode == 2 else 0),
        _pb_varint(28, 0),
        _pb_bytes(49, coins_detail),
        _pb_bytes(50, exp_detail),
    ]
    income_bytes = b"".join(income_parts)

    def _enc_match_player(aid: int, rp: int, dead_order: int) -> bytes:
        return _pb_varint(1, aid) + _pb_varint(2, rp) + _pb_varint(3, dead_order)

    stats_parts = [
        _pb_varint(1, account_id),
        _pb_varint(2, account_id),
        _pb_varint(3, max(1, survival_time)),
        _pb_varint(4, max(1, rank)),
        _pb_varint(5, kills),
        _pb_varint(6, damage),
        _pb_varint(7, moving_distance),
        _pb_varint(8, 0),
        _pb_varint(9, 0),
        _pb_varint(10, headshots),
        _pb_varint(11, headshot_kills),
        _pb_varint(12, knockdowns),
        _pb_varint(13, 0),
        _pb_varint(14, 0),
        _pb_varint(15, is_survive),
        _pb_varint(16, max(1, player_count - rank + 1)),
        _pb_varint(17, rp_after),
    ]
    if killer is not None:
        stats_parts.append(_pb_bytes(18, _enc_match_player(*killer)))
    for kp in (killed_players or []):
        stats_parts.append(_pb_bytes(19, _enc_match_player(*kp)))
    stats_parts.extend(
        [
            _pb_varint(22, kills),
            _pb_varint(23, 1),
            _pb_varint(24, avatar_id),
            _pb_varint(26, rp_before),
            _pb_varint(28, kills),
            _pb_varint(29, group_mode),
            _pb_varint(30, match_mode),
            _pb_varint(31, player_count),
            _pb_varint(32, banner_id),
            _pb_varint(33, head_pic),
            _pb_bytes(34, clan_name or ""),
            _pb_varint(35, level_after),
            _pb_varint(36, rank_after),
            _pb_varint(37, game_mode),
            _pb_varint(38, map_id),
            _pb_varint(39, 1),
            _pb_varint(40, 0),
            _pb_varint(41, 0),
            _pb_varint(46, max(1, rank)),
            _pb_varint(47, player_count),
            _pb_varint(48, 1),
        ]
    )
    for cid in clothes:
        stats_parts.append(_pb_varint(42, cid))
    for tm in (teammates or []):
        tm_bytes = b"".join(
            [
                _pb_varint(1, tm["account_id"]),
                _pb_bytes(2, tm["nickname"]),
                _pb_varint(3, tm.get("kills", 0)),
                _pb_varint(4, tm.get("avatar_id", 101000001)),
                _pb_varint(5, tm.get("banner_id", 901000001)),
                _pb_varint(6, tm.get("head_pic", 902000001)),
                _pb_bytes(7, tm.get("clan_name", "")),
                _pb_varint(8, tm.get("rank", 1)),
                _pb_varint(9, tm.get("level", 10)),
                _pb_varint(14, 1),
            ]
        )
        stats_parts.append(_pb_bytes(25, tm_bytes))
    stats_bytes = b"".join(stats_parts)

    return b"".join(
        [
            _pb_varint(1, account_id),
            _pb_varint(2, match_id),
            _pb_varint(5, level_before),
            _pb_varint(6, level_after),
            _pb_bytes(7, income_bytes),
            _pb_bytes(8, stats_bytes),
        ]
    )



@dataclass
class UDPPacket:
    send_option: int
    cmd: int
    seq: int = 0
    order: int = 0
    flags: int = 0
    data: bytes = b""

    @staticmethod
    def is_reliable(cmd: int, send_option: int) -> bool:
        return cmd != UDP_CMD_ACK and send_option in (
            SEND_OPTION_HELLO,
            SEND_OPTION_RELIABLE,
            SEND_OPTION_VAR_RELIABLE,
        )

    @classmethod
    def decode(cls, raw: bytes) -> UDPPacket | None:
        if len(raw) < 5 or raw[0] != UDP_MSG_KEY:
            return None
        crc_expected = raw[1]
        crc_actual = compute_crc7(raw[2:])
        if crc_expected != crc_actual:
            return None
        send_option = raw[2]
        cmd = struct.unpack_from("<H", raw, 3)[0]
        off = 5
        seq = 0
        order = 0
        if cls.is_reliable(cmd, send_option):
            if len(raw) < 12:
                return None
            seq, order = struct.unpack_from("<HH", raw, 5)
            off = 9
        else:
            if len(raw) < 8:
                return None
        flags = raw[off]
        length = struct.unpack_from("<H", raw, off + 1)[0]
        payload = raw[off + 3:off + 3 + length]
        if len(payload) != length:
            return None
        if flags & UDP_FLAG_ENCRYPTION:
            decrypted = tea_decrypt(payload, TEA_KEY)
            if decrypted is None:
                return None
            payload = decrypted
        return cls(send_option=send_option, cmd=cmd, seq=seq, order=order, flags=flags, data=payload)

    def encode(self) -> bytes:
        hdr = bytearray([UDP_MSG_KEY, 0, self.send_option & 0xFF])
        hdr.extend(struct.pack("<H", self.cmd & 0xFFFF))
        if self.is_reliable(self.cmd, self.send_option):
            hdr.extend(struct.pack("<HH", self.seq & 0xFFFF, self.order & 0xFFFF))
        hdr.append(0)
        hdr.extend(struct.pack("<H", len(self.data)))
        hdr.extend(self.data)
        hdr[1] = compute_crc7(hdr[2:])
        return bytes(hdr)


def _seq_diff(a: int, b: int) -> int:
    d = (a - b) & 0xFFFF
    if d >= 0x8000:
        d -= 0x10000
    return d


@dataclass
class PendingSend:
    packet: UDPPacket
    encoded: bytes
    sent_at: float
    retries: int = 0


class PeerTransport:

    def __init__(self, addr: tuple[str, int], sock: socket.socket) -> None:
        self.addr = addr
        self.sock = sock
        self.lock = threading.Lock()
        self.session_key = f"fflocal-{int(time.time() * 1000)}"
        self.local_seq = 1
        self.local_order = 0
        self.remote_max_seq: int | None = None
        self.remote_ack_bits: int = 0
        self.received_seqs: set[int] = set()
        self.pending_sends: dict[int, PendingSend] = {}
        self.last_recv_at = time.monotonic()

    def send_raw(self, packet: UDPPacket) -> None:
        with self.lock:
            is_rel = UDPPacket.is_reliable(packet.cmd, packet.send_option)
            if is_rel:
                packet.seq = self.local_seq
                self.local_seq = (self.local_seq + 1) & 0xFFFF
                if self.local_seq == 0:
                    self.local_seq = 1
                if packet.send_option in (SEND_OPTION_RELIABLE, SEND_OPTION_VAR_RELIABLE):
                    packet.order = self.local_order
                    self.local_order = (self.local_order + 1) & 0xFFFF
                encoded = packet.encode()
                self.pending_sends[packet.seq] = PendingSend(
                    packet=packet,
                    encoded=encoded,
                    sent_at=time.monotonic(),
                )
            else:
                encoded = packet.encode()
        try:
            self.sock.sendto(encoded, self.addr)
        except OSError:
            pass

    def send_msg(self, cmd: int, data: bytes, *, reliable: bool = True, send_option: int | None = None) -> None:
        if send_option is None:
            if cmd in (RUDP_VAR_SYNC_PRI_DATA, RUDP_VAR_SYNC_GRI_DATA):
                send_option = SEND_OPTION_VAR_RELIABLE
            else:
                send_option = SEND_OPTION_RELIABLE if reliable else SEND_OPTION_NONE
        self.send_raw(UDPPacket(send_option=send_option, cmd=cmd, data=data))

    def send_ack(self, ack_seq: int) -> None:
        with self.lock:
            if self.remote_max_seq is None:
                self.remote_max_seq = ack_seq
                self.remote_ack_bits = 1
            else:
                diff = _seq_diff(ack_seq, self.remote_max_seq)
                if diff > 0:
                    if diff < 32:
                        self.remote_ack_bits = ((self.remote_ack_bits << diff) | 1) & 0xFFFFFFFF
                    else:
                        self.remote_ack_bits = 1
                    self.remote_max_seq = ack_seq
                elif -31 <= diff <= 0:
                    self.remote_ack_bits |= (1 << (-diff)) & 0xFFFFFFFF
            ack_val = self.remote_max_seq
            bits_val = self.remote_ack_bits
        w = BinWriter()
        w.u16(ack_val)
        w.u32(bits_val)
        self.send_raw(UDPPacket(send_option=SEND_OPTION_NONE, cmd=UDP_CMD_ACK, data=w.bytes()))

    def on_ack(self, ack: int, ack_bits: int) -> None:
        with self.lock:
            done = []
            for seq in self.pending_sends:
                diff = _seq_diff(ack, seq)
                if diff == 0 or (0 < diff < 32 and (ack_bits & (1 << diff))):
                    done.append(seq)
            for seq in done:
                self.pending_sends.pop(seq, None)

    def mark_received(self, seq: int) -> bool:
        with self.lock:
            if seq in self.received_seqs:
                return False
            self.received_seqs.add(seq)
            if len(self.received_seqs) > 512:
                drop = sorted(self.received_seqs, key=lambda s: _seq_diff(s, seq))[:256]
                self.received_seqs.difference_update(drop)
            return True

    def pump_retransmits(self, now: float) -> None:
        to_resend: list[bytes] = []
        with self.lock:
            for ps in list(self.pending_sends.values()):
                if now - ps.sent_at >= 0.25 and ps.retries < 20:
                    ps.sent_at = now
                    ps.retries += 1
                    to_resend.append(ps.encoded)
        for raw in to_resend:
            try:
                self.sock.sendto(raw, self.addr)
            except OSError:
                break



def _w_vec3_pos_list(w: BinWriter, x: float, y: float, z: float) -> None:
    w.vec3_pos(x, y, z)


def encode_s2c_hello(session_key: str, order_id: int = 1, required_id: int = 1) -> bytes:
    w = BinWriter()
    w.string(session_key)
    w.u16(order_id)
    w.u16(required_id)
    return w.bytes()


def encode_s2c_ping(send_tick_count: int) -> bytes:
    w = BinWriter()
    w.i32(send_tick_count)
    return w.bytes()


def encode_sync_server_time(tick_ms: int) -> bytes:
    w = BinWriter()
    w.u32(tick_ms)
    return w.bytes()


def encode_join_match_res(
    *,
    reason: int,
    room_id: int,
    group_id: int,
    match_time_s: int,
    group_mode: int,
    server_time_s: int,
    match_seed: int,
    airline_start_offset: int,
    airline_start: tuple[float, float, float],
    airline_end: tuple[float, float, float],
    custom_room_role: int = 0,
    custom_room_type: int = 0,
    unused_items: list[int] | None = None,
    unspawned_items: list[int] | None = None,
) -> bytes:
    w = BinWriter()
    w.u32(reason)
    w.u64(room_id)
    w.u64(group_id)
    w.i32(match_time_s)
    w.u8(group_mode)
    w.u32(server_time_s)
    w.u16(match_seed)
    w.u32(custom_room_role)
    w.u32(custom_room_type)
    w.i16(airline_start_offset)
    w.vec3_pos(*airline_start)
    w.vec3_pos(*airline_end)
    u_list = unused_items or []
    w.i32(len(u_list))
    for x in u_list:
        w.i32(x)
    us_list = unspawned_items or []
    w.i32(len(us_list))
    for x in us_list:
        w.u32(x)
    w.i32(0)
    return w.bytes()


def encode_player_join_res(
    *,
    user_id: int,
    player_id: int,
    nickname: str,
    pos: tuple[float, float, float],
    rot: tuple[float, float, float],
    is_bot: bool,
    physx_state: int,
    physx_pose: int,
    equipments: list[tuple[int, int, int]],
    team_index: int,
    item_on_hand: int,
    vehicle_id: int = 0,
    seat_id: int = 0,
    vehicle_data_id: int = 0,
    vehicle_parachute_state: int = 0,
    custom_room_index: int = 0,
    tick_count: int = 0,
    profile: dict | None = None,
) -> bytes:
    w = BinWriter()
    w.u64(user_id)
    w.u32(player_id)
    w.string(nickname)
    w.vec3_pos(*pos)
    w.vec3(*rot)
    w.bool(is_bot)
    w.u8(physx_state)
    w.u8(physx_pose)
    w.i32(len(equipments))
    for slot_id, data_id, uid in equipments:
        w.u8(slot_id)
        w.u32(data_id)
        w.u32(uid)
    w.u8(team_index)
    w.u32(item_on_hand)
    w.u32(vehicle_id)
    w.u8(seat_id)
    w.u16(vehicle_data_id)
    w.u8(vehicle_parachute_state)
    w.u32(custom_room_index)

    w.u32(tick_count)

    prof = profile or {}
    w.u32(int(prof.get("avatar_id", 101000001)))
    w.u32(int(prof.get("skin_color", 0)))
    clothes = [int(c) for c in prof.get("clothes", [])]
    w.i32(len(clothes))
    for c in clothes:
        w.u32(c)
    skills = [int(s) for s in prof.get("skills", [])]
    w.i32(len(skills))
    for s in skills:
        w.u32(s)
    w.u32(int(prof.get("banner_id", 901000001)))
    w.u32(int(prof.get("head_pic", 902000001)))
    w.string(str(prof.get("clan_name", "")))
    w.u32(int(prof.get("season_rank", 1)))
    w.u32(int(prof.get("level", 10)))
    slots = [int(s) for s in prof.get("slots", [])]
    w.i32(len(slots))
    for s in slots:
        w.u32(s)
    w.bool(bool(prof.get("has_elite_pass", True)))
    w.u32(int(prof.get("ep_badge_cnt", 50)))
    w.u32(int(prof.get("ep_badge_id", 0)))
    w.u32(int(prof.get("ep_gold_bonus", 0)))
    w.bool(bool(prof.get("show_rank", True)))
    shows = [int(s) for s in prof.get("shows", [])]
    w.i32(len(shows))
    for s in shows:
        w.u32(s)
    w.string(str(prof.get("group_name", "")))
    w.u32(int(prof.get("group_icon", 0)))
    return w.bytes()


def encode_team_info(team_id: int, teammates: list[dict]) -> bytes:
    w = BinWriter()
    w.u8(team_id)
    w.i32(len(teammates))
    for tm in teammates:
        w.u64(tm["user_id"])
        w.u32(tm["player_id"])
        w.u8(tm["team_index"])
        w.string(tm["nickname"])
        w.bool(bool(tm.get("has_mark", False)))
        w.i16(int(tm.get("mark_x", 0)))
        w.i16(int(tm.get("mark_y", 0)))
        w.bool(bool(tm.get("has_player", True)))
        w.u8(int(tm.get("status", 0)))
    return w.bytes()


def encode_bind_pri_res(bindings: list[tuple[int, int, int]]) -> bytes:
    w = BinWriter()
    w.i32(len(bindings))
    for rep_id, entity_type, entity_game_id in bindings:
        w.u32(rep_id)
        w.u8(entity_type)
        w.u32(entity_game_id)
    return w.bytes()


def _write_rep_var(w: BinWriter, vtype: int, vid: int, val: int | float | bool) -> None:
    w.u8(vtype)
    w.u8(vid)
    if vtype == REP_INT8:
        w.i8(int(val))
    elif vtype == REP_UINT8:
        w.u8(int(val))
    elif vtype == REP_INT16:
        w.i16(int(val))
    elif vtype == REP_UINT16:
        w.u16(int(val))
    elif vtype == REP_INT32:
        w.i32(int(val))
    elif vtype == REP_UINT32:
        w.u32(int(val))
    elif vtype == REP_BOOL:
        w.bool(bool(val))
    elif vtype == REP_FLOAT32:
        w.f32(float(val))
    elif vtype == REP_UINT64:
        w.u64(int(val))
    elif vtype == REP_INT64:
        w.i64(int(val))


def encode_pri_sync(rep_items: list[tuple[int, list[tuple[int, int, int | float | bool]]]]) -> bytes:
    w = BinWriter()
    for rep_id, vars_list in rep_items:
        sub = BinWriter()
        for vtype, vid, val in vars_list:
            _write_rep_var(sub, vtype, vid, val)
        payload = sub.bytes()
        w.u32(rep_id)
        w.u16(len(payload))
        w.raw(payload)
    return w.bytes()


def encode_gri_sync(vars_list: list[tuple[int, int, int | float | bool]]) -> bytes:
    sub = BinWriter()
    for vtype, vid, val in vars_list:
        _write_rep_var(sub, vtype, vid, val)
    payload = sub.bytes()
    w = BinWriter()
    w.u16(len(payload))
    w.raw(payload)
    return w.bytes()


def encode_battle_start_res(key: str, room_id: int, battle_id: int) -> bytes:
    w = BinWriter()
    w.string(key)
    w.u64(room_id)
    w.u64(battle_id)
    return w.bytes()


def encode_optimize_player_states(
    match_time_s: int,
    states: list[tuple[int, tuple[float, float, float], tuple[float, float, float], float, float, int, int, int]],
    tick_ms: int,
) -> bytes:
    w = BinWriter()
    w.i32(match_time_s)
    w.i32(len(states))
    for pid, pos, vel, y_rot, aim_xz, physx_state, physx_pose, platform_id in states:
        w.u8(pid & 0xFF)
        w.vec3_pos(*pos)
        w.vec3(*vel)
        w.u8(pack_rot_byte(y_rot))
        w.u8(pack_rot_byte(aim_xz))
        w.u8(physx_state)
        w.u8(physx_pose)
        w.u8(platform_id)
    w.u32(tick_ms)
    return w.bytes()


def encode_safe_zone_changed(
    stage_id: int,
    outer_center: tuple[float, float],
    outer_radius: int,
    inner_center: tuple[float, float],
    inner_radius: int,
    span_type: int,
    start_time_s: int,
    end_time_s: int,
) -> bytes:
    w = BinWriter()
    w.u8(stage_id)
    w.vec2_pos(*outer_center)
    w.u32(int(outer_radius))
    w.vec2_pos(*inner_center)
    w.u32(int(inner_radius))
    w.u8(span_type)
    w.u32(int(start_time_s))
    w.u32(int(end_time_s))
    return w.bytes()


def encode_sync_inventory_res(
    player_id: int,
    inventories: list[tuple[int, int, int, int]],
    attachments: list[tuple[int, int, int, int]],
    equipments: list[tuple[int, int, int]],
    item_on_hand: int,
) -> bytes:
    w = BinWriter()
    w.u32(player_id)
    w.i32(len(inventories))
    for uid, did, cnt, rtv in inventories:
        w.u32(uid)
        w.u32(did)
        w.u32(cnt)
        w.u32(rtv)
    w.i32(len(attachments))
    for uid, did, cnt, rtv in attachments:
        w.u32(uid)
        w.u32(did)
        w.u32(cnt)
        w.u32(rtv)
    w.i32(len(equipments))
    for slot_id, did, uid in equipments:
        w.u8(slot_id)
        w.u32(did)
        w.u32(uid)
    w.u32(item_on_hand)
    return w.bytes()


def encode_add_pickup_list(
    container_type: int,
    in_water: bool,
    pos: tuple[float, float, float],
    items: list[tuple[int, int, int, int, int, int]],
    move_platform_id: int = 0,
) -> bytes:
    w = BinWriter()
    w.u8(container_type)
    w.bool(in_water)
    w.vec3_pos(*pos)
    w.i32(len(items))
    for uid, did, cnt, cid, rtv, owner in items:
        w.u32(uid)
        w.u32(did)
        w.u32(cnt)
        w.u16(cid)
        w.u16(rtv)
        w.u32(owner)
    w.u8(move_platform_id)
    return w.bytes()


def encode_update_pickup_list(
    containers: list[tuple[int, int, bool, tuple[float, float, float], list[tuple[int, int, int, int, int, int]]]],
) -> bytes:
    w = BinWriter()
    w.i32(len(containers))
    for cid, ctype, in_water, pos, items in containers:
        w.u16(cid)
        w.u8(ctype)
        w.bool(in_water)
        w.vec3_pos(*pos)
        w.i32(len(items))
        for uid, did, cnt, obj_id, rtv, owner in items:
            w.u32(uid)
            w.u32(did)
            w.u32(cnt)
            w.u16(obj_id)
            w.u16(rtv)
            w.u32(owner)
        w.u8(0)
    return w.bytes()


def encode_del_pickup(unique_id: int, data_id: int, count: int, container_obj_id: int = 0, container_type: int = 0) -> bytes:
    w = BinWriter()
    w.u32(unique_id)
    w.u32(data_id)
    w.u32(count)
    w.u16(container_obj_id)
    w.u16(0)
    w.u32(0)
    w.u8(container_type)
    return w.bytes()


def encode_init_vehicles(
    vehicles: list[tuple[int, int, tuple[float, float, float], tuple[float, float, float, float], bool, list[tuple[int, int]]]],
) -> bytes:
    w = BinWriter()
    w.i32(len(vehicles))
    for vid, vdata_id, pos, quat, is_dead, seats in vehicles:
        w.u16(vid)
        w.u16(vdata_id)
        w.vec3_pos(*pos)
        w.quat(*quat)
        w.bool(is_dead)
        w.i32(len(seats))
        for spid, sidx in seats:
            w.u32(spid)
            w.u8(sidx)
    return w.bytes()


def encode_ai_create_batch(
    ais: list[tuple[int, tuple[float, float, float], tuple[float, float, float], int, int, int]],
) -> bytes:
    w = BinWriter()
    w.i32(len(ais))
    for pid, pos, rot, ai_type, physx_state, team_index in ais:
        w.u32(pid)
        w.vec3_pos(*pos)
        w.vec3(*rot)
        w.u8(ai_type)
        w.u8(physx_state)
        w.u8(team_index)
    return w.bytes()


def encode_sync_ai_move(
    player_id: int,
    physx_state: int,
    pos: tuple[float, float, float],
    rot: tuple[float, float, float],
    target_dir: tuple[float, float],
    speed: int,
    cur_time_ms: int,
    path_id: int,
    path_nodes: list[tuple[tuple[float, float, float], int, int]],
) -> bytes:
    w = BinWriter()
    w.u32(player_id)
    w.u8(physx_state)
    w.vec3_pos(*pos)
    w.vec3(*rot)
    w.vec2(*target_dir)
    w.u32(speed)
    w.u32(cur_time_ms)
    w.u32(path_id)
    w.i32(len(path_nodes))
    for npos, arrival_ms, key_seq in path_nodes:
        w.vec3_pos(*npos)
        w.u32(arrival_ms)
        w.u8(key_seq)
    return w.bytes()


def encode_ai_states(ais: list[tuple[int, tuple[float, float, float], tuple[float, float, float], int]], tick_ms: int) -> bytes:
    w = BinWriter()
    w.i32(len(ais))
    for pid, pos, rot, physx_state in ais:
        w.u32(pid)
        w.vec3_pos(*pos)
        w.vec3(*rot)
        w.u8(physx_state)
    w.u32(tick_ms)
    return w.bytes()



class BattleConfig:

    def __init__(self, json_path: Path) -> None:
        raw = json.loads(json_path.read_text(encoding="utf-8"))
        self.waiting_island: dict = raw.get("waiting_island", {})
        self.scenes: dict[str, dict] = raw.get("scenes", {})
        self.ground_samples: dict[str, list] = raw.get("ground_samples", {})
        self.road_samples: dict[str, list] = raw.get("road_samples", {})
        self.terrain_grids: dict[str, dict] = raw.get("terrain_grids", {})
        self.obstacle_grids: dict[str, tuple[float, float, float, int, int, bytes]] = {}
        for k, og in raw.get("obstacle_grids", {}).items():
            b64 = og.get("bitset_zlib_b64")
            if b64:
                self.obstacle_grids[k] = (
                    float(og["x_min"]),
                    float(og["z_min"]),
                    float(og["step"]),
                    int(og["cols"]),
                    int(og["rows"]),
                    zlib.decompress(base64.b64decode(b64)),
                )
        self.valid_pickup_ids: set[int] = {int(x) for x in raw.get("valid_pickup_ids", [])}
        self.ranks: list[dict] = raw.get("ranks", [])
        self.cosmetic_pools: dict[str, list[int]] = raw.get("cosmetic_pools", {})

        self.paradise_ground_meta: list[tuple[float, float, float, str]] = [
            (float(p[0]), float(p[1]), float(p[2]), str(p[3]) if len(p) > 3 else "")
            for p in self.ground_samples.get("Paradise", [])
        ] or [(550.0, 20.0, 120.0, "Ground")]
        self.azores_ground_meta: list[tuple[float, float, float, str]] = [
            (float(p[0]), float(p[1]), float(p[2]), str(p[3]) if len(p) > 3 else "")
            for p in self.ground_samples.get("Azores", [])
        ] or [(-100.0, 25.0, -150.0, "Ground")]
        self.paradise_ground: list[tuple[float, float, float]] = [
            (p[0], p[1], p[2]) for p in self.paradise_ground_meta
        ]
        self.azores_ground: list[tuple[float, float, float]] = [
            (p[0], p[1], p[2]) for p in self.azores_ground_meta
        ]

        self.paradise_roads: list[tuple[float, float, float]] = [
            (float(p[0]), float(p[1]), float(p[2]))
            for p in self.road_samples.get("Paradise", [])
        ]
        self.azores_roads: list[tuple[float, float, float]] = [
            (float(p[0]), float(p[1]), float(p[2]))
            for p in self.road_samples.get("Azores", [])
        ]

        self.paradise_airlines: list[tuple[list[float], list[float]]] = []
        for sname in ("Paradise_Fate", "Paradise_Speed", "Paradise_ZombieGround"):
            for al in self.scenes.get(sname, {}).get("airlines", []):
                self.paradise_airlines.append((al["start"], al["end"]))
        if not self.paradise_airlines:
            self.paradise_airlines = list(DEFAULT_PARADISE_AIRLINES)

        self.xmas_airlines: list[tuple[list[float], list[float]]] = [
            (al["start"], al["end"])
            for al in self.scenes.get("Paradise_Fate_Xmas", {}).get("airlines", [])
        ] or list(self.paradise_airlines)

        self.paradise_vehicles: list[tuple[float, float, float]] = [
            tuple(float(c) for c in v["pos"])
            for v in self.scenes.get("Paradise_BR", {}).get("vehicles", [])
        ]
        self.paradise_speed_vehicles: list[tuple[float, float, float]] = [
            tuple(float(c) for c in v["pos"])
            for v in self.scenes.get("Paradise_Speed", {}).get("vehicles", [])
        ]
        self.azores_vehicles: list[tuple[float, float, float]] = [
            tuple(float(c) for c in v["pos"])
            for v in self.scenes.get("Azores_BR", {}).get("vehicles", [])
        ]
        self.azores_cylinders: list[dict] = self.scenes.get("Azores_Fate", {}).get("cylinders", [])

    def get_scene_spec(self, map_id: int, game_mode: int, match_mode: int) -> dict:
        is_azores = map_id == 3
        is_xmas = map_id == 5
        is_rush = game_mode == GAMEMODE_FATEROYALE
        if is_azores:
            ground = self.azores_ground
            ground_meta = self.azores_ground_meta
            road_points = self.azores_roads or self.azores_vehicles or ground[::max(1, len(ground) // 25)]
            az_sub_cyls = [
                c for c in self.azores_cylinders
                if c.get("name") != "Cylinder_Init" and float(c["scale"][0]) < 1500.0
            ]
            if is_rush and az_sub_cyls:
                cyl = random.choice(az_sub_cyls)
                cx, cz = float(cyl["pos"][0]), float(cyl["pos"][2])
                start_rad = max(380, int(float(cyl["scale"][0])))
                ang = random.uniform(0, math.tau)
                r = start_rad * 0.85
                airlines = [
                    (
                        [cx - math.cos(ang) * r, 350.0, cz - math.sin(ang) * r],
                        [cx + math.cos(ang) * r, 350.0, cz + math.sin(ang) * r],
                    )
                ]
            else:
                cx, cz = -87.0, -167.0
                start_rad = 1150
                airlines = list(DEFAULT_AZORES_AIRLINES)
        else:
            ground = self.paradise_ground
            ground_meta = self.paradise_ground_meta
            road_points = self.paradise_roads or self.paradise_speed_vehicles or ground[::max(1, len(ground) // 25)]
            fate_key = "Paradise_Fate_Xmas" if is_xmas else "Paradise_Fate"
            fate_cyls = [
                c for c in self.scenes.get(fate_key, {}).get("cylinders", [])
                if c.get("name") != "Cylinder1st" and float(c["scale"][0]) < 2000.0
            ]
            if is_rush and fate_cyls:
                cyl = random.choice(fate_cyls)
                cx, cz = float(cyl["pos"][0]), float(cyl["pos"][2])
                start_rad = max(500, int(float(cyl["scale"][0]) * 0.5))
                ang = random.uniform(0, math.tau)
                r = start_rad * 0.85
                airlines = [
                    (
                        [cx - math.cos(ang) * r, 350.0, cz - math.sin(ang) * r],
                        [cx + math.cos(ang) * r, 350.0, cz + math.sin(ang) * r],
                    )
                ]
            else:
                airlines = self.xmas_airlines if is_xmas else self.paradise_airlines
                cx, cz = 531.0, 54.0
                start_rad = 1450

        al_start, al_end = random.choice(airlines)

        bot_count = 49
        player_max_hp = 200
        vehicle_max_hp = 500
        waiting_sec = WAITING_ISLAND_SECS
        is_speed = game_mode in (GAMEMODE_SPEEDROYALE, GAMEMODE_SPEEDROYALE_ZOMBIE)
        has_zombies = game_mode in (GAMEMODE_SPEEDROYALE_ZOMBIE, GAMEMODE_ZOMBIEGROUND, GAMEMODE_PVE_HYAKKI, GAMEMODE_SVZOMBIE)

        if is_rush:
            bot_count = 19
            waiting_sec = 36
            r1 = max(200, int(start_rad * 0.55))
            r2 = max(110, r1 // 2)
            zones = [
                (40, 40, start_rad, r1),
                (45, 35, r1, r2),
                (35, 30, r2, 45),
                (25, 25, 45, 0),
            ]
        elif is_speed:
            bot_count = 39
            player_max_hp = 600
            vehicle_max_hp = 600
            waiting_sec = 38
            zones = [
                (60, 55, start_rad, max(350, start_rad // 2)),
                (75, 50, max(350, start_rad // 2), 180),
                (60, 40, 180, 70),
                (45, 35, 70, 0),
            ]
        elif has_zombies:
            bot_count = 35
            waiting_sec = 38
            zones = [
                (70, 65, start_rad, max(450, start_rad // 2)),
                (90, 60, max(450, start_rad // 2), 200),
                (70, 45, 200, 80),
                (50, 35, 80, 0),
            ]
        else:
            bot_count = 49
            waiting_sec = 38
            zones = [
                (75, 85, start_rad, max(650, int(start_rad * 0.5))),
                (100, 75, max(650, int(start_rad * 0.5)), 320),
                (85, 60, 320, 150),
                (70, 45, 150, 60),
                (50, 35, 60, 0),
            ]

        if is_azores:
            vehicle_points = list(self.azores_vehicles or road_points)
        elif is_speed and self.paradise_speed_vehicles:
            vehicle_points = list(self.paradise_speed_vehicles)
        else:
            vehicle_points = list(self.paradise_vehicles or road_points)
        if not vehicle_points:
            vehicle_points = list(ground[::max(1, len(ground) // 25)])

        return {
            "map_id": map_id,
            "game_mode": game_mode,
            "match_mode": match_mode,
            "is_azores": is_azores,
            "is_rush": is_rush,
            "visual_style": 2 if (is_xmas or not is_azores) else 0,
            "airline": (tuple(float(v) for v in al_start), tuple(float(v) for v in al_end)),
            "ground": ground,
            "ground_meta": ground_meta,
            "road_points": road_points,
            "center": (cx, cz),
            "start_radius": start_rad,
            "bot_count": bot_count,
            "player_max_hp": player_max_hp,
            "vehicle_max_hp": vehicle_max_hp,
            "waiting_sec": waiting_sec,
            "fly_sec": 60.0,
            "is_speed": is_speed,
            "has_zombies": has_zombies,
            "zones": zones,
            "vehicle_points": vehicle_points,
        }

    def terrain_y(self, is_azores: bool, x: float, z: float) -> float:
        key = "Azores" if is_azores else "Paradise"
        tg = self.terrain_grids.get(key)
        if tg:
            step = float(tg.get("step", 25.0))
            cols = int(tg.get("cols", 0))
            rows = int(tg.get("rows", 0))
            grid = tg.get("grid", [])
            if step > 0 and cols > 1 and rows > 1 and grid:
                gx = (x - float(tg["x_min"])) / step
                gz = (z - float(tg["z_min"])) / step
                ix = int(math.floor(gx))
                iz = int(math.floor(gz))
                if 0 <= ix < cols - 1 and 0 <= iz < rows - 1:
                    h00 = grid[iz][ix]
                    h10 = grid[iz][ix + 1]
                    h01 = grid[iz + 1][ix]
                    h11 = grid[iz + 1][ix + 1]
                    vals = [h for h in (h00, h10, h01, h11) if h is not None]
                    if len(vals) == 4:
                        fx = gx - ix
                        fz = gz - iz
                        h0 = h00 + (h10 - h00) * fx
                        h1 = h01 + (h11 - h01) * fx
                        return max(0.5, float(h0 + (h1 - h0) * fz))
                    if vals:
                        return max(0.5, float(sum(vals) / len(vals)))
        pts = self.azores_ground if is_azores else self.paradise_ground
        best_y = pts[0][1]
        best_d2 = 1e18
        for px, py, pz in pts:
            d2 = (px - x) ** 2 + (pz - z) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_y = py
        return max(0.5, best_y)

    def is_blocked(self, map_key: str, x: float, z: float) -> bool:
        og = self.obstacle_grids.get(map_key)
        if og is None:
            return False
        x_min, z_min, step, cols, rows, buf = og
        c = int(math.floor((x - x_min) / step))
        r = int(math.floor((z - z_min) / step))
        if c < 0 or c >= cols or r < 0 or r >= rows:
            return False
        idx = r * cols + c
        return bool(buf[idx >> 3] & (1 << (idx & 7)))

    def nearest_clear(self, map_key: str, x: float, z: float, max_rings: int = 12) -> tuple[float, float]:
        if not self.is_blocked(map_key, x, z):
            return x, z
        og = self.obstacle_grids.get(map_key)
        if og is None:
            return x, z
        x_min, z_min, step, cols, rows, buf = og
        c0 = int(math.floor((x - x_min) / step))
        r0 = int(math.floor((z - z_min) / step))
        for rad in range(1, max_rings + 1):
            for dr in range(-rad, rad + 1):
                for dc in range(-rad, rad + 1):
                    if abs(dr) != rad and abs(dc) != rad:
                        continue
                    c = c0 + dc
                    r = r0 + dr
                    if 0 <= c < cols and 0 <= r < rows:
                        idx = r * cols + c
                        if not (buf[idx >> 3] & (1 << (idx & 7))):
                            return x_min + (c + 0.5) * step, z_min + (r + 0.5) * step
        return x, z



@dataclass
class Participant:
    user_id: int
    player_id: int
    rep_id: int
    nickname: str
    is_bot: bool
    team_index: int
    profile: dict
    pos: list[float]
    rot: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    vel: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    aim_xz: float = 0.0
    physx_state: int = PHYSX_WALKING
    physx_pose: int = POSE_STANDING
    hp: int = 200
    max_hp: int = 200
    ep: int = 0
    max_ep: int = 200
    vest_durability: int = 0
    helmet_durability: int = 0
    alive: bool = True
    knocked: bool = False
    knocked_at: float = 0.0
    rescuer_pid: int = 0
    rescue_start_t: float = 0.0
    likes: int = 0
    kills: int = 0
    damage_dealt: int = 0
    headshots: int = 0
    headshot_kills: int = 0
    knockdowns: int = 0
    moving_distance: float = 0.0
    item_on_hand: int = 1
    equipments: list[tuple[int, int, int]] = field(default_factory=list)
    inventory: dict[int, tuple[int, int, int]] = field(default_factory=dict)
    attachments: list[tuple[int, int, int, int]] = field(default_factory=list)
    vehicle_id: int = 0
    seat_id: int = 0
    vehicle_data_id: int = 0
    joined: bool = False
    dead_order: int = 0
    target_pos: tuple[float, float, float] = (0.0, 20.0, 0.0)
    eject_t: float = 0.5
    next_ai_action_t: float = 0.0
    next_emote_t: float = 4.0
    firing: bool = False
    nav_path: list[tuple[float, float]] = field(default_factory=list)
    pet_id: int = 0
    pet_data_id: int = 0


@dataclass
class PickupItem:
    unique_id: int
    data_id: int
    count: int
    pos: tuple[float, float, float]
    container_type: int = CONTAINER_NORMAL
    container_obj_id: int = 0
    runtime_value: int = 0


@dataclass
class VehicleEntity:
    vehicle_id: int
    rep_id: int
    data_id: int
    pos: list[float]
    quat: tuple[float, float, float, float]
    hp: int
    max_hp: int
    is_dead: bool = False
    seats: dict[int, int] = field(default_factory=dict)


@dataclass
class ZombieEntity:
    ai_id: int
    ai_type: int
    pos: list[float]
    rot_y: float = 0.0
    hp: int = 120
    max_hp: int = 120
    alive: bool = True
    target_pid: int = 0
    next_move_t: float = 0.0
    next_attack_t: float = 0.0



class MatchRoom:

    def __init__(
        self,
        server: BattleServer,
        room_id: int,
        battle_id: int,
        group_id: int,
        room_type: int,
        map_id: int,
        game_mode: int,
        match_mode: int,
        group_mode: int,
        human_account_id: int,
        human_profile: dict,
        bots: list[Participant] | None = None,
        humans: list[tuple[int, dict]] | None = None,
        teams: list[list[tuple[int, dict]]] | None = None,
    ) -> None:
        self.server = server
        self.cfg = server.cfg
        self.room_id = room_id
        self.battle_id = battle_id
        self.group_id = group_id
        self.room_type = room_type
        self.map_id = map_id
        self.game_mode = game_mode
        self.match_mode = match_mode
        self.group_mode = group_mode
        if teams:
            self.teams: list[list[tuple[int, dict]]] = [
                [(int(a), dict(p)) for a, p in t] for t in teams if t
            ]
        elif humans:
            self.teams = [[(int(a), dict(p)) for a, p in humans]]
        else:
            self.teams = [[(int(human_account_id), dict(human_profile))]]
        self.humans: list[tuple[int, dict]] = [pair for t in self.teams for pair in t]
        self.human_account_id = self.humans[0][0]
        self.human_profile = self.humans[0][1]
        self.spec = self.cfg.get_scene_spec(map_id, game_mode, match_mode)

        self.lock = threading.RLock()
        self.created_at = time.monotonic()
        self.battle_started_at = self.created_at
        self.battle_clock_active = False
        self.ended = False
        self.waiting_countdown_s = int(self.spec.get("waiting_sec", WAITING_ISLAND_SECS))
        self.last_waiting_tick_s = -1
        self.transition_sent = False
        self.match_seed = random.randint(1, 65000)

        self.next_uid = 1000
        self.next_rep_id = 100
        self.next_airdrop_id = 1
        self.human_player_id = bot_ai.make_player_id(1, 1)

        self.peers: dict[int, PeerTransport] = {}
        self.addr_to_aid: dict[tuple[str, int], int] = {}
        self.players: dict[int, Participant] = {}
        self.aid_to_pid: dict[int, int] = {}

        self.pickups: dict[int, PickupItem] = {}
        self.pending_pickup_batches: list[list] = []
        self.vehicles: dict[int, VehicleEntity] = {}
        self.zombies: dict[int, ZombieEntity] = {}
        self.icewalls: dict[int, dict] = {}
        self.projectiles: list[dict] = []
        self.active_bombs: list[tuple[float, float, float, float]] = []
        self.landmines: dict[int, dict] = {}
        self.airdrops: dict[int, dict] = {}
        self.dead_counter = 0

        self.zone_stage = 0
        self.zone_substage = 0
        self.zone_stage_timer = 0.0
        self.zone_stage_start_s = 0.0
        self.zone_dmg_acc = 0.0
        self.next_time_sync_t = 5.0
        self.outer_center = list(self.spec["center"])
        self.stage_outer_center_start = list(self.outer_center)
        self.outer_radius = float(self.spec["start_radius"])
        self.inner_center = list(self.spec["center"])
        self.inner_radius = float(self.spec["zones"][0][3])
        self.next_airdrop_t = 45.0
        self.next_bomb_t = random.uniform(75.0, 120.0)
        self.next_bot_combat_t = 1.0
        self.next_bot_fire_t = 1.0
        self.next_zombie_wave_t = 12.0

        self._init_participants(bots)
        if self.room_type == ROOM_BATTLE:
            self._init_world_entities()

    def _alloc_uid(self) -> int:
        self.next_uid += 1
        return self.next_uid

    def _alloc_rep(self) -> int:
        self.next_rep_id += 1
        return self.next_rep_id

    def _valid_pool(self, keys: list[int], fallback: list[int] | None = None) -> list[int]:
        valid = self.cfg.valid_pickup_ids
        if not valid:
            return list(keys)
        filtered = [int(k) for k in keys if int(k) in valid]
        if filtered:
            return filtered
        if fallback:
            fb = [int(k) for k in fallback if int(k) in valid]
            if fb:
                return fb
        return [102]

    def _make_bot_roster(self, count: int) -> list[Participant]:
        return bot_ai.build_bot_roster(
            count=count,
            room_type=self.room_type,
            group_mode=self.group_mode,
            cosmetic_pools=self.cfg.cosmetic_pools,
            ranks=self.cfg.ranks,
            waiting_island=self.cfg.waiting_island,
            spec=self.spec,
            terrain_fn=lambda x, z: self.cfg.terrain_y(self.spec["is_azores"], x, z),
            participant_cls=Participant,
            alloc_uid=self._alloc_uid,
            human_team_id=1,
        )

    def _init_participants(self, reuse_bots: list[Participant] | None) -> None:
        wi = self.cfg.waiting_island
        wi_spawns = wi.get("spawns", [])
        wi_center = wi.get("center", [-31.26, 21.47, -60.78])
        max_hp = self.spec["player_max_hp"]
        if self.room_type == ROOM_WAITING:
            if wi_spawns:
                sp = wi_spawns[0]
                hx, hz = self.cfg.nearest_clear("WaitingIsland", float(sp[0]), float(sp[2]), 6)
                h_pos = [hx, float(sp[1]), hz]
            else:
                hx, hz = self.cfg.nearest_clear(
                    "WaitingIsland",
                    wi_center[0] + random.uniform(-2.0, 2.0),
                    wi_center[2] + random.uniform(-2.0, 2.0),
                    6,
                )
                h_pos = [hx, wi_center[1], hz]
            h_state = PHYSX_WALKING
        else:
            al0, _ = self.spec["airline"]
            h_pos = [float(al0[0]), float(al0[1]), float(al0[2])]
            h_state = PHYSX_ONBOARD

        rep_seq = 0
        for tid, team_members in enumerate(self.teams, 1):
            for idx, (h_aid, h_prof) in enumerate(team_members, 1):
                rep_seq += 1
                fist_uid = self._alloc_uid()
                equipments = [(SLOT_WEAPON_M1, 1, fist_uid)]
                inventory = {fist_uid: (1, 1, 0)}
                hand_item = 1
                if self.room_type == ROOM_WAITING:
                    lobby_wid = _resolve_lobby_weapon_did(h_prof.get("shows", []))
                    w_uid = self._alloc_uid()
                    w_meta = WEAPON_META.get(lobby_wid, ("gun", 30, 201, 25))
                    equipments.append((SLOT_WEAPON_P1, lobby_wid, w_uid))
                    inventory[w_uid] = (lobby_wid, 1, w_meta[1])
                    if w_meta[2] > 0:
                        a_uid = self._alloc_uid()
                        inventory[a_uid] = (w_meta[2], 90, 0)
                    hand_item = w_uid
                spawn_pos = [h_pos[0] + (rep_seq - 1) * 1.2, h_pos[1], h_pos[2]] if self.room_type == ROOM_WAITING else list(h_pos)
                pid = bot_ai.make_player_id(tid, idx)
                human = Participant(
                    user_id=h_aid,
                    player_id=pid,
                    rep_id=rep_seq,
                    nickname=str(h_prof.get("nickname", "LocalPlayer")),
                    is_bot=False,
                    team_index=idx,
                    profile=dict(h_prof),
                    pos=spawn_pos,
                    rot=[0.0, 0.0, 0.0],
                    physx_state=h_state,
                    hp=max_hp,
                    max_hp=max_hp,
                    item_on_hand=hand_item,
                    equipments=equipments,
                    inventory=inventory,
                )
                self.players[human.player_id] = human
                self.aid_to_pid[h_aid] = human.player_id

        if reuse_bots:
            al_start, al_end = self.spec["airline"]
            fly_dur = float(self.spec.get("fly_sec", 60.0))
            ally_anchor: tuple[float, float, float] | None = None
            for src in reuse_bots:
                anchor = ally_anchor if bot_ai.player_team_id(src.player_id) == 1 else None
                eject_t, land_target = bot_ai.assign_bot_schedule(
                    al_start,
                    al_end,
                    fly_dur,
                    self.spec["ground"],
                    lambda x, z: self.cfg.terrain_y(self.spec["is_azores"], x, z),
                    anchor=anchor,
                )
                if bot_ai.player_team_id(src.player_id) == 1 and ally_anchor is None:
                    ally_anchor = land_target
                bot_fist = self._alloc_uid()
                short_id = bot_ai.player_short_id(src.player_id)
                clone_eq = [(SLOT_WEAPON_M1, 1, bot_fist)]
                clone_inv: dict[int, tuple[int, int, int]] = {bot_fist: (1, 1, 0)}
                if self.room_type == ROOM_BATTLE:
                    mk_uid = self._alloc_uid()
                    clone_inv[mk_uid] = (102, random.randint(1, 2), 0)
                clone = Participant(
                    user_id=src.user_id,
                    player_id=src.player_id,
                    rep_id=short_id,
                    nickname=src.nickname,
                    is_bot=True,
                    team_index=src.team_index,
                    profile=dict(src.profile),
                    pos=[float(al_start[0]), float(al_start[1]), float(al_start[2])] if self.room_type == ROOM_BATTLE else list(src.pos),
                    rot=list(src.rot),
                    physx_state=PHYSX_ONBOARD if self.room_type == ROOM_BATTLE else PHYSX_WALKING,
                    hp=max_hp,
                    max_hp=max_hp,
                    item_on_hand=1,
                    equipments=clone_eq,
                    inventory=clone_inv,
                    target_pos=land_target,
                    eject_t=eject_t,
                    next_ai_action_t=random.uniform(0.5, 2.5),
                    pet_id=src.pet_id,
                    pet_data_id=src.pet_data_id,
                )
                self.players[clone.player_id] = clone
                self.aid_to_pid[clone.user_id] = clone.player_id
        else:
            for bot in self._make_bot_roster(self.spec["bot_count"]):
                self.players[bot.player_id] = bot
                self.aid_to_pid[bot.user_id] = bot.player_id

    def _init_world_entities(self) -> None:
        veh_ids = [112, 113, 114, 115, 116, 117, 118]
        if self.spec["is_speed"]:
            veh_ids = [112, 113, 114, 117, 118]
        is_azores = bool(self.spec["is_azores"])
        map_key = "Azores" if is_azores else "Paradise"
        cx, cz = self.spec["center"]
        start_rad = float(self.spec["start_radius"])

        raw_vpts = list(self.spec["vehicle_points"])
        if self.spec["is_speed"]:
            need = max(len(self.players), 40)
            while len(raw_vpts) < need:
                raw_vpts.extend(self.spec["road_points"] or self.spec["ground"][:20])
            veh_limit = len(self.players)
            chosen_vpts = raw_vpts[:veh_limit]
        else:
            veh_limit = 35 if self.spec.get("is_rush") else (65 if is_azores else 95)
            pool_v = list(raw_vpts) + [(float(rp[0]), float(rp[1]), float(rp[2])) for rp in self.spec.get("road_points", [])]
            random.shuffle(pool_v)
            chosen_vpts = []
            min_v_d2 = 40.0 * 40.0
            for vp in pool_v:
                vx, vz = self.cfg.nearest_clear(map_key, float(vp[0]), float(vp[2]), 8)
                if self.spec.get("is_rush") and math.hypot(vx - cx, vz - cz) > start_rad * 1.15:
                    continue
                if all((vx - q[0]) ** 2 + (vz - q[2]) ** 2 >= min_v_d2 for q in chosen_vpts):
                    chosen_vpts.append((vx, float(vp[1]), vz))
                    if len(chosen_vpts) >= veh_limit:
                        break
            if not chosen_vpts and pool_v:
                chosen_vpts = pool_v[:veh_limit]

        for idx, vpos in enumerate(chosen_vpts, start=1):
            vdid = veh_ids[idx % len(veh_ids)]
            vx, vz = self.cfg.nearest_clear(map_key, float(vpos[0]), float(vpos[2]), 8)
            ty = self.cfg.terrain_y(is_azores, vx, vz)
            raw_y = float(vpos[1])
            vy = raw_y + 0.35 if (raw_y > 0.25 and abs(raw_y - ty) <= 3.0) else ty + 0.45
            v = VehicleEntity(
                vehicle_id=idx,
                rep_id=200 + idx,
                data_id=vdid,
                pos=[vx, vy, vz],
                quat=yaw_to_quat(random.uniform(0, 360)),
                hp=self.spec["vehicle_max_hp"],
                max_hp=self.spec["vehicle_max_hp"],
            )
            self.vehicles[v.vehicle_id] = v

        if self.spec["is_speed"]:
            ordered = [p for p in self.players.values() if not p.is_bot] + [
                p for p in self.players.values() if p.is_bot
            ]
            vlist = list(self.vehicles.values())
            for idx, p in enumerate(ordered):
                if idx >= len(vlist):
                    break
                v = vlist[idx]
                v.seats[p.player_id] = 0
                p.vehicle_id = v.vehicle_id
                p.seat_id = 0
                p.vehicle_data_id = v.data_id
                if p.physx_state == PHYSX_ONBOARD:
                    v.pos = [p.pos[0], p.pos[1], p.pos[2]]

        w_pool = self._valid_pool(LOOT_TIERS["weapons_common"])
        w_rare = self._valid_pool([4, 14, 21, 18, 26, 28, 30, 32], w_pool)
        c_pool = self._valid_pool(LOOT_TIERS["consumables"] + [1101, 1102])
        t_pool = self._valid_pool(LOOT_TIERS["throwables"], c_pool)
        g_pool = self._valid_pool(LOOT_TIERS["gloo_walls"], c_pool)
        a_pool = self._valid_pool(LOOT_TIERS["attachments"], c_pool)
        e_pool = self._valid_pool(LOOT_TIERS["vests"] + LOOT_TIERS["helmets"] + LOOT_TIERS["bags"])
        m_pool = self._valid_pool(LOOT_TIERS["mushrooms"], [])
        s_pool = self._valid_pool(LOOT_TIERS["speed_upgrades"], c_pool)

        house_kw = (
            "house", "room", "floor", "shelf", "table", "crate", "box", "tent",
            "garage", "hangar", "warehouse", "shack", "mill", "tower", "dock",
            "bunker", "factory", "plant", "villa", "roof", "balcony", "hall",
            "indoor", "wood", "building", "stair", "2f", "second",
            "terrace", "window", "wall", "door", "pillar", "prop", "furn",
            "interior", "inside", "bed", "cupboard", "sofa", "chair", "desk",
            "cabinet", "wardrobe", "kitchen",
        )
        upper_kw = ("2f", "second", "roof", "stair", "balcony", "terrace")
        house_upper: list[tuple[float, float, float]] = []
        house_ground: list[tuple[float, float, float]] = []
        outdoor_candidates: list[tuple[float, float, float]] = []
        for gp in self.spec.get("ground_meta", []):
            gx, gy_raw, gz, nm = float(gp[0]), float(gp[1]), float(gp[2]), str(gp[3]).lower()
            if self.spec.get("is_rush") and math.hypot(gx - cx, gz - cz) > start_rad * 1.15:
                continue
            if "strop" in nm:
                continue
            ty = self.cfg.terrain_y(is_azores, gx, gz)
            is_house = any(k in nm for k in house_kw)
            if is_house and -0.35 <= (gy_raw - ty) <= 18.0 and max(ty, gy_raw) > 0.25:
                gy_eff = max(ty, min(gy_raw, ty + 18.0))
                if any(k in nm for k in upper_kw) or (gy_eff - ty) >= 2.2:
                    house_upper.append((gx, gy_eff, gz))
                else:
                    house_ground.append((gx, gy_eff, gz))
            elif gy_raw > 0.25 and not self.cfg.is_blocked(map_key, gx, gz):
                gy_out = gy_raw if abs(gy_raw - ty) <= 2.5 else ty
                outdoor_candidates.append((gx, gy_out, gz))
        for rp in self.spec.get("road_points", []):
            rx, ry_raw, rz = float(rp[0]), float(rp[1]), float(rp[2])
            if self.spec.get("is_rush") and math.hypot(rx - cx, rz - cz) > start_rad * 1.15:
                continue
            ry = self.cfg.terrain_y(is_azores, rx, rz)
            ry_out = ry_raw if (ry_raw > 0.25 and abs(ry_raw - ry) <= 2.5) else ry
            if ry_out > 0.25:
                outdoor_candidates.append((rx, ry_out, rz))

        if not outdoor_candidates and not house_upper and not house_ground:
            outdoor_candidates = [
                (float(gp[0]), self.cfg.terrain_y(is_azores, float(gp[0]), float(gp[2])), float(gp[2]))
                for gp in self.spec["ground"]
                if float(gp[1]) > 0.2
            ]
        random.shuffle(house_upper)
        random.shuffle(house_ground)
        house_candidates = house_upper + house_ground
        random.shuffle(outdoor_candidates)

        is_rush_mode = bool(self.spec.get("is_rush"))
        house_cap = 550 if is_rush_mode else (950 if is_azores else 1350)
        total_cap = 700 if is_rush_mode else (1150 if is_azores else 1600)
        min_house_d2 = 2.2 * 2.2
        min_out_d2 = 9.0 * 9.0
        selected_spots: list[tuple[float, float, float]] = []
        house_spot_count = 0
        for gx, gy, gz in house_candidates:
            if all(
                ((gx - sx) ** 2 + (gz - sz) ** 2 >= min_house_d2 or abs(gy - sy) >= 1.8)
                for sx, sy, sz in selected_spots
            ):
                selected_spots.append((gx, gy, gz))
                house_spot_count += 1
                if len(selected_spots) >= house_cap:
                    break
        for gx, gy, gz in outdoor_candidates:
            if all((gx - sx) ** 2 + (gz - sz) ** 2 >= min_out_d2 for sx, _, sz in selected_spots):
                selected_spots.append((gx, gy, gz))
                if len(selected_spots) >= total_cap:
                    break
        if len(selected_spots) < min(180, len(house_candidates) + len(outdoor_candidates)):
            for pt in house_candidates + outdoor_candidates:
                selected_spots.append(pt)
                if len(selected_spots) >= total_cap:
                    break

        cid = 0
        for spot_idx, (gx, gy, gz) in enumerate(selected_spots):
            in_house = spot_idx < house_spot_count
            sub_offsets = [(0.0, 0.0), (1.35, 0.65), (-1.15, 1.15)] if in_house else [(0.0, 0.0)]
            for ox, oz in sub_offsets:
                cid += 1
                cpos = (gx + ox, gy, gz + oz)
                wid = random.choice(w_rare if random.random() < 0.28 else w_pool)
                w_meta = WEAPON_META.get(wid, ("gun", 30, 201, 25))
                u1 = self._alloc_uid()
                self.pickups[u1] = PickupItem(u1, wid, 1, cpos, CONTAINER_NORMAL, cid, w_meta[1])
                if w_meta[2] > 0 and (not self.cfg.valid_pickup_ids or w_meta[2] in self.cfg.valid_pickup_ids):
                    u2 = self._alloc_uid()
                    ammo_cnt = 15 if w_meta[2] in (203, 204, 207) else 60
                    self.pickups[u2] = PickupItem(u2, w_meta[2], ammo_cnt, cpos, CONTAINER_NORMAL, cid, 0)
                u3 = self._alloc_uid()
                did3 = random.choice(e_pool if random.random() < 0.55 else c_pool)
                self.pickups[u3] = PickupItem(
                    u3,
                    did3,
                    1,
                    cpos,
                    CONTAINER_NORMAL,
                    cid,
                    EQUIPMENT_DURABILITY.get(did3, 0),
                )
                u4 = self._alloc_uid()
                if self.spec["is_speed"]:
                    did4 = random.choice(s_pool)
                    cnt4 = 1
                else:
                    roll4 = random.random()
                    if roll4 < 0.32 and g_pool:
                        did4 = g_pool[0]
                        cnt4 = random.randint(1, 2)
                    elif roll4 < 0.68 and t_pool:
                        did4 = random.choice(t_pool)
                        cnt4 = random.randint(1, 2)
                    else:
                        did4 = random.choice(a_pool)
                        cnt4 = 1
                self.pickups[u4] = PickupItem(u4, did4, cnt4, cpos, CONTAINER_NORMAL, cid, 0)
                if in_house or random.random() < 0.45:
                    u5 = self._alloc_uid()
                    did5 = random.choice(a_pool if random.random() < 0.65 else e_pool)
                    self.pickups[u5] = PickupItem(
                        u5,
                        did5,
                        1,
                        cpos,
                        CONTAINER_NORMAL,
                        cid,
                        EQUIPMENT_DURABILITY.get(did5, 0),
                    )

        if m_pool and not self.spec["is_speed"]:
            mush_cap = 26 if is_rush_mode else (36 if is_azores else 54)
            min_m_d2 = 30.0 * 30.0
            mush_spots: list[tuple[float, float, float]] = []
            for gx, gy, gz in reversed(outdoor_candidates):
                if all((gx - mx) ** 2 + (gz - mz) ** 2 >= min_m_d2 for mx, _my, mz in mush_spots) and all(
                    (gx - sx) ** 2 + (gz - sz) ** 2 >= 3.0 * 3.0 for sx, _, sz in selected_spots
                ):
                    mush_spots.append((gx, gy, gz))
                    if len(mush_spots) >= mush_cap:
                        break
            if len(mush_spots) < mush_cap:
                for gx, gy, gz in reversed(outdoor_candidates):
                    ang = random.uniform(0.0, math.tau)
                    ox, oz = self.cfg.nearest_clear(map_key, gx + math.cos(ang) * 4.5, gz + math.sin(ang) * 4.5, 4)
                    if all((ox - mx) ** 2 + (oz - mz) ** 2 >= min_m_d2 for mx, _my, mz in mush_spots):
                        ty_o = self.cfg.terrain_y(is_azores, ox, oz)
                        oy = gy if abs(gy - ty_o) <= 2.0 else ty_o
                        mush_spots.append((ox, oy, oz))
                        if len(mush_spots) >= mush_cap:
                            break
            for mx, my, mz in mush_spots:
                cid += 1
                um = self._alloc_uid()
                self.pickups[um] = PickupItem(um, random.choice(m_pool), 1, (mx, my, mz), CONTAINER_MUSHROOM, cid, 0)

        if self.spec["has_zombies"]:
            self._spawn_zombie_wave(16)

    def _spawn_zombie_wave(self, count: int) -> list[ZombieEntity]:
        z_types = [AI_ZOMBIE_WANDERING, AI_ZOMBIE_ATT_PLAYER, AI_ZOMBIE_THROW, AI_ZOMBIE_EXPLOSIVE]
        spawned: list[ZombieEntity] = []
        base_id = 10_000 + len(self.zombies)
        for i in range(count):
            gp = random.choice(self.spec["ground"])
            z_type = AI_BOSS_TYRANT if (i == 0 and len(self.zombies) > 10) else random.choice(z_types)
            z_hp = 800 if z_type == AI_BOSS_TYRANT else 120
            z = ZombieEntity(
                ai_id=base_id + i + 1,
                ai_type=z_type,
                pos=[float(gp[0]) + random.uniform(-4.0, 4.0), max(0.5, float(gp[1])), float(gp[2]) + random.uniform(-4.0, 4.0)],
                rot_y=random.uniform(0, 360),
                hp=z_hp,
                max_hp=z_hp,
                target_pid=self.human_player_id,
            )
            self.zombies[z.ai_id] = z
            spawned.append(z)
        return spawned

    def elapsed_s(self) -> int:
        return max(0, int(time.monotonic() - self.created_at))

    def tick_ms(self) -> int:
        origin = (
            self.battle_started_at
            if (self.room_type == ROOM_BATTLE and self.battle_clock_active)
            else self.created_at
        )
        return max(0, int((time.monotonic() - origin) * 1000))

    def tick_50hz(self) -> int:
        origin = (
            self.battle_started_at
            if (self.room_type == ROOM_BATTLE and self.battle_clock_active)
            else self.created_at
        )
        return max(0, int(round((time.monotonic() - origin) * 50.0)))

    def alive_count(self) -> int:
        return sum(1 for p in self.players.values() if p.alive)

    def _broadcast_rudp(self, cmd: int, payload: bytes, *, reliable: bool = True, exclude_aid: int | None = None) -> None:
        for aid, peer in list(self.peers.items()):
            if exclude_aid is not None and aid == exclude_aid:
                continue
            peer.send_msg(cmd, payload, reliable=reliable)

    def _broadcast_rudp_near(
        self,
        cmd: int,
        payload: bytes,
        x: float,
        z: float,
        max_dist: float = 140.0,
        *,
        reliable: bool = True,
    ) -> None:
        r2 = max_dist * max_dist
        for aid, peer in list(self.peers.items()):
            pid = self.aid_to_pid.get(aid)
            hp = self.players.get(pid) if pid is not None else None
            if hp is None or ((hp.pos[0] - x) ** 2 + (hp.pos[2] - z) ** 2) <= r2:
                peer.send_msg(cmd, payload, reliable=reliable)

    def send_initial_snapshot(self, peer: PeerTransport, account_id: int) -> None:
        with self.lock:
            human = self.players.get(self.aid_to_pid.get(account_id, self.human_player_id))
            if human is None:
                return
            if self.room_type == ROOM_BATTLE:
                self.battle_started_at = time.monotonic()
                self.battle_clock_active = True
                self.zone_stage = 0
                self.zone_substage = 0
                self.zone_stage_timer = 0.0
                self.zone_stage_start_s = 0.0
                self.stage_outer_center_start = list(self.outer_center)
                self.zone_dmg_acc = 0.0
                self.next_time_sync_t = 5.0
                self.next_airdrop_t = 45.0
                self.next_bomb_t = 60.0
            human.joined = True
            al_start, al_end = self.spec["airline"]
            match_time = (
                max(1, self.waiting_countdown_s - self.elapsed_s()) * 1000
                if self.room_type == ROOM_WAITING
                else 0
            )
            jm = encode_join_match_res(
                reason=0,
                room_id=self.battle_id if self.room_type == ROOM_BATTLE else self.room_id,
                group_id=self.group_id,
                match_time_s=match_time,
                group_mode=self.group_mode,
                server_time_s=0 if self.room_type == ROOM_BATTLE else self.tick_50hz(),
                match_seed=self.match_seed,
                airline_start_offset=0 if (self.room_type != ROOM_BATTLE or self.spec.get("is_rush")) else 500,
                airline_start=al_start,
                airline_end=al_end,
            )
            peer.send_msg(RUDP_JOIN_MATCH, jm, reliable=True)

            tick = 0 if self.room_type == ROOM_BATTLE else self.tick_50hz()
            ordered_players = [human] + [p for p in self.players.values() if p.player_id != human.player_id]
            for p in ordered_players:
                pj = encode_player_join_res(
                    user_id=p.user_id,
                    player_id=p.player_id,
                    nickname=p.nickname,
                    pos=tuple(p.pos),
                    rot=tuple(p.rot),
                    is_bot=p.is_bot,
                    physx_state=p.physx_state,
                    physx_pose=p.physx_pose,
                    equipments=p.equipments,
                    team_index=p.team_index,
                    item_on_hand=p.item_on_hand,
                    vehicle_id=p.vehicle_id,
                    seat_id=p.seat_id,
                    vehicle_data_id=p.vehicle_data_id,
                    vehicle_parachute_state=1 if (self.spec["is_speed"] and p.vehicle_id > 0) else 0,
                    tick_count=tick,
                    profile=p.profile,
                )
                peer.send_msg(RUDP_PLAYER_JOIN, pj, reliable=True)

            human_tid = bot_ai.player_team_id(human.player_id)
            teammates = [
                {
                    "user_id": p.user_id,
                    "player_id": p.player_id,
                    "team_index": p.team_index,
                    "nickname": p.nickname,
                    "has_player": True,
                    "status": 1 if p.alive else 0,
                }
                for p in ordered_players
                if bot_ai.player_team_id(p.player_id) == human_tid
            ]
            peer.send_msg(RUDP_TEAM_INFO, encode_team_info(human_tid, teammates), reliable=True)

            bindings: list[tuple[int, int, int]] = []
            pri_list: list[tuple[int, list[tuple[int, int, int | float | bool]]]] = []
            for p in ordered_players:
                bindings.append((p.rep_id, TAG_PLAYER, p.player_id))
                hand_did = p.inventory.get(p.item_on_hand, (1, 1, 0))[0] if p.item_on_hand > 100 else (p.item_on_hand or 1)
                pri_list.append(
                    (
                        p.rep_id,
                        [
                            (REP_UINT16, PRI_CUR_HP, p.hp),
                            (REP_UINT16, PRI_MAX_HP, p.max_hp),
                            (REP_UINT8, PRI_CUR_EP, p.ep),
                            (REP_UINT8, PRI_MAX_EP, min(255, p.max_ep)),
                            (REP_UINT64, PRI_ITEM_ON_HAND, hand_did),
                            (REP_UINT8, PRI_KILL_COUNT, p.kills),
                        ],
                    )
                )
            for v in self.vehicles.values():
                bindings.append((v.rep_id, TAG_VEHICLE, v.vehicle_id))
                pri_list.append(
                    (
                        v.rep_id,
                        [
                            (REP_UINT16, VPRI_CUR_HP, v.hp),
                            (REP_UINT16, VPRI_MAX_HP, v.max_hp),
                            (REP_BOOL, VPRI_IS_STABLE, True),
                        ],
                    )
                )
            for i in range(0, len(bindings), 25):
                peer.send_msg(RUDP_BIND_PRI, encode_bind_pri_res(bindings[i:i + 25]), reliable=True)
            for i in range(0, len(pri_list), 20):
                peer.send_msg(
                    RUDP_VAR_SYNC_PRI_DATA,
                    encode_pri_sync(pri_list[i:i + 20]),
                    send_option=SEND_OPTION_VAR_RELIABLE,
                )

            if self.room_type == ROOM_WAITING:
                rem = max(1, min(255, self.waiting_countdown_s - self.elapsed_s()))
                gri = encode_gri_sync(
                    [
                        (REP_UINT8, 0, self.alive_count()),
                        (REP_UINT8, 1, rem),
                        (REP_UINT8, 2, rem),
                    ]
                )
            else:
                gri = encode_gri_sync([(REP_UINT8, 0, self.alive_count())])
            peer.send_msg(RUDP_VAR_SYNC_GRI_DATA, gri, send_option=SEND_OPTION_VAR_RELIABLE)

            if not human.inventory:
                fid = self._alloc_uid()
                human.inventory[fid] = (1, 1, 0)
                human.item_on_hand = fid
                human.equipments = [(SLOT_WEAPON_M1, 1, fid)]
            else:
                if self.room_type == ROOM_WAITING:
                    for s, d, u in human.equipments:
                        if s == SLOT_WEAPON_P1:
                            human.item_on_hand = u
                            break
                else:
                    for u, (d, _, _) in human.inventory.items():
                        if d == 1:
                            human.item_on_hand = u
                            if not any(s == SLOT_WEAPON_M1 for s, _, _ in human.equipments):
                                human.equipments.append((SLOT_WEAPON_M1, 1, u))
                            break
            peer.send_msg(
                RUDP_SYNC_INVENTORY_INFO,
                encode_sync_inventory_res(
                    human.player_id,
                    [(uid, did, cnt, rtv) for uid, (did, cnt, rtv) in human.inventory.items()],
                    human.attachments,
                    human.equipments,
                    human.item_on_hand,
                ),
                reliable=True,
            )

            if self.room_type == ROOM_BATTLE:
                veh_rows = [
                    (
                        v.vehicle_id,
                        v.data_id,
                        tuple(v.pos),
                        v.quat,
                        v.is_dead,
                        [(spid, sidx) for spid, sidx in v.seats.items()],
                    )
                    for v in self.vehicles.values()
                ]
                if veh_rows:
                    for i in range(0, len(veh_rows), 20):
                        peer.send_msg(RUDP_INIT_VEHICLE_STATE, encode_init_vehicles(veh_rows[i:i + 20]), reliable=True)

                peer.send_msg(
                    RUDP_SAFE_ZONE_CHANGE,
                    encode_safe_zone_changed(
                        0,
                        (self.outer_center[0], self.outer_center[1]),
                        int(self.outer_radius),
                        (self.inner_center[0], self.inner_center[1]),
                        int(self.inner_radius),
                        1,
                        0,
                        int(self.spec["zones"][0][0]) * 1000,
                    ),
                    reliable=True,
                )
                peer.send_raw(
                    UDPPacket(
                        send_option=SEND_OPTION_NONE,
                        cmd=UDP_SYNC_SERVER_TIME,
                        data=encode_sync_server_time(0),
                    )
                )

                by_cid: dict[int, list[PickupItem]] = {}
                next_auto_cid = max((it.container_obj_id for it in self.pickups.values()), default=0) + 1
                for it in self.pickups.values():
                    cid = it.container_obj_id
                    if cid <= 0:
                        cid = next_auto_cid
                        next_auto_cid += 1
                        it.container_obj_id = cid
                    by_cid.setdefault(cid, []).append(it)
                containers = []
                for cid, group in by_cid.items():
                    lead = group[0]
                    cid_u16 = cid & 0xFFFF
                    containers.append(
                        (
                            cid_u16,
                            lead.container_type,
                            False,
                            lead.pos,
                            [(g.unique_id, g.data_id, g.count, cid_u16, g.runtime_value, 0) for g in group],
                        )
                    )
                containers.sort(key=lambda c: (c[3][0] - al_start[0]) ** 2 + (c[3][2] - al_start[2]) ** 2)
                all_batches: list[list] = []
                batch: list = []
                for cont in containers:
                    candidate_batch = batch + [cont]
                    if batch and len(encode_update_pickup_list(candidate_batch)) > 820:
                        all_batches.append(batch)
                        batch = [cont]
                    else:
                        batch = candidate_batch
                if batch:
                    all_batches.append(batch)
                initial_limit = 20
                for b in all_batches[:initial_limit]:
                    peer.send_msg(
                        RUDP_UPDATE_PICKUPLIST,
                        encode_update_pickup_list(b),
                        reliable=True,
                    )
                self.pending_pickup_batches = list(all_batches[initial_limit:])

                pets = [
                    (p.pet_id, p.pet_data_id, p.player_id, 1, f"Pet{p.player_id}")
                    for p in ordered_players if p.pet_id > 0
                ]
                if pets:
                    pw = BinWriter()
                    pw.i32(len(pets))
                    for pet_id, pet_did, pid, lvl, pname in pets:
                        pw.u32(pet_id)
                        pw.u32(pet_did)
                        pw.u32(pid)
                        pw.u8(lvl)
                        pw.string(pname)
                    peer.send_msg(RUDP_PET_CREATE_BATCH, pw.bytes(), reliable=True)

                if self.zombies:
                    z_rows = [
                        (z.ai_id, tuple(z.pos), (0.0, z.rot_y, 0.0), z.ai_type, PHYSX_WALKING, 99)
                        for z in self.zombies.values() if z.alive
                    ]
                    peer.send_msg(RUDP_AI_CREATE_BATCH, encode_ai_create_batch(z_rows), reliable=True)
                    aw = BinWriter()
                    aw.u8(len(self.players))
                    aw.u8(len(z_rows))
                    peer.send_msg(RUDP_NOTIFY_AI_INFO, aw.bytes(), reliable=True)

            peer.send_msg(RUDP_JOIN_MATCH_FINISHED, b"", reliable=True)
            logging.info(
                "BATTLE %s sent initial snapshot room=%d players=%d vehicles=%d pickups=%d zombies=%d",
                "WAITING" if self.room_type == ROOM_WAITING else "MATCH",
                self.room_id,
                len(ordered_players),
                len(self.vehicles),
                len(self.pickups),
                len(self.zombies),
            )


    def handle_packet(self, addr: tuple[str, int], sock: socket.socket, pkt: UDPPacket) -> None:
        now = time.monotonic()
        with self.lock:
            aid = self.addr_to_aid.get(addr)
            peer = self.peers.get(aid) if aid is not None else None

            if pkt.cmd == UDP_CMD_HELLO:
                if peer is None:
                    peer = PeerTransport(addr, sock)
                    self.peers[-1] = peer
                    self.addr_to_aid[addr] = -1
                peer.last_recv_at = now
                peer.send_raw(
                    UDPPacket(
                        send_option=SEND_OPTION_HELLO,
                        cmd=UDP_CMD_HELLO,
                        data=encode_s2c_hello(peer.session_key, order_id=1, required_id=1),
                    )
                )
                return

            if peer is None:
                peer = PeerTransport(addr, sock)
                self.peers[-1] = peer
                self.addr_to_aid[addr] = -1
            peer.last_recv_at = now

            if pkt.cmd == UDP_CMD_ACK:
                if len(pkt.data) >= 6:
                    r = BinReader(pkt.data)
                    ack_val = r.u16()
                    ack_bits = r.u32()
                    peer.on_ack(ack_val, ack_bits)
                return

            if UDPPacket.is_reliable(pkt.cmd, pkt.send_option):
                peer.send_ack(pkt.seq)
                if not peer.mark_received(pkt.seq):
                    return

            if pkt.cmd == UDP_CMD_PING:
                if len(pkt.data) >= 4:
                    send_tick = struct.unpack_from("<i", pkt.data, 0)[0]
                    peer.send_raw(
                        UDPPacket(
                            send_option=SEND_OPTION_NONE,
                            cmd=UDP_CMD_PING,
                            data=encode_s2c_ping(send_tick),
                        )
                    )
                return

            if pkt.cmd == UDP_CMD_BYEBYE:
                return

            if pkt.cmd == UDP_CMD_LONGTIMENOSEE:
                peer.send_raw(
                    UDPPacket(
                        send_option=SEND_OPTION_NONE,
                        cmd=UDP_SYNC_SERVER_TIME,
                        data=encode_sync_server_time(self.tick_50hz()),
                    )
                )
                return

            if pkt.cmd == RUDP_JOIN_MATCH:
                self._on_c2s_join_match(addr, sock, peer, pkt.data)
                return

            if aid is None or aid < 0:
                return
            pid = self.aid_to_pid.get(aid)
            if pid is None or pid not in self.players:
                return
            human = self.players[pid]
            self._dispatch_gameplay_cmd(peer, human, pkt.cmd, pkt.data)

    def _on_c2s_join_match(self, addr: tuple[str, int], sock: socket.socket, peer: PeerTransport, data: bytes) -> None:
        r = BinReader(data)
        user_id = r.u64()
        _room_id = r.u64()
        room_type = r.u8()
        game_mode = r.u8()
        _service_room_id = r.u64()
        _token = r.string()
        map_id = r.u32()
        self.peers.pop(-1, None)
        self.peers[user_id] = peer
        self.addr_to_aid[addr] = user_id
        logging.info(
            "UDP JoinMatch_Req account=%d room_type=%d map=%d mode=%d room=%d",
            user_id, room_type, map_id, game_mode, self.room_id,
        )
        self.send_initial_snapshot(peer, user_id)

    def _dispatch_gameplay_cmd(self, peer: PeerTransport, human: Participant, cmd: int, data: bytes) -> None:
        r = BinReader(data)
        if cmd == UDP_PLAYER_STATE_SYNC:
            if r.remaining() < 35:
                return
            _pid = r.u32()
            pos = r.vec3_pos()
            rot = r.vec3()
            _tdir = r.vec2()
            vel = r.vec3()
            pstate = r.u8()
            ppose = r.u8()
            aim = r.vec3()
            old_x, old_z = human.pos[0], human.pos[2]
            human.pos = [pos[0], pos[1], pos[2]]
            human.rot = [rot[0], rot[1], rot[2]]
            human.vel = [vel[0], vel[1], vel[2]]
            human.physx_state = pstate
            human.physx_pose = ppose
            human.aim_xz = aim[1]
            dx, dz = pos[0] - old_x, pos[2] - old_z
            dist = math.hypot(dx, dz)
            if 0.0 < dist < 80.0 and self.room_type == ROOM_BATTLE:
                human.moving_distance += dist
            return

        if cmd == RUDP_START_FIRE:
            w = BinWriter()
            w.u32(human.player_id)
            w.u8(0)
            self._broadcast_rudp(RUDP_START_FIRE, w.bytes(), exclude_aid=human.user_id)
            return

        if cmd == RUDP_STOP_FIRE:
            if r.remaining() >= 9:
                _pid = r.u32()
                wuid = r.u32()
                rem_ammo = r.u8()
                if wuid in human.inventory:
                    did, cnt, _ = human.inventory[wuid]
                    human.inventory[wuid] = (did, cnt, rem_ammo)
                w = BinWriter()
                w.u32(human.player_id)
                w.u32(rem_ammo)
                self._broadcast_rudp(RUDP_STOP_FIRE, w.bytes(), exclude_aid=human.user_id)
            return

        if cmd == RUDP_TAKE_DAMAGE:
            if self.room_type == ROOM_WAITING or not human.alive:
                return
            if r.remaining() < 16:
                return
            target_id = r.u32()
            dmg_val = r.u16()
            damager_id = r.u32()
            weapon_did = r.i32()
            hit_part = r.u8()
            target_player = self.players.get(target_id)
            if target_player is None:
                for p in self.players.values():
                    if p.rep_id == target_id:
                        target_player = p
                        break
            target_vehicle = self.vehicles.get(target_id)
            if target_vehicle is None:
                for v in self.vehicles.values():
                    if v.rep_id == target_id:
                        target_vehicle = v
                        break
            if target_id in self.zombies:
                z = self.zombies[target_id]
                if z.alive:
                    z.hp = max(0, z.hp - dmg_val)
                    human.damage_dealt += dmg_val
                    sd = BinWriter()
                    sd.u32(damager_id)
                    sd.u32(target_id)
                    sd.u16(dmg_val)
                    sd.u32(hit_part)
                    sd.i32(weapon_did)
                    peer.send_msg(RUDP_SHOW_DAMAGE, sd.bytes(), reliable=True)
                    if z.hp <= 0:
                        z.alive = False
                        human.kills += 1
                        self._broadcast_rudp(
                            RUDP_VAR_SYNC_PRI_DATA,
                            encode_pri_sync([(human.rep_id, [(REP_UINT8, PRI_KILL_COUNT, human.kills)])]),
                            reliable=True,
                        )
                        dw = BinWriter()
                        dw.u32(z.ai_id)
                        dw.u32(human.player_id)
                        dw.i32(weapon_did)
                        dw.u8(hit_part)
                        self._broadcast_rudp(RUDP_AI_DEAD, dw.bytes(), reliable=True)
                        if self.spec["is_speed"]:
                            uid = self._alloc_uid()
                            up_pool = self._valid_pool(LOOT_TIERS["speed_upgrades"])
                            did = random.choice(up_pool)
                            it = PickupItem(uid, did, 1, (z.pos[0], z.pos[1], z.pos[2]))
                            self.pickups[uid] = it
                            self._broadcast_rudp(
                                RUDP_ADD_PICKUP,
                                self._enc_add_pickup(it),
                                reliable=True,
                            )
                return

            if target_player is not None and target_player.player_id != human.player_id:
                self._apply_damage(human, target_player, dmg_val, weapon_did, hit_part, notify_peer=peer)
            elif target_vehicle is not None:
                v = target_vehicle
                if not v.is_dead:
                    v.hp = max(0, v.hp - dmg_val)
                    self._broadcast_rudp(
                        RUDP_VAR_SYNC_PRI_DATA,
                        encode_pri_sync([(v.rep_id, [(REP_UINT16, VPRI_CUR_HP, v.hp)])]),
                        reliable=True,
                    )
                    if v.hp <= 0:
                        v.is_dead = True
                        vw = BinWriter()
                        vw.u16(v.vehicle_id)
                        vw.u32(human.player_id)
                        vw.i32(weapon_did)
                        vw.u32(0)
                        self._broadcast_rudp(RUDP_VEHICLE_DEAD, vw.bytes(), reliable=True)
            return

        if cmd in (RUDP_PICKUP_INVENTORY, RUDP_PICKUP_INVENTORY_CHECK_TIME):
            if r.remaining() < 8:
                return
            _pid = r.u32()
            item_uid = r.u32()
            it = self.pickups.pop(item_uid, None)
            if it is None:
                return
            if it.data_id in MUSHROOM_ENERGY:
                gain = MUSHROOM_ENERGY[it.data_id]
                human.ep = min(human.max_ep, human.ep + gain)
                self._broadcast_rudp(
                    RUDP_VAR_SYNC_PRI_DATA,
                    encode_pri_sync([(human.rep_id, [(REP_UINT8, PRI_CUR_EP, min(255, human.ep))])]),
                    reliable=True,
                )
                self._broadcast_rudp(
                    RUDP_DEL_PICKUP,
                    encode_del_pickup(it.unique_id, it.data_id, it.count, it.container_obj_id, it.container_type),
                    reliable=True,
                )
                return

            auto_slot = self._detect_auto_equip_slot(human, it.data_id)
            is_primary_gun = (
                it.data_id in WEAPON_META
                and it.data_id not in (1, 3, 9, 10, 16, 17, 20, 25, 27)
            )
            swap_slot: int | None = None
            if auto_slot is None and is_primary_gun:
                cur_slots = {s: (d, u) for s, d, u in human.equipments}
                if SLOT_WEAPON_P1 in cur_slots and SLOT_WEAPON_P2 in cur_slots:
                    if cur_slots[SLOT_WEAPON_P2][1] == human.item_on_hand:
                        swap_slot = SLOT_WEAPON_P2
                    else:
                        swap_slot = SLOT_WEAPON_P1
                    old_did, old_uid = cur_slots[swap_slot]
                    old_inv = human.inventory.pop(old_uid, (old_did, 1, 0))
                    old_drop = PickupItem(
                        old_uid,
                        old_inv[0],
                        old_inv[1],
                        (human.pos[0], human.pos[1], human.pos[2]),
                        runtime_value=old_inv[2],
                    )
                    self.pickups[old_uid] = old_drop
                    dw = BinWriter()
                    dw.u32(old_uid)
                    dw.u32(old_inv[1])
                    dw.u8(0)
                    peer.send_msg(RUDP_DROP_INVENTORY, dw.bytes(), reliable=True)
                    self._broadcast_rudp(RUDP_ADD_PICKUP, self._enc_add_pickup(old_drop), reliable=True)
                    auto_slot = swap_slot
            if auto_slot is None and _item_weight(it.data_id) > 0:
                bag_cap = 150 + sum(BAG_EXTRA_CAPACITY.get(d, 0) for s, d, _ in human.equipments if s == SLOT_BAG)
                cur_cap = sum(_item_weight(d) * c for d, c, _ in human.inventory.values())
                if cur_cap + _item_weight(it.data_id) * it.count > bag_cap:
                    self.pickups[item_uid] = it
                    return

            merged = False
            if auto_slot is None and 100 <= it.data_id < 300:
                for uid, (did, cnt, rtv) in list(human.inventory.items()):
                    if did == it.data_id:
                        human.inventory[uid] = (did, cnt + it.count, rtv)
                        merged = True
                        break
            if not merged:
                human.inventory[item_uid] = (it.data_id, it.count, it.runtime_value)

            pw = BinWriter()
            pw.u32(human.player_id)
            pw.u32(it.unique_id)
            pw.u32(it.data_id)
            pw.u32(it.count)
            pw.u32(it.runtime_value)
            peer.send_msg(RUDP_PICKUP_INVENTORY, pw.bytes(), reliable=True)
            if auto_slot is not None:
                self._equip_item(human, auto_slot, item_uid, it.data_id, it.runtime_value)
            self._broadcast_rudp(
                RUDP_DEL_PICKUP,
                encode_del_pickup(it.unique_id, it.data_id, it.count, it.container_obj_id, it.container_type),
                reliable=True,
            )
            return

        if cmd == RUDP_DROP_INVENTORY:
            if r.remaining() < 8:
                return
            uid = r.u32()
            cnt = r.u32()
            if uid in human.inventory:
                did, cur_cnt, rtv = human.inventory[uid]
                if cnt >= cur_cnt:
                    human.inventory.pop(uid)
                else:
                    human.inventory[uid] = (did, cur_cnt - cnt, rtv)
                dropped = PickupItem(uid, did, min(cnt, cur_cnt), (human.pos[0], human.pos[1], human.pos[2]), runtime_value=rtv)
                self.pickups[uid] = dropped
                dw = BinWriter()
                dw.u32(uid)
                dw.u32(min(cnt, cur_cnt))
                dw.u8(0)
                peer.send_msg(RUDP_DROP_INVENTORY, dw.bytes(), reliable=True)
                self._broadcast_rudp(RUDP_ADD_PICKUP, self._enc_add_pickup(dropped), reliable=True)
            return

        if cmd == RUDP_EQUIP:
            if r.remaining() >= 5:
                slot_id = r.u8()
                uid = r.u32()
                did, _, rtv = human.inventory.get(uid, (uid, 1, 0))
                self._equip_item(human, slot_id, uid, did, rtv)
            return

        if cmd == RUDP_UNEQUIP:
            if r.remaining() >= 1:
                slot_id = r.u8()
                old_uid = 0
                new_eq = []
                for s, d, u in human.equipments:
                    if s == slot_id:
                        old_uid = u
                    else:
                        new_eq.append((s, d, u))
                human.equipments = new_eq
                ew = BinWriter()
                ew.u32(human.player_id)
                ew.u8(slot_id)
                ew.u32(old_uid)
                ew.u32(0)
                ew.u32(0)
                ew.u32(0)
                self._broadcast_rudp(RUDP_EQUIPMENT_CHANGED, ew.bytes(), reliable=True)
            return

        if cmd == RUDP_CHANGE_INVENTORY_ON_HAND:
            if r.remaining() >= 8:
                _pid = r.u32()
                uid = r.u32()
                human.item_on_hand = uid
                did = human.inventory.get(uid, (uid, 1, 0))[0]
                cw = BinWriter()
                cw.u32(human.player_id)
                cw.u32(uid)
                self._broadcast_rudp(RUDP_CHANGE_INVENTORY_ON_HAND, cw.bytes(), reliable=True, exclude_aid=human.user_id)
                self._broadcast_rudp(
                    RUDP_VAR_SYNC_PRI_DATA,
                    encode_pri_sync([(human.rep_id, [(REP_UINT64, PRI_ITEM_ON_HAND, did)])]),
                    reliable=True,
                )
            return

        if cmd == RUDP_TRYUSE_INVENTORY:
            if r.remaining() >= 12:
                uid = r.u32()
                cnt = r.u32()
                did = human.inventory.get(uid, (0, 0, 0))[0]
                uw = BinWriter()
                uw.u32(human.player_id)
                uw.u32(did)
                uw.u32(self.tick_ms())
                peer.send_msg(RUDP_TRYUSE_INVENTORY, uw.bytes(), reliable=True)
            return

        if cmd in (RUDP_USE_ACTIVE_SKILL, RUDP_STOP_ACTIVE_SKILL):
            self._broadcast_rudp(cmd, r.read_bytes(r.remaining()), reliable=True)
            return

        if cmd == RUDP_CANCELUSE_INVENTORY:
            if r.remaining() >= 4:
                uid = r.u32()
                did = human.inventory.get(uid, (0, 0, 0))[0]
                cw = BinWriter()
                cw.u32(human.player_id)
                cw.u32(did)
                self._broadcast_rudp(RUDP_CANCELUSE_INVENTORY, cw.bytes(), reliable=True)
            return

        if cmd == RUDP_USE_INVENTORY:
            if r.remaining() >= 12:
                uid = r.u32()
                cnt = r.u32()
                _param = r.u32()
                if uid in human.inventory:
                    did, cur_cnt, _ = human.inventory[uid]
                    heal = 75 if did in (102, 500000002) else (15 if did == 101 else (30 if did == 103 else 0))
                    if heal > 0:
                        human.hp = min(human.max_hp, human.hp + heal)
                        self._broadcast_rudp(
                            RUDP_VAR_SYNC_PRI_DATA,
                            encode_pri_sync([(human.rep_id, [(REP_UINT16, PRI_CUR_HP, human.hp)])]),
                            reliable=True,
                        )
                        hw = BinWriter()
                        hw.u32(human.player_id)
                        self._broadcast_rudp(UDP_PLAYER_HEAL, hw.bytes(), reliable=False)
                    used = min(cnt, cur_cnt)
                    if cur_cnt <= cnt:
                        human.inventory.pop(uid)
                    else:
                        human.inventory[uid] = (did, cur_cnt - cnt, 0)
                    cw = BinWriter()
                    cw.u32(human.player_id)
                    cw.u32(did)
                    self._broadcast_rudp(RUDP_CANCELUSE_INVENTORY, cw.bytes(), reliable=True)
                    peer.send_msg(
                        RUDP_SYNC_INVENTORY_INFO,
                        encode_sync_inventory_res(
                            human.player_id,
                            [(iuid, idid, icnt, irtv) for iuid, (idid, icnt, irtv) in human.inventory.items()],
                            human.attachments,
                            human.equipments,
                            human.item_on_hand,
                        ),
                        reliable=True,
                    )
            return

        if cmd == RUDP_START_RELOAD:
            if r.remaining() >= 12:
                _pid = r.u32()
                reload_speed = r.f32()
                _wuid = r.u32()
                rw = BinWriter()
                rw.u32(human.player_id)
                rw.f32(reload_speed)
                self._broadcast_rudp(RUDP_START_RELOAD, rw.bytes(), reliable=True, exclude_aid=human.user_id)
            return

        if cmd == RUDP_STOP_RELOAD:
            if r.remaining() >= 12:
                _pid = r.u32()
                rem_ammo = r.i32()
                wuid = r.u32()
                if wuid in human.inventory:
                    did, cnt, old_clip = human.inventory[wuid]
                    base_clip = WEAPON_META.get(did, ("gun", 30, 0, 25))[1] or 30
                    ammo_did = WEAPON_META.get(did, ("gun", 30, 0, 25))[2]
                    target_clip = rem_ammo if rem_ammo > 0 else base_clip
                    needed = max(0, target_clip - old_clip)
                    consumed = 0
                    if ammo_did > 0 and needed > 0:
                        for auid, (adid, acnt, artv) in list(human.inventory.items()):
                            if adid == ammo_did and needed > 0:
                                take = min(acnt, needed)
                                consumed += take
                                needed -= take
                                if acnt <= take:
                                    human.inventory.pop(auid, None)
                                else:
                                    human.inventory[auid] = (adid, acnt - take, artv)
                        clip = min(base_clip, old_clip + consumed) if consumed > 0 else target_clip
                    else:
                        clip = target_clip
                    human.inventory[wuid] = (did, cnt, clip)
                    aw = BinWriter()
                    aw.u32(wuid)
                    aw.u32(clip)
                    peer.send_msg(RUDP_WEAPON_AMMO_IN_CLIP_SYNC, aw.bytes(), reliable=True)
                    sr = BinWriter()
                    sr.u32(human.player_id)
                    sr.i32(clip)
                    self._broadcast_rudp(RUDP_STOP_RELOAD, sr.bytes(), reliable=True)
                    peer.send_msg(
                        RUDP_SYNC_INVENTORY_INFO,
                        encode_sync_inventory_res(
                            human.player_id,
                            [(iuid, idid, icnt, irtv) for iuid, (idid, icnt, irtv) in human.inventory.items()],
                            human.attachments,
                            human.equipments,
                            human.item_on_hand,
                        ),
                        reliable=True,
                    )
            return

        if cmd == RUDP_EQUIP_ATTACHMENT:
            if r.remaining() >= 9:
                weapon_uid = r.u32()
                att_uid = r.u32()
                has_thermal = r.bool()
                att_did = human.inventory.get(att_uid, (att_uid, 1, 0))[0]
                slot_idx = 0
                if 511 <= att_did <= 519:
                    slot_idx = 1
                elif 521 <= att_did <= 529:
                    slot_idx = 2
                elif 531 <= att_did <= 539:
                    slot_idx = 3
                elif 541 <= att_did <= 549:
                    slot_idx = 4
                aw = BinWriter()
                aw.u32(human.player_id)
                aw.u8(slot_idx)
                aw.u32(weapon_uid)
                aw.u32(0)
                aw.u32(0)
                aw.u32(att_did)
                aw.u32(att_uid)
                aw.bool(has_thermal)
                aw.bool(False)
                self._broadcast_rudp(RUDP_ATTACHMENT_CHANGED, aw.bytes(), reliable=True)
            return

        if cmd == RUDP_GETON_VEHICLE:
            if r.remaining() >= 3:
                vid = r.u16()
                as_driver = r.bool()
                v = self.vehicles.get(vid)
                if v and not v.is_dead:
                    seat_idx = 0 if as_driver and 0 not in v.seats.values() else (len(v.seats))
                    v.seats[human.player_id] = seat_idx
                    human.vehicle_id = vid
                    human.seat_id = seat_idx
                    human.vehicle_data_id = v.data_id
                    gw = BinWriter()
                    gw.u16(vid)
                    gw.u32(human.player_id)
                    gw.u8(seat_idx)
                    self._broadcast_rudp(RUDP_GETON_VEHICLE, gw.bytes(), reliable=True)
            return

        if cmd == RUDP_GETOFF_VEHICLE:
            if r.remaining() >= 14:
                vid = r.u16()
                pos = r.vec3_pos()
                v = self.vehicles.get(vid)
                if v:
                    v.seats.pop(human.player_id, None)
                    v.pos = [pos[0], pos[1], pos[2]]
                human.vehicle_id = 0
                human.seat_id = 0
                human.vehicle_data_id = 0
                gw = BinWriter()
                gw.u16(vid)
                gw.u32(human.player_id)
                self._broadcast_rudp(RUDP_GETOFF_VEHICLE, gw.bytes(), reliable=True)
            return

        if cmd == RUDP_EMOTION_ANIMATION:
            if r.remaining() >= 4:
                emo_id = r.u32()
                ew = BinWriter()
                ew.u32(human.player_id)
                ew.u32(emo_id)
                self._broadcast_rudp(RUDP_EMOTION_ANIMATION, ew.bytes(), reliable=True)
            return

        if cmd == RUDP_ADD_ICEWALL:
            if r.remaining() >= 29:
                did = r.u32()
                wall_type = r.i32()
                pos = r.vec3_pos()
                quat = r.quat()
                plat = r.u8()
                iw_id = self._alloc_uid()
                self.icewalls[iw_id] = {"id": iw_id, "type": wall_type, "hp": 700, "pos": pos, "quat": quat, "created_at": time.monotonic()}
                w = BinWriter()
                w.u32(iw_id)
                w.i32(wall_type)
                w.i32(700)
                w.vec3_pos(*pos)
                w.quat(*quat)
                w.u8(plat)
                w.u8(0)
                self._broadcast_rudp(RUDP_ADD_ICEWALL, w.bytes(), reliable=True)
                for iuid, (idid, icnt, irtv) in list(human.inventory.items()):
                    if idid == did or idid == 1201:
                        if icnt <= 1:
                            human.inventory.pop(iuid, None)
                        else:
                            human.inventory[iuid] = (idid, icnt - 1, irtv)
                        peer.send_msg(
                            RUDP_SYNC_INVENTORY_INFO,
                            encode_sync_inventory_res(
                                human.player_id,
                                [(u, d, c, rv) for u, (d, c, rv) in human.inventory.items()],
                                human.attachments,
                                human.equipments,
                                human.item_on_hand,
                            ),
                            reliable=True,
                        )
                        break
            return

        if cmd == RUDP_OPEN_DOOR:
            return

        if cmd == RUDP_GETON_STROP:
            if r.remaining() >= 2:
                strop_id = r.u16()
                t50 = self.tick_50hz()
                self._broadcast_rudp(
                    UDP_SYNC_SERVER_TIME,
                    encode_sync_server_time(t50),
                    reliable=True,
                )
                sw = BinWriter()
                sw.u16(strop_id)
                sw.u32(human.player_id)
                sw.u32(t50 * 20)
                sw.bool(True)
                self._broadcast_rudp(RUDP_GETON_STROP, sw.bytes(), reliable=True)
            return

        if cmd == RUDP_GETOFF_STROP:
            if r.remaining() >= 2:
                strop_id = r.u16()
                _is_manual = r.bool() if r.remaining() >= 1 else True
                sw = BinWriter()
                sw.u16(strop_id)
                sw.u32(human.player_id)
                sw.u32(self.tick_ms())
                sw.bool(True)
                self._broadcast_rudp(RUDP_GETOFF_STROP, sw.bytes(), reliable=True)
            return

        if cmd == RUDP_START_RESCURE:
            if r.remaining() >= 4 and human.alive and not human.knocked:
                target_pid = r.u32()
                start_t = r.u64() if r.remaining() >= 8 else self.tick_ms()
                target = self.players.get(target_pid)
                if target and target.alive and target.knocked:
                    target.rescuer_pid = human.player_id
                    target.rescue_start_t = time.monotonic()
                    sw = BinWriter()
                    sw.bool(True)
                    sw.u32(human.player_id)
                    sw.u32(target_pid)
                    sw.u64(start_t)
                    sw.u64(start_t + 4000)
                    self._broadcast_rudp(RUDP_START_RESCURE, sw.bytes(), reliable=True)
            return

        if cmd == RUDP_STOP_RESCURE:
            if r.remaining() >= 4:
                target_pid = r.u32()
                target = self.players.get(target_pid)
                if target and target.rescuer_pid == human.player_id:
                    target.rescuer_pid = 0
                    target.rescue_start_t = 0.0
                    sw = BinWriter()
                    sw.u32(human.player_id)
                    sw.u32(target_pid)
                    self._broadcast_rudp(RUDP_STOP_RESCURE, sw.bytes(), reliable=True)
            return

        if cmd in (RUDP_SWITCH_OBSERVE, RUDP_SWITCH_CERTAIN_OBSERVE):
            req_pid = r.u32() if r.remaining() >= 4 else 0
            htid = bot_ai.player_team_id(human.player_id)
            teammates_alive = [
                p for p in self.players.values()
                if p.alive and not p.is_bot and bot_ai.player_team_id(p.player_id) == htid and p.player_id != human.player_id
            ]
            pool = teammates_alive or [p for p in self.players.values() if p.alive and p.player_id != human.player_id]
            if pool:
                chosen = next((p for p in pool if p.player_id == req_pid), None)
                if chosen is None:
                    chosen = pool[0]
                ow = BinWriter()
                ow.u32(chosen.player_id)
                peer.send_msg(cmd, ow.bytes(), reliable=True)
            return

        if cmd == RUDP_OBSERVER_LIKE:
            if r.remaining() >= 4:
                target_pid = r.u32()
                target = self.players.get(target_pid)
                if target is not None:
                    target.likes += 1
                    self._broadcast_rudp(
                        RUDP_VAR_SYNC_PRI_DATA,
                        encode_pri_sync([(target.rep_id, [(REP_UINT8, PRI_LIKED_COUNT, min(255, target.likes))])]),
                        reliable=True,
                    )
            return

        if cmd == RUDP_PLAYER_QUIT_REQ:
            reason = r.u8() if r.remaining() >= 1 else 0
            qw = BinWriter()
            qw.u8(reason)
            peer.send_msg(RUDP_PLAYER_QUIT_RES, qw.bytes(), reliable=True)
            if self.room_type == ROOM_BATTLE and not self.ended:
                if human.alive:
                    human.alive = False
                    self.dead_counter += 1
                    human.dead_order = self.dead_counter
                self._finish_match(human)
            return

        if cmd == RUDP_FORCE_SYNC_PLAYER_STATE:
            self._broadcast_player_states()
            return

    def _enc_add_pickup(self, it: PickupItem) -> bytes:
        w = BinWriter()
        w.u32(it.unique_id)
        w.u32(it.data_id)
        w.u32(it.count)
        w.u16(it.container_obj_id)
        w.u16(it.runtime_value)
        w.u32(0)
        w.vec3_pos(*it.pos)
        w.u8(it.container_type)
        w.bool(False)
        w.u8(0)
        return w.bytes()

    def _detect_auto_equip_slot(self, p: Participant, data_id: int) -> int | None:
        if data_id in (301, 302, 303, 307, 309):
            return SLOT_VEST
        if data_id in (304, 305, 306, 308):
            return SLOT_HELMET
        if data_id in (401, 402, 403, 404):
            return SLOT_BAG
        if data_id in (1101, 1102):
            return SLOT_CAMOUFLAGE
        if data_id in (1801, 1802, 1803) or (data_id >= 1200 and data_id in (1201,)):
            return None
        if data_id in WEAPON_META and data_id != 1:
            occupied = {s for s, _, _ in p.equipments}
            if data_id in (3, 9, 10, 20, 25):
                return SLOT_WEAPON_S1
            if data_id in (16, 17, 27):
                return SLOT_WEAPON_M1
            if SLOT_WEAPON_P1 not in occupied:
                return SLOT_WEAPON_P1
            if SLOT_WEAPON_P2 not in occupied:
                return SLOT_WEAPON_P2
            return None
        return None

    def _equip_item(self, p: Participant, slot_id: int, uid: int, did: int, runtime_val: int) -> None:
        old_uid = 0
        new_eq = []
        for s, d, u in p.equipments:
            if s == slot_id:
                old_uid = u
            else:
                new_eq.append((s, d, u))
        new_eq.append((slot_id, did, uid))
        p.equipments = new_eq
        if slot_id in (SLOT_WEAPON_P1, SLOT_WEAPON_P2, SLOT_WEAPON_S1, SLOT_WEAPON_M1):
            p.item_on_hand = uid
        ew = BinWriter()
        ew.u32(p.player_id)
        ew.u8(slot_id)
        ew.u32(old_uid)
        ew.u32(uid)
        ew.u32(did)
        ew.u32(runtime_val)
        self._broadcast_rudp(RUDP_EQUIPMENT_CHANGED, ew.bytes(), reliable=True)

        pri_vars: list[tuple[int, int, int | float | bool]] = []
        if slot_id == SLOT_VEST:
            p.vest_durability = EQUIPMENT_DURABILITY.get(did, 200)
            pri_vars.append((REP_UINT64, PRI_VEST_DURABILITY, p.vest_durability))
        elif slot_id == SLOT_HELMET:
            p.helmet_durability = EQUIPMENT_DURABILITY.get(did, 100)
            pri_vars.append((REP_UINT64, PRI_HELMET_DURABILITY, p.helmet_durability))
        elif slot_id in (SLOT_WEAPON_P1, SLOT_WEAPON_P2, SLOT_WEAPON_S1, SLOT_WEAPON_M1):
            pri_vars.append((REP_UINT64, PRI_ITEM_ON_HAND, did))
        if pri_vars:
            self._broadcast_rudp(RUDP_VAR_SYNC_PRI_DATA, encode_pri_sync([(p.rep_id, pri_vars)]), reliable=True)

    def _apply_damage(
        self,
        attacker: Participant | None,
        target: Participant,
        dmg_val: int,
        weapon_did: int,
        hit_part: int,
        *,
        notify_peer: PeerTransport | None = None,
    ) -> None:
        if not target.alive:
            return
        if target.vest_durability > 0 and hit_part in (0, 2):
            absorbed = min(target.vest_durability, max(1, dmg_val // 3))
            target.vest_durability -= absorbed
            if notify_peer is None:
                dmg_val = max(1, dmg_val - min(absorbed, max(1, dmg_val // 5)))
        target.hp = max(0, target.hp - dmg_val)

        if attacker is not None:
            attacker.damage_dealt += dmg_val
            if hit_part == 1:
                attacker.headshots += 1

        target_peer = self.peers.get(target.user_id) if not target.is_bot else None
        take_peer = notify_peer or target_peer
        if take_peer is not None:
            td = BinWriter()
            td.u32(attacker.player_id if attacker else 0)
            td.u32(target.player_id)
            td.u16(dmg_val)
            td.i32(weapon_did)
            td.i32(0)
            take_peer.send_msg(RUDP_TAKE_DAMAGE, td.bytes(), reliable=True)

        if notify_peer is not None:
            sd = BinWriter()
            sd.u32(attacker.player_id if attacker else 0)
            sd.u32(target.player_id)
            sd.u16(dmg_val)
            sd.u32(hit_part)
            sd.i32(weapon_did)
            notify_peer.send_msg(RUDP_SHOW_DAMAGE, sd.bytes(), reliable=True)

        self._broadcast_rudp(
            RUDP_VAR_SYNC_PRI_DATA,
            encode_pri_sync([(target.rep_id, [(REP_UINT16, PRI_CUR_HP, target.hp)])]),
            reliable=True,
        )

        if target.hp <= 0 and not target.knocked and self.group_mode >= 2:
            target_tid = bot_ai.player_team_id(target.player_id)
            has_standing_mate = any(
                p.alive and not p.knocked and p.player_id != target.player_id
                and bot_ai.player_team_id(p.player_id) == target_tid
                for p in self.players.values()
            )
            if has_standing_mate:
                target.knocked = True
                target.knocked_at = time.monotonic()
                target.knockdowns += 1
                target.hp = 100
                if attacker is not None and attacker.player_id != target.player_id:
                    attacker.knockdowns += 1
                kw = BinWriter()
                kw.u32(target.player_id)
                kw.u32(attacker.player_id if attacker else 0)
                kw.i32(weapon_did)
                kw.u8(min(255, target.knockdowns))
                kw.u64(target.hp)
                kw.u32(0)
                self._broadcast_rudp(RUDP_KNOCK_DOWN, kw.bytes(), reliable=True)
                self._broadcast_rudp(
                    RUDP_VAR_SYNC_PRI_DATA,
                    encode_pri_sync([(target.rep_id, [(REP_UINT16, PRI_CUR_HP, target.hp)])]),
                    reliable=True,
                )
                return

        if target.hp <= 0:
            target.alive = False
            target.knocked = False
            target.rescuer_pid = 0
            if target.firing:
                target.firing = False
                self._broadcast_rudp(RUDP_STOP_FIRE, self._write_stop_fire(target.player_id, 0), reliable=True)
            self.dead_counter += 1
            target.dead_order = self.dead_counter
            if attacker is not None and attacker.player_id != target.player_id:
                attacker.kills += 1
                if hit_part == 1:
                    attacker.headshot_kills += 1
                self._broadcast_rudp(
                    RUDP_VAR_SYNC_PRI_DATA,
                    encode_pri_sync([(attacker.rep_id, [(REP_UINT8, PRI_KILL_COUNT, attacker.kills)])]),
                    reliable=True,
                )

            is_azores = bool(self.spec.get("is_azores"))
            ground_y = self.cfg.terrain_y(is_azores, target.pos[0], target.pos[2])
            box_y = ground_y if abs(target.pos[1] - ground_y) > 0.6 else max(ground_y, target.pos[1])
            box_pos = (target.pos[0], box_y, target.pos[2])
            box_cid = 2000 + bot_ai.player_short_id(target.player_id)
            dw = BinWriter()
            dw.u32(target.player_id)
            obs_pid = 0
            target_tid = bot_ai.player_team_id(target.player_id)
            mate_alive = next(
                (p.player_id for p in self.players.values() if p.alive and bot_ai.player_team_id(p.player_id) == target_tid and p.player_id != target.player_id),
                0,
            )
            if mate_alive:
                obs_pid = mate_alive
            elif attacker is not None and attacker.alive and attacker.player_id != target.player_id:
                obs_pid = attacker.player_id
            else:
                obs_pid = next((p.player_id for p in self.players.values() if p.alive and p.player_id != target.player_id), 0)
            dw.u32(obs_pid)
            dw.i32(weapon_did)
            dw.u8(hit_part)
            dw.vec3_pos(*box_pos)
            dw.u32(attacker.player_id if attacker else 0)
            dw.u16(box_cid)
            dw.bool(False)
            dw.u32(0)
            self._broadcast_rudp(RUDP_DEAD, dw.bytes(), reliable=True)

            drop_items: list[tuple[int, int, int, int, int, int]] = []
            seen_dids: set[int] = set()
            for uid, (did, cnt, rtv) in list(target.inventory.items()):
                if did <= 1 or cnt <= 0:
                    continue
                if did in seen_dids and did not in (102, 201, 202, 203, 204, 205, 206, 207):
                    continue
                seen_dids.add(did)
                drop_rtv = rtv
                if did in WEAPON_META and drop_rtv <= 0:
                    drop_rtv = WEAPON_META[did][1]
                elif did in EQUIPMENT_DURABILITY and drop_rtv <= 0:
                    drop_rtv = EQUIPMENT_DURABILITY[did]
                drop_items.append((self._alloc_uid(), did, cnt, box_cid, drop_rtv, 0))
                if len(drop_items) >= 8:
                    break
            for _slot, did, _uid in list(target.equipments):
                if did <= 1 or did in seen_dids or len(drop_items) >= 8:
                    continue
                seen_dids.add(did)
                drop_rtv = WEAPON_META[did][1] if did in WEAPON_META else EQUIPMENT_DURABILITY.get(did, 0)
                drop_items.append((self._alloc_uid(), did, 1, box_cid, drop_rtv, 0))
            if not drop_items:
                w_common = self._valid_pool(LOOT_TIERS["weapons_common"])
                fallback_wid = random.choice(w_common)
                fw_meta = WEAPON_META.get(fallback_wid, ("gun", 30, 201, 25))
                drop_items.append((self._alloc_uid(), fallback_wid, 1, box_cid, fw_meta[1], 0))
                if fw_meta[2] > 0:
                    drop_items.append((self._alloc_uid(), fw_meta[2], 30, box_cid, 0, 0))
                drop_items.append((self._alloc_uid(), 102, 1, box_cid, 0, 0))
            for uid, did, cnt, cid, rtv, _ in drop_items:
                self.pickups[uid] = PickupItem(uid, did, cnt, box_pos, CONTAINER_DEADBOX, cid, rtv)
            self._broadcast_rudp(
                RUDP_ADD_PICKUPLIST,
                encode_add_pickup_list(CONTAINER_DEADBOX, False, box_pos, drop_items),
                reliable=True,
            )

            alive = self.alive_count()
            self._broadcast_rudp(RUDP_VAR_SYNC_GRI_DATA, encode_gri_sync([(REP_UINT8, 0, alive)]), reliable=True)

            if alive <= 1:
                winner = next((p for p in self.players.values() if p.alive), None) or self.players.get(self.human_player_id)
                if winner:
                    self._finish_match(winner)


    def step(self, dt: float, now: float) -> None:
        with self.lock:
            for peer in self.peers.values():
                peer.pump_retransmits(now)
            if self.ended or not self.peers:
                return

            if self.room_type == ROOM_WAITING:
                self._step_waiting_island(dt)
            else:
                self._step_battle(dt)

    def _write_emotion(self, player_id: int, emo_id: int) -> bytes:
        w = BinWriter()
        w.u32(player_id)
        w.u32(emo_id)
        return w.bytes()

    def _write_fire(self, player_id: int, state: int) -> bytes:
        w = BinWriter()
        w.u32(player_id)
        w.u8(0 if state else 1)
        return w.bytes()

    def _write_stop_fire(self, player_id: int, rem_ammo: int) -> bytes:
        w = BinWriter()
        w.u32(player_id)
        w.u32(rem_ammo)
        return w.bytes()

    def _step_waiting_island(self, dt: float) -> None:
        wi_bounds = self.cfg.waiting_island.get("deck_bounds", {"x": [-54.0, -13.0], "z": [-88.0, -48.0], "y": 21.47})
        elapsed = self.elapsed_s()
        rem = max(0, min(255, self.waiting_countdown_s - elapsed))
        if elapsed != self.last_waiting_tick_s:
            self.last_waiting_tick_s = elapsed
            gri = encode_gri_sync(
                [
                    (REP_UINT8, 0, self.alive_count()),
                    (REP_UINT8, 1, rem),
                    (REP_UINT8, 2, rem),
                ]
            )
            self._broadcast_rudp(RUDP_VAR_SYNC_GRI_DATA, gri, reliable=True)

        bot_ai.step_waiting_bots(self, dt, wi_bounds, RUDP_EMOTION_ANIMATION, self._write_emotion)
        self._broadcast_player_states()
        if elapsed >= self.next_time_sync_t:
            self.next_time_sync_t = elapsed + 2.0
            self._broadcast_rudp(
                UDP_SYNC_SERVER_TIME,
                encode_sync_server_time(self.tick_50hz()),
                reliable=False,
            )

        if not self.transition_sent and elapsed >= self.waiting_countdown_s:
            self.transition_sent = True
            self.server.transition_waiting_to_battle(self)

    def _step_battle(self, dt: float) -> None:
        human = self.players.get(self.human_player_id)
        if human is not None and not human.joined:
            return
        elapsed = time.monotonic() - self.battle_started_at
        al_start, al_end = self.spec["airline"]
        fly_dur = max(1.0, float(self.spec.get("fly_sec", 60.0)))
        plane_u = min(1.0, elapsed / fly_dur)
        plane_pos = (
            float(al_start[0]) + (float(al_end[0]) - float(al_start[0])) * plane_u,
            float(al_start[1]),
            float(al_start[2]) + (float(al_end[2]) - float(al_start[2])) * plane_u,
        )

        w_common = self._valid_pool(LOOT_TIERS["weapons_common"])
        now = time.monotonic()
        self._step_knockdowns(dt, now)
        self._step_projectiles(dt)
        self._step_icewalls(now)
        bot_ai.step_battle_bots(
            self,
            dt,
            elapsed,
            plane_pos,
            WEAPON_META,
            w_common,
            EQUIPMENT_DURABILITY,
            RUDP_START_FIRE,
            RUDP_STOP_FIRE,
            self._write_fire,
            self._write_stop_fire,
            RUDP_DEL_PICKUP,
            encode_del_pickup,
        )

        if self.pending_pickup_batches:
            to_send = self.pending_pickup_batches[:5]
            self.pending_pickup_batches = self.pending_pickup_batches[5:]
            for b in to_send:
                self._broadcast_rudp(RUDP_UPDATE_PICKUPLIST, encode_update_pickup_list(b), reliable=True)

        self._step_safe_zone(dt, elapsed)

        if elapsed >= self.next_time_sync_t:
            self.next_time_sync_t = elapsed + (1.0 if elapsed < 6.0 else 10.0)
            self._broadcast_rudp(
                UDP_SYNC_SERVER_TIME,
                encode_sync_server_time(self.tick_50hz()),
                reliable=False,
            )

        if self.spec["has_zombies"]:
            self._step_zombies(dt, elapsed)

        self._step_events(elapsed)

        self._broadcast_player_states()

    def _step_safe_zone(self, dt: float, elapsed: float) -> None:
        stages = self.spec["zones"]
        if self.zone_stage >= len(stages):
            return
        wait_s, shrink_s, rad_start, rad_end = stages[self.zone_stage]
        stage_elapsed = max(0.0, elapsed - self.zone_stage_start_s)
        self.zone_stage_timer = stage_elapsed
        now_ms = int(round(max(0.0, elapsed) * 1000))
        now_50hz = int(round(max(0.0, elapsed) * 50.0))
        if self.zone_substage == 0:
            if stage_elapsed >= wait_s:
                self.zone_substage = 1
                self.zone_stage_timer = 0.0
                self.zone_stage_start_s = elapsed
                self.stage_outer_center_start = list(self.outer_center)
                self._broadcast_rudp(
                    RUDP_SAFE_ZONE_CHANGE,
                    encode_safe_zone_changed(
                        self.zone_stage,
                        (self.outer_center[0], self.outer_center[1]),
                        int(self.outer_radius),
                        (self.inner_center[0], self.inner_center[1]),
                        int(self.inner_radius),
                        2,
                        now_ms,
                        now_ms + int(shrink_s * 1000),
                    ),
                    reliable=True,
                )
                self._broadcast_rudp(
                    UDP_SYNC_SERVER_TIME,
                    encode_sync_server_time(now_50hz),
                    reliable=False,
                )
        else:
            frac = min(1.0, stage_elapsed / max(1.0, float(shrink_s)))
            self.outer_radius = rad_start + (rad_end - rad_start) * frac
            self.outer_center[0] = (
                self.stage_outer_center_start[0]
                + (self.inner_center[0] - self.stage_outer_center_start[0]) * frac
            )
            self.outer_center[1] = (
                self.stage_outer_center_start[1]
                + (self.inner_center[1] - self.stage_outer_center_start[1]) * frac
            )
            if frac >= 1.0:
                self.zone_stage += 1
                self.zone_substage = 0
                self.zone_stage_timer = 0.0
                self.zone_stage_start_s = elapsed
                self.stage_outer_center_start = list(self.outer_center)
                if self.zone_stage < len(stages):
                    nw, _ns, n_start, n_end = stages[self.zone_stage]
                    ang = random.uniform(0, math.tau)
                    off = max(0.0, (n_start - n_end) * 0.35)
                    self.inner_center = [
                        self.outer_center[0] + math.cos(ang) * off,
                        self.outer_center[1] + math.sin(ang) * off,
                    ]
                    self.inner_radius = float(n_end)
                    self._broadcast_rudp(
                        RUDP_SAFE_ZONE_CHANGE,
                        encode_safe_zone_changed(
                            self.zone_stage,
                            (self.outer_center[0], self.outer_center[1]),
                            int(self.outer_radius),
                            (self.inner_center[0], self.inner_center[1]),
                            int(self.inner_radius),
                            1,
                            now_ms,
                            now_ms + int(nw * 1000),
                        ),
                        reliable=True,
                    )
                    self._broadcast_rudp(
                        UDP_SYNC_SERVER_TIME,
                        encode_sync_server_time(now_50hz),
                        reliable=False,
                    )

        if self.zone_stage == 0 and self.zone_substage == 0:
            return
        self.zone_dmg_acc += dt
        if self.zone_dmg_acc >= 1.0:
            ticks = int(self.zone_dmg_acc)
            self.zone_dmg_acc -= ticks
            stage_dps_table = (1, 2, 4, 7, 12)
            dps = stage_dps_table[min(self.zone_stage, len(stage_dps_table) - 1)]
            zone_dmg = dps * ticks
            for p in list(self.players.values()):
                if not p.alive or p.physx_state in (PHYSX_ONBOARD, PHYSX_SKYDIVING, PHYSX_PARACHUTING):
                    continue
                d = math.hypot(p.pos[0] - self.outer_center[0], p.pos[2] - self.outer_center[1])
                if d > self.outer_radius:
                    self._apply_damage(None, p, zone_dmg, 0, 0)

    def _step_knockdowns(self, dt: float, now: float) -> None:
        if self.group_mode < 2:
            return
        for p in list(self.players.values()):
            if not p.alive or not p.knocked:
                continue
            if p.rescuer_pid > 0:
                rescuer = self.players.get(p.rescuer_pid)
                if rescuer and rescuer.alive and not rescuer.knocked:
                    if now - p.rescue_start_t >= 4.0:
                        p.knocked = False
                        p.hp = 20
                        rp_id = p.rescuer_pid
                        p.rescuer_pid = 0
                        p.rescue_start_t = 0.0
                        rw = BinWriter()
                        rw.u32(p.player_id)
                        rw.u32(rp_id)
                        self._broadcast_rudp(RUDP_KNOCK_REVIVE, rw.bytes(), reliable=True)
                        self._broadcast_rudp(
                            RUDP_VAR_SYNC_PRI_DATA,
                            encode_pri_sync([(p.rep_id, [(REP_UINT16, PRI_CUR_HP, p.hp)])]),
                            reliable=True,
                        )
                        continue
                else:
                    p.rescuer_pid = 0
                    p.rescue_start_t = 0.0
            else:
                if p.is_bot:
                    p_tid = bot_ai.player_team_id(p.player_id)
                    bot_mate = next(
                        (m for m in self.players.values() if m.is_bot and m.alive and not m.knocked and bot_ai.player_team_id(m.player_id) == p_tid and m.player_id != p.player_id),
                        None,
                    )
                    if bot_mate and math.hypot(bot_mate.pos[0] - p.pos[0], bot_mate.pos[2] - p.pos[2]) < 12.0:
                        p.rescuer_pid = bot_mate.player_id
                        p.rescue_start_t = now
                        sw = BinWriter()
                        sw.bool(True)
                        sw.u32(bot_mate.player_id)
                        sw.u32(p.player_id)
                        sw.u64(self.tick_ms())
                        sw.u64(self.tick_ms() + 4000)
                        self._broadcast_rudp(RUDP_START_RESCURE, sw.bytes(), reliable=True)
                        continue
                if now - p.knocked_at >= 0.5:
                    p.knocked_at = now
                    self._apply_damage(None, p, 2, 0, 0)

    def place_bot_icewall(self, bot: Participant, target_xz: tuple[float, float]) -> None:
        dx = float(target_xz[0]) - bot.pos[0]
        dz = float(target_xz[1]) - bot.pos[2]
        dist = math.hypot(dx, dz)
        if dist < 0.1:
            yaw = math.radians(bot.rot[1])
            ux, uz = math.sin(yaw), math.cos(yaw)
        else:
            ux, uz = dx / dist, dz / dist
        is_azores = bool(self.spec.get("is_azores"))
        wx = bot.pos[0] + ux * 2.2
        wz = bot.pos[2] + uz * 2.2
        wy = self.cfg.terrain_y(is_azores, wx, wz)
        half_yaw = math.atan2(ux, uz) * 0.5
        quat = (0.0, math.sin(half_yaw), 0.0, math.cos(half_yaw))
        iw_id = self._alloc_uid()
        self.icewalls[iw_id] = {"id": iw_id, "type": 2, "hp": 700, "pos": (wx, wy, wz), "quat": quat, "created_at": time.monotonic()}
        w = BinWriter()
        w.u32(iw_id)
        w.i32(2)
        w.i32(700)
        w.vec3_pos(wx, wy, wz)
        w.quat(*quat)
        w.u8(0)
        w.u8(0)
        self._broadcast_rudp(RUDP_ADD_ICEWALL, w.bytes(), reliable=True)

    def throw_bot_projectile(self, bot: Participant, data_id: int, target_xz: tuple[float, float]) -> None:
        dx = float(target_xz[0]) - bot.pos[0]
        dz = float(target_xz[1]) - bot.pos[2]
        dist = max(1.0, math.hypot(dx, dz))
        spd = 13.0
        vx = (dx / dist) * spd
        vz = (dz / dist) * spd
        vy = 5.5
        pid = self._alloc_uid()
        sx, sy, sz = bot.pos[0], bot.pos[1] + 1.4, bot.pos[2]
        is_azores = bool(self.spec.get("is_azores"))
        tx = float(target_xz[0])
        tz = float(target_xz[1])
        ty = self.cfg.terrain_y(is_azores, tx, tz)
        w = BinWriter()
        w.u32(pid)
        w.u32(data_id)
        w.vec3_pos(sx, sy, sz)
        w.vec3(vx, vy, vz)
        w.u32(bot.player_id)
        self._broadcast_rudp(RUDP_PROJECTILE_THROW, w.bytes(), reliable=True)
        self.projectiles.append({
            "id": pid,
            "data_id": data_id,
            "owner": bot,
            "pos": (tx, ty, tz),
            "timer": 2.8,
        })

    def _step_projectiles(self, dt: float) -> None:
        if not self.projectiles:
            return
        keep = []
        for proj in self.projectiles:
            proj["timer"] -= dt
            if proj["timer"] > 0.0:
                keep.append(proj)
                continue
            px, py, pz = proj["pos"]
            w = BinWriter()
            w.u32(proj["id"])
            w.u32(proj["data_id"])
            w.vec3_pos(px, py, pz)
            self._broadcast_rudp(RUDP_PROJECTILE_EXPLODE, w.bytes(), reliable=True)
            if proj["data_id"] == 601:
                owner = proj.get("owner")
                owner_tid = bot_ai.player_team_id(owner.player_id) if owner is not None else -1
                for target in list(self.players.values()):
                    if not target.alive:
                        continue
                    if owner is not None and bot_ai.player_team_id(target.player_id) == owner_tid:
                        continue
                    d = math.hypot(target.pos[0] - px, target.pos[2] - pz)
                    if d <= 8.0:
                        dmg = max(18, int(95 * (1.0 - d / 8.5)))
                        self._apply_damage(owner, target, dmg, 601, 2)
        self.projectiles = keep

    def bot_start_rescue(self, bot: Participant, target: Participant) -> None:
        if not target.alive or not target.knocked:
            return
        target.rescuer_pid = bot.player_id
        target.rescue_start_t = time.monotonic()
        start_t = self.tick_ms()
        sw = BinWriter()
        sw.bool(True)
        sw.u32(bot.player_id)
        sw.u32(target.player_id)
        sw.u64(start_t)
        sw.u64(start_t + 4000)
        self._broadcast_rudp(RUDP_START_RESCURE, sw.bytes(), reliable=True)

    def bot_drop_item(self, bot: Participant, data_id: int, count: int) -> None:
        uid = self._alloc_uid()
        is_azores = bool(self.spec.get("is_azores"))
        dx = bot.pos[0] + random.uniform(-0.8, 0.8)
        dz = bot.pos[2] + random.uniform(-0.8, 0.8)
        dy = self.cfg.terrain_y(is_azores, dx, dz)
        drop = PickupItem(uid, data_id, count, (dx, dy, dz), 0, 0, 0)
        self.pickups[uid] = drop
        self._broadcast_rudp(RUDP_ADD_PICKUP, self._enc_add_pickup(drop), reliable=True)

    def bot_play_emote(self, bot: Participant, emote_id: int) -> None:
        self._broadcast_rudp(RUDP_EMOTION_ANIMATION, self._write_emotion(bot.player_id, emote_id), reliable=True)

    def _step_icewalls(self, now: float) -> None:
        expired = [
            iw_id for iw_id, iw in list(self.icewalls.items())
            if iw.get("hp", 0) <= 0 or (now - float(iw.get("created_at", now))) >= 60.0
        ]
        for iw_id in expired:
            self.icewalls.pop(iw_id, None)
            rw = BinWriter()
            rw.u32(iw_id)
            self._broadcast_rudp(RUDP_REMOVE_ICEWALL, rw.bytes(), reliable=True)

    def damage_icewall_on_ray(self, x1: float, z1: float, x2: float, z2: float, dmg: int) -> bool:
        dx = x2 - x1
        dz = z2 - z1
        len2 = dx * dx + dz * dz
        if len2 < 1e-4:
            return False
        for iw_id, iw in list(self.icewalls.items()):
            if iw.get("hp", 0) <= 0:
                continue
            pos = iw.get("pos")
            if not pos:
                continue
            wx, wz = float(pos[0]), float(pos[2])
            t = ((wx - x1) * dx + (wz - z1) * dz) / len2
            if 0.05 <= t <= 0.95:
                px = x1 + t * dx
                pz = z1 + t * dz
                if (px - wx) ** 2 + (pz - wz) ** 2 <= 3.6:
                    iw["hp"] = max(0, int(iw["hp"]) - max(1, dmg))
                    if iw["hp"] <= 0:
                        self.icewalls.pop(iw_id, None)
                        rw = BinWriter()
                        rw.u32(iw_id)
                        self._broadcast_rudp(RUDP_REMOVE_ICEWALL, rw.bytes(), reliable=True)
                    return True
        return False

    def bot_start_reload(self, bot: Participant, reload_speed: float = 1.0) -> None:
        rw = BinWriter()
        rw.u32(bot.player_id)
        rw.f32(reload_speed)
        self._broadcast_rudp_near(RUDP_START_RELOAD, rw.bytes(), bot.pos[0], bot.pos[2], 140.0, reliable=True)

    def bot_finish_reload(self, bot: Participant, wuid: int, clip: int) -> None:
        if wuid in bot.inventory:
            did, cnt, _ = bot.inventory[wuid]
            bot.inventory[wuid] = (did, cnt, clip)
        sr = BinWriter()
        sr.u32(bot.player_id)
        sr.i32(clip)
        self._broadcast_rudp_near(RUDP_STOP_RELOAD, sr.bytes(), bot.pos[0], bot.pos[2], 140.0, reliable=True)

    def bot_exit_vehicle(self, bot: Participant) -> None:
        vid = bot.vehicle_id
        if vid <= 0:
            return
        v = self.vehicles.get(vid)
        if v is not None and v.driver_pid == bot.player_id:
            v.driver_pid = 0
        bot.vehicle_id = 0
        gw = BinWriter()
        gw.u16(vid)
        gw.u32(bot.player_id)
        self._broadcast_rudp(RUDP_GETOFF_VEHICLE, gw.bytes(), reliable=True)

    def _step_zombies(self, dt: float, elapsed: float) -> None:
        self.next_zombie_wave_t -= dt
        if self.next_zombie_wave_t <= 0 and len([z for z in self.zombies.values() if z.alive]) < 18:
            self.next_zombie_wave_t = 35.0
            new_z = self._spawn_zombie_wave(8)
            rows = [(z.ai_id, tuple(z.pos), (0.0, z.rot_y, 0.0), z.ai_type, PHYSX_WALKING, 99) for z in new_z]
            self._broadcast_rudp(RUDP_AI_CREATE_BATCH, encode_ai_create_batch(rows), reliable=True)

        map_key = "Azores" if self.spec.get("is_azores") else "Paradise"
        candidates = [p for p in self.players.values() if p.alive and not p.knocked and p.physx_state in (PHYSX_WALKING, PHYSX_SWIMMING)]
        ai_states = []
        for z in list(self.zombies.values()):
            if not z.alive:
                continue
            target = min(
                candidates,
                key=lambda q: (q.pos[0] - z.pos[0]) ** 2 + (q.pos[2] - z.pos[2]) ** 2,
                default=None,
            )
            if target:
                dx = target.pos[0] - z.pos[0]
                dz = target.pos[2] - z.pos[2]
                dist = math.hypot(dx, dz)
                if 2.2 < dist < 95.0:
                    spd = 3.5 if z.ai_type == AI_ZOMBIE_EXPLOSIVE else (2.8 if z.ai_type == AI_BOSS_TYRANT else 3.1)
                    nx = z.pos[0] + (dx / dist) * min(dist, spd * dt)
                    nz = z.pos[2] + (dz / dist) * min(dist, spd * dt)
                    if self.cfg.is_blocked(map_key, nx, nz):
                        nx, nz = self.cfg.nearest_clear(map_key, nx, nz, 4)
                    z.pos[0] = nx
                    z.pos[2] = nz
                    z.pos[1] = self.cfg.terrain_y(self.spec["is_azores"], z.pos[0], z.pos[2])
                    z.rot_y = math.degrees(math.atan2(dx, dz)) % 360.0
                    z.next_move_t -= dt
                    if z.next_move_t <= 0:
                        z.next_move_t = 1.1
                        move = encode_sync_ai_move(
                            z.ai_id, PHYSX_WALKING, tuple(z.pos), (0.0, z.rot_y, 0.0),
                            (dx / dist, dz / dist), int(spd * 100), self.tick_ms(), 1,
                            [(tuple(target.pos), self.tick_ms() + 1000, 1)],
                        )
                        self._broadcast_rudp(UDP_SYNC_AI_MOVE, move, reliable=False)
                elif dist <= 2.3:
                    if z.ai_type == AI_ZOMBIE_EXPLOSIVE:
                        z.alive = False
                        self._apply_damage(None, target, 26, 0, 2)
                        dw = BinWriter()
                        dw.u32(z.ai_id)
                        self._broadcast_rudp(RUDP_AI_DEAD, dw.bytes(), reliable=True)
                        continue
                    z.next_attack_t -= dt
                    if z.next_attack_t <= 0:
                        z.next_attack_t = 1.7
                        dmg = 22 if z.ai_type == AI_BOSS_TYRANT else 12
                        self._apply_damage(None, target, dmg, 0, 2)
            ai_states.append((z.ai_id, tuple(z.pos), (0.0, z.rot_y, 0.0), PHYSX_WALKING))
        if ai_states:
            self._broadcast_rudp(UDP_AI_STATE_SYNC, encode_ai_states(ai_states[:30], self.tick_ms()), reliable=False)

    def _step_events(self, elapsed: float) -> None:
        if elapsed >= self.next_airdrop_t and len(self.airdrops) < 4:
            self.next_airdrop_t = elapsed + 75.0
            ad_id = self.next_airdrop_id
            self.next_airdrop_id += 1
            gp = random.choice(self.spec["ground"])
            ax, ay, az = float(gp[0]), max(0.5, float(gp[1])), float(gp[2])
            self.airdrops[ad_id] = {"id": ad_id, "pos": [ax, ay + 120.0, az], "land_y": ay, "dropped": False}
            sw = BinWriter()
            sw.vec3_pos(ax, ay, az)
            sw.u32(15)
            sw.i8(1)
            self._broadcast_rudp(RUDP_AIRDROP_START, sw.bytes(), reliable=True)

            cid = 1800 + ad_id
            ad_items = [
                (self._alloc_uid(), random.choice(self._valid_pool(LOOT_TIERS["weapons_airdrop"], LOOT_TIERS["weapons_common"])), 1, cid, 30, 0),
                (self._alloc_uid(), 303, 1, cid, 260, 0),
                (self._alloc_uid(), 306, 1, cid, 240, 0),
                (self._alloc_uid(), 1201, 3, cid, 0, 0),
            ]
            for uid, did, cnt, _cid, rtv, _ in ad_items:
                self.pickups[uid] = PickupItem(uid, did, cnt, (ax, ay, az), CONTAINER_AIRDROP, cid, rtv)
            self._broadcast_rudp(
                RUDP_ADD_PICKUPLIST,
                encode_add_pickup_list(CONTAINER_AIRDROP, False, (ax, ay, az), ad_items),
                reliable=True,
            )

        if self.active_bombs:
            keep_bombs: list[tuple[float, float, float, float]] = []
            for exp_t, bx, bz, brad in self.active_bombs:
                if elapsed < exp_t:
                    keep_bombs.append((exp_t, bx, bz, brad))
                    continue
                for target in list(self.players.values()):
                    if not target.alive or target.physx_state != PHYSX_WALKING:
                        continue
                    d = math.hypot(target.pos[0] - bx, target.pos[2] - bz)
                    if d <= brad:
                        dmg = max(35, int(85 * (1.0 - d / (brad + 1.5))))
                        self._apply_damage(None, target, dmg, 0, 2)
                for v in list(self.vehicles.values()):
                    if v.is_dead:
                        continue
                    if math.hypot(v.pos[0] - bx, v.pos[2] - bz) <= brad + 1.5:
                        v.hp = max(0, v.hp - 140)
                        if v.hp <= 0:
                            v.is_dead = True
                            vw = BinWriter()
                            vw.u16(v.vehicle_id)
                            self._broadcast_rudp(RUDP_VEHICLE_DEAD, vw.bytes(), reliable=True)
            self.active_bombs = keep_bombs

        if (
            not self.spec.get("is_rush")
            and len(self.players) >= 30
            and self.zone_stage < 3
            and self.inner_radius >= 150.0
            and elapsed >= self.next_bomb_t
        ):
            self.next_bomb_t = elapsed + random.uniform(100.0, 150.0)
            map_key = "Azores" if self.spec.get("is_azores") else "Paradise"
            ang_c = random.uniform(0.0, math.tau)
            dist_c = random.uniform(0.0, max(35.0, self.inner_radius * 0.55))
            dzx, dzz = self.cfg.nearest_clear(
                map_key,
                self.inner_center[0] + math.cos(ang_c) * dist_c,
                self.inner_center[1] + math.sin(ang_c) * dist_c,
                12,
            )
            zone_rad = 55
            total_ms = 22000
            bomb_count = random.randint(8, 12)
            targets: list[tuple[float, float, int, float]] = []
            for _ in range(bomb_count):
                ba = random.uniform(0.0, math.tau)
                br = random.uniform(0.0, float(zone_rad - 7))
                bx = dzx + math.cos(ba) * br
                bz = dzz + math.sin(ba) * br
                delay_s = random.uniform(8.0, 20.0)
                targets.append((bx, bz, int(delay_s * 1000.0), delay_s))
            targets.sort(key=lambda t: t[3])
            bw = BinWriter()
            bw.vec2_pos(dzx, dzz)
            bw.u8(zone_rad)
            bw.i32(total_ms)
            bw.i32(len(targets))
            for bx, bz, delay_ms, delay_s in targets:
                bw.vec2_pos(bx, bz)
                bw.u8(8)
                bw.i32(delay_ms)
                self.active_bombs.append((elapsed + delay_s, bx, bz, 8.0))
            self._broadcast_rudp(RUDP_BOMB, bw.bytes(), reliable=True)

    def _broadcast_player_states(self) -> None:
        tick = self.tick_ms()
        mt = max(1000, (self.waiting_countdown_s - self.elapsed_s()) * 1000) if self.room_type == ROOM_WAITING else tick
        for peer_aid, peer in list(self.peers.items()):
            own_pid = self.aid_to_pid.get(peer_aid, 0)
            states = []
            for p in self.players.values():
                if p.player_id == own_pid:
                    continue
                if not p.alive and self.room_type == ROOM_BATTLE:
                    continue
                states.append(
                    (
                        p.player_id,
                        (p.pos[0], p.pos[1], p.pos[2]),
                        (p.vel[0], p.vel[1], p.vel[2]),
                        p.rot[1],
                        p.aim_xz,
                        p.physx_state,
                        p.physx_pose,
                        0,
                    )
                )
            for i in range(0, len(states), 20):
                pkt_bytes = encode_optimize_player_states(mt, states[i:i + 20], tick)
                peer.send_msg(UDP_PLAYER_STATE_SYNC_V2, pkt_bytes, reliable=False)

    def _finish_match(self, human: Participant) -> None:
        if self.ended:
            return
        self.ended = True
        total = len(self.players)
        surv = max(1, int(time.monotonic() - self.battle_started_at))
        self._broadcast_rudp(RUDP_MATCH_END, b"", reliable=True)
        for h_aid, _ in self.humans:
            pid = self.aid_to_pid.get(int(h_aid))
            hp = self.players.get(pid) if pid else None
            if hp is None:
                continue
            rank = 1 if hp.alive else max(2, total - hp.dead_order + 1)
            self.server.finalize_match(self, hp, rank=rank, survival_time=surv)



class BattleServer:

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 18790,
        config_path: Path | None = None,
        *,
        on_match_result: Callable[[int, dict, bytes], None] | None = None,
        on_push_tcp: Callable[[int, int, int, bytes], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        if config_path is None:
            config_path = Path(__file__).resolve().parent / "assets" / "battle-scenes.json"
        self.cfg = BattleConfig(config_path)
        self.on_match_result = on_match_result
        self.on_push_tcp = on_push_tcp

        self.sock: socket.socket | None = None
        self._stop_event = threading.Event()
        self._recv_thread: threading.Thread | None = None
        self._sim_thread: threading.Thread | None = None
        self._lock = threading.RLock()

        self._next_match_id = 50_000
        self.waiting_rooms: dict[int, MatchRoom] = {}
        self.battle_rooms: dict[int, MatchRoom] = {}
        self.addr_room: dict[tuple[str, int], MatchRoom] = {}
        self.account_active: dict[int, dict] = {}

    def start(self) -> int:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((self.host, self.port))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._stop_event.clear()

        self._recv_thread = threading.Thread(target=self._recv_loop, name="freefire-battle-udp", daemon=True)
        self._sim_thread = threading.Thread(target=self._sim_loop, name="freefire-battle-sim", daemon=True)
        self._recv_thread.start()
        self._sim_thread.start()
        logging.info("Battle UDP/RUDP server listening at %s:%d", self.host, self.port)
        return self.port

    def stop(self) -> None:
        self._stop_event.set()
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def create_match_for_player(
        self,
        account_id: int,
        profile: dict,
        *,
        map_id: int = 1,
        game_mode: int = 1,
        match_mode: int = 1,
        group_mode: int = 0,
        server_addr: str = "10.0.2.2:18790",
    ) -> dict:
        return self.create_match_for_group(
            [(account_id, profile)],
            group_id=account_id,
            map_id=map_id,
            game_mode=game_mode,
            match_mode=match_mode,
            group_mode=group_mode,
            server_addr=server_addr,
        )

    def create_match_for_group(
        self,
        members: list[tuple[int, dict]],
        *,
        group_id: int = 0,
        map_id: int = 1,
        game_mode: int = 1,
        match_mode: int = 1,
        group_mode: int = 0,
        server_addr: str = "10.0.2.2:18790",
    ) -> dict:
        return self.create_match_for_teams(
            [members],
            group_id=group_id,
            map_id=map_id,
            game_mode=game_mode,
            match_mode=match_mode,
            group_mode=group_mode,
            server_addr=server_addr,
        )

    def create_match_for_teams(
        self,
        teams: list[list[tuple[int, dict]]],
        *,
        group_id: int = 0,
        map_id: int = 1,
        game_mode: int = 1,
        match_mode: int = 1,
        group_mode: int = 0,
        server_addr: str = "10.0.2.2:18790",
    ) -> dict:
        with self._lock:
            self._next_match_id += 2
            waiting_id = self._next_match_id
            battle_id = self._next_match_id + 1
            flat_members = [pair for t in teams for pair in t]
            lead_aid, lead_prof = flat_members[0]
            gid = int(group_id or lead_aid)

            waiting = MatchRoom(
                server=self,
                room_id=waiting_id,
                battle_id=battle_id,
                group_id=gid,
                room_type=ROOM_WAITING,
                map_id=map_id,
                game_mode=game_mode,
                match_mode=match_mode,
                group_mode=group_mode,
                human_account_id=lead_aid,
                human_profile=lead_prof,
                humans=flat_members,
                teams=teams,
            )
            self.waiting_rooms[waiting_id] = waiting
            ntf_bytes = build_matchmaking_suss_ntf(
                match_id=waiting_id,
                server_addr=server_addr,
                secret=TEA_KEY.hex(),
                prepare_token=f"{battle_id:016x}",
                map_id=map_id,
                game_mode=game_mode,
                match_mode=match_mode,
                level_visual_style=waiting.spec["visual_style"],
            )
            info = {
                "match_id": waiting_id,
                "battle_id": battle_id,
                "map_id": map_id,
                "game_mode": game_mode,
                "match_mode": match_mode,
                "group_mode": group_mode,
                "server_addr": server_addr,
                "ntf_bytes": ntf_bytes,
                "room": waiting,
            }
            for aid, _ in flat_members:
                self.account_active[int(aid)] = info
            return info

    def cancel_matchmaking(self, account_id: int) -> None:
        with self._lock:
            info = self.account_active.pop(account_id, None)
            if info:
                r = info.get("room")
                if r:
                    r.ended = True
                    self.waiting_rooms.pop(r.room_id, None)
                    self.battle_rooms.pop(r.battle_id, None)

    def reconnect_info(self, account_id: int) -> dict | None:
        with self._lock:
            info = self.account_active.get(account_id)
            if not info:
                return None
            r = info.get("room")
            if r and r.ended:
                self.account_active.pop(account_id, None)
                return None
            return info

    def transition_waiting_to_battle(self, waiting: MatchRoom) -> None:
        with self._lock:
            bots = [p for p in waiting.players.values() if p.is_bot]
            battle = MatchRoom(
                server=self,
                room_id=waiting.battle_id,
                battle_id=waiting.battle_id,
                group_id=waiting.group_id,
                room_type=ROOM_BATTLE,
                map_id=waiting.map_id,
                game_mode=waiting.game_mode,
                match_mode=waiting.match_mode,
                group_mode=waiting.group_mode,
                human_account_id=waiting.human_account_id,
                human_profile=waiting.human_profile,
                bots=bots,
                humans=waiting.humans,
                teams=waiting.teams,
            )
            self.battle_rooms[battle.battle_id] = battle
            for h_aid, _ in waiting.humans:
                info = self.account_active.get(int(h_aid))
                if info:
                    info["room"] = battle
                    info["ntf_bytes"] = build_matchmaking_suss_ntf(
                        match_id=battle.battle_id,
                        server_addr=info["server_addr"],
                        secret=TEA_KEY.hex(),
                        prepare_token=f"{battle.battle_id:016x}",
                        map_id=battle.map_id,
                        game_mode=battle.game_mode,
                        match_mode=battle.match_mode,
                        level_visual_style=battle.spec["visual_style"],
                    )

            payload = encode_battle_start_res(
                key=f"{battle.battle_id:016x}",
                room_id=battle.room_id,
                battle_id=battle.battle_id,
            )
            for peer in waiting.peers.values():
                peer.send_msg(RUDP_BATTLE_START, payload, reliable=True)
            logging.info(
                "WAITING -> BATTLE transition waiting=%d battle=%d map=%d mode=%d bots=%d",
                waiting.room_id,
                battle.battle_id,
                battle.map_id,
                battle.game_mode,
                len(bots),
            )

    def finalize_match(self, room: MatchRoom, human: Participant, *, rank: int, survival_time: int) -> None:
        player_count = len(room.players)
        coins_gain = max(20, (player_count - rank + 1) * 5 + human.kills * 25)
        exp_gain = max(30, (player_count - rank + 1) * 8 + human.kills * 40 + survival_time // 5)
        rp_delta = (30 if rank <= 3 else (10 if rank <= 15 else -5)) + human.kills * 4 if room.match_mode == 2 else 0

        stats_summary = {
            "match_id": room.battle_id,
            "rank": rank,
            "player_count": player_count,
            "kills": human.kills,
            "damage": human.damage_dealt,
            "survival_time": survival_time,
            "headshots": human.headshots,
            "headshot_kills": human.headshot_kills,
            "knockdowns": human.knockdowns,
            "moving_distance": int(human.moving_distance),
            "coins_gain": coins_gain,
            "exp_gain": exp_gain,
            "rp_delta": rp_delta,
            "map_id": room.map_id,
            "game_mode": room.game_mode,
            "match_mode": room.match_mode,
            "group_mode": room.group_mode,
            "avatar_id": int(human.profile.get("avatar_id", 101000001)),
            "banner_id": int(human.profile.get("banner_id", 901000001)),
            "head_pic": int(human.profile.get("head_pic", 902000001)),
            "clothes": list(human.profile.get("clothes", [])),
            "clan_name": str(human.profile.get("clan_name", "")),
            "nickname": human.nickname,
        }

        def _build_res_with_prog(prog: dict) -> bytes:
            stats_summary.update(prog)
            return build_match_stats_res(
                account_id=human.user_id,
                match_id=room.battle_id,
                rank=rank,
                player_count=player_count,
                kills=human.kills,
                damage=human.damage_dealt,
                survival_time=survival_time,
                headshots=human.headshots,
                headshot_kills=human.headshot_kills,
                knockdowns=human.knockdowns,
                moving_distance=int(human.moving_distance),
                map_id=room.map_id,
                game_mode=room.game_mode,
                match_mode=room.match_mode,
                group_mode=room.group_mode,
                avatar_id=stats_summary["avatar_id"],
                banner_id=stats_summary["banner_id"],
                head_pic=stats_summary["head_pic"],
                clothes=stats_summary["clothes"],
                clan_name=stats_summary["clan_name"],
                nickname=human.nickname,
                level_before=int(prog.get("level_before", 10)),
                level_after=int(prog.get("level_after", 10)),
                exp_before=int(prog.get("exp_before", 0)),
                exp_after=int(prog.get("exp_after", exp_gain)),
                exp_gain=exp_gain,
                coins_before=int(prog.get("coins_before", 0)),
                coins_after=int(prog.get("coins_after", coins_gain)),
                coins_gain=coins_gain,
                rank_before=int(prog.get("rank_before", 1)),
                rank_after=int(prog.get("rank_after", 1)),
                rp_before=int(prog.get("rp_before", 1000)),
                rp_after=int(prog.get("rp_after", 1000 + rp_delta)),
                rp_delta=rp_delta,
            )

        res_bytes = b""
        if self.on_match_result is not None:
            try:
                prog = self.on_match_result(human.user_id, stats_summary)
                if isinstance(prog, dict):
                    res_bytes = _build_res_with_prog(prog)
            except Exception:
                logging.exception("Failed persisting match stats")
        if not res_bytes:
            res_bytes = _build_res_with_prog({})

        if self.on_push_tcp is not None:
            try:
                self.on_push_tcp(human.user_id, 4, 1, res_bytes)
            except Exception:
                logging.exception("Failed pushing MATCHSTATS_NTF over TCP")

        with self._lock:
            self.account_active.pop(human.user_id, None)
            self.waiting_rooms.pop(room.room_id, None)
            self.battle_rooms.pop(room.battle_id, None)

    def _route_packet(self, addr: tuple[str, int], pkt: UDPPacket) -> MatchRoom | None:
        with self._lock:
            if pkt.cmd == RUDP_JOIN_MATCH and len(pkt.data) >= 18:
                r = BinReader(pkt.data)
                _uid = r.u64()
                room_id = r.u64()
                room_type = r.u8()
                if room_type == ROOM_WAITING and room_id in self.waiting_rooms:
                    room = self.waiting_rooms[room_id]
                    self.addr_room[addr] = room
                    return room
                if room_id in self.battle_rooms:
                    room = self.battle_rooms[room_id]
                    self.addr_room[addr] = room
                    return room
                if room_id in self.waiting_rooms:
                    room = self.waiting_rooms[room_id]
                    self.addr_room[addr] = room
                    return room
                if self.battle_rooms:
                    room = next(reversed(self.battle_rooms.values()))
                    self.addr_room[addr] = room
                    return room
            if addr in self.addr_room:
                return self.addr_room[addr]
            if self.battle_rooms:
                room = next(reversed(self.battle_rooms.values()))
                self.addr_room[addr] = room
                return room
            if self.waiting_rooms:
                room = next(reversed(self.waiting_rooms.values()))
                self.addr_room[addr] = room
                return room
            return None

    def _recv_loop(self) -> None:
        assert self.sock is not None
        while not self._stop_event.is_set():
            try:
                raw, addr = self.sock.recvfrom(65535)
            except TimeoutError:
                continue
            except OSError:
                if self._stop_event.is_set():
                    break
                continue
            pkt = UDPPacket.decode(raw)
            if pkt is None:
                continue
            room = self._route_packet(addr, pkt)
            if room is not None and not room.ended:
                room.handle_packet(addr, self.sock, pkt)

    def _sim_loop(self) -> None:
        last = time.monotonic()
        while not self._stop_event.is_set():
            time.sleep(0.1)
            now = time.monotonic()
            dt = min(0.25, max(0.01, now - last))
            last = now
            with self._lock:
                rooms = list(self.waiting_rooms.values()) + list(self.battle_rooms.values())
            for room in rooms:
                if not room.ended:
                    try:
                        room.step(dt, now)
                    except Exception:
                        logging.exception("Battle room step error room=%d", room.room_id)
