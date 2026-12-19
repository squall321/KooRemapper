#!/usr/bin/env python3
# 펼치지 않은 인클루드의 *NODE 를 새 절점 op 이 자리 셈에 쓰고 · 읽지 못한 닫힘 · 겹친 번호 · 인클루드 절점을 옮기는 op 을 결정대로 다루는지 보는 회귀 시험(12차 RD)
"""펼치지 않은 인클루드 *NODE 읽기(2026-12-19 · 사용자 결정 B1 · B2 · B3 · B4 — 모두 (가)).

왜 이 시험이 있나.

  주 덱 요소의 절점이 펼치지 않은 인클루드에만 있으면 split · refine · 차수 올림이 rc 1(11차 검토 D2 — 「flatten_includes: true 로」)이었고, 그 앞
  판은 원점 · 미초기화 좌표의 새 절점을 rc 0 으로 지었다. 옮기는 op(squeeze · indent · fillet · applyfold · update …)은 주 덱 *NODE 줄만 고쳐 쓰므로
  인클루드 절점을 옮긴 자리를 말없이 버려 rc 0 으로 아무것도 안 옮긴 덱을 냈다(squeeze 는 「363 nodes」 라 말했다).
  결정 B1 (가) — 「새 번호 커서 · flatten_includes: true · info --strict 가 읽는 같은 인클루드 닫힘 … 의 *NODE 를 모두 자리 셈에 쓴다.」
  결정 B2 (가) — 읽지 못한 닫힘(못 찾은 이름 · *INCLUDE_TRANSFORM · 폭이 다른 파일)의 절점이면 rc 1 에 그 까닭을 붙인다 · _TRANSFORM 은 읽지 않는다.
  결정 B3 (가) — 옮길 절점이 인클루드에만 있으면 rc 1 「<op>: 옮길 절점 N 개가 인클루드 「f」 안에 정의돼 있다 …」(쓰기 직전에 한 번에 본다).
  결정 B4 (가) — 대상 요소의 절점이 주 덱과 인클루드(또는 인클루드 둘)에 겹치면 rc 1 「<op>: 절점 N 이 … 둘 다 정의돼 있다(겹친 M 개)」.

무엇을 보나(덱 — examples/indent/small/block.k 를 「주 덱 요소 + 인클루드 절점」 으로 가른 꼴).
  I-1 ★맨 인클루드 · 중첩 · *INCLUDE_PATH · 주 덱 폴더 밖(../) · 절반만 인클루드 × 새 절점 op(assemble split z · refine · hex20 · elform 23 ·
      단독 refine · convert hex20 · elform 23) → rc 0 · 펼친 산출(flatten_includes: true)과 요소 줄이 같고 산출 절점 + 인클루드 절점이 펼친 산출의
      절점과 같다
  I-2 ★못 찾은 인클루드 · *INCLUDE_TRANSFORM · 폭이 주 덱과 다른 인클루드 → rc 1 · 까닭(「…」 를 찾지 못했다 · 따라가지 않는다 · 폭이 주 덱과
      달라 읽지 않는다) · 출력 없음
  I-3 ★주 덱과 인클루드에 겹친 절점 · 인클루드 둘에 겹친 절점 → 새 절점 op rc 1 · 「절점 N 이 … 둘 다 정의돼 있다(겹친 M 개)」 · 출력 없음
  I-4 ★인클루드 절점을 옮기는 op — assemble squeeze · indent · fillet · 단독 applyfold(강체 회전) · update(dynain 자리) · squeeze → rc 1 ·
      「<op>: 옮길 절점 N 개가 인클루드 「…」 안에 정의돼 있다」 · 출력 없음(예전엔 rc 0 · 무변경)
  I-5 같은 덱을 flatten_includes: true 로 옮기는 op → rc 0(펼친 덱은 그대로 고쳐 쓴다)
  I-6 인클루드 없는 덱(같은 절점 · 요소) × 새 절점 op → rc 0(그대로)
  시작 판(8ebc61a9)에서 ★ 는 빨강.

usage: test_include_nodes.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "indent", "small", "block.k"))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def blocks():
    L = open(BLOCK, encoding="utf-8").read().split("\n")

    def blk(name):
        i = next(k for k, l in enumerate(L) if l.startswith(name))
        j = next(k for k in range(i + 1, len(L)) if L[k].startswith("*"))
        return L[i:j]
    return blk("*NODE"), blk("*ELEMENT_SOLID"), blk("*MAT_ELASTIC") + blk("*SECTION_SOLID") + blk("*PART")


NODE, ELEM, REST = blocks()


def write(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def long_nodes():
    out = ["*KEYWORD LONG=Y", "*NODE"]
    for l in NODE[1:]:
        if not l.strip() or l.startswith("$"):
            continue
        out.append("%20d%20.6f%20.6f%20.6f" % (int(l[:8]), float(l[8:24]), float(l[24:40]), float(l[40:56])))
    return out + ["*END"]


def make(root, name):
    """(주 덱 경로, 인클루드 절점 파일 경로들) — 꼴마다."""
    d = os.path.join(root, name)
    nodes = ["*KEYWORD"] + NODE + ["*END"]

    def main(inc, pre=None):
        write(os.path.join(d, "main.k"), ["*KEYWORD"] + (pre or []) + inc + ELEM + REST + ["*END"])
    if name == "plain":
        write(os.path.join(d, "nodes.k"), nodes); main(["*INCLUDE", "nodes.k"]); return d, [os.path.join(d, "nodes.k")]
    if name == "nested":
        write(os.path.join(d, "nodes.k"), nodes); write(os.path.join(d, "mid.k"), ["*KEYWORD", "*INCLUDE", "nodes.k", "*END"])
        main(["*INCLUDE", "mid.k"]); return d, [os.path.join(d, "nodes.k")]
    if name == "path":
        write(os.path.join(d, "sub", "nodes.k"), nodes); main(["*INCLUDE_PATH", "sub", "*INCLUDE", "nodes.k"])
        return d, [os.path.join(d, "sub", "nodes.k")]
    if name == "outside":
        write(os.path.join(root, "shared", "nodes.k"), nodes); main(["*INCLUDE", "../shared/nodes.k"])
        return d, [os.path.join(root, "shared", "nodes.k")]
    if name == "half":
        h = len(NODE) // 2
        write(os.path.join(d, "nodes.k"), ["*KEYWORD", "*NODE"] + NODE[h:] + ["*END"]); main(NODE[:h] + ["*INCLUDE", "nodes.k"])
        return d, [os.path.join(d, "nodes.k")]
    if name == "missing":
        main(["*INCLUDE", "nodes_missing.k"]); return d, []
    if name == "transform":
        write(os.path.join(d, "nodes.k"), nodes)
        main(["*INCLUDE_TRANSFORM", "nodes.k", "%10d" % 0 * 8, "%10d" % 0 * 4, "%10d" % 0]); return d, []
    if name == "width":
        write(os.path.join(d, "nodes.k"), long_nodes()); main(["*INCLUDE", "nodes.k"]); return d, []
    if name == "dup_main":
        dup = ["*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (int(l[:8]), float(l[8:24]), float(l[24:40]), float(l[40:56]) + 100.0)
                           for l in NODE[1:21] if l.strip() and not l.startswith("$")]
        write(os.path.join(d, "nodes.k"), nodes); main(["*INCLUDE", "nodes.k"], pre=dup); return d, []
    if name == "dup_incl":
        write(os.path.join(d, "a.k"), nodes); write(os.path.join(d, "b.k"), nodes); main(["*INCLUDE", "a.k", "b.k"]); return d, []
    if name == "none":
        write(os.path.join(d, "main.k"), ["*KEYWORD"] + NODE + ELEM + REST + ["*END"]); return d, []
    raise ValueError(name)


NEW_OPS = [   # 이름 · 명령 · 설정 몸(assemble 은 op 줄) · 글의 op 이름
    ("split z", "assemble", "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n", "split"),
    ("refine", "assemble", "  - type: refine\n    target_pid: 1\n    ratio: 2\n", "refine"),
    ("hex20", "assemble", "  - type: hex20\n    target_pid: 1\n", "hex20"),
    ("elform 23", "assemble", "  - type: elform\n    target_pid: 1\n    target_elform: 23\n", "elform"),
    ("단독 refine", "refine", "target_pid: 1\nratio: 2\n", "refine"),
    ("단독 convert hex20", "convert", "type: hex20\ntarget_pid: 1\n", "hex20"),
    ("단독 elform 23", "elform", "target_pid: 1\ntarget_elform: 23\n", "elform"),
]
INDENT = ("  - type: indent\n    target_pid: 1\n    plane: xy\n    direction: -z\n    depth: 0.5\n    r1: 0.5\n    r2: 1.0\n    shape:\n"
          "      type: polygon\n      points:\n        - [3, 3]\n        - [7, 3]\n        - [7, 7]\n        - [3, 7]\n")
MOVE_OPS = [
    ("squeeze", "assemble", "  - type: squeeze\n    target_pid: 1\n    eps_z: -0.1\n", "squeeze"),
    ("indent", "assemble", INDENT, "indent"),
    ("fillet", "assemble", "  - type: fillet\n    target_pid: 1\n    radius: 0.5\n", "fillet"),
]


def run(binary, d, cmd, body, flat=False, extra=None):
    for name, text in (extra or {}).items():
        write(os.path.join(d, name), text.split("\n"))
    head = "flatten_includes: true\n" if flat else ""
    out_name = "o_flat" if flat else "o"
    for f in (out_name + ".k",):
        if os.path.exists(os.path.join(d, f)):
            os.remove(os.path.join(d, f))
    if cmd == "assemble":
        y = "base_model: main.k\noutput: %s\n%soperations:\n%s" % (out_name, head, body)
        args = [binary, "assemble", "c.yaml"]
    elif cmd == "applyfold":
        y = "model: main.k\ngroups: g.yaml\noutput: %s.k\n%s" % (out_name, head)
        args = [binary, "applyfold", "c.yaml"]
    else:
        y = "model: main.k\noutput: %s.k\n%s%s" % (out_name, head, body)
        args = [binary, cmd, "c.yaml"]
    with open(os.path.join(d, "c.yaml"), "w") as f:
        f.write(y)
    p = subprocess.run(args, cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    path = os.path.join(d, out_name + ".k")
    return p.returncode, p.stdout + p.stderr, (open(path, encoding="utf-8", errors="replace").read() if os.path.exists(path) else None)


def nodes_of(text):
    out, on = [], False
    for l in (text or "").split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append((int(l[0:8]), round(float(l[8:24]), 6), round(float(l[24:40]), 6), round(float(l[40:56]), 6)))
    return out


def elems_of(text):
    out, on = [], False
    for l in (text or "").split("\n"):
        if l.startswith("*"):
            on = l.upper().startswith("*ELEMENT")
            if on:
                out.append(l.split()[0].upper())
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(" ".join(l.split()))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="incl_nodes_")
    try:
        print("[I-1 인클루드 절점으로 짓는다 — 펼친 산출과 같다]")
        for name in ("plain", "nested", "path", "outside", "half"):
            d, incs = make(root, name)
            inc_nodes = [n for f in incs for n in nodes_of(open(f, encoding="utf-8").read())]
            for label, cmd, body, who in NEW_OPS:
                rc, out, text = run(binary, d, cmd, body)
                rcf, outf, textf = run(binary, d, cmd, body, flat=True)
                same = rc == 0 and rcf == 0 and elems_of(text) == elems_of(textf) and \
                    sorted(nodes_of(text) + inc_nodes) == sorted(nodes_of(textf))
                check("I-1 ★%s · %s → rc 0 · 펼친 산출과 요소 줄 · 절점(산출 + 인클루드)이 같다" % (name, label), same,
                      (rc, rcf, out[-300:], outf[-200:]))
        print("[I-2 읽지 못한 닫힘 — rc 1 · 까닭]")
        for name, want in (("missing", "인클루드 「nodes_missing.k」 를 찾지 못했다"),
                           ("transform", "`*INCLUDE_TRANSFORM` 「nodes.k」 는 따라가지 않는다"),
                           ("width", "는 폭이 주 덱과 달라 읽지 않는다")):
            d, _ = make(root, name)
            for label, cmd, body, who in NEW_OPS[:2] + NEW_OPS[4:5]:
                rc, out, text = run(binary, d, cmd, body)
                check("I-2 ★%s · %s → rc 1 · 「%s」 · 출력 없음" % (name, label, want),
                      rc == 1 and "%s: 대상 요소가 정의되지 않은 절점" % who in out and want in out and text is None, (rc, out[-400:]))
        print("[I-3 겹친 절점 번호 — rc 1]")
        for name, want in (("dup_main", "이 주 덱과 인클루드 「"), ("dup_incl", "와 「")):
            d, _ = make(root, name)
            n = "20" if name == "dup_main" else str(len(nodes_of("\n".join(NODE))))
            for label, cmd, body, who in NEW_OPS[:3]:
                rc, out, text = run(binary, d, cmd, body)
                check("I-3 ★%s · %s → rc 1 · 「%s: 절점 1 %s … 둘 다 정의돼 있다(겹친 %s 개)」" % (name, label, who, want, n),
                      rc == 1 and "%s: 절점 1 " % who in out and want in out and "둘 다 정의돼 있다(겹친 %s 개)" % n in out and text is None,
                      (rc, out[-400:]))
        print("[I-4 인클루드 절점을 옮기는 op — rc 1 · 출력 없음]")
        d, _ = make(root, "plain")
        for label, cmd, body, who in MOVE_OPS:
            rc, out, text = run(binary, d, cmd, body)
            check("I-4 ★%s → rc 1 · 「%s: 옮길 절점 N 개가 인클루드 「…nodes.k」 안에 정의돼 있다」 · 출력 없음" % (label, who),
                  rc == 1 and "%s: 옮길 절점 " % who in out and "nodes.k」 안에 정의돼 있다" in out and "flatten_includes: true" in out
                  and text is None, (rc, out[-400:]))
        g = "groups:\n  - parts: [1]\n    angle: 10\n    axis: [0, 0, 1]\n    pivot: [0, 0, 0]\n"
        rc, out, text = run(binary, d, "applyfold", "", extra={"g.yaml": g})
        check("I-4 ★단독 applyfold(강체 회전) → rc 1 · 「applyfold: 옮길 절점 363 개가 인클루드」 · 출력 없음",
              rc == 1 and "applyfold: 옮길 절점 363 개가 인클루드" in out and text is None, (rc, out[-400:]))
        dyn = "\n".join(["*KEYWORD"] + NODE + ["*END"])
        rc, out, text = run(binary, d, "update", "dynain: dyn.k\n", extra={"dyn.k": dyn})
        check("I-4 ★단독 update(dynain 자리) → rc 1 · 「update: 옮길 절점 363 개가 인클루드」 · 출력 없음",
              rc == 1 and "update: 옮길 절점 363 개가 인클루드" in out and text is None, (rc, out[-400:]))
        dh, _ = make(root, "half")
        with open(os.path.join(dh, "sq.yaml"), "w") as f:
            f.write("parts:\n  - pid: 1\n    eps_z: -0.1\n")
        p = subprocess.run([binary, "squeeze", "main.k", "sq.yaml", "sq_out"], cwd=dh, capture_output=True, text=True, timeout=300,
                           encoding="utf-8", errors="replace")
        out = p.stdout + p.stderr
        check("I-4 ★단독 squeeze(절점 절반이 인클루드) → rc 1 · 「squeeze: 옮길 절점 182 개가 인클루드」 · 출력 없음(예전 rc 0 · 주 덱 절점만 눌렀다)",
              p.returncode == 1 and "squeeze: 옮길 절점 182 개가 인클루드" in out and not os.path.exists(os.path.join(dh, "sq_out.k")),
              (p.returncode, out[-400:]))
        print("[I-5 · I-6 펼친 덱 · 인클루드 없는 덱 — 그대로]")
        for label, cmd, body, who in MOVE_OPS:
            rc, out, text = run(binary, d, cmd, body, flat=True)
            check("I-5 %s · flatten_includes: true → rc 0 · 산출" % label, rc == 0 and text is not None and "옮길 절점" not in out, (rc, out[-300:]))
        d, _ = make(root, "none")
        for label, cmd, body, who in NEW_OPS:
            rc, out, text = run(binary, d, cmd, body)
            check("I-6 인클루드 없는 덱 · %s → rc 0 · 산출" % label, rc == 0 and text is not None, (rc, out[-300:]))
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
