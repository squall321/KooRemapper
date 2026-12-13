#!/usr/bin/env python3
# disconnect full 이 대상 요소만 쓰는 원 절점을 가장 작은 EID 요소에 남기고 나머지만 사본을 주는지 보는 회귀 시험(사용자 결정 F2-3 (가) · δ8a M12)
"""disconnect full 의 원 절점(2026-12-06 · 사용자 결정 F2-3 (가)).

왜 이 시험이 있나.

  disconnect full 은 대상 요소마다 모든 절점을 새로 지었다 — 대상 요소만 쓰던 원 절점은 아무도 쓰지 않는 고아로 남았다(예제 disconnect_full 의 12 개 ·
  rc 0). 결정 — 대상 요소만 쓰는 원 절점은 그것을 쓰는 대상 요소 가운데 EID 가 가장 작은 요소가 원 번호 그대로 쓰고 나머지 대상 요소만 새 절점(같은
  자리 사본)을 받는다. 대상 밖 요소도 쓰는 절점은 대상 밖 요소에 남고 대상 요소는 모두 새 절점을 받는다.
  M12 — 오면체(N1 N2 N3 N3 N4 N5 N6 N6)는 앞 여섯 칸만 돌아 N7 · N8 이 초기화되지 않은 값(앞 요소의 새 절점)을 물었고 겹친 N4 의 사본이 고아였다.

무엇을 보나(덱 — PID 1(대상): 육면체 1 · 2(면 공유) · 오면체 3(육면체 2 와 모서리 공유) / PID 2: 육면체 4(육면체 1 과 면 공유)).
  K-1 ★새 절점 12 · 고아 0 — 육면체 1 은 육면체 2 와만 나눈 면의 원 절점(9 10 11 12)을 그대로 · PID 2 와 나눈 면은 사본
  K-2 ★육면체 2 는 오면체와 나눈 원 절점(13 ~ 16)을 그대로 · 육면체 1 과 나눈 면은 사본 · 오면체만 쓰는 100 · 101 은 오면체가 그대로
  K-3 ★오면체 카드 — N3 = N4 · N7 = N8 · 새 절점은 제 자리(원 절점 좌표) · 앞 요소의 절점을 물지 않는다
  K-4 ★저장소 예제 disconnect_full(육면체 둘 · 모든 파트) — 새 절점 4 · 고아 0 · 육면체 1 은 1 ~ 8 그대로
  K-5 ★사면체 둘(면 공유) — 사면체 1 은 넷 그대로 · 사면체 2 는 홀로 쓰는 하나만 그대로 · 카드 N4 겹침 그대로
  K-6 ★대상 밖 셸이 쓰는 절점 — 셸이 원 절점을 갖고 대상 솔리드는 사본(그 밖 절점은 원 번호 그대로)
  K-7 되읽기 info --strict rc 0 · 고아 0(산출 전부)
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_disconnect_full_keep_nodes.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def nd(i, x, y, z):
    return "%8d%16.6f%16.6f%16.6f" % (i, x, y, z)


TAIL = ["*MAT_ELASTIC", "         1 7.850e-09  210000.0      0.30", "*END", ""]


def deck_mix():
    L = ["*KEYWORD", "*NODE"]
    pts, k = {}, 0
    for x in range(0, 4):
        for y in range(0, 2):
            for z in range(0, 2):
                k += 1
                pts[(x, y, z)] = k
                L.append(nd(k, x, y, z))
    L += [nd(100, 3.5, 0, 0), nd(101, 3.5, 0, 1)]

    def hx(x0):
        return [pts[(x0, 0, 0)], pts[(x0 + 1, 0, 0)], pts[(x0 + 1, 1, 0)], pts[(x0, 1, 0)], pts[(x0, 0, 1)], pts[(x0 + 1, 0, 1)], pts[(x0 + 1, 1, 1)], pts[(x0, 1, 1)]]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (4, 2) + "".join("%8d" % n for n in hx(0)), "%8d%8d" % (1, 1) + "".join("%8d" % n for n in hx(1)),
          "%8d%8d" % (2, 1) + "".join("%8d" % n for n in hx(2))]
    a, b, c, d, e, f = pts[(3, 0, 0)], 100, pts[(3, 1, 0)], pts[(3, 0, 1)], 101, pts[(3, 1, 1)]
    L.append("%8d%8d" % (3, 1) + "".join("%8d" % n for n in (a, b, c, c, d, e, f, f)))
    L += ["*PART", "a", "%10d%10d%10d" % (1, 1, 1), "*PART", "b", "%10d%10d%10d" % (2, 2, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*SECTION_SOLID", "%10d%10d" % (2, 1)] + TAIL
    return "\n".join(L), pts


def deck_tet():
    L = ["*KEYWORD", "*NODE", nd(1, 0, 0, 0), nd(2, 1, 0, 0), nd(3, 0, 1, 0), nd(4, 0, 0, 1), nd(5, 1, 1, 1)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in (1, 2, 3, 4, 4, 4, 4, 4)),
          "%8d%8d" % (2, 1) + "".join("%8d" % n for n in (2, 3, 4, 5, 5, 5, 5, 5))]
    L += ["*PART", "t", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 13)] + TAIL
    return "\n".join(L)


def deck_shell():
    c = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    L = ["*KEYWORD", "*NODE"] + [nd(k + 1, *p) for k, p in enumerate(c)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9)), "*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (2, 2, 5, 6, 7, 8)]
    L += ["*PART", "s", "%10d%10d%10d" % (1, 1, 1), "*PART", "sh", "%10d%10d%10d" % (2, 2, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*SECTION_SHELL", "%10d%10d" % (2, 2), "     1.000     1.000     1.000     1.000"] + TAIL
    return "\n".join(L)


def elements(text, kw="*ELEMENT_SOLID"):
    out, on = {}, False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and l.strip() and not l.startswith("$"):
            f = l.split()
            out[int(f[0])] = [int(x) for x in f[2:]]
    return out


def nodes(text):
    out, on = {}, False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            f = l.split()
            out[int(f[0])] = tuple(round(float(v), 6) for v in f[1:4])
    return out


def orphans(binary, d, name):
    rc, out = run(binary, d, "info", name, "--strict")
    m = re.search(r"Orphan nodes:\s*(\d+)", out)
    return rc, (int(m.group(1)) if m else 0)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="dfull_keep_")
    outs = []
    try:
        def go(tag, text, target=1):
            sub = os.path.join(d, tag)
            os.makedirs(sub)
            with open(os.path.join(sub, "m.k"), "w", newline="\n") as f:
                f.write(text)
            with open(os.path.join(sub, "c.yaml"), "w", newline="\n") as f:
                f.write("base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: full\n    target_pid: %d\n" % target)
            rc, out = run(binary, sub, "assemble", "c.yaml")
            t = open(os.path.join(sub, "o.k")).read() if rc == 0 else ""
            if t:
                outs.append(sub)
            return rc, out, t

        src, pts = deck_mix()
        rc, out, t = go("mix", src)
        el, nn, n0 = elements(t), nodes(t), nodes(src)
        new = sorted(set(nn) - set(n0))
        e1, e2, e3, e4 = el.get(1, []), el.get(2, []), el.get(3, []), el.get(4, [])
        orc, orph = orphans(binary, os.path.join(d, "mix"), "o.k") if t else (1, -1)
        check("K-1 ★새 절점 12 · 고아 0 · 육면체 1 은 9 10 11 12 그대로 · PID 2 와 나눈 면은 사본", rc == 0 and len(new) == 12 and orph == 0 and
              [e1[i] for i in (1, 2, 5, 6)] == [9, 11, 10, 12] and all(e1[i] in new for i in (0, 3, 4, 7)) and e4 == [1, 5, 7, 3, 2, 6, 8, 4], (rc, len(new), orph, e1, e4, out[-300:]))
        check("K-2 ★육면체 2 는 13 ~ 16 그대로 · 육면체 1 과 나눈 면은 사본 · 오면체만 쓰는 100 · 101 은 오면체가", e2 and [e2[i] for i in (1, 2, 5, 6)] == [13, 15, 14, 16] and
              all(e2[i] in new for i in (0, 3, 4, 7)) and e3 and e3[1] == 100 and e3[5] == 101, (e2, e3))
        geo_ok = e3 and all(nn[e3[i]] == n0[o] for i, o in ((0, pts[(3, 0, 0)]), (2, pts[(3, 1, 0)]), (4, pts[(3, 0, 1)]), (6, pts[(3, 1, 1)])))
        check("K-3 ★오면체 카드 — N3 = N4 · N7 = N8 · 새 절점은 원 자리 · 앞 요소 절점을 물지 않는다", e3 and e3[2] == e3[3] and e3[6] == e3[7] and geo_ok and
              not (set(e3) & (set(e1) | set(e2) | set(e4))), (e3, e2))
        # K-4
        sub = os.path.join(d, "ex")
        shutil.copytree(os.path.join(REPO, "examples", "disconnect"), sub)
        rc, out = run(binary, sub, "assemble", "disconnect_full.yaml")
        t = open(os.path.join(sub, "disconnect_full_result.k")).read() if rc == 0 else ""
        orc, orph = orphans(binary, sub, "disconnect_full_result.k") if t else (1, -1)
        el = elements(t)
        check("K-4 ★예제 disconnect_full — 새 절점 4 · 고아 0 · 육면체 1 은 1 ~ 8 그대로", rc == 0 and "2 elements, 4 new nodes" in out and orph == 0 and orc == 0 and
              el.get(1) == list(range(1, 9)), (rc, orph, el, out[-300:]))
        # K-5
        src = deck_tet()
        rc, out, t = go("tet", src)
        el, nn = elements(t), nodes(t)
        new = sorted(set(nn) - set(nodes(src)))
        check("K-5 ★사면체 둘 — 사면체 1 은 넷 그대로 · 사면체 2 는 5 만 그대로(새 절점 3) · N4 겹침", rc == 0 and el.get(1) == [1, 2, 3, 4, 4, 4, 4, 4] and
              el.get(2, [0] * 8)[3:] == [5] * 5 and all(x in new for x in el.get(2, [0])[:3]) and len(new) == 3, (rc, el, new))
        # K-6
        src = deck_shell()
        rc, out, t = go("shell", src)
        el, sh = elements(t), elements(t, "*ELEMENT_SHELL")
        check("K-6 대상 밖 셸이 쓰는 절점(5 ~ 8) — 셸이 원 절점 · 솔리드는 그 넷만 사본", rc == 0 and sh.get(2) == [5, 6, 7, 8] and el.get(1, [0] * 8)[:4] == [1, 2, 3, 4] and
              not (set(el.get(1, [0] * 8)[4:]) & {5, 6, 7, 8}), (rc, el, sh))
        bad = []
        for s in outs:
            orc, orph = orphans(binary, s, "o.k")
            if orc != 0 or orph != 0:
                bad.append((os.path.basename(s), orc, orph))
        check("K-7 되읽기 info --strict rc 0 · 고아 0(%d 덱)" % len(outs), outs and not bad, bad)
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
