#!/usr/bin/env python3
# tetremesh 설정의 target_pids · element_ids 블록 목록(값 없는 키 아래 「- N」 줄)을 흐름 꼴 [N] 과 똑같이 읽는지 보는 회귀 시험(12차 RD)
"""tetremesh 블록 목록(2026-12-19 · 12차 RD 에서 찾은 결함).

왜 이 시험이 있나.

  tetremesh 리더는 흐름 꼴 `target_pids: [2]` 만 읽었다. 블록 꼴
      target_pids:
        - 2
  은 대시 줄에 쌍점이 없다고 버려져 `target_pids` 가 비었고(= 모든 파트), `selection.element_ids` 블록은 고른 요소 0 개로 돌았다 —
  둘 다 rc 0 이다(PyYAML · 플랫폼 argbuild 는 긴 목록을 블록 꼴로도 쓴다). 이제 블록 항목도 칸마다 정수 전체로 읽고(수 칸 한 규칙 · U4),
  값도 항목도 없는 `target_pids:` 는 빈 값(null)으로 rc 1 이다(12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」).

무엇을 보나(덱 — 개재물 Kuhn 6³: PID 1 이 1248 사면체 · 가운데 2×2×2 칸 PID 2 가 48 사면체 · report_only).
  B-1 ★`target_pids:` 블록 「- 2」 → 후보 사면체 48(흐름 꼴 [2] 과 같다 — 예전 1296)
  B-2 ★`selection.element_ids` 블록 「- 1 · - 2」 → 고른 패치의 사면체 수가 흐름 꼴 [1, 2] 와 같다(예전 0)
  B-3 맨 위 `element_ids:` 블록을 같은 들여쓰기의 「- N」 으로 써도 같다(YAML 이 받는 꼴)
  B-4 블록 항목 「- 2x」 → rc 1 · 「target_pids 를 수로 읽지 못했다」
  B-5 ★값도 항목도 없는 `target_pids:`(다음 줄이 다른 키 · 파일 끝) → rc 1 · 같은 글(빈 값)
  시작 판(8ebc61a9)에서 ★ 는 빨강.

usage: test_tetremesh_block_lists.py <KooRemapper 바이너리>
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def load_patches_module():
    spec = importlib.util.spec_from_file_location("tetremesh_patches", os.path.join(HERE, "test_tetremesh_patches.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(binary, d, name, body):
    open(os.path.join(d, name + ".yaml"), "w").write("model: cav.k\noutput: o_%s.k\nreport_only: true\n%s" % (name, body))
    p = subprocess.run([binary, "tetremesh", name + ".yaml"], cwd=d, capture_output=True, text=True, timeout=300,
                       encoding="utf-8", errors="replace")
    out = p.stdout + p.stderr
    cand = re.search(r"candidate TET4 elements \(target PIDs\): (\d+)", out)
    hist = re.search(r"quality histogram across (\d+) TETs in selected patches", out)
    return p.returncode, out, int(cand.group(1)) if cand else None, int(hist.group(1)) if hist else None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tet_blk_")
    try:
        load_patches_module().cavity_deck(os.path.join(d, "cav.k"), 6)
        print("[B-1 target_pids 블록]")
        rc_f, out_f, cand_f, _ = run(binary, d, "flow", "target_pids: [2]\n")
        rc_b, out_b, cand_b, _ = run(binary, d, "block", "target_pids:\n  - 2   # 가운데 칸\n")
        check("B-1 흐름 꼴 [2] — rc 0 · 후보 48", rc_f == 0 and cand_f == 48, (rc_f, cand_f, out_f[-300:]))
        check("B-1 블록 꼴 「- 2」 — rc 0 · 후보 48(흐름 꼴과 같다 · 예전 1296)", rc_b == 0 and cand_b == 48, (rc_b, cand_b, out_b[-300:]))
        print("[B-2 · B-3 element_ids 블록]")
        sel = "selection:\n  mode: explicit_ids\n  element_ids: %s\n"
        rc_f, out_f, _, h_f = run(binary, d, "ids_flow", sel % "[1, 2]")
        rc_b, out_b, _, h_b = run(binary, d, "ids_block", "selection:\n  mode: explicit_ids\n  element_ids:\n    - 1\n    - 2\n")
        check("B-2 흐름 꼴 [1, 2] — rc 0 · 고른 패치 사면체 > 0", rc_f == 0 and (h_f or 0) > 0, (rc_f, h_f, out_f[-300:]))
        check("B-2 블록 꼴 — rc 0 · 흐름 꼴과 같은 수(%s · 예전 0)" % h_f, rc_b == 0 and h_b == h_f, (rc_b, h_b, out_b[-300:]))
        rc_t, out_t, _, h_t = run(binary, d, "ids_top", "selection_mode: explicit_ids\nelement_ids:\n- 1\n- 2\n")
        check("B-3 맨 위 element_ids 블록(같은 들여쓰기 「- N」) — 흐름 꼴과 같은 수", rc_t == 0 and h_t == h_f, (rc_t, h_t, out_t[-300:]))
        print("[B-4 · B-5 못 읽는 항목 · 빈 값]")
        rc, out, _, _ = run(binary, d, "bad_item", "target_pids:\n  - 2x\n")
        check("B-4 블록 항목 「- 2x」 — rc 1 · target_pids 를 수로 읽지 못했다", rc == 1 and "target_pids 를 수로 읽지 못했다" in out, (rc, out[-300:]))
        rc, out, _, _ = run(binary, d, "empty_mid", "target_pids:\nbackend: tetgen\n")
        check("B-5 값도 항목도 없는 target_pids:(다음 줄이 다른 키) — rc 1 · 같은 글", rc == 1 and "target_pids 를 수로 읽지 못했다" in out,
              (rc, out[-300:]))
        rc, out, _, _ = run(binary, d, "empty_end", "target_pids:\n")
        check("B-5 값도 항목도 없는 target_pids:(파일 끝) — rc 1 · 같은 글", rc == 1 and "target_pids 를 수로 읽지 못했다" in out, (rc, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
