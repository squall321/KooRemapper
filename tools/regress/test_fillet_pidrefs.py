#!/usr/bin/env python3
# fillet 이 사면체 자식을 새 파트로 옮긴 원 PID 를 가리키는 카드에 새 PID 를 더하는지(G5 「더하기」) 보는 회귀 시험(δ8a · 2026-12-05 결정)
"""fillet 새 파트를 가리키는 카드(사용자 결정 2026-12-05 G5 (라) — restack 의 PIDREF 규칙을 「더하기」 뜻으로).

왜 이 시험이 있나.

  fillet 이 변환 옵션 육면체의 사면체 자식을 새 파트로 옮기면(test_fillet_tet10_part.py) 원 PID 를 가리키던 세트 · 접촉 · 경계 카드는 옮긴 요소를
  더는 덮지 않는다. 규칙 — 원 PID 가 든 *SET_PART_LIST(_TITLE) · *SET_PART_COLUMN 에는 새 PID 를 더하고(원 PID 는 남긴다 · COLUMN 은 줄 복제),
  접촉 Card 1 이 원 PID 를 파트로 직접 가리키면 {원 PID, 새 PID} 의 새 파트 세트로 바꾸고 STYP 3 → 2, 그 밖에 원 PID 를 직접 가리키는 카드(스칼라
  PID 칸 · 칸 뜻이 카드마다 다른 키워드 · *INCLUDE 가 있는 덱)는 덱 머리의 $ KOOREMAPPER-PIDREF 블록에 적고 덱을 쓴 뒤 rc 1(이미 있는 연산 공통 키
  pid_refs: warn 이면 같은 보고에 rc 0). restack 쪽 글 · 동작은 그대로다.

무엇을 보나(덱 — PID 1 에 뒤집힌 `_H8TOH20` 육면체 · 사면체 자식은 새 PID 3 · PID 2 는 다른 솔리드).
  G-1 ★*SET_PART_LIST 7(1, 2) → (1, 2, 3) · rc 0 · PIDREF 블록 fillet 낱말(moved)
  G-2 ★*SET_PART_LIST_TITLE 도 같다
  G-3 ★*SET_PART_COLUMN — 원 PID 1 줄을 새 PID 3 줄로 복제(칸 A1-A4 그대로)
  G-4 ★접촉 SSTYP 3 · SSID 1 → 새 *SET_PART_LIST(1, 3) · SSTYP 2 · MSTYP 3 · MSID 2 그대로
  G-5 접촉 SSTYP 2 · 세트 7(1, 2) — 세트에 3 이 더해지고 접촉 Card 1 은 그대로
  G-6 ★*DAMPING_PART_MASS 1(스칼라 PID 칸) — 덱을 쓰고 rc 1 · PIDREF 블록 manual · 글은 fillet 낱말
  G-7 ★같은 덱 + pid_refs: warn(fillet 항목) — rc 0 · 같은 보고 · 「모르는 키」 경고 없음(이미 있는 공통 키)
  G-8 ★*INCLUDE 가 있는 덱 — PIDREF [ALL] left · rc 1
  G-9 원 PID 를 가리키는 카드가 없으면 PIDREF 블록 없음 · rc 0
  G-10 ★restack 의 PIDREF 머리 글은 그대로(「restack/merge 가 비운 PID…」)
  G-11 ★refine(셸 THICKNESS · BETA) 뒤 fillet 의 세트 고침이 줄을 끼워도 refine 자식의 BETA 가 남는다(δ8a M8)
  G-12 ★fillet(못 더한 자리 · strict) → 뒤 fillet(pid_refs: warn) — --strict-no-write 를 줘도 플래그 없는 판정과 같다(rc 0 · 덱을 쓴다 · 2026-12-06 —
       끝까지 가는 「뒤에 warn」 셈에 fillet 이 빠져 플래그를 주면 첫 처리 뒤에 rc 1 이었다)
  G-13 ★면 둘로 적지 않는 접촉(*CONTACT_RIGID_SURFACE · _INTERIOR · _SPG …) — 셋째 · 넷째 칸이 3 이어도 Card 1 을 고치지 않는다(2026-12-26 · 전엔 세트 번호를
       새 파트 세트로 바꿨다). ★파트를 바로 적는 _ENTITY · _SPG 는 새 파트가 그 접촉에 들지 않는다고 말한다(maybe · rc 0)
  G-14 ★한 키워드에 쌓은 스칼라 카드(*DAMPING_PART_MASS) — 원 PID 가 둘째 줄에 있어도 말한다(전엔 첫 줄만 보고 rc 0)
  G-15 ★기준 강체(LRB) 칸의 원 PID 는 말하지 않는다 — 원 PID 는 남고 LRB 는 하나뿐이다. PID 칸은 전처럼 말한다
  시작 판(3c451cd4)에서 빨강 — 시험 끝에 센다.

usage: test_fillet_pidrefs.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
PTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
INV = (5, 6, 7, 8, 1, 2, 3, 4)
FIL = "  - type: fillet\n    target_pid: 1\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write(text)


def deck(extra=(), head=("*KEYWORD",)):
    pts = PTS + [(x + 1, y, z) for (x, y, z) in PTS]
    L = list(head) + ["*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)]
    L += ["*PART", "conv", "%10d%10d%10d" % (1, 1, 1), "*PART", "other", "%10d%10d%10d" % (2, 2, 1),
          "*SECTION_SOLID", "%10d%10d" % (1, 23), "*SECTION_SOLID", "%10d%10d" % (2, 1),
          "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
          "*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (1, 1), "".join("%8d" % v for v in INV),
          "*ELEMENT_SOLID", "%8d%8d" % (2, 2) + "".join("%8d" % (v + 8) for v in range(1, 9))]
    L += list(extra) + ["*END", ""]
    return "\n".join(L)


def blocks(text):
    out = []
    for l in text.split("\n"):
        if l.startswith("*"):
            out.append([l.strip(), []])
            continue
        if out and not l.startswith("$"):
            out[-1][1].append(l.rstrip("\r"))
    return out


def one(binary, root, name, text, files=None, item=FIL):
    d = os.path.join(root, name)
    os.makedirs(d)
    write(os.path.join(d, "h.k"), text)
    for fn, ft in (files or {}).items():
        write(os.path.join(d, fn), ft)
    write(os.path.join(d, "f.yaml"), "base_model: h.k\noutput: f\noperations:\n" + item)
    rc, out = run(binary, d, "assemble", "f.yaml")
    fk = os.path.join(d, "f.k")
    t = open(fk, encoding="utf-8").read() if os.path.exists(fk) else ""
    return rc, out, t


def pidref(t):
    return [l for l in t.split("\n") if l.startswith("$ KOOREMAPPER-PIDREF")]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="fillet_pidref_")
    try:
        # G-1
        rc, out, t = one(binary, root, "g1", deck(["*SET_PART_LIST", "%10d" % 7, "%10d%10d" % (1, 2)]))
        b = blocks(t)
        check("G-1 rc 0", rc == 0, out[-400:])
        check("G-1 ★세트 7 에 새 PID 3 을 더한다(1 · 2 는 남김)", ["*SET_PART_LIST", ["%10d" % 7, "%10d%10d" % (1, 2), "%10d" % 3]] in b, b)
        pr = pidref(t)
        check("G-1 ★PIDREF 머리 — fillet 낱말 · moved", bool(pr) and "fillet 이 사면체 자식을 새 파트로 옮긴 원 PID" in pr[0] and any("(moved)" in l for l in pr), pr)
        # G-2
        rc, out, t = one(binary, root, "g2", deck(["*SET_PART_LIST_TITLE", "my set", "%10d" % 7, "%10d%10d" % (1, 2)]))
        check("G-2 ★*SET_PART_LIST_TITLE 도 더한다", rc == 0 and ["*SET_PART_LIST_TITLE", ["my set", "%10d" % 7, "%10d%10d" % (1, 2), "%10d" % 3]] in blocks(t), (blocks(t), out[-300:]))
        # G-3
        col1 = "%10d%10.3f%10.3f%10.3f%10.3f" % (1, 0.5, 0.0, 0.0, 0.0)
        rc, out, t = one(binary, root, "g3", deck(["*SET_PART_COLUMN", "%10d" % 7, col1, "%10d%10.3f%10.3f%10.3f%10.3f" % (2, 0.7, 0.0, 0.0, 0.0)]))
        check("G-3 ★*SET_PART_COLUMN — 원 PID 1 줄 뒤에 새 PID 3 줄(칸 그대로)", rc == 0 and
              ["*SET_PART_COLUMN", ["%10d" % 7, col1, "%10d" % 3 + col1[10:], "%10d%10.3f%10.3f%10.3f%10.3f" % (2, 0.7, 0.0, 0.0, 0.0)]] in blocks(t), (blocks(t), out[-300:]))
        # G-4
        c1 = "%10d%10d%10d%10d" % (1, 2, 3, 3)
        rc, out, t = one(binary, root, "g4", deck(["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", c1, "%10.1f%10.1f" % (0.2, 0.2), ""]))
        b = blocks(t)
        cards = [x[1] for x in b if x[0] == "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"]
        sets = [x[1] for x in b if x[0] == "*SET_PART_LIST"]
        nsid = int(cards[0][0][:10]) if cards and cards[0] else -1
        check("G-4 ★접촉 SSID → 새 파트 세트 · SSTYP 2 · MSID 2 · MSTYP 3 그대로", rc == 0 and cards and cards[0][0][10:40] == "%10d%10d%10d" % (2, 2, 3) and
              [("%10d" % nsid), "%10d%10d" % (1, 3)] in sets, (cards, sets, out[-300:]))
        # G-5
        rc, out, t = one(binary, root, "g5", deck(["*SET_PART_LIST", "%10d" % 7, "%10d%10d" % (1, 2),
                                                   "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", "%10d%10d%10d%10d" % (7, 2, 2, 3), "%10.1f%10.1f" % (0.2, 0.2), ""]))
        b = blocks(t)
        check("G-5 세트에 3 이 더해지고 접촉 Card 1 은 그대로", rc == 0 and ["*SET_PART_LIST", ["%10d" % 7, "%10d%10d" % (1, 2), "%10d" % 3]] in b and
              [x for x in b if x[0] == "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"][0][1][0] == "%10d%10d%10d%10d" % (7, 2, 2, 3), (b, out[-300:]))
        # G-6 · G-7
        damp = ["*DAMPING_PART_MASS", "%10d%10d" % (1, 0)]
        rc, out, t = one(binary, root, "g6", deck(damp))
        pr = pidref(t)
        check("G-6 ★스칼라 PID 칸 — 덱을 쓰고 rc 1 · PIDREF manual · fillet 낱말", rc == 1 and t and any("*DAMPING_PART_MASS (manual)" in l for l in pr) and
              "새 PID 를 더하지 못한" in out, (rc, pr, out[-500:]))
        rc, out, t = one(binary, root, "g7", deck(damp), item=FIL + "    pid_refs: warn\n")
        pr = pidref(t)
        check("G-7 ★pid_refs: warn — rc 0 · 같은 보고 · 모르는 키 경고 없음", rc == 0 and any("*DAMPING_PART_MASS (manual)" in l for l in pr) and
              "모르는 키" not in out, (rc, pr, out[-400:]))
        # G-8
        inc = "*KEYWORD\n*END\n"
        rc, out, t = one(binary, root, "g8", deck(head=("*KEYWORD", "*INCLUDE", "inc.k")), files={"inc.k": inc})
        pr = pidref(t)
        check("G-8 ★*INCLUDE 가 있는 덱 — PIDREF [ALL] left · rc 1 · 덱은 썼다", rc == 1 and t and any("[ALL]" in l and "(left)" in l for l in pr), (rc, pr, out[-400:]))
        # G-9
        rc, out, t = one(binary, root, "g9", deck())
        check("G-9 원 PID 참조가 없으면 PIDREF 블록 없음 · rc 0", rc == 0 and not pidref(t), (rc, pidref(t), out[-300:]))
        # G-10 — restack 의 머리 글 그대로
        d = os.path.join(root, "g10")
        os.makedirs(d)
        pts = [(x, y, z) for z in (0.0, 1.0) for y in (0.0, 1.0) for x in (0.0, 1.0)]
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)]
        L += ["*PART", "p", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1),
              "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
              "*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 4, 3, 5, 6, 8, 7)),
              "*DAMPING_PART_MASS", "%10d%10d" % (1, 0), "*END", ""]
        write(os.path.join(d, "r.k"), "\n".join(L))
        mat = "        material_card: |\n          *MAT_ELASTIC\n               @MID@  7.85E-09    210000       0.3\n"
        write(os.path.join(d, "r.yaml"), "base_model: r.k\noutput: o\noperations:\n  - type: restack\n    target_pid: 1\n    direction: z\n    pid_refs: warn\n"
              "    layers:\n      - thickness: 0.5\n" + mat + "      - thickness: 0.5\n" + mat)
        rc, out = run(binary, d, "assemble", "r.yaml")
        t = open(os.path.join(d, "o.k"), encoding="utf-8").read() if os.path.exists(os.path.join(d, "o.k")) else ""
        pr = pidref(t)
        check("G-10 ★restack 의 PIDREF 머리 글 그대로(restack/merge 가 비운 PID…)", rc == 0 and pr and
              "reference(s) — restack/merge 가 비운 PID·지운 요소·지운 노드를 가리키던 자리입니다" in pr[0] and "fillet" not in "\n".join(pr), (rc, pr, out[-300:]))
        # G-11 — refine(셸 *ELEMENT_SHELL_THICKNESS · BETA 30) 뒤 fillet 의 세트 고침이 rawLines_ 에 줄을 끼워도 refine 자식의 BETA 가 남는다(M8)
        pts = PTS + [(x, y, 5.0) for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1))]
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)]
        L += ["*SET_PART_LIST", "%10d" % 7, "%10d%10d" % (1, 3),
              "*PART", "conv", "%10d%10d%10d" % (1, 1, 1), "*PART", "sh", "%10d%10d%10d" % (3, 3, 1),
              "*SECTION_SOLID", "%10d%10d" % (1, 23), "*SECTION_SHELL", "%10d%10d" % (3, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
              "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
              "*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (1, 1), "".join("%8d" % v for v in INV),
              "*ELEMENT_SHELL_THICKNESS", "%8d%8d%8d%8d%8d%8d" % (5, 3, 9, 10, 11, 12), "%16.4f%16.4f%16.4f%16.4f%16.4f" % (0.5, 0.6, 0.7, 0.8, 30.0), "*END", ""]
        ref = "  - type: refine\n    target_pid: 3\n    ratio: 2\n"
        rc, out, t = one(binary, root, "g11", "\n".join(L), item=ref + FIL + "    pid_refs: warn\n")
        rows = [x[1] for x in blocks(t) if x[0] == "*ELEMENT_SHELL_THICKNESS"]
        c2 = [r for rr in rows for r in rr[1::2]]
        check("G-11 ★refine → fillet(세트 고침) — refine 자식 넷의 Card 2 BETA 30 이 남는다(M8)", rc == 0 and len(c2) == 4 and all(r.rstrip().endswith("30.0000") for r in c2),
              (rc, rows, out[-300:]))
        # G-12 — 뒤 fillet 의 pid_refs: warn 과 --strict-no-write
        damp12 = ["*DAMPING_PART_MASS", "%10d%10d" % (1, 0)]
        two = FIL + "  - type: fillet\n    target_pid: 2\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n    pid_refs: warn\n"
        rc1, out1, t1 = one(binary, root, "g12a", deck(damp12), item=two)
        d12 = os.path.join(root, "g12b")
        os.makedirs(d12)
        write(os.path.join(d12, "h.k"), deck(damp12))
        write(os.path.join(d12, "f.yaml"), "base_model: h.k\noutput: f\noperations:\n" + two)
        rc2, out2 = run(binary, d12, "assemble", "f.yaml", "--strict-no-write")
        wrote2 = os.path.exists(os.path.join(d12, "f.k"))
        check("G-12 ★뒤 fillet 의 pid_refs: warn — 플래그 없이 rc 0 · --strict-no-write 도 rc 0 · 덱을 쓴다", rc1 == 0 and t1 and rc2 == 0 and wrote2,
              (rc1, rc2, wrote2, out2[-400:]))
        # G-13 — 면 둘로 적지 않는 접촉
        ten = lambda *v: "".join("%10s" % x for x in v)
        for k, (kw, row) in enumerate((("*CONTACT_RIGID_SURFACE", ten(9, 1, 0, 3)), ("*CONTACT_INTERIOR", ten(1, 9, 3)), ("*CONTACT_AUTO_MOVE", ten(1, 5, 3)),
                                       ("*CONTACT_ENTITY", ten(1, 2, 3, 0)), ("*CONTACT_SPG", ten(1, 9, 3)))):
            rc, out, t = one(binary, root, "g13%d" % k, deck([kw, row]))
            said = [l for l in pidref(t) if kw in l]
            part = kw in ("*CONTACT_ENTITY", "*CONTACT_SPG")      # 첫 칸이 PID 다(Vol_I 11-157 · 11-183) — 나머지 셋의 1 은 PSID · 세트 번호다
            check("G-13 ★%s — Card 1 은 그대로" % kw, rc == 0 and [kw, [row]] in blocks(t), (rc, [b for b in blocks(t) if b[0] == kw], out[-300:]))
            check("G-13 ★%s — %s" % (kw, "새 PID 3 이 그 접촉에 들지 않는다고 말한다" if part else "말하지 않는다"),
                  len(said) == 1 and "(maybe)" in said[0] and "원 PID 1 " in said[0] and "새 PID 3 " in said[0] if part else not said, pidref(t))
        # G-14 — 쌓인 스칼라 카드
        rc, out, t = one(binary, root, "g14", deck(["*DAMPING_PART_MASS", ten(2, 0), ten(1, 0)]))
        said = [l for l in pidref(t) if "*DAMPING_PART_MASS" in l]
        check("G-14 ★둘째 줄의 원 PID 1 을 말하고 rc 1", rc == 1 and len(said) == 1 and "(manual)" in said[0] and "원 PID 1 " in said[0], (rc, pidref(t), out[-300:]))
        # G-15 — 기준 강체(LRB) 칸. 원 PID 는 남고 LRB 는 하나뿐이라(Vol_I 5-81) 새 PID 를 더할 자리가 아니다
        for k, (name, rows, want) in enumerate((("*DEFORMABLE_TO_RIGID 의 LRB", ["*DEFORMABLE_TO_RIGID", ten(2, 1)], 0), ("*DEFORMABLE_TO_RIGID 의 PID", ["*DEFORMABLE_TO_RIGID", ten(1, 2)], 1),
                                                ("_AUTOMATIC 의 LRB", ["*DEFORMABLE_TO_RIGID_AUTOMATIC", ten(3, 0, 0, 0, 0), ten("", 0, 0, "", 1, 0), ten(2, 1, "PART")], 0),
                                                ("_AUTOMATIC 의 PID", ["*DEFORMABLE_TO_RIGID_AUTOMATIC", ten(3, 0, 0, 0, 0), ten("", 0, 0, "", 1, 0), ten(1, 2, "PART")], 1),
                                                ("강제 운동(VAD 4)의 LRB", ["*BOUNDARY_PRESCRIBED_MOTION_RIGID", ten(2, 1, 4, 5), ten("0.0", "0.0", 1)], 0),
                                                ("강제 운동의 PID", ["*BOUNDARY_PRESCRIBED_MOTION_RIGID", ten(2, 1, 2, 5), ten(1, 2, 2, 5)], 1))):
            rc, out, t = one(binary, root, "g15%d" % k, deck(rows))
            said = [l for l in pidref(t) if rows[0] in l]
            check("G-15 %s%s — %s" % ("" if want else "★", name, "원 PID 1 을 말하고 rc 1" if want else "말하지 않는다"), rc == want and len(said) == want, (rc, pidref(t), out[-300:]))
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
