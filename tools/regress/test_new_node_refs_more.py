#!/usr/bin/env python3
# K23(새 절점의 부모 절점 규칙)의 12-20 검토 고침과 살아남은 변이 v01 ~ v17 를 잡는 회귀 시험
"""K23 보강(2026-12-20 · 적대 검토 rvk23 뒤 사용자 결정 「12-20 K23 · C++ 끝 고침 검토 결정」).

무엇을 보나(사각 판 · 육면체 2×2×1 덱 — test_new_node_refs.py 의 덱 · 읽기 함수를 빌린다).
  W-1 ★「그 밖의 절점 줄 카드」 경고 — 절점 1 · 2 를 가리키는 카드마다 hex20 이 경고 한 줄(새 절점 1 개). 이 전 판은 다섯 카드만 보았다
      (*CONSTRAINED_INTERPOLATION · 온도 · 열 하중 · 선형 구속 · 점용접 · 이력 _ID · _LOCAL 은 말 없음 — 결정 Q3 · 표 ④)
  W-2 ★*CONSTRAINED_INTERPOLATION ITYP 1 의 독립 절점 세트(바로 · _ADD 로 품은 세트) — 넓히지 않고 경고(결정 Q2 · 이 전 판은 말 없이 넓혔다)
  W-3 ★얇은 파트(한 겹 판 · 세트 = 윗면 + 바닥) — 넣고 안쪽 새 절점 수를 경고(결정 Q1) · 바닥만 세트면 경고 없음 · 두 겹 상자의 모든 절점 세트는
      덩어리 세트라 경고 없음(결정 G2 — 그 파트의 꼭짓점을 모두 품은 세트 · 안쪽 꼭짓점이 있는 파트)
  W-4 ★매개변수(&) 세트 — 부모와 상관없는 세트는 말 없음 · 부모가 걸리면 실행에 한 번(split → split 에도 한 줄 · 검토 D3)
  V-01 *LOAD_NODE_SET_ONCE 의 Card 2(LCIDSF)를 세트 번호로 읽지 않는다
  V-03 · V-04 · V-05 *ELEMENT_MASS · *CONSTRAINED_EXTRA_NODES_NODE · *BOUNDARY_PRESCRIBED_MOTION_NODE 경고(W-1 에 든다)
  V-06 *BOUNDARY_SPC_NODE_BIRTH_DEATH 의 둘째 카드를 절점으로 읽지 않는다 · V-12 _ID 의 ID 카드를 절점으로 읽지 않는다
  V-07 GENERAL SET_NODE 로 품은 세트도 하중 세트 · V-08 한 절점의 SPC 줄 여럿은 합 · V-09 한 부모의 값이 다른 IV 줄 둘은 줄 없이 경고
  V-10 GENERATE_INCREMENT 의 증분 · V-11 새 형상 경고가 GENERAL 의 NODE 줄을 본다 · V-13 · V-14 `+`(20 칸) 블록의 새 IV 줄 · 세트 줄 칸 폭
  V-15 펼친 덱(flatten_includes: true)은 인클루드를 따로 읽지 않는다 · V-16 D1 — N4 = 0 의 6 절점 삼각 셸 · V-17 D1 — 덱 10 절점 사면체의 옆면 중간절점
  V-18 표 ④ 의 벌 걸음(이력 _LOCAL_ID 의 HEADING · 점용접 _ID 의 WID 를 절점으로 읽지 않는다)
  (V-02 「IV · SPC 대상 블록 — 주 덱 먼저」 는 지금 닿는 길이 없다 — 덧붙인 IV · SPC 절점 블록은 주 덱에 그 블록이 없을 때만 생긴다(결정 B2) · 같은 동작 변이.
   v15 「펼친 덱에도 인클루드를 따로 읽음」 도 같은 동작이다 — 펼친 덱은 rawLines_ 에 *INCLUDE 가 없어 인클루드 닫힘(incl_)이 비어 있다. V-15 는 그 길의 산출을 잰다)
  시작 판(451c5477)에서 빨강 — 시험 끝에 센다.

usage: test_new_node_refs_more.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_new_node_refs as T  # noqa: E402 — 덱 · 읽기 함수

FAILS, OKS = [], []
f10 = T.f10


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def f20(*v):
    return "".join("%20s" % x for x in v)


def go(binary, root, tag, extra, body="  - type: hex20\n", kind="hex", cards=False, head="", files=None):
    d = os.path.join(root, tag)
    os.makedirs(d)
    text, nodes, els, bottom = T.deck(kind, cards=cards, extra=extra)
    open(os.path.join(d, "m.k"), "w").write(text)
    for name, content in (files or {}).items():
        open(os.path.join(d, name), "w").write(content)
    open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\n" + head + "operations:\n" + body)
    rc, con = T.run(binary, d, "assemble", "c.yaml")
    return d, rc, con, nodes, bottom


def mid_of(o_nodes, a, b, nodes):
    p = tuple((nodes[a][k] + nodes[b][k]) / 2 for k in range(3))
    for n, q in o_nodes.items():
        if n not in nodes and all(abs(q[k] - p[k]) < 1e-6 for k in range(3)):
            return n
    return None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="k23more_")
    try:
        print("W-1  그 밖의 절점 줄 카드 — 절점 1 · 2 를 가리키면 hex20 이 경고 한 줄(새 절점 1 개)")
        cards = [
            ("*ELEMENT_MASS", ["%8d%8d%16s" % (901, 1, "1.0"), "%8d%8d%16s" % (902, 2, "1.0")]),
            ("*CONSTRAINED_EXTRA_NODES_NODE", [f10(1, 1), f10(1, 2)]),
            ("*BOUNDARY_PRESCRIBED_MOTION_NODE", [f10(1, 3, 2, 1), f10(2, 3, 2, 1)]),
            ("*LOAD_NODE_POINT", [f10(1, 3, 1, "1.0"), f10(2, 3, 1, "1.0")]),
            ("*DATABASE_HISTORY_NODE", [f10(1, 2)]),
            ("*DATABASE_HISTORY_NODE_ID", [f10(1) + "head one", f10(2) + "head two"]),
            ("*DATABASE_HISTORY_NODE_LOCAL", [f10(1, 0, 0, 0), f10(2, 0, 0, 0)]),
            ("*DATABASE_HISTORY_NODE_LOCAL_ID", [f10(1, 0, 0, 0), "head one", f10(2, 0, 0, 0), "head two"]),
            ("*BOUNDARY_SPC_NODE_ID", [f10(5) + "spc one", f10(1, 0, 1, 1, 1), f10(6) + "spc two", f10(2, 0, 1, 1, 1)]),
            ("*BOUNDARY_SPC_NODE_BIRTH_DEATH", [f10(1, 0, 1, 1, 1), f10("0.0", "1.0"), f10(2, 0, 1, 1, 1), f10("0.0", "1.0")]),
            ("*CONSTRAINED_INTERPOLATION", [f10(1, 18, 123456, 0, 0), f10(1, 123456, "1.0"), f10(2, 123456, "1.0")]),
            ("*CONSTRAINED_INTERPOLATION_LOCAL", [f10(1, 18, 123456, 0, 0), f10(1, 123456, "1.0"), f10(0), f10(2, 123456, "1.0"), f10(0)]),
            ("*INITIAL_TEMPERATURE_NODE", [f10(1, "20.0"), f10(2, "20.0")]),
            ("*BOUNDARY_TEMPERATURE_NODE", [f10(1, 1, "1.0"), f10(2, 1, "1.0")]),
            ("*LOAD_THERMAL_CONSTANT_NODE", [f10(1, "20.0"), f10(2, "20.0")]),
            ("*LOAD_THERMAL_VARIABLE_NODE", [f10(1, "1.0", "0.0", 1), f10(2, "1.0", "0.0", 1)]),
            ("*CONSTRAINED_LINEAR_GLOBAL", [f10(7), f10(1, 1, "1.0"), f10(2, 1, "-1.0")]),
            ("*CONSTRAINED_LINEAR_LOCAL", [f10(7), f10(1, 1, 0, "1.0"), f10(2, 1, 0, "-1.0")]),
            ("*CONSTRAINED_SPOTWELD", [f10(1, 2, "0.0", "0.0")]),
            ("*CONSTRAINED_SPOTWELD_ID", [f10(5), f10(1, 2, "0.0", "0.0")]),
        ]
        for k, (kw, lines) in enumerate(cards):
            d, rc, con, nodes, bottom = go(binary, root, "w1_%02d" % k, "\n".join([kw] + lines))
            want = "%s 줄이 부모 모두에 있는 새 절점 1 개에는 줄을 더하지 않았다(그대로)" % kw
            check("W-1 %s — 경고 한 줄(새 절점 1 개)" % kw, rc == 0 and con.count(want) == 1, (rc, con[-400:]))

        print("W-2  *CONSTRAINED_INTERPOLATION ITYP 1 의 독립 절점 세트")
        bot = sorted(n for n in range(1, 10))
        set2 = ["*SET_NODE_LIST", f10(2)] + [f10(*bot[k:k + 8]) for k in range(0, len(bot), 8)]
        for tag, extra in (("바로", set2 + ["*CONSTRAINED_INTERPOLATION", f10(1, 5, 123456, 0, 1), f10(2, 123456, "1.0")]),
                           ("_ADD 로 품은 세트", set2 + ["*SET_NODE_ADD", f10(3), f10(2),
                                                     "*CONSTRAINED_INTERPOLATION", f10(1, 5, 123456, 0, 1), f10(3, 123456, "1.0")])):
            d, rc, con, nodes, bottom = go(binary, root, "w2_" + ("a" if tag == "바로" else "b"), "\n".join(extra))
            o = T.parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
            check("W-2 %s — 세트 2 그대로(9 멤버) · 경고 「절점 세트 SID 2 는 *CONSTRAINED_INTERPOLATION 의 독립 절점 세트다 — … 12 개」" % tag,
                  rc == 0 and len(o[1].get(2, [])) == 9 and
                  "절점 세트 SID 2 는 *CONSTRAINED_INTERPOLATION 의 독립 절점 세트다 — 부모가 모두 든 새 절점 12 개를 넣지 않았다" in con, (rc, con[-500:]))

        print("W-3  얇은 파트 — 세트 절점만으로 이룬 겉면 위가 아닌 새 절점")
        allids = list(range(1, 19))
        sa = ["*SET_NODE_LIST", f10(4)] + [f10(*allids[k:k + 8]) for k in range(0, len(allids), 8)]
        d, rc, con, nodes, bottom = go(binary, root, "w3a", "\n".join(sa))
        o = T.parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
        check("W-3 한 겹 판 · 세트 = 윗면 + 바닥(18) — 33 넣고 「목록 절점 세트(SID 4)에 넣은 새 절점 1 개는 그 세트 절점만으로 이룬 겉면 위가 아니다」",
              rc == 0 and len(o[1].get(4, [])) == 51 and
              "목록 절점 세트(SID 4)에 넣은 새 절점 1 개는 그 세트 절점만으로 이룬 겉면 위가 아니다" in con, (rc, con[-500:]))
        d, rc, con, nodes, bottom = go(binary, root, "w3b", "\n".join(set2))
        check("W-3 바닥만 세트 — 넣고(12) 겉면 경고 없음", rc == 0 and "겉면 위가 아니다" not in con and "SID 2 +12" in con, (rc, con[-400:]))

        # 덩어리 세트(사용자 결정 G2) — 두 겹 상자(2×2×2 · 가운데 꼭짓점 14 가 안쪽)의 모든 절점 세트는 안쪽 절점이 드는 것이 뜻대로라 경고 없음
        d = os.path.join(root, "w3c")
        os.makedirs(d)
        nid = lambda i, j, k: 1 + i + 3 * j + 9 * k
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (nid(i, j, k), 10.0 * i, 10.0 * j, 10.0 * k)
                                     for k in range(3) for j in range(3) for i in range(3)] + ["*ELEMENT_SOLID"]
        e = 0
        for k in range(2):
            for j in range(2):
                for i in range(2):
                    e += 1
                    q = [nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                         nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1), nid(i, j + 1, k + 1)]
                    L.append("%8d%8d" % (e, 1) + "".join("%8d" % n for n in q))
        all27 = list(range(1, 28))
        L += ["*PART", "box", f10(1, 1, 1), "*SECTION_SOLID", f10(1, 1), "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"),
              "*SET_NODE_LIST", f10(6)] + [f10(*all27[k:k + 8]) for k in range(0, 27, 8)] + ["*END", ""]
        open(os.path.join(d, "m.k"), "w").write("\n".join(L))
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: hex20\n")
        rc, con = T.run(binary, d, "assemble", "c.yaml")
        check("W-3 두 겹 상자 · 모든 절점 세트(덩어리 세트 · G2) — 넣고(+54) 겉면 경고 없음", rc == 0 and "SID 6 +54" in con and "겉면 위가 아니다" not in con,
              (rc, con[-400:]))

        print("W-4  매개변수(&) 세트")
        par = ["*PARAMETER", "Rnn       77"]
        text, nodes, els, bottom = T.deck("hex", cards=False)
        d = os.path.join(root, "w4b")
        os.makedirs(d)
        # 파트 둘 — & 세트는 파트 2 의 절점만(파트 1 의 hex20 부모와 상관없음)
        extra = "\n".join(par + ["*SET_NODE_LIST", f10(77), f10(101, 102, "&nn")])
        open(os.path.join(d, "m.k"), "w").write(text.replace("*END", extra + "\n*END", 1))
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: hex20\n")
        rc, con = T.run(binary, d, "assemble", "c.yaml")
        check("W-4 부모와 상관없는 & 세트 — 매개변수 경고 없음", rc == 0 and "매개변수(&)" not in con, (rc, con[-400:]))
        d, rc, con, nodes, bottom = go(binary, root, "w4c", "\n".join(par + ["*SET_NODE_LIST", f10(77), f10(1, 2, 3, "&nn")]),
                                       body="  - type: split\n    divisions: 2\n  - type: split\n    divisions: 2\n")
        check("W-4 부모가 걸린 & 세트 · split → split — 경고 실행에 한 줄", rc == 0 and con.count("매개변수(&) 칸이 든 절점 세트(SID 77)") == 1, (rc, con[-500:]))

        print("V    살아남은 변이를 잡는 사례")
        # V-01 — _ONCE 의 Card 2(LCIDSF = 2)를 세트 번호로 읽으면 세트 2 를 하중 세트로 본다
        top = list(range(10, 19))
        ex = set2 + ["*SET_NODE_LIST", f10(9)] + [f10(*top[k:k + 8]) for k in range(0, len(top), 8)] + \
            ["*LOAD_NODE_SET_ONCE", f10(9, 3, 1, "1.0"), f10(2)]
        d, rc, con, nodes, bottom = go(binary, root, "v01", "\n".join(ex))
        check("V-01 *LOAD_NODE_SET_ONCE(Card 2 = 2) — 세트 2 는 넓히고(+12) 세트 9 만 하중 세트 경고",
              rc == 0 and "SID 2 +12" in con and "절점 세트 SID 9 는 *LOAD_NODE_SET 이 쓴다" in con and "절점 세트 SID 2 는 *LOAD_NODE_SET" not in con,
              (rc, con[-500:]))
        # V-06 — BIRTH_DEATH 둘째 카드의 BIRTH 「2」 를 절점으로 읽으면 1-2 모서리를 경고한다
        d, rc, con, nodes, bottom = go(binary, root, "v06", "\n".join(["*BOUNDARY_SPC_NODE_BIRTH_DEATH", f10(1, 0, 1, 1, 1), f10(2, 10)]))
        check("V-06 BIRTH_DEATH(절점 1 · 둘째 카드 2 10) — 경고 없음", rc == 0 and "*BOUNDARY_SPC_NODE_BIRTH_DEATH 줄" not in con, (rc, con[-400:]))
        # V-12 — _ID 의 ID 카드(2)를 절점으로 읽으면 1-2 모서리를 경고한다
        d, rc, con, nodes, bottom = go(binary, root, "v12", "\n".join(["*BOUNDARY_SPC_NODE_ID", f10(2) + "spc", f10(1, 0, 1, 1, 1)]))
        check("V-12 SPC _ID(ID 2 · 절점 1) — 경고 없음", rc == 0 and "*BOUNDARY_SPC_NODE_ID 줄" not in con, (rc, con[-400:]))
        # V-18 — 표 ④ 의 벌(group) 걸음 — 이력 _LOCAL_ID 의 HEADING 「2」 · 점용접 _ID 의 WID 「2」 를 절점으로 읽지 않는다
        for tag, kw, lines in (("이력 _LOCAL_ID(절점 1 · HEADING 2)", "*DATABASE_HISTORY_NODE_LOCAL_ID", [f10(1, 0, 0, 0), "2"]),
                               ("점용접 _ID(WID 2 · 1 18 / WID 7 · 3 16)", "*CONSTRAINED_SPOTWELD_ID", [f10(2), f10(1, 18), f10(7), f10(3, 16)])):
            d, rc, con, nodes, bottom = go(binary, root, "v18_" + ("a" if "이력" in tag else "b"), "\n".join([kw] + lines))
            check("V-18 %s — 경고 없음" % tag, rc == 0 and ("%s 줄" % kw) not in con, (rc, con[-300:]))
        # V-07 — GENERAL 의 SET_NODE 로 품은 세트 2 도 하중 세트
        ex = set2 + ["*SET_NODE_GENERAL", f10(9), f10("SET_NODE", 2), "*LOAD_NODE_SET", f10(9, 3, 1, "1.0")]
        d, rc, con, nodes, bottom = go(binary, root, "v07", "\n".join(ex))
        check("V-07 GENERAL SET_NODE 2 를 *LOAD_NODE_SET 이 씀 — 세트 2 그대로 · 경고", rc == 0 and "SID 2 +" not in con and
              "절점 세트 SID 2 는 *LOAD_NODE_SET 이 쓴다" in con, (rc, con[-400:]))
        # V-08 — 절점 1 의 SPC 줄 둘(x · y)은 합 — 절점 2(x y)와 함께 막은 자유도 x y
        d, rc, con, nodes, bottom = go(binary, root, "v08", "\n".join(["*BOUNDARY_SPC_NODE", f10(1, 0, 1, 0, 0), f10(1, 0, 0, 1, 0), f10(2, 0, 1, 1, 0)]))
        o = T.parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
        m = mid_of(o[0], 1, 2, nodes) if rc == 0 else None
        check("V-08 SPC 줄 여럿의 합 — 1-2 가운데 절점 SPC x y", rc == 0 and m is not None and o[3].get(m, [[0] * 7])[0][1:4] == [1, 1, 0],
              (rc, m, o[3].get(m), con[-300:]))
        # V-09 — 절점 1 의 IV 줄 둘이 값이 다르면 줄 없이 경고
        d, rc, con, nodes, bottom = go(binary, root, "v09", "\n".join(["*INITIAL_VELOCITY_NODE", f10(1, "0.0", "0.0", "-100.0"),
                                                                      f10(1, "0.0", "0.0", "-200.0"), f10(2, "0.0", "0.0", "-100.0")]))
        o = T.parse(os.path.join(d, "o.k")) if rc == 0 else ({}, {}, {}, {})
        m = mid_of(o[0], 1, 2, nodes) if rc == 0 else None
        check("V-09 값이 다른 IV 줄 둘 — 1-2 가운데 절점에 IV 없음 · 경고", rc == 0 and m is not None and m not in o[2] and
              "한 부모에 값이 다른 줄이 둘 이상" in con, (rc, m, con[-400:]))
        # V-10 — GENERATE_INCREMENT 1 9 2(홀수) — 두 끝이 다 홀수인 모서리는 없다
        d, rc, con, nodes, bottom = go(binary, root, "v10", "\n".join(["*SET_NODE_LIST_GENERATE_INCREMENT", f10(30), f10(1, 9, 2)]))
        check("V-10 GENERATE_INCREMENT 1 9 2 — 범위 꼴 경고 없음", rc == 0 and "SID 30(범위 꼴)" not in con, (rc, con[-400:]))
        # V-11 — offset 의 새 형상 경고가 GENERAL 의 NODE 줄(원천 절점 1 2)을 본다
        mat = "    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09  2.10E+05       0.3\n"
        off = ("  - type: offset\n    source_pid: 1\n    element_type: solid\n    thickness: 1.0\n    num_layers: 1\n"
               "    offset_direction: +z\n    connection_mode: tied\n    new_pid: 10\n" + mat)
        d, rc, con, nodes, bottom = go(binary, root, "v11", "\n".join(["*SET_NODE_GENERAL", f10(44), f10("NODE", 1, 2)]), body=off, kind="quad")
        check("V-11 offset — 새 형상 경고에 「목록 세트(SID 44)」(GENERAL 의 NODE 줄)", rc == 0 and "offset: 새 형상의 새 절점" in con and
              "목록 세트(SID 44)" in con, (rc, con[-400:]))
        # V-13 · V-14 — `+` 블록(20 칸)의 새 IV 줄 · 세트 줄
        ex = ["*SET_NODE_LIST +", f20(5)] + [f20(*bot[k:k + 4]) for k in range(0, len(bot), 4)] + \
             ["*INITIAL_VELOCITY_NODE +"] + [f20(n, "0.0", "0.0", "-1000.0") for n in range(1, 19)]
        d, rc, con, nodes, bottom = go(binary, root, "v13", "\n".join(ex))
        ivw, setw = [], []
        if rc == 0:
            L = open(os.path.join(d, "o.k")).read().split("\n")
            kw = None
            for l in L:
                if l.startswith("*"):
                    kw = l.strip()
                    continue
                if kw == "*INITIAL_VELOCITY_NODE +" and l.strip():
                    try:
                        if int(l[:20]) > 18: ivw.append(l)
                    except ValueError:
                        ivw.append("bad:" + l)
                if kw == "*SET_NODE_LIST +" and l.strip():
                    setw.append(l)
        newiv = [l for l in ivw if not l.startswith("bad:")]
        check("V-13 `+` 블록 — 새 IV 줄 33 이 20 칸(첫 20 칸이 새 번호)", rc == 0 and len(newiv) == 33 and len(ivw) == 33, (rc, ivw[:2], con[-300:]))
        news = [int(l[k:k + 20]) for l in setw[1:] for k in range(0, len(l), 20) if l[k:k + 20].strip()]
        check("V-14 `+` 블록 — 세트 5 의 새 멤버 12 가 20 칸으로(멤버 21)", rc == 0 and len(news) == 21 and len(set(news)) == 21, (rc, setw[:4]))
        # V-15 — flatten_includes: true 면 인클루드를 따로 읽지 않는다(넓히고 인클루드 경고 없음)
        inc = "*KEYWORD\n" + "\n".join(set2) + "\n*END\n"
        d, rc, con, nodes, bottom = go(binary, root, "v15", "*INCLUDE\nbc.k", head="flatten_includes: true\n", files={"bc.k": inc})
        check("V-15 flatten_includes — 인클루드의 세트 2 를 넓히고(+12) 인클루드 경고 없음", rc == 0 and "SID 2 +12" in con and "의 절점 세트 SID 2" not in con,
              (rc, con[-400:]))
        # V-16 — D1 · N4 = 0 의 6 절점 삼각 셸(덱 카드 1 2 5 0 10 11 12 0)도 삼각
        d = os.path.join(root, "v16")
        os.makedirs(d)
        text, nodes, els, bottom = T.deck("tri", cards=False)
        open(os.path.join(d, "t.k"), "w").write(text)
        open(os.path.join(d, "c.yaml"), "w").write("base_model: t.k\noutput: t6\noperations:\n  - type: tria6\n")
        T.run(binary, d, "assemble", "c.yaml")
        out, kw = [], None
        for l in open(os.path.join(d, "t6.k")).read().split("\n"):
            if l.startswith("*"):
                kw = l.split()[0].upper()
            elif kw == "*ELEMENT_SHELL" and l.strip() and not l.startswith("$"):
                v = [int(l[k:k + 8]) for k in range(0, len(l.rstrip()), 8)]
                v[5] = 0
                v[9] = 0
                l = "".join("%8d" % x for x in v)
            out.append(l)
        open(os.path.join(d, "t6z.k"), "w").write("\n".join(out))
        open(os.path.join(d, "b.yaml"), "w").write("model: t6z.k\noutput: b.k\nboundaries:\n  - part: 1\n    dof: xyz\n    direction: [0, 0, 1]\n"
                                                    "    select: direction\n    angle: 30.0\n")
        rc, con = T.run(binary, d, "boundary", "b.yaml")
        check("V-16 N4 = 0 의 6 절점 삼각 셸 boundary — 「nodes=25 (2차 중간절점 16 포함)」", rc == 0 and "nodes=25 (2차 중간절점 16 포함)" in con,
              (rc, con[-300:]))
        # V-17 — D1 · 덱 10 절점 사면체 하나의 옆면(1 2 4 · y = 0)을 고르면 그 면의 중간절점 N5(1-2) · N8(2-4) · N10(1-4) — 매뉴얼 차례(Vol_I 그림 19-31 ·
        #   2026-12-22 까지 이 시험의 덱은 N8 = 1-4 · N9 = 2-4 · N10 = 3-4 로 적혀 있었다)
        d = os.path.join(root, "v17")
        os.makedirs(d)
        P = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0), 4: (0, 0, 1), 5: (0.5, 0, 0), 6: (0.5, 0.5, 0), 7: (0, 0.5, 0), 8: (0.5, 0, 0.5),
             9: (0, 0.5, 0.5), 10: (0, 0, 0.5)}
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (n, *p) for n, p in sorted(P.items())]
        L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1), "".join("%8d" % n for n in range(1, 11)), "*PART", "t10", f10(1, 1, 1), "*SECTION_SOLID", f10(1, 16),
              "*MAT_ELASTIC", f10(1, "7.85E-9", "210000.0", "0.3"), "*END", ""]
        open(os.path.join(d, "m.k"), "w").write("\n".join(L))
        open(os.path.join(d, "b.yaml"), "w").write("model: m.k\noutput: b.k\nboundaries:\n  - part: 1\n    dof: xyz\n    direction: [0, -1, 0]\n"
                                                    "    select: direction\n    angle: 10.0\n")
        rc, con = T.run(binary, d, "boundary", "b.yaml")
        o = T.parse(os.path.join(d, "b.k")) if rc == 0 else ({}, {}, {}, {})
        mem = set(sum(o[1].values(), []))
        check("V-17 10 절점 사면체 옆면(1 2 4) — 세트 {1 2 4 5 8 10}", rc == 0 and mem == {1, 2, 4, 5, 8, 10}, (rc, sorted(mem), con[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        sys.exit(1)
    print("OK %d" % len(OKS))


if __name__ == "__main__":
    main()
