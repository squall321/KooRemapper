#!/usr/bin/env python3
# 한 assemble 에서 앞 op 이 더하거나 차수를 바꾼 요소를 뒤 op 이 읽지 못하면 rc 1(사용자 결정 F2-2) — 거절 · 건너뜀 · 그대로를 보는 회귀 시험(δ8a)
"""앞 op 의 요소를 못 읽는 뒤 op(사용자 결정 2026-12-05 F2-2 (가)).

왜 이 시험이 있나.

  refine · tet10 · extract_surface · convert(hex20 · quad8 · tria6 · tet10) · elform 은 같은 assemble 의 앞 op 이 더한 요소(쪼갠 자식 · 사면체 자식
  · 새 층)를 읽지 못하고(주 덱 요소 · 원 자리만 돈다), refine · elform · disconnect czm · mefem 은 앞 op 이 차수를 바꾼 요소를 1차로 본다. 그래서
  rc 0 으로 일부만 고친 덱(split → refine 「no eligible elements found」 · refine(셸) → quad8 의 4 절점 자식이 ELFORM 23 아래 · quad8 → elform 2 의
  8 절점 카드가 ELFORM 2 아래)이 나가거나 우연히 왕복 검증 rc 1 로 멈췄다. 결정 — 그런 잇기는 rc 1 로 「앞 op · PID · 요소 수 — assemble 을 둘로
  나눠(앞 산출을 base_model 로) 돌리라」 를 말하고 쓰지 않으며, 앞 op 이 이미 2차로 바꾼 요소는 convert 가 건너뛴다.

무엇을 보나(덱 — 육면체 PID 1 · 사각 셸 PID 2 · 사면체 PID 4).
  R-1 ★거절 열 — split→refine · split→hex20 · refine(셸)→quad8 · refine(셸)→tria6 아님(삼각 없음 — 그대로) · fillet 아님 · tet10→refine ·
      quad8→refine · hex20→elform 2 · quad8→elform 2 · hex20→czm · refine(셸)→extract_surface — rc 1 · 글 「같은 실행의 앞 op(…)」 · 「F2-2」 · 산출 없음
  R-2 ★건너뜀 — hex20→hex20 · quad8→quad8 · tet10→tet10 은 rc 0 · 「already second-order — unchanged」
  R-3 그대로 — split→split(두 걸음과 같다 · test_chain_added_elements) · 단독 refine(실행기가 아니면 꼬리표가 없다)
  시작 판(3c451cd4)에서 빨강 — R-1 · R-2 의 대부분(시험 끝에 센다).

usage: test_chain_refusal.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def deck():
    L, n, nid = ["*KEYWORD", "*NODE"], 0, {}
    for k in range(2):
        for j in range(2):
            for i in range(3):
                n += 1
                nid[(i, j, k)] = n
                L.append("%8d%16.6f%16.6f%16.6f" % (n, i, j, k))
    q = {}
    for j in range(2):
        for i in range(3):
            n += 1
            q[(i, j)] = n
            L.append("%8d%16.6f%16.6f%16.6f" % (n, i, j, 3.0))
    t = []
    for (x, y, z) in ((0, 10, 0), (1, 10, 0), (0, 11, 0), (0, 10, 1), (1, 11, 1)):
        n += 1
        t.append(n)
        L.append("%8d%16.6f%16.6f%16.6f" % (n, x, y, z))
    def hexn(i):
        return [nid[(i, 0, 0)], nid[(i + 1, 0, 0)], nid[(i + 1, 1, 0)], nid[(i, 1, 0)], nid[(i, 0, 1)], nid[(i + 1, 0, 1)], nid[(i + 1, 1, 1)], nid[(i, 1, 1)]]
    L += ["*ELEMENT_SOLID"] + ["%8d%8d" % (e + 1, 1) + "".join("%8d" % x for x in hexn(e)) for e in range(2)]
    L += ["%8d%8d" % (7, 4) + "".join("%8d" % x for x in (t[0], t[1], t[2], t[3], t[3], t[3], t[3], t[3])),
          "%8d%8d" % (8, 4) + "".join("%8d" % x for x in (t[1], t[2], t[3], t[4], t[4], t[4], t[4], t[4]))]
    L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (5, 2, q[(0, 0)], q[(1, 0)], q[(1, 1)], q[(0, 1)]),
          "%8d%8d%8d%8d%8d%8d" % (6, 2, q[(1, 0)], q[(2, 0)], q[(2, 1)], q[(1, 1)])]
    for pid, sec, title in ((1, 1, "hexp"), (2, 2, "quadp"), (4, 4, "tetp")):
        L += ["*PART", title, "%10d%10d%10d" % (pid, sec, 1)]
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (4, 10),
          "*SECTION_SHELL", "%10d%10d" % (2, 2), "     1.000     1.000     1.000     1.000",
          "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END", ""]
    return "\n".join(L)


OPS = {
    "split1": "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: x\n",
    "refine1": "  - type: refine\n    target_pid: 1\n    ratio: 2\n",
    "refine2": "  - type: refine\n    target_pid: 2\n    ratio: 2\n",
    "hex20": "  - type: hex20\n    target_pid: 1\n",
    "quad8": "  - type: quad8\n    target_pid: 2\n",
    "tet10": "  - type: tet10\n    target_pid: 4\n",
    "refine4": "  - type: refine\n    target_pid: 4\n    ratio: 2\n",
    "elform2_1": "  - type: elform\n    target_pid: 1\n    target_elform: 2\n",
    "elform2_2": "  - type: elform\n    target_pid: 2\n    target_elform: 2\n",
    "czm": "  - type: disconnect\n    mode: czm\n    target_pid: 0\n    failure_strain: 0.085\n",
    "xsurf2": "  - type: extract_surface\n    target_pid: 2\n    output_pid: 50\n    thickness: 1.0\n",
}


def one(binary, root, name, ops):
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
        f.write(deck())
    with open(os.path.join(d, "c.yaml"), "w", newline="\n") as f:
        f.write("base_model: m.k\noutput: o\noperations:\n" + "".join(OPS[o] for o in ops))
    rc, out = run(binary, d, "assemble", "c.yaml")
    return rc, out, os.path.exists(os.path.join(d, "o.k"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="chain_refusal_")
    try:
        refuse = [("split1", "refine1", "split"), ("split1", "hex20", "split"), ("refine2", "quad8", "refine"), ("tet10", "refine4", "tet10"),
                  ("quad8", "refine2", "quad8"), ("hex20", "elform2_1", "hex20"), ("quad8", "elform2_2", "quad8"), ("hex20", "czm", "hex20"),
                  ("refine2", "xsurf2", "refine")]
        for a, b, who in refuse:
            rc, out, wrote = one(binary, root, "r_%s_%s" % (a, b), [a, b])
            check("R-1 ★%s → %s — rc 1 · 「같은 실행의 앞 op(%s)」 · F2-2 · 산출 없음" % (a, b, who),
                  rc == 1 and ("같은 실행의 앞 op(" + who) in out and "F2-2" in out and not wrote, (rc, out[-400:]))
        for a, word in (("hex20", "HEX20"), ("quad8", "QUAD8"), ("tet10", "TET10")):
            rc, out, wrote = one(binary, root, "s_%s" % a, [a, a])
            check("R-2 ★%s → %s — rc 0 · already second-order — unchanged" % (a, a), rc == 0 and wrote and "already second-order — unchanged" in out, (rc, out[-400:]))
        rc, out, wrote = one(binary, root, "k_split_split", ["split1", "split1"])
        check("R-3 split → split — rc 0(두 걸음과 같다)", rc == 0 and wrote and "F2-2" not in out, (rc, out[-300:]))
        d = os.path.join(root, "standalone")
        os.makedirs(d)
        with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
            f.write(deck())
        with open(os.path.join(d, "r.yaml"), "w", newline="\n") as f:
            f.write("model: m.k\noutput: o.k\ntarget_pid: 1\nratio: 2\n")
        rc, out = run(binary, d, "refine", "r.yaml")
        check("R-3 단독 refine — rc 0(꼬리표 없음)", rc == 0 and "F2-2" not in out, (rc, out[-300:]))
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
