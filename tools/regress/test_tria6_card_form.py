#!/usr/bin/env python3
# 6 절점 삼각형 셸 카드 꼴 — 쓰기는 Vol_I 꼴(N1 N2 N3 N3 m12 m23 m31 m31), 리더는 옛 꼴(N1 N2 N3 m12 m23 m31 0 0)도 삼각형으로 읽는지 보는 회귀 시험(G3)
"""6 절점 삼각형 카드 꼴(사용자 결정 2026-12-05 G3 (가)).

왜 이 시험이 있나.

  Vol_I *ELEMENT_SHELL 그림 19-26 은 6 절점 삼각형을 「n1, n2, n3, n3, n4, n5, n6, n6」 로 적는다(`*LOAD_SEGMENT` Remark 5 의 지역 번호 —
  4 = 1-2 · 5 = 2-3 · 6 = 3-1). 이 도구는 convert tria6 · elform 24 에서 「N1 N2 N3 m12 m23 m31 0 0」 로 썼고, 리더조차 그 카드를 N4 ≠ N3 인
  사각형으로 읽어 넓이 1.5 배 · 사각 자식 · 쓰레기 quad8 이 rc 0 으로 나왔다. 결정 — 쓰기를 Vol_I 꼴로 바꾸고, 리더는 두 꼴을 모두 6 절점
  삼각형으로 읽으며(옛 꼴 = N4 ≠ N3 · N5 · N6 양수 · N7 = N8 = 0), 입력의 옛 꼴 카드는 그 요소를 다시 쓰는 연산에서만 새 꼴로 바뀐다.

무엇을 보나.
  T-1 ★convert tria6 · elform 24 · elform tria6 — 카드가 Vol_I 꼴
  T-2 ★*ELEMENT_SHELL_THICKNESS 삼각형(THIC 1 · 2 · 3) — Card 2 그대로 · Card 3 이 중간절점 두께(1.5 · 2.5 · 2 · 2)
  T-3 ★옛 꼴 덱 — modelmeta 겉넓이 1.0(두 삼각형) · info 고아 없음 · 두 꼴의 읽기가 같다
  T-4 ★옛 꼴 카드는 그 요소를 다시 쓰지 않는 실행(다른 파트 refine)에서 바이트 그대로
  T-5 옛 꼴을 elform 2 로 내리면 N1 N2 N3 N3
  T-6 ★저장소 예제 quadratic/tria6_test.yaml 을 다시 돌린 산출 = 저장소의 tria6_result.k(새 꼴로 다시 지었다)
  시작 판(3c451cd4)에서 빨강 — T-1 · T-2 · T-3 · T-6.

usage: test_tria6_card_form.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MAT = ["*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3)]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


NODES = {1: (0, 0, 0), 2: (1, 0, 0), 3: (1, 1, 0), 4: (0, 1, 0)}
MIDS = {5: (0.5, 0, 0), 6: (1, 0.5, 0), 7: (0.5, 0.5, 0), 8: (0.5, 1, 0), 9: (0, 0.5, 0)}


def deck(cards, kw="*ELEMENT_SHELL", nodes=None, elform=2, extra_parts=()):
    nodes = nodes or NODES
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i, *p) for i, p in sorted(nodes.items())]
    L += [kw] + cards
    L += ["*PART", "t", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, elform), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1)] + list(extra_parts) + MAT + ["*END", ""]
    return "\n".join(L)


def rows(text, kw="*ELEMENT_SHELL"):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == kw
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(l.rstrip())
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tria6_form_")
    try:
        t3 = ["%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 3), "%8d%8d%8d%8d%8d%8d" % (2, 1, 1, 3, 4, 4)]
        write(os.path.join(d, "t3.k"), deck(t3))
        for tag, op in (("cv", "  - type: tria6\n"), ("e24", "  - type: elform\n    target_elform: 24\n"), ("ealias", "  - type: elform\n    target_elform: tria6\n")):
            write(os.path.join(d, tag + ".yaml"), "base_model: t3.k\noutput: %s\noperations:\n%s" % (tag, op))
            rc, out = run(binary, d, "assemble", tag + ".yaml")
            r = rows(open(os.path.join(d, tag + ".k")).read()) if rc == 0 else []
            ok = rc == 0 and len(r) == 2
            for line in r:
                f = [int(line[k:k + 8]) for k in range(0, 80, 8)]
                ok = ok and f[4] == f[5] and f[8] == f[9] and f[6] > 0 and f[7] > 0 and f[8] > 0
            check("T-1 ★%s — 카드가 Vol_I 꼴(N3 = N4 · N7 = N8 · 중간절점 셋)" % tag, ok, (rc, r, out[-200:]))
        th = ["%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 3), "%16.4f%16.4f%16.4f%16.4f" % (1, 2, 3, 3)]
        write(os.path.join(d, "th.k"), deck(th, kw="*ELEMENT_SHELL_THICKNESS"))
        write(os.path.join(d, "th.yaml"), "base_model: th.k\noutput: tho\noperations:\n  - type: tria6\n")
        rc, out = run(binary, d, "assemble", "th.yaml")
        r = rows(open(os.path.join(d, "tho.k")).read(), "*ELEMENT_SHELL_THICKNESS") if rc == 0 else []
        vals = [[float(x) for x in l.split()] for l in r[1:3]] if len(r) == 3 else []
        check("T-2 ★두께 셸 삼각형 — Card 2 (1, 2, 3, 3) · Card 3 (1.5, 2.5, 2, 2)", len(vals) == 2 and vals[0][:4] == [1, 2, 3, 3] and vals[1][:4] == [1.5, 2.5, 2.0, 2.0],
              (rc, r, out[-200:]))
        nodes = {**NODES, **MIDS}
        old = ["%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 3, 5, 6, 7, 0, 0)), "%8d%8d" % (2, 1) + "".join("%8d" % v for v in (1, 3, 4, 7, 8, 9, 0, 0))]
        vol = ["%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 3, 3, 5, 6, 7, 7)), "%8d%8d" % (2, 1) + "".join("%8d" % v for v in (1, 3, 4, 4, 7, 8, 9, 9))]
        res = {}
        for tag, cards in (("old", old), ("vol", vol)):
            write(os.path.join(d, tag + ".k"), deck(cards, nodes=nodes, elform=24))
            write(os.path.join(d, "mm_%s.yaml" % tag), "model: %s.k\noutput: mm_%s\n" % (tag, tag))
            run(binary, d, "modelmeta", "mm_%s.yaml" % tag)
            mj = [f for f in os.listdir(d) if f.startswith("mm_%s" % tag) and f.endswith("_modelmeta.json")]
            m = json.load(open(os.path.join(d, mj[0]))) if mj else {}
            rc, out = run(binary, d, "info", tag + ".k")
            res[tag] = (round(sum(p.get("area_ext") or 0 for p in m.get("parts", [])), 6), m.get("model", {}).get("orphan_nodes"), "Orphan nodes" in out)
        check("T-3 ★옛 꼴 — 겉넓이 1.0 · 고아 0 · Vol_I 꼴과 같다", res.get("old") == (1.0, 0, False) and res.get("old") == res.get("vol"), res)
        hexd = deck(old, nodes={**nodes, **{11: (5, 0, 0), 12: (6, 0, 0), 13: (6, 1, 0), 14: (5, 1, 0), 15: (5, 0, 1), 16: (6, 0, 1), 17: (6, 1, 1), 18: (5, 1, 1)}},
                    elform=24, extra_parts=["*PART", "h", "%10d%10d%10d" % (3, 3, 1), "*SECTION_SOLID", "%10d%10d" % (3, 1)])
        hexd = hexd.replace("*PART\nt", "*ELEMENT_SOLID\n" + "%8d%8d" % (9, 3) + "".join("%8d" % v for v in range(11, 19)) + "\n*PART\nt", 1)
        write(os.path.join(d, "mix.k"), hexd)
        write(os.path.join(d, "mix.yaml"), "base_model: mix.k\noutput: mixo\noperations:\n  - type: refine\n    target_pid: 3\n    ratio: 2\n")
        rc, out = run(binary, d, "assemble", "mix.yaml")
        r = rows(open(os.path.join(d, "mixo.k")).read()) if rc == 0 else []
        check("T-4 ★옛 꼴 카드 — 다시 쓰지 않는 실행(다른 파트 refine)에서 바이트 그대로", rc == 0 and r == old, (rc, r, out[-300:]))
        write(os.path.join(d, "dn.yaml"), "base_model: old.k\noutput: dno\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "dn.yaml")
        r = rows(open(os.path.join(d, "dno.k")).read()) if rc == 0 else []
        check("T-5 옛 꼴을 elform 2 로 — N1 N2 N3 N3", rc == 0 and r == ["%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 3), "%8d%8d%8d%8d%8d%8d" % (2, 1, 1, 3, 4, 4)], (rc, r))
        ex = os.path.join(d, "ex")
        os.makedirs(ex)
        for f in ("shell_test.k", "tria6_test.yaml"):
            shutil.copy(os.path.join(ROOT, "examples", "quadratic", f), ex)
        rc, out = run(binary, ex, "assemble", "tria6_test.yaml")
        same = rc == 0 and open(os.path.join(ex, "tria6_result.k")).read() == open(os.path.join(ROOT, "examples", "quadratic", "tria6_result.k")).read()
        check("T-6 ★예제 tria6_test.yaml 을 다시 돌린 산출 = 저장소 tria6_result.k", same, (rc, out[-200:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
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
