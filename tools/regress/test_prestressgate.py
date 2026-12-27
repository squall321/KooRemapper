#!/usr/bin/env python3
# prestressgate 가 초기응력이 빠지거나 낡은 실행 덱을 막고 멀쩡한 덱은 지나 보내는지 보는 회귀 시험
"""초기응력 관문 (2026-12-27).

왜 이 시험이 있나.

  초기응력 파일이 빠지거나 재질 · 메시가 바뀐 덱도 솔버는 그냥 푼다. 결과만 다르다. 관문이 멀쩡한 덱을 막아도 쓰이지 않는다.

무엇을 보나.
  A. 멀쩡한 것은 0 — 낸 그대로 · 그 덱을 끌어오는 실행 덱 · 주석과 빈칸만 바꾼 재질 · 파트가 더해진 덱 · 기준 형상
  B. 다섯을 5 로 — 파일 빠짐 · 재질 카드만 바꿈 · 절점 하나 옮김 · 응력 두 번 · 응력과 기준 형상 함께
  C. 나머지 — 설치 정보가 바뀜(stale) · 적분점 수와 정식 · 이력에서 가정이 지워짐 · 파트가 다른 재질을 가리킴
  D. 입력이 틀리면 1

usage: test_prestressgate.py <KooRemapper 바이너리>
"""
import json
import os
import sys

import test_pressmap as T
from test_pressmap import LAYERS, SEAT, XS, YS, Deck, Work, bundle, cfg, check, elems, line, pack, stack

GATE = "model: out.k\nmanifest: out.prestress.json\n"
FOAM = LAYERS.replace("{modulus_MPa: 0.5}, method: stress", "{modulus_MPa: 0.5}, method: refgeom")


def gate(w, name, want=(), yaml=GATE):
    before = {f: open(w.path(f), "rb").read() for f in os.listdir(w.dir)}
    rc = w.run("prestressgate", yaml, "g.yaml")
    rep = w.json("out_prestressgate.json") if os.path.exists(w.path("out_prestressgate.json")) else {}
    codes = sorted(b["code"] for b in rep.get("blocks", []))
    same = all(open(w.path(f), "rb").read() == b for f, b in before.items() if f not in ("g.yaml", "out_prestressgate.json"))
    check(name, rc == (5 if want else 0) and codes == sorted(want) and rep.get("ok") is (not want) and same and all(c in w.err for c in want), (rc, codes, w.out[-300:], w.err))
    if os.path.exists(w.path("out_prestressgate.json")):
        os.remove(w.path("out_prestressgate.json"))


def pressed(w, layers=LAYERS, mat=None, elform=1, extra=""):
    d = stack(elform=elform) if mat is None else None
    if d is None:
        d = Deck()
        for p in (10, 20, 40, 50):
            d.part(p)
        d.part(30, 1, mat(d, 30))
        for p, z in ((10, [-1, 0]), (20, [0, 0.05]), (30, line(0.05, 0.35, 3)), (40, [0.35, 0.40]), (50, [0.3, 1.3])):
            d.plate(p, XS, YS, z)
    w.write("set.k", d.text()[0])
    rc = w.run("pressmap", cfg(extra, layers=layers))
    assert rc == 0, w.err
    return d


def edit(w, name, old, new, count=1):
    s = w.read(name)
    assert s.count(old) >= 1, (name, old)
    w.write(name, s.replace(old, new, count))


def section_a():
    print("A. 멀쩡한 덱은 지나간다")
    for name, kw in (("응력", {}), ("응력 + 기준 형상", {"layers": FOAM, "mat": T.FOAM57}), ("완전 적분", {"elform": 2})):
        with Work() as w:
            pressed(w, **kw)
            gate(w, "낸 그대로 — " + name)
    with Work() as w:
        d = pressed(w)
        w.write("run.k", "*KEYWORD\n*CONTROL_TERMINATION\n%10s\n*INCLUDE\nout.k\n*END\n" % "1.0E-3")
        rc = w.run("prestressgate", GATE.replace("out.k", "run.k") + "report: g.json\n", "g.yaml")
        check("그 덱을 끌어오는 실행 덱", rc == 0 and w.json("g.json")["elements"] == {"stress": 40, "refgeom": 0}, w.err)
        card = d.card(30, "1.0E-9", 1000.0, 0.3)
        edit(w, "out.k", card, "$ 폼\n%-10s%10s%10s%10s   $ 그대로" % ("30", "1.0E-9", "1000.0", "0.3"))
        gate(w, "재질 카드의 주석 · 빈칸만 바뀜")
        edit(w, "out.k", "*NODE\n", "*NODE\n%8d%16.6f%16.6f%16.6f\n" % (99001, 9, 9, 9))
        gate(w, "초기응력과 상관없는 절점이 더해짐")
    with Work() as w:
        pressed(w)
        for n in ("out.k", "out_prestress.k"):
            w.write(n, w.read(n).replace("\n", "\r\n"))
        gate(w, "줄 끝만 CRLF 로 바뀜")
        check("줄 끝만 다른 초기응력 파일은 고친 것으로 보지 않는다", "글이 만들 때와 다르다" not in w.out, w.out[-300:])
    # 카드 뒤의 글은 솔버가 읽지 않는다 — `$` 뒤와 80 칸 뒤
    for name, col, memo in (("$ 뒤", 0, "  $ 메모, 하나"), ("80 칸 뒤", 80, "  memo, one")):
        with Work() as w:
            pressed(w)
            for n in ("out.k", "out_prestress.k"):
                w.write(n, "\n".join(l.ljust(col) + memo if l[:1] == " " else l for l in w.read(n).split("\n")))
            gate(w, "카드 뒤에 글을 붙임 — " + name)
            check("카드 뒤의 글(%s)은 고친 것으로 보지 않는다" % name, "글이 만들 때와 다르다" not in w.out, w.out[-300:])


def section_b():
    print("B. 다섯 가지 망가뜨림")
    with Work() as w:
        pressed(w)
        edit(w, "out.k", "*INCLUDE\nout_prestress.k\n", "")
        gate(w, "초기응력 파일이 빠짐", ["count_mismatch"] * 3)
    with Work() as w:
        pressed(w)
        os.remove(w.path("out_prestress.k"))
        gate(w, "끌어오는 이름은 있는데 파일이 없음", ["count_mismatch"] * 3)
    with Work() as w:
        d = pressed(w)
        edit(w, "out.k", d.card(30, "1.0E-9", 1000.0, 0.3), d.card(30, "1.0E-9", 1001.0, 0.3))
        gate(w, "재질 카드만 바꿈", ["material_changed"])
    with Work() as w:
        d = pressed(w)
        n = d.g[30][1][1][1]
        row = [l for l in w.read("out.k").split("*NODE")[1].splitlines() if l[:8].strip() == str(n)][0]
        edit(w, "out.k", row, row[:8] + "%16.6f" % (float(row[8:24]) + 0.00001) + row[24:])
        gate(w, "절점 하나를 1e-5 옮김", ["mesh_changed"])
    with Work() as w:
        pressed(w)
        s = w.read("out_prestress.k").splitlines()
        edit(w, "out.k", "*INCLUDE\nout_prestress.k\n", "*INCLUDE\nout_prestress.k\n*INITIAL_STRESS_SOLID\n" + "\n".join(s[5:7]) + "\n")
        gate(w, "응력을 두 번 넣음", ["stress_twice"])
    with Work() as w:
        d = pressed(w, layers=FOAM, mat=T.FOAM57)
        e = elems(w.read("set.k"), 30)[0]
        edit(w, "out.k", "*INCLUDE\nout_prestress.k\n", "*INCLUDE\nout_prestress.k\n*INITIAL_STRESS_SOLID\n%s\n%s\n" % (d.card(e, 1, 0, 0, 0, 0, 0, 0), d.card(0.0, 0.0, -0.1, 0.0, 0.0, 0.0, 0.0)))
        gate(w, "한 요소에 응력과 기준 형상을 함께", ["stress_and_refgeom"])


def section_c():
    print("C. 그 밖")
    st = [(10, -1.0, 0.0), (20, 0.0, 0.05), (30, 0.05, 0.35), (40, 0.35, 0.40), (50, 0.3, 1.3)]
    cols = [(x, y, st) for x in line(0, 4, 4) for y in line(0, 2, 2)]
    with Work() as w:
        pack(w, "cad.zip", bundle(None, cols))
        pressed(w, extra="setinstall: cad.zip\nsource: setinstall\n")
        gate(w, "같은 설치 정보", yaml=GATE + "setinstall: cad.zip\n")
        cols[0] = (0.0, 0.0, st[:4] + [(50, 0.31, 1.3)])
        pack(w, "new.zip", bundle(None, cols))
        gate(w, "설치 정보가 바뀜", ["stale"], yaml=GATE + "setinstall: new.zip\n")
    with Work() as w:
        d = pressed(w)
        sec = "*SECTION_SOLID\n" + d.card(30, 1)
        edit(w, "out.k", sec, "*SECTION_SOLID\n" + d.card(30, 2))
        gate(w, "정식을 완전 적분으로 바꾸면 적분점 수가 안 맞음", ["points_mismatch"])
    with Work() as w:
        pressed(w)
        m = w.json("out.prestress.json")
        m["assumptions"] = [a for a in m["assumptions"] if a["field"] != "materials[30].verified"]
        w.write("out.prestress.json", json.dumps(m))
        gate(w, "확인하지 못한 재질이 이력의 가정에서 빠짐", ["assumption_missing"])
    with Work() as w:
        d = pressed(w)
        edit(w, "out.k", "part 30\n" + d.card(30, 30, 30), "part 30\n" + d.card(30, 30, 20))
        gate(w, "파트가 다른 재질을 가리킴", ["material_changed"])


def section_d():
    print("D. 입력이 틀리면 1")
    with Work() as w:
        pressed(w)
        for name, yaml in (("이력이 없음", GATE.replace("out.prestress.json", "none.json")), ("이력이 아닌 JSON", GATE.replace("out.prestress.json", "out_pressmap.json")), ("덱이 없음", GATE.replace("out.k", "none.k")),
                           ("model 을 안 적음", "manifest: out.prestress.json\n"), ("설치 정보가 아닌 파일", GATE + "setinstall: out.k\n")):
            rc = w.run("prestressgate", yaml, "g.yaml")
            check(name, rc == 1 and "[ERROR]" in w.err, (rc, w.err))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    T.BIN = os.path.abspath(sys.argv[1])
    for f in (section_a, section_b, section_c, section_d):
        f()
    print()
    for f in T.FAILS:
        print("FAIL " + f)
    print("%s — 걸린 것 %d" % ("통과" if not T.FAILS else "실패", len(T.FAILS)))
    return 1 if T.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
