# 덱의 작은 그림 — 캐시에 있는 표면(KRSM)을 numpy 로 그려 배경이 비치는 PNG 로 낸다(세션 목록 · 세션 머리)
"""3D 뷰어와 같은 표면 · 같은 파트 색을 쓴다. 그림은 표면 캐시 항목 옆(`<열쇠>/thumb-<판>.png`)에 두어 덱이 바뀌면 열쇠가 바뀌고, 캐시를 비울 때
함께 지워진다. 작은 삼각형은 화면 칸보다 촘촘하게 점을 찍고, 큰 삼각형은 덮는 칸을 줄마다 편다. 어느 쪽이든 깊이로 덮어 쓴다(가까운 것이 남는다)."""
from __future__ import annotations

import os
import struct
import zlib
from pathlib import Path

VERSION = 2                    # 그리는 법을 고치면 올린다 — 캐시의 그림 이름과 브라우저가 견주는 표(ETag)에 든다
WIDTH, HEIGHT = 480, 320       # 화면에는 절반 크기로 보인다
OVER = 2                       # 가장자리를 부드럽게 하려고 이 배로 그려 줄인다
MARGIN = 0.05
BIG = 32                       # 나누는 칸이 이보다 많은 삼각형은 점을 찍지 않고 칸을 편다 — 점은 폭의 제곱으로 늘어 요소가 하나뿐인 판 예순 장에 CPU 27 초가 들었다
CHUNK = 2_000_000              # 한 번에 찍는 점


def path_for(mesh_bin: Path) -> Path:
    return mesh_bin.with_name(f"thumb-{VERSION}.png")


def _png(rgba) -> bytes:
    h, w = rgba.shape[:2]
    raw = b"".join(b"\0" + rgba[y].tobytes() for y in range(h))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def _colors(pids):
    """콘솔 3D 뷰어의 파트 색 — hsl(pid × 137.508 mod 360, 55 %, 55 %)."""
    import numpy as np
    h = (np.asarray(pids, dtype=float) * 137.508) % 360 / 30
    a = 0.55 * 0.45
    k = (np.array([0.0, 8.0, 4.0])[None, :] + h[:, None]) % 12
    return 0.55 - a * np.clip(np.minimum(k - 3, 9 - k), -1, 1)


def _cells(t, w: int, h: int):
    """삼각형 하나(꼭짓점 셋의 x · y · 깊이)가 덮는 칸과 그 깊이 — 긴 쪽을 따라 한 줄씩, 칸의 가운데가 든 구간을 편다. 얇아서 가운데를 지나지 않는 줄은 그 자리의 칸 하나."""
    import numpy as np
    flat = np.ptp(t[:, 0]) >= np.ptp(t[:, 1])
    along, across = (t[:, 0], t[:, 1]) if flat else (t[:, 1], t[:, 0])
    line = np.arange(max(0, int(along.min())), min(w if flat else h, int(along.max()) + 1))
    at = np.clip(line + 0.5, along.min(), along.max())
    lo, hi = np.full(len(line), np.inf), np.full(len(line), -np.inf)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        if along[i] != along[j]:
            f = (at - along[i]) / (along[j] - along[i])
            y, on = across[i] + f * (across[j] - across[i]), (f >= 0) & (f <= 1)
            lo[on], hi[on] = np.minimum(lo[on], y[on]), np.maximum(hi[on], y[on])
    first, last = np.ceil(lo - 0.5).astype(int), np.floor(hi - 0.5).astype(int)
    thin = last < first
    first[thin] = last[thin] = np.floor((lo[thin] + hi[thin]) / 2)
    first, last = np.maximum(first, 0), np.minimum(last, (h if flat else w) - 1)
    n = np.maximum(last - first + 1, 0)
    row = np.repeat(np.arange(len(line)), n)
    cross = first[row] + np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    x, y = (line[row], cross) if flat else (cross, line[row])
    (ax, ay, az), (bx, by, bz) = t[1] - t[0], t[2] - t[0]
    det = ax * by - ay * bx
    if abs(det) < 1e-9:                                                   # 옆에서 본 면 — 가까운 쪽
        return y * w + x, np.full(len(x), t[:, 2].min())
    z = t[0, 2] + ((az * by - bz * ay) * (x + 0.5 - t[0, 0]) + (bz * ax - az * bx) * (y + 0.5 - t[0, 1])) / det
    return y * w + x, np.clip(z, t[:, 2].min(), t[:, 2].max())


def render(mesh_bin: Path, summary: dict) -> bytes:
    """표면 파일 하나를 그린다 — 납작한 모델은 넓은 면이 위로 오게 눕힌다."""
    import numpy as np
    data = mesh_bin.read_bytes()
    if data[:4] != b"KRSM":
        raise ValueError("표면 파일이 아닙니다")
    _, nv, nt, _ = struct.unpack_from("<IIII", data, 4)
    pos = np.frombuffer(data, "<f4", nv * 3, 20).reshape(-1, 3).astype(np.float64)
    tri = np.frombuffer(data, "<u4", nt * 3, 20 + nv * 16).reshape(-1, 3)
    if not nt:
        raise ValueError("그릴 면이 없습니다")
    owner = np.zeros(nt, dtype=np.int64)
    parts = summary.get("parts") or []
    for i, p in enumerate(parts):
        owner[int(p["first_triangle"]):int(p["first_triangle"]) + int(p["triangle_count"])] = i
    colors = _colors([int(p["pid"]) for p in parts] or [1])

    size = np.ptp(pos, axis=0)
    up = 2 if size[2] <= 1.05 * size.min() or size.min() > 0.35 * size.max() else int(np.argmin(size))
    side = [k for k in range(3) if k != up]
    long, short = sorted(side, key=lambda k: -size[k])
    frame = np.zeros((3, 3))                       # 긴 변이 가로, 위 축이 화면의 위
    frame[0, long], frame[1, short], frame[2, up] = 1, 1, 1
    if np.linalg.det(frame) < 0:
        frame[1] *= -1
    yaw, pitch = np.radians(-32), np.radians(34)
    right = np.array([np.cos(yaw), np.sin(yaw), 0.0])
    away = np.array([-np.sin(yaw) * np.cos(pitch), np.cos(yaw) * np.cos(pitch), -np.sin(pitch)])
    view = np.stack([right, np.cross(right, away), away]) @ frame
    p = (pos - pos.mean(axis=0)) @ view.T
    w, h = WIDTH * OVER, HEIGHT * OVER
    lo, hi = p[:, :2].min(axis=0), p[:, :2].max(axis=0)
    span = np.maximum(hi - lo, 1e-12)
    scale = min(w * (1 - 2 * MARGIN) / span[0], h * (1 - 2 * MARGIN) / span[1])
    xy = (p[:, :2] - (lo + hi) / 2) * scale * [1, -1] + [w / 2, h / 2]
    q = np.column_stack([xy, p[:, 2]])

    a, b, c = (q[tri[:, k]] for k in range(3))
    normal = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
    normal *= np.where(normal[:, 2:3] > 0, -1, 1)                  # 보는 쪽으로
    light = np.array([-0.35, 0.75, -0.56])
    shade = 0.58 + 0.5 * np.clip(normal @ (light / np.linalg.norm(light)), 0, 1)

    reach = np.max(np.stack([np.abs(b - a), np.abs(c - a), np.abs(c - b)])[:, :, :2], axis=(0, 2))
    split = 1 << np.ceil(np.log2(np.ceil(reach * 1.5) + 1)).astype(int)   # 같은 수끼리 묶어 한 번에 찍는다
    depth = np.full(w * h, np.inf)
    front = np.full(w * h, -1, dtype=np.int64)
    for t in np.nonzero(split > BIG)[0]:
        cell, z = _cells(q[tri[t]], w, h)
        win = z < depth[cell]
        depth[cell[win]], front[cell[win]] = z[win], t
    for n in np.unique(split[split <= BIG]):
        ids = np.nonzero(split == n)[0]
        i, j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        keep = i + j < n
        u, v = ((i[keep] + 1 / 3) / n), ((j[keep] + 1 / 3) / n)
        for at in range(0, len(ids), max(1, CHUNK // len(u))):
            t = ids[at:at + max(1, CHUNK // len(u))]
            pts = a[t, None] + (b[t] - a[t])[:, None] * u[None, :, None] + (c[t] - a[t])[:, None] * v[None, :, None]
            x, y, z = pts[..., 0].astype(int).ravel(), pts[..., 1].astype(int).ravel(), pts[..., 2].ravel()
            ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
            cell, z, who = (y * w + x)[ok], z[ok], np.repeat(t, len(u))[ok]
            order = np.argsort(-z, kind="stable")                         # 먼 것부터 — 같은 칸이면 뒤에 적은 가까운 것이 남는다
            cell, z, who = cell[order], z[order], who[order]
            near, face = np.full(w * h, np.inf), np.full(w * h, -1, dtype=np.int64)
            near[cell], face[cell] = z, who
            win = near < depth
            depth[win], front[win] = near[win], face[win]

    hit = front >= 0
    rgb = np.zeros((w * h, 3))
    rgb[hit] = np.clip(colors[owner[front[hit]]] * shade[front[hit], None], 0, 1)
    grid = np.where(hit, owner[np.maximum(front, 0)], -1).reshape(h, w)
    edge = np.zeros((h, w), dtype=bool)                                   # 파트가 바뀌는 자리와 겉선
    edge[:, 1:] |= grid[:, 1:] != grid[:, :-1]
    edge[1:] |= grid[1:] != grid[:-1]
    rgb = rgb.reshape(h, w, 3)
    rgb[edge & (grid >= 0)] *= 0.62
    alpha = hit.reshape(h, w).astype(float)
    pool = lambda m: m.reshape(HEIGHT, OVER, WIDTH, OVER, -1).mean(axis=(1, 3))
    cover = pool(alpha[..., None])
    color = pool(rgb * alpha[..., None]) / np.maximum(cover, 1e-9)
    return _png((np.concatenate([color, cover], axis=2) * 255 + 0.5).astype(np.uint8))


def ensure(mesh_bin: Path, summary: dict) -> Path:
    """그림이 없으면 그려 표면 옆에 둔다(다 쓴 파일만 보이게 이름을 바꿔 놓는다)."""
    out = path_for(mesh_bin)
    if not out.exists():
        tmp = out.with_name(f"{out.name}.{os.getpid()}.{os.urandom(4).hex()}")
        tmp.write_bytes(render(mesh_bin, summary))
        os.replace(tmp, out)
    return out
