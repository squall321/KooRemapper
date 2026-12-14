#!/usr/bin/env python3
# 같은 assemble 의 앞 op 이 덧붙인 *MAT · 새 파트를 matdb 가 두 걸음과 바이트 같게 고치는지 보는 회귀 시험(사용자 결정 Q2)
"""matdb 와 앞 op 이 덧붙인 재질 · 새 파트(2026-12-12 · 사용자 결정 Q2 · 10차 재검토 R2).

왜 이 시험이 있나.

  matdb 는 주 덱 줄(rawLines_)만 훑었다 — 같은 실행의 앞 op(offset · restack)이 덧붙인 블록의 *MAT(제목 있는 층 재질)과 새 파트의 *PART 는 보지
  못해, 한 번에 돌리면 그 재질이 그대로 남고(두 걸음은 DB 재질로 바꾼다 · J6 의 「이름 그대로 → 제목 재질 전부」 와 만나 차이가 컸다) 규칙 없는
  MID 맞춤 · damping_apply_to_all_parts 의 새 파트 감쇠 · match_part 의 새 파트도 빠졌다(rc 0). 결정 Q2 — 「matdb 가 덧붙인 *MAT 블록 · 새
  파트도 읽고 바꿔 두 걸음과 같은 산출을 낸다(새 고쳐 쓰기 길).」 matdb 는 덧붙인 블록 줄을 덱의 첫 *END 앞에 넣은 한 덱으로 셈을 돌리고 줄마다
  제 자리로 되돌리며, 넣는 카드(*MAT_ADD_THERMAL_EXPANSION · 감쇠 *SET_PART_LIST + *DAMPING_PART_* …)는 합치지 않은 길과 같이 주 덱의 첫 *END
  앞에 넣는다 — 뒤 op(merge · restack 의 PID 옮기기 · PIDREF 훑기)이 주 덱 줄을 보기 때문이다(11차 검토 D1 · 처음 판은 새 덧붙인 블록으로 보내
  merge 가 열팽창 PID 를 「1 2 3」(두 걸음 「4 4 3」)으로 두고 restack 기본 PIDREF rc 1 을 비켜 갔다). 그래서 쓴 덱의 블록 차례는 두 걸음과 다를
  수 있다(덧붙인 블록이 그 카드 뒤에 온다) — 견주기는 블록 차례 무관이다.

무엇을 보나 — 칸마다 한 번에(앞 op + matdb) 산출 x.k 와 두 걸음(앞 op → a.k → matdb) 산출 y.k 가 **블록 차례 무관으로 같다**(키워드 블록마다
  글자 그대로 · rc 0 둘 다).
  M-1 ★offset 의 제목 있는 층 재질(layer_mat) · match "Mobile.STS304"(J6 이름 그대로 → 제목 재질 전부)
  M-2 ★offset · match "layer"(제목 부분 맞춤)
  M-3 ★restack 층 두 장(layer_mat) · match "Mobile.STS304"
  M-4 ★restack · 규칙 없는 MID 맞춤(mat_type 만)
  M-5 ★offset(맨 *MAT_ELASTIC) · damping_preset + damping_apply_to_all_parts — 새 파트 PID 10 도 감쇠
  M-6 ★offset · match_part "Offset*"(새 파트에 새 MID)
  M-7 ★restack · damping_apply_to_all_parts
  M-8 ★offset 층 재질 + *MAT_ADD_EROSION · match_part — 새 MID 로 옮겨 고아가 된 층 재질의 덧붙임도 지운다(두 걸음과 같다)
  M-9 ★matdb 뒤에도 새 파트의 블록은 덧붙인 블록이다 — offset → matdb → elform 2 는 F2-2 글 rc 1(R4 그대로 · 블록을 주 덱 줄로 녹이면
      새 파트 섹션을 못 찾아 rc 0 으로 그대로 둔다)
  M-10 ★offset → matdb → disconnect full(PID 10) — 한 번에 = 걸음마다(요소 · 절점 · 섹션 포함 · R7 그대로)
  P ★앞 op(database · offset · control) × matdb(thermal · damping) × 뒤 op(merge · restack pid_refs: warn · restack 기본) 열여덟 칸 — 한 번에의
    rc = 걸음마다의 rc, 덱은 요소 · 쓰인 절점 · 그 밖 카드가 같다(11차 검토 D1 — 처음 판은 열팽창 PID · 감쇠 세트가 옮겨지지 않고 restack 기본이
    rc 0 으로 비켜 갔다)
  시작 판(69b52a1f)에서 빨강 — ★(P 는 Q2 처음 판 7c116fba 에서 빨강).

usage: test_chain_matdb_added.py <KooRemapper 바이너리>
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
_spec2 = importlib.util.spec_from_file_location("more_ops", os.path.join(HERE, "test_chain_more_ops.py"))
MO = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(MO)


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def upto_end(text):
    """덱의 첫 *END 까지(그 뒤는 LS-DYNA 가 읽지 않는다 — *END 뒤로 간 카드는 빠진 것으로 본다)."""
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if l.upper().startswith("*END"):
            return "\n".join(lines[:i + 1])
    return text


def blocks(text):
    """첫 *END 까지의 키워드 블록(1열 * 줄 + 뒤 줄)의 차례 무관 목록 — 블록 안은 글자 그대로(줄 끝 빈칸만 뗀다)."""
    out, cur = [], None
    for l in upto_end(text).split("\n"):
        l = l.rstrip()
        if l.startswith("*"):
            if cur is not None:
                out.append("\n".join(cur).rstrip("\n"))
            cur = [l]
        elif cur is not None:
            cur.append(l)
    if cur is not None:
        out.append("\n".join(cur).rstrip("\n"))
    return sorted(out)


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


HDR = "material:\n  E: 210000.0\n  nu: 0.3\n"
TMAT = "      *MAT_ELASTIC_TITLE\n      layer_mat\n           @MID@  7.85E-09    210000       0.3\n"
TMATE = TMAT + "      *MAT_ADD_EROSION\n           @MID@         1       0.0       0.0       0.0       0.0       1.0       1.0\n"
LMAT = "        material_card: |\n          *MAT_ELASTIC_TITLE\n          layer_mat\n               @MID@  7.85E-09    210000       0.3\n"
OFFT = ("  - type: offset\n    source_pid: 1\n    element_type: solid\n    offset_direction: -z\n    thickness: 0.5\n    num_layers: 1\n"
        "    connection_mode: tied\n    new_pid: 10\n    material_card: |\n")
RST = ("  - type: restack\n    target_pid: 2\n    direction: z\n    element_type: solid\n    pid_refs: warn\n    layers:\n      - thickness: 0.5\n" + LMAT +
       "      - thickness: 0.5\n" + LMAT)
MD = {"name": "  - type: matdb\n    mat_type: MAT_ELASTIC\n    materials:\n      - match: \"Mobile.STS304\"\n",
      "sub": "  - type: matdb\n    mat_type: MAT_ELASTIC\n    materials:\n      - match: \"layer\"\n",
      "mid_all": "  - type: matdb\n    mat_type: MAT_ELASTIC\n",
      "damp": "  - type: matdb\n    mat_type: MAT_ELASTIC\n    damping_preset: smartphone_drop\n    damping_apply_to_all_parts: true\n",
      "part": "  - type: matdb\n    mat_type: MAT_ELASTIC\n    materials:\n      - match_part: \"Offset*\"\n        match: \"STS304\"\n"}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="matdb_added_")
    deck = MV.deck()
    deckT = deck.replace("*MAT_ELASTIC\n", "*MAT_ELASTIC_TITLE\nbase steel\n")
    plain = OFFT + "      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n"
    cases = [("M-1", "offset 제목 층 재질 · match 이름 그대로(J6)", deckT, OFFT + TMAT, "name"),
             ("M-2", "offset · match 부분", deckT, OFFT + TMAT, "sub"),
             ("M-3", "restack 층 두 장 · match 이름 그대로", deckT, RST, "name"),
             ("M-4", "restack · 규칙 없는 MID 맞춤", deckT, RST, "mid_all"),
             ("M-5", "offset · damping_apply_to_all_parts(새 파트 감쇠)", deck, plain, "damp"),
             ("M-6", "offset · match_part(새 파트 새 MID)", deckT, OFFT + TMAT, "part"),
             ("M-7", "restack · damping_apply_to_all_parts", deckT, RST, "damp"),
             ("M-8", "offset 층 재질 + *MAT_ADD_EROSION · match_part(고아 덧붙임 지움)", deckT, OFFT + TMATE, "part")]
    try:
        for k, title, dk, at, mn in cases:
            d = os.path.join(root, k)
            os.makedirs(d)
            write(os.path.join(d, "m.k"), dk)
            write(os.path.join(d, "x.yaml"), "base_model: m.k\noutput: x\n" + HDR + "operations:\n" + at + MD[mn])
            write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: a\n" + HDR + "operations:\n" + at)
            write(os.path.join(d, "y.yaml"), "base_model: a.k\noutput: y\n" + HDR + "operations:\n" + MD[mn])
            rx, ox = run(binary, d, "assemble", "x.yaml")
            ra, oa = run(binary, d, "assemble", "a.yaml")
            ry, oy = run(binary, d, "assemble", "y.yaml") if ra == 0 else (ra, oa)
            tx = open(os.path.join(d, "x.k"), encoding="utf-8").read() if rx == 0 else ""
            ty = open(os.path.join(d, "y.k"), encoding="utf-8").read() if ry == 0 else ""
            check("%s ★%s — 한 번에 = 두 걸음(블록 차례 무관)" % (k, title), rx == 0 and ry == 0 and blocks(tx) == blocks(ty) and len(tx) > 0,
                  (rx, ra, ry, ox[-300:], oy[-300:]))
        # M-9 · M-10 — matdb 뒤의 op 이 새 파트를 여전히 앞 op 의 것으로 본다
        d = os.path.join(root, "M-9")
        os.makedirs(d)
        write(os.path.join(d, "m.k"), deckT)
        write(os.path.join(d, "x.yaml"), "base_model: m.k\noutput: x\n" + HDR + "operations:\n" + OFFT + TMAT + MD["name"] +
              "  - type: elform\n    target_elform: 2\n")
        rx, ox = run(binary, d, "assemble", "x.yaml")
        check("M-9 ★offset → matdb → elform 2 — F2-2 글 rc 1(새 파트는 여전히 앞 op 의 것)", rx == 1 and "elform: 같은 실행의 앞 op(" in ox and "F2-2" in ox,
              (rx, ox[-300:]))
        d = os.path.join(root, "M-10")
        X, Y = os.path.join(d, "X"), os.path.join(d, "Y")
        dfull = "  - type: disconnect\n    mode: full\n    target_pid: 10\n"
        for dd in (X, Y):
            os.makedirs(dd)
            write(os.path.join(dd, "m.k"), deckT)
        write(os.path.join(X, "x.yaml"), "base_model: m.k\noutput: x\n" + HDR + "operations:\n" + OFFT + TMAT + MD["name"] + dfull)
        write(os.path.join(Y, "s0.yaml"), "base_model: m.k\noutput: s0\n" + HDR + "operations:\n" + OFFT + TMAT)
        write(os.path.join(Y, "s1.yaml"), "base_model: s0.k\noutput: s1\n" + HDR + "operations:\n" + MD["name"])
        write(os.path.join(Y, "s2.yaml"), "base_model: s1.k\noutput: s2\n" + HDR + "operations:\n" + dfull)
        rx, ox = run(binary, X, "assemble", "x.yaml")
        ry = 0
        for s in ("s0", "s1", "s2"):
            if ry == 0:
                ry, oy = run(binary, Y, "assemble", s + ".yaml")
        tx = open(os.path.join(X, "x.k")).read() if rx == 0 else ""
        ty = open(os.path.join(Y, "s2.k")).read() if ry == 0 else ""
        same = rx == 0 and ry == 0 and MO.sig(tx) == MO.sig(ty) and MV.nodes_used(tx) == MV.nodes_used(ty) and MO.cards(tx, X, "x") == MO.cards(ty, Y, "s2")
        check("M-10 ★offset → matdb → disconnect full(PID 10) — 한 번에 = 걸음마다(섹션 포함)", same, (rx, ry, ox[-300:]))
        # P — 앞 op × matdb(넣는 카드) × 뒤 op(PID 를 옮기거나 훑는 op)
        PREV = {"database": "  - type: database\n    preset: all\n    dt: 0.001\n    dt_plot: 0.01\n",
                "offset": OFFT + "      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n",
                "control": "  - type: control\n    endtime: 0.01\n"}
        MDB = {"thermal": "  - type: matdb\n    mat_type: MAT_ELASTIC\n    thermal: true\n    materials:\n      - mid: 1\n        match: \"Mobile.STS304\"\n",
               "damping": MD["damp"]}
        LAYER = ("    layers:\n      - thickness: 0.4\n        material_card: |\n          *MAT_ELASTIC\n"
                 "               @MID@  7.85E-09    210000       0.3\n")
        NEXT = {"merge": "  - type: merge\n    pids: [1, 2]\n    direction: z\n    method: vrh\n    pid_refs: warn\n",
                "restack_warn": "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: solid\n    pid_refs: warn\n" + LAYER,
                "restack": "  - type: restack\n    target_pid: 1\n    direction: z\n    element_type: solid\n" + LAYER}
        for pn, pt in PREV.items():
            for mn, mt in MDB.items():
                for nn, nt in NEXT.items():
                    d = os.path.join(root, "P_%s_%s_%s" % (pn, mn, nn))
                    os.makedirs(d)
                    write(os.path.join(d, "m.k"), deck)
                    write(os.path.join(d, "x.yaml"), "base_model: m.k\noutput: x\n" + HDR + "operations:\n" + pt + mt + nt)
                    steps = [("s0", "m.k", pt), ("s1", "s0.k", mt), ("s2", "s1.k", nt)]
                    for sn, base, body in steps:
                        write(os.path.join(d, sn + ".yaml"), "base_model: %s\noutput: %s\n" % (base, sn) + HDR + "operations:\n" + body)
                    rx, ox = run(binary, d, "assemble", "x.yaml")
                    ry, oy = 0, ""
                    for sn, _, _ in steps:
                        ry, oy = run(binary, d, "assemble", sn + ".yaml")
                        if ry != 0 and sn != "s2":
                            break
                    px, py = os.path.join(d, "x.k"), os.path.join(d, "s2.k")
                    tx = upto_end(open(px, encoding="utf-8").read()) if os.path.exists(px) else ""
                    ty = upto_end(open(py, encoding="utf-8").read()) if os.path.exists(py) else ""
                    same = (rx == ry and bool(tx) == bool(ty) and
                            (not tx or (MO.sig(tx) == MO.sig(ty) and MV.nodes_used(tx) == MV.nodes_used(ty) and
                                        MO.cards(tx, d, "x") == MO.cards(ty, d, "s2"))))
                    check("P ★%s → matdb %s → %s — 한 번에 = 걸음마다(rc %d · 덱 내용)" % (pn, mn, nn, ry), same, (rx, ry, ox[-300:], oy[-300:]))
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
