from __future__ import annotations

import logging
import random
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from . import tables
from .codec import decode, encode
from .modes import team_size

PROTOCOL = 14

CMD_LIST = 1
CMD_CREATE = 2
CMD_JOIN = 3
CMD_SPECTATE = 4
CMD_JOIN_NTF = 5
CMD_LEAVE = 6
CMD_LEAVE_NTF = 7
CMD_DISMISS_NTF = 8
CMD_KICK = 9
CMD_KICK_NTF = 10
CMD_START = 11
CMD_INFO = 12
CMD_CHANGE = 13
CMD_CHANGE_NTF = 14
CMD_DROP_MATCH = 15
CMD_MATCH_READY_NTF = 16
CMD_STATE_NTF = 17
CMD_CHECK_IN_GAME = 18
CMD_CLEAR_IN_GAME = 19
CMD_SWITCH_SEAT = 20
CMD_SWITCH_SEAT_NTF = 21
CMD_INVITE = 22
CMD_INVITE_NTF = 23
CMD_SET_READY = 24
CMD_SET_READY_NTF = 25

ERR_NO_ROOM = 1
ERR_MEMBERS_FULL = 2
ERR_SPECTATORS_FULL = 3
ERR_ALREADY_IN_ROOM = 4
ERR_NOT_IN_ROOM = 5
ERR_ROOM_IN_GAME = 6
ERR_WRONG_CODE = 10
ERR_CANNOT_KICK = 11
ERR_NOT_OWNER = 12
ERR_CREATE_FAILED = 15
ERR_SEAT_TAKEN = 18
ERR_CANNOT_SWITCH = 19
ERR_MEMBER_COUNT = 20
ERR_BAD_OPTIONS = 22
ERR_INVITE_SELF = 23
ERR_INVITEE_IN_ROOM = 26
ERR_INVITEE_OFFLINE = 28

TYPE_CASUAL = 1
ROLE_SPECTATOR = 2
STATE_IDLE = 0
STATE_IN_GAME = 1
DISMISS_NORMAL = 1
DISMISS_OFFLINE = 2
OFFLINE_GRACE_S = 45.0
MIN_GROUPS_TO_START = 2
BOT_SEAT_IDS = range(2_000_001, 2_000_100)


class RoomError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"room error {code}")
        self.code = code


@dataclass
class RoomPlayer:
    account_id: int
    nickname: str = ""
    head_pic: int = 0
    group_id: int = 0
    group_name: str = ""
    ready: bool = True

    @property
    def is_bot(self) -> bool:
        return self.account_id in BOT_SEAT_IDS

    def info(self) -> dict[str, object]:
        return {
            "group_id": self.group_id,
            "account_id": self.account_id,
            "nickname": self.nickname,
            "head_pic": self.head_pic,
            "ready": self.ready,
        }


EMPTY_SEAT = RoomPlayer(0, ready=False)


@dataclass
class Room:
    room_id: int
    owner: int
    name: str
    code: str
    map_id: int
    game_mode: int
    group_mode: int
    room_type: int
    max_members: int
    max_spectators: int
    death_spectate: bool
    group_icon: bool
    state: int = STATE_IDLE
    match_times: int = 0
    seats: list[RoomPlayer | None] = field(default_factory=list)
    spectators: list[RoomPlayer] = field(default_factory=list)
    invited: set[int] = field(default_factory=set)

    @property
    def team_size(self) -> int:
        return team_size(self.group_mode)

    def humans(self) -> list[RoomPlayer]:
        return [p for p in self.seats if p is not None and not p.is_bot]

    def everyone(self) -> list[RoomPlayer]:
        return self.humans() + self.spectators

    def find(self, account_id: int) -> RoomPlayer | None:
        return next((p for p in self.everyone() if p.account_id == account_id), None)

    def teams(self) -> list[list[RoomPlayer | None]]:
        return [self.seats[i:i + self.team_size] for i in range(0, len(self.seats), self.team_size)]

    def remove(self, player: RoomPlayer) -> None:
        self.seats = [None if p is player else p for p in self.seats]
        self.spectators = [p for p in self.spectators if p is not player]

    def seat_group(self, players: list[RoomPlayer]) -> None:
        free = [i for i, p in enumerate(self.seats) if p is None or p.is_bot]
        if len(free) < len(players):
            raise RoomError(ERR_MEMBERS_FULL)
        if len(players) > 1:
            size = self.team_size
            whole = next((i for i in range(0, len(self.seats), size) if set(range(i, i + len(players))) <= set(free)), None)
            free = free if whole is None else list(range(whole, whole + len(players)))
        for index, player in zip(free, players):
            self.seats[index] = player

    def balance_bots(self) -> None:
        self.seats = [None if p is not None and p.is_bot else p for p in self.seats]
        teams = self.teams()
        missing = MIN_GROUPS_TO_START - sum(any(team) for team in teams)
        ids = iter(BOT_SEAT_IDS)
        for number in range(len(teams) - 1, -1, -1):
            if missing <= 0:
                return
            if any(teams[number]):
                continue
            missing -= 1
            leader = 0
            for index in range(number * self.team_size, (number + 1) * self.team_size):
                bot_id = next(ids)
                leader = leader or bot_id
                self.seats[index] = RoomPlayer(bot_id, f"Bot {bot_id - BOT_SEAT_IDS[0] + 1}", 902000001, leader)

    def info(self) -> dict[str, object]:
        groups = []
        for team in self.teams():
            lead = next((p for p in team if p is not None), None)
            groups.append(
                {
                    "id": lead.group_id if lead else 0,
                    "name": lead.group_name if lead else "",
                    "members": [(p or EMPTY_SEAT).info() for p in team],
                }
            )
        return {
            "id": self.room_id,
            "name": self.name,
            "owner": self.owner,
            "map_id": self.map_id,
            "game_mode": self.game_mode,
            "group_mode": self.group_mode,
            "max_member_num": self.max_members,
            "max_spectator_num": self.max_spectators,
            "state": self.state,
            "code": self.code,
            "groups": groups,
            "spectators": [p.info() for p in self.spectators],
            "enable_death_spectate": self.death_spectate,
            "room_type": self.room_type,
            "enable_group_icon": self.group_icon,
            "match_times": self.match_times,
        }

    def summary(self) -> dict[str, object]:
        return {
            "id": self.room_id,
            "name": self.name,
            "map_id": self.map_id,
            "game_mode": self.game_mode,
            "group_mode": self.group_mode,
            "cur_member_num": len(self.humans()),
            "max_member_num": self.max_members,
            "cur_spectator_num": len(self.spectators),
            "max_spectator_num": self.max_spectators,
            "state": self.state,
            "need_code": bool(self.code),
            "room_type": self.room_type,
        }


def _check_options(room_type: int, map_id: int, game_mode: int, group_mode: int, members: int, spectators: int) -> None:
    wanted = (room_type, map_id, game_mode, group_mode)
    rule = next(
        (r for r in tables.rows("RoomCreateRule") if (r["RoomType"], r["MapID"], r["GameMode"], r["GroupMode"]) == wanted),
        None,
    )
    if rule is None:
        raise RoomError(ERR_BAD_OPTIONS)
    if members not in tables.split_numbers(rule["Members"]) or spectators not in (0, *tables.split_numbers(rule["Spectators"])):
        raise RoomError(ERR_MEMBER_COUNT)


class RoomService:
    def __init__(
        self,
        *,
        push: Callable[[int, int, int, bytes], bool],
        is_online: Callable[[int], bool],
        identity: Callable[[int], tuple[str, int]],
        party: Callable[[int, int], tuple[list[int], str]],
        launch: Callable[[Room], None],
    ) -> None:
        self._push = push
        self._is_online = is_online
        self._identity = identity
        self._party = party
        self._launch = launch
        self._lock = threading.RLock()
        self._rooms: dict[int, Room] = {}
        self._handlers: dict[int, Callable[[int, bytes], bytes]] = {
            CMD_LIST: self._list,
            CMD_CREATE: self._create,
            CMD_JOIN: self._join,
            CMD_SPECTATE: self._spectate,
            CMD_LEAVE: self._leave,
            CMD_KICK: self._kick,
            CMD_START: self._start,
            CMD_INFO: self._info,
            CMD_CHANGE: self._change,
            CMD_DROP_MATCH: self._acknowledge,
            CMD_CHECK_IN_GAME: self._check_in_game,
            CMD_CLEAR_IN_GAME: self._acknowledge,
            CMD_SWITCH_SEAT: self._switch_seat,
            CMD_INVITE: self._invite,
            CMD_SET_READY: self._set_ready,
        }

    def handle(self, account_id: int, command: int, content: bytes) -> tuple[int, bytes] | None:
        handler = self._handlers.get(command)
        if handler is None:
            return None
        with self._lock:
            try:
                return 0, handler(account_id, content)
            except RoomError as exc:
                return exc.code, b""

    def player_offline(self, account_id: int) -> None:
        with self._lock:
            if self._room_of(account_id) is None:
                return
        timer = threading.Timer(OFFLINE_GRACE_S, self._drop_offline, (account_id,))
        timer.daemon = True
        timer.start()

    def match_closed(self, room_id: int) -> None:
        with self._lock:
            room = self._rooms.get(room_id)
            if room is None:
                return
            self._set_state(room, STATE_IDLE)
            for player in room.everyone():
                if not self._is_online(player.account_id):
                    self.player_offline(player.account_id)

    def _drop_offline(self, account_id: int) -> None:
        with self._lock:
            room = self._room_of(account_id)
            if room is not None and room.state == STATE_IDLE and not self._is_online(account_id):
                self._remove(room, account_id, DISMISS_OFFLINE)

    def _room_of(self, account_id: int) -> Room | None:
        return next((r for r in self._rooms.values() if r.find(account_id)), None)

    def _own_room(self, account_id: int, *, idle: bool = True) -> Room:
        room = self._room_of(account_id)
        if room is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        if room.owner != account_id:
            raise RoomError(ERR_NOT_OWNER)
        if idle and room.state != STATE_IDLE:
            raise RoomError(ERR_ROOM_IN_GAME)
        return room

    def _player(self, account_id: int, group_id: int = 0, group_name: str = "") -> RoomPlayer:
        nickname, head_pic = self._identity(account_id)
        return RoomPlayer(account_id, nickname, head_pic, group_id or account_id, group_name)

    def _send(self, room: Room, command: int, name: str, values: dict[str, object], extra: tuple[int, ...] = ()) -> None:
        payload = encode(name, values)
        for account_id in dict.fromkeys([*(p.account_id for p in room.everyone()), *extra]):
            self._push(account_id, PROTOCOL, command, payload)

    def _set_state(self, room: Room, state: int) -> None:
        room.state = state
        self._send(room, CMD_STATE_NTF, "RoomStateNtf", {"room_id": room.room_id, "state": state})

    def _new_id(self) -> int:
        while True:
            room_id = random.randint(100_000, 9_999_999)
            if room_id not in self._rooms:
                return room_id

    def _acknowledge(self, account_id: int, content: bytes) -> bytes:
        return b""

    def _list(self, account_id: int, content: bytes) -> bytes:
        wanted = decode("RoomListReq", content)
        rooms = [
            r.summary()
            for r in self._rooms.values()
            if (not wanted["room_id"] or r.room_id == wanted["room_id"])
            and (wanted["room_id"] or not wanted["room_type"] or r.room_type == wanted["room_type"])
        ]
        return encode("RoomListRes", {"room_list": rooms})

    def _create(self, account_id: int, content: bytes) -> bytes:
        req = decode("RoomCreateReq", content)
        room_type = req["room_type"] or TYPE_CASUAL
        _check_options(
            room_type, req["map_id"], req["game_mode"], req["group_mode"], req["max_member_num"], req["max_spectator_num"]
        )
        previous = self._room_of(account_id)
        if previous is not None:
            if previous.state == STATE_IN_GAME:
                raise RoomError(ERR_ALREADY_IN_ROOM)
            self._remove(previous, account_id, DISMISS_NORMAL)
        host = self._player(account_id)
        room = Room(
            room_id=self._new_id(),
            owner=account_id,
            name=req["room_name"] or host.nickname,
            code=req["code"],
            map_id=req["map_id"],
            game_mode=req["game_mode"],
            group_mode=req["group_mode"],
            room_type=room_type,
            max_members=req["max_member_num"],
            max_spectators=req["max_spectator_num"],
            death_spectate=req["enable_death_spectate"],
            group_icon=req["enable_group_icon"],
        )
        room.seats = [None] * room.max_members
        room.seat_group([host])
        room.balance_bots()
        self._rooms[room.room_id] = room
        logging.info("ROOM CREATE id=%d owner=%d %s", room.room_id, account_id, req)
        return encode("RoomInfo", room.info())

    def _entry(self, account_id: int, name: str, content: bytes) -> tuple[Room, list[RoomPlayer]]:
        req = decode(name, content)
        room = self._rooms.get(req["room_id"])
        if room is None:
            raise RoomError(ERR_NO_ROOM)
        if room.state != STATE_IDLE:
            raise RoomError(ERR_ROOM_IN_GAME)
        if room.code and req["code"] != room.code and account_id not in room.invited:
            raise RoomError(ERR_WRONG_CODE)
        members, group_name = ([account_id], "") if req["is_solo"] else self._party(account_id, req["group_id"])
        players = [self._player(member, account_id, req.get("group_name") or group_name) for member in members]
        if room.room_type == TYPE_CASUAL:
            for player in players:
                player.group_id = player.account_id
        for player in players:
            previous = self._room_of(player.account_id)
            if previous is room or (previous is not None and previous.state == STATE_IN_GAME):
                raise RoomError(ERR_ALREADY_IN_ROOM)
        return room, players

    def _admit(self, room: Room, players: list[RoomPlayer]) -> None:
        for player in players:
            previous = self._room_of(player.account_id)
            if previous is not None and previous is not room:
                self._remove(previous, player.account_id, DISMISS_NORMAL)
        room.balance_bots()
        values = {"join_player_list": [p.info() for p in players], "room_info": room.info()}
        self._send(room, CMD_JOIN_NTF, "RoomJoinNtf", values)

    def _join(self, account_id: int, content: bytes) -> bytes:
        room, players = self._entry(account_id, "RoomJoinReq", content)
        room.seat_group(players)
        self._admit(room, players)
        return encode("RoomInfo", room.info())

    def _spectate(self, account_id: int, content: bytes) -> bytes:
        room, players = self._entry(account_id, "RoomSpectateReq", content)
        if len(room.spectators) + len(players) > room.max_spectators:
            raise RoomError(ERR_SPECTATORS_FULL)
        room.spectators.extend(players)
        self._admit(room, players)
        return encode("RoomInfo", room.info())

    def _leave(self, account_id: int, content: bytes) -> bytes:
        room = self._room_of(account_id)
        if room is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        self._remove(room, account_id, DISMISS_NORMAL)
        return b""

    def _remove(self, room: Room, account_id: int, reason: int) -> None:
        if account_id == room.owner:
            values = {"leaver_id": account_id, "room_id": room.room_id, "reason": reason}
            self._send(room, CMD_DISMISS_NTF, "RoomDismissNtf", values)
            del self._rooms[room.room_id]
            return
        self._expel(room, account_id, CMD_LEAVE_NTF, "RoomLeaveNtf", "leaver_info")

    def _expel(self, room: Room, account_id: int, command: int, name: str, label: str) -> None:
        player = room.find(account_id)
        if player is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        room.remove(player)
        room.balance_bots()
        self._send(room, command, name, {label: player.info(), "room_info": room.info()}, extra=(account_id,))

    def _kick(self, account_id: int, content: bytes) -> bytes:
        room = self._own_room(account_id)
        target = decode("RoomKickReq", content)["kick_account_id"]
        if target == account_id or target in BOT_SEAT_IDS:
            raise RoomError(ERR_CANNOT_KICK)
        victim = room.find(target)
        if victim is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        victims = [victim]
        if room.room_type != TYPE_CASUAL:
            victims += [p for p in room.everyone() if p.group_id == victim.group_id and p is not victim]
        for player in victims:
            room.invited.discard(player.account_id)
            self._expel(room, player.account_id, CMD_KICK_NTF, "RoomKickNtf", "kick_player_info")
        return b""

    def _start(self, account_id: int, content: bytes) -> bytes:
        room = self._own_room(account_id)
        room.match_times += 1
        self._set_state(room, STATE_IN_GAME)
        self._launch(room)
        return b""

    def _info(self, account_id: int, content: bytes) -> bytes:
        room = self._rooms.get(decode("RoomInfoReq", content)["room_id"]) or self._room_of(account_id)
        if room is None:
            raise RoomError(ERR_NO_ROOM)
        return encode("RoomInfo", room.info())

    def _change(self, account_id: int, content: bytes) -> bytes:
        room = self._own_room(account_id)
        req = decode("RoomChangeReq", content)
        members, spectators = req["max_member_num"], req["max_spectator_num"]
        _check_options(room.room_type, req["map_id"], req["game_mode"], room.group_mode, members, spectators)
        humans = room.humans()
        if len(humans) > members or len(room.spectators) > spectators:
            raise RoomError(ERR_MEMBER_COUNT)
        room.name = req["room_name"] or room.name
        room.code = req["code"]
        room.map_id = req["map_id"]
        room.game_mode = req["game_mode"]
        room.death_spectate = req["enable_death_spectate"]
        room.group_icon = req["enable_group_icon"]
        room.max_members = members
        room.max_spectators = spectators
        kept = room.seats[:members]
        moved = [p for p in room.seats[members:] if p is not None and not p.is_bot]
        room.seats = kept + [None] * (members - len(kept))
        for player in moved:
            room.seat_group([player])
        room.balance_bots()
        self._send(room, CMD_CHANGE_NTF, "RoomInfo", room.info())
        return b""

    def _check_in_game(self, account_id: int, content: bytes) -> bytes:
        room = self._room_of(account_id)
        if room is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        return encode("RoomInfo", room.info())

    def _switch_seat(self, account_id: int, content: bytes) -> bytes:
        req = decode("RoomSwitchSeatReq", content)
        room = self._room_of(account_id)
        player = room.find(req["account_id"] or account_id) if room else None
        if room is None or player is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        if room.state != STATE_IDLE:
            raise RoomError(ERR_ROOM_IN_GAME)
        if player.account_id != account_id and room.owner != account_id:
            raise RoomError(ERR_NOT_OWNER)
        if req["to_role"] == ROLE_SPECTATOR:
            if player not in room.spectators:
                if len(room.spectators) >= room.max_spectators:
                    raise RoomError(ERR_SPECTATORS_FULL)
                room.remove(player)
                room.spectators.append(player)
        else:
            index = req["to_room_pos"] * room.team_size + req["to_group_pos"]
            if index >= len(room.seats) or req["to_group_pos"] >= room.team_size:
                raise RoomError(ERR_CANNOT_SWITCH)
            holder = room.seats[index]
            if holder is not None and not holder.is_bot:
                raise RoomError(ERR_SEAT_TAKEN)
            room.remove(player)
            room.seats[index] = player
        room.balance_bots()
        self._send(room, CMD_SWITCH_SEAT_NTF, "RoomInfo", room.info())
        return b""

    def _invite(self, account_id: int, content: bytes) -> bytes:
        room = self._room_of(account_id)
        invitee = decode("RoomInviteReq", content)["invitee_id"]
        if room is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        if invitee == account_id:
            raise RoomError(ERR_INVITE_SELF)
        if room.find(invitee):
            raise RoomError(ERR_INVITEE_IN_ROOM)
        values = {
            "room_id": room.room_id,
            "inviter_info": room.find(account_id).info(),
            "map_id": room.map_id,
            "game_mode": room.game_mode,
            "group_mode": room.group_mode,
        }
        if not self._push(invitee, PROTOCOL, CMD_INVITE_NTF, encode("RoomInviteNtf", values)):
            raise RoomError(ERR_INVITEE_OFFLINE)
        room.invited.add(invitee)
        return b""

    def _set_ready(self, account_id: int, content: bytes) -> bytes:
        req = decode("RoomSetReadyReq", content)
        room = self._room_of(account_id)
        player = room.find(account_id) if room else None
        if room is None or player is None:
            raise RoomError(ERR_NOT_IN_ROOM)
        for member in room.everyone() if req["set_group"] else [player]:
            if member is player or member.group_id == player.group_id:
                member.ready = req["ready"]
        values = {"room_id": room.room_id, "players": [p.info() for p in room.everyone()]}
        self._send(room, CMD_SET_READY_NTF, "RoomSetReadyNtf", values)
        return b""
