from __future__ import annotations

from array import array
import base64
from functools import lru_cache
import heapq
from itertools import accumulate
import json
import math
from pathlib import Path
import random
import zlib

MAP_FILES = {"Paradise": "map-paradise.json", "Azores": "map-azores.json"}
NEIGHBOURS = (
    (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
    (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142),
)


def _unpack(blob: str) -> bytes:
    return zlib.decompress(base64.b64decode(blob))


class MapData:

    def __init__(self, path: Path) -> None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.x_min = float(raw["x"])
        self.z_min = float(raw["z"])
        self.cols = int(raw["cols"])
        self.rows = int(raw["rows"])
        self.inv = 1.0 / float(raw["cell"])
        self.cell = float(raw["cell"])
        self.water = float(raw["water"])
        self.half_cols = self.cols // 2
        self.half_rows = self.rows // 2
        self.quarter_cols = self.cols // 4
        self.height_scale = float(raw["height_scale"])
        self.height_base = float(raw["height_base"])
        self.top_scale = float(raw["top_scale"])
        self._heights = self._decode_heights(raw["height"])
        self._walk = _unpack(raw["walk"])
        self._sight = _unpack(raw["sight"])
        self._top = _unpack(raw["top"])
        self.loot_points: list[tuple[int, int, float, float, float]] = [
            (int(k), int(h), float(x), float(y), float(z)) for k, h, x, y, z in raw["loot"]["points"]
        ]
        self.vehicle_points: list[tuple[float, float, float]] = [
            (float(x), float(y), float(z)) for x, y, z in raw["vehicles"]
        ]
        self.yard_points = [
            (x, y, z) for k, _h, x, y, z in self.loot_points if k == 3 and self.is_walkable(x, z) and abs(self.ground(x, z) - y) < 0.4
        ]

    def _decode_heights(self, blob: str) -> array:
        planes = _unpack(blob)
        n = len(planes) // 2
        mixed = bytearray(2 * n)
        mixed[0::2] = planes[:n]
        mixed[1::2] = planes[n:]
        deltas = array("H")
        deltas.frombytes(bytes(mixed))
        if array("H", [1]).tobytes() != b"\x01\x00":
            deltas.byteswap()
        return array("H", [v & 0xFFFF for v in accumulate(deltas)])

    def _cell(self, x: float, z: float) -> int:
        c = int((x - self.x_min) * self.inv)
        r = int((z - self.z_min) * self.inv)
        if c < 0 or r < 0 or c >= self.cols or r >= self.rows:
            return -1
        return r * self.cols + c

    def is_walkable(self, x: float, z: float) -> bool:
        i = self._cell(x, z)
        return i >= 0 and bool(self._walk[i >> 3] >> (i & 7) & 1)

    def _raw_height(self, c: int, r: int) -> float:
        c = min(max(c, 0), self.half_cols - 1)
        r = min(max(r, 0), self.half_rows - 1)
        return self._heights[r * self.half_cols + c] * self.height_scale + self.height_base

    def in_bounds(self, x: float, z: float) -> bool:
        return self._cell(x, z) >= 0

    def ground(self, x: float, z: float) -> float:
        if not self.in_bounds(x, z):
            return self.water
        gx = x - self.x_min - 0.5
        gz = z - self.z_min - 0.5
        c = math.floor(gx)
        r = math.floor(gz)
        h00 = self._raw_height(c, r)
        h10 = self._raw_height(c + 1, r)
        h01 = self._raw_height(c, r + 1)
        h11 = self._raw_height(c + 1, r + 1)
        if max(h00, h10, h01, h11) - min(h00, h10, h01, h11) > 0.9:
            return self._raw_height(int(x - self.x_min), int(z - self.z_min))
        fx = gx - c
        fz = gz - r
        return (h00 * (1.0 - fx) + h10 * fx) * (1.0 - fz) + (h01 * (1.0 - fx) + h11 * fx) * fz

    def nearest_walkable(self, x: float, z: float, max_dist: float = 16.0) -> tuple[float, float]:
        if self.is_walkable(x, z):
            return x, z
        c0 = int((x - self.x_min) * self.inv)
        r0 = int((z - self.z_min) * self.inv)
        for ring in range(1, int(max_dist * self.inv) + 1):
            best = None
            for d in range(-ring, ring + 1):
                for c, r in ((c0 + d, r0 - ring), (c0 + d, r0 + ring), (c0 - ring, r0 + d), (c0 + ring, r0 + d)):
                    if 0 <= c < self.cols and 0 <= r < self.rows:
                        i = r * self.cols + c
                        if self._walk[i >> 3] >> (i & 7) & 1 and (best is None or abs(d) < best[0]):
                            best = (abs(d), c, r)
            if best is not None:
                return self._centre(best[1], best[2])
        return x, z

    def _centre(self, c: int, r: int) -> tuple[float, float]:
        return self.x_min + (c + 0.5) * self.cell, self.z_min + (r + 0.5) * self.cell

    def line_walkable(self, x0: float, z0: float, x1: float, z1: float) -> bool:
        dist = math.hypot(x1 - x0, z1 - z0)
        steps = max(1, math.ceil(dist / 0.2))
        sx = (x1 - x0) / steps
        sz = (z1 - z0) / steps
        walk = self._walk
        for k in range(1, steps + 1):
            i = self._cell(x0 + sx * k, z0 + sz * k)
            if i < 0 or not walk[i >> 3] >> (i & 7) & 1:
                return False
        return True

    def has_room(self, x: float, z: float, radius: float) -> bool:
        return self.is_walkable(x, z) and all(
            self.is_walkable(x + math.cos(a) * radius, z + math.sin(a) * radius)
            for a in (k * math.tau / 8 for k in range(8))
        )

    def is_covered(self, x: float, z: float) -> bool:
        for ox, oz in ((0.0, 0.0), (1.2, 0.0), (-1.2, 0.0), (0.0, 1.2), (0.0, -1.2)):
            i = self._cell(x + ox, z + oz)
            if i < 0:
                return False
            top = self._top[(i // self.cols >> 2) * self.quarter_cols + (i % self.cols >> 2)] * self.top_scale
            if top < 2.2:
                return False
        return True

    def land_fraction(self, x: float, z: float, radius: float) -> float:
        hits = 0
        for ring, count in ((0.35, 6), (0.7, 10), (0.95, 12)):
            for k in range(count):
                a = k * math.tau / count + ring
                px = x + math.cos(a) * radius * ring
                pz = z + math.sin(a) * radius * ring
                hits += self.in_bounds(px, pz) and self.ground(px, pz) > self.water + 0.3
        return hits / 28.0

    def has_sight(
        self,
        x0: float, y0: float, z0: float,
        x1: float, y1: float, z1: float,
    ) -> bool:
        dist = math.hypot(x1 - x0, z1 - z0)
        if dist < 1.2:
            return abs(y1 - y0) < 2.4
        steps = math.ceil(dist / 0.7)
        margin = min(0.45, 0.8 / dist)
        for k in range(1, steps):
            t = k / steps
            if t < margin or t > 1.0 - margin:
                continue
            x = x0 + (x1 - x0) * t
            z = z0 + (z1 - z0) * t
            i = self._cell(x, z)
            if i < 0:
                continue
            solid = self._sight[i >> 3] >> (i & 7) & 1
            if not solid and k & 1:
                continue
            c = i % self.cols
            r = i // self.cols
            y = y0 + (y1 - y0) * t
            base = self._heights[(r >> 1) * self.half_cols + (c >> 1)] * self.height_scale + self.height_base
            if y < base - 0.35:
                return False
            if solid and y < base + self._top[(r >> 2) * self.quarter_cols + (c >> 2)] * self.top_scale:
                return False
        return True

    def find_path(
        self,
        x0: float, z0: float,
        x1: float, z1: float,
        max_nodes: int = 2200,
        reach: float = 45.0,
    ) -> list[tuple[float, float]]:
        x0, z0 = self.nearest_walkable(x0, z0, 4.0)
        dist = math.hypot(x1 - x0, z1 - z0)
        if dist > reach:
            x1 = x0 + (x1 - x0) * reach / dist
            z1 = z0 + (z1 - z0) * reach / dist
        x1, z1 = self.nearest_walkable(x1, z1, 10.0)
        if self.line_walkable(x0, z0, x1, z1):
            return [(x1, z1)]
        cols = self.cols
        walk = self._walk
        start = self._cell(x0, z0)
        goal = self._cell(x1, z1)
        if start < 0 or goal < 0:
            return []
        gc, gr = goal % cols, goal // cols
        cost = {start: 0.0}
        parent = {start: start}
        closed: set[int] = set()
        best = start
        best_h = math.hypot(gc - start % cols, gr - start // cols)
        heap = [(best_h, start)]
        while heap and len(closed) < max_nodes:
            _f, i = heapq.heappop(heap)
            if i in closed:
                continue
            closed.add(i)
            if i == goal:
                best = i
                break
            c, r = i % cols, i // cols
            h = math.hypot(gc - c, gr - r)
            if h < best_h:
                best, best_h = i, h
            base = cost[i]
            for dc, dr, w in NEIGHBOURS:
                nc, nr = c + dc, r + dr
                if not (0 <= nc < cols and 0 <= nr < self.rows):
                    continue
                n = nr * cols + nc
                if n in closed or not walk[n >> 3] >> (n & 7) & 1:
                    continue
                if dc and dr:
                    a = r * cols + nc
                    b = nr * cols + c
                    if not (walk[a >> 3] >> (a & 7) & 1 and walk[b >> 3] >> (b & 7) & 1):
                        continue
                g = base + w
                if g < cost.get(n, 1e18):
                    cost[n] = g
                    parent[n] = i
                    heapq.heappush(heap, (g + 1.25 * math.hypot(gc - nc, gr - nr), n))
        if best == start:
            return []
        cells = [best]
        while parent[cells[-1]] != cells[-1]:
            cells.append(parent[cells[-1]])
        points = [self._centre(i % cols, i // cols) for i in reversed(cells)]
        return self._straighten(points)

    def _straighten(self, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        out = []
        i = 0
        last = len(points) - 1
        while i < last:
            j = min(last, i + 24)
            while j > i + 1 and not self.line_walkable(*points[i], *points[j]):
                j -= max(1, (j - i) // 4)
            out.append(points[j])
            i = j
        return out

    def random_land(self, x: float, z: float, radius: float, tries: int = 40) -> tuple[float, float] | None:
        for _ in range(tries):
            a = random.uniform(0.0, math.tau)
            d = radius * math.sqrt(random.random())
            px = x + math.cos(a) * d
            pz = z + math.sin(a) * d
            if self.is_walkable(px, pz):
                return px, pz
        return None


@lru_cache(maxsize=None)
def load_map(assets_dir: Path, name: str) -> MapData:
    return MapData(assets_dir / MAP_FILES[name])
