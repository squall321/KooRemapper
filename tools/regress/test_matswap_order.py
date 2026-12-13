#!/usr/bin/env python3
# matswap 이 번들 섹션의 ELFORM 차수와 파트 요소의 차수가 다르면 rc 1 로 멈추는지 보는 회귀 시험(사용자 결정 F5-1 (가) · δ8a M14)
"""matswap 과 번들 섹션의 차수(δ8a M14 · 2026-12-12 · 사용자 결정 F5-1 (가)).

왜 이 시험이 있나.

  matswap 은 파트의 재질 · 모래시계 · 섹션을 번들의 것으로 통째로 바꾼다. 번들 섹션의 ELFORM 차수가 파트 요소의 차수와 다르면(2차 요소가 든 파트에
  1차 ELFORM · 1차 요소만 든 파트에 2차 ELFORM) 요소 카드가 새 섹션과 어긋난 덱을 rc 0 으로 냈다 — 20 절점 육면체 파트에 ELFORM 13 번들은 되읽기
  strict rc 1(정의 안 된 참조 · 음의 야코비안), 8 절점 육면체 파트에 ELFORM 23 번들은 「기하를 믿을 수 없는 2차 솔리드」. 결정 — 그런 파트가 있으면
  rc 1 「파트 P 는 20 절점 육면체 N 개 — 번들 섹션의 ELFORM 13 은 1차 공식이다 — 먼저 elform 으로 차수를 맞추거나 그 차수의 섹션이 든 번들을
  쓰십시오」 를 말하고 쓰지 않는다. 차수가 같으면 예전처럼 통째로 바꾼다.

덱 — examples/matswap/two_cubes.k(육면체 둘 · PID 1 · 2) · 그 PID 1 을 hex20 으로 올린 h20.k. 번들 — examples/matswap/rubber.k(섹션 ELFORM 13) ·
그 ELFORM 만 23 으로 고친 rubber23.k · 셸 번들(ELFORM 2). 진입 셋 — 단독 YAML(swaps) · assemble(- type: matswap) · 옛 자리 인자 꼴.

무엇을 보나(forks5 F5-1 의 c1 ~ c4 표 그대로).
  M-1 c1 8 절점 육면체 + ELFORM 13 — 진입 셋 모두 rc 0 · 되읽기 strict rc 0
  M-2 ★c2 20 절점 육면체 + ELFORM 13 — 진입 셋 모두 rc 1 · 「파트(PID 1)는 20 절점 육면체 1 개 — 번들 섹션의 ELFORM(13)은 1차 공식이다」 · 산출 없음
  M-3 ★c3 8 절점 육면체 + ELFORM 23 — 진입 셋 모두 rc 1 · 「파트(PID 1)는 8 절점 육면체 1 개 — … ELFORM(23)은 2차 공식이다」
  M-4 c4 20 절점 육면체 + ELFORM 23 — 진입 셋 모두 rc 0 · strict rc 0
  M-5 ★assemble 의 hex20(PID 1) → matswap(ELFORM 13) — 한 번에도 rc 1(같은 실행의 앞 op 이 올린 차수를 센다 · 두 걸음 c2 와 같다)
  M-6 ★swap_all(PID 1 은 20 절점 · PID 2 는 8 절점) + ELFORM 13 — rc 1 · PID 1 만 말한다
  M-7 mid 로 고르면(섹션을 두는 꼴) 20 절점 파트에 ELFORM 13 번들도 rc 0
  M-8 ★셸 — 8 절점 사각 셸 파트(quad8)에 셸 번들(ELFORM 2) rc 1 · 4 절점 사각 셸 파트에는 rc 0
  M-9 저장소 예제 01 ~ 04 — rc 0 · 산출이 예제 산출과 바이트 같다
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_matswap_order.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "matswap"))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def par(name, v):
    return "%-10s%10d" % ("I " + name, v)


SHELL_BUNDLE = "\n".join([
    "*PARAMETER", par("MID1", 1) + par("SECID1", 1), par("PID1", 1),
    "*MAT_ELASTIC_TITLE", "Shell_Mat", "%10s%10s%10s%10s" % ("&MID1", "7.85E-09", "210000", "0.3"),
    "*SECTION_SHELL_TITLE", "Shell_Sec", "%10s%10d%10.3f%10d" % ("&SECID1", 2, 1.0, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
    "*PART", "Shell_Part", "%10s%10s%10s" % ("&PID1", "&SECID1", "&MID1"),
    "*END", ""])


def shell_deck():
    L = ["*KEYWORD", "*NODE"]
    for k, (x, y) in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        L.append("%8d%16.6f%16.6f%16.6f" % (k + 1, x, y, 0.0))
    L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), "*PART", "plate", "%10d%10d%10d" % (1, 1, 1),
          "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
          "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END", ""]
    return "\n".join(L)


def three_ways(binary, d, model, bundle, tag, pid=1):
    """단독 YAML · assemble · 옛 자리 인자 — (rc, 글, 산출 글)."""
    out = []
    write(os.path.join(d, tag + "_y.yaml"), "model: %s\noutput: %s_y.k\nswaps:\n  - bundle: %s\n    pid: %d\n" % (model, tag, bundle, pid))
    write(os.path.join(d, tag + "_a.yaml"), "base_model: %s\noutput: %s_a\noperations:\n  - type: matswap\n    bundle: %s\n    pid: %d\n" % (model, tag, bundle, pid))
    for kind, args, o in (("yaml", ["matswap", tag + "_y.yaml"], tag + "_y.k"), ("assemble", ["assemble", tag + "_a.yaml"], tag + "_a.k"),
                          ("legacy", ["matswap", model, bundle, str(pid), tag + "_l.k"], tag + "_l.k")):
        p = os.path.join(d, o)
        if os.path.exists(p):
            os.remove(p)
        rc, txt = run(binary, d, *args)
        out.append((kind, rc, txt, open(p, encoding="utf-8").read() if rc == 0 and os.path.exists(p) else "", o))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="matswap_order_")
    try:
        for f in ("two_cubes.k", "rubber.k"):
            shutil.copy(os.path.join(EX, f), os.path.join(d, f))
        rub = open(os.path.join(d, "rubber.k"), encoding="utf-8").read()
        assert "   &SECID1        13" in rub
        write(os.path.join(d, "rubber23.k"), rub.replace("   &SECID1        13", "   &SECID1        23"))
        write(os.path.join(d, "h20.yaml"), "base_model: two_cubes.k\noutput: h20\noperations:\n  - type: hex20\n    target_pid: 1\n")
        rc, txt = run(binary, d, "assemble", "h20.yaml")
        assert rc == 0, txt[-300:]

        def strict_ok(rows):
            bad = []
            for kind, rc, txt, body, o in rows:
                r2, t2 = run(binary, d, "info", o, "--strict")
                if r2 != 0:
                    bad.append((kind, t2[-200:]))
            return bad

        tail = " — 먼저 elform 으로 차수를 맞추거나 그 차수의 섹션이 든 번들을 쓰십시오(사용자 결정 F5-1)"
        rows = three_ways(binary, d, "two_cubes.k", "rubber.k", "c1")
        check("M-1 c1 8 절점 육면체 + ELFORM 13 — 진입 셋 rc 0 · strict rc 0", all(r[1] == 0 for r in rows) and not strict_ok(rows),
              [(r[0], r[1], r[2][-200:]) for r in rows])
        rows = three_ways(binary, d, "h20.k", "rubber.k", "c2")
        want = "파트(PID 1)는 20 절점 육면체 1 개 — 번들 섹션의 ELFORM(13)은 1차 공식이다" + tail
        check("M-2 ★c2 20 절점 육면체 + ELFORM 13 — 진입 셋 rc 1 · 글 · 산출 없음",
              all(r[1] == 1 and want in r[2] and not os.path.exists(os.path.join(d, r[4])) for r in rows), [(r[0], r[1], r[2][-300:]) for r in rows])
        rows = three_ways(binary, d, "two_cubes.k", "rubber23.k", "c3")
        want = "파트(PID 1)는 8 절점 육면체 1 개 — 번들 섹션의 ELFORM(23)은 2차 공식이다" + tail
        check("M-3 ★c3 8 절점 육면체 + ELFORM 23 — 진입 셋 rc 1 · 글", all(r[1] == 1 and want in r[2] for r in rows), [(r[0], r[1], r[2][-300:]) for r in rows])
        rows = three_ways(binary, d, "h20.k", "rubber23.k", "c4")
        check("M-4 c4 20 절점 육면체 + ELFORM 23 — 진입 셋 rc 0 · strict rc 0", all(r[1] == 0 for r in rows) and not strict_ok(rows),
              [(r[0], r[1], r[2][-200:]) for r in rows] + strict_ok(rows))

        write(os.path.join(d, "m5.yaml"), "base_model: two_cubes.k\noutput: m5\noperations:\n  - type: hex20\n    target_pid: 1\n"
              "  - type: matswap\n    bundle: rubber.k\n    pid: 1\n")
        rc, txt = run(binary, d, "assemble", "m5.yaml")
        check("M-5 ★assemble hex20 → matswap(ELFORM 13) — 한 번에도 rc 1(두 걸음 c2 와 같다)",
              rc == 1 and "파트(PID 1)는 20 절점 육면체 1 개 — 번들 섹션의 ELFORM(13)은 1차 공식이다" in txt, (rc, txt[-300:]))
        write(os.path.join(d, "m6.yaml"), "model: h20.k\noutput: m6.k\nswaps:\n  - bundle: rubber.k\n    swap_all: true\n")
        rc, txt = run(binary, d, "matswap", "m6.yaml")
        check("M-6 ★swap_all(PID 1 20 절점 · PID 2 8 절점) + ELFORM 13 — rc 1 · PID 1 만",
              rc == 1 and "matswap: 파트(PID 1)는 20 절점 육면체 1 개 — 번들" in txt and "PID 2)는" not in txt, (rc, txt[-300:]))
        write(os.path.join(d, "m7.yaml"), "model: h20.k\noutput: m7.k\nswaps:\n  - bundle: rubber.k\n    mid: 1\n")
        rc, txt = run(binary, d, "matswap", "m7.yaml")
        check("M-7 mid 로 고르면(섹션을 둔다) 20 절점 파트에 ELFORM 13 번들도 rc 0", rc == 0, (rc, txt[-300:]))

        write(os.path.join(d, "s.k"), shell_deck())
        write(os.path.join(d, "shell2.k"), SHELL_BUNDLE)
        write(os.path.join(d, "q8.yaml"), "base_model: s.k\noutput: q8\noperations:\n  - type: quad8\n    target_pid: 1\n")
        rc, txt = run(binary, d, "assemble", "q8.yaml")
        assert rc == 0, txt[-300:]
        r2 = three_ways(binary, d, "q8.k", "shell2.k", "s2")
        r1 = three_ways(binary, d, "s.k", "shell2.k", "s1")
        check("M-8 ★셸 — 8 절점 사각 셸 파트에 셸 번들(ELFORM 2) rc 1 · 4 절점 셸 파트에는 rc 0",
              all(r[1] == 1 and "파트(PID 1)는 8 절점 사각 셸 1 개 — 번들 섹션의 ELFORM(2)은 1차 공식이다" in r[2] for r in r2) and all(r[1] == 0 for r in r1),
              [(r[0], r[1], r[2][-200:]) for r in r2 + r1])

        bad = []
        for y, o in (("01_single_pid.yaml", "01_single_result.k"), ("02_multiple_pids.yaml", "02_multiple_result.k"),
                     ("03_swap_all.yaml", "03_swapall_result.k"), ("04_assemble_integration.yaml", "04_assemble_result.k")):
            e = os.path.join(d, "ex")
            shutil.rmtree(e, ignore_errors=True)
            os.makedirs(e)
            for f in ("two_cubes.k", "rubber.k", y):
                shutil.copy(os.path.join(EX, f), os.path.join(e, f))
            cmd = "assemble" if "04_" in y else "matswap"
            rc, txt = run(binary, e, cmd, y)
            got = open(os.path.join(e, o), "rb").read() if rc == 0 and os.path.exists(os.path.join(e, o)) else b""
            if rc != 0 or got != open(os.path.join(EX, o), "rb").read():
                bad.append((y, rc, txt[-200:]))
        check("M-9 저장소 예제 01 ~ 04 — rc 0 · 예제 산출과 바이트 같다", not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:700])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
