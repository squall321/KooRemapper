#!/usr/bin/env python3
# modelmeta 의 model.run 칸(종료 시간 · 시간 간격 · d3plot 간격 · 초기 속도)과 shares_nodes_with 가 덱에 적힌 대로인지 보는 회귀 시험
"""modelmeta model.run · shares_nodes_with (2026-12-26).

왜 이 시험이 있나.

  콘솔의 덱 요지는 「몇 단계를 풀어야 하나 · 몇 m 낙하인가 · 어디에도 이어지지 않은 파트가 있나」 를 말한다. 그 값은 여기서 읽는다. 틀리게 읽으면
  사람이 그 말을 믿고 잘못된 해석을 돌린다 — 그래서 못 읽은 칸은 null 이어야 하고, 다른 카드의 값을 가져오면 안 된다.

무엇을 보나.
  A. 종료 시간 · 종료 단계 · TSSFAC · DT2MS · d3plot 의 DT · LCDT · NPLTC — 고정폭 · 콤마 · LONG · 인클루드 안 · 여럿이면 뒤의 것
  B. 초기 속도 — _GENERATION(VX 는 넷째 칸 · 두 줄 하나) · 맨 카드(둘째 줄) · _NODE · _RIGID_BODY(줄마다) · *PART_INERTIA(다섯 줄, IRCS 1 이면
     여섯 줄에 하나) · 가장 빠른 것 · 0 뿐이면 null
  C. 못 읽은 칸(&변수)은 null + unread · 카드가 없으면 null · 빈 칸은 0 · *END 뒤와 들여쓴 줄은 읽지 않는다
  D. 국소 좌표계(ICID) · 각속도 · 방향이 다른 속도가 섞였나 · IMFLAG
  E. shares_nodes_with — 절점을 나누는 이웃만 · 떨어진 파트는 빈 목록

usage: test_modelmeta_run_cards.py <KooRemapper 바이너리>
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

BIN = ""
FAILS = []


def check(name, ok, detail=""):
    print("  %-92s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, detail))


def f10(*v):
    return "".join("%10s" % x for x in v)


def deck(cards="", head="*KEYWORD", w=8, parts=1, gap=0.0):
    """정육면체 요소가 x 로 늘어선 덱 — 파트마다 요소 하나, gap 이 0 이면 이웃과 면의 절점을 함께 쓴다."""
    ints = lambda *v: "".join(("%%%dd" % w) % x for x in v)
    real = 20 if w == 20 else 16
    nodes, ids, L = [], {}, [head, "*NODE"]
    def nid(x, y, z):
        if (x, y, z) not in ids:
            ids[(x, y, z)] = len(ids) + 1
            nodes.append((x, y, z))
        return ids[(x, y, z)]
    elems = []
    for p in range(parts):
        x = p * (1.0 + gap)
        elems.append((p + 1, [nid(x + dx, dy, dz) for dz in (0, 1) for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1))]))
    L += [ints(i + 1) + "".join(("%%%d.4f" % real) % v for v in n) for i, n in enumerate(nodes)]
    L.append("*ELEMENT_SOLID")
    L += [ints(p, p, *e) for p, e in elems]
    wide = (lambda *v: "".join("%20s" % x for x in v)) if w == 20 else f10
    for p, _ in elems:
        L += ["*PART", "part %d" % p, wide(p, 1, 1)]
    L += ["*SECTION_SOLID", wide(1, 1), "*MAT_ELASTIC", wide(1, "7.85E-9", "210000.0", "0.3")]
    return "\n".join(L) + "\n" + cards + "*END\n"


def meta(files):
    d = tempfile.mkdtemp(prefix="mmr_")
    try:
        for n, t in (files if isinstance(files, dict) else {"m.k": files}).items():
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        open(os.path.join(d, "c.yaml"), "w").write("model: m.k\ndetect: false\n")
        p = subprocess.run([BIN, "modelmeta", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
        j = glob.glob(os.path.join(d, "*_modelmeta.json"))
        return json.load(open(j[0], encoding="utf-8")) if p.returncode == 0 and j else {}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def settings(files):
    return (meta(files).get("model") or {}).get("run") or {}


def run(name, files, **want):
    got = settings(files)
    bad = {k: (got.get(k, "칸 없음"), v) for k, v in want.items() if got.get(k, "칸 없음") != v}
    check(name, not bad, bad)


def speed(name, cards, vector, **more):
    got = settings(deck(cards)).get("velocity", "칸 없음")
    ok = got is None if vector is None else isinstance(got, dict) and got["vector"] == vector and all(got.get(k) == v for k, v in more.items())
    check(name, ok, got)


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    BIN = os.path.abspath(sys.argv[1])

    print("[A 해석 설정]")
    cards = ("*CONTROL_TERMINATION\n" + f10("0.002") + "\n*CONTROL_TIMESTEP\n" + f10("0.0", "0.8", "0", "0.0", "-1.0E-7") +
             "\n*DATABASE_BINARY_D3PLOT\n" + f10("5.0E-5") + "\n")
    run("A 고정폭", deck(cards), endtim=0.002, tssfac=0.8, dt2ms=-1e-7, d3plot_dt=5e-5, unread=[])
    run("A 콤마", deck("*CONTROL_TERMINATION\n0.003,0\n*CONTROL_TIMESTEP\n0.0,0.67,0,0.0,0.0\n"), endtim=0.003, tssfac=0.67, dt2ms=0)
    run("A LONG", deck("*CONTROL_TERMINATION\n%20s\n*DATABASE_BINARY_D3PLOT\n%20s\n" % ("0.004", "1.0E-4"), head="*KEYWORD LONG=Y", w=20), endtim=0.004, d3plot_dt=1e-4)
    run("A 여럿이면 뒤의 것", deck("*CONTROL_TERMINATION\n" + f10("0.1") + "\n*CONTROL_TERMINATION\n" + f10("0.2") + "\n"), endtim=0.2)
    run("A 인클루드 안", {"m.k": deck("*INCLUDE\nrun.k\n"), "run.k": cards}, endtim=0.002, d3plot_dt=5e-5)
    run("A 주석과 지수 꼴(2.0-3)", deck("*CONTROL_TERMINATION\n$#  endtim\n" + f10("2.0-3") + "\n"), endtim=0.002)

    run("A 종료 단계 · 곡선 · 장 수", deck("*CONTROL_TERMINATION\n" + f10("0.0", "1000") + "\n*DATABASE_BINARY_D3PLOT\n" + f10("0.002", "5", "0", "100") + "\n"),
        endtim=0, endcyc=1000, d3plot_dt=0.002, d3plot_lcdt=5, d3plot_npltc=100)
    run("A 적지 않은 칸은 0 · 카드가 없으면 null", deck("*CONTROL_TERMINATION\n" + f10("0.002") + "\n"), endcyc=0, d3plot_lcdt=None, d3plot_npltc=None)
    run("A 못 읽은 장 수는 null", deck("*DATABASE_BINARY_D3PLOT\n" + f10("0.002", "0", "0", "&n") + "\n"), d3plot_dt=0.002, d3plot_npltc=None,
        unread=["*DATABASE_BINARY_D3PLOT NPLTC &n"])

    print("[B 초기 속도]")
    gen = "*INITIAL_VELOCITY_GENERATION\n"
    speed("B _GENERATION 의 VX 는 넷째 칸", gen + f10("1", "1", "0.0", "0.0", "0.0", "-5420.0", "0", "0") + "\n" + f10(*["0.0"] * 6, "0", "0") + "\n",
          [0, 0, -5420], keyword="*INITIAL_VELOCITY_GENERATION", rows=1, local=False)
    speed("B 맨 카드는 둘째 줄", "*INITIAL_VELOCITY\n" + f10("0", "0", "0", "0", "0") + "\n" + f10("100.0", "0.0", "-300.0") + "\n", [100, 0, -300], rows=1)
    speed("B _NODE 는 줄마다 · 가장 빠른 것", "*INITIAL_VELOCITY_NODE\n" + "\n".join(f10(i, "0.0", "0.0", v) for i, v in ((1, "-1.0"), (2, "-9.0"), (3, "-4.0"))) + "\n",
          [0, 0, -9], rows=3)
    speed("B _RIGID_BODY", "*INITIAL_VELOCITY_RIGID_BODY\n" + f10("1", "0.0", "7.0", "0.0") + "\n", [0, 7, 0])
    speed("B 0 뿐이면 null", gen + f10("1", "1", "0.0", "0.0", "0.0", "0.0", "0", "0") + "\n" + f10(*["0.0"] * 6) + "\n", None)

    inertia = lambda pid, ircs, *v: "\n".join(["body %d" % pid, f10(pid, 1, 1), f10("3.0", "2.0", "12.0", "5.76E-8", ircs, 0), f10("1.E-6", "0.0", "0.0", "1.E-6", "0.0", "1.E-6"), f10(*v)]
                                              + ([f10("1.0", "0.0", "0.0", "0.0", "1.0", "0.0")] if ircs else [])) + "\n"
    speed("B *PART_INERTIA — 다섯 줄에 하나, IRCS 1 이면 여섯 줄", "*PART_INERTIA\n" + inertia(8, 1, "0.0", "0.0", "-5.0", "0.0", "0.0", "0.0") + inertia(9, 0, "0.0", "-8.0", "0.0", "0.0", "0.0", "0.0"),
          [0, -8, 0], keyword="*PART_INERTIA", rows=2, local=False)
    speed("B *PART_INERTIA 의 속도가 0 이면 null", "*PART_INERTIA\n" + inertia(8, 0, "0.0", "0.0", "0.0", "0.0", "0.0", "0.0"), None)
    run("B *PART_INERTIA 의 각속도", deck("*PART_INERTIA\n" + inertia(8, 0, "0.0", "0.0", "0.0", "0.0", "3.0", "0.0")), velocity=None, spin=True)

    print("[C 못 읽은 칸 · 없는 카드]")
    run("C 카드가 없으면 null", deck(), endtim=None, tssfac=None, dt2ms=None, d3plot_dt=None, velocity=None, spin=False, unread=[])
    run("C &변수는 null 이고 적는다", deck("*CONTROL_TERMINATION\n" + f10("&tend") + "\n"), endtim=None, unread=["*CONTROL_TERMINATION ENDTIM &tend"])
    run("C 빈 칸은 0", deck("*CONTROL_TERMINATION\n\n*CONTROL_TIMESTEP\n" + f10("", "0.9") + "\n"), endtim=0, tssfac=0.9, dt2ms=0)
    run("C *END 뒤는 읽지 않는다", deck() + "*CONTROL_TERMINATION\n" + f10("9.0") + "\n", endtim=None)
    run("C 들여쓴 줄은 키워드가 아니다", deck("*COMMENT\n  *CONTROL_TERMINATION\n" + f10("9.0") + "\n"), endtim=None)

    print("[D 표지]")
    speed("D 국소 좌표계", gen + f10("1", "1", "0.0", "0.0", "0.0", "-1.0", "0", "5") + "\n" + f10(*["0.0"] * 6) + "\n", [0, 0, -1], local=True)
    run("D 각속도만 있는 카드", deck(gen + f10("1", "1", "12.5", "0.0", "0.0", "0.0") + "\n" + f10(*["0.0"] * 5, "1.0") + "\n"), velocity=None, spin=True)

    node = lambda *rows: "*INITIAL_VELOCITY_NODE\n" + "\n".join(f10(i + 1, *v) for i, v in enumerate(rows)) + "\n"
    speed("D 같은 방향이면 빠르기가 달라도 섞인 것이 아니다", node(("0.0", "0.0", "-9.0"), ("0.0", "0.3", "-4.0")), [0, 0, -9], mixed=False)
    speed("D 마주 오는 속도는 섞인 것이다", node(("0.0", "0.0", "-9.0"), ("0.0", "0.0", "4.0")), [0, 0, -9], mixed=True)
    speed("D 뒤의 것이 더 빨라도 섞인 것이다", node(("0.0", "0.0", "-1.0"), ("5.0", "0.0", "0.0")), [5, 0, 0], mixed=True)
    speed("D 전역과 국소 좌표계가 섞였다", gen + "".join(f10(i, "1", "0.0", "0.0", "0.0", "-1.0", "0", c) + "\n" + f10(*["0.0"] * 6) + "\n" for i, c in ((1, "0"), (2, "5"))),
          [0, 0, -1], mixed=True, rows=2)
    general = lambda v: deck("*CONTROL_IMPLICIT_GENERAL\n" + f10(v, "1.0E-4") + "\n")
    run("D IMFLAG — 적힌 값 그대로", general("1"), imflag=1, unread=[])
    run("D IMFLAG 0 은 양해 해석이다(카드가 있어도)", general("0"), imflag=0)
    run("D IMFLAG 의 음수는 곡선 번호", general("-7"), imflag=-7)
    run("D IMFLAG 를 못 읽으면 null", general("&imp"), imflag=None, unread=["*CONTROL_IMPLICIT_GENERAL IMFLAG &imp"])
    run("D 카드가 없으면 null", deck(), imflag=None)

    print("[E 절점을 함께 쓰는 파트]")
    near = [p.get("shares_nodes_with") for p in meta(deck(parts=3)).get("parts", [])]
    check("E 붙은 셋 — 이웃끼리만", near == [[2], [1, 3], [2]], near)
    far = [p.get("shares_nodes_with") for p in meta(deck(parts=2, gap=0.5)).get("parts", [])]
    check("E 떨어진 둘은 빈 목록", far == [[], []], far)

    print("\n%s" % ("전부 통과" if not FAILS else "실패 %d\n  - %s" % (len(FAILS), "\n  - ".join(FAILS))))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
