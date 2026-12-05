#!/usr/bin/env python3
# fillet 이 변환 옵션 육면체를 나눈 사면체 자식을 새 파트 · 섹션(ELFORM 17 · <원 제목>_TET10)으로 옮기는지 보는 회귀 시험(δ8a · 2026-12-05 결정)
"""fillet 사면체 자식의 새 파트(사용자 결정 2026-12-05 「새 파트 · 섹션으로 옮긴다」 · 번호 「가장 큰 번호 다음 · <원 제목>_TET10」 · F2-1).

왜 이 시험이 있나.

  fillet 의 야코비안 고침이 변환 옵션 육면체(`*ELEMENT_SOLID_H8TOH20` · `_H8TOH27` · `_H8TOH64`)를 사면체 다섯으로 나누면 자식은 사면체의 변환 옵션
  `*ELEMENT_SOLID_TET4TOTET10` 이다. 그런데 자식은 부모 파트(섹션 ELFORM 23 …)에 남았다 — Vol_I *ELEMENT_SOLID Remark 1 은 `_TET4TOTET10` 에
  ELFORM 16 · 17 을 요구한다. 이제 자식은 원 PID 마다 새 PID · SECID(덱에서 가장 큰 번호 다음 · 인클루드까지)로 간다. 새 섹션은 원 섹션 Card 1 사본
  (SECID 와 ELFORM 17 만 · `_TITLE` 이면 제목 뒤 _TET10), 새 *PART 는 원 블록 사본(제목 뒤 _TET10 · PID · SECID 만 — MID 등 나머지 칸 · 옵션 덧카드
  그대로). 원 파트가 강체(*MAT_RIGID)이거나 *PART_INERTIA 면 restack 과 같은 꼴로 rc 1(F2-1).

무엇을 보나(덱 — 뒤집힌 `_H8TOH20` 육면체 하나 · 파트 · 섹션 꼴을 바꿔 가며).
  T-1 ★맨 *PART — 자식이 PID 2 · *PART 2 제목 conv_TET10 · SECID 2 · MID 1 · *SECTION_SOLID 2 ELFORM 17 · 원 *PART · 섹션 바이트 그대로
  T-2 ★*PART_CONTACT · T-3 *PART_PRINT — 새 파트도 같은 키워드 · 덧카드 원문
  T-4 ★Card 2 여덟 칸(EOSID · HGID · GRAV · ADPOPT · TMID) 원문 그대로
  T-5 ★PID 5 가 이미 있으면 새 PID 6(가장 큰 번호 다음) · T-6 ★쌓인 섹션 묶음(SECID 7)이면 새 SECID 8
  T-7 ★*SECTION_SOLID_TITLE — 새 섹션도 _TITLE · 제목 뒤 _TET10 · T-8 AET 칸 원문 그대로
  T-9 ★긴 제목 — 80 바이트 안(74 + _TET10) · T-10 ★UTF-8 긴 제목 — 글자 경계에서 자른다
  T-11 `_H8TOH27` · `_H8TOH64` 부모도 같은 규칙
  T-12 ★강체(*MAT_RIGID) · T-13 ★*PART_INERTIA — rc 1 · 산출 없음 · 글(fix_jacobian: false · 그 파트를 빼고)
  T-14 ★인클루드에 PID 9 · SECID 9 — 새 PID 10 · SECID 10
  T-15 ★원 PID 둘(1 · 3) — 새 PID 4 · 5 가 원 PID 차례로 · T-16 사면체 자식이 없는 변환 옵션 파트는 새 파트 없음
  T-17 ★*PART 없이 요소만 쓰는 PID 2 — 새 PID 는 그 번호를 건너뛴다(3)
  모든 rc 0 칸 — 되읽기 info --strict rc 0(SECID · PID 겹침 0 · 고아 0).
  시작 판(3c451cd4)에서 빨강 — 시험 끝에 센다.

usage: test_fillet_tet10_part.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
PTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
INV = (5, 6, 7, 8, 1, 2, 3, 4)
MAT = ["*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3)]
RIG = ["*MAT_RIGID", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3), "%10.1f%10.1f%10.1f" % (0, 0, 0), ""]
P1 = "%10d%10d%10d" % (1, 1, 1)
S23 = ["*SECTION_SOLID", "%10d%10d" % (1, 23)]
FIL = "  - type: fillet\n    target_pid: %d\n    radius: 0.001\n    smooth_iter: 0\n    fix_jacobian: true\n"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write(text)


def deck(part, sec, mat=MAT, kw="*ELEMENT_SOLID_H8TOH20", head=("*KEYWORD",), extra=()):
    L = list(head) + ["*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(PTS)] + part + sec + mat
    L += [kw, "%8d%8d" % (1, 1), "".join("%8d" % v for v in INV)] + list(extra) + ["*END", ""]
    return "\n".join(L)


def blocks(text):
    out, kw = [], None
    for l in text.split("\n"):
        if l.startswith("*"):
            out.append([l.strip(), []])
            continue
        if out and not l.startswith("$"):
            out[-1][1].append(l.rstrip("\r"))
    return out


def tet_pids(text):
    pids = set()
    for kw, rows in blocks(text):
        if kw.upper().startswith("*ELEMENT_SOLID_TET4TOTET10"):
            for i in range(0, len(rows) - 1, 2):
                if rows[i].strip():
                    pids.add(int(rows[i][8:16]))
    return pids


def one(binary, root, name, text, yaml=None, files=None):
    d = os.path.join(root, name)
    os.makedirs(d)
    write(os.path.join(d, "h.k"), text)
    for fn, ft in (files or {}).items():
        write(os.path.join(d, fn), ft)
    write(os.path.join(d, "f.yaml"), yaml or ("base_model: h.k\noutput: f\noperations:\n" + FIL % 1))
    rc, out = run(binary, d, "assemble", "f.yaml")
    t = open(os.path.join(d, "f.k"), encoding="utf-8").read() if rc == 0 and os.path.exists(os.path.join(d, "f.k")) else ""
    srt = run(binary, d, "info", "f.k", "--strict") if t else (1, "")
    return rc, out, t, srt, os.path.exists(os.path.join(d, "f.k"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="fillet_tet10_")
    try:
        # T-1
        rc, out, t, srt, _ = one(binary, root, "t1", deck(["*PART", "conv", P1], S23))
        b = blocks(t)
        check("T-1 rc 0", rc == 0, out[-300:])
        check("T-1 ★사면체 자식이 모두 PID 2", tet_pids(t) == {2}, (tet_pids(t), out[-300:]))
        check("T-1 ★새 *PART — 제목 conv_TET10 · PID 2 · SECID 2 · MID 1", ["*PART", ["conv_TET10", "%10d%10d%10d" % (2, 2, 1)]] in b, b)
        check("T-1 ★새 *SECTION_SOLID — SECID 2 · ELFORM 17", ["*SECTION_SOLID", ["%10d%10d" % (2, 17)]] in b, b)
        check("T-1 원 *PART 1 · *SECTION_SOLID 1 그대로", ["*PART", ["conv", P1]] in b and ["*SECTION_SOLID", ["%10d%10d" % (1, 23)]] in b, b)
        check("T-1 되읽기 info --strict rc 0", srt[0] == 0, srt[1][-300:])
        # T-2 · T-3
        for tag, kw, ex in (("T-2", "*PART_CONTACT", "%10.2f%10.2f" % (0.2, 0.1)), ("T-3", "*PART_PRINT", "%10d" % 1)):
            rc, out, t, srt, _ = one(binary, root, tag, deck([kw, "conv", P1, ex], S23))
            b = blocks(t)
            check("%s ★새 %s — 제목 · PID 2 · SECID 2 · 덧카드 원문" % (tag, kw), rc == 0 and [kw, ["conv_TET10", "%10d%10d%10d" % (2, 2, 1), ex]] in b, (b, out[-200:]))
            check("%s 되읽기 info --strict rc 0" % tag, srt[0] == 0, srt[1][-300:])
        # T-4
        c8 = "%10d%10d%10d%10d%10d%10d%10d%10d" % (1, 1, 1, 0, 7, 0, 0, 9)
        rc, out, t, srt, _ = one(binary, root, "t4", deck(["*PART", "conv", c8], S23))
        check("T-4 ★Card 2 여덟 칸 — PID · SECID 만 새 번호", ["*PART", ["conv_TET10", "%10d%10d" % (2, 2) + c8[20:]]] in blocks(t), (blocks(t), out[-200:]))
        # T-5
        rc, out, t, srt, _ = one(binary, root, "t5", deck(["*PART", "conv", P1, "other", "%10d%10d%10d" % (5, 1, 1)], S23))
        check("T-5 ★PID 5 가 있으면 새 PID 6", rc == 0 and tet_pids(t) == {6} and ["*PART", ["conv_TET10", "%10d%10d%10d" % (6, 2, 1)]] in blocks(t), (blocks(t), out[-200:]))
        check("T-5 되읽기 info --strict rc 0", srt[0] == 0, srt[1][-300:])
        # T-6
        rc, out, t, srt, _ = one(binary, root, "t6", deck(["*PART", "conv", P1], ["*SECTION_SOLID", "%10d%10d" % (1, 23), "%10d%10d" % (7, 1)]))
        check("T-6 ★쌓인 섹션(SECID 7)이면 새 SECID 8", rc == 0 and ["*SECTION_SOLID", ["%10d%10d" % (8, 17)]] in blocks(t) and
              ["*PART", ["conv_TET10", "%10d%10d%10d" % (2, 8, 1)]] in blocks(t), (blocks(t), out[-200:]))
        check("T-6 되읽기 info --strict rc 0", srt[0] == 0, srt[1][-300:])
        # T-7 · T-8
        rc, out, t, srt, _ = one(binary, root, "t7", deck(["*PART", "conv", P1], ["*SECTION_SOLID_TITLE", "my section", "%10d%10d" % (1, 23)]))
        check("T-7 ★*SECTION_SOLID_TITLE — 제목 my section_TET10 · SECID 2 · ELFORM 17",
              ["*SECTION_SOLID_TITLE", ["my section_TET10", "%10d%10d" % (2, 17)]] in blocks(t), (blocks(t), out[-200:]))
        check("T-7 되읽기 info --strict rc 0", srt[0] == 0, srt[1][-300:])
        rc, out, t, srt, _ = one(binary, root, "t8", deck(["*PART", "conv", P1], ["*SECTION_SOLID", "%10d%10d%10d" % (1, 23, 0)]))
        check("T-8 AET 칸 원문 그대로", ["*SECTION_SOLID", ["%10d%10d%10d" % (2, 17, 0)]] in blocks(t), blocks(t))
        # T-9 · T-10
        rc, out, t, srt, _ = one(binary, root, "t9", deck(["*PART", "x" * 78, P1], S23))
        check("T-9 ★긴 제목 — 74 바이트 + _TET10(80)", ["*PART", ["x" * 74 + "_TET10", "%10d%10d%10d" % (2, 2, 1)]] in blocks(t), blocks(t))
        rc, out, t, srt, _ = one(binary, root, "t10", deck(["*PART", "가" * 30, P1], S23))
        check("T-10 ★UTF-8 긴 제목 — 글자 경계(가 24 자 = 72 바이트) + _TET10", ["*PART", ["가" * 24 + "_TET10", "%10d%10d%10d" % (2, 2, 1)]] in blocks(t), blocks(t))
        # T-11
        for kw, ef in (("*ELEMENT_SOLID_H8TOH27", 24), ("*ELEMENT_SOLID_H8TOH64", 25)):
            rc, out, t, srt, _ = one(binary, root, "t11" + kw[-2:], deck(["*PART", "conv", P1], ["*SECTION_SOLID", "%10d%10d" % (1, ef)], kw=kw))
            check("T-11 %s 부모 — 자식 PID 2 · 새 섹션 ELFORM 17" % kw[15:], rc == 0 and tet_pids(t) == {2} and ["*SECTION_SOLID", ["%10d%10d" % (2, 17)]] in blocks(t),
                  (blocks(t), out[-200:]))
        # T-12 · T-13
        rc, out, t, srt, wrote = one(binary, root, "t12", deck(["*PART", "conv", P1], S23, mat=RIG))
        check("T-12 ★강체 — rc 1 · 산출 없음 · 글", rc == 1 and not wrote and "강체 파트입니다" in out and "fix_jacobian: false" in out, out[-400:])
        inertia = ["*PART_INERTIA", "conv", P1, "%10.1f%10.1f%10.1f%10.1f%10d" % (0.5, 0.5, 0.5, 1.0, 0),
                   "%10.1f%10.1f%10.1f%10.1f%10.1f%10.1f" % (1, 0, 0, 1, 0, 1), "%10.1f%10.1f%10.1f%10.1f%10.1f%10.1f" % (0, 0, 0, 0, 0, 0)]
        rc, out, t, srt, wrote = one(binary, root, "t13", deck(inertia, S23))
        check("T-13 ★*PART_INERTIA — rc 1 · 산출 없음 · 글", rc == 1 and not wrote and "*PART_INERTIA" in out and "fix_jacobian: false" in out, out[-400:])
        # T-14
        inc = "\n".join(["*KEYWORD", "*PART", "inc", "%10d%10d%10d" % (9, 9, 1), "*SECTION_SOLID", "%10d%10d" % (9, 1), "*END", ""])
        # *INCLUDE 가 있는 덱은 G5 가 PIDREF [ALL] left 로 rc 1 — 번호만 보려고 pid_refs: warn(test_fillet_pidrefs.py G-8 이 rc 1 을 본다)
        rc, out, t, srt, _ = one(binary, root, "t14", deck(["*PART", "conv", P1], S23, head=("*KEYWORD", "*INCLUDE", "inc.k")), files={"inc.k": inc},
                                 yaml="base_model: h.k\noutput: f\noperations:\n" + FIL % 1 + "    pid_refs: warn\n")
        check("T-14 ★인클루드에 PID 9 · SECID 9 — 새 PID 10 · SECID 10", rc == 0 and tet_pids(t) == {10} and
              ["*PART", ["conv_TET10", "%10d%10d%10d" % (10, 10, 1)]] in blocks(t) and ["*SECTION_SOLID", ["%10d%10d" % (10, 17)]] in blocks(t),
              (blocks(t)[-3:], out[-300:]))
        # T-15 · T-16 — PID 1 · 3 에 뒤집힌 육면체 · PID 2 는 멀쩡한 변환 옵션 육면체
        pts2 = [(x + dx, y, z) for dx in (0, 3, 6) for (x, y, z) in PTS]
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts2)]
        L += ["*PART", "a", P1, "*PART", "b", "%10d%10d%10d" % (2, 1, 1), "*PART", "c", "%10d%10d%10d" % (3, 1, 1)] + S23 + MAT
        L += ["*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (1, 1), "".join("%8d" % v for v in INV),
              "%8d%8d" % (2, 2), "".join("%8d" % (v + 8) for v in range(1, 9)),
              "%8d%8d" % (3, 3), "".join("%8d" % (v + 16) for v in INV), "*END", ""]
        rc, out, t, srt, _ = one(binary, root, "t15", "\n".join(L), yaml="base_model: h.k\noutput: f\noperations:\n" + FIL % 0)
        b = blocks(t)
        check("T-15 ★원 PID 1 · 3 → 새 PID 4 · 5(원 PID 차례) · 섹션 2 · 3", rc == 0 and tet_pids(t) == {4, 5} and
              ["*PART", ["a_TET10", "%10d%10d%10d" % (4, 2, 1)]] in b and ["*PART", ["c_TET10", "%10d%10d%10d" % (5, 3, 1)]] in b, (b, out[-300:]))
        check("T-16 사면체 자식이 없는 PID 2 는 새 파트 없음", not [x for x in b if x[0] == "*PART" and x[1][:1] == ["b_TET10"]], b)
        check("T-15 되읽기 info --strict rc 0", srt[0] == 0, srt[1][-300:])
        # T-17 — *PART 카드 없이 요소만 PID 2 를 쓰는 덱(파트 커서는 *PART 만 센다) — 새 PID 는 쓰이는 번호를 건너뛴다(3)
        pts3 = PTS + [(x + 3, y, z) for (x, y, z) in PTS]
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts3)]
        L += ["*PART", "conv", P1] + S23 + MAT + ["*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (1, 1), "".join("%8d" % v for v in INV),
              "*ELEMENT_SOLID", "%8d%8d" % (2, 2) + "".join("%8d" % (v + 8) for v in range(1, 9)), "*END", ""]
        rc, out, t, srt, _ = one(binary, root, "t17", "\n".join(L))
        check("T-17 ★요소만 쓰는 PID 2 를 건너뛰어 새 PID 3", rc == 0 and tet_pids(t) == {3}, (tet_pids(t), out[-300:]))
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
