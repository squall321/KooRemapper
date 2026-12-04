#!/usr/bin/env python3
# warpage prestress 의 초기 응력이 Kirchhoff 판 이론대로 두께 방향 중면에서 잰 z 에 선형인지(솔리드 층 · 셸 위아래) 보는 회귀 시험
"""warpage prestress — 두께 방향 선형 (2026-12-03 · B17 사용자 결정 「Kirchhoff 판 이론대로」).

왜 이 시험이 있나.

  prestress 모드는 요소마다 z = (그 요소의 전역 z 폭)/2 를 썼다 — 두께 방향의 모든 층이 같은 응력이라 굽힘 모멘트가 0 이었고(풀면
  휘지 않고 면내로만 늘거나 준다), 셸은 *INITIAL_STRESS_SOLID 로 적었다. 이제 요소 중심의 z 를 그 자리 판 두께의 중면에서 잰다
  (deflection 축의 전역 + 쪽이 + · 중면 0 · 선형). 셸은 위 · 아래 면에 ±t/2 를 주어 *INITIAL_STRESS_SHELL 의 T = ±1 에 쓴다
  (T = +1 = 셸 법선 쪽). 위(+) 면의 값은 옛 식과 같다 — 두 층 판(옛 요소 두께 = 판 두께의 반)의 위층 값이 옛 식 그대로다.

  판정 값은 이 파일이 따로 셈한다 — dat 가 w = a·u² (u = x 를 data_bbox 폭으로 0~1) 라 곡률이 κxx = -2a/Lx² (격자의 둘째 차분이
  이차식에 정확하다) · κyy = κxy = 0 이다. Kirchhoff: σxx = -E/(1-ν²)·(z·κxx·s) · σyy = ν·σxx (s = deflection 부호).
  data_bbox 를 판보다 넓게 주어 요소 중심이 모두 격자 안쪽 칸에 들게 한다 — 격자 가장자리 행 · 열의 곡률은 한쪽 차분이라(2026-12-03 ·
  test_warpage_grid_edges) 이 시험은 안쪽 중심 차분만 본다.

무엇을 보나(판 20 × 10 · 두께 2 · E 210000 · ν 0.3 · a = 0.1 mm).
  W-1 ★두 층 판 — 위층 = -아래층(중면 대칭) · 위층 값 == 옛 식(z = 요소 두께 / 2 = 0.5) · σyy = ν·σxx
  W-2 ★네 층 판 — σ/z 가 층마다 같다(선형 · z = ±0.25 · ±0.75) · 바깥 층 == 3 × 안 층 · 대칭
  W-3 한 층 판 — 중심이 중면이라 σ = 0 · 「두께 방향 한 층뿐인 솔리드 요소 50 개」 경고 한 줄
  W-4 deflection_axis: -z — +z 의 거울(위층 값 == +z 의 아래층 값)
  W-5 ★셸 판(두께 2) — *INITIAL_STRESS_SHELL · T = +1 == -(T = -1) · T = +1 이 z = +t/2 값(법선 +z) · 법선이 -z 인 셸(절점 차례
      거꾸로)은 T = +1 이 z = -t/2 값 · *INITIAL_STRESS_SOLID 없음(예전엔 셸 번호를 솔리드 카드로)
  W-6 finite_strain: true(기본 · von Kármán) — σ = −E'(½(∂w/∂x)² + z·κ·s) · ★굽힘 항(위아래 반차)이 Kirchhoff(W-1)와 같은 부호 ·
      같은 값(2026-12-03 사용자 결정 「Kirchhoff 부호로 맞춘다」 — 예전엔 −z·κ·s 로 거꾸로) · 네 층 판의 막 항(위아래 평균)은 층 짝마다
      같고 굽힘 항(반차)은 z 에 선형
  W-1 ~ W-5 는 finite_strain: false(Kirchhoff)
  W-7 assemble 의 type: warpage 가 단독과 같은 dynain
  W-8 ★assemble 에 warpage 둘(파트 1 · 2) — 파트 1 의 응력이 warpage 하나일 때와 같다(예전엔 둘째 처리가 누적 표를 통째로 다시 실어
      덱 쓰기의 합치기에서 파트 1 이 두 배)
  W-9 ★한 층 판 · ELFORM 2 · −1 · −2(완전 적분 — 2026-12-03 사용자 결정 「적분점마다 쓴다」 · −1 · −2 는 2026-12-04 「D17 에 넣는다」 —
      리더가 음수 ELFORM 을 읽는다) — *INITIAL_STRESS_SOLID 가 요소마다 NINT 8 ·
      점 1-4(ζ = −1/√3) == −점 5-8(중면 대칭) · 점 5-8 == Kirchhoff 의 z = (t/2)/√3 값 · σyy = ν·σxx · 경고 없음 · 「적분점 8 개마다」 한 줄
      · 요소의 ζ 가 두께 방향이 아닌 절점 차례(ξ 가 두께)여도 점마다 제 z(형상함수로 잡은 위치) · dynain_embed 면 덱 안에 같은 카드 ·
      셸이 섞인 dynain(셸 · 솔리드 한 파일)에도 같은 카드 ·
      ELFORM 3 은 적분점 14 개라 NINT 1 · 경고(「ELFORM 3 은 적분점이 14 개」) · 같은 요소에 squeeze(NINT 1)를 더하면 점마다 그 값을 더한다
  W-10 ★셸 요소 두께(*ELEMENT_SHELL_THICKNESS — 2026-12-03 사용자 결정 「요소 두께도 읽는다」) — 요소마다 T = +1 == Kirchhoff z = t_e/2
      (t_e = 코너 THIC 의 평균 · 0 인 칸은 섹션 T1 · 삼각형은 THIC1-3) · 두께 카드 없는 *ELEMENT_SHELL 요소는 섹션 T1 · 섹션이 없어도
      모든 요소에 두께가 있으면 rc 0 · 섹션도 없고 THIC 가 0 인 요소가 있으면 rc 1 · 못 읽는 칸이면 rc 1(예전엔 섹션 T1 만 썼다)
  W-11 ★COMPOSITE 셸(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」) — 두께는 층 두께의 합(설명서 「The thickness of each shell is
      the summation of the integration point thicknesses」 · 층 값이 섹션을 덮는다): `_COMPOSITE` 층 둘(T/2 · T/2) · `_COMPOSITE_LONG` 층
      셋(T/3 씩)인 판에 섹션 T1 = 2T 를 주어도 T = +1 == Kirchhoff z = T/2(맨 셸 판과 같다 — 예전엔 섹션 T1 을 써 두 배)

usage: test_warpage_kirchhoff.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
E, NU, A, LX, LY, T = 210000.0, 0.3, 0.1, 20.0, 10.0, 2.0
DLX = 28.0                        # data_bbox 의 x 폭(-4 ~ 24) — 판(0 ~ 20)보다 넓다
FACTOR = E / (1 - NU * NU)
KXX = -2.0 * A / (DLX * DLX)      # 격자 곡률(-d²w/du²) 을 물리 길이로


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def close(a, b, rel=2e-3, absl=1e-6):
    return abs(a - b) <= max(absl, rel * max(abs(a), abs(b)))


def kirchhoff(z, s=1.0):
    """옛 식 그대로 z 만 바꾼 σxx(위가 + · 응력 뒤집기 포함)."""
    return -FACTOR * (z * KXX * s)


def dat():
    """9 행 × 15 열 — 열 방향 w = a·u² · 행 방향 일정(행 0 = 2축 최소)."""
    row = " ".join("%.9f" % (A * (j / 14.0) ** 2) for j in range(15))
    return "\n".join(row for _ in range(9)) + "\n"


def box_yaml(nz):
    return ("output: plate.k\nlx: %g\nly: %g\nlz: %g\nnx: 10\nny: 5\nnz: %d\nrho: 7.85e-9\nE: %g\nnu: %g\nmid: 1\nsecid: 1\npid: 1\n"
            "part_title: PLATE\n" % (LX, LY, T, nz, E, NU))


def warp_yaml(model, out, axis="+z", extra="    finite_strain: false\n"):
    """기본은 Kirchhoff(finite_strain: false) — 기본값 true(von Kármán)는 W-6 이 따로 본다."""
    return ("base_model: %s\noutput: %s\nmaterial:\n  E: %g\n  nu: %g\noperations:\n  - type: warpage\n    target_pid: 1\n"
            "    dat_file: w.dat\n    plane: xy\n    deflection_axis: \"%s\"\n    unit: mm\n    mode: prestress\n"
            "    data_bbox:\n      x_min: -4\n      x_max: 24\n      y_min: -4\n      y_max: 14\n%s"
            % (model, out, E, NU, axis, extra))


def shell_plate(flip=False):
    """QUAD4 판 10 × 5(z = 0) · *SECTION_SHELL T1 = 2. flip 이면 절점 차례를 거꾸로(법선 -z)."""
    L = ["*KEYWORD", "*NODE"]
    for j in range(6):
        for i in range(11):
            L.append("%8d%16.6f%16.6f%16.6f" % (j * 11 + i + 1, 2.0 * i, 2.0 * j, 0.0))
    L.append("*ELEMENT_SHELL")
    e = 0
    for j in range(5):
        for i in range(10):
            e += 1
            n = [j * 11 + i + 1, j * 11 + i + 2, (j + 1) * 11 + i + 2, (j + 1) * 11 + i + 1]
            if flip:
                n = n[::-1]
            L.append("%8d%8d" % (e, 1) + "".join("%8d" % x for x in n))
    L += ["*PART", "SHELL", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % (T, T, T, T),
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, E, NU), "*END"]
    return "\n".join(L) + "\n"


def nodes_elems(path):
    """{절점: (x, y, z)} · {EID: [절점]} — generate 덱(맨 8 · 16 칸)."""
    nodes, elems, kw = {}, {}, None
    for l in open(path, encoding="utf-8", errors="replace"):
        if l.startswith("*"):
            kw = l.strip()
            continue
        if l.startswith("$") or not l.strip():
            continue
        if kw == "*NODE":
            nodes[int(l[:8])] = (float(l[8:24]), float(l[24:40]), float(l[40:56]))
        elif kw and kw.startswith("*ELEMENT_SOLID"):
            t = l.split()
            elems[int(t[0])] = [int(x) for x in t[2:10]]
    return nodes, elems


def f10(l):
    """10 칸 고정 폭 실수 — %10.3e 가 음수끼리 붙는다(「-5.772e+01-1.732e+01」)."""
    l = l.rstrip("\n")
    return [float(l[k:k + 10]) for k in range(0, len(l) - 9, 10)]


def solid_stress(path):
    """*INITIAL_STRESS_SOLID — {EID: (σxx, σyy, σxy)}."""
    out, kw, eid = {}, None, None
    for l in open(path, encoding="utf-8", errors="replace"):
        if l.startswith("*"):
            kw, eid = l.strip(), None
            continue
        if kw != "*INITIAL_STRESS_SOLID" or l.startswith("$") or not l.strip():
            continue
        if eid is None:
            eid = int(l.split()[0])
        else:
            v = f10(l)
            out[eid] = (v[0], v[1], v[3])
            eid = None
    return out


def shell_stress(path):
    """*INITIAL_STRESS_SHELL — {EID: {T: σxx}}."""
    out, kw, eid = {}, None, None
    for l in open(path, encoding="utf-8", errors="replace"):
        if l.startswith("*"):
            kw, eid = l.strip(), None
            continue
        if kw != "*INITIAL_STRESS_SHELL" or l.startswith("$") or not l.strip():
            continue
        t = l.split()
        if len(t) == 8 and t[1] == "1" and t[2] == "2" and "." not in t[0]:
            eid = int(t[0])
            out[eid] = {}
        elif eid is not None:
            v = f10(l)
            out[eid][v[0]] = v[1]
    return out


def thick_shell_deck(sec=True, thic=None, plain=()):
    """셸 판 10 × 5(z = 0) — 요소 e 는 *ELEMENT_SHELL_THICKNESS 에 THIC1-4 = thic(e)(4 칸 목록 · None 이면 빈 칸) · plain 의 요소는
    두께 카드 없는 *ELEMENT_SHELL. 요소 50 은 삼각형(N3 == N4). sec 이면 *SECTION_SHELL T1 = T."""
    L = ["*KEYWORD", "*NODE"]
    for j in range(6):
        for i in range(11):
            L.append("%8d%16.6f%16.6f%16.6f" % (j * 11 + i + 1, 2.0 * i, 2.0 * j, 0.0))
    th, pl = ["*ELEMENT_SHELL_THICKNESS"], ["*ELEMENT_SHELL"]
    e = 0
    for j in range(5):
        for i in range(10):
            e += 1
            n = [j * 11 + i + 1, j * 11 + i + 2, (j + 1) * 11 + i + 2, (j + 1) * 11 + i + 1]
            if e == 50:
                n[3] = n[2]
            c1 = "%8d%8d" % (e, 1) + "".join("%8d" % x for x in n)
            if e in plain:
                pl.append(c1)
            else:
                th.append(c1)
                v = thic(e)
                th.append("".join(" " * 16 if x is None else "%16.4f" % x for x in v))
    L += th + (pl if len(pl) > 1 else [])
    L += ["*PART", "SHELL", "%10d%10d%10d" % (1, 1, 1)]
    if sec:
        L += ["*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % (T, T, T, T)]
    L += ["*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, E, NU), "*END"]
    return "\n".join(L) + "\n"


def solid_ip(path):
    """*INITIAL_STRESS_SOLID — {EID: [(σxx, σyy, σxy) × NINT]} (NINT 는 Card 1 둘째 칸)."""
    out, kw, eid, left = {}, None, None, 0
    for l in open(path, encoding="utf-8", errors="replace"):
        if l.startswith("*"):
            kw, eid, left = l.strip(), None, 0
            continue
        if kw != "*INITIAL_STRESS_SOLID" or l.startswith("$") or not l.strip():
            continue
        if left == 0:
            t = l.split()
            eid, left = int(t[0]), int(t[1])
            out[eid] = []
        else:
            v = f10(l)
            out[eid].append((v[0], v[1], v[3]))
            left -= 1
    return out


def set_elform(path, ef):
    """generate 덱의 *SECTION_SOLID ELFORM(둘째 칸)을 바꾼다."""
    L = open(path, encoding="utf-8").read().splitlines(True)
    i = next(k for k, l in enumerate(L) if l.startswith("*SECTION_SOLID"))
    j = next(k for k in range(i + 1, len(L)) if not L[k].startswith("$"))
    L[j] = "%10d%10d\n" % (1, ef)
    open(path, "w", encoding="utf-8").write("".join(L))


def layers(d, deck, dyn):
    """층(중심 z 를 반올림) → [σxx] · 층 중심 z 표."""
    nodes, elems = nodes_elems(os.path.join(d, deck))
    st = solid_stress(os.path.join(d, dyn))
    by = {}
    for eid, ns in elems.items():
        zc = round(sum(nodes[n][2] for n in ns) / 8.0, 6)
        if eid in st:
            by.setdefault(zc, []).append(st[eid])
    return by


def stage(root, tag, nz):
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), box_yaml(nz))
    write(os.path.join(d, "w.dat"), dat())
    return d


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="wpk_")
    try:
        print("[W-1 두 층 판]")
        d = stage(root, "w1", 2)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        by = layers(d, "plate.k", "o.dynain") if rc == 0 else {}
        zs = sorted(by)
        ok = rc == 0 and zs == [0.5, 1.5] and all(len(v) == 50 for v in by.values())
        check("두 층 판 — rc 0 · 층마다 요소 50 개에 초기 응력", ok, (rc, zs, out[-300:]))
        if ok:
            top, bot = by[1.5], by[0.5]
            ref = kirchhoff(0.5)
            check("★두 층 — 위층 σxx 가 모두 옛 식(z = 요소 두께/2 = 0.5) %.4g · 아래층은 -%.4g(옛 판은 두 층 다 %.4g)" % (ref, ref, ref),
                  all(close(s[0], ref) for s in top) and all(close(s[0], -ref) for s in bot), (top[:2], bot[:2]))
            check("두 층 — σyy = ν·σxx · σxy = 0", all(close(s[1], NU * s[0]) and abs(s[2]) < 1e-6 for s in top + bot), top[:2])
        print("[W-2 네 층 판]")
        d = stage(root, "w2", 4)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        by = layers(d, "plate.k", "o.dynain") if rc == 0 else {}
        zs = sorted(by)
        ok = rc == 0 and zs == [0.25, 0.75, 1.25, 1.75]
        check("네 층 판 — rc 0 · 층 중심 z 0.25 · 0.75 · 1.25 · 1.75", ok, (rc, zs, out[-300:]))
        if ok:
            ratio = {zc: by[zc][0][0] / (zc - 1.0) for zc in zs}
            check("★네 층 — σxx / z 가 네 층 모두 같다(z = 중심 − 중면 1.0 · 선형) · 그 값 = -E/(1-ν²)·κxx",
                  all(close(r, -FACTOR * KXX) for r in ratio.values()), ratio)
            check("네 층 — 바깥 층 == 3 × 안 층 · 중면 대칭(위 = -아래)",
                  close(by[1.75][0][0], 3 * by[1.25][0][0]) and close(by[1.75][0][0], -by[0.25][0][0])
                  and close(by[1.25][0][0], -by[0.75][0][0]), {z: by[z][0][0] for z in zs})
        print("[W-3 한 층 판]")
        d = stage(root, "w3", 1)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        st = solid_stress(os.path.join(d, "o.dynain")) if rc == 0 and os.path.exists(os.path.join(d, "o.dynain")) else {}
        check("한 층 — 요소 50 개 σ = 0(중심이 중면) · 「한 층뿐인 솔리드 요소 50 개」 경고 한 줄",
              rc == 0 and len(st) == 50 and all(abs(v[0]) < 1e-6 for v in st.values())
              and out.count("두께 방향 한 층뿐인 솔리드 요소 50 개") == 1, (rc, len(st), out[-400:]))
        print("[W-4 deflection_axis: -z]")
        d = stage(root, "w4", 2)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "p.yaml"), warp_yaml("plate.k", "p", "+z"))
        write(os.path.join(d, "m.yaml"), warp_yaml("plate.k", "m", "-z"))
        rc1, _ = run(binary, d, "warpage", "p.yaml")
        rc2, out = run(binary, d, "warpage", "m.yaml")
        bp = layers(d, "plate.k", "p.dynain") if rc1 == 0 else {}
        bm = layers(d, "plate.k", "m.dynain") if rc2 == 0 else {}
        check("-z — +z 의 거울: -z 위층 == +z 아래층 · -z 아래층 == +z 위층(z 는 전역 +z 쪽이 + · 부호는 deflSign)",
              bp and bm and close(bm[1.5][0][0], bp[0.5][0][0]) and close(bm[0.5][0][0], bp[1.5][0][0]),
              (bp.get(1.5, [[0]])[0], bm.get(1.5, [[0]])[0], out[-200:]))
        print("[W-5 셸 판]")
        for flip in (False, True):
            d = stage(root, "w5" + ("f" if flip else ""), 1)
            write(os.path.join(d, "s.k"), shell_plate(flip))
            write(os.path.join(d, "w.yaml"), warp_yaml("s.k", "o"))
            rc, out = run(binary, d, "warpage", "w.yaml")
            dyn = os.path.join(d, "o.dynain")
            sh = shell_stress(dyn) if rc == 0 and os.path.exists(dyn) else {}
            text = open(dyn, encoding="utf-8").read() if os.path.exists(dyn) else ""
            ref = kirchhoff(T / 2.0)   # z = +t/2(전역 +z 쪽)
            want_top = -ref if flip else ref
            ok = rc == 0 and len(sh) == 50 and all(set(v) == {-1.0, 1.0} for v in sh.values())
            check("셸%s — rc 0 · *INITIAL_STRESS_SHELL 50 개(T = -1 · +1) · *INITIAL_STRESS_SOLID 없음(예전엔 셸 번호를 솔리드 카드로)"
                  % (" 법선 -z" if flip else ""), ok and "*INITIAL_STRESS_SOLID" not in text, (rc, len(sh), out[-300:]))
            if ok:
                check("★셸%s — 순수 굽힘: T=+1 == -(T=-1) · T=+1 == %.4g (%s)"
                      % (" 법선 -z" if flip else "", want_top, "z = -t/2 값 — T=+1 은 법선 쪽" if flip else "z = +t/2 값"),
                      all(close(v[1.0], -v[-1.0]) and close(v[1.0], want_top) for v in sh.values()),
                      list(sh.values())[:2])
        print("[W-6 finite_strain: true(기본 · von Kármán)]")
        d = stage(root, "w6a", 2)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o", extra=""))
        rc, out = run(binary, d, "warpage", "w.yaml")
        if check("von Kármán 두 층 — rc 0", rc == 0, out[-300:]):
            nodes, elems = nodes_elems(os.path.join(d, "plate.k"))
            st = solid_stress(os.path.join(d, "o.dynain"))
            good, seen = True, []
            for eid, ns in elems.items():
                xc = sum(nodes[n][0] for n in ns) / 8.0
                zc = sum(nodes[n][2] for n in ns) / 8.0
                j = int((xc + 4.0) / DLX * 14)          # 요소 중심이 고르는 격자 열(잘라 내림 — 앱과 같다)
                gx = 2.0 * A * (j / 14.0) / DLX          # 중심 차분이 이차식에 정확하다
                z = zc - 1.0
                want = -FACTOR * (0.5 * gx * gx + z * KXX)
                seen.append((round(xc, 3), round(z, 3), st[eid][0], round(want, 3)))
                good = good and close(st[eid][0], want, rel=3e-3, absl=2e-3)
            check("★von Kármán 두 층 — σxx = -E/(1-ν²)·(½gx² + z·κxx) · 굽힘 항이 Kirchhoff 부호(아래층 z = -0.5 가 옛 식 ½gx² − 0.5·κxx)",
                  good, seen[:4])
            # 같은 기둥의 위아래 반차 = 굽힘 항 — Kirchhoff 두 층 판(W-1)의 위층 값과 같은 부호 · 같은 값
            cols = {}
            for eid, ns in elems.items():
                xy = tuple(round(sum(nodes[n][k] for n in ns) / 8.0, 6) for k in (0, 1))
                zc = round(sum(nodes[n][2] for n in ns) / 8.0, 6)
                cols.setdefault(xy, {})[zc] = st[eid][0]
            bend = [(c[1.5] - c[0.5]) / 2 for c in cols.values()]
            check("★von Kármán 굽힘 항 == Kirchhoff — (위층 − 아래층)/2 가 모든 기둥에서 Kirchhoff 위층 값 %.4g(예전엔 -%.4g)"
                  % (kirchhoff(0.5), kirchhoff(0.5)),
                  len(bend) == 50 and all(close(b, kirchhoff(0.5), rel=3e-3, absl=2e-3) for b in bend), bend[:4])
        d = stage(root, "w6", 4)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o", extra=""))
        rc, out = run(binary, d, "warpage", "w.yaml")
        by = layers(d, "plate.k", "o.dynain") if rc == 0 else {}
        if check("von Kármán 네 층 — rc 0 · 네 층", rc == 0 and sorted(by) == [0.25, 0.75, 1.25, 1.75], (rc, sorted(by), out[-300:])):
            # 같은 기둥(같은 면내 중심)끼리 — 막 항은 기울기에 달려 x 마다 다르다
            nodes, elems = nodes_elems(os.path.join(d, "plate.k"))
            st = solid_stress(os.path.join(d, "o.dynain"))
            cols = {}
            for eid, ns in elems.items():
                xy = tuple(round(sum(nodes[n][k] for n in ns) / 8.0, 6) for k in (0, 1))
                zc = round(sum(nodes[n][2] for n in ns) / 8.0, 6)
                cols.setdefault(xy, {})[zc] = st[eid][0]
            good = True
            for c in cols.values():
                mem_out, mem_in = (c[1.75] + c[0.25]) / 2, (c[1.25] + c[0.75]) / 2
                ben_out, ben_in = (c[1.75] - c[0.25]) / 2, (c[1.25] - c[0.75]) / 2
                good = good and close(mem_out, mem_in, rel=5e-3, absl=2e-3) and close(ben_out, 3 * ben_in, rel=5e-3, absl=2e-3)
            mems = sorted({round((c[1.75] + c[0.25]) / 2, 3) for c in cols.values()})
            check("von Kármán 네 층 — 막 항(위아래 평균)은 층 짝마다 같고 · 굽힘 항(반차)은 바깥 = 3 × 안(z 에 선형)", good,
                  list(cols.values())[:2])
            check("von Kármán 네 층 — 막 항이 0 이 아닌 기둥이 있다(기울기가 있는 자리)", any(abs(m) > 1e-2 for m in mems), mems[:5])
        print("[W-7 assemble == 단독]")
        d = stage(root, "w7", 2)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
        write(os.path.join(d, "a.yaml"), warp_yaml("plate.k", "o"))
        rc1, _ = run(binary, d, "warpage", "w.yaml")
        a = open(os.path.join(d, "o.dynain"), encoding="utf-8").read() if rc1 == 0 else "x"
        rc2, _ = run(binary, d, "assemble", "a.yaml")
        b = open(os.path.join(d, "o.dynain"), encoding="utf-8").read() if rc2 == 0 else "y"
        strip = lambda t: [l for l in t.splitlines() if not l.startswith("$")]
        check("assemble type: warpage — 단독과 같은 dynain(주석 줄 빼고)", strip(a) == strip(b), (rc1, rc2))
        print("[W-8 assemble 의 warpage 둘]")
        d = stage(root, "w8", 2)
        run(binary, d, "generate", "box", "box.yaml")
        plate = open(os.path.join(d, "plate.k"), encoding="utf-8").read()
        # 같은 판을 PID 2 로 한 벌 더(절점 · 요소 번호 +1000 · y 로 20 옮김) — 둘째 처리의 data_bbox 도 y 로 20 옮긴다
        nodes, elems = nodes_elems(os.path.join(d, "plate.k"))
        extra = "*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % (n + 1000, x, y + 20.0, z) for n, (x, y, z) in sorted(nodes.items()))
        extra += "*ELEMENT_SOLID\n" + "".join("%8d%8d" % (e + 1000, 2) + "".join("%8d" % (n + 1000) for n in ns) + "\n"
                                              for e, ns in sorted(elems.items()))
        extra += "*PART\nPLATE2\n%10d%10d%10d\n" % (2, 1, 1)
        write(os.path.join(d, "two.k"), plate.replace("*END", extra + "*END", 1))
        one = warp_yaml("two.k", "one")
        second = one.split("operations:\n", 1)[1].replace("target_pid: 1", "target_pid: 2")
        second = second.replace("y_min: -4", "y_min: 16").replace("y_max: 14", "y_max: 34")   # PID 2 는 y 로 20 옮겼다
        two = one.replace("output: one", "output: two") + second
        write(os.path.join(d, "one.yaml"), one)
        write(os.path.join(d, "two.yaml"), two)
        rc1, _ = run(binary, d, "assemble", "one.yaml")
        rc2, out = run(binary, d, "assemble", "two.yaml")
        s1 = solid_stress(os.path.join(d, "one.dynain")) if rc1 == 0 else {}
        s2 = solid_stress(os.path.join(d, "two.dynain")) if rc2 == 0 else {}
        p1 = [e for e in elems]
        check("★warpage 둘 — 파트 1 응력이 하나일 때와 같다(예전엔 두 배) · 파트 2 도 같은 값(같은 판)",
              s1 and s2 and all(close(s2[e][0], s1[e][0]) for e in p1) and all(close(s2[e + 1000][0], s1[e][0]) for e in p1),
              ([(s1.get(e), s2.get(e)) for e in p1[:2]], out[-200:]))
        print("[W-9 한 층 판 · ELFORM 2 — 적분점 8 개]")
        G = (T / 2.0) / 3 ** 0.5          # 적분점의 z — 반두께 × 1/√3
        d = stage(root, "w9", 1)
        run(binary, d, "generate", "box", "box.yaml")
        set_elform(os.path.join(d, "plate.k"), 2)
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        ip = solid_ip(os.path.join(d, "o.dynain")) if rc == 0 else {}
        ok = rc == 0 and len(ip) == 50 and all(len(v) == 8 for v in ip.values())
        check("ELFORM 2 한 층 — rc 0 · 요소 50 개 모두 NINT 8 · 「적분점 8 개마다 썼다」 한 줄 · 한 층 경고 없음",
              ok and out.count("솔리드 요소 50 개는 적분점 8 개마다") == 1 and "두께 방향 한 층뿐인 솔리드 요소" not in out,
              (rc, len(ip), out[-400:]))
        if ok:
            ref = kirchhoff(G)
            check("★ELFORM 2 — 점 1-4(ζ = −1/√3) == −점 5-8 (중면 대칭) · 점 5-8 σxx == Kirchhoff z = (t/2)/√3 = %.4f 값 %.4g" % (G, ref),
                  all(close(v[k][0], -v[k + 4][0]) and close(v[k + 4][0], ref) for v in ip.values() for k in range(4)),
                  list(ip.values())[0])
            check("ELFORM 2 — 점마다 σyy = ν·σxx · σxy = 0",
                  all(close(p[1], NU * p[0]) and abs(p[2]) < 1e-6 for v in ip.values() for p in v), list(ip.values())[0][:2])
        # ELFORM −1 · −2(완전 적분 S/R — 2026-12-04 사용자 결정 「D17 에 넣는다」) — ELFORM 2 와 같은 8 점 · 같은 값. 예전엔 리더가 음수
        # ELFORM 을 읽지 못해(숫자만 받았다) 그 파트를 ELFORM 1 로 보아 NINT 1 · σ = 0 · 한 층 경고였다
        for ef in (-1, -2):
            d = stage(root, "w9n%d" % -ef, 1)
            run(binary, d, "generate", "box", "box.yaml")
            set_elform(os.path.join(d, "plate.k"), ef)
            write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
            rc, out = run(binary, d, "warpage", "w.yaml")
            ipn = solid_ip(os.path.join(d, "o.dynain")) if rc == 0 else {}
            check("★ELFORM %d 한 층 — rc 0 · 요소 50 개 NINT 8 · 값이 ELFORM 2 와 같다 · 한 층 경고 없음" % ef,
                  rc == 0 and len(ipn) == 50 and ipn == ip and out.count("솔리드 요소 50 개는 적분점 8 개마다") == 1
                  and "두께 방향 한 층뿐인 솔리드 요소" not in out, (rc, len(ipn), out[-300:]))
        # 요소의 ζ 가 두께 방향이 아니다 — 절점 차례 [n1 n5 n6 n2 n4 n8 n7 n3](ξ = 두께 · η = x · ζ = y · 오른손 그대로)
        d = stage(root, "w9r", 1)
        run(binary, d, "generate", "box", "box.yaml")
        set_elform(os.path.join(d, "plate.k"), 2)
        L = open(os.path.join(d, "plate.k"), encoding="utf-8").read().splitlines(True)
        kw = None
        for k, l in enumerate(L):
            if l.startswith("*"):
                kw = l.strip()
                continue
            if kw == "*ELEMENT_SOLID" and not l.startswith("$") and l.strip():
                t = [int(x) for x in l.split()]
                n = t[2:10]
                r = [n[0], n[4], n[5], n[1], n[3], n[7], n[6], n[2]]
                L[k] = "%8d%8d" % (t[0], t[1]) + "".join("%8d" % x for x in r) + "\n"
        open(os.path.join(d, "plate.k"), "w", encoding="utf-8").write("".join(L))
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        ipr = solid_ip(os.path.join(d, "o.dynain")) if rc == 0 else {}
        ref = kirchhoff(G)
        sign = [-1, 1, 1, -1, -1, 1, 1, -1]   # ξ 부호(점 차례) — ξ 가 두께(+z) 방향
        check("★ζ 가 두께가 아닌 절점 차례 — NINT 8 · 점마다 ξ 부호대로 ±Kirchhoff(z = ±(t/2)/√3) — 점 위치를 형상함수로 잡는다",
              rc == 0 and len(ipr) == 50 and all(len(v) == 8 and all(close(v[k][0], sign[k] * ref) for k in range(8)) for v in ipr.values()),
              (rc, list(ipr.values())[:1], out[-300:]))
        # dynain_embed — 덱 안에 같은 카드
        d = stage(root, "w9e", 1)
        run(binary, d, "generate", "box", "box.yaml")
        set_elform(os.path.join(d, "plate.k"), 2)
        write(os.path.join(d, "a.yaml"), warp_yaml("plate.k", "o").replace("output: o\n", "output: o\ndynain_embed: true\n"))
        rc, out = run(binary, d, "assemble", "a.yaml")
        emb = solid_ip(os.path.join(d, "o.k")) if rc == 0 else {}
        check("dynain_embed(assemble) — <output>.k 안의 *INITIAL_STRESS_SOLID 도 NINT 8 · 값이 단독 .dynain 과 같다 · .dynain 없음",
              rc == 0 and len(emb) == 50 and all(len(v) == 8 for v in emb.values()) and emb == ip
              and not os.path.exists(os.path.join(d, "o.dynain")), (rc, len(emb), out[-300:]))
        # 셸이 섞인 덱(셸 · 솔리드를 한 dynain 에 쓰는 길) — 솔리드는 NINT 8 그대로
        d = stage(root, "w9s", 1)
        run(binary, d, "generate", "box", "box.yaml")
        set_elform(os.path.join(d, "plate.k"), 2)
        plate = open(os.path.join(d, "plate.k"), encoding="utf-8").read()
        sh = "*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % (j * 11 + i + 1001, 2.0 * i, 2.0 * j + 20.0, 0.0)
                                  for j in range(6) for i in range(11))
        sh += "*ELEMENT_SHELL\n" + "".join("%8d%8d" % (1000 + j * 10 + i + 1, 2) + "".join(
            "%8d" % (x + 1000) for x in (j * 11 + i + 1, j * 11 + i + 2, (j + 1) * 11 + i + 2, (j + 1) * 11 + i + 1)) + "\n"
            for j in range(5) for i in range(10))
        sh += "*PART\nSHELL\n%10d%10d%10d\n*SECTION_SHELL\n%10d%10d\n%10.3f%10.3f%10.3f%10.3f\n" % (2, 2, 1, 2, 2, T, T, T, T)
        write(os.path.join(d, "mix.k"), plate.replace("*END", sh + "*END", 1))
        one = warp_yaml("mix.k", "o")
        two = one + one.split("operations:\n", 1)[1].replace("target_pid: 1", "target_pid: 2").replace(
            "y_min: -4", "y_min: 16").replace("y_max: 14", "y_max: 34")
        write(os.path.join(d, "a.yaml"), two)
        rc, out = run(binary, d, "assemble", "a.yaml")
        dyn = os.path.join(d, "o.dynain")
        ipm = solid_ip(dyn) if rc == 0 else {}
        shm = shell_stress(dyn) if rc == 0 else {}
        check("셸이 섞인 dynain(셸 · 솔리드 한 파일) — 솔리드 50 개 NINT 8 · 값이 솔리드만일 때와 같다 · 셸 50 개",
              rc == 0 and len(ipm) == 50 and ipm == ip and len(shm) == 50, (rc, len(ipm), len(shm), out[-300:]))
        # ELFORM 3 — 적분점 14 개라 8 점으로 쓰지 않는다(결정 대기 — 경고)
        d = stage(root, "w9t", 1)
        run(binary, d, "generate", "box", "box.yaml")
        set_elform(os.path.join(d, "plate.k"), 3)
        write(os.path.join(d, "w.yaml"), warp_yaml("plate.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        ip3 = solid_ip(os.path.join(d, "o.dynain")) if rc == 0 else {}
        check("ELFORM 3 — NINT 1 · σ = 0 · 한 층 경고에 「ELFORM 3 은 적분점이 14 개」",
              rc == 0 and len(ip3) == 50 and all(len(v) == 1 and abs(v[0][0]) < 1e-6 for v in ip3.values())
              and out.count("두께 방향 한 층뿐인 솔리드 요소 50 개") == 1 and "ELFORM 3 은 적분점이 14 개" in out, (rc, out[-400:]))
        # 같은 요소에 squeeze(NINT 1)를 더한다 — 합치기가 그 값을 점마다 더한다
        d = stage(root, "w9m", 1)
        run(binary, d, "generate", "box", "box.yaml")
        set_elform(os.path.join(d, "plate.k"), 2)
        warp = warp_yaml("plate.k", "w")
        sq = "  - type: squeeze\n    target_pid: 1\n    eps_x: 0.0\n    eps_y: -0.001\n    eps_z: 0.0\n"
        write(os.path.join(d, "w.yaml"), warp)
        write(os.path.join(d, "q.yaml"), warp.split("operations:\n")[0].replace("output: w", "output: q") + "operations:\n" + sq)
        write(os.path.join(d, "m.yaml"), warp.replace("output: w", "output: m") + sq)
        rcs = [run(binary, d, "assemble", y)[0] for y in ("w.yaml", "q.yaml", "m.yaml")]
        if check("squeeze 더하기 — 셋 다 rc 0", rcs == [0, 0, 0], rcs):
            a, q, m = (solid_ip(os.path.join(d, n + ".dynain")) for n in ("w", "q", "m"))
            check("★합치기 — NINT 8 + NINT 1 = NINT 8 · 점마다 warpage 점 값 + squeeze 요소 값(σxx · σyy)",
                  len(m) == 50 and all(len(m[e]) == 8 and len(q[e]) == 1 and
                                       all(close(m[e][k][c], a[e][k][c] + q[e][0][c], absl=2e-2) for k in range(8) for c in (0, 1))
                                       for e in m),
                  (list(m.values())[:1], list(q.values())[:1]))
        print("[W-10 셸 요소 두께 — *ELEMENT_SHELL_THICKNESS]")

        def thic(e):
            if e == 7:
                return [1.0, 2.0, 3.0, 4.0]          # 코너마다 다르다 — 평균 2.5
            if e == 9:
                return [None, None, None, None]      # 빈 칸 — 섹션 T1
            if e == 11:
                return [1.0, None, 3.0, None]        # 섞임 — (1 + T + 3 + T)/4
            if e == 50:
                return [1.0, 2.0, 3.0, None]         # 삼각형 — THIC1-3 평균 2
            return [1.0 + 0.02 * e] * 4

        want = {e: (1.0 + 0.02 * e) for e in range(1, 51)}
        want.update({7: 2.5, 9: T, 11: (1.0 + T + 3.0 + T) / 4.0, 50: 2.0, 20: T, 21: T})
        d = stage(root, "w10", 1)
        write(os.path.join(d, "s.k"), thick_shell_deck(thic=thic, plain=(20, 21)))
        write(os.path.join(d, "w.yaml"), warp_yaml("s.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        sh = shell_stress(os.path.join(d, "o.dynain")) if rc == 0 else {}
        bad = {e: (round(v[1.0], 4), round(kirchhoff(want[e] / 2.0), 4)) for e, v in sh.items() if not close(v[1.0], kirchhoff(want[e] / 2.0))}
        check("★요소 두께 — rc 0 · 셸 50 개 · T = +1 == Kirchhoff z = t_e/2(요소마다 THIC · 코너 평균 · 0 칸은 T1 · 삼각형 THIC1-3 · "
              "두께 카드 없는 요소는 T1)", rc == 0 and len(sh) == 50 and not bad, (rc, len(sh), list(bad.items())[:5], out[-300:]))
        check("요소 두께 — 순수 굽힘(T = +1 == −(T = −1))", sh and all(close(v[1.0], -v[-1.0]) for v in sh.values()))
        # 섹션 없이 모든 요소에 두께 — rc 0
        d = stage(root, "w10n", 1)
        write(os.path.join(d, "s.k"), thick_shell_deck(sec=False, thic=lambda e: [1.0 + 0.02 * e] * 4))
        write(os.path.join(d, "w.yaml"), warp_yaml("s.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        sh = shell_stress(os.path.join(d, "o.dynain")) if rc == 0 else {}
        check("섹션 없음 · 모든 요소에 두께 — rc 0 · 요소마다 그 두께(예전엔 「*SECTION_SHELL(T1)에서 찾지 못했다」 rc 1)",
              rc == 0 and len(sh) == 50 and all(close(v[1.0], kirchhoff((1.0 + 0.02 * e) / 2.0)) for e, v in sh.items()), (rc, out[-300:]))
        # 섹션 없음 · THIC 0 인 요소 — rc 1
        d = stage(root, "w10z", 1)
        write(os.path.join(d, "s.k"), thick_shell_deck(sec=False, thic=lambda e: [None] * 4 if e == 9 else [1.5] * 4))
        write(os.path.join(d, "w.yaml"), warp_yaml("s.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        check("섹션 없음 · THIC 가 0 인 요소 9 — rc 1 · 「요소(*ELEMENT_SHELL_THICKNESS)에서도 *SECTION_SHELL(T1)에서도 찾지 못했다 (요소 9 …)」 · "
              "덱 없음", rc == 1 and "*SECTION_SHELL(T1)에서도 찾지 못했다 (요소 9 의 THIC 칸이 0)" in out
              and not os.path.exists(os.path.join(d, "o.k")), (rc, out[-300:]))
        # 못 읽는 칸 — rc 1
        d = stage(root, "w10b", 1)
        deck = thick_shell_deck(thic=lambda e: [1.5] * 4).replace("%16.4f" % 1.5 * 4, "%16s" % "abc" + "%16.4f" % 1.5 * 3, 1)
        write(os.path.join(d, "s.k"), deck)
        write(os.path.join(d, "w.yaml"), warp_yaml("s.k", "o"))
        rc, out = run(binary, d, "warpage", "w.yaml")
        check("못 읽는 THIC 칸(「abc」) — rc 1 · 「셸 요소 1 의 요소 두께 … 를 읽지 못했다」", rc == 1 and "셸 요소 1 의 요소 두께" in out,
              (rc, out[-300:]))

        print("[W-11 COMPOSITE 셸 — 층 두께의 합]")
        for kind in ("COMPOSITE", "COMPOSITE_LONG"):
            L = shell_plate().split("\n")
            i = L.index("*ELEMENT_SHELL")
            j = i + 1
            while not L[j].startswith("*"):
                j += 1
            blk = ["*ELEMENT_SHELL_" + kind]
            for l in L[i + 1:j]:
                blk.append(l)
                if kind == "COMPOSITE":
                    blk.append("%10d%10.4f%10.2f%10s%10d%10.4f%10.2f" % (1, T / 2.0, 0.0, "", 1, T / 2.0, 90.0))
                else:
                    blk += ["%10d%10.4f%10.2f" % (1, T / 3.0, a) for a in (0.0, 45.0, 90.0)]
            L[i:j] = blk
            deck = "\n".join(L).replace("%10.3f%10.3f%10.3f%10.3f" % (T, T, T, T), "%10.3f%10.3f%10.3f%10.3f" % (2 * T, 2 * T, 2 * T, 2 * T))
            d = stage(root, "w11" + kind.lower(), 1)
            write(os.path.join(d, "s.k"), deck)
            write(os.path.join(d, "w.yaml"), warp_yaml("s.k", "o"))
            rc, out = run(binary, d, "warpage", "w.yaml")
            sh = shell_stress(os.path.join(d, "o.dynain")) if rc == 0 else {}
            ref = kirchhoff(T / 2.0)
            check("★%s 셸 — rc 0 · 셸 50 개 · T = +1 == Kirchhoff z = T/2(층 두께 합 %g — 섹션 T1 %g 가 아니다)" % (kind, T, 2 * T),
                  rc == 0 and len(sh) == 50 and all(close(v[1.0], ref) and close(v[-1.0], -ref) for v in sh.values()),
                  (rc, len(sh), [(e, v) for e, v in list(sh.items())[:2]], ref, out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
