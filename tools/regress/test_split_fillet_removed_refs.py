#!/usr/bin/env python3
# split · fillet 이 쪼개 지운 부모를 가리키는 카드 — 목록 멤버는 자식 번호들로 바꾸고 요소 하나를 가리키는 칸은 rc 1 · 목록인지 보는 회귀 시험(사용자 결정 Q1)
"""split · fillet 의 지운 부모를 가리키는 카드(2026-12-12 · 사용자 결정 Q1 · 10차 재검토 R1).

왜 이 시험이 있나.

  split 과 fillet 의 야코비안 고침(뒤집힌 육면체 → 사면체)은 부모를 지우고 자식을 새 번호로 짓는다. 지운 부모를 가리키는 카드(`*SET_SOLID` ·
  `*DATABASE_HISTORY_SOLID` · `*DEFINE_ELEMENT_DEATH_SOLID` …)를 원문 그대로 실어 없는 요소를 가리키는 덱을 rc 0 으로 냈다 — 합친 판의
  `info --strict`(K5-i)가 그 산출을 rc 1 로 거절했다. 결정 Q1 — 「*SET_SOLID 같은 목록 멤버는 부모 자리에 자식 번호들을 넣고, 이력 · 죽임 ·
  초기 응력처럼 요소 하나를 가리키는 칸만 rc 1 과 목록을 낸다(새 동작).」 refine · meshfix · 이월 적용의 K3(가리키면 rc 1 · 목록)는 그대로다.
  목록 · 칸의 경계는 정본 idrefs 의 요소 축 — 목록 = *SET_SOLID · _TSHELL(· _SHELL · _BEAM)의 멤버, 칸 = *DATABASE_HISTORY_* 맨 키워드의 칸 ·
  *DEFINE_ELEMENT_DEATH_* Card 1 칸 1 · *INITIAL_STRESS_* 세트마다 Card 1 칸 1. 칸 뜻을 단정하지 못한 블록(_GENERATE …) · 인클루드 안의 카드 ·
  자식 없이 지운 부모를 가리키는 카드도 고쳐 쓰지 못해 rc 1 이다.

무엇을 보나(덱 — PID 1 · 2 육면체 판 · PID 3 셸 판 · split 은 PID 1 의 EID 1-9 를 둘로).
  Q-1 ★목록 — *SET_SOLID 「1 2 3 10」 → rc 0 · 1 · 2 · 3 은 없고 10 은 그대로 · 자식 여섯(PID 1 솔리드) · 글 「목록 멤버 3 곳」 · strict rc 0
  Q-2 ★_TITLE · 쉼표 꼴 목록 「1,2,10」 → 자식 번호로 · strict rc 0
  Q-3 ★칸 — *DATABASE_HISTORY_SOLID 5 → rc 1 · 목록에 그 키워드 · 산출 없음
  Q-4 ★칸 — *DEFINE_ELEMENT_DEATH_SOLID 6 → rc 1
  Q-5 ★칸 — *INITIAL_STRESS_SOLID(요소 4) → rc 1
  Q-6 족이 다른 같은 번호(*SET_SHELL 1)는 다른 요소 — 그대로 · rc 0 · 고친 목록 없음
  Q-7 ★칸 뜻을 단정하지 못한 *SET_SOLID_GENERATE → rc 1(「증명할 수 없다」)
  Q-8 쪼개지 않는 요소만 가리키는 카드는 바이트 그대로
  Q-9 ★split → split(한 assemble) — 목록이 손자 열둘 · 두 걸음과 같은 멤버 수 · strict rc 0
  Q-10 ★fillet(뒤집힌 육면체 → 사면체 다섯) — *SET_SOLID 「1 2」 의 2 가 사면체 자식 다섯으로 · strict rc 0
  Q-11 ★fillet — *DATABASE_HISTORY_SOLID 2 → rc 1
  Q-12 ★인클루드 안의 목록 → rc 1(「인클루드 안의 카드는 고쳐 쓰지 못한다」) · flatten_includes: true 면 rc 0 · 자식 번호로
  Q-13 refine 은 K3 그대로 — *SET_SOLID 1 → rc 1(「지운 요소 … 가리키는 카드가 있다」)
  Q-14 결정 Q1 밖의 보수 규칙(2026-12-14 U2 결정 — 동작은 12-12 판 그대로, 설명서 §39 에 적은 것을 박는다)
       a *SET_SOLID_GENERATE 가 쪼갠 범위 밖(9000-9010)만 가리켜도 rc 1 · b *SET_SOLID_GENERAL → rc 1 ·
       c 카드 꼴이 맞지 않는 *INITIAL_STRESS_SOLID_SET(NINT 1 인데 응력 줄 없음) → rc 1 · d *INITIAL_STRAIN_SOLID → rc 1 ·
       e 꼴이 맞는 *INITIAL_STRESS_SOLID_SET 은 세트를 가리킨다 — rc 0 · 그 세트의 멤버가 자식 넷 · 응력 카드 그대로 · strict rc 0
  시작 판(69b52a1f)에서 빨강 — ★.

usage: test_split_fillet_removed_refs.py <KooRemapper 바이너리>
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
CA = MV.CA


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


SPLIT = "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n"
FILLET = "  - type: fillet\n    target_pid: 1\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n    pid_refs: warn\n"
REFINE = "  - type: refine\n    target_pid: 1\n    ratio: 2\n"


def go(binary, root, tag, deck, ops, files=(), head=""):
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "m.k"), deck)
    for n, t in files:
        write(os.path.join(d, n), t)
    write(os.path.join(d, "c.yaml"), "base_model: m.k\noutput: o\n" + head + "material:\n  E: 210000.0\n  nu: 0.3\noperations:\n" + ops)
    rc, out = run(binary, d, "assemble", "c.yaml")
    p = os.path.join(d, "o.k")
    text = open(p, encoding="utf-8", errors="replace").read() if rc == 0 and os.path.exists(p) else ""
    rs = run(binary, d, "info", "o.k", "--strict")[0] if text else 1
    return rc, out, text, rs, os.path.exists(p)


def members(text, kw):
    """`kw` 블록들의 멤버(제목 · SID 카드 뒤 · 쉼표 · 10 칸)."""
    out, cur, k = [], None, 0
    for l in text.split("\n"):
        if l.startswith("*"):
            cur = l.split()[0].upper()
            k = 0
            continue
        if cur != kw or l.startswith("$") or not l.strip():
            continue
        k += 1
        skip = 2 if kw.endswith("_TITLE") else 1
        if k <= skip:
            continue
        cells = l.split(",") if "," in l else [l[q:q + 10] for q in range(0, len(l), 10)]
        out += [int(c) for c in cells if c.strip()]
    return out


def solids(text):
    xyz, elems = CA.parse(text)
    return {eid: pid for kw, eid, pid, nodes, ex in elems if kw.startswith("*ELEMENT_SOLID")}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="split_refs_")
    base = MV.deck()
    end = lambda extra: base.replace("*END", extra + "*END")
    try:
        rc, out, t, rs, _ = go(binary, root, "q1", end("*SET_SOLID\n        77\n         1         2         3        10\n"), SPLIT)
        m, s = members(t, "*SET_SOLID"), solids(t)
        kids = [x for x in m if x not in (10,)]
        check("Q-1 ★목록 — *SET_SOLID 1 2 3 10 → 자식 여섯 + 10 · 글 「목록 멤버 3 곳」 · strict rc 0",
              rc == 0 and not ({1, 2, 3} & set(m)) and 10 in m and len(kids) == 6 and all(s.get(x) == 1 for x in kids) and "목록 멤버 3 곳" in out
              and rs == 0, (rc, m, out[-400:], rs))
        rc, out, t, rs, _ = go(binary, root, "q2", end("*SET_SOLID_TITLE\nmy set\n        78\n1,2,10\n"), SPLIT)
        m, s = members(t, "*SET_SOLID_TITLE"), solids(t)
        check("Q-2 ★_TITLE · 쉼표 꼴 목록 1,2,10 → 자식 넷 + 10 · strict rc 0",
              rc == 0 and not ({1, 2} & set(m)) and 10 in m and len(m) == 5 and all(s.get(x) == 1 for x in m if x != 10) and rs == 0, (rc, m, out[-300:], rs))
        for k, (tag, extra, kw) in enumerate((
                ("q3", "*DATABASE_HISTORY_SOLID\n       5\n", "*DATABASE_HISTORY_SOLID"),
                ("q4", "*DEFINE_ELEMENT_DEATH_SOLID\n       6\n", "*DEFINE_ELEMENT_DEATH_SOLID"),
                ("q5", "*INITIAL_STRESS_SOLID\n         4         1         0         0\n" + "%10.1f" % 0.0 * 7 + "\n", "*INITIAL_STRESS_SOLID")), 3):
            rc, out, t, rs, wrote = go(binary, root, tag, end("*SET_SOLID\n        77\n         1\n" + extra), SPLIT)
            check("Q-%d ★칸 — %s → rc 1 · 목록에 그 키워드 · 「요소 하나를 가리키는 칸」 · 산출 없음" % (k, kw),
                  rc == 1 and kw in out and "요소 하나를 가리키는 칸" in out and not wrote, (rc, out[-400:]))
        rc, out, t, rs, _ = go(binary, root, "q6", end("*SET_SHELL\n        79\n         1\n"), SPLIT)
        check("Q-6 족이 다른 같은 번호(*SET_SHELL 1 — 이 덱에 셸 1 은 없다 · 입력부터 strict 대상)는 그대로 · rc 0",
              rc == 0 and members(t, "*SET_SHELL") == [1] and "목록 멤버" not in out, (rc, out[-300:]))
        rc, out, t, rs, wrote = go(binary, root, "q7", end("*SET_SOLID_GENERATE\n        80\n         1         3\n"), SPLIT)
        check("Q-7 ★*SET_SOLID_GENERATE(칸 뜻을 단정하지 못함) → rc 1 · 「증명할 수 없다」 · 산출 없음",
              rc == 1 and "증명할 수 없다" in out and not wrote, (rc, out[-300:]))
        keep = "*SET_SOLID\n        81\n        10        11\n"
        rc, out, t, rs, _ = go(binary, root, "q8", end(keep), SPLIT)
        check("Q-8 쪼개지 않는 요소만 가리키는 목록은 바이트 그대로", rc == 0 and keep in t and rs == 0, (rc, out[-300:]))
        rc, out, t, rs, _ = go(binary, root, "q9", end("*SET_SOLID\n        77\n         1         2         3\n"), SPLIT + SPLIT)
        d2 = os.path.join(root, "q9b")
        os.makedirs(d2)
        write(os.path.join(d2, "m.k"), end("*SET_SOLID\n        77\n         1         2         3\n"))
        write(os.path.join(d2, "a.yaml"), "base_model: m.k\noutput: a\noperations:\n" + SPLIT)
        write(os.path.join(d2, "b.yaml"), "base_model: a.k\noutput: b\noperations:\n" + SPLIT)
        ra = run(binary, d2, "assemble", "a.yaml")[0]
        rb = run(binary, d2, "assemble", "b.yaml")[0] if ra == 0 else 1
        tb = open(os.path.join(d2, "b.k")).read() if rb == 0 else ""
        m, s = members(t, "*SET_SOLID"), solids(t)
        check("Q-9 ★split → split — 목록이 손자 열둘(PID 1) · 두 걸음과 같은 멤버 수 · strict rc 0",
              rc == 0 and len(m) == 12 and all(s.get(x) == 1 for x in m) and rb == 0 and len(members(tb, "*SET_SOLID")) == 12 and rs == 0,
              (rc, m, rb, out[-300:]))
        # 맨 육면체 하나 + 뒤집힌 육면체 하나(EID 2) — test_chain_added_elements 의 inv_ortho 덱에서 ORTHO 덧카드(A · D 줄)를 뗀 꼴
        inv = CA.deck("inv_ortho").replace("*ELEMENT_SOLID_ORTHO", "*ELEMENT_SOLID")
        inv = "\n".join(l for l in inv.split("\n") if l != CA.A_LINE and l != CA.D_LINE)
        rc, out, t, rs, _ = go(binary, root, "q10", inv.replace("*END", "*SET_SOLID\n        77\n         1         2\n*END"), FILLET)
        m, s = members(t, "*SET_SOLID"), solids(t)
        check("Q-10 ★fillet — *SET_SOLID 1 2 의 2 가 사면체 자식 다섯으로 · strict rc 0",
              rc == 0 and 1 in m and 2 not in m and len(m) == 6 and all(x in s for x in m) and rs == 0, (rc, m, out[-300:], rs))
        rc, out, t, rs, wrote = go(binary, root, "q11", inv.replace("*END", "*DATABASE_HISTORY_SOLID\n       2\n*END"), FILLET)
        check("Q-11 ★fillet — *DATABASE_HISTORY_SOLID 2 → rc 1 · 산출 없음", rc == 1 and "*DATABASE_HISTORY_SOLID" in out and not wrote, (rc, out[-300:]))
        inc = "*KEYWORD\n*SET_SOLID\n        77\n         1         2\n*END\n"
        rc, out, t, rs, wrote = go(binary, root, "q12", end("*INCLUDE\nsets.k\n"), SPLIT, files=(("sets.k", inc),))
        check("Q-12a ★인클루드 안의 목록 → rc 1 · 「인클루드 안의 카드는 고쳐 쓰지 못한다」", rc == 1 and "인클루드 안의 카드는 고쳐 쓰지 못한다" in out and not wrote,
              (rc, out[-300:]))
        rc, out, t, rs, _ = go(binary, root, "q12b", end("*INCLUDE\nsets.k\n"), SPLIT, files=(("sets.k", inc),), head="flatten_includes: true\n")
        m = members(t, "*SET_SOLID")
        check("Q-12b flatten_includes: true → rc 0 · 목록이 자식 넷으로 · strict rc 0", rc == 0 and len(m) == 4 and not ({1, 2} & set(m)) and rs == 0,
              (rc, m, out[-300:]))
        rc, out, t, rs, wrote = go(binary, root, "q13", end("*SET_SOLID\n        77\n         1\n"), REFINE)
        check("Q-13 refine 은 K3 그대로 — *SET_SOLID 1 → rc 1 · 「지운 요소」 · 산출 없음", rc == 1 and "지운 요소" in out and not wrote, (rc, out[-300:]))
        st = "%10.1f" % 0.0 * 7 + "\n"
        for tag, extra, kw in (
                ("a", "*SET_SOLID_GENERATE\n        80\n      9000      9010\n", "*SET_SOLID_GENERATE"),
                ("b", "*SET_SOLID_GENERAL\n        81\nPART               2\n", "*SET_SOLID_GENERAL"),
                ("c", "*SET_SOLID\n       100\n         1         2\n*INITIAL_STRESS_SOLID_SET\n       100         1         0\n",
                 "*INITIAL_STRESS_SOLID_SET"),
                ("d", "*INITIAL_STRAIN_SOLID\n      9000         1         0\n" + "%10.1f" % 0.0 * 6 + "\n", "*INITIAL_STRAIN_SOLID")):
            rc, out, t, rs, wrote = go(binary, root, "q14" + tag, end(extra), SPLIT)
            check("Q-14%s 결정 Q1 밖 — %s → rc 1 · 「증명할 수 없다」 · 산출 없음" % (tag, kw),
                  rc == 1 and kw in out and "증명할 수 없다" in out and not wrote, (rc, out[-300:]))
        iss = "*INITIAL_STRESS_SOLID_SET\n       100         1         0         0\n" + st
        rc, out, t, rs, _ = go(binary, root, "q14e", end("*SET_SOLID\n       100\n         1         2\n" + iss), SPLIT)
        m, s = members(t, "*SET_SOLID"), solids(t)
        check("Q-14e 꼴이 맞는 *INITIAL_STRESS_SOLID_SET 은 세트를 가리킨다 — rc 0 · 세트 멤버가 자식 넷 · 응력 카드 그대로 · strict rc 0",
              rc == 0 and len(m) == 4 and not ({1, 2} & set(m)) and all(s.get(x) == 1 for x in m) and iss in t and rs == 0, (rc, m, out[-300:], rs))
    finally:
        shutil.rmtree(root, ignore_errors=True)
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
