from __future__ import annotations

from dataclasses import dataclass
import math

RADAR_RANGE = 120.0
ROUTE_RADIUS = 600.0
HEALTH = 300
ALTITUDE = 30.0
SPEED = 8.0
CLIMB_SPEED = 6.0
FIRST_FLIGHT_S = 180.0
FLIGHT_S = 90.0
PAUSE_S = 120.0
REVEAL_INTERVAL_S = 4.0
SYNC_INTERVAL_S = 0.2

LEFT, SHOT_DOWN = range(2)


@dataclass
class Drone:
    drone_id: int
    pos: list[float]
    goal: tuple[float, float]
    leaves_at: float
    next_reveal_t: float
    next_sync_t: float = 0.0
    hp: int = HEALTH

    def fly(self, ground: float, dt: float) -> bool:
        dx, dz = self.goal[0] - self.pos[0], self.goal[1] - self.pos[2]
        gap = math.hypot(dx, dz)
        step = min(gap, SPEED * dt)
        if gap > 0.0:
            self.pos[0] += dx / gap * step
            self.pos[2] += dz / gap * step
        rise = ground + ALTITUDE - self.pos[1]
        self.pos[1] += max(-CLIMB_SPEED * dt, min(CLIMB_SPEED * dt, rise))
        return gap <= step

    def sees(self, pos: list[float]) -> bool:
        return math.hypot(pos[0] - self.pos[0], pos[2] - self.pos[2]) <= RADAR_RANGE
