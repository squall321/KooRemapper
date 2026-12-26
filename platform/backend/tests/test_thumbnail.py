# 덱의 작은 그림 — 크고 단순한 판에도 빈 줄이 나지 않는지(numpy 가 있는 곳에서만 돈다 · 운영 이미지에는 들어 있다)
import struct
import zlib

import pytest

np = pytest.importorskip("numpy")

from app.runner import thumbnail  # noqa: E402


def krsm(pos, tri) -> bytes:
    pos, tri = np.asarray(pos, "<f4"), np.asarray(tri, "<u4")
    ids = lambda n: np.arange(1, n + 1, dtype="<u4").tobytes()
    return b"KRSM" + struct.pack("<IIII", 1, len(pos), len(tri), 0) + pos.tobytes() + ids(len(pos)) + tri.tobytes() + ids(len(tri))


def alpha(png: bytes):
    """그림의 덮인 정도 — 줄마다 거르기 0 으로 쓴 RGBA 라 그대로 편다."""
    at, body = 8, b""
    while at < len(png):
        n, kind = struct.unpack(">I4s", png[at:at + 8])
        body += png[at + 8:at + 8 + n] if kind == b"IDAT" else b""
        at += 12 + n
    rows = np.frombuffer(zlib.decompress(body), np.uint8).reshape(thumbnail.HEIGHT, 1 + 4 * thumbnail.WIDTH)
    return rows[:, 1:].reshape(thumbnail.HEIGHT, thumbnail.WIDTH, 4)[..., 3].astype(int)


@pytest.mark.parametrize("long,short", [(150, 70), (100, 100), (300, 20)])
def test_a_plate_of_two_triangles_has_no_stripes(tmp_path, long, short):
    f = tmp_path / "m.bin"
    f.write_bytes(krsm([(0, 0, 0), (long, 0, 0), (long, short, 0), (0, short, 0)], [(0, 1, 2), (0, 2, 3)]))
    a = alpha(thumbnail.render(f, {"parts": [{"pid": 1, "first_triangle": 0, "triangle_count": 2}]}))
    full = a >= 250
    inside = full[1:-1, :-2] & full[1:-1, 2:] & full[:-2, 1:-1] & full[2:, 1:-1]          # 네 이웃이 다 찬 칸
    assert full.sum() > 2_000 and not (inside & ~full[1:-1, 1:-1]).any()
