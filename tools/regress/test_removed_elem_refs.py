#!/usr/bin/env python3
# 지운 요소를 가리키는 카드 — tetremesh 는 [WARN] 목록 · rc 0, meshfix · refine 은 rc 1 · 목록인지 보는 회귀 시험(δ8b · 사용자 결정 H3 · K2 · K3)
"""지운 요소를 가리키는 카드 (2026-12-05 · δ8b · 사용자 결정 H3 (가) · K2 · K3 (가)).

왜 이 시험이 있나.

  tetremesh · meshfix · refine 은 요소를 지우고 새 번호로 갈음한다. 지운 요소를 가리키는 카드(`*SET_SOLID` · `*DATABASE_HISTORY_SOLID` ·
  `*INITIAL_STRESS_SOLID` …)가 있어도 아무 말이 없었다 — meshfix · refine 은 그 카드를 원문 그대로 실어 없는 요소를 가리키는 덱을 rc 0 으로
  냈고(`info --strict` 도 못 잡았다 — 2026-12-12 부터는 잡는다 · test_dangling_elem_refs), tetremesh 는 산출이 메시만이라 쓰는 법대로 원본 카드를 옮겨 붙이면 어긋났다.
    H3 (가) — tetremesh 는 [WARN] 으로 목록(키워드 · 줄 · 가리킨 수 · 앞의 번호 몇)을 말하고 산출은 쓴다(rc 0) · 못 푸는 꼴은 블록 수만.
    K2 · K3 (가) — meshfix · refine 은 rc 1 로 쓰지 않고 목록을 낸다 · 못 푸는 꼴이 그 요소 종류를 가리킬 수 있으면 그것도 거절한다
      (이월 적용과 같은 규칙).
  번호 참조는 정본 `parser/IdRefs` 로 찾는다. LS-DYNA 는 요소 번호를 족마다 따로 받으므로(솔리드 1 과 셸 1 은 다른 요소) 지운 요소의 족과 같은
  족의 칸만 센다 — 솔리드를 지웠는데 `*SET_SHELL` 이 같은 번호를 가리키면 다른 요소다.

무엇을 보나(흔든 Kuhn 4³ — 사면체 384).
  H-1  tetremesh(localimprove) — 정말 바뀐 사면체(4-2 뒤 — 안 바뀐 것은 번호 그대로)를 가리키는 카드 셋 · 같은 번호의 `*SET_SHELL` ·
       `*SET_SOLID_GENERATE` 를 단 덱 — rc 0 · 산출 · [WARN] 머리 한 줄 · 블록 셋(키워드 · 줄 · 수 · 번호) · `*SET_SHELL` 없음 · 못 푼 블록 1 개.
       남는 사면체만 가리키면 알림 없음.
  K-2  meshfix(파트의 사면체를 모두 다시 짠다 · gmsh 가 있을 때) — 솔리드 참조 → rc 1 · 산출 없음 · 목록 · 셸 세트만 → rc 0 ·
       `*SET_SOLID_GENERATE` 만 → rc 1(못 푸는 꼴).
  K-3  refine(assemble · ratio 2) — 솔리드 참조 → rc 1 · 산출 없음 · 목록 · 셸 세트만 → rc 0 · 생성 세트만 → rc 1 · 단독 refine 도 rc 1 ·
       셸 판을 쪼개면 `*SET_SHELL` 참조 → rc 1(족은 지운 요소마다).
  K-5  요소 죽임 `*DEFINE_ELEMENT_DEATH_*`(2026-12-11 · 사용자 결정 K5 (가) — 정본이 맨 · `_TITLE` 의 칸 1 을 EID 로 읽는다 · `_SET` 은 SID) —
       tetremesh 는 [WARN] 목록에 `*DEFINE_ELEMENT_DEATH_SOLID` · `_SOLID_TITLE`(지운 사면체) · 같은 번호의 `_SHELL` · `_SOLID_SET` 은 없다 ·
       제목 뒤 줄이 둘인 `_TITLE` 은 못 푼 블록 · refine 은 DEATH_SOLID → rc 1 · `_SHELL` · `_SOLID_SET` 만 → rc 0 · 못 푼 `_TITLE` → rc 1 ·
       meshfix(gmsh 가 있을 때) DEATH_SOLID → rc 1 · `_SHELL` · `_SOLID_SET` 만 → rc 0. 예전엔 정본이 이 키워드를 읽지도 세지도 않아 모두 말없이 지나갔다.

usage: test_removed_elem_refs.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_tetremesh_localimprove as LI  # noqa: E402 — 흔든 Kuhn 상자
import test_tetremesh_keep_ids as KI  # noqa: E402 — 솔리드 EID 읽기

FAILS, OKS, SKIPS = [], [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def skip(name, why):
    SKIPS.append(name)
    print("  %-104s SKIP (%s)" % (name, why))


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=900,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def with_cards(src, dst, cards):
    """덱의 *PART 앞에 카드 줄을 넣는다."""
    L = open(src).read().split("\n")
    i = L.index("*PART")
    L[i:i] = cards
    open(dst, "w").write("\n".join(L))


def solid_set(sid, eids):
    return ["*SET_SOLID", "%10d" % sid, "".join("%10d" % e for e in eids)]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="removed_refs_")
    try:
        LI.kuhn_box(os.path.join(d, "k.k"), 4, 0.45, 3)
        open(os.path.join(d, "p.yaml"), "w").write("model: k.k\noutput: p.k\nbackend: localimprove\n")
        rc, out = run(binary, d, "tetremesh", "p.yaml")
        _, A, _ = KI.read_mesh(os.path.join(d, "k.k"))
        _, B, _ = KI.read_mesh(os.path.join(d, "p.k")) if rc == 0 else (None, {}, None)
        gone, keep = sorted(set(A) - set(B)), sorted(set(A) & set(B))
        if not check("준비 — tetremesh 가 바꾼 사면체가 둘 이상(%d) · 남는 것이 있다" % len(gone), rc == 0 and len(gone) >= 2 and keep, out[-300:]):
            return 1
        refs = solid_set(7, [gone[0], gone[1], keep[0]]) + [
            "*DATABASE_HISTORY_SOLID", "%10d" % gone[0],
            "*INITIAL_STRESS_SOLID", "%10d%10d%10d" % (gone[1], 1, 0), "%10.1f%10.1f%10.1f%10.1f%10.1f%10.1f%10.1f" % (1, 2, 3, 4, 5, 6, 0)]
        shell = ["*SET_SHELL", "%10d" % 8, "%10d" % gone[0]]
        gen = ["*SET_SOLID_GENERATE", "%10d" % 9, "%10d%10d" % (1, 10)]

        print("H-1  tetremesh — 지운 사면체를 가리키는 카드는 [WARN] 목록 · 산출은 쓴다")
        with_cards(os.path.join(d, "k.k"), os.path.join(d, "h.k"), refs + shell + gen)
        open(os.path.join(d, "h.yaml"), "w").write("model: h.k\noutput: ho.k\nbackend: localimprove\n")
        rc, out = run(binary, d, "tetremesh", "h.yaml")
        warn = [l for l in out.splitlines() if l.startswith("[WARN]")]
        check("rc 0 · 산출 · 머리 「지운 사면체를 가리키는 카드가 덱에 있다」(지운 %d 개)" % len(gone),
              rc == 0 and os.path.exists(os.path.join(d, "ho.k")) and any("지운 사면체를 가리키는 카드가 덱에 있다" in l and "지운 사면체 %d 개" % len(gone) in l
                                                                          for l in warn), out[-500:])
        want = [("*SET_SOLID(", "2 곳", "요소 %d, %d" % (gone[0], gone[1])), ("*DATABASE_HISTORY_SOLID(", "1 곳", "요소 %d" % gone[0]),
                ("*INITIAL_STRESS_SOLID(", "1 곳", "요소 %d" % gone[1])]
        for kw, n, ids in want:
            check("블록 %s — 「%s」 · 「%s」 · 줄 번호" % (kw[:-1], n, ids),
                  any(kw in l and n in l and ids in l and re.search(r"\(줄 \d+\)", l) for l in warn), "\n".join(warn))
        check("같은 번호의 *SET_SHELL 은 셸 — 다른 요소라 목록에 없다", not any("*SET_SHELL" in l for l in warn), "\n".join(warn))
        check("못 푼 꼴은 블록 수만 — 「칸 뜻을 단정하지 못한 솔리드 블록 1 개(*SET_SOLID_GENERATE)」",
              any("칸 뜻을 단정하지 못한 솔리드 블록 1 개(*SET_SOLID_GENERATE)" in l for l in warn), "\n".join(warn))
        with_cards(os.path.join(d, "k.k"), os.path.join(d, "hk.k"), solid_set(7, keep[:3]))
        open(os.path.join(d, "hk.yaml"), "w").write("model: hk.k\noutput: hko.k\nbackend: localimprove\n")
        rc, out = run(binary, d, "tetremesh", "hk.yaml")
        check("남는 사면체만 가리키면 알림 없음 · rc 0", rc == 0 and "지운 사면체를 가리키는 카드" not in out, out[-300:])

        print("K-2  meshfix — 지울 사면체를 가리키는 카드가 있으면 rc 1")
        gmsh = os.environ.get("KOOREMAPPER_GMSH") or shutil.which("gmsh")
        cases = (("solid", refs, 1), ("shell", shell, 0), ("generate", gen, 1))
        if not gmsh:
            skip("K-2", "gmsh 가 없다(KOOREMAPPER_GMSH)")
        else:
            for tag, cards, want_rc in cases:
                with_cards(os.path.join(d, "k.k"), os.path.join(d, "m_%s.k" % tag), cards)
                open(os.path.join(d, "m_%s.yaml" % tag), "w").write("model: m_%s.k\noutput: mo_%s.k\npid: 1\nlc_target: 0.5\n" % (tag, tag))
                rc, out = run(binary, d, "meshfix", "m_%s.yaml" % tag)
                made = os.path.exists(os.path.join(d, "mo_%s.k" % tag))
                if want_rc:
                    check("%s — rc 1 · 산출 없음 · 「지울 PID 1 의 사면체(384 개)를 가리키는 카드가 있다」 · 목록" % tag,
                          rc == 1 and not made and "지울 PID 1 의 사면체(384 개)를 가리키는 카드가 있다" in out
                          and (("*SET_SOLID(" in out and "*INITIAL_STRESS_SOLID(" in out) if tag == "solid" else "*SET_SOLID_GENERATE" in out),
                          out[-500:])
                else:
                    check("%s — 셸 세트만(다른 족) → rc 0 · 산출" % tag, rc == 0 and made, out[-400:])

        print("K-3  refine — 지운 요소를 가리키는 카드가 있으면 rc 1(족은 지운 요소마다)")
        for tag, cards, want_rc in cases:
            with_cards(os.path.join(d, "k.k"), os.path.join(d, "r_%s.k" % tag), cards)
            open(os.path.join(d, "r_%s.yaml" % tag), "w").write(
                "base_model: r_%s.k\noutput: ro_%s\noperations:\n  - type: refine\n    ratio: 2\n" % (tag, tag))
            rc, out = run(binary, d, "assemble", "r_%s.yaml" % tag)
            made = os.path.exists(os.path.join(d, "ro_%s.k" % tag))
            if want_rc:
                check("%s — rc 1 · 산출 없음 · 「refine: 지운 요소(384 개 …)를 가리키는 카드가 있다」 · 목록" % tag,
                      rc == 1 and not made and "refine: 지운 요소(384 개" in out
                      and (("*SET_SOLID(" in out and "*DATABASE_HISTORY_SOLID(" in out) if tag == "solid" else "*SET_SOLID_GENERATE" in out),
                      out[-500:])
            else:
                check("%s — 셸 세트만(다른 족) → rc 0 · 산출" % tag, rc == 0 and made, out[-400:])
        # 단독 refine 도 같은 길(applyRefine)이다
        open(os.path.join(d, "sr.yaml"), "w").write("model: r_solid.k\noutput: sro\nratio: 2\n")
        rc, out = run(binary, d, "refine", "sr.yaml")
        check("단독 refine — 솔리드 참조 → rc 1 · 산출 없음 · 「refine: 지운 요소」",
              rc == 1 and not os.path.exists(os.path.join(d, "sro.k")) and "refine: 지운 요소(384 개" in out, out[-400:])
        # 셸 판 — QUAD4 넷(2×2)을 쪼개면 그 셸을 가리키는 *SET_SHELL 은 거절 · 같은 번호의 *SET_SOLID 는 다른 족
        P = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (1 + i + 3 * j, float(i), float(j), 0.0) for j in range(3) for i in range(3)]
        E = ["*ELEMENT_SHELL"]
        e = 0
        for j in range(2):
            for i in range(2):
                e += 1
                n1 = 1 + i + 3 * j
                E.append("%8d%8d%8d%8d%8d%8d" % (e, 1, n1, n1 + 1, n1 + 4, n1 + 3))
        tail = ["*PART", "plate", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % ((0.5,) * 4),
                "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8E-09", "2.1E+05", "0.3"), "*END"]
        for tag, cards, want_rc in (("shellset", ["*SET_SHELL", "%10d" % 8, "%10d%10d" % (2, 3)], 1),
                                    ("solidset", ["*SET_SOLID", "%10d" % 7, "%10d" % 2], 0)):
            open(os.path.join(d, "s_%s.k" % tag), "w").write("\n".join(P + E + cards + tail) + "\n")
            open(os.path.join(d, "s_%s.yaml" % tag), "w").write(
                "base_model: s_%s.k\noutput: so_%s\noperations:\n  - type: refine\n    ratio: 2\n" % (tag, tag))
            rc, out = run(binary, d, "assemble", "s_%s.yaml" % tag)
            made = os.path.exists(os.path.join(d, "so_%s.k" % tag))
            if want_rc:
                check("셸 판 — 쪼갠 셸을 가리키는 *SET_SHELL → rc 1 · 산출 없음 · 「요소 2, 3」",
                      rc == 1 and not made and "*SET_SHELL(" in out and "요소 2, 3" in out, out[-500:])
            else:
                check("셸 판 — 같은 번호의 *SET_SOLID(다른 족) → rc 0 · 산출", rc == 0 and made, out[-400:])

        print("K-5  요소 죽임 *DEFINE_ELEMENT_DEATH_* — 맨 · _TITLE 의 칸 1 이 EID · _SET 은 SID")
        death = ["*DEFINE_ELEMENT_DEATH_SOLID", "%10d%10.1f" % (gone[0], 1.0),
                 "*DEFINE_ELEMENT_DEATH_SOLID_TITLE", "kill", "%10d%10.1f" % (gone[1], 2.0)]
        other = ["*DEFINE_ELEMENT_DEATH_SHELL", "%10d" % gone[0],              # 셸 — 다른 족
                 "*DEFINE_ELEMENT_DEATH_SOLID_SET", "%10d%10.1f" % (gone[0], 1.0)]   # SID — 요소 번호가 아니다
        twotitle = ["*DEFINE_ELEMENT_DEATH_SOLID_TITLE", "t1", "%10d" % keep[0], "t2", "%10d" % keep[1]]
        with_cards(os.path.join(d, "k.k"), os.path.join(d, "dh.k"), death + other + twotitle)
        open(os.path.join(d, "dh.yaml"), "w").write("model: dh.k\noutput: dho.k\nbackend: localimprove\n")
        rc, out = run(binary, d, "tetremesh", "dh.yaml")
        warn = [l for l in out.splitlines() if l.startswith("[WARN]")]
        check("tetremesh — rc 0 · 산출 · 「*DEFINE_ELEMENT_DEATH_SOLID(줄 L) 1 곳 · … 요소 %d」" % gone[0],
              rc == 0 and os.path.exists(os.path.join(d, "dho.k")) and
              any("*DEFINE_ELEMENT_DEATH_SOLID(" in l and "1 곳" in l and "요소 %d" % gone[0] in l for l in warn), out[-500:])
        check("tetremesh — 「*DEFINE_ELEMENT_DEATH_SOLID_TITLE(줄 L) 1 곳 · … 요소 %d」(제목 뒤 Card 1)" % gone[1],
              any("*DEFINE_ELEMENT_DEATH_SOLID_TITLE(" in l and "1 곳" in l and "요소 %d" % gone[1] in l for l in warn), "\n".join(warn))
        check("tetremesh — 같은 번호의 *DEFINE_ELEMENT_DEATH_SHELL(다른 족) · _SOLID_SET(SID) 은 목록에 없다",
              not any("DEATH_SHELL" in l or "DEATH_SOLID_SET" in l for l in warn), "\n".join(warn))
        check("tetremesh — 제목 뒤 줄이 둘인 _TITLE 은 못 푼 블록 — 「칸 뜻을 단정하지 못한 솔리드 블록 1 개(*DEFINE_ELEMENT_DEATH_SOLID_TITLE)」",
              any("칸 뜻을 단정하지 못한 솔리드 블록 1 개(*DEFINE_ELEMENT_DEATH_SOLID_TITLE)" in l for l in warn), "\n".join(warn))
        dcases = (("death", death, 1), ("other", other, 0), ("twotitle", twotitle, 1))
        for tag, cards, want_rc in dcases:
            with_cards(os.path.join(d, "k.k"), os.path.join(d, "dr_%s.k" % tag), cards)
            open(os.path.join(d, "dr_%s.yaml" % tag), "w").write(
                "base_model: dr_%s.k\noutput: dro_%s\noperations:\n  - type: refine\n    ratio: 2\n" % (tag, tag))
            rc, out = run(binary, d, "assemble", "dr_%s.yaml" % tag)
            made = os.path.exists(os.path.join(d, "dro_%s.k" % tag))
            if tag == "death":
                check("refine — DEATH_SOLID · _SOLID_TITLE → rc 1 · 산출 없음 · 두 블록을 짚는다",
                      rc == 1 and not made and "refine: 지운 요소(384 개" in out and "*DEFINE_ELEMENT_DEATH_SOLID(" in out
                      and "*DEFINE_ELEMENT_DEATH_SOLID_TITLE(" in out, out[-500:])
            elif tag == "other":
                check("refine — DEATH_SHELL(다른 족) · _SOLID_SET(SID) 만 → rc 0 · 산출", rc == 0 and made, out[-400:])
            else:
                check("refine — 제목 뒤 줄이 둘인 _TITLE(못 푼 꼴) → rc 1 · 산출 없음",
                      rc == 1 and not made and "*DEFINE_ELEMENT_DEATH_SOLID_TITLE" in out, out[-500:])
        if not gmsh:
            skip("K-5 meshfix", "gmsh 가 없다(KOOREMAPPER_GMSH)")
        else:
            for tag, cards, want_rc in dcases[:2]:
                with_cards(os.path.join(d, "k.k"), os.path.join(d, "dm_%s.k" % tag), cards)
                open(os.path.join(d, "dm_%s.yaml" % tag), "w").write("model: dm_%s.k\noutput: dmo_%s.k\npid: 1\nlc_target: 0.5\n" % (tag, tag))
                rc, out = run(binary, d, "meshfix", "dm_%s.yaml" % tag)
                made = os.path.exists(os.path.join(d, "dmo_%s.k" % tag))
                if want_rc:
                    check("meshfix — DEATH_SOLID · _SOLID_TITLE → rc 1 · 산출 없음 · 「*DEFINE_ELEMENT_DEATH_SOLID(」",
                          rc == 1 and not made and "*DEFINE_ELEMENT_DEATH_SOLID(" in out, out[-500:])
                else:
                    check("meshfix — DEATH_SHELL · _SOLID_SET 만 → rc 0 · 산출", rc == 0 and made, out[-400:])
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항%s" % (len(OKS), " · SKIP %d" % len(SKIPS) if SKIPS else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
