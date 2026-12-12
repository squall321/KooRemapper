#!/usr/bin/env python3
# 같은 assemble 의 앞 op 이 지은 새 파트(주 덱 *PART 에 없다)의 섹션을 뒤 op 이 두 걸음처럼 다루는지 보는 회귀 시험(10차 재검토 R7 · R4)
"""앞 op 이 지은 새 파트의 섹션(10차 재검토 R7 · R4 · 2026-12-12).

왜 이 시험이 있나.

  disconnect full 은 대상 파트의 *SECTION_SOLID 를 *SECTION_SOLID_PERI(ELFORM 48)로 바꾼다(설명서 §19 표 · §39 「두 걸음과 같은 산출」).
  같은 실행의 앞 op 이 지은 새 파트(offset 의 층 · restack 의 층 · fillet 의 사면체 파트 — 그 *PART · 섹션은 덱 줄이 아니라 덧붙인 블록에 있다)는
  요소만 떼고 섹션을 *SECTION_SOLID ELFORM 1 그대로 두었다(rc 0 — 두 걸음은 PERI 48 · 이어짐 없는 ELFORM 1 요소 덱). PERI 바꿔치기가 주 덱
  줄 · 섹션 사본만 보고 덧붙인 블록을 못 본 탓이다. 같은 뿌리로 disconnect full 을 두 번 이으면 둘째가 주 덱의 원 묶음을 다시 보아 같은 SECID
  의 PERI 를 두 번 지었다(rc 0 · 되읽기 strict rc 1 — 두 걸음은 그 파트를 새 SECID 로 옮긴다).
  elform(R4)은 「전부」 를 주 덱 파트로만 세어 새 파트의 섹션 ELFORM 을 그대로 둔 덱을 rc 0 으로 냈고(두 걸음은 바꾼다 · 23 은 새 파트 요소도 안
  올렸다), 새 PID 를 target_pid 로 주면 「elform: part 10 not found」 였다 — 결정 F2-2 는 앞 op 이 더한 요소(새 층)를 elform 이 고쳐야 하면 rc 1
  「앞 op · PID · 요소 수 — assemble 을 둘로 나눠」 다(설명서 §39).

무엇을 보나 — 칸마다 한 번에(op 을 모두 한 assemble) · 걸음마다(op 하나씩 앞 산출에)를 견준다.
  D-n ★두 길 모두 rc 0 · 요소(키워드 · PID · 코너 자리) · 쓰인 절점 자리 · 그 밖 카드(섹션 포함)가 같다 · 한 번에 산출의 되읽기 info --strict rc 0 ·
      덱의 SECID 가 저마다 한 번
      offset 솔리드 새 파트 → disconnect full(새 PID · 대상 전부) · restack 층 → disconnect full(대상 전부) · fillet 사면체 파트 → disconnect full ·
      disconnect full 두 번(주 덱 파트 · 새 파트) · offset 셸 새 파트 → disconnect full(셸은 그대로 — 앞 판과 같다) ·
      `*SECTION_SOLID_TITLE` 파트의 fillet 사면체 파트 → disconnect full(*SECTION_SOLID_PERI_TITLE 이 제목을 잇는다)
  E-n ★elform 이 새 파트를 고쳐야 하면(섹션 ELFORM 이 바뀌거나 요소를 올린다) 한 번에 rc 1 · 글 「elform: 같은 실행의 앞 op(…)」 · 「F2-2」 · 산출 없음
      — 대상 전부 · 새 PID 지정 · 솔리드 층 · 셸 층 · restack 층
  F-n 고칠 것이 없으면(건너뛰는 꼴 · 이미 그 ELFORM) 두 걸음과 같다 — 사면체 없는 파트의 16 · 솔리드 파트에 셸 별칭 · 이미 2 인 셸 층에 2 ·
      ★이미 1 인 새 파트에 1(target_pid 10 — 예전엔 「part 10 not found」)
  시작 판(69b52a1f)에서 빨강 — ★.

usage: test_chain_new_part_sections.py <KooRemapper 바이너리>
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
_spec = importlib.util.spec_from_file_location("more_ops", os.path.join(HERE, "test_chain_more_ops.py"))
MO = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MO)
MV, CA = MO.MV, MO.CA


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


MATC = "    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85E-09    210000       0.3\n"
LMAT = "        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"
OP = {"offS10": "  - type: offset\n    source_pid: 1\n    element_type: solid\n    offset_direction: -z\n    thickness: 0.5\n    num_layers: 1\n"
                "    connection_mode: none\n    new_pid: 10\n" + MATC,
      "offH10": "  - type: offset\n    source_pid: 3\n    element_type: shell\n    offset_direction: +z\n    thickness: 0.5\n    shell_thickness: 0.1\n"
                "    num_layers: 1\n    connection_mode: none\n    new_pid: 10\n" + MATC,
      "rstk": "  - type: restack\n    target_pid: 2\n    direction: z\n    element_type: solid\n    pid_refs: warn\n    layers:\n"
              "      - thickness: 0.5\n" + LMAT + "      - thickness: 0.5\n" + LMAT,
      "filTet": "  - type: fillet\n    target_pid: 1\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n    pid_refs: warn\n",
      "dfull1": "  - type: disconnect\n    mode: full\n    target_pid: 1\n",
      "dfull10": "  - type: disconnect\n    mode: full\n    target_pid: 10\n",
      "dfullA": "  - type: disconnect\n    mode: full\n    target_pid: 0\n",
      "el2A": "  - type: elform\n    target_elform: 2\n",
      "el2P10": "  - type: elform\n    target_pid: 10\n    target_elform: 2\n",
      "el23A": "  - type: elform\n    target_elform: 23\n",
      "el16A": "  - type: elform\n    target_elform: 16\n",
      "el16P10": "  - type: elform\n    target_pid: 10\n    target_elform: 16\n",
      "elBTA": "  - type: elform\n    target_elform: belytschko_tsay\n",
      "el1P10": "  - type: elform\n    target_pid: 10\n    target_elform: 1\n"}


def secids(text):
    """덱의 *SECTION_* 묶음 SECID(맨 · PERI 는 Card 1 첫 칸 — 이 시험의 덱은 묶음 하나씩)."""
    out, kw, t = [], None, 0
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            t = 1 if kw.startswith("*SECTION") and kw.endswith("_TITLE") else 0
            continue
        if kw is None or not kw.startswith("*SECTION") or l.startswith("$") or not l.strip():
            continue
        if t:
            t -= 1
            continue
        out.append((kw, int(l[:10])))
        kw = None
    return out


def steps(binary, root, tag, deck, ops):
    """한 번에(X/x.k) · 걸음마다(Y/s<n>.k)를 돌려 (한 번에 rc, 글, 산출, 걸음 rc, 글, 산출, 같은가)."""
    d = os.path.join(root, tag)
    X, Y = os.path.join(d, "X"), os.path.join(d, "Y")
    for dd in (X, Y):
        os.makedirs(dd)
        write(os.path.join(dd, "m.k"), deck)
    hdr = "material:\n  E: 210000.0\n  nu: 0.3\noperations:\n"
    write(os.path.join(X, "x.yaml"), "base_model: m.k\noutput: x\n" + hdr + "".join(OP[o] for o in ops))
    ry, oy, ty = 0, "", ""
    for k, o in enumerate(ops):
        write(os.path.join(Y, "s%d.yaml" % k), "base_model: %s\noutput: s%d\n" % ("m.k" if k == 0 else "s%d.k" % (k - 1), k) + hdr + OP[o])
        ry, oy = run(binary, Y, "assemble", "s%d.yaml" % k)
        if ry != 0:
            break
    if ry == 0:
        ty = open(os.path.join(Y, "s%d.k" % (len(ops) - 1)), encoding="utf-8", errors="replace").read()
    rx, ox = run(binary, X, "assemble", "x.yaml")
    tx = open(os.path.join(X, "x.k"), encoding="utf-8", errors="replace").read() if rx == 0 else ""
    same = rx == 0 and ry == 0 and MO.sig(tx) == MO.sig(ty) and MV.nodes_used(tx) == MV.nodes_used(ty) and MO.cards(tx, X, "x") == MO.cards(ty, Y, "s")
    rs, os_ = run(binary, X, "info", "x.k", "--strict") if rx == 0 else (1, "")
    return rx, ox, ry, oy, tx, ty, same, rs, os_


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="chain_newpart_")
    try:
        base, inv = MV.deck(), CA.deck("inv_h20")
        cases = [("offS10 → dfull10", base, ["offS10", "dfull10"]), ("offS10 → dfullA", base, ["offS10", "dfullA"]),
                 ("rstk → dfullA", base, ["rstk", "dfullA"]), ("filTet → dfullA", inv, ["filTet", "dfullA"]),
                 ("dfull1 → dfull1", base, ["dfull1", "dfull1"]), ("offS10 → dfull10 → dfull10", base, ["offS10", "dfull10", "dfull10"]),
                 ("offH10 → dfullA", base, ["offH10", "dfullA"]),
                 ("filTet(_TITLE) → dfullA", inv.replace("*SECTION_SOLID\n", "*SECTION_SOLID_TITLE\nsec one\n"), ["filTet", "dfullA"])]
        for k, (tag, deck, ops) in enumerate(cases, 1):
            rx, ox, ry, oy, tx, ty, same, rs, os_ = steps(binary, root, "D%d" % k, deck, ops)
            sx = secids(tx)
            ids = [s for _, s in sx]
            check("D-%d ★%s — 한 번에 = 걸음마다(섹션 포함) · 되읽기 strict rc 0 · SECID 한 번씩" % (k, tag),
                  same and rs == 0 and len(ids) == len(set(ids)), (rx, ry, sx, secids(ty), rs, ox[-300:], oy[-300:], os_[-300:]))
            if k == 1:
                check("D-1 새 파트 섹션(SECID 4)은 *SECTION_SOLID_PERI · 맨 *SECTION_SOLID 4 는 없다",
                      ("*SECTION_SOLID_PERI", 4) in sx and ("*SECTION_SOLID", 4) not in sx, sx)
            if k == 5:
                check("D-5 주 덱 파트를 두 번 — PID 1 은 새 섹션(SECID 4)으로 · 글 「원 섹션은 그대로 남는다」",
                      sx.count(("*SECTION_SOLID_PERI", 1)) == 1 and ("*SECTION_SOLID_PERI", 4) in sx and "원 섹션은 그대로 남는다" in ox, (sx, ox[-400:]))
            if k == 8:
                check("D-8 _TITLE 섹션의 사면체 파트 — 두 섹션 모두 *SECTION_SOLID_PERI_TITLE",
                      [kw for kw, _ in sx].count("*SECTION_SOLID_PERI_TITLE") == 2 and "*SECTION_SOLID_TITLE" not in [kw for kw, _ in sx], sx)
            if k == 6:
                check("D-6 새 파트를 두 번 — PID 10 은 새 섹션(SECID 5)으로 · 글 「원 섹션은 그대로 남는다」",
                      ("*SECTION_SOLID_PERI", 4) in sx and ("*SECTION_SOLID_PERI", 5) in sx and "원 섹션은 그대로 남는다" in ox, (sx, ox[-400:]))
        # R4 — elform 이 새 파트를 고쳐야 하면 rc 1(F2-2 글) · 고칠 것이 없으면 두 걸음과 같다
        refuse = [("offS10 → el2A", ["offS10", "el2A"]), ("offS10 → el2P10", ["offS10", "el2P10"]), ("offS10 → el23A", ["offS10", "el23A"]),
                  ("offH10 → el23A", ["offH10", "el23A"]), ("rstk → el23A", ["rstk", "el23A"]), ("offH10 → el16P10", ["offH10", "el16P10"])]
        for k, (tag, ops) in enumerate(refuse, 1):
            rx, ox, ry, oy, tx, ty, same, rs, os_ = steps(binary, root, "E%d" % k, base, ops)
            wrote = os.path.exists(os.path.join(root, "E%d" % k, "X", "x.k"))
            check("E-%d ★%s — 한 번에 rc 1 · 「elform: 같은 실행의 앞 op(」 · F2-2 · 산출 없음(두 걸음 rc %d)" % (k, tag, ry),
                  rx == 1 and "elform: 같은 실행의 앞 op(" in ox and "F2-2" in ox and not wrote and ry == 0, (rx, ry, ox[-400:]))
        same_ = [("offS10 → el16A", ["offS10", "el16A"]), ("offS10 → elBTA", ["offS10", "elBTA"]), ("offH10 → el2A", ["offH10", "el2A"]),
                 ("offS10 → el1P10", ["offS10", "el1P10"])]
        for k, (tag, ops) in enumerate(same_, 1):
            rx, ox, ry, oy, tx, ty, same, rs, os_ = steps(binary, root, "F%d" % k, base, ops)
            check("F-%d %s%s — 한 번에 = 두 걸음(rc 0 · 섹션 포함)" % (k, "★" if k == 4 else "", tag), same, (rx, ry, secids(tx), secids(ty), ox[-300:], oy[-300:]))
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
