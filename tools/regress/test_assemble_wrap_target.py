#!/usr/bin/env python3
# assemble 의 type: wrap 이 target_pid · target_pids(층 목록 · 블록 목록)를 읽는지 보는 회귀 시험(δ8a M13)
"""assemble wrap 의 대상 파트(δ8a M13 · 2026-12-12).

왜 이 시험이 있나.

  assemble 설정 읽기는 target_pid · target_pids 를 공통 갈래(readOpPidValue)에서 먼저 읽는데, 그 함수에 wrap 이 없었다 — wrap 갈래의
  target_pid 읽기는 닿지 않는 코드였다. 그래서 설명서 §39 의 예제(「- type: wrap / target_pid: 1 / …」)도 늘 「wrap: no target PIDs specified」
  rc 1 이었다(단독 wrap 은 제 읽기로 돌았다). 이제 층 목록(안 → 밖) 그대로 읽는다.

덱 — PID 1 · 2 육면체 판(z 0 ~ 1 · 1 ~ 2 · 각 3 × 3) · PID 3 사각 셸 판. 감는 축은 요소의 모서리(1, 1)를
지난다 — 요소의 안을 지나가면 그 요소에는 응력을 적지 않는다(2026-12-28 · test_wrap_axis_inside.py).

무엇을 보나.
  W-1 ★target_pid: 1 — rc 0 · PID 1 요소 아홉의 초기 응력
  W-2 ★target_pid: [1, 2] — rc 0 · 요소 열여덟
  W-3 ★target_pids: [1, 2] — W-2 와 같은 초기 응력
  W-4 ★블록 목록(target_pid: 아래 「- 1」 「- 2」) — W-2 와 같다
  W-5 ★단독 wrap(target_pid: [1, 2]) 의 초기 응력 = W-2
  W-6 target_pid: all — rc 1 「wrap: no target PIDs specified」(층 목록이 아니다 · 그대로)
  W-7 ★axis 의 모르는 낱말 — rc 1 · 산출 없음 · 받는 낱말(단독 · assemble · 2026-12-23 — 예전엔 x · y 가 아니면 모두 z 로 돌았다 · rc 0)
  W-8 ★axis: X · Y · Z — 소문자와 같은 응력(예전엔 X · Y 도 z 로 돌았다) · 안 적으면 z
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_assemble_wrap_target.py <KooRemapper 바이너리>
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("moved", os.path.join(HERE, "test_chain_moved_nodes.py"))
MV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MV)


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def stresses(d, stem):
    """<stem>.k 와 그 *INCLUDE(dynain)에서 *INITIAL_STRESS_SOLID 의 요소 번호 · 응력 줄."""
    out, texts = {}, []
    p = os.path.join(d, stem + ".k")
    if not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8").read()
    texts.append(t)
    lines = t.split("\n")
    for i, l in enumerate(lines):
        if l.upper().startswith("*INCLUDE"):
            f = os.path.join(d, lines[i + 1].strip())
            if os.path.exists(f):
                texts.append(open(f, encoding="utf-8").read())
    for tx in texts:
        kw, cur = None, None
        for l in tx.split("\n"):
            if l.startswith("*"):
                kw = l.split()[0].upper()
                cur = None
                continue
            if kw != "*INITIAL_STRESS_SOLID" or not l.strip() or l.startswith("$"):
                continue
            f = l.split()
            if cur is None:
                cur = int(f[0])
                out[cur] = []
            else:
                out[cur].append(" ".join(f))
                if len(out[cur]) >= 1:
                    cur = None
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="wrap_tgt_")
    try:
        with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
            f.write(MV.deck())
        TAIL = "    axis: z\n    center: [1.0, 1.0]\n    tension: 100.0\n"
        HDR = "base_model: m.k\noutput: %s\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n  - type: wrap\n"
        cases = {"w1": "    target_pid: 1\n", "w2": "    target_pid: [1, 2]\n", "w3": "    target_pids: [1, 2]\n",
                 "w4": "    target_pid:\n      - 1\n      - 2\n", "w6": "    target_pid: all\n"}
        res = {}
        for k, v in cases.items():
            with open(os.path.join(d, k + ".yaml"), "w", newline="\n") as f:
                f.write(HDR % k + v + TAIL)
            res[k] = run(binary, d, "assemble", k + ".yaml") + (stresses(d, k),)
        rc, out, s1 = res["w1"]
        check("W-1 ★target_pid: 1 — rc 0 · PID 1 요소 아홉의 초기 응력", rc == 0 and s1 is not None and sorted(s1) == list(range(1, 10)), (rc, out[-400:], s1 and sorted(s1)))
        rc, out, s2 = res["w2"]
        check("W-2 ★target_pid: [1, 2] — rc 0 · 요소 열여덟", rc == 0 and s2 is not None and sorted(s2) == list(range(1, 19)), (rc, out[-400:], s2 and sorted(s2)))
        check("W-3 ★target_pids: [1, 2] — W-2 와 같다", res["w3"][0] == 0 and res["w3"][2] == s2 and s2, (res["w3"][0], res["w3"][1][-300:]))
        check("W-4 ★블록 목록 — W-2 와 같다", res["w4"][0] == 0 and res["w4"][2] == s2 and s2, (res["w4"][0], res["w4"][1][-300:]))
        with open(os.path.join(d, "sw.yaml"), "w", newline="\n") as f:
            f.write("model: m.k\noutput: sw\ntarget_pid: [1, 2]\naxis: z\ncenter: [1.0, 1.0]\ntension: 100.0\nmaterial:\n  E: 210000.0\n  nu: 0.3\n")
        rc, out = run(binary, d, "wrap", "sw.yaml")
        check("W-5 ★단독 wrap 의 초기 응력 = assemble(W-2)", rc == 0 and stresses(d, "sw") == s2 and s2, (rc, out[-300:]))
        rc, out, _ = res["w6"]
        check("W-6 target_pid: all — rc 1(층 목록이 아니다)", rc == 1 and "wrap: no target PIDs specified" in out, (rc, out[-300:]))

        def axis(word, alone):
            for f in ("ax.k", "ax.dynain"):
                if os.path.exists(os.path.join(d, f)):
                    os.remove(os.path.join(d, f))
            a = "" if word is None else "axis: %s\n" % word
            with open(os.path.join(d, "ax.yaml"), "w", newline="\n") as f:
                f.write("model: m.k\noutput: ax\ntarget_pid: [1, 2]\n" + a + "tension: 100.0\nmaterial:\n  E: 210000.0\n  nu: 0.3\n" if alone else
                        HDR % "ax" + "    target_pid: [1, 2]\n" + ("    " + a if a else "") + "    tension: 100.0\n")
            rc, out = run(binary, d, *(("wrap", "ax.yaml") if alone else ("assemble", "ax.yaml")))
            return rc, out, stresses(d, "ax")

        for alone in (True, False):
            how, bad = "단독" if alone else "assemble", []
            for w in ("quux", "xy", "+z", "1", "\"\""):
                rc, out, s = axis(w, alone)
                if rc != 1 or s is not None or "allowed: x, y, z" not in " ".join(l for l in out.splitlines() if "[ERROR]" in l):
                    bad.append((w, rc, s is not None, out[-200:]))
            check("W-7 ★%s — axis 의 모르는 낱말은 rc 1 · 산출 없음 · 받는 낱말" % how, not bad, bad)
            low = {w: axis(w, alone) for w in "xyz"}
            check("W-8 ★%s — axis: X · Y · Z 는 소문자와 같은 응력이고 셋이 서로 다르다" % how,
                  all(r[0] == 0 and r[2] for r in low.values()) and low["x"][2] != low["z"][2] != low["y"][2] != low["x"][2] and
                  all(axis(w.upper(), alone)[2] == low[w][2] for w in "xyz") and axis(None, alone)[2] == low["z"][2], [(w, r[0], r[1][-150:]) for w, r in low.items()])
    finally:
        shutil.rmtree(d, ignore_errors=True)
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
