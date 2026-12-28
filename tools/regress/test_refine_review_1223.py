#!/usr/bin/env python3
# refine 쪼개기 검토(2026-12-23)가 찾은 결함 — 잃은 요소 · 새 절점의 TC/RC · 매달린 절점 경고 · 자식의 축 · 나뉜 파트 · fillet 겉면을 값으로 재는 회귀 시험
"""refine 쪼개기 검토의 결함 (2026-12-23).

왜 이 시험이 있나 — 모두 rc 0 이거나 틀린 글이었다.

  A. 셸과 솔리드가 같은 요소 번호면 assemble 과 단독 op 이 솔리드를 말 없이 잃었다(DF-14 의 쓰기 거절은 다른 길에만 있었다)
  B. 절점 칸이 모자란 요소 카드를 리더가 말 없이 버리고 새 요소가 그 번호를 다시 썼다
  C. `*NODE` 의 TC · RC 를 새 절점이 받지 못했다(고정 면의 새 절점이 풀렸다)
  D. 일부 파트만 쪼개거나 두 파트를 다른 ratio 로 쪼개면 매달린 절점이 남는데 말이 없었다
  E. 삼각 셸 자식의 N1→N2 가 돌아가 `_BETA` 방향이 틀렸고, 돌려 접은 쐐기의 자식은 재질축이 45° 돌아갔다
  F. 빈 절점 칸(0)을 절점으로 세어 엉뚱한 까닭을 말했다 · 납작한 셸을 겹친 절점으로 쪼갰다
  G. 한 파트의 요소가 주 덱과 인클루드에 나뉘면 주 덱의 것만 고쳤다
  H. fillet 이 섞인 파트의 사면체를 빼고 겉면을 세어 몸 안 절점을 옮겼다

usage: test_refine_review_1223.py <KooRemapper 바이너리>
"""
import collections
import itertools
import os
import shutil
import subprocess
import sys
import tempfile

from test_refine_split_shapes import FACES, SHAPES, deck, folds, form, read, slots, surface

FAILS = []
CUBE = {i + 1: tuple(map(float, p)) for i, p in enumerate([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])}
HEX = (1, 2, 3, 4, 5, 6, 7, 8)


def check(name, ok, detail=""):
    print("  %-110s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


class Box:
    def __init__(self, binary):
        self.b, self.d = binary, tempfile.mkdtemp(prefix="refrev_")

    def run(self, text, ops, cmd="assemble", files=None, head=""):
        """(rc, 산출 경로 또는 None, 콘솔). ops — operations 아래의 글(단독 op 은 한 항목)."""
        d = self.d
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        for name, t in {"m.k": text, **(files or {})}.items():
            open(os.path.join(d, name), "w").write(t)
        open(os.path.join(d, "r.yaml"), "w").write("base_model: m.k\noutput: o\n%soperations:\n%s" % (head, ops))
        p = subprocess.run([self.b, cmd, "r.yaml"], cwd=d, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        o = os.path.join(d, "o.k")
        return p.returncode, o if os.path.exists(o) else None, p.stdout + p.stderr

    def cmd(self, text, *args, conf=""):
        for f in os.listdir(self.d):
            os.remove(os.path.join(self.d, f))
        open(os.path.join(self.d, "m.k"), "w").write(text)
        open(os.path.join(self.d, "c.yaml"), "w").write(conf)
        env = dict(os.environ, KOOREMAPPER_GMSH=shutil.which("true") or "/bin/true")   # meshfix 는 덱을 읽기 전에 gmsh 를 찾는다
        p = subprocess.run([self.b, *args], cwd=self.d, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL, env=env)
        return p.returncode, p.stdout + p.stderr


def refine(ratio=2, item=""):
    return "  - type: refine\n    ratio: %d\n%s" % (ratio, item)


def last(log, *words):
    return [x.strip() for x in log.splitlines() if any(w in x for w in words)][:4]


def with_ids(text, ids):
    """요소 줄의 번호를 ids 로 — (키워드, 몇째) → 줄 앞 여덟 칸."""
    out, k, n = [], "", 0
    for ln in text.split("\n"):
        if ln[:1] == "*":
            k = ln.split()[0]
        elif k.startswith("*ELEMENT_") and ln.strip():
            ln = "%8d" % ids[n] + ln[8:]
            n += 1
        out.append(ln)
    return "\n".join(out)


def part_a(box):
    print("\n[A] 셸 · 솔리드의 같은 요소 번호 — 고쳐 쓰는 op 은 rc 1 · 산출 없음(DF-14)")
    N = {**CUBE, **{8 + i: (x + 1, y, z) for i, (x, y, z) in CUBE.items() if i in (2, 3, 6, 7)}}
    h2 = (2, 10, 11, 3, 6, 14, 15, 7)
    base = deck(N, [("*ELEMENT_SOLID", 1, [HEX, h2]), ("*ELEMENT_SHELL", 2, [(5, 6, 7, 8), (6, 14, 15, 7)])])
    same = with_ids(base, [1, 2, 1, 3])
    ops = {"refine 1:2": refine(), "refine 1:3 target 2": refine(3, "    target_pid: 2\n"), "split": "  - type: split\n    direction: z\n    divisions: 2\n",
           "hex20": "  - type: hex20\n", "elform": "  - type: elform\n    target_pid: 1\n    target_elform: \"2\"\n",
           "disconnect": "  - type: disconnect\n    mode: full\n    target_pid: 1\n", "squeeze": "  - type: squeeze\n    target_pid: 1\n    direction: z\n    amount: 0.1\n",
           "fillet": "  - type: fillet\n    radius: 0.2\n    target_pid: 1\n", "offset": "  - type: offset\n    source_pid: 1\n    thickness: 0.1\n    offset_direction: +z\n    material_card: |\n      *MAT_ELASTIC\n      @MID@      7.85E-9   210000.       0.3\n"}
    for name, y in ops.items():
        rc, o, log = box.run(same, y)
        check("%s — rc 1 · 산출 없음 · 잃은 수 1 · PID 1" % name, rc == 1 and not o and "앞 정의 1개를 잃었다" in log and "PID 1" in log, (rc, bool(o), last(log, "ERROR", "잃")))
        rc, o, log = box.run(base, y)
        check("%s — 번호가 다르면 예전대로 rc 0" % name, rc == 0 and o, (rc, last(log, "ERROR")))
    for name in ("refine", "elform"):
        rc, o, log = box.run(same, ops["refine 1:2" if name == "refine" else name], cmd=name)
        check("단독 %s — rc 1 · 산출 없음" % name, rc == 1 and not o and "앞 정의 1개를 잃었다" in log, (rc, last(log, "ERROR", "잃")))
    # assemble 을 지나지 않고 메시로 덱을 짓는 셋
    tet = {i: SHAPES["사면체"][1][i - 1] for i in range(1, 5)}
    tets = with_ids(deck(tet, [("*ELEMENT_SOLID", 1, [SHAPES["사면체"][0]] * 2), ("*ELEMENT_SHELL", 2, [(1, 2, 3, 3)])]), [1, 2, 1])
    pair = "model: m.k\noutput: o.k\ncontacts:\n  - action: create\n    type: automatic_surface_to_surface\n    slave: { pid: 1, as_segment: true }\n    master: { pid: 2 }\n"
    for name, text, args, conf in (("extract-surface", same, ("extract-surface", "m.k", "o.k", "--output-pid", "9", "--thickness", "0.1"), ""), ("contact(세그먼트)", same, ("contact", "c.yaml"), pair),
                                   ("meshfix", tets, ("meshfix", "c.yaml"), "model: m.k\noutput: o.k\npid: 1\nlc_target: 0.5\n")):
        rc, log = box.cmd(text, *args, conf=conf)
        check("단독 %s — rc 1 · 산출 없음 · 잃은 수 1" % name, rc == 1 and not os.path.exists(os.path.join(box.d, "o.k")) and "앞 정의 1개를 잃었다" in log, (rc, last(log, "ERROR", "잃")))


def part_b(box):
    print("\n[B] 절점 칸이 모자란 요소 카드 — 잃은 요소로 세어 같은 길로 거절")
    N = {**CUBE, **{8 + i: (x + 2, y, z) for i, (x, y, z) in CUBE.items()}}
    good = deck(N, [("*ELEMENT_SOLID", 1, [HEX, tuple(range(9, 17))])])
    line = "%8d%8d" % (2, 1) + "".join("%8d" % v for v in range(9, 17))
    assert line in good
    cases = [("한 줄에 절점 넷", "%8d%8d" % (2, 1) + "".join("%8d" % v for v in range(9, 13)), "1개"),
             ("한 줄에 절점 일곱(마지막 칸이 빔)", "%8d%8d" % (2, 1) + "".join("%8d" % v for v in range(9, 16)), "1개"),
             ("두 줄 꼴 · 절점 줄에 일곱 칸", "%8d%8d\n" % (2, 1) + "".join("%8d" % v for v in range(9, 16)), "1개"),
             ("두 줄 꼴 · 절점 줄 없이 다음 키워드", "%8d%8d" % (2, 1), "1개"),
             ("쉼표 줄에 절점 셋", "2,1,9,10,11", "1개")]
    for name, short, n in cases:
        text = good.replace(line, short)
        for ratio in (2, 3):
            rc, o, log = box.run(text, refine(ratio))
            check("%s · refine 1:%d — rc 1 · 산출 없음 · 카드 %s · 첫 요소 2 · PID 1" % (name, ratio, n),
                  rc == 1 and not o and "절점 칸이 모자란 요소 카드 " + n in log and "첫 요소 2" in log and "PID 1" in log, (rc, bool(o), last(log, "ERROR", "Refine")))
        rc, log = box.cmd(text, "info", "m.k")
        check("%s · info — [WARN] 한 줄 · rc 0" % name, rc == 0 and sum("[WARN]" in x and "절점 칸이 모자란 요소 카드 " + n in x for x in log.splitlines()) == 1, (rc, last(log, "WARN")))
    rc, o, log = box.run(good.replace("*END\n", "*ELEMENT_SOLID\n%8d%8d\n" % (3, 1)), refine())
    check("두 줄 꼴 · 절점 줄 없이 파일이 끝남 — rc 1 · 1개 · 첫 요소 3", "*END" in good and rc == 1 and not o and "요소 카드 1개" in log and "첫 요소 3" in log, (rc, last(log, "ERROR")))
    sh = deck(CUBE, [("*ELEMENT_SHELL", 3, [(1, 2, 3, 4), (5, 6, 7, 8)])])
    rc, o, log = box.run(sh.replace("%8d%8d%8d%8d%8d%8d" % (2, 3, 5, 6, 7, 8), "%8d%8d%8d%8d" % (2, 3, 5, 6)), refine())
    check("셸 줄에 절점 둘 — rc 1 · 첫 요소 2 · PID 3", rc == 1 and not o and "절점 칸이 모자란 요소 카드 1개" in log and "첫 요소 2" in log and "PID 3" in log, (rc, last(log, "ERROR")))
    rc, o, log = box.run(good, refine())
    check("칸이 다 찬 덱은 그대로 rc 0 · 요소 16", rc == 0 and o and len(read(o)[1]) == 16, rc)
    # 카드가 아닌 줄은 세지 않는다 — 숫자로 시작하는 제목 · 세 줄 꼴의 셋째 줄(0 뿐 — 리더가 번호 0 의 한 줄 꼴로 읽는다)
    titled = good.replace("*ELEMENT_SOLID\n", "*ELEMENT_SOLID_TITLE\n       3       1 cell stack no.7\n")
    rc, o, log = box.run(titled, refine())
    check("`_TITLE` 의 제목 「3 1 cell …」 은 모자란 카드가 아니다 — rc 0", rc == 0 and o and "모자란" not in log, (rc, last(log, "ERROR")))
    rc, o, log = box.run(titled.replace(line, cases[0][1]), refine())
    check("그 블록의 모자란 카드는 센다 — rc 1 · 1개 · 첫 요소 2", rc == 1 and not o and "요소 카드 1개" in log and "첫 요소 2" in log, (rc, last(log, "ERROR")))
    two = good.replace("*END", "*ELEMENT_TSHELL\n%8d%8d\n" % (7, 1) + "".join("%8d" % v for v in range(9, 17)) + "\n*END")
    rc, o, log = box.run(two, refine())
    check("두께 셸을 두 줄로 적은 꼴도 센다(2026-12-23 · 사용자 결정 「멈추고 말한다」) — rc 1 · 1개 · 첫 요소 7 · 까닭",
          "ELEMENT_TSHELL" in two and rc == 1 and not o and "요소 카드 1개" in log and "첫 요소 7" in log and "*ELEMENT_TSHELL 을 두 줄" in log, (rc, last(log, "ERROR")))
    zero = "\n" + "%8d" % 0 * 12
    three = good.replace("%8d%8d" % (1, 1) + "".join("%8d" % v for v in HEX), "%8d%8d\n" % (1, 1) + "".join("%8d" % v for v in HEX + (0, 0)) + zero)
    three = three.replace(line, "%8d%8d\n" % (2, 1) + "".join("%8d" % v for v in range(9, 17)) + "%8d%8d" % (0, 0) + zero)
    rc, o, log = box.run(three, "  - type: split\n    direction: z\n    divisions: 2\n")
    check("0 뿐인 셋째 줄 둘은 겹친 요소가 아니다 — rc 0", rc == 0 and o and "잃었다" not in log, (rc, last(log, "ERROR")))


DOF = {0: "", 1: "x", 2: "y", 3: "z", 4: "xy", 5: "yz", 6: "xz", 7: "xyz"}


def with_tc(text, tc):
    """*NODE 줄에 TC · RC 를 — {절점: (tc, rc)}."""
    out, k = [], ""
    for ln in text.split("\n"):
        if ln[:1] == "*":
            k = ln.split()[0]
        elif k == "*NODE" and ln.strip() and int(ln[:8]) in tc:
            ln = "%-56s%8d%8d" % ((ln,) + tc[int(ln[:8])])
        out.append(ln)
    return "\n".join(out)


def read_tc(path):
    out, k, two = {}, "", {}
    for ln in open(path, encoding="utf-8", errors="replace"):
        if ln[:1] == "*":
            k = ln.split()[0]
        elif k == "*NODE" and ln.strip() and ln[0] != "$":
            v = [ln[56:64].strip(), ln[64:72].strip()]
            out[int(ln[:8])] = tuple(int(float(x)) if x else 0 for x in v)
    return out


def part_c(box):
    print("\n[C] 새 절점의 *NODE TC · RC — 부모가 함께 막은 자유도")
    # 바닥(z = 0) 전체 고정 · 절점 1-4 의 코드를 섞는다: 7(xyz) · 4(xy) · 6(zx) · 1(x) · RC 도 저마다
    tc = {1: (7, 7), 2: (4, 1), 3: (6, 5), 4: (1, 0), 5: (2, 7)}
    text = with_tc(deck(CUBE, [("*ELEMENT_SOLID", 1, [HEX])]), tc)
    hold = lambda ids: tuple(frozenset.intersection(*(frozenset(DOF[tc.get(i, (0, 0))[k]]) for i in ids)) for k in (0, 1))

    def parents(p, X):
        """단위 육면체 위의 점 → 그 점이 선 가장 작은 꼴의 꼭짓점."""
        return [i for i, q in X.items() if all(abs(a - round(a)) > 1e-6 or abs(a - b) < 1e-6 for a, b in zip(p, q))]

    def judge(tag, o, X, olds, cnt):
        N1, _, _ = read(o)
        T = read_tc(o)
        bad = {i: (p, T.get(i)) for i, p in N1.items() if tuple(frozenset(DOF[c]) for c in T.get(i, (0, 0))) != hold(parents(p, X))}
        new = [i for i in N1 if i not in olds]
        check("%s — 새 절점 %d 개의 TC · RC = 부모(모서리 · 면 · 몸)의 교집합" % (tag, cnt), len(new) == cnt and not bad, (len(new), dict(list(bad.items())[:4])))

    for ratio, cnt in ((2, 19), (3, 56)):
        rc, o, log = box.run(text, refine(ratio))
        if rc or not o:
            check("refine 1:%d — rc 0" % ratio, False, log[-300:])
            continue
        judge("refine 1:%d" % ratio, o, CUBE, CUBE, cnt)
        check("refine 1:%d — 콘솔이 받은 새 절점 수를 말한다" % ratio, any("새 절점" in x and "TC · RC" in x for x in log.splitlines()), last(log, "TC"))
    rc, o, log = box.run(text, refine(2) + refine(2))
    rc2, o2, _ = box.run(text, refine(2, "    target_pid: 1\n"), cmd="assemble")
    check("단독 refine — 같은 산출", (lambda a, b: a and a == b)(open(o2).read() if o2 else "", (lambda r: open(r[1]).read() if r[1] else None)(box.run(text, refine(2), cmd="refine"))), rc2)
    # 다른 op — 중간절점(convert · elform) · split · disconnect(사본은 원 절점 그대로)
    for name, y, cnt in (("hex20", "  - type: hex20\n", 12), ("elform 23", "  - type: elform\n    target_pid: 1\n    target_elform: \"23\"\n", 12),
                         ("split z 2", "  - type: split\n    direction: z\n    divisions: 2\n", 4)):
        rc, o, log = box.run(text, y)
        if rc or not o:
            check("%s — rc 0" % name, False, log[-300:])
        else:
            judge(name, o, CUBE, CUBE, cnt)
    N = {**CUBE, 9: (2., 0., 0.), 10: (2., 1., 0.), 11: (2., 0., 1.), 12: (2., 1., 1.)}
    two = with_tc(deck(N, [("*ELEMENT_SOLID", 1, [HEX, (2, 9, 10, 3, 6, 11, 12, 7)])]), {2: (7, 7), 3: (4, 1)})
    rc, o, log = box.run(two, "  - type: disconnect\n    mode: full\n    target_pid: 1\n")
    if o:
        N1, T = read(o)[0], read_tc(o)
        got = {q: sorted(T[i] for i, p in N1.items() if p == N[q]) for q in (2, 3, 6)}
        check("disconnect full — 사본 절점이 원 절점의 TC · RC 를 받는다", got == {2: [(7, 7)] * 2, 3: [(4, 1)] * 2, 6: [(0, 0)] * 2}, got)
    else:
        check("disconnect full — rc 0", False, log[-300:])
    # 부모가 앞 단계의 새 절점 · 인클루드의 절점이어도
    half = lambda a: "  - type: split\n    direction: %s\n    divisions: 2\n" % a
    x0 = with_tc(deck(CUBE, [("*ELEMENT_SOLID", 1, [HEX])]), {i: (1, 0) for i in (1, 4, 5, 8)})
    i = x0.index("*NODE")
    k = x0.index("*", i + 1)
    split_inc = (x0[:i] + "*INCLUDE\nn.k\n" + x0[k:], {"n.k": "*KEYWORD\n" + x0[i:k] + "*END\n"})
    for name, t, files, y, cnt in (("split z 뒤 split y — 둘째 단계의 부모는 첫 단계의 새 절점", x0, None, half("z") + half("y"), 5), ("refine · 부모 절점이 인클루드에", *split_inc, refine(), 5)):
        rc, o, log = box.run(t, y, files=files)
        N1, T = (read(o)[0], read_tc(o)) if o else ({}, {})
        face = [T.get(i, (0, 0))[0] for i, p in N1.items() if p[0] == 0 and i > 8]
        rest = [T.get(i, (0, 0))[0] for i, p in N1.items() if p[0] != 0 and i > 8]
        check("%s — x = 0 면의 새 절점 %d 개만 1" % (name, cnt), rc == 0 and face == [1] * cnt and rest and not any(rest), (rc, face, rest))
    # tetremesh localimprove 의 나눔 절점 — 늘인 팔면체의 긴 대각선(5-6)
    P = dict(enumerate([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1.5), (0, 0, -1.5), (1.2, 1.2, 1.0)], 1))
    octa = with_tc(deck(P, [("*ELEMENT_SOLID", 1, [t + (t[3],) * 4 for t in ((6, 5, 1, 3), (6, 5, 3, 2), (6, 5, 2, 4), (6, 5, 4, 1), (1, 3, 5, 7))])]), {5: (4, 7), 6: (6, 3)})
    rc, log = box.cmd(octa, "tetremesh", "c.yaml", conf="model: m.k\noutput: r.k\nbackend: localimprove\nring_mode: face\nquality:\n  min_jacobian: 0.3\n")
    got = {i: v for i, v in read_tc(os.path.join(box.d, "r.k")).items() if i > 7} if rc == 0 else log[-300:]
    check("tetremesh localimprove — 나눔 절점 하나가 두 끝(4 · 7 과 6 · 3)의 교집합 1 · 3 을 받는다", got == {8: (1, 3)}, got)
    # 셸 · 부모 하나만 막힌 모서리는 비운다
    sh = with_tc(deck(CUBE, [("*ELEMENT_SHELL", 1, [(1, 2, 3, 4)])]), {1: (7, 0), 2: (7, 0)})
    rc, o, log = box.run(sh, refine())
    if o:
        N1, T = read(o)[0], read_tc(o)
        held = {tuple(p) for i, p in N1.items() if T.get(i, (0, 0))[0] == 7}
        check("셸 — 두 끝이 함께 막힌 모서리의 가운데만 받는다", held == {(0., 0., 0.), (1., 0., 0.), (.5, 0., 0.)}, held)
    else:
        check("셸 refine — rc 0", False, log[-300:])


def part_d(box):
    print("\n[D] 쪼개지 않은 이웃 · 다른 ratio — 매달린 절점을 말한다")
    raw = {}
    nd = lambda *p: raw.setdefault(tuple(map(float, p)), len(raw) + 1)
    c = lambda i: [nd(i, 0, 0), nd(i + 1, 0, 0), nd(i + 1, 1, 0), nd(i, 1, 0), nd(i, 0, 1), nd(i + 1, 0, 1), nd(i + 1, 1, 1), nd(i, 1, 1)]
    h, w, far = c(0), c(1), c(5)
    wed = [(w[0], w[1], w[3], w[3], w[4], w[5], w[7], w[7]), (w[1], w[2], w[3], w[3], w[5], w[6], w[7], w[7])]
    ap = nd(.5, .5, 2)
    pyr = [(h[4], h[5], h[6], h[7], ap, ap, ap, ap)]
    N = {v: k for k, v in raw.items()}
    B = [("*ELEMENT_SOLID", 1, [tuple(h)]), ("*ELEMENT_SOLID", 2, wed), ("*ELEMENT_SOLID", 3, pyr), ("*ELEMENT_SOLID", 4, [tuple(far)]),
         ("*ELEMENT_SHELL", 5, [(h[0], h[3], h[7], h[4])])]
    text = deck(N, B)
    warn = lambda log: [x.strip() for x in log.splitlines() if "[WARN]" in x and "매달린 절점" in x]
    for ratio in (2, 3):
        # 쐐기 둘 가운데 하나는 육면체와 면을, 다른 하나는 모서리 하나(x = 1 · y = 1)를 나눠 쓴다. 피라미드는 쐐기 · 셸과 모서리 하나씩
        for item, want in (("    target_pid: 1\n", "4개(PID 2 2개 · PID 3 1개 · PID 5 1개)"), ("    target_pids: [1, 3, 5]\n", "2개(PID 2 2개)"),
                           ("    target_pid: 2\n", "2개(PID 1 1개 · PID 3 1개)"), ("    target_pid: 5\n", "2개(PID 1 1개 · PID 3 1개)")):
            rc, o, log = box.run(text, refine(ratio, item))
            got = warn(log)
            check("1:%d %s — rc 0 · [WARN] 한 줄 · 「요소 %s」" % (ratio, item.strip(), want), rc == 0 and o and len(got) == 1 and "나눠 쓰는 요소 " + want in got[0], got or rc)
        for item in ("", "    target_pids: [1, 2, 3, 5]\n", "    target_pid: 4\n"):
            rc, o, log = box.run(text, refine(ratio, item))
            check("1:%d %s — 나눠 쓰는 요소를 다 쪼갰거나 떨어진 파트면 말하지 않는다" % (ratio, item.strip() or "모든 파트"), rc == 0 and o and not warn(log), warn(log) or rc)
    rc, o, log = box.run(text, refine(2, "    target_pid: 1\n") + refine(2, "    target_pids: [2, 3, 5]\n"))
    check("refine 두 번(같은 ratio)으로 이웃을 마저 쪼개면 말하지 않는다", rc == 0 and o and not warn(log), warn(log) or rc)
    rc, o, log = box.run(text, refine(2, "    target_pid: 1\n") + refine(3, "    target_pids: [2, 3, 5]\n"))
    got = warn(log)
    check("이웃을 다른 ratio 로 쪼개면 1:2 와 1:3 이 나눠 쓰는 모서리 수(10)를 말한다", rc == 0 and len(got) == 1 and "1:2" in got[0] and "1:3" in got[0] and "모서리 10개" in got[0], got or rc)
    rc, o, log = box.run(text, refine(2, "    target_pid: 1\n"), cmd="refine")
    check("단독 refine 도 같은 줄", rc == 0 and len(warn(log)) == 1, warn(log) or rc)
    # 앞 단계가 더한 요소 · 바꾼 연결도 본다
    N2 = {**CUBE, 9: (2., 0., 0.), 10: (2., 1., 0.), 11: (2., 0., 1.), 12: (2., 1., 1.)}
    h2 = (2, 9, 10, 3, 6, 11, 12, 7)
    pair = deck(N2, [("*ELEMENT_SOLID", 1, [HEX]), ("*ELEMENT_SOLID", 2, [h2])])
    axes = deck(N2, [("*ELEMENT_SOLID_ORTHO", 1, [HEX], ["%16.4f%16.4f%16.4f" % (1, 0, 0), "%16.4f%16.4f%16.4f" % (0, 1, 0)]), ("*ELEMENT_SOLID", 2, [h2])])
    cut = "  - type: disconnect\n    mode: %s\n    target_pid: %d\n%s"
    for name, t, y, want in (
            ("split 으로 나눈 이웃", pair, "  - type: split\n    direction: z\n    divisions: 2\n    target_pid: 2\n" + refine(2, "    target_pid: 1\n"), "요소 2개(PID 2 2개)"),
            ("extract_surface 가 더한 셸", pair, "  - type: extract_surface\n    target_pid: 1\n    output_pid: 9\n    thickness: 0.1\n" + refine(2, "    target_pid: 1\n"), "요소 7개(PID 2 1개 · PID 9 6개)"),
            ("czm 으로 나눈 이웃 — 응집 요소만", pair, cut % ("czm", 0, "    cohesive_part_id: 99\n    failure_strain: 0.1\n") + refine(2, "    target_pid: 1\n"), "요소 1개(PID 99 1개)"),
            ("mefem 으로 나눈 이웃 — 없음", pair, cut % ("mefem", 0, "    failure_strain: 0.1\n") + refine(2, "    target_pid: 1\n"), None),
            ("full 로 나눈 _ORTHO 이웃 — 없음", axes, cut % ("full", 1, "") + refine(2, "    target_pid: 2\n"), None)):
        rc, o, log = box.run(t, y)
        got = warn(log)
        check("앞 단계 — %s" % name, rc == 0 and o and (len(got) == 1 and want in got[0] if want else not got), (rc, got, last(log, "ERROR")))
    # 거절 글이 권하는 「그 파트를 빼고」 의 결과를 같은 글에서 말한다
    bad = deck({**CUBE, 9: (2., 0., 0.), 10: (2., 1., 0.), 11: (2., 0., 1.)}, [("*ELEMENT_SOLID", 1, [HEX]), ("*ELEMENT_SOLID", 2, [(2, 9, 10, 3, 6, 11, 7, 7)])])
    rc, o, log = box.run(bad, refine())
    check("나눌 법이 없는 꼴의 거절 글 — 그 파트를 빼면 매달린 절점이 남을 수 있다고 적는다", rc == 1 and not o and any("빼고 돌린다" in x and "매달린 절점" in x for x in log.splitlines()), last(log, "refine:"))
    rc, o, log = box.run(bad, refine(2, "    target_pid: 1\n"))
    check("그 길을 따르면 rc 0 · [WARN] 이 PID 2 의 요소 1 개를 말한다", rc == 0 and len(warn(log)) == 1 and "요소 1개(PID 2 1개)" in warn(log)[0], warn(log) or rc)
    # 쪼개지 않은 이웃이 인클루드에 있다
    main, inc = text.split("*ELEMENT_SOLID", 1)[0], None
    parts = text.split("*ELEMENT_SOLID")
    tail = parts[4].split("*PART", 1)
    inc = "*KEYWORD\n*ELEMENT_SOLID" + parts[2] + "*ELEMENT_SOLID" + parts[3] + "*END\n"
    m = main + "*ELEMENT_SOLID" + parts[1] + "*ELEMENT_SOLID" + tail[0] + "*INCLUDE\ninc.k\n*PART" + tail[1]
    rc, o, log = box.run(m, refine(2, "    target_pids: [1, 5]\n"), files={"inc.k": inc})
    check("이웃이 인클루드에 있어도 센다 — 요소 3개(PID 2 2개 · PID 3 1개)", rc == 0 and len(warn(log)) == 1 and "요소 3개(PID 2 2개 · PID 3 1개)" in warn(log)[0], warn(log) or (rc, log[-300:]))
    # 보 — 리더가 메시에 담지 않는다(2026-12-28 — 예전엔 말이 없었다). 모서리는 N1 · N2 하나다
    cube = deck({**CUBE, 9: (2., 0., 0.)}, [("*ELEMENT_SOLID", 1, [HEX])])
    row = lambda *v, w=8: "".join("%*s" % (w, x) for x in v)
    beam = lambda *v, w=8, kw="*ELEMENT_BEAM": kw + "\n" + row(*v, w=w) + "\n"
    put = lambda b: (cube.replace("*END", b + "*END"), {})
    inc = lambda b, head="*KEYWORD\n", main="": (cube.replace("*END", main + "*INCLUDE\ninc.k\n*END"), {"inc.k": head + b})
    par = lambda n, v: "*PARAMETER\n%-10s%10d\n" % ("I " + n, v)
    one, two = "요소 1개(PID 7 1개)", "요소 2개(PID 7 2개)"
    for name, (t, files), want in (
            ("모서리에 놓인 보", put(beam(1, 7, 2, 3)), one), ("보 둘", put(beam(1, 7, 2, 3) + row(2, 7, 3, 7) + "\n"), two),
            ("번호가 솔리드와 같은 보와 방향 절점 N3", put(beam(1, 7, 2, 3, 9)), one), ("면의 대각선을 잇는 보 — 모서리가 아니다", put(beam(1, 7, 1, 3)), None),
            ("절점 하나만 나눈 보 — N3 이 모서리를 이뤄도", put(beam(1, 7, 2, 9, 3)), None), ("쉼표 줄", put("*ELEMENT_BEAM\n1,7,2,3\n"), one),
            ("옵션 카드(_THICKNESS)가 딸린 보 둘", put("*ELEMENT_BEAM_THICKNESS\n" + (row(1, 7, 2, 3) + "\n" + row(*["0.1"] * 5, w=16) + "\n") + (row(2, 7, 3, 7) + "\n" + row(*["0.1"] * 5, w=16) + "\n")), two),
            ("스무 칸 블록(+)", put(beam(1, 7, 2, 3, w=20, kw="*ELEMENT_BEAM +")), one), ("번호를 &변수 로 적은 보", put(par("n", 3) + beam(1, 7, 2, "&n")), one),
            ("&변수 와 수가 섞인 블록", put(par("e", 1) + beam("&e", 7, 2, 3) + row(2, 7, 3, 7) + "\n"), two), ("첫 *END 뒤의 보", (cube + beam(1, 7, 2, 3), {}), None),
            ("인클루드의 보", inc(beam(1, 7, 2, 3)), one), ("머리 줄이 없는 인클루드", inc(beam(1, 7, 2, 3), ""), one), ("폭이 다른 인클루드(LONG)", inc(beam(1, 7, 2, 3, w=20), "*KEYWORD LONG=Y\n"), one),
            ("폭이 다른 인클루드(I10)", inc(beam(1, 7, 2, 3, w=10), "*KEYWORD I10=Y\n"), one), ("같은 인클루드를 두 번", inc(beam(1, 7, 2, 3), main="*INCLUDE\ninc.k\n"), one),
            ("인클루드의 *END 뒤", inc("*END\n" + beam(1, 7, 2, 3)), None)):
        for ratio in (2, 3):
            rc, o, log = box.run(t, refine(ratio, "    target_pid: 1\n"), files=files)
            got = warn(log)
            check("1:%d %s — %s" % (ratio, name, want or "말하지 않는다"), rc == 0 and o and (len(got) == 1 and want in got[0] and "보 %s개는" % want[3] in got[0] if want else not got), (rc, got, log[-200:]))


def unit(a, b):
    d = [q - p for p, q in zip(a, b)]
    n = sum(x * x for x in d) ** .5
    return [x / n for x in d]


def par(a, b):
    return abs(abs(sum(x * y for x, y in zip(a, b))) - 1) < 1e-6


def part_e(box):
    print("\n[E] 자식의 축 — 삼각 셸 N1→N2 · 접힌 쐐기 N1 · N2 · N4 · 사면체 자식의 경고")
    T = {1: (0., 0., 0.), 2: (3., 0., 0.), 3: (.7, 2., 0.), 4: (3.3, 2.5, .4)}
    for kw, more in (("*ELEMENT_SHELL_BETA", ["%16.4f" * 4 % (.1, .1, .1, .1) + "%16.4f" % 30.]), ("*ELEMENT_SHELL", None)):
        for ratio in (2, 3):
            rc, o, log = box.run(deck(T, [(kw, 1, [(1, 2, 3, 3), (2, 4, 3, 3)]) + ((more,) if more else ())]), refine(ratio))
            N1, E1, _ = read(o) if o else ({}, [], [])
            off, flip = [], []
            for i, e in enumerate(E1):
                a, b, c = (N1[k] for k in e[2][:3])
                P = (T[1], T[2], T[3]) if i < ratio * ratio else (T[2], T[4], T[3])
                off += [] if par(unit(a, b), unit(P[0], P[1])) else [e[2]]
                nrm = lambda p, q, r: [(q[(k + 1) % 3] - p[(k + 1) % 3]) * (r[(k + 2) % 3] - p[(k + 2) % 3]) - (q[(k + 2) % 3] - p[(k + 2) % 3]) * (r[(k + 1) % 3] - p[(k + 1) % 3]) for k in range(3)]
                flip += [] if sum(x * y for x, y in zip(nrm(a, b, c), nrm(*P))) > 0 else [e[2]]
            check("%s 삼각 1:%d — 자식 %d 개의 N1→N2 가 부모와 나란하다 · 법선 그대로" % (kw, ratio, 2 * ratio * ratio), len(E1) == 2 * ratio * ratio and not off and not flip, (off[:3], flip[:3]))
    # 접힌 쐐기 — 카드의 칸 차례로 잰다(요소 좌표계 — N1→N2 와 N1 · N2 · N4 의 평면)
    W = [(e, X) for e, f, X in folds() if f == "쐐기"]
    for ratio in (2, 3):
        N, E = {}, []
        for i, (e, X) in enumerate(W):
            N.update({6 * i + k: (x + 5. * i, y, z) for k, (x, y, z) in X.items()})
            E.append(tuple(6 * i + v for v in e))
        rc, o, log = box.run(deck(N, [("*ELEMENT_SOLID", 1, E)]), refine(ratio))
        N1, E1, _ = read(o) if o else ({}, [], [])

        def frame(e, X):
            """AOPT 0 의 틀 — a = N1→N2(같은 절점이면 못 정함) · c = a × (N1→N4)."""
            if e[0] == e[1] or e[0] == e[3] or e[1] == e[3]:
                return None
            a, d = unit(X[e[0]], X[e[1]]), unit(X[e[0]], X[e[3]])
            c = [a[(k + 1) % 3] * d[(k + 2) % 3] - a[(k + 2) % 3] * d[(k + 1) % 3] for k in range(3)]
            return a, unit((0, 0, 0), c)
        bad, fold_bad = [], []
        for e in E1:
            i = int((min(N1[k][0] for k in e[2]) + 1e-6) // 5.)
            want, got = frame(W[i][0], W[i][1]), frame(e[2], N1)
            if slots(e[2]) != slots(W[i][0]):
                fold_bad.append((W[i][0], e[2]))
            if want and not (got and par(want[0], got[0]) and par(want[1], got[1])):
                bad.append((W[i][0], e[2]))
        check("쐐기 접힘 꼴 %d 가지 1:%d — 자식이 카드의 접힘 꼴 그대로" % (len(W), ratio), E1 and not fold_bad, fold_bad[:2])
        check("쐐기 접힘 꼴 1:%d — 자식의 요소 좌표계(N1 · N2 · N4)가 부모와 나란하다" % ratio, E1 and not bad, bad[:2])
    # 자식은 리더가 읽은 쐐기처럼 담겨 있다 — 한 assemble 의 다음 단계가 두 걸음과 같은 요소를 낸다
    X = dict(enumerate(SHAPES["쐐기"][1], 1))
    for card in sorted({e for e, _ in W if len(set(e[:4])) == 3 and len(set(e[4:])) == 3 and set(e[:4]) == {1, 2, 3}})[:4]:
        t, y = deck(X, [("*ELEMENT_SOLID", 1, [card])]), "  - type: split\n    direction: z\n    divisions: 2\n"
        shape = lambda o: sorted(tuple(tuple(round(v, 5) for v in read(o)[0][i]) for i in e[2]) for e in read(o)[1]) if o else None
        one = shape(box.run(t, refine() + y)[1])
        two = shape(box.run(open(box.run(t, refine())[1]).read(), y)[1])
        check("쐐기 %s — refine 과 split 을 한 번에 돌린 요소 = 두 걸음" % (card,), one and one == two, (len(one or ()), len(two or ())))
    # 사면체 자식은 그 축을 지킬 수 없다 — 요소 축을 쓰는 이방성 재질(AOPT 0)일 때만 말한다
    ortho = lambda aopt: "*MAT_ORTHOTROPIC_ELASTIC\n%10d%10s%10s%10s%10s%10s%10s%10s\n%10s%10s%10s%10s\n%10d%10d%10d%10d%10d%10d\n%10d%10d%10d%10d%10d%10d" % (
        (1, "1.E-9", "1000.", "2000.", "3000.", "0.1", "0.1", "0.1", "500.", "500.", "500.", aopt) + (0, 0, 0, 1, 0, 0) + (0, 0, 0, 0, 1, 0))
    said = lambda log: [x.strip() for x in log.splitlines() if "[WARN]" in x and "재질축" in x]
    iso = "*MAT_ELASTIC\n         1  7.85E-9   210000.       0.3"
    A = ["%16.4f%16.4f%16.4f" % (1, 0, 0), "%16.4f%16.4f%16.4f" % (0, 1, 0)]
    for shape, warns in (("사면체", True), ("피라미드", True), ("쐐기", False)):
        card, X = SHAPES[shape]
        text = deck(dict(enumerate(X, 1)), [("*ELEMENT_SOLID", 7, [card])])
        assert iso in text
        for aopt, want in (("0.0", warns), ("", warns), ("2.0", False), ("-3.0", False)):
            rc, o, log = box.run(text.replace(iso, ortho(aopt)), refine())
            check("%s · *MAT_ORTHOTROPIC_ELASTIC AOPT 「%s」 — 재질축 경고 %s" % (shape, aopt, "한 줄(PID 7 · MID 1)" if want else "없음"),
                  rc == 0 and o and (len(said(log)) == 1 and "PID 7(MID 1 *MAT_ORTHOTROPIC_ELASTIC)" in said(log)[0] if want else not said(log)), said(log) or rc)
        rc, o, log = box.run(text, refine())
        check("%s · 등방 재질 — 말하지 않는다" % shape, rc == 0 and not said(log), said(log))
    card, X = SHAPES["사면체"]
    rc, o, log = box.run(deck(dict(enumerate(X, 1)), [("*ELEMENT_SOLID_ORTHO", 7, [card], A)]).replace(iso, ortho("0.0")), refine())
    check("사면체 · _ORTHO 덧카드가 축을 준다 — 말하지 않는다", rc == 0 and o and not said(log), said(log) or rc)


def part_f(box):
    print("\n[F] 빈 절점 칸 · 납작한 셸 — 까닭을 바르게 · rc 1")
    for card, cell in (((1, 2, 3, 4, 5, 6, 7, 0), "N8"), ((1, 2, 3, 4, 5, 6, 0, 0), "N7 · N8"), ((0, 2, 3, 4, 5, 6, 7, 8), "N1")):
        rc, o, log = box.run(deck(CUBE, [("*ELEMENT_SOLID", 4, [HEX, card])]), refine())
        line = last(log, "refine:", "ERROR")
        check("솔리드 %s — rc 1 · 「절점 칸이 비었다(%s)」" % (" ".join(map(str, card)), cell),
              rc == 1 and not o and any("절점 칸이 비었다(%s)" % cell in x and "첫 요소 2 · PID 4" in x for x in line), line)
    for ratio in (2, 3):
        for card, why in (((1, 2, 2, 2), "고유 절점 2 개로 접힌 셸"), ((1, 2, 1, 2), "고유 절점 2 개로 접힌 셸"), ((1, 1, 1, 1), "고유 절점 1 개로 접힌 셸"),
                          ((1, 2, 1, 3), "고유 절점 3 개로 접힌 셸"), ((1, 2, 0, 0), "절점 칸이 비었다(N3)")):
            rc, o, log = box.run(deck(CUBE, [("*ELEMENT_SHELL", 4, [(5, 6, 7, 8), card])]), refine(ratio))
            line = last(log, "refine:", "ERROR")
            check("셸 %s 1:%d — rc 1 · 「%s」 · 첫 요소 2 · PID 4" % (" ".join(map(str, card)), ratio, why), rc == 1 and not o and any(why in x and "첫 요소 2 · PID 4" in x for x in line), (rc, line))
    rc, o, log = box.run(deck(CUBE, [("*ELEMENT_SHELL", 4, [(5, 6, 7, 8), (1, 2, 3, 0)])]), refine())
    check("셸 1 2 3 0 은 삼각형 — rc 0 · 자식 4 + 4", rc == 0 and o and len(read(o)[1]) == 8, (rc, last(log, "ERROR")))


def part_g(box):
    print("\n[G] 한 파트의 요소가 주 덱과 인클루드에 나뉘었다 — rc 1 · 파일 이름 · flatten_includes")
    N = {**CUBE, **{8 + i: (x + 1, y, z) for i, (x, y, z) in CUBE.items() if i in (2, 3, 6, 7)}, 20: (1., 0., 2.), 21: (2., 0., 2.), 22: (2., 1., 2.), 23: (1., 1., 2.)}
    h2, h3 = (2, 10, 11, 3, 6, 14, 15, 7), (6, 14, 15, 7, 20, 21, 22, 23)
    full = deck(N, [("*ELEMENT_SOLID", 1, [HEX, h2]), ("*ELEMENT_SOLID", 2, [h3])])
    card = lambda e, p, n: "%8d%8d" % (e, p) + "".join("%8d" % v for v in n) + "\n"
    main = full.replace(card(2, 1, h2), "").replace("*PART", "*INCLUDE\nsub_mesh.k\n*PART", 1)
    inc = {"sub_mesh.k": "*KEYWORD\n*ELEMENT_SOLID\n" + card(2, 1, h2) + "*END\n"}
    ops = {"refine": (refine(), refine(2, "    target_pid: 1\n")), "split": ("  - type: split\n    direction: z\n    divisions: 2\n", "  - type: split\n    direction: z\n    divisions: 2\n    target_pid: 1\n"),
           "hex20": ("  - type: hex20\n", "  - type: hex20\n    target_pid: 1\n"),
           "disconnect": ("  - type: disconnect\n    mode: full\n    target_pid: 0\n", "  - type: disconnect\n    mode: full\n    target_pid: 1\n"),
           "fillet": ("  - type: fillet\n    radius: 0.2\n", "  - type: fillet\n    radius: 0.2\n    target_pid: 1\n"),
           "elform 23": (None, "  - type: elform\n    target_pid: 1\n    target_elform: \"23\"\n"),
           "squeeze": (None, "  - type: squeeze\n    target_pid: 1\n    direction: z\n    amount: 0.1\n")}
    for name, (every, one) in ops.items():
        for how, y in (("모든 파트", every), ("target_pid 1", one)):
            if not y:
                continue
            rc, o, log = box.run(main, y, files=inc)
            line = last(log, "ERROR")
            check("%s · %s — rc 1 · 산출 없음 · PID 1 · sub_mesh.k · flatten_includes" % (name, how),
                  rc == 1 and not o and any("PID 1 의 요소가 주 덱" in x and "sub_mesh.k" in x and "flatten_includes: true" in x for x in line), (rc, line))
    # 차수를 내리는 elform(중간절점 카드를 고친다) · replace
    rc, o, log = box.run(full, "  - type: hex20\n    target_pid: 1\n")
    up = open(o).read() if o else ""
    at = up.find("%8d%8d\n" % (2, 1))
    row = up[at:].split("\n")[:3]
    quad = up.replace("\n".join(row) + "\n", "").replace("*PART", "*INCLUDE\nsub_mesh.k\n*PART", 1)
    shell = deck({i: p for i, p in CUBE.items() if i < 5}, [("*ELEMENT_SHELL", 1, [(1, 2, 3, 4)])])
    for name, t, files, y in (("elform 2(내림)", quad, {"sub_mesh.k": "*KEYWORD\n*ELEMENT_SOLID\n" + "\n".join(row) + "\n*END\n"}, "  - type: elform\n    target_pid: 1\n    target_elform: \"2\"\n"),
                              ("replace", main, {**inc, "flat.k": deck(CUBE, [("*ELEMENT_SOLID", 1, [HEX])]), "bent.k": shell},
                               "  - type: replace\n    target_pid: 1\n    detail_flat: flat.k\n    shell_bent: bent.k\n    prestress: false\n")):
        rc, o, log = box.run(t, y, files=files)
        line = last(log, "ERROR")
        check("%s · target_pid 1 — rc 1 · 산출 없음 · PID 1 · sub_mesh.k" % name, at > 0 and rc == 1 and not o and any("PID 1 의 요소가 주 덱" in x and "sub_mesh.k" in x for x in line), (rc, line))
    rc, o, log = box.run(main, refine(), files=inc, head="flatten_includes: true\n")
    check("펼치면 rc 0 · 요소 24", rc == 0 and o and len(read(o)[1]) == 24, (rc, last(log, "ERROR")))
    rc, o, log = box.run(main, refine(2, "    target_pid: 2\n"), files=inc)
    check("나뉘지 않은 PID 2 만 고르면 rc 0", rc == 0 and o, (rc, last(log, "ERROR")))
    rc, o, log = box.run(main, "  - type: elform\n    target_pid: 1\n    target_elform: \"2\"\n", files=inc)
    check("elform 1 → 2(섹션만 바뀐다)는 그대로 rc 0", rc == 0 and o, (rc, last(log, "ERROR")))


def part_h(box):
    print("\n[H] fillet — 섞인 파트의 몸 안 절점을 겉 모서리로 보지 않는다")
    # 4 × 4 × 4 칸 — 가운데 여덟 칸을 피라미드 여섯씩으로 나누고, 그 칸끼리 맞닿은 면의 피라미드는 사면체 둘로 나눈다(사면체는 모두 몸 안)
    raw, E, whole = {}, [], []
    nd = lambda *p: raw.setdefault(tuple(map(float, p)), len(raw) + 1)
    for i, j, k in itertools.product(range(4), repeat=3):
        q = [nd(i + x, j + y, k + z) for x, y, z in CUBE.values()]
        whole.append(tuple(q))
        if not {i, j, k} <= {1, 2}:
            E.append(tuple(q))
            continue
        a = nd(i + .5, j + .5, k + .5)
        for t, f in enumerate(FACES):
            r = [q[v] for v in reversed(f)]
            if t % 2 != ((i, j, k)[t // 2] == 1):   # 바깥 육면체와 맞닿은 면
                E.append(tuple(r) + (a,) * 4)
            else:   # 두 칸이 같은 대각선을 쓰게 가장 작은 번호에서 가른다
                s = r.index(min(r))
                r = r[s:] + r[:s]
                E += [(r[0], r[1], r[2]) + (a,) * 5, (r[0], r[2], r[3]) + (a,) * 5]
    N = {v: k for k, v in raw.items()}
    kinds, F = collections.Counter(form(e) for e in E), surface(E)
    skin = {v for f, c in F.items() if c == 1 for v in f}
    assert kinds == {"육면체": 56, "피라미드": 24, "사면체": 48} and max(F.values()) == 2 and sum(c == 1 for c in F.values()) == 96
    y = "  - type: fillet\n    radius: 0.3\n    smooth_iter: 0\n    fix_jacobian: false\n"
    rc, o, log = box.run(deck(N, [("*ELEMENT_SOLID", 1, E)]), y)
    N1 = read(o)[0] if o else {}
    moved = {i for i in N1 if max(abs(a - b) for a, b in zip(N1[i], N[i])) > 1e-6}
    check("몸 안 절점은 제자리 · 겉 모서리는 옮긴다(육면체 56 · 피라미드 24 · 사면체 48)", rc == 0 and moved and not moved - skin, (rc, sorted(moved - skin)[:8], len(moved)))
    rc, o, log = box.run(deck({i: p for i, p in N.items() if any(i in e for e in whole)}, [("*ELEMENT_SOLID", 1, whole)]), y)
    N2 = read(o)[0] if o else {}
    off = [i for i in N2 if max(abs(a - b) for a, b in zip(N1.get(i, (9, 9, 9)), N2[i])) > 1e-6]
    check("옮긴 자리가 육면체만으로 채운 같은 상자와 같다", rc == 0 and N2 and not off, off[:6])

    tets = {i: SHAPES["사면체"][1][i - 1] for i in range(1, 5)}
    rc, o, log = box.run(deck(tets, [("*ELEMENT_SOLID", 1, [SHAPES["사면체"][0]])]), y + "    target_pid: 1\n")
    N3 = read(o)[0] if o else {}
    check("사면체뿐인 파트는 예전처럼 건너뛴다(절점 그대로)", rc == 0 and N3 and all(max(abs(a - b) for a, b in zip(N3[i], tets[i])) < 1e-9 for i in tets), (rc, N3))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    box = Box(os.path.abspath(sys.argv[1]))
    try:
        for part in (part_a, part_b, part_c, part_d, part_e, part_f, part_g, part_h):
            part(box)
    finally:
        shutil.rmtree(box.d, ignore_errors=True)
    print()
    if FAILS:
        print("--- 실패 %d건 ---" % len(FAILS))
        for f in FAILS:
            print("  " + f[:600])
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
