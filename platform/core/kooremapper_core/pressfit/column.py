# 기둥 모델 — 한 자리에 겹친 층이 같은 압력을 받는다고 보고 층의 눌림 법칙을 직렬로 합친다
"""`Σ t_i · ε_i(p) = Σ t_i − H`(계약 §4). 솔버의 답이 아니라 설정이 맞물리는지 미리 보는 손계산이다. 실제 누르기는 `pressmap` 이 한다."""
from __future__ import annotations

from dataclasses import dataclass

HEADER = "compressive_strain,pressure_MPa"
_FULL = 0.95        # 탄성계수로 적은 층은 끝이 없다 — 곡선과 합칠 때 이만큼 눌린 곳까지만 쓴다


@dataclass(frozen=True)
class Law:
    """층 하나의 눌림 — rigid(눌리지 않음) · modulus(직선) · curve(점 사이 직선, 끝을 넘으면 답하지 않는다)."""
    kind: str
    modulus: float | None = None
    points: tuple[tuple[float, float], ...] = ()

    @property
    def end(self) -> float:
        """이 법칙으로 답할 수 있는 가장 큰 압력(MPa)."""
        return self.points[-1][1] if self.kind == "curve" else float("inf")

    def strain(self, p: float) -> float:
        if self.kind == "rigid":
            return 0.0
        return p / self.modulus if self.kind == "modulus" else _between([(q, e) for e, q in self.points], p)

    def pressure(self, strain: float) -> float | None:
        """압축률 → 압력. 곡선의 끝을 넘거나 눌리지 않는 층이면 None."""
        if self.kind == "rigid":
            return None
        if self.kind == "modulus":
            return strain * self.modulus
        return _between(self.points, strain) if strain <= self.points[-1][0] * (1 + 1e-9) else None


def _between(points, x: float) -> float:
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def series(rows: list[tuple[float, Law]]) -> tuple[float, Law]:
    """[(자유 두께, 법칙)] → (합친 두께, 합친 법칙). 곡선의 꺾인 점을 모두 옮기므로 압력마다의 눌림이 층별로 셈한 것과 같다."""
    total = sum(t for t, _ in rows)
    soft = [(t, law) for t, law in rows if law.kind != "rigid"]
    curves = [law for _, law in soft if law.kind == "curve"]
    if not soft:
        return total, Law("rigid")
    if not curves:
        return total, Law("modulus", modulus=total / sum(t / law.modulus for t, law in soft))
    end = min([law.end for law in curves] + [_FULL * law.modulus for _, law in soft if law.kind == "modulus"])
    grid = sorted({p for law in curves for _, p in law.points if p < end} | {end})
    return total, Law("curve", points=tuple((sum(t * law.strain(p) for t, law in soft) / total, p) for p in grid))


def csv_text(points) -> str:
    return HEADER + "\n" + "".join(f"{e:.9g},{p:.9g}\n" for e, p in points)
