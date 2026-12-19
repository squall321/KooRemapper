#!/usr/bin/env python3
# 설정 목록의 블록 꼴 · 빈 칸(battery batch · optimize pids · tetremesh 목록)과 generate-var centerline_points 의 이름 붙은 칸을 12차 RD 검토 결정대로 다루는지 보는 회귀 시험
"""목록 칸 — 12차 RD 적대 검토 결정(2026-12-19 · 사용자 「모두 권고대로」).

왜 이 시험이 있나.

  battery 는 batch 의 tiers · phases 블록 꼴(값 없는 키 아래 `- a` 줄)을 「수로 읽지 못했다 — ''」 로 rc 1, model_types · phase_modes 블록 꼴은
  말없이 버렸고(rc 0 · 배치 없이 한 판), 흐름 꼴의 빈 칸(`[0, , 1]`)을 건너뛰었다. optimize pids · tetremesh 목록도 빈 칸을 건너뛰었다.
  generate-var 는 centerline_points 의 이름 붙은 칸(`start: [0, 0]`)을 받되 점 차례를 이름의 사전 차례로 정했다.
  Q6 (가) battery tiers · phases · model_types · phase_modes 의 블록 목록을 흐름 꼴과 똑같이 읽고 빈 칸은 rc 1(optimize pids · tetremesh 목록의
         빈 칸 건너뜀도 같은 규칙으로).
  D7 generate-var centerline_points 의 이름 붙은 칸은 거절(「목록만」).

무엇을 보나.
  L-1 ★battery batch 의 phases · phase_modes · model_types · tiers 블록 꼴 → 흐름 꼴과 같은 덱(이름 · 바이트)
  L-2 ★battery 빈 칸(`[0, , 1]` · `[stacked, , wound]` · 값 없는 대시 줄 · 값도 항목도 없는 키) → rc 1 · 덱 없음 / 끝 쉼표 `[0, 1, ]` → rc 0
  L-3 ★optimize pids 빈 칸 · 값 없는 대시 줄 → rc 1 「pids 를 수로 읽지 못했다」 / 끝 쉼표는 칸이 아니다
  L-4 ★tetremesh target_pids · element_ids 빈 칸 → rc 1 / 끝 쉼표 `[2, ]` → `[2]` 와 같다
  L-5 ★generate-var centerline_points 이름 붙은 칸 → rc 1 「centerline_points 는 목록만 받는다」 / 목록 꼴 → rc 0
  시작 판(bdc1db0e)에서 ★ 는 빨강.

usage: test_list_cells_review.py <KooRemapper 바이너리>
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-108s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def decks(d):
    return sorted(f for f in os.listdir(d) if f.endswith(".k"))


def battery(binary, root, name, batch, extra=""):
    src = open(os.path.join(REPO, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"), encoding="utf-8").read()
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "b.yaml"), "w", encoding="utf-8") as f:
        f.write(src.replace("output: battery_stacked_swell", "output: bt") + extra + "\nbatch:\n" + batch)
    rc, out = run(binary, d, "battery", "b.yaml")
    return d, rc, out, decks(d)


def same_bytes(da, db, names):
    return all(open(os.path.join(da, n), "rb").read() == open(os.path.join(db, n), "rb").read() for n in names)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="list_cells_")
    try:
        print("[L-1 battery batch 블록 꼴 = 흐름 꼴]")
        df, rcf, outf, mf = battery(binary, root, "flow", "  phases: [1, 2]\n  phase_modes: [swell, dent]\n  model_types: [stacked, wound]\n",
                                    "\nuse_dynain: true\n")
        db, rcb, outb, mb = battery(binary, root, "block", "  phases:\n    - 1\n    - 2\n  phase_modes:\n    - swell\n    - dent   # 둘째 판\n"
                                    "  model_types:\n    - stacked\n    - 'wound'\n", "\nuse_dynain: true\n")
        want = ["bt_stacked_tier0_phase1.k", "bt_stacked_tier0_phase2.k", "bt_wound_tier0_phase1.k", "bt_wound_tier0_phase2.k"]
        check("L-1 흐름 꼴 phases · phase_modes · model_types → rc 0 · 덱 넷", rcf == 0 and mf == want, (rcf, mf, outf[-300:]))
        check("L-1 ★블록 꼴(값 없는 키 아래 「- a」 줄) → rc 0 · 흐름 꼴과 같은 덱 넷 · 바이트까지 같다(예전 rc 1 「phases 를 수로 읽지 못했다 — ''」)",
              rcb == 0 and mb == want and same_bytes(df, db, want), (rcb, mb, outb[-300:]))
        dtf, rc1, o1, m1 = battery(binary, root, "tiers_flow", "  tiers: [0, 1]\n")
        dtb, rc2, o2, m2 = battery(binary, root, "tiers_block", "  tiers:\n    - 0\n    - 1\n")
        check("L-1 ★tiers 블록 꼴 → 흐름 꼴 [0, 1] 과 같은 덱 둘 · 바이트까지 같다",
              rc1 == 0 and rc2 == 0 and m1 == m2 == ["bt_tier0_phase1.k", "bt_tier1_phase1.k"] and same_bytes(dtf, dtb, m1), (rc1, rc2, m1, m2, o2[-300:]))
        print("[L-2 battery 빈 칸 — rc 1]")
        for k, (what, batch, want_msg) in enumerate((
                ("tiers 흐름 빈 칸 [0, , 1]", "  tiers: [0, , 1]\n", "tiers 를 수로 읽지 못했다"),
                ("phases 흐름 빈 칸 [1, , 2]", "  phases: [1, , 2]\n", "phases 를 수로 읽지 못했다"),
                ("model_types 흐름 빈 칸 [stacked, , wound]", "  model_types: [stacked, , wound]\n", "batch.model_types 에 빈 칸이 있다"),
                ("phase_modes 값 없는 대시 줄", "  phases: [1, 2]\n  phase_modes:\n    - swell\n    -\n", "batch.phase_modes 에 빈 칸이 있다"),
                ("tiers 값도 항목도 없는 키(다음 줄이 다른 키)", "  tiers:\n  phases: [1]\n", "tiers 를 수로 읽지 못했다"),
                ("model_types 값도 항목도 없는 키(파일 끝)", "  model_types:\n", "batch.model_types 에 빈 칸이 있다"))):
            d, rc, out, made = battery(binary, root, "empty%d" % k, batch)
            star = "" if what.startswith("tiers 값도") else "★"   # tiers · phases 의 빈 키는 시작 판도 rc 1(수 칸 규칙 U4)
            check("L-2 %s%s → rc 1 · 「%s」 · 덱 없음" % (star, what, want_msg), rc == 1 and want_msg in out and not made, (rc, made, out[-300:]))
        d, rc, out, made = battery(binary, root, "trailing", "  tiers: [0, 1, ]\n")
        check("L-2 끝 쉼표 tiers: [0, 1, ] → rc 0 · [0, 1] 과 같은 덱 둘(끝 쉼표 뒤는 칸이 아니다)",
              rc == 0 and made == ["bt_tier0_phase1.k", "bt_tier1_phase1.k"], (rc, made, out[-300:]))

        print("[L-3 optimize pids 빈 칸]")
        d = os.path.join(root, "opt")
        os.makedirs(d)
        for k, (what, body, bad) in enumerate((
                ("흐름 빈 칸 [1, , 2]", "pids: [1, , 2]\n", True),
                ("값 없는 대시 줄", "pids:\n  - 1\n  -\n", True),
                ("끝 쉼표 [1, 2, ]", "pids: [1, 2, ]\n", False))):
            with open(os.path.join(d, "o%d.yaml" % k), "w") as f:
                f.write("model: none.k\noutput: o_out.k\noptimize: rubber\n" + body)
            rc, out = run(binary, d, "optimize", "o%d.yaml" % k)
            if bad:
                check("L-3 ★optimize pids %s → rc 1 · 「pids 를 수로 읽지 못했다」" % what, rc == 1 and "pids 를 수로 읽지 못했다" in out, (rc, out[-300:]))
            else:
                check("L-3 optimize pids %s → pids 글 없음(끝 쉼표 뒤는 칸이 아니다 — 모델이 없어 거기서 멈춘다)" % what,
                      "pids 를 수로 읽지 못했다" not in out, (rc, out[-300:]))

        print("[L-4 tetremesh 목록 빈 칸]")
        d = os.path.join(root, "tet")
        os.makedirs(d)
        spec = importlib.util.spec_from_file_location("tetremesh_patches", os.path.join(HERE, "test_tetremesh_patches.py"))
        tp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tp)
        tp.cavity_deck(os.path.join(d, "cav.k"), 6)

        def tet(name, body):
            with open(os.path.join(d, name + ".yaml"), "w") as f:
                f.write("model: cav.k\noutput: o_%s.k\nreport_only: true\n%s" % (name, body))
            rc, out = run(binary, d, "tetremesh", name + ".yaml")
            m = re.search(r"candidate TET4 elements \(target PIDs\): (\d+)", out)
            return rc, out, int(m.group(1)) if m else None
        rc, out, _ = tet("t_mid", "target_pids: [2, , 3]\n")
        check("L-4 ★target_pids 빈 칸 [2, , 3] → rc 1 · 「target_pids 를 수로 읽지 못했다」", rc == 1 and "target_pids 를 수로 읽지 못했다" in out,
              (rc, out[-300:]))
        rc, out, _ = tet("t_ids", "selection:\n  mode: explicit_ids\n  element_ids: [1, , 2]\n")
        check("L-4 ★element_ids 빈 칸 [1, , 2] → rc 1 · 「element_ids 를 수로 읽지 못했다」", rc == 1 and "element_ids 를 수로 읽지 못했다" in out,
              (rc, out[-300:]))
        rc_a, out_a, ca = tet("t_one", "target_pids: [2]\n")
        rc_b, out_b, cb = tet("t_trail", "target_pids: [2, ]\n")
        check("L-4 끝 쉼표 target_pids: [2, ] → [2] 와 같은 후보 수(끝 쉼표 뒤는 칸이 아니다)", rc_a == 0 and rc_b == 0 and ca == cb == 48,
              (rc_a, rc_b, ca, cb, out_b[-300:]))

        print("[L-5 generate-var centerline_points — 목록만]")
        d = os.path.join(root, "gv")
        os.makedirs(d)
        tail = "interpolation: linear\ncross_section:\n  width: 10.0\n  thickness: 2.0\nelements_along_curve: 20\nelements_j: 3\nelements_k: 2\n"
        with open(os.path.join(d, "named.yaml"), "w") as f:
            f.write("type: curved\ncenterline_points:\n  start: [0, 0]\n  mid: [50, 0]\n  end: [100, 50]\n" + tail)
        with open(os.path.join(d, "listed.yaml"), "w") as f:
            f.write("type: curved\ncenterline_points:\n  - [0, 0]\n  - [50, 0]\n  - [100, 50]\n" + tail)
        rc, out = run(binary, d, "generate-var", "named.yaml", "named.k")
        check("L-5 ★이름 붙은 칸(start · mid · end) → rc 1 · 「centerline_points 는 목록만 받는다 — 이름 붙은 칸 'end'」 · 출력 없음",
              rc == 1 and "centerline_points 는 목록만 받는다" in out and "'end'" in out and not os.path.exists(os.path.join(d, "named.k")),
              (rc, out[-300:]))
        rc, out = run(binary, d, "generate-var", "listed.yaml", "listed.k")
        check("L-5 대조 — 대시 목록 꼴 → rc 0 · 산출", rc == 0 and os.path.exists(os.path.join(d, "listed.k")), (rc, out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
