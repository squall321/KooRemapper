#!/usr/bin/env python3
# stabilize 가 터미널이 아닌 표준 입력에서 답을 기다리지 않고 기본값으로 가는지 잰다
"""**stabilize 의 물음** (2026-12-23).

왜 이 시험이 있나 — 11 · 12 단계(와 erode:)는 ERODE 를 넣기 전에 「Apply ERODE? [y/N]」 를 묻는다. 표준 입력이 열려만 있고 아무도 답하지 않는 파이프면
끝없이 기다렸다. 터미널이 아니면 묻지 않고 기본값 N(ERODE 만 뺀다)으로 가고 어떻게 넣는지 말한다. 터미널에서는 예전처럼 묻는다. `erode: 0`(끄기)은
지우는 것이 아니라 묻지 않고 쓴다 — 전엔 이것도 물어, 터미널이 아니면 덱의 ERODE 가 켜진 채 남았다. 이 프로그램에서 표준
입력을 읽는 곳이 여기 하나뿐인 것도 소스로 본다(새 물음이 생기면 같은 판정을 지나게).

usage: test_stabilize_no_prompt.py <KooRemapper 바이너리>
"""
import glob
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
FAILS, N = [], [0]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
I10 = lambda *v: "".join("%10s" % x for x in v)
DECK = "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.1f%16.1f%16.1f" % (1 + i + 4 * k, (0, 1, 1, 0)[i], (0, 0, 1, 1)[i], k) for k in range(2) for i in range(4)]
                 + ["*ELEMENT_SOLID", "".join("%8d" % x for x in (1, 1, *range(1, 9))), "*PART", "P", I10(1, 1, 1), "*SECTION_SOLID", I10(1, 1), "*MAT_ELASTIC", I10(1, "1e-9", 1000.0, 0.3), "*END"]) + "\n"


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="snp_")
    o = os.path.join(d, "o.k")
    LIMIT = 15

    def prep(more, ts=None):
        if os.path.exists(o):
            os.remove(o)
        open(os.path.join(d, "m.k"), "w").write(DECK if ts is None else DECK.replace("*END", "*CONTROL_TIMESTEP\n" + I10("0.0", "0.9", 0, "0.0", "0.0", 0, ts, 0) + "\n*END"))
        open(os.path.join(d, "c.yaml"), "w").write("model: m.k\noutput: o.k\nstabilize: explicit\n" + more)

    def erode():
        """산출의 (ERODE 칸, ENMASS 칸) — 없으면 None"""
        L = open(o).read().splitlines() if os.path.exists(o) else []
        out = {}
        for kw, line, col in (("*CONTROL_TIMESTEP", 0, 6), ("*CONTROL_CONTACT", 0, 7)):
            if kw in L:
                c = [x for x in L[L.index(kw) + 1:] if x[:1] != "$"][line]
                out[kw] = (c[10 * col:10 * col + 10].strip() or "0")
        return out.get("*CONTROL_TIMESTEP"), out.get("*CONTROL_CONTACT")

    def run(more, stdin, ts=None):
        """(rc 또는 None = 시간 한도까지 매달림, 화면) — ts 는 덱에 이미 있는 ERODE"""
        prep(more, ts)
        kw = {"stdin": subprocess.DEVNULL} if stdin is None else {"stdin": subprocess.PIPE}
        p = subprocess.Popen([b, "stabilize", "c.yaml"], cwd=d, stdout=open(os.path.join(d, "out"), "w"), stderr=subprocess.STDOUT, **kw)
        try:
            if stdin:
                p.stdin.write(stdin)
                p.stdin.flush()
            try:
                rc = p.wait(timeout=LIMIT)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                rc = None
        finally:
            if p.stdin:
                try:
                    p.stdin.close()
                except OSError:
                    pass
        return rc, open(os.path.join(d, "out"), encoding="utf-8", errors="replace").read()

    def tty(more, answer):
        """의사 터미널에서 — 물음이 뜬 뒤 답한다"""
        import pty
        prep(more)
        a, c = pty.openpty()
        p = subprocess.Popen([b, "stabilize", "c.yaml"], cwd=d, stdin=c, stdout=c, stderr=c)
        os.close(c)
        seen, sent, end = b"", False, time.time() + LIMIT
        while time.time() < end:
            if select.select([a], [], [], 0.2)[0]:
                try:
                    chunk = os.read(a, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                seen += chunk
            if not sent and b"Apply ERODE? [y/N]" in seen:
                os.write(a, answer)
                sent = True
            if p.poll() is not None and not select.select([a], [], [], 0)[0]:
                break
        if p.poll() is None:
            p.kill()
        rc = p.wait()
        os.close(a)
        return rc, sent, seen.decode("utf-8", "replace")

    try:
        for name, more in (("level 11", "level: 11\n"), ("level 12", "level: 12\n"), ("level 0 · erode: 1", "level: 0\ntssfac: 0.8\nerode: 1\n")):
            for how, stdin in (("답이 없는 파이프", b""), ("/dev/null", None), ("파이프로 넣은 y", b"y\n")):
                rc, out = run(more, stdin)
                w = [l for l in out.splitlines() if "[WARN" in l and "confirm_erosion: true" in l]
                check("%s · %s — 묻지 않고 끝난다 · ERODE 없음 · [WARN]" % (name, how), rc == 0 and "Apply ERODE?" not in out and erode()[0] in (None, "0") and len(w) == 1, (rc, erode(), w, out[-500:]))
            rc, out = run(more + "confirm_erosion: true\n", b"")
            check("%s · confirm_erosion: true — 넣고 물음도 [WARN] 도 없다" % name, rc == 0 and erode()[0] in ("1", "11") and "기본값(N)" not in out and "Apply ERODE?" not in out, (rc, erode(), out[-500:]))
        rc, out = run("level: 11\n", None)
        check("level 11 — ERODE 만 빠지고 나머지(ENMASS 2)는 그대로다", rc == 0 and erode()[1] == "2", (rc, erode()))
        rc, out = run("level: 10\n", b"")
        check("level 10 — 물을 것이 없으면 말하지 않는다", rc == 0 and "confirm_erosion" not in out, (rc, out[-400:]))
        for name, more, ts in (("덱의 ERODE 11 을", "level: 0\nerode: 0\n", 11), ("level 11 과 함께", "level: 11\nerode: 0\n", 1), ("카드가 없던 덱에", "level: 0\nerode: 0\n", None)):
            rc, out = run(more, b"", ts)
            check("erode: 0 — %s 묻지 않고 끈다 · [WARN] 없음" % name, rc == 0 and erode()[0] == "0" and "Apply ERODE?" not in out and "ERODE skipped" not in out and "element deletion" not in out,
                  (rc, erode(), out[-500:]))
        if os.name == "posix":
            rc, sent, out = tty("level: 11\nerode: 0\n", b"n\n")
            check("터미널 — erode: 0 은 묻지 않는다", rc == 0 and not sent and erode() == ("0", "2"), (rc, sent, erode(), out[-400:]))
            for answer, want in ((b"y\n", "11"), (b"yes\n", "11"), (b"\n", None), (b"n\n", None)):
                rc, sent, out = tty("level: 11\n", answer)
                check("터미널 — 묻고 %r 를 따른다" % answer.decode(), rc == 0 and sent and (erode()[0] == want if want else erode()[0] in (None, "0")), (rc, sent, erode(), out[-400:]))
        reads = []
        for f in glob.glob(os.path.join(ROOT, "src", "**", "*.*"), recursive=True) + glob.glob(os.path.join(ROOT, "include", "**", "*.h"), recursive=True):
            if f.endswith((".cpp", ".h")):
                reads += [os.path.basename(f) for l in open(f, encoding="utf-8", errors="replace") if re.search(r"std::cin\b|\bgetchar\(|\bscanf\(|\bfgets\([^;]*\bstdin\b|_getch\(", l.split("//")[0])]
        check("표준 입력을 읽는 곳은 stabilize 한 줄뿐이다", reads == ["stabilize.cpp"], reads)
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
