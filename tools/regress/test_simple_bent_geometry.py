#!/usr/bin/env python3
# 굽은 솔리드(simple_bent)에 편 상세 메시의 부피 · 호 각도 · 초기 응력을 손 계산과 견주는 회귀 시험
"""**simple_bent 의 모양** (2026-12-26 · 다시 검토 1번).

왜 이 시험이 있나.

  assemble 의 replace 가 `simple_bent` 에서 뽑은 윗면 셸에 이웃 표를 짓지 않아, 펼치기가 첫 셸 요소에서 멈추고 상세 메시 전체를 그 하나에 맞췄다 — 길이 8 짜리가
  0.5 로 줄었다(10° 호에서 부피 32 → 0.489 · 각 0 ~ 0.64°). 요소는 뒤집히지 않아 rc 0 이었고, 산출의 치수를 재는 시험이 없었다.

손 계산 — 기준 솔리드는 y 축과 나란한 원통의 한 조각이다(바깥 반지름 R = 8/θ, 두께 1, 너비 4 · 안쪽 면이 위). 상세 메시는 8 x 4 x 1 의 평판이다.
  simple_bent   상세의 바닥(z = 0)이 윗면(반지름 a = R - 1)에 놓인다 → 반지름 a-1 ~ a · 각 0 ~ θ · 부피 4·θ·(a - 1/2)
  map           상세가 기준 솔리드의 자리를 채운다 → 반지름 a ~ R · 부피 4·θ·(a + 1/2)
  늘어남        윗면의 펴진 길이(16 장의 현 길이 합) / 8 - 1
  초기 응력     깊이 z 의 늘어남 λ = (a - z)·θ/8 뿐이고 y · z 로는 늘지 않는다 → E11 = (λ² - 1)/2 · 응력의 대각합 λ·(L + 2G)·E11 + 2·L·E11/λ (σ = F·S·Fᵀ/det F)

무엇을 보나(★ 는 옛 바이너리에서 빨갛다)
  S-1 ★simple_bent — 호 10 · 30 · 40° 에서 부피 · 각 · 너비 · 반지름이 손 계산과 같고, 요소가 하나도 뒤집히지 않는다 · 윗면에 셸(코팅)이 붙은 기준도 같다
  S-2 ★같은 일을 `extract-surface` → `shell_bent` 로 한 것과 절점 자리가 같다
  S-3 ★늘린 양을 [WARN] 으로 말하고 그 수가 손 계산과 같다 · S-4 ★초기 응력의 대각합이 층마다 손 계산과 같다
  S-5 map 의 산출은 기준 솔리드의 자리를 채운다
  S-6 ★한 장으로 이어지지 않은 기준(조각이 둘 · 한 절점만 나눈 삼각형)은 simple_bent · shell_bent · shellmap 모두 rc 1 이고 산출이 없다. 사면체 기준의 simple_bent 는
      멈추면서 extract-surface → shell_bent 를 말하고(육면체 기준만 받는 자리 — 사용자 결정 F1 (나)), 그 길은 손 계산과 같은 모양을 낸다
  S-8 ★사각형이 반듯하지 않은 기준(안쪽 절점을 칸의 0.3 까지 흔든 것 — 해석으로 굽힌 덱이 이렇다)도 같은 모양을 낸다. 전엔 펼친 테두리에서 0.4 µm 밖인 절점을 평판 자리에
      남기고, 수렴하지 않은 자리를 받아들여 뒤집힌 요소 24 ~ 80 개를 rc 0 으로 냈다 · 첫 요소의 첫 모서리가 비뚠 셸(펼친 판이 통째로 돈다)도 같다
  S-9 ★한쪽 끝을 눕혀 둔 50 ~ 90° 호와 가운데를 z 축에 맞춘 100 ~ 180° 호도 손 계산과 같다. 전엔 45° 넘게 기운 끝의 벽이 윗면에 들어 메시가 그 끝을 넘어갔다(60° 호의 각 68°
      · 부피 25.7 자리에 32.3 · rc 0). 눕힌 75° 까지는 extract-surface → shell_bent 도 같다
  S-7 예제 display_bent_prestress 를 글자 그대로 — ★prestress.yaml · README 의 두 명령 · run_standalone.sh 가 rc 0 이고 덱이 저를 뺀 파일(dynain)을 가리킨다

usage: test_simple_bent_geometry.py <KooRemapper 바이너리>
"""
import math
import os
import random
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import SIX, Case, Deck, Grid, deck, rows  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples", "display_bent_prestress")
L, W, E, NU = 8.0, 4.0, 1000.0, 0.3
NX, NY = 16, 4                     # 기준 솔리드의 길이 · 너비 칸
CARDS = ["*PART", "panel", ("c", 1, 1, 1), "*SECTION_SOLID", ("c", 1, 1), "*MAT_ELASTIC", ("c", 1, "7.85e-9", E, NU), "*ELEMENT_SOLID"]
YAML = "base_model: d.k\noutput: %s\noperations:\n  - type: replace\n    target_pid: 1\n    detail_flat: d.k\n    %s: %s\n    prestress: true\n"


def bent(deg, tet=False, skip=(), coat=False, seed=None, mid=False):
    """기준 솔리드 — 호 deg°, 두께 두 층. mid 면 호의 가운데가 z 축을 본다(아니면 한쪽 끝이 누워 있다). skip 은 뺄 길이 칸(조각을 가르려고) · coat 면 윗면에 셸을 붙인다(절점을 나눠 쓴다) · seed 면 칸의 0.3 까지 절점을 면 안에서 흔든다"""
    th = math.radians(deg)
    R, g, els, skin = L / th, Grid(), [], []
    r = random.Random(seed)
    off = lambda n, m: r.uniform(-0.3, 0.3) if seed is not None and 0 < n < m else 0
    uv = {(i, j): (th * ((i + off(i, NX)) / NX - (0.5 if mid else 0)), W * (j + off(j, NY)) / NY) for i in range(NX + 1) for j in range(NY + 1)}
    at = lambda i, j, k: g.node((((R - k / 2) * math.sin(uv[i, j][0])), uv[i, j][1], R - (R - k / 2) * math.cos(uv[i, j][0])))
    for i in range(NX):
        for j in range(NY):
            for k in range(2):
                if i in skip:
                    continue
                h = [at(i + a, j + b, k + c) for a, b, c in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))]
                for q in ([[h[v] for v in t] for t in SIX] if tet else [h]):
                    els += rows(len(els) + 1, 1, q + [q[-1]] * (8 - len(q)))
                if coat and k:
                    skin += rows(9001 + len(skin), 2, h[4:])
    return deck(CARDS + els + (["*ELEMENT_SHELL"] + skin + ["*PART", "coat", ("c", 2, 2, 1), "*SECTION_SHELL", ("c", 2, 2), ("c", 0.1)] if coat else []), g)


def flat():
    g, els = Grid(), []
    for i in range(24):
        for j in range(6):
            for k in range(3):
                els += rows(len(els) + 1, 1, g.hexa(i / 3, j * 2 / 3, k / 3, 1 / 3, 2 / 3, 1 / 3))
    return deck(CARDS + els, g)


def volume(P, h):
    """육면체의 부피 — 사면체 여섯의 부호 있는 합"""
    out = 0.0
    for a, b, c, d in SIX:
        p = [P[h[v]] for v in (a, b, c, d)]
        u, v, w = ([p[k][m] - p[0][m] for m in range(3)] for k in (1, 2, 3))
        out += (u[0] * (v[1] * w[2] - v[2] * w[1]) - u[1] * (v[0] * w[2] - v[2] * w[0]) + u[2] * (v[0] * w[1] - v[1] * w[0])) / 6
    return out


def shape(path, deg):
    """산출 → (부피, 가장 작은 요소 부피, 각 범위 °, y 범위, 반지름 범위)"""
    d, R = Deck(path), L / math.radians(deg)
    vs = [volume(d.nodes, e[2]) for e in d.elems.values()]
    p = [d.nodes[n] for n in {n for e in d.elems.values() for n in e[2]}]
    ang, rad = [math.degrees(math.atan2(x, R - z)) for x, _, z in p], [math.hypot(x, R - z) for x, _, z in p]
    return sum(vs), min(vs), (min(ang), max(ang)), (min(y for _, y, _ in p), max(y for _, y, _ in p)), (min(rad), max(rad))


def fits(s, deg, lo, hi):
    """부피 1% · 너비 0.001 · 반지름 0.01 안에서 원통 조각(반지름 lo ~ hi)인가. 각은 끝 현의 법선이 반지름에서 반 칸(θ/2NX)만큼 비켜 두께 1 을 내려가는 몫까지"""
    v, t = W * math.radians(deg) * (hi * hi - lo * lo) / 2, 0.01 + math.degrees(math.sin(math.radians(deg) / NX / 2) / lo)
    return abs(s[0] / v - 1) < 0.01 and s[1] > 0 and all(abs(a - b) < e for pair, want, e in ((s[2], (0, deg), t), (s[3], (0, W), 1e-3), (s[4], (lo, hi), 0.01)) for a, b in zip(pair, want))


def traces(path):
    """초기 응력 — 요소 번호 → 응력의 대각합"""
    t = [l for l in open(path, encoding="utf-8").read().split("\n") if l[:1] != "$"]
    i, out = t.index("*INITIAL_STRESS_SOLID") + 1, {}
    while i + 1 < len(t) and not t[i].startswith("*"):
        out[int(t[i][:10])] = sum(float(t[i + 1][10 * k:10 * k + 10]) for k in range(3))
        i += 2
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    c = Case(binary, "simple_bent")
    has = lambda *f: all(os.path.exists(c.path(x)) for x in f)

    def go(*args):
        for f in ("o.k", "o.dynain", "s.k"):
            if has(f):
                os.remove(c.path(f))
        return c.run(*args)
    c.put("d.k", flat())
    for deg, coat in ((10, False), (30, False), (40, False), (30, True)):
        a = L / math.radians(deg) - 1                                             # 윗면의 반지름
        name = "%d°%s" % (deg, " · 윗면에 셸이 붙은 기준" if coat else "")
        c.put("b.k", bent(deg, coat=coat))
        c.put("c.yaml", YAML % ("o", "simple_bent", "b.k"))
        rc, log = go("assemble", "c.yaml")
        s = shape(c.path("o.k"), deg) if has("o.k") else None
        c.check("S-1 ★%s — 부피 %.3f · 각 0 ~ %d° · 반지름 %.3f ~ %.3f" % (name, W * math.radians(deg) * (a - 0.5), deg, a - 1, a), rc == 0 and s and fits(s, deg, a - 1, a), (rc, s, log[-300:]))
        want = NX * 2 * a * math.sin(math.radians(deg) / NX / 2) / L - 1
        said = re.search(r"\[WARN\] replace: 정합이 디테일을 늘렸습니다: ([+-][\d.]+)% / ([+-][\d.]+)%", log)
        c.check("S-3 ★%s — 늘어남 %+.4f%% / 0%% 를 말한다" % (name, 100 * want), said and abs(float(said[1]) - 100 * want) < 0.001 and abs(float(said[2])) < 0.001, (said and said.groups(), log[-300:]))
        got = traces(c.path("o.dynain")) if has("o.dynain") else {}
        lam, two_g = E * NU / ((1 + NU) * (1 - 2 * NU)), E / (1 + NU)
        layers = []
        for k in range(3):
            x = (a - (k + 0.5) / 3) * math.radians(deg) / L
            e11 = (x * x - 1) / 2
            mine = [got[e] for e in got if (e - min(got)) % 3 == k]
            layers.append((x * (lam + two_g) * e11 + 2 * lam * e11 / x, sum(mine) / len(mine) if mine else None))
        c.check("S-4 ★%s — 세 층의 응력 대각합(손 계산 %s)이 3%% 안에서 같다" % (name, " · ".join("%.1f" % w for w, _ in layers)), len(got) == 432 and all(abs(m / w - 1) < 0.03 for w, m in layers), layers)
        ref = Deck(c.path("o.k")).nodes if has("o.k") else {}
        r1 = go("extract-surface", "b.k", "s.k", "--face", "top", "--thickness", "0.1", "--output-pid", "9")
        c.put("c2.yaml", YAML % ("o", "shell_bent", "s.k"))
        r2 = c.run("assemble", "c2.yaml")
        alt = Deck(c.path("o.k")).nodes if has("o.k") else {}
        far = max((math.dist(ref[n], alt[n]) for n in ref if n in alt), default=None)
        c.check("S-2 ★%s — extract-surface → shell_bent 와 절점 자리가 같다" % name, r1[0] == r2[0] == 0 and len(ref) == len(alt) > 0 and far is not None and far < 1e-4, (r1[0], r2[0], len(ref), len(alt), far))
        if not coat:
            rc, log = go("map", "b.k", "d.k", "o.k")
            s = shape(c.path("o.k"), deg) if has("o.k") else None
            c.check("S-5 %s · map — 부피 %.3f · 반지름 %.3f ~ %.3f" % (name, W * math.radians(deg) * (a + 0.5), a, a + 1), rc == 0 and s and fits(s, deg, a, a + 1), (rc, s, log[-300:]))

    c.put("b.k", bent(30, tet=True))
    c.put("c.yaml", YAML % ("o", "simple_bent", "b.k"))
    rc, log = go("assemble", "c.yaml")
    c.check("S-6 ★simple_bent · 사면체 기준 — rc 1 · 산출 없음 · extract-surface → shell_bent 로 하라고 말한다", rc == 1 and not has("o.k") and "육면체 기준만" in log and "shell_bent" in log, (rc, log[-300:]))
    r1 = go("extract-surface", "b.k", "s.k", "--face", "top", "--thickness", "0.1", "--output-pid", "9")
    c.put("c.yaml", YAML % ("o", "shell_bent", "s.k"))
    rc, log = c.run("assemble", "c.yaml")
    s, a = shape(c.path("o.k"), 30) if has("o.k") else None, L / math.radians(30) - 1
    c.check("S-6 ★그 길 — 부피 %.3f · 각 0 ~ 30° · 반지름 %.3f ~ %.3f" % (W * math.radians(30) * (a - 0.5), a - 1, a), r1[0] == rc == 0 and s and fits(s, 30, a - 1, a), (r1[0], rc, s, log[-300:]))

    for deg, mid in ((50, False), (60, False), (75, False), (90, False), (100, True), (120, True), (180, True)):
        c.put("b.k", bent(deg, mid=mid))
        a, off = L / math.radians(deg) - 1, deg / 2 if mid else 0
        for key in ("simple_bent", "shell_bent") if deg <= 75 else ("simple_bent",):
            r1 = go("extract-surface", "b.k", "s.k", "--face", "top", "--thickness", "0.1", "--output-pid", "9") if key == "shell_bent" else (0, "")
            c.put("c.yaml", YAML % ("o", key, "s.k" if key == "shell_bent" else "b.k"))
            rc, log = c.run("assemble", "c.yaml")
            s = shape(c.path("o.k"), deg) if has("o.k") else None
            ends = W * math.sin(math.radians(deg) / NX / 2)                        # 양끝의 법선이 끝 현을 따라가 반지름에서 반 칸 비켜난 쐐기 둘(너비 4 · 두께 1)
            ok = s and fits((s[0] - ends, s[1], (s[2][0] + off, s[2][1] + off)) + s[3:], deg, a - 1, a)
            c.check("S-9 ★%d° 호(%s) · %s — 부피 %.3f · 각 %.0f ~ %.0f° · 반지름 %.3f ~ %.3f" % (deg, "가운데를 맞춘" if mid else "한쪽 끝을 눕힌", key, W * math.radians(deg) * (a - 0.5), -off, deg - off, a - 1, a),
                    r1[0] == rc == 0 and ok, (r1[0], rc, s, log[-300:]))
            for f in ("o.k", "o.dynain"):
                if has(f):
                    os.remove(c.path(f))

    # 한 장이 아닌 기준 — 길이 칸 하나를 뺐다 · 삼각형 둘이 한 절점만 나눈다(N4 = N3 으로 적어 그 절점이 겹친다)
    c.put("b.k", bent(30, skip=(7,)))
    g = Grid()
    tri = [g.node(p) for p in ((0, 0, 0), (4, 0, 0), (4, 4, 0), (8, 4, 0), (8, 8, 0))]
    two = deck(["*PART", "shell", ("c", 1, 1, 1), "*SECTION_SHELL", ("c", 1, 2), ("c", 0.1), "*MAT_ELASTIC", ("c", 1, "7.85e-9", E, NU), "*ELEMENT_SHELL"] +
               rows(1, 1, [tri[0], tri[1], tri[2], tri[2]]) + rows(2, 1, [tri[3], tri[4], tri[2], tri[2]]), g)
    r1 = go("extract-surface", "b.k", "s.k", "--face", "top", "--thickness", "0.1", "--output-pid", "9")
    shutil.copy(c.path("s.k"), c.path("gap.k"))
    c.put("corner.k", two)
    for key, ref in (("simple_bent", "b.k"), ("shell_bent", "gap.k"), ("shell_bent", "corner.k")):
        c.put("c.yaml", YAML % ("o", key, ref))
        rc, log = go("assemble", "c.yaml")
        c.check("S-6 ★%s: %s — 한 장이 아니라고 rc 1 · 산출 없음" % (key, ref), r1[0] == 0 and rc == 1 and not has("o.k") and "한 장으로 이어진" in log, (r1[0], rc, log[-400:]))
    for ref in ("gap.k", "corner.k"):
        rc, log = go("shellmap", ref, "d.k", "o.k")
        c.check("S-6 ★shellmap %s — 같다" % ref, rc == 1 and not has("o.k") and "한 장으로 이어진" in log, (rc, log[-400:]))

    # 사각형이 반듯하지 않은 기준 — 부피 1 % · 반지름 0.01 · 너비 0.005(비뚠 면의 법선이 두께 1 을 가며 비키는 몫) 안에서 맞고, 뒤집힌 요소도 평판 자리에 남은 절점도 없다
    skewed = lambda s, deg, a: s and abs(s[0] / (W * math.radians(deg) * (a - 0.5)) - 1) < 0.01 and s[1] > 0 and s[4][0] > a - 1.01 and s[4][1] < a + 0.01 and abs(s[3][0]) < 5e-3 and abs(s[3][1] - W) < 5e-3
    for deg, seed in ((10, 1), (10, 2), (30, 1), (30, 2)):
        a = L / math.radians(deg) - 1
        c.put("b.k", bent(deg, seed=seed))
        c.put("c.yaml", YAML % ("o", "simple_bent", "b.k"))
        rc, log = go("assemble", "c.yaml")
        s = shape(c.path("o.k"), deg) if has("o.k") else None
        c.check("S-8 ★%d° · 흔든 기준 %d — 부피 %.3f · 뒤집힌 요소 없음 · 모두 옮긴다" % (deg, seed, W * math.radians(deg) * (a - 0.5)), rc == 0 and skewed(s, deg, a) and "옮기지 못했다" not in log, (rc, s, log[-400:]))
        # 첫 요소의 첫 모서리를 안쪽(비뚠) 모서리로 — 절점 차례만 돌린 같은 셸이다
        r1 = go("extract-surface", "b.k", "s.k", "--face", "top", "--thickness", "0.1", "--output-pid", "9")
        t = open(c.path("s.k"), encoding="utf-8").read().split("\n")
        i = next(k for k, l in enumerate(t) if l.startswith("*ELEMENT_SHELL")) + 1
        while t[i].startswith("$"):
            i += 1
        t[i] = t[i][:16] + t[i][32:48] + t[i][16:32]
        c.put("s2.k", "\n".join(t))
        c.put("c2.yaml", YAML % ("o", "shell_bent", "s2.k"))
        rc, log = c.run("assemble", "c2.yaml")
        s = shape(c.path("o.k"), deg) if has("o.k") else None
        c.check("S-8 ★%d° · 흔든 기준 %d · 첫 모서리가 비뚠 셸 — 같다" % (deg, seed), r1[0] == rc == 0 and skewed(s, deg, a) and "옮기지 못했다" not in log, (r1[0], rc, s, log[-400:]))

    # 예제 — 사용자가 두는 두 파일의 이름으로 짓고 글자 그대로 돌린다
    readme = open(os.path.join(EXAMPLE, "README.md"), encoding="utf-8").read()
    cmds = [l.split()[1:] for l in re.search(r"Under the hood:\n```bash\n(.*?)```", readme, re.S)[1].splitlines() if l.startswith("KooRemapper")]
    ways = {"prestress.yaml": ([["assemble", "prestress.yaml"]], -1), "README 의 두 명령": (cmds, 0), "run_standalone.sh": (None, 0)}
    for name, (steps, shift) in ways.items():
        d = c.path("ex_" + re.sub(r"\W+", "_", name))
        os.mkdir(d)
        for f in ("prestress.yaml", "run_standalone.sh"):
            shutil.copy(os.path.join(EXAMPLE, f), d)
        with open(os.path.join(d, "simple_bent_display.k"), "w", encoding="utf-8") as f:
            f.write(bent(30))
        with open(os.path.join(d, "detail_flat_display.k"), "w", encoding="utf-8") as f:
            f.write(flat())
        argv = [["bash", "run_standalone.sh"]] if steps is None else [[binary] + s for s in steps]
        runs = [subprocess.run(a, cwd=d, capture_output=True, text=True, errors="replace", env={**os.environ, "KOOREMAPPER_BIN": binary}) for a in argv]
        out = os.path.join(d, "detail_bent_display.k")
        a = L / math.radians(30) - 1
        s = shape(out, 30) if os.path.exists(out) else None
        inc = "*INCLUDE\ndetail_bent_display.dynain\n" in open(out, encoding="utf-8").read() if s else None
        c.check("S-7 %s예제 · %s — rc 0 · 모양이 맞고 덱이 dynain 을 가리킨다" % ("★" if name == "prestress.yaml" else "", name), [r.returncode for r in runs] == [0] * len(argv) and s and fits(s, 30, a + shift, a + shift + 1) and inc and
                os.path.exists(os.path.join(d, "detail_bent_display.dynain")), ([r.returncode for r in runs], s, inc, (runs[-1].stdout + runs[-1].stderr)[-300:]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
