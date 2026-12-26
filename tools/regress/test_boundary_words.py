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
  4. `dof` 없이 `dofx` … `dofrz` 만 적으면 적은 칸만 고정한다(`dof: custom` 과 같은 덱 · 예전엔 칸을 버리고 여섯을 모두 고정했다). 아무것도 안 적으면 예전
     그대로 여섯. 낱말과 칸을 같이 적어 어긋나면 낱말을 따르고 [WARN] 한 줄 · 고정하는 자유도가 하나도 없어도 [WARN].
  5. 단독 rbe · boundary 는 목록이 비면 rc 1(load 와 같다) · 파트 이름이 없거나 set_id · 방향이 빠지면 `[ERROR]` 줄이 까닭을 말한다(예전엔 빈 줄이었다).
     ★assemble 의 load · boundary · rbe · contact 도 목록이 비면 rc 1 이다(2026-12-26 · 예전엔 아무것도 하지 않은 덱을 rc 0 으로 냈다).
  6. ★`dofx` … `dofrz` 의 값은 1(고정)과 0 뿐이다 — 5 · -1 · 2 는 rc 1 · 산출 없음 · 항목과 칸을 말한다(2026-12-26 · 예전엔 그 수를 `*BOUNDARY_SPC_SET` 의
     칸에 그대로 썼다 · rc 0).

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

            def spc(it):
                rc, log = go("boundary", [it], chain)
                text = open(out, errors="replace").read() if rc == 0 and os.path.exists(out) else ""
                got = cards(out, "*BOUNDARY_SPC_SET") if text else []
                return rc, "".join(got[0][k:k + 10].strip() or "0" for k in range(20, 80, 10)) if len(got) == 1 else None, [l for l in log.splitlines() if "[WARN]" in l], text, log

            bad = []
            for cells, want in (({"dofx": 1}, "100000"), ({"dofz": 1, "dofrx": 1}, "001100"), ({"dofx": 1, "dofy": 1, "dofz": 1, "dofrx": 0}, "111000"), ({"dofry": 1}, "000010"), ({"dofrz": 1}, "000001")):
                for sel in ({}, {"select": "all"}):
                    rc, flags, warn, text, log = spc(dict(face, **cells, **sel))
                    if (rc, flags) != (0, want) or warn or text != spc(dict(face, dof="custom", **cells, **sel))[3]:
                        bad.append((cells, rc, flags, want, warn, log[-200:]))
            check("★%s boundary — dof 없이 칸만 적으면 적은 칸만 고정한다(dof: custom 과 같은 덱 · 경고 없음)" % how, not bad, bad)
            rc, flags, warn, _, log = spc(face)
            check("%s boundary — dof 도 칸도 없으면 예전 그대로 여섯(경고 없음)" % how, (rc, flags, warn) == (0, "111111", []), (rc, flags, log[-300:]))
            bad = []
            for w, cells, flags0, named in (("xyz", {"dofrx": 1}, "111000", ["dofrx: 1"]), ("x", {"dofx": 0, "dofy": 1, "dofz": 0}, "100000", ["dofx: 0", "dofy: 1"]), ("all", {"dofz": 0}, "111111", ["dofz: 0"])):
                rc, flags, warn, _, log = spc(dict(face, dof=w, **cells))
                if (rc, flags) != (0, flags0) or len(warn) != 1 or "dof: %s" % w not in warn[0] or "custom" not in warn[0] or any(n not in warn[0] for n in named) or \
                        any("%s: %s" % kv in warn[0] for kv in cells.items() if "%s: %s" % kv not in named):
                    bad.append((w, cells, rc, flags, warn, log[-300:]))
            check("★%s boundary — 낱말과 칸이 어긋나면 낱말을 따르고 [WARN] 한 줄(버린 칸만 댄다)" % how, not bad, bad)
            rc, flags, warn, _, log = spc(dict(face, dof="xy", dofx=1, dofy=1, dofrz=0))
            check("%s boundary — 낱말과 같은 뜻의 칸은 경고하지 않는다" % how, (rc, flags, warn) == (0, "110000", []), (rc, flags, warn))
            for what, it in (("dofx: 0 만", {"dofx": 0}), ("custom 만", {"dof": "custom"})):
                rc, flags, warn, _, log = spc(dict(face, **it))
                check("★%s boundary — 고정하는 자유도가 없으면(%s) [WARN]" % (how, what), (rc, flags) == (0, "000000") and len(warn) == 1 and "boundaries[0]" in warn[0], (rc, flags, warn, log[-300:]))

            bad = []
            for k in ("dofx", "dofy", "dofz", "dofrx", "dofry", "dofrz"):
                for v in (5, -1, 2):
                    for items in ([dict(face, **{k: v})], [dict(face, dof="xyz"), dict(face, dof="custom", **{"dofx": 1, k: v})], [dict(face, dof="all", **{k: v})]):
                        rc, log = go("boundary", items, chain)
                        err = [l for l in log.splitlines() if "[ERROR]" in l]
                        if rc != 1 or os.path.exists(out) or len(err) != 1 or "boundaries[%d]" % (len(items) - 1) not in err[0] or "%s: %d" % (k, v) not in err[0] or "1(고정)" not in err[0]:
                            bad.append((k, v, len(items), rc, err))
            check("★%s boundary — 칸의 값 5 · -1 · 2 는 rc 1 · 산출 없음 · 항목과 칸을 말한다(칸 여섯)" % how, not bad, bad[:4])

            for op, it, says in (("boundary", {"part": "nope", "direction": "[0, 0, 1]"}, ["boundaries[1]", "nope"]), ("boundary", {"direction": "[0, 0, 1]"}, ["boundaries[1]", "part"]),
                                 ("boundary", {"part": 1, "select": "set"}, ["boundaries[1]", "set_id"]), ("rbe", {"part": "nope", "direction": "[0, 0, 1]"}, ["constraints[1]", "nope"]),
                                 ("rbe", {"part": 1, "select": "direction"}, ["constraints[1]", "direction"])):
                rc, log = go(op, [face, it], chain)
                err = " ".join(l for l in log.splitlines() if "[ERROR]" in l)
                check("★%s %s — %s: [ERROR] 줄이 까닭을 말한다" % (how, op, " · ".join("%s=%s" % kv for kv in it.items())),
                      rc == 1 and not os.path.exists(out) and op + ":" in err and all(s in err for s in says) and "출력 파일을 쓰지 않았습니다" in err, (rc, log[-300:]))
        for op, key in TOP.items():
            for what, body in (("목록 키가 없음", ""), ("빈 목록", key + ":\n")):
                if os.path.exists(out):
                    os.remove(out)
                with open(os.path.join(d, "c.yaml"), "w") as f:
                    f.write("model: m.k\noutput: o.k\n" + body)
                r = subprocess.run([b, op, "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=60)
                err = " ".join(l for l in (r.stdout + r.stderr).splitlines() if "[ERROR]" in l)
                check("★단독 %s — %s 이면 rc 1 · 산출 없음(load 와 같은 글)" % (op, what), r.returncode == 1 and not os.path.exists(out) and "[%s] '%s' list is empty" % (op, key) in err, (r.returncode, err))
        for op, key in dict(TOP, load="loads", contact="actions").items():
            for what, body in (("목록 키가 없음", ""), ("빈 목록", "    %s:\n" % key), ("빈 목록 []", "    %s: []\n" % key)):
                if os.path.exists(out):
                    os.remove(out)
                with open(os.path.join(d, "c.yaml"), "w") as f:
                    f.write("base_model: m.k\noutput: o.k\noperations:\n  - type: %s\n%s" % (op, body))
                r = subprocess.run([b, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=60)
                err = [l for l in (r.stdout + r.stderr).splitlines() if "[ERROR]" in l]
                check("★assemble 의 %s — %s 이면 rc 1 · 산출 없음 · 까닭이 [ERROR] 줄에" % (op, what),
                      r.returncode == 1 and not os.path.exists(out) and len(err) == 1 and "[%s] '%s' list is empty" % (op, key) in err[0], (r.returncode, err))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 · 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
