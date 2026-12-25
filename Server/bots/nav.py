import heapq
import math
from typing import Callable


def line_clear(cfg, map_key: str, x0: float, z0: float, x1: float, z1: float, max_check: float = 18.0) -> bool:
    dx = x1 - x0
    dz = z1 - z0
    dist = math.hypot(dx, dz)
    if dist < 0.25:
        return not cfg.is_blocked(map_key, x1, z1)
    check_d = min(dist, max_check)
    steps = max(2, int(math.ceil(check_d / 1.1)))
    inv = check_d / dist
    for i in range(1, steps + 1):
        t = (i / steps) * inv
        if cfg.is_blocked(map_key, x0 + dx * t, z0 + dz * t):
            return False
    return True


def _segment_hits_icewall(x1: float, z1: float, x2: float, z2: float, icewalls: dict | None) -> bool:
    if not icewalls:
        return False
    dx = x2 - x1
    dz = z2 - z1
    len2 = dx * dx + dz * dz
    if len2 < 1e-4:
        return False
    for iw in icewalls.values():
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
                return True
    return False


def has_los(cfg, map_key: str, x1: float, z1: float, x2: float, z2: float, icewalls: dict | None = None) -> bool:
    dx = x2 - x1
    dz = z2 - z1
    dist = math.hypot(dx, dz)
    if dist <= 2.2:
        return not _segment_hits_icewall(x1, z1, x2, z2, icewalls)
    steps = min(80, max(4, int(math.ceil(dist))))
    for i in range(1, steps):
        t = i / steps
        if cfg.is_blocked(map_key, x1 + dx * t, z1 + dz * t):
            return False
    return not _segment_hits_icewall(x1, z1, x2, z2, icewalls)


def find_cover_pos(
    cfg,
    map_key: str,
    bx: float,
    bz: float,
    ex: float,
    ez: float,
    icewalls: dict | None = None,
    max_radius: float = 16.0,
) -> tuple[float, float] | None:
    best: tuple[float, float] | None = None
    best_score = 1e9
    for r in (3.0, 5.5, 8.5, 12.0, min(16.0, max_radius)):
        for deg in range(0, 360, 30):
            ang = math.radians(deg)
            cx = bx + math.cos(ang) * r
            cz = bz + math.sin(ang) * r
            if cfg.is_blocked(map_key, cx, cz):
                continue
            if not line_clear(cfg, map_key, bx, bz, cx, cz, r):
                continue
            if not has_los(cfg, map_key, cx, cz, ex, ez, icewalls):
                score = r + 0.15 * max(0.0, 12.0 - math.hypot(cx - ex, cz - ez))
                if score < best_score:
                    best_score = score
                    best = (cx, cz)
    return best


def find_local_path(
    cfg,
    map_key: str,
    sx: float,
    sz: float,
    tx: float,
    tz: float,
    max_expansions: int = 180,
) -> list[tuple[float, float]]:
    og = cfg.obstacle_grids.get(map_key)
    if og is None:
        return [(tx, tz)]
    x_min, z_min, step, cols, rows, buf = og
    sc = max(0, min(cols - 1, int(math.floor((sx - x_min) / step))))
    sr = max(0, min(rows - 1, int(math.floor((sz - z_min) / step))))
    gx = max(0, min(cols - 1, int(math.floor((tx - x_min) / step))))
    gz = max(0, min(rows - 1, int(math.floor((tz - z_min) / step))))
    if (sc, sr) == (gx, gz):
        return [(tx, tz)]

    dx = gx - sc
    dz = gz - sr
    d_cells = math.hypot(dx, dz)
    if d_cells > 20.0:
        scale = 20.0 / d_cells
        gx = max(0, min(cols - 1, int(round(sc + dx * scale))))
        gz = max(0, min(rows - 1, int(round(sr + dz * scale))))
        sub_x, sub_z = cfg.nearest_clear(map_key, x_min + (gx + 0.5) * step, z_min + (gz + 0.5) * step, 6)
        gx = max(0, min(cols - 1, int(math.floor((sub_x - x_min) / step))))
        gz = max(0, min(rows - 1, int(math.floor((sub_z - z_min) / step))))

    pq: list[tuple[float, float, int, int]] = [(abs(gx - sc) + abs(gz - sr), 0.0, sc, sr)]
    g_score: dict[tuple[int, int], float] = {(sc, sr): 0.0}
    came: dict[tuple[int, int], tuple[int, int]] = {}
    best_node = (sc, sr)
    best_h = math.hypot(gx - sc, gz - sr)
    expansions = 0

    nbrs = [
        (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414),
    ]
    while pq and expansions < max_expansions:
        _f, g, c, r = heapq.heappop(pq)
        if (c, r) == (gx, gz):
            best_node = (c, r)
            break
        expansions += 1
        cur_h = math.hypot(gx - c, gz - r)
        if cur_h < best_h and (c, r) != (sc, sr):
            best_h = cur_h
            best_node = (c, r)
        for dc, dr, cost in nbrs:
            nc = c + dc
            nr = r + dr
            if nc < 0 or nc >= cols or nr < 0 or nr >= rows:
                continue
            idx = nr * cols + nc
            if buf[idx >> 3] & (1 << (idx & 7)):
                continue
            if dc != 0 and dr != 0:
                i1 = r * cols + nc
                i2 = nr * cols + c
                if (buf[i1 >> 3] & (1 << (i1 & 7))) and (buf[i2 >> 3] & (1 << (i2 & 7))):
                    continue
            ng = g + cost
            key = (nc, nr)
            if ng < g_score.get(key, 1e18):
                g_score[key] = ng
                came[key] = (c, r)
                h = math.hypot(gx - nc, gz - nr)
                heapq.heappush(pq, (ng + h * 1.15, ng, nc, nr))

    if best_node == (sc, sr):
        return []
    path: list[tuple[float, float]] = []
    cur = best_node
    while cur != (sc, sr) and cur in came:
        wx = x_min + (cur[0] + 0.5) * step
        wz = z_min + (cur[1] + 0.5) * step
        path.append((wx, wz))
        cur = came[cur]
    path.reverse()
    return path


def advance_bot_walk(
    cfg,
    map_key: str,
    p,
    tx: float,
    tz: float,
    speed: float,
    dt: float,
    y_fn: Callable[[float, float], float],
) -> bool:
    while p.nav_path:
        nx, nz = p.nav_path[0]
        if math.hypot(nx - p.pos[0], nz - p.pos[2]) <= 0.9:
            p.nav_path.pop(0)
        else:
            break

    wx, wz = (p.nav_path[0][0], p.nav_path[0][1]) if p.nav_path else (tx, tz)
    if not p.nav_path and not line_clear(cfg, map_key, p.pos[0], p.pos[2], tx, tz, 14.0):
        p.nav_path = find_local_path(cfg, map_key, p.pos[0], p.pos[2], tx, tz)
        if p.nav_path:
            wx, wz = p.nav_path[0]

    dx = wx - p.pos[0]
    dz = wz - p.pos[2]
    dist = math.hypot(dx, dz)
    if dist < 1e-4:
        return False
    step_d = min(dist, speed * dt)
    nx = p.pos[0] + (dx / dist) * step_d
    nz = p.pos[2] + (dz / dist) * step_d

    if cfg.is_blocked(map_key, nx, nz):
        moved = False
        base_ang = math.atan2(dz, dx)
        for deg in (25, -25, 50, -50, 80, -80, 115, -115):
            ang = base_ang + math.radians(deg)
            cx = p.pos[0] + math.cos(ang) * step_d
            cz = p.pos[2] + math.sin(ang) * step_d
            if not cfg.is_blocked(map_key, cx, cz):
                nx, nz = cx, cz
                dx, dz = math.cos(ang), math.sin(ang)
                dist = 1.0
                moved = True
                break
        if not moved:
            p.nav_path.clear()
            p.vel = [0.0, 0.0, 0.0]
            return False

    p.pos[0] = nx
    p.pos[2] = nz
    p.pos[1] = y_fn(nx, nz)
    p.vel = [(dx / dist) * speed, 0.0, (dz / dist) * speed]
    yaw = math.degrees(math.atan2(dx, dz)) % 360.0
    p.rot = [0.0, yaw, 0.0]
    p.aim_xz = yaw
    return True
