from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math

from lobby import tables

INVISIBLE, IDLE, WANDER, WALK, RUN, PARACHUTE, DESTROY, CUTE = range(8)
FOLLOW_GAP = 1.6
RUN_GAP = 4.0
LOST_GAP = 30.0
TRAIL_STEP = 0.6
WALK_SPEED, RUN_SPEED = 2.6, 8.5
SYNC_INTERVAL_S = 0.1


def anim_seconds(data_id: int, action: int, level: int) -> float:
    unlocked = [
        float(row["Time"]) for row in tables.rows("Pet_Unlock")
        if row["PetID"] == data_id and row["Type"] == action and row["PetLevel"] <= level
    ]
    return unlocked[0] if unlocked else 0.0


@dataclass
class Companion:
    pet_id: int
    data_id: int
    owner_id: int
    name: str
    level: int
    pos: list[float]
    forward: tuple[float, float] = (0.0, 1.0)
    action: int = INVISIBLE
    anim_until: float = 0.0
    trail: deque = field(default_factory=lambda: deque(maxlen=64))

    def perform(self, action: int, now: float) -> bool:
        seconds = anim_seconds(self.data_id, action, self.level)
        if not seconds or self.action in (INVISIBLE, PARACHUTE):
            return False
        self.action, self.anim_until = action, now + seconds
        return True

    def hide(self, owner_pos: list[float], action: int) -> None:
        self.pos, self.action, self.anim_until = list(owner_pos), action, 0.0
        self.trail.clear()

    def follow(self, owner_pos: list[float], now: float, dt: float) -> None:
        last = self.trail[-1] if self.trail else self.pos
        if math.dist(last, owner_pos) >= TRAIL_STEP:
            self.trail.append(tuple(owner_pos))
        gap = math.dist(self.pos, owner_pos)
        if gap > LOST_GAP:
            self.pos = list(owner_pos)
            self.trail.clear()
        if gap <= FOLLOW_GAP or gap > LOST_GAP or not self.trail:
            if now >= self.anim_until:
                self.action = IDLE
            return
        running = gap > RUN_GAP
        self.action, self.anim_until = RUN if running else WALK, 0.0
        self._advance((RUN_SPEED + gap if running else WALK_SPEED) * dt)

    def _advance(self, budget: float) -> None:
        while budget > 0.0 and self.trail:
            target = self.trail[0]
            step = math.dist(self.pos, target)
            if step <= budget:
                self.trail.popleft()
            share = min(1.0, budget / step) if step else 1.0
            dx, dz = target[0] - self.pos[0], target[2] - self.pos[2]
            flat = math.hypot(dx, dz)
            if flat > 0.01:
                self.forward = (dx / flat, dz / flat)
            self.pos = [a + (b - a) * share for a, b in zip(self.pos, target)]
            budget -= step
