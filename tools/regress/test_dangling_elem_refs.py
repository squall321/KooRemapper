#!/usr/bin/env python3
# 없는 요소를 가리키는 세트 · 이력 · 초기응력 · 요소 죽임을 `info --strict` 가 족마다 잡는지 · 있는 요소 · 못 읽는 꼴에서는 조용한지 보는 회귀 시험
"""**없는 요소를 가리키는 카드** — `info --strict` 가 잡는가 (2026-12-12 · δ8b · 사용자 결정 K5-i (나)).

왜 이 시험이 있나.

  `info --strict` 의 참조 무결성은 세트 SID · 요소→파트→섹션 · 재질 · 절점만 보았고 요소 번호는 아무도 보지 않았다 — `*SET_SOLID` 가 없는
  요소 9999 를, `*DEFINE_ELEMENT_DEATH_SOLID` 가 없는 요소 8888 을 가리킨 덱이 「참조 무결성 OK」 · rc 0 이었다(탐침 · 옛 판). meshfix ·
  refine 이 지운 요소를 가리키는 카드를 싣던 덱도 그래서 못 잡았다. 이제 번호 참조 정본(`parser/IdRefs`)의 요소 축 — `*SET_SOLID`·`_SHELL`·
  `_BEAM`·`_TSHELL` 멤버 · `*DATABASE_HISTORY_*` · `*INITIAL_STRESS_SOLID`·`_SHELL` · 요소 죽임 — 이 그 족에 정의가 없는 요소를 가리키면
  「정의되지 않은 것을 가리키는 카드」 로 센다. 줄 꼴 `  line N <키워드>: 요소 <번호> 이 정의되지 않았습니다` 는 플랫폼 정규식 계약 그대로다
  (한 줄에 여럿이면 절점처럼 한 건 「요소 N개 — 첫째 <번호>」).

  LS-DYNA 는 요소 번호를 족마다 따로 받는다 — 솔리드 1 과 셸 1 은 다른 요소다. 정의도 족마다 모은다.

  ★거짓 경보도 막는다 — 인클루드를 다 못 읽으면 단정하지 않는다(경고 등급 · rc 0) · 정본이 단정하지 못한 블록(`_GENERATE` …)은 세지 않는다 ·
  정의를 다 못 읽은 족(줄 수를 모르는 블록)의 칸은 단정하지 않는다 · 요소 정의가 없는 조각은 보지 않는다.

무엇을 보나.
  E-1  없는 요소 — `*SET_SOLID` · 한 줄에 셋 · 요소 죽임 · 족을 건넌 번호(셸 세트가 솔리드 1 만 있는 번호) · 이력 · 초기응력 · 보 세트 ·
       두께 셸 번호를 솔리드 세트가 · 인클루드에 요소가 있는 주 덱 → rc 1 · 항목 줄.
  E-2  조용함 — 있는 요소(성공 글에 「·요소」) · 솔리드 1 과 셸 1 이 둘 다 있으면 두 세트 모두 · `_GENERATE` · 못 읽는 셸 족(「검사하지 않은
       자리」 한 곳) · 조각(「·요소」 없음) · 못 읽은 인클루드(경고 등급 · rc 0).
  E-3  `info`(--strict 없이)는 같은 목록을 내고 rc 0(플랫폼 계약 — 업로드마다 돈다).

usage: test_dangling_elem_refs.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-300:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=600,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def c(*v):
    return "".join("%10d" % x for x in v)


NODES = ["*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, x, y, z) for i, (x, y, z) in enumerate(
    [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1), (3, 0, 0), (4, 0, 0), (4, 1, 0), (3, 1, 0)])]
SOLID = ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % n for n in range(1, 9))]
SHELL = ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (2, 2, 9, 10, 11, 12)]
TAIL = ["*PART", "s", c(1, 1, 1), "*PART", "h", c(2, 2, 1), "*PART", "b", c(3, 3, 1),
        "*SECTION_SOLID", c(1, 1), "*SECTION_SHELL", c(2, 2), "%10.3f%10.3f%10.3f%10.3f" % (0.5, 0.5, 0.5, 0.5),
        "*SECTION_BEAM", c(3, 1), "%10.3f%10.3f" % (0.1, 0.1),
        "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8E-09", "2.1E+05", "0.3"), "*END"]


def deck(path, extra, elems=None):
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(["*KEYWORD"] + NODES + (SOLID + SHELL if elems is None else elems) + extra + TAIL) + "\n")


def items(out):
    """항목 줄 — (줄, 키워드, 무엇, 번호). 플랫폼 정규식(`kfile_inspect._RE_REF_ITEM` — `^  line (\\d+) (\\*\\S+): (.+)$`)과 같은 머리."""
    return re.findall(r"^  line (\d+) (\*\S+): (요소(?: \d+개 — 첫째)?) (\d+) (이 정의되지 않았습니다|의 정의를 이 덱에서 못 찾았습니다)", out, re.M)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="dangling_elem_")
    try:
        P = lambda n: os.path.join(d, n)  # noqa: E731
        print("E-1  없는 요소를 가리키는 카드 → rc 1 · 항목 줄")
        cases = (
            ("*SET_SOLID 의 없는 요소 9999", "b.k", ["*SET_SOLID", c(5), c(1, 9999)], None, [("*SET_SOLID", "요소", "9999")]),
            ("한 줄에 없는 요소 셋 — 한 건 「요소 3개 — 첫째」", "c.k", ["*SET_SOLID", c(5), c(9001, 9002, 9003)], None,
             [("*SET_SOLID", "요소 3개 — 첫째", "9001")]),
            ("요소 죽임 *DEFINE_ELEMENT_DEATH_SOLID 8888", "d.k", ["*DEFINE_ELEMENT_DEATH_SOLID", c(8888) + "       1.0"], None,
             [("*DEFINE_ELEMENT_DEATH_SOLID", "요소", "8888")]),
            ("족을 건넌 번호 — *SET_SHELL 1(셸 1 없음 · 솔리드 1 있음)", "e.k", ["*SET_SHELL", c(6), c(1)], None, [("*SET_SHELL", "요소", "1")]),
            ("이력 · 초기응력", "g.k", ["*DATABASE_HISTORY_SOLID", c(77), "*INITIAL_STRESS_SOLID", c(78, 1, 0), "%10.1f" % 0 * 7], None,
             [("*DATABASE_HISTORY_SOLID", "요소", "77"), ("*INITIAL_STRESS_SOLID", "요소", "78")]),
            ("보 세트 — 보 5 있음 · 6 없음", "h.k", ["*SET_BEAM", c(7), c(5, 6)], SOLID + ["*ELEMENT_BEAM", "%8d%8d%8d%8d%8d" % (5, 3, 9, 10, 11)],
             [("*SET_BEAM", "요소", "6")]),
            ("두께 셸 3 — *SET_TSHELL 3 은 있고 *SET_SOLID 3 은 없다", "l.k", ["*SET_TSHELL", c(8), c(3), "*SET_SOLID", c(5), c(3)],
             SOLID + ["*ELEMENT_TSHELL", "%8d%8d" % (3, 1) + "".join("%8d" % n for n in range(1, 9))], [("*SET_SOLID", "요소", "3")]),
        )
        for name, f, extra, elems, want in cases:
            deck(P(f), extra, elems)
            rc, out = run(binary, d, "info", f, "--strict")
            got = [(k, w, i) for _l, k, w, i, tail in items(out) if tail == "이 정의되지 않았습니다"]
            check("%s → rc 1 · 「정의되지 않은 것을 가리키는 카드 %d건」 · %s" % (name, len(want), want),
                  rc == 1 and got == want and ("정의되지 않은 것을 가리키는 카드 %d건" % len(want)) in out, (rc, got, out[-400:]))
        # 인클루드 — 요소는 인클루드에 · 세트는 주 덱(닫힘 전체가 정의다)
        with open(P("m_elems.k"), "w", newline="\n") as fh:
            fh.write("\n".join(["*KEYWORD"] + NODES + SOLID + ["*END"]) + "\n")
        with open(P("m_main.k"), "w", newline="\n") as fh:
            fh.write("\n".join(["*KEYWORD", "*INCLUDE", "m_elems.k", "*SET_SOLID", c(5), c(1, 9999)] + TAIL) + "\n")
        rc, out = run(binary, d, "info", "m_main.k", "--strict")
        check("인클루드에 요소 1 — 주 덱 *SET_SOLID 의 1 은 있고 9999 만 없다(줄 6 · 주 덱) → rc 1",
              rc == 1 and items(out) == [("6", "*SET_SOLID", "요소", "9999", "이 정의되지 않았습니다")], (rc, items(out), out[-400:]))

        print("E-2  조용함 — 있는 요소 · 두 족 모두 있는 번호 · 정본이 단정 못 한 꼴 · 못 읽는 족 · 조각 · 못 읽은 인클루드")
        deck(P("a.k"), ["*SET_SOLID", c(5), c(1), "*SET_SHELL", c(6), c(2), "*DATABASE_HISTORY_SHELL", c(2),
                        "*DEFINE_ELEMENT_DEATH_SOLID", c(1) + "       1.0"])
        rc, out = run(binary, d, "info", "a.k", "--strict")
        check("있는 요소만 → rc 0 · 「참조 무결성 OK (세트·파트·섹션·재질·요소·절점 미정의 참조 0건)」",
              rc == 0 and not items(out) and "참조 무결성 OK (세트·파트·섹션·재질·요소·절점 미정의 참조 0건)" in out, (rc, out[-400:]))
        deck(P("f.k"), ["*SET_SHELL", c(6), c(1), "*SET_SOLID", c(5), c(1)], SOLID + ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 2, 9, 10, 11, 12)])
        rc, out = run(binary, d, "info", "f.k", "--strict")
        check("솔리드 1 · 셸 1 이 둘 다 있다 — *SET_SHELL 1 · *SET_SOLID 1 모두 정의됨(족마다 따로) · 미정의 참조 0", not items(out) and
              "정의되지 않은 것을" not in out, (rc, out[-400:]))
        deck(P("i.k"), ["*SET_SOLID_GENERATE", c(5), c(100, 200)])
        rc, out = run(binary, d, "info", "i.k", "--strict")
        check("*SET_SOLID_GENERATE 100-200(정본이 단정하지 못한 꼴)은 세지 않는다 → rc 0", rc == 0 and not items(out), (rc, out[-400:]))
        deck(P("j.k"), ["*SET_SHELL", c(6), c(4444)], SOLID + ["*ELEMENT_SHELL_NURBS_PATCH", c(3, 2, 1, 1)])
        rc, out = run(binary, d, "info", "j.k", "--strict")
        check("셸 족을 다 못 읽는다(*ELEMENT_SHELL_NURBS_PATCH) — *SET_SHELL 4444 를 단정하지 않는다 · 「검사하지 않은 자리 1곳」 → rc 0",
              rc == 0 and not items(out) and "검사하지 않은 자리 1곳" in out, (rc, out[-400:]))
        with open(P("k.k"), "w", newline="\n") as fh:
            fh.write("*KEYWORD\n*SET_SOLID\n%s\n%s\n*END\n" % (c(5), c(1, 2, 3)))
        rc, out = run(binary, d, "info", "k.k", "--strict")
        check("요소 정의가 없는 조각 — 요소 참조를 보지 않는다(성공 글에 「·요소」 없음) → rc 0",
              rc == 0 and not items(out) and "참조 무결성 OK (세트·파트·섹션·재질 미정의 참조 0건)" in out, (rc, out[-400:]))
        with open(P("n.k"), "w", newline="\n") as fh:
            fh.write("\n".join(["*KEYWORD", "*INCLUDE", "no_such_file.k"] + NODES + SOLID + ["*SET_SOLID", c(5), c(9999)] + TAIL) + "\n")
        rc, out = run(binary, d, "info", "n.k", "--strict")
        check("못 읽은 인클루드 — 경고 등급 「의 정의를 이 덱에서 못 찾았습니다」 · rc 0(단정하지 않는다)",
              rc == 0 and [t for *_x, t in items(out)] == ["의 정의를 이 덱에서 못 찾았습니다"] and "정의되지 않은 것을" not in out,
              (rc, items(out), out[-400:]))

        print("E-3  --strict 없는 info — 같은 목록 · rc 0(업로드마다 도는 플랫폼 계약)")
        rc, out = run(binary, d, "info", "b.k")
        check("info b.k → rc 0 · 같은 항목 줄 · 「정의되지 않은 것을 가리키는 카드 1건」",
              rc == 0 and items(out) == [("21", "*SET_SOLID", "요소", "9999", "이 정의되지 않았습니다")] and
              "정의되지 않은 것을 가리키는 카드 1건" in out, (rc, items(out), out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
