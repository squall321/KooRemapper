#!/usr/bin/env python3
# restack 이 지운 절점을 치울 때 목록 카드를 정본 표로 가르는지 — 세트 ID 를 절점으로 읽거나 맨 *SET_NODE 를 빼지 않는다
"""**지운 절점 정리가 목록 카드를 정본 표로 가르나** (2026-10-17).

왜 이 시험이 있나.

  restack 은 중간면 절점을 지우고, 그 절점을 가리키던 카드를 세 장치가 다룬다 — 옮기기(`migrateDeadNodeSets`) ·
  치우기(`cleanupDeadNodeRefs`) · 남은 것 보고(`scanDeadReferences`). 셋 다 **세트 분류와 칸 범위를 따로** 들고 있었고,
  찾는 쪽 정본(`noderefs::find`)과 달랐다. 실측으로 두 결함이 났다.

    · `*SET_NODE_INTERSECT`·`*SET_SEGMENT_INTERSECT` 의 멤버는 **세트 ID** 다. 치우는 장치는 `_ADD` 만 건너뛰어
      세트 ID 70·71 을 지운 절점 70·71 로 읽고 교집합 세트를 **비웠다**(「구성원이 하나도 남지 않았습니다」).
    · 매뉴얼상 같은 목록 카드인 맨 `*SET_NODE`(<BLANK>)와 `*SET_NODE_LIST` 가 다르게 다뤄졌다 — 옮기기 장치가 이름이
      `*SET_NODE_LIST` 로 시작할 때만 봐서, 같은 세트가 `_LIST` 면 67·68 → 199·200 으로 **옮겨지고** 맨 이름이면 둘 다
      **빠졌다**(조용히 세트가 줄어든다).

  지금은 세 장치가 정본 표(`noderefs::listCardOf`·`listCardFields`)를 쓴다.

  C 절 — 보 `_WARPAGE` · `_ELBOW` 는 칸 자리를 몰라 그 블록의 정수를 다 보았다(EID 가 지운 절점 번호와 같으면 거짓으로 적었다).
  이제 Card 1 의 절점과 옵션 카드의 절점(SN1 · SN2 · MN)만 본다(셋째 묶음).

  D 절 — `*SET_SEGMENT_GENERAL` 의 SEG · DSEG 줄은 E1 ~ E4 가 절점이다. 예전엔 그 줄을 아예 읽지 않아 지운 절점이 말없이 남았다(2026-12-23).

usage: test_dead_node_list_cards.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS = []

BOX = """output: box.k
lx: 20.0
ly: 10.0
lz: 2.0
nx: 10
ny: 5
nz: 2
rho: 7.85e-9
E: 210000.0
nu: 0.3
mid: 1
secid: 1
pid: 1
part_title: PLATE
"""


def check(name, cond, detail=""):
    print("  %-70s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:300]))


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], capture_output=True, text=True, timeout=300, cwd=cwd)
    return p.returncode, p.stdout + p.stderr


def restack_yaml(model, out, nlayers):
    y = "model: %s\noutput: %s\ntarget_pid: 1\ndirection: z\npid_refs: warn\nlayers:\n" % (model, out)
    for i in range(nlayers):
        y += ("  - title: L%d\n    thickness: %.6f\n    num_elements: 1\n    material_card: |\n"
              "      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
              "        MID%03d  7.85E-09    210000       0.3\n" % (i + 1, 2.0 / nlayers, i + 1))
    return y


def block(deck, kw):
    """키워드가 정확히 kw 인 첫 블록의 데이터 줄(주석 뺌)."""
    L = open(deck, encoding="utf-8", errors="replace").read().splitlines()
    for i, l in enumerate(L):
        if l.strip().upper() == kw:
            out = []
            for m in L[i + 1:]:
                if m.startswith("*"):
                    break
                if m.strip() and not m.startswith("$"):
                    out.append(m)
            return out
    return None


def ints(lines):
    return [int(t) for l in lines for t in re.findall(r"-?\d+", l)]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="dnl_")
    try:
        open(os.path.join(d, "box.yaml"), "w").write(BOX)
        run(binary, d, "generate", "box", "box.yaml")
        base = open(os.path.join(d, "box.k")).read()
        # 중간면(z=1) 절점은 67..132 다 — 셋으로 다시 쌓으면 옮길 곳이 없고, 둘로 쌓으면 같은 자리에 새 절점이 생긴다

        print("[A 세트 ID 를 절점으로 읽지 않는다 — 셋으로 쌓기(옮길 곳 없음)]")
        cards = ("*SET_NODE_LIST\n        70\n         1         2\n"
                 "*SET_NODE_LIST\n        71\n         2         3\n"
                 "*SET_NODE_INTERSECT\n       900\n        70        71\n"
                 "*SET_SEGMENT_INTERSECT\n       901\n        70        71\n"
                 "*SET_NODE_LIST\n        72\n         1        67\n"
                 "*DATABASE_HISTORY_NODE\n         1        67         2\n")
        open(os.path.join(d, "a.k"), "w").write(base.replace("*END", cards + "*END", 1))
        open(os.path.join(d, "a.yaml"), "w").write(restack_yaml("a.k", "a_out.k", 3))
        rc, out = run(binary, d, "restack", "a.yaml")
        ao = os.path.join(d, "a_out.k")
        check("A-0 restack 이 돈다(pid_refs: warn)", rc == 0 and os.path.exists(ao), out[-300:])
        if os.path.exists(ao):
            check("A-1 ★교집합 세트 900 의 멤버(세트 ID 70·71)가 그대로다",
                  ints(block(ao, "*SET_NODE_INTERSECT") or []) == [900, 70, 71], block(ao, "*SET_NODE_INTERSECT"))
            check("A-2 ★세그먼트 교집합 901 도 그대로다",
                  ints(block(ao, "*SET_SEGMENT_INTERSECT") or []) == [901, 70, 71], block(ao, "*SET_SEGMENT_INTERSECT"))
            check("A-3 교집합을 「지운 노드」로 보고하지 않는다", "INTERSECT" not in out, [l for l in out.splitlines() if "INTERSECT" in l][:2])
            # 목록 세트의 진짜 지운 절점은 예전처럼 뺀다(동작 불변)
            sets = [b for b in re.split(r"\n(?=\*)", open(ao).read()) if b.startswith("*SET_NODE_LIST")]
            s72 = [ints([l for l in b.splitlines()[1:] if l.strip() and not l.startswith("$")]) for b in sets]
            check("A-4 목록 세트 72 의 지운 절점 67 은 예전처럼 빠진다", [72, 1] in s72, s72)
            check("A-5 이력 목록의 지운 절점 67 도 예전처럼 빠진다",
                  ints(block(ao, "*DATABASE_HISTORY_NODE") or []) == [1, 2], block(ao, "*DATABASE_HISTORY_NODE"))

        print("[B 맨 *SET_NODE 도 목록이다 — 둘로 쌓기(같은 자리에 새 절점)]")
        cards = ("*SET_NODE\n        80\n         1        67        68\n"
                 "*SET_NODE_LIST\n        81\n         1        67        68\n")
        open(os.path.join(d, "b.k"), "w").write(base.replace("*END", cards + "*END", 1))
        open(os.path.join(d, "b.yaml"), "w").write(restack_yaml("b.k", "b_out.k", 2))
        rc, out = run(binary, d, "restack", "b.yaml")
        bo = os.path.join(d, "b_out.k")
        check("B-0 restack 이 돈다", rc == 0 and os.path.exists(bo), out[-300:])
        if os.path.exists(bo):
            s80 = ints(block(bo, "*SET_NODE") or [])
            s81 = ints(block(bo, "*SET_NODE_LIST") or [])
            check("B-1 `_LIST` 는 67·68 을 같은 자리 새 절점으로 옮긴다(기준)",
                  len(s81) == 4 and s81[:2] == [81, 1] and 67 not in s81 and 68 not in s81, s81)
            check("B-2 ★맨 `*SET_NODE` 도 **같은** 새 절점으로 옮긴다(빼지 않는다)", s80[1:] == s81[1:], (s80, s81))

        print("[C 보 _WARPAGE · _ELBOW — 옵션 카드의 절점(SN · MN)만 본다 — 셋으로 쌓기(67..132 를 지운다)]")
        # 보 EID 100 은 지운 절점 번호와 같다 — 예전엔 칸 자리를 몰라 그 블록의 정수를 다 보아 「지운 노드를 뭅니다」 로 거짓으로 적었다.
        # WARPAGE 의 SN 이 지운 절점(71)을 물면 · ELBOW 의 MN 이 지운 절점(70)이면 적는다
        cards = ("*NODE_SCALAR\n     201       1\n     202       1\n"
                 "*ELEMENT_BEAM_WARPAGE\n     100       9       1       2       3\n       201       202\n"
                 "*ELEMENT_BEAM_WARPAGE\n     400       9       1       2       3\n        71       202\n"
                 "*ELEMENT_BEAM_ELBOW\n     300       9       1       2       3\n        70\n"
                 "*PART\nbeam\n         9         9         9\n*SECTION_BEAM\n         9         1\n"
                 "*MAT_ELASTIC\n         9  7.85E-9  210000     0.3\n")
        ck = base.replace("*END", cards + "*END", 1)
        open(os.path.join(d, "c.k"), "w").write(ck)
        open(os.path.join(d, "c.yaml"), "w").write(restack_yaml("c.k", "c_out.k", 3))
        rc, out = run(binary, d, "restack", "c.yaml")
        lines = ck.splitlines()
        def reported(text):      # 그 줄(덱의 1-기반 줄 번호)을 「지운 노드를 뭅니다」 로 적었나
            n = next(i + 1 for i, l in enumerate(lines) if l == text)
            return re.search(r"line %d \*ELEMENT_BEAM_\w+ \(manual\): 이 요소가 지운 노드를 뭅니다" % n, out) is not None
        check("C-0 restack 이 돈다", rc == 0 and os.path.exists(os.path.join(d, "c_out.k")), out[-300:])
        check("C-1 ★WARPAGE 보의 EID(100)가 지운 절점 번호와 같아도 적지 않는다 — 절점 칸(N1-N3 · SN1 · SN2)만 본다",
              not reported("     100       9       1       2       3"), [l for l in out.splitlines() if "ELEMENT_BEAM" in l])
        check("C-2 WARPAGE 의 SN1 이 지운 절점(71)이면 그 줄을 적는다", reported("        71       202"),
              [l for l in out.splitlines() if "ELEMENT_BEAM" in l])
        check("C-3 ELBOW 의 MN 이 지운 절점(70)이면 그 줄을 적는다", reported("        70"), [l for l in out.splitlines() if "ELEMENT_BEAM" in l])

        print("[D *SET_SEGMENT_GENERAL 의 SEG · DSEG 줄 — 맨 *SET_SEGMENT 와 같은 규칙이다]")
        g = lambda *v: "".join("%10s" % c for c in v)
        gen = [g(91), g("PART", 67), g("SEG", 67, 68, 79, 78), g("DSEG", 68, 69, 80, 79), g("SEG", 1, 2, 13, 12), g("BOX", 67, 1)]
        cards = "\n".join(["*SET_SEGMENT", g(90), g(67, 68, 79, 78), g(68, 69, 80, 79), "*SET_SEGMENT_GENERAL"] + gen) + "\n"
        open(os.path.join(d, "d.k"), "w").write(base.replace("*END", cards + "*END", 1))
        for n, tag in ((2, "둘로 쌓기 — 같은 자리의 새 절점으로 옮긴다"), (3, "셋으로 쌓기 — 옮길 곳이 없어 그 줄을 뺀다")):
            open(os.path.join(d, "d.yaml"), "w").write(restack_yaml("d.k", "d_out.k", n))
            rc, out = run(binary, d, "restack", "d.yaml")
            do = os.path.join(d, "d_out.k")
            plain, got = block(do, "*SET_SEGMENT") or [], block(do, "*SET_SEGMENT_GENERAL") or []
            segs = [ints([l])[:4] for l in got if l.split()[0] in ("SEG", "DSEG")]
            check("D-%d ★%s · PART · BOX 줄의 같은 번호는 그대로" % (n, tag),
                  rc == 0 and got[:2] == gen[:2] and got[-1] == gen[-1] and [1, 2, 13, 12] in segs and segs[:-1] == [ints([l])[:4] for l in plain[1:]]
                  and len(segs) == (3 if n == 2 else 1) and not {67, 68, 69, 78, 79, 80} & {v for s in segs for v in s}, (rc, got, plain))

        print("[E *BOUNDARY_PRESCRIBED_MOTION_NODE — |DOF| 9 · 10 · 11 이면 Card 3 이 딸려 Card 1 만 뺄 수 없다]")
        bad = []
        for dof in ("9", "-9", "-11", "9.0", "-10."):
            rows = [g(67, dof, 0, 5), g("0.0", "0.0", 0, 1, 2), g(3, 1, 0, 5)]
            open(os.path.join(d, "e.k"), "w").write(base.replace("*END", "\n".join(["*BOUNDARY_PRESCRIBED_MOTION_NODE"] + rows) + "\n*END", 1))
            open(os.path.join(d, "e.yaml"), "w").write(restack_yaml("e.k", "e_out.k", 3))
            rc, out = run(binary, d, "restack", "e.yaml")
            got = block(os.path.join(d, "e_out.k"), "*BOUNDARY_PRESCRIBED_MOTION_NODE")
            if rc != 0 or got != rows or "PRESCRIBED_MOTION_NODE (manual)" not in out:
                bad.append((dof, rc, got))
        check("E-1 ★DOF 9 · -9 · -11 · 9.0 · -10. — 세 줄이 그대로 남고 사람이 볼 줄로 적는다", not bad, bad)
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d" % len(FAILS))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
