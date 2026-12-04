#!/usr/bin/env python3
# warpage prestress 솔리드 중면 회귀 시험 — 면으로 이은 기둥 · 기울고 휜 판 · 리브 · 계단 · 적층(target_pids) · 평면 성분 · 두께 셸 · E 없음
"""warpage prestress 의 솔리드 중면(B17 · 2026-12-04 · 사용자 결정 「면으로 이어진 기둥 + 튀는 기둥 경고」 · 「여러 파트를 한 판으로」).

왜 이 시험이 있나.

  예전 중면은 면내 칸(요소 크기 중앙값)에 절점을 모아 칸들의 최소 · 최대로 잡았다. 그래서
    · 리브 · 계단 옆 판 요소가 이웃 칸을 나눠 중면이 끌려가 위층 부호가 뒤집혔다(리브 탐침 −147 · 계단 탐침 −73.6/+14.7),
    · 기울거나 휜 판의 적분점 8 개(NINT 8)가 기둥 하나의 중면 값으로 재져 틀렸다(2° 기울인 한 층 판 400 점 · 휜 판),
    · 칸 크기를 터무니없이 키워도(cellSize = 1e30 — 파트 전체가 한 칸) warpage 시험이 모두 통과했다(리뷰 돌연변이).
  이제 요소마다 deflection 축과 가장 나란한 맞은편 면 짝을 위 · 아래 면으로 골라 면을 나눠 가진 요소를 위로 이어 기둥을 만들고, 기둥의
  맨 아래 · 맨 위 면 사이 가운데(절점에서 정확 · 사이는 쌍선형)를 중면으로 쓴다 — 점 하나의 z 는 그 점 면내 자리의 중면에서 잰다.
  두께가 전형 두께(기둥 두께 중앙값 T)의 1.5 배를 넘거나 0.67 배 밑인 기둥은 경고하고 판 몫(이웃 판 중면 ±T/2 안의 요소)으로 중면을 잡는다.
  target_pids 는 그 파트들을 한 판으로(한 중면), 따로 준 파트는 파트마다.

무엇을 보나 — Kirchhoff(finite_strain: false) · w = a u² + b v² + c u v 의 일정 곡률 · σ = −E'(z·κ) 를 따로 셈해 견준다.
  C-1 ★기울인 네 층 판(2° · 5° — 절점 z 를 x·tan 만큼 민 판) — 요소 중심 z 가 그 자리 기운 중면에서(200 요소 모두)
  C-2 ★기울인 한 층 ELFORM 2(0.5° · 2°) — 적분점 8 개마다 그 점 자리의 중면에서 잰 z(400 점 모두 · 예전엔 2° 에서 400 점 틀림)
  C-3 ★휜 한 층 ELFORM 2(z = 0.002 x²) — 적분점 z 가 메시 중면에서 ±(t/2)/√3 — 같은 (ξ, η) 위아래 점이 대칭(순수 굽힘)
  C-4 ★리브(같은 PID · 판 위 세운 벽 한 줄) — 판 두 층이 모든 열에서 ∓29.43(리브 열 · 이웃 열 포함) · 경고 「1.5 배 넘음 5」
  C-5 ★두께 계단(2 → 4) — 얇은 쪽 ∓29.43 · 비탈 요소 ∓44.15 · 두꺼운 쪽 ∓58.87(제 중면) · 부호 뒤집힘 없음
  C-6 ★적층 PID 1 · 2 · 3(절점 나눔) target_pids [1, 2, 3] — 층 σxx −100.3/−60.18/−20.06/+20.06/+60.18/+100.3(단독 · assemble) ·
      따로 준 파트(처리 셋)는 파트마다 ∓20.06 · 절점을 나눠 갖지 않은 적층(겹친 절점)도 한 판
  C-7 ★plane: yz(+x) · zx(+y) — 면내 응력이 그 평면의 전역 칸(yz: σyy · σzz · σyz · zx: σzz · σxx · σzx) · 판에 수직인 칸 0
  C-8 ★두께 셸만인 파트 — rc 1 · 쓰지 않는다 · 솔리드 + 두께 셸 섞인 파트 — 솔리드만 카드 · 경고 한 줄
  C-9 ★material E 없음 — rc 1 · 아무 파일도 쓰지 않는다(단독 · assemble · 예전엔 [ERROR] 한 줄에 rc 0)
  C-10 한 층 경고 — data_bbox 안(카드를 쓴) 요소만 센다(바깥은 outside_behavior: zero 로 카드 없음)
  C-11 ★콤마 꼴 *ELEMENT_SHELL_THICKNESS — rc 0 · T = +1 이 z = +t_e/2 값(예전엔 콤마 칸을 못 읽어 rc 1)

usage: test_warpage_columns.py <KooRemapper 바이너리>
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
E, NU = 210000.0, 0.3
EP = E / (1 - NU * NU)
A, B, C = 0.1, 0.05, 0.03
BB = (-4.0, 24.0, -4.0, 14.0)
KXX, KYY, KXY = -2 * A / 28 ** 2, -2 * B / 18 ** 2, -C / (28 * 18)
GP = 1 / math.sqrt(3)
SG = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]


def check(name, cond, detail=""):
    print("  %-84s %s" % (name, "OK" if cond else "FAIL"))
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail)[:400]))
    return cond


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def lin(a, b, n):
    return [a + (b - a) * k / n for k in range(n + 1)]


def plate(xs, ys, zs, xform=None, pid=1, eid0=1, nid0=1):
    nodes, elems = {}, []
    nx, ny = len(xs), len(ys)
    nid = lambda i, j, k: nid0 + k * nx * ny + j * nx + i
    for k in range(len(zs)):
        for j in range(ny):
            for i in range(nx):
                p = (xs[i], ys[j], zs[k])
                nodes[nid(i, j, k)] = xform(*p) if xform else p
    e = eid0
    for k in range(len(zs) - 1):
        for j in range(ny - 1):
            for i in range(nx - 1):
                elems.append((e, pid, [nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                                       nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1), nid(i, j + 1, k + 1)]))
                e += 1
    return nodes, elems


def deck(path, nodes, solids=(), shells=(), tshells=(), parts=None, shell_thick=None, comma=False, with_mat=True):
    L = ["*KEYWORD", "*NODE"]
    for n in sorted(nodes):
        x, y, z = nodes[n]
        L.append("%8d%16.8f%16.8f%16.8f" % (n, x, y, z))
    if solids:
        L.append("*ELEMENT_SOLID")
        L += ["%8d%8d" % (e, p) + "".join("%8d" % x for x in n) for e, p, n in solids]
    if tshells:
        L.append("*ELEMENT_TSHELL")
        L += ["%8d%8d" % (e, p) + "".join("%8d" % x for x in n) for e, p, n in tshells]
    if shells:
        L.append("*ELEMENT_SHELL_THICKNESS" if shell_thick else "*ELEMENT_SHELL")
        for e, p, n in shells:
            if comma:
                L.append(",".join(str(v) for v in [e, p] + list(n)))
                if shell_thick:
                    L.append(",".join("%.4f" % t for t in shell_thick(e)))
            else:
                L.append("%8d%8d" % (e, p) + "".join("%8d" % x for x in n))
                if shell_thick:
                    L.append("".join("%16.6f" % t for t in shell_thick(e)))
    for pid, d in sorted(parts.items()):
        L += ["*PART", "P%d" % pid, "%10d%10d%10d" % (pid, pid, 1)]
        if d["kind"] == "solid":
            L += ["*SECTION_SOLID", "%10d%10d" % (pid, d.get("elform", 1))]
        elif d["kind"] == "tshell":
            L += ["*SECTION_TSHELL", "%10d%10d" % (pid, 1)]
        else:
            L += ["*SECTION_SHELL", "%10d%10d" % (pid, 2), "%10.3f%10.3f%10.3f%10.3f" % ((d.get("t", 1.0),) * 4)]
    if with_mat:
        L += ["*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, E, NU)]
    L.append("*END")
    write(path, "\n".join(L) + "\n")


def dat(path, R=9, Cc=15):
    rows = []
    for i in range(R):
        v = i / (R - 1)
        rows.append(" ".join("%.12f" % (A * (j / (Cc - 1)) ** 2 + B * v * v + C * (j / (Cc - 1)) * v) for j in range(Cc)))
    write(path, "\n".join(rows) + "\n")


def yaml_text(pids, plane="xy", axis="+z", material=True, bbox=BB, outside=None, embed=False):
    tp = ("    target_pid: %d\n" % pids) if isinstance(pids, int) else ("    target_pids: [%s]\n" % ", ".join(map(str, pids)))
    mat = "material:\n  E: %g\n  nu: %g\n" % (E, NU) if material else ""
    return ("base_model: m.k\noutput: o\n%s%soperations:\n  - type: warpage\n%s    dat_file: w.dat\n    plane: %s\n"
            "    deflection_axis: \"%s\"\n    unit: mm\n    mode: prestress\n    finite_strain: false\n%s"
            "    data_bbox:\n      x_min: %g\n      x_max: %g\n      y_min: %g\n      y_max: %g\n"
            % (mat, "dynain_embed: true\n" if embed else "", tp, plane, axis,
               ("    outside_behavior: %s\n" % outside) if outside else "", bbox[0], bbox[1], bbox[2], bbox[3]))


def run(binary, d, *args):
    p = subprocess.run(["timeout", "300", binary, *args], cwd=d, capture_output=True, text=True, errors="replace")
    return p.returncode, p.stdout + p.stderr


def read_init(path, w=10):
    out = {"solid": {}, "shell": {}}
    if not os.path.exists(path):
        return out
    kw, eid, nint, got = None, None, 0, 0
    for l in open(path, errors="replace"):
        if l.startswith("*"):
            kw, eid = l.strip().split()[0].upper(), None
            continue
        if l.startswith("$") or not l.strip():
            continue
        f = lambda s: [float(s[k:k + w]) for k in range(0, len(s.rstrip("\n")) - w + 1, w)]
        if kw == "*INITIAL_STRESS_SOLID":
            if eid is None:
                v = [int(l[k:k + w]) if l[k:k + w].strip() else 0 for k in range(0, 8 * w, w)]
                eid, nint, got = v[0], v[1], 0
                out["solid"][eid] = []
            else:
                out["solid"][eid].append(tuple(f(l)[:6]))
                got += 1
                if got == nint:
                    eid = None
        elif kw == "*INITIAL_STRESS_SHELL":
            if eid is None:
                v = [int(l[k:k + w]) if l[k:k + w].strip() else 0 for k in range(0, 8 * w, w)]
                eid, nint, got = v[0], v[1] * v[2], 0
                out["shell"][eid] = {}
            else:
                v = f(l)
                out["shell"][eid][v[0]] = tuple(v[1:7])
                got += 1
                if got == nint:
                    eid = None
    return out


def kirch(z):
    """xy 평면 · +z — (σxx, σyy, σxy)."""
    exx, eyy, exy = z * KXX, z * KYY, z * KXY
    return (-EP * (exx + NU * eyy), -EP * (eyy + NU * exx), -(E / (1 + NU)) * exy)


def close(a, b, rel=2e-3, absl=2e-2):
    return all(abs(x - y) <= max(absl, rel * max(abs(x), abs(y))) for x, y in zip(a, b))


def stage(root, name):
    d = os.path.join(root, name)
    os.makedirs(d)
    dat(os.path.join(d, "w.dat"))
    return d


def ip_points(pts):
    out = []
    for k in range(8):
        p = [0.0, 0.0, 0.0]
        for a in range(8):
            n = (1 + GP * SG[k][0] * SG[a][0]) * (1 + GP * SG[k][1] * SG[a][1]) * (1 + GP * SG[k][2] * SG[a][2]) / 8
            for q in range(3):
                p[q] += n * pts[a][q]
        out.append(p)
    return out


def xy_of(s):
    return (s[0], s[1], s[3])


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="wpc_")
    T = 2.0
    try:
        print("[C-1 기울인 네 층 판 — 요소 중심]")
        for deg in (2.0, 5.0):
            t = math.tan(math.radians(deg))
            d = stage(root, "c1_%g" % deg)
            nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 4), xform=lambda x, y, z, t=t: (x, y, z + x * t))
            deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid")})
            write(os.path.join(d, "w.yaml"), yaml_text(1))
            rc, out = run(binary, d, "warpage", "w.yaml")
            res = read_init(os.path.join(d, "o.dynain"))["solid"]
            bad = []
            for e, p, n in el:
                c = [sum(nodes[q][i] for q in n) / 8 for i in range(3)]
                want = kirch(c[2] - (T / 2 + c[0] * t))
                if e not in res or not close(xy_of(res[e][0]), want):
                    bad.append((e, res.get(e, [None])[0], [round(v, 3) for v in want]))
            check("%g° — rc 0 · 요소 200 개 모두 그 자리 기운 중면에서 잰 z" % deg, rc == 0 and len(res) == 200 and not bad, (rc, bad[:3]))

        print("[C-2 기울인 한 층 ELFORM 2 — 적분점 8 개]")
        for deg in (0.5, 2.0):
            t = math.tan(math.radians(deg))
            d = stage(root, "c2_%g" % deg)
            nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 1), xform=lambda x, y, z, t=t: (x, y, z + x * t))
            deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid", elform=2)})
            write(os.path.join(d, "w.yaml"), yaml_text(1))
            rc, out = run(binary, d, "warpage", "w.yaml")
            res = read_init(os.path.join(d, "o.dynain"))["solid"]
            bad = []
            for e, p, n in el:
                got = res.get(e, [])
                if len(got) != 8:
                    bad.append((e, "nint", len(got)))
                    continue
                for k, q in enumerate(ip_points([nodes[x] for x in n])):
                    want = kirch(q[2] - (T / 2 + q[0] * t))
                    if not close(xy_of(got[k]), want):
                        bad.append((e, k, got[k][0], round(want[0], 3)))
            check("%g° — rc 0 · 적분점 400 개 모두 그 점 자리의 중면에서 잰 z" % deg, rc == 0 and not bad, (rc, bad[:3]))

        print("[C-3 휜 한 층 ELFORM 2 — 메시 중면에서 대칭]")
        d = stage(root, "c3")
        tt = 0.2
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, tt, 1), xform=lambda x, y, z: (x, y, z + 0.002 * x * x))
        deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid", elform=2)})
        write(os.path.join(d, "w.yaml"), yaml_text(1))
        rc, out = run(binary, d, "warpage", "w.yaml")
        res = read_init(os.path.join(d, "o.dynain"))["solid"]
        zz = tt / 2 * GP
        bad = []
        for e, p, n in el:
            got = res.get(e, [])
            for k in range(8):
                want = kirch(zz if SG[k][2] > 0 else -zz)
                if len(got) != 8 or not close(xy_of(got[k]), want):
                    bad.append((e, k, got[k][0] if len(got) == 8 else None, round(want[0], 4)))
        check("rc 0 · 적분점 z = ±(t/2)/√3(위아래 대칭 — 순수 굽힘 · 예전엔 −4.818/+4.447)", rc == 0 and not bad, (rc, bad[:3]))

        print("[C-4 리브]")
        d = stage(root, "c4")
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 2))
        nx, ny = 11, 6
        top = lambda i, j: 1 + 2 * nx * ny + j * nx + i
        nid = max(nodes) + 1
        ribn = {}
        for k, z in enumerate((4.0, 6.0, 8.0)):
            for j in range(ny):
                for i in (4, 5):
                    ribn[(i, j, k)] = nid
                    nodes[nid] = (2.0 * i, 2.0 * j, z)
                    nid += 1
        rn = lambda i, j, k: top(i, j) if k < 0 else ribn[(i, j, k)]
        e = max(x[0] for x in el) + 1
        rib = []
        for k in range(3):
            for j in range(ny - 1):
                rib.append((e, 1, [rn(4, j, k - 1), rn(5, j, k - 1), rn(5, j + 1, k - 1), rn(4, j + 1, k - 1),
                                   rn(4, j, k), rn(5, j, k), rn(5, j + 1, k), rn(4, j + 1, k)]))
                e += 1
        deck(os.path.join(d, "m.k"), nodes, solids=el + rib, parts={1: dict(kind="solid")})
        write(os.path.join(d, "w.yaml"), yaml_text(1))
        rc, out = run(binary, d, "warpage", "w.yaml")
        res = read_init(os.path.join(d, "o.dynain"))["solid"]
        bad = [(eid, res[eid][0][0]) for eid in range(1, 101) if eid not in res or
               not close(xy_of(res[eid][0]), kirch(-0.5 if eid <= 50 else 0.5))]
        check("판 두 층 100 요소 모두 ∓29.43(리브 열 · 이웃 열 포함 — 예전 −206/−147)", rc == 0 and not bad, (rc, bad[:4]))
        check("경고 「1.5 배 넘음 5」 — 리브 기둥 다섯", "1.5 배 넘음 5" in out, [l for l in out.splitlines() if "WARN" in l])
        rib_ok = all(close(xy_of(res[r[0]][0]), kirch(2.0 + 2.0 * ((r[0] - 101) // 5))) for r in rib)   # 중심 3 · 5 · 7 − 판 중면 1
        check("리브 요소는 판 중면에서 잰 z(2 · 4 · 6) 의 응력", rib_ok, [(r[0], res[r[0]][0][0]) for r in rib[:3]])

        print("[C-5 두께 계단]")
        d = stage(root, "c5")
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, 1.0, 2),
                          xform=lambda x, y, z: (x, y, z * (2.0 if x <= 10.0 else 4.0)))
        deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid")})
        write(os.path.join(d, "w.yaml"), yaml_text(1))
        rc, out = run(binary, d, "warpage", "w.yaml")
        res = read_init(os.path.join(d, "o.dynain"))["solid"]
        bad = []
        for layer in (0, 1):
            for i in range(10):
                for j in range(5):
                    eid = 1 + layer * 50 + j * 10 + i
                    half = 0.5 if i < 5 else (0.75 if i == 5 else 1.0)
                    want = kirch(half if layer else -half)
                    if eid not in res or not close(xy_of(res[eid][0]), want):
                        bad.append((eid, res.get(eid, [(None,)])[0][0], round(want[0], 2)))
        check("∓29.43(두께 2) · ∓44.15(비탈) · ∓58.87(두께 4) — 100 요소 모두 · 부호 뒤집힘 없음", rc == 0 and not bad, (rc, bad[:4]))
        check("계단 — 튀는 기둥 경고 한 줄", "크게 다른 기둥" in out, out[-300:])

        print("[C-6 적층 target_pids]")
        zs = lin(0, 3.0, 6)
        want_lam = [-100.297, -60.178, -20.059, 20.059, 60.178, 100.297]
        for tag, shared in (("shared", True), ("dup", False)):
            for mode in ("warpage", "assemble"):
                d = stage(root, "c6_%s_%s" % (tag, mode))
                nodes, el = {}, []
                if shared:
                    nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), zs)
                    el = [(e, 1 + (idx // 50) // 2, n) for idx, (e, p, n) in enumerate(el)]
                else:   # 파트마다 따로 만든 판 — 맞닿은 면의 절점이 겹친 좌표의 다른 번호
                    for p in range(3):
                        nn, ee = plate(lin(0, 20, 10), lin(0, 10, 5), zs[2 * p:2 * p + 3], pid=p + 1, eid0=1 + 100 * p,
                                       nid0=1 + 1000 * p)
                        nodes.update(nn)
                        el += ee
                deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid"), 2: dict(kind="solid"),
                                                                      3: dict(kind="solid")})
                write(os.path.join(d, "w.yaml"), yaml_text([1, 2, 3]))
                rc, out = run(binary, d, mode, "w.yaml")
                res = read_init(os.path.join(d, "o.dynain"))["solid"]
                got = []
                for L in range(6):
                    ids = [el[i][0] for i in range(len(el)) if i // 50 == L]
                    got.append(round(sum(res[x][0][0] for x in ids if x in res) / len(ids), 3) if all(x in res for x in ids) else None)
                check("%s %-8s target_pids [1, 2, 3] — 한 판 층 σxx %s" % (tag, mode, want_lam),
                      rc == 0 and all(g is not None and abs(g - w) < 0.05 for g, w in zip(got, want_lam)), (rc, got))
        d = stage(root, "c6_sep")
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), zs)
        el = [(e, 1 + (idx // 50) // 2, n) for idx, (e, p, n) in enumerate(el)]
        deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid"), 2: dict(kind="solid"), 3: dict(kind="solid")})
        y = yaml_text(1)
        op = y[y.index("  - type: warpage"):]
        write(os.path.join(d, "w.yaml"), y + op.replace("target_pid: 1", "target_pid: 2") + op.replace("target_pid: 1", "target_pid: 3"))
        rc, out = run(binary, d, "assemble", "w.yaml")
        res = read_init(os.path.join(d, "o.dynain"))["solid"]
        got = [round(sum(res[el[i][0]][0][0] for i in range(len(el)) if i // 50 == L) / 50, 3) for L in range(6)] if len(res) == 300 else None
        check("따로 준 파트(처리 셋) — 파트마다 ∓20.06", rc == 0 and got is not None and
              all(abs(g - (20.059 if L % 2 else -20.059)) < 0.05 for L, g in enumerate(got)), (rc, got))

        print("[C-7 plane: yz · zx]")
        for plane, axis, perm, slots, zero in (("yz", "+x", lambda x, y, z: (z, x, y), (1, 2, 4), 0),
                                               ("zx", "+y", lambda x, y, z: (y, z, x), (2, 0, 5), 1)):
            d = stage(root, "c7_" + plane)
            nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 4), xform=perm)
            deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid")})
            write(os.path.join(d, "w.yaml"), yaml_text(1, plane=plane, axis=axis))
            rc, out = run(binary, d, "warpage", "w.yaml")
            res = read_init(os.path.join(d, "o.dynain"))["solid"]
            s = res.get(el[0][0], [None])[0]
            want = kirch(-0.75)
            ok = s is not None and close((s[slots[0]], s[slots[1]], s[slots[2]]), want) and \
                all(abs(s[q]) < 1e-6 for q in range(6) if q not in slots)
            names = ["xx", "yy", "zz", "xy", "yz", "zx"]
            check("%s(%s) — 면내 응력이 σ%s · σ%s · σ%s · 나머지 칸 0" % (plane, axis, names[slots[0]], names[slots[1]], names[slots[2]]),
                  rc == 0 and ok, (rc, s, [round(v, 3) for v in want]))

        print("[C-8 두께 셸]")
        d = stage(root, "c8_only")
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 2))
        deck(os.path.join(d, "m.k"), nodes, tshells=el, parts={1: dict(kind="tshell")})
        write(os.path.join(d, "w.yaml"), yaml_text(1))
        rc, out = run(binary, d, "warpage", "w.yaml")
        check("두께 셸만 — rc 1 · 「두께 셸」 · 쓰지 않았다", rc == 1 and "두께 셸" in out and not os.path.exists(os.path.join(d, "o.k"))
              and not os.path.exists(os.path.join(d, "o.dynain")), (rc, out[-300:]))
        d = stage(root, "c8_mix")
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 2))
        deck(os.path.join(d, "m.k"), nodes, solids=el[:50], tshells=el[50:], parts={1: dict(kind="solid")})
        write(os.path.join(d, "w.yaml"), yaml_text(1))
        rc, out = run(binary, d, "warpage", "w.yaml")
        res = read_init(os.path.join(d, "o.dynain"))["solid"]
        check("솔리드 + 두께 셸 — rc 0 · 솔리드 50 개만 카드 · 「두께 셸 50 개는 뛰었다」",
              rc == 0 and sorted(res) == [e for e, p, n in el[:50]] and "두께 셸 50 개는 뛰었다" in out, (rc, len(res), out[-300:]))

        print("[C-9 E 없음]")
        for mode in ("warpage", "assemble"):
            d = stage(root, "c9_" + mode)
            nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 2))
            deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid")})
            write(os.path.join(d, "w.yaml"), yaml_text(1, material=False))
            before = set(os.listdir(d))
            rc, out = run(binary, d, mode, "w.yaml")
            made = set(os.listdir(d)) - before
            check("%s — rc 1 · 「E 가 없다」 · 아무 파일도 쓰지 않았다" % mode, rc == 1 and "E 가 없다" in out and not made, (rc, made, out[-200:]))

        print("[C-10 한 층 경고는 카드를 쓴 요소만]")
        d = stage(root, "c10")
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), lin(0, T, 1))
        deck(os.path.join(d, "m.k"), nodes, solids=el, parts={1: dict(kind="solid")})
        write(os.path.join(d, "w.yaml"), yaml_text(1, bbox=(0.0, 10.0, 0.0, 10.0)))   # x 0 ~ 10 만 — 요소 25 개
        rc, out = run(binary, d, "warpage", "w.yaml")
        res = read_init(os.path.join(d, "o.dynain"))["solid"]
        check("rc 0 · 카드 %d 개 · 경고 「한 층뿐인 솔리드 요소 %d 개」(예전엔 bbox 밖까지 50)" % (len(res), len(res)),
              rc == 0 and len(res) == 25 and "한 층뿐인 솔리드 요소 25 개" in out,
              (rc, len(res), [l for l in out.splitlines() if "한 층" in l]))

        print("[C-11 콤마 꼴 셸 요소 두께]")
        d = stage(root, "c11")
        nodes, el = plate(lin(0, 20, 10), lin(0, 10, 5), [0.0])
        sh = [(e, 1, n[:4]) for e, p, n in plate(lin(0, 20, 10), lin(0, 10, 5), [0.0, 1.0])[1]]
        nodes = {k: v for k, v in plate(lin(0, 20, 10), lin(0, 10, 5), [0.0, 1.0])[0].items() if v[2] == 0.0}
        deck(os.path.join(d, "m.k"), nodes, shells=sh, parts={1: dict(kind="shell", t=1.0)}, shell_thick=lambda e: (0.8,) * 4,
             comma=True)
        write(os.path.join(d, "w.yaml"), yaml_text(1))
        rc, out = run(binary, d, "warpage", "w.yaml")
        res = read_init(os.path.join(d, "o.dynain"))["shell"]
        s = res.get(sh[0][0], {})
        check("rc 0 · T = +1 이 z = +0.4(요소 두께 0.8 / 2) 값", rc == 0 and 1.0 in s and close(xy_of(s[1.0]), kirch(0.4)),
              (rc, s, out[-300:]))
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
