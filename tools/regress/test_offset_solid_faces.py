#!/usr/bin/env python3
# offset 이 솔리드 원천에서 바깥 법선이 offset_direction 과 같은 쪽(45° 안)인 면만 돌출하는지 보는 회귀 시험
"""offset — 솔리드 원천은 방향에 맞는 면만 돌출한다 (2026-12-03 · D13 사용자 결정 「방향에 맞는 면만 돌출」).

왜 이 시험이 있나.

  솔리드 파트를 원천으로 한 방향(±x · ±y · ±z)으로 offset 하면 바깥면을 **전부** 그 방향으로 밀었다 — 윗면 말고 아랫면 · 옆면도
  돌출되어 뒤집히거나 납작한 요소가 됐다(2×2×2 상자 +z 에서 새 요소 24 개 · `info` 「Negative Jacobian elements: 16」 · rc 0).
  이제 바깥 법선이 offset 방향과 같은 쪽(45° 안 — 여섯 축 가운데 그 축이 가장 가까운 면)인 면만 고른다. 고른 면이 없으면 rc 1.
  바깥 법선은 면 꼭짓점 차례가 아니라 주인 요소 중심 → 면 중심 쪽으로 맞춘다. 셸 · 표면 원천과 면마다 제 법선으로 미는 길
  (`+normal` + `use_local_normals: true`)은 그대로다.

무엇을 보나(2×2×2 상자 — 한 변 2 · 요소 한 변 1 · 바깥면 24, 쪽마다 4).
  O-1 ★+z 솔리드 — rc 0 · 새 요소 4 · 새 요소의 아랫면이 상자 윗면(z = 2) 절점 · 윗면이 z = 2.5 · 음의 야코비안 0(`info`)
  O-2 -z · +x · -y — 쪽마다 새 요소 4 · 그 쪽 면에서 바깥으로(돌출한 새 절점이 다 그 쪽 바깥)
  O-3 tshell · shell 층도 +z 의 윗면 4 개만
  O-4 ★몸 대각선이 z 축인 정육면체 하나(바깥 법선이 +z 와 모두 54.7° 이상) +z → rc 1 · 까닭 「45° 안인 면이 없다」 · 산출 없음
  O-5 셸 원천(QUAD4 판 2×2) +z → 셸 넷을 다 돌출(그대로)
  O-6 +normal + use_local_normals: true 솔리드 → 바깥면 24 개를 제 법선으로(그대로) · 음의 야코비안 0
  O-7 material_cards 두 층 +z → 층마다 윗면 4 개(둘째 층은 첫 층의 윗면에서) · 새 요소 8 · 음의 야코비안 0
  O-8 ★±normal(use_local_normals 없이) 닫힌 솔리드 → rc 1 · 「평균 법선이 정해지지 않는다 — 축 방향 · use_local_normals」 · 산출 없음
      (2026-12-03 · D13 사용자 결정 「rc 1 로 거절」 — 예전엔 평균 0 이 (0, 0, 1)로 떨어져 윗면을 돌출했다)
  O-9 같은 상자 +normal 에 region(bbox_zmin 1.9 — 윗면 넷만) → 열린 면이라 rc 0 · 윗면 넷을 +z 로
  O-10 ★material_cards 두 층 +normal · yz 면 셸 판(법선 +x) → 둘째 층도 +x 로 첫 층 위에(첫 층의 방향을 물려받는다 — 예전엔 둘째 층의
      원천(첫 층 솔리드)이 닫혀 (0, 0, 1)로 떨어져 옆면 둘을 +z 로) · xy 면 판 +normal · -normal 은 예전과 같다
  O-11 ★사면체 · 쐐기(퇴화 육면체로 담긴다 — 삼각형 면이 한 절점을 두 번 쓴다) — 맞닿은 안쪽 면을 바깥면으로 세지 않는다(2026-12-04 ·
      리뷰 1 — 면 열쇠가 겹친 절점을 하나로). 사면체 둘(맞닿은 면이 z = 0) +z → 바깥면 6 · 45° 안인 면이 없어 rc 1(예전엔 안쪽 면을
      +z 로 밀어 rc 0) · 2×2×2 상자를 Kuhn 사면체 48 개로 +z · +x → 바깥면 48 · 쪽 면 8 개만 · 새 요소가 겹치지 않는다(예전엔 바깥면
      72 · 12 개) · 쐐기 16 개(상자를 반씩) +z → 바깥면 32 · 윗면 삼각형 8 개
  O-12 ★휜 셸(반지름 5 · ±60° 원호 셸 2 × 6) material_cards 두 층 — 둘째 층이 첫 층 윗면 12 개 전부에서(2026-12-04 · 리뷰 9 — 예전엔
      첫 층 바깥면을 다시 45° 로 걸러 8 개) · 새 절점 좌표가 같은 두께 num_layers: 2 와 같다(+z · +normal 국소 법선)

usage: test_offset_solid_faces.py <KooRemapper 바이너리>
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
MAT = ("    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
       "           @MID@  7.85E-09  2.10E+05       0.3\n")
BOX = ("output: box.k\nlx: 2.0\nly: 2.0\nlz: 2.0\nnx: 2\nny: 2\nnz: 2\nrho: 7.85e-9\nE: 210000.0\nnu: 0.3\n"
       "mid: 1\nsecid: 1\npid: 1\npart_title: BOX\n")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def offset_yaml(direction, etype="solid", extra="", mat=MAT):
    return ("base_model: box.k\noutput: out\noperations:\n  - type: offset\n    source_pid: 1\n    element_type: %s\n"
            "    thickness: 0.5\n    num_layers: 1\n    offset_direction: %s\n    connection_mode: none\n    new_pid: 10\n%s%s"
            % (etype, direction, extra, mat))


def read(path):
    """절점 {번호: 좌표} · 요소 [(키워드, PID, 절점들)]."""
    nodes, elems, kw = {}, [], None
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l.startswith("*"):
            kw = l.split()[0].upper()
            continue
        if l.startswith("$") or not l.strip() or kw is None:
            continue
        if kw == "*NODE":
            nodes[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
        elif kw.startswith("*ELEMENT_"):
            f = [int(l[i:i + 8]) for i in range(0, len(l), 8) if l[i:i + 8].strip()]
            elems.append((kw, f[1], f[2:]))
    return nodes, elems


def negative_jacobians(binary, d, deck):
    _rc, out = run(binary, d, "info", deck)
    return [l for l in out.splitlines() if "Negative Jacobian" in l]


def stage(root, tag, deck_text=None, binary=None):
    d = os.path.join(root, tag)
    os.makedirs(d)
    if deck_text is None:
        with open(os.path.join(d, "box.yaml"), "w") as f:
            f.write(BOX)
        run(binary, d, "generate", "box", "box.yaml")
    else:
        with open(os.path.join(d, "box.k"), "w") as f:
            f.write(deck_text)
    return d


def new_part(path, pid=10):
    nodes, elems = read(path)
    return nodes, [e for e in elems if e[1] == pid]


def rotated_cube():
    """한 변 1 정육면체 — 몸 대각선 (1,1,1) 을 z 축으로 돌렸다(면 법선이 z 와 모두 54.7° 또는 125.3°)."""
    a = (1 / math.sqrt(2), -1 / math.sqrt(2), 0.0)
    b = (1 / math.sqrt(6), 1 / math.sqrt(6), -2 / math.sqrt(6))
    c = (1 / math.sqrt(3), 1 / math.sqrt(3), 1 / math.sqrt(3))

    def rot(p):   # 행이 a · b · c 인 회전 — c 가 z 로 간다
        return tuple(sum(r[k] * p[k] for k in range(3)) for r in (a, b, c))
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9f%16.9f%16.9f" % ((i,) + rot(p)) for i, p in enumerate(pts, start=1)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)),
          "*PART", "cube", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def shell_plate():
    L = ["*KEYWORD", "*NODE"]
    nid = lambda i, j: 3 * j + i + 1
    for j in range(3):
        for i in range(3):
            L.append("%8d%16.6f%16.6f%16.6f" % (nid(i, j), float(i), float(j), 0.0))
    L.append("*ELEMENT_SHELL")
    e = 0
    for j in range(2):
        for i in range(2):
            e += 1
            L.append("%8d%8d" % (e, 1) + "".join("%8d" % n for n in (nid(i, j), nid(i + 1, j), nid(i + 1, j + 1), nid(i, j + 1))))
    L += ["*PART", "plate", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f" % 0.1,
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def yz_plate():
    """yz 면(x = 0)의 셸 판 2×2 — 법선 +x."""
    L = ["*KEYWORD", "*NODE"]
    nid = lambda i, j: 3 * j + i + 1
    for j in range(3):
        for i in range(3):
            L.append("%8d%16.6f%16.6f%16.6f" % (nid(i, j), 0.0, float(i), float(j)))
    L.append("*ELEMENT_SHELL")
    e = 0
    for j in range(2):
        for i in range(2):
            e += 1
            L.append("%8d%8d" % (e, 1) + "".join("%8d" % n for n in (nid(i, j), nid(i + 1, j), nid(i + 1, j + 1), nid(i, j + 1))))
    L += ["*PART", "plate", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f" % 0.1,
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def two_tets():
    """맞닿은 면(1, 2, 3 — z = 0)을 나눈 사면체 둘 — 위(꼭짓점 z = 1) · 아래(z = −1). 퇴화 육면체 꼴(절점 4 를 다섯 번)."""
    pts = [(0, 0, 0), (1, 0, 0), (0.5, 1, 0), (0.5, 0.5, 1), (0.5, 0.5, -1)]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % ((i,) + p) for i, p in enumerate(pts, start=1)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in (1, 2, 3, 4, 4, 4, 4, 4)),
          "%8d%8d" % (2, 1) + "".join("%8d" % n for n in (1, 3, 2, 5, 5, 5, 5, 5)),
          "*PART", "tets", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 10),
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def split_box(kind):
    """2×2×2 상자(한 변 1)를 Kuhn 사면체(육면체마다 여섯 · 이웃 면이 맞는다) 또는 쐐기(육면체마다 둘 — z 로 세운 삼각기둥)로."""
    nid = lambda i, j, k: 9 * k + 3 * j + i + 1
    L = ["*KEYWORD", "*NODE"]
    for k in range(3):
        for j in range(3):
            for i in range(3):
                L.append("%8d%16.6f%16.6f%16.6f" % (nid(i, j, k), float(i), float(j), float(k)))
    L.append("*ELEMENT_SOLID")
    e = 0
    for k in range(2):
        for j in range(2):
            for i in range(2):
                v = [nid(i + a, j + b, k + c) for c in (0, 1) for b in (0, 1) for a in (0, 1)]   # v[a + 2b + 4c]
                if kind == "tet":
                    # 몸 대각선 0 → 7 을 나눠 가진 여섯 — 축 차례(순열)마다 0 → 한 축 → 두 축 → 7
                    for p in ((1, 2, 4), (1, 4, 2), (2, 1, 4), (2, 4, 1), (4, 1, 2), (4, 2, 1)):
                        a, b = p[0], p[0] + p[1]
                        t = [v[0], v[a], v[b], v[7]]
                        e += 1
                        L.append("%8d%8d" % (e, 1) + "".join("%8d" % n for n in t + [t[3]] * 4))
                else:
                    for tri in ((0, 1, 3), (0, 3, 2)):
                        bot = [v[q] for q in tri]
                        top = [v[q + 4] for q in tri]
                        e += 1
                        L.append("%8d%8d" % (e, 1) + "".join("%8d" % n for n in bot + [bot[2]] + top + [top[2]]))
    L += ["*PART", "split", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 10 if kind == "tet" else 15),
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def arc_shell():
    """반지름 5 · ±60° 원호(축 x) 셸 2 × 6 — 법선이 바깥(방사)."""
    L = ["*KEYWORD", "*NODE"]
    nid = lambda i, j: 3 * j + i + 1
    for j in range(7):
        t = math.radians(-60 + 20 * j)
        for i in range(3):
            L.append("%8d%16.9f%16.9f%16.9f" % (nid(i, j), float(i), 5 * math.sin(t), 5 * math.cos(t)))
    L.append("*ELEMENT_SHELL")
    e = 0
    for j in range(6):
        for i in range(2):
            e += 1
            L.append("%8d%8d" % (e, 1) + "".join("%8d" % n for n in (nid(i, j), nid(i + 1, j), nid(i + 1, j + 1), nid(i, j + 1))))
    L += ["*PART", "arc", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f" % 0.1,
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def bbox_of(nodes, elems, pid):
    pts = [nodes[n] for _kw, p, ns in elems if p == pid for n in ns]
    return [round(min(q[k] for q in pts), 6) for k in range(3)], [round(max(q[k] for q in pts), 6) for k in range(3)]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="off_sf_")
    try:
        print("[O-1 · O-2 솔리드 원천 — 방향에 맞는 면만]")
        for direction, axis, sign in (("+z", 2, 1), ("-z", 2, -1), ("+x", 0, 1), ("-y", 1, -1)):
            d = stage(root, "o_" + direction.replace("+", "p").replace("-", "m"), binary=binary)
            with open(os.path.join(d, "o.yaml"), "w") as f:
                f.write(offset_yaml(direction))
            rc, out = run(binary, d, "offset", "o.yaml")
            deck = os.path.join(d, "out.k")
            if not check("%s — rc 0 · 산출" % direction, rc == 0 and os.path.exists(deck), out[-300:]):
                continue
            nodes, new = new_part(deck)
            face = 2.0 if sign > 0 else 0.0
            inner = {n for _kw, _p, ns in new for n in ns if abs(nodes[n][axis] - face) < 1e-9}
            outer = {n for _kw, _p, ns in new for n in ns if abs(nodes[n][axis] - (face + 0.5 * sign)) < 1e-9}
            allnodes = {n for _kw, _p, ns in new for n in ns}
            check("★%s — 새 요소 4(그 쪽 바깥면 넷 · 예전엔 바깥면 24 개 전부)" % direction, len(new) == 4, len(new))
            check("%s — 새 요소 절점은 그 쪽 면(%s = %g) 9 개 + 바깥 %g 의 9 개뿐" % (direction, "xyz"[axis], face, face + 0.5 * sign),
                  len(inner) == 9 and len(outer) == 9 and allnodes == inner | outer,
                  (len(inner), len(outer), len(allnodes)))
            neg = negative_jacobians(binary, d, "out.k")
            check("★%s — 음의 야코비안 0(`info` · 예전 +z 는 16)" % direction, not neg, neg)

        print("[O-3 tshell · shell 층도 윗면만]")
        for etype in ("tshell", "shell"):
            d = stage(root, "o3_" + etype, binary=binary)
            extra = "    shell_thickness: 0.5\n" if etype != "solid" else ""
            with open(os.path.join(d, "o.yaml"), "w") as f:
                f.write(offset_yaml("+z", etype, extra))
            rc, out = run(binary, d, "offset", "o.yaml")
            deck = os.path.join(d, "out.k")
            ok = rc == 0 and os.path.exists(deck)
            new = new_part(deck)[1] if ok else []
            kw = "*ELEMENT_TSHELL" if etype == "tshell" else "*ELEMENT_SHELL"
            check("%s +z — rc 0 · 새 %s 4 개(윗면 넷)" % (etype, kw), ok and len(new) == 4 and all(e[0] == kw for e in new),
                  (rc, [(e[0], len(e[2])) for e in new][:6], out[-200:]))

        print("[O-4 맞는 면이 없으면 rc 1]")
        d = stage(root, "o4", deck_text=rotated_cube())
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml("+z"))
        rc, out = run(binary, d, "offset", "o.yaml")
        check("★몸 대각선이 z 인 정육면체 +z → rc 1 · 「45° 안인 면이 없다」 · 산출 없음",
              rc == 1 and "45° 안)인 면이 없다" in out and not os.path.exists(os.path.join(d, "out.k")), (rc, out[-300:]))

        print("[O-5 셸 원천 — 그대로]")
        d = stage(root, "o5", deck_text=shell_plate())
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml("+z"))
        rc, out = run(binary, d, "offset", "o.yaml")
        deck = os.path.join(d, "out.k")
        new = new_part(deck)[1] if rc == 0 and os.path.exists(deck) else []
        check("셸 판 2×2 +z → rc 0 · 새 솔리드 4(셸 넷 다)", rc == 0 and len(new) == 4, (rc, len(new), out[-200:]))
        d = stage(root, "o5b", deck_text=shell_plate())
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml("-z"))
        rc, out = run(binary, d, "offset", "o.yaml")
        deck = os.path.join(d, "out.k")
        new = new_part(deck)[1] if rc == 0 and os.path.exists(deck) else []
        check("셸 판 2×2 -z → rc 0 · 새 솔리드 4(셸 원천은 면 법선과 무관하게 그대로)", rc == 0 and len(new) == 4,
              (rc, len(new), out[-200:]))

        print("[O-6 국소 법선 — 그대로]")
        d = stage(root, "o6", binary=binary)
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml("+normal", extra="    use_local_normals: true\n"))
        rc, out = run(binary, d, "offset", "o.yaml")
        deck = os.path.join(d, "out.k")
        new = new_part(deck)[1] if rc == 0 and os.path.exists(deck) else []
        check("+normal + use_local_normals → 바깥면 24 개 모두(제 법선으로) · 음의 야코비안 0",
              rc == 0 and len(new) == 24 and not negative_jacobians(binary, d, "out.k"), (rc, len(new), out[-200:]))

        print("[O-7 material_cards 두 층]")
        d = stage(root, "o7", binary=binary)
        cards = ("    material_cards:\n" + "".join(
            "      - |\n        *MAT_ELASTIC\n        $#     mid        ro         e        pr\n"
            "             @MID@  7.85E-09  2.10E+05       0.3\n" for _ in range(2)))
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml("+z", mat=cards))
        rc, out = run(binary, d, "offset", "o.yaml")
        deck = os.path.join(d, "out.k")
        ok = rc == 0 and os.path.exists(deck)
        nodes, elems = read(deck) if ok else ({}, [])
        added = [e for e in elems if e[1] != 1]
        zs = sorted({round(nodes[n][2], 6) for _kw, _p, ns in added for n in ns})
        check("★두 층 +z → 새 요소 8(층마다 윗면 넷 · 둘째 층은 첫 층 윗면에서) · z 2 · 2.25 · 2.5 · 음의 야코비안 0",
              ok and len(added) == 8 and zs == [2.0, 2.25, 2.5] and not negative_jacobians(binary, d, "out.k"),
              (rc, len(added), zs, out[-200:]))

        print("[O-8 ±normal 닫힌 솔리드 → rc 1]")
        for direction in ("+normal", "-normal"):
            d = stage(root, "o8" + direction[0].replace("+", "p").replace("-", "m"), binary=binary)
            with open(os.path.join(d, "o.yaml"), "w") as f:
                f.write(offset_yaml(direction))
            rc, out = run(binary, d, "offset", "o.yaml")
            check("★%s 2×2×2 상자(국소 법선 없이) → rc 1 · 「평균 법선이 정해지지 않는다」 · 축 방향 · use_local_normals 안내 · 산출 없음"
                  % direction, rc == 1 and "평균 법선이" in out and "정해지지 않는다" in out and "use_local_normals" in out
                  and "±x" in out and not os.path.exists(os.path.join(d, "out.k")), (rc, out[-400:]))

        print("[O-9 region 으로 연 면은 ±normal 그대로]")
        d = stage(root, "o9", binary=binary)
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml("+normal", extra="    bbox_zmin: 1.9\n"))
        rc, out = run(binary, d, "offset", "o.yaml")
        deck = os.path.join(d, "out.k")
        ok = rc == 0 and os.path.exists(deck)
        nodes, new = new_part(deck) if ok else ({}, [])
        check("+normal · region bbox_zmin 1.9(윗면 넷만 — 열린 면) → rc 0 · 새 요소 4 · z 2 ~ 2.5",
              ok and len(new) == 4 and bbox_of(nodes, new, 10)[0][2] == 2.0 and bbox_of(nodes, new, 10)[1][2] == 2.5,
              (rc, len(new), out[-300:]))

        print("[O-10 material_cards 두 층 ±normal — 둘째 층은 첫 층의 방향]")
        cards = ("    material_cards:\n" + "".join(
            "      - |\n        *MAT_ELASTIC\n        $#     mid        ro         e        pr\n"
            "             @MID@  7.85E-09  2.10E+05       0.3\n" for _ in range(2)))
        for tag, deck_text, direction, want in (
                ("yzP", yz_plate(), "+normal", {10: ([0.0, 0.0, 0.0], [0.5, 2.0, 2.0]), 11: ([0.5, 0.0, 0.0], [1.0, 2.0, 2.0])}),
                ("xyP", shell_plate(), "+normal", {10: ([0.0, 0.0, 0.0], [2.0, 2.0, 0.5]), 11: ([0.0, 0.0, 0.5], [2.0, 2.0, 1.0])}),
                ("xyM", shell_plate(), "-normal", {10: ([0.0, 0.0, -0.5], [2.0, 2.0, 0.0]), 11: ([0.0, 0.0, -1.0], [2.0, 2.0, -0.5])})):
            d = stage(root, "o10" + tag, deck_text=deck_text)
            with open(os.path.join(d, "o.yaml"), "w") as f:
                f.write(offset_yaml(direction, mat=cards).replace("thickness: 0.5", "thickness: 1.0"))
            rc, out = run(binary, d, "offset", "o.yaml")
            deck = os.path.join(d, "out.k")
            ok = rc == 0 and os.path.exists(deck)
            nodes, elems = read(deck) if ok else ({}, [])
            got = {pid: bbox_of(nodes, elems, pid) for pid in (10, 11)} if ok else {}
            counts = {pid: len([e for e in elems if e[1] == pid]) for pid in (10, 11)}
            star = "★" if tag == "yzP" else ""
            check("%s%s 판 %s 두 층 → 층마다 4 개 · 둘째 층이 첫 층 바깥으로 같은 방향%s" % (star, tag[:2], direction,
                  "(예전엔 둘째 층이 +z 옆면 둘)" if tag == "yzP" else "(예전과 같다)"),
                  ok and counts == {10: 4, 11: 4} and got == {k: (list(v[0]), list(v[1])) for k, v in want.items()}
                  and not negative_jacobians(binary, d, "out.k"), (rc, counts, got, out[-300:]))
        print("[O-11 사면체 · 쐐기의 안쪽 삼각형 면]")
        d = stage(root, "o11two", deck_text=two_tets())
        with open(os.path.join(d, "o.yaml"), "w") as f:
            f.write(offset_yaml("+z"))
        rc, out = run(binary, d, "offset", "o.yaml")
        check("★사면체 둘(맞닿은 면 z = 0) +z — 바깥면 6 · 45° 안인 면이 없어 rc 1 · 산출 없음(예전엔 안쪽 면을 밀어 rc 0)",
              rc == 1 and "6 surface faces" in out and "45° 안" in out and not os.path.exists(os.path.join(d, "out.k")),
              (rc, [l for l in out.splitlines() if "surface faces" in l or "ERROR" in l]))
        for kind, direction, total, want in (("tet", "+z", 48, 8), ("tet", "+x", 48, 8), ("wedge", "+z", 32, 8)):
            d = stage(root, "o11%s%s" % (kind, direction[1]), deck_text=split_box(kind))
            with open(os.path.join(d, "o.yaml"), "w") as f:
                f.write(offset_yaml(direction))
            rc, out = run(binary, d, "offset", "o.yaml")
            deck = os.path.join(d, "out.k")
            nodes, new = new_part(deck) if rc == 0 and os.path.exists(deck) else ({}, [])
            ax = "xyz".index(direction[1])
            # 새 요소의 바깥 끝(+축 쪽 절점)이 모두 2.5 — 그 쪽 면만 0.5 밀었다 · 안쪽 면을 민 요소가 없다
            lo_ok = all(max(nodes[n][ax] for n in ns) == 2.5 and min(nodes[n][ax] for n in ns) == 2.0 for _kw, _p, ns in new)
            check("★%s %s — 바깥면 %d 가운데 그 쪽 %d 개만(예전엔 안쪽 면까지) · 새 요소가 모두 %s = 2 ~ 2.5" % (kind, direction, total, want, "xyz"[ax]),
                  rc == 0 and ("%d / %d" % (want, total)) in out and len(new) == want and lo_ok,
                  (rc, len(new), [l for l in out.splitlines() if "45°" in l or "ERROR" in l]))
        print("[O-12 휜 셸 material_cards 두 층 — 둘째 층은 첫 층 윗면 전부에서]")
        cards2 = ("    material_cards:\n" + "".join(
            "      - |\n        *MAT_ELASTIC\n        $#     mid        ro         e        pr\n"
            "             @MID@  7.85E-09  2.10E+05       0.3\n" for _ in range(2)))
        for direction, extra in (("+z", ""), ("+normal", "    use_local_normals: true\n")):
            res = {}
            for mode in ("mc", "nl"):
                d = stage(root, "o12%s%s" % (mode, direction[1:]), deck_text=arc_shell())
                y = offset_yaml(direction, extra=extra, mat=cards2 if mode == "mc" else MAT).replace("thickness: 0.5", "thickness: 1.0")
                if mode == "nl":
                    y = y.replace("num_layers: 1", "num_layers: 2")
                with open(os.path.join(d, "o.yaml"), "w") as f:
                    f.write(y)
                rc, out = run(binary, d, "offset", "o.yaml")
                deck = os.path.join(d, "out.k")
                nodes, elems = read(deck) if rc == 0 and os.path.exists(deck) else ({}, [])
                news = sorted({tuple(round(c, 5) for c in nodes[n]) for _kw, p, ns in elems if p >= 10 for n in ns if n > 21})
                counts = sorted(len([e for e in elems if e[1] == p]) for p in {e[1] for e in elems if e[1] >= 10})
                res[mode] = (rc, counts, news, negative_jacobians(binary, d, "out.k") if rc == 0 else ["rc"])
            check("★%s — material_cards 층마다 12 개 · 새 절점 좌표가 num_layers: 2 와 같다 · 음의 야코비안 0(예전 둘째 층 8 개)" % direction,
                  res["mc"][0] == 0 and res["mc"][1] == [12, 12] and res["mc"][2] == res["nl"][2] and len(res["nl"][2]) == 42
                  and not res["mc"][3], (res["mc"][:2], len(res["mc"][2]), len(res["nl"][2]), res["mc"][3]))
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
