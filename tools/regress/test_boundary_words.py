#!/usr/bin/env python3
# boundary 의 dof · rbe 의 type 이 모르는 낱말을 기본값으로 돌리지 않고 멈추는지 재는 회귀 시험
"""**낱말 칸 — 모르는 낱말은 종료 코드 1** (15차 검토 A8 · 2026-12-23).

왜 이 시험이 있나.

  `boundary` 의 `dof:` 에 모르는 낱말(`zx` · `xyzz` · `rxryrz` · `111` · `fixed` …)을 적으면 여섯 자유도를 모두 고정한 덱을 rc 0 · 경고 없이 냈다.
  z 와 x 만 고정하려던 덱이 y 와 회전까지 묶인다. `rbe` 의 `type:` 도 `rbe3` 이 아니면 모두 rbe2(강체)로 돌았다 — `RBE3` 이나 오타가 하중을 나누는
  묶음 대신 강체 묶음이 된다.

재는 것(손으로 적은 표가 신탁이다).
  1. 받는 낱말은 저마다 그 자유도만 1 — x · y · z 의 글자 모음은 차례와 상관없이 같은 뜻이다(`zx` = `xz` · `zyx` = `xyz`). 대소문자도 그대로 받는다.
  2. 받지 않는 낱말은 rc 1 · 산출 없음 · 받는 낱말 목록을 말한다 — 단독과 assemble 이 같고, 목록의 둘째 항목에 있어도 그렇다.
  3. rbe 의 `type` 은 rbe2 · rbe3 둘뿐이다.

usage: test_boundary_words.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]

GOOD = {"all": "111111", "ALL": "111111", "xyz": "111000", "zyx": "111000", "yzx": "111000", "XZY": "111000", "x": "100000", "y": "010000", "z": "001000",
        "xy": "110000", "yx": "110000", "xz": "101000", "zx": "101000", "Zx": "101000", "yz": "011000", "zy": "011000",
        "rx": "000100", "ry": "000010", "RZ": "000001", "custom": "010001"}
BAD = ["xyzz", "xx", "rxryrz", "xrx", "xr", "111", "123", "fixed", "xy z", "none", "x,y"]
TOP = {"boundary": "boundaries", "rbe": "rbe"}


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck():
    o = ["*KEYWORD", "*NODE"]
    o += ["%8d%16.6f%16.6f%16.6f" % (1 + i + 2 * j + 4 * k, i, j, k) for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    o += ["*ELEMENT_SOLID", "".join("%8d" % x for x in (1, 1, 1, 2, 4, 3, 5, 6, 8, 7)), "*PART", "box", "%10d%10d%10d" % (1, 1, 1),
          "*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85e-9", "2.1e5", "0.3"), "*END"]
    return "\n".join(o) + "\n"


def cards(path, kw):
    """그 키워드의 자료 줄(주석 뺌)"""
    out, on = [], False
    for l in open(path):
        if l[:1] == "*":
            on = l.split()[0] == kw
        elif on and l[:1] != "$":
            out.append(l.rstrip("\n"))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="bcword_")
    out = os.path.join(d, "o.k")
    with open(os.path.join(d, "m.k"), "w") as f:
        f.write(deck())

    def go(op, items, chain):
        """항목(키: 값의 사전) 여럿을 한 번에 — (rc, 글)"""
        if os.path.exists(out):
            os.remove(out)
        pad = "      " if chain else "  "
        body = "".join(pad + "- " + ("\n" + pad + "  ").join("%s: %s" % kv for kv in it.items()) + "\n" for it in items)
        if chain:
            y = "base_model: m.k\noutput: o.k\noperations:\n  - type: %s\n    %s:\n%s" % (op, TOP[op], body)
        else:
            y = "model: m.k\noutput: o.k\n%s:\n%s" % (TOP[op], body)
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write(y)
        r = subprocess.run([b, "assemble" if chain else op, "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=60)
        return r.returncode, r.stdout + r.stderr

    try:
        for chain in (False, True):
            how = "assemble" if chain else "단독"
            face = {"part": 1, "direction": "[0, 0, 1]"}
            bad = []
            for w, want in GOOD.items():
                rc, log = go("boundary", [dict(face, dof=w, **({"dofy": 1, "dofrz": 1} if w == "custom" else {}))], chain)
                got = cards(out, "*BOUNDARY_SPC_SET") if rc == 0 and os.path.exists(out) else []
                flags = "".join(got[0][k:k + 10].strip() or "0" for k in range(20, 80, 10)) if len(got) == 1 else None
                if flags != want:
                    bad.append((w, rc, flags, want, log[-160:]))
            check("%s boundary — 받는 dof 낱말 %d 가지는 저마다 그 자유도만 고정한다(글자 차례 · 대소문자와 상관없이)" % (how, len(GOOD)), not bad, bad)
            bad = []
            for w in BAD:
                for items in ([dict(face, dof=w)], [dict(face, dof="z"), dict(face, dof=w)], [{"part": 1, "select": "all", "dof": w}]):
                    rc, log = go("boundary", items, chain)
                    if rc != 1 or os.path.exists(out) or "dof '%s'" % w not in log or "xyz" not in log or "custom" not in log:
                        bad.append((w, len(items), rc, os.path.exists(out), log[-200:]))
            check("%s boundary — 받지 않는 dof 낱말 %d 가지는 rc 1 · 산출 없음 · 받는 낱말 목록을 말한다" % (how, len(BAD)), not bad, bad)

            card = {"rbe2": "*CONSTRAINED_NODAL_RIGID_BODY_TITLE", "rbe3": "*CONSTRAINED_INTERPOLATION"}
            bad = []
            for w, kw in card.items():
                rc, log = go("rbe", [dict(face, type=w)], chain)
                if rc != 0 or not cards(out, kw):
                    bad.append((w, rc, log[-200:]))
            check("%s rbe — type 의 두 낱말은 저마다 제 카드를 낸다" % how, not bad, bad)
            bad = []
            for w in ("RBE3", "rbe", "spider", "rbe-3"):
                rc, log = go("rbe", [dict(face, type=w)], chain)
                if rc != 1 or os.path.exists(out) or "type '%s'" % w not in log or "rbe2, rbe3" not in log:
                    bad.append((w, rc, os.path.exists(out), log[-200:]))
            check("%s rbe — 받지 않는 type 낱말은 rc 1 · 산출 없음 · 받는 낱말을 말한다" % how, not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
