#!/usr/bin/env python3
# warpage 격자 가장자리 행 · 열의 곡률 · 기울기가 2차 정확도 한쪽 차분으로 채워지는지(삼차식 곡률 · 이차식 기울기가 정확) 보는 회귀 시험
"""warpage 격자 가장자리 곡률 (2026-12-03 · 사용자 결정 「한쪽 차분으로 채운다」).

왜 이 시험이 있나.

  WarpageGrid::computeCurvatures 는 κxx 를 가장자리 행에서, κyy 를 가장자리 열에서, κxy 를 모서리 밖 가장자리에서 채우지 않아 0 이었다
  — 요소 중심이 그 칸을 고르면 그 방향 굽힘이 빠졌다. 채운 자리(κxx 가장자리 열 · κyy 가장자리 행 · 기울기)도 1차 정확도였다.
  이제 가장자리 방향 2차 미분은 한쪽 4점 (2f0 − 5f1 + 4f2 − f3)/h²(삼차식에 정확), 1차 미분은 한쪽 3점 (−3f0 + 4f1 − f2)/(2h)
  (이차식에 정확), κxy 는 ∂/∂y(∂w/∂x) 를 같은 꼴로 합성한다(삼차식에 정확). ★한 방향 점이 정확히 3 개면 그 방향 2차 미분은 세 자리
  모두 3점 식 (f0 − 2f1 + f2)/h²(2026-12-04 · 사용자 결정 「3점 식으로 채운다」 — 예전엔 가장자리를 0 으로 두고 경고했다). 2 개 이하면
  0 + 경고(격자 읽기가 3×3 밑을 거절해 오지 않는다).
  막 전단은 텐서 변형률 ½·gx·gy 로 쓴다(2026-12-04 · 리뷰 — 예전엔 공학 전단 gx·gy 를 텐서 자리에 넣어 두 배였다).

어떻게 재나.

  두 층 솔리드 판(요소 C × R · 크기 2 · 두께 T)의 요소 기둥 하나가 격자 점 하나를 고르게 data_bbox 를 놓는다 — 요소 중심이
  u = (k + 0.25)/(C − 1) 라 앱의 칸 고르기(잘라 내림)가 k 열을 고르고, 마지막 기둥은 u > 1 이라 outside_behavior: clamp 가 u = 1(끝 열)로
  당긴다. 그래서 격자 점 전부(모서리 · 가장자리 · 안쪽)가 한 번씩 재진다.
  Kirchhoff(finite_strain: false) 위층(z = +T/4)의 σxx · σyy · σxy 에서 κxx · κyy · κxy 를 되푼다(2×2 연립 · σxy 는 바로) — 격자 곡률
  κ = −∂²w/∂u² 를 물리 길이로 나눈 것과 견준다. 기울기는 von Kármán 의 막 항((위 + 아래)/2)으로 잰다.

무엇을 보나.
  G-1 ★삼차식 w(u, v) — 7 열 × 6 행 격자 점 42 개 모두 κxx · κyy · κxy 가 정확(인쇄 자릿수 안) · 가장자리 점 22 개 포함
  G-2 ★이차식 w — 격자 점 42 개 모두 막 응력(½gx² · ½gy² · 전단 ½gx·gy)이 정확 — 가장자리 기울기가 한쪽 3점
  G-3 ★격자 열 3 개 — rc 0 · 경고 없음 · 가장자리 열의 κxx 가 같은 행 가운데 열 값(3점 식) · 가장자리 행 κyy 는 정확(행 5 개)
  G-4 ★격자 행 3 개 — 경고 없음 · 가장자리 행의 κyy 가 같은 열 가운데 행 값(3점 식) · κxx 는 정확
  G-5 mode: deform 의 격자 행 3 개 — 경고 없음(debug: true 여도 — 3점 식으로 채워 0 으로 둔 방향이 없다)

usage: test_warpage_grid_edges.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
E, NU = 210000.0, 0.3
FACTOR = E / (1 - NU * NU)
G = E / (1 + NU)


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def close(a, b, rel=2e-3, absl=1e-3):
    return abs(a - b) <= max(absl, rel * max(abs(a), abs(b)))


def f10(l):
    """10 칸 고정 폭 실수 — %10.3e 가 음수끼리 붙는다."""
    l = l.rstrip("\n")
    return [float(l[k:k + 10]) for k in range(0, len(l) - 9, 10)]


def solid_stress(path):
    """*INITIAL_STRESS_SOLID(NINT 1) — {EID: (σxx, σyy, σxy)}."""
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


def nodes_elems(path):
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


class Surf:
    """w(u, v) = a u³ + b v³ + c u²v + d uv² + e u² + f v² + g uv + p u + q v + r (u, v ∈ [0, 1] · mm)."""

    def __init__(self, a=0.0, b=0.0, c=0.0, d=0.0, e=0.0, f=0.0, g=0.0, p=0.0, q=0.0, r=0.0):
        self.k = (a, b, c, d, e, f, g, p, q, r)

    def w(self, u, v):
        a, b, c, d, e, f, g, p, q, r = self.k
        return a * u ** 3 + b * v ** 3 + c * u * u * v + d * u * v * v + e * u * u + f * v * v + g * u * v + p * u + q * v + r

    def kappa(self, u, v):
        """격자 곡률 (κxx, κyy, κxy) = −(w_uu, w_vv, w_uv)."""
        a, b, c, d, e, f, g, p, q, r = self.k
        return -(6 * a * u + 2 * c * v + 2 * e), -(6 * b * v + 2 * d * u + 2 * f), -(2 * c * u + 2 * d * v + g)

    def grad(self, u, v):
        a, b, c, d, e, f, g, p, q, r = self.k
        return (3 * a * u * u + 2 * c * u * v + d * v * v + 2 * e * u + g * v + p,
                3 * b * v * v + c * u * u + 2 * d * u * v + 2 * f * v + g * u + q)

    def dat(self, R, C):
        return "\n".join(" ".join("%.12f" % self.w(j / (C - 1.0), i / (R - 1.0)) for j in range(C)) for i in range(R)) + "\n"


def stage(root, tag, surf, R, C, T, finite):
    """요소 C × R × 2 층 판(크기 2 · 두께 T) · R 행 × C 열 격자 · data_bbox 는 기둥 하나가 격자 점 하나를 고르게."""
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"),
          "output: plate.k\nlx: %g\nly: %g\nlz: %g\nnx: %d\nny: %d\nnz: 2\nrho: 7.85e-9\nE: %g\nnu: %g\nmid: 1\nsecid: 1\npid: 1\n"
          "part_title: PLATE\n" % (2.0 * C, 2.0 * R, T, C, R, E, NU))
    write(os.path.join(d, "w.dat"), surf.dat(R, C))
    write(os.path.join(d, "w.yaml"),
          "base_model: plate.k\noutput: o\nmaterial:\n  E: %g\n  nu: %g\noperations:\n  - type: warpage\n    target_pid: 1\n"
          "    dat_file: w.dat\n    plane: xy\n    deflection_axis: +z\n    unit: mm\n    mode: prestress\n    finite_strain: %s\n"
          "    outside_behavior: clamp\n    data_bbox:\n      x_min: 0.5\n      x_max: %g\n      y_min: 0.5\n      y_max: %g\n"
          % (E, NU, "true" if finite else "false", 0.5 + 2.0 * (C - 1), 0.5 + 2.0 * (R - 1)))
    return d


def columns(binary, d, R, C, T):
    """rc · 출력 · {(i, j): {층 z: (σxx, σyy, σxy)}} — 기둥 (k, l) 이 고르는 격자 점은 (i = l, j = k)."""
    run(binary, d, "generate", "box", "box.yaml")
    rc, out = run(binary, d, "warpage", "w.yaml")
    if rc != 0:
        return rc, out, {}
    nodes, elems = nodes_elems(os.path.join(d, "plate.k"))
    st = solid_stress(os.path.join(d, "o.dynain"))
    pts = {}
    for eid, ns in elems.items():
        xc = sum(nodes[n][0] for n in ns) / 8.0
        yc = sum(nodes[n][1] for n in ns) / 8.0
        zc = round(sum(nodes[n][2] for n in ns) / 8.0 - T / 2.0, 6)
        pts.setdefault((int(round((yc - 1.0) / 2.0)), int(round((xc - 1.0) / 2.0))), {})[zc] = st.get(eid)
    return rc, out, pts


def kappas_from(s, z):
    """Kirchhoff 위층 σ → 물리 곡률 (κxx, κyy, κxy) — σxx = −E'z(κxx + νκyy) · σyy = −E'z(κyy + νκxx) · σxy = −G z κxy."""
    A, B = -s[0] / (FACTOR * z), -s[1] / (FACTOR * z)
    kxx = (A - NU * B) / (1 - NU * NU)
    kyy = (B - NU * A) / (1 - NU * NU)
    return kxx, kyy, -s[2] / (G * z)


def edge_kind(i, j, R, C):
    on_r, on_c = i in (0, R - 1), j in (0, C - 1)
    return "모서리" if on_r and on_c else "가장자리" if on_r or on_c else "안쪽"


def curvature_case(binary, root, tag, surf, R, C):
    T = 2.0
    d = stage(root, tag, surf, R, C, T, False)
    rc, out, pts = columns(binary, d, R, C, T)
    Lx, Ly = 2.0 * (C - 1), 2.0 * (R - 1)
    res = {}
    for (i, j), lay in pts.items():
        u, v = j / (C - 1.0), i / (R - 1.0)
        want = surf.kappa(u, v)
        want = (want[0] / Lx ** 2, want[1] / Ly ** 2, want[2] / (Lx * Ly))
        got = kappas_from(lay[T / 4.0], T / 4.0) if lay.get(T / 4.0) else None
        res[(i, j)] = (got, want)
    return rc, out, res


def kclose(a, b, scale):
    return abs(a - b) <= 2e-3 * scale


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="wpe_")
    try:
        R, C = 6, 7
        print("[G-1 삼차식 곡률 — 격자 %d 행 × %d 열]" % (R, C))
        cubic = Surf(a=0.05, b=-0.04, c=0.03, d=0.02, e=0.01, f=-0.02, g=0.015, p=0.01, q=-0.01, r=0.1)
        rc, out, res = curvature_case(binary, root, "g1", cubic, R, C)
        if check("삼차식 — rc 0 · 격자 점 %d 개를 모두 잰다" % (R * C), rc == 0 and len(res) == R * C and all(g for g, _ in res.values()),
                 (rc, len(res), out[-300:])):
            for comp, name in ((0, "κxx"), (1, "κyy"), (2, "κxy")):
                scale = max(abs(w[comp]) for _, w in res.values())
                bad = {k: (round(g[comp], 9), round(w[comp], 9), edge_kind(k[0], k[1], R, C))
                       for k, (g, w) in res.items() if not kclose(g[comp], w[comp], scale)}
                edges = sum(1 for k in res if edge_kind(k[0], k[1], R, C) != "안쪽")
                check("★삼차식 %s — 격자 점 %d 개 모두 정확(가장자리 · 모서리 %d 개 포함 · 예전엔 가장자리가 0 이거나 한 칸 안쪽 값)"
                      % (name, R * C, edges), not bad, list(bad.items())[:6])
        print("[G-2 이차식 기울기 — von Kármán 막 항]")
        quad = Surf(e=1.0, f=-0.8, g=0.6, p=0.5, q=-0.4, r=0.2)
        T = 0.2
        d = stage(root, "g2", quad, R, C, T, True)
        rc, out, pts = columns(binary, d, R, C, T)
        Lx, Ly = 2.0 * (C - 1), 2.0 * (R - 1)
        if check("이차식 — rc 0 · 격자 점 %d 개" % (R * C), rc == 0 and len(pts) == R * C, (rc, len(pts), out[-300:])):
            bad = {}
            for (i, j), lay in pts.items():
                top, bot = lay[T / 4.0], lay[-T / 4.0]
                mem = [(top[q] + bot[q]) / 2.0 for q in range(3)]
                gx, gy = quad.grad(j / (C - 1.0), i / (R - 1.0))
                gx, gy = gx / Lx, gy / Ly
                # 전단 — 텐서 변형률 ε12 = ½·gx·gy · σ12 = E/(1+ν)·ε12(2026-12-04 · 예전엔 gx·gy 로 두 배였다)
                want = (-FACTOR * (0.5 * gx * gx + NU * 0.5 * gy * gy), -FACTOR * (0.5 * gy * gy + NU * 0.5 * gx * gx), -G * 0.5 * gx * gy)
                if not all(close(mem[q], want[q], rel=3e-3, absl=0.05) for q in range(3)):
                    bad[(i, j)] = ([round(x, 3) for x in mem], [round(x, 3) for x in want], edge_kind(i, j, R, C))
            check("★이차식 막 응력(½gx² · ½gy² · 전단 ½gx·gy) — 격자 점 %d 개 모두 정확(가장자리 기울기가 한쪽 3점 · 전단은 텐서)"
                  % (R * C), not bad, list(bad.items())[:6])
        for tag, (R2, C2), short in (("G-3", (5, 3), "열"), ("G-4", (3, 5), "행")):
            print("[%s 격자 %s 3 개]" % (tag, short))
            rc, out, res = curvature_case(binary, root, tag.lower(), cubic, R2, C2)
            n = out.count("격자 %s이" % short)
            if check("%s 3 개 — rc 0 · 경고 없음(3점 식으로 채운다)" % short, rc == 0 and n == 0 and len(res) == R2 * C2,
                     (rc, n, len(res), out[-400:])):
                comp = 0 if short == "열" else 1           # 3점 식 성분 — 열이 셋이면 κxx · 행이 셋이면 κyy
                other = 1 - comp
                scale = max(abs(w[comp]) for _, w in res.values())
                # 가장자리 자리 — 같은 행(열 셋) · 같은 열(행 셋)의 가운데 점 값과 같다(세 자리 모두 (f0 − 2f1 + f2)/h²)
                pairs = [((i, j), (i, 1) if short == "열" else (1, j)) for (i, j) in res
                         if (j in (0, C2 - 1) if short == "열" else i in (0, R2 - 1))]
                check("★%s 3 개 — 가장자리 %s(%d 점)의 %s 가 가운데 %s 값(3점 식 · 예전엔 0)"
                      % (short, short, len(pairs), "κxx" if comp == 0 else "κyy", short),
                      bool(pairs) and all(kclose(res[e][0][comp], res[m][0][comp], scale) and abs(res[m][0][comp]) > 1e-3 * scale
                                          for e, m in pairs),
                      [(e, res[e][0][comp], res[m][0][comp]) for e, m in pairs[:4]])
                oscale = max(abs(w[other]) for _, w in res.values())
                check("%s 3 개 — 다른 방향 곡률(%s)은 모든 점에서 정확" % (short, "κyy" if other == 1 else "κxx"),
                      all(kclose(g[other], w[other], oscale) for g, w in res.values()),
                      [(k, g[other], w[other]) for k, (g, w) in list(res.items())[:4]])
        print("[G-5 deform 의 3 행 격자]")
        for dbg in (False, True):
            d = stage(root, "g5" + ("d" if dbg else ""), cubic, 3, 5, 2.0, False)
            y = open(os.path.join(d, "w.yaml"), encoding="utf-8").read().replace("mode: prestress", "mode: deform")
            if dbg:
                y += "    debug: true\n    debug_prefix: dbg/w\n"
            write(os.path.join(d, "w.yaml"), y)
            run(binary, d, "generate", "box", "box.yaml")
            rc, out = run(binary, d, "warpage", "w.yaml")
            n = out.count("격자 행이")
            check("deform%s — rc 0 · 격자 경고 없음(3 행은 3점 식으로 채운다)" % (" · debug: true" if dbg else ""), rc == 0 and n == 0,
                  (rc, n, out[-300:]))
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
