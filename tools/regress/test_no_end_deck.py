#!/usr/bin/env python3
# *END 줄이 없는 덱을 assemble · 단독 op 에 넣어도 덧붙이는 카드가 빠지지 않는지(산출이 *END 있는 덱과 같은지) 보는 회귀 시험
"""`*END` 없는 덱의 덧붙임 (2026-12-23).

왜 이 시험이 있나.

  assemble 의 쓰기(`ModelAssembler::writeOutput`)는 새 파트 · 섹션 · 재질 · 셸 · 세트 · dynain `*INCLUDE` 를 주 덱의 첫 `*END` 줄을 만났을 때
  넣는다. `*END` 줄이 없는 덱(파일 끝이 덱 끝 · `0.25*END` 처럼 앞 줄에 붙은 것)은 그 자리를 만나지 못해 카드가 **rc 0 으로 빠졌다** — 93 변형
  가운데 26(disconnect 접착 파트 · 절점 구속 32 벌 · offset · restack · merge 의 새 파트 · squeeze · bend · warpage · wrap 의 초기 응력 · iga 패치 ·
  control 카드). 이제 단독 op 의 `insertBeforeFirstEnd` 와 같이 맨 끝에 넣는다.

무엇을 보나.
  A 산출 덱에서 `*END` 줄만 빼면 `*END` 있는 덱의 산출과 줄마다 같다 — op 마다. 넣은 카드의 수도 0 이 아니다(기준이 비면 시험이 헛돈다)
  B 요소 · 절점 블록이 덱의 마지막 블록이어도 같다(refine · offset · restack — 예전엔 왕복 검증이 rc 1 로 멈췄다)
  C 앞 줄에 붙은 `*END`(`0.25*END`)는 카드가 아니다 — 덧붙인 카드가 그 줄 뒤에 온다
  D 더할 것이 없는 op 은 `*END` 를 지어내지 않는다(덱 그대로)

usage: test_no_end_deck.py <KooRemapper 바이너리>
"""
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_chain_more_ops as T  # noqa: E402 — op YAML 조각 · 실행

FAILS, OKS = [], []
HDR = "base_model: m.k\noutput: x\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def f10(*v):
    return "".join("%10s" % x for x in v)


def deck(mesh_last=False, conn=True):
    """z 로 쌓은 육면체 판 셋(PID 1 · 2 · 3 — 층마다 3 x 3) · 떨어진 셸 판(PID 4). mesh_last 면 요소 블록이 맨 끝"""
    nid, L = {}, ["*NODE"]
    for z in range(4):
        for y in range(4):
            for x in range(4):
                nid[x, y, z] = len(nid) + 1
                L.append("%8d%16.6f%16.6f%16.6f" % (nid[x, y, z], x, y, z))
    for y in range(4):
        for x in range(4):
            nid[x, y, 9] = len(nid) + 1
            L.append("%8d%16.6f%16.6f%16.6f" % (nid[x, y, 9], x, y, 9.0 + 0.02 * x * x))
    sh, so, e = ["*ELEMENT_SHELL"], ["*ELEMENT_SOLID"], 0
    ring = ((0, 0), (1, 0), (1, 1), (0, 1))
    for y in range(3):
        for x in range(3):
            e += 1
            sh.append("%8d%8d" % (e, 4) + "".join("%8d" % nid[x + a, y + b, 9] for a, b in ring))
    for k in range(3):
        for y in range(3):
            for x in range(3):
                e += 1
                so.append("%8d%8d" % (e, k + 1) + "".join("%8d" % nid[x + a, y + b, k + c] for c in (0, 1) for a, b in ring))
    cards = []
    for p in (1, 2, 3, 4):
        cards += ["*PART", "p%d" % p, f10(p, p, p), "*MAT_ELASTIC", f10(p, "7.85e-9", "210000.0", "0.3")]
        cards += ["*SECTION_SHELL", f10(p, 2, "1.0", 3), f10(*["0.1"] * 4)] if p == 4 else ["*SECTION_SOLID", f10(p, 1)]
    body = ["*KEYWORD"] + (cards + L + sh + so if mesh_last else L + sh + so + cards)
    return "\n".join(body) + "\n"


def cases():
    """(이름, op YAML, 산출에 꼭 있어야 하는 키워드)"""
    disc = "  - type: disconnect\n    mode: %s\n    target_pid: 0\n    failure_strain: 0.085\n"
    return [
        ("disconnect czm", disc % "czm", "*MAT_COHESIVE"),
        ("disconnect mefem", disc % "mefem", "*CONSTRAINED_TIED_NODES_FAILURE"),
        ("disconnect full", "  - type: disconnect\n    mode: full\n    target_pid: 2\n", "*SECTION_SOLID_PERI"),
        ("offset", T.B("offset", 3).replace("offset_direction: -z", "offset_direction: +z"), "*PART"),
        ("restack", T.B("restack", 1), "*PART"),
        ("merge", T.B("merge", 1), "*PART"),
        ("squeeze", T.B("squeeze", 1), "*INCLUDE"),
        ("bend", T.B("bend", 1), "*INCLUDE"),
        ("warpage", T.B("warpage", 1), "*INCLUDE"),
        ("wrap", T.B("wrap", 1), "*INCLUDE"),
        ("iga", T.B("iga", 1), "*INCLUDE"),
        ("control", "  - type: control\n    endtime: 0.1\n", "*CONTROL_TERMINATION"),
        ("extract_surface", "  - type: extract_surface\n    target_pid: 1\n    new_pid: 20\n    thickness: 0.1\n    density: 7.85e-9\n    E: 210000.0\n    nu: 0.3\n",
         "*ELEMENT_SHELL"),
        ("boundary", T.B("boundary", 1), "*BOUNDARY_SPC"),
        ("contact", T.B("contactP", 1), "*CONTACT_"),
    ]


def go(binary, d, text, op):
    os.makedirs(d)
    T.write(os.path.join(d, "m.k"), text)
    T.write(os.path.join(d, "w.dat"), T.DAT)
    T.write(os.path.join(d, "x.yaml"), HDR + op)
    rc, out = T.run(binary, d, "assemble", "x.yaml")
    p = os.path.join(d, "x.k")
    return rc, out, open(p, encoding="utf-8", errors="replace").read().split("\n") if os.path.exists(p) else None


def kws(L, prefix):
    return sum(1 for l in L or [] if l.upper().startswith(prefix))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="noend_")
    try:
        for tag, last, some in (("A", False, None), ("B", True, ("offset", "restack", "merge", "extract_surface", "refine"))):
            print("[%s]" % tag)
            base = deck(mesh_last=last)
            for name, op, kw in cases() + [("refine", "  - type: refine\n    target_pid: 0\n    ratio: 2\n", "*ELEMENT_SOLID")]:
                if some and name not in some:
                    continue
                k = "%s_%s" % (tag, name.replace(" ", "_"))
                r1, o1, L1 = go(binary, os.path.join(root, k + "_e"), base + "*END\n", op)
                r0, o0, L0 = go(binary, os.path.join(root, k + "_n"), base, op)
                want = [l for l in L1 or [] if l != "*END"]
                added = kws(L1, kw) - kws(base.split("\n"), kw)
                check("%s-%s ★*END 없는 덱의 산출이 *END 줄 말고는 같다(%s 더한 것 %d)" % (tag, name, kw, added),
                      r1 == 0 and r0 == 0 and L0 == want and (added > 0 or name == "refine"),
                      (r1, r0, added, sorted(set(want) - set(L0 or []))[:4], o0[-300:] if r0 else o1[-200:] if r1 else ""))
        print("[C]")
        glued = deck()[:-1] + "*END\n"        # 마지막 데이터 줄에 붙은 *END
        op = cases()[0][1]
        r, o, L = go(binary, os.path.join(root, "glued"), glued, op)
        at = next((i for i, l in enumerate(L or []) if l.endswith("*END") and not l.startswith("*")), -1)
        new = [i for i, l in enumerate(L or []) if l.upper().startswith("*MAT_COHESIVE")]
        check("C-1 ★앞 줄에 붙은 `…*END` 는 카드가 아니다 — 접착 재질이 그 줄 뒤에 온다", r == 0 and at > 0 and new and min(new) > at, (r, at, new, o[-300:]))
        print("[D]")
        r, o, L = go(binary, os.path.join(root, "plain"), deck(), "  - type: strip\n    keywords: [\"*DATABASE\"]\n")
        check("D-1 더할 것이 없으면 덱 그대로다 — *END 를 지어내지 않는다", r == 0 and L == deck().split("\n"), (r, len(L or []), o[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
