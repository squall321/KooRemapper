#!/usr/bin/env python3
# 2차 꼴이 없는 요소식(응집 · ALE · 음향 · 2차원 셸 · 사용자 정의)의 파트를 convert · elform 이 올리지 않는지 보는 회귀 시험
"""올릴 수 없는 ELFORM(2026-12-23).

왜 이 시험이 있나.

  파트를 적지 않은 convert hex20 · elform 23 은 응집 요소(ELFORM 19 ~ 22)의 파트까지 20 절점으로 올리고 섹션을 23 으로 바꿨다(rc 0). 접착층이 말없이 보통
  솔리드가 된다. ALE · 오일러(5 · 6 · 7 · 11 · 12), 음향(8 · 14), 2차원 셸(12 ~ 15 …), 응집 셸(±29 · 46 · 47)도 같았고, 사용자 정의(101 ~ 105)는 덧카드가 남은
  깨진 섹션이 됐다. Vol_I 의 *SECTION_SOLID · *SECTION_SHELL 에 그 요소식의 2차 꼴은 없다.

무엇을 보나(덱 — 세 겹으로 쌓은 파트 1 · 2 · 3, 가운데 2 의 ELFORM 을 바꿔 가며).
  E-1 ★hex20 모든 파트 — 파트 2 의 카드 · 섹션은 바이트 그대로 · 1 · 3 만 20 절점 · [WARN] 에 PID 와 까닭 · 맞닿은 면의 이어지지 않는 중간절점 8 개
  E-2 ★그 파트를 짚으면(하나 · 목록) rc 1 · 출력 없음 · 글에 PID · ELFORM · 길
  E-3 ★ELFORM 마다 — 2차 꼴이 없는 것은 그대로, 1차 보통 요소식은 전처럼 올린다(솔리드 · 사면체 · 셸)
  E-4 ★elform 23 · 17 · 24 도 같다. 101 ~ 105 를 짚은 elform 은 전처럼 건너뛰고 rc 0(F4-2)
  E-5 quad8 에 elform 55(2차원 8 절점)를 주면 2차원 파트도 올린다
  E-6 섹션을 못 읽어도(매개변수) 응집 재질이면 그대로 둔다 · 같은 실행의 elform 이 먼저 1차 요소식을 준 파트는 올린다
  E-8 ★1차 요소식을 모든 파트에(elform 1 · 13 · 2 · 4) 주어도 그 파트의 섹션은 그대로 · [WARN]. 짚어 적으면 바꾼다(F4-2 · G1-1) · 같은 갈래끼리(19 → 20)는 바꾼다.
      거꾸로 응집 요소식을 모든 파트에(elform 20 · 46) 주면 응집 파트만 바꾸고 보통 파트는 그대로 · [WARN](★2026-12-26 — 예전엔 보통 파트까지 응집 요소가 됐다)
  E-7 단독 convert 도 assemble 과 같은 산출 · 덱이 응집 파트뿐이면 아무것도 안 바뀌고 rc 0

usage: test_convert_first_order_only.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def card(vals, w=10):
    return "".join(str(v).rjust(w) for v in vals)


def deck(kind, ef, mat="*MAT_ELASTIC", par=False, only=False):
    """kind — hex · tet · quad · tri. 파트 p 는 z = p-1 ~ p 의 한 겹(셸은 x 로 나란히)."""
    solid = kind in ("hex", "tet")
    L = ["*KEYWORD"]
    if par:
        L += ["*PARAMETER", "I ef      " + str(ef).rjust(10)]
    if solid:
        pts = [(x, y, z) for z in range(4) for y in (0, 1) for x in (0, 1)]
    else:
        pts = [(x, y, 0) for x in range(4) for y in (0, 1)]
    L += ["*NODE"] + [card([i + 1], 8) + "".join("%16.6f" % c for c in p) for i, p in enumerate(pts)]
    L += ["*ELEMENT_SOLID" if solid else "*ELEMENT_SHELL"]
    for p in (2,) if only else (1, 2, 3):
        o = 4 * (p - 1) if solid else 2 * (p - 1)
        n = {"hex": (1, 2, 4, 3, 5, 6, 8, 7), "tet": (1, 2, 3, 5, 5, 5, 5, 5), "quad": (1, 3, 4, 2), "tri": (1, 3, 4, 4)}[kind]
        L.append(card([p, p] + [o + v for v in n], 8))
    for p in (1, 2, 3):
        e = (ef if p == 2 else 2) if not (par and p == 2) else "&ef"
        L += ["*PART", "p%d" % p, card([p, p, p]), "*SECTION_SOLID" if solid else "*SECTION_SHELL", card([p, e])]
        if not solid:
            L.append(card(["1.0"] * 4))
        if p == 2 and 101 <= abs(ef) <= 105:
            L += [card([1, 3, 0, 0, 0, 0, 0, 0]), card(["0.0"] * 5)]
        L += [mat if p == 2 else "*MAT_ELASTIC", card([p, "1.0E-9", "1000.0", "0.3"])]
        if p == 2 and mat != "*MAT_ELASTIC":
            L.append(card(["1.0"] * 5))
    return "\n".join(L + ["*END", ""])


class Box:
    def __init__(self, binary, root):
        self.b, self.root, self.n = binary, root, 0

    def run(self, src, ops, cmd="assemble"):
        self.n += 1
        d = os.path.join(self.root, "c%d" % self.n)
        os.makedirs(d)
        with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
            f.write(src)
        with open(os.path.join(d, "c.yaml"), "w", newline="\n") as f:
            f.write("base_model: m.k\noutput: o\noperations:\n" + ops)
        p = subprocess.run([self.b, cmd, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL)
        path = os.path.join(d, "o.k")
        return p.returncode, p.stdout + p.stderr, open(path, encoding="utf-8").read() if os.path.exists(path) else None


def sections(t):
    L = (t or "").split("\n")
    return {int(L[i + 1][:10]): L[i + 1][10:20].strip() for i, l in enumerate(L) if l.startswith("*SECTION_S") and "_TITLE" not in l}


def nodes(t):
    out, on = 0, False
    for l in (t or "").split("\n"):
        if l.startswith("*"):
            on = l.strip() == "*NODE"
        elif on and l.strip() and l[0] != "$":
            out += 1
    return out


def cards(t):
    """EID → 그 요소의 줄들(파트 · 절점). 한 줄 꼴과 여러 줄 꼴을 다 담는다."""
    out, on, cur = {}, False, None
    for l in (t or "").split("\n"):
        if l.startswith("*"):
            on, cur = l.startswith("*ELEMENT_S"), None
            many = l.strip().endswith("_H20")
            continue
        if not on or not l.strip() or l[0] == "$":
            continue
        f = l.split()
        if len(f) == 2:
            cur = int(f[0])
            out[cur] = f[1:]
        elif cur is not None and (many or len(out[cur]) < 11):
            out[cur] += f
        else:
            out[int(f[0])] = f[1:]
    return out


def op(kind, pid=None, ef=None):
    s = "  - type: %s\n" % kind.split()[0]
    if " " in kind:
        s += "    target_elform: %s\n" % kind.split()[1]
    if pid is not None:
        s += "    target_pid%s: %s\n" % ("s" if isinstance(pid, list) else "", pid)
    if ef is not None:
        s += "    elform: %d\n" % ef
    return s


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    root = tempfile.mkdtemp(prefix="first_order_only_")
    try:
        x = Box(os.path.abspath(sys.argv[1]), root)
        src = deck("hex", 19)
        # E-1 — 모든 파트
        for what in ("hex20", "elform 23"):
            rc, out, t = x.run(src, op(what))
            c = cards(t)
            check("E-1 ★%s 모든 파트 — 응집 파트 2 의 카드 · 섹션 그대로 · 1 · 3 만 20 절점 · 23" % what,
                  rc == 0 and c.get(2) == cards(src)[2] and len(c.get(1, [])) == 21 and len(c.get(3, [])) == 21 and
                  sections(t) == {1: "23", 2: "19", 3: "23"}, (rc, sections(t), c, out[-300:]))
            w = [l for l in out.splitlines() if "[WARN]" in l and "PID 2" in l]
            check("E-1 ★%s — [WARN] 에 PID 2 · 응집 · 까닭" % what, len(w) >= 1 and "응집 요소식(ELFORM 19 ~ 22)" in w[0] and "2차" in w[0], out[-400:])
            check("E-1 ★%s — 맞닿은 면의 이어지지 않는 새 중간절점 8 개를 말한다 · 새 절점 24" % what,
                  any("[WARN]" in l and "중간절점 8 개" in l for l in out.splitlines()) and nodes(t) == 16 + 24, (nodes(t), out[-400:]))
        # E-2 — 그 파트를 짚는다
        for what in ("hex20", "elform 23"):
            for pid in (2, [2], [1, 2]):
                rc, out, t = x.run(src, op(what, pid))
                e = [l for l in out.splitlines() if "[ERROR]" in l]
                check("E-2 ★%s target %s — rc 1 · 출력 없음 · PID 2 · ELFORM 19 · 길" % (what, pid),
                      rc == 1 and t is None and e and "PID 2" in e[0] and "ELFORM 19" in e[0] and "elform" in e[0], (rc, out[-400:]))
            rc, out, t = x.run(src, op(what, [1, 3]))
            check("E-2 %s target [1, 3] — 전처럼 rc 0 · 파트 2 는 말하지 않는다" % what,
                  rc == 0 and sections(t) == {1: "23", 2: "19", 3: "23"} and "PID 2)" not in out, (rc, out[-300:]))
        # E-3 · E-4 — ELFORM 마다
        table = (("hex", "hex20", "elform 23", "23", (-19, 19, 20, -21, 21, 22, 5, 6, 7, 8, 11, 12, 14), (1, 2, 3, -1, -2, 9, 18, -18, 62, 99)),
                 ("tet", "tet10", "elform 17", "17", (5, 7, 8, 11, 12, 14), (4, 10, 13, 60)),
                 ("quad", "quad8", "elform 23", "23", (29, -29, 46, 47, 12, 13, 14, 15, 43, 44, 52, 55), (2, 5, 9, 16, -16, 25)),
                 ("tri", "tria6", "elform 24", "24", (29, 12, 13, 14, 15), (2, 4, 17, 18)))
        for kind, conv, elf, up, keep, lift in table:
            for what in (conv, elf):
                bad = []
                for ef in keep + lift:
                    s0 = deck(kind, ef)
                    rc, out, t = x.run(s0, op(what))
                    want = {1: up, 2: str(ef) if ef in keep else up, 3: up}
                    same = cards(t).get(2) == cards(s0)[2]
                    told = any("[WARN]" in l and "PID 2" in l for l in out.splitlines())
                    if rc != 0 or sections(t) != want or same != (ef in keep) or told != (ef in keep):
                        bad.append((ef, rc, sections(t), same, told))
                    if ef in keep:
                        rc, out, t = x.run(s0, op(what, 2))
                        if rc != 1 or t is not None or "ELFORM %d" % ef not in out:
                            bad.append((ef, "named", rc))
                check("%s ★%s — 2차 꼴이 없는 %d 가지는 그대로(짚으면 rc 1) · 보통 요소식 %d 가지는 올린다" %
                      ("E-3" if what == conv else "E-4", what, len(keep), len(lift)), not bad, bad)
        # 사용자 정의 101 ~ 105
        for kind, conv, elf in (("hex", "hex20", "elform 23"), ("tet", "tet10", "elform 17"), ("quad", "quad8", "elform 23")):
            s0 = deck(kind, 101)
            rc, out, t = x.run(s0, op(conv))
            check("E-3 ★%s — 사용자 정의(101)의 파트는 그대로 · [WARN]" % conv,
                  rc == 0 and sections(t).get(2) == "101" and cards(t).get(2) == cards(s0)[2] and "PID 2" in out, (rc, sections(t), out[-300:]))
            rc, out, t = x.run(s0, op(conv, 2))
            check("E-3 ★%s target 2(101) — rc 1 · 출력 없음" % conv, rc == 1 and t is None and "PID 2" in out, (rc, out[-300:]))
            rc, out, t = x.run(s0, op(elf, 2))
            check("E-4 %s target 2(101) — 전처럼 건너뛰고 rc 0(F4-2)" % elf, rc == 0 and sections(t).get(2) == "101" and "[WARN]" in out, (rc, out[-300:]))
        # E-5 — 2차원 8 절점 요소식을 준다
        s0 = deck("quad", 13)
        rc, out, t = x.run(s0, op("quad8", 2, 55))
        check("E-5 ★quad8 target 2(ELFORM 13) · elform 55 — 올린다", rc == 0 and sections(t).get(2) == "55" and len(cards(t).get(2, [])) == 9, (rc, sections(t), out[-300:]))
        s0 = deck("quad", 29)
        rc, out, t = x.run(s0, op("quad8", 2, 55))
        check("E-5 ★quad8 target 2(응집 29) · elform 55 — rc 1", rc == 1 and t is None, (rc, out[-300:]))
        rc, out, t = x.run(s0, op("elform hex20", 2))
        check("E-5 솔리드 별칭(hex20)을 응집 셸 파트에 — 전처럼 건너뛰고 rc 0", rc == 0 and sections(t).get(2) == "29" and "솔리드 별칭" in out, (rc, out[-300:]))
        # E-6 — 섹션을 못 읽는다 · 앞 단계가 요소식을 바꿨다
        s0 = deck("hex", 19, mat="*MAT_COHESIVE_ELASTIC", par=True)
        rc, out, t = x.run(s0, op("hex20"))
        check("E-6 ★섹션이 매개변수고 재질이 응집 — 그대로 두고 [WARN]", rc == 0 and cards(t).get(2) == cards(s0)[2] and "PID 2" in out, (rc, out[-400:]))
        rc, out, t = x.run(src, op("elform 1", 2) + op("hex20"))
        check("E-6 ★앞 단계의 elform 1 뒤 hex20 — 파트 2 도 올린다", rc == 0 and sections(t) == {1: "23", 2: "23", 3: "23"} and len(cards(t).get(2, [])) == 21,
              (rc, sections(t), out[-400:]))
        # E-7 — 단독 · 응집 파트뿐인 덱
        rc, out, t = x.run(src, op("hex20"))
        rc2, out2, t2 = x.run(src, op("hex20"), "convert")
        check("E-7 ★단독 convert = assemble · [WARN] 도 난다", rc == rc2 == 0 and t == t2 and "응집 요소식" in out2, (rc2, out2[-300:]))
        rc2, out2, t2 = x.run(src, op("hex20", 2), "convert")
        check("E-7 ★단독 convert target 2 — rc 1 · 출력 없음", rc2 == 1 and t2 is None and "ELFORM 19" in out2, (rc2, out2[-300:]))
        s0 = deck("hex", 19, only=True)
        rc, out, t = x.run(s0, op("hex20"))
        check("E-7 ★응집 파트뿐인 덱 — 아무것도 안 바뀌고 rc 0 · [WARN]", rc == 0 and cards(t) == cards(s0) and sections(t)[2] == "19" and nodes(t) == 16 and
              "응집 요소식" in out, (rc, out[-300:]))
        # E-8 — 1차 요소식을 모든 파트에
        for kind, to, keep, lift, pair in (("hex", 1, (-19, 19, 20, -21, 21, 22, 5, 6, 7, 8, 11, 12, 14), (2, 3, -1, -2, 9, 18, 62, 99), ((19, 20), (5, 11), (8, 14))),
                                           ("tet", 13, (5, 7, 8, 11, 12, 14), (4, 10, 60), ()),
                                           ("quad", 2, (29, -29, 46, 47, 12, 13, 14, 15, 43, 44, 52, 55), (5, 9, 16, -16, 25), ((29, 46), (12, 13))),
                                           ("tri", 4, (29, 12, 13, 14, 15), (2, 17, 18), ())):
            bad = []
            for ef in keep + lift:
                s0 = deck(kind, ef)
                rc, out, t = x.run(s0, op("elform %d" % to))
                told = [l for l in out.splitlines() if "[WARN]" in l and "PID 2" in l]
                if (rc != 0 or sections(t) != {1: str(to), 2: str(ef) if ef in keep else str(to), 3: str(to)} or cards(t) != cards(s0) or
                        bool(told) != (ef in keep) or (told and "target_pid" not in told[0]) or "중간절점" in out):
                    bad.append((ef, rc, sections(t), told))
                rc, out, t = x.run(s0, op("elform %d" % to, 2))
                if rc != 0 or sections(t) != {1: "2", 2: str(to), 3: "2"}:
                    bad.append((ef, "짚음", rc, sections(t)))
            check("E-8 ★%s 모든 파트 elform %d — 갈래가 다른 %d 가지는 섹션 그대로 · [WARN] · 보통 %d 가지는 바꾼다 · 짚으면 다 바꾼다" % (kind, to, len(keep), len(lift)), not bad, bad)
            bad = []
            for a, b in pair:
                rc, out, t = x.run(deck(kind, a), op("elform %d" % b))
                coh = b in (20, 46)   # 응집 요소식 — 보통 파트(PID 1 · 3)는 그대로 두고 말한다
                rest = "2" if coh else str(b)
                told = "응집 파트에만" in out and "target_pid" in out
                if rc != 0 or sections(t) != {1: rest, 2: str(b), 3: rest} or told != coh:
                    bad.append((a, b, rc, sections(t), out[-200:]))
            check("E-8 %s — 같은 갈래끼리(%s)는 모든 파트여도 바꾼다" % (kind, " · ".join("%d → %d" % p for p in pair) or "없음"), not bad, bad)
        s0 = deck("hex", 19, mat="*MAT_COHESIVE_ELASTIC", par=True)
        rc, out, t = x.run(s0, op("elform 1"))
        check("E-8 ★섹션이 매개변수고 재질이 응집 — 섹션 줄 그대로 · [WARN]", rc == 0 and sections(t) == {1: "1", 2: "&ef", 3: "1"} and "PID 2" in out, (rc, sections(t), out[-400:]))
        rc, out, t = x.run(deck("hex", 101), op("elform 1"))
        check("E-8 사용자 정의(101)는 전처럼 건너뛴다(F4-2)", rc == 0 and sections(t) == {1: "1", 2: "101", 3: "1"}, (rc, sections(t)))
        rc, out, t = x.run(src, op("elform 1"))
        rc2, out2, t2 = x.run(src, op("elform 1"), "elform")
        check("E-8 ★단독 elform = assemble · [WARN] 도 난다", rc == rc2 == 0 and t == t2 and "응집 요소식" in out2, (rc2, out2[-300:]))
        rc, out, t = x.run(src, op("elform 1") + op("elform 2", 2) + op("elform 3"))
        check("E-8 앞 단계가 보통 요소식을 준 파트는 다음의 모든 파트 elform 이 바꾼다", rc == 0 and sections(t) == {1: "3", 2: "3", 3: "3"}, (rc, sections(t), out[-300:]))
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
