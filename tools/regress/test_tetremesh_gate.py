#!/usr/bin/env python3
# tetremesh 의 쓰기 전 관문(부호 부피 합 · 셋 넘게 쓰인 면 · 패치 겉면)이 도는지 · 어긋난 덱을 쓰지 않는지 보는 회귀 시험(δ8b 4-3)
"""tetremesh 쓰기 전 관문 (2026-12-05 · δ8b · 사용자 결정 「둔다」).

왜 이 시험이 있나.

  tetremesh 는 백엔드가 「됐다」 고 낸 산출을 그대로 끼워 썼다 — TetGen 이 패치 밖과 겹친 사면체(부피 216 → 224 · 셋 넘게 쓰인 면 84)도
  rc 0 이었다. 사용자 결정 「둔다」 — 쓰기 전에 ① 부호 부피 합이 입력과 같은지(상대 1e-7 · 기준 입력의 Σ|V|) ② 한 면을 셋 이상의 사면체가
  쓰지 않는지 ③ 패치마다 끼운 뒤 겉면이 패치 겉면 그대로인지 재서 어긋나면 rc 1(쓰지 않는다). 사면체 = 절점 넷이 서로 다른 TET4 —
  test_tetremesh_localimprove 의 stats 와 같은 뜻이다. 관문이 막는 어긋난 산출 자체(백엔드가 낸 틀린 메시)는 단위 시험
  (tests/test_TetCheck.cpp — tetMeshStats · patchSkinInMesh · checkBeforeWrite)에서 관문 함수에 직접 넣어 잰다 — 바이너리에 시험용
  스위치를 두지 않는다.

무엇을 보나(두 빌드).
  G-1  관문이 돈다 — 멀쩡한 덱(흔들지 않은 Kuhn 4³ 의 한 귀퉁이를 explicit_ids 로) · localimprove · tetgen · iterate 모두 rc 0 ·
       「쓰기 전 관문 통과 — 부호 부피 합 64 → 64(허용 …) · 셋 넘게 쓰인 면 0 · 패치 겉면이 달라진 패치 0」 한 줄.
  G-2  report_only 는 쓰지 않으니 관문 줄이 없다.
  G-3  입력부터 한 면을 셋 이상이 쓰는 덱(패치에서 먼 귀퉁이 사면체 하나를 같은 네 절점으로 한 번 더 — 상자 겉의 면 하나는 둘이 쓰고 나머지
       셋을 셋이 쓴다) — 글자 그대로 rc 1 · 산출 없음 · 글에 「셋 넘게 쓰인 면 3」 과 백엔드(말뭉치 893 덱의 진짜 사면체 덱에는 그런 면이
       없었다 — 2026-12-05 H2).

  S-1  굽은 겉면 · patch.surface_move_tolerance 0.05(tetramesh 를 겉면까지 살짝 흔든 덱 · 두 고리 · localimprove) — 겉면 자유 절점이 평균
       법선의 접평면 안에서 옮겨 굽은 겉면이 두른 부피가 달라진 패치는 겉면 절점을 묶고 한 번 다시 돌린 결과를 끼운다(2026-12-05 · 사용자
       결정 F4 (나)) — rc 0 · 「Patches re-run pinned: N」(N > 0) · 실패한 패치 0 · 부피 · 겉면 그대로. 예전엔 부피가 달라진 채 나갔고(관문
       전) 패치마다 검증 ① 만 있던 판에서는 그 패치들이 실패한 패치로 남았다.
  S-2  평평한 겉면(안쪽만 흔든 Kuhn 6³ · 같은 옵션) — 다시 돌린 패치 0 · 겉면 절점이 옮겨도 제 상자 면 위에 남는다 · 부피 그대로.

usage: test_tetremesh_gate.py <KooRemapper 바이너리>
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
import test_tetremesh_localimprove as LI  # noqa: E402 — Kuhn 상자 · 흔든 tetramesh · stats
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))

FAILS, OKS = [], []
PASS_RE = re.compile(r"쓰기 전 관문 통과 — 부호 부피 합 ([-0-9.e+]+) → ([-0-9.e+]+)\(허용 [^)]*\) · 셋 넘게 쓰인 면 (\d+) · "
                     r"패치 겉면이 달라진 패치 (\d+)")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=900,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def cfg(d, name, model, backend, extra=""):
    open(os.path.join(d, name), "w").write(
        "model: %s\noutput: %s.k\nbackend: %s\nring_mode: face\nselection_mode: explicit_ids\nelement_ids: [384]\n%s"
        % (model, name[:-5], backend, extra))
    return name


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tetremesh_gate_")
    try:
        LI.kuhn_box(os.path.join(d, "k4.k"), 4, 0.0, 1)

        print("G-1  관문이 돈다 — 멀쩡한 덱 · 백엔드 둘 · iterate")
        for tag, backend, extra in (("localimprove", "localimprove", ""), ("tetgen", "tetgen", ""),
                                    ("iterate", "localimprove", "iterate:\n  quality_target: 0.9\n  max_iterations: 2\n")):
            name = cfg(d, "g1_%s.yaml" % tag, "k4.k", backend, extra)
            rc, out = run(binary, d, "tetremesh", name)
            m = PASS_RE.search(out)
            check("%s — rc 0 · 산출 · 「쓰기 전 관문 통과」 한 줄(부피 %s → %s · 셋 넘게 쓰인 면 %s · 겉면이 달라진 패치 %s)"
                  % (tag, m and m.group(1), m and m.group(2), m and m.group(3), m and m.group(4)),
                  rc == 0 and os.path.exists(os.path.join(d, name[:-5] + ".k")) and m is not None and out.count("쓰기 전 관문") == 1
                  and abs(float(m.group(1)) - 64.0) < 1e-9 and abs(float(m.group(2)) - 64.0) < 1e-6 and m.group(3) == "0"
                  and m.group(4) == "0", out[-500:])

        print("G-2  report_only — 쓰지 않으니 관문 줄이 없다")
        rc, out = run(binary, d, "tetremesh", cfg(d, "g2.yaml", "k4.k", "localimprove", "report_only: true\n"))
        check("report_only — rc 0 · 「쓰기 전 관문」 줄 없음", rc == 0 and "쓰기 전 관문" not in out, out[-300:])

        print("G-3  입력부터 한 면을 셋 이상이 쓰는 덱 — 글자 그대로 rc 1")
        L = open(os.path.join(d, "k4.k")).read().split("\n")
        e0 = L.index("*ELEMENT_SOLID")
        first = L[e0 + 1]   # 요소 1 — 패치(요소 384 둘레)에서 먼 귀퉁이
        L.insert(e0 + 1, "%8d" % 999 + first[8:])
        open(os.path.join(d, "dup.k"), "w").write("\n".join(L))
        for tag, backend in (("localimprove", "localimprove"), ("tetgen", "tetgen")):
            name = cfg(d, "g3_%s.yaml" % tag, "dup.k", backend)
            rc, out = run(binary, d, "tetremesh", name)
            check("%s — rc 1 · 산출 없음 · 「쓰기 전 관문 — 리메시 산출이 입력과 어긋나 쓰지 않는다」 · 「셋 넘게 쓰인 면 3」 · 백엔드"
                  % tag, rc == 1 and not os.path.exists(os.path.join(d, name[:-5] + ".k")) and "쓰기 전 관문 — 리메시 산출이 입력과 어긋나" in out
                  and "셋 넘게 쓰인 면 3 " in out and "backend " in out, out[-500:])

        print("S-1  굽은 겉면 · surface_move_tolerance 0.05 — 부피가 달라진 패치는 겉면 절점을 묶고 다시 돌린다(F4)")
        LI.jiggle_deck(os.path.join(REPO, "examples", "mesh", "tetramesh.k"), os.path.join(d, "curved.k"), 0.05, 0.8, 1)
        a = LI.stats(os.path.join(d, "curved.k"))
        for mode in ("node", "face"):
            name = "s1_%s.yaml" % mode
            open(os.path.join(d, name), "w").write("model: curved.k\noutput: s1_%s.k\nbackend: localimprove\nring_mode: %s\n"
                                                   "patch:\n  surface_move_tolerance: 0.05\n" % (mode, mode))
            rc, out = run(binary, d, "tetremesh", name)
            m = re.search(r"Patches re-run pinned:\s+(\d+)", out)
            b = LI.stats(os.path.join(d, "s1_%s.k" % mode)) if rc == 0 else None
            check("%s 고리 — rc 0 · 다시 돌린 패치 %s · 실패한 패치 0 · 부피 %.9g → %s · 겉면 그대로"
                  % (mode, m and m.group(1), a["vol"], b and "%.9g" % b["vol"]),
                  rc == 0 and m is not None and int(m.group(1)) > 0 and "Patches failed" not in out and b is not None
                  and abs(b["vol"] - a["vol"]) <= 1e-7 * abs(a["vol"]) and b["skin"] == a["skin"] and b["over"] == 0
                  and "re-run with the surface nodes pinned" in out, out[-500:])

        print("S-2  평평한 겉면 · 같은 옵션 — 다시 돌리지 않고 겉면 절점은 제 면 위에서 옮긴다")
        LI.kuhn_box(os.path.join(d, "flat.k"), 6, 0.45, 5)
        a = LI.stats(os.path.join(d, "flat.k"))
        P0, _ = LI.read_deck_lines(open(os.path.join(d, "flat.k")).read().split("\n"))
        open(os.path.join(d, "s2.yaml"), "w").write("model: flat.k\noutput: s2.k\nbackend: localimprove\nring_mode: node\n"
                                                    "patch:\n  surface_move_tolerance: 0.05\n")
        rc, out = run(binary, d, "tetremesh", "s2.yaml")
        if check("평평한 겉면 — rc 0 · 다시 돌린 패치 없음", rc == 0 and "Patches re-run pinned" not in out, out[-400:]):
            b = LI.stats(os.path.join(d, "s2.k"))
            P1, _ = LI.read_deck_lines(open(os.path.join(d, "s2.k")).read().split("\n"))
            skin = {v for k in a["skin"] for v in k}
            moved = [v for v in skin if P1[v][1:] != P0[v][1:]]
            off = [v for v in moved if not any(P1[v][1 + i] == P0[v][1 + i] and P0[v][1 + i] in (0.0, 6.0) for i in range(3))]
            check("평평한 겉면 — 겉면 절점 %d 개가 옮겼고 모두 제 상자 면 위(벗어난 것 %d) · 부피 %.9g → %.9g · 겉면 그대로"
                  % (len(moved), len(off), a["vol"], b["vol"]),
                  moved and not off and abs(b["vol"] - a["vol"]) <= 1e-7 * abs(a["vol"]) and b["skin"] == a["skin"], off[:3])
    finally:
        shutil.rmtree(d, ignore_errors=True)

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
