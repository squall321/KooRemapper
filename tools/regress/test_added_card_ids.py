#!/usr/bin/env python3
# 같은 assemble 의 앞 op 이 덧붙인 카드(세트 · 접촉)의 번호를 뒤 op 이 다시 내지 않는지 보는 회귀 시험(δ8a M16)
"""앞 op 이 덧붙인 카드의 번호(δ8a M16 · 2026-12-12).

왜 이 시험이 있나.

  앞 op 이 지은 카드 가운데 일부(offset 의 tied 세트 · 접촉, restack 의 셸 계면 세트 …)는 덱을 쓸 때 *END 앞에 나가는 덧붙인 블록
  (addedKeywordBlocks_)에 있어 아직 덱 줄에 없다. load · contact · boundary · rbe 의 번호 커서는 덱 줄 · 인클루드만 세어, offset(셸 · tied)이 낸
  SET_SEGMENT 1 · 2 를 뒤 contact · load 가 또 냈다(rc 0 — 같은 번호의 세트 두 벌 · 두 걸음은 3 · 4). 이제 덧붙인 블록도 같은 스캐너로 센다.

덱 — PID 1 · 2 육면체 판(z = 1 면을 나눠 쓴다) · PID 3 사각 셸 판. 앞 op — offset(PID 3 셸 → 새 셸 층 PID 10 · tied).

무엇을 보나.
  K-1 ★offset → contact create(PID 1 · 2 세그먼트 · facing) — *SET_SEGMENT 번호가 겹치지 않는다 · 두 걸음과 같은 번호
  K-2 ★offset → load(PID 1 normal_pressure) — 같다
  K-3 되읽기 info --strict rc 0(K-1 · K-2 의 한 번에 산출)
  시작 판(3c451cd4)에서 빨강 — ★.

usage: test_added_card_ids.py <KooRemapper 바이너리>
"""
import collections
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


def set_ids(text, kw="*SET_SEGMENT"):
    """kw 로 시작하는 세트 블록마다 SID(제목 꼴이면 제목 다음 줄)."""
    out, lines = [], text.split("\n")
    for i, l in enumerate(lines):
        if not l.upper().startswith(kw):
            continue
        j = i + 1
        while j < len(lines) and (lines[j].startswith("$") or not lines[j].strip()):
            j += 1
        if l.upper().split()[0].endswith("_TITLE"):
            j += 1
            while j < len(lines) and (lines[j].startswith("$") or not lines[j].strip()):
                j += 1
        if j < len(lines):
            out.append(int(lines[j][:10]))
    return out


OFF = ("  - type: offset\n    source_pid: 3\n    element_type: shell\n    offset_direction: +z\n    thickness: 0.5\n    shell_thickness: 0.1\n"
       "    num_layers: 1\n    connection_mode: tied\n    new_pid: 10\n    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n")
CT = ("  - type: contact\n    actions:\n      - action: create\n        type: tied\n        slave: { pid: 1, facing: true, as_segment: true }\n"
      "        master: { pid: 2, facing: true, as_segment: true }\n        tolerance: 0.1\n")
LD = "  - type: load\n    loads:\n      - part: 1\n        mode: normal_pressure\n        value: 1.0\n"
HDR = "material:\n  E: 210000.0\n  nu: 0.3\noperations:\n"


def chain(binary, root, name, b):
    d = os.path.join(root, name)
    dx, dy = os.path.join(d, "X"), os.path.join(d, "Y")
    for dd in (dx, dy):
        os.makedirs(dd)
        write(os.path.join(dd, "m.k"), MV.deck())
    write(os.path.join(dx, "x.yaml"), "base_model: m.k\noutput: x\n" + HDR + OFF + b)
    write(os.path.join(dy, "a.yaml"), "base_model: m.k\noutput: a\n" + HDR + OFF)
    write(os.path.join(dy, "y.yaml"), "base_model: a.k\noutput: y\n" + HDR + b)
    rx, ox = run(binary, dx, "assemble", "x.yaml")
    ra, oa = run(binary, dy, "assemble", "a.yaml")
    ry, oy = run(binary, dy, "assemble", "y.yaml") if ra == 0 else (ra, oa)
    tx = open(os.path.join(dx, "x.k"), encoding="utf-8").read() if rx == 0 else ""
    ty = open(os.path.join(dy, "y.k"), encoding="utf-8").read() if ry == 0 else ""
    sr = run(binary, dx, "info", "x.k", "--strict") if rx == 0 else (1, "")
    return rx, ox, ry, oy, tx, ty, sr


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="added_ids_")
    strict = []
    try:
        for tag, name, b in (("K-1", "contact create", CT), ("K-2", "load", LD)):
            rx, ox, ry, oy, tx, ty, sr = chain(binary, root, tag, b)
            ix, iy = set_ids(tx), set_ids(ty)
            dup = [k for k, v in collections.Counter(ix).items() if v > 1]
            check("%s ★offset(tied) → %s — SET_SEGMENT 번호 겹침 없음 · 두 걸음과 같은 번호" % (tag, name),
                  rx == 0 and ry == 0 and ix and not dup and sorted(ix) == sorted(iy), (rx, ry, ix, iy, ox[-300:]))
            strict.append((tag, sr))
        bad = [(t, o[-300:]) for t, (r, o) in strict if r != 0]
        check("K-3 되읽기 info --strict rc 0(K-1 · K-2 의 한 번에 산출)", not bad, bad)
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
