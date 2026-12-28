#!/usr/bin/env python3
# 지운 파트 · 요소 · 절점의 번호와 같은 수가 값 칸 · 세트 번호 칸에 있어도 말하지 않고, 번호 칸에 있으면 말하는지 카드마다 짝으로 보는 회귀 시험
"""값 칸의 지운 번호 (2026-12-28).

왜 이 시험이 있나.

  번호 칸의 실수 꼴(40.0)을 정수로 읽게 한 뒤, 번호 칸이 아닌 자리까지 번호로 읽혔다 — 초기 응력의 응력값 줄, *SET_PART_LIST_GENERATE 의 속성
  칸(DA1 ~ DA4)이 지운 번호와 같은 수면 멀쩡한 덱이 종료 코드 1 이 됐다. 그 앞의 판도 merge 가 세트 번호 · 스위치 번호를 새 파트 번호로 갈아 썼다
  (*INITIAL_VELOCITY_GENERATION STYP 1 · *DEFORMABLE_TO_RIGID_AUTOMATIC · *CONSTRAINED_RIGID_BODIES_SET). *PART_MOVE 는 칸 폭이 달라 번호가 밀렸다.

무엇을 보나(카드의 칸은 Vol_I · Vol_II 의 카드 표).
  1. 조용한 쪽 — restack · merge · fillet 에서 카드마다 값 칸과 세트 · 곡선 번호 칸을 모두 지운 번호로 채운다(파트 · 요소 · 절점 번호를 차례로,
     41 과 41.0 꼴로). 종료 코드 0 · 발견 0 · 산출의 카드는 글자 그대로다. 칸 자리를 모르는 카드(UNKNOWN)만 정수 꼴에 말한다(전부터 그렇다)
  2. 말하는 쪽 — 같은 카드의 번호 칸 하나에 지운 번호를 넣으면 말한다. merge 가 옮겼으면 그 칸만 새 번호로 바뀌고 나머지 칸은 그대로다
  3. *SET_PART_LIST_GENERATE 의 범위 안쪽(끝값이 아닌 자리)에 지운 파트가 들면 말하고, 새 번호까지 담은 범위는 말하지 않는다
  4. 절점 번호를 1717.0 으로 적은 카드는 1717 로 적은 것과 같게 옮기고, 매개변수(&k)로 적은 번호 칸은 말한다. 제목 줄의 <글>은 매개변수가 아니다

게시 판(d7fbea2f)에서 빨간 항과 41.0 꼴의 퇴행이 있던 판(293f1b02)에서 빨간 항은 시험 끝의 수로 적는다.

usage: test_dead_number_in_value_cells.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_place_fragment as PF  # noqa: E402

FAILS = []
COUNT = [0]
P, E, N = 41, 505, 1717          # 지울 파트 · 그 요소 · 가운데 면의 절점
AP, AE, AN = 2, 9001, 9101       # 남는 파트 · 요소 · 절점


def check(name, ok, detail=""):
    COUNT[0] += 1
    if not ok:
        print("  %-100s FAIL" % name)
        FAILS.append("%s   %s" % (name, str(detail)[-700:]))


class Id:
    """번호 칸 — axis 는 PID · EID · NODE, alive 는 지우지 않는 번호"""
    def __init__(self, axis, alive):
        self.axis, self.alive = axis, alive


def pid(a=AP): return Id("PID", a)
def eid(a=AE): return Id("EID", a)
def nid(a=AN): return Id("NODE", a)


V = "V"      # 실수 값 칸
S = "S"      # 파트 · 요소 · 절점이 아닌 번호 칸(세트 · 곡선 · 상자 · 좌표계 · 스위치 …)
T8, M8 = (8, 16, 16, 16, 8, 8), (8, 8, 16, 8)


def g(*cells):
    return (10,) * len(cells), cells


CARDS = {
    # 파트 세트 — SID DA1 DA2 DA3 DA4 / 구성원
    "*SET_PART_LIST": [g(S, V, V, V, V), g(pid())],
    "*SET_PART_COLUMN": [g(S, V, V, V, V), g(pid(), V, V, V, V)],
    "*SET_PART_ADD": [g(S, V, V, V, V), g(S)],
    "*SET_PART_LIST_GENERATE": [g(S, V, V, V, V), g(pid(3), 3)],
    "*SET_PART_LIST_GENERATE_INCREMENT": [g(S, V, V, V, V), g(3, 9, S)],
    # 감쇠 · 강체 · 속도 — 고쳐 쓰는 표의 카드
    "*DAMPING_PART_MASS": [g(pid(), S, V, 1), g(V, V, V, V, V, V)],
    "*DAMPING_PART_MASS_SET": [g(S, S, V, 0)],
    "*DAMPING_PART_STIFFNESS": [g(pid(), V)],
    "*DAMPING_PART_STIFFNESS_SET": [g(S, V)],
    "*PART_MOVE": [(T8, (pid(), V, V, V, S, 0))],
    "*PART_MOVE set": [(T8, (S, V, V, V, S, 1))],
    "*BOUNDARY_PRESCRIBED_MOTION_RIGID": [g(pid(), 9, 0, S, V, S, V, V), g(V, V, 0)],
    "*BOUNDARY_PRESCRIBED_MOTION_RIGID_ID": [g(S), g(pid(), 3, 0, S, V, S, V, V)],
    "*BOUNDARY_PRESCRIBED_MOTION_SET": [g(S, 3, 0, S, V, S, V, V)],
    "*CONSTRAINED_RIGID_BODIES": [g(pid(2), pid(3), 0)],
    "*CONSTRAINED_RIGID_BODIES_SET": [g(pid(), S, 0)],
    "*INITIAL_VELOCITY_GENERATION": [g(pid(), 2, V, V, V, V, 0, S), g(V, V, V, V, V, V)],
    "*INITIAL_VELOCITY_GENERATION part set": [g(S, 1, V, V, V, V, 0, S), g(V, V, V, V, V, V)],
    "*INITIAL_VELOCITY_GENERATION node set": [g(S, 3, V, V, V, V, 0, S), g(V, V, V, V, V, V)],
    "*INITIAL_VELOCITY_GENERATION_START_TIME": [g(V)],
    "*MAT_ADD_THERMAL_EXPANSION": [g(pid(), S, V, S, V, S, V)],
    "*DEFORMABLE_TO_RIGID": [g(pid(2), pid(3), "PART")],
    "*DEFORMABLE_TO_RIGID part set": [g(S, 0, "PSET")],
    "*DEFORMABLE_TO_RIGID_AUTOMATIC": [g(S, 0, V, V, V, S, S), g(0, 0, 0, V, 1, 1, V), g(pid(2), pid(3), "PART"), g(pid(2), "PART")],
    "*DEFORMABLE_TO_RIGID_INERTIA": [g(pid()), g(V, V, V, V), g(V, V, V, V, V, V)],
    # 접촉
    "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE": [g(pid(2), pid(2), 3, 3, S, S), g(V, V, V, V, V, 0, V, V), g(V, V, V, V, V, V, V, V)],
    "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE sets": [g(S, S, 0, 0, S, S), g(V, V, V, V, V, 0, V, V), g(V, V, V, V, V, V, V, V)],
    # 초기 응력 · 변형률 — 머리 줄의 첫 칸만 번호다
    "*INITIAL_STRESS_SOLID": [g(eid(), 2), g(V, V, V, V, V, V, V), g(V, V, V, V, V, V, V)],
    "*INITIAL_STRESS_SOLID large": [g(eid(), 1, 8, 1), ((16,) * 5, (V,) * 5), ((16,) * 5, (V,) * 5), ((16,) * 5, (V,) * 5)],
    "*INITIAL_STRESS_SOLID_SET": [g(S, 1), g(V, V, V, V, V, V, V)],
    "*INITIAL_STRESS_SHELL": [g(eid(), 1, 2, 8), g(V, V, V, V, V, V, V, V), g(V, V, V, V, V, V, V, V), g(V, V, V, V, V, V, V, V), g(V, V, V, V, V, V, V, V)],
    "*INITIAL_STRESS_SHELL_SET": [g(S, 1, 1), g(V, V, V, V, V, V, V, V)],
    "*INITIAL_STRAIN_SOLID": [g(eid()), g(V, V, V, V, V, V)],
    "*INITIAL_STRAIN_SOLID_SET": [g(S), g(V, V, V, V, V, V)],
    # 요소 세트 · 이력
    "*SET_SOLID": [g(S, V, V, V, V), g(eid())],
    "*DATABASE_HISTORY_SOLID": [g(eid())],
    "*DATABASE_HISTORY_SOLID_SET": [g(S)],
    "*DATABASE_HISTORY_PART": [g(pid())],
    "*DATABASE_HISTORY_PART_SET": [g(S)],
    # 절점
    "*SET_NODE_LIST": [g(S, V, V, V, V), g(nid())],
    "*SET_NODE_COLUMN": [g(S, V, V, V, V), g(nid(), V, V, V, V)],
    "*SET_SEGMENT": [g(S, V, V, V, V), g(nid(), 9102, 9104, 9103, V, V, V, V)],
    "*LOAD_NODE_POINT": [g(nid(), 3, S, V, S)],
    "*LOAD_NODE_SET": [g(S, 3, S, V, S)],
    "*LOAD_SEGMENT": [g(S, V, V, nid(), 9102, 9104, 9103)],
    "*LOAD_SEGMENT_SET": [g(S, S, V, V)],
    "*INITIAL_VELOCITY": [g(S, 0, S), g(V, V, V, V, V, V)],
    "*INITIAL_VELOCITY_NODE": [g(nid(), V, V, V, V, V, V, S)],
    "*INITIAL_TEMPERATURE_NODE": [g(nid(), V)],
    "*INITIAL_TEMPERATURE_SET": [g(S, V)],
    "*LOAD_THERMAL_VARIABLE_NODE": [g(nid(), V, V, S)],
    "*BOUNDARY_SPC_NODE": [g(nid(), S, 1, 1, 1)],
    "*BOUNDARY_SPC_SET": [g(S, S, 1, 1, 1)],
    "*BOUNDARY_PRESCRIBED_MOTION_NODE": [g(nid(), 3, 0, S, V, S, V, V)],
    "*CONSTRAINED_EXTRA_NODES_NODE": [g(pid(), nid())],
    "*CONSTRAINED_EXTRA_NODES_SET": [g(pid(), S)],
    "*CONSTRAINED_SPOTWELD": [g(nid(), 9102, V, V, V, V, V, V)],
    "*CONSTRAINED_NODAL_RIGID_BODY": [g(S, S, S, nid())],
    "*CONSTRAINED_JOINT_SPHERICAL": [g(nid(), 9102, 0, 0, 0, 0, V, V)],
    "*DEFINE_COORDINATE_NODES": [g(S, nid(), 9102, 9103)],
    "*DATABASE_HISTORY_NODE": [g(nid())],
    "*DATABASE_HISTORY_NODE_SET": [g(S)],
    "*ELEMENT_MASS": [(M8, (9500, nid(), V, pid()))],
    # 하중 · 정의 · 물성 — 파트 · 요소 · 절점 칸이 없거나 하나뿐이다
    "*LOAD_BODY_Z": [g(S, V, S, V, V, V, S)],
    "*LOAD_RIGID_BODY": [g(pid(), 3, S, V, S)],
    "*DEFINE_CURVE": [g(S, 0, V, V, V, V), ((20, 20), (V, V)), ((20, 20), (V, V))],
    "*DEFINE_BOX": [g(S, V, V, V, V, V, V)],
    "*DEFINE_COORDINATE_SYSTEM": [g(S, V, V, V, V, V, V), g(V, V, V)],
    "*DEFINE_VECTOR": [g(S, V, V, V, V, V, V)],
    "*HOURGLASS": [g(S, 4, V, 0, V, V)],
    "*EOS_LINEAR_POLYNOMIAL": [g(S, V, V, V, V, V, V, V), g(V, V)],
    "*MAT_RIGID": [g(S, V, V, "0.3", V, V, V), g(0, 0, 0), g(V, V, V, V, V, V)],
    # 칸 자리를 모르는 카드
    "*AIRBAG_SIMPLE_PRESSURE_VOLUME": [g(S, 0, 0, V, V, V, V, V), g(V, V)],
    "*DEFINE_FRICTION": [g(S, V, V, V, V, V)],
    "*DATABASE_TRACER": [g(V, 0, V, V, V)],
}
# 칸 표에 없는 카드에 든 정수 꼴의 원 파트 번호는 「참고」로만 말한다(등급 maybe · 종료 코드 0 — 전부터 그렇다)
MAYBE = {"*DATABASE_HISTORY_SOLID_SET", "*DATABASE_HISTORY_PART_SET", "*DATABASE_HISTORY_NODE_SET", "*INITIAL_TEMPERATURE_NODE", "*CONSTRAINED_SPOTWELD",
         "*CONSTRAINED_NODAL_RIGID_BODY", "*CONSTRAINED_JOINT_SPHERICAL", "*DEFINE_BOX"}
# fillet 은 요소를 가르면서 칸 뜻을 못 정한 솔리드 블록이 있으면 값과 상관없이 거절한다(전부터 그렇다)
FILLET_REFUSES = {"*INITIAL_STRESS_SOLID_SET", "*INITIAL_STRAIN_SOLID", "*INITIAL_STRAIN_SOLID_SET"}
UNKNOWN = {"*AIRBAG_SIMPLE_PRESSURE_VOLUME", "*DEFINE_FRICTION", "*DATABASE_TRACER"}


def row(widths, cells):
    return "".join("%*s" % (w, c) for w, c in zip(widths, cells))


def card(name, value=None, hit=None, form="%d", set_=None):
    """값 칸 = value, 세트 · 곡선 번호 칸 = set_, hit 째 번호 칸 = 지운 번호 → 카드 줄"""
    out, k = [name.split(" ")[0]], 0
    dead = {"PID": P, "EID": E, "NODE": N}
    for widths, cells in CARDS[name]:
        r = []
        for c in cells:
            if isinstance(c, Id):
                r.append(form % dead[c.axis] if hit == k else c.alive)
                k += 1
            else:
                r.append(("0.5" if value is None else value) if c is V else (0 if set_ is None else set_) if c is S else c)
        out.append(row(widths, r))
    return out


def ids(name):
    return [c for _, cells in CARDS[name] for c in cells if isinstance(c, Id)]


def slab():
    """파트 41 — 3 × 2 × 2 요소, z 로 두 켜. 절점 1701 + i + 4 j + 12 k 라 가운데 면(k = 1)은 1713 ~ 1724 다"""
    at = lambda i, j, k: 1701 + i + 4 * j + 12 * k
    n = [PF.nline(at(i, j, k), (i, j, 0.5 * k)) for k in range(3) for j in range(3) for i in range(4)]
    e = [PF.i8(501 + i + 3 * j + 6 * k, P, at(i, j, k), at(i + 1, j, k), at(i + 1, j + 1, k), at(i, j + 1, k),
               at(i, j, k + 1), at(i + 1, j, k + 1), at(i + 1, j + 1, k + 1), at(i, j + 1, k + 1)) for k in range(2) for j in range(2) for i in range(3)]
    return n, e


def model(extra):
    """파트 41(두께 방향 두 요소 — 가운데 면의 절점이 지워진다) · 파트 2"""
    n1, e1 = slab()
    n2, e2 = PF.box(AN, AE, AP, (10, 0, 0), (11, 1, 1))
    mats = ["*MAT_ELASTIC", row((10,) * 4, (1, "7.8e-9", "2.0e5", "0.3"))]
    return "\n".join(["*KEYWORD", "*NODE"] + n1 + n2 + ["*ELEMENT_SOLID"] + e1 + e2 + ["*PART", "p", row((10,) * 3, (P, 1, 1)), "*PART", "q", row((10,) * 3, (AP, 1, 1)),
                      "*SECTION_SOLID", row((10,) * 2, (1, 1))] + mats + extra + ["*END", ""])


LAYER = "    thickness: 0.5\n    num_elements: 1\n    material_card: |\n      *MAT_ELASTIC\n        MID001  7.85E-09    210000       0.3\n"
CONFIG = {"restack": "model: a.k\noutput: o.k\ntarget_pid: %d\ndirection: z\nlayers:\n  - title: L1\n%s  - title: L2\n%s" % (P, LAYER, LAYER),
          "merge": "model: a.k\noutput: o.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [%d]\n    name: H\n" % P,
          "fillet": "base_model: a.k\noutput: o\noperations:\n  - type: fillet\n    target_pid: %d\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n" % P}


def fillet_model(extra):
    """뒤집힌 `_H8TOH20` 육면체 — 사면체 자식이 새 파트로 간다(test_fillet_pidrefs 와 같은 꼴)"""
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    pts += [(x + 1, y, z) for x, y, z in pts]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)] +
                     ["*PART", "conv", row((10,) * 3, (P, 1, 1)), "*PART", "other", row((10,) * 3, (AP, 2, 1)), "*SECTION_SOLID", row((10,) * 2, (1, 23)),
                      "*SECTION_SOLID", row((10,) * 2, (2, 1)), "*MAT_ELASTIC", row((10,) * 4, (1, "7.8e-9", "2.0e5", "0.3")),
                      "*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (1, P), "".join("%8d" % v for v in (5, 6, 7, 8, 1, 2, 3, 4)),
                      "*ELEMENT_SOLID", "%8d%8d" % (2, AP) + "".join("%8d" % (v + 8) for v in range(1, 9))] + extra + ["*END", ""])


def run(op, rows):
    """→ (종료 코드, 발견 (축, 등급) 들, 산출의 그 카드 줄, 화면)"""
    d = os.path.join(ROOT, "d")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    with open(os.path.join(d, "a.k"), "w", newline="\n", encoding="utf-8") as f:
        f.write(fillet_model(rows) if op == "fillet" else model(rows))
    with open(os.path.join(d, "r.yaml"), "w", newline="\n", encoding="utf-8") as f:
        f.write(CONFIG[op])
    p = subprocess.run([BIN, "assemble" if op == "fillet" else op, "r.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    log = p.stdout + p.stderr
    o = os.path.join(d, "o.k")
    text = open(o, encoding="utf-8").read().splitlines() if os.path.exists(o) else []
    found = {(a, b) for a, b in re.findall(r"PIDREF \[(PID|EID|NODE)\] line \d+ \S+ \((\w+)\)", "\n".join(text))} | \
            {(a, b) for a, b in re.findall(r"^\s*(?:\[INFO\]\s*)?\[(PID|EID|NODE)\] line \d+ \S+ \((\w+)\)", log, re.M)}
    out = []
    for b in PF.blocks([l for l in text if not l.startswith("$")]):
        if b[0] == rows[0]:
            out.append([b[0]] + b[1])
    return p.returncode, found, out, log


def quiet():
    print("1. 값 칸 · 세트 번호 칸의 지운 번호 — 말하지 않는다")
    for op in CONFIG:
        base = run(op, ["*DEFINE_VECTOR"] + card("*DEFINE_VECTOR")[1:])
        check("%s — 견줄 덱이 rc 0 이고 발견이 없다" % op, base[0] == 0 and not base[1], base)
        for name in CARDS:
            if op == "fillet" and name in FILLET_REFUSES:
                continue
            bad = []
            for dead in (P, E, N):
                for text in ("%d" % dead, "%d.0" % dead):
                    rows = card(name, value=text, set_=text)
                    rc, found, out, log = run(op, rows)
                    if name in UNKNOWN and "." not in text and dead == P:
                        if not found:
                            bad.append((text, "칸을 모르는 카드인데 말이 없다"))
                        continue
                    if name in MAYBE and "." not in text and dead == P:
                        found -= {("PID", "maybe")}
                    if rc or found or rows not in out:
                        bad.append((text, rc, sorted(found), out if rows not in out else "", log[-200:] if rc and not found else ""))
            check("%s %s — 값 칸을 %d · %d · %d(정수 · 실수 꼴)로 채워도 rc 0 · 발견 0 · 카드 그대로" % (op, name, P, E, N), not bad, bad[:2])


def spoken():
    print("2. 번호 칸의 지운 번호 — 말하고, merge 가 옮기면 그 칸만 바뀐다")
    for op in CONFIG:
        for name in CARDS:
            for k, c in enumerate(ids(name)):
                if op == "fillet" and (c.axis != "PID" or name == "*CONSTRAINED_EXTRA_NODES_NODE"):
                    continue                                     # 새 파트로 옮긴 것만 말한다(원 파트의 절점은 남는다)
                bad = []
                for form in ("%d", "%d.0"):
                    rows = card(name, hit=k, form=form)
                    rc, found, out, log = run(op, rows)
                    grades = {b for a, b in found if a == c.axis}
                    # 기준 강체(LRB)는 원 파트가 남는 fillet 에서 그대로 맞다
                    if op == "fillet" and "DEFORMABLE_TO_RIGID" in name and name != "*DEFORMABLE_TO_RIGID_INERTIA" and c.alive == 3:
                        if grades:
                            bad.append((form, rc, sorted(found)))
                        continue
                    if not grades:
                        bad.append((form, rc, sorted(found), log[-200:]))
                    # *MAT_ADD_THERMAL_EXPANSION 은 섞은 물성으로 새로 쓴다(칸 하나를 바꾸는 카드가 아니다)
                    if op == "merge" and grades == {"moved"} and "SET_PART" not in name and "THERMAL_EXPANSION" not in name:
                        m = re.search(r"새 층 PID: (\d+)", log)
                        want = [x.replace(form % P if "." in form else "%d" % P, "@") for x in rows]
                        same = [[re.sub(r"\s+", " ", l.replace("%s" % (m.group(1) if m else "?"), "@")).strip() for l in b] for b in out]
                        want = [re.sub(r"\s+", " ", x).strip() for x in want]
                        wide = {len(l) for l in rows}
                        if want not in same or not any({len(l.rstrip()) for l in b[1:2]} == {len(rows[1].rstrip())} for b in out):
                            bad.append((form, "옮긴 카드", out, want, wide))
                check("%s %s 의 번호 칸 %d(%s) — %s · 실수 꼴도 말한다" % (op, name, k + 1, c.axis, {"PID": P, "EID": E, "NODE": N}[c.axis]), not bad, bad[:2])


def forms():
    print("4. 절점 번호를 1717.0 으로 적은 카드는 1717 과 같게, 매개변수(&k)로 적은 번호 칸은 말한다")
    for op in ("restack", "merge"):
        for name in CARDS:
            for k, c in enumerate(ids(name)):
                dead = {"PID": P, "EID": E, "NODE": N}[c.axis]
                if c.axis == "NODE":
                    lit, real = run(op, card(name, hit=k)), run(op, card(name, hit=k, form="%d.0"))
                    check("%s %s — 절점 %d.0 이 %d 과 같다(종료 코드 · 발견 · 산출 카드)" % (op, name, dead, dead), lit[:3] == real[:3], (lit[:3], real[:3]))
                rows = [l.replace("%6d" % dead, "%6s" % "&k") for l in card(name, hit=k)] + ["*PARAMETER", "%-10s%10d" % ("I k", dead)]
                rc, found, out, log = run(op, rows)
                kept = op == "merge" and "THERMAL_EXPANSION" in name     # 섞은 물성으로 새로 쓴다
                check("%s %s — 번호 칸 %d(%s)의 &k 를 말한다" % (op, name, k + 1, c.axis), kept or any(a == c.axis for a, _ in found), (rc, sorted(found), log[-200:]))
    param, xyz = ["*PARAMETER", "%-10s%10d" % ("I k", P), "%-10s%10d" % ("I one", 1)], ("-1.234567890E+01",) * 3
    for op in ("restack", "merge"):
        rc, found, out, log = run(op, ["*PART_MOVE", row(T8, ("&k",) + xyz + (0, 0))] + param)
        check("%s *PART_MOVE — 이동량이 16 칸을 꽉 채워도 PID 칸의 &k 를 말한다" % op, any(a == "PID" for a, _ in found), (rc, sorted(found), log[-200:]))
        rc, found, out, log = run(op, ["*PART_MOVE", row(T8, ("&k",) + xyz + (0, "&one"))] + param)
        check("%s *PART_MOVE — IFSET 이 1(&one)이면 첫 칸은 파트 세트 번호다(말 없음)" % op, rc == 0 and not found, (rc, sorted(found), log[-200:]))
    title = ["*SET_PART_LIST_TITLE", "side <one> &two", row((10,), (75,)), row((10,), (AP,))]
    for op in CONFIG:
        rc, found, out, log = run(op, title)
        check("%s — *SET_PART_LIST_TITLE 의 제목 글 <one> · &two 는 매개변수 칸이 아니다(경고 없음)" % op, rc == 0 and "매개변수로 적은 칸" not in log, (rc, log[-400:]))


def ranges():
    print("3. 범위로 적은 파트 세트")
    more = ["*PART", "far", row((10,) * 3, (60, 1, 1))]          # 새 파트가 61 부터 나와 40 ~ 42 밖이다
    for op in CONFIG:
        inside = run(op, ["*SET_PART_LIST_GENERATE", row((10,), (75,)), row((10, 10), (P - 1, P + 1))] + more)
        check("%s — 끝값이 아닌 자리에 든 지운 파트도 말한다(rc 1)" % op, inside[0] == 1 and ("PID", "unknown") in inside[1], (inside[:2], inside[3][-300:]))
        whole = run(op, ["*SET_PART_LIST_GENERATE", row((10,), (75,)), row((10, 10), (1, 99999))])
        check("%s — 새 번호까지 담은 범위(1 ~ 99999)는 그대로 맞다(rc 0 · 말 없음)" % op, whole[0] == 0 and not whole[1], whole)
        step = run(op, ["*SET_PART_LIST_GENERATE_INCREMENT", row((10,), (75,)), row((10, 10, 10), (P - 1, P + 3, 2))])
        check("%s — 걸음이 건너뛰는 번호는 범위에 없다(rc 0 · 말 없음)" % op, step[0] == 0 and not step[1], step)
    d = PF.deck(contact=False)
    rc, log, *_ = PF.run({"phone.k": d[:d.index("*SET_PART_LIST")] + ["*SET_PART_LIST_GENERATE", PF.c10(75, "40.0", 0.0), PF.c10(30, 30), "*END"], "part.k": PF.solid_frag()})
    check("place_fragment — SID 줄의 속성 40.0 은 비운 파트 40 이 아니다(rc 0)", rc == 0, (rc, log[-300:]))


def main():
    global BIN, ROOT
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    PF.BIN = BIN = os.path.abspath(sys.argv[1])
    PF.ROOT = ROOT = tempfile.mkdtemp(prefix="dead_value_")
    try:
        quiet()
        spoken()
        ranges()
        forms()
    finally:
        shutil.rmtree(ROOT, ignore_errors=True)
    print("\n항 %d · 실패 %d" % (COUNT[0], len(FAILS)))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
