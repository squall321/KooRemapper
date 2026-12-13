#!/usr/bin/env python3
# 한 assemble 에서 앞 op 이 더한 요소를 뒤 op(split · fillet · disconnect full)이 다시 고칠 때 두 걸음과 같은 산출을 내는지 보는 회귀 시험(δ8a M1 · M2)
"""앞 op 이 더한 요소에 둘째 op(δ8a M1 · M2 · 2026-12-05).

왜 이 시험이 있나.

  설명서 39절은 assemble 을 「여러 오퍼레이션을 순차적으로 적용」 한다고 적는다 — 한 assemble 에 A · B 를 이은 산출은 A 산출 덱에 B 를
  돌린 것(두 걸음)과 같아야 한다. 그런데
  - M2(K1) — split · disconnect full 이 앞 op 이 더한 요소(쪼갠 자식 · 사면체 자식)를 다시 쪼개거나 떼면 앞 세대가 덱에 남았다
    (split→split 솔리드 18 · 두 걸음 14 · split→disconnect full 은 같은 EID 두 번 — rc 0). 뒤 op 은 더한 부모를 removedElementIds_ 에만
    넣었는데 더한 요소를 쓰는 자리 · 왕복 검증의 기대 셈이 그 표를 안 봤다. 손자는 변형(`_ORTHO` 덧카드) · 두께 셸을 못 물려받았다.
  - M1 — fillet 의 야코비안 고침 Phase 4(앞 op 이 더한 육면체를 쪼개는 길)가 변형 물려주기를 사면체에 옮기지 않았다 — `_ORTHO` 파트는
    rc 0 인데 A · D 가 글 없이 사라졌고, 변환 옵션(`_H8TOH20`) 파트는 「왕복 검증 실패」 rc 1 이었다.

무엇을 보나 — 한 번에(x) · 두 걸음(y)의 요소를 (키워드 · PID · 코너 좌표 집합 · 덧카드)로 견준다(번호는 견주지 않는다).
  K-1 ★split → split(맨 육면체)          K-2 ★refine → split
  K-3 ★split → disconnect full          K-4 ★refine → disconnect full
  K-6 ★split → split(`_ORTHO` — 손자가 A · D 를 받는다)
  K-7 ★split → split(맨 두께 셸 — 손자가 *ELEMENT_TSHELL)
  K-8 ★disconnect full → split
  K-9 ★split(맨 두께 셸) → disconnect czm(두께 셸 자식과 솔리드 사이에도 접착 요소 — 주 덱 두께 셸과 같게)
  (fillet → disconnect full 은 fillet 이 옮긴 절점 자리 탓에 test_chain_moved_nodes.py 가 본다)
  M-1 ★split → fillet(`_ORTHO` 뒤집힌 육면체 — 사면체가 A · D 를 받는다)
  M-2 ★split → fillet(`_H8TOH20` 뒤집힌 육면체 — rc 0 · 사면체가 *ELEMENT_SOLID_TET4TOTET10)
  각 칸 — 두 길 모두 rc 0 · 요소 같음 · EID 겹침 0 · 되읽기 info --strict rc 0.
  시작 판(3c451cd4)에서 빨강 23 항(그 판은 43 항 — 한 번에 rc 1 인 칸은 덧붙은 항이 돌지 않는다) → 고친 판 44/44.

usage: test_chain_added_elements.py <KooRemapper 바이너리>
"""
import collections
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
A_LINE, D_LINE = "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)
EXTRA = {"*ELEMENT_SOLID_ORTHO": 2, "*ELEMENT_SOLID_DOF": 1, "*ELEMENT_SOLID_ORTHO_DOF": 3}


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def deck(kind):
    """kind — plain(PID 1 육면체 둘) · ortho(PID 1 `_ORTHO` 육면체 둘) · tshell(PID 1 맨 두께 셸 둘) ·
    inv_ortho / inv_h20(PID 1 육면체 하나 + 뒤집힌 육면체 하나 — 옵션 변형)."""
    pts = [(x, y, z) for z in (0.0, 1.0) for y in (0.0, 1.0) for x in (0.0, 1.0, 2.0)]
    nid = {p: k + 1 for k, p in enumerate(pts)}
    def hexn(i, inv=False):
        b = [nid[(i, 0.0, 0.0)], nid[(i + 1, 0.0, 0.0)], nid[(i + 1, 1.0, 0.0)], nid[(i, 1.0, 0.0)]]
        t = [nid[(i, 0.0, 1.0)], nid[(i + 1, 0.0, 1.0)], nid[(i + 1, 1.0, 1.0)], nid[(i, 1.0, 1.0)]]
        return t + b if inv else b + t
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (nid[p], *p) for p in pts]
    sec = "*SECTION_SOLID"
    if kind == "plain":
        L += ["*ELEMENT_SOLID"] + ["%8d%8d" % (e, 1) + "".join("%8d" % v for v in hexn(e - 1)) for e in (1, 2)]
    elif kind == "tshell":
        L += ["*ELEMENT_TSHELL"] + ["%8d%8d" % (e, 1) + "".join("%8d" % v for v in hexn(e - 1)) for e in (1, 2)]
        sec = "*SECTION_TSHELL"
    elif kind == "tshell_solid":   # PID 1 맨 두께 셸(x 0 ~ 1) · PID 2 솔리드(x 1 ~ 2) — x = 1 면을 나눠 쓴다
        L += ["*ELEMENT_TSHELL", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in hexn(0)),
              "*ELEMENT_SOLID", "%8d%8d" % (2, 2) + "".join("%8d" % v for v in hexn(1))]
        L += ["*PART", "p2", "%10d%10d%10d" % (2, 2, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1)]
        sec = "*SECTION_TSHELL"
    elif kind == "ortho":
        L += ["*ELEMENT_SOLID_ORTHO"]
        for e in (1, 2):
            L += ["%8d%8d" % (e, 1), "".join("%8d" % v for v in hexn(e - 1)), A_LINE, D_LINE]
    elif kind == "inv_ortho":
        L += ["*ELEMENT_SOLID_ORTHO"]
        for e in (1, 2):
            L += ["%8d%8d" % (e, 1), "".join("%8d" % v for v in hexn(e - 1, inv=(e == 2))), A_LINE, D_LINE]
    elif kind == "inv_h20":
        L += ["*ELEMENT_SOLID_H8TOH20"]
        for e in (1, 2):
            L += ["%8d%8d" % (e, 1), "".join("%8d" % v for v in hexn(e - 1, inv=(e == 2)))]
    L += ["*PART", "p1", "%10d%10d%10d" % (1, 1, 1), sec, "%10d%10d" % (1, 1)]
    L += ["*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3), "*END", ""]
    return "\n".join(L)


def parse(text):
    """요소마다 (키워드, EID, PID, 절점, 덧카드 줄) · 절점 좌표."""
    xyz, elems, kw, buf = {}, [], None, []
    lines = [l.rstrip("\n") for l in text.split("\n")]
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("*"):
            kw = l.split()[0].upper()
            i += 1
            continue
        if not l.strip() or l.startswith("$"):
            i += 1
            continue
        if kw == "*NODE":
            xyz[int(l[:8])] = tuple(round(float(l[8 + 16 * k:24 + 16 * k]), 6) for k in range(3))
            i += 1
            continue
        if kw and kw.startswith("*ELEMENT_"):
            f = [l[k:k + 8].strip() for k in range(0, len(l), 8)]
            f = [x for x in f if x]
            if len(f) >= 3:                       # 한 줄 꼴(EID PID N1 …)
                eid, pid, nodes, nxt = int(f[0]), int(f[1]), [int(x) for x in f[2:]], i + 1
            else:                                 # 두 줄 꼴(EID PID / 절점)
                eid, pid = int(f[0]), int(f[1])
                nl = lines[i + 1]
                nodes, nxt = [int(nl[k:k + 8]) for k in range(0, len(nl.rstrip()), 8)], i + 2
            ex = EXTRA.get(kw, 0)
            elems.append((kw, eid, pid, nodes, tuple(lines[nxt:nxt + ex])))
            i = nxt + ex
            continue
        i += 1
    return xyz, elems


def signature(text):
    xyz, elems = parse(text)
    sig = collections.Counter()
    for kw, eid, pid, nodes, ex in elems:
        corners = tuple(sorted({xyz.get(n, ("?", n)) for n in nodes[:8] if n > 0}))
        sig[(kw, pid, corners, ex)] += 1
    eids = [e[1] for e in elems]
    return sig, len(eids) - len(set(eids)), elems


OPS = {
    "split": "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: x\n",
    "refine": "  - type: refine\n    target_pid: 1\n    ratio: 2\n",
    "dfull": "  - type: disconnect\n    mode: full\n    target_pid: 1\n",
    "fillet": "  - type: fillet\n    target_pid: 1\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n",
    "split_y": "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: y\n",
    "czm": "  - type: disconnect\n    mode: czm\n    target_pid: 0\n    failure_strain: 0.085\n",
}


def chain(binary, root, name, kind, a, b):
    d = os.path.join(root, name)
    os.makedirs(d)
    write(os.path.join(d, "m.k"), deck(kind))
    write(os.path.join(d, "x.yaml"), "base_model: m.k\noutput: x\noperations:\n" + OPS[a] + OPS[b])
    write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: a\noperations:\n" + OPS[a])
    write(os.path.join(d, "y.yaml"), "base_model: a.k\noutput: y\noperations:\n" + OPS[b])
    rx, ox = run(binary, d, "assemble", "x.yaml")
    ra, oa = run(binary, d, "assemble", "a.yaml")
    ry, oy = (run(binary, d, "assemble", "y.yaml") if ra == 0 else (ra, oa))
    tx = open(os.path.join(d, "x.k"), encoding="utf-8").read() if rx == 0 else ""
    ty = open(os.path.join(d, "y.k"), encoding="utf-8").read() if ry == 0 else ""
    sx, dupx, ex = signature(tx)
    sy, dupy, ey = signature(ty)
    sxx = (run(binary, d, "info", "x.k", "--strict") if rx == 0 else (1, ""))
    return dict(rx=rx, ox=ox, ry=ry, oy=oy, sx=sx, sy=sy, dupx=dupx, dupy=dupy, ex=ex, ey=ey, strict=sxx, tx=tx)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="chain_added_")
    try:
        cases = [("K-1", "plain", "split", "split"), ("K-2", "plain", "refine", "split"),
                 ("K-3", "plain", "split", "dfull"), ("K-4", "plain", "refine", "dfull"),
                 ("K-6", "ortho", "split", "split"),
                 ("K-7", "tshell", "split", "split"), ("K-8", "plain", "dfull", "split"),
                 ("K-9", "tshell_solid", "split", "czm"),
                 ("M-1", "inv_ortho", "split", "fillet"), ("M-2", "inv_h20", "split", "fillet")]
        for tag, kind, a, b in cases:
            r = chain(binary, root, tag, kind, a, b)
            label = "%s %s → %s(%s)" % (tag, a, b, kind)
            check(label + " 한 번에 · 두 걸음 rc 0", r["rx"] == 0 and r["ry"] == 0, (r["ox"][-300:], r["oy"][-300:]))
            check(label + " ★요소 같음(키워드 · PID · 코너 자리 · 덧카드)", r["rx"] == 0 and r["sx"] == r["sy"] and sum(r["sx"].values()) > 0,
                  (sorted(r["sx"].items())[:3], sorted(r["sy"].items())[:3], sum(r["sx"].values()), sum(r["sy"].values())))
            check(label + " ★EID 겹침 0", r["rx"] == 0 and r["dupx"] == 0, r["dupx"])
            check(label + " 되읽기 info --strict rc 0", r["strict"][0] == 0, r["strict"][1][-300:])
            if tag == "K-6" and r["rx"] == 0:
                kws = collections.Counter(e[0] for e in r["ex"] if e[2] == 1)
                check("K-6 ★PID 1 요소 8 이 모두 *ELEMENT_SOLID_ORTHO · A · D 원문", kws == {"*ELEMENT_SOLID_ORTHO": 8} and
                      all(e[4] == (A_LINE, D_LINE) for e in r["ex"] if e[2] == 1), kws)
            if tag == "K-7" and r["rx"] == 0:
                kws = collections.Counter(e[0] for e in r["ex"] if e[2] == 1)
                check("K-7 ★PID 1 요소 8 이 모두 *ELEMENT_TSHELL", kws == {"*ELEMENT_TSHELL": 8}, kws)
            if tag == "M-1" and r["rx"] == 0:
                tets = [e for e in r["ex"] if e[2] == 1 and len({n for n in e[3][:8] if n > 0}) == 4]
                check("M-1 ★사면체 자식이 모두 *ELEMENT_SOLID_ORTHO · A · D 원문", tets and all(e[0] == "*ELEMENT_SOLID_ORTHO" and e[4] == (A_LINE, D_LINE) for e in tets),
                      [(e[0], e[4]) for e in tets][:3])
            if tag == "M-2" and r["rx"] == 0:
                tets = [e for e in r["ex"] if len({n for n in e[3][:8] if n > 0}) == 4]
                check("M-2 ★사면체 자식이 모두 *ELEMENT_SOLID_TET4TOTET10", tets and all(e[0] == "*ELEMENT_SOLID_TET4TOTET10" for e in tets),
                      [e[0] for e in tets][:3])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:600])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
