#!/usr/bin/env python3
# 표에 없던 op 이 같은 assemble 의 앞 op 이 더하거나 차수를 바꾼 요소를 못 읽으면 rc 1 · 읽으면 두 걸음과 같은지 보는 회귀 시험(사용자 결정 F3-2 (가))
"""앞 op 의 요소와 표에 없던 op(2026-12-12 · 사용자 결정 F3-2 (가)).

왜 이 시험이 있나.

  F2-2 는 165 칸 표(split · refine · convert · elform · fillet · disconnect · offset · extract_surface)의 op 만 들었다. 표에 없던 op 을 같은 꼴
  (앞 op — split · refine 이 PID 1 · 3 을 쪼갬 / hex20 · quad8 이 차수를 바꿈)로 재 보니 여럿이 앞 op 의 요소를 못 읽어 rc 0 으로 두 걸음과 다른
  덱을 내거나(면 · 절점 고르기가 주 덱 요소만 · 초기 응력이 더한 요소에 없음 · 올린 요소의 중간절점을 옮기지 않음 · strip 이 더한 요소를 못
  지움 · generate 가 옛 곁 표를 새 상자에 묻힘) 우연히 rc 1 이었다. 결정 — 못 읽는 op 은 받은 F2-2 글로 rc 1, 읽는 op 은 두 걸음과 같다.

덱 — PID 1 · 2 육면체 판(z = 1 면을 나눠 쓴다) · PID 3 사각 셸 판(z = 5). 칸마다 한 번에(앞 op + 뒤 op) · 두 걸음(앞 산출에 뒤 op)을 견준다.
  R-n ★거절 — 한 번에 rc 1 · 글 「<op>: 같은 실행의 앞 op(…)이 …」(strip 의 덧붙인 카드는 「… 앞 op 이 덧붙인 카드(…)…」) · 「F2-2」 · 산출 없음
  새 파트 — 앞 op(offset)이 지은 PID 10(주 덱에 없다)을 대상으로: 찾지 못하는 op(formstrain · matswap · iga · offset 원천) · 덧붙인 카드를 못 지우는
  strip 은 R, 새 솔리드 파트를 읽는 squeeze · indent · bend · wrap · 덧붙인 세트 뒤의 contact(δ8a M16)는 S
  ★덧붙인 블록의 둘째 키워드(10차 재검토 R5) — fillet 사면체 파트의 *SECTION + *PART 블록에서 *PART · restack 층 재질 *MAT_ELASTIC +
  *MAT_ADD_EROSION 에서 *MAT_ADD_EROSION 을 지우는 strip 도 R(예전엔 블록의 첫 키워드만 보아 rc 0 으로 그 카드가 남았다)
  S-n 같다 — 둘 다 rc 0 · 요소(키워드 · PID · 코너 자리) · 쓰인 절점 자리 · 그 밖 카드(인클루드 안 포함)가 같다
  시작 판(3c451cd4)에서 빨강 — R 의 대부분(시험 끝에 센다).

usage: test_chain_more_ops.py <KooRemapper 바이너리>
"""
import collections
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
_spec = importlib.util.spec_from_file_location("moved", os.path.join(HERE, "test_chain_moved_nodes.py"))
MV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MV)
CA = MV.CA


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


A = {"split1": "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n",
     "refine1": "  - type: refine\n    target_pid: 1\n    ratio: 2\n",
     "refine3": "  - type: refine\n    target_pid: 3\n    ratio: 2\n",
     "hex20_1": "  - type: hex20\n    target_pid: 1\n",
     "quad8_3": "  - type: quad8\n    target_pid: 3\n",
     # 앞 op 이 지은 새 파트(PID 10 — 주 덱에 없다): 솔리드 층 · 셸 층(tied — 세트 · 접촉을 덧붙인다)
     "offS10": "  - type: offset\n    source_pid: 1\n    element_type: solid\n    offset_direction: -z\n    thickness: 0.5\n    num_layers: 1\n"
               "    connection_mode: tied\n    new_pid: 10\n    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n",
     "offH10": "  - type: offset\n    source_pid: 3\n    element_type: shell\n    offset_direction: +z\n    thickness: 0.5\n    shell_thickness: 0.1\n"
               "    num_layers: 1\n    connection_mode: tied\n    new_pid: 10\n    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n",
     # 덧붙인 블록에 키워드가 여럿(R5) — fillet 이 변환 옵션 육면체의 사면체 자식을 옮긴 새 파트(*SECTION + *PART 한 블록 · CA.deck("inv_h20")) ·
     # restack 층 재질 *MAT_ELASTIC + *MAT_ADD_EROSION(한 블록)
     "filTet": "  - type: fillet\n    target_pid: 1\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n    pid_refs: warn\n",
     "rstkMA": "  - type: restack\n    target_pid: 2\n    direction: z\n    element_type: solid\n    pid_refs: warn\n    layers:\n" +
               ("      - thickness: 0.5\n        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"
                "          *MAT_ADD_EROSION\n               @MID@         1       0.0       0.0       0.0       0.0       1.0       1.0\n") * 2}
DAT = "\n".join(" ".join("%.9f" % (0.05 * (j / 14.0) ** 2) for j in range(15)) for _ in range(9)) + "\n"
BBOX = "    data_bbox:\n      x_min: -1\n      x_max: 4\n      y_min: -1\n      y_max: 4\n"


def B(name, P):
    return {
        "squeeze": "  - type: squeeze\n    target_pid: %d\n    eps_y: 0.1\n" % P,
        "indent": "  - type: indent\n    target_pid: %d\n    depth: 0.1\n    direction: -z\n    r1: 0.5\n    r2: 0.5\n    shape:\n      type: polygon\n"
                  "      points:\n        - [1.0, 1.0]\n        - [2.0, 1.0]\n        - [2.0, 2.0]\n" % P,
        "restack": MV.B["restack"].replace("target_pid: 1", "target_pid: %d" % P),
        "offset": MV.B["offset"].replace("source_pid: 1", "source_pid: %d" % P),
        "boundary": "  - type: boundary\n    boundaries:\n      - part: %d\n        dof: xyz\n        select: all\n" % P,
        "load": "  - type: load\n    loads:\n      - part: %d\n        mode: normal_pressure\n        value: 1.0\n" % P,
        "rbe": "  - type: rbe\n    rbe:\n      - part: %d\n        select: all\n        type: rbe2\n        mode: spider\n" % P,
        "merge": "  - type: merge\n    target_pids: [1, 2]\n    pid_refs: warn\n",
        "replace": "  - type: replace\n    target_pid: %d\n    detail_flat: flat.k\n    shell_bent: bent.k\n    prestress: false\n" % P,
        "bend": "  - type: bend\n    target_pid: %d\n    plane: xy\n    mode: deform\n    source: formula\n    expression: \"0.01*x1*x1\"\n" % P,
        "bendS": "  - type: bend\n    target_pid: %d\n    plane: xy\n    mode: stress\n    source: formula\n    expression: \"0.01*x1*x1\"\n" % P,
        "formstrain": "  - type: formstrain\n    target_pid: %d\n" % P,
        "iga": "  - type: iga\n    targets:\n      - target_pid: %d\n        element_size: 1.0\n        bbox_scale: 1.2\n" % P,
        "warpage": "  - type: warpage\n    target_pid: %d\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: \"+z\"\n    unit: mm\n    mode: prestress\n" % P + BBOX,
        "warpageD": "  - type: warpage\n    target_pid: %d\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: \"+z\"\n    unit: mm\n    mode: deform\n" % P + BBOX,
        "wrap": "  - type: wrap\n    target_pid: %d\n    axis: z\n    center: [1.5, 1.5]\n    tension: 100.0\n" % P,
        "hfdamp": "  - type: hfdamp\n    dt_target: 1.0e-7\n    mode: selective\n",
        "hfdampG": "  - type: hfdamp\n    dt_target: 1.0e-6\n    mode: global\n",
        "strip": "  - type: strip\n    keywords: [\"%s\"]\n" % ("*ELEMENT_SOLID" if P == 1 else "*ELEMENT_SHELL"),
        "stripN": "  - type: strip\n    keywords: [\"*NODE\"]\n",
        "stripM": "  - type: strip\n    keywords: [\"*MAT_ELASTIC\"]\n",
        "stripB": "  - type: strip\n    keywords: [\"*MAT_ELASTIC\"]\n",
        "stripP": "  - type: strip\n    keywords: [\"*PART\"]\n",
        "stripE": "  - type: strip\n    keywords: [\"*MAT_ADD_EROSION\"]\n",
        "contactD": "  - type: contact\n    actions:\n      - action: detect\n        scope: all\n        type: tied\n        auto_create: true\n        tolerance: 0.1\n",
        "contactF": "  - type: contact\n    actions:\n      - action: create\n        type: tied\n        slave: { pid: 1, facing: true, as_segment: true }\n"
                    "        master: { pid: 2, facing: true, as_segment: true }\n        tolerance: 0.1\n",
        "contactP": "  - type: contact\n    actions:\n      - action: create\n        type: tied\n        slave: { pid: 1 }\n        master: { pid: 2 }\n",
        "update": "  - type: update\n    dynain: u.dynain\n",
        "matswap": "  - type: matswap\n    bundle: rubber.k\n    pid: %d\n" % P,
        "generate": "  - type: generate\n    lx: 2.0\n    ly: 2.0\n    lz: 1.0\n    nx: 1\n    ny: 1\n    nz: 1\n    pid: 9\n    mid: 9\n    secid: 9\n",
    }[name]


def curved_plastic(deck):
    """PID 3 셸 판을 휘고(z = 5 + 0.1 (x - 1.5)²) 소성 재질(MID 3 · SIGY 200)을 준다 — formstrain 이 초기 변형을 짓는 꼴."""
    out, innode = [], False
    for l in deck.split("\n"):
        if l.startswith("*"):
            innode = l.strip().upper() == "*NODE"
        elif innode and len(l) >= 56 and abs(float(l[40:56]) - 5.0) < 1e-9:
            l = l[:40] + "%16.6f" % (5.0 + 0.1 * (float(l[8:24]) - 1.5) ** 2)
        out.append(l)
    mat = ("*MAT_PIECEWISE_LINEAR_PLASTICITY\n         37.850e-09  210000.0      0.30     200.0    1000.0       0.0       0.0\n"
           "       0.0       0.0         0         0       0.0         0\n" + ("       0.0" * 8 + "\n") * 2)
    return "\n".join(out).replace("         3         3         1", "         3         3         3").replace("*END", mat + "*END")


def sig(text):
    xyz, elems = CA.parse(text)
    c = collections.Counter()
    for kw, eid, pid, nodes, ex in elems:
        c[(kw, pid, tuple(sorted(str(xyz.get(n, ("?", n))) for n in set(nodes[:8]) if n > 0)), ex)] += 1
    return c


def cards(text, d, stem):
    out, kw = collections.defaultdict(list), None
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            continue
        if kw is None or kw == "*NODE" or kw.startswith("*ELEMENT_") or l.startswith("$") or not l.strip():
            continue
        if kw.startswith("*INCLUDE"):
            f = l.strip()
            p = os.path.join(d, f)
            it = open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
            out["INC " + (f.replace(stem, "@", 1) if f.startswith(stem) else f)].append(repr((sorted(sig(it).items()), cards(it, d, stem))))
            continue
        out[kw].append(" ".join(l.split()))
    return {k: sorted(v) for k, v in out.items()}


def chain(binary, root, a, b, deck):
    P = 3 if a in ("refine3", "quad8_3") else 10 if a in ("offS10", "offH10") else 1
    d = os.path.join(root, a + "_" + b)
    dirs = (os.path.join(d, "X"), os.path.join(d, "Y"))
    for dd in dirs:
        os.makedirs(dd)
        write(os.path.join(dd, "m.k"), deck)
        shutil.copy(os.path.join(REPO, "tests", "test_shell_flat.k"), os.path.join(dd, "flat.k"))
        shutil.copy(os.path.join(REPO, "tests", "test_shell_bent.k"), os.path.join(dd, "bent.k"))
        shutil.copy(os.path.join(REPO, "examples", "matswap", "rubber.k"), os.path.join(dd, "rubber.k"))
        write(os.path.join(dd, "w.dat"), DAT)
        write(os.path.join(dd, "u.dynain"), "*KEYWORD\n*NODE\n       1             0.1             0.0             0.0\n*END\n")
    hdr = "material:\n  E: 210000.0\n  nu: 0.3\noperations:\n"
    write(os.path.join(dirs[0], "x.yaml"), "base_model: m.k\noutput: x\n" + hdr + A[a] + B(b, P))
    write(os.path.join(dirs[1], "a.yaml"), "base_model: m.k\noutput: a\n" + hdr + A[a])
    write(os.path.join(dirs[1], "y.yaml"), "base_model: a.k\noutput: y\n" + hdr + B(b, P))
    rx, ox = run(binary, dirs[0], "assemble", "x.yaml")
    ra, oa = run(binary, dirs[1], "assemble", "a.yaml")
    ry, oy = run(binary, dirs[1], "assemble", "y.yaml") if ra == 0 else (ra, oa)
    tx = open(os.path.join(dirs[0], "x.k"), encoding="utf-8", errors="replace").read() if rx == 0 else ""
    ty = open(os.path.join(dirs[1], "y.k"), encoding="utf-8", errors="replace").read() if ry == 0 else ""
    same = rx == 0 and ry == 0 and sig(tx) == sig(ty) and MV.nodes_used(tx) == MV.nodes_used(ty) and \
        cards(tx, dirs[0], "x") == cards(ty, dirs[1], "y")
    return rx, ox, ry, oy, same, os.path.exists(os.path.join(dirs[0], "x.k"))


REFUSE = [("restack", "split1"), ("restack", "hex20_1"), ("offset", "split1"), ("offset", "hex20_1"), ("offset", "quad8_3"),
          ("boundary", "split1"), ("load", "refine3"), ("rbe", "refine1"), ("merge", "split1"), ("replace", "refine1"),
          ("warpage", "split1"), ("warpageD", "hex20_1"), ("strip", "split1"), ("stripN", "hex20_1"), ("contactD", "split1"),
          ("contactF", "refine1"), ("generate", "hex20_1"), ("hfdamp", "split1"), ("squeeze", "hex20_1"), ("indent", "refine3"),
          ("indent", "quad8_3"), ("bend", "refine3"), ("bend", "hex20_1"), ("wrap", "refine3"), ("formstrain", "refine3")]
# 새 파트(앞 op 이 지은 PID 10) — 찾지 못하는 op 은 F2-2 글로 rc 1(예전엔 「not found」 · iga 솔리드 층은 rc 0 다른 박스 · strip 은 덧붙인 카드가 남음)
REFUSE += [("formstrain", "offS10"), ("matswap", "offS10"), ("iga", "offS10"), ("offset", "offH10"), ("iga", "offH10"), ("stripB", "offH10")]
# 덧붙인 블록의 둘째 키워드를 지우는 strip(R5 — 예전엔 블록의 첫 키워드만 보아 rc 0 · 그 카드가 남았다)
REFUSE += [("stripP", "filTet"), ("stripE", "rstkMA")]
SAME = [("squeeze", "split1"), ("indent", "split1"), ("bend", "split1"), ("bendS", "hex20_1"), ("wrap", "split1"), ("offset", "refine3"),
        ("warpage", "hex20_1"), ("boundary", "hex20_1"), ("iga", "split1"), ("update", "split1"), ("matswap", "split1"),
        ("hfdampG", "split1"), ("contactP", "split1"), ("stripM", "split1"),
        # 새 솔리드 파트를 읽는 op · 덧붙인 세트 뒤의 contact(δ8a M16 — 세트 번호를 다시 내지 않는다)
        ("squeeze", "offS10"), ("indent", "offS10"), ("bend", "offS10"), ("wrap", "offS10"), ("contactF", "offH10")]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="chain_more_")
    try:
        base = MV.deck()
        for k, (b, a) in enumerate(REFUSE, 1):
            rx, ox, ry, oy, same, wrote = chain(binary, root, a, b, curved_plastic(base) if b == "formstrain" else CA.deck("inv_h20") if a == "filTet" else base)
            op = {"warpageD": "warpage", "stripN": "strip", "stripB": "strip", "stripP": "strip", "stripE": "strip", "contactD": "contact",
                  "contactF": "contact"}.get(b, b)
            lead = "%s: 같은 실행의 앞 op 이 덧붙인 카드(" % op if b in ("stripB", "stripP", "stripE") else "%s: 같은 실행의 앞 op(" % op
            check("R-%d ★%s → %s — 한 번에 rc 1 · F2-2 글 · 산출 없음" % (k, a, b),
                  rx == 1 and lead in ox and "F2-2" in ox and not wrote, (rx, ox[-400:], ry))
        for k, (b, a) in enumerate(SAME, 1):
            rx, ox, ry, oy, same, _ = chain(binary, root, a, b, base)
            check("S-%d %s → %s — 두 걸음과 같다" % (k, a, b), same, (rx, ox[-300:], ry, oy[-300:]))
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
